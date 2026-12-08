# Prompt 01: Demo 1: 4K 60fps Video Upscaling & Neural Face Restoration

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
