# Prompt 02: Demo 2: Private OmniVoice Cloning & Broadcast Audio Cleanup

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
