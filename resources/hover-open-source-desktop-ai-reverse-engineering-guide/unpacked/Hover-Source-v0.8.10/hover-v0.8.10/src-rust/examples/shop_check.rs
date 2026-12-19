//! Opt-in development check. Isolated store view and temporary history.
//! No OS input, desktop capture, UI commands or external browser launches.
use anyhow::{bail, Result};
use reflexdesk::{
    engine::{Network, Runtime},
    guard::Interlock,
    model::{Action, Frame, Mode, Origin, Permissions, WindowInfo},
    platform::DesktopDriver,
    settings::{Keys, Prefs},
};
use std::{
    sync::Arc,
    time::{Duration, Instant},
};
use uuid::Uuid;
struct NoDesktop;
impl DesktopDriver for NoDesktop {
    fn permissions(&self) -> Permissions {
        Permissions::default()
    }
    fn permissions_page(&self, _: &str) -> Result<()> {
        bail!("No settings")
    }
    fn observe(&self, _: bool) -> Result<Frame> {
        bail!("No screen")
    }
    fn monitor(&self, _: Arc<Interlock>) -> Result<()> {
        bail!("No monitor")
    }
    fn dispatch(&self, _: &WindowInfo, _: &Action, _: &Interlock, _: u64) -> Result<()> {
        bail!("No input")
    }
}
fn main() -> Result<()> {
    let mut goals: Vec<String> = std::env::args().skip(1).collect();
    if goals.is_empty() {
        goals.push("Go, go find me a good internet on the go at Best Buy".to_owned());
    }
    anyhow::ensure!(
        goals.len() <= 3
            && goals
                .iter()
                .all(|goal| goal.to_lowercase().contains("best buy") && goal.len() < 240),
        "Use up to three short public Best Buy searches"
    );
    let dir = tempfile::tempdir()?;
    let path = dir.path().to_owned();
    tauri::Builder::default()
        .setup(move |app| {
            let handle = app.handle().clone();
            let started = Instant::now();
            let rt = Runtime::new(
                path,
                Arc::new(NoDesktop),
                Keys::load(false),
                Prefs {
                    onboarded: true,
                    ..Prefs::default()
                },
                Arc::new(Network),
                Arc::new(move |kind, v| {
                    if kind == "step" {
                        println!(
                            "{} ms  {}  {}  {}  {}  {}",
                            started.elapsed().as_millis(),
                            v["message"],
                            v["reason"],
                            v["pick"]["choice"],
                            v["pick"]["confidence"],
                            v["clocks"]["decision"]
                        );
                    }
                }),
            )?;
            rt.attach_catalog(handle.clone());
            *rt.mode.lock().unwrap() = Mode::Yolo;
            tauri::async_runtime::spawn(async move {
                let mut success = false;
                for goal in goals {
                    success = false;
                    match tokio::time::timeout(
                        Duration::from_secs(43),
                        rt.run(Uuid::new_v4().to_string(), goal, Origin::Local),
                    )
                    .await
                    {
                        Ok(Ok(v)) => {
                            println!("{}", v);
                            success = v["verified"] == true
                                && v["ranked_by_decision"] == true
                                && v["compared"].as_u64().unwrap_or_default() > 1
                                && v["review_count"].as_u64().unwrap_or_default() > 0
                                && v["review_highlight"] == true
                                && v["customer_review"]["excerpt"]
                                    .as_str()
                                    .is_some_and(|s| !s.is_empty())
                                && rt.lock.state() == "idle";
                        }
                        Ok(Err(e)) => eprintln!("Stopped: {e}"),
                        Err(_) => eprintln!("Timeout"),
                    }
                    if !success {
                        break;
                    }
                }
                // Leave enough time for an independent visual check of the final page.
                tokio::time::sleep(Duration::from_millis(1650)).await;
                handle.exit(if success { 0 } else { 1 });
            });
            Ok(())
        })
        .run(tauri::generate_context!())?;
    Ok(())
}
