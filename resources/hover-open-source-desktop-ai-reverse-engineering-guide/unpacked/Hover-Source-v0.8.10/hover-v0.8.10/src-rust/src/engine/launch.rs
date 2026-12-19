use super::*;
use crate::navigation::{is_browser, same_app, same_page, Destination, Navigation};

pub(super) struct Launch {
    pub value: Value,
    pub pid: Option<u32>,
    pub preview: bool,
}

impl Run<'_> {
    pub(super) async fn launch(
        &mut self,
        c: &Session<'_>,
        mut nav: Navigation,
        origin_frame: Option<&Frame>,
        plan_ms: f64,
        explicit: bool,
    ) -> Result<Launch> {
        let engine = self.engine;
        self.ready().await?;
        ensure!(
            self.mode != Mode::Background,
            "Background mode leaves desktop apps alone. Choose Safety to open this destination."
        );
        let web = matches!(nav.destination, Destination::Url(_));
        if web {
            c.p.require_network()?;
        }
        ensure!(
            (!c.k.redactor.secret(nav.target())
                || (nav.observed_post.is_some() && c.k.redactor.public_status(nav.target())))
                && !nav.target().contains("[private]"),
            "Remove private values from the destination"
        );
        let mut step = nav.step();
        step.valid()?;
        if let Some(url) = &step.open_url {
            let parsed = reqwest::Url::parse(url)?;
            ensure!(
                !parsed
                    .query_pairs()
                    .any(|(name, val)| c.k.redactor.secret(&val)
                        || [
                            "access_token",
                            "auth",
                            "api_key",
                            "password",
                            "token",
                            "signature",
                            "client_secret"
                        ]
                        .contains(&name.to_ascii_lowercase().as_str())),
                "Remove credentials from the destination"
            );
        }
        // A launch has no pointer target. This frame is only for the policy and
        // review placement, never a substitute for a browser observation.
        let mut frame = Frame {
            source: "System launcher".into(),
            ..Default::default()
        };
        frame.clocks.decision = plan_ms;
        if let Some(source) = origin_frame {
            frame.window = source.window.clone();
            frame.clocks.ax_scan = source.clocks.ax_scan;
            frame.clocks.capture = source.clocks.capture;
        }
        self.tick = Some(Instant::now());
        let pick = Pick {
            choice: if web { "open_url" } else { "open_app" }.into(),
            confidence: 1.,
            external: 0.,
            injection: 0.,
            previous: 1.,
            clarity: 2.,
            usage: Usage::default(),
            model: if explicit { "local" } else { "planner" }.into(),
        };
        let start = Instant::now();
        let mut verdict = guard::judge(
            origin_frame.unwrap_or(&frame),
            &step,
            &pick,
            self.mode,
            self.origin,
            false,
        );
        if verdict == Verdict::Allow
            && !self.mode.bypasses_review(self.origin)
            && (!explicit || (web && crate::research::public_url(nav.target()).is_err()))
        {
            verdict = Verdict::Confirm("Review the proposed destination".into());
        }
        frame.clocks.safety = elapsed(start);
        let in_app = nav.browser.map(|b| format!(" in {b}")).unwrap_or_default();
        let display = self.display.as_ref().map(|d| d.id);
        let on_display = self
            .display
            .as_ref()
            .map(|d| format!(" on {}", short(&d.name, 60)))
            .unwrap_or_default();
        let proposal =
            c.k.redactor
                .display(&format!("Open {}{in_app}{on_display}", nav.label));
        match verdict {
            Verdict::Preview => {
                let reason = if self.mode == Mode::Guide {
                    "Guide only"
                } else {
                    "Dry run"
                };
                self.log(
                    "preview",
                    &proposal,
                    reason,
                    Some(&frame),
                    Some(&pick),
                    None,
                )?;
                return Ok(Launch {
                    value: json!({"message":format!("{reason} · {proposal}. No app opened."),"proposed":proposal,"needs_drive":self.mode==Mode::DryRun,"remaining":1}),
                    pid: None,
                    preview: true,
                });
            }
            Verdict::Confirm(reason) => {
                let card = Review {
                    nonce: Uuid::new_v4().to_string(),
                    req_id: self.id.clone(),
                    label: proposal.clone(),
                    context: short(nav.target(), 360),
                    reason: reason.clone(),
                    details: format!("Open {}{in_app}{on_display}", nav.target()),
                    probability: pick.external,
                    rect: frame.window.bounds,
                    expires: review_expiry(),
                };
                self.log(
                    "review",
                    &proposal,
                    &reason,
                    Some(&frame),
                    Some(&pick),
                    None,
                )?;
                self.review(card).await?;
                self.tick = Some(Instant::now());
            }
            Verdict::Allow => {}
            Verdict::Block(why) => bail!("{why}"),
            _ => bail!("Could not validate that destination."),
        }
        self.ready().await?;
        ensure!(
            std::env::var_os("REFLEXDESK_TARGET_PID").is_none(),
            "This session is limited to the selected application"
        );
        let mut detail = String::new();
        let mut exact = None;
        if let Some(query) = nav
            .video
            .take()
            .filter(|v| v.needs_lookup() && self.origin != Origin::Mcp)
        {
            self.log(
                "observed",
                "Checking public YouTube results",
                &c.k.redactor.display(&query.terms),
                None,
                None,
                None,
            )?;
            let start = Instant::now();
            let found = tokio::time::timeout(Duration::from_secs(6), query.resolve(c.http))
                .await
                .ok()
                .flatten();
            frame.clocks.feedback += elapsed(start);
            if let Some(video) = found {
                // The only substitution allowed is a validated public watch ID.
                let url = video.url();
                step.open_url = Some(url.clone());
                step.valid()?;
                nav.destination = Destination::Url(url);
                detail =
                    c.k.redactor
                        .display(&format!("Found “{}” by {}. ", video.title, video.creator));
                nav.label = "YouTube video".into();
                exact = Some(true);
            } else {
                detail = "I couldn’t confirm an exact match. ".into();
                exact = Some(false);
            }
        }
        self.ready().await?;
        self.check_drive_mode()?;
        let mut previous_windows = Vec::new();
        if display.is_some() {
            ensure!(
                c.p.screen,
                "Enable screen access to place a window on a specific display"
            );
            ensure!(
                engine.device.permissions().accessibility,
                "Allow Accessibility for Hover to place the window"
            );
            if web {
                let dev = engine.device.clone();
                previous_windows = tokio::task::spawn_blocking(move || {
                    Ok::<_, anyhow::Error>(
                        dev.displays(true)?
                            .into_iter()
                            .flat_map(|d| d.windows)
                            .map(|w| w.id)
                            .collect(),
                    )
                })
                .await??;
            }
        }
        if let Some(before) = origin_frame {
            let latest = engine.observe(false).await?;
            ensure!(
                latest.identity() == before.identity()
                    && !latest.restricted
                    && !guard::private_window(&latest.window)
                    && guard::injection_region(&latest).is_none(),
                "The source window changed. No destination opened."
            );
        }
        let started = Instant::now();
        let dev = engine.device.clone();
        let lock = engine.lock.clone();
        let ticket = self.ticket;
        let destination = nav.destination.clone();
        let browser = nav.browser;
        let post_browser = nav.observed_post;
        // Running on a blocking thread must not let a cancelled request launch later.
        tokio::task::spawn_blocking(move || {
            ensure!(lock.live(ticket), "Stopped before launch");
            match destination {
                Destination::Url(url) if post_browser.is_some() => dev.open_post(&url, browser),
                Destination::Url(url) if display.is_some() => {
                    dev.open_url_window(&url, browser.context("Choose a browser")?)
                }
                Destination::Url(url) => dev.open_url_in(&url, browser),
                Destination::App(app) => dev.open_app(&app),
            }
        })
        .await??;
        frame.clocks.dispatch = elapsed(started);
        let check = Instant::now();
        let mut observed = None;
        let mut verified = false;
        let can_read = web && c.p.screen && engine.device.permissions().accessibility;
        for at in [0, 60, 160, 340, 600, 950, 1450, 2100, 3000] {
            // Without document access we can only name the browser. Never
            // wait several seconds for a page we have no permission to read.
            if web && !can_read && at > 340 {
                break;
            }
            self.ready().await?;
            tokio::time::sleep(Duration::from_millis(at).saturating_sub(check.elapsed())).await;
            let dev = engine.device.clone();
            let auto_first = post_browser.is_none() && observed.is_none() && can_read;
            let read = post_browser.or_else(|| {
                observed
                    .as_ref()
                    .filter(|_| can_read)
                    .map(|i: &crate::platform::LaunchInfo| i.pid)
            });
            let result = tokio::time::timeout(
                Duration::from_millis(750),
                tokio::task::spawn_blocking(move || match post_browser {
                    Some(pid) => dev.post_info(pid),
                    None if auto_first => dev.launch_info_auto(),
                    None => dev.launch_info(read),
                }),
            )
            .await;
            let Ok(Ok(Ok(info))) = result else {
                continue;
            };
            // A second browser can take focus while a slow page loads. Don't
            // read its document or let the planner continue in that process.
            if read.is_some_and(|pid| info.pid != 0 && pid != info.pid) {
                break;
            }
            if info.pid == 0 {
                continue;
            }
            let expected = match &nav.destination {
                Destination::App(app) => same_app(app, &info.app),
                Destination::Url(_) => {
                    browser.map_or_else(|| is_browser(&info.app), |b| same_app(b, &info.app))
                }
            };
            if !expected {
                continue;
            }
            if guard::private_window(&WindowInfo {
                app: info.app.clone(),
                title: info.title.clone(),
                ..Default::default()
            }) {
                bail!("Private window excluded. I won’t inspect or repeat the launch.");
            }
            verified = !web
                || ((read == Some(info.pid) || (auto_first && !info.document.is_empty()))
                    && same_page(nav.target(), &info.document));
            if display.is_some() {
                verified &= info.window > 0 && !previous_windows.contains(&u64::from(info.window));
            }
            observed = Some(info);
            if verified || (display.is_none() && !can_read) {
                break;
            }
        }
        if let Some(display) = display {
            let info = observed.as_ref().filter(|_| verified).context(
                "The app was opened but its window could not be verified for display placement",
            )?;
            self.ready().await?;
            self.check_drive_mode()?;
            let dev = engine.device.clone();
            let lock = engine.lock.clone();
            let (ticket, info) = (self.ticket, info.clone());
            tokio::task::spawn_blocking(move || {
                ensure!(lock.live(ticket), "Stopped before placing the window");
                dev.place_launch(display, &info)
            })
            .await??;
        }
        frame.clocks.feedback += elapsed(check);
        let active = observed.as_ref().map(|i| i.app.as_str());
        let where_to = active.or(browser).unwrap_or("your default browser");
        let message = match (&nav.destination, verified) {
            (Destination::Url(_), true) => {
                format!("{detail}Opened {} in {where_to}{on_display}.", nav.label)
            }
            (Destination::Url(_), false) => {
                let reason = if can_read {
                    " I couldn’t verify the page."
                } else {
                    ""
                };
                format!("{detail}Sent {} to {where_to}.{reason}", nav.label)
            }
            (Destination::App(name), true) if display.is_some() => {
                format!("Opened {name}{on_display}.")
            }
            (Destination::App(name), true) => format!("{name} is in front."),
            (Destination::App(name), false) => {
                format!("Asked the system to open {name}. I couldn’t confirm it came to the front.")
            }
        };
        let reason = if verified {
            if display.is_some() {
                "Requested display verified"
            } else if web {
                "Document URL matched"
            } else {
                "Application in front"
            }
        } else if active.is_some() {
            "Browser in front. Page unconfirmed"
        } else {
            "Launch requested. Window unconfirmed"
        };
        let label =
            c.k.redactor
                .display(&format!("Open {}{in_app}", nav.target()));
        self.log(
            if verified { "verified" } else { "dispatched" },
            &label,
            reason,
            Some(&frame),
            Some(&pick),
            None,
        )?;
        if verified {
            let (tool, operation) = if web {
                (
                    "open_url",
                    "Open the web destination requested for this run",
                )
            } else {
                ("open_app", "Open the application requested for this run")
            };
            self.record_step(tool, operation, reason, &c.k.redactor);
        }
        let mut message = message;
        let mut suggestion = None;
        let mut review_target = None;
        let mut reviews_verified = false;
        if explicit && self.origin != Origin::Mcp && nav.compare.is_some() {
            suggestion = self.compare_products(c, &nav).await?;
            if let Some(choice) = &suggestion {
                message = format!("{}\n{message}", choice.description);
                // Never follow links from reviews or model output. Only a previously
                // verified product ID can be opened, and only in the same browser.
                if self.mode.bypasses_review(self.origin)
                    && choice.reviews > 0
                    && choice.inspected > 0
                {
                    self.ready().await?;
                    let dev = engine.device.clone();
                    let pid = observed.as_ref().map(|w| w.pid);
                    let current = tokio::task::spawn_blocking(move || {
                        dev.launch_info(pid.filter(|_| can_read))
                    })
                    .await?
                    .ok();
                    let still_here = current.as_ref().is_some_and(|w| {
                        Some(w.pid) == pid
                            && w.pid > 0
                            && (!can_read || (verified && same_page(nav.target(), &w.document)))
                    });
                    if still_here {
                        self.step += 1;
                        self.log(
                            "observed",
                            "Opening customer reviews",
                            "Matched product ID",
                            None,
                            None,
                            None,
                        )?;
                        let url = format!("{}#customerReviews", choice.url);
                        let mut next = Navigation::web(&url, browser);
                        next.label = "Amazon customer reviews".into();
                        let receipt = Box::pin(self.launch(c, next, None, 0., true)).await?;
                        reviews_verified = receipt.value["verified"] == true;
                        review_target = Some(url);
                        message = choice.description.clone();
                    }
                }
            } else {
                message = format!(
                    "I couldn’t verify enough matching ratings to recommend one. {message}"
                );
            }
        }
        Ok(Launch {
            preview: false,
            pid: observed.filter(|_| verified).map(|v| v.pid),
            value: json!({"answer":c.k.redactor.display(&message),"steps":if review_target.is_some(){2}else{1},"verified":verified,
                "review_destination":review_target,"reviews_verified":reviews_verified,
                "reviews_read":suggestion.as_ref().map(|s|s.reviews),
                "pages_checked":suggestion.as_ref().map(|s|s.inspected),
                "alternatives":suggestion.as_ref().map(|s|&s.alternatives),
                "matched_video":exact,"destination":c.k.redactor.display(nav.target()),
                "listing":suggestion.as_ref().map(|s|&s.url),
                "listing_source":suggestion.as_ref().map(|_|"public_results"),
                "summary":suggestion.as_ref().map(|s|c.k.redactor.display(&s.status))}),
        })
    }
}
