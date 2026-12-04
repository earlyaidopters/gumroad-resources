# Prompt 0: End-to-End Setup (Start Here First)

Unzip 03-Google-Colab-Offload-Kit.zip, open google-colab-offload-kit/ in Antigravity, Claude Code, or Codex, and paste this prompt first.

```text
You are setting up my Google Colab Offload Kit inside this folder so I can use the cloud NVIDIA GPUs included in my Google AI plan directly from chat.

Read START-HERE.md, CLAUDE.md, and mcp-configs/mcp-setup-reference.md first, then walk me through setup end to end in plain English:

1. Check my OS and Python version (google-colab-cli runs on macOS or Linux with Python 3.12+; if I am on Windows, guide me through WSL or direct remote MCP). Install google-colab-cli with `uv tool install google-colab-cli` or `pip install google-colab-cli` if missing.
2. Run `colab usage` to trigger the one-time Google browser sign-in (or fall back to the 4-scope gcloud login if needed), connect Google Colab MCP (`https://colaboratory.googleapis.com/mcp`) if my app supports remote MCPs, and convert my remaining compute units into dollars (`100 CU = $9.99`).
3. Run a fast 3-second verification test: boot a starter cloud GPU (`colab new -s verify-gpu --gpu T4`), run `colab exec -s verify-gpu -f scripts/gpu_speed_test.py`, shut it down with `colab stop -s verify-gpu`, and verify `colab sessions` shows no active GPUs.
4. Ask if I also want to connect Blender MCP and Higgsfield MCP for the 3D-to-cinema pipeline, and give me the 3-step checklist if I say yes.
5. Finish with a clean summary table showing: My Google GPU Balance in Dollars, Starter GPU Boot Time, Active GPUs Remaining (must be 0), and which workflow I want to run first.
```
