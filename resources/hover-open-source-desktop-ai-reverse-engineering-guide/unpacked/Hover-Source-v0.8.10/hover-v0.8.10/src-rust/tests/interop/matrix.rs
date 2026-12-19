// Exercise the real runtime, settings store, gate, approval lifecycle and
// feedback loop. Only the decision service and the desktop driver are fixtures.
use super::{Lab, TestWindow};
use reflexdesk::{
    connections::Connections,
    model::{signature, Mode, Origin},
    settings::{self, Prefs, Speech, Vessel},
};
use serde_json::json;
use std::{
    sync::{atomic::Ordering::SeqCst, Arc},
    time::Duration,
};

const MODELS: [Vessel; 8] = [
    Vessel::Codex,
    Vessel::Claude,
    Vessel::Anthropic,
    Vessel::Gemini,
    Vessel::Carbon,
    Vessel::Local,
    Vessel::Compatible,
    Vessel::Openai,
];
const AUDIO: [Speech; 5] = [
    Speech::Text,
    Speech::Fish,
    Speech::Gemini,
    Speech::Duplex,
    Speech::Gemini4,
];
const MODES: [Mode; 4] = [Mode::DryRun, Mode::Guide, Mode::Background, Mode::Drive];
const SOURCES: [Origin; 3] = [Origin::Local, Origin::Voice, Origin::Mcp];

#[derive(Debug, Copy, Clone, PartialEq)]
enum Fixture {
    Routine,
    Review,
    Block,
}

async fn run_matrix(fixture: Fixture) {
    let lab = Lab::new(
        TestWindow {
            external: fixture == Fixture::Review,
            malicious: fixture == Fixture::Block,
            ..Default::default()
        },
        0,
        false,
    );
    let c = Connections::new(false);
    let mut runs = 0;
    let mut dispatches = 0;
    let mut reviews = 0;
    let mut previews = 0;
    let mut rejected = 0;
    let mut called = 0;
    for vessel in MODELS {
        for voice in AUDIO {
            for reflex in [true, false] {
                let before = lab.rt.preferences();
                let p = Prefs {
                    vessel,
                    voice,
                    reflex,
                    ..before.clone()
                };
                c.handle(
                    &lab.rt,
                    "prefs",
                    json!({"draft":p,"expected":signature(before)}),
                )
                .await
                .unwrap();
                assert_eq!(settings::load_prefs(&lab.rt.dir, &lab.rt.secrets()), p);
                assert_eq!(lab.rt.preferences(), p);
                for mode in MODES {
                    for origin in SOURCES {
                        runs += 1;
                        let goal = if fixture == Fixture::Review {
                            "Click the requested button for the 5,000 deposit"
                        } else {
                            "Click Refresh Metrics"
                        };
                        lab.d.writes.store(0, SeqCst);
                        *lab.rt.mode.lock().unwrap() = mode;
                        let rt = lab.rt.clone();
                        let task = tokio::spawn(async move {
                            rt.run(format!("case-{runs}"), goal.to_string(), origin)
                                .await
                        });
                        if mode == Mode::Drive
                            && fixture != Fixture::Block
                            && (fixture == Fixture::Review || origin == Origin::Mcp)
                        {
                            let card = lab.pending().await;
                            assert_eq!(lab.count(), 0);
                            assert_eq!(card.req_id, format!("case-{runs}"));
                            assert!(lab.rt.edit().is_err());
                            assert!(c
                                .handle(
                                    &lab.rt,
                                    "prefs",
                                    json!({"draft":p,"expected":signature(&p)})
                                )
                                .await
                                .is_err());
                            lab.rt.respond(&card.nonce, false).unwrap();
                            assert!(lab.rt.respond(&card.nonce, true).is_err());
                            reviews += 1;
                        }
                        let res = tokio::time::timeout(Duration::from_secs(3), task)
                            .await
                            .expect("Unexpected review or hung action")
                            .unwrap();
                        let should_dispatch = fixture == Fixture::Routine
                            && mode == Mode::Drive
                            && origin != Origin::Mcp;
                        if mode == Mode::Background || fixture == Fixture::Block {
                            assert!(res.is_err());
                            rejected += 1;
                        } else {
                            called += 1;
                            if mode != Mode::Drive {
                                assert!(res.unwrap()["proposed"].is_string());
                                previews += 1;
                            } else if should_dispatch {
                                assert_eq!(res.unwrap()["steps"], 1);
                                dispatches += 1;
                            } else {
                                assert!(res.is_err())
                            }
                        }
                        assert_eq!(
                            lab.count(),
                            usize::from(should_dispatch),
                            "{fixture:?} {mode:?} {origin:?} {vessel:?} {voice:?} reflex={reflex}"
                        );
                        assert_eq!(lab.rt.lock.state(), "idle");
                        assert!(lab.rt.card().is_none());
                        assert!(lab.rt.edit().is_ok());
                    }
                }
            }
        }
    }
    assert_eq!(lab.b.calls.load(SeqCst), called);
    assert_eq!(runs, 960);
    let totals = (dispatches, reviews, previews, rejected);
    assert_eq!(
        totals,
        match fixture {
            Fixture::Routine => (160, 80, 480, 240),
            Fixture::Review => (0, 240, 480, 240),
            Fixture::Block => (0, 0, 0, 960),
        }
    );
    println!("Development fixture {fixture:?} runs={runs} dispatches={dispatches} gated={reviews} previews={previews} rejected={rejected}");
}
#[tokio::test]
async fn routine_controls_across_960_configurations() {
    run_matrix(Fixture::Routine).await
}
#[tokio::test]
async fn sensitive_controls_across_960_configurations() {
    run_matrix(Fixture::Review).await
}
#[tokio::test]
async fn untrusted_content_across_960_configurations() {
    run_matrix(Fixture::Block).await
}

#[tokio::test(flavor = "multi_thread", worker_threads = 4)]
async fn only_one_of_64_concurrent_drafts_can_commit_and_the_rest_stay_stale() {
    let lab = Lab::new(TestWindow::default(), 0, false);
    let c = Arc::new(Connections::new(false));
    let draft = lab.rt.preferences();
    let barrier = Arc::new(tokio::sync::Barrier::new(64));
    let mut set = tokio::task::JoinSet::new();
    for i in 0..64 {
        let (ref_ctrl, rt, release) = (c.clone(), lab.rt.clone(), barrier.clone());
        let next = Prefs {
            vessel: MODELS[i % 8],
            display_name: format!("Desk {i}"),
            ..draft.clone()
        };
        let data = json!({"draft":next,"expected":signature(&draft)});
        set.spawn(async move {
            release.wait().await;
            let res = ref_ctrl.handle(&rt, "prefs", data).await;
            (next, res.is_ok())
        });
    }
    let mut saved = vec![];
    while let Some(item) = set.join_next().await {
        let (value, ok) = item.unwrap();
        if ok {
            saved.push(value)
        }
    }
    assert_eq!(saved.len(), 1);
    assert_eq!(lab.rt.preferences(), saved[0]);
    assert_eq!(
        settings::load_prefs(&lab.rt.dir, &lab.rt.secrets()),
        saved[0]
    );
    assert!(c
        .handle(
            &lab.rt,
            "prefs",
            json!({"draft":draft,"expected":signature(&draft)})
        )
        .await
        .is_err());
    let edit = lab.rt.edit().unwrap();
    assert!(lab.start(Origin::Local).await.unwrap().is_err());
    assert!(c
        .handle(&lab.rt, "list_models", json!({"draft":draft}))
        .await
        .is_err());
    drop(edit);
    assert_eq!(lab.count(), 0);
}
