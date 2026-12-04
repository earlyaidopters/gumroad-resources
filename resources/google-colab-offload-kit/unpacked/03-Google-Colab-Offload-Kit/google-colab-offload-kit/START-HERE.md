# Google Colab Offload Kit

Turn the cloud NVIDIA GPUs already bundled inside your Google AI subscription into an AI-driven engine for private uncensored models, fast batch transcription, and 3D Blender cinema.

Built by Mark Kashef. Free and open source under the MIT License.

---

## Fastest Way to Start (2 Minutes)

1. Open `01-Google-Colab-Offload-Guide.pdf` from your download page for the visual walkthrough, Google AI plan GPU math, and clickable links.
2. Open this unzipped folder (`google-colab-offload-kit/`) in **Antigravity**, **Claude Code**, or **Codex**.
3. Copy **Prompt 0 (End-to-End Setup)** from `prompts/00-end-to-end-setup-prompt.md` (or `02-All-Prompts-Copy-Paste.txt`) and paste it into your AI chat.
4. Your AI agent will check your platform, install Google's Colab CLI, walk you through the one-time Google sign-in, verify your GPU balance in dollars, and run a 3-second starter GPU test.

---

## System Requirements

- **Operating System:** macOS or Linux. On **Windows**, run `google-colab-cli` inside **WSL** (Windows Subsystem for Linux), or use the remote Google Colab MCP URL (`https://colaboratory.googleapis.com/mcp`) directly in a compatible AI app.
- **Python:** Python 3.12+ (or `uv`) if installing `google-colab-cli`.
- **Google Account:** Any paid Google AI plan (`AI Plus $4.99/mo = 50 CU`, `AI Pro $19.99/mo = 200 CU`, `AI Ultra 5x $99.99/mo = 1,000 CU`, or `AI Ultra 20x $199.99/mo = 2,000 CU`). Free Colab users can also test the workflow when free-tier GPUs are available.
- **AI App:** Antigravity, Claude Code, or Codex.
- **Optional (3D-to-Cinema Video):** Free [Blender](https://www.blender.org/download/) install for local Blender MCP, plus a [Higgsfield](https://higgsfield.ai/) account for Higgsfield MCP video styling.

---

## What Is Inside This Folder

| Path | What It Does |
|---|---|
| `START-HERE.md` | This quick-start map and system requirements |
| `CLAUDE.md` & `AGENTS.md` | Auto-loaded agent instructions so every plain-English prompt works right out of the box |
| `prompts/00-end-to-end-setup-prompt.md` | The single paste-and-go setup prompt to wire everything end to end |
| `prompts/all-video-prompts.md` | Every exact prompt from the video (same canonical text as the PDF and TXT sheet) |
| `mcp-configs/mcp-setup-reference.md` | Copy-paste setup reference for Google Colab MCP, `google-colab-cli`, Blender MCP, and Higgsfield MCP |
| `scripts/gpu_speed_test.py` | 5-second cloud GPU verification and speedup check on Colab |
| `scripts/run_uncensored_colab.py` | Spins up a 24 GB cloud GPU, installs Ollama + uncensored `Qwen 14B` (and optional second model), and prints the port-11435 SSH tunnel command |
| `scripts/chat_ui.html` | Local private browser chat app (connects to `127.0.0.1:11435`) with live model switching and VRAM telemetry |
| `scripts/run_media_factory.py` | Batch transcribes every audio/video file in `raw_recordings/` with Whisper `large-v3-turbo` and saves clean `.srt` subtitles into `finished_media/` |
| `scripts/live_blender_colab.py` | Renders a 5-second (120-frame) animated 3D Blender architectural blueprint-to-coffee-shop clip on Google's GPU |
| `raw_recordings/` | Drop your audio or video files here before running batch transcription |
| `finished_media/` | Where transcribed `.srt` subtitle files and `batch_receipt.json` land |

---

## Two Safety Rules

1. **Always shut down cloud GPUs when finished.** Running out of monthly units never bills your card (Google drops you back to the free tier), but leaving an idle GPU running burns through your monthly allowance. Run `colab sessions` to list active sessions, then run `colab stop -s <name>` for each one (or ask your AI agent to shut it down and verify `Active assignments: 0`).
2. **Use it or lose it.** Monthly plan units reset on your billing cycle, and standalone pay-as-you-go units expire after 90 days. Put them to work.
