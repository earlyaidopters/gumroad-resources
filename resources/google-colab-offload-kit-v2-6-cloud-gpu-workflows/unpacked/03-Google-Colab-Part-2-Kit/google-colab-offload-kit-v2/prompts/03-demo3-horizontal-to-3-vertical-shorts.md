# Prompt 03: Demo 3: Horizontal Long-Form Video Into 3 Face-Tracked Vertical 9:16 Shorts

*Drop a horizontal talking-head video into workspace-folders/video/. Verified Colab T4 run: 42s transcribe + 124s render = 2m46s, 0.58 cents.*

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
