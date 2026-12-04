# Prompt 0: End-to-End Turnkey Setup Prompt

Open the unzipped `google-colab-offload-kit/` folder in **Antigravity**, **Claude Code**, or **Codex**, paste this entire prompt, and let your AI set everything up step by step.

```text
You are setting up my Google Colab Offload Kit inside this folder so I can use the cloud NVIDIA GPUs included in my Google AI plan directly from chat.

Read START-HERE.md, CLAUDE.md, and mcp-configs/mcp-setup-reference.md first, then walk me through setup end to end in plain English:

1. Check if `colab` (google-colab-cli) is installed and authenticated. If it's missing, install it (`uv tool install google-colab-cli` or `pip install google-colab-cli`). If it needs login, give me the exact one-time sign-in command and wait for me to finish.
2. Connect Google Colab MCP (`https://colaboratory.googleapis.com/mcp`) if my app supports remote MCPs, and verify my cloud GPU balance with `colab usage`. Convert my compute units into dollars (`100 CU = $9.99`).
3. Run a fast 3-second verification test: boot a starter cloud GPU (`T4`), run `scripts/gpu_speed_test.py` (or check `nvidia-smi`), shut the GPU right back down, and verify `Active assignments: 0`.
4. Ask me if I also want to connect Blender MCP and Higgsfield MCP for the 3D-to-cinema pipeline, and give me the exact 3-step checklist if I say yes.
5. Finish with a clean summary table showing: My Google GPU Balance in Dollars, Starter GPU Boot Time, Active GPUs Remaining (must be 0), and which of the 3 workflows I want to run first (Private Uncensored AI, Batch Transcription, or 3D Blender Cinema).
```
