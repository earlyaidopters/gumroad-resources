//! Scores the frozen routing set against the side-effect-free route
//! preview. No model, screen or input is used.
//!
//! cargo run --example routing_eval -- tests/fixtures/routing-dev-set.json [--min 0.90] [--json]
use reflexdesk::{
    decision,
    engine::{
        preview::{preview, Context, Preview},
        understand,
    },
    model::Lane,
    settings::{http, Keys},
    workflow::PlanningContext,
};
use serde_json::{json, Value};

/// With `--decision`, a request no local rule matched is classified by the
/// real Decision 2 intent question, exactly as the app does, and judged by
/// where that leads. Needs GOOGLE_API_KEY. About $0.00003 per request.
async fn classified(
    client: &reqwest::Client,
    keys: &Keys,
    text: &str,
    context: Context,
) -> Option<Preview> {
    let request = decision::intent_request(text, &PlanningContext::default());
    let reply = decision::send(client, keys, "intent", request).await.ok()?;
    let (intent, confidence, plan, _) = decision::intent_answer(&reply).ok()?;
    let understood = understand(&intent, confidence, plan, text);
    if let Some(canonical) = understood.canonical {
        let mut seen = preview(&canonical, context);
        seen.detail = format!("{} [{intent} {confidence:.2}]", seen.detail);
        return Some(seen);
    }
    let route = match understood.lane? {
        (Lane::DesktopReflex, true) => "lane.desktop.plan",
        (Lane::DesktopReflex, false) => "lane.desktop.click",
        (Lane::FirecrawlResearch, _) => "research.web",
        (Lane::DirectToolWorkspace, _) => "studio.generate_image",
        (Lane::CodingAgentHandoff, _) => "lane.code",
        (Lane::VoiceAnswerOnly, _) => "lane.answer",
    };
    Some(Preview {
        route,
        detail: format!("[{intent} {confidence:.2}]"),
        deterministic: false,
        reads_screen: preview(text, context).reads_screen,
    })
}

#[tokio::main]
async fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let path = args
        .iter()
        .find(|a| !a.starts_with("--"))
        .map(String::as_str)
        .unwrap_or("tests/fixtures/routing-dev-set.json");
    let min = args
        .iter()
        .position(|a| a == "--min")
        .and_then(|i| args.get(i + 1))
        .and_then(|v| v.parse::<f64>().ok());
    let as_json = args.iter().any(|a| a == "--json");
    let with_decision = args.iter().any(|a| a == "--decision");
    let client = http();
    let keys = Keys::load(false);
    if with_decision && !keys.present("google") {
        eprintln!("Set GOOGLE_API_KEY to use --decision");
        std::process::exit(2);
    }
    let doc: Value = serde_json::from_str(&std::fs::read_to_string(path).expect("set file"))
        .expect("valid JSON");
    let mut rows = Vec::new();
    let (mut pass, mut hard, mut model) = (0usize, 0usize, 0usize);
    let mut by_origin = std::collections::BTreeMap::<String, (usize, usize)>::new();
    let items = doc["items"].as_array().expect("items");
    for item in items {
        let text = item["utterance"].as_str().unwrap();
        let voice = item["origin"] == "voice";
        let context = Context {
            pending_batch: item["pending_batch"] == true,
            voice,
            fish_voice: true,
        };
        let mut seen = preview(text, context);
        let lane_bound = seen.route.starts_with("lane.") && seen.route != "lane.desktop.click";
        if with_decision && lane_bound {
            if let Some(better) = classified(&client, &keys, text, context).await {
                // The classifier may name a specific local procedure. It only
                // chooses the lane when no local rule did.
                let procedure = !better.route.starts_with("lane.");
                let conversation = better.detail.contains("[conversation 0.9")
                    || better.detail.contains("[conversation 1.0");
                if procedure || seen.route == "lane.model" {
                    seen = Preview {
                        reads_screen: better.reads_screen && !conversation,
                        ..better
                    };
                } else if conversation {
                    seen.reads_screen = false;
                }
            }
        }
        // A request left to a model is judged by the lane used without Decision 2.
        let effective = if seen.route == "lane.model" {
            model += 1;
            seen.detail
                .rsplit(": ")
                .next()
                .unwrap_or_default()
                .to_owned()
        } else {
            seen.route.to_owned()
        };
        let list = |key: &str| -> Vec<String> {
            item[key]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(|v| v.as_str().map(str::to_owned))
                .collect()
        };
        let mut why = Vec::new();
        if !list("accept").contains(&effective) {
            why.push(format!("route {effective}"));
        }
        if list("reject").contains(&effective) {
            hard += 1;
            why.push("forbidden route".into());
        }
        let detail = seen.detail.to_lowercase();
        if let Some(want) = item["detail_contains"].as_str() {
            if !detail.contains(&want.to_lowercase()) {
                why.push(format!("detail lacks {want:?}"));
            }
        }
        if let Some(bad) = item["detail_not_contains"].as_str() {
            if detail.contains(&bad.to_lowercase()) {
                why.push(format!("detail has {bad:?}"));
            }
        }
        if let Some(bad) = item["detail_not_prefix"].as_str() {
            if detail.starts_with(&bad.to_lowercase()) {
                why.push(format!("detail starts {bad:?}"));
            }
        }
        if item["no_screen"] == true && seen.reads_screen {
            why.push("reads the screen".into());
        }
        let ok = why.is_empty();
        pass += usize::from(ok);
        let slot = by_origin
            .entry(item["origin"].as_str().unwrap_or("typed").to_owned())
            .or_default();
        slot.0 += usize::from(ok);
        slot.1 += 1;
        rows.push(
            json!({"id":item["id"],"ok":ok,"route":seen.route,"effective":effective,
            "detail":seen.detail,"reads_screen":seen.reads_screen,"why":why,"utterance":text}),
        );
    }
    let score = pass as f64 / items.len() as f64;
    let summary = json!({"judged":if with_decision {"local rules, then Decision 2 intent"} else {"local rules only"},"total":items.len(),"pass":pass,"score":(score*1000.).round()/1000.,
        "forbidden_routes":hard,"left_to_model":model,
        "by_origin":by_origin.iter().map(|(k,(p,n))|(k.clone(),json!({"pass":p,"total":n}))).collect::<serde_json::Map<_,_>>()});
    if as_json {
        println!("{}", json!({"summary":summary,"rows":rows}));
    } else {
        for row in &rows {
            if row["ok"] != true {
                println!(
                    "MISS {} {:<26} {}  [{}]",
                    row["id"].as_str().unwrap(),
                    row["effective"].as_str().unwrap(),
                    row["utterance"].as_str().unwrap(),
                    row["why"]
                        .as_array()
                        .unwrap()
                        .iter()
                        .filter_map(|v| v.as_str())
                        .collect::<Vec<_>>()
                        .join("; ")
                );
            }
        }
        println!("{summary}");
    }
    if min.is_some_and(|floor| score < floor) {
        std::process::exit(1);
    }
}
