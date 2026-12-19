//! Measures Decision 2 latency and cost with the same five-question request
//! Hover sends before a click, on synthetic screens. Needs GOOGLE_API_KEY
//! (environment or ~/.env). Reads no screen and sends no input.
//!
//! cargo run --release --example decision_bench -- [--n 40] [--json]
//!
//! Numbers are wall-clock time around the HTTPS request from this machine on a
//! warm connection, so they include your network. The first call is reported
//! separately as the cold case.
use anyhow::{Context, Result};
use reflexdesk::{
    decision,
    model::*,
    settings::{http, Keys},
};
use serde_json::{json, Value};

const LABELS: [&str; 40] = [
    "Save",
    "Cancel",
    "Open",
    "Close",
    "New Tab",
    "Back",
    "Forward",
    "Reload",
    "Share",
    "Export",
    "Import",
    "Settings",
    "Help",
    "Search",
    "Sign in",
    "Add to cart",
    "Delete",
    "Rename",
    "Duplicate",
    "Download",
    "Upload",
    "Next",
    "Previous",
    "Submit",
    "Edit",
    "View",
    "Insert",
    "Format",
    "Tools",
    "Window",
    "Bold",
    "Italic",
    "Underline",
    "Align left",
    "Align right",
    "Zoom in",
    "Zoom out",
    "Print",
    "Undo",
    "Redo",
];

fn frame(targets: usize) -> Result<Frame> {
    let mut frame = Frame {
        window: WindowInfo {
            id: 7,
            pid: 70,
            app: "TextEdit".into(),
            title: "Untitled".into(),
            bounds: Rect {
                x: 0.,
                y: 0.,
                w: 1440.,
                h: 900.,
            },
        },
        source: "fixture".into(),
        ..Default::default()
    };
    for i in 0..targets {
        let round = i / LABELS.len();
        frame.targets.push(Target {
            label: if round == 0 {
                LABELS[i].to_owned()
            } else {
                format!("{} {}", LABELS[i % LABELS.len()], round + 1)
            },
            role: if i % 3 == 0 { "link" } else { "button" }.into(),
            context: format!("toolbar group {}", i % 5),
            rect: Rect {
                x: 20. + (i % 12) as f64 * 110.,
                y: 40. + (i / 12) as f64 * 40.,
                w: 96.,
                h: 28.,
            },
            ..Default::default()
        });
    }
    frame.spans.push(Span {
        text: "Quarterly notes. Draft agenda for Monday.".into(),
        rect: Rect {
            x: 20.,
            y: 700.,
            w: 800.,
            h: 22.,
        },
    });
    frame.index()?;
    Ok(frame)
}

fn stats(mut ms: Vec<f64>) -> Value {
    ms.sort_by(f64::total_cmp);
    let at = |q: f64| ms[((ms.len() - 1) as f64 * q).round() as usize];
    let round = |v: f64| (v * 10.).round() / 10.;
    json!({"n":ms.len(),"p50_ms":round(at(0.5)),"p95_ms":round(at(0.95)),"min_ms":round(ms[0]),"max_ms":round(ms[ms.len()-1])})
}

#[tokio::main]
async fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let n = args
        .iter()
        .position(|a| a == "--n")
        .and_then(|i| args.get(i + 1))
        .and_then(|v| v.parse::<usize>().ok())
        .unwrap_or(40)
        .clamp(5, 200);
    let client = http();
    let keys = Keys::load(false);
    keys.need("google")
        .context("Set GOOGLE_API_KEY to run this benchmark")?;
    let mut report = serde_json::Map::new();
    let mut cold = None;
    for (name, targets) in [("pick_40_targets", 40usize), ("pick_160_targets", 160)] {
        let f = frame(targets)?;
        let mut ms = Vec::new();
        let (mut tokens, mut right) = (0u64, 0usize);
        for i in 0..n + 3 {
            let want = &f.targets[(i * 7) % f.targets.len()];
            let step = Step::new(format!("Click {}", want.label));
            let start = std::time::Instant::now();
            let raw =
                decision::send(&client, &keys, "target", decision::build(&f, &step, None)?).await?;
            let took = start.elapsed().as_secs_f64() * 1000.;
            if cold.is_none() {
                cold = Some(took);
            }
            // The first three calls warm the connection and are not counted.
            if i < 3 {
                continue;
            }
            let pick = decision::parse(&f, &raw)?;
            tokens += pick.usage.input;
            right += usize::from(pick.choice == want.id);
            ms.push(took);
        }
        let mut row = stats(ms);
        let mean = tokens as f64 / n as f64;
        row["input_tokens_mean"] = json!(mean.round());
        row["usd_per_call"] = json!((mean * decision::PRICE * 1e7).round() / 1e7);
        row["right_target"] = json!(format!("{right}/{n}"));
        report.insert(name.into(), row);
    }
    let out = json!({
        "model": decision::MODEL,
        "request": "five questions in one call, text only, as sent before a click",
        "method": "sequential calls on one warm connection, wall clock around the request, first three calls per shape discarded",
        "cold_first_call_ms": cold.map(|v| v.round()),
        "shapes": report,
    });
    println!("{}", serde_json::to_string_pretty(&out)?);
    Ok(())
}
