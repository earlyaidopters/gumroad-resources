// The signed-in browser owns the Grok session. Only type into a verified empty
// Grok composer. Only follow canonical public status links from the new reply.
use super::*;
use crate::{
    navigation::{requested_browser, Navigation, GROK_URL as GROK},
    research::Dataset,
};
use regex::Regex;
use std::{collections::HashSet, sync::LazyLock};

pub(super) fn composer(f: &Frame) -> Option<&Target> {
    if f.x_page.url != GROK || f.x_page.draft {
        return None;
    }
    let doc = f.document?;
    let mut candidates = f.targets.iter().filter(|t| {
        let label = t.label.to_lowercase();
        doc.contains(t.rect.center())
            && t.editable
            && !t.protected
            && matches!(t.role.as_str(), "AXTextArea" | "AXTextField" | "textbox")
            && (label.contains("ask")
                || label.contains("grok")
                || label.contains("what do you want to know")
                || label == "text field" && t.role == "AXTextArea" && t.rect.w > 250.)
    });
    let first = candidates.next()?;
    candidates.next().is_none().then_some(first)
}
fn status_links(page: &XPage) -> Vec<String> {
    static STATUS: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"^https://x\.com/([a-zA-Z0-9_]{1,15})/status/([0-9]{15,20})/?(?:[?#].*)?$")
            .unwrap()
    });
    static PLAIN: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"https://x\.com/[a-zA-Z0-9_]{1,15}/status/[0-9]{15,20}\b").unwrap()
    });
    let mut ids = HashSet::new();
    page.links
        .iter()
        .map(String::as_str)
        .chain(
            page.text
                .iter()
                .flat_map(|s| PLAIN.find_iter(s).map(|m| m.as_str())),
        )
        .filter_map(|s| {
            let cap = STATUS.captures(s)?;
            if !ids.insert(cap[2].to_string()) {
                return None;
            }
            Some(format!("https://x.com/{}/status/{}", &cap[1], &cap[2]))
        })
        .collect()
}
fn on_grok(url: &str) -> bool {
    url == GROK
        || url.starts_with("https://x.com/i/grok?")
        || url.starts_with("https://x.com/i/grok/")
}
fn post_metric(labels: &[String], metric: &str) -> Option<u64> {
    static COUNT: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(r"(?i)(?:^|[ ,])([0-9][0-9,]*) (likes?|reposts?|views?)\b").unwrap()
    });
    labels
        .iter()
        .flat_map(|label| COUNT.captures_iter(label))
        .find_map(|m| {
            m[2].to_ascii_lowercase()
                .trim_end_matches('s')
                .eq(metric)
                .then(|| m[1].replace(',', "").parse().ok())
                .flatten()
        })
}

fn engagement_question(goal: &str) -> bool {
    let lower = goal.to_lowercase();
    [
        "engagement",
        "attention",
        "most likes",
        "most reposts",
        "most views",
    ]
    .iter()
    .any(|word| lower.contains(word))
}

pub(super) fn engagement_summary(goal: &str, rows: &[Value]) -> Option<String> {
    if rows.len() < 2 || !engagement_question(goal) {
        return None;
    }
    let lower = goal.to_lowercase();
    let measures: &[&str] = if lower.contains("most likes") {
        &["likes"]
    } else if lower.contains("most reposts") {
        &["reposts"]
    } else if lower.contains("most views") {
        &["views"]
    } else {
        &["views", "likes", "reposts"]
    };
    let metric = measures
        .iter()
        .copied()
        .find(|metric| rows.iter().all(|row| row[*metric].is_u64()))?;
    let best = rows.iter().filter_map(|row| row[metric].as_u64()).max()?;
    let leaders: Vec<_> = rows
        .iter()
        .filter(|row| row[metric].as_u64() == Some(best))
        .collect();
    let names = leaders
        .iter()
        .map(|row| row["author"].as_str())
        .collect::<Option<Vec<_>>>()?;
    if let [winner] = leaders.as_slice() {
        let others = ["views", "likes", "reposts"]
            .into_iter()
            .filter(|name| *name != metric)
            .filter_map(|name| winner[name].as_u64().map(|count| format!("{count} {name}")))
            .collect::<Vec<_>>();
        let extra = if others.is_empty() {
            String::new()
        } else {
            format!(" ({})", others.join(", "))
        };
        Some(format!(
            "{} led the {} checked posts with {best} {metric}{extra}.",
            names[0],
            rows.len()
        ))
    } else {
        Some(format!(
            "{} tied at {best} {metric} among the {} checked posts.",
            names.join(", "),
            rows.len()
        ))
    }
}

fn post_data(f: &Frame, url: &str) -> Option<Value> {
    if f.x_page.url != url {
        return None;
    }
    let author = format!("@{}", url.split('/').nth(3)?);
    let pos = f
        .x_page
        .text
        .iter()
        .position(|s| s.eq_ignore_ascii_case(&author));
    let mut parts = vec![];
    for s in pos
        .into_iter()
        .flat_map(|i| f.x_page.text[i + 1..].iter())
        .take(22)
    {
        if matches!(s.as_str(), "Views" | "View") {
            if parts
                .last()
                .is_some_and(|n: &&str| n.chars().any(|ch| ch.is_ascii_digit()) && n.len() < 16)
            {
                parts.push("views");
            }
            break;
        }
        if matches!(
            s.as_str(),
            "Post your reply"
                | "Relevant people"
                | "Who to follow"
                | "Discover more"
                | "Trending now"
        ) {
            break;
        }
        if s.len() > 2 {
            parts.push(s.as_str());
        }
    }
    let labels = &f.x_page.post_engagement;
    let title_excerpt = (!labels.is_empty())
        .then(|| {
            f.window.title.split_once(" on X: ").map(|(_, text)| {
                text.split_once(" / X")
                    .map_or(text, |(message, _)| message)
                    .trim_matches('"')
            })
        })
        .flatten()
        .filter(|text| text.len() >= 16);
    let fallback = parts.join(" ");
    let text = short(title_excerpt.unwrap_or(&fallback), 1000);
    if text.len() < 16 {
        return None;
    }
    let likes = post_metric(labels, "like");
    let reposts = post_metric(labels, "repost");
    let views = post_metric(labels, "view");
    let mut metrics = vec![author.clone()];
    metrics.extend(
        [("likes", likes), ("reposts", reposts), ("views", views)]
            .into_iter()
            .filter_map(|(label, count)| count.map(|n| format!("{n} {label}"))),
    );
    Some(
        json!({"author":author,"source":url,"text":text,"likes":likes,"reposts":reposts,"views":views,"metrics":metrics.join(" · ")}),
    )
}

struct PostCheck<'a> {
    pid: u32,
    window: u64,
    count: usize,
    checked: usize,
    expected_url: &'a str,
    url: &'a str,
}

enum Progress {
    Composer,
    Generating,
    Posts { links: usize, checked: usize },
}

impl Run<'_> {
    // Classify each new state once. DOM polling and the Escape interlock stay local.
    async fn research_step(&mut self, c: &Session<'_>, goal: &str, state: Progress) -> Result<()> {
        if !c.can_decide()? {
            return Ok(());
        }
        let (empty, streaming, links, checked, expected) = match state {
            Progress::Composer => (true, false, 0, 0, "ask_grok"),
            Progress::Generating => (false, true, 0, 0, "wait"),
            Progress::Posts { links, checked } => (
                false,
                false,
                links,
                checked,
                if checked < links {
                    "inspect"
                } else {
                    "compare"
                },
            ),
        };
        let body = decision::x_progress(
            &c.k.redactor.display(goal),
            empty,
            streaming,
            links,
            checked,
            crate::research::requested_limit(goal).min(3),
        );
        let start = Instant::now();
        let reply = tokio::time::timeout(
            Duration::from_millis(1500),
            decision::send(c.http, c.k, "research progress", body),
        )
        .await;
        self.ready().await?;
        let mut frame = Frame {
            source: "Decision 2".into(),
            ..Default::default()
        };
        frame.clocks.decision = elapsed(start);
        let Ok(Ok(value)) = reply else {
            // These states have one deterministic, previously requested transition.
            // A timeout must never restart the workflow or resubmit the prompt.
            self.log(
                "observed",
                "Using verified browser state",
                "Decision 2 unavailable",
                Some(&frame),
                None,
                None,
            )?;
            return Ok(());
        };
        let (choice, confidence, usage) = decision::progress_answer(&value)?;
        c.record(&usage)?;
        let pick = Pick {
            model: decision::MODEL.into(),
            confidence,
            usage,
            ..agent::window_pick(&choice)
        };
        let message = match choice.as_str() {
            "ask_grok" => "Asking Grok",
            "wait" => "Waiting for Grok",
            "inspect" => "Inspecting linked post",
            _ => "Comparing checked posts",
        };
        self.log(
            "observed",
            message,
            "Decision 2",
            Some(&frame),
            Some(&pick),
            None,
        )?;
        if !self.via.contains("Decision 2") {
            self.via.push_str(" + Decision 2");
        }
        ensure!(
            choice == expected && confidence >= 0.5,
            "Decision 2 could not confirm the next step. Stopped without repeating an action."
        );
        Ok(())
    }
    async fn inspect_post(
        &mut self,
        c: &Session<'_>,
        goal: &str,
        check: PostCheck<'_>,
    ) -> Result<Value> {
        let PostCheck {
            pid,
            window,
            count,
            checked,
            expected_url,
            url,
        } = check;
        self.research_step(
            c,
            goal,
            Progress::Posts {
                links: count,
                checked,
            },
        )
        .await?;
        // Check the document without scanning the entire previous page again.
        let dev = self.engine.device.clone();
        let front = tokio::task::spawn_blocking(move || dev.post_info(pid)).await??;
        ensure!(
            front.pid == pid && front.document == expected_url,
            "Tab changed. Stopped before opening another post."
        );
        self.step += 1;
        self.log(
            "research",
            &format!("Checking post {} of {count}", checked + 1),
            url,
            None,
            None,
            None,
        )?;
        let pinned = crate::navigation::application(&front.app)
            .filter(|name| crate::navigation::is_browser(name));
        let mut destination = Navigation::web(url, pinned.or_else(|| requested_browser(goal)));
        destination.observed_post = Some(pid);
        let launch = self.launch(c, destination, None, 0., false).await?;
        ensure!(
            launch.pid == Some(pid),
            "Could not verify the post in the same browser. Stopped before reading another page."
        );
        let start = Instant::now();
        let mut poll_ms: u64 = 70;
        let need_engagement = engagement_question(goal);
        // A confirmed launch already matched the document. Wait only if the
        // first read finds that the post itself is still loading.
        loop {
            self.ready().await?;
            let dev = self.engine.device.clone();
            let post = url.to_string();
            let scan = Instant::now();
            if let Some(frame) =
                tokio::task::spawn_blocking(move || dev.post_frame(pid, &post)).await??
            {
                ensure!(
                    frame.window.pid == pid && (frame.window.id == 0 || frame.window.id == window),
                    "Focus changed. Post inspection stopped."
                );
                let view = self.check_agent_frame(self.engine.check_observation(frame, scan)?)?;
                ensure!(
                    view.x_page.url == url,
                    "The active tab changed. Post inspection stopped."
                );
                if let Some(mut row) = post_data(&view, url).filter(|row| {
                    !need_engagement
                        || row["likes"].is_u64()
                        || row["views"].is_u64()
                        || row["reposts"].is_u64()
                        || start.elapsed() >= Duration::from_millis(1400)
                }) {
                    row["text"] = json!(c
                        .k
                        .redactor
                        .display(row["text"].as_str().unwrap_or_default()));
                    return Ok(row);
                }
            }
            ensure!(
                start.elapsed().as_secs() < 9,
                "The post did not load in X. I could not verify its contents."
            );
            tokio::time::sleep(Duration::from_millis(poll_ms)).await;
            poll_ms = (poll_ms + 30).min(165);
        }
    }
    fn grok_submission(&mut self, verified: bool) -> Result<Value> {
        let answer = if verified {
            "Grok has your prompt. The conversation is open in the browser."
        } else {
            "I pressed Enter in Grok after checking your prompt. Check the browser for the reply."
        };
        self.log(
            if verified { "verified" } else { "unverified" },
            answer,
            "No retry sent",
            None,
            None,
            None,
        )?;
        Ok(json!({"answer":answer,"message":answer,"verified":verified,"steps":2}))
    }
    async fn grok_frame(&mut self, pid: u32, wid: u64) -> Result<Frame> {
        self.ready().await?;
        for (attempt, wait_ms) in [50u64, 100, 200, 0].into_iter().enumerate() {
            match self.agent_observation(false, Some((pid, wid))).await {
                Err(e) if attempt < 3 && e.to_string() == "Front window changed during capture" => {
                    tokio::time::sleep(Duration::from_millis(wait_ms)).await;
                }
                result => return result,
            }
        }
        unreachable!()
    }
    pub(super) async fn grok_browser(
        &mut self,
        c: &Session<'_>,
        goal: &str,
        delegated: Option<&str>,
    ) -> Result<Value> {
        c.p.require_network()?;
        self.via = "Grok · X in browser".into();
        ensure!(
            goal.len() < 1100,
            "Shorten the search question before sending it to Grok."
        );
        if self.mode.drives_desktop() {
            self.engine.device.require_control()?;
        }
        let wanted = crate::research::requested_limit(goal).min(3);
        let browser = requested_browser(goal);
        self.step = 1;
        let current = delegated.is_none() && goal.to_lowercase().contains("this grok reply");
        let dev = self.engine.device.clone();
        let existing = if self.mode.drives_desktop() && self.engine.device.supports().grok_composer
        {
            tokio::task::spawn_blocking(move || {
                let info = dev.launch_info_auto().ok()?;
                if info.pid == 0
                    || !crate::navigation::is_browser(&info.app)
                    || browser.is_some_and(|b| !crate::navigation::same_app(b, &info.app))
                {
                    return None;
                }
                (info.document == GROK || current && on_grok(&info.document)).then_some(info.pid)
            })
            .await?
        } else {
            None
        };
        ensure!(
            !current || existing.is_some(),
            "Bring the Grok reply to the front first."
        );
        let pid = if let Some(pid) = existing {
            pid
        } else {
            let launch = self
                .launch(c, Navigation::web(GROK, browser), None, 0., true)
                .await?;
            if launch.preview {
                return Ok(launch.value);
            }
            launch.pid.context(
                "I could not verify the Grok page in the browser. Check X sign-in. No prompt sent.",
            )?
        };
        let (window, old) = if current {
            (self.grok_frame(pid, 0).await?.window.id, vec![])
        } else {
            self.step = 2;
            self.log(
                "research",
                "Finding Grok’s prompt field",
                "X in browser",
                None,
                None,
                None,
            )?;
            let started = Instant::now();
            let mut composer_wait: u64 = 60;
            let mut f = loop {
                let view = self.grok_frame(pid, 0).await?;
                if composer(&view).is_some() {
                    break view;
                }
                ensure!(started.elapsed().as_secs()<12,"No empty Grok prompt field found. Check X sign-in and any unsent draft. No input sent.");
                tokio::time::sleep(Duration::from_millis(composer_wait)).await;
                composer_wait = (composer_wait + 45).min(240);
            };
            if delegated.is_none() {
                self.research_step(c, goal, Progress::Composer).await?;
            }
            let window = f.window.id;
            let old = status_links(&f.x_page);
            let mut pick = agent::window_pick(&composer(&f).unwrap().id);
            pick.external = 1.;
            pick.model = "Grok composer".into();
            let prompt = if let Some(prompt) = delegated {
                prompt.to_owned()
            } else {
                let query = goal.split_whitespace().collect::<Vec<_>>().join(" ");
                format!("{query}. Rank the top {wanted} original posts by likes and reposts. Include each full x.com status URL on a separate line, counts and a reason. End with Search complete.")
            };
            let step = Step {
                text: Some(prompt),
                submit: true,
                ..Step::new("Ask Grok to research public posts")
            };
            let mut action = Action::resolve(&f, &step, &pick)?;
            action.target.role = "GrokComposer".into();
            if let Some(preview) = self
                .execute_agent_action(c, &mut f, &step, &pick, &action)
                .await?
            {
                return Ok(preview);
            }
            if let Some(prompt) = delegated {
                // Enter was delivered to the checked composer. Only claim it
                // was accepted if the same tab shows the new conversation.
                self.engine.lock.hands_off(self.ticket);
                for pause in [80, 200, 390, 670] {
                    tokio::time::sleep(Duration::from_millis(pause)).await;
                    match self.grok_frame(pid, window).await {
                        Ok(view) if view.x_page.url == GROK => {
                            if !view.x_page.draft
                                && view.x_page.text.iter().any(|text| text == prompt)
                            {
                                return self.grok_submission(true);
                            }
                        }
                        Ok(view) if on_grok(&view.x_page.url) => return self.grok_submission(true),
                        _ => break,
                    }
                }
                return self.grok_submission(false);
            }
            (window, old)
        };
        self.step = 3;
        // Remaining steps only read this verified tab and open public links.
        // No more mouse or keyboard input, and Escape still cancels the run.
        self.engine.lock.hands_off(self.ticket);
        self.log(
            "research",
            "Waiting for Grok",
            if current {
                "Reading this reply"
            } else {
                "Prompt sent once"
            },
            None,
            None,
            None,
        )?;
        let poll_interval = Duration::from_millis(300);
        if !current {
            let first_observation = tokio::time::Instant::now() + poll_interval;
            self.research_step(c, goal, Progress::Generating).await?;
            // Let the page's initial settling interval elapse during the live
            // Decision call. A poll never runs until the call has confirmed the wait.
            tokio::time::sleep_until(first_observation).await;
        }
        let mut last = Vec::new();
        let mut response_url = String::new();
        let mut stable = Instant::now();
        let start = Instant::now();
        let links = loop {
            let frame = self.grok_frame(pid, window).await?;
            ensure!(
                on_grok(&frame.x_page.url),
                "Grok lost focus. I stopped without repeating the request."
            );
            if frame.x_page.url != GROK {
                if response_url.is_empty() {
                    response_url = frame.x_page.url.clone();
                }
                ensure!(
                    frame.x_page.url == response_url,
                    "Grok conversation changed. Stopped before opening links."
                );
            }
            let links = status_links(&frame.x_page)
                .into_iter()
                .filter(|s| !old.contains(s))
                .collect::<Vec<_>>();
            let streaming = frame
                .targets
                .iter()
                .any(|t| t.role == "AXButton" && t.label.to_lowercase().starts_with("stop"));
            if links != last || streaming {
                stable = Instant::now();
                last = links;
            }
            let complete = frame.x_page.text.iter().any(|s| {
                s.trim()
                    .trim_end_matches('.')
                    .eq_ignore_ascii_case("Search complete")
            });
            if !last.is_empty()
                && !streaming
                && (complete
                    || stable.elapsed().as_millis()
                        >= if last.len() >= wanted { 950 } else { 1300 }
                    || start.elapsed().as_secs() >= 85)
            {
                break last;
            }
            ensure!(start.elapsed().as_secs()<90,"Grok did not return usable post links in time. The conversation remains open. No retry sent.");
            let next_wait = if streaming && last.is_empty() {
                480
            } else {
                140
            };
            tokio::time::sleep(Duration::from_millis(next_wait)).await;
        };
        let mut rows = vec![];
        let mut interruption = None;
        let count = links.len().min(wanted);
        let mut expected_url = if response_url.is_empty() {
            GROK.into()
        } else {
            response_url
        };
        for url in links.into_iter().take(wanted) {
            self.ready().await?;
            let result = self
                .inspect_post(
                    c,
                    goal,
                    PostCheck {
                        pid,
                        window,
                        count,
                        checked: rows.len(),
                        expected_url: &expected_url,
                        url: &url,
                    },
                )
                .await;
            match result {
                Ok(row) => {
                    expected_url = url;
                    rows.push(row);
                }
                Err(error) if !rows.is_empty() => {
                    self.ready().await?;
                    interruption = Some(c.k.redactor.display(&error.to_string()));
                    break;
                }
                Err(error) => return Err(error),
            }
        }
        ensure!(!rows.is_empty(), "No posts could be verified.");
        self.engine.lock.hands_off(self.ticket);
        if interruption.is_none() {
            if let Err(error) = self
                .research_step(
                    c,
                    goal,
                    Progress::Posts {
                        links: count,
                        checked: rows.len(),
                    },
                )
                .await
            {
                self.ready().await?;
                interruption = Some(c.k.redactor.display(&error.to_string()));
            }
        }
        if rows.iter().all(|r| r["likes"].is_u64()) {
            rows.sort_by_key(|row| std::cmp::Reverse(row["likes"].as_u64()));
        }
        let value = self.engine.results.lock().unwrap().insert(
            Dataset {
                mode: "x".into(),
                pages: rows.len(),
                rows,
            },
            self.origin,
        )?;
        let mut value = value;
        if let Some(reason) = interruption {
            value["interruption"] = json!(reason);
        }
        self.engine.event("dataset", value.clone());
        self.digest(c, goal, value).await
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn engagement_uses_the_selected_posts_group_and_a_shared_metric() {
        let url = "https://x.com/example/status/1211111111111111111";
        let mut frame = Frame {
            window: WindowInfo {
                title: "Example on X: \"A public demo you can run\" / X".into(),
                ..Default::default()
            },
            x_page: XPage {
                url: url.into(),
                post_engagement: vec![
                    "1.3M Views".into(),
                    "9 replies, 2,330 reposts, 21,532 likes, 100 bookmarks, 1,331,040 views".into(),
                ],
                ..Default::default()
            },
            ..Default::default()
        };
        frame.targets.push(Target {
            role: "AXButton".into(),
            label: "999999 Likes. Like".into(),
            ..Default::default()
        });
        let first = post_data(&frame, url).unwrap();
        assert_eq!(first["text"], "A public demo you can run");
        assert_eq!(first["likes"], 21532);
        assert_eq!(first["reposts"], 2330);
        assert_eq!(first["views"], 1331040);
        let rows = [
            first,
            json!({"author":"@other", "views":800000, "likes":25000}),
        ];
        assert!(engagement_summary("Which got the most attention?", &rows)
            .unwrap()
            .starts_with("@example led"));
        assert!(engagement_summary("Which got the most likes?", &rows)
            .unwrap()
            .starts_with("@other led"));
        assert!(engagement_summary("Which got the most reposts?", &rows).is_none());
    }
    #[test]
    fn x_status_exception_never_whitelists_known_secrets_or_other_urls() {
        let redactor = guard::Redactor::new(vec!["1000000000000000000".into()]);
        let allowed = "https://x.com/a/status/1211111111111111111";
        assert!(redactor.secret(allowed));
        assert!(redactor.public_status(allowed));
        for url in [
            "https://x.com/a/status/1000000000000000000",
            "https://x.com/a/status/1211111111111111111?token=12345678",
            "https://x.com.evil.com/a/status/1211111111111111111",
            "1211111111111111111",
        ] {
            assert!(!redactor.public_status(url));
        }
        assert_eq!(
            redactor.research_display(&format!("1211111111111111111\n{allowed}")),
            format!("[private]\n{allowed}")
        );
    }
    #[test]
    fn only_the_current_x_address_may_contain_a_public_status_id() {
        let redactor = guard::Redactor::new(vec![]);
        let url = "https://x.com/a/status/1211111111111111111";
        for (value, private) in [
            (url, false),
            (&url[8..], false),
            ("1211111111111111111", true),
            ("x.com/b/status/1211111111111111111", true),
        ] {
            let mut f = Frame {
                x_page: XPage {
                    url: url.into(),
                    ..Default::default()
                },
                field_values: vec![value.to_string()],
                ..Default::default()
            };
            redactor.inspect_fields(&mut f);
            assert_eq!(f.restricted, private);
        }
    }
    #[test]
    fn only_an_unambiguous_empty_chat_field_accepts_input() {
        let mut f = Frame {
            document: Some(Rect {
                x: 0.,
                y: 70.,
                w: 1000.,
                h: 600.,
            }),
            x_page: XPage {
                url: GROK.into(),
                ..Default::default()
            },
            ..Default::default()
        };
        let mut field = Target {
            label: "Ask anything".into(),
            editable: true,
            role: "AXTextArea".into(),
            rect: Rect {
                x: 50.,
                y: 100.,
                w: 360.,
                h: 24.,
            },
            ..Default::default()
        };
        f.targets.push(field.clone());
        assert!(composer(&f).is_some());
        f.x_page.draft = true;
        assert!(composer(&f).is_none());
        f.x_page.draft = false;
        f.x_page.url = "https://x.com/compose/post".into();
        assert!(composer(&f).is_none());
        f.x_page.url = GROK.into();
        f.targets.push(field.clone());
        assert!(composer(&f).is_none());
        field.rect.y = 10.;
        f.targets = vec![field];
        assert!(composer(&f).is_none());
    }
}
