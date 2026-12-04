# MCP & Tool Setup Reference (Google Colab + Blender + Higgsfield)

Every connector and tool shown in the video, in plain English with copy-paste commands.

---

## 1. Google Colab MCP + Official Colab CLI

You can connect your AI app to Google Colab in two complementary ways:

### Option A: Official Remote Google Colab MCP (Fastest Setup)
Paste the official Google Colab MCP URL into your AI app (Antigravity, Claude Desktop, Claude Code, or Codex) and say *"Install this MCP for me"*:

```text
https://colaboratory.googleapis.com/mcp
```

Your AI app will prompt you to sign in once with your Google account (the one that holds your paid Google AI plan). After that, any prompt mentioning Google Colab can spin up cloud GPUs directly.

### Option B: Official `google-colab-cli` + Bundled Agent Skill (Best for Scripts, SSH & File Sync)
Google's official CLI lets your coding agent run Python scripts headless (`colab run`), stream files (`colab upload` / `colab download`), open SSH tunnels (`colab ssh`), and self-install its built-in agent skill (`colab skill`).

**Install:**
```bash
uv tool install google-colab-cli
# or: pip install google-colab-cli
```

**One-time login (headless agent recommended):**
```bash
gcloud auth application-default login \
  --scopes=openid,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/colaboratory
```
*(Alternatively, run `colab --auth=oauth2 usage` for a quick browser OAuth consent login.)*

**Verify it works:**
```bash
colab usage
```

**Inspect the built-in agent skill:**
```bash
colab skill
```

**Essential commands:**
- `colab usage` : Check remaining compute units and active cloud GPUs
- `colab new -s my-gpu --gpu T4` : Boot a starter GPU (or `--gpu L4` for 24 GB)
- `colab url -s my-gpu --open` : Open the live Colab GPU monitor in your browser
- `colab run --gpu T4 script.py` : Boot GPU, run script, automatically shut down
- `colab stop --all` : Shut down every running cloud GPU immediately

---

## 2. Blender + Blender MCP (Optional Local 3D Bridge)

Headless Blender rendering on Google Colab (`scripts/live_blender_colab.py`) downloads Blender 5.2 LTS directly onto Google's cloud GPU, so you do **not** even need Blender installed locally to run Demo 3A.

If you also want your AI app to control Blender interactively on your own machine (as shown in Part 2):

1. Download and install **Blender** free from [blender.org/download](https://www.blender.org/download/).
2. Install the **Blender MCP** server (`uvx blender-mcp`) and install the companion Blender addon inside Blender (`Edit -> Preferences -> Add-ons -> Install from Disk`, then enable BlenderMCP and click **Connect to Claude** in the 3D Viewport sidebar `N` panel).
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

To send your Colab-rendered 3D Blender shots straight to Higgsfield inside the same chat (locking camera paths 1-to-1 with `MAGI-2`, `Kling`, or `Seedance 2.5`):

1. Open **Claude** (Desktop, Web, or Code) -> **Settings -> Connectors** (or MCP integrations).
2. Find **Higgsfield** and click **Connect**.
3. Sign into your Higgsfield account in the browser popup and authorize access.
4. Return to your chat and reference any local `.mp4` rendered on Colab.

**Smart credit tip from the video:**
- Iterate first with **MAGI-2** (1080p with sound, ~12.5 credits for 5s / ~37.5 credits for 15s) to lock lighting, mood, and camera angles cheaply.
- Once you have a shot you love, switch to a flagship 4K model like **Seedance 2.5** only for the final hero render.

---

## 4. Three Bonus Perks Sitting in the Same Google AI Plan

- **Monthly Google Developer / AI API Credits:** Claim `$10/mo` (AI Pro), `$40/mo` (Ultra 5x), or `$100/mo` (Ultra 20x) at [me.developers.google.com/benefits](https://me.developers.google.com/benefits).
- **Gemini API CLI (`gemini-api-cli`):** Free official CLI for generating images, audio, and structured outputs directly from your monthly credits at [github.com/google-gemini/gemini-api-cli](https://github.com/google-gemini/gemini-api-cli).
- **NotebookLM MCP:** Connect your saved notes, research, and PDFs directly to your AI app at `https://notebook.googleapis.com/mcp` ([developers.google.com/notebook/docs](https://developers.google.com/notebook/docs)).
