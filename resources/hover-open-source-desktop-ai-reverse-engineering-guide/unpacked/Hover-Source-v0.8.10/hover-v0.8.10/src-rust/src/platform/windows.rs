use super::*;
use crate::guard::{private_frame, private_window};
use ::windows::{
    core::{Interface, PWSTR},
    Graphics::Imaging::{BitmapPixelFormat, SoftwareBitmap},
    Media::Ocr::OcrEngine,
    Storage::Streams::DataWriter,
    Win32::{
        Foundation::{CloseHandle, HINSTANCE, HMODULE, HWND, LPARAM, LRESULT, POINT, RECT, WPARAM},
        Graphics::{
            Direct3D::D3D_DRIVER_TYPE_HARDWARE,
            Direct3D11::*,
            Dwm::{DwmGetWindowAttribute, DWMWA_CLOAKED, DWMWA_EXTENDED_FRAME_BOUNDS},
            Dxgi::*,
        },
        System::{Com::*, LibraryLoader::GetModuleHandleW, Threading::*},
        UI::{Accessibility::*, Input::KeyboardAndMouse::*, WindowsAndMessaging::*},
    },
};
use anyhow::{bail, Context};
use base64::{engine::general_purpose::STANDARD, Engine};
use image::{codecs::jpeg::JpegEncoder, RgbImage};
use std::{
    mem::size_of,
    sync::{
        atomic::{AtomicBool, Ordering},
        OnceLock,
    },
    thread,
    time::{Duration, Instant},
};

static LOCK: OnceLock<Arc<Interlock>> = OnceLock::new();
static RUNNING: AtomicBool = AtomicBool::new(false);
static ESC_HELD: AtomicBool = AtomicBool::new(false);
const TAG: usize = 0x52444658;
pub(crate) fn region() -> String {
    ::windows::Globalization::GeographicRegion::new()
        .and_then(|r| r.CodeTwoLetter())
        .map(|code| code.to_string_lossy())
        .unwrap_or_default()
}
#[derive(Default)]
pub struct Native;
fn hwnd(w: &WindowInfo) -> HWND {
    HWND(w.id as usize as *mut _)
}
fn rect(r: RECT) -> Rect {
    Rect {
        x: r.left as f64,
        y: r.top as f64,
        w: (r.right - r.left) as f64,
        h: (r.bottom - r.top) as f64,
    }
}
/// The visible frame of a window. `GetWindowRect` includes an invisible
/// resize border, which puts a maximized window a few pixels off its display.
unsafe fn frame_rect(w: HWND) -> Option<RECT> {
    let mut r = RECT::default();
    if DwmGetWindowAttribute(
        w,
        DWMWA_EXTENDED_FRAME_BOUNDS,
        (&mut r as *mut RECT).cast(),
        size_of::<RECT>() as u32,
    )
    .is_ok()
        && r.right > r.left
        && r.bottom > r.top
    {
        return Some(r);
    }
    GetWindowRect(w, &mut r).is_ok().then_some(r)
}
/// Cloaked windows (other virtual desktops, suspended store apps) are listed
/// as visible but draw nothing.
unsafe fn cloaked(w: HWND) -> bool {
    let mut state = 0u32;
    DwmGetWindowAttribute(
        w,
        DWMWA_CLOAKED,
        (&mut state as *mut u32).cast(),
        size_of::<u32>() as u32,
    )
    .is_ok()
        && state != 0
}
unsafe fn click_through(w: HWND) -> bool {
    let style = GetWindowLongW(w, GWL_EXSTYLE) as u32;
    style & WS_EX_TRANSPARENT.0 != 0 && style & WS_EX_LAYERED.0 != 0
}
unsafe fn pid(w: HWND) -> u32 {
    let mut p = 0;
    GetWindowThreadProcessId(w, Some(&mut p));
    p
}
unsafe fn owner(w: HWND) -> String {
    let mut buf = [0u16; 2048];
    let mut len = buf.len() as u32;
    if let Ok(h) = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid(w)) {
        let ok =
            QueryFullProcessImageNameW(h, PROCESS_NAME_WIN32, PWSTR(buf.as_mut_ptr()), &mut len);
        let _ = CloseHandle(h);
        if ok.is_ok() {
            return String::from_utf16_lossy(&buf[..len as usize])
                .rsplit('\\')
                .next()
                .unwrap_or("Application")
                .to_owned();
        }
    }
    let len = GetClassNameW(w, &mut buf);
    String::from_utf16_lossy(&buf[..len as usize])
}
unsafe fn foreground() -> Result<WindowInfo> {
    let mut w = GetForegroundWindow();
    for _ in 0..128 {
        let id = pid(w);
        if id != 0
            && id != GetCurrentProcessId()
            && IsWindowVisible(w).as_bool()
            && !IsIconic(w).as_bool()
        {
            if let Some(r) =
                frame_rect(w).filter(|r| r.right - r.left > 96 && r.bottom - r.top > 60)
            {
                let mut buf = [0; 1024];
                let count = GetWindowTextW(w, &mut buf);
                return Ok(WindowInfo {
                    id: w.0 as u64,
                    pid: id,
                    title: String::from_utf16_lossy(&buf[..count as usize]),
                    app: owner(w),
                    bounds: rect(r),
                });
            }
        }
        w = GetWindow(w, GW_HWNDNEXT)?;
    }
    bail!("Choose an application window")
}
struct Apartment {
    owned: bool,
}
impl Apartment {
    unsafe fn open() -> Result<Self> {
        let hr = CoInitializeEx(None, COINIT_MULTITHREADED);
        if hr.is_ok() {
            Ok(Self { owned: true })
        } else if hr == ::windows::Win32::Foundation::RPC_E_CHANGED_MODE {
            Ok(Self { owned: false })
        } else {
            Err(anyhow::anyhow!(hr.message()))
        }
    }
}
impl Drop for Apartment {
    fn drop(&mut self) {
        if self.owned {
            unsafe { CoUninitialize() }
        }
    }
}

// Read only the visible browser document in the pinned foreground window.
// Address fields can contain an unsubmitted draft. Never use one as proof.
unsafe fn browser_document(win: &WindowInfo) -> Result<String> {
    let _init = Apartment::open()?;
    let api: IUIAutomation = CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER)?;
    let root = api.ElementFromHandle(hwnd(win))?;
    let walker = api.ControlViewWalker()?;
    let start = Instant::now();
    let mut queue = std::collections::VecDeque::from([root]);
    let mut remaining = 320;
    while let Some(e) = queue.pop_front() {
        if start.elapsed() > Duration::from_millis(220) {
            break;
        }
        let Ok(kind) = e.CurrentControlType() else {
            continue;
        };
        if kind == UIA_DocumentControlTypeId {
            if e.CurrentIsOffscreen()?.as_bool()
                || !rect(e.CurrentBoundingRectangle()?).contains(win.bounds.center())
            {
                continue;
            }
            let value = e
                .GetCurrentPatternAs::<IUIAutomationValuePattern>(UIA_ValuePatternId)
                .and_then(|p| p.CurrentValue())
                .or_else(|_| {
                    e.GetCurrentPatternAs::<IUIAutomationLegacyIAccessiblePattern>(
                        UIA_LegacyIAccessiblePatternId,
                    )?
                    .CurrentValue()
                })?
                .to_string();
            ensure!(
                GetForegroundWindow() == hwnd(win) && pid(hwnd(win)) == win.pid,
                "Focus changed"
            );
            if value.starts_with("https://") || value.starts_with("http://") {
                return Ok(value);
            }
            break;
        }
        if [
            UIA_ToolBarControlTypeId,
            UIA_TabItemControlTypeId,
            UIA_MenuControlTypeId,
            UIA_ButtonControlTypeId,
            UIA_EditControlTypeId,
            UIA_ComboBoxControlTypeId,
        ]
        .contains(&kind)
        {
            continue;
        }
        let mut next = walker.GetFirstChildElement(&e);
        while let Ok(child) = next {
            if remaining == 0 || start.elapsed() > Duration::from_millis(220) {
                break;
            }
            remaining -= 1;
            next = walker.GetNextSiblingElement(&child);
            queue.push_back(child);
        }
    }
    Ok(String::new())
}

unsafe fn scan(win: &WindowInfo) -> Result<Frame> {
    let _init = Apartment::open()?;
    let now = Instant::now();
    let api: IUIAutomation = CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER)?;
    let root = api.ElementFromHandle(hwnd(win))?;
    let elements = root.FindAll(TreeScope_Descendants, &api.CreateTrueCondition()?)?;
    let mut f = Frame {
        window: win.clone(),
        source: "UI Automation".into(),
        ..Default::default()
    };
    let n = elements.Length()?;
    for i in 0..n.min(2000) {
        let Ok(e) = elements.GetElement(i) else {
            continue;
        };
        if e.CurrentIsPassword().is_ok_and(|b| b.as_bool()) {
            f.restricted = true;
            continue;
        }
        let kind = e.CurrentControlType().unwrap_or_default();
        let edit = kind == UIA_EditControlTypeId || kind == UIA_ComboBoxControlTypeId;
        let name = e.CurrentName().unwrap_or_default().to_string();
        let b = rect(e.CurrentBoundingRectangle().unwrap_or_default());
        if f.document.is_none()
            && kind == UIA_DocumentControlTypeId
            && b.valid()
            && win.bounds.contains(b.center())
        {
            f.document = Some(b);
        }
        if edit && b.valid() && win.bounds.contains(b.center()) {
            if let Ok(field) =
                e.GetCurrentPatternAs::<IUIAutomationValuePattern>(UIA_ValuePatternId)
            {
                if let Ok(value) = field.CurrentValue() {
                    f.field_values.push(short(&value.to_string(), 1600));
                }
            }
        }
        let interactive = edit
            || [
                UIA_ButtonControlTypeId,
                UIA_RadioButtonControlTypeId,
                UIA_ListItemControlTypeId,
                UIA_HyperlinkControlTypeId,
                UIA_TreeItemControlTypeId,
                UIA_SplitButtonControlTypeId,
                UIA_TabItemControlTypeId,
                UIA_CheckBoxControlTypeId,
                UIA_MenuItemControlTypeId,
                UIA_SliderControlTypeId,
            ]
            .contains(&kind);
        if interactive
            && b.valid()
            && win.bounds.contains(b.center())
            && e.CurrentIsEnabled().is_ok_and(|b| b.as_bool())
            && !e.CurrentIsOffscreen().is_ok_and(|b| b.as_bool())
        {
            let role = if edit {
                "textbox"
            } else if kind == UIA_HyperlinkControlTypeId {
                "link"
            } else {
                "button"
            };
            f.targets.push(Target {
                role: role.into(),
                label: if name.is_empty() && edit {
                    "Text field".into()
                } else {
                    short(&name, 420)
                },
                rect: b,
                editable: edit,
                ..Default::default()
            })
        } else if !name.is_empty() {
            f.spans.push(Span {
                text: short(&name, 1600),
                rect: b,
            });
        }
    }
    if n > 2000 {
        f.source.push_str(" (partial)")
    }
    f.clocks.ax_scan = elapsed(now);
    Ok(f)
}

struct FrameLease(IDXGIOutputDuplication);
impl Drop for FrameLease {
    fn drop(&mut self) {
        unsafe {
            let _ = self.0.ReleaseFrame();
        }
    }
}
unsafe fn picture(win: &WindowInfo) -> Result<(Vec<u8>, i32, i32)> {
    // Refuse a crop if a foreign window is above the target. The app's own windows
    // are excluded with display affinity when they are created.
    let mut w = GetTopWindow(None)?;
    for _ in 0..256 {
        if w == hwnd(win) {
            break;
        }
        if pid(w) != GetCurrentProcessId() {
            if let Some(other) = frame_rect(w) {
                ensure!(
                    !covers(
                        rect(other),
                        win.bounds,
                        IsWindowVisible(w).as_bool() && !IsIconic(w).as_bool(),
                        cloaked(w),
                        click_through(w),
                    ),
                    "Move covering windows away before screen capture"
                );
            }
        }
        w = GetWindow(w, GW_HWNDNEXT)?;
    }
    ensure!(w == hwnd(win), "Target unavailable");
    let mut device = None;
    let mut ctx = None;
    D3D11CreateDevice(
        None,
        D3D_DRIVER_TYPE_HARDWARE,
        HMODULE::default(),
        D3D11_CREATE_DEVICE_BGRA_SUPPORT,
        None,
        D3D11_SDK_VERSION,
        Some(&mut device),
        None,
        Some(&mut ctx),
    )?;
    let dev = device.context("No graphics device")?;
    let ctx = ctx.context("No graphics context")?;
    let adapter = dev.cast::<IDXGIDevice>()?.GetAdapter()?;
    let b = win.bounds;
    for index in 0..16 {
        let Ok(output) = adapter.EnumOutputs(index) else {
            break;
        };
        let desc = output.GetDesc()?;
        let screen = rect(desc.DesktopCoordinates);
        if !screen.contains(b.center()) {
            continue;
        }
        let (left, top, width, height) =
            capture_crop(b, screen).context("Keep the target window on one display")?;
        let duplication = output.cast::<IDXGIOutput1>()?.DuplicateOutput(&dev)?;
        let mut info = DXGI_OUTDUPL_FRAME_INFO::default();
        let mut res = None;
        duplication.AcquireNextFrame(480, &mut info, &mut res)?;
        let _lease = FrameLease(duplication);
        let src: ID3D11Texture2D = res.context("No desktop frame")?.cast()?;
        let mut td = D3D11_TEXTURE2D_DESC::default();
        src.GetDesc(&mut td);
        ensure!(
            td.Width == screen.w as u32 && td.Height == screen.h as u32,
            "Unsupported display rotation"
        );
        td.Width = width as u32;
        td.Height = height as u32;
        td.Usage = D3D11_USAGE_STAGING;
        td.CPUAccessFlags = D3D11_CPU_ACCESS_READ.0 as u32;
        td.BindFlags = 0;
        td.MiscFlags = 0;
        let mut sm = None;
        dev.CreateTexture2D(&td, None, Some(&mut sm))?;
        let dst = sm.context("Missing staging surface")?;
        let region = D3D11_BOX {
            left: left as u32,
            top: top as u32,
            front: 0,
            right: (left + width) as u32,
            bottom: (top + height) as u32,
            back: 1,
        };
        ctx.CopySubresourceRegion(&dst, 0, 0, 0, 0, &src, 0, Some(&region));
        let mut map = D3D11_MAPPED_SUBRESOURCE::default();
        ctx.Map(&dst, 0, D3D11_MAP_READ, 0, Some(&mut map))?;
        let mut pixels = Vec::with_capacity(width as usize * height as usize * 4);
        for y in 0..height as usize {
            let ptr = map.pData.cast::<u8>().add(y * map.RowPitch as usize);
            pixels.extend_from_slice(std::slice::from_raw_parts(ptr, width as usize * 4));
        }
        ctx.Unmap(&dst, 0);
        return Ok((pixels, width, height));
    }
    bail!("Display unavailable")
}
fn ocr(f: &mut Frame, bytes: &[u8], w: i32, h: i32) -> Result<()> {
    let _com = unsafe { Apartment::open()? };
    let writer = DataWriter::new()?;
    writer.WriteBytes(bytes)?;
    let bitmap = SoftwareBitmap::CreateCopyFromBuffer(
        &writer.DetachBuffer()?,
        BitmapPixelFormat::Bgra8,
        w,
        h,
    )?;
    let result = OcrEngine::TryCreateFromUserProfileLanguages()?
        .RecognizeAsync(&bitmap)?
        .join()?;
    for line in result.Lines()? {
        let (mut x, mut y, mut right, mut bottom) = (f64::MAX, f64::MAX, 0_f64, 0_f64);
        for word in line.Words()? {
            let r = word.BoundingRect()?;
            x = x.min(r.X as f64);
            y = y.min(r.Y as f64);
            right = right.max((r.X + r.Width) as f64);
            bottom = bottom.max((r.Y + r.Height) as f64);
        }
        let rect = Rect {
            x: f.window.bounds.x + x,
            y: f.window.bounds.y + y,
            w: right - x,
            h: bottom - y,
        };
        add_word(
            f,
            Target {
                role: "ocr".into(),
                rect,
                label: line.Text()?.to_string(),
                ..Default::default()
            },
        );
    }
    f.source.push_str(" + OCR");
    Ok(())
}
fn jpeg(bytes: &[u8], w: i32, h: i32) -> Result<String> {
    let rgb = RgbImage::from_raw(
        w as u32,
        h as u32,
        bytes
            .as_chunks::<4>()
            .0
            .iter()
            .flat_map(|b| [b[2], b[1], b[0]])
            .collect(),
    )
    .context("Invalid texture")?;
    let small = image::DynamicImage::ImageRgb8(rgb).thumbnail(1024, 1024);
    let mut buf = Vec::new();
    JpegEncoder::new_with_quality(&mut buf, 65).encode_image(&small)?;
    Ok(STANDARD.encode(buf))
}
unsafe extern "system" fn keyboard(code: i32, w: WPARAM, l: LPARAM) -> LRESULT {
    if code >= 0 {
        let e = &*(l.0 as *const KBDLLHOOKSTRUCT);
        if e.dwExtraInfo != TAG {
            let esc = e.vkCode == VK_ESCAPE.0 as u32;
            if matches!(w.0 as u32, WM_KEYDOWN | WM_SYSKEYDOWN) {
                if !esc || !ESC_HELD.swap(true, Ordering::SeqCst) {
                    if let Some(k) = LOCK.get() {
                        k.event(esc);
                    }
                }
            } else if esc {
                ESC_HELD.store(false, Ordering::SeqCst);
            }
        }
    }
    CallNextHookEx(None, code, w, l)
}
unsafe extern "system" fn pointer(code: i32, w: WPARAM, l: LPARAM) -> LRESULT {
    if code >= 0 && (*(l.0 as *const MSLLHOOKSTRUCT)).dwExtraInfo != TAG {
        if let Some(k) = LOCK.get() {
            k.event(false);
        }
    }
    CallNextHookEx(None, code, w, l)
}
unsafe fn listen() -> Result<()> {
    let module = HINSTANCE(GetModuleHandleW(None)?.0);
    let keys = SetWindowsHookExW(WH_KEYBOARD_LL, Some(keyboard), Some(module), 0)?;
    let pointer = match SetWindowsHookExW(WH_MOUSE_LL, Some(pointer), Some(module), 0) {
        Ok(hook) => hook,
        Err(err) => {
            let _ = UnhookWindowsHookEx(keys);
            return Err(err.into());
        }
    };
    RUNNING.store(true, Ordering::Release);
    let mut m = MSG::default();
    while GetMessageW(&mut m, None, 0, 0).0 > 0 {
        let _ = TranslateMessage(&m);
        DispatchMessageW(&m);
    }
    RUNNING.store(false, Ordering::Release);
    if let Some(l) = LOCK.get() {
        l.stop()
    }
    let _ = UnhookWindowsHookEx(keys);
    let _ = UnhookWindowsHookEx(pointer);
    Ok(())
}

fn send(inputs: &[INPUT]) -> Result<()> {
    ensure!(
        unsafe { SendInput(inputs, size_of::<INPUT>() as i32) } == inputs.len() as u32,
        "Input blocked by desktop privileges"
    );
    Ok(())
}
fn key(code: VIRTUAL_KEY, unicode: u16, up: bool) -> INPUT {
    let mut flag = KEYBD_EVENT_FLAGS(0);
    if up {
        flag |= KEYEVENTF_KEYUP
    }
    if unicode != 0 {
        flag |= KEYEVENTF_UNICODE
    }
    INPUT {
        r#type: INPUT_KEYBOARD,
        Anonymous: INPUT_0 {
            ki: KEYBDINPUT {
                wVk: code,
                wScan: unicode,
                dwFlags: flag,
                time: 0,
                dwExtraInfo: TAG,
            },
        },
    }
}
fn mouse(flags: MOUSE_EVENT_FLAGS, x: f64, y: f64, data: i32) -> INPUT {
    let (ox, oy, w, h) = unsafe {
        (
            GetSystemMetrics(SM_XVIRTUALSCREEN),
            GetSystemMetrics(SM_YVIRTUALSCREEN),
            GetSystemMetrics(SM_CXVIRTUALSCREEN),
            GetSystemMetrics(SM_CYVIRTUALSCREEN),
        )
    };
    let value =
        |v: f64, o: i32, n: i32| ((v - o as f64) * 65535. / (n - 1).max(1) as f64).round() as i32;
    INPUT {
        r#type: INPUT_MOUSE,
        Anonymous: INPUT_0 {
            mi: MOUSEINPUT {
                dx: value(x, ox, w),
                dy: value(y, oy, h),
                mouseData: data as u32,
                dwFlags: flags | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
                time: 0,
                dwExtraInfo: TAG,
            },
        },
    }
}
// Hand URLs to the Windows shell as one Unicode argument. Never put a
// search query, application name or URL into a command interpreter.
fn valid_http_url(url: &str) -> Result<()> {
    let parsed = reqwest::Url::parse(url).context("Invalid URL")?;
    ensure!(
        matches!(parsed.scheme(), "http" | "https")
            && !url.starts_with('-')
            && !url.contains('"')
            && !url.chars().any(|c| c.is_control() || c.is_whitespace()),
        "Use an http or https URL"
    );
    Ok(())
}
fn launch(name: &str, arg: Option<&str>) -> Result<()> {
    use ::windows::{core::PCWSTR, Win32::UI::Shell::ShellExecuteW};
    ensure!(
        !name.contains('\0') && !name.chars().any(|c| c.is_control()),
        "Invalid destination"
    );
    let file: Vec<u16> = name.encode_utf16().chain([0]).collect();
    let params = match arg {
        Some(value) => {
            ensure!(
                !value.contains('"') && !value.chars().any(|c| c.is_control()),
                "Invalid destination argument"
            );
            Some(
                format!("\"{value}\"")
                    .encode_utf16()
                    .chain([0])
                    .collect::<Vec<_>>(),
            )
        }
        None => None,
    };
    let result = unsafe {
        ShellExecuteW(
            None,
            PCWSTR::null(),
            PCWSTR(file.as_ptr()),
            params
                .as_ref()
                .map_or(PCWSTR::null(), |s| PCWSTR(s.as_ptr())),
            PCWSTR::null(),
            SW_SHOWNORMAL,
        )
    };
    ensure!(
        (result.0 as isize) > 32,
        "Windows could not open that destination. Check the selected application."
    );
    Ok(())
}
fn executable(app: &str) -> Result<String> {
    let lower = app.to_ascii_lowercase();
    Ok(match lower.trim_end_matches(".exe") {
        "google chrome" | "chrome" => "chrome.exe".into(),
        "microsoft edge" | "edge" | "msedge" => "msedge.exe".into(),
        "brave browser" | "brave" => "brave.exe".into(),
        "calculator" | "calc" => "calc.exe".into(),
        "file explorer" | "explorer" => "explorer.exe".into(),
        "safari" => bail!("Safari is unavailable on Windows. Choose an installed browser."),
        _ => {
            let stem = app.strip_suffix(".exe").unwrap_or(app);
            ensure!(
                !stem.contains('.')
                    && !stem.is_empty()
                    && stem
                        .chars()
                        .all(|c| c.is_alphanumeric() || matches!(c, ' ' | '-' | '_')),
                "Choose an installed application by name"
            );
            format!("{stem}.exe")
        }
    })
}
impl DesktopDriver for Native {
    fn permissions(&self) -> Permissions {
        Permissions {
            capture: unsafe { !GetForegroundWindow().is_invalid() },
            accessibility: unsafe { !GetForegroundWindow().is_invalid() },
            monitor: RUNNING.load(Ordering::Acquire),
            monitor_allowed: true,
            microphone: false,
        }
    }
    fn permissions_page(&self, kind: &str) -> Result<()> {
        let uri = match kind {
            "microphone" => "ms-settings:privacy-microphone",
            "capture" => "ms-settings:privacy-graphicscaptureprogrammatic",
            "monitor" | "accessibility" => "ms-settings:easeofaccess-keyboard",
            _ => bail!("Unknown permission"),
        };
        std::process::Command::new("explorer.exe")
            .arg(uri)
            .spawn()?;
        Ok(())
    }
    fn monitor(&self, lock: Arc<Interlock>) -> Result<()> {
        static STARTING: std::sync::Mutex<()> = std::sync::Mutex::new(());
        let _guard = STARTING.lock().unwrap();
        if let Some(existing) = LOCK.get() {
            ensure!(Arc::ptr_eq(&lock, existing), "Monitor already attached");
            if self.permissions().monitor {
                return Ok(());
            }
        } else {
            let _ = LOCK.set(lock);
        }
        thread::spawn(|| unsafe {
            let _ = listen();
        });
        for _ in 0..120 {
            if self.permissions().monitor {
                return Ok(());
            }
            thread::sleep(Duration::from_millis(4))
        }
        bail!("Keyboard and mouse hooks unavailable")
    }
    fn observe(&self, pixels: bool) -> Result<Frame> {
        let win = unsafe { foreground()? };
        ensure!(
            !private_window(&win),
            "Incognito or private window excluded"
        );
        let mut f = unsafe { scan(&win) }.unwrap_or_else(|_| Frame {
            window: win.clone(),
            source: "Screen".into(),
            ..Default::default()
        });
        ensure!(!private_frame(&f), "Incognito or private window excluded");
        let weak = needs_ocr(&f);
        if !f.restricted && (pixels || weak) {
            let start = Instant::now();
            match unsafe { picture(&win) } {
                Ok((bytes, w, h)) => {
                    let encoded = jpeg(&bytes, w, h)?;
                    if weak {
                        let _ = ocr(&mut f, &bytes, w, h);
                        f.observe_visual(&encoded);
                    }
                    if pixels {
                        f.jpeg = encoded;
                    }
                }
                Err(e) if f.targets.is_empty() => return Err(e),
                Err(_) => f.source.push_str(" (pixels withheld)"),
            }
            f.clocks.capture = elapsed(start);
        }
        ensure!(
            same_window(&unsafe { foreground()? }, &win),
            "Window changed during scan"
        );
        grid(&mut f);
        annotate(&mut f);
        f.index()?;
        Ok(f)
    }
    fn focus(&self, w: &WindowInfo) -> Result<()> {
        ensure!(same_window(&unsafe { foreground()? }, w), "Window changed");
        if unsafe { GetForegroundWindow() } != hwnd(w) {
            ensure!(
                unsafe { SetForegroundWindow(hwnd(w)) }.as_bool(),
                "Return to the selected window"
            )
        }
        Ok(())
    }
    fn open_url(&self, url: &str) -> Result<()> {
        valid_http_url(url)?;
        launch(url, None)
    }
    fn open_url_in(&self, url: &str, browser: Option<&str>) -> Result<()> {
        valid_http_url(url)?;
        if let Some(browser) = browser {
            launch(&executable(browser)?, Some(url))
        } else {
            self.open_url(url)
        }
    }
    fn launch_info_auto(&self) -> Result<LaunchInfo> {
        let win = unsafe { foreground()? };
        if unsafe { GetForegroundWindow() } != hwnd(&win) {
            return Ok(LaunchInfo::default());
        }
        let read = crate::navigation::is_browser(&win.app);
        let document = if read && !private_window(&win) {
            unsafe { browser_document(&win) }.unwrap_or_default()
        } else {
            String::new()
        };
        Ok(LaunchInfo {
            app: win.app,
            pid: win.pid,
            title: if read { win.title } else { String::new() },
            document,
            window: 0,
        })
    }
    fn launch_info(&self, expected_browser: Option<u32>) -> Result<LaunchInfo> {
        let win = unsafe { foreground()? };
        if unsafe { GetForegroundWindow() } != hwnd(&win) {
            return Ok(LaunchInfo::default());
        }
        let read = expected_browser == Some(win.pid) && crate::navigation::is_browser(&win.app);
        let document = if read && !private_window(&win) {
            unsafe { browser_document(&win) }.unwrap_or_default()
        } else {
            String::new()
        };
        Ok(LaunchInfo {
            app: win.app,
            pid: win.pid,
            title: if read { win.title } else { String::new() },
            document,
            window: 0,
        })
    }
    fn open_app(&self, app: &str) -> Result<()> {
        launch(&executable(app)?, None)
    }
    fn dispatch(&self, w: &WindowInfo, a: &Action, l: &Interlock, t: u64) -> Result<()> {
        match &a.gesture {
            Gesture::OpenUrl { url } => {
                ensure!(l.live(t), "Input stopped");
                return self.open_url(url);
            }
            Gesture::OpenApp { app } => {
                ensure!(l.live(t), "Input stopped");
                return self.open_app(app);
            }
            _ => {}
        }
        let check = || -> Result<()> {
            ensure!(
                l.live(t)
                    && RUNNING.load(Ordering::Acquire)
                    && unsafe { GetForegroundWindow() } == hwnd(w),
                "Stopped, paused or focus changed"
            );
            Ok(())
        };
        let hit = |r: Rect| -> Result<()> {
            let (x, y) = r.center();
            let target = unsafe {
                GetAncestor(
                    WindowFromPoint(POINT {
                        x: x.round() as i32,
                        y: y.round() as i32,
                    }),
                    GA_ROOT,
                )
            };
            ensure!(target == hwnd(w), "Target covered");
            Ok(())
        };
        check()?;
        hit(a.target.rect)?;
        let (x, y) = a.target.rect.center();
        let click = || -> Result<()> {
            check()?;
            send(&[
                mouse(MOUSEEVENTF_MOVE, x, y, 0),
                mouse(MOUSEEVENTF_LEFTDOWN, x, y, 0),
                mouse(MOUSEEVENTF_LEFTUP, x, y, 0),
            ])
        };
        match &a.gesture {
            Gesture::Click => click()?,
            Gesture::Double => {
                click()?;
                thread::sleep(Duration::from_millis(36));
                click()?;
            }
            Gesture::Enter => send(&[key(VK_RETURN, 0, false), key(VK_RETURN, 0, true)])?,
            Gesture::Scroll { lines } => send(&[
                mouse(MOUSEEVENTF_MOVE, x, y, 0),
                mouse(MOUSEEVENTF_WHEEL, x, y, lines * 120),
            ])?,
            Gesture::Type { text, submit } => {
                click()?;
                thread::sleep(Duration::from_millis(45));
                check()?;
                let _com = unsafe { Apartment::open()? };
                let validate_field = || -> Result<()> {
                    unsafe {
                        let api: IUIAutomation =
                            CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER)?;
                        let focused = api.GetFocusedElement()?;
                        ensure!(
                            [UIA_EditControlTypeId, UIA_ComboBoxControlTypeId]
                                .contains(&focused.CurrentControlType()?)
                                && !focused.CurrentIsPassword()?.as_bool()
                                && rect(focused.CurrentBoundingRectangle()?).contains((x, y)),
                            "Typing destination changed"
                        );
                        Ok(())
                    }
                };
                validate_field()?;
                for (i, c) in text.encode_utf16().enumerate() {
                    check()?;
                    if i > 0 && i % 16 == 0 {
                        validate_field()?;
                    }
                    send(&[key(VIRTUAL_KEY(0), c, false), key(VIRTUAL_KEY(0), c, true)])?;
                }
                if *submit {
                    thread::sleep(Duration::from_millis(35));
                    check()?;
                    validate_field()?;
                    send(&[key(VK_RETURN, 0, false), key(VK_RETURN, 0, true)])?;
                }
            }
            Gesture::Drag { to } => {
                hit(*to)?;
                let (tx, ty) = to.center();
                send(&[
                    mouse(MOUSEEVENTF_MOVE, x, y, 0),
                    mouse(MOUSEEVENTF_LEFTDOWN, x, y, 0),
                ])?;
                let mut error = None;
                let mut last = (x, y);
                for i in 1..=12 {
                    let u = i as f64 / 12.;
                    let next = (x + (tx - x) * u, y + (ty - y) * u);
                    if let Err(e) =
                        check().and_then(|_| send(&[mouse(MOUSEEVENTF_MOVE, next.0, next.1, 0)]))
                    {
                        error = Some(e);
                        break;
                    }
                    last = next;
                    thread::sleep(Duration::from_millis(6));
                }
                send(&[mouse(MOUSEEVENTF_LEFTUP, last.0, last.1, 0)])?;
                if let Some(e) = error {
                    return Err(e);
                }
            }
            Gesture::Shortcut { key: name } => {
                let (k, ctrl, alt) = match name.as_str() {
                    "copy" => (VK_C, true, false),
                    "paste" => (VK_V, true, false),
                    "select_all" => (VK_A, true, false),
                    "save" => (VK_S, true, false),
                    "undo" => (VK_Z, true, false),
                    "find" => (VK_F, true, false),
                    "address_bar" => (VK_L, true, false),
                    "new_tab" => (VK_T, true, false),
                    "close_tab" => (VK_W, true, false),
                    "reload" => (VK_R, true, false),
                    "back" => (VK_LEFT, false, true),
                    "forward" => (VK_RIGHT, false, true),
                    "tab" => (VK_TAB, false, false),
                    "escape" => (VK_ESCAPE, false, false),
                    "enter" => (VK_RETURN, false, false),
                    "backspace" => (VK_BACK, false, false),
                    "space" => (VK_SPACE, false, false),
                    "up" => (VK_UP, false, false),
                    "down" => (VK_DOWN, false, false),
                    "left" => (VK_LEFT, false, false),
                    "right" => (VK_RIGHT, false, false),
                    _ => bail!("Unknown shortcut"),
                };
                let mut keys = vec![];
                if ctrl {
                    keys.push(key(VK_CONTROL, 0, false))
                }
                if alt {
                    keys.push(key(VK_MENU, 0, false))
                }
                keys.extend([key(k, 0, false), key(k, 0, true)]);
                if alt {
                    keys.push(key(VK_MENU, 0, true))
                }
                if ctrl {
                    keys.push(key(VK_CONTROL, 0, true))
                }
                send(&keys)?;
            }
            Gesture::OpenUrl { .. } | Gesture::OpenApp { .. } => {}
        }
        Ok(())
    }
}
