use super::*;
use crate::{
    navigation::{self, Navigation},
    providers::AgentMove,
};
use std::collections::HashSet;

pub(super) fn window_pick(choice: &str) -> Pick {
    Pick {
        choice: choice.into(),
        confidence: 1.,
        external: 0.,
        injection: 0.,
        previous: 1.,
        clarity: 2.,
        usage: Usage::default(),
        model: "planner".into(),
    }
}
// Only skip generation for the user's next literal, uniquely visible button.
// A suggestion from page content alone never grants permission to click.
fn named_next<'a>(goal: &str, done: usize, f: &'a Frame, pick: &Pick) -> Option<&'a Target> {
    if pick.confidence < 0.86
        || pick.clarity < decision::CLARITY_SURE
        || pick.external >= 0.45
        || pick.injection >= 0.45
    {
        return None;
    }
    let t = f.find(&pick.choice)?;
    if t.protected
        || !t.is_button_or_link()
        || t.editable
        || t.label.is_empty()
        || guard::danger(&t.label)
    {
        return None;
    }
    let name = click_directive(goal, done)?;
    (name == t.label.to_lowercase()
        && f.targets
            .iter()
            .filter(|other| other.label.eq_ignore_ascii_case(&t.label))
            .count()
            == 1)
        .then_some(t)
}
/// The `done`-th directive of the request, when the whole request is free of
/// conditions and that directive is a plain click or tap. Returns its label.
fn click_directive(goal: &str, done: usize) -> Option<String> {
    let q = navigation::without_prefix(goal).to_lowercase();
    if [
        "don't", "not ", "never ", "unless ", "before ", "if ", "without ", " or ", "except ",
        "until ", "after ", "when ",
    ]
    .iter()
    .any(|word| q.contains(word))
    {
        return None;
    }
    let directive = q
        .split(" then ")
        .nth(done)?
        .trim()
        .trim_end_matches(['.', ',', '!']);
    directive
        .strip_prefix("click ")
        .or_else(|| directive.strip_prefix("tap "))
        .map(str::to_owned)
}
/// True when the next directive names exactly one visible, safe button, so
/// Decision 2 alone can settle it.
fn literal_click(goal: &str, done: usize, f: &Frame) -> bool {
    click_directive(goal, done).is_some_and(|name| {
        let mut matches = f.targets.iter().filter(|t| t.label.to_lowercase() == name);
        matches.next().is_some_and(|t| {
            t.is_button_or_link() && !t.label.is_empty() && !guard::danger(&t.label)
        }) && matches.next().is_none()
    })
}
fn has_followup(goal: &str) -> bool {
    let q = goal.to_lowercase();
    [" then ", " and ", " followed by ", ", ", ";", " after "]
        .iter()
        .any(|word| q.contains(word))
}
// A planner cannot claim a whole sequence finished after just opening
// an app. Count explicit input verbs, without treating a requested summary
// or a single "open the browser and search" as another physical action.
fn required_actions(goal: &str) -> usize {
    static INPUT: std::sync::LazyLock<regex::Regex> = std::sync::LazyLock::new(|| {
        regex::Regex::new(r"(?i)(?:^|\bthen\s+|\band\s+|;\s*)(?:(?:please|also)\s+)?(?:double[ -]click|click|tap|type|paste|press|drag|scroll)\s+").unwrap()
    });
    let clean = navigation::without_prefix(goal);
    let n = INPUT.find_iter(&clean).count();
    (n + usize::from(wants_navigation(&clean))).max(1)
}
fn wants_navigation(goal: &str) -> bool {
    let q = navigation::without_prefix(goal).to_lowercase();
    [
        "open ",
        "go open ",
        "go onto ",
        "launch ",
        "navigate to ",
        "go to ",
        "go on ",
        "visit ",
        "search youtube ",
        "play ",
        "watch ",
    ]
    .iter()
    .any(|word| q.starts_with(word))
}
fn references_current_view(goal: &str) -> bool {
    static VIEW: std::sync::LazyLock<regex::Regex> = std::sync::LazyLock::new(|| {
        regex::Regex::new(r"(?i)\b(?:here|this (?:page|tab|window|screen|feed)|the (?:current|active) (?:page|tab|window|screen|feed)|my (?:current |active )?feed|(?:these|those) (?:posts|links|results|articles|stories|headlines|items|entries|products|listings|files))\b").unwrap()
    });
    static OPEN_VISIBLE_ITEMS: std::sync::LazyLock<regex::Regex> = std::sync::LazyLock::new(|| {
        regex::Regex::new(concat!(
            r"(?i)^(?:open(?: up)? )?(?:(?:all|each|every)(?: of)? )?(?:the )?",
            r"(?:(?:top|latest|visible|first|selected) )*(?:posts?|links?|results?|articles?|stories|headlines?|items?|entries|products?|listings?|files?)",
            r"(?: (?:in|into) (?:new|separate|individual) (?:tabs|windows))?[.!?]*$"
        )).unwrap()
    });
    VIEW.is_match(goal) || OPEN_VISIBLE_ITEMS.is_match(&navigation::without_prefix(goal))
}
fn launch_allowed_by_goal(goal: &str, nav: &Navigation) -> bool {
    let lower = goal.to_lowercase();
    let target = nav.target().to_lowercase();
    match nav.destination {
        navigation::Destination::App(_) => lower
            .split(|c: char| !c.is_alphanumeric())
            .collect::<Vec<_>>()
            .windows(target.split_whitespace().count().max(1))
            .any(|w| w.join(" ") == target),
        navigation::Destination::Url(_) => lower
            .split_whitespace()
            .any(|s| s.trim_end_matches(['.', ',']) == target),
    }
}
impl Run<'_> {
    pub(super) async fn agent_observation(
        &mut self,
        pixels: bool,
        expected: Option<(u32, u64)>,
    ) -> Result<Frame> {
        self.ready().await?;
        let frame = self.engine.observe(pixels).await?;
        if let Some((pid, id)) = expected {
            ensure!(
                frame.window.pid == pid && (id == 0 || frame.window.id == id),
                "Focus changed. I stopped before working in a different window."
            );
        }
        self.check_agent_frame(frame)
    }
    pub(super) fn check_agent_frame(&mut self, mut frame: Frame) -> Result<Frame> {
        ensure!(
            !frame.restricted && !guard::private_window(&frame.window),
            "Protected window excluded"
        );
        if let Some(area) = guard::injection_region(&frame) {
            self.log(
                "blocked",
                "Untrusted instructions detected",
                "Control stopped",
                None,
                None,
                Some(area),
            )?;
            bail!("I stopped before sharing an untrusted screen or taking another action.");
        }
        // No raw image may enter the local journal when a screen contains secrets.
        if frame.targets.iter().any(|t| t.protected)
            || self.engine.secrets().redactor.secret(&frame.all_text())
        {
            frame.jpeg.clear();
        }
        Ok(frame)
    }
    pub(super) async fn agent_loop(
        &mut self,
        c: &Session<'_>,
        goal: &str,
        initial_view: Option<Frame>,
    ) -> Result<Value> {
        let engine = self.engine;
        let mut history = Vec::<String>::new();
        let mut actions = HashSet::new();
        let mut launches = HashSet::new();
        let mut expected = None;
        let mut waits = 0;
        let mut count = 0;
        let mut last_verified = false;
        let current_view = references_current_view(goal);
        let navigation_first = initial_view.is_none() && wants_navigation(goal) && !current_view;
        let mut cached_after = initial_view;
        for turn in 1..=12 {
            self.ready().await?;
            self.step = count + 1;
            let observed = if turn == 1 && navigation_first {
                None
            } else if let Some(prev) = cached_after.take() {
                Some(prev)
            } else {
                Some(
                    self.agent_observation(c.p.pixels || c.p.thumbnails, expected)
                        .await?,
                )
            };
            self.tick = Some(Instant::now());
            let clean = observed.as_ref().map(|f| {
                let mut copy = Frame {
                    window: f.window.clone(),
                    targets: f.targets.clone(),
                    spans: f.spans.clone(),
                    document: f.document,
                    x_page: f.x_page.clone(),
                    field_values: f.field_values.clone(),
                    field_digest: f.field_digest.clone(),
                    visual_digest: f.visual_digest.clone(),
                    restricted: f.restricted,
                    previous_click_removed: f.previous_click_removed,
                    jpeg: if c.p.pixels {
                        f.jpeg.clone()
                    } else {
                        String::new()
                    },
                    source: f.source.clone(),
                    observation_ms: f.observation_ms,
                    clocks: f.clocks.clone(),
                };
                c.k.redactor.sanitize(&mut copy, c.p.pixels);
                copy
            });
            // Use an ordered list of exact labels when every choice is
            // already visible. Re-observe after each input. Dynamic views and
            // conditional requests still use the incremental planner.
            if let Some(view) = clean.as_ref().filter(|view| {
                turn == 1
                    && view.jpeg.is_empty()
                    && !view.source.contains("(partial)")
                    && goal
                        .split_whitespace()
                        .any(|s| s.eq_ignore_ascii_case("then"))
                    && providers::visible_buttons(goal, view).is_some()
            }) {
                let steps = tokio::time::timeout(
                    Duration::from_secs(35),
                    engine.brain.plan(c, goal, view, &self.planning),
                )
                .await
                .context("The execution model took too long. No input sent.")??;
                ensure!(
                    !steps.is_empty()
                        && steps.len() <= 10
                        && steps
                            .iter()
                            .all(|s| s.click == Some(ClickBinding::ExactLabel)),
                    "The execution model could not match the requested buttons"
                );
                self.ready().await?;
                engine.event("plan",json!({"req_id":self.id,"steps":steps.iter().map(|s|c.k.redactor.display(&s.goal)).collect::<Vec<_>>()}));
                return self.desktop(c, &steps, observed).await;
            }
            let start = Instant::now();
            let (mv, suggestion) = {
                let next = async {
                    let Some(view) = clean.as_ref() else {
                        return Ok(None);
                    };
                    engine.brain.next_target(c, goal, &history, view).await
                };
                let planner = async {
                    tokio::time::timeout(
                        Duration::from_secs(35),
                        engine
                            .brain
                            .next_move(c, goal, &history, clean.as_ref(), &self.planning),
                    )
                    .await
                    .context("The execution model took too long. No further input was sent.")?
                };
                let click = |p: &Pick| {
                    named_next(goal, count, clean.as_ref()?, p).map(|t| AgentMove::Click {
                        goal: format!("Click {}", t.label),
                        target: Some(t.id.clone()),
                        double: false,
                        reason: "Decision 2".into(),
                    })
                };
                let loading = |p: &Pick| {
                    (waits == 0 && p.choice == "wait_loading" && p.confidence >= 0.9).then(|| {
                        AgentMove::Wait {
                            ms: 180,
                            reason: "Decision 2 detected a loading page".into(),
                        }
                    })
                };
                // When the next directive names one visible button and Decision 2
                // is available, ask it first. The execution model is started only
                // if that answer does not settle the click, so a literal click
                // costs no execution-model call. Otherwise overlap the two calls.
                let literal = clean
                    .as_ref()
                    .is_some_and(|view| literal_click(goal, count, view))
                    && c.decision_off().is_none();
                let mut suggestion = None;
                let mv = if literal {
                    suggestion = next.await?;
                    match suggestion
                        .as_ref()
                        .and_then(|p| click(p).or_else(|| loading(p)))
                    {
                        Some(mv) => mv,
                        None => planner.await?,
                    }
                } else {
                    tokio::pin!(planner);
                    tokio::select! {
                        biased;
                        result=next=>{
                            suggestion=result?;
                            match suggestion.as_ref().and_then(|p| click(p).or_else(|| loading(p))) {
                                Some(mv) => mv,
                                None => planner.await?,
                            }
                        }
                        result=&mut planner=>result?,
                    }
                };
                (mv, suggestion)
            };
            let plan_ms = elapsed(start);
            self.ready().await?;
            let (mut step, hint, choice) = match mv {
                AgentMove::Clarify { question } => {
                    let question = short(&c.k.redactor.display(question.trim()), 320);
                    ensure!(!question.is_empty(), "The model returned an empty question");
                    self.log(
                        "complete",
                        &question,
                        "Waiting for more detail",
                        None,
                        None,
                        None,
                    )?;
                    return Ok(json!({"answer":question,"steps":count,"clarification":true}));
                }
                AgentMove::Done { answer } => {
                    ensure!(
                        !answer.trim().is_empty(),
                        "The model returned an empty reply"
                    );
                    ensure!(
                        count > 0,
                        "The execution model stopped without taking any action."
                    );
                    if count < required_actions(goal)
                        && turn < 12
                        && !history.last().is_some_and(|s| s.starts_with("Incomplete:"))
                    {
                        history.push("Incomplete: a launch alone does not complete the requested steps. Use the observed window to continue, never repeat the launch.".into());
                        if let Some(f) = &observed {
                            expected = Some((f.window.pid, f.window.id));
                        }
                        continue;
                    }
                    ensure!(count >= required_actions(goal),
                        "The execution model stopped before completing all requested steps. Check the current window.");
                    if !last_verified {
                        self.log(
                            "unverified",
                            "Result unconfirmed",
                            "No further input sent",
                            None,
                            None,
                            None,
                        )?;
                        return Ok(
                            json!({"answer":"I sent the action once, but couldn’t verify the result. Check the active window.","steps":count,"verified":false}),
                        );
                    }
                    let reply = c.k.redactor.display(&answer);
                    self.log("complete", "Model replied", "", None, None, None)?;
                    return Ok(json!({"answer":reply,"steps":count,"verified":true}));
                }
                AgentMove::Wait { ms, reason } => {
                    waits += 1;
                    ensure!(waits<=if count>0 {6}else{2} && observed.is_some(),"The page didn’t settle. I stopped without opening another browser or resending input.");
                    self.log(
                        "observed",
                        "Waiting for the window",
                        &c.k.redactor.display(&reason),
                        None,
                        None,
                        None,
                    )?;
                    tokio::time::sleep(Duration::from_millis(
                        ms.clamp(150, if count > 0 { 3000 } else { 1200 }),
                    ))
                    .await;
                    if let Some(f) = &observed {
                        expected = Some((f.window.pid, f.window.id));
                    }
                    history.push(
                        "Waited for the current window. Do not repeat an earlier action.".into(),
                    );
                    continue;
                }
                AgentMove::OpenApp { .. } | AgentMove::OpenUrl { .. } => {
                    let nav = match mv {
                        AgentMove::OpenUrl { url, .. } => {
                            Navigation::web(&url, navigation::requested_browser(goal))
                        }
                        AgentMove::OpenApp { app, .. } => Navigation::app(&app),
                        _ => unreachable!(),
                    };
                    let explicit = launch_allowed_by_goal(goal, &nav);
                    ensure!(
                        !current_view || explicit,
                        "I couldn't identify the requested target on the current page."
                    );
                    ensure!(
                        launches.insert(nav.target().trim().to_lowercase()),
                        "I already requested that destination. I won’t open it twice."
                    );
                    if count > 0 && matches!(nav.destination, navigation::Destination::App(_)) {
                        ensure!(
                            explicit,
                            "Stopped before switching to an unrequested application."
                        );
                    }
                    let receipt = self
                        .launch(c, nav.clone(), observed.as_ref(), plan_ms, explicit)
                        .await?;
                    if receipt.preview
                        || (!has_followup(goal)
                            && navigation_first
                            && matches!(nav.destination, navigation::Destination::App(_)))
                    {
                        return Ok(receipt.value);
                    }
                    let Some(pid) = receipt.pid else {
                        if has_followup(goal) || !navigation_first || required_actions(goal) > 1 {
                            self.log(
                                "unverified",
                                "Task unfinished",
                                "Destination could not be confirmed. No follow-up input sent.",
                                None,
                                None,
                                None,
                            )?;
                            bail!("Task unfinished. I requested {} but couldn’t confirm the destination, so the remaining steps did not run.",c.k.redactor.display(nav.target()));
                        }
                        return Ok(receipt.value);
                    };
                    if !engine.device.permissions().accessibility
                        && !engine.device.permissions().capture
                    {
                        if !has_followup(goal) {
                            return Ok(receipt.value);
                        }
                        bail!(
                            "{} I couldn’t read the active window to finish the remaining steps.",
                            receipt.value["answer"]
                                .as_str()
                                .unwrap_or("Launch requested.")
                        );
                    }
                    expected = Some((pid, 0));
                    last_verified = receipt.value["verified"] == true;
                    count += 1;
                    history.push(format!(
                        "Launch requested once for {}. {} Do not reopen or switch browsers.",
                        c.k.redactor.display(nav.target()),
                        receipt.value["answer"].as_str().unwrap_or_default()
                    ));
                    waits = 0;
                    continue;
                }
                AgentMove::Scroll { direction, .. } => {
                    let dir = direction.to_lowercase();
                    ensure!(
                        matches!(dir.as_str(), "up" | "down"),
                        "Unknown scroll direction"
                    );
                    (
                        Step::new(format!("Scroll {dir}")),
                        None,
                        Some(window_pick(&format!("scroll_{dir}"))),
                    )
                }
                AgentMove::Hotkey { key, .. } => (
                    Step {
                        goal: format!("Press {key}"),
                        hotkey: Some(key),
                        ..Default::default()
                    },
                    None,
                    Some(window_pick("window")),
                ),
                AgentMove::Click {
                    goal,
                    target,
                    double,
                    reason,
                } => {
                    let label = if goal.trim().is_empty() { reason } else { goal };
                    (
                        Step {
                            goal: label,
                            double,
                            ..Default::default()
                        },
                        target,
                        None,
                    )
                }
                AgentMove::Type {
                    goal,
                    target,
                    text,
                    submit,
                    reason,
                } => (
                    Step {
                        goal: if goal.trim().is_empty() { reason } else { goal },
                        text: Some(text),
                        submit,
                        ..Default::default()
                    },
                    target,
                    None,
                ),
                AgentMove::Drag {
                    goal,
                    target,
                    drag_to,
                } => (
                    Step {
                        goal,
                        drag_to: Some(drag_to),
                        ..Default::default()
                    },
                    target,
                    None,
                ),
            };
            let mut f = observed.context("The requested destination isn’t open. No input sent.")?;
            let view = clean.as_ref().context("No window available")?;
            step.valid()?;
            ensure!(
                !c.k.redactor.secret(&serde_json::to_string(&step)?)
                    && !step
                        .text
                        .as_deref()
                        .is_some_and(|t| t.contains("[private]")),
                "Remove private values from this step"
            );
            if choice.is_none() && step.text.is_none() && !step.double && step.drag_to.is_none() {
                step.click = Some(ClickBinding::Requested);
                if !step.goal.to_lowercase().starts_with("click ")
                    && !step.goal.to_lowercase().starts_with("tap ")
                {
                    step.goal = format!("Click {}", step.goal);
                }
            }
            let pick = match choice {
                Some(p) => p,
                None => match suggestion.filter(|p| {
                    step.click.is_some()
                        && !step.double
                        && p.confidence >= 0.86
                        && p.clarity >= decision::CLARITY_SURE
                        && hint.as_deref() == Some(&p.choice)
                        && view
                            .find(&p.choice)
                            .is_some_and(|target| target.is_button_or_link() && !target.protected)
                        && step
                            .click_candidates(view)
                            .is_ok_and(|targets| targets.len() == 1 && targets[0].id == p.choice)
                }) {
                    Some(p) => p,
                    None => {
                        self.resolve_agent_pick(c, view, &step, hint.as_deref())
                            .await?
                    }
                },
            };
            f.clocks.decision = elapsed(start);
            ensure!(
                !matches!(
                    pick.choice.as_str(),
                    "wait_loading" | "step_complete" | "escalate_planner"
                ),
                "The requested target wasn’t confirmed. No input sent."
            );
            let action = Action::resolve(view, &step, &pick)?;
            // Do not count waits or summaries as actions. Prevent the same input
            // being sent twice, even across cosmetic page changes or new model IDs.
            let key = signature((
                &f.window.pid,
                &f.window.id,
                &action.gesture,
                &action.target.label,
                &action.target.role,
            ));
            let repeatable = matches!(action.gesture, Gesture::Scroll { .. });
            ensure!(
                actions.insert(key) || repeatable,
                "Already sent this action once. I stopped before repeating it."
            );
            let result = self
                .execute_agent_action(c, &mut f, &step, &pick, &action)
                .await?;
            if let Some(preview) = result {
                return Ok(preview);
            }
            let (verified_change, after_frame) =
                self.verify_agent_action(c, &mut f, &action, &pick).await?;
            last_verified = verified_change;
            if !(c.p.pixels || c.p.thumbnails) {
                cached_after = Some(after_frame);
            }
            count += 1;
            waits = 0;
            expected = Some((f.window.pid, f.window.id));
            history.push(format!(
                "Sent once: {}. {}",
                c.k.redactor.display(&action.label()),
                if last_verified {
                    "Control changed."
                } else {
                    "Window changed. Check the result before continuing."
                }
            ));
        }
        bail!("Step limit reached after {count} actions. The goal is still unconfirmed.")
    }

    async fn resolve_agent_pick(
        &self,
        c: &Session<'_>,
        clean: &Frame,
        s: &Step,
        hint: Option<&str>,
    ) -> Result<Pick> {
        if !c.can_decide()? {
            if let Some(id) = hint.filter(|id| clean.find(id).is_some()) {
                return Ok(Pick {
                    confidence: 0.75,
                    external: 0.20,
                    ..window_pick(id)
                });
            }
        }
        let mut pick = self.engine.brain.choose(c, clean, s, None, false).await?;
        if pick.injection >= 0.45 {
            bail!("Untrusted screen instructions detected. No input sent.")
        }
        if pick.choice == "escalate_planner"
            || pick.confidence < 0.70
            || pick.clarity < decision::CLARITY_FLOOR
        {
            ensure!(
                pick.model != "planner" && pick.model != decision::FALLBACK_MODEL,
                "The model could not identify a safe target."
            );
            let mut next = self.engine.brain.choose(c, clean, s, None, true).await?;
            next.external = next.external.max(pick.external);
            next.injection = next.injection.max(pick.injection);
            next.usage = pick.usage;
            pick = next;
        }
        if let Some(hint) = hint.filter(|id| clean.find(id).is_some()) {
            ensure!(
                pick.choice == hint,
                "The execution model and target selector disagreed. No input sent."
            );
        }
        Ok(pick)
    }

    pub(super) async fn execute_agent_action(
        &mut self,
        c: &Session<'_>,
        f: &mut Frame,
        s: &Step,
        pick: &Pick,
        action: &Action,
    ) -> Result<Option<Value>> {
        let engine = self.engine;
        let start = Instant::now();
        let verdict = guard::judge(f, s, pick, self.mode, self.origin, false);
        let rect = action.target.rect;
        let title = c.k.redactor.display(&action.label());
        f.clocks.safety = elapsed(start);
        match &verdict {
            Verdict::Block(why) => bail!("{why}"),
            Verdict::Preview => {
                let reason = if self.mode == Mode::Guide {
                    "Target highlighted"
                } else {
                    "Dry run"
                };
                self.log("preview", &title, reason, Some(f), Some(pick), Some(rect))?;
                return Ok(Some(
                    json!({"message":format!("{reason} · {title}. No input sent."),"proposed":title,"needs_drive":self.mode==Mode::DryRun}),
                ));
            }
            Verdict::Confirm(_) | Verdict::Allow => {}
            _ => bail!("No clear action was identified. No input sent."),
        }
        engine.device.require_control()?;
        if let Verdict::Confirm(reason) = &verdict {
            let card = Review {
                nonce: Uuid::new_v4().to_string(),
                req_id: self.id.clone(),
                label: title.clone(),
                context: short(
                    &c.k.redactor
                        .display(&format!("{} · {}", f.window.app, action.target.context)),
                    360,
                ),
                reason: reason.clone(),
                details: format!(
                    "{}\n{} · {}",
                    action.description(),
                    f.window.app,
                    action.target.context
                ),
                probability: pick.external,
                rect,
                expires: review_expiry(),
            };
            self.log("review", &title, reason, Some(f), Some(pick), Some(rect))?;
            let waiting = Instant::now();
            self.review(card).await?;
            if let Some(t) = self.tick.as_mut() {
                *t += waiting.elapsed()
            }
        } else {
            engine.event(
                "target",
                json!({"phase":"target","step":self.step,"rect":rect}),
            );
        }
        self.ready().await?;
        let start = Instant::now();
        let dev = engine.device.clone();
        let window = f.window.clone();
        tokio::task::spawn_blocking(move || dev.focus(&window)).await??;
        let visual = matches!(action.target.role.as_str(), "ocr" | "grid");
        let latest = self
            .agent_observation(visual, Some((f.window.pid, f.window.id)))
            .await?;
        let same = if action.target.role == "GrokComposer" {
            // Feeds and counters can refresh independently of this form. The native
            // write additionally verifies focus, origin and exact value before Enter.
            f.window == latest.window
                && super::grok::composer(f)
                    .zip(super::grok::composer(&latest))
                    .is_some_and(|(a, b)| {
                        a.rect == b.rect
                            && a.role == b.role
                            && a.label == b.label
                            && a.rect == action.target.rect
                    })
        } else {
            latest.identity() == f.identity() && (!visual || f.matches_visual(&latest))
        };
        ensure!(
            same,
            "The target moved or the screen changed. I discarded the action."
        );
        platform::validate(&latest, action, &engine.lock, self.ticket)?;
        self.check_drive_mode()?;
        f.clocks.safety += elapsed(start);
        let (dev, lock, t, a) = (
            engine.device.clone(),
            engine.lock.clone(),
            self.ticket,
            action.clone(),
        );
        let start = Instant::now();
        tokio::task::spawn_blocking(move || dev.dispatch(&latest.window, &a, &lock, t)).await??;
        f.clocks.dispatch = elapsed(start);
        Ok(None)
    }
    async fn verify_agent_action(
        &mut self,
        c: &Session<'_>,
        before: &mut Frame,
        action: &Action,
        pick: &Pick,
    ) -> Result<(bool, Frame)> {
        let start = Instant::now();
        let original = before.identity();
        let mut last = None;
        let label = c.k.redactor.display(&action.label());
        for ms in [50, 140, 290, 510, 850, 1350, 2100] {
            tokio::time::sleep(Duration::from_millis(ms).saturating_sub(start.elapsed())).await;
            let after = self
                .agent_observation(false, Some((before.window.pid, before.window.id)))
                .await?;
            let identity = after.identity();
            if after.source.contains("(partial)") || identity == original {
                last = None;
                continue;
            }
            let gone = matches!(action.gesture, Gesture::Click | Gesture::Double)
                && before.lost_target(&after, &action.target);
            let typed = matches!(action.gesture, Gesture::Type { submit: false, .. })
                && !after.field_digest.is_empty()
                && after.field_digest != before.field_digest;
            // A transient empty page or a field that reverts on validation
            // must not authorize the next input. Require a stable observation.
            if last.as_ref() == Some(&identity) {
                before.clocks.feedback = elapsed(start);
                self.log(
                    if gone || typed { "verified" } else { "changed" },
                    &label,
                    if gone {
                        "Control changed"
                    } else if typed {
                        "Field changed"
                    } else {
                        "Window changed"
                    },
                    Some(before),
                    Some(pick),
                    Some(action.target.rect),
                )?;
                if gone || typed {
                    self.record_action(
                        action,
                        if gone {
                            "Control changed"
                        } else {
                            "Field changed"
                        },
                        &c.k.redactor,
                    );
                }
                return Ok((gone || typed, after));
            }
            last = Some(identity);
        }
        before.clocks.feedback = elapsed(start);
        self.log(
            "unverified",
            &label,
            "No stable change. Will not retry.",
            Some(before),
            Some(pick),
            Some(action.target.rect),
        )?;
        bail!("Input sent once. I couldn’t confirm a change and won’t repeat it.")
    }
}
