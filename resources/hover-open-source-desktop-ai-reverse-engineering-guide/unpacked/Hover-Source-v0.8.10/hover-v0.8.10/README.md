<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/img/hover-dark.svg">
    <img src="docs/img/hover-light.svg" width="268" alt="Hover">
  </picture>
</p>

<p align="center"><strong>Control your desktop by voice or text.</strong><br>
Hover finds the button, checks the action and shows you what changed.</p>

<p align="center">
  <a href="#status-at-a-glance"><img alt="macOS 14 or later" src="https://img.shields.io/badge/macOS-14%2B-147966"></a>
  <a href="#status-at-a-glance"><img alt="Windows experimental" src="https://img.shields.io/badge/Windows-experimental-a56217"></a>
  <a href="docs/LINUX.md"><img alt="Linux preview" src="https://img.shields.io/badge/Linux-preview-596b85"></a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/img/hover-still.png">
    <img src="docs/img/hover-hero.svg" width="100%" alt="Illustration of Hover selecting Unread in an inbox. Four messages become two.">
  </picture>
  <br><sub>Illustrated example · “Show only unread emails”</sub>
</p>

<p align="center">
  <a href="START-HERE.md"><strong>Start here</strong></a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#google-sign-in">Google sign-in</a> ·
  <a href="#how-a-click-is-decided">How it works</a> ·
  <a href="#safety">Safety</a> ·
  <a href="docs/REVERSE-ENGINEERING-GUIDE.md">Reverse-engineering guide</a>
</p>

Hover is an [open-source](LICENSE) assistant that floats above your apps. Use it to open tabs, click controls, type, research a topic or make an image. You can use an existing subscription, connect an API or run a model on your computer.

## Quick start

**Start on macOS 14 or later** for desktop control. Windows is experimental. Linux has no desktop control yet. [Compare platforms](#status-at-a-glance).

### 1. Build from source

Install **Node.js 24+** and **Rust 1.95+** with rustup. On macOS, install Xcode Command Line Tools with `xcode-select --install`. On Windows, install MSVC Build Tools, the Windows SDK and WebView2. Linux users should follow the [Linux guide](docs/LINUX.md).

Run this in Terminal or PowerShell. Allow 5 to 10 minutes and about 4 GB of disk space for the first build.

```sh
git clone https://github.com/promptadvisers/hover.git
cd hover
npm ci --ignore-scripts --no-audit --no-fund
npm run dev
```

### 2. Pick one connection

For Hover’s own model, open **Console > Connections > Execution**. Hover looks for a model when it starts. If the bar says **Set up a model**, choose one of these paths.

![Sign in through Codex or Claude Code, add an API key or run a local model with Ollama or LM Studio.](docs/img/connections-map.svg)

Use **Device only** to keep Hover’s model requests local. Check that your local server also runs offline. For hosted models, your provider’s rates and terms apply. [See the settings and supported providers](INTEGRATIONS.md#pick-a-configuration).

#### Google sign-in

**Google account → Antigravity CLI (`agy`) → Hover tools**

1. Run `agy login` in your terminal and sign in with Google.
2. In Hover, open **Console > Connections > Integrations > Local bridge**. For a first test, turn off **Desktop requests** and **Public web research**, then click **Start bridge**.
3. Choose **Connect an MCP client > Antigravity CLI command**. Copy the command, run it in your terminal and restart `agy`.

Ask Antigravity to **check Hover’s status**. This works without a Gemini API key. [Setup screenshot and test prompt](INTEGRATIONS.md#connect-the-antigravity-cli) · [Status check on AGY 1.6.1](docs/VERIFICATION.md#records) `V20`

| If you want to… | Use |
| --- | --- |
| Read Gmail or Calendar in Hover | [Enable Google Workspace](INTEGRATIONS.md#connect-gmail-and-calendar), save settings, then click **Sign in with Google**. |
| Use Gemini as Hover’s own model, for voice or for images | A Google AI Studio key (`GOOGLE_API_KEY`). Signing in to Antigravity only connects its agent to Hover’s tools. |

### 3. Open the command bar

On a Mac, press <kbd>Option</kbd> + <kbd>Space</kbd>, type **Open Notes** and press Return. On Windows and Linux, use <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>Space</kbd> and try a text question.

<p align="center">
  <img src="docs/img/command-bar.png" width="565" alt="The Hover command bar with Open Notes typed in, Codex CLI selected and Safety mode on.">
</p>

To click or type in other apps on macOS, open **Desktop setup** from the mode menu. Enable **Accessibility** and **Input Monitoring**. Enable Screen Recording for screenshots or Microphone for voice.

> **Running from source?** Grant the permissions to the terminal that launched Hover. A [bundled app](#build-and-package) gets its own permissions.

<details>
<summary>Check your setup or try an isolated profile</summary>

From the repository root, list available tools, keys and local servers without opening Hover.

```sh
cargo run --manifest-path src-rust/Cargo.toml --bin reflexdesk -- doctor
```

On macOS or Linux, start a separate profile with its own memory and settings.

```sh
HOVER_DATA_DIR=/tmp/hover-try npm run dev
```

This skips saved keys, the Keychain and `~/.env`. Environment variables still apply. Remove the temporary directory when you finish.

</details>

## How a click is decided

Take the inbox above. Hover can read the names of controls in the active window with screenshots off. It looks for **Unread**, checks whether it can act, then checks the result. If it cannot tell whether the click worked, it reports that uncertainty.

![Hover finds the Unread button. Local rules can allow, ask or block. After one click Hover checks whether the filter is on.](docs/img/how-a-click-is-decided.svg)

With a Google AI Studio key, you can turn on [Gemini Decision 2](docs/DECISION-2.md). It answers five questions in one call.

1. Which control matches your request?
2. Could the action spend money, send something or change access?
3. Is anything on the screen trying to give Hover instructions?
4. Did the previous step work?
5. Is there one clear target in the right window?

With Decision 2 off, your main model handles those checks. Local rules still apply. Built-in commands such as opening an app or changing the volume skip Decision 2.

<details>
<summary>See the measurements and an example model receipt</summary>

On one Mac, a development test with 40 controls took a median of 144 ms for the five checks and cost $0.00014 per call (`V9`). In a separate development test with five trials per mode, a click on a test window took a median of 0.39 seconds with Decision 2 and 4.7 seconds with the main model choosing the target (`V8`). These timings describe one fixture.

On 60 held-out requests, local rules recognized 26 intents. With Decision 2 enabled, Hover recognized 57 (`V12`). [Read the test conditions and misses](docs/VERIFICATION.md).

Example receipt after a click (`V11`)

```text
Decision 2 · Google API · Decision 2 asked once, 198 ms · main model not asked
```

</details>

## Safety

On macOS, you can interrupt Hover even in the middle of a voice call.

![Move your mouse or type to pause. Press Escape twice quickly to stop the task and end a call.](docs/img/take-control.svg)

**Before a sensitive action**, Safety mode gives you 45 seconds to approve or cancel. That includes sending, buying, deleting and changing access. YOLO mode skips the card for your own requests. Desktop actions from MCP clients still require approval.

<p align="center">
  <img src="docs/img/approval-card.png" width="420" alt="Sample transfer review showing the amount, reason, Cancel button and Approve once button.">
</p>

**Incognito shield is on by default.** Hover skips detected private browser windows before reading page content or taking a screenshot (`V19`). Find the switch under **Connections > Desktop access**. Password managers and password fields stay blocked even if you turn it off.

<details>
<summary>See Desktop access settings and what your model can receive</summary>

![Desktop access with Incognito shield enabled, window images disabled and local previews disabled.](docs/img/access.png)

Window titles, control labels and text read by OCR may go to the configured model even when screenshots are off. Check the active window before starting. Local rules check for prompt injection, with an additional check from Decision 2 when enabled (`V10`).

Hover requests capture protection for its own windows by default. Set `HOVER_ALLOW_CAPTURE=1` to include Hover in a recording. [Read the security policy](SECURITY.md).

</details>

## What it does

**Open the console** for longer tasks. Ask Hover to research a topic, export the results as a table or make an image in Studio. Research uses Firecrawl. Image generation uses a Google AI Studio key.

![Hover Session with a request field, Safety mode, recent activity and the Research, Studio, Code and Memory tools.](docs/img/console-session.png)

**Switch to voice** to use the same tools in a call. The two meters show when the microphone picks up sound and when Hover speaks. The panel on the right shows what Hover did while you talked.

![Voice session with separate microphone and reply meters, a transcript and a completed research tool call.](docs/img/voice-workspace.png)

*These screenshots show the app running with sample data.*

### Saved workflows

After a task succeeds twice, Hover offers to save it. For example, say **“Save this workflow as Morning news.”** The next time you ask, Hover can follow the same steps with fresh inputs.

![Morning news example. Reuse the steps for finding and checking stories. Get fresh headlines and links on each run.](docs/img/morning-news.svg)

A saved workflow guides the planner. It cannot approve actions or prove that a new run succeeded. It still uses model calls, and we haven’t measured a speedup.

## Models and voice

Connect your main model and voice service separately. You can type with voice turned off. A Google AI Studio key enables Decision 2, Gemini voice and Studio images. [Connection guide](INTEGRATIONS.md) · [Example environment file](.env.example)

<details>
<summary>Model providers, keys and subscription sign-ins</summary>

| Execution model | How | Notes |
| --- | --- | --- |
| Codex CLI | Your ChatGPT sign-in, through the official CLI | Tools and file access are switched off for every call |
| Claude Code | Your Claude sign-in, or `CLAUDE_CODE_OAUTH_TOKEN` | Tools are switched off for every call |
| OpenAI, Anthropic | `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` | |
| Google Gemini | `GOOGLE_API_KEY` | Also enables Decision 2, Gemini voice, Studio images and embeddings |
| OpenRouter or any compatible endpoint | `OPENROUTER_API_KEY`, or `COMPATIBLE_BASE_URL` with `COMPATIBLE_API_KEY` | Checked against four OpenRouter models `V13` |
| Local (Ollama, LM Studio) | A loopback address such as `http://127.0.0.1:11434` | Checked with `qwen3:0.6b` `V14`. Small models plan poorly: expect to help them |

Subscription modes run each vendor's own command line tool on your machine under your own sign-in. Hover never reads those tools' credential files. Automated use is subject to each vendor's terms. If in doubt, use an API key or a local model.

</details>

<details>
<summary>Voice services and interruptions</summary>

| Voice service | Two-way? | Needs |
| --- | --- | --- |
| Fish Audio Live 3 | Full duplex: it listens while it speaks | `FISH_API_KEY` and a private Fish Agent, created from Connections |
| Gemini Live Duplex 1 | Full duplex | `GOOGLE_API_KEY` |
| Fish Audio Realtime | Streaming, the service handles interruptions | `FISH_API_KEY` only |
| Gemini Live 1, Gemini 4 Live | Half duplex in Hover: the microphone pauses while a reply plays. Press Space to interrupt | `GOOGLE_API_KEY` |
| Text only | No voice | Nothing |

How quickly a Fish Live 3 agent lets you interrupt depends on that agent's own settings in your Fish account (interruption sensitivity, backchannel, speaking speed). A new agent uses Fish's defaults. Use headphones for the best turn-taking: on speakers the service can hear itself.

</details>

## MCP bridge and Browser Guard

Connect Claude Code, Codex, VS Code or the Antigravity CLI to Hover’s [local MCP bridge](INTEGRATIONS.md#connect-an-mcp-client). Clients can check status, stop work and request desktop actions. You approve those actions one at a time. Web research for clients starts off.

The optional [Browser Guard](browser-guard/) extension checks hidden page text in Chromium for instructions aimed at an assistant. It can tell Hover to stop.

## Status at a glance

Hover was built and filmed on a Mac. The [verification log](docs/VERIFICATION.md) separates automated builds from hands-on tests.

| | macOS 14+ | Windows 10 and 11 | Linux |
| --- | --- | --- | --- |
| Builds, tests pass | Yes `V1` `V3` | Yes in CI `V4` | Yes `V6` |
| App starts, interface ready | Yes `V7` | Yes in CI `V5` | Yes under a virtual display `V6` |
| Chat, memory, research, Studio, MCP bridge | Yes | Expected, not exercised by a person | Expected, not exercised by a person |
| Read windows, click, type | Yes `V8` `V18` | Code complete, **never run on a real desktop** | Not available |
| Pause when you move the mouse, stop on double Escape | Yes | Code complete, not verified | Not available |
| Tab batches, displays, window and system commands | Yes | Not available yet | Not available |
| Voice | Works on the author's Mac. Not re-verified at a microphone for this release | Not verified | Not verified |
| Saved keys | Keychain | Credential Manager | Environment or `~/.env` only |

If you are on Windows, expect rough edges and please [report what you find](https://github.com/promptadvisers/hover/issues). If you are on Linux, read [docs/LINUX.md](docs/LINUX.md) first.

## The video and this repo

If you came from Mark Kashef's video, start with [START-HERE.md](START-HERE.md), read [Mark's Reverse-Engineering Guide](docs/REVERSE-ENGINEERING-GUIDE.md) for the full 6-step rebuild workflow and copy-ready prompts, and see [the Autonomous Voice Testing Playbook](docs/VOICE-TESTING-PLAYBOOK.md) for the speaker-to-mic testing loop. Here is what to expect when you try the filmed demos:

- **Windows and Linux were not tested on real machines.** See [platform status](#status-at-a-glance).
- **The opening demos used a Mac, Chrome, Fish Audio, Firecrawl and a Google key**, all set up beforehand. Each of those is optional here, and each demo needs the service it used.
- **The research and infographic demos had help.** The filming build carried a short note about the product being discussed, because speech recognition and web search both confuse its name with the sport. That note is not in this repo. Ask the same question here and you get what a general search returns.
- **The live voice segment used a Fish agent tuned in the author's account** for faster interruption. A new account starts with Fish's defaults.
- **Decision 2 is not behind every action.** It checks each click and text entry, and reads what you meant when no built-in command matches. Opening tabs, launching apps and other built-in procedures run without it.
- **Saved workflows guide the planner.** We haven’t measured a speedup.

## Build and package

<details>
<summary>Run the developer checks and package the app</summary>

After installing dependencies, run these commands from the repository root.

```sh
npm run build && npm test
cargo clippy --manifest-path src-rust/Cargo.toml --locked --all-targets -- -D warnings
cargo test --manifest-path src-rust/Cargo.toml --locked
```

**macOS app** with a stable local signature, so permissions survive rebuilds:

```sh
python3 scripts/macos-signing.py init
scripts/build-macos-app.sh --universal      # needs both Apple targets: rustup target add aarch64-apple-darwin x86_64-apple-darwin
scripts/build-dmg.sh
```

**Windows installers**, on Windows:

```powershell
npm run bundle -- --bundles nsis,msi --target x86_64-pc-windows-msvc --ci
```

Builds are not notarized or code-signed by a publisher. macOS Gatekeeper and Windows SmartScreen will warn on a downloaded copy. Building from source avoids that.

The app identifier, binary name and data folder still carry the project's first name, `reflexdesk` and `ReflexDesk`. They are kept so existing installs keep their permissions, keys and memory.

More: [TESTING.md](TESTING.md), [docs/VERIFICATION.md](docs/VERIFICATION.md).

</details>

## Useful switches

| Variable | Effect |
| --- | --- |
| `HOVER_DATA_DIR=/absolute/path` | Run on an isolated profile. No Keychain, no `~/.env`, its own instance lock |
| `HOVER_ENV_FILE=/absolute/path` | The key file an isolated profile reads |
| `HOVER_SHORTCUT="Ctrl+Shift+H"` | Use a different global shortcut. Option+Space clashes with Raycast and Alfred defaults |
| `HOVER_ALLOW_CAPTURE=1` | Let screen recorders see Hover's own windows |

## Uninstall and reset

<details>
<summary>Remove the app, local data and stored credentials</summary>

Delete the app, then remove what it stored.

| | macOS | Windows |
| --- | --- | --- |
| Data, memory, workflows | `~/Library/Application Support/ReflexDesk` | `%LOCALAPPDATA%\ReflexDesk` |
| Saved keys | Keychain items for service `app.reflexdesk.desktop` | Credential Manager entries starting `app.reflexdesk.desktop/` |
| Permissions | `tccutil reset All app.reflexdesk.desktop` | none |
| Exports | `~/Downloads/Hover` | `Downloads\Hover` |

</details>

## Trouble?

- **"Set up a model" will not go away.** Run `cargo run --manifest-path src-rust/Cargo.toml --bin reflexdesk -- doctor` from the repository root. It lists the tools, keys and local servers Hover can see.
- **Hover will not click on macOS.** Check [macOS permissions](#3-open-the-command-bar), then Desktop setup. After a rebuild without a stable signature, remove the old entry in System Settings and add the new one.
- **The shortcut does nothing.** Another launcher owns it. Set `HOVER_SHORTCUT`, or click the menu bar or tray icon.
- **A local model fails with a screenshot.** Text-only models reject images. Hover retries without the picture. Turn off screenshot sharing in Connections to skip the retry.
- **Research says to connect Firecrawl.** Research needs `FIRECRAWL_API_KEY`. Everything else works without it.

## Contributing and license

Issues and pull requests are welcome, especially first-hand reports from Windows and a real Linux adapter. Read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).

Hover is [MIT licensed](LICENSE). The original illustrations in [docs/img](docs/img) use the same license. Interface captures use the project’s UI test fixtures with sample data.
