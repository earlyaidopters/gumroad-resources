//! A side-effect-free account of where a request would go, in the same order
//! the dispatcher checks. It runs no model, reads no screen and sends no input.
//! The routing evaluation and the decision trace both use it, so a route can
//! be measured and explained without executing it.
use super::*;
use serde::Serialize;

#[derive(Debug, Clone, Serialize, PartialEq)]
pub struct Preview {
    /// Stable route name, for example `browser.open_links` or `lane.answer`.
    pub route: &'static str,
    /// Free-form detail such as a parsed name, prompt or topic.
    pub detail: String,
    /// True when no model is consulted to choose this route.
    pub deterministic: bool,
    /// True when the dispatcher would read the active window before routing.
    pub reads_screen: bool,
}

/// Conversation state that changes routing without being part of the words.
#[derive(Debug, Clone, Copy, Default)]
pub struct Context {
    /// A tab batch is waiting for the user to name a display.
    pub pending_batch: bool,
    /// The request arrived as a final speech transcript.
    pub voice: bool,
    /// Fish Audio is the selected voice service.
    pub fish_voice: bool,
}

fn fixed(route: &'static str, detail: impl Into<String>) -> Preview {
    Preview {
        route,
        detail: detail.into(),
        deterministic: true,
        reads_screen: false,
    }
}

pub fn preview(request: &str, context: Context) -> Preview {
    let request = request.trim();
    if context.fish_voice {
        if let Some(query) = crate::fish::voice_request(request) {
            return fixed("voice.switch", query);
        }
    }
    if context.voice {
        if let Some(topic) = discovery::deep_research_topic(request) {
            return fixed(
                if topic.is_empty() {
                    "research.needs_topic"
                } else {
                    "research.web"
                },
                topic,
            );
        }
    }
    let command = workflow::command(request);
    let goal = match &command {
        Some(workflow::Command::Save(name)) => {
            return fixed("workflow.save", name.unwrap_or_default())
        }
        Some(workflow::Command::List) => return fixed("workflow.list", ""),
        Some(workflow::Command::Use { request, .. }) => request,
        None => request,
    };
    if stop_request(goal) {
        return fixed("stop", "");
    }
    if let Some(prompt) = codex_thread::prompt(goal) {
        return fixed("codex.thread", prompt);
    }
    let delegated = discovery::grok_prompt(goal, context.voice);
    if discovery::x_task(goal) && (delegated.is_none() || discovery::ranks_posts(goal)) {
        return fixed("x.research", "");
    }
    if let Some(prompt) = delegated {
        return fixed("grok.handoff", prompt);
    }
    if let Some(batch) = post_tabs::requested(goal) {
        return fixed("browser.open_links", batch.goal());
    }
    if context.pending_batch && displays::source_correction(goal).is_some() {
        return fixed("display.source_correction", "");
    }
    if post_tabs::close_request(goal).is_some() {
        return fixed("browser.close_opened_tabs", "");
    }
    if post_tabs::unresolved_tab_follow_up(goal) {
        return fixed("browser.close_unresolved", "");
    }
    let navigation = crate::navigation::parse(goal);
    let ordered = if navigation.is_none() {
        click_sequence(goal)
    } else {
        None
    };
    // Order inside `Run::process`.
    if goal.eq_ignore_ascii_case("status") {
        return fixed("status", "");
    }
    if let Some((save, text)) = memory_command(goal) {
        return fixed(if save { "memory.save" } else { "memory.recall" }, text);
    }
    if let Some(text) = caption_command(goal) {
        return fixed("debug.label", text);
    }
    if let Some(command) = crate::controls::system_canonical(goal) {
        return fixed("system.command", command);
    }
    if displays::is_window_procedure(goal) {
        return fixed("window.procedure", crate::controls::command(goal));
    }
    if crate::controls::direct_shortcut(goal).is_some() {
        return fixed("shortcut", crate::controls::command(goal));
    }
    if screen_question(goal) {
        return Preview {
            reads_screen: true,
            deterministic: false,
            ..fixed("screen.question", "")
        };
    }
    match displays::open_target(goal) {
        Ok(Some((_, nav))) => return fixed("display.open", nav.target()),
        Err(error) => return fixed("display.error", error.to_string()),
        Ok(None) => {}
    }
    if let Some(control) = crate::controls::Control::from_request(goal)
        .filter(|control| !control.edits_image() || crate::controls::names_studio(goal))
    {
        use crate::controls::Control::*;
        return match control {
            Navigate { tab } => fixed("panel.navigate", tab),
            PrepareImage { prompt, .. } if !prompt.to_lowercase().contains("edit the image ") => {
                fixed(
                    "studio.generate_image",
                    crate::controls::image_ratio(&prompt),
                )
            }
            PrepareImage { .. } | LoadImage { .. } => fixed("studio.control", "image"),
            ColorGrade { field, delta } => fixed("studio.control", format!("{field} {delta:+}")),
            AddText { text } => fixed("studio.control", format!("text {text}")),
            DrawCircle { .. } | DropPin { .. } | Compare | Undo => fixed("studio.control", ""),
        };
    }
    if let Some(nav) = navigation {
        return fixed("navigation.launch", nav.target());
    }
    if ordered.is_some() {
        return fixed("click.sequence", "");
    }
    let reads_screen = needs_initial_screen(goal, &PlanningContext::default());
    if let Some((lane, plan)) = local_route(goal) {
        return Preview {
            route: lane_name(lane, plan),
            detail: if lane == Lane::DirectToolWorkspace {
                crate::controls::image_ratio(goal).into()
            } else {
                String::new()
            },
            deterministic: true,
            reads_screen,
        };
    }
    let (lane, plan) = keyword_route(goal);
    Preview {
        route: "lane.model",
        detail: format!("without Decision 2: {}", lane_name(lane, plan)),
        deterministic: false,
        reads_screen,
    }
}

fn lane_name(lane: Lane, plan: bool) -> &'static str {
    match (lane, plan) {
        (Lane::DesktopReflex, true) => "lane.desktop.plan",
        (Lane::DesktopReflex, false) => "lane.desktop.click",
        (Lane::FirecrawlResearch, _) => "research.web",
        (Lane::DirectToolWorkspace, _) => "studio.generate_image",
        (Lane::CodingAgentHandoff, _) => "lane.code",
        (Lane::VoiceAnswerOnly, _) => "lane.answer",
    }
}
