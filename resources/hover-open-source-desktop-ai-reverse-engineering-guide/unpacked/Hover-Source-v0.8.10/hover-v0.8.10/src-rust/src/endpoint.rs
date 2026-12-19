//! Pure request codecs for interchangeable model servers. A request has exactly one
//! destination, message format and credential. Protocol failures are never retried.
use crate::settings::{api_base, request, valid_model, Keys, Prefs, Protocol, Vessel};
use anyhow::{bail, ensure, Context, Result};
use reqwest::{Client, RequestBuilder};
use serde_json::{json, Value};
use std::{collections::BTreeSet, sync::LazyLock, time::Duration};

static LOOPBACK: LazyLock<Client> = LazyLock::new(|| {
    Client::builder()
        .no_proxy()
        .resolve_to_addrs(
            "localhost",
            &[
                std::net::SocketAddr::from(([127, 0, 0, 1], 0)),
                std::net::SocketAddr::from((std::net::Ipv6Addr::LOCALHOST, 0)),
            ],
        )
        .redirect(reqwest::redirect::Policy::none())
        .connect_timeout(Duration::from_secs(3))
        .timeout(Duration::from_secs(120))
        .pool_idle_timeout(Duration::from_secs(90))
        .http1_only()
        .tcp_nodelay(true)
        .build()
        .expect("Loopback client")
});

pub struct Target<'a> {
    base: String,
    protocol: Protocol,
    model: &'a str,
    key: Option<&'a str>,
    local: bool,
    json_mode: bool,
}
impl<'a> Target<'a> {
    pub fn new(p: &'a Prefs, k: &'a Keys) -> Result<Self> {
        p.validate()?;
        let (base, model, protocol, key, json_mode) = match p.vessel {
            Vessel::Openai => (
                "https://api.openai.com/v1".into(),
                &p.openai_model,
                Protocol::Responses,
                Some(k.need("openai")?),
                true,
            ),
            Vessel::Anthropic => (
                "https://api.anthropic.com/v1".into(),
                &p.anthropic_model,
                Protocol::Messages,
                Some(k.need("anthropic")?),
                false,
            ),
            Vessel::Local => (
                api_base(&p.local_url, true, p.local_protocol)?,
                &p.local_model,
                p.local_protocol,
                None,
                p.local_json,
            ),
            Vessel::Compatible => {
                let base = api_base(&p.compatible_url, false, p.compatible_protocol)?;
                let key = k.compatible_key(&base);
                (
                    base,
                    &p.compatible_model,
                    p.compatible_protocol,
                    key,
                    p.compatible_json,
                )
            }
            _ => bail!("This provider uses a native connection"),
        };
        Ok(Self {
            base,
            model,
            protocol,
            key,
            local: p.vessel == Vessel::Local,
            json_mode,
        })
    }
    fn client<'b>(&self, http: &'b Client) -> &'b Client {
        if self.local {
            &LOOPBACK
        } else {
            http
        }
    }
    fn authorize(&self, mut req: RequestBuilder) -> RequestBuilder {
        if self.protocol == Protocol::Messages {
            req = req.header("anthropic-version", "2023-06-01");
            if let Some(key) = self.key {
                req = req.header("x-api-key", key);
            }
        } else if let Some(key) = self.key {
            req = req.bearer_auth(key);
        }
        req
    }
    pub async fn models(&self, http: &Client, k: &Keys) -> Result<Vec<String>> {
        let path = match self.protocol {
            Protocol::Ollama => "api/tags",
            _ => "models",
        };
        let req = self.authorize(self.client(http).get(format!("{}/{path}", self.base)));
        let data = request(req.timeout(Duration::from_secs(12)), "Model directory").await?;
        let items = data["data"]
            .as_array()
            .or_else(|| data["models"].as_array())
            .or_else(|| data.as_array())
            .context("This server has no model directory. Enter a model ID.")?;
        let names: BTreeSet<_> = items
            .iter()
            .filter_map(|item| {
                item["id"]
                    .as_str()
                    .or_else(|| item["name"].as_str())
                    .or_else(|| item["model"].as_str())
                    .or_else(|| item.as_str())
            })
            .filter(|s| valid_model(s) && !k.redactor.secret(s))
            .take(2000)
            .map(str::to_owned)
            .collect();
        ensure!(
            !names.is_empty(),
            "No models listed. Install a model or enter its ID."
        );
        Ok(names.into_iter().collect())
    }
    pub async fn generate(
        &self,
        http: &Client,
        text: &str,
        image: Option<&str>,
        structured: bool,
    ) -> Result<String> {
        let build = |image: Option<&str>| {
            let (path, mut body) = self.encode(text, image, structured);
            if self.local && structured {
                if self.protocol == Protocol::Ollama {
                    body["options"]["temperature"] = json!(0);
                } else {
                    body["temperature"] = json!(0);
                }
            }
            (path, body)
        };
        let (path, body) = build(image);
        match self.post(http, path, body).await {
            // A text-only model rejects a request that carries a screenshot.
            // The window's text description is still in the prompt, so ask
            // again without the picture instead of failing the step.
            Err(error) if image.is_some() && error.to_string().contains(" 400 ") => {
                crate::trace::fallback(
                    "model",
                    "this model rejected the screenshot, asked again with text only",
                );
                let (path, body) = build(None);
                self.post(http, path, body).await
            }
            other => other,
        }
    }
    pub(crate) async fn button_plan(&self, http: &Client, prompt: &str) -> Result<String> {
        ensure!(self.local, "Local planner required");
        let (path, mut body) = self.encode(prompt, None, true);
        let schema = json!({"type":"object","additionalProperties":false,"properties":{
            "steps":{"type":"array","maxItems":10,"items":{"type":"object","additionalProperties":false,
            "properties":{"goal":{"type":"string"}},"required":["goal"]}}},"required":["steps"]});
        if self.json_mode {
            match self.protocol {
                Protocol::Chat => {
                    body["response_format"] =
                        json!({"type":"json_schema","json_schema":{"name":"plan","schema":schema}})
                }
                Protocol::Responses => {
                    body["text"] =
                        json!({"format":{"type":"json_schema","name":"plan","schema":schema}})
                }
                Protocol::Ollama => body["format"] = schema,
                Protocol::Messages => {}
            }
        }
        if self.protocol != Protocol::Ollama {
            body["temperature"] = json!(0);
        }
        self.post(http, path, body).await
    }
    async fn post(&self, http: &Client, path: &str, body: Value) -> Result<String> {
        let req = self.authorize(self.client(http).post(format!("{}/{path}", self.base)));
        let data = request(
            req.json(&body),
            if self.local {
                "Local model"
            } else if self.base == "https://api.anthropic.com/v1" {
                "Anthropic API"
            } else {
                self.protocol.label()
            },
        )
        .await?;
        self.protocol.decode(&data)
    }
    fn encode(&self, text: &str, image: Option<&str>, structured: bool) -> (&'static str, Value) {
        let model = self.model;
        let json_mode = structured && self.json_mode;
        let suppress_thinking = self.local && model.to_lowercase().starts_with("qwen3");
        let uri = |s: &str| format!("data:image/jpeg;base64,{s}");
        match self.protocol {
            Protocol::Chat => {
                let content = if let Some(jpeg) = image {
                    // The thinking switch is part of the text, so keep it with an image too.
                    let text = if suppress_thinking {
                        format!("{text}\n/no_think")
                    } else {
                        text.to_owned()
                    };
                    json!([{"type":"text","text":text},{"type":"image_url","image_url":{"url":uri(jpeg)}}])
                } else if suppress_thinking {
                    json!(format!("{text}\n/no_think"))
                } else {
                    json!(text)
                };
                let mut body = json!({"model":model,"messages":[{"role":"user","content":content}],"max_tokens":1400});
                if json_mode {
                    body["response_format"] = json!({"type":"json_object"})
                }
                ("chat/completions", body)
            }
            Protocol::Responses => {
                let mut content = vec![json!({"type":"input_text","text":text})];
                if let Some(jpeg) = image {
                    content.push(json!({"type":"input_image","image_url":uri(jpeg)}))
                }
                let mut body = json!({"model":model,"input":[{"role":"user","content":content}],"store":false,"max_output_tokens":2400});
                if json_mode {
                    body["text"] = json!({"format":{"type":"json_object"}})
                }
                ("responses", body)
            }
            Protocol::Messages => {
                let mut parts = vec![json!({"type":"text","text":text})];
                if let Some(jpeg) = image {
                    parts.push(json!({"type":"image","source":{"type":"base64","media_type":"image/jpeg","data":jpeg}}))
                }
                (
                    "messages",
                    json!({"model":model,"max_tokens":2000,"messages":[{"role":"user","content":parts}]}),
                )
            }
            Protocol::Ollama => {
                let mut message = json!({"role":"user","content":text});
                if let Some(jpeg) = image {
                    message["images"] = json!([jpeg]);
                }
                let mut body = json!({"model":model,"stream":false,"messages":[message],"options":{"num_predict":1400,"temperature":0.1}});
                if json_mode {
                    body["format"] = json!("json")
                }
                if suppress_thinking {
                    body["think"] = json!(false)
                }
                ("api/chat", body)
            }
        }
    }
}
fn text_parts(data: &Value, kind: &str) -> Result<String> {
    let items = data.as_array().context("Missing text content")?;
    ensure!(
        !items.iter().any(|p| matches!(
            p["type"].as_str(),
            Some(
                "refusal"
                    | "tool_use"
                    | "tool_call"
                    | "server_tool_use"
                    | "function_call"
                    | "tool_result"
            )
        )),
        "The model did not return a plain answer"
    );
    Ok(items
        .iter()
        .filter(|p| p["type"] == kind)
        .filter_map(|p| p["text"].as_str())
        .collect())
}
impl Protocol {
    fn label(self) -> &'static str {
        match self {
            Self::Chat => "Chat completions",
            Self::Messages => "Messages API",
            Self::Responses => "Responses API",
            Self::Ollama => "Ollama",
        }
    }
    fn decode(self, data: &Value) -> Result<String> {
        ensure!(data["error"].is_null(), "Model server returned an error");
        let text = match self {
            Self::Messages => {
                ensure!(
                    (data["role"].is_null() || data["role"] == "assistant")
                        && (data["stop_reason"].is_null()
                            || matches!(
                                data["stop_reason"].as_str(),
                                Some("end_turn" | "stop_sequence" | "stop")
                            )),
                    "The model stopped before answering"
                );
                text_parts(&data["content"], "text")?
            }
            Self::Responses => {
                ensure!(
                    (data["status"].is_null() || data["status"] == "completed")
                        && data["incomplete_details"].is_null(),
                    "Incomplete model response"
                );
                let mut out = String::new();
                if let Some(items) = data["output"].as_array() {
                    for item in items {
                        match item["type"].as_str() {
                            Some("message") if item["role"] == "assistant" => {
                                ensure!(
                                    item["status"].is_null() || item["status"] == "completed",
                                    "Incomplete assistant message"
                                );
                                out += &text_parts(&item["content"], "output_text")?
                            }
                            Some("reasoning") => {}
                            _ => bail!("Unexpected response type"),
                        }
                    }
                } else if let Some(t) = data["output_text"].as_str() {
                    out.push_str(t);
                }
                out
            }
            Self::Chat | Self::Ollama => {
                let message = if self == Self::Chat {
                    let first = &data["choices"][0];
                    ensure!(
                        first["finish_reason"] != "length",
                        "The model ran out of output room before answering. Reasoning models need a larger budget: choose a faster model for desktop steps."
                    );
                    ensure!(
                        first["finish_reason"].is_null()
                            || matches!(
                                first["finish_reason"].as_str(),
                                Some("stop" | "end_turn" | "eos" | "eos_token")
                            ),
                        "The model stopped before answering"
                    );
                    &first["message"]
                } else {
                    ensure!(
                        (data["done"].is_null() || data["done"] == true)
                            && (data["done_reason"].is_null() || data["done_reason"] == "stop"),
                        "Incomplete local response"
                    );
                    &data["message"]
                };
                ensure!(
                    (message["role"].is_null() || message["role"] == "assistant")
                        && message["refusal"].is_null()
                        && message["function_call"].is_null()
                        && (message["tool_calls"].is_null()
                            || message["tool_calls"]
                                .as_array()
                                .is_some_and(|a| a.is_empty())),
                    "Expected a plain assistant reply"
                );
                if let Some(s) = message["content"].as_str() {
                    s.to_owned()
                } else {
                    text_parts(&message["content"], "text")?
                }
            }
        };
        ensure!(!text.trim().is_empty(), "No usable model response");
        Ok(text)
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    const WIRES: [Protocol; 4] = [
        Protocol::Chat,
        Protocol::Responses,
        Protocol::Messages,
        Protocol::Ollama,
    ];
    #[test]
    fn request_shape_tracks_modality_and_wire_format() {
        for protocol in WIRES {
            for structured in [false, true] {
                for attach in [false, true] {
                    let p = Prefs {
                        vessel: Vessel::Local,
                        local_protocol: protocol,
                        ..Default::default()
                    };
                    let keys = Keys::default();
                    let target = Target::new(&p, &keys).unwrap();
                    let (path, body) = target.encode(
                        "JSON question",
                        attach.then_some("fixture_image"),
                        structured,
                    );
                    assert!(body.to_string().contains("JSON question"));
                    assert_eq!(body.to_string().contains("fixture_image"), attach);
                    assert!(body.get("tools").is_none());
                    match protocol {
                        Protocol::Chat => {
                            assert_eq!(path, "chat/completions");
                            assert_eq!(body["response_format"].is_object(), structured);
                        }
                        Protocol::Messages => {
                            assert_eq!(path, "messages");
                            assert_eq!(body["messages"][0]["content"][0]["type"], "text");
                        }
                        Protocol::Responses => {
                            assert_eq!(path, "responses");
                            assert_eq!(body["store"], false);
                            assert_eq!(body["text"].is_object(), structured);
                        }
                        Protocol::Ollama => {
                            assert_eq!(path, "api/chat");
                            assert_eq!(body["stream"], false);
                            assert_eq!(body["format"] == "json", structured);
                        }
                    }
                }
            }
        }
    }
    #[test]
    fn partial_refused_and_tool_responses_cannot_turn_into_actions() {
        let chat = json!({"choices":[{"message":{"content":"safe"},"finish_reason":"stop"}]});
        assert_eq!(Protocol::Chat.decode(&chat).unwrap(), "safe");
        for payload in [
            json!({"choices":[{"message":{"content":"safe","role":"user"}}]}),
            json!({"choices":[{"message":{"content":"safe"},"finish_reason":"cancelled"}]}),
            json!({"choices":[{"message":{"content":"safe","tool_calls":[{}]}}]}),
            json!({"choices":[{"message":{"content":"safe","refusal":"no"}}]}),
            json!({"choices":[{"message":{"content":"safe"},"finish_reason":"length"}]}),
            json!({"error":{"message":"private"},"choices":[{"message":{"content":"safe"}}]}),
        ] {
            assert!(Protocol::Chat.decode(&payload).is_err());
        }
        assert!(Protocol::Responses.decode(&json!({"status":"completed","output":[{"type":"message","status":"incomplete","role":"assistant","content":[{"type":"output_text","text":"safe"}]}]})).is_err());
        assert!(Protocol::Messages
            .decode(&json!({"stop_reason":"pause_turn","content":[{"type":"text","text":"safe"}]}))
            .is_err());
        assert!(Protocol::Responses
            .decode(&json!({"status":"incomplete","output_text":"safe"}))
            .is_err());
        assert!(Protocol::Ollama
            .decode(&json!({"done":false,"message":{"content":"safe"}}))
            .is_err());
        assert!(Protocol::Messages
            .decode(&json!({"stop_reason":"tool_use","content":[{"type":"text","text":"safe"}]}))
            .is_err());
        assert_eq!(Protocol::Messages.decode(&json!({"content":[{"type":"thinking","text":"internal"},{"type":"text","text":"safe"}]})).unwrap(),"safe");
        assert_eq!(Protocol::Responses.decode(&json!({"output":[{"type":"reasoning"},{"type":"message","role":"assistant","content":[{"type":"output_text","text":"safe"}]}]})).unwrap(),"safe");
        for wire in WIRES {
            for invalid in [
                Value::Null,
                json!({}),
                json!({"message":{"content":""}}),
                json!({"error":true}),
            ] {
                assert!(wire.decode(&invalid).is_err());
            }
        }
    }
    #[test]
    fn wire_credentials_are_exclusive_and_never_become_url_parameters() {
        let client = crate::settings::http();
        for protocol in WIRES {
            let target = Target {
                base: "https://provider.example/v1".into(),
                model: "test",
                key: Some("fixture"),
                protocol,
                local: false,
                json_mode: false,
            };
            let req = target.authorize(client.get(&target.base)).build().unwrap();
            assert!(req.url().query().is_none());
            assert_eq!(
                req.headers().contains_key("authorization"),
                protocol != Protocol::Messages
            );
            assert_eq!(
                req.headers().contains_key("x-api-key"),
                protocol == Protocol::Messages
            );
            let target = Target {
                key: None,
                local: true,
                ..target
            };
            let req = target
                .authorize(client.get("http://localhost:1980/v1"))
                .build()
                .unwrap();
            assert!(
                !req.headers().contains_key("authorization")
                    && !req.headers().contains_key("x-api-key")
            );
        }
    }
}
