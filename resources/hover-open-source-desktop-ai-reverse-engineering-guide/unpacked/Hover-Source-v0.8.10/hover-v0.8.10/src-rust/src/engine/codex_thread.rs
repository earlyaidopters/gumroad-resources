use super::*;
use regex::Regex;
use std::sync::LazyLock;
use tokio::io::{AsyncBufReadExt, AsyncReadExt, AsyncWriteExt, BufReader};

// Match the instruction, never a provider mentioned inside someone else's prompt.
pub(super) fn prompt(goal: &str) -> Option<&str> {
    static TASK: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(concat!(
        r"(?is)^(?:ask\s+codex\s+(?:to\s+)?|",
        r"(?:open|create|start|make)\s+(?:(?:a|another)\s+)?(?:new\s+|fresh\s+)?",
        r"(?:codex\s+(?:thread|chat|conversation)|(?:thread|chat|conversation)\s+(?:in|on|with)\s+codex)",
        r"(?:\s*[:,]\s*|\s+(?:(?:and\s+)?then\s+|and\s+)?",
        r"(?:ask(?:\s+(?:it|codex))?|tell\s+(?:it|codex)|have\s+it|asking(?:\s+it)?|to)\s+(?:to\s+)?))",
        r"(?P<question>\S.*)$"
    )).unwrap()
    });
    let text = crate::controls::command(goal);
    let start = TASK.captures(text)?.name("question")?.start();
    // Preserve original question marks, casing and punctuation.
    let offset = goal.find(text)?;
    goal.get(offset + start..)
        .map(str::trim)
        .filter(|s| !s.is_empty())
}

#[derive(Default)]
struct Thread {
    id: Option<Uuid>,
    reply: String,
    completed: bool,
}

impl Thread {
    fn accept(&mut self, event: &Value) -> Result<()> {
        match event["type"].as_str() {
            Some("thread.started") => {
                ensure!(self.id.is_none(), "Unexpected second Codex thread");
                self.id = Some(
                    serde_json::from_value(event["thread_id"].clone())
                        .context("Codex returned an invalid thread ID")?,
                );
            }
            Some("item.completed") if event["item"]["type"] == "agent_message" => {
                self.reply = event["item"]["text"]
                    .as_str()
                    .unwrap_or_default()
                    .to_owned();
            }
            Some("turn.failed") => {
                bail!("Codex could not finish. Check the thread and your subscription.")
            }
            Some("turn.completed") => self.completed = true,
            _ => {}
        }
        Ok(())
    }
    fn result(self) -> Result<(Uuid, String)> {
        ensure!(
            self.completed && !self.reply.trim().is_empty(),
            "Codex stopped before answering. Check the thread before retrying."
        );
        Ok((
            self.id.context("Codex did not confirm a thread")?,
            self.reply,
        ))
    }
}

#[cfg(target_os = "macos")]
async fn show_thread(id: Uuid) -> bool {
    tokio::process::Command::new("/usr/bin/open")
        .args(["-b", "com.openai.codex", &format!("codex://threads/{id}")])
        .status()
        .await
        .is_ok_and(|s| s.success())
}
#[cfg(not(target_os = "macos"))]
async fn show_thread(_: Uuid) -> bool {
    false
}

impl Run<'_> {
    pub(super) async fn codex_thread(&mut self, c: &Session<'_>, question: &str) -> Result<Value> {
        ensure!(
            self.origin != Origin::Mcp,
            "Only a local request can start a Codex thread"
        );
        ensure!(
            self.mode != Mode::Background,
            "Choose Safety or YOLO to start a Codex thread"
        );
        if !self.mode.drives_desktop() {
            return Ok(json!({"proposed":"Ask Codex in a new thread","needs_drive":true}));
        }
        c.p.require_network()?;
        self.via = "Codex · New thread".into();
        if !self.mode.bypasses_review(self.origin) {
            self.review(Review {
                nonce: Uuid::new_v4().to_string(),
                req_id: self.id.clone(),
                label: "Start a new Codex thread".into(),
                context: "Codex · Read-only web search".into(),
                reason: "Send this question and keep the thread in Codex.".into(),
                details: c.k.redactor.display(question),
                probability: 1.,
                rect: Rect::default(),
                expires: review_expiry(),
            })
            .await?;
        }
        self.check_drive_mode()?;
        self.engine.lock.hands_off(self.ticket);
        self.log("routing", "Starting a Codex thread", "", None, None, None)?;
        let account = crate::accounts::Account::from_prefs("codex", c.p)?;
        account.authorize(c.k).await?;
        let mut cmd = account.command(c.k)?;
        let work = crate::settings::data_dir().join("Codex");
        ensure!(!work.is_symlink(), "Choose a local Codex folder");
        crate::settings::private_dir(&work)?;
        cmd.current_dir(work);
        providers::codex_command(&mut cmd, c.p, true);
        cmd.arg("-");
        self.ready().await?;
        let mut child = cmd.spawn().context("Could not start Codex")?;
        let mut input = child.stdin.take().context("Missing Codex input")?;
        input.write_all(question.as_bytes()).await?;
        input.shutdown().await?;
        drop(input);
        let mut lines = BufReader::new(
            child
                .stdout
                .take()
                .context("Missing Codex result")?
                .take(4_194_304),
        )
        .lines();
        let mut thread = Thread::default();
        while let Some(line) = lines.next_line().await? {
            if line.trim().is_empty() {
                continue;
            }
            let event: Value = serde_json::from_str(&line).context("Invalid Codex response")?;
            thread.accept(&event)?;
            if event["type"] == "thread.started" {
                self.log("working", "Codex is working", "", None, None, None)?;
            }
        }
        drop(lines);
        ensure!(
            child.wait().await?.success(),
            "Codex stopped. Check the thread and your subscription."
        );
        let (id, reply) = thread.result()?;
        // The exec process owns the thread until it exits. Opening the deep
        // link sooner leaves Codex Desktop on a thread-lock error screen.
        if c.p.codex_profile.is_empty() {
            show_thread(id).await;
        }
        self.log(
            "complete",
            "Codex answered in a new thread",
            "",
            None,
            None,
            None,
        )?;
        Ok(json!({"answer":c.k.redactor.clean(&reply),"via":self.via}))
    }
}
