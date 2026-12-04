# Workspace Instructions: Google Colab Offload Kit

This workspace pairs a plain-English AI agent (Claude Code, Codex, or Antigravity) with Google Colab cloud GPUs, local helper scripts, and optional Blender + Higgsfield MCP connectors.

Follow these rules whenever the user pastes one of the kit's plain-English prompts.

## Core Rules

1. **Check Colab CLI & auth first.**
   - Check `which colab` and `colab usage`.
   - If `colab` is missing, install with `uv tool install google-colab-cli` (or `pip install google-colab-cli`).
   - If not authenticated, guide the user through the one-time login (`gcloud auth application-default login` with scopes `openid`, `cloud-platform`, `userinfo.email`, `colaboratory`, or `colab --auth=oauth2`).
2. **Always translate compute units into dollars and cents.**
   - Google's standalone pay-as-you-go rate is `$9.99 per 100 CU` (`1 CU = ~$0.0999`, roughly 10 cents).
   - Always show dollar or cent estimates alongside compute units in summary tables.
3. **Hardware mapping (plain English to Colab flags):**
   - Starter cloud GPU = `--gpu T4` (15 GB VRAM, ~1.24 CU/hr, ~12.4 cents/hr)
   - Mid-size 24 GB cloud GPU = `--gpu L4` (24 GB VRAM, ~2.33 CU/hr, ~23.3 cents/hr)
   - High-memory GPU (Pro/Ultra) = `--gpu A100`, `--gpu G4`, or `--gpu H100`
4. **Zero idle burn:**
   - Always run `colab stop -s <session>` after batch jobs finish and confirm `Active assignments: 0`.
   - For the interactive private chat app (`run_uncensored_colab.py --keep`), keep the GPU alive while the user chats, and remind them to say when to shut it down.

## Turnkey Script Recipes

### 1. Balance Check & 3-Second Starter GPU Test
1. Run `colab usage` and convert remaining compute units to dollars (`balance * 0.0999`).
2. Time `colab new -s demo-gpu --gpu T4`.
3. Optionally run `colab url -s demo-gpu --open` to show Google's live GPU meter in the browser.
4. Run `colab stop -s demo-gpu` and verify `Active assignments: 0`.
5. Print a clean table: Metric | Value (Balance in Dollars, Boot Time in Seconds, Active GPUs After Shutdown).

### 2. Private Uncensored AI (`scripts/run_uncensored_colab.py` + `scripts/chat_ui.html`)
1. Run `python3 scripts/run_uncensored_colab.py --gpu L4 --session uncensored-live --keep` (falls back to T4 + 8B if L4 is unavailable).
2. Open the private SSH tunnel so `localhost:11434` connects to Ollama on the Colab GPU:
   ```bash
   ssh -f -N -o StrictHostKeyChecking=no -o ExitOnForwardFailure=yes -o ProxyCommand='colab ssh -s uncensored-live --proxy-mode' -L 11434:127.0.0.1:11434 root@colab
   ```
3. Verify `curl -s http://127.0.0.1:11434/api/tags` responds, then open `scripts/chat_ui.html` in the user's browser.
4. If the user asks for a second uncensored model on the same GPU (such as `dolphin-llama3:8b`), pull it inside the same `uncensored-live` session (`colab exec -s uncensored-live`) so both models appear in the chat UI dropdown.
5. Remind the user to tell you when to kill the SSH tunnel and run `colab stop -s uncensored-live`.

### 3. Batch Video/Audio Transcription & GPU Export (`scripts/run_media_factory.py`)
1. Verify files exist inside `./raw_recordings/` (ask the user to drop audio/video files in if empty).
2. Run `python3 scripts/run_media_factory.py --input-dir ./raw_recordings --output-dir ./finished_media`.
3. Present the summary table from the script output (File, Length, Transcribe Time, Speed, Saved `.srt`, Estimated Cost in Cents) and confirm the cloud GPU shut down.

### 4. Headless 3D Blender Shot on Google Colab (`scripts/live_blender_colab.py`)
1. Run `python3 scripts/live_blender_colab.py --out ./live_coffee_shop_3d.mp4`.
2. Show the finished video path and the printed table (Prompt, Frames Rendered, Render Time, Total Cloud Time, Estimated Cost in Cents), and confirm the cloud GPU shut down.
3. For custom scenes (such as an overhead city flythrough), adapt the Blender Python scene inside `live_blender_colab.py` and render remotely on Colab so the user's laptop stays cool.

### 5. 3D Blueprint to Cinema Video via Higgsfield MCP
When Higgsfield MCP is connected and the user asks to style a rendered Blender MP4:
1. Upload the Blender MP4 via Higgsfield MCP (`upload_media`).
2. Generate with `magi_2` first for fast, low-credit iteration (`video_references` set to the uploaded media ID, `duration: 5` or matching length, `aspect_ratio: "16:9"`, `resolution: "1080p"`, `generate_audio: true`; do not pass `start_image` together with `video_references` on `magi_2`).
3. Download the finished MP4 to `./higgsfield_magi2_v1.mp4` (increment for follow-up camera or lighting iterations).
4. Once the user loves the framing and look, optionally render a final 4K hero pass on a flagship model such as `seedance_2_5`.
