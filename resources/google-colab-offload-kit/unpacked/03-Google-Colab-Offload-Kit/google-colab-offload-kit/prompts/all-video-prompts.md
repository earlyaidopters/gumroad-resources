# Every Prompt From the Video (Copy-Paste Ready)

All prompts are written in plain English and generated from the exact same source as the PDF guide and plain-text sheet. Open `google-colab-offload-kit/` in Antigravity, Claude Code, or Codex (`CLAUDE.md` and `AGENTS.md` auto-load the technical details), paste any prompt below, and go.

---

## Prompt 0: End-to-End Setup (Start Here First)

*Unzip 03-Google-Colab-Offload-Kit.zip, open google-colab-offload-kit/ in Antigravity, Claude Code, or Codex, and paste this prompt first.*

```text
You are setting up my Google Colab Offload Kit inside this folder so I can use the cloud NVIDIA GPUs included in my Google AI plan directly from chat.

Read START-HERE.md, CLAUDE.md, and mcp-configs/mcp-setup-reference.md first, then walk me through setup end to end in plain English:

1. Check my OS and Python version (google-colab-cli runs on macOS or Linux with Python 3.12+; if I am on Windows, guide me through WSL or direct remote MCP). Install google-colab-cli with `uv tool install google-colab-cli` or `pip install google-colab-cli` if missing.
2. Run `colab usage` to trigger the one-time Google browser sign-in (or fall back to the 4-scope gcloud login if needed), connect Google Colab MCP (`https://colaboratory.googleapis.com/mcp`) if my app supports remote MCPs, and convert my remaining compute units into dollars (`100 CU = $9.99`).
3. Run a fast 3-second verification test: boot a starter cloud GPU (`colab new -s verify-gpu --gpu T4`), run `colab exec -s verify-gpu -f scripts/gpu_speed_test.py`, shut it down with `colab stop -s verify-gpu`, and verify `colab sessions` shows no active GPUs.
4. Ask if I also want to connect Blender MCP and Higgsfield MCP for the 3D-to-cinema pipeline, and give me the 3-step checklist if I say yes.
5. Finish with a clean summary table showing: My Google GPU Balance in Dollars, Starter GPU Boot Time, Active GPUs Remaining (must be 0), and which workflow I want to run first.
```

---

## Prompt 1: Check Your GPU Budget & 3-Second Boot Test

*Checks your live remaining GPU budget in dollars, pops open Google's live GPU meter, and shuts the machine right back down.*

```text
Check how much Google Colab GPU time I have left in dollars, spin up a starter cloud GPU, open the live Google Colab dashboard so I can see the GPU meter turn green, and then shut the cloud computer right back down. Show me a short summary table with my balance and how many seconds it took to boot.
```

---

## Prompt 2A: Use Case 1: Private Uncensored AI (24 GB Cloud GPU)

*Boots a private 24 GB cloud GPU, loads an abliterated Qwen 14B model over an encrypted port-11435 SSH tunnel, and opens scripts/chat_ui.html.*

```text
Spin up a mid-size Google cloud GPU with 24 GB of video memory, load an uncensored Qwen 14B model privately so nobody else can access it, and open my local chat window. Give me a quick table with boot time, memory used, an estimate of tokens per second, and estimated cost per 10 minutes in cents.
```

---

## Prompt 2B: Add a Second Uncensored Model on the Same GPU (Live Switching)

*Pulls Dolphin Llama 3 8B onto the exact same active cloud GPU so both models stay hot in memory.*

```text
Download a second uncensored model (dolphin-llama3:8b) onto the exact same Google cloud GPU session so both models stay loaded in memory and I can switch back and forth between them inside my private chat app.
```

---

## Prompt 2C: Customize or Redesign the Private Chat UI

*Optional follow-up to restyle scripts/chat_ui.html (the redesigned version is already included in the ZIP).*

```text
Redesign scripts/chat_ui.html into a clean, modern private chat app connected to http://127.0.0.1:11435. Include a top model switcher dropdown for all loaded models, a sidebar showing live cloud GPU memory usage, laptop VRAM at 0.0 GB, a live tokens-per-second badge on each reply, and a light/dark toggle.
```

---

## Prompt 3: Use Case 2: Batch Audio & Video Transcription

*Drop one or more .mp3, .wav, .m4a, or .mp4 files into raw_recordings/ first.*

```text
Take every audio or video recording inside my raw_recordings folder and transcribe them on a Google cloud GPU using Whisper large-v3-turbo. Save clean timestamped .srt subtitle files into finished_media, shut the cloud GPU down automatically when done, and print a simple table showing each file, how fast it ran, and the total cost in cents.
```

---

## Prompt 4: Use Case 3A: Live 3D Blender Shot on Google Colab GPU

*Renders 120 raytraced Cycles OptiX frames remotely without installing Blender locally.*

```text
Using my Google cloud GPU, build a clean 5-second animated 3D camera shot in Blender of a flat architectural blueprint rising up into a sunlit modern coffee shop, render all 120 frames on Google's GPU, download the finished video to my folder, and shut the cloud GPU down. When you're done, print a simple summary table showing: Prompt, Frames Rendered, Total Render Time, and Estimated Cost in Cents.
```

---

## Prompt 5A: Use Case 3B: Turn the 3D Blueprint Into Cinema Video (Higgsfield MCP)

*Run in the same chat after Prompt 4 once Higgsfield MCP is connected.*

```text
Take that 3D Blender video we just rendered on Colab and send it to Higgsfield using the MAGI-2 model as a video reference. Turn the 3D blueprint into a warm sunlit artisan bakery with golden morning light, espresso steam, and fresh pastries while locking the camera path 1-to-1. Show me the finished video inline, and if I want to change the lighting or time of day, let's iterate right here.
```

---

## Prompt 5B: Generate a New Overhead Angle Using the Same Blender Scene Context

*Follow-up in the same chat reusing the Blender scene dimensions and bakery style.*

```text
Using that exact same Blender asset and bakery look as context, generate a new overhead drone camera shot looking down into the space so it keeps the exact same architecture, lighting, and proportions.
```

---

## Prompt 6: Bonus Workflow: Docs-to-Granular Video Prompting (Toronto Example)

*Paste the official docs URL for MAGI-2, Seedance 2.5, or Kling into a fresh chat along with this prompt.*

```text
Read the official documentation at [PASTE MODEL DOCS URL] to check its supported parameters (mode, duration, resolution, aspect ratio, audio, and camera prompt structure).

I want to create a 3D overhead drone shot zooming through Toronto, seeing the CN Tower and everything around that vicinity during crisp late afternoon golden hour under a clear sky with a light harbor haze.

Create a tailored, second-by-second video prompt (broken down into exact ranges: 0 to 3 seconds starting at high altitude, 3 to 7 seconds swooping down toward the tower, and 7 to 10 seconds gliding past the skyline) built specifically for this model's strengths. Once I approve the breakdown, use my Google Colab cloud GPU to render a matching 3D Blender camera pass I can feed in as a video reference.
```

---

### Shutting Down an Active Cloud GPU (Interactive Chat Sessions)

```text
Shut down my active Google Colab cloud GPU session now (check colab sessions and run colab stop -s <name>) and confirm 0 active GPUs.
```
