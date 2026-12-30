# Run your first local model with Magnitude

Start with a model your laptop can run comfortably. Get one clean answer in Magnitude Chat, then run the same model from Claude Code or Codex.

## 1. Install the desktop app

**Mac.** Magnitude requires macOS 15 or later. Open Apple menu > About This Mac to check whether you have an Apple M-series chip or Intel. Choose the matching download, open the DMG, drag Magnitude into Applications, and launch it. Apple Silicon uses Metal acceleration. Intel Macs run inference on the CPU.

**Windows.** Use Windows 10 version 1809 or later, or Windows 11. In Settings > System > About, check System type. Download the x64 installer for a 64-bit Intel or AMD PC, or the ARM64 installer for Windows 11 on ARM. Run the EXE, finish setup, and open Magnitude. It can use the CPU or a supported CUDA or Vulkan GPU.

Leave free disk space for the model download. On Windows, update your GPU driver if the app does not detect acceleration.

- [Official GitHub repo](https://github.com/magnitudedev/magnitude)
- [Desktop downloads](https://magnitude.dev/download)
- [Mac instructions](https://docs.magnitude.dev/installation/macos) and [Windows instructions](https://docs.magnitude.dev/installation/windows)

## 2. Pick a model that fits

1. Let the first-run scan finish. Start with one of the app's recommended models. If you see a recommendation that fits in GPU or unified memory, pick it for the first test. On CPU-only hardware, start with the smallest recommended option.
2. Choose Download, wait for the model to load, then open Chat. Try “Explain the difference between RAM and disk storage in two sentences.” A complete response confirms the model ran.
3. In Settings > General > Your machine, check which hardware Magnitude is using. From a fresh terminal, `magnitude hardware` shows the same kind of device information. Try another option through Models > Explore models once you have a baseline.

A quant is a compressed version of a model. If you run out of memory or replies crawl, choose a smaller model or a smaller quant offered by Magnitude. A mixture-of-experts model can stream inactive parts from RAM or SSD. That can make a larger model fit, with slower responses and more disk use. The app's fit result is a better starting point than a promised parameter count.

[Quick start](https://docs.magnitude.dev/get-started) · [Hardware guide](https://docs.magnitude.dev/hardware)

## 3. Connect Claude Code or Codex

1. Install one of the agent CLIs using its official installer and confirm it opens. Keep Magnitude running with your model downloaded.
2. In Magnitude, open Connections. Find Claude Code or Codex, click Connect, then pick the model from the connected card. Connect writes agent configuration. Make a backup first if you already customize your CLI.
3. Copy the command shown on the card. Run it from a scratch project folder. Use PowerShell on Windows.

Claude Code command shape

```sh
claude --model anthropic-local/MODEL_ID
```

Codex command shape

```sh
codex -c model_provider=magnitude --model magnitude-local/MODEL_ID
```

Use the command from the app to get the exact model ID. Ask the agent to read a small sample README and explain what it does without editing anything. Check Magnitude for the selected model's activity. A connected badge confirms configuration. A response through the local model confirms inference.

**Billing.** Local inference through the downloaded model has no provider token charge. Hosted models still use their providers. Agent tools, connectors, or services can make their own network requests. Keep networking off in Magnitude for this same-computer setup. To return to the original provider, Disconnect the integration in Magnitude and restart the agent.

[Claude Code integration](https://docs.magnitude.dev/integrations/claude-code) · [Codex integration](https://docs.magnitude.dev/integrations/codex)
