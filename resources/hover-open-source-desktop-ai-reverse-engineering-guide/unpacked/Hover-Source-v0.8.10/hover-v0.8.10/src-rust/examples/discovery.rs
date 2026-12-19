//! Opt-in live development smoke test, with a disposable local profile.
use anyhow::{ensure, Result};
use reflexdesk::{
    engine::{Network, Runtime},
    model::{Mode, Origin},
    platform::Native,
    settings::{Keys, Prefs},
    store::Store,
};
use std::sync::Arc;
#[tokio::main]
async fn main() -> Result<()> {
    if std::env::args().nth(1).as_deref() == Some("--decision") {
        use reflexdesk::{decision, settings};
        let http = settings::http();
        let k = Keys::load(false);
        for (empty, streaming, links, checked, want) in [
            (true, false, 0, 0, "ask_grok"),
            (false, true, 1, 0, "wait"),
            (false, false, 3, 0, "inspect"),
            (false, false, 3, 1, "inspect"),
            (false, false, 3, 2, "inspect"),
            (false, false, 3, 3, "compare"),
        ] {
            let start = std::time::Instant::now();
            let body = decision::x_progress(
                "Use Grok to find viral Astra 6.3 posts on X",
                empty,
                streaming,
                links,
                checked,
                3,
            );
            let (key, prob, u) = decision::progress_answer(
                &decision::send(&http, &k, "research progress", body).await?,
            )?;
            println!(
                "{key} {prob:.2} · {} input tokens · {} ms",
                u.input,
                start.elapsed().as_millis()
            );
            ensure!(key == want, "Expected {want}");
        }
        return Ok(());
    }
    let (goal, x) = match std::env::args().nth(1).as_deref() {
        Some("--web") => (
            "Research https://docs.firecrawl.dev and explain what Firecrawl does in one sentence.",
            false,
        ),
        Some("--search") => (
            "Search the web for Firecrawl open source GitHub. Give me three sources.",
            false,
        ),
        Some("--posts")=>("Rank the viral X posts about Astra 6.3 in this Grok reply. Check the links in separate tabs.",true),
        Some("--browser") => (
            "go on X and find me the most viral examples of using astra 6.3 using grok",
            true,
        ),
        _ => anyhow::bail!("Select --web, --search, --posts or --browser"),
    };
    let start = std::time::Instant::now();
    let tmp = tempfile::tempdir()?;
    let rt = Runtime::new(
        tmp.path().into(),
        Arc::new(Native),
        Keys::load(false),
        Prefs {
            screen: x,
            ..Default::default()
        },
        Arc::new(Network),
        Arc::new(move |kind, data| {
            if kind == "step" {
                println!(
                    "{} ms {} {} {}",
                    start.elapsed().as_millis(),
                    data["message"],
                    data["reason"],
                    data["clocks"]["decision"]
                )
            }
        }),
    )?;
    if x {
        rt.device.monitor(rt.lock.clone())?;
    }
    rt.select_mode(if x { Mode::Yolo } else { Mode::Background }, false)?;
    let v = tokio::select! {
        value=rt.run("live".into(),goal.into(),Origin::Local)=>value?,
        _=async{loop{tokio::time::sleep(std::time::Duration::from_millis(80)).await;if rt.lock.state()=="paused" {break}}}=>{rt.stop();anyhow::bail!("Stopped on physical takeover")}
    };
    let answer = v["answer"].as_str().unwrap_or_default();
    let rows = v["rows"].as_array().unwrap();
    println!(
        "{} ms {} · {} sources · {} pages read\n{}",
        start.elapsed().as_millis(),
        v["via"],
        rows.len(),
        v["pages_read"],
        answer
    );
    ensure!(
        !rows.is_empty()
            && answer.contains("https://")
            && !answer.contains("unavailable")
            && (!x || rows.len() == 3)
    );
    drop(rt);
    let store = Store::open(tmp.path())?;
    let turns = store.conversation()?;
    ensure!(turns.len() == 1 && turns[0]["goal"] == goal && turns[0]["text"] == answer);
    store.clear_conversation()?;
    ensure!(Store::open(tmp.path())?.conversation()?.is_empty());
    Ok(())
}
