//! Test-only pipe for driving the actual connection handler from a browser test.
//! Does not start the desktop, the credential vault, interactive login or a microphone.
use anyhow::{bail, ensure, Context, Result};
use reflexdesk::{
    connections::Connections,
    engine::{Network, Runtime},
    guard::Interlock,
    model::*,
    platform::DesktopDriver,
    settings::{Keys, Prefs, Speech, ROUTER_BASE},
};
use serde_json::{json, Value};
use std::{io::IsTerminal, sync::Arc};
use tokio::io::{AsyncBufReadExt, AsyncWriteExt};
struct NoDesktop;
impl DesktopDriver for NoDesktop {
    fn permissions(&self) -> Permissions {
        Permissions::default()
    }
    fn permissions_page(&self, _: &str) -> Result<()> {
        bail!("Disabled")
    }
    fn monitor(&self, _: Arc<Interlock>) -> Result<()> {
        bail!("Disabled")
    }
    fn observe(&self, _: bool) -> Result<Frame> {
        bail!("Disabled")
    }
    fn dispatch(&self, _: &WindowInfo, _: &Action, _: &Interlock, _: u64) -> Result<()> {
        bail!("Disabled")
    }
}
async fn call(rt: &Runtime, c: &Connections, data: &Value, base: &str) -> Result<Value> {
    let op = data["op"].as_str().context("Operation required")?;
    let args = &data["args"];
    if let Some(p) = args.get("draft") {
        ensure!(
            p["local_url"] == base
                && p["compatible_url"] == ROUTER_BASE
                && p["screen"] == false
                && p["pixels"] == false
                && p["workspace"] == false
                && p["codex_profile"] == ""
                && p["claude_profile"] == ""
                && p["voice"] == "text"
                && p["embedding"] == false,
            "Only fixture connections are available"
        );
    }
    match op {
        "snapshot" => Ok(rt.snapshot()),
        "auth_status" | "test_provider" | "prefs" | "list_models" => {
            let mut reply = c.handle(rt, op, args.clone()).await?;
            if op == "auth_status" {
                reply["profiles"] = json!({});
            }
            Ok(reply)
        }
        "history" | "datasets" => Ok(json!([])),
        "bridge" => Ok(json!({"active":false})),
        "run" if args["goal"] == "remember sky blue" || args["goal"] == "recall sky" => {
            rt.run(
                uuid::Uuid::new_v4().to_string(),
                args["goal"].as_str().unwrap().into(),
                Origin::Local,
            )
            .await
        }
        "stop" => {
            rt.stop();
            Ok(json!({}))
        }
        _ => bail!("Control disabled in the test fixture"),
    }
}
#[tokio::main]
async fn main() -> Result<()> {
    ensure!(
        !std::io::stdout().is_terminal() && std::env::var("RD_TEST_PIPE").as_deref() == Ok("1"),
        "Use the panel test runner"
    );
    let dir = tempfile::tempdir()?;
    let base = std::env::var("TEST_LOCAL_BASE").context("Set a loopback API base")?;
    let live = std::env::args().any(|a| a == "--live");
    let p = Prefs {
        local_url: base.clone(),
        voice: Speech::Text,
        onboarded: true,
        ..Default::default()
    };
    let keys = if live {
        Keys::load(false)
    } else {
        Keys::default()
    };
    let rt = Runtime::new(
        dir.path().into(),
        Arc::new(NoDesktop),
        keys,
        p,
        Arc::new(Network),
        Arc::new(|_, _| {}),
    )?;
    let c = Connections::new(false);
    let mut lines = tokio::io::BufReader::new(tokio::io::stdin()).lines();
    let mut output = tokio::io::stdout();
    while let Some(line) = lines.next_line().await? {
        ensure!(line.len() <= 20000, "Large request");
        let data: Value = serde_json::from_str(&line)?;
        let result = match call(&rt, &c, &data, &base).await {
            Ok(value) => json!({"value":value}),
            Err(e) => json!({"error":rt.secrets().redactor.display(&e.to_string())}),
        };
        output.write_all(format!("{result}\n").as_bytes()).await?;
        output.flush().await?;
    }
    Ok(())
}
