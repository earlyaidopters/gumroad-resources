# Prompt 05: Demo 5: Cloud Video Editing, Privacy OCR Blur & Higgsfield MCP B-Roll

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
