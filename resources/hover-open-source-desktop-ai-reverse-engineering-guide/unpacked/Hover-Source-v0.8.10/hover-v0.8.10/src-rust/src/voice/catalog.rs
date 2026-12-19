//! Fetch only public, prebuilt conversational voices. Replicated and designed
//! voices belong to a different API and must never appear here.
use super::Voice;
use crate::{
    engine::Runtime,
    model::short,
    settings::{request, Keys, Speech},
};
use anyhow::{ensure, Context, Result};
use base64::{engine::general_purpose::STANDARD, Engine};
use futures_util::{SinkExt, StreamExt};
use serde_json::{json, Value};
use std::collections::HashSet;
use std::{collections::BTreeMap, time::Duration};
use tokio_tungstenite::tungstenite::Message;
use tokio_util::sync::CancellationToken;
use uuid::Uuid;

pub(crate) fn locale(s: &str) -> bool {
    let mut parts = s.split('-');
    let alpha = |s: &str| s.bytes().all(|c| c.is_ascii_alphabetic());
    parts
        .next()
        .is_some_and(|v| (2..=3).contains(&v.len()) && alpha(v))
        && parts.next().is_some_and(|v| {
            (v.len() == 2 && alpha(v)) || (v.len() == 3 && v.bytes().all(|c| c.is_ascii_digit()))
        })
        && parts.next().is_none()
}
fn page(data: &Value, all: &mut BTreeMap<String, Value>) -> Result<Option<String>> {
    let rows = data["voices"]
        .as_array()
        .context("Google voice list unavailable")?;
    ensure!(rows.len() <= 1000, "Voice page too large");
    let before = all.len();
    for row in rows {
        if row["type"] != "prebuilt" {
            continue;
        }
        let (Some(id), Some(language)) = (row["id"].as_str(), row["language_code"].as_str()) else {
            continue;
        };
        if id.is_empty()
            || id.len() > 130
            || !id
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_'))
            || !locale(language)
        {
            continue;
        }
        let prop = |field: &str, n| short(row[field].as_str().unwrap_or("").trim(), n);
        all.insert(
            id.to_string(),
            json!({
                "id":id, "name":prop("display_name",90), "locale":language,
                "accent":prop("accent",85),"description":prop("description",240),
                "gender":prop("gender",24), "pitch":prop("pitch",32)
            }),
        );
    }
    let token = data["next_page_token"].as_str().unwrap_or("");
    ensure!(
        token.len() <= 4096 && (token.is_empty() || all.len() > before),
        "Invalid voice listing"
    );
    Ok((!token.is_empty()).then(|| token.to_string()))
}
impl Voice {
    pub async fn voices(&self, rt: &Runtime) -> Result<Value> {
        let _guard = rt.session()?;
        rt.preferences().require_network()?;
        let keys = rt.secrets();
        let key = keys.need("google")?;
        let mut all = BTreeMap::new();
        let mut cursor = None::<String>;
        for _ in 0..10 {
            let mut req = rt
                .http
                .get("https://generativelanguage.googleapis.com/v1beta/voices")
                .header("x-goog-api-key", key)
                .query(&[("type", "prebuilt"), ("pageSize", "1000")])
                .timeout(Duration::from_secs(9));
            if let Some(token) = cursor.as_deref() {
                req = req.query(&[("pageToken", token)]);
            }
            let data = request(req, "Google voices").await?;
            cursor = page(&data, &mut all)?;
            if cursor.is_none() {
                ensure!(!all.is_empty(), "No preset voices available");
                self.library.lock().unwrap().choices = all
                    .values()
                    .map(|v| {
                        (
                            v["id"].as_str().unwrap().to_owned(),
                            v["locale"].as_str().unwrap().to_owned(),
                        )
                    })
                    .collect();
                return Ok(json!({"voices":all.into_values().collect::<Vec<_>>() }));
            }
        }
        anyhow::bail!("Too many voice pages")
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn public_voices_only_and_no_paging_data_in_results() {
        let mut list = BTreeMap::new();
        let data = json!({"next_page_token":"second","voices":[
            {"type":"prebuilt","id":"en-ca-1","display_name":"Clear","language_code":"en-CA","sample_url":"private"},
            {"type":"replicated","id":"personal","language_code":"en-US"},
            {"type":"prebuilt","id":"bad/../id","language_code":"en-US"},
            {"type":"prebuilt","id":"incomplete"},
            {"type":"prebuilt","id":"bad","language_code":"en?x"}
        ]});
        assert_eq!(page(&data, &mut list).unwrap(), Some("second".to_string()));
        assert_eq!(list.len(), 1);
        let voice = &list["en-ca-1"];
        assert_eq!(voice["name"], "Clear");
        assert!(voice.get("sample_url").is_none());
        assert!(page(&data, &mut list).is_err());
        for s in ["en-GB", "yue-HK", "es-419", "ar-001"] {
            assert!(locale(s))
        }
        for s in ["xx", "Ab-", "a-US", "yue-HK-GB", "en-9", "X1-CC", "en-US\n"] {
            assert!(!locale(s))
        }
    }
}
#[derive(Default)]
pub(super) struct Library {
    choices: HashSet<(String, String)>,
    current: Option<(Uuid, CancellationToken)>,
}
impl Library {
    pub(super) fn stop(&mut self, id: Option<Uuid>) {
        if self
            .current
            .as_ref()
            .is_some_and(|(live, _)| id.is_none_or(|value| value == *live))
        {
            if let Some((_, token)) = self.current.take() {
                token.cancel()
            }
        }
    }
    fn begin(&mut self, id: Uuid, preset: &str, region: &str) -> Result<CancellationToken> {
        ensure!(
            self.choices
                .contains(&(preset.to_owned(), region.to_owned())),
            "Choose a preset from the voice library"
        );
        self.stop(None);
        let cancel = CancellationToken::new();
        self.current = Some((id, cancel.clone()));
        Ok(cancel)
    }
}
impl Voice {
    pub fn cancel_audition(&self, id: Uuid) {
        self.library.lock().unwrap().stop(Some(id));
    }
    pub async fn audition(
        &self,
        rt: &Runtime,
        id: Uuid,
        which: Speech,
        preset: &str,
        region: &str,
    ) -> Result<Value> {
        let _guard = rt.session()?;
        rt.preferences().require_network()?;
        ensure!(
            matches!(which, Speech::Gemini | Speech::Gemini4),
            "This service has no voice previews"
        );
        let cancel = {
            let call = self.call.lock().unwrap();
            ensure!(call.is_none(), "End your call before previewing a voice");
            self.library.lock().unwrap().begin(id, preset, region)?
        };
        let keys = rt.secrets();
        let result = tokio::select! {biased;
            _=cancel.cancelled()=>Err(anyhow::anyhow!("Voice preview stopped")),
            sample=tokio::time::timeout(Duration::from_secs(12),rt.interruptible(preview(&keys,which,preset,region)))=>sample.unwrap_or_else(|_|Err(anyhow::anyhow!("Voice preview timed out")))
        };
        self.cancel_audition(id);
        result
    }
}
fn preview_config(which: Speech, preset: &str, region: &str) -> Value {
    let setup = super::setup(preset, region, which, None);
    json!({"setup":{
        "model":setup["setup"]["model"],
        "generationConfig":setup["setup"]["generationConfig"]
    }})
}
// A preview is one fixed greeting with no tools, microphone, file, history,
// resumption token or screen data. Only decoded PCM is returned to the UI.
async fn preview(keys: &Keys, which: Speech, preset: &str, region: &str) -> Result<Value> {
    let mut ws = super::handshake(keys, preview_config(which, preset, region)).await?;
    let direction=format!("Say only a short, warm greeting in the language of locale {region}, equivalent to 'Hello. What would you like to do today?'");
    let text = json!({"realtimeInput":{"text":direction}});
    ws.send(Message::Text(text.to_string().into())).await?;
    let mut pcm = Vec::new();
    while let Some(next) = ws.next().await {
        let message = next?;
        if message.is_close() {
            break;
        }
        if !message.is_binary() && !message.is_text() {
            continue;
        }
        ensure!(
            message.len() <= 1024 * 1024,
            "Voice preview packet too large"
        );
        let data: Value = serde_json::from_slice(&message.into_data())?;
        ensure!(
            data.get("error").is_none() && data.get("toolCall").is_none(),
            "Preview unavailable"
        );
        let sc = &data["serverContent"];
        for part in sc["modelTurn"]["parts"].as_array().into_iter().flatten() {
            let Some(bytes) = part["inlineData"]["data"].as_str() else {
                continue;
            };
            ensure!(
                part["inlineData"]["mimeType"]
                    .as_str()
                    .is_some_and(|t| t.starts_with("audio/pcm")),
                "Unexpected media type"
            );
            let next = STANDARD.decode(bytes)?;
            ensure!(
                next.len().is_multiple_of(2) && pcm.len() + next.len() <= 8 * 48000,
                "Invalid preview duration"
            );
            pcm.extend(next);
        }
        if sc["turnComplete"] == true || sc["generationComplete"] == true {
            break;
        }
    }
    let _ = tokio::time::timeout(Duration::from_millis(250), ws.close(None)).await;
    ensure!(!pcm.is_empty(), "No audio returned for this voice");
    Ok(json!({"pcm":STANDARD.encode(pcm)}))
}

#[cfg(test)]
mod samples {
    use super::*;
    #[test]
    fn preview_is_only_a_public_preset_with_no_tools_or_capture() {
        let setup = preview_config(Speech::Gemini, "aoede", "en-US");
        assert_eq!(setup["setup"].as_object().unwrap().len(), 2);
        assert_eq!(
            setup["setup"]["generationConfig"]["speechConfig"]["languageCode"],
            "en-US"
        );
        assert_eq!(setup["setup"]["model"], "models/gemini-live-1");
        let mut library = Library::default();
        let a = Uuid::new_v4();
        let b = Uuid::new_v4();
        assert!(library.begin(a, "voice_secret", "en-US").is_err());
        library.choices.insert(("aoede".into(), "en-US".into()));
        assert!(library.begin(a, "aoede", "en-GB").is_err());
        let first = library.begin(a, "aoede", "en-US").unwrap();
        let second = library.begin(b, "aoede", "en-US").unwrap();
        library.stop(Some(a));
        assert!(first.is_cancelled() && !second.is_cancelled());
        library.stop(None);
        assert!(second.is_cancelled());
    }
}
