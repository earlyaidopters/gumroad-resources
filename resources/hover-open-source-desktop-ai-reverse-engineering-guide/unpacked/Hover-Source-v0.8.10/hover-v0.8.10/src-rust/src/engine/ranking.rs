//! Bounded Decision 2 choices shared by public research and shopping.
//! A vote can only reorder existing, locally verified candidates.
use super::*;

pub(super) struct Vote {
    pub(super) key: String,
    confidence: f64,
    elapsed: f64,
    usage: Usage,
}
pub(super) async fn choose(
    c: &Session<'_>,
    evidence: Value,
    task: &str,
    options: Value,
) -> Result<Option<Vote>> {
    if c.decision_off().is_some() {
        crate::trace::skip("rank", c.decision_off().unwrap_or_default());
        return Ok(None);
    }
    let start = Instant::now();
    let query = json!({"model":decision::MODEL,"input":evidence.to_string(),
        "questions":{"pick":{"type":"choice","instructions":task,"criteria":options}}});
    let Ok(Ok(answer)) = tokio::time::timeout(
        Duration::from_millis(1800),
        decision::send(c.http, c.k, "rank", query),
    )
    .await
    else {
        return Ok(None);
    };
    // A vote only reorders verified candidates. A reply that cannot be read
    // leaves the local order in place instead of failing the search.
    let (Ok(usage), Ok((key, confidence))) = (
        decision::usage(&answer),
        decision::choice(&answer["answers"]["pick"]),
    ) else {
        crate::trace::fallback("rank", "malformed reply");
        return Ok(None);
    };
    c.record(&usage)?;
    if options.get(&key).is_none() {
        crate::trace::fallback("rank", "unknown choice");
        return Ok(None);
    }
    Ok(Some(Vote {
        key,
        confidence,
        usage,
        elapsed: elapsed(start),
    }))
}
pub(super) fn alternatives(count: usize, kind: &str) -> Value {
    let mut choices =
        json!({"none":"No reliable match. Reject irrelevant, unsafe, or misleading evidence."});
    for i in 0..count {
        choices[format!("item_{i}")] = json!(format!("The {kind} with zero-based index {i}."));
    }
    choices
}
pub(super) fn chosen(vote: &Vote, count: usize) -> Option<usize> {
    vote.key
        .strip_prefix("item_")?
        .parse::<usize>()
        .ok()
        .filter(|&i| i < count)
}
impl Run<'_> {
    pub(super) fn log_vote(
        &mut self,
        source: &str,
        label: &str,
        note: &str,
        vote: &Vote,
    ) -> Result<()> {
        let frame = Frame {
            source: source.into(),
            clocks: Clocks {
                decision: vote.elapsed,
                ..Default::default()
            },
            observation_ms: vote.elapsed,
            ..Default::default()
        };
        let pick = Pick {
            choice: vote.key.clone(),
            confidence: vote.confidence,
            external: 0.,
            injection: 0.,
            previous: 1.,
            clarity: 1.,
            usage: vote.usage.clone(),
            model: decision::MODEL.into(),
        };
        self.tick = Some(Instant::now());
        self.via = if source == "Firecrawl" {
            "Firecrawl + Decision 2".to_string()
        } else {
            format!("Decision 2 · {source}")
        };
        self.log("observed", label, note, Some(&frame), Some(&pick), None)
    }
}
