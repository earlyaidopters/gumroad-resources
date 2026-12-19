//! Real desktop control against a safe fixture window, on an isolated profile.
//! macOS only. It needs the same permissions as the app (Accessibility and
//! Input Monitoring for whatever launches it), a Google key for the Decision 2
//! case and any configured execution model for the other.
//!
//!   clang -fobjc-arc -framework Cocoa scripts/fixture-window.m -o /tmp/hover-fixture
//!   HOVER_DATA_DIR=/tmp/hover-native cargo run --example native_check -- /tmp/hover-fixture
//!
//! Runs four checks against the fixture window:
//! 1. Click with Decision 2 choosing the target.
//! 2. Click with Decision 2 turned off (main model chooses).
//! 3. Click through a separate-process click-through overlay at layer > 25
//!    (simulating a screen recorder's capture frame).
//! 4. Refusal under a separate-process opaque overlay at layer > 25 covering
//!    the target button (must send zero clicks).
#[cfg(not(target_os = "macos"))]
fn main() {
    eprintln!("This check drives a macOS fixture window.");
}

// The native adapter runs some checks on the main thread, as the app's own
// event loop allows. So the main thread runs that loop here and the check
// itself runs beside it.
#[cfg(target_os = "macos")]
fn main() {
    extern "C" {
        fn CFRunLoopRun();
    }
    std::thread::spawn(|| {
        let code = match tokio::runtime::Runtime::new()
            .expect("runtime")
            .block_on(check())
        {
            Ok(()) => 0,
            Err(error) => {
                eprintln!("{error:#}");
                1
            }
        };
        std::process::exit(code);
    });
    unsafe { CFRunLoopRun() }
}

#[cfg(target_os = "macos")]
async fn check() -> anyhow::Result<()> {
    use anyhow::{ensure, Context};
    use reflexdesk::{
        engine::{Network, Runtime},
        model::{Mode, Origin},
        platform::{DesktopDriver, Native},
        settings::{isolated_dir, Keys, Prefs, Vessel},
    };
    use serde_json::{json, Value};
    use std::{
        io::{BufRead, BufReader},
        process::{Child, Command, Stdio},
        sync::{mpsc, Arc},
        time::Duration,
    };

    let fixture = std::env::args().nth(1).context("Pass the fixture path")?;
    let dir = isolated_dir().context("Set HOVER_DATA_DIR to an empty folder")?;
    let mut child = Command::new(&fixture)
        .stdout(Stdio::piped())
        .spawn()
        .context("Could not start the fixture")?;
    let (seen, clicks) = mpsc::channel::<String>();
    let out = child.stdout.take().context("No fixture output")?;
    std::thread::spawn(move || {
        for line in BufReader::new(out).lines().map_while(Result::ok) {
            let _ = seen.send(line);
        }
    });
    eprintln!("waiting for the fixture window");
    let ready = clicks.recv_timeout(Duration::from_secs(10))?;
    let ready_json: Value = serde_json::from_str(&ready).context("Bad fixture ready JSON")?;
    ensure!(ready_json["ready"] == true, "The fixture did not start");
    let frame: [f64; 4] = [
        ready_json["frame"][0].as_f64().unwrap_or(100.0),
        ready_json["frame"][1].as_f64().unwrap_or(100.0),
        ready_json["frame"][2].as_f64().unwrap_or(730.0),
        ready_json["frame"][3].as_f64().unwrap_or(220.0),
    ];
    tokio::time::sleep(Duration::from_millis(700)).await;

    let spawn_overlay = |mode: &str| -> anyhow::Result<Child> {
        let mut ov = Command::new(&fixture)
            .args([
                format!("--overlay={mode}"),
                format!("{:.1}", frame[0]),
                format!("{:.1}", frame[1]),
                format!("{:.1}", frame[2]),
                format!("{:.1}", frame[3]),
            ])
            .stdout(Stdio::piped())
            .spawn()
            .context("Could not start overlay fixture")?;
        let mut line = String::new();
        let mut reader = BufReader::new(ov.stdout.take().context("No overlay stdout")?);
        reader.read_line(&mut line)?;
        ensure!(
            line.contains("overlay_ready"),
            "Overlay did not report ready: {line}"
        );
        Ok(ov)
    };

    let keys = Keys::load(false);
    let mut report = Vec::new();
    for (name, reflex, overlay, goal, button, expect_click) in [
        (
            "decision_2_on",
            true,
            None,
            "Click Refresh",
            "Refresh",
            true,
        ),
        (
            "decision_2_off",
            false,
            None,
            "Click Export",
            "Export",
            true,
        ),
        (
            "overlay_passthrough",
            true,
            Some("passthrough"),
            "Click Archive",
            "Archive",
            true,
        ),
        (
            "overlay_opaque",
            true,
            Some("opaque"),
            "Click Preview",
            "Preview",
            false,
        ),
    ] {
        if reflex && !keys.present("google") {
            report.push(json!({"case":name,"skipped":"no Google API key"}));
            continue;
        }
        let mut overlay_child = if let Some(mode) = overlay {
            let child = spawn_overlay(mode)?;
            tokio::time::sleep(Duration::from_millis(450)).await;
            Some(child)
        } else {
            None
        };
        let prefs = Prefs {
            screen: true,
            reflex,
            vessel: if keys.present("google") {
                Vessel::Gemini
            } else {
                Vessel::Local
            },
            ..Default::default()
        };
        let device = Arc::new(Native);
        let rt = Arc::new(Runtime::new(
            dir.join(name),
            device.clone(),
            keys.clone(),
            prefs,
            Arc::new(Network),
            Arc::new(|_, _| {}),
        )?);
        let _ = device.monitor(rt.lock.clone());
        tokio::time::sleep(Duration::from_millis(400)).await;
        let permissions = device.permissions();
        // Yolo skips the review card so the check can run unattended. Every
        // other guard still applies.
        *rt.mode.lock().unwrap() = Mode::Yolo;
        let started = std::time::Instant::now();
        eprintln!("{name}: permissions {permissions:?}, sending {goal:?}");
        // A bounded wait: a hung model call must not leave the check running.
        let outcome = match tokio::time::timeout(
            Duration::from_secs(40),
            rt.run(name.into(), goal.into(), Origin::Local),
        )
        .await
        {
            Ok(outcome) => outcome,
            Err(_) => {
                rt.stop();
                Err(anyhow::anyhow!("no result within 40 s"))
            }
        };
        eprintln!("{name}: finished");
        let took = started.elapsed().as_millis();
        let clicked = clicks
            .recv_timeout(Duration::from_millis(1200))
            .unwrap_or_default();
        if let Some(mut ov) = overlay_child.take() {
            let _ = ov.kill();
            let _ = ov.wait();
        }
        let saw_button = clicked.contains(button);
        let passed = if expect_click {
            saw_button
        } else {
            !saw_button && clicked.is_empty()
        };
        report.push(json!({
            "case": name,
            "overlay": overlay,
            "request": goal,
            "expect_click": expect_click,
            "fixture_saw": clicked,
            "right_button": saw_button,
            "passed": passed,
            "ms_total": took,
            "permissions": permissions,
            "result": match &outcome {
                Ok(v) => json!({"message": v["message"], "via": v["via"], "route": v["route"], "trace": v["trace"]}),
                Err(e) => json!({"error": e.to_string()}),
            },
        }));
        tokio::time::sleep(Duration::from_millis(500)).await;
    }
    let _ = child.kill();
    let _ = child.wait();
    println!("{}", serde_json::to_string_pretty(&json!(report))?);
    Ok(())
}
