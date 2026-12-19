//! Typed, local-only view controls. Neither remote clients nor screen content
//! can select a desktop mode, save credentials or answer an approval.
use anyhow::{ensure, Context, Result};
use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{
    collections::HashMap,
    sync::{LazyLock, Mutex},
    time::Duration,
};
use tokio::sync::oneshot;
use uuid::Uuid;

#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
#[serde(tag = "action", rename_all = "snake_case", deny_unknown_fields)]
pub enum Control {
    Navigate { tab: String },
    ColorGrade { field: String, delta: i32 },
    DrawCircle { x: f64, y: f64 },
    DropPin { x: f64, y: f64 },
    AddText { text: String },
    Compare,
    Undo,
    PrepareImage { prompt: String, size: String },
    LoadImage { url: String, prompt: String },
}
pub const TABS: [&str; 7] = [
    "session",
    "research",
    "studio",
    "memory",
    "workspace",
    "code",
    "connections",
];
pub const FILTERS: [&str; 5] = ["contrast", "exposure", "warmth", "saturation", "vignette"];
pub fn image_ratio(prompt: &str) -> &'static str {
    let lower = prompt.to_lowercase();
    if let Some(ratio) = ["16:9", "9:16", "1:1", "4:5"]
        .into_iter()
        .find(|r| lower.contains(r))
    {
        ratio
    } else if lower.contains("vertical") || lower.contains("portrait format") {
        "9:16"
    } else if lower.contains("square") {
        "1:1"
    } else {
        "16:9"
    }
}
pub fn system_command(input: &str) -> bool {
    system_canonical(input).is_some()
}

/// A system control in the one spelling every platform adapter understands:
/// `mute`, `unmute`, `volume up`, `volume down`, `volume 30`, `dark mode on`,
/// `dark mode off` or `toggle dark mode`. People phrase these many ways. The
/// adapter should not have to know them all.
pub fn system_canonical(input: &str) -> Option<String> {
    static SOUND: &str = r"(?:the |my )?(?:volume|sound|audio)";
    static BIT: &str = r"(?: (?:a )?(?:bit|little|little bit|touch|notch|tad))?";
    static RULES: LazyLock<Vec<(Regex, &'static str)>> = LazyLock::new(|| {
        let rule = |pattern: String, name: &'static str| (Regex::new(&pattern).unwrap(), name);
        vec![
            rule(r"^mute(?: (?:the |my )?(?:volume|sound|audio|mac|computer|speakers?))?$".into(), "mute"),
            rule(r"^unmute(?: (?:the |my )?(?:volume|sound|audio|mac|computer|speakers?))?$".into(), "unmute"),
            rule(format!(r"^(?:(?:turn|crank|bring) {SOUND} up|(?:turn|crank) up {SOUND}|(?:raise|increase) {SOUND}|volume up|louder|make it louder){BIT}$"), "volume up"),
            rule(format!(r"^(?:(?:turn|bring) {SOUND} down|turn down {SOUND}|(?:lower|decrease|reduce) {SOUND}|volume down|quieter|make it quieter){BIT}$"), "volume down"),
            rule(r"^(?:dark mode(?: on)?|(?:enable|turn on|switch to|use|go to) (?:the )?dark mode)$".into(), "dark mode on"),
            rule(r"^(?:light mode(?: on)?|dark mode off|(?:disable|turn off) (?:the )?dark mode|(?:enable|turn on|switch to|use|go to) (?:the )?light mode)$".into(), "dark mode off"),
            rule(r"^toggle (?:the )?(?:dark mode|appearance)$".into(), "toggle dark mode"),
        ]
    });
    static LEVEL: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"^(?:(?:set|put|change|turn) )?(?:the |my )?(?:volume|sound)(?: (?:to|at))? ([0-9]{1,3})(?: ?%| percent)?$").unwrap()
    });
    let text = crate::utterance::tail(command(input)).to_lowercase();
    if let Some(level) = LEVEL.captures(&text) {
        return Some(format!("volume {}", level[1].parse::<u32>().ok()?.min(100)));
    }
    RULES
        .iter()
        .find(|(pattern, _)| pattern.is_match(&text))
        .map(|(_, name)| (*name).to_owned())
}

/// Whether a request names the Studio or an image in it. Studio edits such
/// as "add a title" only apply when it does, or when the conversation was
/// just working on a Studio image. Otherwise they are work for another app.
pub fn names_studio(input: &str) -> bool {
    static WORDS: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)\b(?:studio|image|photo|picture|infographic|thumbnail|poster|canvas|colou?rs?|artwork)\b").unwrap()
    });
    WORDS.is_match(input)
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum DirectShortcut {
    Scroll {
        lines: i32,
        label: &'static str,
    },
    Key {
        key: &'static str,
        label: &'static str,
        browser_only: bool,
    },
}
/// Safe, non-destructive keyboard and scroll procedures that never need an LLM round-trip.
pub fn direct_shortcut(input: &str) -> Option<DirectShortcut> {
    let q = command(input).to_ascii_lowercase();
    match q.as_str() {
        "scroll down" | "page down" => Some(DirectShortcut::Scroll {
            lines: -6,
            label: "Scrolled down",
        }),
        "scroll down more" | "scroll down a lot" | "scroll further down" => {
            Some(DirectShortcut::Scroll {
                lines: -12,
                label: "Scrolled further down",
            })
        }
        "scroll up" | "page up" => Some(DirectShortcut::Scroll {
            lines: 6,
            label: "Scrolled up",
        }),
        "scroll up more" | "scroll up a lot" => Some(DirectShortcut::Scroll {
            lines: 12,
            label: "Scrolled further up",
        }),
        "refresh" | "reload" | "refresh page" | "reload page" | "refresh this page"
        | "reload this page" => Some(DirectShortcut::Key {
            key: "reload",
            label: "Reloaded the page",
            browser_only: true,
        }),
        "go back" | "browser back" | "back a page" => Some(DirectShortcut::Key {
            key: "back",
            label: "Navigated back",
            browser_only: true,
        }),
        "go forward" | "browser forward" | "forward a page" => Some(DirectShortcut::Key {
            key: "forward",
            label: "Navigated forward",
            browser_only: true,
        }),
        "new tab" | "open a new tab" | "open new tab" => Some(DirectShortcut::Key {
            key: "new_tab",
            label: "Opened a new tab",
            browser_only: true,
        }),
        "press escape" | "hit escape" => Some(DirectShortcut::Key {
            key: "escape",
            label: "Pressed Escape",
            browser_only: false,
        }),
        _ => None,
    }
}
/// Normalize only leading conversational phrases. Preserve the original
/// spelling and case of the artwork prompt or headline.
pub(crate) fn command(input: &str) -> &str {
    static LEAD: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)^(?:(?:yeah|yep|okay|ok|alright|hey hover|hover|great|now|actually|please|could you|can you|would you|go ahead and|go and)[,!.]?\s+){1,6}").unwrap()
    });
    let raw = crate::utterance::lead(input)
        .trim_end_matches(['.', '!', '?'])
        .trim_end();
    let line = LEAD.find(raw).map_or(raw, |m| &raw[m.end()..]);
    if line.get(..3).is_some_and(|w| w.eq_ignore_ascii_case("go "))
        && !line[3..].to_ascii_lowercase().starts_with("to ")
    {
        line[3..].trim_start()
    } else {
        line
    }
}
/// A request for words about an image must not start a paid generation.
pub(crate) fn image_instructions(input: &str) -> bool {
    static TEXT: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(
        r"(?i)\b(?:(?:image|photo|picture|poster|thumbnail|nano ?banana(?: 3)?) (?:prompts?|ideas?|descriptions?|concepts?|briefs?|instructions?|pricing|costs?|tutorials?|generators?|models?)|(?:prompts?|ideas?|concepts?|instructions?|tutorials?) (?:for|about|to) (?:a |an )?(?:image|photo|poster|thumbnail|nano ?banana)|prompt only|without generating|(?:do not|don['’]t|never) (?:actually )?(?:generate|create|make|render)|how (?:much|do|would)|(?:a |the )?(?:prompts?|instructions?|ideas?) (?:for|to|about)|what (?:would|does) it cost)\b").unwrap()
    });
    TEXT.is_match(input)
}
impl Control {
    /// Opening a panel or generating an image is unambiguous. Every other
    /// control edits the current Studio image.
    pub fn edits_image(&self) -> bool {
        !matches!(
            self,
            Self::Navigate { .. } | Self::PrepareImage { .. } | Self::LoadImage { .. }
        )
    }
    pub fn validate(&self) -> Result<()> {
        match self {
            Self::Navigate { tab } => ensure!(TABS.contains(&tab.as_str()), "Unknown panel"),
            Self::ColorGrade { field, delta } => ensure!(
                FILTERS.contains(&field.as_str()) && (-75..=75).contains(delta) && *delta != 0,
                "Invalid adjustment"
            ),
            Self::DrawCircle { x, y } | Self::DropPin { x, y } => ensure!(
                (0.0..=1.).contains(x) && (0.0..=1.).contains(y),
                "Invalid coordinates"
            ),
            Self::AddText { text } => ensure!(
                !text.trim().is_empty() && text.chars().count() <= 100,
                "Use 1 to 100 characters"
            ),
            Self::PrepareImage { prompt, size } => ensure!(
                !prompt.trim().is_empty()
                    && prompt.len() <= 4000
                    && matches!(size.as_str(), "1K" | "4K"),
                "Check the image prompt"
            ),
            Self::LoadImage { url, prompt } => ensure!(
                (url.starts_with("data:image/png;base64,")
                    || url.starts_with("data:image/jpeg;base64,")
                    || url.starts_with("data:image/webp;base64,"))
                    && url.len() < 25_000_000
                    && prompt.len() <= 4000,
                "Invalid studio image"
            ),
            _ => {}
        }
        Ok(())
    }
    pub fn from_request(input: &str) -> Option<Self> {
        let raw = command(input);
        let lower = raw.to_lowercase();
        let q = lower.as_str();
        for prefix in ["open up ", "open ", "show ", "go to ", "switch to "] {
            if let Some(tab) = q.strip_prefix(prefix) {
                let tab = tab
                    .trim_start_matches("the ")
                    .trim_start_matches("your ")
                    .trim_end_matches(" tab")
                    .trim_end_matches(" panel");
                if TABS.contains(&tab) {
                    return Some(Self::Navigate {
                        tab: tab.to_owned(),
                    });
                }
            }
        }
        static STUDIO: LazyLock<Regex> = LazyLock::new(|| {
            Regex::new(r"(?i)^(?:(?:in (?:the )?)?studio,?\s+)?(.+?)(?:\s+in (?:the )?studio)?$")
                .unwrap()
        });
        let direct = STUDIO
            .captures(raw)
            .and_then(|m| m.get(1))
            .map_or(raw, |v| v.as_str());
        let direct_lower = direct.to_lowercase();
        let q = direct_lower.as_str();
        if matches!(
            q,
            "compare versions"
                | "compare images"
                | "compare edits"
                | "toggle compare"
                | "show before and after"
                | "show me the before and after"
        ) {
            return Some(Self::Compare);
        }
        if matches!(
            q,
            "undo edit"
                | "undo last edit"
                | "undo studio edit"
                | "undo that edit"
                | "undo the last edit"
        ) {
            return Some(Self::Undo);
        }
        static TITLE: LazyLock<Regex> = LazyLock::new(|| {
            Regex::new(r"(?i)^(?:add|place) (?:a |the )?(?:headline|text|title)(?: that (?:says|reads)| reading| saying)?[: ]+\s*(.+)$").unwrap()
        });
        if let Some(m) = TITLE.captures(direct) {
            let text = m[1].trim();
            let unquoted = [('“', '”'), ('"', '"'), ('‘', '’'), ('\'', '\'')]
                .iter()
                .find_map(|(left, right)| text.strip_prefix(*left)?.strip_suffix(*right))
                .unwrap_or(text);
            return Some(Self::AddText {
                text: unquoted.to_owned(),
            });
        }
        static GRADE: LazyLock<Regex> = LazyLock::new(|| {
            Regex::new(r"^(?:(increase|decrease|raise|lower|boost|reduce|add|adjust|turn up|turn down) )?(?:the )?(contrast|exposure|saturation|warmth|vignette)(?: (?:by )?([+-]?\d{1,2})(?:%| points)?)?$").unwrap()
        });
        if let Some(matches) = GRADE.captures(q) {
            let verb = matches.get(1).map(|v| v.as_str());
            if verb.is_none() && matches.get(3).is_none() {
                return None;
            }
            let n = matches
                .get(3)
                .and_then(|v| v.as_str().parse::<i32>().ok())
                .unwrap_or(16);
            return Some(Self::ColorGrade {
                field: matches[2].into(),
                delta: if matches!(verb, Some("decrease" | "lower" | "reduce" | "turn down")) {
                    -n.abs()
                } else {
                    n
                },
            });
        }
        static ADJUST: LazyLock<Regex> = LazyLock::new(|| {
            Regex::new(
            r"^make (?:that|it|(?:this|that|the) (?:image|photo|picture|shot|thumbnail|poster|infographic|colou?rs)) (?:a (?:little |tiny )?bit |a little |slightly |a touch )?(warmer|cooler|brighter|darker)$"
        ).unwrap()
        });
        // "Cool the image down a touch", "warm it up a little".
        static VERB: LazyLock<Regex> = LazyLock::new(|| {
            Regex::new(
            r"^(warm|cool|brighten|darken) (?:that|it|(?:this|that|the) (?:image|photo|picture|shot|thumbnail|poster|infographic|colou?rs))(?: (?:up|down))?(?: (?:a (?:little |tiny )?bit|a little|slightly|a touch))?$"
        ).unwrap()
        });
        let verb_form = VERB
            .captures(q)
            .and_then(|m| m.get(1))
            .map(|v| match v.as_str() {
                "warm" => "warmer",
                "cool" => "cooler",
                "brighten" => "brighter",
                _ => "darker",
            });
        if let Some((field, delta)) = match verb_form.unwrap_or_else(|| {
            ADJUST
                .captures(q)
                .and_then(|m| m.get(1))
                .map_or(q, |v| v.as_str())
        }) {
            "warmer" | "warm it up" => Some(("warmth", 18)),
            "cooler" | "cool it down" => Some(("warmth", -18)),
            "brighter" | "brighten it" => Some(("exposure", 14)),
            "darker" | "darken it" => Some(("exposure", -14)),
            _ => None,
        } {
            return Some(Self::ColorGrade {
                field: field.into(),
                delta,
            });
        }
        static DRAW: LazyLock<Regex> = LazyLock::new(|| {
            Regex::new(r"^(draw|drop|place|add) (?:a )?(circle|pin)(?: (?:at|in|on) (?:the )?(center|middle|top left|top right|bottom left|bottom right|left|right|top|bottom))?$").unwrap()
        });
        if let Some(m) = DRAW.captures(q) {
            let at = m.get(3).map_or("center", |v| v.as_str());
            let x = if at.contains("right") {
                0.75
            } else if at.contains("left") {
                0.25
            } else {
                0.5
            };
            let y = if at.contains("bottom") {
                0.75
            } else if at.contains("top") {
                0.25
            } else {
                0.5
            };
            return Some(if &m[2] == "pin" {
                Self::DropPin { x, y }
            } else {
                Self::DrawCircle { x, y }
            });
        }
        if image_instructions(q) {
            return None;
        }
        static CREATE: LazyLock<Regex> = LazyLock::new(|| {
            Regex::new(
            r"^(?:generate|create|make|render|design|draw) (?:me |us )?(?:a |an )?(?:(?:square|vertical|widescreen|landscape|portrait|realistic|photorealistic|cinematic|4k|1k) )?(?:image|photo|picture|poster|thumbnail|illustration|studio asset|artwork) (?:of|for|showing|with|featuring|about|that shows) .+"
        ).unwrap()
        });
        if CREATE.is_match(q)
            || [
                "generate an image ",
                "generate image ",
                "create an image ",
                "create image ",
                "create a nano banana ",
                "create nano banana ",
                "generate a nano banana ",
                "generate nano banana ",
                "make a nano banana ",
                "nano banana image of ",
                "nano banana 3 image of ",
                "edit the image ",
                "generate a picture ",
                "make an image ",
                "create a thumbnail ",
                "generate a thumbnail ",
                "make a thumbnail ",
            ]
            .iter()
            .any(|v| q.starts_with(v))
            || (["create ", "generate ", "make ", "draw "]
                .iter()
                .any(|v| q.starts_with(v))
                && ["nano banana", "nanobanana", "studio asset", "studio image"]
                    .iter()
                    .any(|v| q.contains(v)))
        {
            return Some(Self::PrepareImage {
                prompt: raw.into(),
                size: if q
                    .split_whitespace()
                    .any(|w| w.trim_matches([',', '.']) == "4k")
                {
                    "4K"
                } else {
                    "1K"
                }
                .into(),
            });
        }
        None
    }
}
#[derive(Default)]
pub struct PendingUi {
    replies: Mutex<HashMap<String, oneshot::Sender<bool>>>,
}
struct Waiting<'a> {
    id: String,
    ui: &'a PendingUi,
}
impl Drop for Waiting<'_> {
    fn drop(&mut self) {
        self.ui.replies.lock().unwrap().remove(&self.id);
    }
}
impl PendingUi {
    pub fn ack(&self, id: &str, ok: bool) -> Result<()> {
        self.replies
            .lock()
            .unwrap()
            .remove(id)
            .context("No matching control request")?
            .send(ok)
            .map_err(|_| anyhow::anyhow!("Control expired"))?;
        Ok(())
    }
    pub fn stop(&self) {
        self.replies.lock().unwrap().clear();
    }
    pub async fn deliver(&self, control: &Control, sink: &crate::engine::Sink) -> Result<Value> {
        control.validate()?;
        let (tx, rx) = oneshot::channel();
        let request = Waiting {
            id: Uuid::new_v4().to_string(),
            ui: self,
        };
        self.replies.lock().unwrap().insert(request.id.clone(), tx);
        sink("ui_request", json!({"reqId":request.id,"control":control}));
        let acked = matches!(
            tokio::time::timeout(Duration::from_secs(5), rx).await,
            Ok(Ok(true))
        );
        ensure!(acked, "The console could not apply that change");
        Ok(
            json!({"reqId":request.id,"acked":true,"message":match control{Control::PrepareImage{..}=>"Image prompt ready for review",Control::LoadImage{..}=>"Loaded into Studio",Control::Navigate{..}=>"Panel opened",_=>"Canvas updated"}}),
        )
    }
}

#[cfg(test)]
mod procedure_tests {
    use super::*;

    #[test]
    fn fast_path_system_and_shortcut_procedures_match_natural_commands() {
        for cmd in [
            "please mute",
            "turn up the volume",
            "set volume to 45%",
            "switch to dark mode",
            "turn off dark mode",
            "volume down",
        ] {
            assert!(system_command(cmd), "expected system_command for {cmd}");
        }
        assert!(matches!(
            direct_shortcut("scroll down"),
            Some(DirectShortcut::Scroll { lines: -6, .. })
        ));
        assert!(matches!(
            direct_shortcut("please reload this page"),
            Some(DirectShortcut::Key {
                key: "reload",
                browser_only: true,
                ..
            })
        ));
        assert!(direct_shortcut("delete all files").is_none());
    }
}
