use crate::settings::{request, Keys, Prefs};
use anyhow::{bail, ensure, Context, Result};
use reqwest::{Client, Method};
use serde_json::{json, Value};
use std::{
    collections::HashMap,
    sync::{LazyLock, Mutex},
    time::{Duration, Instant},
};

static VERIFIED_AGENTS: LazyLock<Mutex<HashMap<(String, String), Instant>>> =
    LazyLock::new(|| Mutex::new(HashMap::new()));

pub fn clear_agent_cache() {
    if let Ok(mut g) = VERIFIED_AGENTS.lock() {
        g.clear();
    }
}
fn is_verified_agent_cached(id: &str, key: &str) -> bool {
    let sig = crate::model::signature(key);
    VERIFIED_AGENTS.lock().ok().is_some_and(|g| {
        g.get(&(id.to_owned(), sig))
            .is_some_and(|at| at.elapsed() < Duration::from_secs(300))
    })
}
fn cache_verified_agent(id: &str, key: &str) {
    let sig = crate::model::signature(key);
    if let Ok(mut g) = VERIFIED_AGENTS.lock() {
        g.insert((id.to_owned(), sig), Instant::now());
    }
}

const API: &str = "https://api.fish.audio/v1/agent";
#[cfg(feature = "desktop")]
const VOICES_API: &str = "https://api.fish.audio/model";
#[cfg(feature = "desktop")]
const OFFICIAL_VOICES: &str = "d8b0991f96b44e489422ca2ddf0bd31d";

pub(crate) fn voice_model_id(id: &str) -> bool {
    id.len() == 32 && id.bytes().all(|b| b.is_ascii_hexdigit())
}

pub(crate) fn voice_request(text: &str) -> Option<&str> {
    static REQUEST: LazyLock<regex::Regex> = LazyLock::new(|| {
        regex::Regex::new(concat!(
            r"(?i)^(?:(?:okay|please|(?:can|could|would) you)[, ]+)*(?:",
            r"(?:switch|change|set) (?:your |the )?(?:fish(?: audio)?(?:['’]s)? )?(?:speaking |output )?voices?(?: (?:back )?to (.{1,140}?))?|",
            r"(?:switch(?: back)? to|use|go back to) (my (?:cloned? voice|clone|own voice|voice)|(?:the|your) cloned? voice|(?:the|my) voice (?:that )?i(?:'ve| have)? cloned|(?:the |your )?(?:account default|default voice|original voice)))",
            r"(?: as (?:your|the) default(?: voice)?)?(?: locally| in Hover| through Fish Audio)?[.!?]*$"
        ))
        .unwrap()
    });
    let matched = REQUEST.captures(text.trim())?;
    Some(
        matched
            .get(1)
            .or_else(|| matched.get(2))
            .map_or("", |m| m.as_str()),
    )
}

#[cfg(feature = "desktop")]
pub(crate) fn default_voice_request(query: &str) -> bool {
    let lower = query.to_ascii_lowercase();
    let lower = lower
        .strip_prefix("the ")
        .or_else(|| lower.strip_prefix("your "))
        .unwrap_or(&lower);
    matches!(
        lower,
        "account default" | "default" | "default voice" | "original voice"
    )
}

#[cfg(feature = "desktop")]
pub(crate) fn select_voice(catalog: &Value, query: &str) -> Result<String> {
    let query = query.trim();
    if default_voice_request(query) {
        return Ok(String::new());
    }
    if voice_model_id(query) {
        return Ok(query.to_ascii_lowercase());
    }
    let owned = catalog["mine"]
        .as_array()
        .context("Your Fish voices are unavailable")?;
    let normalized = |text: &str| {
        text.split(|character: char| !character.is_alphanumeric())
            .filter(|word| !word.is_empty())
            .collect::<Vec<_>>()
            .join(" ")
            .to_lowercase()
    };
    let query = normalized(query);
    if matches!(
        query.as_str(),
        "my voice"
            | "my own voice"
            | "my clone"
            | "my clone voice"
            | "my cloned voice"
            | "the clone voice"
            | "the cloned voice"
            | "your clone voice"
            | "your cloned voice"
    ) {
        ensure!(
            catalog["owned_available"] == true && owned.len() == 1,
            "Say the name of the Fish voice you want to use"
        );
        return Ok(owned[0]["id"]
            .as_str()
            .context("Clone ID unavailable")?
            .to_owned());
    }
    let mut matches = owned
        .iter()
        .chain(catalog["stock"].as_array().into_iter().flatten())
        .filter(|voice| {
            voice["name"]
                .as_str()
                .is_some_and(|name| normalized(name) == query)
        })
        .filter_map(|voice| voice["id"].as_str());
    let id = matches
        .next()
        .context("Choose a Fish voice by its exact name or voice ID")?;
    ensure!(
        matches.all(|other| other == id),
        "More than one Fish voice has that name. Choose a voice in the menu."
    );
    Ok(id.to_owned())
}

#[cfg(all(test, feature = "desktop"))]
#[test]
fn a_spoken_clone_request_requires_one_owned_voice() {
    assert_eq!(
        voice_request("Switch to my clone voice."),
        Some("my clone voice")
    );
    assert_eq!(
        voice_request("Use my cloned voice as the default voice."),
        Some("my cloned voice")
    );
    assert_eq!(
        voice_request("Can you change your voice to Calm, Reflective Voice?"),
        Some("Calm, Reflective Voice")
    );
    assert_eq!(voice_request("Switch to Chrome."), None);
    assert_eq!(voice_request("How do I switch to my cloned voice?"), None);
    assert_eq!(voice_request("Switch voices."), Some(""));
    assert_eq!(
        voice_request("Switch Fish's voice back to account default."),
        Some("account default")
    );
    assert_eq!(
        voice_request("Go back to the original voice."),
        Some("the original voice")
    );
    assert_eq!(
        select_voice(&Value::Null, "the original voice").unwrap(),
        ""
    );
    let mut catalog = json!({"owned_available":true,"mine":[
        {"id":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","name":"Calm Voice"}
    ],"stock":[{"id":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","name":"Clear Voice"}]});
    assert_eq!(
        select_voice(&catalog, "my cloned voice").unwrap(),
        "a".repeat(32)
    );
    assert_eq!(
        select_voice(&catalog, "my clone voice").unwrap(),
        "a".repeat(32)
    );
    assert_eq!(
        select_voice(&catalog, "calm, voice").unwrap(),
        "a".repeat(32)
    );
    assert_eq!(
        select_voice(&catalog, "clear voice").unwrap(),
        "b".repeat(32)
    );
    catalog["mine"]
        .as_array_mut()
        .unwrap()
        .push(json!({"id":"cccccccccccccccccccccccccccccccc","name":"Second Clone"}));
    assert!(select_voice(&catalog, "my cloned voice").is_err());
    assert_eq!(
        select_voice(&catalog, "Second Clone").unwrap(),
        "c".repeat(32)
    );
}

#[cfg(any(feature = "desktop", test))]
fn voice_choices(data: &Value) -> Result<Vec<Value>> {
    let items = data["items"]
        .as_array()
        .context("Fish voice list unavailable")?;
    let mut seen = std::collections::HashSet::new();
    Ok(items
        .iter()
        .filter_map(|voice| {
            if voice["type"] != "tts"
                || voice["state"] != "trained"
                || voice["dmca_taken_down"] == true
            {
                return None;
            }
            let id = voice["_id"]
                .as_str()
                .filter(|id| voice_model_id(id))?
                .to_ascii_lowercase();
            let name: String = voice["title"]
                .as_str()?
                .trim()
                .chars()
                .filter(|c| !c.is_control())
                .take(100)
                .collect();
            if name.is_empty() || !seen.insert(id.clone()) {
                return None;
            }
            Some(json!({"id":id,"name":name}))
        })
        .collect())
}

const NAME: &str = "ReflexDesk Private";
const DESCRIPTION: &str = "Private desktop voice bridge. Client tools only. Version 1.";
pub use crate::tools::{fish_tool as tool, TOOLS};
pub fn config(voice: &str, ids: &[String]) -> Value {
    json!({"name":NAME,"description":DESCRIPTION,"config":{
        "voice":{"engine":"live3","voice_id":voice,"speaking_language":"en"},
        "conversation":{"record_audio":false,"echo_guard":{"web_voice":false},
            "response_wait_ms":450,"speculative_response":true,"interruptible":true,
            "backchannel":{"enabled":true,"strength":3}},
        "prompt":{"first_message_mode":"off","system_prompt":crate::voice::instructions(false)},
        "tools":{"tool_ids":ids}
    }})
}
pub fn valid_id(s: &str) -> bool {
    !s.is_empty()
        && s.len() < 130
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
}
pub fn has_client_tools(ids: &[Value], library: &Value) -> bool {
    let Some(items) = library["tools"].as_array() else {
        return false;
    };
    ids.len() == TOOLS.len()
        && TOOLS.iter().all(|(name, _, _)| {
            items.iter().any(|t| {
                t["name"] == *name
                    && t["tool_type"] == "client"
                    && t["tool_id"].as_str().is_some_and(valid_id)
                    && ids.contains(&t["tool_id"])
            })
        })
}
pub fn valid_config(v: &Value) -> bool {
    v["live"] == true
        && v["private"] == true
        && v["duplex"] == true
        && v["tools"] == TOOLS.len()
        && v["clients"] == true
        && v["recording"] == false
}
pub struct Fish<'a> {
    pub http: &'a Client,
    pub keys: &'a Keys,
}
impl Fish<'_> {
    async fn call(&self, method: Method, route: &str, body: Option<Value>) -> Result<Value> {
        let mut r = self
            .http
            .request(method, format!("{API}/{route}"))
            .bearer_auth(self.keys.need("fish")?);
        if let Some(b) = body {
            r = r.json(&b);
        }
        request(r, "Fish Agent").await
    }
    #[cfg(feature = "desktop")]
    pub(crate) async fn voice_library(&self, prefs: &Prefs) -> Result<Value> {
        prefs.require_network()?;
        let key = self.keys.need("fish")?;
        let get = |params: &[(&str, &str)]| {
            let req = self
                .http
                .get(VOICES_API)
                .bearer_auth(key)
                .query(params)
                .timeout(Duration::from_secs(5));
            async move { voice_choices(&request(req, "Fish voices").await?) }
        };
        let (mine, stock) = tokio::join!(
            get(&[("self", "true"), ("page_size", "100")]),
            get(&[
                ("author_id", OFFICIAL_VOICES),
                ("language", "en"),
                ("sort_by", "score"),
                ("page_size", "15")
            ]),
        );
        let owned_available = mine.is_ok();
        Ok(
            json!({"mine":mine.unwrap_or_default(),"stock":stock.unwrap_or_default(),
            "owned_available":owned_available}),
        )
    }

    pub async fn list(&self) -> Result<Value> {
        self.call(Method::GET, "agents", None).await
    }
    pub async fn verify(&self, id: &str) -> Result<Value> {
        ensure!(valid_id(id), "Set up a private agent first");
        let info = format!("agents/{id}");
        let config = format!("agents/{id}/config");
        let (meta, conf, library) = tokio::try_join!(
            self.call(Method::GET, &info, None),
            self.call(Method::GET, &config, None),
            self.call(Method::GET, "tools", None)
        )?;
        let conf = conf.get("config").unwrap_or(&conf);
        let ids = conf["tools"]["tool_ids"]
            .as_array()
            .cloned()
            .unwrap_or_default();
        Ok(
            json!({"private":meta["public_enabled"]==false,"live":meta["publication_state"]=="live",
            "duplex":conf["voice"]["engine"]=="live3","tools":ids.len(),"clients":has_client_tools(&ids,&library),"recording":conf["conversation"]["record_audio"],
            "voice":conf["voice"]["voice_id"]}),
        )
    }
    pub async fn existing(&self, voice: &str) -> Result<Option<String>> {
        let agents = self.list().await?;
        for agent in agents["agents"]
            .as_array()
            .context("Agent list unavailable")?
        {
            if agent["description"] != DESCRIPTION
                || agent["name"] != NAME
                || agent["public_enabled"] != false
                || agent["publication_state"] != "live"
            {
                continue;
            }
            let id = agent["agent_id"].as_str().context("Missing agent id")?;
            let v = self.verify(id).await?;
            if (voice.is_empty() || v["voice"] == voice) && valid_config(&v) {
                return Ok(Some(id.to_owned()));
            }
        }
        Ok(None)
    }
    pub async fn setup(&self, p: &Prefs) -> Result<String> {
        let voice = if !p.fish_voice.is_empty() {
            p.fish_voice.as_str()
        } else if !self.keys.voice.is_empty() {
            &self.keys.voice
        } else {
            "clara"
        };
        ensure!(valid_id(voice), "Choose a valid Fish Agent voice");
        if p.agent_id.is_empty() && p.fish_voice.is_empty() && self.keys.voice.is_empty() {
            if let Some(id) = self.existing("").await? {
                return Ok(id);
            }
        }
        let agents = self.list().await?;
        for agent in agents["agents"]
            .as_array()
            .context("Agent list unavailable")?
        {
            if agent["description"] == DESCRIPTION
                && agent["name"] == NAME
                && agent["public_enabled"] == false
            {
                let id = agent["agent_id"].as_str().context("Missing agent id")?;
                let checks = self.verify(id).await?;
                if checks["voice"] == voice
                    && checks["duplex"] == true
                    && checks["tools"] == TOOLS.len()
                    && checks["clients"] == true
                    && checks["recording"] == false
                {
                    if checks["live"] != true {
                        self.call(Method::POST, &format!("agents/{id}/publish"), None)
                            .await?;
                    }
                    return Ok(id.into());
                }
            }
        }
        let library = self.call(Method::GET, "tools", None).await?;
        let mut ids = vec![];
        for index in 0..TOOLS.len() {
            let spec = tool(index);
            let prior = library["tools"].as_array().and_then(|items| {
                items.iter().find(|v| {
                    v["name"] == spec["name"]
                        && v["tool_type"] == "client"
                        && v["description"] == spec["description"]
                })
            });
            let value = match prior {
                Some(t) => t.clone(),
                None => self.call(Method::POST, "tools", Some(spec)).await?,
            };
            ids.push(
                value["tool_id"]
                    .as_str()
                    .context("Missing client tool id")?
                    .into(),
            );
        }
        let agent = self
            .call(Method::POST, "agents", Some(config(voice, &ids)))
            .await?;
        ensure!(
            agent["public_enabled"] == false,
            "Agent is not private. Setup halted."
        );
        let id = agent["agent_id"]
            .as_str()
            .filter(|v| valid_id(v))
            .context("Invalid agent id")?;
        let check = self.verify(id).await?;
        if check["private"] != true
            || check["duplex"] != true
            || check["tools"] != TOOLS.len()
            || check["clients"] != true
            || check["recording"] != false
        {
            bail!("Check the private agent configuration before starting a call")
        }
        self.call(Method::POST, &format!("agents/{id}/publish"), None)
            .await?;
        let readback = self.verify(id).await?;
        ensure!(valid_config(&readback), "Private version still pending");
        cache_verified_agent(id, self.keys.need("fish").unwrap_or_default());
        Ok(id.into())
    }
    pub async fn session(&self, id: &str) -> Result<Value> {
        self.session_with_voice(id, "").await
    }

    pub(crate) async fn session_with_voice(&self, id: &str, voice: &str) -> Result<Value> {
        ensure!(valid_id(id), "Set up a private agent in Connections");
        let key = self.keys.need("fish")?;
        if !is_verified_agent_cached(id, key) {
            ensure!(
                valid_config(&self.verify(id).await?),
                "Use a private live agent with six client tools and recording disabled"
            );
            cache_verified_agent(id, key);
        }
        let mut overrides = json!({"system_prompt":crate::voice::instructions(false)});
        if voice_model_id(voice) {
            overrides["voice_id"] = json!(voice.to_ascii_lowercase());
        }
        let result = self
            .call(
                Method::POST,
                "sessions",
                Some(json!({"agent_id":id,"record_audio":false,"overrides":overrides})),
            )
            .await?;
        let endpoint = reqwest::Url::parse(
            result["livekit_url"]
                .as_str()
                .context("Missing secure voice transport")?,
        )?;
        ensure!(
            endpoint.scheme() == "wss"
                && endpoint.username().is_empty()
                && endpoint.password().is_none()
                && endpoint
                    .domain()
                    .is_some_and(|d| d.ends_with(".livekit.cloud") || d.ends_with(".fish.audio")),
            "Unrecognized voice transport"
        );
        Ok(result)
    }
}

#[cfg(test)]
mod voice_library_tests {
    use super::*;
    #[test]
    fn catalog_returns_only_selectable_voice_ids_and_names() {
        let a = "2321552f1b0d4120b89e59a108bfa9d7";
        let b = "933563129e564b19a115bedd57b7406a";
        let data = json!({"items":[
            {"_id":a.to_uppercase(), "title":" My Voice ", "type":"tts", "state":"trained","visibility":"private","samples":["omitted"]},
            {"_id":a, "title":"Duplicate", "type":"tts", "state":"trained"},
            {"_id":b, "title":"Processing", "type":"tts", "state":"training"},
            {"_id":b, "title":"Taken down", "type":"tts", "state":"trained","dmca_taken_down":true},
            {"_id":"invalid", "title":"Invalid Model", "type":"tts", "state":"trained"}
        ]});
        assert_eq!(
            voice_choices(&data).unwrap(),
            vec![json!({"id":a,"name":"My Voice"})]
        );
        assert!(voice_choices(&json!({"items":[]})).unwrap().is_empty());
    }
}
