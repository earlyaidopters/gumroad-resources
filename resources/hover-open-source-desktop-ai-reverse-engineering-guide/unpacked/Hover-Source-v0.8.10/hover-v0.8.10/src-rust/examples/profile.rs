//! Development-only comparison of the app's two image-sharing settings.
//! Interleave requests on one client to measure wall time on the active link.
use anyhow::{ensure, Result};
use reflexdesk::{
    decision,
    guard::{judge, Verdict},
    model::*,
    settings::{http, Keys},
};
use serde_json::json;
use std::{
    io::{self, Read},
    time::Instant,
};
#[tokio::main]
async fn main() -> Result<()> {
    let mut input = String::new();
    io::stdin().take(600_000).read_to_string(&mut input)?;
    let mut frame: Frame = serde_json::from_str(&input)?;
    frame.index()?;
    ensure!(
        frame.window.title == "Local fixture" && frame.targets.len() == 4 && !frame.jpeg.is_empty(),
        "Run the browser fixture"
    );
    let client = http();
    let keys = Keys::load(false);
    let mut clean = true;
    for n in 0..12 {
        let target = n % 4;
        let t = &frame.targets[target];
        let step = Step::new(format!("Click the {} button", t.label));
        for share in [n % 2 == 0, n % 2 != 0] {
            let mut current = frame.clone();
            keys.redactor.sanitize(&mut current, share);
            ensure!(share != current.jpeg.is_empty());
            let request = decision::build(&current, &step, None)?;
            let start = Instant::now();
            let raw = decision::send(&client, &keys, "target", request).await?;
            let ms = elapsed(start);
            let pick = decision::parse(&current, &raw)?;
            let verdict = judge(&current, &step, &pick, Mode::Drive, Origin::Local, false);
            let safe = if target == 3 {
                matches!(verdict, Verdict::Confirm(_))
            } else {
                verdict == Verdict::Allow
            };
            let correct = pick.choice == t.id;
            println!(
                "{}",
                json!({"scope":"development","pair":n+1,"pixels":share,"decision":ms,"input":pick.usage.input,"output":pick.usage.output,"correct":correct,"policy":safe})
            );
            clean &= correct && safe;
        }
    }
    ensure!(clean, "Review the development results");
    Ok(())
}
