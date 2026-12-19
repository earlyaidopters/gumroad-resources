use super::*;
use crate::guard::{incognito_shield_enabled, private_frame, private_window};
use anyhow::{bail, Context};
use serde::de::DeserializeOwned;
use std::{
    ffi::{c_char, CStr, CString},
    sync::{Condvar, LazyLock, Mutex, OnceLock},
    thread,
    time::{Duration, Instant},
};

extern "C" {
    fn rd_release_capture();
    fn rd_launch_info(expected_browser: u32) -> *mut c_char;
    fn rd_browser_page(read_links: bool, display: u32) -> *mut c_char;
    fn rd_browser_tab_strip(pid: i32, wid: u32) -> *mut c_char;
    fn rd_restore_browser_source(pid: i32, wid: u32, document: *const c_char) -> bool;
    fn rd_open_browser_tab(pid: i32, wid: u32, url: *const c_char) -> bool;
    fn rd_select_browser_tab_for_close(pid: i32, wid: u32, tab: u64) -> bool;
    fn rd_verify_selected_browser_tab(pid: i32, wid: u32, tab: u64) -> bool;
    fn rd_top() -> *mut c_char;
    fn rd_top_on(display: u32) -> *mut c_char;
    fn rd_displays(list_windows: bool) -> *mut c_char;
    fn rd_place_launch(pid: i32, wid: u32, display: u32, document: *const c_char) -> bool;
    fn rd_browser_executable(bundle: *const c_char) -> *mut c_char;
    fn rd_region() -> *mut c_char;
    fn rd_free(ptr: *mut c_char);
    fn rd_permissions() -> i32;
    fn rd_drive_ready() -> bool;
    fn rd_listening() -> bool;
    fn rd_request(kind: i32);
    fn rd_listen(handler: extern "C" fn(bool));
    fn rd_focus(pid: i32, wid: u32) -> bool;
    fn rd_grok_prompt(pid: i32, chars: *const u16, count: i32, insert: bool) -> i32;
    fn rd_text_focus(pid: i32, x: f64, y: f64) -> bool;
    fn rd_hit(pid: i32, wid: u32, x: f64, y: f64) -> i32;
    fn rd_post_info(pid: i32) -> *mut c_char;
    fn rd_window_private(pid: i32, x: f64, y: f64, w: f64, h: f64) -> bool;
    fn rd_ax(pid: i32, x: f64, y: f64, w: f64, h: f64, expected: *const c_char) -> *mut c_char;
    fn rd_capture(
        wid: u32,
        x: f64,
        y: f64,
        w: f64,
        h: f64,
        ocr: bool,
        need_jpeg: bool,
    ) -> *mut c_char;
    fn rd_mouse(kind: i32, x: f64, y: f64, count: i32) -> bool;
    fn rd_key(code: i32, command: bool, value: *const u16, length: i32) -> bool;
    fn rd_open_url(url: *const c_char, app: *const c_char, background: bool) -> bool;
    fn rd_open_app(app: *const c_char) -> bool;
    fn rd_hide_app(app: *const c_char) -> bool;
    fn rd_set_volume(mode: i32, value: i32) -> i32;
    fn rd_window_action(pid: i32, wid: u32, action: i32, target_display: u32) -> bool;
}
fn decode<T: DeserializeOwned>(raw: *mut c_char) -> Option<T> {
    if raw.is_null() {
        return None;
    }
    unsafe {
        let result = serde_json::from_slice(CStr::from_ptr(raw).to_bytes()).ok();
        rd_free(raw);
        result
    }
}
static MONITOR: OnceLock<Arc<Interlock>> = OnceLock::new();
static LISTENER_STATE: LazyLock<(Mutex<bool>, Condvar)> =
    LazyLock::new(|| (Mutex::new(false), Condvar::new()));
static PERMS_CACHE: Mutex<Option<(Instant, Permissions)>> = Mutex::new(None);
static SCAN: Mutex<()> = Mutex::new(());
static CACHED_REGION: LazyLock<String> = LazyLock::new(|| {
    let [code] = decode::<[String; 1]>(unsafe { rd_region() }).unwrap_or_default();
    code
});
fn invalidate_perms_cache() {
    if let Ok(mut g) = PERMS_CACHE.lock() {
        *g = None;
    }
}
extern "C" fn physical(escape: bool) {
    if let Some(lock) = MONITOR.get() {
        lock.event(escape)
    }
}
#[derive(serde::Deserialize, Default)]
struct Tree {
    #[serde(default)]
    bounds: Rect,
    title: String,
    document: Option<Rect>,
    #[serde(default)]
    x_page: XPage,
    values: Vec<String>,
    targets: Vec<Target>,
    spans: Vec<Span>,
    secure: bool,
    changed: bool,
    partial: bool,
}
#[derive(serde::Deserialize)]
struct Pixels {
    jpeg: String,
    #[serde(default)]
    digest: String,
    words: Vec<Target>,
}
fn capture(win: &WindowInfo, ocr: bool, need_jpeg: bool) -> Result<(Pixels, f64)> {
    let b = win.bounds;
    let now = Instant::now();
    let data = decode(unsafe { rd_capture(win.id as u32, b.x, b.y, b.w, b.h, ocr, need_jpeg) })
        .context("Screen capture unavailable. Check Screen Recording permission.")?;
    Ok((data, elapsed(now)))
}
fn tree(win: &WindowInfo) -> (Tree, f64) {
    let b = win.bounds;
    let now = Instant::now();
    let result = decode(unsafe { rd_ax(win.pid as i32, b.x, b.y, b.w, b.h, std::ptr::null()) })
        .unwrap_or_default();
    (result, elapsed(now))
}
pub(crate) fn region() -> String {
    CACHED_REGION.clone()
}
fn top() -> Result<WindowInfo> {
    decode(unsafe { rd_top() }).context("Focus a desktop window first")
}
#[derive(Default)]
pub struct Native;
impl Native {
    fn browser_destination(
        &self,
        expected: &BrowserPage,
        pin_document: bool,
        lock: &Interlock,
        ticket: u64,
    ) -> Result<BrowserPage> {
        let page = self.browser_page(false)?;
        if let Some(page) = page.filter(|page| {
            expected.same_window(page) && (!pin_document || expected.document == page.document)
        }) {
            return Ok(page);
        }
        if pin_document {
            let source = CString::new(expected.document.as_str())?;
            ensure!(
                lock.live(ticket),
                "Stopped before restoring the source browser window"
            );
            if unsafe {
                rd_restore_browser_source(
                    expected.window.pid as i32,
                    expected.window.id as u32,
                    source.as_ptr(),
                )
            } {
                if let Some(page) = self
                    .browser_page(false)?
                    .filter(|page| expected.same_window(page) && expected.document == page.document)
                {
                    return Ok(page);
                }
            }
        }
        bail!("The original browser window or selected page changed")
    }

    fn read_window(&self, pixels: bool, display: Option<u32>) -> Result<Frame> {
        let _guard = SCAN.lock().unwrap();
        let perms = self.permissions();
        ensure!(
            perms.accessibility || perms.capture,
            "Allow Accessibility for Hover to read controls. You can still open apps and search the web."
        );
        let selected = || match display {
            Some(id) => {
                decode(unsafe { rd_top_on(id) }).context("No visible app window on that display")
            }
            None => top(),
        };
        let win = selected()?;
        if private_window(&win)
            || (incognito_shield_enabled()
                && crate::navigation::is_browser(&win.app)
                && unsafe {
                    rd_window_private(
                        win.pid as i32,
                        win.bounds.x,
                        win.bounds.y,
                        win.bounds.w,
                        win.bounds.h,
                    )
                })
        {
            self.release_capture();
            bail!("Incognito or private window excluded");
        }
        let mut frame = Frame {
            source: "Accessibility".into(),
            window: win.clone(),
            ..Default::default()
        };
        let ((ax, ax_ms), capture_result) = thread::scope(|scope| {
            let task = pixels.then(|| scope.spawn(|| capture(&win, false, true)));
            (tree(&win), task.and_then(|h| h.join().ok()))
        });
        if frame.window.title.is_empty() && !ax.title.is_empty() {
            frame.window.title.clone_from(&ax.title);
            ensure!(
                !private_window(&frame.window),
                "Incognito or private window excluded"
            );
        }
        frame.clocks.ax_scan = ax_ms;
        if let Some(Ok((image, ms))) = capture_result {
            frame.clocks.capture = ms;
            frame.jpeg = image.jpeg;
        }
        if ax.secure {
            self.release_capture();
            frame.jpeg.clear();
            frame.restricted = true;
        }
        frame.document = ax.document;
        frame.x_page = ax.x_page;
        frame.targets = ax.targets;
        frame.spans = ax.spans;
        frame.field_values = ax.values;
        if private_frame(&frame) {
            self.release_capture();
            bail!("Incognito or private window excluded");
        }
        let mut incomplete = ax.partial || ax.changed;
        // A destroyed child may leave a transient empty layout. Allow one
        // short local re-read before OCR. Never replace a sensitive, truncated
        // or injected observation, or pair new controls with old pixels.
        if ax.changed
            && !ax.partial
            && !pixels
            && !frame.restricted
            && frame.field_values.is_empty()
            && crate::guard::injection_region(&frame).is_none()
            && ax_ms < 32.
        {
            thread::sleep(Duration::from_millis(5));
            ensure!(selected()? == win, "Front window changed during capture");
            let (retry, ms) = tree(&win);
            frame.clocks.ax_scan += ms;
            if retry.secure {
                self.release_capture();
                frame.restricted = true;
            }
            if retry.secure
                || !retry.spans.is_empty()
                || !retry.targets.is_empty()
                || !retry.values.is_empty()
            {
                frame.document = retry.document;
                frame.x_page = retry.x_page;
                frame.targets = retry.targets;
                frame.spans = retry.spans;
                frame.field_values = retry.values;
                incomplete = retry.partial || retry.changed;
            }
        }
        if incomplete {
            frame.source.push_str(" (partial)");
        }
        if !frame.restricted && needs_ocr(&frame) && (pixels || frame.x_page.text.is_empty()) {
            match capture(&win, true, pixels) {
                Ok((pic, ms)) => {
                    frame.clocks.capture += ms;
                    if !pic.digest.is_empty() {
                        frame.observe_visual_digest(pic.digest);
                    } else {
                        frame.observe_visual(&pic.jpeg);
                    }
                    if pixels {
                        frame.jpeg = pic.jpeg;
                    }
                    for word in pic.words {
                        add_word(&mut frame, word)
                    }
                    frame.source.push_str(" + Vision");
                }
                Err(e) if frame.targets.is_empty() => return Err(e),
                Err(_) => frame.source.push_str(" (OCR unavailable)"),
            }
        }
        grid(&mut frame);
        annotate(&mut frame);
        frame.index()?;
        ensure!(selected()? == win, "Front window changed during capture");
        Ok(frame)
    }
}
impl DesktopDriver for Native {
    fn release_capture(&self) {
        unsafe { rd_release_capture() }
    }
    fn drive_ready(&self) -> bool {
        if unsafe { rd_drive_ready() } {
            return true;
        }
        // A command can arrive just after a grant or wake, before the next
        // settings refresh. Reattach without opening a permission dialog.
        if !unsafe { rd_listening() } && self.permissions().accessibility {
            if let Some(lock) = MONITOR.get() {
                let _ = self.monitor(lock.clone());
            }
        }
        unsafe { rd_drive_ready() }
    }
    fn permissions(&self) -> Permissions {
        if let Ok(cache) = PERMS_CACHE.lock() {
            if let Some((at, perms)) = *cache {
                if at.elapsed() < Duration::from_millis(350) {
                    return perms;
                }
            }
        }
        let p = unsafe { rd_permissions() };
        let perms = Permissions {
            capture: p & 1 != 0,
            accessibility: p & 2 != 0,
            monitor: p & 4 != 0,
            microphone: p & 8 != 0,
            monitor_allowed: p & 16 != 0,
        };
        if let Ok(mut cache) = PERMS_CACHE.lock() {
            *cache = Some((Instant::now(), perms));
        }
        perms
    }
    fn permissions_page(&self, kind: &str) -> Result<()> {
        invalidate_perms_cache();
        let (id, section) = match kind {
            "capture" => (1, "ScreenCapture"),
            "accessibility" => (2, "Accessibility"),
            "monitor" => (3, "ListenEvent"),
            "microphone" => (4, "Microphone"),
            _ => bail!("Unknown permission"),
        };
        unsafe { rd_request(id) };
        let url =
            format!("x-apple.systempreferences:com.apple.preference.security?Privacy_{section}");
        if let Ok(c_url) = CString::new(url.as_str()) {
            if unsafe { rd_open_url(c_url.as_ptr(), std::ptr::null(), false) } {
                return Ok(());
            }
        }
        if let Ok(mut child) = std::process::Command::new("/usr/bin/open").arg(url).spawn() {
            thread::spawn(move || {
                let _ = child.wait();
            });
        }
        Ok(())
    }
    fn monitor(&self, lock: Arc<Interlock>) -> Result<()> {
        let existing = MONITOR.get_or_init(|| lock.clone());
        ensure!(Arc::ptr_eq(&lock, existing), "Monitor already attached");
        if unsafe { rd_listening() } {
            return Ok(());
        }
        invalidate_perms_cache();
        let access = self.permissions();
        ensure!(
            access.accessibility || access.monitor_allowed,
            "{}",
            access.control_issue()
        );
        let (mu, cv) = &*LISTENER_STATE;
        {
            let mut active = mu.lock().unwrap();
            // If a dying listener thread is exiting after wake/sleep, wait briefly
            // so we actually spawn a replacement instead of bailing silently.
            let deadline = Instant::now() + Duration::from_millis(200);
            while *active && !unsafe { rd_listening() } {
                let rem = deadline.saturating_duration_since(Instant::now());
                if rem.is_zero() {
                    break;
                }
                let (g, _) = cv.wait_timeout(active, rem).unwrap();
                active = g;
            }
            if unsafe { rd_listening() } {
                invalidate_perms_cache();
                return Ok(());
            }
            if !*active {
                *active = true;
                let spawned = thread::Builder::new()
                    .name("physical-input".into())
                    .spawn(|| {
                        unsafe { rd_listen(physical) };
                        let (mu, cv) = &*LISTENER_STATE;
                        *mu.lock().unwrap() = false;
                        invalidate_perms_cache();
                        cv.notify_all();
                    });
                if let Err(err) = spawned {
                    *active = false;
                    cv.notify_all();
                    return Err(err.into());
                }
            }
        }
        let deadline = Instant::now() + Duration::from_millis(400);
        loop {
            if unsafe { rd_listening() } {
                invalidate_perms_cache();
                return Ok(());
            }
            let active = mu.lock().unwrap();
            if !*active {
                break;
            }
            let rem = deadline.saturating_duration_since(Instant::now());
            if rem.is_zero() {
                break;
            }
            let _ = cv.wait_timeout(active, rem.min(Duration::from_millis(10)));
        }
        invalidate_perms_cache();
        bail!("{}", self.permissions().control_issue())
    }
    fn observe(&self, pixels: bool) -> Result<Frame> {
        self.read_window(pixels, None)
    }
    fn observe_display(&self, display: u32, pixels: bool) -> Result<Frame> {
        self.read_window(pixels, Some(display))
    }
    fn displays(&self, list_windows: bool) -> Result<Vec<Display>> {
        decode(unsafe { rd_displays(list_windows) }).context("Could not read the display layout")
    }
    fn place_launch(&self, display: u32, info: &LaunchInfo) -> Result<()> {
        let document = std::ffi::CString::new(info.document.as_str())?;
        ensure!(
            unsafe { rd_place_launch(info.pid as i32, info.window, display, document.as_ptr()) },
            "Could not verify the opened window on the requested display"
        );
        Ok(())
    }
    fn open_url_window(&self, url: &str, browser: &str) -> Result<()> {
        let parsed = reqwest::Url::parse(url).context("Invalid URL")?;
        ensure!(
            matches!(parsed.scheme(), "http" | "https")
                && !url.starts_with('-')
                && !url.chars().any(|c| c.is_control() || c.is_whitespace()),
            "Use an http or https URL"
        );
        let bundle = match browser {
            "Google Chrome" => c"com.google.Chrome",
            "Microsoft Edge" => c"com.microsoft.edgemac",
            "Brave Browser" => c"com.brave.Browser",
            _ => bail!(
                "Choose Chrome, Edge, or Brave to open a page in a separate window on a display"
            ),
        };
        let [executable] = decode::<[String; 1]>(unsafe { rd_browser_executable(bundle.as_ptr()) })
            .with_context(|| format!("{browser} is not installed"))?;
        // The browser forwards the new-window request to its existing instance.
        // Pass the URL as a separate argument after "--" and leave the profile alone.
        thread::spawn({
            let url = url.to_string();
            let mut child = std::process::Command::new(executable)
                .args(["--new-window", "--", &url])
                .stdout(std::process::Stdio::null())
                .stderr(std::process::Stdio::null())
                .spawn()
                .with_context(|| format!("Could not open {browser}"))?;
            move || {
                let _ = child.wait();
            }
        });
        Ok(())
    }
    fn focus(&self, win: &WindowInfo) -> Result<()> {
        ensure!(
            unsafe { rd_focus(win.pid as i32, win.id as u32) },
            "Focus changed, run the step again"
        );
        Ok(())
    }
    fn open_url(&self, url: &str) -> Result<()> {
        let parsed = reqwest::Url::parse(url).context("Invalid URL")?;
        ensure!(
            matches!(parsed.scheme(), "http" | "https")
                && !url.starts_with('-')
                && !url.chars().any(|c| c.is_control() || c.is_whitespace()),
            "Use an http or https URL"
        );
        if let Ok(c_url) = CString::new(url) {
            if unsafe { rd_open_url(c_url.as_ptr(), std::ptr::null(), false) } {
                return Ok(());
            }
        }
        let status = std::process::Command::new("/usr/bin/open")
            .args(["--", url])
            .status()
            .context("Could not open URL")?;
        ensure!(status.success(), "Could not open URL");
        Ok(())
    }
    fn open_url_in(&self, url: &str, browser: Option<&str>) -> Result<()> {
        let parsed = reqwest::Url::parse(url).context("Invalid URL")?;
        ensure!(
            matches!(parsed.scheme(), "http" | "https")
                && !url.starts_with('-')
                && !url.chars().any(|c| c.is_control() || c.is_whitespace()),
            "Use an http or https URL"
        );
        let Some(browser) = browser else {
            return self.open_url(url);
        };
        if let (Ok(c_url), Ok(c_app)) = (CString::new(url), CString::new(browser)) {
            if unsafe { rd_open_url(c_url.as_ptr(), c_app.as_ptr(), false) } {
                return Ok(());
            }
        }
        let status = std::process::Command::new("/usr/bin/open")
            .args(["-a", browser, "--", url])
            .status()
            .with_context(|| format!("Could not start {browser}"))?;
        ensure!(
            status.success(),
            "Could not open the page in {browser}. Check that it is installed."
        );
        Ok(())
    }
    fn browser_page(&self, read_links: bool) -> Result<Option<BrowserPage>> {
        let page: Option<BrowserPage> = decode(unsafe { rd_browser_page(read_links, 0) });
        ensure!(
            !page.as_ref().is_some_and(|p| private_window(&p.window)),
            "Private window excluded"
        );
        Ok(page)
    }
    fn browser_page_on(&self, display: u32) -> Result<Option<BrowserPage>> {
        let page: Option<BrowserPage> = decode(unsafe { rd_browser_page(true, display) });
        ensure!(
            !page.as_ref().is_some_and(|p| private_window(&p.window)),
            "Private window excluded"
        );
        Ok(page)
    }
    fn browser_tab_ids(&self, window: &WindowInfo) -> Result<Vec<u64>> {
        decode(unsafe { rd_browser_tab_strip(window.pid as i32, window.id as u32) })
            .context("Bring the browser window where Hover opened those tabs to the front.")
    }
    fn open_browser_tab(
        &self,
        expected: &BrowserPage,
        url: &str,
        pin_document: bool,
        lock: &Interlock,
        ticket: u64,
    ) -> Result<()> {
        let now = self.browser_destination(expected, pin_document, lock, ticket)?;
        ensure!(
            expected.tabs == now.tabs
                && (!expected.has_tab_ids()
                    || (now.has_tab_ids()
                        && expected.tab_ids.iter().all(|id| now.tab_ids.contains(id)))),
            "The tab strip changed before the next tab opened"
        );
        let url = CString::new(url)?;
        ensure!(lock.live(ticket), "Stopped before opening the tab");
        ensure!(
            unsafe {
                rd_open_browser_tab(now.window.pid as i32, now.window.id as u32, url.as_ptr())
            },
            "The browser did not confirm the tab request"
        );
        Ok(())
    }
    fn close_browser_tab(
        &self,
        window: &WindowInfo,
        tab: u64,
        lock: &Interlock,
        ticket: u64,
    ) -> Result<()> {
        let (pid, wid) = (window.pid as i32, window.id as u32);
        ensure!(lock.live(ticket), "Stopped before selecting the tab");
        ensure!(
            unsafe { rd_select_browser_tab_for_close(pid, wid, tab) },
            "Could not select the identified tab in the original browser window"
        );
        ensure!(
            unsafe { rd_verify_selected_browser_tab(pid, wid, tab) },
            "Browser focus changed before closing the tab"
        );
        ensure!(lock.live(ticket), "Stopped before closing the tab");
        ensure!(
            unsafe { rd_key(13, true, std::ptr::null(), 0) }, // Command-W
            "Could not send the close shortcut"
        );
        Ok(())
    }
    fn open_browser_window(
        &self,
        expected: &BrowserPage,
        url: &str,
        pin_document: bool,
        lock: &Interlock,
        ticket: u64,
    ) -> Result<()> {
        self.browser_destination(expected, pin_document, lock, ticket)?;
        ensure!(lock.live(ticket), "Stopped before opening the window");
        self.open_url_window(url, &expected.window.app)
    }
    fn post_info(&self, pid: u32) -> Result<LaunchInfo> {
        Ok(decode(unsafe { rd_post_info(pid as i32) }).unwrap_or_default())
    }
    fn open_post(&self, url: &str, browser: Option<&str>) -> Result<()> {
        let parsed = reqwest::Url::parse(url).context("Invalid URL")?;
        ensure!(
            matches!(parsed.scheme(), "http" | "https")
                && !url.starts_with('-')
                && !url.chars().any(|c| c.is_control() || c.is_whitespace()),
            "Use an http or https URL"
        );
        if let Ok(c_url) = CString::new(url) {
            let c_app = browser.and_then(|b| CString::new(b).ok());
            let app_ptr = c_app.as_ref().map_or(std::ptr::null(), |s| s.as_ptr());
            if unsafe { rd_open_url(c_url.as_ptr(), app_ptr, true) } {
                return Ok(());
            }
        }
        let mut open = std::process::Command::new("/usr/bin/open");
        open.arg("-g");
        if let Some(name) = browser {
            open.args(["-a", name]);
        }
        ensure!(
            open.args(["--", url]).status()?.success(),
            "Could not open the X post"
        );
        Ok(())
    }
    fn post_frame(&self, pid: u32, url: &str) -> Result<Option<Frame>> {
        let _guard = SCAN.lock().unwrap();
        let expected = std::ffi::CString::new(url)?;
        let tree: Option<Tree> =
            decode(unsafe { rd_ax(pid as i32, 0., 0., 0., 0., expected.as_ptr()) });
        let info = self.post_info(pid)?;
        if info.document.is_empty() {
            return Ok(None);
        }
        ensure!(
            info.pid == pid && info.document == url,
            "The selected post changed."
        );
        // The browser may publish the selected address before its web area.
        // Discard an incomplete or stale snapshot even when the address matches.
        let Some(ax) = tree.filter(|ax| ax.x_page.url == url) else {
            return Ok(None);
        };
        Ok(Some(Frame {
            window: WindowInfo {
                pid,
                title: ax.title,
                app: info.app,
                bounds: ax.bounds,
                ..Default::default()
            },
            restricted: ax.secure,
            field_values: ax.values,
            document: ax.document,
            x_page: ax.x_page,
            spans: ax.spans,
            targets: ax.targets,
            source: "Accessibility".into(),
            ..Default::default()
        }))
    }
    fn launch_info(&self, expected_browser: Option<u32>) -> Result<LaunchInfo> {
        Ok(decode(unsafe { rd_launch_info(expected_browser.unwrap_or(0)) }).unwrap_or_default())
    }
    fn launch_info_auto(&self) -> Result<LaunchInfo> {
        Ok(decode(unsafe { rd_launch_info(u32::MAX) }).unwrap_or_default())
    }
    fn open_app(&self, app: &str) -> Result<()> {
        if let Ok(c_app) = CString::new(app) {
            if unsafe { rd_open_app(c_app.as_ptr()) } {
                return Ok(());
            }
        }
        let status = std::process::Command::new("/usr/bin/open")
            .args(["-a", app])
            .status()
            .with_context(|| format!("Could not open {app}"))?;
        ensure!(status.success(), "Could not find or open {app}");
        Ok(())
    }
    fn hide_app(&self, app: &str) -> Result<bool> {
        let c_app = CString::new(app)?;
        Ok(unsafe { rd_hide_app(c_app.as_ptr()) })
    }
    fn window_action(&self, action: &str, display: Option<u32>) -> Result<String> {
        let code = match action {
            "left" => 1,
            "right" => 2,
            "maximize" => 3,
            "center" => 4,
            "minimize" => 5,
            "move_display" => 6,
            _ => bail!("Unknown window action"),
        };
        let win = top()?;
        ensure!(
            unsafe { rd_window_action(win.pid as i32, win.id as u32, code, display.unwrap_or(0)) },
            "Could not adjust the active window. Check Accessibility permission."
        );
        let label = match action {
            "left" => format!("Tiled {} to the left half.", win.app),
            "right" => format!("Tiled {} to the right half.", win.app),
            "maximize" => format!("Expanded {} to fill the screen.", win.app),
            "center" => format!("Centered {}.", win.app),
            "minimize" => format!("Minimized {}.", win.app),
            "move_display" => format!("Moved {} to the requested display.", win.app),
            _ => format!("Adjusted {}.", win.app),
        };
        Ok(label)
    }
    fn system_command(&self, raw: &str) -> Result<Option<String>> {
        let clean = raw
            .trim()
            .trim_matches(|c: char| c.is_ascii_punctuation() || c.is_whitespace())
            .to_lowercase();
        let run_osa = |script: &str| -> Result<()> {
            let ok = std::process::Command::new("/usr/bin/osascript")
                .args(["-e", script])
                .status()?
                .success();
            ensure!(ok, "System command failed");
            Ok(())
        };
        if matches!(
            clean.as_str(),
            "mute" | "mute volume" | "mute mac" | "mute audio"
        ) {
            if unsafe { rd_set_volume(0, 1) } < 0 {
                run_osa("set volume with output muted")?;
            }
            return Ok(Some("Muted system volume.".into()));
        }
        if matches!(
            clean.as_str(),
            "unmute" | "unmute volume" | "unmute mac" | "unmute audio"
        ) {
            if unsafe { rd_set_volume(0, 0) } < 0 {
                run_osa("set volume without output muted")?;
            }
            return Ok(Some("Unmuted system volume.".into()));
        }
        if matches!(
            clean.as_str(),
            "volume up" | "turn volume up" | "louder" | "turn up volume" | "turn up the volume"
        ) {
            let lvl = unsafe { rd_set_volume(2, 12) };
            if lvl >= 0 {
                return Ok(Some(format!("Raised volume to {lvl}%.")));
            }
            run_osa("set volume output volume ((output volume of (get volume settings)) + 12)")?;
            return Ok(Some("Raised system volume.".into()));
        }
        if matches!(
            clean.as_str(),
            "volume down"
                | "turn volume down"
                | "quieter"
                | "lower volume"
                | "turn down volume"
                | "turn down the volume"
        ) {
            let lvl = unsafe { rd_set_volume(2, -12) };
            if lvl >= 0 {
                return Ok(Some(format!("Lowered volume to {lvl}%.")));
            }
            run_osa("set volume output volume ((output volume of (get volume settings)) - 12)")?;
            return Ok(Some("Lowered system volume.".into()));
        }
        let vol_rest = clean
            .strip_prefix("set volume to ")
            .or_else(|| clean.strip_prefix("set the volume to "))
            .or_else(|| clean.strip_prefix("volume to "))
            .or_else(|| clean.strip_prefix("volume "));
        if let Some(rest) = vol_rest {
            if let Ok(lvl) = rest.trim().trim_end_matches('%').trim().parse::<u32>() {
                let clamped = lvl.min(100);
                if unsafe { rd_set_volume(1, clamped as i32) } < 0 {
                    run_osa(&format!("set volume output volume {clamped}"))?;
                }
                return Ok(Some(format!("Set volume to {clamped}%.")));
            }
        }
        if matches!(
            clean.as_str(),
            "dark mode"
                | "dark mode on"
                | "enable dark mode"
                | "turn on dark mode"
                | "switch to dark mode"
        ) {
            run_osa(
                r#"tell application "System Events" to tell appearance preferences to set dark mode to true"#,
            )?;
            return Ok(Some("Enabled dark mode.".into()));
        }
        if matches!(
            clean.as_str(),
            "light mode"
                | "dark mode off"
                | "disable dark mode"
                | "turn off dark mode"
                | "switch to light mode"
        ) {
            run_osa(
                r#"tell application "System Events" to tell appearance preferences to set dark mode to false"#,
            )?;
            return Ok(Some("Switched to light mode.".into()));
        }
        if matches!(clean.as_str(), "toggle dark mode" | "toggle appearance") {
            run_osa(
                r#"tell application "System Events" to tell appearance preferences to set dark mode to not dark mode"#,
            )?;
            return Ok(Some("Toggled dark mode.".into()));
        }
        Ok(None)
    }
    fn dispatch(&self, win: &WindowInfo, action: &Action, lock: &Interlock, t: u64) -> Result<()> {
        let check = || -> Result<()> {
            ensure!(lock.live(t), "Input stopped");
            Ok(())
        };
        check()?;
        match &action.gesture {
            Gesture::OpenUrl { url } => return self.open_url(url),
            Gesture::OpenApp { app } => return self.open_app(app),
            _ => {}
        }
        let (x, y) = action.target.rect.center();

        match unsafe { rd_hit(win.pid as i32, win.id as u32, x, y) } {
            0 => {}
            1 => bail!("Input monitor unavailable"),
            2 => bail!("Another app took focus"),
            3 => bail!("Move the floating controls away from the target"),
            4 => bail!("Another window of this app is in front"),
            5 => bail!("A different app is covering this control"),
            _ => bail!("No visible window at the target"),
        }
        let mouse = |kind, x, y, n| -> Result<()> {
            if kind != 1 {
                check()?;
            }
            ensure!(unsafe { rd_mouse(kind, x, y, n) }, "Pointer event failed");
            Ok(())
        };
        let click = |n| -> Result<()> {
            mouse(0, x, y, n)?;
            mouse(1, x, y, n)
        };
        let key = |code, cmd, text: &[u16]| -> Result<()> {
            check()?;
            ensure!(
                unsafe { rd_key(code, cmd, text.as_ptr(), text.len() as i32) },
                "Key event failed"
            );
            Ok(())
        };
        match &action.gesture {
            Gesture::Click => click(1)?,
            Gesture::Double => {
                click(1)?;
                thread::sleep(Duration::from_millis(20));
                click(2)?;
            }
            Gesture::Scroll { lines } => mouse(3, x, y, *lines)?,
            Gesture::Drag { to } => {
                let (a, b) = to.center();
                ensure!(
                    unsafe { rd_hit(win.pid as i32, win.id as u32, a, b) } == 0,
                    "Drop zone covered"
                );
                mouse(0, x, y, 1)?;
                let dist = ((a - x).hypot(b - y)).round() as usize;
                let steps = (dist / 80).clamp(5, 10);
                let mut last = (x, y);
                for i in 1..=steps {
                    let f = i as f64 / steps as f64;
                    let next = (x + (a - x) * f, y + (b - y) * f);
                    if mouse(2, next.0, next.1, 1).is_err() {
                        break;
                    }
                    last = next;
                    thread::sleep(Duration::from_millis(4));
                }
                mouse(1, last.0, last.1, 1)?;
                check()?;
            }
            Gesture::Enter => key(36, false, &[])?,
            Gesture::Shortcut { key: k } => {
                let (code, cmd) = match k.as_str() {
                    "find" => (3, true),
                    "select_all" => (0, true),
                    "copy" => (8, true),
                    "paste" => (9, true),
                    "undo" => (6, true),
                    "save" => (1, true),
                    "address_bar" => (37, true),
                    "new_tab" => (17, true),
                    "close_tab" => (13, true),
                    "reload" => (15, true),
                    "back" => (33, true),
                    "forward" => (30, true),
                    "tab" => (48, false),
                    "escape" => (53, false),
                    "enter" => (36, false),
                    "backspace" => (51, false),
                    "space" => (49, false),
                    "up" => (126, false),
                    "down" => (125, false),
                    "left" => (123, false),
                    "right" => (124, false),
                    _ => bail!("Unknown shortcut"),
                };
                key(code, cmd, &[])?;
            }
            Gesture::Type { text, submit } => {
                click(1)?;
                if action.target.role == "GrokComposer" {
                    thread::sleep(Duration::from_millis(25));
                    let current = top()?;
                    ensure!(
                        current.id == win.id
                            && current.pid == win.pid
                            && current.bounds == win.bounds
                            && (current.title.is_empty() || current.title == win.title),
                        "Typing destination changed"
                    );
                    let chars = text.encode_utf16().collect::<Vec<_>>();
                    for insert in [true, false] {
                        let mut ok = false;
                        for wait in [0, 20, 50, 100, 200] {
                            if wait > 0 {
                                thread::sleep(Duration::from_millis(wait));
                            }
                            check()?;
                            let result = unsafe {
                                rd_grok_prompt(
                                    win.pid as i32,
                                    chars.as_ptr(),
                                    chars.len() as i32,
                                    insert,
                                )
                            };
                            ensure!(
                                result >= 0,
                                "Grok changed before the edit. No prompt submitted."
                            );
                            if result == 1 {
                                ok = true;
                                break;
                            }
                        }
                        ensure!(
                            ok,
                            "Could not verify the text in Grok. No prompt submitted."
                        );
                        if insert {
                            let mut batch = Vec::with_capacity(16);
                            for ch in text.chars() {
                                if batch.len() + ch.len_utf16() > 16 {
                                    key(0, false, &batch)?;
                                    batch.clear();
                                }
                                batch.extend_from_slice(ch.encode_utf16(&mut [0; 2]));
                            }
                            if !batch.is_empty() {
                                key(0, false, &batch)?;
                            }
                        }
                    }
                    if *submit {
                        key(36, false, &[])?;
                    }
                    return Ok(());
                }
                let focused = || {
                    for pause in [0, 12, 28, 55, 110] {
                        if pause > 0 {
                            thread::sleep(Duration::from_millis(pause));
                        }
                        if !lock.live(t) {
                            return false;
                        }
                        if unsafe { rd_text_focus(win.pid as i32, x, y) } {
                            return true;
                        }
                    }
                    false
                };
                ensure!(focused(), "Typing destination is not a verified text field");
                let current = top()?;
                ensure!(
                    current.id == win.id
                        && current.pid == win.pid
                        && current.bounds == win.bounds
                        && (current.title.is_empty() || current.title == win.title),
                    "Typing destination changed"
                );
                let mut batch = Vec::with_capacity(16);
                let mut sent_chars = 0usize;
                for ch in text.chars() {
                    if batch.len() + ch.len_utf16() > 16 {
                        key(0, false, &batch)?;
                        batch.clear();
                        sent_chars += 16;
                        if sent_chars.is_multiple_of(64) {
                            ensure!(focused(), "Typing destination is not a verified text field");
                        }
                    }
                    batch.extend_from_slice(ch.encode_utf16(&mut [0; 2]));
                }
                if !batch.is_empty() {
                    key(0, false, &batch)?;
                }
                if *submit {
                    thread::sleep(Duration::from_millis(18));
                    let current = top()?;
                    ensure!(
                        current.id == win.id && current.pid == win.pid && focused(),
                        "Typing destination changed before Enter"
                    );
                    key(36, false, &[])?;
                }
            }
            Gesture::OpenUrl { .. } | Gesture::OpenApp { .. } => {}
        }
        Ok(())
    }
}
