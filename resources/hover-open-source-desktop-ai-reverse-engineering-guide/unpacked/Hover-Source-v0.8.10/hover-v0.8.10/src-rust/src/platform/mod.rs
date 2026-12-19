use crate::{guard::Interlock, model::*};
use anyhow::{ensure, Result};
use std::sync::Arc;

#[cfg(target_os = "macos")]
mod macos;
#[cfg(windows)]
mod windows;
#[cfg(target_os = "macos")]
pub(crate) use macos::region;
#[cfg(target_os = "macos")]
pub use macos::Native;
#[cfg(windows)]
pub(crate) use windows::region;
#[cfg(windows)]
pub use windows::Native;
#[cfg(not(any(windows, target_os = "macos")))]
pub(crate) mod unsupported;
#[cfg(not(any(windows, target_os = "macos")))]
pub use unsupported::Native;
#[cfg(not(any(windows, target_os = "macos")))]
pub(crate) fn region() -> String {
    String::new()
}

/// What this build can do on this operating system. The interface, error
/// text, `doctor` and the documentation's status matrix all read this one
/// table, so a feature is never offered where no adapter exists.
#[derive(Clone, Copy, Debug, PartialEq, Eq, serde::Serialize)]
pub struct Capabilities {
    pub platform: &'static str,
    /// Read another application's controls and send it clicks and keys.
    pub desktop_control: bool,
    /// Pause on physical input and stop on a double Escape.
    pub takeover_monitor: bool,
    pub screen_capture: bool,
    /// Open and close groups of browser tabs with verified identities.
    pub tab_batches: bool,
    pub displays: bool,
    pub window_actions: bool,
    pub system_commands: bool,
    pub grok_composer: bool,
    pub credential_store: bool,
    pub global_shortcut: bool,
    pub content_protection: bool,
}

impl Capabilities {
    /// Every capability on. For test and example drivers, whose behavior
    /// must not depend on the machine the tests happen to run on.
    pub const fn everything() -> Self {
        Self {
            platform: "fixture",
            desktop_control: true,
            takeover_monitor: true,
            screen_capture: true,
            tab_batches: true,
            displays: true,
            window_actions: true,
            system_commands: true,
            grok_composer: true,
            credential_store: true,
            global_shortcut: true,
            content_protection: true,
        }
    }
}

pub fn capabilities() -> Capabilities {
    #[cfg(target_os = "macos")]
    {
        Capabilities {
            platform: "macos",
            desktop_control: true,
            takeover_monitor: true,
            screen_capture: true,
            tab_batches: true,
            displays: true,
            window_actions: true,
            system_commands: true,
            grok_composer: true,
            credential_store: true,
            global_shortcut: true,
            content_protection: true,
        }
    }
    #[cfg(windows)]
    {
        Capabilities {
            platform: "windows",
            desktop_control: true,
            takeover_monitor: true,
            screen_capture: true,
            tab_batches: false,
            displays: false,
            window_actions: false,
            system_commands: false,
            grok_composer: false,
            credential_store: true,
            global_shortcut: true,
            content_protection: true,
        }
    }
    #[cfg(not(any(windows, target_os = "macos")))]
    {
        Capabilities {
            platform: "linux",
            desktop_control: false,
            takeover_monitor: false,
            screen_capture: false,
            tab_batches: false,
            displays: false,
            window_actions: false,
            system_commands: false,
            grok_composer: false,
            credential_store: false,
            // Wayland compositors do not let an application register one.
            global_shortcut: std::env::var_os("WAYLAND_DISPLAY").is_none(),
            content_protection: false,
        }
    }
}

/// A local check of the foreground application and its current document.
/// Never serialize a document address into a prompt, journal, or client reply.
#[derive(Clone, Default, serde::Deserialize)]
#[serde(default)]
pub struct LaunchInfo {
    pub app: String,
    pub pid: u32,
    pub title: String,
    pub document: String,
    pub window: u32,
}

/// Browser chrome and links from the selected page. Keep this data local.
#[derive(Default, serde::Deserialize)]
pub struct BrowserPage {
    pub window: WindowInfo,
    pub document: String,
    pub tabs: usize,
    #[serde(default)]
    pub tab_ids: Vec<u64>,
    pub links: Option<Vec<BrowserLink>>,
    pub restricted: bool,
}

#[derive(Clone, Default, serde::Deserialize)]
#[serde(default)]
pub struct BrowserLink {
    pub url: String,
    pub label: String,
    pub article: usize,
    pub heading: bool,
    pub top_headline: bool,
    pub navigation: bool,
    pub pinned: bool,
}

impl BrowserPage {
    pub fn has_tab_ids(&self) -> bool {
        self.tabs > 0 && self.tab_ids.len() == self.tabs
    }

    pub fn same_window(&self, other: &Self) -> bool {
        self.window.pid == other.window.pid && self.window.id == other.window.id
    }
}

#[derive(Clone, Debug, serde::Deserialize)]
pub struct Display {
    pub id: u32,
    pub name: String,
    pub primary: bool,
    pub widget: bool,
    pub windows: Vec<WindowInfo>,
}

/// Two observations of one window. Titles and bounds change while a page
/// loads or a window animates, so identity is the handle and its process.
#[cfg_attr(not(windows), allow(dead_code))]
pub(crate) fn same_window(a: &WindowInfo, b: &WindowInfo) -> bool {
    a.id == b.id && a.pid == b.pid
}

/// The part of a display to copy for a window, relative to that display.
/// A maximized or snapped window may overhang its display by a few pixels of
/// invisible frame, so a small overhang is clamped instead of refused.
#[cfg_attr(not(windows), allow(dead_code))]
pub(crate) fn capture_crop(window: Rect, screen: Rect) -> Option<(i32, i32, i32, i32)> {
    const SLACK: f64 = 12.;
    if !window.valid() || !screen.valid() || !screen.contains(window.center()) {
        return None;
    }
    let left = window.x.max(screen.x);
    let top = window.y.max(screen.y);
    let right = (window.x + window.w).min(screen.x + screen.w);
    let bottom = (window.y + window.h).min(screen.y + screen.h);
    let trimmed = [
        left - window.x,
        top - window.y,
        window.x + window.w - right,
        window.y + window.h - bottom,
    ];
    if trimmed.iter().any(|edge| *edge > SLACK) || right - left < 1. || bottom - top < 1. {
        return None;
    }
    Some((
        (left - screen.x) as i32,
        (top - screen.y) as i32,
        (right - left) as i32,
        (bottom - top) as i32,
    ))
}

/// Whether another top-level window really hides part of the target. Hidden,
/// cloaked and click-through windows are in the window list but cover nothing.
#[cfg_attr(not(windows), allow(dead_code))]
pub(crate) fn covers(
    other: Rect,
    target: Rect,
    visible: bool,
    cloaked: bool,
    click_through: bool,
) -> bool {
    visible
        && !cloaked
        && !click_through
        && other.w >= 1.
        && other.h >= 1.
        && other.x < target.x + target.w
        && other.x + other.w > target.x
        && other.y < target.y + target.h
        && other.y + other.h > target.y
}

pub trait DesktopDriver: Send + Sync + 'static {
    /// What this driver can do. Test drivers override it to model another host.
    fn supports(&self) -> Capabilities {
        capabilities()
    }
    fn release_capture(&self) {}
    fn permissions(&self) -> Permissions;
    fn drive_ready(&self) -> bool {
        let p = self.permissions();
        p.monitor && p.accessibility
    }
    fn require_control(&self) -> Result<()> {
        ensure!(
            self.drive_ready(),
            "{}",
            self.permissions().control_issue_on(&self.supports())
        );
        Ok(())
    }
    fn permissions_page(&self, kind: &str) -> Result<()>;
    fn observe(&self, pixels: bool) -> Result<Frame>;
    fn displays(&self, _list_windows: bool) -> Result<Vec<Display>> {
        anyhow::bail!("Display targeting is available on macOS")
    }
    fn observe_display(&self, _display: u32, _pixels: bool) -> Result<Frame> {
        anyhow::bail!("Display targeting is available on macOS")
    }
    fn place_launch(&self, _display: u32, _info: &LaunchInfo) -> Result<()> {
        anyhow::bail!("Window placement is available on macOS")
    }
    fn open_url_window(&self, _url: &str, _browser: &str) -> Result<()> {
        anyhow::bail!("Opening a browser window on a specific display is unavailable")
    }
    fn monitor(&self, lock: Arc<Interlock>) -> Result<()>;
    fn dispatch(
        &self,
        window: &WindowInfo,
        action: &Action,
        lock: &Interlock,
        ticket: u64,
    ) -> Result<()>;
    fn focus(&self, _: &WindowInfo) -> Result<()> {
        Ok(())
    }
    fn open_url(&self, _url: &str) -> Result<()> {
        anyhow::bail!("Opening URLs is unavailable on this driver")
    }
    fn open_url_in(&self, url: &str, browser: Option<&str>) -> Result<()> {
        ensure!(browser.is_none(), "The chosen browser is unavailable");
        self.open_url(url)
    }
    fn browser_page(&self, _read_links: bool) -> Result<Option<BrowserPage>> {
        Ok(None)
    }
    fn browser_page_on(&self, _display: u32) -> Result<Option<BrowserPage>> {
        Ok(None)
    }
    fn browser_tab_ids(&self, window: &WindowInfo) -> Result<Vec<u64>> {
        let page = self
            .browser_page(false)?
            .filter(|page| page.window.pid == window.pid && page.window.id == window.id)
            .ok_or_else(|| {
                anyhow::anyhow!(
                    "Bring the browser window where Hover opened those tabs to the front."
                )
            })?;
        ensure!(
            page.has_tab_ids(),
            "Hover couldn’t verify the browser tab identities"
        );
        Ok(page.tab_ids)
    }
    fn open_browser_tab(
        &self,
        _expected: &BrowserPage,
        _url: &str,
        _pin_document: bool,
        _lock: &Interlock,
        _ticket: u64,
    ) -> Result<()> {
        anyhow::bail!("Opening a verified browser tab is unavailable")
    }
    fn close_browser_tab(
        &self,
        _window: &WindowInfo,
        _tab: u64,
        _lock: &Interlock,
        _ticket: u64,
    ) -> Result<()> {
        anyhow::bail!("Closing an identified browser tab is unavailable")
    }
    fn open_browser_window(
        &self,
        _expected: &BrowserPage,
        _url: &str,
        _pin_document: bool,
        _lock: &Interlock,
        _ticket: u64,
    ) -> Result<()> {
        anyhow::bail!("Opening a separate browser window is unavailable")
    }
    /// Read-only browser research. No synthetic input to a background window.
    fn post_info(&self, pid: u32) -> Result<LaunchInfo> {
        self.launch_info(Some(pid))
    }
    /// A selected post may have a URL before its accessibility tree is ready.
    fn post_frame(&self, pid: u32, _url: &str) -> Result<Option<Frame>> {
        let frame = self.observe(false)?;
        ensure!(frame.window.pid == pid, "Browser changed");
        Ok(Some(frame))
    }
    fn open_post(&self, url: &str, browser: Option<&str>) -> Result<()> {
        self.open_url_in(url, browser)
    }
    fn launch_info(&self, _expected_browser: Option<u32>) -> Result<LaunchInfo> {
        Ok(LaunchInfo::default())
    }
    fn launch_info_auto(&self) -> Result<LaunchInfo> {
        self.launch_info(None)
    }
    fn open_app(&self, _app: &str) -> Result<()> {
        anyhow::bail!("Opening applications is unavailable on this driver")
    }
    fn system_command(&self, _cmd: &str) -> Result<Option<String>> {
        Ok(None)
    }
    fn window_action(&self, _action: &str, _display: Option<u32>) -> Result<String> {
        anyhow::bail!("Window management is available on macOS")
    }
    fn hide_app(&self, _app: &str) -> Result<bool> {
        Ok(false)
    }
}
pub fn validate(f: &Frame, action: &Action, lock: &Interlock, ticket: u64) -> Result<()> {
    ensure!(lock.live(ticket), "Stopped or paused");
    ensure!(
        !f.restricted && !action.target.protected,
        "Protected surface"
    );
    if matches!(
        action.gesture,
        Gesture::OpenUrl { .. } | Gesture::OpenApp { .. }
    ) {
        return Ok(());
    }
    ensure!(
        f.window.bounds.contains(action.target.rect.center()),
        "Control outside the active window"
    );
    if let Gesture::Drag { to } = action.gesture {
        ensure!(
            f.window.bounds.contains(to.center()),
            "Drop outside the active window"
        );
    }
    Ok(())
}
/// A browser toolbar is not evidence of an accessible document underneath it.
pub fn needs_ocr(f: &Frame) -> bool {
    if f.restricted {
        return false;
    }
    let top = f.window.bounds.y + (f.window.bounds.h * 0.23).min(154.);
    f.source.contains("(partial)")
        || !f
            .targets
            .iter()
            .any(|e| !e.editable && e.rect.center().1 > top && e.rect.w < 0.96 * f.window.bounds.w)
}
pub fn add_word(f: &mut Frame, word: Target) {
    if !word.rect.valid()
        || f.targets
            .iter()
            .any(|t| t.role != "ocr" && t.rect.contains(word.rect.center()))
    {
        return;
    }
    f.spans.push(Span {
        text: word.label.clone(),
        rect: word.rect,
    });
    f.targets.push(word);
}
pub fn annotate(frame: &mut Frame) {
    if frame.spans.is_empty() || frame.targets.is_empty() {
        return;
    }
    // Pre-index valid non-empty spans sorted by vertical center so each target
    // only inspects spans inside [y - 210, y + 20] via binary search: O((T+S) log S).
    let mut indexed: Vec<(f64, f64, usize)> = frame
        .spans
        .iter()
        .enumerate()
        .filter_map(|(idx, s)| {
            if !s.rect.valid() || s.text.trim().is_empty() {
                return None;
            }
            let (cx, cy) = s.rect.center();
            Some((cy, cx, idx))
        })
        .collect();
    indexed.sort_by(|a, b| a.0.total_cmp(&b.0));

    let mut nearby: Vec<(u32, usize)> = Vec::with_capacity(16);
    let mut seen: std::collections::HashSet<&str> = std::collections::HashSet::with_capacity(8);
    let mut joined = String::with_capacity(128);

    for target in &mut frame.targets {
        if !target.context.is_empty() {
            continue;
        }
        let (x, y) = target.rect.center();
        // An unrelated navigation action can sit just above the first row of
        // content. This limits spatial associations only. Every original span
        // remains available to the local injection scan and the decision model.
        let inside = frame.document.filter(|r| r.contains((x, y)));
        let lo = indexed.partition_point(|&(cy, _, _)| cy < y - 210.0);
        nearby.clear();
        for &(cy, cx, idx) in &indexed[lo..] {
            if cy >= y + 20.0 {
                break;
            }
            if (cx - x).abs() >= 220.0 {
                continue;
            }
            let s = &frame.spans[idx];
            if s.text == target.label {
                continue;
            }
            if inside.is_some_and(|doc| !doc.contains((cx, cy))) {
                continue;
            }
            let dist = ((cx - x).abs() * 0.7 + (y - cy).abs()) as u32;
            nearby.push((dist, idx));
        }
        if nearby.is_empty() {
            continue;
        }
        nearby.sort_unstable_by_key(|&(d, _)| d);
        seen.clear();
        joined.clear();
        let mut taken = 0usize;
        for &(_, idx) in &nearby {
            let label = frame.spans[idx].text.as_str();
            if seen.insert(label) {
                if !joined.is_empty() {
                    joined.push(' ');
                }
                joined.push_str(label);
                taken += 1;
                if taken >= 4 {
                    break;
                }
            }
        }
        target.context = short(&joined, 360);
    }
}
pub fn grid(f: &mut Frame) {
    if !f.targets.is_empty() || f.jpeg.is_empty() {
        return;
    }
    let b = f.window.bounds;
    for i in 0..60 {
        let x = i % 10;
        let y = i / 10;
        f.targets.push(Target {
            label: format!("Row {} column {}", y + 1, x + 1),
            role: "grid".into(),
            rect: Rect {
                x: b.x + x as f64 * b.w / 10.,
                y: b.y + y as f64 * b.h / 6.,
                w: b.w / 10.,
                h: b.h / 6.,
            },
            ..Default::default()
        });
    }
    f.source.push_str(" + grid");
}

#[cfg(test)]
mod window_rules {
    use super::*;
    fn r(x: f64, y: f64, w: f64, h: f64) -> Rect {
        Rect { x, y, w, h }
    }
    #[test]
    fn a_maximized_window_with_an_invisible_frame_is_still_captured() {
        let screen = r(0., 0., 1920., 1080.);
        // What Windows reports for a maximized window: eight pixels past each edge.
        assert_eq!(
            capture_crop(r(-8., -8., 1936., 1096.), screen),
            Some((0, 0, 1920, 1080))
        );
        assert_eq!(
            capture_crop(r(100., 50., 800., 600.), screen),
            Some((100, 50, 800, 600))
        );
        // A second display to the left of the primary one.
        assert_eq!(
            capture_crop(r(-1920., 0., 960., 1080.), r(-1920., 0., 1920., 1080.)),
            Some((0, 0, 960, 1080))
        );
        // A window that really spans two displays is refused.
        assert_eq!(capture_crop(r(1500., 100., 900., 600.), screen), None);
        assert_eq!(capture_crop(r(4000., 100., 900., 600.), screen), None);
    }
    #[test]
    fn only_real_occluders_block_a_capture() {
        let target = r(100., 100., 800., 600.);
        let over = r(300., 200., 400., 300.);
        assert!(covers(over, target, true, false, false));
        assert!(!covers(over, target, false, false, false), "hidden");
        assert!(!covers(over, target, true, true, false), "cloaked");
        assert!(!covers(over, target, true, false, true), "click-through");
        assert!(!covers(
            r(1000., 100., 200., 200.),
            target,
            true,
            false,
            false
        ));
        assert!(!covers(r(300., 200., 0., 0.), target, true, false, false));
    }
    #[test]
    fn a_window_keeps_its_identity_when_its_title_or_size_changes() {
        let a = WindowInfo {
            id: 9,
            pid: 4,
            title: "Loading".into(),
            ..Default::default()
        };
        let b = WindowInfo {
            title: "Inbox (3)".into(),
            bounds: r(0., 0., 10., 10.),
            ..a.clone()
        };
        assert!(same_window(&a, &b));
        assert!(!same_window(
            &a,
            &WindowInfo {
                pid: 5,
                ..a.clone()
            }
        ));
    }
}
