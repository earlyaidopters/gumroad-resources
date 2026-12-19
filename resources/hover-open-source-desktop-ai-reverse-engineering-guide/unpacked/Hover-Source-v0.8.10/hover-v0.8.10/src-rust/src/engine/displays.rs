use super::*;
use crate::{navigation, platform::Display};
use regex::Regex;
use std::sync::LazyLock;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(super) enum TargetDisplay {
    Widget,
    Main,
    Secondary,
    Other,
    Exact(u32),
}

fn qualifier(input: &str) -> Option<(TargetDisplay, std::ops::Range<usize>)> {
    static WORDS: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)\b(?:(?:on|to|onto|from) )?(?<which>your|hover'?s|(?:the )?(?:main|primary|other|secondary|side|second)) (?:screen|display|monitor)\b").unwrap()
    });
    let captures = WORDS.captures(input)?;
    let target = match captures
        .name("which")?
        .as_str()
        .to_ascii_lowercase()
        .as_str()
    {
        "your" | "hovers" | "hover's" => TargetDisplay::Widget,
        "main" | "the main" | "primary" | "the primary" => TargetDisplay::Main,
        "secondary" | "the secondary" | "second" | "the second" => TargetDisplay::Secondary,
        _ => TargetDisplay::Other,
    };
    Some((target, captures.get(0)?.range()))
}

fn starts_question(input: &str) -> bool {
    let q = navigation::without_prefix(input).to_ascii_lowercase();
    [
        "what",
        "where",
        "which",
        "how many",
        "read",
        "describe",
        "summarize",
        "summarise",
        "tell me",
    ]
    .into_iter()
    .any(|prefix| q.starts_with(prefix))
        && ![" and click ", " and open ", " then ", " and type "]
            .into_iter()
            .any(|s| q.contains(s))
}

pub(super) fn inventory_question(input: &str) -> bool {
    let q = input.to_ascii_lowercase();
    starts_question(&q)
        && [
            "each screen",
            "each display",
            "each monitor",
            "both screens",
            "both displays",
            "which screen are you on",
            "which display are you on",
            "which monitor are you on",
            "how many screens",
            "how many displays",
        ]
        .into_iter()
        .any(|s| q.contains(s))
}

pub(super) fn screen_question(input: &str) -> bool {
    inventory_question(input) || starts_question(input) && qualifier(input).is_some()
}

pub(super) fn read_target(input: &str) -> Option<TargetDisplay> {
    qualifier(input).map(|(target, _)| target)
}

pub(super) fn extract_source(input: &str) -> (String, Option<TargetDisplay>) {
    if let Some((target, range)) = qualifier(input) {
        let suffix = input[range.end..].trim_start();
        // Transcripts sometimes repeat the noun as in "the other screen display".
        let suffix = suffix
            .strip_prefix("display")
            .filter(|rest| rest.is_empty() || rest.starts_with(|c: char| !c.is_alphanumeric()))
            .unwrap_or(suffix);
        return (
            format!("{} {suffix}", input[..range.start].trim_end()),
            Some(target),
        );
    }
    (input.to_owned(), None)
}

pub(super) fn source_correction(input: &str) -> Option<TargetDisplay> {
    let input = input.trim();
    let last = input
        .rsplit_once(',')
        .filter(|(fillers, _)| {
            fillers.split(',').all(|f| {
                matches!(
                    f.trim().to_ascii_lowercase().as_str(),
                    "no" | "dude"
                        | "like"
                        | "please"
                        | "it's"
                        | "it's on the"
                        | "it’s"
                        | "it’s on the"
                )
            })
        })
        .map_or(input, |(_, last)| last.trim());
    // A bare "the other one" answers "which display?" when one was asked.
    if matches!(
        last.trim_end_matches(['.', '!', '?'])
            .to_ascii_lowercase()
            .as_str(),
        "the other one" | "other one" | "the other" | "not this one" | "not that one"
    ) {
        return Some(TargetDisplay::Other);
    }
    let (remaining, target) = extract_source(last);
    let remaining = remaining
        .trim()
        .trim_end_matches(['.', '!', '?'])
        .trim()
        .to_ascii_lowercase();
    matches!(
        remaining.as_str(),
        "" | "it's" | "it’s" | "it is" | "look" | "use" | "check" | "try" | "i meant" | "no,"
    )
    .then_some(target)
    .flatten()
}

pub(super) fn open_target(input: &str) -> Result<Option<(TargetDisplay, navigation::Navigation)>> {
    let Some((target, range)) = qualifier(input) else {
        return Ok(None);
    };
    let before = input[..range.start].trim_matches(|c: char| c.is_whitespace() || c == ',');
    let after = input[range.end..].trim_matches(|c: char| c.is_whitespace() || c == ',');
    let words = format!("{before} {after}");
    let words = navigation::without_prefix(words.trim());
    let lower = words.to_ascii_lowercase();
    let open = if lower.starts_with("pull up ") {
        format!("Open {}", &words[8..])
    } else if lower.starts_with("pull ") && lower.trim_end_matches(['.', '!']).ends_with(" up") {
        format!(
            "Open {}",
            words.trim_end_matches(['.', '!'])[5..].trim_end_matches(" up")
        )
    } else {
        words.into_owned()
    };
    // Only an open request is placed on a display here. "Click Save on the
    // other screen" names a display but is ordinary work for the planner.
    let wants_open = [
        "open ", "launch ", "show ", "start ", "go to ", "visit ", "put ", "move ",
    ]
    .iter()
    .any(|verb| open.to_ascii_lowercase().starts_with(verb));
    let destination =
        navigation::parse(&open).filter(|nav| nav.compare.is_none() && nav.video.is_none());
    match destination {
        Some(destination) => Ok(Some((target, destination))),
        None if wants_open => {
            anyhow::bail!("Name the app or page you want opened on that display")
        }
        None => Ok(None),
    }
}

pub(super) fn select(displays: &[Display], target: TargetDisplay) -> Result<&Display> {
    select_relative(displays, target, None)
}

pub(super) fn select_relative(
    displays: &[Display],
    target: TargetDisplay,
    reference: Option<u32>,
) -> Result<&Display> {
    match target {
        TargetDisplay::Exact(id) => displays
            .iter()
            .find(|d| d.id == id)
            .context("The selected display is no longer available"),
        TargetDisplay::Main => displays
            .iter()
            .find(|d| d.primary)
            .context("The main display is unavailable"),
        TargetDisplay::Widget => displays
            .iter()
            .find(|d| d.widget)
            .context("Show Hover’s widget to choose its display"),
        TargetDisplay::Secondary => {
            let mut secondary = displays.iter().filter(|d| !d.primary);
            let display = secondary
                .next()
                .context("The secondary display is unavailable")?;
            ensure!(
                secondary.next().is_none(),
                "Choose which secondary display to use"
            );
            Ok(display)
        }
        TargetDisplay::Other => {
            ensure!(
                displays.len() == 2,
                "The other screen requires exactly two active displays"
            );
            let reference = match reference {
                Some(id) if displays.iter().any(|d| d.id == id) => id,
                Some(_) => bail!("The display Hover was using has disconnected"),
                None => select(displays, TargetDisplay::Widget)?.id,
            };
            displays
                .iter()
                .find(|d| d.id != reference)
                .context("The other display is unavailable")
        }
    }
}

pub(super) fn describe(displays: &[Display], redactor: &guard::Redactor) -> String {
    let mut lines = Vec::new();
    for display in displays {
        let role = match (display.primary, display.widget) {
            (true, true) => "main display and Hover’s screen",
            (true, false) => "main display",
            (false, true) => "Hover’s screen",
            (false, false) => "secondary display",
        };
        let mut apps = Vec::new();
        for win in display.windows.iter().filter(|w| !guard::private_window(w)) {
            let app = redactor.display(&short(&win.app, 48));
            if !app.is_empty() && !apps.contains(&app) {
                apps.push(app);
            }
            if apps.len() == 3 {
                break;
            }
        }
        let visible = if apps.is_empty() {
            "no readable app window".into()
        } else {
            apps.join(", ")
        };
        lines.push(format!(
            "{} ({role}): {visible}.",
            redactor.display(&short(&display.name, 60))
        ));
    }
    lines.join("\n")
}

enum WindowProcedure {
    Tile(&'static str, Option<TargetDisplay>),
    Hide(String),
}

pub(super) fn is_window_procedure(input: &str) -> bool {
    parse_window_procedure(input).is_some()
}
fn parse_window_procedure(input: &str) -> Option<WindowProcedure> {
    let q = crate::controls::command(input).to_ascii_lowercase();
    if let Some(rest) = q.strip_prefix("hide ") {
        let app = navigation::installed_application(rest.trim())?;
        return Some(WindowProcedure::Hide(app));
    }
    // "Snap this window to the left", "put the window on the right side".
    static SIDE: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"^(?:tile|snap|dock|put|move) (?:this |the |my )?(?:window )?(?:to |on |onto )?(?:the )?(left|right)(?: (?:half|side))?(?: of (?:the |my )?(?:screen|display))?$").unwrap()
    });
    if let Some(side) = SIDE.captures(crate::utterance::tail(&q)) {
        return Some(WindowProcedure::Tile(
            if &side[1] == "left" { "left" } else { "right" },
            None,
        ));
    }
    if matches!(
        q.as_str(),
        "tile left"
            | "snap left"
            | "tile window left"
            | "snap window left"
            | "snap this window left"
            | "tile this window left"
            | "move window to the left half"
            | "move window left"
            | "left half"
    ) {
        return Some(WindowProcedure::Tile("left", None));
    }
    if matches!(
        q.as_str(),
        "tile right"
            | "snap right"
            | "tile window right"
            | "snap window right"
            | "snap this window right"
            | "tile this window right"
            | "move window to the right half"
            | "move window right"
            | "right half"
    ) {
        return Some(WindowProcedure::Tile("right", None));
    }
    if matches!(
        q.as_str(),
        "maximize"
            | "maximize window"
            | "maximize this window"
            | "fill screen"
            | "fill the screen"
            | "expand window"
    ) {
        return Some(WindowProcedure::Tile("maximize", None));
    }
    if matches!(
        q.as_str(),
        "center window" | "center this window" | "center the window"
    ) {
        return Some(WindowProcedure::Tile("center", None));
    }
    if matches!(
        q.as_str(),
        "minimize" | "minimize window" | "minimize this window" | "minimize the window"
    ) {
        return Some(WindowProcedure::Tile("minimize", None));
    }
    if let Some((target, range)) = qualifier(&q) {
        let before = q[..range.start].trim();
        let after = q[range.end..].trim();
        if after.is_empty()
            && matches!(
                before,
                "move window"
                    | "move this window"
                    | "move the window"
                    | "send window"
                    | "send this window"
                    | "put this window"
            )
        {
            return Some(WindowProcedure::Tile("move_display", Some(target)));
        }
    }
    None
}

impl Run<'_> {
    pub(super) async fn window_procedure(
        &mut self,
        c: &Session<'_>,
        goal: &str,
    ) -> Result<Option<Value>> {
        let Some(proc) = parse_window_procedure(goal) else {
            return Ok(None);
        };
        ensure!(
            self.mode != Mode::Background,
            "Window controls are unavailable in Background mode"
        );
        if !self.mode.drives_desktop() {
            let label = c.k.redactor.display(goal);
            self.log("preview", &label, "Window unchanged", None, None, None)?;
            return Ok(Some(
                json!({"message":format!("Preview · {label}. Window unchanged."),"proposed":label,"needs_drive":self.mode==Mode::DryRun}),
            ));
        }
        self.ready().await?;
        self.via = "Direct · Window".into();
        self.step = 1;
        self.engine.event(
            "desktop",
            json!({"req_id":self.id,"mode":self.mode,"activity":"Arranging window"}),
        );
        let done = match proc {
            WindowProcedure::Hide(app) => {
                let dev = self.engine.device.clone();
                let lock = self.engine.lock.clone();
                let t = self.ticket;
                let name = app.clone();
                let ok = tokio::task::spawn_blocking(move || {
                    ensure!(lock.live(t), "Window action stopped");
                    dev.hide_app(&name)
                })
                .await??;
                ensure!(ok, "{app} is not currently running.");
                format!("Hid {app}.")
            }
            WindowProcedure::Tile(action, target_disp) => {
                let display_id = if let Some(target) = target_disp {
                    Some(self.engine.display(target).await?.id)
                } else {
                    None
                };
                let dev = self.engine.device.clone();
                let lock = self.engine.lock.clone();
                let t = self.ticket;
                tokio::task::spawn_blocking(move || {
                    ensure!(lock.live(t), "Window action stopped");
                    dev.window_action(action, display_id)
                })
                .await??
            }
        };
        self.log(
            "complete",
            &done,
            "Direct window procedure",
            None,
            None,
            None,
        )?;
        Ok(Some(json!({"answer":done,"message":done})))
    }
    pub(super) async fn open_on_display(
        &mut self,
        c: &Session<'_>,
        goal: &str,
    ) -> Result<Option<Value>> {
        let Some((target, mut destination)) = open_target(goal)? else {
            return Ok(None);
        };
        let display = self.engine.display(target).await?;
        if matches!(destination.destination, navigation::Destination::Url(_)) {
            destination.browser.get_or_insert("Google Chrome");
        }
        self.log(
            "routing",
            &c.k.redactor.display(goal),
            "Requested display",
            None,
            None,
            None,
        )?;
        self.via = "Direct · Display".into();
        self.step = 1;
        self.display = Some(display);
        self.engine.event(
            "desktop",
            json!({"req_id":self.id,"mode":self.mode,"activity":destination.activity()}),
        );
        Ok(Some(
            self.launch(c, destination, None, 0., true).await?.value,
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn screen_names_refer_to_hover_and_the_system_primary_independently() {
        let screens = [
            Display {
                id: 9,
                name: "External".into(),
                primary: true,
                widget: false,
                windows: vec![],
            },
            Display {
                id: 5,
                name: "Built-in".into(),
                primary: false,
                widget: true,
                windows: vec![],
            },
        ];
        assert_eq!(select(&screens, TargetDisplay::Widget).unwrap().id, 5);
        assert_eq!(select(&screens, TargetDisplay::Main).unwrap().id, 9);
        assert_eq!(select(&screens, TargetDisplay::Other).unwrap().id, 9);
        assert_eq!(
            select_relative(&screens, TargetDisplay::Other, Some(9))
                .unwrap()
                .id,
            5
        );
        assert_eq!(
            source_correction("It's on the, it's on the other screen display."),
            Some(TargetDisplay::Other)
        );
        assert_eq!(
            source_correction("No, use the side screen"),
            Some(TargetDisplay::Other)
        );
        assert!(source_correction("Delete the notes, use the other screen").is_none());
        assert!(select(&screens[..1], TargetDisplay::Other).is_err());
        assert!(screen_question("What's on your screen?"));
        assert!(inventory_question("What apps are on each display?"));
        for goal in [
            "On your screen, pull up Calculator",
            "Pull Calculator up on your display",
        ] {
            let (display, nav) = open_target(goal).unwrap().unwrap();
            assert_eq!(display, TargetDisplay::Widget);
            assert_eq!(nav.target(), "Calculator");
        }
        assert!(open_target("On your screen, open Calculator and click History").is_err());
    }
}
