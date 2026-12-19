//! Exercise the actual widget and its production CSP, custom scheme and audio
//! worklet, without a real microphone, speakers, screen reads or user data.
//! The optional --safari test permits one fixed public search and no other input.
//! --dialog adds a natural follow-up. --clips DIR takes two approved test lines
//! (first.wav and second.wav) in place of synthetic speech. No files are recorded.
//! This separate example is never compiled into the desktop binary.
use anyhow::{bail, ensure, Context, Result};
use base64::{engine::general_purpose::STANDARD, Engine};
use reflexdesk::{
    engine::{Network, Runtime},
    guard::Interlock,
    model::{Action, Frame, Mode, Permissions, WindowInfo},
    platform::{DesktopDriver, LaunchInfo, Native},
    settings::{Keys, Prefs, Speech},
    voice::Voice,
};
use serde_json::{json, Value};
use std::{
    process::Command,
    sync::{Arc, Mutex},
    time::Duration,
};
use tauri::{
    webview::{PermissionKind, PermissionResponse},
    AppHandle, Emitter, Manager, WebviewUrl, WebviewWindowBuilder,
};
use uuid::Uuid;
#[path = "audio_check/rehearse.rs"]
mod rehearse;
use rehearse::Talk;
struct AudioDevice {
    safari: bool,
    stats: Arc<Mutex<Value>>,
}
impl DesktopDriver for AudioDevice {
    fn open_url_in(&self, url: &str, browser: Option<&str>) -> Result<()> {
        const TEST_URL: &str = "https://www.youtube.com/results?search_query=lunar+eclipse";
        ensure!(
            self.safari && browser == Some("Safari") && url.eq_ignore_ascii_case(TEST_URL),
            "Only the fixed public search is allowed"
        );
        {
            let mut s = self.stats.lock().unwrap();
            let requests = s["launches"].as_u64().unwrap_or(0) + 1;
            s["launches"] = json!(requests);
            ensure!(requests == 1, "Repeat launch");
        }
        Native.open_url_in(TEST_URL, Some("Safari"))
    }
    fn launch_info(&self, expected: Option<u32>) -> Result<LaunchInfo> {
        ensure!(self.safari && expected.is_none(), "No screen access");
        Native.launch_info(None)
    }
    fn permissions(&self) -> Permissions {
        Permissions::default()
    }
    fn monitor(&self, _: Arc<Interlock>) -> Result<()> {
        bail!("No monitor")
    }
    fn permissions_page(&self, _: &str) -> Result<()> {
        bail!("No settings")
    }
    fn observe(&self, _: bool) -> Result<Frame> {
        bail!("No screen")
    }
    fn dispatch(&self, _: &WindowInfo, _: &Action, _: &Interlock, _: u64) -> Result<()> {
        bail!("No input")
    }
}
struct Session {
    talk: Option<Talk>,
    rt: Arc<Runtime>,
    owner: Voice,
    stats: Arc<Mutex<Value>>,
}
impl Session {
    async fn handle(&self, app: &AppHandle, op: &str, data: &Value) -> Result<Value> {
        let field = |name: &str| data[name].as_str().context("Missing input");
        let voice = &self.owner;
        let rt = &self.rt;
        match op {
            "snapshot" => {
                self.stats.lock().unwrap()["snapshot"] = json!(true);
                return Ok(rt.snapshot());
            }
            "conversation" => return Ok(json!(rt.store.conversation()?)),
            "fixture_line" => {
                let t = self.talk.as_ref().context("No script")?;
                let i = data["index"].as_u64().context("No turn")? as usize;
                return Ok(t.steps.get(i).cloned().unwrap_or_default());
            }
            "fixture_audio" => {
                self.talk
                    .as_ref()
                    .context("No script")?
                    .output(field("audio")?)?;
            }
            "fixture_progress" => {
                let t = self.talk.as_ref().context("No script")?;
                println!("turn {} ms {}", t.started.elapsed().as_millis(), data);
            }
            "fixture_step" => {
                let phase = field("phase")?;
                ensure!(
                    matches!(
                        phase,
                        "initial" | "capture" | "streaming" | "finished" | "page_ready" | "trigger"
                    ),
                    "Unknown phase"
                );
                self.stats.lock().unwrap()["phase"] = json!(phase);
            }
            "voice_open" => {
                let service: Speech = serde_json::from_value(data["service"].clone())?;
                ensure!(service == rt.preferences().voice, "Service mismatch");
                let opened = voice
                    .open_for(rt.clone(), service, Uuid::parse_str(field("id")?)?)
                    .await?;
                self.stats.lock().unwrap()["opened"] = json!(true);
                return Ok(opened);
            }
            "voice_stream" => {
                let response = voice.duplex_stream(rt.clone(), field("id")?).await?;
                self.stats.lock().unwrap()["socket"] = json!(true);
                return Ok(response);
            }
            "voice_offer" => {
                let response = voice.answer(rt, field("id")?, field("sdp")?).await?;
                self.stats.lock().unwrap()["rtc"] = json!(true);
                return Ok(response);
            }
            "voice_input" => {
                let kind = field("kind")?;
                ensure!(
                    matches!(
                        kind,
                        "audio"
                            | "duplex_audio"
                            | "duplex_heartbeat"
                            | "duplex_mute"
                            | "duplex_result"
                    ),
                    "Audio only"
                );
                voice.input(field("id")?, kind, field("value")?)?;
                if matches!(kind, "audio" | "duplex_audio") {
                    self.stats.lock().unwrap()["pcm_input"] = json!(true);
                }
            }
            "voice_tool" => {
                let name = field("name")?;
                ensure!(
                    matches!(
                        name,
                        "save_memory" | "recall_memory" | "pause_or_stop_agent"
                    ) || (name == "run_desktop_task"
                        && self.stats.lock().unwrap()["safari"] == true)
                        || self
                            .talk
                            .as_ref()
                            .is_some_and(|t| t.permit(name, &data["args"])),
                    "Unexpected tool"
                );
                if self.talk.is_some() && name == "run_desktop_task" {
                    println!(
                        "desktop goal {}",
                        json!(rt
                            .secrets()
                            .redactor
                            .display(data["args"]["goal"].as_str().unwrap_or_default()))
                    );
                }
                let start = std::time::Instant::now();
                let response = voice
                    .tool(
                        rt,
                        field("id")?,
                        field("callId")?,
                        name,
                        data["args"].clone(),
                    )
                    .await;
                if self.talk.is_some() {
                    let detail = match &response {
                        Ok(v)
                            if v["verified"] == true
                                && v["reviews_read"].as_u64().is_some_and(|n| n > 0) =>
                        {
                            "store"
                        }
                        Ok(v) if v["source_count"].as_u64().is_some_and(|n| n > 0) => "research",
                        Ok(v) if v["saved"] == true => "save_memory",
                        Ok(v) if v["matches"].as_array().is_some_and(|v| !v.is_empty()) => {
                            "recall_memory"
                        }
                        Ok(_) => "unconfirmed",
                        Err(_) => "failed",
                    };
                    let mut stats = self.stats.lock().unwrap();
                    stats["outcomes"]
                        .as_array_mut()
                        .unwrap()
                        .push(json!(detail));
                    println!("tool {name} {detail} {} ms", start.elapsed().as_millis());
                    if let Ok(v) = &response {
                        if detail == "store" || detail == "research" {
                            let answer = v["answer"].as_str().unwrap_or_default();
                            println!(
                                "sources {} {} reviews {} compared {} preview {}",
                                v["source_count"],
                                v["full_pages_read"],
                                v["reviews_read"],
                                v["compared"],
                                json!(answer.chars().take(500).collect::<String>())
                            );
                        }
                    }
                }
                return response;
            }
            "voice_transcript" => {
                if voice.current(field("id")?)
                    && data["final"] != false
                    && !field("text")?.is_empty()
                {
                    if let Some(t) = &self.talk {
                        if data["role"] == "agent" {
                            let mut s = self.stats.lock().unwrap();
                            s["messageCount"] = json!(s["messageCount"].as_u64().unwrap_or(0) + 1);
                            s["lastReply"] = json!(rt.secrets().redactor.display(field("text")?));
                        }
                        println!(
                            "text {} ms {} {}",
                            t.started.elapsed().as_millis(),
                            data["role"],
                            json!(rt.secrets().redactor.display(field("text")?))
                        );
                    }
                    self.stats.lock().unwrap()["transcript"] = json!(true)
                }
            }
            "voice_close" => {
                if voice.close_id(field("id")?) {
                    self.stats.lock().unwrap()["closed"] = json!(true);
                }
            }
            "voice_meter" | "resize_widget" => {}
            "fixture_stats" => {
                let stored = !rt.store.recall("lantern", &[])?.is_empty()
                    || !rt.store.recall("lanterns", &[])?.is_empty();
                let mut s = self.stats.lock().unwrap();
                s["saved"] = json!(stored);
                return Ok(s.clone());
            }
            "fixture_done" => {
                voice.close();
                let mut stats = self.stats.lock().unwrap();
                for key in [
                    "secure",
                    "worklet",
                    "getUserMedia",
                    "ready",
                    "compact",
                    "visibleEnd",
                    "visibleMute",
                    "muted",
                    "restored",
                    "played",
                    "clean",
                    "micReleased",
                    "scripts",
                    "timeout",
                    "setup",
                    "rtc_complete",
                    "rtc_connected",
                    "rtc_failed",
                    "remote",
                    "multiple_inputs",
                    "reacquiring",
                    "replaced",
                    "connecting",
                    "starting",
                    "suspended",
                    "enumerated",
                    "publishing",
                    "warmup",
                    "device_error",
                    "bad_signal",
                    "denied",
                    "other_error",
                    "blocked_code",
                    "blocked_network",
                    "blocked_audio",
                    "capture_failed",
                    "uiError",
                    "energy",
                ] {
                    stats[key] = json!(data[key] == true)
                }
                let indication = if stats["voice"] == "duplex" {
                    for key in ["quietBeforeSpeech", "indicatedReply", "listeningAgain"] {
                        stats[key] = json!(data[key] == true);
                    }
                    // Independent remote signal measurements help distinguish an
                    // unsolicited reply from a false speaking indication.
                    stats["earlyCaption"] = json!(data["earlyCaption"] == true);
                    for key in ["earlyRmsMillionths", "earlyFrames"] {
                        stats[key] = json!(data[key].as_u64().unwrap_or(0).min(1_000_000));
                    }
                    stats["quietBeforeSpeech"] == true
                        && stats["indicatedReply"] == true
                        && stats["listeningAgain"] == true
                } else {
                    true
                };
                let effect = if stats["safari"] == true {
                    stats["launches"] == 1 && stats["searchReceipt"] == true
                } else {
                    stats["saved"] == true && stats["memoryReceipt"] == true
                };
                stats["visibleReceipts"] = json!(data["visibleReceipts"].as_u64().unwrap_or(0));
                for key in [
                    "readyMs",
                    "firstToolMs",
                    "firstVoiceMs",
                    "secondToolMs",
                    "secondVoiceMs",
                ] {
                    if let Some(v) = data[key].as_u64() {
                        stats[key] = json!(v.min(120_000));
                    }
                }
                for key in ["secondPlayed", "rightAnswer"] {
                    stats[key] = json!(data[key] == true);
                }
                let turns = if stats["dialog"] == true { 2 } else { 1 };
                let follow = turns == 1
                    || (stats["secondPlayed"] == true
                        && stats["rightAnswer"] == true
                        && stats["recallReceipt"] == true);
                let pass = [
                    "secure",
                    "getUserMedia",
                    "ready",
                    "compact",
                    "visibleEnd",
                    "visibleMute",
                    "muted",
                    "restored",
                    "played",
                    "clean",
                    "micReleased",
                    "opened",
                    "energy",
                    "closed",
                    "tool",
                    "transcript",
                ]
                .iter()
                .all(|k| stats[*k] == true)
                    && indication
                    && effect
                    && stats["visibleReceipts"] == turns
                    && follow
                    && stats["uiError"] != true
                    && stats["multiple_inputs"] != true
                    && (stats["rtc"] != true || stats["rtc_complete"] == true)
                    && (stats["socket"] != true || stats["acknowledged"] == true);
                let pass = if let Some(t) = &self.talk {
                    let expected: Vec<_> = t
                        .steps
                        .iter()
                        .filter_map(|v| v["expect"].as_str().filter(|s| !s.is_empty()))
                        .collect();
                    stats["activeMs"] = data["activeMs"].clone();
                    stats["replies"] = data["replies"].clone();
                    stats["okSteps"] = data["okSteps"].clone();
                    stats["lastReply"] = Value::Null;
                    [
                        "secure",
                        "ready",
                        "compact",
                        "visibleEnd",
                        "visibleMute",
                        "muted",
                        "restored",
                        "clean",
                        "closed",
                        "micReleased",
                        "opened",
                        "energy",
                        "transcript",
                        "played",
                    ]
                    .iter()
                    .all(|k| stats[*k] == true)
                        && stats["multiple_inputs"] != true
                        && stats["uiError"] != true
                        && stats["visibleReceipts"] == expected.len()
                        && stats["okSteps"] == true
                        && stats["replies"] == t.steps.len()
                        && stats["outcomes"] == json!(expected)
                } else {
                    pass
                };
                let pass = pass && stats["failed"].is_null();
                stats["ok"] = json!(pass);
                println!("{stats}");
                app.exit(if pass { 0 } else { 1 });
            }
            _ => bail!("No other actions allowed"),
        }
        Ok(json!({}))
    }
}
#[tauri::command]
async fn control(
    app: AppHandle,
    window: tauri::WebviewWindow,
    state: tauri::State<'_, Session>,
    op: String,
    data: Value,
) -> Result<Value, String> {
    if window.label() != "widget" {
        return Err("Test window required".into());
    }
    state.handle(&app, &op, &data).await.map_err(|_| {
        if matches!(
            op.as_str(),
            "voice_open" | "voice_offer" | "voice_input" | "voice_stream" | "voice_tool"
        ) {
            if let ("voice_tool", Some(rehearsal)) = (op.as_str(), &state.talk) {
                eprintln!(
                    "Refused tool at {} ms: {} (mode {}, URL {})",
                    rehearsal.started.elapsed().as_millis(),
                    data["name"],
                    data["args"]["mode"],
                    data["args"].to_string().contains("://")
                );
            }
            state.stats.lock().unwrap()["failed"] = json!(op);
        }
        "Voice fixture stopped".into()
    })
}
fn speech(phrase: &str, clip: Option<std::path::PathBuf>) -> Result<String> {
    let dir = tempfile::tempdir()?;
    let clip = match clip {
        Some(path) => {
            ensure!(
                path.is_file() && path.metadata()?.len() <= 4_000_000,
                "Missing or oversized test clip"
            );
            path
        }
        None => {
            let path = dir.path().join("input.aiff");
            ensure!(
                Command::new("say")
                    .arg("-o")
                    .arg(&path)
                    .arg(phrase)
                    .status()?
                    .success(),
                "No synthetic speech"
            );
            path
        }
    };
    let pcm = Command::new("ffmpeg")
        .args(["-v", "error", "-protocol_whitelist", "file,pipe", "-i"])
        .arg(clip)
        .args([
            "-t", "14", "-ar", "24000", "-ac", "1", "-f", "s16le", "pipe:1",
        ])
        .output()?;
    ensure!(
        pcm.status.success() && pcm.stdout.len() > 12000,
        "No input signal"
    );
    Ok(STANDARD.encode(pcm.stdout))
}
fn fixture(safari: bool, dialog: bool, clips: Option<&std::path::Path>) -> Result<String> {
    let phrase = if safari {
        "Use your desktop task tool once. Search YouTube for lunar eclipse in Safari. Tell me when you have requested the search."
    } else if dialog {
        "Remember that my blue lanterns are on shelf seven."
    } else {
        "Please use your save memory tool now. Remember that blue lanterns are on shelf seven. Say saved when done."
    };
    let first = speech(phrase, clips.map(|p| p.join("first.wav")))?;
    let follow = if dialog {
        speech(
            "Look in my saved memory. Which shelf are the blue lanterns on?",
            clips.map(|p| p.join("second.wav")),
        )?
    } else {
        String::new()
    };
    Ok(include_str!("audio-check.js")
        .replace("SYNTHETIC_SPEECH", &first)
        .replace("FOLLOW_UP_SPEECH", &follow))
}
fn main() -> Result<()> {
    let service = match std::env::args().nth(1).as_deref() {
        Some("live") => Speech::Gemini,
        Some("duplex") => Speech::Duplex,
        Some("fish") => Speech::Fish,
        Some("realtime") => Speech::FishRealtime,
        Some("legacy") => Speech::Gemini4,
        _ => bail!("Select live, duplex, legacy or fish on a Mac with service credentials"),
    };
    let safari = std::env::args().any(|s| s == "--safari");
    ensure!(
        !safari || cfg!(target_os = "macos"),
        "Safari requires a Mac"
    );
    let mut options = std::env::args().skip(2);
    let mut clips = None;
    let mut dialog = false;
    let mut talk_dir = None;
    let mut save_replies = false;
    while let Some(option) = options.next() {
        match option.as_str() {
            "--safari" => {}
            "--dialog" => dialog = true,
            "--talk" => {
                talk_dir = Some(
                    std::path::PathBuf::from(options.next().context("Expected a test directory")?)
                        .canonicalize()?,
                )
            }
            "--save-replies" => save_replies = true,
            "--clips" => {
                clips = Some(
                    std::path::PathBuf::from(
                        options
                            .next()
                            .context("Expected a directory of approved test clips")?,
                    )
                    .canonicalize()?,
                );
                dialog = true;
            }
            _ => bail!("Unknown audio test option"),
        }
    }
    ensure!(!safari || !dialog, "Run the dialogue check separately");
    ensure!(
        !save_replies || talk_dir.is_some(),
        "Use --talk for reply review"
    );
    let talk = if let Some(folder) = talk_dir {
        ensure!(
            !safari
                && !dialog
                && matches!(
                    service,
                    Speech::Fish | Speech::FishRealtime | Speech::Gemini
                ),
            "Use a separate Fish or Gemini Live rehearsal"
        );
        Some(Talk::new(&folder, save_replies)?)
    } else {
        None
    };
    let scripted = talk.is_some();
    let init = if scripted {
        include_str!("audio-check.js")
            .replace("SYNTHETIC_SPEECH", "")
            .replace("FOLLOW_UP_SPEECH", "")
    } else {
        fixture(safari, dialog, clips.as_deref())?
    };
    let dir = tempfile::tempdir()?;
    let storage = dir.path().to_owned();
    let app = tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![control])
        .setup(move |app| {
            #[cfg(target_os = "macos")]
            app.set_activation_policy(tauri::ActivationPolicy::Accessory);
            let handle = app.handle().clone();
            let stats = Arc::new(Mutex::new(
                json!({"engine":"tauri","voice":service,"safari":safari,"dialog":dialog,"clips":clips.is_some(),"talk":scripted,"reviewAudio":save_replies,"outcomes":[]}),
            ));
            let out = stats.clone();
            let native_script = scripted && service != Speech::Fish;
            let live_text = Mutex::new(String::new());
            let start=std::time::Instant::now();
            let (shop,web) = talk.as_ref().map(|t|(t.shop,t.web)).unwrap_or_default();
            let guardian = Voice::restricted(move |name,args| {
                let allowed = matches!(name,"save_memory"|"recall_memory") ||
                    (safari && name=="run_desktop_task") || Talk::permitted(shop,web,name,args);
                if native_script {
                    let valid=reflexdesk::tools::argument(name,args).is_ok();
                    println!("request {name} allowed {allowed} valid {valid}");
                }
                allowed
            });
            let keys = Keys::load(false);
            let agent_id = if service == Speech::Fish {
                tauri::async_runtime::block_on(async {
                    let api = reflexdesk::fish::Fish {
                        http: &reflexdesk::settings::http(),
                        keys: &keys,
                    };
                    api.existing("")
                        .await?
                        .context("No existing private test agent")
                })?
            } else {
                String::new()
            };
            let rt = Arc::new(Runtime::new(
                storage,
                Arc::new(AudioDevice {
                    safari,
                    stats: stats.clone(),
                }),
                keys,
                Prefs {
                    agent_id,
                    onboarded: true,
                    voice: service,
                    embedding: false,
                    workspace: false,
                    screen: false,
                    ..Prefs::default()
                },
                Arc::new(Network),
                Arc::new(move |kind, payload| {
                    if scripted && matches!(kind,"step"|"research_start"|"desktop"|"settled"|"voice_result"|"state"|"studio_start"){
                        if kind=="step"{
                            println!("step {} {} {}",payload["message"], payload["reason"],payload["clocks"]["decision"]);
                            let reason=payload["reason"].as_str().unwrap_or("");
                            if payload["message"]=="Checked Best Buy Canada"{
                                out.lock().unwrap()["reviewed"]=json!(reason.contains("reviews read") && !reason.contains("0 reviews read"));
                            }
                            if payload["message"]=="Sources ready"{
                                out.lock().unwrap()["withSources"]=json!(!reason.starts_with('0') && reason.contains("source"));
                            }
                        }
                        let _=handle.emit_to("widget","desk",json!({"kind":kind,"payload":payload}));
                    }
                    if kind == "voice" {
                        {
                            let mut s = out.lock().unwrap();
                            // Gemini Live sends transcription deltas followed by turnComplete.
                            // Only credit a new reply after the server finishes its turn.
                            if scripted && service == Speech::Gemini {
                                let mut text = live_text.lock().unwrap();
                                match payload["type"].as_str() {
                                    Some("interrupt") => text.clear(),
                                    Some("text") if payload["role"]=="agent" => {
                                        text.push_str(payload["text"].as_str().unwrap_or_default());
                                    }
                                    Some("turn") if !text.trim().is_empty() => {
                                        s["messageCount"]=json!(s["messageCount"].as_u64().unwrap_or(0)+1);
                                        s["lastReply"]=json!(std::mem::take(&mut *text));
                                        println!("text {} ms agent {}",start.elapsed().as_millis(),s["lastReply"]);
                                    }
                                    _ => {}
                                }
                            } else if native_script && payload["type"]=="text" && payload["final"]==true {
                                if payload["role"]=="agent" {
                                    s["messageCount"]=json!(s["messageCount"].as_u64().unwrap_or(0)+1);
                                    s["lastReply"]=payload["text"].clone();
                                }
                                println!("text {} ms {} {}", start.elapsed().as_millis(),payload["role"],payload["text"]);
                            }
                            if native_script && payload["type"]=="tool" {
                                let outcome = match payload["receipt"].as_str(){
                                    Some("checked") if s["reviewed"]==true=>"store",
                                    Some("indexed")=>"search_only",
                                    Some("blocked")=>"blocked",
                                    Some("research") if s["withSources"]==true=>"research",
                                    Some("saved")=>"save_memory",
                                    Some("searched")=>"recall_memory",
                                    _=>"failed"
                                };
                                println!("tool {} {outcome} {} ms",payload["name"],start.elapsed().as_millis());
                                s["outcomes"].as_array_mut().unwrap().push(json!(outcome));
                                s["reviewed"]=json!(false);
                                s["withSources"]=json!(false);
                            }
                            match payload["type"].as_str() {
                                Some("text") => s["transcript"] = json!(true),
                                Some("tool")
                                    if payload["name"] == "save_memory"
                                        && payload["ok"] == true =>
                                {
                                    s["tool"] = json!(true);
                                    s["memoryReceipt"] = json!(payload["receipt"] == "saved")
                                }
                                Some("tool") if payload["name"]=="recall_memory" && payload["ok"]==true =>{
                                    s["recallReceipt"]=json!(payload["receipt"]=="searched")
                                }
                                Some("tool")
                                    if safari
                                        && payload["name"] == "run_desktop_task"
                                        && payload["ok"] == true =>
                                {
                                    s["tool"] = json!(true);
                                    // This fixture never reads Safari. A URL assertion belongs
                                    // to the independent foreground observer.
                                    s["searchReceipt"] = json!(payload["receipt"] == "unconfirmed");
                                }
                                Some("duplex_ended") => {
                                    s["acknowledged"] = json!(payload["acknowledged"] == true)
                                }
                                Some("audio") => s["audio"] = json!(true),
                                Some("ended") => s["early_end"] = json!(true),
                                _ => {}
                            }
                        }
                        let _ = handle.emit_to(
                            "widget",
                            "desk",
                            json!({"kind":kind,"payload":payload}),
                        );
                    }
                }),
            )?);
            if safari {
                *rt.mode.lock().unwrap() = Mode::Drive;
            }
            if scripted{
                *rt.mode.lock().unwrap()=Mode::Yolo;
                if talk.as_ref().is_some_and(|t|t.shop){rt.attach_catalog(app.handle().clone());}
            }
            app.manage(Session {
                talk,
                rt,
                stats,
                owner: guardian,
            });
            let window = WebviewWindowBuilder::new(
                app,
                "widget",
                WebviewUrl::App("index.html?surface=widget".into()),
            )
            .inner_size(472., 188.)
            .visible(false)
            .focused(false)
            .decorations(false)
            .content_protected(true)
            .background_throttling(tauri::utils::config::BackgroundThrottlingPolicy::Disabled)
            .initialization_script(&init)
            .on_permission_request(|_, kind| {
                if kind == PermissionKind::Autoplay {
                    PermissionResponse::Allow
                } else {
                    PermissionResponse::Deny
                }
            })
            .build()?;
            if window.is_visible()? {
                return Err("Fixture window must stay hidden".into());
            }
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                std::thread::sleep(Duration::from_secs(if scripted{275}else if dialog{90}else{62}));
                let session = handle.state::<Session>();
                session.owner.close();
                let mut s = session.stats.lock().unwrap();
                s["timeout"] = json!(true);
                println!("{s}");
                handle.exit(1);
            });
            Ok(())
        })
        .build(tauri::generate_context!())?;
    app.run(|_, _| {});
    Ok(())
}
