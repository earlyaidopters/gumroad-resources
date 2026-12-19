use anyhow::{ensure, Context, Result};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::time::Instant;

pub fn elapsed(t: Instant) -> f64 {
    (t.elapsed().as_secs_f64() * 1_000_000.).round() / 1000.
}
pub fn short(s: &str, n: usize) -> String {
    s.chars().take(n).collect()
}
pub fn signature(v: impl Serialize) -> String {
    format!(
        "{:x}",
        Sha256::digest(serde_json::to_vec(&v).unwrap_or_default())
    )
}
pub const MAX_TARGETS: usize = 240;
pub const SPECIAL: [&str; 6] = [
    "scroll_down",
    "scroll_up",
    "press_enter",
    "wait_loading",
    "step_complete",
    "escalate_planner",
];

#[derive(Default, Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub struct Rect {
    pub x: f64,
    pub y: f64,
    pub w: f64,
    pub h: f64,
}
impl Rect {
    pub fn center(self) -> (f64, f64) {
        (self.x + self.w / 2., self.y + self.h / 2.)
    }
    pub fn valid(self) -> bool {
        self.x.is_finite()
            && self.y.is_finite()
            && self.w >= 1.
            && self.h >= 1.
            && self.w < 50000.
            && self.h < 50000.
    }
    pub fn contains(self, p: (f64, f64)) -> bool {
        self.valid()
            && p.0 >= self.x
            && p.1 >= self.y
            && p.0 < self.x + self.w
            && p.1 < self.y + self.h
    }
}
#[derive(Default, Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct WindowInfo {
    pub id: u64,
    pub pid: u32,
    pub app: String,
    pub title: String,
    pub bounds: Rect,
}
#[derive(Default, Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(default)]
pub struct Target {
    pub id: String,
    pub role: String,
    pub label: String,
    pub context: String,
    pub rect: Rect,
    pub editable: bool,
    pub protected: bool,
}
impl Target {
    pub fn is_button_or_link(&self) -> bool {
        !self.editable
            && !self.protected
            && ["button", "AXButton", "link", "AXLink"]
                .iter()
                .any(|role| self.role.eq_ignore_ascii_case(role))
    }
}
#[derive(Default, Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Span {
    pub text: String,
    pub rect: Rect,
}
// Local-only browser evidence. Never serialize drafts or document links into a planner frame.
#[derive(Default, Clone, Deserialize)]
#[serde(default)]
pub struct XPage {
    pub url: String,
    pub links: Vec<String>,
    pub text: Vec<String>,
    pub post_engagement: Vec<String>,
    pub draft: bool,
}
#[derive(Default, Clone, Serialize, Deserialize)]
#[serde(default)]
pub struct Frame {
    pub window: WindowInfo,
    pub targets: Vec<Target>,
    pub spans: Vec<Span>,
    pub jpeg: String,
    pub source: String,
    pub clocks: Clocks,
    pub restricted: bool,
    /// Native content boundary used locally to separate toolbar and document labels.
    #[serde(skip)]
    pub document: Option<Rect>,
    #[serde(skip)]
    pub x_page: XPage,
    #[serde(skip)]
    pub observation_ms: f64,
    #[serde(skip)]
    pub field_values: Vec<String>,
    #[serde(skip)]
    pub field_digest: String,
    #[serde(skip)]
    pub visual_digest: String,
    /// Set by the runtime only on an observed, same-window transition.
    #[serde(skip)]
    pub previous_click_removed: bool,
}
impl Frame {
    pub fn index(&mut self) -> Result<()> {
        ensure!(
            self.window.bounds.valid() && self.window.id > 0,
            "No usable target window"
        );
        self.targets.retain(|e| {
            e.rect.valid()
                && self.window.bounds.contains(e.rect.center())
                && !e.label.trim().is_empty()
        });
        if self.targets.len() > MAX_TARGETS {
            if !self.source.contains("(partial)") {
                self.source.push_str(" (partial)");
            }
            for item in self.targets.drain(MAX_TARGETS..) {
                self.restricted |= item.protected;
                self.spans.push(Span {
                    text: format!("{} {}", item.label, item.context),
                    rect: item.rect,
                });
            }
        }
        for (i, t) in self.targets.iter_mut().enumerate() {
            t.id = format!("el_{:03}", i + 1)
        }
        Ok(())
    }
    /// Geometry alone can change on hover or relayout. Treat a control as gone
    /// only when a matching label disappeared and the selected slot no longer exists.
    pub fn lost_target(&self, after: &Self, target: &Target) -> bool {
        if after.restricted || after.source.contains("(partial)") {
            return false;
        }
        let count = |frame: &Self| {
            frame
                .targets
                .iter()
                .filter(|e| e.label == target.label)
                .count()
        };
        !after
            .targets
            .iter()
            .any(|e| e.label == target.label && e.rect == target.rect)
            && count(after) < count(self)
    }
    pub fn find(&self, id: &str) -> Option<&Target> {
        self.targets.iter().find(|t| t.id == id)
    }
    pub fn all_text(&self) -> String {
        let mut plain = format!("{}\n{}\n", self.window.app, self.window.title);
        for t in &self.targets {
            plain.push_str(&t.label);
            plain.push(' ');
            plain.push_str(&t.context);
            plain.push('\n')
        }
        for t in &self.spans {
            plain.push_str(&t.text);
            plain.push('\n')
        }
        plain
    }
    /// Match a visual-only control even when pixel sharing and previews are off.
    pub fn observe_visual(&mut self, encoded: &str) {
        if !encoded.is_empty() {
            self.visual_digest = format!("{:x}", Sha256::digest(encoded.as_bytes()));
        }
    }
    pub fn observe_visual_digest(&mut self, digest: String) {
        if !digest.is_empty() {
            self.visual_digest = digest;
        }
    }
    pub fn matches_visual(&self, other: &Self) -> bool {
        !self.visual_digest.is_empty() && self.visual_digest == other.visual_digest
    }
    pub fn identity(&self) -> String {
        fn feed_str(h: &mut Sha256, s: &str) {
            h.update((s.len() as u64).to_le_bytes());
            h.update(s.as_bytes());
        }
        fn feed_rect(h: &mut Sha256, r: &Rect) {
            h.update(r.x.to_bits().to_le_bytes());
            h.update(r.y.to_bits().to_le_bytes());
            h.update(r.w.to_bits().to_le_bytes());
            h.update(r.h.to_bits().to_le_bytes());
        }
        let mut h = Sha256::new();
        h.update(self.window.id.to_le_bytes());
        h.update(self.window.pid.to_le_bytes());
        feed_str(&mut h, &self.window.app);
        feed_str(&mut h, &self.window.title);
        feed_rect(&mut h, &self.window.bounds);
        h.update((self.targets.len() as u64).to_le_bytes());
        for t in &self.targets {
            feed_str(&mut h, &t.id);
            feed_str(&mut h, &t.role);
            feed_str(&mut h, &t.label);
            feed_str(&mut h, &t.context);
            feed_rect(&mut h, &t.rect);
            h.update([t.editable as u8, t.protected as u8]);
        }
        h.update((self.spans.len() as u64).to_le_bytes());
        for s in &self.spans {
            feed_str(&mut h, &s.text);
            feed_rect(&mut h, &s.rect);
        }
        h.update([self.restricted as u8, self.x_page.draft as u8]);
        feed_str(&mut h, &self.field_digest);
        feed_str(&mut h, &self.x_page.url);
        format!("{:x}", h.finalize())
    }
    pub fn summary(&self) -> Value {
        let mut exact_labels = std::collections::HashSet::with_capacity(self.targets.len());
        let mut near_contexts: Vec<String> = Vec::with_capacity(self.targets.len());
        let elements: Vec<Value> = self
            .targets
            .iter()
            .map(|e| {
                let label = short(&e.label, 110);
                let ctx = short(&e.context, 235);
                exact_labels.insert(label.clone());
                if !ctx.is_empty() {
                    near_contexts.push(ctx.clone());
                }
                json!([
                    e.id,
                    label,
                    ctx,
                    e.role,
                    e.rect.center().0.round() as i64,
                    e.rect.center().1.round() as i64
                ])
            })
            .collect();
        // Native trees often repeat the button title as a nearby static span.
        // Keep the complete tree for local policy, and spend the model's text
        // allowance on distinct material not already represented by a control.
        let mut seen = std::collections::HashSet::new();
        let mut text = String::with_capacity(3400);
        let mut chars_written = 0usize;
        for span in &self.spans {
            let s = span.text.trim();
            if s.is_empty()
                || !seen.insert(s)
                || exact_labels.contains(s)
                || near_contexts.iter().any(|near| near.contains(s))
            {
                continue;
            }
            if !text.is_empty() {
                text.push('\n');
                chars_written += 1;
            }
            text.push_str(s);
            chars_written += s.chars().count();
            if chars_written >= 3400 {
                break;
            }
        }
        json!({"app":self.window.app,"title":short(&self.window.title,150),"elements":elements,"other_text":short(&text,3400)})
    }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq, Default)]
#[serde(rename_all = "snake_case")]
pub enum Mode {
    #[default]
    DryRun,
    Guide,
    Background,
    Drive,
    Yolo,
}
impl Mode {
    pub fn drives_desktop(self) -> bool {
        matches!(self, Self::Drive | Self::Yolo)
    }
    pub fn bypasses_review(self, origin: Origin) -> bool {
        self == Self::Yolo && matches!(origin, Origin::Local | Origin::Voice)
    }
}
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq, Default)]
#[serde(rename_all = "snake_case")]
pub enum Origin {
    #[default]
    Local,
    Voice,
    Mcp,
}
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq, Eq, Default)]
#[serde(rename_all = "snake_case")]
pub enum Lane {
    #[default]
    DesktopReflex,
    FirecrawlResearch,
    DirectToolWorkspace,
    CodingAgentHandoff,
    VoiceAnswerOnly,
}

/// Only the local parser can bind gestures. Untrusted model JSON cannot add
/// or remove constraints on a requested or previously identified control.
#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub enum ClickBinding {
    Requested,
    ExactLabel,
}
#[derive(Clone, Serialize, Deserialize, Debug, Default)]
#[serde(default, deny_unknown_fields)]
pub struct Step {
    #[serde(skip)]
    pub click: Option<ClickBinding>,
    pub goal: String,
    pub text: Option<String>,
    pub submit: bool,
    pub double: bool,
    pub drag_to: Option<String>,
    pub hotkey: Option<String>,
    pub open_url: Option<String>,
    pub open_app: Option<String>,
}
impl Step {
    pub fn new(goal: impl Into<String>) -> Self {
        Self {
            goal: goal.into(),
            ..Default::default()
        }
    }
    /// Direct user instructions have the same gesture constraint as a click in a list.
    /// A planner cannot supply the binding field or turn verification into a new click.
    pub fn click_binding(&self) -> Option<ClickBinding> {
        if self.click.is_some() {
            return self.click;
        }
        let (verb, target) = self.goal.trim().split_once(char::is_whitespace)?;
        (!target.trim().is_empty()
            && self.text.is_none()
            && self.drag_to.is_none()
            && self.hotkey.is_none()
            && self.open_url.is_none()
            && self.open_app.is_none()
            && !self.double
            && (verb.eq_ignore_ascii_case("click") || verb.eq_ignore_ascii_case("tap")))
        .then_some(ClickBinding::Requested)
    }
    /// Only narrow a click when a visible label is actually named. Preserve
    /// semantic targeting for requests like "click the icon beside the date".
    /// The same constraints apply to the prompt and the final action check.
    pub(crate) fn click_candidates<'a>(&self, frame: &'a Frame) -> Result<Vec<&'a Target>> {
        let Some(binding) = self.click_binding() else {
            return Ok(Vec::new());
        };
        let (_, rest) = self
            .goal
            .trim()
            .split_once(char::is_whitespace)
            .context("Missing click label")?;
        let name = rest.trim().to_lowercase();
        let matching = |label: &str| {
            frame
                .targets
                .iter()
                .filter(|t| !label.is_empty() && t.label.trim().to_lowercase() == label)
                .collect::<Vec<_>>()
        };
        let exact = matching(&name);
        if !exact.is_empty() || binding == ClickBinding::ExactLabel {
            ensure!(exact.len() == 1, "Missing or ambiguous control");
            return Ok(exact);
        }
        let phrase = name.trim_end_matches(['.', '!']).trim();
        let subject = phrase.strip_prefix("the ").unwrap_or(phrase);
        let (label, qualifier) = [" button for ", " button on ", " on the ", " in the "]
            .iter()
            .filter_map(|separator| subject.split_once(separator))
            .min_by_key(|(label, _)| label.len())
            .unwrap_or((subject, ""));
        let label = label.strip_suffix(" button").unwrap_or(label).trim();
        let literal = label
            .strip_prefix('"')
            .and_then(|s| s.strip_suffix('"'))
            .or_else(|| label.strip_prefix('\'').and_then(|s| s.strip_suffix('\'')))
            .or_else(|| label.strip_prefix('“').and_then(|s| s.strip_suffix('”')));
        let matches = matching(literal.unwrap_or(label));
        ensure!(
            literal.is_none() || !matches.is_empty(),
            "Missing quoted control"
        );
        ensure!(
            matches.len() < 2 || !qualifier.trim().is_empty(),
            "Ambiguous control"
        );
        Ok(matches)
    }
    pub fn valid(&self) -> Result<()> {
        ensure!(
            !self.goal.trim().is_empty() && self.goal.len() <= 4096,
            "Invalid step"
        );
        ensure!(
            [
                self.double,
                self.text.is_some(),
                self.drag_to.is_some(),
                self.hotkey.is_some(),
                self.open_url.is_some(),
                self.open_app.is_some()
            ]
            .into_iter()
            .filter(|b| *b)
            .count()
                <= 1,
            "Mixed gestures"
        );
        ensure!(
            !self.submit || self.text.is_some(),
            "Submit requires typed text"
        );
        if let Some(t) = &self.text {
            ensure!(
                !t.is_empty()
                    && t.len() <= 1500
                    && !t.chars().any(|v| v.is_control()
                        || matches!(v,'\u{202a}'..='\u{202e}'|'\u{2066}'..='\u{2069}')),
                "Only plain text is accepted"
            );
        }
        if let Some(k) = &self.hotkey {
            ensure!(
                matches!(
                    k.as_str(),
                    "find"
                        | "select_all"
                        | "undo"
                        | "copy"
                        | "paste"
                        | "save"
                        | "escape"
                        | "tab"
                        | "address_bar"
                        | "new_tab"
                        | "close_tab"
                        | "reload"
                        | "back"
                        | "forward"
                        | "enter"
                        | "backspace"
                        | "space"
                        | "up"
                        | "down"
                        | "left"
                        | "right"
                ),
                "Unsupported shortcut"
            );
        }
        if let Some(url) = &self.open_url {
            let trimmed = url.trim();
            ensure!(
                !trimmed.is_empty()
                    && trimmed.len() <= 2048
                    && !trimmed.contains(['\\', '"', '<', '>', '\u{202e}'])
                    && !trimmed.chars().any(|c| c.is_control() || c.is_whitespace()),
                "Invalid URL"
            );
            let parsed = reqwest::Url::parse(trimmed).context("Invalid URL")?;
            ensure!(
                matches!(parsed.scheme(), "http" | "https")
                    && parsed.host_str().is_some()
                    && trimmed.split_once("://").is_some_and(|(_, rest)| !rest
                        .split(['/', '?', '#'])
                        .next()
                        .unwrap_or("")
                        .contains('@'))
                    && parsed.username().is_empty()
                    && parsed.password().is_none(),
                "Only public HTTP or HTTPS URLs are allowed"
            );
        }
        if let Some(app) = &self.open_app {
            let trimmed = app.trim();
            ensure!(
                !trimmed.is_empty()
                    && trimmed.len() <= 80
                    && !trimmed.contains("..")
                    && !trimmed.starts_with(['-', '.', '/'])
                    && trimmed.chars().all(|c| {
                        c.is_alphanumeric() || matches!(c, ' ' | '-' | '_' | '.' | '+')
                    }),
                "Invalid application name"
            );
        }
        Ok(())
    }
}
#[derive(Clone, Debug, Serialize, Deserialize, Default)]
pub struct Usage {
    pub input: u64,
    pub output: u64,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Pick {
    pub choice: String,
    pub confidence: f64,
    pub external: f64,
    pub injection: f64,
    pub previous: f64,
    pub clarity: f64,
    #[serde(default)]
    pub usage: Usage,
    #[serde(default)]
    pub model: String,
}
impl Pick {
    pub fn valid(&self, f: &Frame) -> Result<()> {
        ensure!(
            SPECIAL.contains(&self.choice.as_str())
                || matches!(self.choice.as_str(), "open_url" | "open_app" | "window")
                || f.find(&self.choice).is_some(),
            "Unknown screen element"
        );
        ensure!(
            [
                self.confidence,
                self.external,
                self.injection,
                self.previous
            ]
            .iter()
            .all(|p| (0.0..=1.0).contains(p))
                && (0.0..=2.0).contains(&self.clarity),
            "Invalid confidence"
        );
        Ok(())
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
#[serde(tag = "kind", rename_all = "snake_case")]
pub enum Gesture {
    Click,
    Double,
    Scroll {
        lines: i32,
    },
    Type {
        text: String,
        #[serde(default)]
        submit: bool,
    },
    Drag {
        to: Rect,
    },
    Shortcut {
        key: String,
    },
    Enter,
    OpenUrl {
        url: String,
    },
    OpenApp {
        app: String,
    },
}
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub struct Action {
    pub target: Target,
    pub gesture: Gesture,
}
impl Action {
    pub fn resolve(f: &Frame, s: &Step, p: &Pick) -> Result<Self> {
        s.valid()?;
        if let Some(url) = &s.open_url {
            return Ok(Self {
                target: Target {
                    rect: f.window.bounds,
                    role: "system".into(),
                    label: url.clone(),
                    id: "open_url".into(),
                    ..Default::default()
                },
                gesture: Gesture::OpenUrl {
                    url: url.trim().into(),
                },
            });
        }
        if let Some(app) = &s.open_app {
            return Ok(Self {
                target: Target {
                    rect: f.window.bounds,
                    role: "system".into(),
                    label: app.clone(),
                    id: "open_app".into(),
                    ..Default::default()
                },
                gesture: Gesture::OpenApp {
                    app: app.trim().into(),
                },
            });
        }
        if let Some(key) = &s.hotkey {
            if p.choice == "window" {
                return Ok(Self {
                    target: Target {
                        rect: f.window.bounds,
                        role: "window".into(),
                        label: format!("Shortcut {key}"),
                        id: "window".into(),
                        ..Default::default()
                    },
                    gesture: Gesture::Shortcut { key: key.clone() },
                });
            }
        }
        p.valid(f)?;
        if matches!(
            p.choice.as_str(),
            "press_enter" | "scroll_down" | "scroll_up"
        ) {
            ensure!(
                s.text.is_none() && s.hotkey.is_none() && s.drag_to.is_none() && !s.double,
                "The model replaced a specific gesture with a different action"
            );
        }
        let mut target = Target {
            rect: f.window.bounds,
            role: "window".into(),
            label: p.choice.replace('_', " "),
            id: p.choice.clone(),
            ..Default::default()
        };
        let gesture = match p.choice.as_str() {
            "scroll_down" => Gesture::Scroll { lines: -6 },
            "scroll_up" => Gesture::Scroll { lines: 6 },
            "press_enter" => Gesture::Enter,
            id => {
                target = f
                    .find(id)
                    .cloned()
                    .ok_or_else(|| anyhow::anyhow!("No action requested"))?;
                ensure!(!target.protected, "Protected control");
                if let Some(t) = &s.text {
                    ensure!(target.editable, "Target is not editable");
                    Gesture::Type {
                        text: t.clone(),
                        submit: s.submit,
                    }
                } else if let Some(key) = &s.hotkey {
                    Gesture::Shortcut { key: key.clone() }
                } else if let Some(dest) = &s.drag_to {
                    let candidates: Vec<_> = f
                        .targets
                        .iter()
                        .filter(|t| {
                            !t.protected && (t.id == *dest || t.label.eq_ignore_ascii_case(dest))
                        })
                        .collect();
                    ensure!(candidates.len() == 1, "Drag destination is ambiguous");
                    Gesture::Drag {
                        to: candidates[0].rect,
                    }
                } else if s.double {
                    Gesture::Double
                } else {
                    Gesture::Click
                }
            }
        };
        if s.click_binding().is_some() {
            ensure!(
                matches!(gesture, Gesture::Click),
                "A requested click was not matched"
            );
            let candidates = s.click_candidates(f)?;
            ensure!(
                candidates.is_empty() || candidates.iter().any(|t| t.id == target.id),
                "Different control than requested"
            );
        }
        Ok(Self { target, gesture })
    }
    // The review window receives the complete proposal. Do not persist this text.
    pub fn description(&self) -> String {
        let name = &self.target.label;
        match &self.gesture {
            Gesture::Click => format!("Click {name}"),
            Gesture::Double => format!("Double click {name}"),
            Gesture::Type { text, submit } => {
                let suffix = if *submit { " and press Enter" } else { "" };
                format!("Type in {name}{suffix}\n\n{text}")
            }
            Gesture::Scroll { lines } => format!(
                "Scroll {} lines {}",
                lines.unsigned_abs(),
                if *lines > 0 { "up" } else { "down" }
            ),
            Gesture::Drag { to } => {
                let (x, y) = to.center();
                format!("Drag {name} to ({x:.0}, {y:.0})")
            }
            Gesture::Shortcut { key } => format!("Use shortcut {key} in the active window"),
            Gesture::Enter => "Press Enter in the active window".into(),
            Gesture::OpenUrl { url } => format!("Open URL {url}"),
            Gesture::OpenApp { app } => format!("Open application {app}"),
        }
    }
    pub fn label(&self) -> String {
        let name = &self.target.label;
        match &self.gesture {
            Gesture::Click => name.clone(),
            Gesture::Double => format!("Double click {name}"),
            Gesture::Type { submit, .. } => {
                let suffix = if *submit { " and press Enter" } else { "" };
                format!("Type in {name}{suffix}")
            }
            Gesture::Drag { .. } => format!("Drag {name}"),
            Gesture::Shortcut { key } => format!("Shortcut {key}"),
            Gesture::OpenUrl { url } => format!("Open {url}"),
            Gesture::OpenApp { app } => format!("Open {app}"),
            _ => name.clone(),
        }
    }
}

#[derive(Default, Clone, Debug, Serialize, Deserialize)]
#[serde(default)]
pub struct Clocks {
    pub capture: f64,
    pub ax_scan: f64,
    pub decision: f64,
    pub safety: f64,
    pub dispatch: f64,
    pub feedback: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Receipt {
    pub req_id: String,
    // Journal order and plan position are independent. Routing, escalation and review
    // can all publish receipts for one action.
    pub sequence: usize,
    #[serde(default)]
    pub step: usize,
    pub at: String,
    pub mode: Mode,
    pub phase: String,
    pub message: String,
    pub reason: String,
    #[serde(default)]
    pub elapsed_ms: f64,
    pub clocks: Clocks,
    pub pick: Option<Pick>,
    pub rect: Option<Rect>,
    pub source: String,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub preview: String,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Review {
    pub nonce: String,
    pub req_id: String,
    pub label: String,
    pub context: String,
    pub reason: String,
    pub details: String,
    pub probability: f64,
    pub rect: Rect,
    pub expires: i64,
}
#[derive(Default, Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(default)]
pub struct Permissions {
    pub capture: bool,
    pub accessibility: bool,
    /// An event listener is actually watching for takeover and emergency stop.
    pub monitor: bool,
    /// macOS can grant access before its event listener has attached.
    pub monitor_allowed: bool,
    pub microphone: bool,
}

impl Permissions {
    pub fn control_issue(&self) -> &'static str {
        self.control_issue_on(&crate::platform::capabilities())
    }
    /// The recovery step for a host with the given capabilities.
    pub fn control_issue_on(&self, supports: &crate::platform::Capabilities) -> &'static str {
        if !supports.desktop_control {
            return "Desktop control is not available on this operating system yet. Chat, research, Studio, memory and voice still work.";
        }
        if supports.platform == "windows" {
            return if !self.monitor {
                "The input monitor that pauses Hover when you move the mouse or type is not running. Restart Hover."
            } else {
                "Bring the window you want to control to the front, then try again."
            };
        }
        if !self.accessibility {
            "Open Desktop setup to allow Accessibility for this copy of Hover."
        } else if !self.monitor_allowed && !self.monitor {
            "Open Desktop setup to allow Input Monitoring for this copy of Hover."
        } else {
            "Desktop control is reconnecting. Restart Hover if the input monitor stays offline."
        }
    }
}
