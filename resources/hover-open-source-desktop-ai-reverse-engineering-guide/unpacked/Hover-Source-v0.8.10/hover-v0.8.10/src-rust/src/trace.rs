//! A per-request record of which models were asked, why, how long they took
//! and what they cost, plus every time a model was deliberately not asked.
//! It answers "was Decision 2 actually used for this?" from evidence instead
//! of from a label. Nothing here holds request text, screen content or keys.
use serde::Serialize;
use serde_json::{json, Value};
use std::{
    future::Future,
    sync::{Arc, Mutex},
};

#[derive(Clone, Debug, Serialize, PartialEq)]
pub struct Event {
    /// `decision`, `executor`, `skip`, `fallback` or `blocked`.
    pub kind: &'static str,
    /// What the call was for: route, target, verify, suggest, rank, plan...
    pub purpose: String,
    pub ms: f64,
    pub input_tokens: u64,
    pub usd: f64,
    /// Plain reason for a skip or fallback. Never content.
    pub note: String,
}

#[derive(Default)]
pub struct Trace(Mutex<Vec<Event>>);

tokio::task_local! {
    static CURRENT: Arc<Trace>;
    static PURPOSE: &'static str;
}

impl Trace {
    pub fn events(&self) -> Vec<Event> {
        self.0.lock().map(|v| v.clone()).unwrap_or_default()
    }
    pub fn count(&self, kind: &str) -> usize {
        self.events().iter().filter(|e| e.kind == kind).count()
    }
    /// The compact form attached to a reply and saved with the turn.
    pub fn summary(&self) -> Value {
        let events = self.events();
        let total = |kind: &str, pick: fn(&Event) -> f64| -> f64 {
            events
                .iter()
                .filter(|e| e.kind == kind)
                .map(pick)
                .sum::<f64>()
        };
        let notes = |kind: &str| -> Vec<String> {
            let mut seen = Vec::new();
            for e in events.iter().filter(|e| e.kind == kind) {
                let line = if e.note.is_empty() {
                    e.purpose.clone()
                } else {
                    format!("{}: {}", e.purpose, e.note)
                };
                if !seen.contains(&line) {
                    seen.push(line)
                }
            }
            seen
        };
        let purposes = |kind: &str| -> Vec<&str> {
            events
                .iter()
                .filter(|e| e.kind == kind)
                .map(|e| e.purpose.as_str())
                .collect()
        };
        json!({
            "decision_calls": events.iter().filter(|e| e.kind == "decision").count(),
            "decision_ms": (total("decision", |e| e.ms) * 10.).round() / 10.,
            "decision_input_tokens": total("decision", |e| e.input_tokens as f64) as u64,
            "decision_usd": (total("decision", |e| e.usd) * 1e7).round() / 1e7,
            "decision_for": purposes("decision"),
            "executor_calls": events.iter().filter(|e| e.kind == "executor").count(),
            "executor_ms": (total("executor", |e| e.ms) * 10.).round() / 10.,
            "executor_for": purposes("executor"),
            "skipped": notes("skip"),
            "fallbacks": notes("fallback"),
            "blocked": notes("blocked"),
        })
    }
}

/// Run `work` with `trace` collecting every model call it makes.
pub async fn scope<F: Future>(trace: Arc<Trace>, work: F) -> F::Output {
    CURRENT.scope(trace, work).await
}

/// Name what the model calls inside `work` are for.
pub async fn labelled<F: Future>(purpose: &'static str, work: F) -> F::Output {
    PURPOSE.scope(purpose, work).await
}

pub fn purpose(fallback: &'static str) -> &'static str {
    PURPOSE.try_with(|p| *p).unwrap_or(fallback)
}

/// Record an event. Outside a traced request this does nothing.
pub fn record(kind: &'static str, purpose: &str, ms: f64, input_tokens: u64, usd: f64, note: &str) {
    let _ = CURRENT.try_with(|trace| {
        if let Ok(mut events) = trace.0.lock() {
            if events.len() < 400 {
                events.push(Event {
                    kind,
                    purpose: purpose.to_owned(),
                    ms: (ms * 10.).round() / 10.,
                    input_tokens,
                    usd,
                    note: note.to_owned(),
                });
            }
        }
    });
}

pub fn skip(purpose: &str, why: &str) {
    record("skip", purpose, 0., 0, 0., why)
}

pub fn fallback(purpose: &str, why: &str) {
    record("fallback", purpose, 0., 0, 0., why)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[tokio::test]
    async fn events_are_collected_inside_a_scope_and_ignored_outside() {
        record("decision", "target", 12., 100, 0.00001, "");
        let trace = Arc::new(Trace::default());
        scope(trace.clone(), async {
            record("decision", "target", 150.04, 2000, 0.0002, "");
            labelled("plan", async {
                record("executor", purpose("model"), 900., 0, 0., "");
            })
            .await;
            skip("target", "deterministic route");
            skip("target", "deterministic route");
        })
        .await;
        let summary = trace.summary();
        assert_eq!(summary["decision_calls"], 1);
        assert_eq!(summary["decision_input_tokens"], 2000);
        assert_eq!(summary["executor_calls"], 1);
        assert_eq!(summary["executor_for"][0], "plan");
        assert_eq!(summary["skipped"].as_array().unwrap().len(), 1);
    }
}
