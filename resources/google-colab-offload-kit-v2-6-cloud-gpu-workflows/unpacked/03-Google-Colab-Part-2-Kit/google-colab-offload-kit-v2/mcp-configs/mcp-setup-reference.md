# MCP & Toolchain Setup Reference (Google Colab v2 + T3 Code + Forma + Higgsfield + Blender)

Every connector, CLI, and open-source repo used across Video 216, with exact copy-paste commands.

---

## System Requirements

- `google-colab-cli` runs on **macOS and Linux** and requires **Python 3.12+** (or `uv`).
- On **Windows**, run `google-colab-cli` inside **WSL** (Windows Subsystem for Linux), or connect Google's remote Colab MCP URL directly inside any MCP-compatible AI app.
- **Forma 3D** (`wrong-nebula/forma`) runs locally on macOS, Linux, or Windows via `npx -y forma-3d` (Node.js 18+, zero GPU required).

---

## 1. Google Colab MCP + Official `google-colab-cli`

### Option A: Official Remote Google Colab MCP (Zero Local Install)
Paste the official Google Colab MCP URL into your AI app (Antigravity, Claude Desktop, Claude Code, or Codex) and say *"Connect this MCP server for me"*:

```text
https://colaboratory.googleapis.com/mcp
```

Sign in once with the Google account holding your paid Gemini / Google AI plan.

### Option B: Official `google-colab-cli` (Best for Scripts, File Sync, SSH Tunnels & Slot-Lock)
**1. Install (macOS / Linux / WSL, Python 3.12+):**
```bash
uv tool install google-colab-cli
# or: pip install google-colab-cli
```

**2. One-time sign-in (browser OAuth is the default in v0.8.0+):**
```bash
colab usage
```

**Optional headless fallback (Linux servers or if browser OAuth fails):**
```bash
gcloud auth application-default login \
  --scopes=openid,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/colaboratory
colab --auth=adc usage
```

**Essential commands:**
- `colab usage` : Check remaining compute units and active GPU sessions
- `colab sessions` : List running named sessions
- `colab new -s my-gpu --gpu T4` : Boot starter GPU (`--gpu L4` for 24 GB VRAM)
- `colab exec -s my-gpu -f scripts/gpu_speed_test.py` : Execute a local Python script on Colab
- `colab upload -s my-gpu local_file.mp4 /content/local_file.mp4` : Upload media to Colab
- `colab download -s my-gpu /content/out.mp4 ./out.mp4` : Download finished results
- `colab ssh -s my-gpu --proxy-mode` : Open an encrypted SSH tunnel (used for VoiceStudio port 3900)
- `colab stop -s my-gpu` : Shut down immediately (there is no `--all` flag; check `colab sessions` and stop each active name)
- Isolated parallel state: pass `--config /tmp/colab_<tag>.json` when running concurrent jobs

---

## 2. T3 Code (Multi-Model Workspace + Inherited MCPs)

**T3 Code** is a free open-source desktop app that lets you run Gemini, Claude, and Codex interchangeably inside one clean project workspace.
- T3 Code does not require re-registering plugins separately: it automatically inherits MCP connectors (such as **Google Colab MCP** and **Higgsfield MCP**) already configured in your Claude, Antigravity, or Codex environments.
- Combine T3 Code with `scripts/colab_slot_lock.py` when running multiple threads in parallel so at most 2 Colab GPUs allocate simultaneously.

---

## 3. Forma 3D (Free Open-Source Zero-GPU CAD Engine)

- Repository: [github.com/wrong-nebula/forma](https://github.com/wrong-nebula/forma)
- Runs completely locally in milliseconds (~1.7 MB native binary, zero GPU required).
- Quick verification:
```bash
npx -y forma-3d --version
```
- Standard evaluation command (produces watertight GLB, 4-view render PNG, and 3-view SVG):
```bash
npx -y forma-3d eval --strict --unit m --scene \
  --out output/model_3d.glb \
  --render output/model_4view.png \
  --draw output/work/model_3view.svg \
  output/work/model_3d.forma
```

---

## 4. VoiceStudio (Demo 2 Private Voice Cloning on Colab)

- Repository: [github.com/debpalash/VoiceStudio](https://github.com/debpalash/VoiceStudio)
- Default `k2-fsa/OmniVoice` engine runs comfortably on a starter Tesla T4 (~2.5 GB VRAM).
- Always install backend requirements with `deploy/torch-constraints.txt` and `deploy/security-constraints.txt` so Colab's CUDA PyTorch is preserved.
- Tunnel local port `3900` privately over SSH:
```bash
ssh -f -N -o StrictHostKeyChecking=no -o ExitOnForwardFailure=yes \
  -o ProxyCommand='colab ssh -s demo2-audio --proxy-mode' \
  -L 3900:127.0.0.1:3900 root@colab
```
- License note: default OmniVoice weights are `CC-BY-NC` (free for personal use; verify commercial licensing before client work).

---

## 5. Higgsfield MCP (Demo 5 Custom B-Roll + Demo 6 Commercial Animation)

- Sign up / open account: [bit.ly/4kVSWVh](https://bit.ly/4kVSWVh)
- **In Claude (Desktop / Web / Code):** Go to **Settings -> Connectors -> Higgsfield -> Connect** and authorize once.
- **In Antigravity / Codex / Cursor:** Add the Higgsfield remote MCP server from your Higgsfield account integrations page.
- **T3 Code:** Automatically inherits your connected Claude/Antigravity/Codex Higgsfield MCP.
- **Production tip:** Use `magi_2` (5s, 1080p, 16:9, ~12.5 credits/clip) to animate approved photoreal stills cheaply, then send the stitched tour back to Google Colab with `scripts/shared_upscale_4k60.py` for true 4K 60fps delivery (~2.1 cents on Colab).

---

## 6. Blender 4.2.3 LTS on Colab (Zero Local Install Required)

Headless Colab rendering installs official **Blender 4.2.3 LTS** directly onto the cloud VM (see `scripts/blender_colab_423_template.py`). Local Blender is optional, or install free at [blender.org/download](https://www.blender.org/download/).
- **Critical Colab GPU Rule:** Enable ONLY ONE compute device (`OPTIX` on L4/A100 or `CUDA` on T4) and ALWAYS set `sc.cycles.denoiser = "OPENIMAGEDENOISE"` with `denoising_use_gpu = True` (never `OPTIX` denoiser, which crashes Colab T4).

---

## 7. Three Bonus Perks Inside the Same Google AI Plan

- **Monthly Developer Credits:** Claim `$10/mo` (AI Pro), `$40/mo` (Ultra 5x), or `$100/mo` (Ultra 20x) at [me.developers.google.com/benefits](https://me.developers.google.com/benefits).
- **Official Gemini API CLI:** [github.com/google-gemini/gemini-api-cli](https://github.com/google-gemini/gemini-api-cli)
- **NotebookLM MCP:** `https://notebook.googleapis.com/mcp` ([developers.google.com/notebook/docs](https://developers.google.com/notebook/docs))
