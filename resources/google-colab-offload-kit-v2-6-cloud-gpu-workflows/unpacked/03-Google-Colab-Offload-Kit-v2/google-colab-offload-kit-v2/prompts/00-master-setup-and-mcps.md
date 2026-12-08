# Prompt 00: Master Setup, MCP Connectors, Slot-Lock & Billing Guardrail

*Unzip 03-Google-Colab-Offload-Kit-v2.zip, open google-colab-offload-kit-v2/ in Antigravity, Claude Code, Codex, or T3 Code, and paste this prompt first.*

```text
You are configuring my Google Colab Offload Kit v2 inside this workspace so I can offload heavy GPU workloads directly from chat using the Google Colab compute units already bundled in my Gemini plan.

Read START-HERE.md, CLAUDE.md, and mcp-configs/mcp-setup-reference.md first, then execute this end-to-end onboarding checklist step by step:

1. Environment & Platform Audit:
   - Check my OS, architecture, Python version (google-colab-cli requires macOS/Linux/WSL with Python 3.12+ or uv), Node.js/npx version (needed for zero-GPU local Sculta 3D, formerly Forma), and ffmpeg availability.
   - If I am on native Windows, guide me cleanly to either WSL or the direct remote Colab MCP URL instead of failing on pip/uv.

2. Google Colab CLI & Remote MCP Setup:
   - Install google-colab-cli (`uv tool install google-colab-cli` or `pip install google-colab-cli`) if missing.
   - Run `colab usage` to complete the one-time browser OAuth sign-in against the Google account holding my paid Gemini plan (fall back to 4-scope gcloud ADC only if headless).
   - If my AI client supports remote MCP servers (Claude Desktop/Code, Antigravity, Codex, Cursor), show me the exact config or connector step for `https://colaboratory.googleapis.com/mcp`. If I am using T3 Code, confirm that T3 Code inherits my existing Claude/Antigravity/Codex MCP plugins automatically.
   - Convert my remaining Compute Units into exact dollars at Google's standalone PAYG rate (`100 CU = $9.99`, roughly 10 cents/CU) and explain the zero-surprise-charges guardrail: exhausting monthly plan units drops Colab back to the free tier until my next billing cycle and never auto-bills my card.

3. Concurrency, Slot-Lock & Retry Resilience Setup:
   - Inspect `scripts/colab_slot_lock.py` and verify how it caps concurrent Colab GPUs at 2 slots while using isolated `--config /tmp/colab_<tag>.json` state files so parallel threads never clobber session state.
   - Confirm our permanent workspace policy: always try `--gpu L4` (24 GB, ~2.33 CU/hr) with automatic fallback to `--gpu T4` (15 GB, ~1.24 CU/hr) in a retry loop on temporary 503 capacity errors, and ALWAYS wrap every run in `try/finally` calling `colab stop -s <session>`.

4. Live 5-Second Cloud GPU Verification:
   - Boot a named test session (`colab new -s verify-kit-v2 --gpu T4`), run `colab exec -s verify-kit-v2 -f scripts/gpu_speed_test.py`, capture the GPU name, VRAM, and FP16 speedup vs CPU, then immediately run `colab stop -s verify-kit-v2` and verify `colab sessions` shows 0 active GPUs.

5. Optional Toolchain Readiness Check:
   - Test `npx -y sculta-3d --version` locally (Sculta, formerly Forma; zero GPU, runs in milliseconds) for Demo 6 CAD modeling.
   - Ask if I want to connect Higgsfield MCP (for Demo 5 custom B-roll and Demo 6 photoreal video animation) and optional local Blender MCP, and provide the exact connector checklist if yes.

Finish with a clean summary table showing: Remaining Colab Balance (CU and USD), Verified GPU & Speedup, Sculta 3D Status, Active GPUs Remaining (must be 0), and which of the 6 workflows I want to run first.
```
