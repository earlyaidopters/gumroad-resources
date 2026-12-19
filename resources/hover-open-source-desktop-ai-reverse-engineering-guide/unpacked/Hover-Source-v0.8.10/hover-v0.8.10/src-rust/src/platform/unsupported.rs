//! Hosts without a desktop adapter (Linux today). The app runs: chat, research,
//! Studio, memory, voice and the local bridge. It cannot read or control other
//! windows, and it says so instead of failing in a platform-specific way.
use super::*;
use anyhow::bail;

pub const UNAVAILABLE: &str =
    "Desktop control is not available on this operating system yet. Chat, research, Studio, memory and voice still work.";

pub struct Native;

fn opener(target: &str) -> Result<()> {
    let status = std::process::Command::new("xdg-open")
        .arg(target)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status();
    ensure!(
        status.is_ok_and(|s| s.success()),
        "Could not open your default browser. Install xdg-utils or open the address yourself."
    );
    Ok(())
}

impl DesktopDriver for Native {
    fn permissions(&self) -> Permissions {
        Permissions::default()
    }
    fn permissions_page(&self, _: &str) -> Result<()> {
        bail!(UNAVAILABLE)
    }
    fn observe(&self, _: bool) -> Result<Frame> {
        bail!(UNAVAILABLE)
    }
    fn monitor(&self, _: Arc<Interlock>) -> Result<()> {
        Ok(())
    }
    fn dispatch(&self, _: &WindowInfo, _: &Action, _: &Interlock, _: u64) -> Result<()> {
        bail!(UNAVAILABLE)
    }
    fn require_control(&self) -> Result<()> {
        bail!(UNAVAILABLE)
    }
    fn open_url(&self, url: &str) -> Result<()> {
        ensure!(
            url.starts_with("https://") || url.starts_with("http://"),
            "Only web addresses can be opened"
        );
        opener(url)
    }
    fn launch_info(&self, _: Option<u32>) -> Result<LaunchInfo> {
        bail!(UNAVAILABLE)
    }
}

pub(crate) fn open_browser(url: &str) -> Result<()> {
    ensure!(
        url.starts_with("https://"),
        "Only secure addresses can be opened"
    );
    opener(url)
}
