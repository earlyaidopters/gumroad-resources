# Every Prompt From the Video (Copy-Paste Ready)

All prompts are written in plain English. Open the `google-colab-offload-kit/` folder in your AI app (`CLAUDE.md` and `AGENTS.md` auto-load the technical details), paste any prompt below, and go.

---

## Prompt 0: End-to-End Setup (Start Here First)

```text
You are setting up my Google Colab Offload Kit inside this folder so I can use the cloud NVIDIA GPUs included in my Google AI plan directly from chat.

Read START-HERE.md, CLAUDE.md, and mcp-configs/mcp-setup-reference.md first, then walk me through setup end to end in plain English:

1. Check if `colab` (google-colab-cli) is installed and authenticated. If it's missing, install it (`uv tool install google-colab-cli` or `pip install google-colab-cli`). If it needs login, give me the exact one-time sign-in command and wait for me to finish.
2. Connect Google Colab MCP (`https://colaboratory.googleapis.com/mcp`) if my app supports remote MCPs, and verify my cloud GPU balance with `colab usage`. Convert my compute units into dollars (`100 CU = $9.99`).
3. Run a fast 3-second verification test: boot a starter cloud GPU (`T4`), run `scripts/gpu_speed_test.py`, shut the GPU right back down, and verify `Active assignments: 0`.
4. Ask me if I also want to connect Blender MCP and Higgsfield MCP for the 3D-to-cinema pipeline, and give me the exact 3-step checklist if I say yes.
5. Finish with a clean summary table showing: My Google GPU Balance in Dollars, Starter GPU Boot Time, Active GPUs Remaining (must be 0), and which of the 3 workflows I want to run first (Private Uncensored AI, Batch Transcription, or 3D Blender Cinema).
```

---

## Prompt 1: Check Your GPU Budget & 3-Second Boot Test

```text
Check how much Google Colab GPU time I have left in dollars, spin up a starter cloud GPU, open the live Google Colab dashboard so I can see the GPU meter turn green, and then shut the cloud computer right back down. Show me a short summary table with my balance and how many seconds it took to boot.
```

---

## Prompt 2A: Use Case 1 - Private Uncensored AI on Google's Cloud GPU

```text
Spin up a mid-size Google cloud GPU with 24 GB of video memory, load an uncensored Qwen 14B model privately so nobody else can access it, and open my local chat window. When it's ready, show me a quick table with boot time, memory used, and estimated cost per 10 minutes in cents.
```

### Prompt 2B: Add a Second Uncensored Model on the Same GPU (Live Switching)

```text
Download a second uncensored model (dolphin-llama3:8b) onto the exact same Google cloud GPU session so both models stay loaded in memory and I can switch back and forth between them inside my private chat app.
```

*(When you finish chatting, tell your AI: `Shut down my uncensored cloud GPU session now and confirm 0 active GPUs.`)*

---

## Prompt 3: Use Case 2 - Batch Video & Audio Transcription

Drop any `.mp3`, `.wav`, `.m4a`, or `.mp4` recordings into `./raw_recordings/` first, then paste:

```text
Take every recording inside my raw_recordings folder and process them on a Google cloud GPU. Transcribe each one into clean subtitle files, run a fast GPU 1080p video export, save the finished files into finished_media, shut the cloud GPU down automatically when done, and print a simple table showing each file, how fast it ran, and the total cost in cents.
```

---

## Prompt 4: Use Case 3A - Live 3D Blender Animation on Google's GPU

```text
Using my Google cloud GPU, build a clean 5-second animated 3D camera shot in Blender of a flat architectural blueprint rising up into a sunlit modern coffee shop, render all 120 frames on Google's GPU, download the finished video to my folder, and shut the cloud GPU down. When you're done, print a simple summary table showing: Prompt, Frames Rendered, Total Render Time, and Estimated Cost in Cents.
```

---

## Prompt 5A: Use Case 3B - Turn the 3D Blender Blueprint Into Cinema Video (Higgsfield MCP)

```text
Take that 3D Blender video we just rendered on Colab and send it to Higgsfield using the MAGI-2 model as a video reference. Turn the 3D blueprint into a warm sunlit artisan bakery with golden morning light, espresso steam, and fresh pastries while locking the camera path 1-to-1. Show me the finished video inline, and if I want to change the lighting or time of day, let's iterate right here.
```

### Prompt 5B: Ask for a New Camera Angle Using Your Blender Scene Context

```text
Using that exact same Blender asset and bakery look as context, generate a new overhead drone camera shot looking down into the space so it keeps the exact same architecture, lighting, and proportions.
```

---

## Prompt 6: Bonus Workflow - Docs-to-Granular Video Prompting (Toronto CN Tower Method)

Paste a video model's official documentation link (such as MAGI-2 or Seedance 2.5 docs) into a fresh chat along with this prompt:

```text
Read the official documentation at [PASTE MODEL DOCS URL] to check its supported parameters (mode, duration, resolution, aspect ratio, audio, and camera prompt structure).

I want to create a 3D overhead drone shot zooming through Toronto, seeing the CN Tower and everything around that vicinity during golden hour.

Create a tailored, second-by-second video prompt (broken down into exact time ranges like 0-3s, 3-7s, 7-10s) built specifically for this model's strengths, and then use my Google Colab cloud GPU to render a matching 3D Blender camera pass I can feed in as a video reference.
```
