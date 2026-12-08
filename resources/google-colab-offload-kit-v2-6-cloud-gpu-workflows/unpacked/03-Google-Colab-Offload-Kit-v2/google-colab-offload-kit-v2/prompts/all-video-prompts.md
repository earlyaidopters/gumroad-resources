# Google Colab Offload Kit v2: All 10 Ultra-Detailed Master Prompts

Public Read-Only Demo Showcase (Google Drive): https://drive.google.com/drive/folders/1TI9UXaZFHikZRF_RIGLFG531XapF_ppu

Open `google-colab-offload-kit-v2/` in Antigravity, Claude Code, Codex, or T3 Code (`CLAUDE.md` and `AGENTS.md` auto-load the technical guardrails), paste Prompt 00 first, then paste any production workflow prompt below.

---

## Prompt 00: Master Setup, MCP Connectors, Slot-Lock & Billing Guardrail

*Unzip 03-Google-Colab-Offload-Kit-v2.zip, open google-colab-offload-kit-v2/ in Antigravity, Claude Code, Codex, or T3 Code, and paste this prompt first.*

```text
You are configuring my Google Colab Offload Kit v2 inside this workspace so I can offload heavy GPU workloads directly from chat using the Google Colab compute units already bundled in my Gemini plan.

Read START-HERE.md, CLAUDE.md, and mcp-configs/mcp-setup-reference.md first, then execute this end-to-end onboarding checklist step by step:

1. Environment & Platform Audit:
   - Check my OS, architecture, Python version (google-colab-cli requires macOS/Linux/WSL with Python 3.12+ or uv), Node.js/npx version (needed for zero-GPU local Sculta 3D, formerly Forma), and ffmpeg availability.
   - If I am on native Windows, guide me cleanly to either WSL or the direct remote Colab MCP URL instead of failing on pip/uv.

2. Google Colab CLI & Remote MCP Setup:
   - Install google-colab-cli (`uv tool install google-colab-cli` or `pip install google-colab-cli`) if missing.
   - Run `colab usage` to complete the one-time browser OAuth sign-in against the Google account holding my paid Gemini plan (fall back to 4-scope gcloud ADC only if headless).
   - If my AI client supports remote MCP servers (Claude Desktop/Code, Antigravity, Codex, Cursor), show me the exact config or connector step for `https://colaboratory.googleapis.com/mcp`. If I am using T3 Code, confirm that T3 Code inherits my existing Claude/Antigravity/Codex MCP plugins automatically.
   - Convert my remaining Compute Units into exact dollars at Google's standalone PAYG rate (`100 CU = $9.99`, roughly 10 cents/CU) and explain the zero-surprise-charges guardrail: exhausting monthly plan units drops Colab back to the free tier until my next billing cycle and never auto-bills my card.

3. Concurrency, Slot-Lock & Retry Resilience Setup:
   - Inspect `scripts/colab_slot_lock.py` and verify how it caps concurrent Colab GPUs at 2 slots while using isolated `--config /tmp/colab_<tag>.json` state files so parallel threads never clobber session state.
   - Confirm our permanent workspace policy: always try `--gpu L4` (24 GB, ~2.33 CU/hr) with automatic fallback to `--gpu T4` (15 GB, ~1.24 CU/hr) in a retry loop on temporary 503 capacity errors, and ALWAYS wrap every run in `try/finally` calling `colab stop -s <session>`.

4. Live 5-Second Cloud GPU Verification:
   - Boot a named test session (`colab new -s verify-kit-v2 --gpu T4`), run `colab exec -s verify-kit-v2 -f scripts/gpu_speed_test.py`, capture the GPU name, VRAM, and FP16 speedup vs CPU, then immediately run `colab stop -s verify-kit-v2` and verify `colab sessions` shows 0 active GPUs.

5. Optional Toolchain Readiness Check:
   - Test `npx -y sculta-3d --version` locally (Sculta, formerly Forma; zero GPU, runs in milliseconds) for Demo 6 CAD modeling.
   - Ask if I want to connect Higgsfield MCP (for Demo 5 custom B-roll and Demo 6 photoreal video animation) and optional local Blender MCP, and provide the exact connector checklist if yes.

Finish with a clean summary table showing: Remaining Colab Balance (CU and USD), Verified GPU & Speedup, Sculta 3D Status, Active GPUs Remaining (must be 0), and which of the 6 workflows I want to run first.
```

---

## Prompt 01: Demo 1: 4K 60fps Video Upscaling & Neural Face Restoration

*Drop a low-res or blurry clip into workspace-folders/old-video/ before running. Verified Colab L4 run: 1m 59s, 0.8 cents.*

```text
Restore the blurry video clip inside `workspace-folders/old-video/` to crisp 4K (3840x2160) at 60 frames per second strictly on my Google Colab GPU. Do not fall back to local CPU or local GPU resizing.

Follow this exact production pipeline:

1. Input Inspection & Audio Preservation:
   - Probe the source clip locally with `ffprobe` and log width, height, frame rate, duration, codec, and audio stream properties.
   - Preserve the original audio track cleanly (lossless stream copy `-c:a copy` if AAC, or 48kHz stereo AAC 192k re-encode) and verify zero A/V drift on the final mux.

2. Colab GPU Allocation & Resilience:
   - Wrap the run with `scripts/colab_slot_lock.py` and an isolated `--config /tmp/colab_demo1_upscale.json`.
   - Request `--gpu L4` (24 GB VRAM) first; if Colab returns temporary capacity/503, retry cleanly and fall back to `--gpu T4` (15 GB VRAM) with tiled inference (`--tile 512`) to prevent CUDA OOM.
   - Always wrap execution in `try/finally` so `colab stop -s demo1-upscale` executes even on error, and confirm 0 active sessions afterward.

3. Neural Super-Resolution + Natural Face Restoration (Blurry Source Stage):
   - Extract source frames losslessly on the Colab VM.
   - Restore every blurry frame with `RealESRGAN_x4plus` on CUDA (real neural detail reconstruction rather than plain bicubic scaling).
   - For frames containing human faces, run `GFPGAN v1.4` (or `CodeFormer` with fidelity weight `w=0.7`) and blend restored faces at 80% restored / 20% original upscaled texture so skin pores, eyes, and hair look sharp without plastic AI smoothing.
   - Reassemble the restored neural frames preserving aspect ratio (letterbox/pad cleanly if non-16:9).

4. Smooth 60fps Optical-Flow Interpolation & Hardware Encode:
   - Pass the neurally restored clip through GPU optical-flow frame interpolation (RIFE or PyTorch RAFT optical flow via `scripts/shared_upscale_4k60.py`, skipping flow-warping across hard scene cuts where mean flow >= 28px to prevent ghosting, preserving aspect ratio and muxing the source audio track) to output constant `60 fps` at `3840x2160`.
   - Encode with NVIDIA hardware `h264_nvenc` (`-preset p5 -cq 18 -pix_fmt yuv420p -movflags +faststart`; fallback `libx264 -crf 17`).

5. Visual Proof & Honest Quality Check:
   - Build a 1080p side-by-side split-screen comparison video (`before_after_comparison.mp4`) with left = `Original` and right = `Restored 4K 60fps`, crisp center divider, and top pill labels.
   - Build a high-res zoomed crop sheet (`before_after_zoom.png`) showing both a tight face crop and a tight text/UI crop so I can inspect restoration quality and spot any tiny unreadable subtext honestly.
   - Download `restored_4k_60fps.mp4`, `before_after_comparison.mp4`, and `before_after_zoom.png` into `workspace-folders/finished/demo1_upscale/`.

Finish by verifying the final file with `ffprobe`, embedding the zoom sheet inline, and printing a receipt table: Source Specs | Output Specs | GPU Used | Wall Time | Estimated Cost in Cents (`L4 = 23.3c/hr`, `T4 = 12.4c/hr`) | Active GPUs Remaining (0).
```

---

## Prompt 02: Demo 2: Private OmniVoice Cloning & Broadcast Audio Cleanup

*Place a noisy recording and a clean 30-second voice sample inside workspace-folders/voice/. Uses the live official k2-fsa/OmniVoice engine (replacing the removed third-party VoiceStudio wrapper). Verified Colab T4 runs: Demucs 44s (0.15c) + OmniVoice clone (~2c).*

```text
Run a two-part private audio engineering pipeline strictly on my Google Colab GPU using the files in `workspace-folders/voice/`: first rescue my noisy recording into clean broadcast vocals, then run the open-source `k2-fsa/OmniVoice` engine (`https://github.com/k2-fsa/OmniVoice`) privately on Colab to clone my voice from my 30-second sample and read a custom script.

Execute these exact stages:

1. Colab GPU Session & Reference Clip Prep:
   - Wrap the job with `scripts/colab_slot_lock.py` and `--config /tmp/colab_demo2_audio.json`, booting `--gpu T4` (retry with `--gpu L4` on capacity errors). Always stop the session inside `finally:` when finished.
   - Inspect both input clips locally with `ffprobe` (`noisy_recording.*` and `voice_sample_30s.*`). Normalize the reference voice sample to mono 48kHz WAV, trim dead silence at the edges, and confirm clean 20 to 35 second spoken duration with zero clipping.

2. Stage A: Demucs Vocal Isolation & Broadcast Mastering:
   - Upload `noisy_recording.*` to Colab and run Meta's `demucs` (`htdemucs`, `--two-stems=vocals` on CUDA) to strip loud background music, room hum, and ambient noise cleanly from my spoken voice.
   - Apply a gentle broadcast vocal chain in ffmpeg: 80 Hz high-pass filter, subtle presence/de-ess control, gentle 2.5:1 dynamic compression, and two-pass EBU R128 loudness normalization targeting `-14.0 LUFS` integrated loudness and `-1.5 dBTP` true peak.
   - Export 48kHz 24-bit PCM `clean_vocals.wav` AND a matching loudness-aligned `before_noisy_reference.wav` so A/B playback comparisons are fair.

3. Stage B: Private OmniVoice Cloning & Optional Web UI on Colab:
   - Install the official `omnivoice` package (`pip install omnivoice` or `pip install git+https://github.com/k2-fsa/OmniVoice.git`) while keeping Colab's preinstalled CUDA PyTorch intact (~2.5 GB VRAM on T4, 600+ languages).
   - Using OmniVoice's Python API (`OmniVoice.from_pretrained("k2-fsa/OmniVoice", device_map="cuda:0", dtype=torch.float16)`), encode my 30-second reference WAV once into a reusable saved voice profile (`prompt = model.create_voice_clone_prompt(ref_audio="voice_sample_30s.wav")`, `prompt.save("my_voice_profile.pt")`).
   - Synthesize my target script (`[PASTE YOUR SCRIPT HERE]`) with `model.generate(...)`, write `cloned_voice_raw.wav` (`24 kHz`), and loudness-match to `-14.0 LUFS` as `cloned_voice.wav`.
   - Optional interactive UI mode: if I ask to open the live web UI in my browser, run `omnivoice-demo --ip 127.0.0.1 --port 8001` on Colab and open an encrypted local SSH tunnel (`colab ssh -s demo2-audio --proxy-mode`, forwarding local port `8001` to remote `127.0.0.1:8001`) so the UI stays 100% private to my laptop.

4. Download, Cleanup & License Reminder:
   - Download `clean_vocals.wav`, `before_noisy_reference.wav`, `cloned_voice.wav`, and `my_voice_profile.pt` into `workspace-folders/finished/demo2_audio/`.
   - Verify every WAV file with `ffprobe` (sample rate, channels, duration, LUFS peak check).
   - Close any SSH tunnel, run `colab stop -s demo2-audio`, and verify 0 active GPUs.
   - Include an explicit license reminder in the receipt: default OmniVoice weights are licensed `CC-BY-NC` (free for personal use; verify commercial licensing before client delivery).

Print a summary table showing Stage | Input Duration | Colab Time | Loudness (LUFS) | Cost in Cents | Active GPUs (0).
```

---

## Prompt 03: Demo 3: One Horizontal Video Into 3 Vertical 9:16 Shorts

*Drop a horizontal talking-head video into workspace-folders/video/. Verified Colab T4 run: 42s transcribe + 124s render = 2m 46s, 0.58 cents.*

```text
Take the horizontal 16:9 video in `workspace-folders/video/` and automatically convert it into 3 ready-to-post vertical 9:16 Shorts (`1080x1920`) strictly on my Google Colab GPU.

Execute this complete pipeline with zero shortcuts:

1. Colab GPU Boot & Word-Level Transcription:
   - Wrap execution with `scripts/colab_slot_lock.py` and `--config /tmp/colab_demo3_shorts.json`, requesting `--gpu T4` (fallback `--gpu L4`), with `try/finally` guaranteeing `colab stop -s demo3-shorts`.
   - Upload the source video and transcribe every spoken word using `faster-whisper` (`large-v3-turbo`, CUDA `float16`, `word_timestamps=True`, VAD filter enabled) and save the full word-timestamp JSON.

2. Hook Scoring & Clean-Pause Boundary Selection:
   - Analyze the timestamped transcript to select the 3 highest-retention, completely self-contained spoken moments (each 20 to 35 seconds long) that open with a strong curiosity hook, contrarian claim, or concrete payoff and land on a clean closing sentence.
   - Cut ONLY on natural sentence pauses: pad start by 80ms before the first word and pad end by +100ms to +150ms after the final word so consonant tails and breaths are never clipped.
   - Reject any candidate segment that starts mid-thought, refers to an unseen visual without context, or overlaps another selected Short.

3. Smooth Active-Speaker Face Tracking (`1080x1920` Crop):
   - For each of the 3 selected clips, run frame-by-frame face detection (OpenCV DNN YuNet / MediaPipe Face Detection) to compute the speaker's horizontal center `cx`.
   - Apply an exponential moving average (EMA) low-pass filter plus dead-zone clamping (`+/- 18px`) so the vertical `9:16` crop stays smoothly locked on the speaker's face with zero robotic jitter, falling back smoothly to the last valid face position during brief turns or blinks.
   - Scale and crop cleanly to `1080x1920` (or framed portrait card with subtle gradient backdrop if matching a branded vertical layout).

4. Safe-Zone Active-Word Captions (`.ass` Burn-In):
   - Generate stylized `.ass` subtitles grouped into punchy 2 to 4 word chunks synced directly to Whisper word timestamps.
   - Use bold clean sans-serif typography with crisp dark outline + subtle shadow, highlighting the currently spoken word in vibrant gold/yellow (`#FACC15`) while surrounding words stay crisp white.
   - Enforce platform safe-zone margins: position captions in the lower-middle safe band (`y` ~72% to 78% of frame height, well above TikTok/Reels/Shorts bottom description chrome and clear of right-edge engagement buttons).

5. GPU Hardware Encoding, QC Contact Sheet & Receipt:
   - Normalize each Short's audio to `-14.0 LUFS` (`48kHz AAC 192k`) and render with `h264_nvenc` (`-preset p5 -cq 19 -pix_fmt yuv420p -movflags +faststart`).
   - Generate a 3-up horizontal preview contact sheet (`shorts_preview.png`) displaying a clean mid-speech captioned frame from Short 1, Short 2, and Short 3 side by side so I can visually inspect framing and caption legibility.
   - Download `short_01.mp4`, `short_02.mp4`, `short_03.mp4`, `shorts_preview.png`, and `shorts_manifest.json` into `workspace-folders/finished/demo3_shorts/`, stop the Colab GPU, and verify 0 active sessions.

Embed `shorts_preview.png` inline and print a summary table: Short # | Opening Hook Line | Timestamp Range | Duration | Render Time | Cost in Cents.
```

---

## Prompt 04: Demo 4: Private Scanned PDFs & Legal Invoices to Verified CSV/Excel

*Drop flat unhighlightable scanned PDFs into workspace-folders/invoices/. Verified Colab T4 run: 10 PDFs read in 12.7s / 51.6s total, 0.18 cents.*

```text
Extract structured financial and contract data from every scanned PDF inside `workspace-folders/invoices/` strictly inside my own Google account on an ephemeral Google Colab GPU. Never send any document to an external SaaS OCR API or third-party cloud endpoint.

Follow this privacy-first extraction and mathematical audit workflow:

1. Ephemeral Colab Isolation & Privacy Contract:
   - Wrap execution with `scripts/colab_slot_lock.py` and `--config /tmp/colab_demo4_ocr.json`, booting `--gpu T4` (fallback `--gpu L4`).
   - Store uploaded files strictly inside `/tmp/private_ocr_work/` on the ephemeral Colab VM, delete `/tmp/private_ocr_work/` before exit, and guarantee `colab stop -s demo4-ocr` inside `finally:` so Google wipes the VM completely when finished.
   - Optional PII Redaction Mode: if I pass `--redact-pii`, generate a local-only `redaction_map.json` replacing client names, personal emails, street addresses, and account numbers with deterministic placeholders (`[CLIENT_01]`, `[EMAIL_01]`) in a separate anonymized export so I can draft proposals safely and restore real names locally at the end.

2. High-DPI Rasterization & CUDA GPU OCR:
   - Render every page of every PDF at 250 to 300 DPI via `pypdfium2` or `pymupdf` (`fitz`) so dense tabular numbers and small tax lines remain crisp.
   - Run local GPU-accelerated OCR (`EasyOCR` with `gpu=True` or `RapidOCR` CUDA ONNX) across every rasterized page, recording OCR confidence scores per text box and per-page inference latency.

3. Strict Schema Extraction & Automated OCR Sanity Fixes:
   - Parse every document into a strict validated JSON schema:
     `{ "file": str, "vendor": str, "invoice_no": str, "date": "YYYY-MM-DD", "currency": str, "line_items": [{"description": str, "amount": float}], "subtotal": float, "tax_rate": str, "tax": float, "total_due": float, "avg_confidence": float, "ocr_fixes": int, "math_verified": bool, "flags": [str] }`
   - Automatically detect and log common OCR currency confusions (such as `S` read instead of `$`, `O` instead of `0`, or missing decimal separators) in `ocr_fixes`, preserving the raw OCR trace in the per-file audit note.

4. Mathematical Reconciliation Gate (Zero Silent Errors):
   - For every single invoice, verify TWO equations to exact cent precision (`Decimal` arithmetic, never raw float rounding):
     a) `sum(line_items.amount) == subtotal`
     b) `round(subtotal + tax, 2) == total_due`
   - If any equation fails OR any field has OCR confidence below `0.80`, set `math_verified = false`, append a clear diagnostic entry to `flags`, and highlight that row for human review rather than guessing silently.

5. Clean Deliverables & Grand Total Verification:
   - Export:
     a) One clean master CSV (`expenses_summary.csv`) with a verified `GRAND TOTAL` summary row.
     b) One formatted Excel workbook (`expenses_summary.xlsx`) with frozen header row, currency formatting, auto-fitted columns, and conditional yellow highlight on any flagged row.
     c) Individual Markdown audit sheets (`extracted_notes/invoice_XX.md`) showing every line item, math check result, OCR fixes applied, and per-file GPU read time.
   - Download all outputs to `workspace-folders/finished/demo4_invoices/`, wipe remote temp files, shut down `demo4-ocr`, and verify 0 active GPUs.

Print a clean Markdown table listing every file, vendor, invoice #, subtotal, tax, total due, math check status, grand total across all PDFs, OCR read time, total wall time, and cost in cents.
```

---

## Prompt 05: Demo 5: Cloud Video Editing, Privacy OCR Blur & Higgsfield MCP B-Roll

*Modeled on a verified 4-minute 4K Screen Studio Colab L4 benchmark (10.12 cents clean run; 4 min active GPU encode vs ~21 min CPU-only laptop).*

```text
Edit and render my multi-track Screen Studio or talking-head recording inside `workspace-folders/video/` into a polished 4K master and 1080p preview by offloading the heavy AI transcription, vocal cleanup, privacy blur sweep, and hardware video compositing onto my Google Colab GPU, while orchestrating custom B-roll via Higgsfield MCP.

Execute this staged production pipeline:

1. Stage 1 (Local, Zero GPU): Lossless Track Unpack:
   - Unpack separate display/screen, 4K webcam, and microphone tracks with `ffmpeg -c copy` (zero re-encoding loss). Verify sync offsets and audio channels (handle mono left-channel Scarlett/interface recordings cleanly by extracting the active channel to centered mono).

2. Stage 2 (Colab L4/T4): Word-Level Transcript & Broadcast Audio Cleanup:
   - Wrap Colab runs with `scripts/colab_slot_lock.py` and `--config /tmp/colab_demo5_edit.json` (prefer `--gpu L4`, fallback `--gpu T4`, strict `finally: colab stop`).
   - Upload ONLY the lightweight mic audio first. Run `faster-whisper large-v3` (CUDA `fp16`) with word-level timestamps AND `Demucs` vocal isolation + EQ/de-ess/compression + single-pass `-14.0 LUFS` / `-1.5 dBTP` mastering.
   - Download the timestamped transcript JSON and cleaned vocal track locally, then stop Stage 2 GPU so zero compute burns during editorial planning.

3. Stage 3 (Local Editorial Cut Audit + Optional Higgsfield MCP B-Roll):
   - Audit the transcript top-to-bottom and bottom-to-top to build `edit_plan.json`:
     - Cut retakes, false starts, and dead air (>350ms pauses) while keeping intact consonant tails (+60 to 120ms) and natural breath cadence.
     - Apply `1.1x` pacing on the opening hook (first 20 to 30s) and `1.0x` on body segments and outside clips.
     - Map layout switches (full 4K face cam for verdicts/hooks, rounded-corner right portrait beside locked-zoom screen demo for walkthroughs, clean click-anchored zooms, and motion callout cards via HyperFrames or composited graphics).
   - Optional Custom B-Roll via Higgsfield MCP: for up to 2 conceptual beats where static talking head would drag, call my connected Higgsfield MCP (`magi_2`, 5s, 1080p, 16:9) to generate bespoke non-formulaic B-roll clips and splice them at `1.0x` in `edit_plan.json`.
   - Do not delete more than 5 seconds of approved speech without showing me a cut-diff table first.

4. Stage 4 (Colab L4/T4): Privacy OCR Sweep + Single-Pass 4K/1080p GPU Render:
   - Upload the 4K webcam and screen recording in chunked SHA-256 verified parts alongside `edit_plan.json`.
   - Run a CUDA `EasyOCR` privacy sweep across screen frames to automatically detect and Gaussian-blur sensitive tokens (account balances, email addresses, API key names, key prefixes like `sk-`, billing rows, tokens) with padded bounding boxes and temporal hold across neighboring frames.
   - Composite all layouts, zooms, blurs, and cards in one CUDA pass encoding BOTH `edited_master_4k.mp4` (`3840x2160`, `h264_nvenc -preset p5 -cq 18`) and `edited_preview_1080p.mp4` (`1920x1080`), muxing the single-pass `-14.0 LUFS` audio master.
   - Generate a 16-frame contact sheet (`edit_qc_sheet.jpg`) covering every layout transition, zoom, card, and privacy blur for visual QC.

5. Download, Shutdown & Stage-by-Stage Benchmark Table:
   - Download the 4K master, 1080p preview, QC contact sheet, and `benchmark_table.md` (NEVER expose personal account compute-unit balances in public exports) into `workspace-folders/finished/demo5_edit/`.
   - Confirm `colab stop` and 0 active sessions. Embed `edit_qc_sheet.jpg` inline and print a stage-by-stage table: Stage | Wall Time | GPU | Cost in Cents | Render Speed vs CPU-Only Laptop.
```

---

## Prompt 06A: Demo 6 (Stages 1-2): Sculta 3D CAD (Formerly Forma) + Headless Blender 4.2.3 on Colab

*Note: Forma was renamed Sculta (sculta-3d) on GitHub/npm. Exact production recipe avoiding the Colab T4 OptiX denoiser crash. Sculta builds geometry locally in under 40ms; Colab renders 6 plates + 2 hero stills + 6 sweeps for ~2.2 cents.*

```text
Build a 100% original, watermark-free 3D architectural or product scene from my brief or attached floor plan using Sculta (formerly Forma, `sculta-3d`) locally with zero GPU, then render clean 1080p camera plates, hero stills, and animated 3D camera sweeps strictly on my Google Colab GPU using Blender 4.2.3 LTS.

Project Brief / Attached Reference: [DESCRIBE YOUR ROOM, BUILDING, BOOTH, OR PRODUCT, OR ATTACH A 2D FLOOR PLAN / SKETCH]

Follow these non-negotiable engineering rules:

1. Stage 1 (Local, Zero GPU): Watertight Sculta CAD + 2D Blueprint:
   - Author clean parametric CAD source (`work/model_3d.forma`) in real-world meters (`--unit m`) with crisp architectural/industrial proportions, distinct named material groups, and zero intersecting/clipping geometry (verify with `clearance()`).
   - Evaluate with: `npx -y sculta-3d eval --strict --unit m --scene --out output/model_3d.glb --render output/model_4view.png --draw work/model_3view.svg work/model_3d.forma` and record local millisecond execution time.
   - Generate a crisp publication-grade 2D technical blueprint (`output/blueprint.png`) with clean dimension labels and zero overlapping text. Visually inspect `output/model_4view.png` and `output/blueprint.png` before touching Colab.

2. Stage 2 (Colab GPU): Battle-Tested Blender 4.2.3 LTS Cycles Pipeline:
   - Wrap the Colab run with `scripts/colab_slot_lock.py` and an isolated `--config /tmp/colab_demo6_3d.json`, requesting `--gpu L4` first (fallback `--gpu T4`), with `try/finally` guaranteeing `colab stop` and 0 active sessions.
   - Install official Blender 4.2.3 LTS on the Colab VM (`https://download.blender.org/release/Blender4.2/blender-4.2.3-linux-x64.tar.xz`) using `scripts/blender_colab_423_template.py` as your base.
   - CRITICAL GPU STABILITY RULES (DO NOT DEVIATE):
     a) Enable ONLY ONE Cycles compute device (`CUDA` on T4, or `OPTIX` on L4/A100; explicitly disable all other devices and CPU so devices never contend).
     b) ALWAYS set `sc.cycles.denoiser = "OPENIMAGEDENOISE"`, `sc.cycles.denoising_use_gpu = True`, `sc.cycles.denoising_prefilter = "FAST"`, and `sc.cycles.denoising_input_passes = "RGB_ALBEDO"`. NEVER set `sc.cycles.denoiser = "OPTIX"` (Colab T4 lacks `libnvoptix` denoiser and crashes immediately).
     c) Set color management to `AgX` (`AgX - Medium High Contrast`), enable `use_persistent_data = True` and `use_adaptive_sampling = True`.
   - Import `output/model_3d.glb`, apply clean neutral architectural/studio shaders (warm neutral lighting, crisp glass/wood/stone/metal roughness separation, clean world sky or studio cyclorama), and verify zero wall clipping on every camera frustum.

3. Required 3D Render Outputs:
   - 6 Camera Plates (`plates_3d/plate_01.png` .. `plate_06.png`): `1920x1080` PNG, `64 samples`, `adaptive_threshold = 0.025`, `max_bounces = 5` (covering establishing hero, key interiors/details, and aerial/cutaway angle).
   - 2 Hero 3D Stills (`hero_01.png`, `hero_02.png`): `1920x1080` PNG, `96 samples` (e.g., architectural cutaway dollhouse or exploded product hero).
   - 6 Animated 3D Sweeps (`sweeps_3d/sweep_01.mp4` .. `sweep_06.mp4` + stitched `all_3d_sweeps.mp4`): `1280x720`, 72 frames @ `24fps` (3.0s smooth dolly/orbit per angle matching 3.0s split-screen chapters), `10 samples`, `adaptive_threshold = 0.06`, `max_bounces = 3`.

4. Visual QC Gate & Cost Receipt:
   - Download all plates, hero stills, and sweeps, build a contact sheet (`plates_3d_qc.jpg`), stop the Colab GPU, and inspect EVERY plate for clipping, dark framing, or floating objects before running Prompt 06B.
   - Print a table: Stage | Resolution & Samples | Active Render Time | Total Session Time | Cost in Cents | Active GPUs (0).
```

---

## Prompt 06B: Demo 6 (Stages 3-4): Photoreal Stills + Higgsfield MAGI-2 + Colab 4K60

*Run after approving the 6 Blender 3D plates from Prompt 06A. Keeps Colab compute (~2.1c for 4K60) clearly separated from paid image/video API credits.*

```text
Take the 6 approved 1080p Blender 3D camera plates (`plates_3d/plate_01.png` .. `plate_06.png`) and 3D sweeps from Prompt 06A and finish the commercial pipeline: hyper-photoreal image conversion, Higgsfield MCP video animation, Colab GPU 4K 60fps upscaling, and a 3D-vs-Photoreal split-screen showcase reel.

Execute Stages 3 and 4 with strict visual QC gates:

1. Stage 3: Hyper-Photoreal Stills (Anti-CGI Realism Contract):
   - Convert each 3D plate (`plate_01.png` .. `plate_06.png`) into an editorial photograph via OpenAI image edits (`POST https://api.openai.com/v1/images/edits`, `model="gpt-image-2.6-sunburst"`, `size="1536x1024"`, `quality="high"`, `output_format="png"`, `n=1`; do NOT send `input_fidelity` on Sunburst).
   - Anchor Consistency Lock: Generate and inspect `photoreal_01.png` first. Once approved, pass BOTH `plate_0X.png` AND `photoreal_01.png` as `image[]` references for shots 02 through 06 so daylight color temperature, wood/stone/metal finishes, and brand atmosphere remain 100% cohesive across every angle.
   - Enforce the Anti-CGI Realism Contract in every image prompt: real full-frame camera optics (Canon EOS R5 with 24mm TS-E tilt-shift for architecture or 85mm macro for hardware/CPG), neutral 5200K to 5600K natural light or authentic softbox lighting, subtle real sensor grain, tactile surface micro-texture (natural wood pores, brushed metal grain, travertine pits, real linen weave, authentic glass reflections). ZERO golden-hour orange wash, ZERO HDR halos, ZERO synthetic CGI gloss, ZERO watermarks, and strict 1-to-1 preservation of the 3D plate's geometry and camera framing.
   - Build `3d_to_photoreal_sheet.jpg` (all 6 side-by-side pairs) and `photoreal_grid.jpg` (2x3 grid). Visually inspect every still against its 3D plate; regenerate any shot that looks CGI or drifts from the geometry (max 1 retry per shot).

2. Stage 4A: Parallel Motion Animation via Higgsfield MCP (`magi_2`):
   - Using my connected Higgsfield MCP, upload all 6 approved photoreal PNGs unaltered as `start_image` and submit 6 parallel `magi_2` jobs (`duration: 5`, `resolution: "1080p"`, `aspect_ratio: "16:9"`, `generate_audio: false`, prompt enhancement off).
   - Prompt subtle, physically grounded camera motion matching each corresponding Blender sweep (gentle forward dolly, slow architectural parallax pan, subtle steam/foliage/light-shimmer motion; zero morphing walls or warped typography).
   - Extract start (`0.05s`), mid (`2.60s`), and end (`5.10s`) frames into `video_clips/photoreal_clips_qc.jpg` and visually inspect all 6 clips before stitching. Stitch verified clips with `0.35s` crossfades into `photoreal_tour_raw.mp4` (`1920x1080`, `25fps`, ~29.4s).

3. Stage 4B: Colab GPU 4K 60fps Master + 3D-vs-Photoreal Split-Screen Reel:
   - Upload `photoreal_tour_raw.mp4` and `scripts/shared_upscale_4k60.py` to my Google Colab GPU (wrapped in `scripts/colab_slot_lock.py` + `--config /tmp/colab_demo6_4k60.json`, `--gpu L4` or `T4`, guaranteed `finally: colab stop`).
   - Run `shared_upscale_4k60.py` to interpolate 25fps -> 60fps via PyTorch RAFT optical flow, sharpen/upscale cleanly to `3840x2160` preserving aspect ratio, and encode `master_4k_60fps.mp4` with `h264_nvenc` (`-preset p5 -cq 18`). Download, verify with `ffprobe`, and confirm 0 active Colab sessions.
   - Build a clean dark-mode `1920x1080` side-by-side comparison reel (`3d_vs_photoreal_split.mp4`, 18s = 6 chapters x 3.0s) pairing each 3.0s Blender 3D sweep on the left with the first 3.0s of its matching photoreal `MAGI-2` clip on the right, with clean chapter titles and zero aspect cropping.

Finish with a transparent receipt separating bundled Google Colab cost (cents) from external paid API usage (GPT Image stills + Higgsfield credits used).
```

---

## Prompt 06C: Demo 6 Commercial Vertical Plug-In Briefs (6 Ready-to-Swap Templates)

*Paste any single vertical brief below into Prompt 06A + 06B (swap in your brand name, dimensions, or product) to reproduce all 6 commercial showcases.*

```text
Choose ONE commercial vertical brief below and execute it end-to-end using Prompt 06A (Sculta local 3D + Blender 4.2.3 on Colab) followed by Prompt 06B (GPT Image photoreal + Higgsfield MAGI-2 + Colab 4K 60fps):

[OPTION 1 - TRADE SHOW BOOTH PRE-VIZ (20x20 FT PAVILION)]
Build a 20x20 ft (6.1m x 6.1m) island trade show booth for [BRAND NAME] featuring an overhead suspended black-and-LED rigging banner, a hero curved keynote LED demo wall, 4 freestanding interactive kiosk pedestals with angled displays, a front reception desk, and a slatted warm-oak semi-private VIP meeting lounge in the rear. Shoot 6 plates: aisle approach, keynote LED wall, demo kiosks, VIP lounge interior, rear corner sightline, and high aerial island overview. Render convention-hall polished concrete floors, exposed truss ceiling lighting, and subtle background trade-show booths.

[OPTION 2 - REAL ESTATE FLOOR PLAN TO 4K PROPERTY TOUR]
[Attach 2D floor plan] Build a clean two-level residential home in Sculta preserving every room dimension, stair placement, window opening, and exterior massing from the attached blueprint (zero overlapping walls). Render a 3D architectural dollhouse cutaway hero still PLUS 6 camera plates (front exterior facade, living room, dining room + floating stair, kitchen island, primary bedroom, and backyard patio). Stage all 6 plates in cohesive crisp overcast/daytime architectural photography (natural white oak, travertine, matte black window mullions, real foliage outside every window).

[OPTION 3 - CAFE / RETAIL BUILD-OUT WITH 3 FINISH PACKAGES]
Build a commercial specialty coffee shop lease space in Sculta (fluted service bar, pastry vitrine, dual-group espresso bar, wall menu board, slatted acoustic ceiling, communal oak table, storefront glazing). Render 1 hero camera angle on Colab, then generate 3 distinct photoreal finish configurator packages locked to the exact same camera and geometry: Package A (Warm Oak, Honed Travertine, Exposed Brick), Package B (Smoked Walnut, Verde Marble, Charcoal Plaster), Package C (Gallery White Limewash, Honed Concrete, Brushed Steel), and assemble a 3-up client comparison sheet plus a 4K walkthrough of the winning finish.

[OPTION 4 - FURNITURE CATALOG 4-SKU FINISH CONFIGURATOR]
Model a single architectural lounge chair or furniture piece in Sculta with accurate joinery, angled timber legs, and beveled seat/back cushions. Render 1 studio 3/4 Blender plate plus 5 detail/environment plates on Colab. From the single studio plate, generate 4 catalog SKU finishes with zero studio reshoot (SKU A: Natural White Oak + Oat Boucle, SKU B: American Walnut + Cognac Saddle Leather, SKU C: Ebonized Black Ash + Charcoal Wool, SKU D: Natural Cherry + Moss Olive Linen) arranged into a 2x2 e-commerce configurator sheet plus a 4K turntable ad.

[OPTION 5 - HARDWARE / APPLIANCE EXPLODED 3D COMMERCIAL]
Model a precision countertop espresso machine or hardware product in Sculta with separate modular sub-assemblies (chassis, group head, portafilter, drip tray, steam wand, rotary dials, water reservoir). Render both an assembled studio hero AND an exploded-view 3D hero plate showing internal component separation, then run 6 macro/hero photoreal passes (brushed stainless steel, knurled aluminum, walnut handles, real espresso crema and steam) animated into a 4K 60fps launch commercial.

[OPTION 6 - LUXURY CPG / SKINCARE BOTTLE COMMERCIAL]
Model a minimalist sculptural glass dropper bottle and matching ceramic jar in Sculta with exact cap proportions, glass wall thickness, and embossed label recess. Shoot 6 macro/editorial Blender lighting plates on Colab (travertine plinth, caustic water ripples, backlit frosted amber/botanical glass, editorial flat-lay), convert to luxury campaign photography with tactile condensation droplets and subtle botanical shadows, and animate into a 4K 60fps commercial.
```

---

## Prompt 06D: Demo 6 Bonus: Flat-Pack Cabinet Manual to 4K 3D Assembly Video

*Attach a photo of any flat-pack furniture manual (modeled on the verified ALEX-style 5-drawer cabinet run: 86 CAD parts, 0 collisions, 14s 4K 60fps on Colab L4 for 4.59 cents, separate from the ~18c 6-demo total).*

```text
[Attach photo or PDF page of flat-pack cabinet / furniture assembly instructions]

Turn the attached flat-pack assembly manual into a crystal-clear, collision-free, step-by-step 3D animated assembly video rendered in 4K at 60fps strictly on my Google Colab GPU.

Execute this exact 4-stage pipeline:

1. Manual Spec Extraction & Watertight Sculta CAD (Local, Zero GPU):
   - Read the attached instructions image and extract a structured JSON specification (`spec.json`) listing exact outer dimensions (width, depth, height, panel thickness in mm), every panel, drawer box, steel runner rail, wooden dowel, cam-lock fastener, and the exact physical assembly order.
   - Build the complete multi-part model in Sculta (`npx -y sculta-3d eval --strict --unit m --scene --out output/model_3d.glb --render output/model_4view.png work/model_3d.forma`) organizing every movable piece into named assembly groups (e.g., base panel, dowels, left/right side panels, steel drawer runners, back panel in dado slot, top panel, individual drawers 1 to 5).
   - Verify zero clipping in the assembled state and render `output/model_4view.png` locally to confirm proportions before rendering.

2. Collision-Free Step-by-Step Keyframe Animation (Blender 4.2.3 on Colab GPU):
   - Wrap Colab execution with `scripts/colab_slot_lock.py` and `--config /tmp/colab_demo6_assembly.json` (`--gpu L4`, fallback `--gpu T4`, guaranteed `finally: colab stop`).
   - Install official Blender 4.2.3 LTS on the Colab VM, enable ONE compute device (`CUDA` on T4 or `OPTIX` on L4), and strictly use `sc.cycles.denoiser = "OPENIMAGEDENOISE"` (`denoising_use_gpu = True`, `FAST`, `RGB_ALBEDO`) with `AgX - Medium High Contrast`.
   - Place the cabinet on a clean bright studio cyclorama with soft three-point + backdrop wash lighting (avoid dark corner vignette) and realistic matte melamine, raw birch plywood drawer edges, and brushed steel runner shaders.
   - Animate a 14-second (`350 frames @ 25fps`, `1920x1080`, `28 samples`) step-by-step build sequence using ease-out slide trajectories:
     - `0.0s - 2.0s`: Clean exploded flat-pack layout showing every component clearly.
     - `2.0s - 4.5s`: Base panel anchors -> wooden dowels drop vertically -> side panels slide inward onto dowels.
     - `4.5s - 6.0s`: Steel drawer runners snap inward onto inner side walls (CRITICAL: animate inward-to-outward clearance paths so runners and cam-locks NEVER pass through solid wood panels).
     - `6.0s - 8.5s`: Back panel slides vertically into rear dado grooves -> upper dowels drop -> top panel seats flush.
     - `8.5s - 12.0s`: Drawers glide smoothly shut one by one from bottom to top.
     - `12.0s - 14.0s`: Smooth hero 3/4 orbit showcasing the finished assembled cabinet.

3. Visual Collision Audit Gate:
   - Generate an 8-frame step-by-step contact sheet (`assembly_qc_sheet.jpg`) sampling every assembly beat and visually inspect every frame for panel pass-through, floating hardware, or lighting vignettes. Fix any trajectory clipping before final upscale.

4. Colab 4K 60fps Upscale & Receipt:
   - Run `scripts/shared_upscale_4k60.py` on the same Colab GPU session to interpolate `25fps -> 60fps` (RAFT optical flow) and output `assembly_4k_60fps.mp4` (`3840x2160`, `h264_nvenc cq18`).
   - Download `assembly_4k_60fps.mp4` and `assembly_qc_sheet.jpg` into `workspace-folders/finished/demo6_assembly/`, stop the Colab GPU, and verify 0 active sessions.

Embed `assembly_qc_sheet.jpg` inline and print a receipt table: Part Count | Source Frames & Samples | Blender Time | 4K60 Upscale Time | Total Cost in Cents | Active GPUs (0).
```

---

### Emergency / End-of-Session Cloud GPU Shutdown Prompt

```text
List every active Google Colab session right now (`colab sessions`), shut down every running session (`colab stop -s <name>`), and confirm Active assignments: 0.
```
