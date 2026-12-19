//! Opt-in spoken rehearsal using short approved lines. No microphone,
// desktop capture or arbitrary app commands. Only the agent's audio can
//! be retained locally, and only with --save-replies on a synthetic run.
use super::*;
use serde::Deserialize;
use std::{path::Path, time::Instant};

pub(super) struct Talk {
    pub steps: Vec<Value>,
    pub started: Instant,
    pub audio: Option<std::path::PathBuf>,
    pub shop: bool,
    pub web: bool,
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Line {
    say: String,
    #[serde(default)]
    clip: bool,
    #[serde(default)]
    interrupt_ms: u64,
    #[serde(default)]
    expect: String,
    /// Any of these words must occur in the agent's final spoken message.
    #[serde(default)]
    hear: Vec<String>,
}
impl Talk {
    pub fn new(dir: &Path, save: bool) -> Result<Self> {
        let lines: Vec<Line> = serde_json::from_slice(&std::fs::read(dir.join("lines.json"))?)?;
        ensure!(
            (1..=18).contains(&lines.len()),
            "Expected 1 to 18 approved remarks"
        );
        let mut steps = vec![];
        let (mut shop, mut web) = (false, false);
        for (i, line) in lines.into_iter().enumerate() {
            ensure!(
                (3..=200).contains(&line.say.len())
                    && !line.say.starts_with('-')
                    && line.interrupt_ms <= 8000
                    && line.hear.len() <= 10
                    && line
                        .hear
                        .iter()
                        .all(|w| !w.trim().is_empty() && w.len() <= 64),
                "Invalid line"
            );
            match line.expect.as_str() {
                "store" => shop = true,
                "research" => web = true,
                "save_memory" | "recall_memory" | "" => {}
                _ => bail!("Unknown expected tool"),
            }
            let input = speech(
                &line.say,
                line.clip.then(|| dir.join(format!("{}.wav", i + 1))),
            )?;
            steps.push(json!({"input":input,"interrupt":line.interrupt_ms,"expect":line.expect,"hear":line.hear}));
        }
        let audio = save.then(|| dir.join("agent.s16le"));
        ensure!(
            audio.as_ref().is_none_or(|p| !p.exists()),
            "Use a fresh rehearsal directory"
        );
        Ok(Self {
            steps,
            started: Instant::now(),
            audio,
            shop,
            web,
        })
    }
    pub fn permit(&self, name: &str, args: &Value) -> bool {
        Self::permitted(self.shop, self.web, name, args)
    }
    pub fn permitted(shop: bool, web: bool, name: &str, args: &Value) -> bool {
        let goal = args["goal"].as_str().unwrap_or("").to_lowercase();
        match name {
            "run_desktop_task" => {
                shop && (goal.contains("best buy") || goal.contains("bestbuy"))
                    && !goal.contains("://")
                    && !goal.contains("account")
                    && !goal.contains("buy now")
            }
            "research_with_firecrawl" => {
                web && args["mode"] != "dataset" && !args.to_string().contains("://")
            }
            _ => false,
        }
    }
    pub fn output(&self, data: &str) -> Result<()> {
        use std::io::Write;
        let dest = self
            .audio
            .as_ref()
            .context("Retaining output is disabled")?;
        ensure!(data.len() < 12_000_000, "Reply too large");
        let pcm = STANDARD.decode(data)?;
        ensure!(!pcm.is_empty() && pcm.len() % 2 == 0, "Empty reply");
        let mut f = std::fs::OpenOptions::new()
            .create_new(true)
            .write(true)
            .open(dest)?;
        f.write_all(&pcm)?;
        Ok(())
    }
}
