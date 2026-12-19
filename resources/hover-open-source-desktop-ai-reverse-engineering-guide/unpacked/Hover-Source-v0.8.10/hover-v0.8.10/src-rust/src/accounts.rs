//! Subscription sessions stay in the official CLI. Only normalized status, plan
//! labels, and model IDs cross the webview boundary.
use crate::{
    providers::{cli, executable, output},
    settings::{data_dir, private_dir, valid_model, valid_profile, Keys, Prefs},
};
use anyhow::{bail, ensure, Context, Result};
use futures_util::StreamExt;
use serde::Serialize;
use serde_json::{json, Value};
use std::{
    collections::HashMap,
    path::PathBuf,
    process::Stdio,
    sync::{LazyLock, Mutex, RwLock},
    time::{Duration, Instant, SystemTime},
};

type AuthCache = HashMap<String, (Instant, Option<(SystemTime, u64)>)>;
static AUTH_CACHE: LazyLock<RwLock<AuthCache>> = LazyLock::new(|| RwLock::new(HashMap::new()));

pub fn clear_auth_cache() {
    if let Ok(mut cache) = AUTH_CACHE.write() {
        cache.clear();
    }
}
use tokio::{
    io::AsyncWriteExt,
    process::{Child, ChildStdout, Command},
    sync::mpsc,
    time::timeout,
};
use tokio_util::{
    codec::{FramedRead, LinesCodec},
    sync::CancellationToken,
};
use uuid::Uuid;

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
enum State {
    Missing,
    SignedOut,
    Subscription,
    Token,
    ApiKey,
    Other,
    Unavailable,
}
#[derive(Clone, Debug, Serialize)]
pub struct Status {
    state: State,
    plan: Option<&'static str>,
}
impl Status {
    fn new(state: State) -> Self {
        Self { state, plan: None }
    }
    fn with_plan(value: &Value) -> Self {
        let plan = match value
            .as_str()
            .unwrap_or_default()
            .to_ascii_lowercase()
            .as_str()
        {
            "free" => Some("Free"),
            "go" => Some("Go"),
            "plus" => Some("Plus"),
            "pro" => Some("Pro"),
            "promax" | "pro_max" => Some("Pro Max"),
            "team" => Some("Team"),
            "business" => Some("Business"),
            "enterprise" => Some("Enterprise"),
            "edu" => Some("Education"),
            "max" => Some("Max"),
            _ => None,
        };
        Self {
            state: State::Subscription,
            plan,
        }
    }
    pub fn signed_in(&self) -> bool {
        matches!(self.state, State::Subscription | State::Token)
    }
    fn codex(v: &Value) -> Self {
        let Some(a) = v.get("account") else {
            return Self::new(State::Unavailable);
        };
        if a.is_null() {
            return Self::new(State::SignedOut);
        }
        match a["type"].as_str() {
            Some("chatgpt") => Self::with_plan(&a["planType"]),
            Some("apiKey") => Self::new(State::ApiKey),
            _ => Self::new(State::Other),
        }
    }
    fn from_cli(name: &str, success: bool, out: &[u8], err: &[u8], token: bool) -> Self {
        if name == "codex" {
            let raw = format!(
                "{}\n{}",
                String::from_utf8_lossy(out),
                String::from_utf8_lossy(err)
            )
            .to_ascii_lowercase();
            let known = raw
                .lines()
                .map(str::trim)
                .any(|s| s == "logged in using chatgpt");
            return Self::new(if raw.contains("not logged in") {
                State::SignedOut
            } else if raw.contains("api key") {
                State::ApiKey
            } else if success && known {
                State::Subscription
            } else {
                State::Unavailable
            });
        }
        let Ok(data) = serde_json::from_slice::<Value>(out) else {
            return Self::new(State::Unavailable);
        };
        if name == "gws" {
            return Self::new(if success && data["token_valid"] == true {
                State::Token
            } else {
                State::SignedOut
            });
        }
        if data["loggedIn"] == false || data["authMethod"] == "none" {
            return Self::new(State::SignedOut);
        }
        if !success || data["loggedIn"] != true {
            return Self::new(State::Unavailable);
        }
        if data["apiProvider"]
            .as_str()
            .is_some_and(|s| s != "firstParty")
        {
            return Self::new(State::Other);
        }
        match data["authMethod"].as_str() {
            Some("claude.ai") if !token => Self::with_plan(&data["subscriptionType"]),
            Some("oauth_token") if token => Self::new(State::Token),
            Some("api_key" | "api_key_helper" | "console") => Self::new(State::ApiKey),
            _ => Self::new(State::Other),
        }
    }
}

#[derive(Clone, Debug)]
pub struct Account {
    name: String,
    profile: String,
    token: bool,
}
impl Account {
    pub fn from_prefs(name: &str, p: &Prefs) -> Result<Self> {
        let profile = match name {
            "codex" => p.codex_profile.as_str(),
            "claude" if !p.claude_use_token => p.claude_profile.as_str(),
            "claude" | "gws" => "",
            _ => bail!("Choose a sign-in provider"),
        };
        ensure!(valid_profile(profile), "Invalid account profile");
        Ok(Self {
            name: name.into(),
            profile: profile.into(),
            token: name == "claude" && p.claude_use_token,
        })
    }
    fn root(&self) -> PathBuf {
        data_dir().join("accounts").join(&self.name)
    }
    fn folder(&self) -> Option<PathBuf> {
        (!self.profile.is_empty()).then(|| self.root().join(format!("profile-{}", self.profile)))
    }
    pub fn profiles(&self) -> Vec<String> {
        let mut names = Vec::new();
        if let Ok(entries) = std::fs::read_dir(self.root()) {
            for item in entries.flatten().take(128) {
                let name = item.file_name();
                if let Some(n) = name
                    .to_str()
                    .and_then(|s| s.strip_prefix("profile-"))
                    .filter(|s| !s.is_empty() && valid_profile(s))
                {
                    if item.file_type().is_ok_and(|t| t.is_dir()) {
                        names.push(n.to_owned());
                    }
                }
            }
        }
        names.sort();
        names
    }
    fn prepare(&self) -> Result<()> {
        if let Some(dir) = self.folder() {
            for path in [self.root(), dir] {
                ensure!(!path.is_symlink(), "Choose an app-managed account folder");
                private_dir(&path)?;
            }
        }
        Ok(())
    }
    pub fn command(&self, k: &Keys) -> Result<Command> {
        let mut cmd = cli(&self.name)?;
        if let Some(dir) = self.folder() {
            ensure!(
                dir.is_dir() && !dir.is_symlink() && !self.root().is_symlink(),
                "Sign in to this profile first"
            );
            cmd.env(
                if self.name == "claude" {
                    "CLAUDE_CONFIG_DIR"
                } else {
                    "CODEX_HOME"
                },
                dir,
            );
        }
        if self.token {
            cmd.env(
                "CLAUDE_CODE_OAUTH_TOKEN",
                k.need("claude")
                    .context("Configure a Claude OAuth token or choose CLI sign-in")?,
            );
        }
        Ok(cmd)
    }
    async fn status_internal(&self, k: &Keys, detailed: bool) -> Result<Status> {
        if executable(&self.name).is_none() {
            return Ok(Status::new(State::Missing));
        }
        if self.token && !k.present("claude") || self.folder().is_some_and(|d| !d.is_dir()) {
            return Ok(Status::new(State::SignedOut));
        }
        let work = tempfile::tempdir()?;
        if detailed && self.name == "codex" {
            let mut cmd = self.command(k)?;
            cmd.current_dir(work.path());
            let check = async {
                let mut client = Codex::start(cmd).await?;
                let status = client.read().await?;
                client.close().await;
                Ok::<_, anyhow::Error>(status)
            };
            if let Ok(Ok(status)) = timeout(Duration::from_secs(7), check).await {
                return Ok(status);
            }
        }
        let mut c = self.command(k)?;
        c.current_dir(work.path())
            .stdin(Stdio::null())
            .stderr(Stdio::piped());
        match self.name.as_str() {
            "codex" => c.args(["login", "status"]),
            "claude" => c.args(["auth", "status", "--json"]),
            _ => c.args(["auth", "status"]),
        };
        let (success, out, err) = output(c, "", 8, 65536).await?;
        Ok(Status::from_cli(
            &self.name, success, &out, &err, self.token,
        ))
    }
    pub async fn status(&self, k: &Keys) -> Status {
        self.status_internal(k, true)
            .await
            .unwrap_or_else(|_| Status::new(State::Unavailable))
    }
    pub async fn authorize(&self, k: &Keys) -> Result<()> {
        let key = self.auth_cache_key(k);
        let stamp = self.auth_file_stamp();
        if let Ok(cache) = AUTH_CACHE.read() {
            if let Some((at, cached_stamp)) = cache.get(&key) {
                if at.elapsed() < Duration::from_secs(120) && *cached_stamp == stamp {
                    return Ok(());
                }
            }
        }
        let status = self.status_internal(k, false).await?;
        match status.state {
            State::Subscription | State::Token => {
                if let Ok(mut cache) = AUTH_CACHE.write() {
                    cache.insert(key, (std::time::Instant::now(), stamp));
                }
                Ok(())
            }
            State::Missing => bail!("Install the {} CLI in Connections", self.name),
            State::SignedOut => bail!(
                "Sign in to the selected {} account in Connections",
                self.name
            ),
            State::ApiKey => {
                bail!("The CLI uses API billing. Select the direct API or another profile.")
            }
            State::Other => {
                bail!("The CLI is using a different sign-in method. Check the selected profile.")
            }
            State::Unavailable => {
                bail!("Cannot confirm this CLI account. Check its version and sign-in.")
            }
        }
    }
    fn auth_cache_key(&self, k: &Keys) -> String {
        let token_sig = if self.token {
            k.need("claude")
                .map(crate::model::signature)
                .unwrap_or_default()
        } else {
            String::new()
        };
        format!(
            "{}|{}|{}|{}|{}",
            self.name,
            self.profile,
            self.token,
            token_sig,
            std::env::var(if self.name == "claude" {
                "CLAUDE_CONFIG_DIR"
            } else {
                "CODEX_HOME"
            })
            .unwrap_or_default()
        )
    }
    fn auth_file_stamp(&self) -> Option<(std::time::SystemTime, u64)> {
        let dir = self.folder().or_else(|| {
            let env_var = if self.name == "claude" {
                "CLAUDE_CONFIG_DIR"
            } else {
                "CODEX_HOME"
            };
            std::env::var_os(env_var).map(PathBuf::from).or_else(|| {
                dirs::home_dir().map(|h| {
                    h.join(if self.name == "claude" {
                        ".claude"
                    } else {
                        ".codex"
                    })
                })
            })
        })?;
        let candidate = if self.name == "codex" {
            dir.join("auth.json")
        } else {
            dir.join(".credentials.json")
        };
        std::fs::metadata(candidate)
            .ok()
            .and_then(|m| Some((m.modified().ok()?, m.len())))
    }
    pub async fn models(&self, k: &Keys) -> Result<Vec<String>> {
        ensure!(
            self.name == "codex",
            "Use the CLI default or enter a Claude model alias"
        );
        let work = tempfile::tempdir()?;
        let mut cmd = self.command(k)?;
        cmd.current_dir(work.path());
        timeout(Duration::from_secs(15), async {
            let mut client = Codex::start(cmd).await?;
            ensure!(
                client.read().await?.signed_in(),
                "Sign in with ChatGPT before listing models"
            );
            let value = client
                .request(4, "model/list", json!({"limit":100,"includeHidden":false}))
                .await?;
            client.close().await;
            let models: Vec<_> = value["data"]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(|item| item["id"].as_str())
                .filter(|id| valid_model(id) && !k.redactor.secret(id))
                .take(150)
                .map(str::to_owned)
                .collect();
            ensure!(
                !models.is_empty(),
                "No models returned. Choose the CLI default."
            );
            Ok(models)
        })
        .await
        .context("Model directory timed out")?
    }
}

type Lines = FramedRead<ChildStdout, LinesCodec>;
struct Codex {
    child: Child,
    reader: Lines,
    completions: Vec<(String, bool)>,
}
impl Codex {
    async fn start(mut cmd: Command) -> Result<Self> {
        let mut child = cmd
            .args(["app-server", "--listen", "stdio://"])
            .spawn()
            .context("Unable to start the Codex app server")?;
        let reader = FramedRead::new(
            child.stdout.take().context("Missing app server stream")?,
            LinesCodec::new_with_max_length(1_048_576),
        );
        let mut session = Self {
            child,
            reader,
            completions: vec![],
        };
        session.request(1,"initialize",json!({"clientInfo":{"name":"reflexdesk","title":"Hover","version":env!("CARGO_PKG_VERSION")},"capabilities":{"experimentalApi":false}})).await?;
        session.send(json!({"method":"initialized"})).await?;
        Ok(session)
    }
    async fn send(&mut self, message: Value) -> Result<()> {
        let sink = self
            .child
            .stdin
            .as_mut()
            .context("Codex connection closed")?;
        sink.write_all(format!("{message}\n").as_bytes()).await?;
        sink.flush().await?;
        Ok(())
    }
    async fn next(&mut self) -> Result<Value> {
        let line = self
            .reader
            .next()
            .await
            .context("Codex connection ended")?
            .context("Invalid Codex reply")?;
        let v: Value = serde_json::from_str(&line).context("Invalid Codex response")?;
        if v["method"] == "account/login/completed" {
            let p = &v["params"];
            if let Some(id) = p["loginId"].as_str().filter(|s| s.len() <= 256) {
                ensure!(
                    self.completions.len() < 16,
                    "Unexpected sign-in notifications"
                );
                self.completions.push((id.into(), p["success"] == true));
            }
        }
        Ok(v)
    }
    async fn request(&mut self, id: u32, method: &str, params: Value) -> Result<Value> {
        self.send(json!({"id":id,"method":method,"params":params}))
            .await?;
        loop {
            let v = self.next().await?;
            if v["id"] == id && v.get("method").is_none() {
                ensure!(
                    v.get("error").is_none() && v.get("result").is_some(),
                    "Codex rejected the request. Check the CLI version and login."
                );
                return Ok(v["result"].clone());
            }
        }
    }
    async fn read(&mut self) -> Result<Status> {
        Ok(Status::codex(
            &self
                .request(2, "account/read", json!({"refreshToken":false}))
                .await?,
        ))
    }
    async fn close(&mut self) {
        self.child.stdin.take();
        if timeout(Duration::from_millis(350), self.child.wait())
            .await
            .is_err()
        {
            let _ = self.child.kill().await;
        }
    }
}
fn sign_in_link(name: &str, raw: &str) -> Option<String> {
    if raw.len() > 16384 || raw.chars().any(|c| c.is_control() || c.is_whitespace()) {
        return None;
    }
    let u = reqwest::Url::parse(raw).ok()?;
    if u.scheme() != "https"
        || !u.username().is_empty()
        || u.password().is_some()
        || u.port().is_some()
    {
        return None;
    }
    let host = u.host_str()?;
    let valid = match name {
        "codex" => matches!(host, "auth.openai.com" | "auth0.openai.com" | "chatgpt.com"),
        "claude" => matches!(
            host,
            "claude.ai"
                | "www.claude.ai"
                | "console.anthropic.com"
                | "platform.claude.com"
                | "claude.com"
                | "auth.claude.com"
        ),
        "gws" => host == "accounts.google.com",
        _ => false,
    };
    valid.then(|| u.to_string())
}

fn browser(url: &str) -> Result<()> {
    #[cfg(target_os = "macos")]
    {
        use std::ffi::{c_char, CString};
        extern "C" {
            fn rd_login_browser(url: *const c_char) -> bool;
        }
        let url = CString::new(url)?;
        ensure!(
            unsafe { rd_login_browser(url.as_ptr()) },
            "Open your default browser to sign in"
        );
        Ok(())
    }
    #[cfg(windows)]
    {
        use windows::{
            core::{w, HSTRING},
            Win32::UI::{Shell::ShellExecuteW, WindowsAndMessaging::SW_SHOWNORMAL},
        };
        let url = HSTRING::from(url);
        let result = unsafe { ShellExecuteW(None, w!("open"), &url, None, None, SW_SHOWNORMAL) };
        ensure!(result.0 as usize > 32, "Cannot open your default browser");
        Ok(())
    }
    #[cfg(not(any(windows, target_os = "macos")))]
    {
        crate::platform::unsupported::open_browser(url)
    }
}
pub fn setup_guide(name: &str) -> Result<()> {
    browser(match name {
        "codex" => "https://developers.openai.com/codex/cli/",
        "claude" => "https://code.claude.com/docs/en/quickstart",
        "local" => "https://ollama.com/download",
        _ => bail!("Unknown setup guide"),
    })
}

struct Pending {
    id: Uuid,
    name: String,
    url: Option<String>,
    cancel: CancellationToken,
    code: mpsc::Sender<String>,
}
#[derive(Default)]
pub struct LoginManager(Mutex<Option<Pending>>);
struct Lease<'a> {
    manager: &'a LoginManager,
    id: Uuid,
    cancel: CancellationToken,
    code: mpsc::Receiver<String>,
}
impl Drop for Lease<'_> {
    fn drop(&mut self) {
        let mut pending = self.manager.0.lock().unwrap();
        if pending.as_ref().is_some_and(|p| p.id == self.id) {
            pending.take();
        }
    }
}
impl LoginManager {
    fn begin(&self, name: &str, id: Uuid) -> Result<Lease<'_>> {
        let mut pending = self.0.lock().unwrap();
        ensure!(pending.is_none(), "Another sign-in is in progress");
        let (tx, rx) = mpsc::channel(1);
        let cancel = CancellationToken::new();
        *pending = Some(Pending {
            id,
            name: name.into(),
            url: None,
            cancel: cancel.clone(),
            code: tx,
        });
        Ok(Lease {
            manager: self,
            id,
            cancel,
            code: rx,
        })
    }
    pub fn state(&self) -> Value {
        let pending = self.0.lock().unwrap();
        if let Some(p) = pending.as_ref() {
            json!({"id":p.id,"name":p.name,"can_reopen":p.url.is_some()})
        } else {
            Value::Null
        }
    }
    pub fn busy(&self) -> bool {
        self.0.lock().unwrap().is_some()
    }
    pub fn control(&self, id: &str, action: &str, code: &str) -> Result<()> {
        let request = Uuid::parse_str(id).context("Invalid request ID")?;
        let pending = self.0.lock().unwrap();
        let p = pending
            .as_ref()
            .filter(|p| p.id == request)
            .context("Sign-in no longer active")?;
        match action {
            "cancel" => p.cancel.cancel(),
            "reopen" => {
                let url = p.url.clone().context("Waiting for a browser link")?;
                drop(pending);
                browser(&url)?;
            }
            "code" if p.name == "claude" => {
                ensure!(
                    (4..=4096).contains(&code.len()) && code.bytes().all(|c| c.is_ascii_graphic()),
                    "Enter the one-time sign-in code"
                );
                p.code
                    .try_send(code.into())
                    .map_err(|_| anyhow::anyhow!("The provider is not waiting for a code"))?;
            }
            _ => bail!("Unknown sign-in control"),
        }
        Ok(())
    }
    pub async fn login(&self, id: &str, account: Account, keys: &Keys) -> Result<()> {
        ensure!(!account.token, "Switch to CLI sign-in first");
        let mut lease = self.begin(
            &account.name,
            Uuid::parse_str(id).context("Invalid request ID")?,
        )?;
        let work = tempfile::tempdir()?;
        account.prepare()?;
        let mut cmd = account.command(keys)?;
        cmd.current_dir(work.path());
        let flow = async {
            match account.name.as_str() {
                "codex" => lease.codex(cmd, browser).await?,
                "claude" | "gws" => lease.external(cmd, &account.name).await?,
                _ => bail!("Unknown subscription"),
            }
            ensure!(
                account.status(keys).await.signed_in(),
                "Sign-in could not be verified. Check the selected profile."
            );
            Ok(())
        };
        timeout(Duration::from_secs(300), flow)
            .await
            .context("Sign-in expired. Start again.")?
    }
}
impl Lease<'_> {
    fn link(&self, name: &str, raw: &str) -> Result<String> {
        let link = sign_in_link(name, raw).context("Unexpected provider sign-in link")?;
        let mut lock = self.manager.0.lock().unwrap();
        let flow = lock
            .as_mut()
            .filter(|v| v.id == self.id)
            .context("Sign-in expired")?;
        flow.url = Some(link.clone());
        Ok(link)
    }
    async fn codex(&self, cmd: Command, open: fn(&str) -> Result<()>) -> Result<()> {
        let pending = async {
            let mut client = Codex::start(cmd).await?;
            let reply = client
                .request(3, "account/login/start", json!({"type":"chatgpt"}))
                .await?;
            ensure!(reply["type"] == "chatgpt", "Expected ChatGPT sign-in");
            let id = reply["loginId"]
                .as_str()
                .filter(|s| !s.is_empty() && s.len() <= 256)
                .context("Missing sign-in request ID")?
                .to_owned();
            let link = self.link("codex", reply["authUrl"].as_str().unwrap_or_default())?;
            open(&link)?;
            Ok::<_, anyhow::Error>((client, id))
        };
        let (mut client, id) = tokio::select! {biased;
            _=self.cancel.cancelled()=>bail!("Sign-in cancelled"),
            r=timeout(Duration::from_secs(20),pending)=>r.context("Unable to start ChatGPT sign-in. Check the CLI version.")??,
        };
        let expiry = tokio::time::sleep(Duration::from_secs(255));
        tokio::pin!(expiry);
        let result = loop {
            if let Some((_, success)) = client.completions.iter().find(|(i, _)| i == &id) {
                break if *success {
                    Ok(())
                } else {
                    Err(anyhow::anyhow!("ChatGPT sign-in failed. Please try again."))
                };
            }
            tokio::select! {biased;
                _=self.cancel.cancelled()=>break Err(anyhow::anyhow!("Sign-in cancelled")),
                _=&mut expiry=>break Err(anyhow::anyhow!("Sign-in expired. Start again.")),
                line=client.next()=>{line?;}
            }
        };
        if result.is_err() {
            let _ = timeout(
                Duration::from_millis(800),
                client.request(5, "account/login/cancel", json!({"loginId":id})),
            )
            .await;
        } else {
            ensure!(
                client.read().await?.signed_in(),
                "ChatGPT did not confirm a subscription session"
            );
        }
        client.close().await;
        result
    }
    async fn external(&mut self, mut cmd: Command, name: &str) -> Result<()> {
        if name == "claude" {
            cmd.args(["auth", "login", "--claudeai"]);
        } else {
            cmd.args([
                "auth",
                "login",
                "--readonly",
                "--services",
                "gmail,calendar",
            ])
            .stdin(Stdio::null());
        }
        let mut child = cmd
            .stderr(Stdio::piped())
            .spawn()
            .context("Could not launch sign-in")?;
        let mut stdin = child.stdin.take();
        let stdout = FramedRead::new(
            child.stdout.take().context("No sign-in stream")?,
            LinesCodec::new_with_max_length(32768),
        );
        let stderr = FramedRead::new(
            child.stderr.take().context("No sign-in stream")?,
            LinesCodec::new_with_max_length(32768),
        );
        let mut lines = futures_util::stream::select(stdout, stderr);
        let mut closed = false;
        loop {
            tokio::select! {biased;
                _=self.cancel.cancelled()=>{let _=child.kill().await;bail!("Sign-in cancelled")}
                status=child.wait()=>{
                    ensure!(status?.success(),"The provider could not complete sign-in. Try again.");
                    return Ok(())
                }
                Some(code)=self.code.recv(),if stdin.is_some()=>{
                    if let Some(mut input)=stdin.take(){
                        input.write_all(code.as_bytes()).await?;
                        input.write_all(b"\n").await?;
                        input.shutdown().await?;
                    }
                }
                line=lines.next(),if !closed=>{
                    let Some(line)=line else{closed=true;continue};
                    for word in line.context("Unable to read provider sign-in")?.split_ascii_whitespace() {
                        if word.starts_with("https://") && sign_in_link(name,word).is_some() {self.link(name,word)?;break;}
                    }
                }
            }
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_subscription_sessions_authorize_the_subscription_adapter() {
        let codex = |ok, s: &str| Status::from_cli("codex", ok, b"", s.as_bytes(), false).state;
        assert_eq!(
            codex(true, "Logged in using ChatGPT\n"),
            State::Subscription
        );
        assert_eq!(codex(true, "Logged in using an API key"), State::ApiKey);
        assert_eq!(codex(false, "Logged in using ChatGPT"), State::Unavailable);
        assert_eq!(codex(true, "Not logged in"), State::SignedOut);
        assert_eq!(codex(true, ""), State::Unavailable);
        assert_eq!(
            codex(true, "Maybe logged in using ChatGPT"),
            State::Unavailable
        );
        for (method, token, state) in [
            ("claude.ai", false, State::Subscription),
            ("claude.ai", true, State::Other),
            ("oauth_token", true, State::Token),
            ("oauth_token", false, State::Other),
            ("none", false, State::SignedOut),
            ("api_key", false, State::ApiKey),
            ("api_key_helper", true, State::ApiKey),
            ("third_party", false, State::Other),
            ("unsupported", false, State::Other),
        ] {
            let data = json!({"loggedIn":true,"authMethod":method,"apiProvider":"firstParty"});
            let raw = data.to_string();
            assert_eq!(
                Status::from_cli("claude", true, raw.as_bytes(), b"", token).state,
                state
            );
            assert!(!Status::from_cli("claude", false, raw.as_bytes(), b"", token).signed_in());
        }
        for bad in [
            json!({"loggedIn":true}),
            json!({"loggedIn":true,"authMethod":"claude.ai","apiProvider":"other"}),
            json!({"loggedIn":false,"authMethod":"claude.ai"}),
        ] {
            assert!(
                !Status::from_cli("claude", true, bad.to_string().as_bytes(), b"", false)
                    .signed_in()
            );
        }
    }
    #[test]
    fn status_filters_identity_and_unknown_plans() {
        let status = Status::codex(
            &json!({"account":{"type":"chatgpt","planType":"not-a-plan","email":"private@example.org","id":"private-id"}}),
        );
        assert_eq!(json!(status), json!({"state":"subscription","plan":null}));
        assert_eq!(
            Status::codex(&json!({"account":{"type":"apiKey"}})).state,
            State::ApiKey
        );
        assert_eq!(
            Status::codex(&json!({"account":null})).state,
            State::SignedOut
        );
        assert!(!Status::codex(&json!({})).signed_in());
    }
    #[test]
    fn sign_in_only_opens_the_expected_https_provider() {
        for raw in [
            "https://auth.openai.com/authorize?state=opaque",
            "https://chatgpt.com/auth/login",
        ] {
            assert!(sign_in_link("codex", raw).is_some());
            assert!(sign_in_link("claude", raw).is_none());
        }
        for raw in [
            "http://auth.openai.com/",
            "file:///x",
            "https://auth.openai.com.invalid",
            "https://auth.openai.com:8080/",
            "https://auth.openai.com@outside.example/",
            "https://user@auth.openai.com/",
            "https://auth.openai.com/\nnext",
            "https://claude.ai.invalid/",
        ] {
            assert!(sign_in_link("codex", raw).is_none());
            assert!(sign_in_link("claude", raw).is_none());
        }
        assert!(sign_in_link("claude", "https://claude.ai/oauth/authorize").is_some());
    }
    #[test]
    fn profile_names_cannot_introduce_paths_or_cli_flags() {
        for name in [
            "..",
            "../default",
            "a/b",
            "a\\b",
            "Upper",
            "x.y",
            "x:y",
            "white space",
            "abcdefghijklmnopqrstuvwxy",
        ] {
            let p = Prefs {
                codex_profile: name.into(),
                ..Default::default()
            };
            assert!(Account::from_prefs("codex", &p).is_err());
        }
        let p = Prefs {
            codex_profile: "work_2".into(),
            claude_profile: "work_2".into(),
            ..Default::default()
        };
        assert_ne!(
            Account::from_prefs("codex", &p).unwrap().folder(),
            Account::from_prefs("claude", &p).unwrap().folder()
        );
        assert!(Account::from_prefs("unknown", &p).is_err());
    }
    #[test]
    fn pending_logins_are_exclusive_and_codes_never_enter_status() {
        let manager = LoginManager::default();
        let id = Uuid::new_v4();
        let mut lease = manager.begin("claude", id).unwrap();
        lease
            .link("claude", "https://claude.ai/oauth/authorize?private=opaque")
            .unwrap();
        assert!(manager.begin("codex", Uuid::new_v4()).is_err());
        assert!(manager
            .control(&id.to_string(), "code", "invalid\nvalue")
            .is_err());
        manager
            .control(&id.to_string(), "code", "temporary-code")
            .unwrap();
        assert_eq!(lease.code.try_recv().unwrap(), "temporary-code");
        assert_eq!(
            manager.state(),
            json!({"id":id,"name":"claude","can_reopen":true})
        );
        assert!(manager
            .control(&Uuid::new_v4().to_string(), "cancel", "")
            .is_err());
        assert!(!lease.cancel.is_cancelled());
        manager.control(&id.to_string(), "cancel", "").unwrap();
        assert!(lease.cancel.is_cancelled());
        drop(lease);
        assert!(manager.state().is_null());
        assert!(manager.begin("codex", Uuid::new_v4()).is_ok());
    }

    fn node(script: &str) -> Command {
        let mut cmd = Command::new("node");
        cmd.args(["-e", script, "--"])
            .kill_on_drop(true)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        cmd
    }
    // The completion may arrive on the pipe before the login request resolves.
    const APP_SERVER: &str = r#"
    const lines=require('readline').createInterface({input:process.stdin});
    const send=(v)=>process.stdout.write(JSON.stringify(v)+'\n');
    lines.on('line',line=>{
        const {id,method,params}=JSON.parse(line)
        if(method==='initialized')return
        if(method==='account/login/start'){
            if(params.type!=='chatgpt')process.exit(1)
            send({method:'account/login/completed',params:{loginId:'other',success:false}})
            if(!process.env.HOLD) send({method:'account/login/completed',params:{loginId:'chosen',success:true}})
            send({id,result:{type:'chatgpt',loginId:'chosen',authUrl:'https://auth.openai.com/authorize?private=opaque'}})
        } else if(method==='account/login/cancel') {
            if(params.loginId==='chosen') require('fs').writeFileSync(process.env.HOLD,'cancelled')
            send({id,result:{status:'canceled'}})
        }else if(method==='account/read')send({id,result:{account:{type:process.env.BILLING||'chatgpt'}}})
        else send({id,result:{}})
    })
    "#;
    fn simulated_browser(link: &str) -> Result<()> {
        ensure!(
            link.starts_with("https://auth.openai.com/"),
            "Wrong login destination"
        );
        Ok(())
    }
    #[tokio::test]
    async fn codex_verifies_completion_id_and_billing_after_the_browser() {
        let manager = LoginManager::default();
        let lease = manager.begin("codex", Uuid::new_v4()).unwrap();
        for billing in ["chatgpt", "apiKey", "other"] {
            let mut cmd = node(APP_SERVER);
            cmd.env("BILLING", billing).env_remove("HOLD");
            let result = timeout(Duration::from_secs(6), lease.codex(cmd, simulated_browser))
                .await
                .unwrap();
            assert_eq!(result.is_ok(), billing == "chatgpt");
        }
    }
    #[tokio::test]
    async fn cancelling_chatgpt_tells_the_same_cli_to_release_its_login() {
        let manager = LoginManager::default();
        let id = Uuid::new_v4();
        let lease = manager.begin("codex", id).unwrap();
        let tmp = tempfile::tempdir().unwrap();
        let ack = tmp.path().join("ack");
        let mut cmd = node(APP_SERVER);
        cmd.env("HOLD", &ack);
        let stop = async {
            while manager.state()["can_reopen"] != true {
                tokio::time::sleep(Duration::from_millis(5)).await
            }
            manager.control(&id.to_string(), "cancel", "").unwrap();
        };
        let (result, ()) = timeout(Duration::from_secs(6), async {
            tokio::join!(lease.codex(cmd, simulated_browser), stop)
        })
        .await
        .unwrap();
        assert!(result.is_err());
        assert_eq!(std::fs::read_to_string(ack).unwrap(), "cancelled");
    }
    #[tokio::test]
    async fn claude_cli_receives_a_single_one_time_code_on_its_input_pipe() {
        let manager = LoginManager::default();
        let id = Uuid::new_v4();
        let mut lease = manager.begin("claude", id).unwrap();
        let cmd = node(
            r#"
          if(process.argv.slice(1).join(' ')!=='auth login --claudeai')process.exit(2);
          process.stderr.write('Open https://claude.ai/oauth/authorize?state=opaque\n')
          let value=''
          process.stdin.on('data',c=>value+=c)
          process.stdin.on('end',()=>process.exit(value==='one-use\n'?0:5))
        "#,
        );
        let reply = async {
            while manager.state()["can_reopen"] != true {
                tokio::time::sleep(Duration::from_millis(5)).await
            }
            manager.control(&id.to_string(), "code", "one-use").unwrap();
        };
        let (result, ()) = timeout(Duration::from_secs(6), async {
            tokio::join!(lease.external(cmd, "claude"), reply)
        })
        .await
        .unwrap();
        result.unwrap();
    }
    #[tokio::test]
    async fn output_limit_and_timeout_cover_pipe_writes_too() {
        let cmd = node("process.stdout.write('x'.repeat(600000));setInterval(()=>{},500)");
        assert!(output(cmd, "", 8, 128)
            .await
            .unwrap_err()
            .to_string()
            .contains("too large"));
        let cmd = node("setInterval(()=>{},500)");
        let timeout = output(cmd, &"x".repeat(1_000_000), 1, 100)
            .await
            .unwrap_err();
        assert!(timeout.to_string().contains("timed out"));
    }
}
