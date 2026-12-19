# The Reverse-Engineering Mindset Playbook

**How to break apart almost any shiny AI product release and rebuild 80% of its value on your own stack.**

Going into 2027, there is barely any moat left for standalone AI software wrappers. When frontier cybersecurity models like Google DeepMind's Titanium score 99.2% on SRE-Bench (reverse-engineering real compiled binaries without source code, December 2026), the gap between watching a product launch video and owning a tailored open-source version of it has shrunk from months to a weekend.

This guide documents the exact mindset, 6-phase playbook, architectural decision ladders, and copy-ready prompts Mark Kashef used to build **Hover** (combining the best ideas from six open-source Skydive repos, a Jarvis-style assistant, Google Gemini Decision 2, Fish Audio Live 3 / Gemini Live, and Firecrawl).

---

## Core Thesis: The 80% Rule

Most launch demos feel magical because they stitch 5 or 6 existing primitives behind one smooth user loop. When you evaluate any new AI feature, ask three questions before reaching for your credit card:

1. **What are the piece-parts?** Every "all-in-one" desktop or web agent breaks down into capture, fast decision/routing, reasoning brain, voice or UI layer, structured tools, memory, and guardrails.
2. **What is the 80% I actually use?** You rarely need a vendor's entire enterprise surface. Rebuilding the core 80% tailored to your own subscriptions, local files, and privacy rules beats waiting on a waitlist or upgrading to a $200/month tier.
3. **Where is the vendor locking me in?** Closed tools usually lock three things together: the model you pay for, the voice/UI layer, and the telemetry/privacy boundary. Reverse-engineering lets you decouple all three.

---

## Phase 1: The 48-Hour Rule and Demo Deconstruction

Resist opening a blank editor in hour one of a launch.

1. **Wait 24 to 48 hours.** Within 12 to 48 hours of any major release, open-source vibe-coded rebuilds land on GitHub. Let the first wave expose OS permissions quirks, latency bottlenecks, and prompt-injection traps before you write line one.
2. **Feed the official demo to your coding models.** Pass the launch video transcript, key screenshots, or feature breakdown to **Claude Code, Codex, and Gemini** (comparing plans across 2 or 3 models catches blind spots fast).
3. **Map the 7-layer Piece-Part Matrix** instead of asking for "a clone of X":

| Layer | Question to answer | How Hover solved it |
| --- | --- | --- |
| 1. Capture | How does it see context without burning tokens? | Local OS accessibility tree (control labels) first; optional low-res screenshots only when needed. |
| 2. Fast Judge | What handles repetitive micro-decisions cheaply? | Google Gemini Decision 2 (`gemini-decision-2`, zero output tokens, ~150 ms documented latency, $0.10/1M input tokens). |
| 3. Reasoning Brain | What plans multi-step work and writes answers? | Swappable: Codex CLI, Claude Code, API keys, OpenRouter, or local Ollama/LM Studio. |
| 4. Voice / UX | How do you steer or interrupt in real time? | Floating command bar + full-duplex voice (Fish Audio Live 3 via Fish Agent or Gemini Live Duplex). |
| 5. Structured Tools | Which jobs should skip GUI clicking entirely? | Firecrawl for deep research, Google Workspace CLI (`gws`), MCP bridge, Studio image tool. |
| 6. Workflow Memory | How does it stop redoing A-to-Z discovery? | Offers to save a distilled workflow blueprint after a task succeeds twice. |
| 7. Native Guardrails | What stays enforced even if a model hallucinates? | Local Rust guard: mouse/typing pause, double Escape hard stop, 45s Safety approval card, Incognito shield. |

---

## Phase 2: Community Gap Mining and Open-Source Repo Cherry-Picking

Once you have a piece-part map, turn user complaints into your feature spec:

1. **Run a Grok / X / GitHub gap scan:** Ask what early adopters hate or wish the official product supported. For OpenAI Skydive, the recurring gaps were Windows/Linux support, bringing existing AI subscriptions, granular desktop privacy (Incognito blocking), true two-way voice, and reusable workflow memory.
2. **Audit the early open-source wave:** Instead of reinventing solved plumbing, inspect 3 to 6 early repos and cherry-pick their strongest architectural ideas (while respecting each repo's license). Here are the six repos Mark audited on December 16, 2026:

| Repository | Stack | What to study and cherry-pick |
| --- | --- | --- |
| [walidboulanouar/freefall](https://github.com/walidboulanouar/freefall) | Python | Splitting a fast decision model from the main planner; voice + screen macOS loop. |
| [saadkamal/opensky](https://github.com/saadkamal/opensky) | JavaScript | Cross-platform desktop framing; offline Ollama + Whisper route; Codex / Gemini Live options. |
| [EschatiaLabs/localdive](https://github.com/EschatiaLabs/localdive) | Python | Clean local modular split across listener, decision model, pointer, voice, and LLM. |
| [icodehq/icode-dive](https://github.com/icodehq/icode-dive) | Go | Floating bar + unified console + target-anchored confirm pill + coding agent bridge. |
| [lymvista/DeskDive](https://github.com/lymvista/DeskDive) | Rust | Native Rust speed, click-through HUD exclusion, fast emergency stop, stdio MCP server. |
| [Valen-Team/open-skydive](https://github.com/Valen-Team/open-skydive) | JavaScript | Local ASR, OCR targeting, and explicit step-by-step click approval. |

*(Always inspect third-party code yourself before installing or adapting anything, and follow each license.)*

---

## Phase 3: Modular Architecture and the Path of Least Resistance

Two rules separate a fragile weekend demo from a tool you actually keep using:

### Rule A: Attach, detach, and swap every layer

Never bury vendor SDK calls inside your UI or safety logic. Put every execution model, decision judge, voice engine, and research scraper behind a small adapter interface with explicit timeouts and fallbacks. When a better or cheaper model drops next month, swapping it should be a 10-minute adapter change, not a rewrite.

### Rule B: Pick the path of least resistance (CLI/MCP before GUI clicking)

The biggest flaw in computer-use hype is forcing a vision agent to click through websites that already have faster, cheaper, cleaner programmatic paths. Use this decision ladder from top to bottom:

| Priority | Route | Best for | Why it wins |
| --- | --- | --- | --- |
| **1st choice** | **Direct CLI or local binary** | Files, git, Gmail/Calendar (`gws`), system commands, flights | Millisecond execution, zero vision tokens, deterministic output. |
| **2nd choice** | **MCP server or clean API** | CRM, docs, databases, coding agents (`agy`, Claude Code, Codex) | Structured schemas, clear permission boundaries, easy logging. |
| **3rd choice** | **Dedicated scraper / data catalog** | Deep web research, product comparisons, public datasets (Firecrawl) | Pulls clean markdown/tables without clicking cookie banners. |
| **4th choice** | **Accessibility tree + fast decision model** | Native desktop apps that expose no CLI or API | Reads real button labels cleanly with low latency and local safety checks. |
| **Last resort** | **Raw screenshot / pixel vision loop** | Canvas apps or unlabeled custom UIs | Highest token cost and latency; always wrap in strict approval guardrails. |

---

## Phase 4: Bring Your Own Subscriptions and Ecosystem Depth

Paying for separate API inference when you already pay for ChatGPT, Claude, or Google AI plans kills daily adoption.

1. **Wrap official CLIs safely (study T3 Code and Orca):** Point your coding agent at open-source apps like **T3 Code** or **Orca** to see how to invoke official vendor CLIs (`claude`, `codex`, `agy`) one call at a time under the user's own sign-in, with tools/file access turned off and a scrubbed environment. Never scrape, copy, or exfiltrate private credential files. Always respect each vendor's terms of service; if unsure, switch to an API key or local model.
2. **Go deep on ecosystem credits you already pay for:** If you are on a Google AI plan that includes monthly cloud credits (for example, $40/month on the $100 tier or higher on top tiers), allocate those credits toward Gemini Decision 2, Gemini Live, or Nano Banana Studio image generation.
3. **Keep a zero-cloud escape hatch:** Always include OpenAI/Anthropic/OpenRouter-compatible HTTPS endpoints plus local loopback support (Ollama at `127.0.0.1:11434`, LM Studio at `127.0.0.1:1234/v1`) with a hard **Device only** switch.

---

## Phase 5: Docs-Driven Specialized Layers and One Shared Tool Rail

Do not let your coding agent guess fast-moving APIs from stale training data.

1. **Feed current official docs directly to your agent:** Give it the live documentation for Google Decisions API (`gemini-decision-2`), Fish Agent SDK (Live 3), Gemini Live Duplex, or Firecrawl and require a local mock-server unit test before spending a cent on live calls.
2. **Pair fast specialized layers so the UI feels instant:**
   - **Zero-output-token click judge:** Google's **Gemini Decision 2** scores five questions in a single prefill pass (~150 ms documented latency, $0.10 per 1M input tokens): target match, external/destructive risk, prompt injection, previous-step verification, and match clarity. Your slower main model only wakes up for multi-step planning or written replies.
   - **Full-duplex voice:** Pair that speed with **Fish Audio Live 3** (via Fish Agent, ~186 ms decision latency per Fish Audio) or **Gemini Live Duplex** so the assistant listens while it speaks and lets you cut in mid-sentence when it is steering your computer.
3. **Unify voice and text onto one tool rail:** Never maintain separate tool definitions for voice and chat. Wire real-time audio into the exact same native tool dispatcher and Rust safety gate as typed commands.
4. **Distill repeated tasks into saved workflows:** When a multi-step task succeeds twice, save a distilled blueprint of the working steps (similar to agent skills) so the planner starts from a verified cheat sheet instead of rediscovering every click from scratch.

---

## Phase 6: Autonomous Unattended Testing (The Speaker-to-Mic Loop)

Where real-world rebuilds break is rarely the first hello-world demo. It is **multi-turn handoffs**: audio-to-text timing, mid-sentence corrections, interrupted tool calls, and state drift across turns.

Instead of sitting at your desk repeating test phrases 40 times, steal Mark's **speaker-to-mic autonomous test loop** (shown at 12:18 in the Hover video):

1. Launch your voice app in an isolated profile (`HOVER_DATA_DIR=/tmp/hover-voice-test`) with **Safety mode on** and destructive apps closed.
2. Have your coding agent generate speech via local TTS (`say` on macOS) and play it out of your **computer speakers** into your **physical microphone**.
3. The real acoustic path exercises VAD, echo cancellation, interruption timing, and speech recognition automatically.
4. Your coding agent monitors backend logs, transcripts, and stored memory/tool receipts, grades pass/fail strictly from **observed state** (never from the voice model's verbal claim), fixes bugs, rebuilds, and re-runs up to a hard cap (e.g., 3 runs) with automatic call hangup so billing stops.

See the complete step-by-step recipe and 4-turn mid-sentence correction test script in [docs/VOICE-TESTING-PLAYBOOK.md](VOICE-TESTING-PLAYBOOK.md).

---

## Copy-Ready Prompt Library (6 Prompts)

### Prompt 1: Deconstruct Any Shiny AI Demo Into Piece-Parts

```text
I want to reverse-engineer the core value of [PRODUCT NAME] into a clean, modular, open-source app I own.

Here is the demo material (video transcript, screenshots, or feature list):
[PASTE DEMO DETAILS]

Do the following in order:
1. Break the demo into 7 independent piece-parts (capture, fast decision/routing layer, reasoning brain, voice/UX layer, structured tools/APIs, workflow memory, and native safety guardrails).
2. Flag the 80% core loop that delivers almost all daily value and list the 20% enterprise bloat we should skip for v1.
3. For each piece-part, apply the Path of Least Resistance ladder: flag what should be a CLI, MCP server, or scraper instead of GUI clicking.
4. Propose a swappable adapter architecture so any AI provider, voice engine, or tool can be replaced in minutes.
5. Output a phased weekend build plan with a concrete verification test for each phase. Do not write code yet.
```

### Prompt 2: Mine User Gaps and Cherry-Pick Early Open-Source Repos

```text
Inspect these open-source repositories that rebuild [PRODUCT NAME]:
[PASTE 3 TO 6 GITHUB REPO URLS]

Also cross-check common community complaints about the official release (cost, OS lock-in, bring-your-own subscription, privacy controls, workflow memory).

Create a comparison matrix covering:
1. Language, runtime, and real OS support (separate verified vs experimental).
2. How each repo handles observation, targeting latency, voice, and safety approvals.
3. The 1 or 2 architectural patterns worth adapting from each repo (and complexity or traps to skip).
4. License terms to respect before referencing any design.

Then update our build plan to incorporate the strongest ideas cleanly without bloating the architecture.
```

### Prompt 3: Audit a Workflow for Path of Least Resistance (CLI / MCP vs GUI)

```text
Review the planned features and user workflows in this project:
[PASTE WORKFLOW LIST OR REPO PATH]

For every step that currently uses browser or desktop GUI clicking:
1. Identify whether a faster, cheaper, or more reliable CLI, official API, MCP server, or scraper (like Firecrawl) exists.
2. Estimate the latency, token savings, and failure modes eliminated by switching that step off GUI clicking.
3. Keep GUI clicking strictly for native apps with no programmatic interface, wrapped in an accessibility-tree + fast decision model + Safety approval gate.
4. Output a refactored tool-routing table we can wire into both typed chat and voice sessions.
```

### Prompt 4: Wire Any Service From Official Docs Onto One Shared Tool Rail

```text
Read the official documentation for [SERVICE NAME, e.g., Gemini Decision 2 / Fish Agent Live 3 / Firecrawl] at [DOCS URL OR LOCAL FILE].

Wire it into our app as a swappable adapter behind a clean interface:
1. Keep all credentials in OS keychain/credential manager or ~/.env (never hardcoded, never logged, never committed).
2. Add a graceful fallback if the key is missing, rate-limited, or disabled in offline/Device-only mode.
3. Expose the exact same tool schema to both typed chat and voice sessions so voice and text have parity.
4. Add an automated test with a local mock server so we can verify error handling and timeouts without spending API credits.
```

### Prompt 5: Autonomous Speaker-to-Mic Voice Testing Loop (Steal This One)

```text
Set up and run an automated speaker-to-mic voice test harness for this project so you can test real-time audio and tool calls while I am away from my desk.

Rules:
1. Run the app in an isolated test data directory (never touch my personal data or credentials) and keep Safety mode enabled with no destructive apps open.
2. Use local system TTS (such as `say` on macOS) to speak test turns out of my computer speakers so the app's microphone hears them over the real acoustic path.
3. Include these 4 test scenarios:
   - Basic handshake and response latency check
   - A mid-sentence correction ("Save a reminder for tomorrow... actually wait, change that to Friday at noon")
   - A follow-up recall check verifying the corrected value was saved
   - A safe read-only tool call verifying the tool actually executed in backend logs
4. After each turn, wait for the app's reply to finish (or test interruption on the correction turn), capture the backend log, transcript, and tool receipt, and grade pass/fail strictly from observed state (never trust the assistant's verbal claim alone).
5. Hard safety cap: maximum 3 test runs and disconnect the voice session immediately after each run so voice API billing stops.
6. If any test fails, diagnose the root cause from the logs, propose or apply a minimal fix, rebuild, and re-run once. Write a concise summary of every turn, timing, and fix to a local test report.
```

### Prompt 6: Extend Hover With Your Own Feature

```text
Read README.md, INTEGRATIONS.md, and docs/DECISION-2.md to understand Hover's architecture and native Rust safety gate (src-rust/src/guard.rs).

I want to add this feature to my personal build of Hover:
[DESCRIBE YOUR FEATURE, e.g., a dedicated Notion CLI tool / Slack draft-only helper / custom daily briefing workflow]

Requirements:
1. Follow the path of least resistance: prefer a CLI, API, or MCP tool over GUI clicking whenever possible.
2. Route any external or destructive action through Hover's existing Safety mode approval gate.
3. Expose the feature to both typed prompts and voice tool calls.
4. Keep existing tests green (`npm run build`, `npm test`, `cargo test --manifest-path src-rust/Cargo.toml --locked`, and `npm run check:claims`).
```
