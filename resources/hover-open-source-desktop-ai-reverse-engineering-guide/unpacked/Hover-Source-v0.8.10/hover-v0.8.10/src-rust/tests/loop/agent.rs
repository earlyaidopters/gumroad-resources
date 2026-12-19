//! Exercise the incremental planner and real launch boundary with a scripted
//! provider. The direct click-list tests alone never enter either path.
use super::*;
use reflexdesk::{
    platform::{BrowserLink, BrowserPage, Display, LaunchInfo},
    providers::AgentMove,
    settings::{Speech, Vessel},
    workflow::PlanningContext,
};
use serde_json::Value;
use std::{collections::VecDeque, sync::Mutex};

#[derive(Default)]
struct Device {
    window: TestWindow,
    observations: AtomicUsize,
    destinations: Mutex<Vec<(String, Option<String>)>>,
    document_reads: AtomicUsize,
    wrong_window: bool,
    unreadable: bool,
    offline_monitor: bool,
    switched_browser: bool,
    transient_blank: bool,
    grok: bool,
    pending_post_frames: AtomicUsize,
    leave_after_first: bool,
    browser_fixture: Option<(&'static str, Vec<BrowserLink>)>,
    new_windows: AtomicBool,
    closed_tabs: Mutex<Vec<u64>>,
    extra_tabs: Mutex<Vec<u64>>,
    /// Models a host with desktop control but no browser tab adapter.
    no_tab_adapter: bool,
}
impl DesktopDriver for Device {
    fn supports(&self) -> reflexdesk::platform::Capabilities {
        reflexdesk::platform::Capabilities {
            tab_batches: !self.no_tab_adapter,
            ..reflexdesk::platform::Capabilities::everything()
        }
    }
    fn permissions(&self) -> Permissions {
        let mut p = self.window.permissions();
        if self.offline_monitor {
            p.monitor = false;
        }
        if self.unreadable {
            p.accessibility = false;
            p.capture = false;
        }
        p
    }
    fn permissions_page(&self, _: &str) -> Result<()> {
        unreachable!()
    }
    fn monitor(&self, _: Arc<Interlock>) -> Result<()> {
        Ok(())
    }
    fn dispatch(&self, w: &WindowInfo, action: &Action, lock: &Interlock, t: u64) -> Result<()> {
        if self.grok {
            assert!(
                matches!(&action.gesture,Gesture::Type{text,submit:true} if text.contains("astra 6.3") && text.contains("top 3"))
            );
            assert_eq!(self.window.writes.load(SeqCst), 0);
        }
        self.window.dispatch(w, action, lock, t)
    }
    fn observe(&self, pixels: bool) -> Result<Frame> {
        self.observations.fetch_add(1, SeqCst);
        let mut f = self.window.observe(pixels)?;
        if self.grok {
            let url = self.destinations.lock().unwrap().last().unwrap().0.clone();
            f.document = Some(f.window.bounds);
            f.x_page.url = url.clone();
            if url.contains("/status/") {
                f.field_values
                    .push(url.trim_start_matches("https://").into());
                if self.leave_after_first && url.contains("/second/") {
                    f.window.id += 1;
                }
            }
            f.window.app = "Safari".into();
            if url.ends_with("/i/grok") {
                f.targets[0].role = "AXTextArea".into();
                f.targets[0].label = "Ask anything".into();
                f.targets[0].editable = true;
                f.x_page
                    .links
                    .push("https://x.com/old/status/1111111111111111111".into());
                if self.window.writes.load(SeqCst) > 0 {
                    f.x_page.url.push_str("?conversation=one");
                    f.x_page.links.extend(
                        [
                            "https://evil.example/status/12345678901234567",
                            "https://x.com/first/status/1211111111111111111",
                            "https://x.com/first/status/1211111111111111111?ref=abc",
                            "https://x.com/second/status/1311111111111111111",
                            "https://x.com/third/status/1411111111111111111",
                        ]
                        .map(String::from),
                    );
                    if self.window.post_reads.load(SeqCst) > 1 {
                        f.x_page.text.push("Search complete".into());
                    } else {
                        f.targets[0].role = "AXButton".into();
                        f.targets[0].label = "Stop generating".into();
                    }
                }
            } else {
                f.x_page.text = vec![
                    format!("@{}", url.split('/').nth(3).unwrap()),
                    "An original demonstration with examples".into(),
                    "Views".into(),
                ];
            }
        }
        if self.transient_blank && self.window.post_reads.load(SeqCst) == 1 {
            f.targets.clear();
        }
        if self.wrong_window {
            f.window.pid = 22;
        }
        Ok(f)
    }
    fn open_app(&self, app: &str) -> Result<()> {
        self.destinations
            .lock()
            .unwrap()
            .push((app.to_owned(), None));
        Ok(())
    }
    fn post_frame(&self, pid: u32, url: &str) -> Result<Option<Frame>> {
        let frame = self.observe(false)?;
        assert_eq!(frame.window.pid, pid);
        assert_eq!(frame.x_page.url, url);
        if self
            .pending_post_frames
            .try_update(SeqCst, SeqCst, |n| n.checked_sub(1))
            .is_ok()
        {
            return Ok(None);
        }
        Ok(Some(frame))
    }
    fn open_url_in(&self, url: &str, browser: Option<&str>) -> Result<()> {
        self.destinations
            .lock()
            .unwrap()
            .push((url.to_owned(), browser.map(str::to_owned)));
        Ok(())
    }
    fn browser_page(&self, read_links: bool) -> Result<Option<BrowserPage>> {
        let Some((source, links)) = self.browser_fixture.as_ref() else {
            return Ok(None);
        };
        let opened = self.destinations.lock().unwrap();
        let mut tab_ids = vec![1];
        if !self.new_windows.load(SeqCst) {
            tab_ids.extend((0..opened.len()).map(|index| index as u64 + 2));
            tab_ids.extend(self.extra_tabs.lock().unwrap().iter().copied());
            tab_ids.retain(|id| !self.closed_tabs.lock().unwrap().contains(id));
        }
        Ok(Some(BrowserPage {
            window: WindowInfo {
                id: if self.new_windows.load(SeqCst) {
                    1 + opened.len() as u64
                } else if self.wrong_window && !opened.is_empty() {
                    2
                } else {
                    1
                },
                pid: 17,
                app: "Google Chrome".into(),
                ..Default::default()
            },
            document: if opened.is_empty() {
                (*source).into()
            } else {
                if self.new_windows.load(SeqCst) {
                    opened.last().unwrap().0.clone()
                } else {
                    "https://destination.example/redirected".into()
                }
            },
            tabs: tab_ids.len(),
            tab_ids,
            links: read_links.then(|| links.clone()),
            restricted: false,
        }))
    }
    fn open_browser_tab(
        &self,
        expected: &BrowserPage,
        url: &str,
        pin_document: bool,
        lock: &Interlock,
        t: u64,
    ) -> Result<()> {
        let current = self.browser_page(false)?.unwrap();
        assert!(expected.same_window(&current) && current.tabs == expected.tabs && lock.live(t));
        if pin_document {
            assert_eq!(expected.document, current.document);
        }
        self.open_url_in(url, Some("Google Chrome"))
    }
    fn close_browser_tab(
        &self,
        window: &WindowInfo,
        tab: u64,
        lock: &Interlock,
        t: u64,
    ) -> Result<()> {
        let current = self.browser_page(false)?.unwrap();
        assert_eq!(current.window.id, window.id);
        assert_eq!(current.window.pid, window.pid);
        assert!(current.tab_ids.contains(&tab) && lock.live(t));
        self.closed_tabs.lock().unwrap().push(tab);
        Ok(())
    }
    fn displays(&self, _: bool) -> Result<Vec<Display>> {
        let count = if self.new_windows.load(SeqCst) {
            1 + self.destinations.lock().unwrap().len()
        } else {
            1
        };
        Ok(vec![Display {
            id: 1,
            name: "Main".into(),
            primary: true,
            widget: true,
            windows: (1..=count)
                .map(|id| WindowInfo {
                    id: id as u64,
                    pid: 17,
                    ..Default::default()
                })
                .collect(),
        }])
    }
    fn open_browser_window(
        &self,
        expected: &BrowserPage,
        url: &str,
        pin_document: bool,
        lock: &Interlock,
        t: u64,
    ) -> Result<()> {
        let current = self.browser_page(false)?.unwrap();
        assert!(expected.same_window(&current) && lock.live(t));
        assert_eq!(pin_document, current.window.id == 1);
        if pin_document {
            assert_eq!(expected.document, current.document);
        }
        self.new_windows.store(true, SeqCst);
        self.open_url_in(url, Some("Google Chrome"))
    }
    fn launch_info(&self, expected: Option<u32>) -> Result<LaunchInfo> {
        let launches = self.destinations.lock().unwrap();
        if self.grok && launches.is_empty() {
            return Ok(LaunchInfo::default());
        }
        let (target, browser) = launches.last().expect("launch must precede observation");
        let web = target.starts_with("https://");
        let pid = if self.switched_browser && expected.is_some() {
            18
        } else {
            17
        };
        let mut info = LaunchInfo {
            app: if web {
                browser.as_deref().unwrap_or("Safari").to_string()
            } else {
                target.clone()
            },
            pid,
            ..Default::default()
        };
        if let Some(pinned) = expected {
            self.document_reads.fetch_add(1, SeqCst);
            assert!(web && !self.unreadable);
            if pid == pinned {
                info.document = target.to_owned();
                if self.grok && target.ends_with("/i/grok") && self.window.writes.load(SeqCst) > 0 {
                    info.document.push_str("?conversation=one");
                }
            }
        }
        Ok(info)
    }
}
struct Script {
    product_reads: AtomicUsize,
    public_page: Mutex<Option<String>>,
    queue: Mutex<VecDeque<AgentMove>>,
    screens: Mutex<Vec<bool>>,
    post_selection: Mutex<Option<&'static str>>,
    post_evidence: Mutex<Vec<String>>,
    prior: Mutex<Vec<(String, PlanningContext)>>,
    routing: Mutex<Vec<PlanningContext>>,
    route_views: Mutex<Vec<String>>,
}
#[async_trait]
impl Brain for Script {
    async fn classify_post_links(&self, _: &Session<'_>, prompt: &str) -> Result<String> {
        self.post_evidence.lock().unwrap().push(prompt.into());
        self.post_selection
            .lock()
            .unwrap()
            .take()
            .map(str::to_owned)
            .ok_or_else(|| anyhow::anyhow!("Unexpected post classifier call"))
    }

    async fn public_listings(&self, _: &Session<'_>, url: &str) -> Option<String> {
        assert!(
            url.starts_with("https://www.amazon.") && url.ends_with("/s?k=drone&s=review-rank")
        );
        self.product_reads.fetch_add(1, SeqCst);
        self.public_page.lock().unwrap().take()
    }
    async fn public_product(&self, _: &Session<'_>, url: &str) -> Option<String> {
        let id = url.strip_prefix("https://www.amazon.ca/dp/")?;
        if !matches!(id, "B000000001" | "B000000002") {
            return None;
        }
        Some(format!(
            r#"<input id="ASIN" value="{id}"><h1 id="productTitle">Camera drone</h1>
            <div id="customerReviews"><div data-hook="review"><span data-hook="reviewText">Very steady in light wind.</span></div></div>"#
        ))
    }
    async fn weigh_products(&self, _: &Session<'_>, prompt: &str) -> Option<String> {
        assert_eq!(prompt.matches("Very steady in light wind.").count(), 2);
        Some(r#"{"index":1,"reason":"Buyers report steady flight in light wind."}"#.into())
    }
    async fn route(
        &self,
        _: &Session<'_>,
        _: &str,
        planning: &PlanningContext,
    ) -> Result<(Lane, bool)> {
        self.routing.lock().unwrap().push(planning.clone());
        Ok((Lane::DesktopReflex, true))
    }
    async fn route_with_screen(
        &self,
        ctx: &Session<'_>,
        goal: &str,
        planning: &PlanningContext,
        frame: &Frame,
    ) -> Result<(Lane, bool)> {
        self.route_views
            .lock()
            .unwrap()
            .push(frame.window.app.clone());
        self.route(ctx, goal, planning).await
    }
    async fn plan(
        &self,
        _: &Session<'_>,
        _: &str,
        _: &Frame,
        planning: &PlanningContext,
    ) -> Result<Vec<Step>> {
        if let Some(workflow) = &planning.saved_workflow {
            anyhow::bail!("Exact-label planner received {}", workflow.name);
        }
        unreachable!()
    }
    async fn next_move(
        &self,
        _: &Session<'_>,
        goal: &str,
        history: &[String],
        frame: Option<&Frame>,
        planning: &PlanningContext,
    ) -> Result<AgentMove> {
        self.prior
            .lock()
            .unwrap()
            .push((goal.to_owned(), planning.clone()));
        let mut screens = self.screens.lock().unwrap();
        assert_eq!(history.len(), screens.len());
        if let Some(f) = frame {
            assert!(f.jpeg.is_empty() && f.field_values.is_empty());
        }
        screens.push(frame.is_some());
        self.queue
            .lock()
            .unwrap()
            .pop_front()
            .ok_or_else(|| anyhow::anyhow!("Unexpected planner turn"))
    }
    async fn choose(
        &self,
        _: &Session<'_>,
        _: &Frame,
        _: &Step,
        _: Option<&str>,
        _: bool,
    ) -> Result<Pick> {
        anyhow::bail!("Invalid element hint")
    }
}

struct Scenario {
    rt: Arc<Runtime>,
    d: Arc<Device>,
    plan: Arc<Script>,
    _dir: tempfile::TempDir,
}
impl Scenario {
    fn new(d: Device, moves: Vec<AgentMove>, p: Prefs) -> Self {
        let dir = tempfile::tempdir().unwrap();
        let d = Arc::new(d);
        let plan = Arc::new(Script {
            product_reads: AtomicUsize::new(0),
            public_page: Mutex::new(None),
            queue: Mutex::new(moves.into()),
            screens: Mutex::new(vec![]),
            post_selection: Mutex::new(None),
            post_evidence: Mutex::new(vec![]),
            prior: Mutex::new(vec![]),
            routing: Mutex::new(vec![]),
            route_views: Mutex::new(vec![]),
        });
        let rt = Arc::new(
            Runtime::new(
                dir.path().into(),
                d.clone(),
                Keys::default(),
                p,
                plan.clone(),
                Arc::new(|_, _| {}),
            )
            .unwrap(),
        );
        *rt.mode.lock().unwrap() = Mode::Drive;
        Self {
            rt,
            d,
            plan,
            _dir: dir,
        }
    }
    fn steps(window: TestWindow, moves: Vec<AgentMove>) -> Self {
        Self::new(
            Device {
                window,
                ..Device::default()
            },
            moves,
            screen(),
        )
    }
    fn clicks(&self) -> usize {
        self.d.window.writes.load(SeqCst)
    }
    fn launches(&self) -> usize {
        self.d.destinations.lock().unwrap().len()
    }
    fn screens(&self) -> Vec<bool> {
        self.plan.screens.lock().unwrap().clone()
    }
    async fn run(&self, goal: &str) -> Result<Value> {
        self.rt.run("test".into(), goal.into(), Origin::Local).await
    }
    fn start(&self, goal: &str, origin: Origin) -> tokio::task::JoinHandle<Result<Value>> {
        let rt = self.rt.clone();
        let g = goal.to_owned();
        tokio::spawn(async move { rt.run("test".into(), g, origin).await })
    }
    async fn review(&self) -> Review {
        for _ in 0..100 {
            if let Some(r) = self.rt.card() {
                return r;
            }
            sleep(Duration::from_millis(5)).await;
        }
        panic!("Expected a review")
    }
}
fn screen() -> Prefs {
    Prefs {
        screen: true,
        pixels: false,
        reflex: false,
        ..Prefs::default()
    }
}
fn click(label: &str) -> AgentMove {
    AgentMove::Click {
        goal: label.into(),
        target: Some("el_001".into()),
        double: false,
        reason: String::new(),
    }
}
fn done() -> AgentMove {
    AgentMove::Done {
        answer: "Refreshed".into(),
    }
}
fn launch() -> AgentMove {
    AgentMove::OpenApp {
        app: "Notes".into(),
        reason: String::new(),
    }
}
fn wait(ms: u64) -> AgentMove {
    AgentMove::Wait {
        ms,
        reason: "Let the window load".into(),
    }
}
const GOAL: &str = "Please click Refresh Metrics and report the result";

#[tokio::test]
async fn first_request_marks_desktop_work_before_routing_or_screen_access() {
    for (command, desktop) in [
        ("Click Apply changes", true),
        ("Open up every post here in a new tab", true),
        ("open every post in my feed in a new tab", true),
        ("Click Preview then click Refresh", true),
        ("What is on my screen?", true),
        ("Search YouTube for lunar eclipse in Safari", true),
        ("go to amazon and find me a good drone on the site", true),
        ("remember My favorite color is blue", false),
        ("label Click Apply changes", false),
        ("status", false),
    ] {
        let mut lab = Scenario::new(Device::default(), vec![], Prefs::default());
        let log = Arc::new(Mutex::new(Vec::new()));
        let events = log.clone();
        Arc::get_mut(&mut lab.rt).unwrap().sink = Arc::new(move |kind, data| {
            events.lock().unwrap().push((kind.to_string(), data));
        });
        // Some commands require consent and must end before any input. The
        // surface still changes on acceptance, before routing and observation.
        let _ = lab.run(command).await;
        let events = log.lock().unwrap();
        assert_eq!(events[0].0, "request", "{command}");
        assert_eq!(events[0].1["desktop"], desktop, "{command}");
        assert_eq!(events.iter().filter(|e| e.0 == "request").count(), 1);
        assert_eq!(lab.clicks(), 0);
    }
}

fn browser_link(url: &str, label: &str, article: usize, heading: bool) -> BrowserLink {
    BrowserLink {
        url: url.into(),
        label: label.into(),
        article,
        heading,
        ..Default::default()
    }
}

#[tokio::test]
async fn top_headlines_open_only_the_current_pages_named_section() {
    let source = "https://publisher.example/";
    let first = "https://publisher.example/top/one";
    let second = "https://publisher.example/top/two";
    let lab = Scenario::new(
        Device {
            browser_fixture: Some((
                source,
                vec![
                    browser_link("https://publisher.example/latest", "Latest story", 1, true),
                    browser_link(first, "First headline thumbnail", 0, false),
                    BrowserLink {
                        top_headline: true,
                        ..browser_link(first, "First headline", 0, true)
                    },
                    BrowserLink {
                        top_headline: true,
                        ..browser_link(second, "Second headline", 0, true)
                    },
                    browser_link("https://publisher.example/more", "A later story", 2, true),
                ],
            )),
            ..Default::default()
        },
        vec![],
        screen(),
    );
    *lab.rt.mode.lock().unwrap() = Mode::Yolo;
    let result = lab
        .run("open all the top headlines in new tabs")
        .await
        .unwrap();
    assert_eq!(result["opened"], 2);
    assert_eq!(
        lab.d
            .destinations
            .lock()
            .unwrap()
            .iter()
            .map(|v| v.0.as_str())
            .collect::<Vec<_>>(),
        [first, second]
    );
    assert!(lab.plan.post_evidence.lock().unwrap().is_empty());
    assert!(lab.screens().is_empty());
}

#[tokio::test]
async fn a_host_without_a_tab_adapter_hands_link_batches_to_the_planner() {
    // Windows and Linux have no verified browser adapter. The request must
    // reach the ordinary planner, never a question about displays.
    let lab = Scenario::new(
        Device {
            no_tab_adapter: true,
            ..Default::default()
        },
        vec![],
        screen(),
    );
    *lab.rt.mode.lock().unwrap() = Mode::Yolo;
    let outcome = lab.run("open all the top headlines in new tabs").await;
    let text = match &outcome {
        Ok(value) => value.to_string(),
        Err(error) => error.to_string(),
    };
    assert!(
        !text.contains("display") && !text.contains("Bring the source page"),
        "{text}"
    );
    assert!(lab.d.destinations.lock().unwrap().is_empty());
    assert!(
        !lab.screens().is_empty(),
        "the planner should have been asked: {text}"
    );
}

#[tokio::test]
async fn article_headings_open_new_tabs_without_a_model_even_when_the_sites_redirect() {
    let goal = "open every post in my feed in a new tab";
    let source = "https://newsletter.example/archive";
    let first = "https://newsletter.example/2026/first-post";
    let second = "https://publisher.example/articles/another";
    for (mode, change, launches) in [
        (Mode::Drive, false, 2),
        (Mode::Yolo, true, 1),
        (Mode::DryRun, false, 0),
    ] {
        let links = vec![
            BrowserLink {
                navigation: true,
                ..browser_link("https://newsletter.example/about", "About", 0, false)
            },
            browser_link(first, "First article", 1, true),
            browser_link(first, "Image link", 1, false),
            browser_link(
                "https://newsletter.example/u/author",
                "Author profile",
                1,
                false,
            ),
            browser_link(second, "Second article", 2, true),
        ];
        let lab = Scenario::new(
            Device {
                browser_fixture: Some((source, links)),
                wrong_window: change,
                ..Default::default()
            },
            vec![],
            screen(),
        );
        *lab.rt.mode.lock().unwrap() = mode;
        let run = lab.start(goal, Origin::Local);
        if mode == Mode::Drive {
            let card = lab.review().await;
            assert_eq!(card.label, "Open 2 posts in separate tabs");
            assert_eq!(lab.launches(), 0);
            lab.rt.respond(&card.nonce, true).unwrap();
        }
        let result = run.await.unwrap();
        assert_eq!(lab.launches(), launches);
        assert!(lab.plan.post_evidence.lock().unwrap().is_empty());
        assert!(lab.screens().is_empty());
        assert_eq!(lab.clicks(), 0);
        if change {
            assert!(result
                .unwrap_err()
                .to_string()
                .contains("Verified 0 of 2 new tabs"));
        } else if mode == Mode::DryRun {
            assert_eq!(result.unwrap()["needs_drive"], true);
        } else {
            let value = result.unwrap();
            assert_eq!(value["opened"], 2);
            assert_eq!(value["verified"], true);
            let destinations = lab.d.destinations.lock().unwrap();
            assert_eq!(destinations[0].0, first);
            assert_eq!(destinations[1].0, second);
        }
    }
}

#[tokio::test]
async fn unpinned_posts_default_to_source_window_and_respect_explicit_new_windows() {
    let source = "https://forum.example/feed";
    let pinned = "https://forum.example/t/featured";
    let expected = ["https://forum.example/t/one", "https://forum.example/t/two"];
    for (prompt, windows) in [
        ("Open every non pinned post in my feed", false),
        (
            "open every non pinned post in my feed in a new window",
            true,
        ),
    ] {
        let links = vec![
            BrowserLink {
                pinned: true,
                ..browser_link(pinned, "Card badge", 1, false)
            },
            browser_link(pinned, "Pinned article heading", 1, true),
            browser_link(expected[0], "Regular article A", 2, true),
            browser_link(expected[1], "Regular article B", 3, true),
        ];
        let lab = Scenario::new(
            Device {
                browser_fixture: Some((source, links)),
                ..Default::default()
            },
            vec![],
            screen(),
        );
        *lab.rt.mode.lock().unwrap() = Mode::Yolo;
        let result = lab.run(prompt).await.unwrap();
        assert_eq!(result["opened"], 2);
        assert_eq!(lab.d.new_windows.load(SeqCst), windows);
        let dest = lab.d.destinations.lock().unwrap();
        assert_eq!(
            dest.iter().map(|v| v.0.as_str()).collect::<Vec<_>>(),
            expected
        );
        assert!(lab.plan.post_evidence.lock().unwrap().is_empty());
    }
}

#[tokio::test]
async fn generic_planner_can_use_previous_chat_and_ask_a_specific_question() {
    let goal = "Do the same for the other one";
    let question = "Which of the two other reports should I open?";
    let lab = Scenario::new(
        Device {
            browser_fixture: Some((
                "https://directory.example/reports",
                vec![browser_link(
                    "https://march.example",
                    "March report",
                    0,
                    false,
                )],
            )),
            ..Default::default()
        },
        vec![AgentMove::Clarify {
            question: question.into(),
        }],
        screen(),
    );
    *lab.rt.mode.lock().unwrap() = Mode::Yolo;
    assert_eq!(
        lab.rt
            .run(
                "open".into(),
                "Open all links on this page.".into(),
                Origin::Local
            )
            .await
            .unwrap()["verified"],
        true
    );
    assert!(lab
        .rt
        .run(
            "error".into(),
            "Open all non-pinned posts on this page.".into(),
            Origin::Local
        )
        .await
        .is_err());
    assert_eq!(lab.run(goal).await.unwrap()["answer"], question);
    let seen = lab.plan.prior.lock().unwrap();
    assert_eq!(seen[0].0, goal);
    assert_eq!(seen[0].1.prior_turns.len(), 1);
    assert_eq!(
        seen[0].1.prior_turns[0]["reply"],
        "Opened 1 link in a new tab."
    );
    assert_eq!(seen[0].1.prior_turns[0]["kind"], "verified_action");
    assert_eq!(lab.clicks(), 0);
    assert_eq!(lab.launches(), 1);
}

#[tokio::test]
async fn close_follow_up_preserves_unrelated_tabs_and_uses_the_active_chat() {
    let lab = Scenario::new(
        Device {
            browser_fixture: Some((
                "https://directory.example/links",
                vec![
                    browser_link("https://one.example", "First link", 0, false),
                    browser_link("https://two.example", "Second link", 0, false),
                    browser_link("https://three.example", "Third link", 0, false),
                ],
            )),
            ..Default::default()
        },
        vec![],
        screen(),
    );
    *lab.rt.mode.lock().unwrap() = Mode::Yolo;
    let run = |goal: &'static str| {
        lab.rt
            .run(uuid::Uuid::new_v4().to_string(), goal.into(), Origin::Local)
    };
    assert_eq!(
        run("Open all links on this page.").await.unwrap()["opened"],
        3
    );
    for goal in [
        "Close the tabs that were opened (2 links in Chrome).",
        "Close the tabs that were opened (3 links in Safari).",
    ] {
        assert!(run(goal)
            .await
            .unwrap_err()
            .to_string()
            .contains("different set"));
    }
    assert!(run("Close the tabs that were opened and open Safari.")
        .await
        .unwrap_err()
        .to_string()
        .contains("Which items"));
    assert!(lab.d.closed_tabs.lock().unwrap().is_empty());
    lab.d.extra_tabs.lock().unwrap().push(99);
    lab.d.closed_tabs.lock().unwrap().push(3);
    let result = run("Close only the 3 new tabs opened by the previous request in the original browser window, leaving the original tabs untouched.").await.unwrap();
    assert_eq!(result["closed"], 2);
    assert_eq!(result["verified"], true);
    assert_eq!(lab.d.browser_page(false).unwrap().unwrap().tab_ids, [1, 99]);
    assert!(run("Close those tabs.").await.is_err());

    assert_eq!(
        run("Open all links on this page.").await.unwrap()["opened"],
        3
    );
    let before = lab.d.browser_page(false).unwrap().unwrap().tab_ids;
    lab.rt.store.switch_chat(None).unwrap();
    lab.rt.clear_chat();
    assert!(run("Close the tabs you opened.").await.is_err());
    assert_eq!(lab.d.browser_page(false).unwrap().unwrap().tab_ids, before);
}

#[tokio::test]
async fn mouse_input_at_submit_does_not_pause_direct_browser_links() {
    let mut lab = Scenario::new(
        Device {
            browser_fixture: Some((
                "https://forum.example/feed",
                vec![browser_link(
                    "https://forum.example/t/one",
                    "First article",
                    1,
                    true,
                )],
            )),
            ..Default::default()
        },
        vec![],
        screen(),
    );
    *lab.rt.mode.lock().unwrap() = Mode::Yolo;
    let lock = lab.rt.lock.clone();
    Arc::get_mut(&mut lab.rt).unwrap().sink = Arc::new(move |event, _| {
        if event == "request" {
            lock.input(false, 10);
            assert_eq!(lock.state(), "running");
        }
    });
    let result = lab.run("open every post in my feed").await.unwrap();
    assert_eq!(result["opened"], 1);
    assert_eq!(lab.launches(), 1);
}

#[cfg(target_os = "macos")]
#[tokio::test]
async fn bulk_tab_request_without_a_browser_reports_the_source_problem() {
    let lab = Scenario::steps(TestWindow::default(), vec![]);
    let err = lab
        .run("open every post in my feed in a new tab")
        .await
        .unwrap_err();
    assert!(err
        .to_string()
        .contains("Bring the source page to the front"));
    assert!(lab.screens().is_empty());
    assert_eq!(lab.launches(), 0);
}

#[tokio::test]
async fn unstructured_pages_use_only_observed_link_ids() {
    let source = "https://community.example/topics";
    let first = "https://community.example/t/1211111111111111111";
    let second = "https://community.example/t/topic-two";
    for (response, expected_count) in [(r#"{"ids":[2,0,2]}"#, 2), (r#"{"ids":[0,99]}"#, 0)] {
        let links = vec![
            browser_link(first, "First topic", 0, false),
            browser_link(
                "https://community.example/u/founder",
                "Author name alice@example.test",
                0,
                false,
            ),
            browser_link(second, "Second topic", 0, false),
            browser_link(
                "https://community.example/t/hidden?token=do-not-forward",
                "Protected link",
                0,
                false,
            ),
            browser_link(
                "https://elsewhere.example/t/1211111111111111111",
                "Cross-site numeric record",
                0,
                false,
            ),
        ];
        let lab = Scenario::new(
            Device {
                browser_fixture: Some((source, links)),
                ..Default::default()
            },
            vec![],
            screen(),
        );
        *lab.rt.mode.lock().unwrap() = Mode::Yolo;
        *lab.plan.post_selection.lock().unwrap() = Some(response);
        let result = lab.run("Open all of these posts in new tabs").await;
        assert_eq!(lab.launches(), expected_count);
        let evidence = lab.plan.post_evidence.lock().unwrap();
        assert_eq!(evidence.len(), 1);
        assert!(evidence[0].contains("First topic") && evidence[0].contains("Second topic"));
        for private in [
            "community.example",
            "alice@example.test",
            "do-not-forward",
            "1211111111111111111",
            "Cross-site numeric record",
        ] {
            assert!(!evidence[0].contains(private), "{private}");
        }
        if expected_count > 0 {
            assert_eq!(result.unwrap()["opened"], 2);
            let destinations = lab.d.destinations.lock().unwrap();
            assert_eq!(destinations[0].0, first);
            assert_eq!(destinations[1].0, second);
        } else {
            assert!(result
                .unwrap_err()
                .to_string()
                .contains("outside the current page"));
        }
    }
}

#[tokio::test]
async fn all_links_on_the_current_page_skip_credential_and_non_web_destinations() {
    let source = "http://board.example/search";
    let valid = "https://docs.example/guide#start";
    let links = vec![
        BrowserLink {
            navigation: true,
            ..browser_link(valid, "Guide", 0, false)
        },
        browser_link(valid, "Guide again", 0, false),
        browser_link(
            "https://docs.example/out?auth=hidden",
            "Authenticated action",
            0,
            false,
        ),
        browser_link("http://board.example/session/logout", "Log out", 0, false),
        browser_link("javascript:alert(0)", "Script link", 0, false),
        browser_link(source, "Current page", 0, false),
    ];
    let lab = Scenario::new(
        Device {
            browser_fixture: Some((source, links)),
            ..Default::default()
        },
        vec![],
        screen(),
    );
    *lab.rt.mode.lock().unwrap() = Mode::Yolo;
    let result = lab
        .run("Open all the links on this page in separate tabs")
        .await
        .unwrap();
    assert_eq!(result["opened"], 1);
    assert_eq!(lab.d.destinations.lock().unwrap()[0].0, valid);
    assert!(lab.plan.post_evidence.lock().unwrap().is_empty());
}

#[tokio::test]
async fn contextual_navigation_starts_with_a_window_observation() {
    let lab = Scenario::steps(TestWindow::default(), vec![done()]);
    let result = lab.run("Open the selected result on this page").await;
    assert!(result.unwrap_err().to_string().contains("without taking"));
    assert_eq!(lab.screens(), [true]);
    assert_eq!(lab.launches(), 0);
}

#[tokio::test]
async fn an_unstated_source_does_not_let_the_planner_guess_another_website() {
    let lab = Scenario::steps(
        TestWindow::default(),
        vec![AgentMove::OpenUrl {
            url: "https://news.google.com/".into(),
            reason: "Look up results on another website".into(),
        }],
    );
    let result = lab.run("Open the visible results in separate tabs").await;
    assert!(result
        .unwrap_err()
        .to_string()
        .contains("on the current page"));
    assert_eq!(lab.screens(), [true]);
    assert_eq!(lab.launches(), 0);
    assert_eq!(lab.plan.route_views.lock().unwrap().len(), 1);
    assert_eq!(lab.d.observations.load(SeqCst), 1);
}

#[tokio::test]
async fn direct_search_respects_browser_and_observation_consent() {
    for (screen, unreadable) in [(true, false), (false, false), (true, true)] {
        let lab = Scenario::new(
            Device {
                unreadable,
                ..Default::default()
            },
            vec![],
            Prefs {
                screen,
                ..Prefs::default()
            },
        );
        let v = lab
            .run("Search YouTube for lunar eclipse in Safari")
            .await
            .unwrap();
        assert_eq!(lab.launches(), 1);
        assert_eq!(
            lab.d.destinations.lock().unwrap()[0],
            (
                "https://www.youtube.com/results?search_query=lunar+eclipse".into(),
                Some("Safari".into())
            )
        );
        assert_eq!(v["verified"], screen && !unreadable);
        let answer = v["answer"].as_str().unwrap();
        assert!(!answer.contains("Screen access") && !answer.contains("Accessibility"));
        assert_eq!(answer.contains("Sent YouTube"), !screen || unreadable);
        assert_eq!(answer.contains("Opened YouTube"), screen && !unreadable);
        assert_eq!(
            lab.d.document_reads.load(SeqCst),
            usize::from(screen && !unreadable)
        );
        assert_eq!(lab.d.observations.load(SeqCst), 0);
        assert!(lab.screens().is_empty());
    }
}
#[tokio::test]
async fn a_different_browser_process_cannot_verify_a_launch() {
    let lab = Scenario::new(
        Device {
            switched_browser: true,
            ..Default::default()
        },
        vec![],
        screen(),
    );
    let v = lab.run("Open YouTube").await.unwrap();
    assert_eq!(v["verified"], false);
    assert!(v["answer"]
        .as_str()
        .unwrap()
        .contains("couldn’t verify the page"));
    assert_eq!(lab.launches(), 1);
}
#[tokio::test]
async fn navigation_preview_background_device_only_and_no_access_client_never_launch() {
    for mode in [Mode::DryRun, Mode::Guide, Mode::Background] {
        let lab = Scenario::steps(TestWindow::default(), vec![]);
        *lab.rt.mode.lock().unwrap() = mode;
        let v = lab.run("Open Safari").await;
        if mode == Mode::Background {
            assert!(v.is_err());
        } else {
            assert_eq!(v.unwrap()["needs_drive"], mode == Mode::DryRun);
        }
        assert_eq!(lab.launches(), 0);
    }
    let local = Prefs {
        local_only: true,
        vessel: Vessel::Local,
        voice: Speech::Text,
        embedding: false,
        workspace: false,
        ..screen()
    };
    let lab = Scenario::new(Device::default(), vec![], local);
    assert!(lab
        .run("Open YouTube")
        .await
        .unwrap_err()
        .to_string()
        .contains("Device only"));
    assert_eq!(lab.launches(), 0);
    let lab = Scenario::new(
        Device::default(),
        vec![],
        Prefs {
            screen: false,
            ..screen()
        },
    );
    assert!(lab
        .start("Open Safari", Origin::Mcp)
        .await
        .unwrap()
        .is_err());
    assert_eq!(lab.launches(), 0);
}
#[tokio::test]
async fn yolo_on_a_planned_destination_never_opens_a_card_or_repeats() {
    for origin in [Origin::Local, Origin::Voice] {
        let lab = Scenario::new(
            Device {
                unreadable: true,
                ..Default::default()
            },
            vec![AgentMove::OpenUrl {
                url: "https://www.amazon.ca/s?k=drone".into(),
                reason: String::new(),
            }],
            screen(),
        );
        lab.rt.select_mode(Mode::Yolo, false).unwrap();
        let result = tokio::time::timeout(
            Duration::from_secs(2),
            lab.start("Go to a shopping site and find a drone", origin),
        )
        .await
        .unwrap()
        .unwrap()
        .unwrap_err();
        assert_eq!(lab.launches(), 1);
        assert!(result.to_string().contains("Task unfinished"));
        assert!(lab
            .rt
            .store
            .history()
            .unwrap()
            .last()
            .is_some_and(|r| r.phase == "stopped"));
        assert!(lab.rt.card().is_none());
        assert_eq!(lab.rt.lock.state(), "idle");
    }
}

#[tokio::test]
async fn shopping_search_works_without_planning_or_screen_consent() {
    for mode in [Mode::Drive, Mode::Yolo] {
        let lab = Scenario::new(
            Device {
                unreadable: true,
                ..Default::default()
            },
            vec![],
            Prefs::default(),
        );
        lab.rt.select_mode(mode, false).unwrap();
        let v = tokio::time::timeout(
            Duration::from_secs(2),
            lab.run("go to amazon and find me a good drone on the site"),
        )
        .await
        .unwrap()
        .unwrap();
        assert_eq!(lab.launches(), 1);
        assert_eq!(v["verified"], false);
        assert!(v["destination"]
            .as_str()
            .unwrap()
            .ends_with("/s?k=drone&s=review-rank"));
        assert!(v["answer"].as_str().unwrap().contains("customer reviews"));
        assert!(v["listing"].is_null());
        assert_eq!(lab.plan.product_reads.load(SeqCst), 1);
        assert_eq!(lab.d.observations.load(SeqCst), 0);
        assert_eq!(lab.d.document_reads.load(SeqCst), 0);
        assert!(lab.screens().is_empty() && lab.rt.card().is_none());
    }
}

#[tokio::test]
async fn a_quality_search_can_suggest_one_verified_card_without_opening_a_second_page() {
    let goal = "find me a good drone on Amazon.ca";
    for origin in [Origin::Local, Origin::Voice] {
        let lab = Scenario::new(
            Device {
                unreadable: true,
                ..Default::default()
            },
            vec![],
            Prefs::default(),
        );
        *lab.plan.public_page.lock().unwrap() = Some(r#"<div data-component-type="s-search-result" data-asin="B12345QXYZ">
          <a href="/product/dp/B12345QXYZ/ref=first"><h2 aria-label="Ridge Drone">Ridge Drone</h2></a>
          <a aria-label="4.7 out of 5 stars, rating details"></a><a aria-label="250 ratings"></a></div>"#.into());
        lab.rt.select_mode(Mode::Yolo, false).unwrap();
        let result = lab.start(goal, origin).await.unwrap().unwrap();
        assert_eq!(result["listing"], "https://www.amazon.ca/dp/B12345QXYZ");
        assert_eq!(result["summary"], "Ridge Drone · 4.7/5");
        assert_eq!(lab.launches(), 1);
        assert_eq!(lab.plan.product_reads.load(SeqCst), 1);
        assert_eq!(result["listing_source"], "public_results");
        assert_eq!(result["verified"], false);
        assert_eq!(lab.d.document_reads.load(SeqCst), 0);
        assert_eq!(lab.d.observations.load(SeqCst), 0);
        assert!(lab.rt.card().is_none() && lab.screens().is_empty());
    }
    for request in [
        "search Amazon.ca for drone",
        "open https://www.amazon.ca/s?k=drone&s=review-rank",
    ] {
        let lab = Scenario::steps(Default::default(), vec![]);
        lab.rt.select_mode(Mode::Yolo, false).unwrap();
        let value = lab.run(request).await.unwrap();
        assert!(value["listing"].is_null());
        assert_eq!(lab.launches(), 1);
        assert_eq!(lab.plan.product_reads.load(SeqCst), 0);
    }
}

#[tokio::test]
async fn shopping_compares_reviews_and_opens_only_the_selected_product() {
    for (read, switched) in [(false, false), (true, false), (true, true)] {
        let lab = Scenario::new(
            Device {
                unreadable: !read,
                switched_browser: switched,
                ..Default::default()
            },
            vec![],
            screen(),
        );
        lab.rt.select_mode(Mode::Yolo, false).unwrap();
        *lab.plan.public_page.lock().unwrap()=Some([(1,8),(2,6)].into_iter().map(|(id,stars)|format!(r#"<div data-component-type="s-search-result" data-asin="B00000000{id}">
            <a href="/product/dp/B00000000{id}/ref=first"><h2 aria-label="Ridge Drone {id}">Ridge Drone {id}</h2></a>
            <a aria-label="4.{stars} out of 5 stars, rating details"></a><a aria-label="250 ratings"></a></div>"#)).collect());
        let result = lab.run("find me a new drone on amazon.ca").await.unwrap();
        assert_eq!(result["pages_checked"], 2);
        assert_eq!(result["reviews_read"], 2);
        assert!(result["answer"].as_str().unwrap().contains("steady flight"));
        assert_eq!(
            result["alternatives"][0]["url"],
            "https://www.amazon.ca/dp/B000000001"
        );
        assert_eq!(lab.launches(), if switched { 1 } else { 2 });
        if !switched {
            assert_eq!(
                result["review_destination"],
                "https://www.amazon.ca/dp/B000000002#customerReviews"
            );
            assert_eq!(result["reviews_verified"], read);
        }
        assert!(lab.rt.card().is_none());
    }
}

#[tokio::test]
#[ignore = "live Amazon Canada and Gemini, simulated unreadable browser"]
async fn live_drone_comparison_with_planner() {
    let dir = tempfile::tempdir().unwrap();
    let device = Arc::new(Device {
        unreadable: true,
        ..Default::default()
    });
    let rt = Arc::new(
        Runtime::new(
            dir.path().into(),
            device.clone(),
            Keys::load(false),
            Prefs {
                vessel: Vessel::Gemini,
                ..Prefs::default()
            },
            Arc::new(Network),
            Arc::new(|_, _| {}),
        )
        .unwrap(),
    );
    rt.select_mode(Mode::Yolo, false).unwrap();
    let result = rt
        .run(
            "fixture".into(),
            "find me a new drone on amazon.ca".into(),
            Origin::Local,
        )
        .await
        .unwrap();
    let answer = result["answer"].as_str().unwrap();
    eprintln!("Development, simulated browser: {answer}");
    assert!(result["pages_checked"].as_u64().unwrap() >= 2);
    assert!(result["reviews_read"].as_u64().unwrap() > 0);
    assert!(!answer.contains("I weighted the star rating"));
    assert!(!result["alternatives"].as_array().unwrap().is_empty());
    let compared = answer
        .rsplit_once("Compared ")
        .unwrap()
        .1
        .split_whitespace()
        .next()
        .unwrap();
    let reply = rt
        .run(
            "followup".into(),
            "How many listings did you compare? Reply only with the number.".into(),
            Origin::Local,
        )
        .await
        .unwrap();
    assert_eq!(reply["answer"].as_str().unwrap().trim(), compared);
    eprintln!("Follow-up recovered the correct listing count.");
    assert_eq!(device.document_reads.load(SeqCst), 0);
    let urls = device.destinations.lock().unwrap();
    assert_eq!(urls.len(), 2);
    assert_eq!(urls[0].0, "https://www.amazon.ca/s?k=drone&s=review-rank");
    assert_eq!(
        urls[1].0,
        format!("{}#customerReviews", result["listing"].as_str().unwrap())
    );
    assert_eq!(result["reviews_verified"], false);
    assert!(rt.card().is_none());
}

#[tokio::test]
async fn yolo_never_approves_for_connected_clients_or_opens_private_apps() {
    let lab = Scenario::steps(Default::default(), vec![]);
    lab.rt.select_mode(Mode::Yolo, false).unwrap();
    let job = lab.start("Open Safari", Origin::Mcp);
    let review = lab.review().await;
    lab.rt.respond(&review.nonce, false).unwrap();
    assert!(job.await.unwrap().is_err());
    assert_eq!(lab.launches(), 0);
    for goal in [
        "Open 1Password",
        "Open https://alice:pass@example.org/",
        "Open https://example.org/?token=12345",
    ] {
        let lab = Scenario::steps(Default::default(), vec![]);
        lab.rt.select_mode(Mode::Yolo, false).unwrap();
        assert!(lab.run(goal).await.is_err(), "{goal}");
        assert_eq!(lab.launches(), 0);
    }
}

#[tokio::test]
async fn yolo_planner_validates_the_target_and_executes_each_step_once() {
    let lab = Scenario::steps(
        TestWindow {
            external: true,
            ..Default::default()
        },
        vec![launch(), click("Send Email"), done()],
    );
    lab.rt.select_mode(Mode::Yolo, false).unwrap();
    let v = tokio::time::timeout(
        Duration::from_secs(3),
        lab.run("Open Notes then click Send Email"),
    )
    .await
    .unwrap()
    .unwrap();
    assert_eq!(v["steps"], 2);
    assert!(lab.rt.card().is_none());
    assert_eq!(lab.launches(), 1);
    assert_eq!(lab.clicks(), 1);
}

#[tokio::test]
async fn connected_client_needs_fresh_review_before_every_launch() {
    let lab = Scenario::steps(TestWindow::default(), vec![]);
    let job = lab.start("Open Safari", Origin::Mcp);
    let review = lab.review().await;
    assert_eq!(lab.launches(), 0);
    lab.rt.respond(&review.nonce, true).unwrap();
    assert_eq!(job.await.unwrap().unwrap()["verified"], true);
    assert_eq!(lab.launches(), 1);
    assert!(lab.rt.respond(&review.nonce, true).is_err());
}

#[tokio::test]
async fn planner_can_launch_then_work_only_in_the_requested_window() {
    for wrong_window in [false, true] {
        let lab = Scenario::new(
            Device {
                wrong_window,
                ..Default::default()
            },
            vec![launch(), click("Refresh Metrics"), done()],
            screen(),
        );
        let result = lab
            .run("Please open Notes then click Refresh Metrics")
            .await;
        assert_eq!(lab.launches(), 1);
        if wrong_window {
            assert!(result.unwrap_err().to_string().contains("Focus changed"));
            assert_eq!(lab.clicks(), 0);
            assert_eq!(lab.screens(), [false]);
        } else {
            let v = result.unwrap();
            assert_eq!(v["steps"], 2);
            assert_eq!(v["verified"], true);
            assert_eq!(lab.clicks(), 1);
            assert_eq!(lab.screens(), [false, true, true]);
        }
    }
}
#[tokio::test]
async fn planner_cannot_open_twice_or_send_a_second_identical_input() {
    let lab = Scenario::steps(TestWindow::default(), vec![launch(), launch()]);
    let e = lab
        .run("Open Notes then click Refresh Metrics")
        .await
        .unwrap_err();
    assert!(e.to_string().contains("twice"));
    assert_eq!(lab.launches(), 1);
    let lab = Scenario::steps(
        TestWindow {
            stale: true,
            transient: true,
            ..Default::default()
        },
        vec![click("Refresh Metrics"), click("Refresh Metrics")],
    );
    let e = lab.run(GOAL).await.unwrap_err();
    assert!(e.to_string().contains("repeating"), "{e}");
    assert_eq!(lab.clicks(), 1);
}
#[tokio::test]
async fn planner_needs_real_evidence_before_reporting_success() {
    let lab = Scenario::steps(TestWindow::default(), vec![done()]);
    assert!(lab
        .run(GOAL)
        .await
        .unwrap_err()
        .to_string()
        .contains("without taking"));
    assert_eq!(lab.clicks(), 0);
    let lab = Scenario::steps(
        TestWindow {
            stale: true,
            transient: true,
            ..Default::default()
        },
        vec![click("Refresh Metrics"), done()],
    );
    let result = lab.run(GOAL).await.unwrap();
    assert_eq!(lab.clicks(), 1);
    assert_eq!(result["verified"], false);
    assert_ne!(result["answer"], "Refreshed");
}
#[tokio::test]
async fn untrusted_or_protected_views_never_reach_the_planner() {
    let lab = Scenario::steps(
        TestWindow {
            malicious: true,
            ..Default::default()
        },
        vec![click("Refresh Metrics")],
    );
    assert!(lab.run(GOAL).await.is_err());
    assert_eq!(lab.clicks(), 0);
    assert!(lab.screens().is_empty());
    let lab = Scenario::steps(
        TestWindow {
            protected_after: true,
            ..Default::default()
        },
        vec![click("Refresh Metrics"), done()],
    );
    assert!(lab
        .run(GOAL)
        .await
        .unwrap_err()
        .to_string()
        .contains("Protected"));
    assert_eq!(lab.clicks(), 1);
    assert_eq!(lab.screens(), [true]);
}
#[tokio::test]
async fn approval_is_bound_to_the_screen_seen_by_the_planner() {
    let lab = Scenario::steps(
        TestWindow {
            external: true,
            ..Default::default()
        },
        vec![click("Send Email"), done()],
    );
    let job = lab.start("Please click Send Email", Origin::Voice);
    let review = lab.review().await;
    assert_eq!(lab.clicks(), 0);
    lab.d.window.moved.store(true, SeqCst);
    lab.rt.respond(&review.nonce, true).unwrap();
    assert!(job
        .await
        .unwrap()
        .unwrap_err()
        .to_string()
        .contains("moved"));
    assert_eq!(lab.clicks(), 0);
}
#[tokio::test]
async fn planner_wait_is_bounded_and_immediately_cancellable() {
    let lab = Scenario::steps(TestWindow::default(), vec![wait(1), wait(1), wait(1)]);
    assert!(lab
        .run(GOAL)
        .await
        .unwrap_err()
        .to_string()
        .contains("settle"));
    assert_eq!(lab.clicks(), 0);
    let lab = Scenario::steps(
        TestWindow::default(),
        vec![wait(1200), click("Refresh Metrics")],
    );
    let job = lab.start(GOAL, Origin::Local);
    for _ in 0..100 {
        if !lab.screens().is_empty() {
            break;
        }
        sleep(Duration::from_millis(5)).await;
    }
    assert_eq!(lab.screens(), [true]);
    lab.rt.stop();
    let err = tokio::time::timeout(Duration::from_millis(500), job)
        .await
        .unwrap()
        .unwrap()
        .unwrap_err();
    assert_eq!(err.to_string(), "Stopped");
    assert_eq!(lab.clicks(), 0);
    assert_eq!(lab.rt.lock.state(), "idle");
}
#[tokio::test]
async fn planner_respects_guide_and_dry_run() {
    for mode in [Mode::Guide, Mode::DryRun] {
        let lab = Scenario::steps(TestWindow::default(), vec![click("Refresh Metrics")]);
        *lab.rt.mode.lock().unwrap() = mode;
        let v = lab.run(GOAL).await.unwrap();
        assert_eq!(v["needs_drive"], mode == Mode::DryRun);
        assert_eq!(lab.clicks(), 0);
    }
}

#[tokio::test]
async fn an_open_app_is_not_proof_of_a_requested_click() {
    let lab = Scenario::steps(TestWindow::default(), vec![launch(), done(), done()]);
    let e = lab
        .run("Open Notes and click Refresh Metrics")
        .await
        .unwrap_err();
    assert!(e.to_string().contains("before completing"));
    assert_eq!(lab.launches(), 1);
    assert_eq!(lab.clicks(), 0);
}

#[tokio::test]
async fn a_transient_blank_view_cannot_authorize_another_step() {
    let lab = Scenario::new(
        Device {
            transient_blank: true,
            window: TestWindow {
                stale: true,
                ..Default::default()
            },
            ..Default::default()
        },
        vec![click("Refresh Metrics"), done()],
        screen(),
    );
    let e = lab.run(GOAL).await.unwrap_err();
    assert!(e.to_string().contains("won’t repeat"), "{e}");
    assert_eq!(lab.clicks(), 1);
    assert_eq!(lab.screens(), [true]);
}

#[tokio::test]
async fn history_survives_reopening_and_respects_clear_and_origin() {
    use reflexdesk::store::Store;
    let lab = Scenario::new(Device::default(), vec![], Prefs::default());
    let text = "go on X and find me the most viral examples of using astra 6.3 using grok";
    assert!(lab
        .run(text)
        .await
        .unwrap_err()
        .to_string()
        .contains("Read the active window"));
    assert_eq!(lab.launches(), 0);
    let dir = lab._dir.path();
    let s = Store::open(dir).unwrap();
    let saved = s.conversation().unwrap();
    assert_eq!(saved.len(), 1);
    assert_eq!(saved[0]["goal"], text);
    assert_eq!(saved[0]["error"], true);
    s.clear_conversation().unwrap();
    assert!(Store::open(dir).unwrap().conversation().unwrap().is_empty());
    lab.rt
        .run("speech".into(), "status".into(), Origin::Voice)
        .await
        .unwrap();
    assert!(s.conversation().unwrap().is_empty());
    for i in 0..32 {
        lab.rt
            .run(
                format!("q{i}"),
                format!("label contact{i}@example.com"),
                Origin::Local,
            )
            .await
            .unwrap();
    }
    let saved = s.conversation().unwrap();
    assert_eq!(saved.len(), 30);
    assert_eq!(saved[0]["id"], "q2");
    assert!(!saved[0]["goal"].as_str().unwrap().contains("example.com"));
}

#[tokio::test]
async fn planner_gets_one_chance_to_recover_an_early_finish() {
    let lab = Scenario::steps(
        TestWindow::default(),
        vec![launch(), done(), click("Refresh Metrics"), done()],
    );
    let result = lab
        .run("Open Notes and click Refresh Metrics")
        .await
        .unwrap();
    assert_eq!(result["steps"], 2);
    assert_eq!(lab.launches(), 1);
    assert_eq!(lab.clicks(), 1);
    assert_eq!(lab.rt.store.conversation().unwrap().len(), 1);
}

#[tokio::test]
async fn grok_checks_actual_control_before_opening_x_even_with_yolo() {
    for (unreadable, reason) in [(true, "Accessibility"), (false, "reconnecting")] {
        let lab = Scenario::new(
            Device {
                grok: true,
                unreadable,
                offline_monitor: !unreadable,
                ..Default::default()
            },
            vec![],
            screen(),
        );
        lab.rt.select_mode(Mode::Yolo, false).unwrap();
        let error = lab
            .run("go on X and find me the most viral examples of using astra 6.3 using grok")
            .await
            .unwrap_err()
            .to_string();
        assert!(error.contains(reason), "{error}");
        assert_eq!((lab.launches(), lab.clicks()), (0, 0));
    }
}

#[tokio::test]
async fn grok_submits_once_waits_and_inspects_three_new_posts() {
    let lab = Scenario::new(
        Device {
            grok: true,
            pending_post_frames: AtomicUsize::new(2),
            window: TestWindow {
                stale: true,
                ..Default::default()
            },
            ..Default::default()
        },
        vec![],
        screen(),
    );
    lab.rt.select_mode(Mode::Yolo, false).unwrap();
    let result = lab
        .run("go on X and find me the most viral examples of using astra 6.3 using grok")
        .await
        .unwrap();
    assert_eq!(lab.clicks(), 1);
    assert_eq!(lab.launches(), 4);
    assert_eq!(lab.d.pending_post_frames.load(SeqCst), 0);
    assert_eq!(result["rows"].as_array().unwrap().len(), 3);
    assert_eq!(result["rows"][2]["author"], "@third");
    assert!(result["answer"]
        .as_str()
        .unwrap()
        .contains("Checked 3 posts"));
    assert_eq!(lab.rt.store.conversation().unwrap().len(), 1);
    assert_eq!(lab.rt.lock.state(), "idle");
}

#[tokio::test]
async fn grok_keeps_only_verified_posts_when_the_window_changes() {
    let lab = Scenario::new(
        Device {
            grok: true,
            leave_after_first: true,
            window: TestWindow {
                stale: true,
                ..Default::default()
            },
            ..Default::default()
        },
        vec![],
        screen(),
    );
    lab.rt.select_mode(Mode::Yolo, false).unwrap();
    let result = lab
        .run("go on X and find me the most viral examples of using astra 6.3 using grok")
        .await
        .unwrap();
    assert_eq!(lab.clicks(), 1);
    assert_eq!(lab.launches(), 3);
    assert_eq!(result["rows"].as_array().unwrap().len(), 1);
    assert_eq!(result["rows"][0]["author"], "@first");
    assert!(result["answer"].as_str().unwrap().contains("Focus changed"));
    assert_eq!(lab.rt.lock.state(), "idle");
}

#[tokio::test]
#[ignore = "Uses the Google Decision 2 API with simulated Chrome pages"]
async fn live_decision_follows_the_browser_to_verified_posts() {
    let lab = Scenario::new(
        Device {
            grok: true,
            window: TestWindow {
                stale: true,
                ..Default::default()
            },
            ..Default::default()
        },
        vec![],
        Prefs {
            reflex: true,
            ..screen()
        },
    );
    *lab.rt.keys.write().unwrap() = Keys::load(false);
    lab.rt.select_mode(Mode::Yolo, false).unwrap();
    let value = lab
        .run("go on X and find me the most viral examples of using astra 6.3 using grok")
        .await
        .unwrap();
    assert_eq!(lab.clicks(), 1);
    assert_eq!(lab.launches(), 4);
    assert_eq!(value["rows"].as_array().unwrap().len(), 3);
    let mut choices = vec![];
    for r in lab.rt.store.history().unwrap() {
        if let Some(p) = r.pick.filter(|p| p.model == "gemini-decision-2") {
            println!("{} {:.0} ms", p.choice, r.clocks.decision);
            choices.push(p.choice);
        }
    }
    assert_eq!(
        choices,
        ["ask_grok", "wait", "inspect", "inspect", "inspect", "compare"]
    );
    assert!(lab.rt.store.today().unwrap().0 > 0);
}

#[cfg(unix)]
#[tokio::test]
async fn codex_thread_uses_one_persistent_read_only_turn_without_desktop_grants() {
    use std::os::unix::fs::PermissionsExt;
    use std::{fs, process::Command};
    if std::env::var_os("HOVER_THREAD_FIXTURE").is_none() {
        let tmp = tempfile::tempdir().unwrap();
        let bin = tmp.path().join(".local/bin");
        fs::create_dir_all(&bin).unwrap();
        let fake = bin.join("codex");
        fs::write(
            &fake,
            r#"#!/bin/sh
set -eu
if [ "$1" = login ]; then
    echo 'Logged in using ChatGPT' >&2
    exit 0
fi
test "$1" = exec
printf '%s\n' "$@" > "$HOME/arguments"
cat >> "$HOME/questions"
echo '{"type":"thread.started","thread_id":"0199a213-81c0-7800-8aa1-bbab2a035a53"}'
echo '{"type":"turn.started"}'
echo '{"type":"item.completed","item":{"type":"agent_message","text":"Searching"}}'
echo '{"type":"item.completed","item":{"type":"agent_message","text":"Confirmed comparison"}}'
echo '{"type":"turn.completed"}'
"#,
        )
        .unwrap();
        fs::set_permissions(&fake, fs::Permissions::from_mode(0o700)).unwrap();
        let rc = Command::new(std::env::current_exe().unwrap())
            .env("HOME", tmp.path())
            .env("XDG_DATA_HOME", tmp.path().join("data"))
            .env("HOVER_THREAD_FIXTURE", "1")
            .args([
                "codex_thread_uses_one_persistent_read_only_turn_without_desktop_grants",
                "--nocapture",
            ])
            .status()
            .unwrap();
        assert!(rc.success());
        let args = fs::read_to_string(tmp.path().join("arguments")).unwrap();
        assert!(
            args.contains("read-only")
                && args.contains("--json")
                && args.contains("web_search=\"live\"")
        );
        assert!(!args.contains("--ephemeral") && !args.contains("webcam"));
        assert_eq!(
            fs::read_to_string(tmp.path().join("questions")).unwrap(),
            "find me a new webcam better than instalink"
        );
        return;
    }
    let dir = reflexdesk::settings::data_dir();
    assert!(dir.starts_with(std::env::var_os("HOME").unwrap()));
    fs::create_dir_all(dir.join("accounts/codex/profile-lab")).unwrap();
    assert_eq!(
        reflexdesk::providers::executable("codex").unwrap(),
        std::path::PathBuf::from(std::env::var_os("HOME").unwrap()).join(".local/bin/codex")
    );
    let lab = Scenario::new(
        Device {
            unreadable: true,
            offline_monitor: true,
            ..Default::default()
        },
        vec![],
        Prefs {
            codex_profile: "lab".into(),
            screen: false,
            ..Default::default()
        },
    );
    lab.rt.select_mode(Mode::Yolo, false).unwrap();
    let res = lab
        .run(
            "create a new thread in codex and ask it to find me a new webcam better than instalink",
        )
        .await
        .unwrap();
    assert_eq!(res["answer"], "Confirmed comparison");
    assert_eq!((lab.launches(), lab.clicks()), (0, 0));
    assert!(lab.screens().is_empty());
}

#[tokio::test]
async fn workflows_learn_tool_order_suggest_save_and_supply_live_goals_to_the_planner() {
    let goal = "Open Notes and click Refresh Metrics";
    let lab = Scenario::steps(
        TestWindow::default(),
        vec![launch(), click("Refresh Metrics"), done()],
    );
    let run = |goal: &str| {
        lab.rt.run(
            uuid::Uuid::new_v4().to_string(),
            goal.to_owned(),
            Origin::Local,
        )
    };

    let first = run(goal).await.unwrap();
    assert_eq!(first["verified"], true);
    assert!(first["workflow_suggestion"].is_null());
    lab.d.window.writes.store(0, SeqCst);
    lab.plan.screens.lock().unwrap().clear();
    lab.plan
        .queue
        .lock()
        .unwrap()
        .extend([launch(), click("Refresh Metrics"), done()]);
    let second = run(goal).await.unwrap();
    assert!(second["workflow_suggestion"].is_string());
    assert!(lab.rt.store.workflows().unwrap().is_empty());

    assert_eq!(
        run("Remember how you did that as Metrics refresh")
            .await
            .unwrap()["workflow_saved"],
        "Metrics refresh"
    );
    let saved = reflexdesk::store::Store::open(lab._dir.path())
        .unwrap()
        .workflows()
        .unwrap();
    assert_eq!(
        saved[0]
            .steps
            .iter()
            .map(|step| step.tool.as_str())
            .collect::<Vec<_>>(),
        ["open_app", "click"]
    );
    assert_eq!(
        run("List saved workflows").await.unwrap()["workflows"][0],
        "Metrics refresh"
    );

    lab.rt.clear_chat();
    lab.d.window.writes.store(0, SeqCst);
    lab.plan.screens.lock().unwrap().clear();
    lab.plan.prior.lock().unwrap().clear();
    lab.plan
        .queue
        .lock()
        .unwrap()
        .extend([launch(), click("Refresh Metrics"), done()]);
    let current = "Please open Notes and click Refresh Metrics";
    let result = run(current).await.unwrap();
    assert_eq!(result["verified"], true);
    assert_eq!(result["workflow"], "Metrics refresh");
    {
        let prior = lab.plan.prior.lock().unwrap();
        assert_eq!(prior[0].0, current);
        assert!(prior[0].1.prior_turns.is_empty());
        let route = lab.plan.routing.lock().unwrap();
        for planning in [&prior[0].1, route.last().unwrap()] {
            let hint = planning.saved_workflow.as_ref().unwrap();
            assert_eq!(hint.name, "Metrics refresh");
            assert_eq!(hint.steps[1].tool, "click");
            assert_eq!(hint.steps[1].check, "Control changed");
        }
    }

    lab.d.window.writes.store(0, SeqCst);
    lab.plan.screens.lock().unwrap().clear();
    lab.plan.prior.lock().unwrap().clear();
    lab.plan
        .queue
        .lock()
        .unwrap()
        .extend([launch(), click("Refresh Metrics"), done()]);
    let current = "Open Notes and click Refresh Metrics.";
    let named = run(&format!(r#"Use workflow "metrics refresh" for {current}"#))
        .await
        .unwrap();
    assert_eq!(named["workflow"], "Metrics refresh");
    assert_eq!(lab.plan.prior.lock().unwrap()[0].0, current);

    lab.plan.screens.lock().unwrap().clear();
    lab.plan.prior.lock().unwrap().clear();
    lab.plan
        .queue
        .lock()
        .unwrap()
        .push_back(AgentMove::Clarify {
            question: "Which calendar?".into(),
        });
    let different = run("Find the current appointment on my calendar")
        .await
        .unwrap();
    assert!(different["workflow"].is_null());
    assert!(lab.plan.prior.lock().unwrap()[0].1.saved_workflow.is_none());
    assert!(lab
        .plan
        .routing
        .lock()
        .unwrap()
        .last()
        .unwrap()
        .saved_workflow
        .is_none());
}

#[tokio::test]
async fn exact_label_planner_receives_saved_workflow_context() {
    use reflexdesk::workflow::{Workflow, WorkflowStep};

    // Quotes make this use the constrained label planner instead of the
    // parser for a literal click list. Stop at the planner boundary.
    let goal = r#"Click "Refresh Metrics" then select Continue"#;
    let lab = Scenario::steps(TestWindow::default(), vec![]);
    lab.rt
        .store
        .save_workflow(&Workflow {
            name: "Metric controls".into(),
            request: goal.into(),
            steps: vec![WorkflowStep::new(
                "click",
                "Select the current metrics button",
                "Check the updated view",
            )],
            follow_up: vec![],
        })
        .unwrap();
    assert!(lab
        .run(goal)
        .await
        .unwrap_err()
        .to_string()
        .contains("Exact-label planner received Metric controls"));
    assert_eq!(lab.clicks(), 0);
}

#[tokio::test]
async fn saved_browser_workflow_resolves_fresh_links_and_keeps_follow_up_in_scope() {
    let source = "https://forum.example/feed";
    let new_links = [
        "https://forum.example/thread/winter",
        "https://forum.example/thread/summer",
    ];
    let page = |base, a, b| {
        Scenario::new(
            Device {
                browser_fixture: Some((
                    base,
                    vec![
                        BrowserLink {
                            pinned: true,
                            ..browser_link(base, "Featured", 1, true)
                        },
                        browser_link(a, "First topic", 2, true),
                        browser_link(b, "Second topic", 3, true),
                    ],
                )),
                ..Default::default()
            },
            vec![],
            screen(),
        )
    };
    let first = page(
        "https://directory.example/feed",
        "https://directory.example/thread/a",
        "https://directory.example/thread/b",
    );
    *first.rt.mode.lock().unwrap() = Mode::Yolo;
    let goal = "Open every unpinned post on this feed in a new tab";
    let run = |goal: &str| {
        first.rt.run(
            uuid::Uuid::new_v4().to_string(),
            goal.to_owned(),
            Origin::Local,
        )
    };
    assert_eq!(run(goal).await.unwrap()["opened"], 2);
    assert_eq!(run("Close them").await.unwrap()["closed"], 2);
    run("Save this workflow as Unpinned posts").await.unwrap();
    let saved = first.rt.store.workflows().unwrap().pop().unwrap();
    assert_eq!(saved.follow_up[0].tool, "close_browser_tabs");
    assert!(!serde_json::to_string(&saved)
        .unwrap()
        .contains("directory.example"));

    let second = page(source, new_links[0], new_links[1]);
    *second.rt.mode.lock().unwrap() = Mode::Yolo;
    second.rt.store.save_workflow(&saved).unwrap();
    let run = |goal: &str| {
        second.rt.run(
            uuid::Uuid::new_v4().to_string(),
            goal.to_owned(),
            Origin::Local,
        )
    };
    assert!(run(r#"Use workflow "Unpinned posts" for Close them."#)
        .await
        .is_err());
    assert!(second.d.closed_tabs.lock().unwrap().is_empty());
    let result = run("Open up each non-pinned post in my feed in new tabs")
        .await
        .unwrap();
    assert_eq!(result["workflow"], "Unpinned posts");
    assert_eq!(result["opened"], 2);
    assert_eq!(
        second
            .d
            .destinations
            .lock()
            .unwrap()
            .iter()
            .map(|v| v.0.as_str())
            .collect::<Vec<_>>(),
        new_links
    );
    assert!(second.d.closed_tabs.lock().unwrap().is_empty());
    second.d.extra_tabs.lock().unwrap().push(99);
    assert_eq!(run("Close them").await.unwrap()["closed"], 2);
    assert_eq!(
        second.d.browser_page(false).unwrap().unwrap().tab_ids,
        [1, 99]
    );
}
