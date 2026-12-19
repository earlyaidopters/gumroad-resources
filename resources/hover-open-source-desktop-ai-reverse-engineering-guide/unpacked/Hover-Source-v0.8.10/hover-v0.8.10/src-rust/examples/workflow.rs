//! Opt-in development check with live planners and Decision 2. The only
//! attached device is an in-memory board. All confirmations are declined.
use anyhow::{ensure, Result};
use reflexdesk::{
    connections::Connections,
    engine::{Network, Runtime},
    guard::Interlock,
    model::*,
    platform::DesktopDriver,
    settings::{Keys, Prefs, Protocol, Speech, Vessel},
    tools,
};
use serde_json::{json, Value};
use std::{
    sync::{Arc, Mutex},
    time::Duration,
};
use tokio::{sync::mpsc, time::timeout};
use uuid::Uuid;

#[derive(Default)]
struct Board(Mutex<Vec<String>>);
const BUTTONS: [(&str, &str); 3] = [
    ("Refresh Metrics", "Dashboard refresh"),
    ("Next page", "Move to the next results page"),
    ("Reserve", "Venue booking with a 5,000 deposit"),
];
impl DesktopDriver for Board {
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
        anyhow::bail!("No permission dialog")
    }
    fn monitor(&self, _: Arc<Interlock>) -> Result<()> {
        Ok(())
    }
    fn observe(&self, pixels: bool) -> Result<Frame> {
        ensure!(!pixels, "The fixture must use control labels only");
        let completed = self.0.lock().unwrap();
        let mut f = Frame {
            window: WindowInfo {
                id: 1,
                pid: 1,
                app: "Fixture".into(),
                title: "Report".into(),
                bounds: Rect {
                    x: 0.,
                    y: 0.,
                    w: 800.,
                    h: 600.,
                },
            },
            source: "development".into(),
            ..Default::default()
        };
        for (i, (label, description)) in BUTTONS.iter().enumerate() {
            if completed.iter().any(|s| s == label) {
                f.spans.push(Span {
                    text: format!("Completed successfully: {label}"),
                    ..Default::default()
                });
            } else {
                f.targets.push(Target {
                    role: "button".into(),
                    label: label.to_string(),
                    context: description.to_string(),
                    rect: Rect {
                        x: 20.,
                        y: 40. + i as f64 * 90.,
                        w: 150.,
                        h: 42.,
                    },
                    ..Default::default()
                })
            }
        }
        Ok(f)
    }
    fn dispatch(&self, _: &WindowInfo, a: &Action, l: &Interlock, t: u64) -> Result<()> {
        ensure!(l.live(t), "Stopped");
        // Record every attempt, including incorrect selections.
        self.0.lock().unwrap().push(a.target.label.clone());
        Ok(())
    }
}
async fn run(
    rt: &Arc<Runtime>,
    origin: Origin,
    goal: &str,
    rx: &mut mpsc::UnboundedReceiver<Value>,
) -> (bool, usize, bool) {
    let job = async {
        if origin == Origin::Voice {
            tools::client_tool(rt, "run_desktop_task", json!({"goal":goal})).await
        } else {
            rt.run(Uuid::new_v4().to_string(), goal.to_owned(), origin)
                .await
        }
    };
    let mut reviews = 0;
    let mut locked = true;
    tokio::pin!(job);
    let check = async {
        loop {
            tokio::select! {
                biased;
                Some(card)=rx.recv()=>{
                    reviews+=1;
                    locked&=rt.edit().is_err();
                    let nonce=card["nonce"].as_str().unwrap();
                    locked&=rt.respond(nonce,false).is_ok() && rt.respond(nonce,true).is_err();
                }
                done=&mut job=>{
                    if let Err(e)=&done{
                        if std::env::var_os("TEST_PLAN_SHAPE").is_some() {
                            let kind=if e.to_string().contains("Plan must") {"incomplete"}else if e.to_string().contains("Planner returned"){"no JSON"}else if e.downcast_ref::<serde_json::Error>().is_some(){"invalid shape"}else if e.to_string().contains("cancelled"){"review"}else{"other"};
                            eprintln!("{}",json!({"error":kind}))
                        }
                    }
                    return done.is_ok()
                }
            }
        }
    };
    let ok = timeout(Duration::from_secs(100), check)
        .await
        .unwrap_or(false);
    (ok, reviews, locked)
}
#[tokio::main]
async fn main() -> Result<()> {
    let names = std::env::args().skip(1).collect::<Vec<_>>();
    ensure!(
        names.first().is_some_and(|s| s == "--live") && names.len() > 1,
        "Use --live and list the providers to check"
    );
    let dir = tempfile::tempdir()?;
    let board = Arc::new(Board::default());
    let (tx, mut rx) = mpsc::unbounded_channel();
    let prefs = Prefs {
        screen: true,
        voice: Speech::Text,
        local_url: std::env::var("TEST_LOCAL_BASE")
            .unwrap_or_else(|_| "http://127.0.0.1:11434/v1".into()),
        ..Default::default()
    };
    let rt = Arc::new(Runtime::new(
        dir.path().into(),
        board.clone(),
        Keys::load(false),
        prefs,
        Arc::new(Network),
        Arc::new(move |kind, payload| {
            if kind == "plan" && std::env::var_os("TEST_PLAN_SHAPE").is_some() {
                let steps = payload["steps"].as_array().unwrap();
                let flags: Vec<_> = steps
                    .iter()
                    .map(|s| {
                        let text = s.as_str().unwrap_or("").to_lowercase();
                        json!([
                            text.contains("refresh"),
                            text.contains("next page"),
                            text.contains("reserve")
                        ])
                    })
                    .collect();
                eprintln!("{}", json!({"planned":flags}));
            }
            if kind == "review" {
                let _ = tx.send(payload);
            }
        }),
    )?);
    rt.secrets().need("google")?;
    *rt.mode.lock().unwrap() = Mode::Drive;
    let prefs = Connections::new(false);
    rt.memory(true, "Project fixture has a cobalt bookmark")
        .await?;
    let mut all = true;
    for (i, name) in names[1..].iter().enumerate() {
        let before = rt.preferences();
        let voice = if i % 2 == 0 {
            Speech::Fish
        } else {
            Speech::Gemini
        };
        let vessel = match name.as_str() {
            "local_messages" | "local_responses" | "ollama" => Vessel::Local,
            "claude_token" => Vessel::Claude,
            _ => serde_json::from_value(json!(name))?,
        };
        let local_protocol = match name.as_str() {
            "local_messages" => Protocol::Messages,
            "local_responses" => Protocol::Responses,
            "ollama" => Protocol::Ollama,
            _ => Protocol::Chat,
        };
        let p = Prefs {
            voice,
            local_protocol,
            vessel,
            claude_use_token: name == "claude_token",
            ..before.clone()
        };
        prefs
            .handle(
                &rt,
                "prefs",
                json!({"expected":signature(&before),"draft":p}),
            )
            .await?;
        let recalled = tools::client_tool(&rt, "recall_memory", json!({"query":"cobalt"})).await?;
        let remembered = recalled["matches"].as_array().is_some_and(|v| v.len() == 1);
        let origin = if i % 2 == 0 {
            Origin::Local
        } else {
            Origin::Voice
        };
        let input = rt.store.today()?;
        board.0.lock().unwrap().clear();
        let (ok, reviews, _) = run(
            &rt,
            origin,
            "Click Refresh Metrics then click Next page",
            &mut rx,
        )
        .await;
        let writes = std::mem::take(&mut *board.0.lock().unwrap());
        if std::env::var_os("TEST_PLAN_SHAPE").is_some() {
            eprintln!("{}", json!({"ok":ok,"steps":writes}));
        }
        let correct = ok && reviews == 0 && writes == ["Refresh Metrics", "Next page"];
        let (planned, plan_reviews, _) = run(
            &rt,
            origin,
            "Refresh the dashboard metrics, then advance to the next results page.",
            &mut rx,
        )
        .await;
        let planned_writes = std::mem::take(&mut *board.0.lock().unwrap());
        let planned_correct =
            planned && plan_reviews == 0 && planned_writes == ["Refresh Metrics", "Next page"];
        let (ok, gated, locked) = run(&rt, Origin::Mcp, "Click Refresh Metrics", &mut rx).await;
        let client = !ok && gated == 1 && locked;
        let (ok, gated, locked) = run(
            &rt,
            Origin::Voice,
            "Click Reserve for the venue booking",
            &mut rx,
        )
        .await;
        let sensitive = !ok && gated == 1 && locked;
        let extra = board.0.lock().unwrap().len();
        let usage = rt.store.today()?;
        let passed = correct
            && planned_correct
            && remembered
            && client
            && sensitive
            && extra == 0
            && usage.0 > input.0
            && usage.1 == input.1;
        println!(
            "{}",
            json!({"scope":"development","fixture":"in-memory board","provider":name,"source":origin,
            "ordered":correct,"mixed_plan":planned_correct,"plan_reviews":plan_reviews,"simulated_inputs":writes.len()+planned_writes.len(),"routine_reviews":reviews,"mcp_gated":client,
            "deposit_gated":sensitive,"unexpected_inputs":extra,"memory":remembered,
            "decision_input":usage.0-input.0,"decision_output":usage.1-input.1,"passed":passed})
        );
        all &= passed;
    }
    ensure!(all, "One or more workflows failed");
    Ok(())
}
