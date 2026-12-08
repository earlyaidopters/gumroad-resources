# Workspace Instructions: Google Colab Offload Kit v2 (6 Cloud GPU Workflows)

This workspace pairs an AI coding agent (Antigravity, Claude Code, Codex, or T3 Code) with Google Colab cloud GPUs, local zero-GPU Sculta 3D CAD (formerly Forma), runnable production Python scripts, and optional Higgsfield / Blender MCP connectors.

Follow these engineering rules automatically whenever the user pastes any prompt from `prompts/` or `02-All-Prompts-Copy-Paste.txt`.

## Core Guardrails (Always Enforce)

1. **Strict Colab GPU Offload (No Silent Local Fallback):**
   - Heavy GPU jobs (upscaling, Demucs, OmniVoice, Shorts rendering, private OCR, cloud video compositing, Blender Cycles rendering, 4K 60fps RAFT upscaling) MUST run on a Google Colab cloud GPU.
   - If Colab returns a temporary `503 Service Unavailable` or capacity error, retry cleanly in a backoff loop (trying `--gpu L4` first, falling back to `--gpu T4`) rather than silently falling back to slow local CPU rendering.
   - Only **Sculta** (formerly Forma, `npx -y sculta-3d`) runs locally because it is a pure-Rust zero-GPU engine (~1.2 MB native, runs in milliseconds).

2. **Platform, CLI & Auth Verification:**
   - `google-colab-cli` runs on **macOS and Linux** with **Python 3.12+** (or `uv`). On **Windows**, instruct the user to run inside **WSL** or connect the remote Colab MCP URL (`https://colaboratory.googleapis.com/mcp`).
   - Install with `uv tool install google-colab-cli` (or `pip install google-colab-cli`).
   - Browser OAuth via `colab usage` is the default in `google-colab-cli` v0.8.0+; only fall back to 4-scope `gcloud auth application-default login` on headless servers (see `mcp-configs/mcp-setup-reference.md`).
   - In **T3 Code**, explain clearly that T3 Code inherits already-connected MCP plugins (such as Google Colab MCP and Higgsfield MCP) from Claude, Antigravity, or Codex automatically.

3. **Concurrency Isolation & Zero Idle Burn:**
   - Wrap multi-run Colab lifecycles with `python3 scripts/colab_slot_lock.py -- <command>` so at most 2 Colab GPUs run concurrently.
   - Always pass an isolated `--config /tmp/colab_<unique_tag>.json` flag when running parallel tasks so separate threads never overwrite `~/.config/colab-cli/sessions.json`.
   - Use a unique named session per job (`-s demo1-upscale`, `-s demo2-audio`, `-s demo3-shorts`, `-s demo4-ocr`, `-s demo5-edit`, `-s demo6-3d`), ALWAYS stop inside a `try/finally` block (`colab stop -s <name>`; note there is no `--all` flag), and verify `colab sessions` shows `0` active sessions.

4. **Dollars & Cents Cost Transparency:**
   - Convert Google Colab Compute Units at Google's standalone PAYG rate: **`100 CU = $9.99`** (`1 CU ~= 10 cents`).
   - Reference observed burn rates: `T4` (15 GB) `~1.24 CU/hr` (`~12.4 cents/hr`), `L4` (24 GB) `~2.33 CU/hr` (`~23.3 cents/hr`).
   - Always separate **bundled Google Colab compute (cents)** from any **optional paid external API usage** (OpenAI image edits, Higgsfield credits). Never print the user's private compute-unit account balance into shareable public files.

5. **Zero Em Dashes or En Dashes:**
   - Never use em dashes or en dashes in generated tables, summaries, or public copy; use plain hyphens, colons, or parentheses instead.

## Proven Technical Recipes by Workflow

- **Demo 1 (4K 60fps Upscale & Face Restore):** Stage A neural restoration with `RealESRGAN_x4plus` + `GFPGAN v1.4` (80/20 blend so faces stay natural); Stage B 60fps optical-flow interpolation + `h264_nvenc` via `scripts/shared_upscale_4k60.py` (aspect-preserving, preserves audio). Output `restored_4k_60fps.mp4`, `before_after_comparison.mp4`, and `before_after_zoom.png`.
- **Demo 2 (Private OmniVoice Cloning & Audio Cleanup):** Run `demucs` (`htdemucs`, `--two-stems=vocals`) + broadcast chain (`-14.0 LUFS`, `-1.5 dBTP`). Install the official `k2-fsa/OmniVoice` engine (`pip install omnivoice`, ~2.5 GB VRAM on T4) and save a reusable `my_voice_profile.pt` prompt; optionally serve `omnivoice-demo --ip 127.0.0.1 --port 8001` tunneled privately via `colab ssh -s demo2-audio --proxy-mode`. Remind user that default `k2-fsa/OmniVoice` weights are `CC-BY-NC` (personal/non-commercial).
- **Demo 3 (Horizontal -> 3 Vertical Shorts):** Transcribe with `faster-whisper` (`large-v3-turbo`, CUDA `float16`, `word_timestamps=True`). Cut ONLY on clean pauses with +80ms lead-in and +100-150ms consonant-tail padding. Smooth face center with EMA filtering + dead-zone clamping into `1080x1920`. Burn safe-zone `.ass` active-word captions (`#FACC15` highlight) and generate 3-up `shorts_preview.png`.
- **Demo 4 (Private Invoice OCR -> CSV/Excel):** Rasterize PDFs at 250-300 DPI (`pypdfium2`/`pymupdf`) and run CUDA `EasyOCR` inside `/tmp/private_ocr_work/` on the user's own Colab VM. Verify `Decimal` math (`sum(line_items) == subtotal` and `subtotal + tax == total_due`), flag any confidence `< 0.80` or mismatch, export `expenses_summary.csv`, `expenses_summary.xlsx`, and `extracted_notes/*.md`, wipe temp files, and stop the VM.
- **Demo 5 (Cloud Video Edit + Privacy Blur + Higgsfield MCP):** Unpack Screen Studio tracks locally (`ffmpeg -c copy`). Stage 2 on Colab: `faster-whisper large-v3` + `Demucs` + `-14.0 LUFS` single-pass master. Stage 3 locally: build `edit_plan.json` (1.1x hook, 1.0x body, zooms, cards, optional Higgsfield MCP B-roll). Stage 4 on Colab: chunked SHA-256 upload, CUDA `EasyOCR` privacy blur (balances, emails, key names, key prefixes), single-pass CUDA compositor + `h264_nvenc` outputting 4K master, 1080p preview, and 16-frame QC sheet.
- **Demo 6 (Sculta + Blender 4.2.3 LTS + Photoreal + Higgsfield + 4K 60fps):**
  - Author `work/model_3d.forma` and evaluate locally (zero GPU) with `npx -y sculta-3d eval --strict --unit m --scene --out output/model_3d.glb --render output/model_4view.png --draw work/model_3view.svg work/model_3d.forma`.
  - On Colab, ALWAYS install official **Blender 4.2.3 LTS** (`blender-4.2.3-linux-x64.tar.xz`), enable ONLY ONE Cycles compute device (`CUDA` on T4, `OPTIX` on L4/A100), and **ALWAYS set `sc.cycles.denoiser = "OPENIMAGEDENOISE"` with `denoising_use_gpu = True`, `denoising_prefilter = "FAST"`, `denoising_input_passes = "RGB_ALBEDO"`** (NEVER `OPTIX` denoiser, which crashes Colab T4!). Use `scripts/blender_colab_423_template.py`.
  - For photoreal stills, use `gpt-image-2.6-sunburst` (`1536x1024`, `quality="high"`, do NOT send `input_fidelity`) passing Shot 01's approved photoreal image as an anchor reference alongside Shots 02-06.
  - Animate all 6 stills in parallel via Higgsfield MCP (`magi_2`, 5s, 1080p, 16:9, audio off), stitch with 0.35s crossfades, upscale back to 4K 60fps on Colab with `scripts/shared_upscale_4k60.py`, and assemble the 1080p dark-mode 3D-vs-Photoreal split-screen reel (3.0s sweeps paired with 3.0s photoreal clips).
