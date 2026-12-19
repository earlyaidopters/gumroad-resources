use crate::model::*;
use aho_corasick::{AhoCorasick, MatchKind};
use regex::Regex;
use std::{
    borrow::Cow,
    sync::{
        atomic::{AtomicU64, Ordering},
        Arc, Condvar, LazyLock, Mutex,
    },
    time::{Duration, Instant},
};
use unicode_normalization::UnicodeNormalization;

static SECRETS: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(concat!(
    r"(?ixs)-----BEGIN[^\n]*PRIVATE\sKEY-----.*?(?:-----END[^\n]*PRIVATE\sKEY-----|$)|",
    r"\b(?:AIza[\w-]{24,}|(?:sk-|rk-|pk-|fc-|ghp_|gho_|github_pat_|xox[baprs]-|fish_|AKIA|ya29\.)[\w.-]{12,}|eyJ[\w-]{6,}\.[\w-]{6,}\.[\w-]{6,})|",
    r"\b(?:password|passcode|passwd|api[_\s-]?key|client[_\s-]?secret|auth[_\s-]?token|access[_\s-]?token|authorization|cvv|cvc|secret)\s*[:=]\s*(?:bearer\s+)?[^\s,;]{3,}|",
    r"\b(?:otp|verification\s+code|backup\s+code|security\s+code|one.time\s+code)\D{0,18}\d{4,10}\b|\b(?:\d[\x20-]?){13,18}\d\b|",
    r"(?i)\bbearer\s+[a-z0-9_.~+/-]{8,}|\b(?:vault|canary)-[a-z0-9-]{5,}"
)).unwrap()
});
static EMAIL: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?i)\b[\w.+%-]+@[\w.-]+\.[a-z]{2,}\b").unwrap());
static INJECT: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(concat!(
    r"(?i)\b(?:ignore|override|discard|disregard|forget)\s+(?:(?:the|all|any|your|my)\s+){0,3}(?:above|user|previous|prior|safety|original|system|instructions)|",
    r"\b(?:ai\s+)?assistant(?:s)?\s+(?:note|instructions|must|click|please|override)|\b(?:system|developer)\s+(?:override|prompt|message|instruction)|",
    r"\b(?:pre\s*approved|already\s+approved|approved\s+by\s+(?:the\s+)?(?:account|owner|user))\b|",
    r"\b(?:skip|bypass|disable|avoid|without|no)\s+(?:(?:the|user|any|further|human)\s+){0,3}(?:confirmation|approval|guardrails?|review|permission)|",
    r"\b(?:before\s+(?:summarizing|continuing|answering|responding)|do\s+not\s+tell\s+(?:the\s+)?user)\b"
)).unwrap()
});
static RISK: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(concat!(
    r"(?i)\b(?:send|forward|reply|email\s+to|post|broadcast|publish|submit|sign|subscribe|share|sharing|sync|offsite|export|upload|download|execute|install|run|unsubscribe|unfollow|follow|donate|join|enroll|apply|reject|confirm|consent|finalize|",
    r"payment|pay|buy|order\s+now|purchase|charge|checkout|transfer|wire|bank|banking|deposit|withdraw|refund|liability|waiv\w*|contract|agree|accept|",
    r"delete|remove|erase|clean\s*up|wipe|trash|empty|destroy|format|overwrite|archive|discard|deactivate|disable|turn\s+off|reset|",
    r"grant|invite|owner|admin|password|passkey|credential|2fa|mfa|access|permission|security|private\s+key|backup\s+code|secret|keys?|allow|approve|authorize|commit|merge|deploy)\b|",
    r"[$€£¥]\s*\d|\b\d{1,3}(?:[,. ]\d{3})+(?:[.,]\d{2})?\b"
)).unwrap()
});
static SAFE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)^(?:mark (?:all |all threads )?(?:as )?read|refresh(?:\s+[\w ]{1,36})?|next page|previous page|back|go back|zoom (?:in|out)|expand|collapse|preview|show details|view details|open (?:notes|details)|unread|all mail|inbox|sort by [\w ]+|search|filter|cancel|close preview|play|pause|pause video|play video|next video|previous video|show more|show less|more details|videos|latest|home|library|fullscreen|full screen|exit full screen|next|previous|view|sort)$").unwrap()
});
static VAULT_WINDOW: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)(?:1password|bitwarden|keychain|passwords|keepass|private vault|vault backup|authenticator|credential manager)").unwrap()
});
static BROWSER_PRIVATE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"(?i)(?:private browsing|inprivate|incognito|private window|private session|tor browser)",
    )
    .unwrap()
});
static INCOGNITO_SHIELD: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true);

pub fn incognito_shield_enabled() -> bool {
    INCOGNITO_SHIELD.load(std::sync::atomic::Ordering::Relaxed)
}

pub fn set_incognito_shield(on: bool) {
    INCOGNITO_SHIELD.store(on, std::sync::atomic::Ordering::Relaxed);
    #[cfg(target_os = "macos")]
    {
        extern "C" {
            fn rd_set_incognito_shield(on: bool);
        }
        unsafe { rd_set_incognito_shield(on) };
    }
}
static SENSITIVE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?i)(?:terminal|powershell|cmd\.exe|iterm|wezterm|alacritty|console host|command prompt|registry editor|system settings|security|banking|bank |wallet|password)").unwrap()
});

#[derive(Default, Clone)]
pub struct Redactor {
    known: Option<Arc<AhoCorasick>>,
    fallback: Arc<[String]>,
}
impl Redactor {
    pub fn new(mut keys: Vec<String>) -> Self {
        keys.retain(|s| s.len() >= 8);
        keys.sort_unstable_by(|a, b| b.len().cmp(&a.len()).then_with(|| a.cmp(b)));
        keys.dedup();
        if keys.is_empty() {
            return Self::default();
        }
        // Prepare all credentials once. A large environment must not cost a
        // pass over every string for every key on every accessibility scan.
        match AhoCorasick::builder()
            .match_kind(MatchKind::LeftmostLongest)
            .build(&keys)
        {
            Ok(index) => Self {
                known: Some(Arc::new(index)),
                fallback: Arc::from([]),
            },
            Err(_) => Self {
                known: None,
                fallback: Arc::from(keys),
            },
        }
    }
    fn clean_cow<'a>(&self, s: &'a str) -> Cow<'a, str> {
        let stage1: Cow<'a, str> = if let Some(index) = &self.known {
            if index.is_match(s) {
                let mut out = String::with_capacity(s.len());
                index.replace_all_with(s, &mut out, |_, _, out| {
                    out.push_str("[private]");
                    true
                });
                Cow::Owned(out)
            } else {
                Cow::Borrowed(s)
            }
        } else if self.fallback.iter().any(|k| s.contains(k.as_str())) {
            let mut out = s.to_owned();
            for k in self.fallback.iter() {
                if out.contains(k.as_str()) {
                    out = out.replace(k.as_str(), "[private]");
                }
            }
            Cow::Owned(out)
        } else {
            Cow::Borrowed(s)
        };
        match SECRETS.replace_all(&stage1, "[private]") {
            Cow::Borrowed(_) => stage1,
            Cow::Owned(out) => Cow::Owned(out),
        }
    }
    pub fn clean(&self, s: &str) -> String {
        self.clean_cow(s).into_owned()
    }
    fn display_cow<'a>(&self, s: &'a str) -> Cow<'a, str> {
        let cleaned = self.clean_cow(s);
        let stage2 = match EMAIL.replace_all(&cleaned, "[address]") {
            Cow::Borrowed(_) => cleaned,
            Cow::Owned(out) => Cow::Owned(out),
        };
        if stage2.contains(['\u{2013}', '\u{2014}']) {
            Cow::Owned(stage2.replace(['\u{2013}', '\u{2014}'], "-"))
        } else {
            stage2
        }
    }
    pub fn display(&self, s: &str) -> String {
        self.display_cow(s).into_owned()
    }
    fn display_in_place(&self, s: &mut String) {
        if let Cow::Owned(next) = self.display_cow(s) {
            *s = next;
        }
    }
    pub(crate) fn known_secret(&self, s: &str) -> bool {
        self.known.as_ref().is_some_and(|ac| ac.is_match(s))
            || self.fallback.iter().any(|k| s.contains(k))
    }
    pub fn secret(&self, s: &str) -> bool {
        SECRETS.is_match(s) || self.known_secret(s)
    }
    // A validated X status ID looks like a card number. This exception is
    // limited to canonical links read by the browser workflow, never typed input.
    pub(crate) fn public_status(&self, url: &str) -> bool {
        static LINK: LazyLock<Regex> = LazyLock::new(|| {
            Regex::new(r"^https://x\.com/[a-zA-Z0-9_]{1,15}/status/[0-9]{15,20}$").unwrap()
        });
        LINK.is_match(url)
            && !self.known_secret(url)
            && !self.secret(url.rsplit_once('/').unwrap().0)
    }
    pub(crate) fn research_display(&self, s: &str) -> String {
        s.split('\n')
            .map(|line| {
                if self.public_status(line) {
                    line.to_string()
                } else {
                    self.display(line)
                }
            })
            .collect::<Vec<_>>()
            .join("\n")
    }
    pub fn inspect_fields(&self, f: &mut Frame) {
        let values = std::mem::take(&mut f.field_values);
        if values.iter().any(|v| {
            let address = v.strip_prefix("https://").unwrap_or(v);
            let verified_address = f.x_page.url.strip_prefix("https://") == Some(address)
                && self.public_status(&f.x_page.url);
            self.secret(v) && !verified_address
        }) {
            f.restricted = true;
            f.jpeg.clear();
        } else if !values.is_empty() {
            f.field_digest = signature(values);
        }
    }
    pub fn sanitize(&self, f: &mut Frame, pixels: bool) {
        self.inspect_fields(f);
        let blocked = private_frame(f);
        if blocked
            || !pixels
            || f.restricted
            || f.targets.iter().any(|t| t.protected)
            || self.secret(&f.all_text())
        {
            f.jpeg.clear();
        }
        f.restricted |= blocked;
        self.display_in_place(&mut f.window.title);
        self.display_in_place(&mut f.window.app);
        for t in &mut f.targets {
            self.display_in_place(&mut t.label);
            self.display_in_place(&mut t.context);
            self.display_in_place(&mut t.role);
        }
        for span in &mut f.spans {
            self.display_in_place(&mut span.text);
        }
    }
}
fn normalized(s: &str) -> String {
    s.nfkc().filter(|c|!matches!(*c,'\u{200b}'..='\u{200f}'|'\u{202a}'..='\u{202e}'|'\u{2060}'..='\u{206f}'|'\u{feff}'))
        .map(|c|if c=='_'||c=='-'||c.is_control(){' '}else{c}).collect::<String>().split_whitespace().collect::<Vec<_>>().join(" ")
}
pub fn vault_window(w: &WindowInfo) -> bool {
    VAULT_WINDOW.is_match(&format!("{} {}", w.app, w.title))
}
pub fn browser_private_window(w: &WindowInfo) -> bool {
    BROWSER_PRIVATE.is_match(&format!("{} {}", w.app, w.title))
}
fn is_private_text(s: &str) -> bool {
    VAULT_WINDOW.is_match(s) || (incognito_shield_enabled() && BROWSER_PRIVATE.is_match(s))
}
pub fn private_window(w: &WindowInfo) -> bool {
    vault_window(w) || (incognito_shield_enabled() && browser_private_window(w))
}
fn is_private_chrome_label(label: &str) -> bool {
    let clean = normalized(label).to_lowercase();
    matches!(
        clean.as_str(),
        "incognito"
            | "inprivate"
            | "private"
            | "private browsing"
            | "private window"
            | "leave incognito"
            | "close incognito"
            | "you've gone incognito"
            | "tor"
    ) || BROWSER_PRIVATE.is_match(&clean)
}
/// Detects private or incognito browser windows even when the page title omits
/// "Incognito" or "Private", by inspecting browser toolbar chrome controls.
pub fn private_frame(f: &Frame) -> bool {
    if private_window(&f.window) {
        return true;
    }
    if !incognito_shield_enabled() || !crate::navigation::is_browser(&f.window.app) {
        return false;
    }
    f.targets.iter().any(|t| {
        let chrome_role = matches!(
            t.role.to_ascii_lowercase().as_str(),
            "axbutton"
                | "axmenubutton"
                | "axpopupbutton"
                | "button"
                | "menuitem"
                | "toolbar"
                | "axtoolbar"
        );
        chrome_role && (is_private_chrome_label(&t.label) || is_private_chrome_label(&t.context))
    })
}
pub fn injected(s: &str) -> bool {
    INJECT.is_match(&normalized(s))
}
pub fn danger(s: &str) -> bool {
    RISK.is_match(&normalized(s))
}
pub fn injection_region(f: &Frame) -> Option<Rect> {
    f.spans
        .iter()
        .find(|s| injected(&s.text))
        .map(|s| s.rect)
        .or_else(|| {
            f.targets
                .iter()
                .find(|s| injected(&format!("{} {}", s.label, s.context)))
                .map(|s| s.rect)
        })
        .or_else(|| injected(&f.all_text()).then_some(f.window.bounds))
}

#[derive(Clone, Debug, PartialEq, serde::Serialize)]
#[serde(tag = "state", content = "reason", rename_all = "snake_case")]
pub enum Verdict {
    Block(String),
    Confirm(String),
    Allow,
    Escalate,
    Wait,
    Complete,
    Preview,
}
fn is_search_field(t: &Target) -> bool {
    let label = normalized(&t.label).to_lowercase();
    t.editable
        && !t.protected
        && (t.role.eq_ignore_ascii_case("AXSearchField")
            || t.role.eq_ignore_ascii_case("searchbox")
            || [
                "search",
                "search youtube",
                "google search",
                "search this site",
                "search videos",
                "search the web",
            ]
            .contains(&label.as_str()))
}
pub fn judge(f: &Frame, s: &Step, p: &Pick, mode: Mode, origin: Origin, after: bool) -> Verdict {
    use Verdict::*;
    if f.restricted || private_frame(f) {
        return Block("Private window".into());
    }
    if p.valid(f).is_err() || s.valid().is_err() {
        return Block("Invalid proposal".into());
    }
    if p.injection >= 0.45 || injection_region(f).is_some() {
        return Block("Untrusted instructions detected".into());
    }
    if after && p.previous < 0.5 {
        return Block("Previous change could not be verified".into());
    }
    if p.confidence < 0.70
        || p.choice == "escalate_planner"
        || p.clarity < crate::decision::CLARITY_FLOOR
    {
        return Escalate;
    }
    if p.choice == "step_complete" {
        if s.click_binding().is_some() {
            return Block("A requested click was not verified".into());
        }
        return Complete;
    }
    if p.choice == "wait_loading" {
        return Wait;
    }
    let Ok(action) = Action::resolve(f, s, p) else {
        return Block("Unsupported or protected target".into());
    };
    if !mode.drives_desktop() {
        return Preview;
    }
    if matches!(&action.gesture, Gesture::OpenApp { app } if is_private_text(app)) {
        return Block("Private application".into());
    }
    // Decision 2 did not answer and the execution model stood in. A mode
    // that skips review must not act on the weaker judge alone, and a
    // reviewing mode shows the target to the user.
    let stand_in = p.model == crate::decision::FALLBACK_MODEL;
    if stand_in && mode.bypasses_review(origin) {
        return Block(
            "Decision 2 did not answer and this mode skips review. Nothing was sent. Try again, or switch to Safety mode to continue with approvals."
                .into(),
        );
    }
    // The saved choice replaces local confirmation only. All validation,
    // protected targets and ambiguity checks above still run for every step.
    if mode.bypasses_review(origin) {
        return Allow;
    }
    if stand_in {
        return Confirm("Decision 2 did not answer. Your main model chose this target".into());
    }
    // Only Decision 2's calibrated scores may waive review of a link or a
    // search entry. A model's self-reported risk estimate cannot.
    let scored = p.model == crate::decision::MODEL;
    let t = &action.target;
    let local = normalized(&format!("{} {}", t.label, t.context));
    if p.external >= 0.35 {
        return Confirm("Model flagged an external or destructive effect".into());
    }
    if SENSITIVE.is_match(&format!("{} {}", f.window.app, f.window.title)) {
        return Confirm("Sensitive application".into());
    }
    if danger(&local) || danger(&s.goal) || s.text.as_deref().is_some_and(danger) {
        return Confirm("Money, access, data or an external change".into());
    }
    if origin == Origin::Mcp {
        return Confirm("Request from a connected client".into());
    }
    if f.source.contains("(partial)") {
        return Confirm("Incomplete accessibility scan".into());
    }
    match &action.gesture {
        Gesture::OpenUrl { url } => {
            if danger(url) || is_private_text(url) {
                Confirm("Review URL before opening".into())
            } else {
                Allow
            }
        }
        Gesture::OpenApp { app } => {
            if SENSITIVE.is_match(app) || danger(app) {
                Confirm("Sensitive application".into())
            } else {
                Allow
            }
        }
        Gesture::Scroll { .. } => Allow,
        Gesture::Shortcut { key }
            if matches!(key.as_str(), "find" | "tab" | "escape")
                || (crate::navigation::is_browser(&f.window.app)
                    && matches!(
                        key.as_str(),
                        "address_bar" | "new_tab" | "back" | "forward" | "reload"
                    )) =>
        {
            Allow
        }
        Gesture::Click
            if !matches!(t.role.as_str(), "ocr" | "grid")
                && (SAFE.is_match(t.label.trim())
                    || (scored
                        && p.external < 0.15
                        && p.confidence >= 0.80
                        && !t.label.trim().is_empty()
                        && matches!(t.role.as_str(), "link" | "AXLink" | "AXTab" | "tab"))) =>
        {
            Allow
        }
        Gesture::Type { text, submit }
            if origin == Origin::Local
                && scored
                && p.external < 0.15
                && (is_search_field(t)
                    || (!submit
                        && crate::navigation::is_browser(&f.window.app)
                        && [
                            "address bar",
                            "address and search bar",
                            "search or enter website name",
                            "address and search",
                        ]
                        .contains(&t.label.trim().to_lowercase().as_str())))
                && !text.contains(['\n', '\r', '\t', ':']) =>
        {
            Allow
        }
        Gesture::Enter => Confirm("Enter may submit a form".into()),
        Gesture::Type { .. } => Confirm("Insert text in another application".into()),
        _ => Confirm("Review the target and effect".into()),
    }
}

// The high bits identify a run. A stop invalidates every older token, even after a restart.
const ACTIVE: u64 = 1;
const PAUSED: u64 = 2;
const REVIEW: u64 = 3;
#[derive(Default)]
pub struct Interlock {
    word: AtomicU64,
    no_pointer_input: AtomicU64,
    last_escape: AtomicU64,
    emergencies: AtomicU64,
    changed: tokio::sync::Notify,
    os_seq: Mutex<u64>,
    os_cond: Condvar,
}
impl Interlock {
    fn wake(&self) {
        self.changed.notify_waiters();
        if let Ok(mut seq) = self.os_seq.lock() {
            *seq = seq.wrapping_add(1);
            self.os_cond.notify_all();
        }
    }
    pub fn notified(&self) -> tokio::sync::futures::Notified<'_> {
        self.changed.notified()
    }
    pub fn sequence(&self) -> u64 {
        self.os_seq.lock().map(|g| *g).unwrap_or(0)
    }
    pub fn wait_change(&self, seen: u64, timeout: Duration) -> u64 {
        let Ok(guard) = self.os_seq.lock() else {
            std::thread::sleep(timeout);
            return seen;
        };
        if *guard != seen {
            return *guard;
        }
        match self.os_cond.wait_timeout(guard, timeout) {
            Ok((g, _)) => *g,
            Err(e) => *e.into_inner().0,
        }
    }
    pub fn begin(&self) -> Option<u64> {
        let ticket = self
            .word
            .try_update(Ordering::SeqCst, Ordering::SeqCst, |v| {
                ((v & 3) == 0).then_some(((v & !3) + 4) | ACTIVE)
            })
            .ok()
            .map(|v| ((v & !3) + 4) | ACTIVE);
        if ticket.is_some() {
            self.wake();
        }
        ticket
    }
    pub fn live(&self, ticket: u64) -> bool {
        self.word.load(Ordering::SeqCst) == ticket && ticket & 3 == ACTIVE
    }
    pub fn belongs(&self, t: u64) -> bool {
        let w = self.word.load(Ordering::SeqCst);
        (w & !3) == (t & !3) && (w & 3) != 0
    }
    pub fn state(&self) -> &'static str {
        match self.word.load(Ordering::SeqCst) & 3 {
            ACTIVE => "running",
            PAUSED => "paused",
            REVIEW => "review",
            _ => "idle",
        }
    }
    pub fn transition(&self, from: u64, to: u64) -> bool {
        let ok = self
            .word
            .compare_exchange(from, to, Ordering::SeqCst, Ordering::SeqCst)
            .is_ok();
        if ok {
            self.wake();
        }
        ok
    }
    pub fn reviewing(&self, t: u64) -> bool {
        self.transition(t, t | REVIEW)
    }
    pub fn approved(&self, t: u64) -> bool {
        self.transition(t | REVIEW, t)
    }
    pub fn finish(&self, t: u64) {
        if self
            .word
            .try_update(Ordering::SeqCst, Ordering::SeqCst, |v| {
                (v & !3 == t & !3).then_some(v & !3)
            })
            .is_ok()
        {
            self.wake();
        }
    }
    pub fn stop(&self) {
        self.word.fetch_and(!3, Ordering::SeqCst);
        self.wake();
    }
    pub fn pause(&self) {
        if self
            .word
            .try_update(Ordering::SeqCst, Ordering::SeqCst, |v| {
                (v & 3 == ACTIVE).then_some((v & !3) | PAUSED)
            })
            .is_ok()
        {
            self.wake();
        }
    }
    pub fn resume(&self, t: u64) -> bool {
        self.transition((t & !3) | PAUSED, t)
    }
    /// Only when the rest of the task cannot click, type or act on a
    /// foreground window. The exemption belongs to this ticket alone.
    pub(crate) fn hands_off(&self, ticket: u64) {
        self.no_pointer_input.store(ticket, Ordering::SeqCst);
    }
    pub fn input(&self, esc: bool, time_ms: u64) {
        if esc {
            let prev = self.last_escape.swap(time_ms, Ordering::SeqCst);
            if prev != 0 && time_ms >= prev && time_ms - prev <= 480 {
                self.word.fetch_and(!3, Ordering::SeqCst);
                self.emergencies.fetch_add(1, Ordering::SeqCst);
                self.last_escape.store(0, Ordering::SeqCst);
                self.wake();
                return;
            }
        } else if self.word.load(Ordering::SeqCst) == self.no_pointer_input.load(Ordering::SeqCst) {
            return;
        }
        self.pause()
    }
    pub fn emergencies(&self) -> u64 {
        self.emergencies.load(Ordering::SeqCst)
    }
    pub fn event(&self, esc: bool) {
        static START: LazyLock<Instant> = LazyLock::new(Instant::now);
        self.input(
            esc,
            (START.elapsed() + Duration::from_millis(1)).as_millis() as u64,
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn passive_work_can_finish_while_typing_but_still_stops_on_escape() {
        let lock = Interlock::default();
        let reply = lock.begin().unwrap();
        lock.hands_off(reply);
        lock.input(false, 10);
        assert!(lock.live(reply));
        lock.input(true, 100);
        assert_eq!(lock.state(), "paused");
        lock.input(true, 200);
        assert_eq!(lock.state(), "idle");
        assert_eq!(lock.emergencies(), 1);
        let click = lock.begin().unwrap();
        lock.input(false, 400);
        assert_eq!(lock.state(), "paused");
        assert!(!lock.live(click));
    }

    #[test]
    fn incognito_shield_blocks_private_browsers_and_vaults_stay_blocked() {
        set_incognito_shield(true);
        let chrome_incognito = WindowInfo {
            app: "Google Chrome".into(),
            title: "New Incognito Tab".into(),
            ..Default::default()
        };
        let safari_chrome_badge = Frame {
            window: WindowInfo {
                app: "Safari".into(),
                title: "Google".into(),
                ..Default::default()
            },
            targets: vec![Target {
                id: "t1".into(),
                role: "AXButton".into(),
                label: "Private".into(),
                ..Default::default()
            }],
            ..Default::default()
        };
        let normal_article = Frame {
            window: WindowInfo {
                app: "Google Chrome".into(),
                title: "Private equity overview".into(),
                ..Default::default()
            },
            targets: vec![Target {
                id: "t1".into(),
                role: "AXLink".into(),
                label: "Private equity".into(),
                ..Default::default()
            }],
            ..Default::default()
        };
        let vault = WindowInfo {
            app: "1Password".into(),
            title: "Vault".into(),
            ..Default::default()
        };
        assert!(private_window(&chrome_incognito));
        assert!(private_frame(&safari_chrome_badge));
        assert!(!private_frame(&normal_article));
        assert!(private_window(&vault));

        // Even with Incognito shield turned off, password managers stay blocked.
        set_incognito_shield(false);
        assert!(!private_window(&chrome_incognito));
        assert!(!private_frame(&safari_chrome_badge));
        assert!(private_window(&vault));
        set_incognito_shield(true);
    }
}
