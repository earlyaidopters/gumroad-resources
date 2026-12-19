use crate::{
    engine::Runtime,
    mcp::{self, Access, Service},
    settings::data_dir,
};
use anyhow::{ensure, Context, Result};
use axum::{
    extract::{DefaultBodyLimit, State},
    http::{HeaderMap, StatusCode},
    response::{IntoResponse, Response},
    routing::post,
    Json, Router,
};
use serde_json::{json, Value};
use std::{path::PathBuf, sync::Arc, time::Duration};
use subtle::ConstantTimeEq;
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio_util::sync::CancellationToken;
use uuid::Uuid;

pub use crate::tools::client_tool;

#[derive(Clone)]
struct Link {
    rt: Arc<Runtime>,
    bearer: String,
    rpc: Arc<Service>,
    guard: String,
    port: u16,
}
pub struct Server {
    stop: CancellationToken,
    pub access: Access,
    file: PathBuf,
    pub port: u16,
    pub guard: String,
}
impl Drop for Server {
    fn drop(&mut self) {
        self.stop.cancel();
        let _ = std::fs::remove_file(&self.file);
    }
}
fn h_origin_invalid(headers: &HeaderMap, origin: Option<&str>, extension: bool) -> bool {
    if !headers.contains_key("origin") {
        return false;
    }
    let Some(id) = origin.and_then(|raw| raw.strip_prefix("chrome-extension://")) else {
        return true;
    };
    !extension || id.len() != 32 || !id.bytes().all(|b| (b'a'..=b'p').contains(&b))
}
fn authorized(headers: &HeaderMap, token: &str, port: u16, extension: bool) -> bool {
    if ["host", "origin", "authorization"]
        .iter()
        .any(|k| headers.get_all(*k).iter().count() > 1)
    {
        return false;
    }
    let host = headers
        .get("host")
        .and_then(|h| h.to_str().ok())
        .unwrap_or_default();
    if host != format!("127.0.0.1:{port}") {
        return false;
    }
    let origin = headers.get("origin").and_then(|h| h.to_str().ok());
    if h_origin_invalid(headers, origin, extension) {
        return false;
    }
    let provided = headers
        .get("authorization")
        .and_then(|s| s.to_str().ok())
        .and_then(|s| s.strip_prefix("Bearer "))
        .unwrap_or("");
    bool::from(provided.as_bytes().ct_eq(token.as_bytes()))
}
async fn rpc(State(link): State<Link>, h: HeaderMap, body: axum::body::Bytes) -> Response {
    if h.contains_key("origin") {
        return StatusCode::FORBIDDEN.into_response();
    }
    if !authorized(&h, &link.bearer, link.port, false) {
        return StatusCode::UNAUTHORIZED.into_response();
    }
    if !h
        .get("content-type")
        .and_then(|v| v.to_str().ok())
        .is_some_and(|s| {
            s.split(';')
                .next()
                .is_some_and(|v| v.trim().eq_ignore_ascii_case("application/json"))
        })
    {
        return StatusCode::UNSUPPORTED_MEDIA_TYPE.into_response();
    }
    let Ok(data) = serde_json::from_slice(&body) else {
        return (
            StatusCode::BAD_REQUEST,
            Json(mcp::fail(Value::Null, -32700, "Invalid JSON")),
        )
            .into_response();
    };
    link.rpc.rpc(&h, data).await
}
async fn shield(State(link): State<Link>, h: HeaderMap, Json(data): Json<Value>) -> Response {
    if !authorized(&h, &link.guard, link.port, true) {
        return StatusCode::UNAUTHORIZED.into_response();
    }
    let title = data["title"].as_str().unwrap_or_default();
    if title.trim().is_empty()
        || title.len() > 500
        || data["blocked"] != true
        || data.as_object().map(|o| o.len()) != Some(2)
    {
        return StatusCode::BAD_REQUEST.into_response();
    }
    link.rt.web_block(title.to_owned());
    StatusCode::NO_CONTENT.into_response()
}
pub async fn start(rt: Arc<Runtime>) -> Result<Server> {
    start_with(rt, Access::default()).await
}
pub async fn start_with(rt: Arc<Runtime>, access: Access) -> Result<Server> {
    let socket = tokio::net::TcpListener::bind("127.0.0.1:0").await?;
    let port = socket.local_addr()?.port();
    let stop = CancellationToken::new();
    let token = Uuid::new_v4().to_string();
    let guard = Uuid::new_v4().to_string();
    let file = rt.dir.join("bridge.json");
    let temp = tempfile::NamedTempFile::new_in(&rt.dir)?;
    std::fs::write(temp.path(), json!({"port":port,"token":token}).to_string())?;
    temp.persist(&file)?;
    let link = Link {
        rpc: Arc::new(Service::new(rt.clone(), access, stop.clone())),
        rt,
        bearer: token,
        guard: guard.clone(),
        port,
    };
    let router = Router::new()
        .route("/mcp", post(rpc))
        .route("/guard", post(shield))
        .with_state(link)
        .layer(DefaultBodyLimit::max(32000));
    let stopping = stop.clone();
    tokio::spawn(async move {
        let _ = axum::serve(socket, router)
            .with_graceful_shutdown(stopping.cancelled_owned())
            .await;
    });
    Ok(Server {
        stop,
        access,
        file,
        port,
        guard,
    })
}
pub async fn stdio() -> Result<()> {
    // Windows known-folder APIs ignore a temporary USERPROFILE. Keep SDK
    // integration tests out of the installed application's profile.
    #[cfg(all(debug_assertions, target_os = "windows"))]
    if let Some(dir) = std::env::var_os("RD_TEST_MCP_DIR") {
        return pipe_rpc(&PathBuf::from(dir), tokio::io::stdin(), tokio::io::stdout()).await;
    }
    pipe_rpc(&data_dir(), tokio::io::stdin(), tokio::io::stdout()).await
}
// A malformed frame is recoverable. Keep partial input across select! polls and
// drain oversized lines up to their newline without allocating the whole line.
struct Reader<R> {
    input: BufReader<R>,
    buffer: Vec<u8>,
    overflow: bool,
}
impl<R: tokio::io::AsyncRead + Unpin> Reader<R> {
    async fn next(&mut self) -> std::io::Result<Option<Option<Value>>> {
        loop {
            let part = self.input.fill_buf().await?;
            let eof = part.is_empty();
            if eof && self.buffer.is_empty() && !self.overflow {
                return Ok(None);
            }
            let len = part.iter().position(|b| *b == b'\n').unwrap_or(part.len());
            let complete = len < part.len();
            self.overflow |= self.buffer.len() + len >= 32000;
            if !self.overflow {
                self.buffer.extend_from_slice(&part[..len]);
            }
            self.input.consume(len + usize::from(complete));
            if complete || eof {
                let value = if self.overflow {
                    None
                } else {
                    serde_json::from_slice(&self.buffer).ok()
                };
                self.buffer.clear();
                self.overflow = false;
                return Ok(Some(value));
            }
        }
    }
}
// Process responses independently. A waiting proposal must never block a later stop.
pub async fn pipe_rpc<R, W>(dir: &std::path::Path, reader: R, mut output: W) -> Result<()>
where
    R: tokio::io::AsyncRead + Unpin,
    W: tokio::io::AsyncWrite + Unpin,
{
    let descriptor: Value = serde_json::from_slice(
        &std::fs::read(dir.join("bridge.json")).context("Enable local clients in Connections")?,
    )?;
    let port = descriptor["port"]
        .as_u64()
        .filter(|n| *n > 0 && *n <= 65535)
        .context("Invalid local endpoint")?;
    let token = descriptor["token"].as_str().context("No client token")?;
    let client = reqwest::Client::builder()
        .redirect(reqwest::redirect::Policy::none())
        .no_proxy()
        .http1_only()
        .tcp_nodelay(true)
        .timeout(Duration::from_secs(180))
        .build()?;
    let channel = Uuid::new_v4().to_string();
    ensure!(Uuid::parse_str(token).is_ok(), "Invalid local token");
    let mut lines = Reader {
        input: BufReader::new(reader),
        buffer: Vec::new(),
        overflow: false,
    };
    let mut pending: tokio::task::JoinSet<Option<Value>> = tokio::task::JoinSet::new();
    let mut active = std::collections::HashMap::<String, tokio::task::AbortHandle>::new();
    let mut closed = false;
    while !closed || !pending.is_empty() {
        tokio::select! {
            result=pending.join_next(),if !pending.is_empty()=>{
                if let Some(Ok(Some(v)))=result {
                    send_json(&mut output,&v).await?;
                }
                active.retain(|_,v| !v.is_finished());
            }
            incoming=lines.next(),if !closed=>{
                let Some(line)=incoming? else{
                    closed=true;
                    // EOF revokes the connected client's pending actions. Finish only
                    // immediate replies such as a piped discovery or status check.
                    for (_,handle) in active.drain(){handle.abort();}
                    continue
                };
                let v:Value=match line {
                    Some(v)=>v,
                    None=>{send_json(&mut output,&mcp::fail(Value::Null,-32700,"Invalid JSON")).await?;continue;}
                };
                let id=v["id"].clone();
                let method=v["method"].as_str().unwrap_or_default();
                let is_cancel=method=="notifications/cancelled" && v.get("id").is_none();
                let priority=is_cancel || (method=="tools/call" && v["params"]["name"]=="stop");
                if pending.len()>=if priority{36}else{32}{
                    if v.get("id").is_some(){
                        send_json(&mut output,&mcp::fail(id,-32000,"Too many requests")).await?;
                    }
                    continue;
                }
                let mut req=client.post(format!("http://127.0.0.1:{port}/mcp")).bearer_auth(token)
                    .header(mcp::CHANNEL,&channel)
                    .header("accept","application/json, text/event-stream");
                if let Some(version)=v["params"]["_meta"][mcp::VERSION_KEY].as_str(){
                    req=req.header("mcp-protocol-version",version).header("mcp-method",method);
                    if let Some(name)=mcp::mirror_name(&v){
                        req=req.header("mcp-name",mcp::encoded_name(name));
                    }
                }
                if is_cancel && v["jsonrpc"]=="2.0" {
                    // Abort locally too, including when cancellation races initial delivery.
                    if let Some(old)=active.remove(&v["params"]["requestId"].to_string()){
                        old.abort();
                    }
                }
                let side_effect=method=="tools/call" && !priority && v["params"]["name"]!="status" && mcp::valid_id(&id);
                let key=id.to_string();
                if side_effect && active.get(&key).is_some_and(|a|!a.is_finished()){
                    send_json(&mut output,&mcp::fail(id,-32600,"Duplicate in-flight ID")).await?;
                    continue;
                }
                let should_reply=v.get("id").is_some() || !v.is_object() || v["jsonrpc"]!="2.0" || method.is_empty();
                let request=req.json(&v);
                let task=pending.spawn(async move {
                    let failure=||mcp::fail(id.clone(),-32000,"Local bridge unavailable. Reconnect the client.");
                    match request.send().await {
                        Ok(r) if r.status()==StatusCode::ACCEPTED =>None,
                        Ok(r) if should_reply =>Some(r.json::<Value>().await.unwrap_or_else(|_|failure())),
                        Err(_) if should_reply =>Some(failure()),
                        _=>None,
                    }
                });
                if side_effect {active.insert(key,task);}
            }
        }
    }
    Ok(())
}
async fn send_json(output: &mut (impl tokio::io::AsyncWrite + Unpin), v: &Value) -> Result<()> {
    output.write_all(format!("{v}\n").as_bytes()).await?;
    output.flush().await?;
    Ok(())
}
