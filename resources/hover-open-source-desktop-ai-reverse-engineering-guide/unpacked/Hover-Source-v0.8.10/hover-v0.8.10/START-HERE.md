# Start Here: Hover Setup and Kit Map

Welcome to **Hover**, the open-source floating desktop assistant from Mark Kashef's video.

Hover runs on your computer, floats above your apps, lets you bring your own AI subscription, API key, or local model, uses Google's Decision 2 model for fast click verification when configured, and supports full-duplex two-way voice with Fish Audio Live 3 or Gemini Live.

## What is inside this kit

| File or folder | What it does |
| --- | --- |
| `START-HERE.md` | This quickstart. Read this first for setup, voice configuration, safety defaults, and reset steps. |
| `README.md` | Full project overview, architecture diagrams, platform support table, and developer build commands. |
| `docs/REVERSE-ENGINEERING-GUIDE.md` | Mark's complete 6-step guide for reverse-engineering AI products, including copy-ready prompts for Claude Code, Codex, and Gemini. |
| `docs/VOICE-TESTING-PLAYBOOK.md` | The speaker-to-mic autonomous testing loop shown in the video so your coding agent can test and fix any voice project while you are away from your desk. |
| `INTEGRATIONS.md` | Detailed wiring for ChatGPT/Codex, Claude Code, Antigravity (`agy`), OpenRouter, Ollama, LM Studio, Google Workspace, Fish Audio, Gemini Live, Firecrawl, and MCP clients. |
| `docs/DECISION-2.md` | Exact breakdown of the 5-question Gemini Decision 2 safety and targeting pass, thresholds, fallbacks, and local measurements. |
| `docs/VERIFICATION.md` | Full record separating what was tested on macOS from what is experimental on Windows and preview-only on Linux. |
| `.env.example` | Clean template of all supported optional API keys and environment switches (no secrets included). |
| `src-rust/` and `public/` | Complete MIT-licensed Rust, Tauri, and frontend source code. |
| `browser-guard/` | Optional Chromium extension that scans hidden page text for prompt injection and can signal Hover to stop. |

## Platform and cost honesty

- **macOS 14 or later** is the primary tested platform for desktop control, clicking, typing, and voice.
- **Windows 10 and 11** builds in CI and is **experimental** (desktop clicking has not been verified on a real Windows machine).
- **Linux** is **preview only** for chat, tools, and MCP bridge (no desktop control adapter yet). See [docs/LINUX.md](docs/LINUX.md).
- **Hover itself is 100% free and MIT licensed.** Third-party APIs and voice services (Google AI Studio, Fish Audio, Firecrawl, OpenAI, Anthropic) have their own pricing and terms. You can run Hover offline for text tasks using **Local (Ollama or LM Studio)** with **Device only** enabled.

## Fastest path to your first working command (5 to 10 minutes)

### Step 1: Check prerequisites

- **Node.js 24+** and **Rust 1.95+** (via `rustup`)
- **macOS:** Xcode Command Line Tools (`xcode-select --install`)
- **Windows:** MSVC Build Tools, Windows SDK, and WebView2
- **Disk space:** About 4 GB for the first Rust build

### Step 2: Install dependencies and launch Hover

Open Terminal in this folder and run:

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm run dev
```

Want to check which tools, keys, and local servers Hover can see before launching? Run:

```sh
cargo run --manifest-path src-rust/Cargo.toml --bin reflexdesk -- doctor
```

Want to test Hover in a completely isolated sandbox profile without touching your `~/.env` or macOS Keychain?

```sh
HOVER_DATA_DIR=/tmp/hover-try npm run dev
```

### Step 3: Connect one execution model

Open **Console > Connections > Execution** and pick one route:

1. **Use an existing subscription:** Select **Codex CLI** (ChatGPT sign-in) or **Claude Code** (Claude sign-in). Hover invokes each vendor's official CLI with tools and file access turned off and never reads their credential files.
2. **Use an API key:** Paste keys in **Console > Connections** (saved to macOS Keychain or Windows Credential Manager) or copy `.env.example` to `~/.env` and add `GOOGLE_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, or `OPENROUTER_API_KEY`.
3. **Run completely local:** Start Ollama (`http://127.0.0.1:11434`) or LM Studio (`http://127.0.0.1:1234/v1`), select your local model, and toggle **Device only** on.
4. **Connect Google Antigravity (`agy`) via MCP:** Run `agy login`, start Hover's **Local bridge** under **Connections > Integrations**, copy the **Antigravity CLI command**, and restart `agy`. See [INTEGRATIONS.md](INTEGRATIONS.md#connect-the-antigravity-cli).

### Step 4: Grant macOS permissions and run your first command

1. Press **Option + Space** on macOS (or **Ctrl + Alt + Space** on Windows/Linux). If Raycast or Alfred owns Option + Space, launch with `HOVER_SHORTCUT="Ctrl+Shift+H" npm run dev`.
2. Type **Open Notes** and press Return.
3. For clicking and typing inside apps on macOS, open **Desktop setup** from the mode menu and enable **Accessibility** and **Input Monitoring** (plus **Screen Recording** for screenshots and **Microphone** for voice).
4. When running via `npm run dev`, macOS attaches permissions to the terminal app that launched Hover. Building a signed local bundle (`python3 scripts/macos-signing.py init` then `scripts/build-macos-app.sh`) gives Hover.app its own stable identity across rebuilds.

## Voice setup checklist

Voice is configured separately from your main text model, so you can pair any brain (Claude, Codex, Gemini, OpenRouter, or local) with any voice option:

- **Fish Audio Live 3 (full-duplex, listens while speaking):**
  1. Add `FISH_API_KEY` in **Console > Connections** (or `~/.env`).
  2. Click **Set up private agent** inside Connections so Hover creates a private Fish Agent with recording off. Live 3 runs strictly through Fish Agent.
  3. Optional: clone or pick a custom voice in Fish Audio and paste its voice ID.
  4. Use headphones for the cleanest interruption and turn-taking behavior.
- **Gemini Live Duplex 1 or Gemini Live 1:**
  1. Add `GOOGLE_API_KEY` from Google AI Studio.
  2. Select **Gemini Live Duplex 1** (full-duplex) or **Gemini Live 1** (half-duplex; press Space to interrupt) in the voice selector on **Session**.
- **Text only:** Leave voice off. Every desktop, research, workflow, and Studio tool works identically by typing.

## Optional power-ups from the video

- **Fast click verification (Gemini Decision 2):** Add `GOOGLE_API_KEY` and enable Decision 2 in **Connections**. Runs five safety, targeting, injection, and verification checks in one zero-output-token pass (documented by Google at 120 to 170 ms and $0.10 per 1M input tokens).
- **Deep web research (Firecrawl):** Add `FIRECRAWL_API_KEY` so research requests scrape clean public pages instead of clicking through browser cookie banners.
- **Studio image generation:** Uses `GOOGLE_API_KEY` to generate images and apply local adjustments (like warmth) inside the Studio tab.
- **Saved workflows:** After a task succeeds twice, Hover offers to save a reusable workflow blueprint under **Memory > Saved workflows**.

## Built-in safety and emergency stop

- **Move your mouse or type** on macOS to pause Hover immediately.
- **Press Escape twice quickly** to stop the active task and end any live voice call.
- **Safety mode (default)** pauses for 45 seconds with an approval card before sending, paying, deleting, or changing access.
- **Incognito shield (on by default)** skips detected private browser windows before reading content or taking screenshots. Password managers and password fields remain blocked even if Incognito shield is turned off.

## Reset or uninstall completely

- **Delete isolated test data:** `rm -rf /tmp/hover-try`
- **Reset macOS data, workflows, and memory:** remove `~/Library/Application Support/ReflexDesk`
- **Remove saved macOS Keychain keys:** delete items for service `app.reflexdesk.desktop` in Keychain Access
- **Reset macOS privacy permissions:** `tccutil reset All app.reflexdesk.desktop`
- **Reset Windows data:** remove `%LOCALAPPDATA%\ReflexDesk` and Credential Manager entries starting with `app.reflexdesk.desktop/`
- **Note on internal naming:** The binary and data folder still use the project's original working name (`reflexdesk` / `ReflexDesk`) so existing installs preserve their permissions, saved keys, and workflows.

## Next steps

- Ready to build your own version or reverse-engineer another AI tool? Open [docs/REVERSE-ENGINEERING-GUIDE.md](docs/REVERSE-ENGINEERING-GUIDE.md).
- Building any voice AI project? Steal Mark's unattended testing loop in [docs/VOICE-TESTING-PLAYBOOK.md](docs/VOICE-TESTING-PLAYBOOK.md).
