# Google Colab Offload Kit v2 (6 Cloud GPU Workflows)

Unlock the other 90% of your Gemini plan. Every paid Google AI tier bundles cloud NVIDIA GPU compute units inside Google Colab at no extra cost. This kit gives you ultra-detailed production prompts, runnable cloud GPU scripts, the free Forma 3D + Blender 4.2.3 + Higgsfield pipeline, and a live public showcase of every finished file from the video.

Built by Mark Kashef. Free and open source under the MIT License.

**Public Read-Only Demo Showcase (Inspect all 6 finished 4K videos, audio files, spreadsheets & 3D renders):**
https://drive.google.com/drive/folders/1TI9UXaZFHikZRF_RIGLFG531XapF_ppu

---

## Fastest Way to Start (2 Minutes)

1. Open `01-Google-Colab-Part-2-Guide.pdf` from your download page for the visual walkthrough, verified cost breakdown, before/after proofs, and clickable links.
2. Open this unzipped folder (`google-colab-offload-kit-v2/`) in **Antigravity**, **Claude Code**, **Codex**, or **T3 Code** (free open-source app that inherits your existing Claude/Antigravity/Codex MCP connectors).
3. Copy **Prompt 00 (Master Setup & Billing Guardrail)** from `prompts/00-master-setup-and-mcps.md` (or `02-All-Prompts-Copy-Paste.txt`) and paste it into chat.
4. Your AI agent will audit your OS/Python/Node setup, install `google-colab-cli`, walk you through one-time Google OAuth, translate your remaining compute units into dollars, verify `forma-3d`, run a 5-second GPU speedup test, and confirm 0 active GPUs remain.
5. Drop your own media/PDFs into `workspace-folders/` and paste any of Prompts 01 through 06D!

---

## System Requirements

- **Operating System:** macOS or Linux. On **Windows**, run `google-colab-cli` inside **WSL** (Windows Subsystem for Linux), or connect Google's remote Colab MCP URL (`https://colaboratory.googleapis.com/mcp`) directly.
- **Python:** Python 3.12+ (or `uv`) for `google-colab-cli` and local helper wrappers.
- **Node.js (Optional, for Demo 6 Forma 3D):** Node 18+ so `npx -y forma-3d` builds local zero-GPU 3D models in milliseconds.
- **Google Account:** Any paid Google AI plan (`AI Plus $4.99/mo = 50 CU`, `AI Pro $19.99/mo = 200 CU`, `AI Ultra 5x $99.99/mo = 1,000 CU`, `AI Ultra 20x $199.99/mo = 2,000 CU`). Free Colab can also test lighter runs when GPUs are available.
- **Optional Paid APIs (Demo 5 B-roll & Demo 6 Photoreal Commercials):** OpenAI API key for `gpt-image-2.6-sunburst` stills and a [Higgsfield](https://bit.ly/4kVSWVh) account for `MAGI-2` video animation via Higgsfield MCP. Bundled Colab steps (Demos 1 to 5 + Demo 6 Blender 3D & 4K60 upscale) require zero extra payment beyond your Google plan.

---

## Verified Cost Breakdown Across All 6 Workflows (~18 Cents Bundled Colab Compute)

| Workflow | What Runs on Colab GPU | Verified Clean Time | Bundled Colab Cost |
|---|---|---|---|
| **Demo 1: 4K 60fps Video & Face Restore** | Real-ESRGAN x4plus + GFPGAN v1.4 (80/20) + GPU RAFT 60fps | 1m 59s (L4) | **< 1c (`0.8c`)** |
| **Demo 2: VoiceStudio Clone & Cleanup** | Demucs vocal isolation + `debpalash/VoiceStudio` (OmniVoice) | 44s + clone (T4) | **~2c** |
| **Demo 3: 1 Horizontal Video -> 3 Shorts** | Whisper `large-v3-turbo` + face-tracking crop + safe-zone captions | 2m 46s (T4) | **< 1c (`0.58c`)** |
| **Demo 4: Private Invoice OCR -> CSV** | Local Colab EasyOCR on 10 scanned PDFs -> `$5,078.50` verified CSV | 12.7s read / 51.6s total | **< 1c (`0.18c`)** |
| **Demo 5: Cloud Video Edit (4-Min 4K)** | Whisper + Demucs + EasyOCR privacy blur + CUDA 4K `h264_nvenc` | ~4 min render (L4) | **~10c (`10.12c`)** |
| **Demo 6: Forma + Blender + Commercials** | Local Forma (<40ms) + Blender 4.2.3 plates/sweeps + 4K60 tie-back | ~2.2c 3D + ~2.1c 4K60 | **~4.3c Colab** (+ optional image/video API) |

---

## What Is Inside This Folder

| Path | What It Does |
|---|---|
| `START-HERE.md` | This quick-start map, cost table, and Public Drive Showcase link |
| `CLAUDE.md` & `AGENTS.md` | Auto-loaded agent rules (slot-lock, isolated configs, Blender 4.2.3 `OPENIMAGEDENOISE` fix, zero idle burn) |
| `prompts/00-master-setup-and-mcps.md` | Turnkey onboarding, MCP wiring, and billing guardrail prompt |
| `prompts/01-demo1-4k60-upscale-face-restore.md` | Ultra-detailed 4K 60fps upscale & natural face restoration prompt |
| `prompts/02-demo2-voicestudio-clone-and-cleanup.md` | Ultra-detailed Demucs broadcast cleanup & private VoiceStudio cloning prompt |
| `prompts/03-demo3-horizontal-to-3-vertical-shorts.md` | Ultra-detailed Whisper hook scoring, face tracking & safe-zone Shorts prompt |
| `prompts/04-demo4-private-invoice-ocr-to-csv.md` | Ultra-detailed ephemeral private OCR, PII redaction & math-verified CSV/Excel prompt |
| `prompts/05-demo5-cloud-video-edit-higgsfield.md` | Ultra-detailed cloud video edit, privacy blur sweep & Higgsfield MCP B-roll prompt |
| `prompts/06-demo6-forma-blender-photoreal-4k60.md` | Two-stage Forma CAD + Blender 4.2.3 + GPT Image + Higgsfield MAGI-2 + Colab 4K60 prompts |
| `prompts/07-demo6-ikea-3d-assembly-and-verticals.md` | 6 commercial vertical plug-in briefs + flat-pack IKEA manual to 4K 3D assembly prompt |
| `prompts/all-video-prompts.md` | Every ultra-detailed master prompt in one searchable Markdown file |
| `mcp-configs/mcp-setup-reference.md` | Copy-paste setup guide for Google Colab MCP, `google-colab-cli`, T3 Code, Forma, Higgsfield, and Blender MCP |
| `scripts/gpu_speed_test.py` | 5-second Colab cloud GPU verification & FP16 speedup benchmark |
| `scripts/colab_slot_lock.py` | Concurrency slot lock capping parallel Colab GPU runs cleanly at 2 slots |
| `scripts/shared_upscale_4k60.py` | Production streaming PyTorch RAFT 60fps + 4K `h264_nvenc` upscaler used in Video 216 |
| `scripts/blender_colab_423_template.py` | Proven Blender 4.2.3 LTS Colab GPU template using GPU `OPENIMAGEDENOISE` + `AgX` (prevents T4 OptiX crashes) |
| `workspace-folders/` | Ready-made input/output folders (`old-video/`, `voice/`, `video/`, `invoices/`, `finished/`) |

---

## Two Non-Negotiable Safety Rules

1. **Always shut down cloud GPUs when finished.** Exhausting your monthly compute units never charges your card (Google drops you back to the free tier until next month), but idle sessions waste your allowance. Always wrap scripts in `try/finally` calling `colab stop -s <name>` and verify `Active assignments: 0`.
2. **Use it or lose it.** Monthly plan units reset on your billing cycle, and standalone pay-as-you-go units expire after 90 days. Put them to work.
