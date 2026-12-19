//! Direct Live Interactions audio for webviews without a usable WebRTC
//! candidate. Choose this transport *before* a WebRTC exchange. Reuse the
//! existing interaction, including during a server requested handover.
use super::{Interaction, Voice};
use crate::{engine::Runtime, tools::TOOLS};
use anyhow::{bail, ensure, Context, Result};
use base64::{engine::general_purpose::STANDARD, Engine};
use futures_util::{SinkExt, StreamExt};
use serde_json::{json, Value};
use std::{
    collections::{HashMap, VecDeque},
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};
use tokio::{
    net::TcpStream,
    sync::mpsc,
    time::{interval, timeout, MissedTickBehavior},
};
use tokio_tungstenite::{
    connect_async_with_config,
    tungstenite::{client::IntoClientRequest, Message},
    MaybeTlsStream, WebSocketStream,
};
use tokio_util::sync::CancellationToken;

const URL: &str = "wss://generativelanguage.googleapis.com/v1beta/interactions/live";
type Socket = WebSocketStream<MaybeTlsStream<TcpStream>>;
// The device produces 20 ms frames of signed 16 kHz mono PCM.
const FRAME: usize = 640;
const PERIOD: Duration = Duration::from_millis(100);
struct Capture {
    queued: VecDeque<Vec<u8>>,
    muted: bool,
    last: Instant,
}
impl Capture {
    fn new() -> Self {
        Self {
            queued: VecDeque::new(),
            muted: true,
            last: Instant::now(),
        }
    }
    fn input(&mut self, kind: &str, value: &str) -> Result<()> {
        match kind {
            "duplex_audio" => {
                ensure!(value.len() == 856, "Expected one audio frame");
                let bytes = STANDARD.decode(value).context("Invalid audio frame")?;
                ensure!(bytes.len() == FRAME, "Invalid audio length");
                if !self.muted {
                    if self.queued.len() >= 10 {
                        self.queued.pop_front();
                    }
                    self.queued.push_back(bytes);
                }
            }
            "duplex_mute" => {
                ensure!(matches!(value, "1" | "0"), "Invalid microphone state");
                self.queued.clear();
                self.muted = value == "1";
            }
            "duplex_heartbeat" if value.is_empty() && self.muted => {}
            _ => bail!("Invalid audio operation"),
        }
        self.last = Instant::now();
        Ok(())
    }
    fn packet(&mut self) -> Result<Value> {
        // Loss of the webview must end the paid connection, even on mute.
        ensure!(
            self.last.elapsed() < Duration::from_secs(4),
            "Audio source disconnected"
        );
        let mut pcm = [0u8; FRAME * 5];
        for out in pcm.as_chunks_mut::<FRAME>().0 {
            let Some(input) = self.queued.pop_front() else {
                break;
            };
            out.copy_from_slice(&input)
        }
        Ok(json!({"event_type":"input.audio.append","data":STANDARD.encode(pcm)}))
    }
}
pub(super) struct Pipe {
    capture: Mutex<Capture>,
    waiting: Mutex<HashMap<String, String>>,
    results: mpsc::Sender<Value>,
}
impl Pipe {
    fn new() -> (Self, mpsc::Receiver<Value>) {
        let (results, rx) = mpsc::channel(32);
        (
            Self {
                capture: Mutex::new(Capture::new()),
                waiting: Mutex::default(),
                results,
            },
            rx,
        )
    }
    fn reply(&self, data: &str) -> Result<()> {
        ensure!(data.len() <= 262144, "Tool response too large");
        let response: Value = serde_json::from_str(data)?;
        let id = response["call_id"]
            .as_str()
            .context("Missing tool reference")?;
        let mut pending = self.waiting.lock().unwrap();
        let name = pending.get(id).context("Tool request expired")?;
        ensure!(
            response["event_type"] == "function_result"
                && response["name"] == name.as_str()
                && response["is_error"].is_boolean(),
            "Unexpected tool reply"
        );
        let reply = json!({"event_type":"function_result","call_id":id,"name":name,"is_error":response["is_error"],"result":response["result"]});
        self.results
            .try_send(reply)
            .context("Too many pending tool replies")?;
        pending.remove(id);
        Ok(())
    }
    // Only forward the fields used by the common WebRTC event handler.
    // No full provider frames, interaction IDs, errors or usage enter JS.
    fn public_event(&self, frame: &Value) -> Result<Option<Value>> {
        let Some(kind) = frame["event_type"].as_str() else {
            return Ok(None);
        };
        Ok(Some(match kind {
            "output.audio.append" => {
                let data = frame["data"]
                    .as_str()
                    .filter(|s| !s.is_empty() && s.len() <= 131072)
                    .context("Invalid audio data")?;
                let bytes = data.as_bytes();
                let valid_len = bytes.len() % 4 == 0
                    && bytes
                        .iter()
                        .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'+' | b'/' | b'='));
                ensure!(valid_len, "Invalid audio data");
                let pad = bytes.iter().rev().take(2).filter(|&&b| b == b'=').count();
                let decoded_len = (bytes.len() / 4) * 3 - pad;
                ensure!(decoded_len.is_multiple_of(2), "Invalid output audio length");
                json!({"event_type":kind,"data":data})
            }
            "output.audio.start" | "output.audio.stop" => json!({"event_type":kind}),
            "output.transcript.start" | "output.transcript.delta" | "output.transcript.stop" => {
                json!({"event_type":kind,"transcript_id":frame["transcript_id"],"source":frame["source"],"transcription_type":frame["transcription_type"],"text":frame["text"]})
            }
            "function_call" => {
                let key = frame["call_id"]
                    .as_str()
                    .filter(|s| !s.is_empty() && s.len() <= 160)
                    .context("Invalid tool id")?;
                let name = frame["name"]
                    .as_str()
                    .filter(|s| TOOLS.iter().any(|(entry, _, _)| entry == s))
                    .context("Unexpected tool")?;
                let mut pending = self.waiting.lock().unwrap();
                if pending.contains_key(key) {
                    return Ok(None);
                }
                if name == super::super::STOP {
                    pending.clear()
                }
                ensure!(pending.len() < 32, "Too many pending voice tools");
                pending.insert(key.to_string(), name.to_string());
                json!({"event_type":kind,"call_id":key,"name":name,"arguments":frame["arguments"]})
            }
            _ => return Ok(None),
        }))
    }
}
async fn send(ws: &mut Socket, value: Value) -> Result<()> {
    timeout(
        Duration::from_secs(3),
        ws.send(Message::Text(value.to_string().into())),
    )
    .await??;
    Ok(())
}
async fn read(ws: &mut Socket) -> Result<Option<Value>> {
    while let Some(message) = ws.next().await {
        let message = message?;
        if let Message::Close(close) = message {
            ensure!(
                close.is_some_and(|v| u16::from(v.code) == 1000),
                "Audio session disconnected"
            );
            return Ok(None);
        }
        if !message.is_text() && !message.is_binary() {
            continue;
        }
        ensure!(message.len() <= 524288, "Large voice event");
        let frame: Value = serde_json::from_slice(&message.into_data())?;
        ensure!(frame["event_type"] != "error", "Audio transport error");
        return Ok(Some(frame));
    }
    bail!("Audio stream closed")
}
async fn connect(rt: &Runtime, interaction: &Interaction) -> Result<Socket> {
    let mut req = URL.into_client_request()?;
    req.headers_mut()
        .insert("x-goog-api-key", rt.secrets().need("google")?.parse()?);
    let (mut ws, _) = connect_async_with_config(req, None, true).await?;
    send(
        &mut ws,
        json!({"event_type":"interaction.connect","id":interaction.provider_id}),
    )
    .await?;
    while let Some(frame) = read(&mut ws).await? {
        if frame["event_type"] == "interaction.connected" {
            return Ok(ws);
        }
    }
    bail!("Audio not connected")
}
async fn finish(ws: &mut Socket) -> bool {
    for (action, ms) in [("interaction.complete", 2400), ("interaction.cancel", 1600)] {
        let end = async {
            send(ws, json!({"event_type":action})).await?;
            while let Some(frame) = read(ws).await? {
                if matches!(
                    frame["event_type"].as_str(),
                    Some("interaction.completed" | "interaction.cancelled")
                ) {
                    return Ok::<_, anyhow::Error>(true);
                }
            }
            Ok(false)
        };
        if let Ok(result) = timeout(Duration::from_millis(ms), end).await {
            return result.unwrap_or(false);
        }
    }
    false
}
struct Link {
    rt: Arc<Runtime>,
    state: Arc<Interaction>,
    life: CancellationToken,
    owner: Voice,
    session: String,
    replies: mpsc::Receiver<Value>,
}
impl Link {
    fn signal(&self, event: Value) {
        self.rt.event(
            "voice",
            json!({"type":"duplex_event","id":self.session,"event":event}),
        );
    }
    async fn play(&mut self, ws: &mut Socket) -> Result<bool> {
        let mut tick = interval(PERIOD);
        tick.set_missed_tick_behavior(MissedTickBehavior::Skip);
        let pipe = self.state.pipe.get().context("No audio connection")?;
        let mut draining = None::<Instant>;
        loop {
            tokio::select! {
                _=tick.tick()=>{
                    let packet=pipe.capture.lock().unwrap().packet()?;
                    send(ws,packet).await?;
                    if draining.is_some_and(|at|at.elapsed()>Duration::from_secs(6)){
                        bail!("Audio handover did not complete")
                    }
                }
                Some(result)=self.replies.recv(), if draining.is_none()=>{
                    send(ws,result).await?;
                }
                item=read(ws)=>{
                    let Some(event)=item? else{
                        ensure!(draining.is_some(),"Unexpected audio disconnect");
                        let next=timeout(Duration::from_secs(9),connect(&self.rt,&self.state)).await??;
                        *ws=next;
                        pipe.capture.lock().unwrap().queued.clear();
                        draining=None;
                        self.signal(json!({"event_type":"interaction.connected"}));
                        continue
                    };
                    match event["event_type"].as_str(){
                        Some("interaction.completed"|"interaction.cancelled")=>return Ok(true),
                        Some("interaction.requires_reconnection") if draining.is_none()=>{
                            draining=Some(Instant::now());
                            self.signal(json!({"event_type":"interaction.requires_reconnection"}));
                            send(ws,json!({"event_type":"interaction.disconnect"})).await?;
                        }
                        _=>{
                            if let Some(public)=pipe.public_event(&event)?{self.signal(public)}
                        }
                    }
                }
            }
        }
    }
    async fn run(mut self, mut ws: Socket) {
        let life = self.life.clone();
        let ended = tokio::select! {biased;
            _=life.cancelled()=>false,
            result=self.play(&mut ws)=>result.unwrap_or(false)
        };
        if self.owner.close_id(&self.session) {
            self.rt
                .event("voice_state", json!({"active":false,"id":self.session}));
            self.rt.event("voice",json!({"type":"ended","id":self.session,"message":if ended{"Call ended"}else{"Gemini audio disconnected"}}));
        }
        let acknowledged = ended || finish(&mut ws).await;
        self.rt.event(
            "voice",
            json!({"type":"duplex_ended","id":self.session,"acknowledged":acknowledged}),
        );
        let _ = timeout(Duration::from_millis(300), ws.close(None)).await;
    }
}
impl Voice {
    pub(crate) fn duplex_input(&self, id: &str, kind: &str, value: &str) -> Result<()> {
        let state = self.call.lock().unwrap();
        let call = state
            .as_ref()
            .filter(|c| c.id == id && c.ready)
            .context("No active audio call")?;
        let pipe = call
            .rtc
            .as_ref()
            .and_then(|r| r.pipe.get())
            .context("Wrong audio channel")?;
        if kind == "duplex_result" {
            return pipe.reply(value);
        }
        let result = pipe.capture.lock().unwrap().input(kind, value);
        result
    }
    pub async fn duplex_stream(&self, rt: Arc<Runtime>, id: &str) -> Result<Value> {
        let (interaction, life) = {
            let state = self.call.lock().unwrap();
            let call = state
                .as_ref()
                .filter(|c| c.id == id && !c.ready)
                .context("Voice session unavailable")?;
            (
                call.rtc.clone().context("Not a duplex call")?,
                call.life.clone(),
            )
        };
        let _exchange = interaction
            .exchange
            .try_lock()
            .context("Voice is already connecting")?;
        {
            let state = self.call.lock().unwrap();
            ensure!(
                state.as_ref().is_some_and(|c| c.id == id && !c.ready)
                    && interaction.pipe.get().is_none(),
                "Voice already connected"
            );
        }
        let socket = tokio::select! {biased;
            _=life.cancelled()=>bail!("Call was cancelled"),
            result=timeout(Duration::from_secs(9),connect(&rt,&interaction))=>result.context("Gemini audio timed out")?.map_err(|_|anyhow::anyhow!("Gemini audio connection failed"))?
        };
        let (pipe, replies) = Pipe::new();
        interaction
            .pipe
            .set(pipe)
            .map_err(|_| anyhow::anyhow!("Audio already configured"))?;
        {
            let mut state = self.call.lock().unwrap();
            if let Some(call) = state.as_mut().filter(|c| {
                c.id == id && c.rtc.as_ref().is_some_and(|i| Arc::ptr_eq(i, &interaction))
            }) {
                call.ready = true;
            } else {
                life.cancel();
            }
        }
        let link = Link {
            session: id.into(),
            rt,
            state: interaction.clone(),
            life,
            owner: self.clone(),
            replies,
        };
        tokio::spawn(link.run(socket));
        ensure!(self.current(id), "Call was cancelled");
        Ok(json!({"transport":"socket"}))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn timed_silence_bounded_buffer_and_fail_closed_disconnect() {
        let mut capture = Capture::new();
        let first = STANDARD.encode([5; FRAME]);
        let read = |mic: &mut Capture| {
            STANDARD
                .decode(mic.packet().unwrap()["data"].as_str().unwrap())
                .unwrap()
        };
        capture.input("duplex_audio", &first).unwrap();
        assert_eq!(read(&mut capture), [0; 3200]);
        capture.input("duplex_mute", "0").unwrap();
        capture.input("duplex_audio", &first).unwrap();
        let packet = read(&mut capture);
        assert!(packet[..FRAME].iter().all(|b| *b == 5));
        assert!(packet[FRAME..].iter().all(|b| *b == 0));
        for sample in 1u8..=6 {
            capture
                .input("duplex_audio", &STANDARD.encode([sample; FRAME]))
                .unwrap();
        }
        let packet = read(&mut capture);
        for (i, frame) in packet.as_chunks::<FRAME>().0.iter().enumerate() {
            assert_eq!(*frame, [(i + 1) as u8; FRAME]);
        }
        let next = read(&mut capture);
        assert_eq!(next[..FRAME], [6; FRAME]);
        assert_eq!(next[FRAME..], [0; FRAME * 4]);
        for _ in 0..99 {
            capture.input("duplex_audio", &first).unwrap()
        }
        assert_eq!(capture.queued.len(), 10);
        capture.input("duplex_mute", "1").unwrap();
        assert_eq!(read(&mut capture), [0; 3200]);
        assert!(capture
            .input("duplex_audio", &STANDARD.encode([1; FRAME + 1]))
            .is_err());
        assert!(capture.input("duplex_text", "hello").is_err());
        capture.last -= Duration::from_secs(5);
        assert!(capture.packet().is_err());
    }
    #[test]
    fn channel_only_accepts_one_scoped_reply_to_a_real_request() {
        let (pipe, mut messages) = Pipe::new();
        let offered = json!({"event_type":"function_call","name":"save_memory","call_id":"1","arguments":{"note":"safe"},"interaction_id":"opaque"});
        let reply = json!({"event_type":"function_result","name":"save_memory","call_id":"1","is_error":false,"result":{"saved":true},"input":"spurious"});
        assert!(pipe.reply(&reply.to_string()).is_err());
        let public = pipe.public_event(&offered).unwrap().unwrap();
        assert!(public.get("interaction_id").is_none());
        assert!(pipe.public_event(&offered).unwrap().is_none());
        for bad in [
            "input.audio.stop",
            "input",
            "interaction.update",
            "interaction.complete",
        ] {
            assert!(pipe
                .reply(&reply.to_string().replace("function_result", bad))
                .is_err())
        }
        assert!(pipe
            .reply(&reply.to_string().replace("save_memory", "approve"))
            .is_err());
        pipe.reply(&reply.to_string()).unwrap();
        assert!(messages.try_recv().unwrap().get("input").is_none());
        assert!(pipe.reply(&reply.to_string()).is_err());
        let mut unsafe_call = offered;
        unsafe_call["name"] = json!("approve");
        assert!(pipe.public_event(&unsafe_call).is_err());
    }
}
