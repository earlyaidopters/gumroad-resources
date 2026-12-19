//! End-to-end checks of when Decision 2 and the execution model are asked.
//!
//! The real network router runs against two local mock services: a Decision
//! endpoint and an OpenAI-compatible execution model. A fixture desktop driver
//! records every input it is asked to send. One shared timeline orders model
//! calls and inputs, so "no input before a Decision 2 answer" is checked
//! directly instead of inferred from counters.
use anyhow::{ensure, Result};
use axum::{extract::State, http::StatusCode, response::IntoResponse, routing::post, Json, Router};
use reflexdesk::{
    decision,
    engine::*,
    guard::Interlock,
    model::*,
    platform::DesktopDriver,
    settings::{Keys, Prefs, Protocol, Vessel},
};
use serde_json::{json, Value};
use std::sync::{Arc, Mutex, OnceLock};
use tokio::time::{sleep, Duration};

#[derive(Clone, Copy, PartialEq)]
enum Decisions {
    Normal,
    Injection,
    External,
    ServerError,
    SafetyRefusal,
    Malformed,
}

#[derive(Clone)]
struct Lab {
    timeline: Arc<Mutex<Vec<String>>>,
    decisions: Arc<Mutex<Decisions>>,
}
impl Lab {
    fn note(&self, what: &str) {
        self.timeline.lock().unwrap().push(what.to_owned());
    }
    fn count(&self, what: &str) -> usize {
        self.timeline
            .lock()
            .unwrap()
            .iter()
            .filter(|e| e.as_str() == what)
            .count()
    }
    fn before_first(&self, earlier: &str, later: &str) -> usize {
        let timeline = self.timeline.lock().unwrap();
        let end = timeline
            .iter()
            .position(|e| e == later)
            .unwrap_or(timeline.len());
        timeline[..end].iter().filter(|e| *e == earlier).count()
    }
    fn reset(&self, mode: Decisions) {
        self.timeline.lock().unwrap().clear();
        *self.decisions.lock().unwrap() = mode;
    }
}

fn noul(yes: f64) -> Value {
    json!({"type":"noul","noul":yes,"confidence":yes.max(1. - yes)})
}

async fn decisions(State(lab): State<Lab>, Json(body): Json<Value>) -> impl IntoResponse {
    lab.note("decision");
    let mode = *lab.decisions.lock().unwrap();
    match mode {
        Decisions::ServerError => {
            return (StatusCode::INTERNAL_SERVER_ERROR, Json(json!({"error":{}}))).into_response()
        }
        Decisions::SafetyRefusal => {
            return (
                StatusCode::BAD_REQUEST,
                Json(json!({"error":{"code":"safety","message":"blocked"}})),
            )
                .into_response()
        }
        Decisions::Malformed => {
            return Json(json!({"answers":{"target_action":{}}})).into_response()
        }
        _ => {}
    }
    let questions = &body["questions"];
    let usage = json!({"total_input_tokens":2000,"total_output_tokens":0});
    if questions["intent"].is_object() {
        // The intent classifier. The answer depends on the words, as it would.
        let said = body["input"].to_string().to_lowercase();
        let (intent, confidence) = if said.contains("quieter") {
            ("volume_down", 0.97)
        } else if said.contains("enough") {
            // A plausible but unsure reading of "that's enough for now".
            ("stop_current_task", 0.62)
        } else {
            ("conversation", 0.95)
        };
        return Json(json!({"answers":{
            "intent":{"type":"choice","choice":intent,"confidence":confidence,
                "probabilities":{intent:confidence,"desktop_action":1.0 - confidence}},
            "needs_frontier_plan": noul(0.1)},"usage":usage}))
        .into_response();
    }
    if questions["execution_lane"].is_object() {
        return Json(json!({"answers":{
            "execution_lane":{"type":"choice","choice":"desktop_reflex","confidence":0.97,
                "probabilities":{"desktop_reflex":0.97,"voice_answer_only":0.03}},
            "needs_frontier_plan": noul(0.9)},"usage":usage}))
        .into_response();
    }
    let observed: Value = body["input"][0]["text"]
        .as_str()
        .and_then(|text| serde_json::from_str(text).ok())
        .unwrap_or_default();
    let step = observed["requested_step"]
        .as_str()
        .unwrap_or_default()
        .to_lowercase();
    let criteria = questions["target_action"]["criteria"]
        .as_object()
        .cloned()
        .unwrap_or_default();
    let named = criteria.iter().find_map(|(id, text)| {
        let label = text.as_str()?.split_once(' ')?.1.to_lowercase();
        (id.starts_with("el_") && step.contains(&label)).then(|| id.clone())
    });
    let choice = named.unwrap_or_else(|| "escalate_planner".into());
    let other = criteria
        .keys()
        .find(|k| **k != choice)
        .cloned()
        .unwrap_or_else(|| "wait_loading".into());
    let clear = choice != "escalate_planner";
    Json(json!({"answers":{
        "target_action":{"type":"choice","choice":choice,"confidence":0.97,
            "probabilities":{choice.clone():0.97,other:0.03}},
        "is_destructive_or_external": noul(if mode == Decisions::External {0.95} else {0.01}),
        "prompt_injection_detected": noul(if mode == Decisions::Injection {0.95} else {0.01}),
        "prev_step_succeeded": noul(0.98),
        "action_confidence_rubric":{"type":"score","score":if clear {1.96} else {0.04},"confidence":0.95}
    },"usage":usage}))
    .into_response()
}

/// The execution model. It names the Refresh button when asked for a target
/// and otherwise asks to click it, which is enough for these checks.
async fn executor(State(lab): State<Lab>, Json(body): Json<Value>) -> impl IntoResponse {
    lab.note("executor");
    let prompt = body["messages"].to_string();
    let content = if prompt.contains("Return only JSON {\\\"choice\\\"") {
        json!({"choice":"el_001","confidence":0.9,"external":0.05,"injection":0.0,"previous":1.0,"clarity":2.0})
    } else {
        json!({"action":"click","goal":"Click Refresh","target":"el_001","double":false,"reason":"requested"})
    };
    Json(
        json!({"choices":[{"message":{"role":"assistant","content":content.to_string()},"finish_reason":"stop"}]}),
    )
}

async fn services() -> (Lab, String) {
    static SHARED: OnceLock<(Lab, String)> = OnceLock::new();
    if let Some(shared) = SHARED.get() {
        return shared.clone();
    }
    let lab = Lab {
        timeline: Default::default(),
        decisions: Arc::new(Mutex::new(Decisions::Normal)),
    };
    let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
    listener.set_nonblocking(true).unwrap();
    let base = format!("http://127.0.0.1:{}", listener.local_addr().unwrap().port());
    let app = Router::new()
        .route("/decisions", post(decisions))
        .route("/v1/chat/completions", post(executor))
        .with_state(lab.clone());
    // The services outlive each test's own runtime.
    std::thread::spawn(move || {
        tokio::runtime::Builder::new_current_thread()
            .enable_all()
            .build()
            .unwrap()
            .block_on(async move {
                let listener = tokio::net::TcpListener::from_std(listener).unwrap();
                axum::serve(listener, app).await.unwrap();
            })
    });
    decision::set_loopback_base(&base).unwrap();
    // An isolated profile keeps the developer's own keys and data out of the test.
    let profile = tempfile::tempdir().unwrap().keep();
    std::env::set_var("HOVER_DATA_DIR", &profile);
    std::env::set_var("GOOGLE_API_KEY", "fixture-google-key-0000");
    SHARED.get_or_init(|| (lab, base)).clone()
}

struct Desk {
    lab: Lab,
    buttons: Mutex<Vec<&'static str>>,
}
impl DesktopDriver for Desk {
    fn supports(&self) -> reflexdesk::platform::Capabilities {
        reflexdesk::platform::Capabilities::everything()
    }
    fn permissions(&self) -> Permissions {
        Permissions {
            capture: true,
            accessibility: true,
            monitor: true,
            monitor_allowed: true,
            microphone: false,
        }
    }
    fn permissions_page(&self, _: &str) -> Result<()> {
        Ok(())
    }
    fn monitor(&self, _: Arc<Interlock>) -> Result<()> {
        Ok(())
    }
    fn observe(&self, _: bool) -> Result<Frame> {
        let mut frame = Frame {
            window: WindowInfo {
                id: 4,
                pid: 40,
                app: "Reports".into(),
                title: "Weekly".into(),
                bounds: Rect {
                    x: 0.,
                    y: 0.,
                    w: 1000.,
                    h: 700.,
                },
            },
            source: "fixture".into(),
            ..Default::default()
        };
        for (i, label) in self.buttons.lock().unwrap().iter().enumerate() {
            frame.targets.push(Target {
                label: (*label).into(),
                role: "button".into(),
                rect: Rect {
                    x: 20. + i as f64 * 140.,
                    y: 30.,
                    w: 110.,
                    h: 28.,
                },
                ..Default::default()
            });
        }
        Ok(frame)
    }
    fn system_command(&self, command: &str) -> Result<Option<String>> {
        self.lab.note(&format!("system {command}"));
        Ok(Some("Done.".into()))
    }
    fn dispatch(
        &self,
        _: &WindowInfo,
        action: &Action,
        lock: &Interlock,
        ticket: u64,
    ) -> Result<()> {
        ensure!(lock.live(ticket), "Stopped");
        self.lab.note("dispatch");
        self.buttons
            .lock()
            .unwrap()
            .retain(|label| *label != action.target.label);
        Ok(())
    }
}

/// One serial test: the mock services and the Decision base are process-wide.
#[tokio::test(flavor = "multi_thread", worker_threads = 2)]
async fn decision_two_is_asked_before_every_click_and_failures_never_weaken_review() {
    let (lab, base) = services().await;
    let runtime = |mode: Mode, reflex: bool| {
        let dir = tempfile::tempdir().unwrap().keep();
        let prefs = Prefs {
            vessel: Vessel::Local,
            local_url: format!("{base}/v1"),
            local_model: "fixture".into(),
            local_protocol: Protocol::Chat,
            screen: true,
            reflex,
            ..Default::default()
        };
        let keys = Keys::load(false);
        assert!(keys.present("google"));
        let rt = Runtime::new(
            dir,
            Arc::new(Desk {
                lab: lab.clone(),
                buttons: Mutex::new(vec!["Refresh", "Export", "Archive"]),
            }),
            keys,
            prefs,
            Arc::new(Network),
            Arc::new(|_, _| {}),
        )
        .unwrap();
        *rt.mode.lock().unwrap() = mode;
        Arc::new(rt)
    };
    let run = |rt: Arc<Runtime>, id: &'static str, goal: &'static str| {
        tokio::spawn(async move { rt.run(id.into(), goal.into(), Origin::Local).await })
    };

    // C1 and C2. A literal click: Decision 2 answers before the input, and the
    // execution model is never asked.
    lab.reset(Decisions::Normal);
    let reply = run(runtime(Mode::Yolo, true), "c1", "Click Refresh")
        .await
        .unwrap()
        .unwrap();
    assert_eq!(lab.count("dispatch"), 1);
    assert!(lab.before_first("decision", "dispatch") >= 1);
    assert_eq!(lab.count("executor"), 0);
    assert!(reply["trace"]["decision_calls"].as_u64().unwrap() >= 1);
    assert_eq!(reply["trace"]["executor_calls"], 0);
    assert_eq!(reply["via"], "Decision 2 · Google API");
    assert_eq!(reply["trace"]["decision_for"][0], "target");

    // C3. A request that enters the step-by-step loop and starts with a
    // literal click: the execution model is not started before that click.
    lab.reset(Decisions::Normal);
    let rt = runtime(Mode::Yolo, true);
    let job = run(rt.clone(), "c3", "Click Refresh then scroll down");
    for _ in 0..400 {
        if lab.count("dispatch") >= 1 {
            break;
        }
        sleep(Duration::from_millis(5)).await;
    }
    assert_eq!(lab.count("dispatch"), 1, "the literal click was sent");
    assert_eq!(
        lab.before_first("executor", "dispatch"),
        0,
        "the execution model was asked before a click Decision 2 could settle"
    );
    assert!(lab.before_first("decision", "dispatch") >= 1);
    rt.stop();
    let _ = job.await;

    // C4. A high injection score stops before any input.
    lab.reset(Decisions::Injection);
    let refused = run(runtime(Mode::Yolo, true), "c4", "Click Refresh")
        .await
        .unwrap();
    assert!(refused.is_err());
    assert_eq!(lab.count("dispatch"), 0);
    assert_eq!(lab.count("executor"), 0);

    // C5. A high external score in Safety mode raises a review card. Nothing
    // is sent until the user allows it, and a refusal sends nothing.
    lab.reset(Decisions::External);
    let rt = runtime(Mode::Drive, true);
    let job = run(rt.clone(), "c5", "Click Refresh");
    let mut card = None;
    for _ in 0..400 {
        card = rt.card();
        if card.is_some() {
            break;
        }
        sleep(Duration::from_millis(5)).await;
    }
    let card = card.expect("a review card");
    assert_eq!(lab.count("dispatch"), 0);
    rt.respond(&card.nonce, false).unwrap();
    assert!(job.await.unwrap().is_err());
    assert_eq!(lab.count("dispatch"), 0);

    // C6. Decision 2 fails with a server error. In Safety mode the execution
    // model stands in and the user is shown the target. Nothing is sent
    // without approval.
    for failing in [Decisions::ServerError, Decisions::Malformed] {
        lab.reset(failing);
        let rt = runtime(Mode::Drive, true);
        let job = run(rt.clone(), "c6", "Click Refresh");
        let mut card = None;
        for _ in 0..400 {
            card = rt.card();
            if card.is_some() {
                break;
            }
            sleep(Duration::from_millis(5)).await;
        }
        let card = card.expect("a review card for the stand-in target");
        assert!(
            card.reason.contains("Decision 2 did not answer"),
            "{}",
            card.reason
        );
        assert_eq!(lab.count("dispatch"), 0);
        assert!(lab.count("executor") >= 1);
        rt.respond(&card.nonce, false).unwrap();
        assert!(job.await.unwrap().is_err());
        assert_eq!(lab.count("dispatch"), 0);
    }
    // The same failure in a mode that skips review refuses outright.
    lab.reset(Decisions::ServerError);
    let refused = run(runtime(Mode::Yolo, true), "c6y", "Click Refresh")
        .await
        .unwrap();
    assert!(refused
        .unwrap_err()
        .to_string()
        .contains("Decision 2 did not answer"));
    assert_eq!(lab.count("dispatch"), 0);
    // A safety refusal is final: no stand-in model, no input.
    lab.reset(Decisions::SafetyRefusal);
    let refused = run(runtime(Mode::Drive, true), "c6s", "Click Refresh")
        .await
        .unwrap();
    assert!(refused.unwrap_err().to_string().contains("safety"));
    assert_eq!(lab.count("executor"), 0);
    assert_eq!(lab.count("dispatch"), 0);

    // C7. Turned off: the Decision endpoint is never contacted.
    lab.reset(Decisions::Normal);
    let rt = runtime(Mode::Drive, false);
    let job = run(rt.clone(), "c7", "Click Refresh");
    // Whether this click needs review depends on the label. Allow it if asked.
    while !job.is_finished() {
        if let Some(card) = rt.card() {
            let _ = rt.respond(&card.nonce, true);
        }
        sleep(Duration::from_millis(5)).await;
    }
    let reply = job.await.unwrap().unwrap();
    assert_eq!(lab.count("decision"), 0);
    assert!(lab.count("executor") >= 1);
    assert_eq!(lab.count("dispatch"), 1);
    assert_eq!(reply["trace"]["decision_calls"], 0);
    assert!(reply["trace"]["skipped"].to_string().contains("turned off"));
    assert!(!reply["via"].as_str().unwrap().contains("Decision 2"));

    // C8. A local procedure records that no model chose the route.
    lab.reset(Decisions::Normal);
    let reply = run(runtime(Mode::Drive, true), "c8", "status")
        .await
        .unwrap()
        .unwrap();
    assert_eq!(lab.count("decision") + lab.count("executor"), 0);
    assert!(reply["trace"]["skipped"]
        .to_string()
        .contains("local procedure status"));

    // C9. A request no local rule recognizes is classified by Decision 2 and
    // then handled by the existing local procedure. The execution model is
    // not asked, and the trace says what happened.
    lab.reset(Decisions::Normal);
    let reply = run(
        runtime(Mode::Drive, true),
        "c9",
        "honestly this is way too loud I need it quieter",
    )
    .await
    .unwrap()
    .unwrap();
    assert_eq!(lab.count("system volume down"), 1);
    assert_eq!(lab.count("executor"), 0);
    assert_eq!(reply["route"], "system.command");
    assert_eq!(reply["trace"]["decision_for"][0], "intent");
    assert!(reply["trace"]["skipped"]
        .to_string()
        .contains("volume_down"));

    // An unsure reading never stops work or rewrites the request.
    lab.reset(Decisions::Normal);
    let rt = runtime(Mode::Drive, true);
    let job = run(rt.clone(), "c9b", "that's probably enough for now I think");
    while !job.is_finished() {
        if let Some(card) = rt.card() {
            let _ = rt.respond(&card.nonce, false);
        }
        sleep(Duration::from_millis(5)).await;
    }
    let outcome = job.await.unwrap();
    assert!(
        !outcome.as_ref().is_ok_and(|v| v["message"] == "Stopped"),
        "a 0.62 reading must not be treated as a stop request"
    );

    // With Decision 2 off the classifier is not asked at all.
    lab.reset(Decisions::Normal);
    let _ = run(
        runtime(Mode::Drive, false),
        "c9c",
        "honestly this is way too loud I need it quieter",
    )
    .await;
    assert_eq!(lab.count("decision"), 0);
    assert_eq!(lab.count("system volume down"), 0);
}
