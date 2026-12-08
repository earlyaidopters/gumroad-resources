# Prompt 02: Demo 2: VoiceStudio Private Voice Cloning & Broadcast Audio Cleanup

*Place a noisy recording and a clean 30-second voice sample inside workspace-folders/voice/. Verified Colab T4 runs: Demucs 44s (0.15c) + VoiceStudio clone (~2c).*

```text
Run a two-part private audio engineering pipeline strictly on my Google Colab GPU using the files in `workspace-folders/voice/`: first rescue my noisy recording into clean broadcast vocals, then deploy the open-source VoiceStudio app (`https://github.com/debpalash/VoiceStudio`) privately on Colab to clone my voice from my 30-second sample and read a custom script.

Execute these exact stages:

1. Colab GPU Session & Reference Clip Prep:
   - Wrap the job with `scripts/colab_slot_lock.py` and `--config /tmp/colab_demo2_audio.json`, booting `--gpu T4` (retry with `--gpu L4` on capacity errors). Always stop the session inside `finally:` when finished.
   - Inspect both input clips locally with `ffprobe` (`noisy_recording.*` and `voice_sample_30s.*`). Normalize the reference voice sample to mono 48kHz WAV, trim dead silence at the edges, and confirm clean 20 to 35 second spoken duration with zero clipping.

2. Stage A: Demucs Vocal Isolation & Broadcast Mastering:
   - Upload `noisy_recording.*` to Colab and run Meta's `demucs` (`htdemucs`, `--two-stems=vocals` on CUDA) to strip loud background music, room hum, and ambient noise cleanly from my spoken voice.
   - Apply a gentle broadcast vocal chain in ffmpeg: 80 Hz high-pass filter, subtle presence/de-ess control, gentle 2.5:1 dynamic compression, and two-pass EBU R128 loudness normalization targeting `-14.0 LUFS` integrated loudness and `-1.5 dBTP` true peak.
   - Export 48kHz 24-bit PCM `clean_vocals.wav` AND a matching loudness-aligned `before_noisy_reference.wav` so A/B playback comparisons are fair.

3. Stage B: Private VoiceStudio Deployment & Voice Cloning:
   - Clone `https://github.com/debpalash/VoiceStudio` onto the Colab VM.
   - Install backend dependencies using `uv pip install --system` while strictly respecting `deploy/torch-constraints.txt` and `deploy/security-constraints.txt` so Colab's preinstalled CUDA PyTorch is never overwritten.
   - Build the frontend (`bun` / `npm`) if needed and launch `OMNIVOICE_SERVER_MODE=1 uvicorn backend.main:app --host 127.0.0.1 --port 3900` using the default `k2-fsa/OmniVoice` engine (~2.5 GB VRAM on T4).
   - Open an encrypted local SSH tunnel (`colab ssh -s demo2-audio --proxy-mode`, forwarding local port `3900` to remote `127.0.0.1:3900`) so the web UI stays 100% private to my laptop.
   - Upload my 30-second reference WAV to create a saved voice profile, synthesize my target script (`[PASTE YOUR SCRIPT HERE]`), apply `-14.0 LUFS` loudness matching, and capture a clean screenshot of the running VoiceStudio UI (`voicestudio_ui.png`).

4. Download, Cleanup & License Reminder:
   - Download `clean_vocals.wav`, `before_noisy_reference.wav`, `cloned_voice.wav`, and `voicestudio_ui.png` into `workspace-folders/finished/demo2_audio/`.
   - Verify every WAV file with `ffprobe` (sample rate, channels, duration, LUFS peak check).
   - Close the SSH tunnel, run `colab stop -s demo2-audio`, and verify 0 active GPUs.
   - Include an explicit license reminder in the receipt: default OmniVoice weights are licensed `CC-BY-NC` (free for personal use; verify commercial licensing before client delivery).

Print a summary table showing Stage | Input Duration | Colab Time | Loudness (LUFS) | Cost in Cents | Active GPUs (0).
```
