//! Isolated transport for checking the browser extension. No desktop data or input.
use anyhow::{ensure, Result};
use reflexdesk::{
    bridge,
    engine::{Network, Runtime},
    guard::Interlock,
    model::*,
    platform::DesktopDriver,
    settings::{Keys, Prefs},
};
use serde_json::json;
use std::{
    io::{self, BufRead, Write},
    sync::{
        atomic::{AtomicUsize, Ordering},
        Arc,
    },
};

struct Blank;
impl DesktopDriver for Blank {
    fn permissions(&self) -> Permissions {
        Permissions::default()
    }
    fn permissions_page(&self, _: &str) -> Result<()> {
        anyhow::bail!("Unavailable")
    }
    fn observe(&self, _: bool) -> Result<Frame> {
        anyhow::bail!("No window attached")
    }
    fn monitor(&self, _: Arc<Interlock>) -> Result<()> {
        Ok(())
    }
    fn dispatch(&self, _: &WindowInfo, _: &Action, _: &Interlock, _: u64) -> Result<()> {
        anyhow::bail!("No input attached")
    }
}
#[tokio::main]
async fn main() -> Result<()> {
    use std::io::IsTerminal;
    ensure!(
        !io::stdout().is_terminal() && std::env::var("RD_TEST_PIPE").as_deref() == Ok("1"),
        "Run through the guard test runner"
    );
    let dir = tempfile::tempdir()?;
    let live = std::env::args().any(|s| s == "--live-research");
    let access = reflexdesk::mcp::Access {
        desktop: !std::env::args().any(|s| s == "--no-desktop"),
        research: live || std::env::args().any(|s| s == "--research"),
    };
    let seen = Arc::new(AtomicUsize::new(0));
    let receipt = seen.clone();
    let rt = Arc::new(Runtime::new(
        dir.path().to_path_buf(),
        Arc::new(Blank),
        if live {
            Keys::load(false)
        } else {
            Keys::default()
        },
        Prefs::default(),
        Arc::new(Network),
        Arc::new(move |name, _| {
            if name == "notice" {
                receipt.fetch_add(1, Ordering::SeqCst);
            }
        }),
    )?);
    let server = bridge::start_with(rt.clone(), access).await?;
    for cmd in io::stdin().lock().lines() {
        match cmd?.as_str() {
            "directory" => println!("{}", json!({"directory":dir.path()})),
            "pair" => println!(
                "{}",
                json!({"code":format!("{}:{}",server.port,server.guard)})
            ),
            "check" => println!("{}", json!({"stops":seen.load(Ordering::SeqCst)})),
            _ => break,
        }
        io::stdout().flush()?;
    }
    Ok(())
}
