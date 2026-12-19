use crate::guard::Redactor;
use anyhow::{anyhow, bail, ensure, Context, Result};
use reqwest::{Client, RequestBuilder};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::{
    collections::{BTreeMap, HashMap},
    fs,
    io::Read,
    path::{Path, PathBuf},
    sync::{Arc, LazyLock, Mutex},
    time::{Duration, SystemTime},
};

pub fn http() -> Client {
    Client::builder()
        .redirect(reqwest::redirect::Policy::none())
        .connect_timeout(Duration::from_secs(7))
        .timeout(Duration::from_secs(55))
        .pool_idle_timeout(Duration::from_secs(85))
        .pool_max_idle_per_host(8)
        .http2_keep_alive_interval(Some(Duration::from_secs(20)))
        .http2_keep_alive_while_idle(true)
        .http2_adaptive_window(true)
        .tcp_nodelay(true)
        .build()
        .expect("HTTP client")
}
pub async fn request(req: RequestBuilder, provider: &str) -> Result<Value> {
    const LIMIT: usize = 32 * 1024 * 1024;
    let mut response = req
        .header(reqwest::header::ACCEPT_ENCODING, "gzip")
        .send()
        .await
        .map_err(|e| {
            anyhow!(
                "{provider} {}",
                if e.is_timeout() {
                    "timed out"
                } else {
                    "could not connect"
                }
            )
        })?;
    let status = response.status();
    if !status.is_success() {
        // Never mirror error bodies. A gateway may echo keys or private prompts.
        let why = match status.as_u16() {
            401 if provider == "Anthropic API" => "Update the Anthropic API key in Connections, or choose Claude subscription to use your CLI sign-in",
            401 | 403 => "Check your credentials or access",
            402 => "Check available credit",
            429 => "Rate limited, try again later",
            400 | 422 => "The service rejected this request",
            409 => "Check the published version",
            _ => "Request failed",
        };
        bail!("{provider} returned {status}. {why}")
    }
    let gzipped = response
        .headers()
        .get(reqwest::header::CONTENT_ENCODING)
        .and_then(|v| v.to_str().ok())
        .is_some_and(|v| v.to_ascii_lowercase().contains("gzip"));
    let cap = response
        .content_length()
        .map(|n| (n as usize).min(4 * 1024 * 1024))
        .unwrap_or(0);
    let mut bytes = Vec::with_capacity(cap);
    while let Some(part) = response
        .chunk()
        .await
        .map_err(|_| anyhow!("{provider} incomplete reply"))?
    {
        ensure!(
            bytes.len() + part.len() < LIMIT,
            "{provider} response too large"
        );
        bytes.extend_from_slice(&part);
    }
    let body = if gzipped && !bytes.is_empty() {
        let mut decoder = flate2::read::MultiGzDecoder::new(bytes.as_slice()).take(LIMIT as u64);
        let mut out = Vec::with_capacity((bytes.len() * 3).min(4 * 1024 * 1024));
        decoder
            .read_to_end(&mut out)
            .map_err(|_| anyhow!("{provider} returned invalid gzip"))?;
        ensure!(out.len() < LIMIT, "{provider} response too large");
        out
    } else {
        bytes
    };
    serde_json::from_slice(&body).map_err(|_| anyhow!("{provider} returned invalid JSON"))
}

#[derive(Debug, Default, Copy, Clone, Eq, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Vessel {
    Codex,
    Claude,
    Anthropic,
    #[default]
    Gemini,
    Carbon,
    Local,
    Compatible,
    Openai,
}
#[derive(Debug, Default, Copy, Clone, Eq, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Speech {
    #[default]
    Fish,
    FishRealtime,
    Gemini,
    Duplex,
    Gemini4,
    Text,
}
#[derive(Debug, Default, Copy, Clone, Eq, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Protocol {
    #[default]
    Chat,
    Responses,
    Messages,
    Ollama,
}

pub const ROUTER_BASE: &str = "https://openrouter.ai/api/v1";

/// Normalize a pasted root or request URL before choosing its credential.
pub fn api_base(raw: &str, local: bool, protocol: Protocol) -> Result<String> {
    ensure!(
        raw.len() <= 1024
            && !raw.contains(['\\', '@'])
            && !raw.chars().any(|c| c.is_control() || c.is_whitespace()),
        "Enter a server URL without spaces or credentials"
    );
    let u = reqwest::Url::parse(raw).context("Invalid provider URL")?;
    ensure!(
        u.username().is_empty()
            && u.password().is_none()
            && u.query().is_none()
            && u.fragment().is_none()
            && u.host_str().is_some(),
        "Use a server base URL without credentials"
    );
    if local {
        ensure!(
            matches!(u.host_str(), Some("127.0.0.1" | "localhost" | "[::1]"))
                && matches!(u.scheme(), "http" | "https"),
            "Local models must run on loopback"
        );
    } else {
        ensure!(u.scheme() == "https", "Remote models require HTTPS");
        let host = u
            .host_str()
            .unwrap_or("")
            .trim_end_matches('.')
            .to_ascii_lowercase();
        let is_private_v4 = |v4: std::net::Ipv4Addr| {
            let oct = v4.octets();
            let cgnat = oct[0] == 100 && (oct[1] & 0xc0) == 64;
            v4.is_loopback()
                || v4.is_private()
                || v4.is_link_local()
                || v4.is_unspecified()
                || v4.is_broadcast()
                || cgnat
        };
        let blocked_host = matches!(
            host.as_str(),
            "localhost" | "127.0.0.1" | "[::1]" | "0.0.0.0"
        ) || host.ends_with(".localhost")
            || host.ends_with(".local")
            || host.ends_with(".internal")
            || host
                .trim_matches(|c| c == '[' || c == ']')
                .parse::<std::net::IpAddr>()
                .is_ok_and(|ip| match ip {
                    std::net::IpAddr::V4(v4) => is_private_v4(v4),
                    std::net::IpAddr::V6(v6) => {
                        v6.is_loopback()
                            || v6.is_unspecified()
                            || v6.is_unique_local()
                            || v6.is_unicast_link_local()
                            || v6.to_ipv4_mapped().is_some_and(is_private_v4)
                    }
                });
        ensure!(
            !blocked_host,
            "Remote models cannot target loopback or private network addresses"
        );
    }
    let origin = &u.as_str()[..u.as_str().len() - u.path().len()];
    let path = u.path().trim_end_matches('/');
    let mut base = path;
    for tail in [
        "/chat/completions",
        "/responses",
        "/messages",
        "/models",
        "/api/chat",
        "/api/tags",
    ] {
        if let Some(prefix) = path.strip_suffix(tail) {
            base = prefix;
            break;
        }
    }
    let base = if protocol == Protocol::Ollama {
        base.strip_suffix("/v1")
            .or_else(|| base.strip_suffix("/api"))
            .unwrap_or(base)
    } else if base.is_empty() {
        "/v1"
    } else {
        base
    };
    Ok(format!("{origin}{base}"))
}

pub fn valid_model(model: &str) -> bool {
    (1..=180).contains(&model.len())
        && !model.starts_with(['-', '/', '.'])
        && !model.contains("..")
        && model
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"_.-:/+@".contains(&c))
}

pub fn valid_profile(profile: &str) -> bool {
    profile.len() <= 24
        && profile
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'-' || b == b'_')
}

/// Fixed opt-in Codex combinations. Retain the user's custom CLI default
/// when switching to and from a faster service tier.
#[derive(Debug, Default, Copy, Clone, Eq, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum CodexPreset {
    #[default]
    Standard,
    AstraFast,
    SolUltrafast,
}

impl CodexPreset {
    pub fn model_and_tier(self) -> Option<(&'static str, &'static str)> {
        match self {
            Self::Standard => None,
            Self::AstraFast => Some(("gpt-6.3-astra", "fast")),
            Self::SolUltrafast => Some(("gpt-6.2-sol", "ultrafast")),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct Prefs {
    pub vessel: Vessel,
    pub voice: Speech,
    pub reflex: bool,
    pub local_only: bool,
    pub screen: bool,
    pub incognito_shield: bool,
    pub pixels: bool,
    pub thumbnails: bool,
    pub codex_profile: String,
    pub claude_profile: String,
    pub claude_use_token: bool,
    pub codex_model: String,
    pub codex_preset: CodexPreset,
    pub claude_model: String,
    pub openai_model: String,
    pub anthropic_model: String,
    pub local_protocol: Protocol,
    pub compatible_protocol: Protocol,
    pub local_json: bool,
    pub compatible_json: bool,
    pub local_url: String,
    pub local_model: String,
    pub compatible_url: String,
    pub compatible_model: String,
    pub agent_id: String,
    pub fish_voice: String,
    pub gemini_voice: String,
    pub gemini_locale: String,
    pub duplex_voice: String,
    pub mic: String,
    pub direct_mic: bool,
    pub onboarded: bool,
    pub control_mode: crate::model::Mode,
    pub workspace: bool,
    pub embedding: bool,
    pub display_name: String,
    pub timezone: String,
    pub budget: f64,
}
impl Default for Prefs {
    fn default() -> Self {
        Self {
            vessel: Vessel::Gemini,
            voice: Speech::Fish,
            reflex: true,
            local_only: false,
            screen: false,
            incognito_shield: true,
            pixels: false,
            thumbnails: false,
            codex_profile: String::new(),
            claude_profile: String::new(),
            claude_use_token: false,
            codex_model: String::new(),
            codex_preset: CodexPreset::Standard,
            claude_model: String::new(),
            openai_model: "gpt-4.1-mini".into(),
            anthropic_model: "claude-sonnet-4-6".into(),
            local_protocol: Protocol::Chat,
            compatible_protocol: Protocol::Chat,
            local_json: true,
            compatible_json: true,
            local_url: "http://127.0.0.1:11434/v1".into(),
            local_model: "qwen3:0.6b".into(),
            compatible_url: ROUTER_BASE.into(),
            compatible_model: "openai/gpt-4.1-mini".into(),
            agent_id: String::new(),
            fish_voice: String::new(),
            gemini_voice: "Aoede".into(),
            gemini_locale: String::new(),
            duplex_voice: "Fola".into(),
            mic: String::new(),
            direct_mic: false,
            onboarded: false,
            control_mode: crate::model::Mode::Drive,
            workspace: false,
            embedding: false,
            display_name: String::new(),
            timezone: "local".into(),
            budget: 1.0,
        }
    }
}
impl Prefs {
    pub fn executor(&self) -> String {
        let (name, model) = match self.vessel {
            Vessel::Gemini => return "Gemini 4 Neon · Google API".into(),
            Vessel::Carbon => return "Gemini 4 Carbon · Google API".into(),
            Vessel::Claude => ("Claude CLI", &self.claude_model),
            Vessel::Codex => {
                if let Some((model, tier)) = self.codex_preset.model_and_tier() {
                    return format!("{model} · {tier} · Codex CLI");
                }
                ("Codex CLI", &self.codex_model)
            }
            Vessel::Openai => ("OpenAI API", &self.openai_model),
            Vessel::Anthropic => ("Anthropic API", &self.anthropic_model),
            Vessel::Local => ("Local", &self.local_model),
            Vessel::Compatible => ("Compatible API", &self.compatible_model),
        };
        if model.is_empty() {
            name.into()
        } else {
            format!("{model} · {name}")
        }
    }
    pub fn require_network(&self) -> Result<()> {
        ensure!(
            !self.local_only,
            "Device only is on. Turn it off in Providers to contact a cloud service."
        );
        Ok(())
    }
    pub fn validate(&self) -> Result<()> {
        if self.local_only {
            ensure!(
                self.vessel == Vessel::Local
                    && !self.reflex
                    && self.voice == Speech::Text
                    && !self.embedding
                    && !self.workspace,
                "Device only requires Local, Text only, local search and model targeting"
            );
            ensure!(
                !self.local_model.to_ascii_lowercase().ends_with("cloud"),
                "Choose a local model for Device only"
            );
        }
        api_base(&self.local_url, true, self.local_protocol)?;
        api_base(&self.compatible_url, false, self.compatible_protocol)?;
        ensure!(
            valid_profile(&self.claude_profile) && valid_profile(&self.codex_profile),
            "Profile names need lowercase letters, numbers, underscores or hyphens"
        );
        for name in [&self.codex_model, &self.claude_model] {
            ensure!(
                name.is_empty() || valid_model(name),
                "Enter a valid subscription model ID"
            );
        }
        for name in [
            &self.openai_model,
            &self.anthropic_model,
            &self.local_model,
            &self.compatible_model,
        ] {
            ensure!(valid_model(name), "Enter a valid model ID");
        }
        ensure!(
            self.budget.is_finite() && self.budget >= 0.0 && self.budget <= 10000.0,
            "Invalid Decision budget"
        );
        ensure!(
            self.gemini_locale.is_empty() || crate::voice::catalog::locale(&self.gemini_locale),
            "Choose a supported voice locale"
        );
        for v in [
            &self.agent_id,
            &self.fish_voice,
            &self.gemini_voice,
            &self.duplex_voice,
        ] {
            ensure!(
                v.len() <= 130
                    && v.chars()
                        .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_')),
                "Invalid identifier"
            )
        }
        ensure!(
            self.display_name.chars().count() <= 32
                && !self.display_name.chars().any(char::is_control)
                && self.timezone.len() <= 64,
            "Invalid local profile"
        );
        ensure!(
            serde_json::to_vec(self)?.len() <= 8192,
            "Settings too large"
        );
        Ok(())
    }
}
pub const SERVICES: [&str; 6] = [
    "google",
    "fish",
    "firecrawl",
    "anthropic",
    "openai",
    "compatible",
];
#[cfg(any(windows, target_os = "macos"))]
const SERVICE: &str = "app.reflexdesk.desktop";
#[cfg(target_os = "macos")]
mod vault {
    use super::*;
    use security_framework::passwords::*;
    pub fn get(name: &str) -> Option<String> {
        String::from_utf8(get_generic_password(SERVICE, name).ok()?).ok()
    }
    pub fn set(name: &str, value: &str) -> Result<()> {
        if value.is_empty() {
            if get(name).is_some() {
                delete_generic_password(SERVICE, name)?
            }
        } else {
            set_generic_password(SERVICE, name, value.as_bytes())?
        }
        Ok(())
    }
}
#[cfg(windows)]
mod vault {
    use super::*;
    use windows::{
        core::{PCWSTR, PWSTR},
        Win32::Security::Credentials::*,
    };
    fn target(n: &str) -> Vec<u16> {
        format!("{SERVICE}/{n}\0").encode_utf16().collect()
    }
    pub fn get(name: &str) -> Option<String> {
        unsafe {
            let key = target(name);
            let mut c = std::ptr::null_mut();
            CredReadW(PCWSTR(key.as_ptr()), CRED_TYPE_GENERIC, None, &mut c).ok()?;
            let cred = &*c;
            let v = if cred.CredentialBlobSize == 0 || cred.CredentialBlob.is_null() {
                None
            } else {
                std::str::from_utf8(std::slice::from_raw_parts(
                    cred.CredentialBlob,
                    cred.CredentialBlobSize as usize,
                ))
                .ok()
                .map(str::to_owned)
            };
            CredFree(c.cast());
            v
        }
    }
    pub fn set(name: &str, value: &str) -> Result<()> {
        let mut key = target(name);
        unsafe {
            if value.is_empty() {
                if get(name).is_some() {
                    CredDeleteW(PCWSTR(key.as_ptr()), CRED_TYPE_GENERIC, None)?;
                }
            } else {
                let cred = CREDENTIALW {
                    Type: CRED_TYPE_GENERIC,
                    TargetName: PWSTR(key.as_mut_ptr()),
                    CredentialBlobSize: value.len() as u32,
                    CredentialBlob: value.as_ptr() as *mut u8,
                    Persist: CRED_PERSIST_LOCAL_MACHINE,
                    ..Default::default()
                };
                CredWriteW(&cred, 0)?;
            }
        }
        Ok(())
    }
}
#[cfg(not(any(windows, target_os = "macos")))]
mod vault {
    use super::*;
    pub fn get(_: &str) -> Option<String> {
        None
    }
    pub fn set(_: &str, _: &str) -> Result<()> {
        bail!("OS credential storage unavailable")
    }
}

pub fn private_dir(p: &Path) -> Result<()> {
    fs::create_dir_all(p)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(p, fs::Permissions::from_mode(0o700))?;
    }
    Ok(())
}
/// `HOVER_DATA_DIR` selects an isolated profile: its own data folder, its
/// own instance lock, no OS credential store and no `~/.env`. It exists so a
/// second copy can run for testing, or a first try can happen, without
/// touching the default profile. A value that is not an absolute path is a
/// hard error. It never falls back to the default profile.
pub fn isolated_dir() -> Option<PathBuf> {
    let raw = std::env::var_os("HOVER_DATA_DIR").filter(|v| !v.is_empty())?;
    let path = PathBuf::from(raw);
    assert!(
        path.is_absolute(),
        "HOVER_DATA_DIR must be an absolute path"
    );
    Some(path)
}
pub fn data_dir() -> PathBuf {
    isolated_dir().unwrap_or_else(|| {
        dirs::data_local_dir()
            .expect("User application data")
            .join("ReflexDesk")
    })
}
/// The OS credential store belongs to the default profile only.
pub fn use_vault() -> bool {
    isolated_dir().is_none() && crate::platform::capabilities().credential_store
}
/// The environment file this profile reads keys from, if any.
fn env_file() -> Option<PathBuf> {
    if isolated_dir().is_some() {
        return std::env::var_os("HOVER_ENV_FILE")
            .map(PathBuf::from)
            .filter(|p| p.is_absolute());
    }
    dirs::home_dir().map(|p| p.join(".env"))
}
type EnvCache = (PathBuf, Option<(SystemTime, u64)>, HashMap<String, String>);
static HOME_ENV_CACHE: LazyLock<Mutex<Option<EnvCache>>> = LazyLock::new(|| Mutex::new(None));

fn load_home_env() -> HashMap<String, String> {
    let Some(path) = env_file() else {
        return HashMap::new();
    };
    let stamp = fs::metadata(&path)
        .ok()
        .and_then(|m| Some((m.modified().ok()?, m.len())));
    if let Ok(cache) = HOME_ENV_CACHE.lock() {
        if let Some((cached_path, cached_stamp, cached_map)) = cache.as_ref() {
            if *cached_path == path && *cached_stamp == stamp {
                return cached_map.clone();
            }
        }
    }
    let mut map = HashMap::new();
    if let Ok(iter) = dotenvy::from_path_iter(&path) {
        for (k, v) in iter.flatten() {
            map.insert(k, v);
        }
    }
    if let Ok(mut cache) = HOME_ENV_CACHE.lock() {
        *cache = Some((path, stamp, map.clone()));
    }
    map
}

#[derive(Clone)]
pub struct Keys {
    values: Arc<HashMap<String, String>>,
    compatible_base: Arc<str>,
    sources: Arc<BTreeMap<&'static str, &'static str>>,
    pub redactor: Redactor,
    pub voice: String,
    pub agent: String,
}
impl Default for Keys {
    fn default() -> Self {
        // An empty in-memory profile must remain empty on ordinary settings
        // changes. Loading the system store is an explicit operation.
        Self {
            values: Arc::default(),
            compatible_base: Arc::from(ROUTER_BASE),
            sources: Arc::default(),
            redactor: Default::default(),
            voice: String::new(),
            agent: String::new(),
        }
    }
}
pub fn env_flag(name: &str) -> bool {
    let truthy = |v: &str| {
        let s = v.trim();
        !s.is_empty()
            && !matches!(
                s.to_ascii_lowercase().as_str(),
                "0" | "false" | "no" | "off"
            )
    };
    if let Some(v) = std::env::var_os(name) {
        return v.to_str().is_some_and(truthy);
    }
    load_home_env().get(name).is_some_and(|v| truthy(v))
}
impl Keys {
    pub fn load(use_vault: bool) -> Self {
        Self::load_for(use_vault, ROUTER_BASE)
    }
    fn endpoint_vault(base: &str) -> String {
        use sha2::{Digest, Sha256};
        format!("compatible/{:x}", Sha256::digest(base.as_bytes()))
    }
    pub fn for_prefs(use_vault: bool, p: &Prefs) -> Result<Self> {
        let base = api_base(&p.compatible_url, false, p.compatible_protocol)?;
        Ok(Self::load_for(use_vault, &base))
    }
    fn load_for(use_vault: bool, base: &str) -> Self {
        let mut env = load_home_env();
        let file_keys: std::collections::HashSet<_> = env.keys().cloned().collect();
        for (k, v) in std::env::vars_os() {
            if let (Ok(k), Ok(v)) = (k.into_string(), v.into_string()) {
                env.entry(k).or_insert(v);
            }
        }
        let mut values = HashMap::new();
        let mut sources = BTreeMap::new();
        let remote_match = env.get("COMPATIBLE_BASE_URL").is_some_and(|s| {
            // A server root means its v1 API for Chat, Responses and Messages. A
            // native Ollama base can also bind an exact, explicitly entered root.
            api_base(s, false, Protocol::Chat).is_ok_and(|b| b == base)
                || (s.trim_end_matches('/') == base
                    && api_base(s, false, Protocol::Ollama).is_ok_and(|b| b == base))
        });
        let mut hidden: Vec<_> = env
            .iter()
            .filter(|(k, _)| {
                let upper = k.to_ascii_uppercase();
                ["TOKEN", "PASSWORD", "SECRET", "KEY"]
                    .iter()
                    .any(|label| upper.contains(label))
            })
            .map(|(_, v)| v.to_owned())
            .collect();
        for (n, names) in [
            ("google", &["GOOGLE_API_KEY", "GEMINI_API_KEY"][..]),
            ("fish", &["FISH_API_KEY", "FISH_AUDIO_API_KEY"]),
            ("anthropic", &["ANTHROPIC_API_KEY"]),
            ("openai", &["OPENAI_API_KEY"]),
            ("compatible", &["COMPATIBLE_API_KEY"]),
            ("openrouter", &["OPENROUTER_API_KEY"]),
            ("firecrawl", &["FIRECRAWL_API_KEY"]),
            ("claude", &["CLAUDE_CODE_OAUTH_TOKEN"]),
        ] {
            let stored = if use_vault && SERVICES.contains(&n) {
                if n == "compatible" {
                    // Unscoped legacy keys require explicit re-entry for a specific endpoint.
                    vault::get(&Self::endpoint_vault(base))
                } else {
                    vault::get(n)
                }
            } else {
                None
            };
            let candidate = names.iter().find_map(|k| {
                env.get(*k)
                    .filter(|s| !s.trim().is_empty())
                    .map(|v| (*k, v))
            });
            let value = match (stored, candidate) {
                (Some(v), _) => Some(("vault", v)),
                (None, Some((key, v))) if n != "compatible" || remote_match => Some((
                    if file_keys.contains(key) {
                        "home"
                    } else {
                        "environment"
                    },
                    v.clone(),
                )),
                _ => None,
            };
            if let Some((source, v)) = value {
                sources.insert(n, source);
                hidden.push(v.clone());
                values.insert(n.to_string(), v);
            }
        }
        let voice = env.get("FISH_VOICE_ID").cloned().unwrap_or_default();
        let agent = env
            .get("FISH_AGENT_ID")
            .filter(|id| crate::fish::valid_id(id))
            .cloned()
            .unwrap_or_default();
        Self {
            values: Arc::new(values),
            compatible_base: Arc::from(base),
            sources: Arc::new(sources),
            voice,
            agent,
            redactor: Redactor::new(hidden),
        }
    }
    pub fn present(&self, name: &str) -> bool {
        self.values.contains_key(name)
    }
    pub fn status(&self) -> BTreeMap<&'static str, bool> {
        SERVICES.into_iter().map(|k| (k, self.present(k))).collect()
    }
    pub fn source(&self, service: &str) -> Option<&'static str> {
        self.sources.get(service).copied()
    }
    pub fn sources(&self) -> &BTreeMap<&'static str, &'static str> {
        &self.sources
    }
    pub fn matches_endpoint(&self, p: &Prefs) -> Result<bool> {
        Ok(*self.compatible_base == api_base(&p.compatible_url, false, p.compatible_protocol)?)
    }
    pub fn compatible_key(&self, base: &str) -> Option<&str> {
        (base == &*self.compatible_base)
            .then(|| self.need("compatible").ok())
            .flatten()
            .or_else(|| {
                (base == ROUTER_BASE)
                    .then(|| self.need("openrouter").ok())
                    .flatten()
            })
    }
    pub fn need(&self, n: &str) -> Result<&str> {
        self.values
            .get(n)
            .map(|s| s.as_str())
            .ok_or_else(|| anyhow!("Connect {n} in Connections"))
    }
    pub fn save(n: &str, s: &str, p: &Prefs) -> Result<Self> {
        ensure!(
            SERVICES.contains(&n) && s.len() <= 2048 && !s.chars().any(char::is_whitespace),
            "Invalid credential"
        );
        let key = if n == "compatible" {
            Self::endpoint_vault(&api_base(&p.compatible_url, false, p.compatible_protocol)?)
        } else {
            n.to_owned()
        };
        vault::set(&key, s)
            .map_err(|_| anyhow!("Could not save the key in your system credential store"))?;
        Self::for_prefs(true, p)
    }
}
pub fn save_prefs(dir: &Path, p: &Prefs, keys: &Keys) -> Result<()> {
    p.validate()?;
    private_dir(dir)?;
    let data = serde_json::to_string_pretty(p)?;
    ensure!(
        !keys.redactor.secret(&data),
        "Keep credentials out of preferences"
    );
    let tmp = tempfile::NamedTempFile::new_in(dir)?;
    fs::write(tmp.path(), data)?;
    tmp.persist(dir.join("settings.json"))?;
    crate::guard::set_incognito_shield(p.incognito_shield);
    Ok(())
}
pub fn load_prefs_and_keys(dir: &Path, use_vault: bool) -> (Prefs, Keys) {
    if let Some(p) = fs::read(dir.join("settings.json"))
        .ok()
        .and_then(|s| serde_json::from_slice::<Prefs>(&s).ok())
        .filter(|p| p.validate().is_ok())
    {
        crate::guard::set_incognito_shield(p.incognito_shield);
        let keys = Keys::for_prefs(use_vault, &p).unwrap_or_else(|_| Keys::load(use_vault));
        return (p, keys);
    }
    let keys = Keys::load(use_vault);
    let prefs = load_prefs(dir, &keys);
    crate::guard::set_incognito_shield(prefs.incognito_shield);
    (prefs, keys)
}
pub fn load_prefs(dir: &Path, keys: &Keys) -> Prefs {
    fs::read(dir.join("settings.json"))
        .ok()
        .and_then(|s| serde_json::from_slice::<Prefs>(&s).ok())
        .filter(|p| p.validate().is_ok())
        .unwrap_or_else(|| {
            let mut p = Prefs::default();
            if !keys.present("google") {
                // Explicit API keys come first, then installed subscription
                // CLIs, then a local model server. Hover never reads another
                // tool's credential files.
                if keys.present("openai") {
                    p.vessel = Vessel::Openai;
                } else if keys.present("anthropic") {
                    p.vessel = Vessel::Anthropic;
                } else if keys.present("openrouter") {
                    p.vessel = Vessel::Compatible;
                    p.compatible_url = ROUTER_BASE.into();
                    p.compatible_protocol = Protocol::Chat;
                } else if keys.present("compatible") {
                    p.vessel = Vessel::Compatible;
                } else if keys.present("claude") {
                    p.claude_use_token = true;
                    p.vessel = Vessel::Claude;
                } else if crate::providers::executable("codex").is_some() {
                    p.vessel = Vessel::Codex;
                } else if crate::providers::executable("claude").is_some() {
                    p.vessel = Vessel::Claude;
                } else {
                    p.vessel = Vessel::Local;
                }
            }
            if !keys.present("fish") {
                p.voice = if keys.present("google") {
                    Speech::Gemini
                } else {
                    Speech::Text
                };
            } else if keys.agent.is_empty() {
                // Live 3 needs a private Fish Agent to be set up first.
                // Realtime works with the key alone.
                p.voice = Speech::FishRealtime;
            }
            p
        })
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn normalized_bases_reject_credentials_and_non_loopback_local_hosts() {
        for (value, wire, expected) in [
            (
                "http://127.0.0.1:11434/",
                Protocol::Chat,
                "http://127.0.0.1:11434/v1",
            ),
            (
                "http://127.0.0.1:11434/v1/chat/completions/",
                Protocol::Chat,
                "http://127.0.0.1:11434/v1",
            ),
            (
                "http://localhost:1234/v1/models",
                Protocol::Chat,
                "http://localhost:1234/v1",
            ),
            (
                "http://[::1]:1234/v1/responses",
                Protocol::Responses,
                "http://[::1]:1234/v1",
            ),
            (
                "http://localhost:9876/api/chat",
                Protocol::Ollama,
                "http://localhost:9876",
            ),
            (
                "http://localhost:9876/v1",
                Protocol::Ollama,
                "http://localhost:9876",
            ),
            (
                "http://localhost:9876/proxy/api/tags",
                Protocol::Ollama,
                "http://localhost:9876/proxy",
            ),
        ] {
            assert_eq!(api_base(value, true, wire).unwrap(), expected);
            assert_eq!(api_base(expected, true, wire).unwrap(), expected);
        }
        for value in [
            "http://localhost.invalid",
            "https://127.0.0.1.example.org",
            "https://example.org",
            "http://0.0.0.0",
            "http://[::]",
            "http://192.168.0.2",
            "http://localhost@other.test",
        ] {
            assert!(api_base(value, true, Protocol::Chat).is_err());
        }
        for value in [
            "file:///v1",
            "http://remote.test/",
            "https://user:password@remote.test",
            "https://remote.test/?key=anything",
            "https://remote.test#hash",
            "https://remote.test/ white",
            "https://remote.test/\nnext",
            "https://remote.test\\test",
        ] {
            assert!(api_base(value, false, Protocol::Messages).is_err());
        }
    }
    #[test]
    fn credentials_never_follow_a_different_server_or_path() {
        let base = "https://gateway.example.test/work/v1";
        let mut values = HashMap::new();
        values.insert("compatible".into(), "fixture-a".into());
        values.insert("openrouter".into(), "fixture-b".into());
        let k = Keys {
            compatible_base: Arc::from(base),
            values: Arc::new(values),
            ..Default::default()
        };
        assert_eq!(k.compatible_key(base), Some("fixture-a"));
        assert_eq!(k.compatible_key(ROUTER_BASE), Some("fixture-b"));
        for changed in [
            "https://gateway.example.test/other/v1",
            "https://gateway.example.test/work/v2",
            "https://openrouter.ai/api",
            "https://openrouter.ai.example.org/api/v1",
            "https://gateway.example.test:8443/work/v1",
        ] {
            assert!(k.compatible_key(changed).is_none());
            assert_ne!(Keys::endpoint_vault(base), Keys::endpoint_vault(changed));
        }
    }
    #[test]
    fn old_preferences_gain_explicit_defaults_without_changing_selected_service() {
        let p:Prefs=serde_json::from_value(serde_json::json!({"vessel":"claude","voice":"gemini","reflex":false,"screen":true,"onboarded":true})).unwrap();
        p.validate().unwrap();
        assert_eq!(p.vessel, Vessel::Claude);
        assert!(!p.claude_use_token && p.claude_profile.is_empty());
        assert!(p.screen && !p.reflex && p.onboarded);
        assert_eq!(p.voice, Speech::Gemini);
        assert_eq!(p.local_protocol, Protocol::Chat);
    }
    #[test]
    fn device_only_fails_closed_for_every_outbound_setting() {
        let p = Prefs {
            local_only: true,
            voice: Speech::Text,
            vessel: Vessel::Local,
            reflex: false,
            ..Default::default()
        };
        p.validate().unwrap();
        for field in [
            "embedding",
            "reflex",
            "workspace",
            "vessel",
            "voice",
            "local_model",
        ] {
            let mut v = serde_json::json!(p);
            v[field] = match field {
                "vessel" => "codex".into(),
                "voice" => "fish".into(),
                "local_model" => "remote:cloud".into(),
                _ => true.into(),
            };
            assert!(
                serde_json::from_value::<Prefs>(v)
                    .unwrap()
                    .validate()
                    .is_err(),
                "{field}"
            );
        }
    }
    #[test]
    fn cli_and_gateway_model_arguments_are_typed() {
        for name in [
            "--help",
            "../../etc",
            "a\nb",
            "a;b",
            "a$(x)",
            "path\\to",
            "@untrusted x",
            "",
        ] {
            assert!(!valid_model(name), "{name}")
        }
        for name in [
            "qwen3:0.6b",
            "org/small-2:free",
            "gpt-4.1-mini",
            "sonnet",
            "model@latest",
        ] {
            assert!(valid_model(name))
        }
    }
    #[test]
    fn first_run_picks_an_explicit_api_key_before_falling_back() {
        let dir = tempfile::tempdir().unwrap();
        for (service, expected) in [
            ("google", Vessel::Gemini),
            ("openai", Vessel::Openai),
            ("anthropic", Vessel::Anthropic),
            ("openrouter", Vessel::Compatible),
            ("claude", Vessel::Claude),
        ] {
            let mut values = HashMap::new();
            values.insert(service.into(), "test-key".into());
            let keys = Keys {
                values: Arc::new(values),
                ..Default::default()
            };
            let prefs = load_prefs(dir.path(), &keys);
            assert_eq!(prefs.vessel, expected, "service={service}");
            if service == "claude" {
                assert!(prefs.claude_use_token);
            }
            if service == "openrouter" {
                assert_eq!(prefs.compatible_url, ROUTER_BASE);
            }
        }
        let mut fish_only = HashMap::new();
        fish_only.insert("fish".into(), "test-fish".into());
        let fish_prefs = load_prefs(
            dir.path(),
            &Keys {
                values: Arc::new(fish_only),
                ..Default::default()
            },
        );
        assert_eq!(fish_prefs.voice, Speech::FishRealtime);
    }
}
