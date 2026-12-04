# Google Colab Offload Kit

Turn the cloud NVIDIA GPUs already bundled inside your Google AI subscription into an AI-driven engine for private uncensored models, fast batch transcription, and 3D Blender cinema.

Built by Mark Kashef for the YouTube walkthrough *"This Is the Best Feature in Your Gemini Plan"*.

---

## Fastest Way to Start (2 Minutes)

1. Open the visual guide (`01-Google-Colab-Offload-Guide.pdf` from your download page) for the full visual walkthrough and plan math.
2. Open this folder (`google-colab-offload-kit/`) in **Claude Code**, **Codex**, or **Antigravity**.
3. Open `prompts/00-end-to-end-setup-prompt.md` (or `02-All-Prompts-Copy-Paste.txt`), copy **Prompt 0 (End-to-End Setup)**, and paste it into your AI chat.
4. Your AI agent will install Google's Colab tooling, walk you through the one-time Google sign-in, check your live cloud GPU balance in dollars, connect your MCPs, and run a quick starter GPU verification test.

---

## What Is Inside This Folder

| Path | What It Does |
|---|---|
| `START-HERE.md` | This quick-start map |
| `CLAUDE.md` & `AGENTS.md` | Auto-loaded agent instructions so every plain-English prompt works right out of the box |
| `prompts/00-end-to-end-setup-prompt.md` | The single paste-and-go setup prompt to wire everything end to end |
| `prompts/all-video-prompts.md` | Every exact prompt from the video (balance check, uncensored AI, batch transcription, Blender 3D, Higgsfield MAGI-2, and docs-to-video prompting) |
| `mcp-configs/mcp-setup-reference.md` | Copy-paste setup reference for Google Colab MCP, `google-colab-cli`, Blender MCP, and Higgsfield MCP |
| `scripts/gpu_speed_test.py` | 5-second GPU verification and speedup check on Colab |
| `scripts/run_uncensored_colab.py` | Spins up a 24 GB cloud GPU, installs Ollama + uncensored `Qwen 14B` (and optional second model), and opens an SSH tunnel |
| `scripts/chat_ui.html` | Local private browser chat app with live model switching and VRAM telemetry over SSH |
| `scripts/run_media_factory.py` | Batch transcribes every audio/video file in `raw_recordings/` with Whisper `large-v3-turbo` and saves clean `.srt` subtitles to `finished_media/` |
| `scripts/live_blender_colab.py` | Renders a 5-second (120-frame) animated 3D Blender architectural blueprint-to-coffee-shop clip on Google's GPU |
| `raw_recordings/` | Drop your audio or video files here before running Demo 2 |
| `finished_media/` | Where transcribed `.srt` subtitle files and batch receipts land |

---

## What You Need

- **A paid Google AI plan** (`AI Plus $4.99/mo = 50 CU`, `AI Pro $19.99/mo = 200 CU`, `AI Ultra 5x $99.99/mo = 1,000 CU`, or `AI Ultra 20x $199.99/mo = 2,000 CU`). Free Colab users can also test the workflow on free-tier GPU availability.
- **An AI desktop or coding app** that can run commands and MCPs (Antigravity, Claude Code, or Codex).
- **Optional for Demo 3B (3D to Cinema Video):** A free [Blender](https://www.blender.org/download/) install if you want local Blender MCP, plus a [Higgsfield](https://higgsfield.ai/) account for the Higgsfield MCP video step.

## Two Safety Rules

1. **Always shut down cloud GPUs when finished.** Running out of monthly units never bills your card (Google drops you back to the free tier), but leaving an idle GPU running burns through your monthly allowance. Run `colab stop --all` or ask your agent to shut it down.
2. **Use it or lose it.** Monthly plan units reset on your billing cycle, and standalone pay-as-you-go units expire after 90 days. Put them to work.

---

Free and open source under the MIT License.
