# Changelog

All notable changes to Hover are documented here.

## [Unreleased] - release hardening, 2026-12-19

### Honest platform status
- Linux now builds and starts, with desktop control reported as unavailable. See `docs/LINUX.md`.
- `platform::capabilities()` states what each operating system supports. The interface, error text, `reflexdesk doctor` and the README matrix all read it.
- Windows: capture no longer refuses every maximized or snapped window, hidden, cloaked and click-through windows are no longer treated as occluders, and a title change mid-scan is no longer a "different window". The global shortcut defaults to Ctrl+Alt+Space off macOS. Windows desktop control has still not been run on a real desktop.
- CI gained an Ubuntu job, a pinned toolchain and a launch check on every system that passes only when the interface reports ready. Steps run under bash so a failing test can no longer pass on Windows.

### Decision 2
- Every reply carries a trace of the models that answered, why, how long they took and what they cost, plus every time a model was not asked. The interface shows it next to the reply.
- Decision 2 now classifies requests that no local rule recognizes, from a fixed list of intents that each map to an existing procedure. On 60 fresh requests, local rules alone recognized 26 and the classifier 57.
- A literal click no longer starts the main model. A Decision 2 outage lets the main model stand in under review in Safety mode and is refused in YOLO mode. A safety refusal is final. A spent budget degrades instead of failing the task.
- The clarity rubric's "several plausible matches" level now escalates. Only Decision 2's scores can waive review of a link or search entry.
- `decision_bench`, `decision_eval`, `routing_eval`, `provider_check` and `native_check` examples reproduce the measurements in `docs/DECISION-2.md`.

### First run and providers
- `HOVER_DATA_DIR` runs an isolated profile with its own data, instance lock and no access to saved keys. `reflexdesk doctor` reports what Hover can see (including OS `Input monitoring` permission grant status, `openrouter`/`claude` keys, and `Incognito shield`).
- First-run defaults come from what is installed and configured: explicit `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY`, `GOOGLE_API_KEY` or `CLAUDE_CODE_OAUTH_TOKEN` keys are selected automatically before falling back to CLIs or local models. The bar says "Set up a model" until one is ready.
- Added **Incognito shield** mode (on by default in **Connections > Desktop access**): avoids reading text, controls, URLs, OCR or screenshots from Incognito, InPrivate or Private Browsing windows, including browser toolbar chrome detection for browsers like Safari and Chrome that omit "Incognito" or "Private" from titles. Password managers and password fields remain unconditionally blocked.
- A text-only model that rejects a screenshot is asked again without it.
- Connect an MCP client offers an Antigravity CLI command.

### Voice and interface
- Voice meters keep moving while the Voice workspace hides the widget, analysers drain into a silent sink, and the renderer idles at rest.
- Closing the Console during a Voice session brings the widget back instead of leaving a live call with no window.
- Microphone failures are explained in plain words, and an unplugged saved microphone falls back to the default.
- Three icons the Voice workspace used were missing from the sprite. The asset build now fails when an icon is referenced but not included.

### Understanding requests
- One normalizer strips conversational lead-ins and trailing politeness for every local rule.
- Workflow save and list, stop, memory, volume, appearance, window tiling, tab batches and Grok hand-off accept ordinary phrasing. "Pause the music" no longer stops Hover, "remember when ..." is no longer stored as a memory, and "make the image warmer" no longer starts a paid generation.
- Tab batches accept results, videos, repositories and other list items and any of six named feeds.

## [0.8.10] - 2026-12-18

### Initial Open-Source Release
- Floating desktop command bar and multi-window Tauri v2 console (`widget`, `console`, `overlay`, `confirm`) for macOS and Windows.
- Native Rust policy gate (`guard.rs`), double-Escape hardware kill switch, physical takeover pause, and single-action 45-second approval cards.
- Independent Execution Model, Voice, and Decision 2 target-selection routing across Codex CLI, Claude Code, OpenAI, Anthropic, Google Gemini, OpenRouter, Ollama/LM Studio loopback servers, and custom HTTPS endpoints.
- Live voice support for Fish Audio Realtime (with in-place voice switching and single spoken receipts), Fish Audio Live 3, Gemini Live 1, Gemini Live Duplex 1, and Gemini 4 Live.
- Built-in Firecrawl Research tables and safe CSV/TSV/JSON/NDJSON exports, Studio image generation/editing, SQLite + FTS5 local Memory and saved Workflows, Code diff proposals, and optional Google Workspace mail/calendar tools.
- Loopback-only MCP server (stdio relay + Streamable HTTP) and Manifest V3 Browser Guard extension.

### Hardening and Polish in Open-Source Export
- Fixed all 7 `cargo clippy --all-targets -- -D warnings` errors and `--no-default-features` warnings.
- Added strict RFC 5322 `Message-ID` / thread validation for Workspace reply drafts, SSRF host blocking for remote compatible endpoints, defense-in-depth URL validation in platform drivers, and agent-loop guard scoring when Decision 2 is disabled.
- Enabled OS capture protection on Hover windows by default (opt-out via `HOVER_ALLOW_CAPTURE=1`).
- Added voice session write timeouts, WebSocket ping keepalives, 5-minute idle and 30-minute hard duration safeguards on native WebSocket voice calls, and separated audio/control channels.
- Fixed Windows drag-and-drop release coordinates, COM STA handling, hook cleanup, and `launch_info_auto`.
- Fixed frontend muted Duplex startup, startup IPC race, `protect()` button state handling, TTS receipt timeout fallback, and `#code-job` keyboard focus ring.
- Optimized Browser Guard (`requestIdleCallback`, 400 ms debounce, open Shadow DOM traversal, removed 2 MB false-positive DoS), pruned 32 unused Phosphor icons, trimmed unused Cargo features, and set `autobins = false`.
