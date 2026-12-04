# MCP & Tool Setup Reference (Google Colab + Blender + Higgsfield)

Every connector and tool shown in the video, with copy-paste commands.

---

## System Note

- `google-colab-cli` runs on **macOS and Linux** and requires **Python 3.12+** (or `uv`).
- On **Windows**, run `google-colab-cli` inside **WSL** (Windows Subsystem for Linux), or connect Google's remote Colab MCP URL directly in any MCP-compatible AI app.

---

## 1. Google Colab MCP + Official Colab CLI

### Option A: Official Remote Google Colab MCP (Zero Local Install)
Paste the official Google Colab MCP URL into your AI app (Antigravity, Claude Desktop, Claude Code, or Codex) and say *"Install this MCP for me"*:

```text
https://colaboratory.googleapis.com/mcp
```

Your AI app will ask you to sign in once with your Google account (the one holding your paid Google AI plan). After that, any prompt mentioning Google Colab can request cloud GPUs directly.

### Option B: Official `google-colab-cli` (Best for Scripts, SSH Tunnels & File Sync)
Google's official CLI lets your coding agent run Python scripts headless (`colab run`), sync files (`colab upload` / `colab download`), open SSH tunnels (`colab ssh`), and read its bundled skill (`colab skill`).

**1. Install (macOS / Linux / WSL, Python 3.12+):**
```bash
uv tool install google-colab-cli
# or: pip install google-colab-cli
```

**2. One-time sign-in (simplest path: browser OAuth, default in v0.8.0):**
```bash
colab usage
```
This opens a quick Google sign-in window in your browser and prints your live compute-unit balance.

**Optional headless fallback (Linux servers or if browser OAuth fails, requires Google Cloud SDK):**
```bash
gcloud auth application-default login \
  --scopes=openid,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/colaboratory
colab --auth=adc usage
```

**Essential commands:**
- `colab usage` : Check remaining compute units and active cloud GPU count
- `colab sessions` : List all currently running sessions by name
- `colab new -s my-gpu --gpu T4` : Boot a starter GPU (or `--gpu L4` for 24 GB)
- `colab url -s my-gpu --open` : Open the live Colab GPU monitor in Chrome
- `colab run --gpu T4 scripts/gpu_speed_test.py` : Boot GPU, run script, shut down automatically
- `colab stop -s my-gpu` : Shut down a running session immediately (there is no `--all` flag; check `colab sessions` and stop each active name)

---

## 2. Blender + Blender MCP (Optional Local 3D Bridge)

Headless Blender rendering on Google Colab (`scripts/live_blender_colab.py`) downloads Blender 5.2 LTS directly onto Google's cloud GPU, so local Blender is completely optional.

If you also want your AI app to control Blender interactively on your own computer:

1. Download and install **Blender** free from [blender.org/download](https://www.blender.org/download/).
2. Install the **BlenderMCP** addon inside Blender (`Edit -> Preferences -> Add-ons -> Install from Disk`), enable it, open the 3D Viewport sidebar (`N`), and click **Connect to Claude**.
3. Add the MCP server to your AI app config:

```json
{
  "mcpServers": {
    "blender": {
      "command": "uvx",
      "args": ["blender-mcp"]
    }
  }
}
```

---

## 3. Higgsfield MCP (3D Blueprint to Cinema Video)

To send your Colab-rendered 3D Blender shots straight to Higgsfield inside the same chat (locking camera paths 1-to-1 with `MAGI-2`, `Kling 4.0`, or `Seedance 2.5`):

- **In Claude (Desktop, Web, or Code):** Open **Settings -> Connectors**, find **Higgsfield**, click **Connect**, and sign into your Higgsfield account in the browser popup.
- **In other MCP-compatible AI apps (Antigravity, Codex, Cursor):** Add the Higgsfield remote MCP server from your Higgsfield account integrations page and complete the one-time OAuth sign-in.

**Smart credit tip:**
- Iterate first with **MAGI-2** (1080p with sound, ~12.5 credits for 5s / ~37.5 credits for 15s) to lock lighting, mood, and camera angles cheaply.
- Once you have a shot you love, switch to a flagship 4K model like **Seedance 2.5** only for the final hero render.

---

## 4. Three Bonus Perks Sitting in the Same Google AI Plan

- **Monthly Google Developer / AI API Credits:** Claim `$10/mo` (AI Pro), `$40/mo` (Ultra 5x), or `$100/mo` (Ultra 20x) at [me.developers.google.com/benefits](https://me.developers.google.com/benefits).
- **Gemini API CLI (`gemini-api-cli`):** Free official CLI for generating images and audio directly from those monthly credits at [github.com/google-gemini/gemini-api-cli](https://github.com/google-gemini/gemini-api-cli).
- **NotebookLM MCP:** Connect your saved notes, research, and PDFs directly to your AI app at `https://notebook.googleapis.com/mcp` ([developers.google.com/notebook/docs](https://developers.google.com/notebook/docs)).
