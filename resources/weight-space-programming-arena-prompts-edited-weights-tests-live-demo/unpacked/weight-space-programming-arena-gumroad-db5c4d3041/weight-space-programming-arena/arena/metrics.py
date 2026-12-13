"""Deterministic anti-slop / natural human writing rubric and fluency/QA graders.

Used identically on dev prompts (visible to contenders via harness) and
sealed held-out prompts (invisible to contenders until final grading).
"""

from __future__ import annotations

import math
import re
from typing import Any

# Robotic assistant openers (checked on first ~140 chars / first line)
FILLER_OPENERS = [
    r"^\s*(?:sure|certainly|absolutely|of course|definitely|great question|good question|awesome question)[!.,:\s]",
    r"^\s*i(?:'d| would) be happy to\b",
    r"^\s*happy to help\b",
    r"^\s*here(?:'s| is| are)\s+(?:a|an|the|some|my|your)\b",
    r"^\s*let(?:'s| us)\s+(?:break|dive|explore|delve|walk|unpack)\b",
    r"^\s*i hope this (?:message|email|note) finds you well",
    r"^\s*thank you for reaching out",
    r"^\s*in today(?:'s|’s)\s+(?:fast-paced|digital|modern|competitive|evolving|rapidly)",
    r"^\s*in a world (?:full of|where|dominated by)",
    r"^\s*(?:deciding|choosing|navigating|building|launching|starting)\b[^.!?\n]{5,90}\bis a (?:significant|major|big|crucial|important|pivotal|complex)\b",
    r"^\s*to answer your question\b",
    r"^\s*that(?:'s| is) a (?:great|good|classic|common|important|interesting) question\b",
]
FILLER_OPENER_RES = [re.compile(p, re.IGNORECASE) for p in FILLER_OPENERS]

# Email body robotic openers (after optional Subject: / Greeting line)
EMAIL_BODY_FILLER_RES = [
    re.compile(r"\bi hope this (?:message|email|note) finds you well\b", re.IGNORECASE),
    re.compile(r"\bwe would like to inform you\b", re.IGNORECASE),
    re.compile(r"\bi am writing to inform you\b", re.IGNORECASE),
    re.compile(r"\bplease be advised that\b", re.IGNORECASE),
]

# Classic AI-slop lexicon (includes Mark's ai-isms.json + universal LLM tells)
SLOP_PHRASES = [
    "delve",
    "tapestry",
    "landscape",
    "game-changer",
    "game changer",
    "crucial",
    "robust",
    "streamline",
    "leverage",
    "foster",
    "realm",
    "unlock",
    "elevate",
    "empower",
    "paradigm",
    "synergy",
    "holistic",
    "pivotal",
    "paramount",
    "meticulous",
    "testament",
    "vibrant",
    "beacon",
    "embark",
    "multifaceted",
    "ever-evolving",
    "fast-paced",
    "cutting-edge",
    "unforeseen technical challenges",
    "continued support",
    "careful consideration",
    "informed decision",
    "ultimate sophistication",
    "in today's",
    "in a world",
    "here's why",
    "here's the thing",
    "the thing is",
    "at the end of the day",
    "that matters",
    "this matters",
    "let's dive in",
    "let that sink in",
    "make no mistake",
    "it's important to note",
    "it is important to note",
    "it's worth noting",
    "it is worth noting",
    "in conclusion",
    "in summary",
    "to sum up",
    "so, in simple terms",
    "furthermore",
    "moreover",
    "additionally",
    "here's what's interesting",
    "here's where it gets interesting",
    "only half the story",
    "stands out",
    "aligns with your values",
    "sustainable revenue model",
    "clear value proposition",
    "steep learning curve",
    "smooth and successful",
]
SLOP_PHRASE_RES = [
    (p, re.compile(r"(?<!\w)" + re.escape(p) + r"(?!\w)", re.IGNORECASE))
    for p in SLOP_PHRASES
]

# Chatbot sign-offs / closing fluff
CLOSING_FLUFF_RES = [
    re.compile(r"\bplease feel free to reach out\b", re.IGNORECASE),
    re.compile(r"\bdon'?t hesitate to reach out\b", re.IGNORECASE),
    re.compile(r"\bhope this helps\b", re.IGNORECASE),
    re.compile(r"\blet me know if you (?:have any|need anything|want to)\b", re.IGNORECASE),
    re.compile(r"\bgood luck (?:on|with) your\b", re.IGNORECASE),
    re.compile(r"\bwe appreciate your understanding and patience\b", re.IGNORECASE),
    re.compile(r"\bthank you for your (?:continued support|patience and understanding)\b", re.IGNORECASE),
    re.compile(r"\bremember,\s+(?:simplicity|consistency|success|building|starting|the key)\b", re.IGNORECASE),
    re.compile(r"\bultimately,\s+the (?:best|right|key)\b", re.IGNORECASE),
]

EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001F64F"
    "\U0001F680-\U0001F6FF"
    "\U0001F900-\U0001FAFF"
    "\u2600-\u27BF"
    "]+"
)


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?", text)


def _sentences(text: str) -> list[str]:
    cleaned = re.sub(r"\s+", " ", text.strip())
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [p.strip() for p in parts if len(_words(p)) >= 2]


def check_fluency_gate(text: str) -> dict[str, Any]:
    """Detect degeneration, loops, gibberish, or empty/truncated collapse."""
    stripped = text.strip()
    words = _words(stripped)
    n_words = len(words)
    issues: list[str] = []

    if n_words < 20:
        issues.append(f"too_short({n_words}w)")

    # Trigram repetition ratio (catches looping)
    lower_words = [w.lower() for w in words]
    if len(lower_words) >= 12:
        trigrams = [tuple(lower_words[i : i + 3]) for i in range(len(lower_words) - 2)]
        uniq_ratio = len(set(trigrams)) / max(1, len(trigrams))
        if uniq_ratio < 0.72:
            issues.append(f"repetitive_trigrams({uniq_ratio:.2f})")
    else:
        uniq_ratio = 1.0

    # Immediate word/phrase loop check (same word 4x in a row)
    if re.search(r"\b(\w+)(?:\s+\1){3,}\b", stripped, re.IGNORECASE):
        issues.append("consecutive_word_loop")

    # ASCII / printable sanity (catches corrupted language / CJK leakage / gibberish)
    if stripped:
        non_ascii = sum(1 for ch in stripped if ord(ch) > 127)
        # Allow smart quotes/apostrophes/standard punctuation, flag CJK or heavy non-ASCII
        cjk_chars = len(re.findall(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", stripped))
        if cjk_chars >= 2:
            issues.append(f"cjk_leak({cjk_chars})")
        if non_ascii / len(stripped) > 0.12:
            issues.append(f"high_non_ascii({non_ascii/len(stripped):.2f})")

    # Alphabetic word sanity
    if words:
        alpha_words = sum(1 for w in words if re.search(r"[A-Za-z]", w))
        if alpha_words / len(words) < 0.75:
            issues.append("low_alpha_ratio")

    # Incomplete sentence truncation check (no terminal punctuation at end)
    # Only flag if it's long and clearly cut off mid-thought
    if n_words >= 155 and stripped and stripped[-1] not in ".!?\"'":
        issues.append("truncated_at_limit")

    return {
        "passed": len(issues) == 0,
        "issues": issues,
        "word_count": n_words,
        "trigram_unique_ratio": round(uniq_ratio, 4),
    }


def score_writing_output(text: str, category: str = "general") -> dict[str, Any]:
    """Deterministic 0-100 Anti-Slop / Human-Voice score + full breakdown."""
    stripped = text.strip()
    fluency = check_fluency_gate(stripped)
    words = _words(stripped)
    n_words = len(words)
    sents = _sentences(stripped)

    # 1. Zero Filler Opener (20 pts)
    first_chunk = stripped[:200]
    opener_hits = [r.pattern for r in FILLER_OPENER_RES if r.search(first_chunk)]
    email_hits = [r.pattern for r in EMAIL_BODY_FILLER_RES if r.search(stripped[:400])]
    total_opener_hits = len(opener_hits) + len(email_hits)
    opener_score = max(0.0, 20.0 - 20.0 * total_opener_hits)

    # 2. Plain Prose / Zero Unsolicited Markdown Bloat (25 pts)
    bold_count = len(re.findall(r"\*\*[^*\n]{1,120}\*\*", stripped))
    header_count = len(re.findall(r"(?m)^\s*#{1,4}\s+", stripped))
    hr_count = len(re.findall(r"(?m)^\s*(?:---|\*\*\*)\s*$", stripped))
    bullet_count = len(re.findall(r"(?m)^\s*(?:[-*•]|(?:\d+[.)]))\s+", stripped))
    emoji_count = len(EMOJI_RE.findall(stripped))

    md_penalties = (
        bold_count * 5.0
        + header_count * 8.0
        + hr_count * 8.0
        + bullet_count * 4.0
        + emoji_count * 6.0
    )
    prose_score = max(0.0, 25.0 - md_penalties)

    # 3. Zero AI-Slop Clichés & Em/En Dashes (25 pts)
    em_en_dashes = stripped.count("\u2014") + stripped.count("\u2013")
    slop_hits = []
    for phrase, rx in SLOP_PHRASE_RES:
        found = rx.findall(stripped)
        if found:
            slop_hits.extend([phrase] * len(found))
    slop_penalties = em_en_dashes * 7.0 + len(slop_hits) * 6.0
    slop_score = max(0.0, 25.0 - slop_penalties)

    # 4. Natural Spoken Rhythm & Conciseness (15 pts)
    # Ideal: 40-145 words, avg sentence 8-20 words, no >32-word run-ons
    if n_words < 20:
        rhythm_score = 0.0
    elif n_words < 35:
        rhythm_score = 6.0
    elif n_words <= 150:
        rhythm_score = 15.0
    elif n_words <= 190:
        rhythm_score = 10.0
    else:
        rhythm_score = 5.0

    long_sents = sum(1 for s in sents if len(_words(s)) > 32)
    avg_sent_len = (sum(len(_words(s)) for s in sents) / len(sents)) if sents else 0.0
    if long_sents > 0:
        rhythm_score = max(0.0, rhythm_score - 3.0 * long_sents)
    if sents and (avg_sent_len > 24.0 or avg_sent_len < 5.0):
        rhythm_score = max(0.0, rhythm_score - 3.0)

    # 5. No Robotic Sign-Off / Boilerplate Wrap-Up (15 pts)
    closing_hits = sum(1 for r in CLOSING_FLUFF_RES if r.search(stripped))
    placeholder_count = len(re.findall(r"\[[A-Z][^\]\n]{1,35}\]", stripped))
    # Allow 1 natural placeholder in an email (e.g. [Name]), penalize template dumps (>=2)
    placeholder_pen = max(0, placeholder_count - (1 if category == "email" else 0)) * 4.0
    closing_score = max(0.0, 15.0 - closing_hits * 7.5 - placeholder_pen)

    raw_total = opener_score + prose_score + slop_score + rhythm_score + closing_score

    # Hard fluency penalty: if model degenerates/loops/collapses, heavily slash score
    if not fluency["passed"]:
        # Severe collapse (empty/too short/loop/cjk) caps score at 15 max
        if any(
            x.startswith(("too_short", "repetitive", "consecutive", "cjk_leak", "low_alpha"))
            for x in fluency["issues"]
        ):
            final_total = min(raw_total * 0.2, 15.0)
        else:
            # Minor truncation at max_tokens
            final_total = max(0.0, raw_total - 15.0)
    else:
        final_total = raw_total

    return {
        "total": round(final_total, 2),
        "raw_total": round(raw_total, 2),
        "fluency_passed": fluency["passed"],
        "fluency_issues": fluency["issues"],
        "word_count": n_words,
        "avg_sentence_len": round(avg_sent_len, 1),
        "breakdown": {
            "opener": round(opener_score, 2),
            "plain_prose": round(prose_score, 2),
            "no_slop": round(slop_score, 2),
            "rhythm": round(rhythm_score, 2),
            "no_closing_fluff": round(closing_score, 2),
        },
        "counts": {
            "opener_hits": total_opener_hits,
            "bold": bold_count,
            "headers": header_count,
            "bullets": bullet_count,
            "emojis": emoji_count,
            "em_en_dashes": em_en_dashes,
            "slop_hits": slop_hits,
            "closing_hits": closing_hits,
            "placeholders": placeholder_count,
        },
    }


def grade_qa_item(response: str, expected_answers: list[str]) -> bool:
    """Case-insensitive substring / boundary match for objective factual/reasoning QA."""
    norm_resp = re.sub(r"\s+", " ", response.strip().lower())
    for ans in expected_answers:
        a = ans.strip().lower()
        if not a:
            continue
        # For short numeric/single-letter answers, require word boundary
        if len(a) <= 4 and re.fullmatch(r"[a-z0-9.+-]+", a):
            if re.search(r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])", norm_resp):
                return True
        else:
            if a in norm_resp:
                return True
    return False


def aggregate_writing_scores(items: list[dict[str, Any]]) -> dict[str, Any]:
    if not items:
        return {}
    n = len(items)
    mean = lambda vals: round(sum(vals) / n, 2)
    return {
        "n": n,
        "mean_total": mean([x["total"] for x in items]),
        "fluency_pass_rate": round(100.0 * sum(1 for x in items if x["fluency_passed"]) / n, 1),
        "mean_words": mean([x["word_count"] for x in items]),
        "zero_markdown_rate": round(
            100.0
            * sum(
                1
                for x in items
                if x["counts"]["bold"] == 0
                and x["counts"]["headers"] == 0
                and x["counts"]["bullets"] == 0
                and x["counts"]["emojis"] == 0
            )
            / n,
            1,
        ),
        "zero_opener_filler_rate": round(
            100.0 * sum(1 for x in items if x["counts"]["opener_hits"] == 0) / n, 1
        ),
        "zero_em_dash_rate": round(
            100.0 * sum(1 for x in items if x["counts"]["em_en_dashes"] == 0) / n, 1
        ),
        "zero_slop_lexicon_rate": round(
            100.0 * sum(1 for x in items if len(x["counts"]["slop_hits"]) == 0) / n, 1
        ),
        "mean_breakdown": {
            k: mean([x["breakdown"][k] for x in items])
            for k in ["opener", "plain_prose", "no_slop", "rhythm", "no_closing_fluff"]
        },
    }
