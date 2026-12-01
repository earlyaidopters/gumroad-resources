# Harness² Setup Guide

Start with the local demo, then decide whether a model-backed experiment is worth running.

Harness² changes the instructions, tools, memory and other parts around an AI model. It keeps the model's weights fixed. Its saved lessons belong to its experiment library. Installing it does not automatically upgrade every future Claude Code or Codex conversation.

This guide follows Google Research's documentation, checked on 1 December 2026. The commands have been inspected, not run for this guide. Harness² is research software without official Google product support.

## 1. Open the original project

[Google Research Harness²](https://github.com/google-research/harness2)

Use a separate Linux environment and a new folder. The documented starting point is Linux, Python 3.12 and uv, a Python package installer. macOS and Windows instructions are outside this guide.

Keep personal files, work credentials and production repositories out of the environment. Review the source before installing. The optional Codex executor runs with its sandbox disabled in the upstream setup, so it needs separate isolation and network controls.

## 2. Run the demo first

Download the repository, open its folder, then use the README's demo sequence.

```bash
git clone https://github.com/google-research/harness2.git
cd harness2
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e '.[render]'
harness2-demo --output runs/demo --k 2
```

The demo uses deterministic editors and real Python executions. It needs no model credentials. It demonstrates the workflow, rather than proving that a paid model improved on your work.

Open `runs/demo` and inspect the generated results. If a command fails, save its error and resolve it before adding credentials. The accompanying prompt can help your coding assistant check your environment and explain the files.

## 3. Choose a small model-backed experiment

Read the [setup guide](https://github.com/google-research/harness2/blob/main/docs/SETUP.md) before adding a model. The default route uses Vertex AI model access. A Claude or ChatGPT subscription alone does not establish that this route is configured.

Model-backed runs can cost money. Node.js 20 or newer and the Google Cloud CLI are required for the documented benchmark route. LAB also needs Pandoc and Poppler. WorkBuddy needs Docker. Install only the benchmark you intend to use.

The Codex route uses `--substrate cx` and a Responses API connection. Follow the source's Codex section for its separate configuration. Treat Claude's role as an improver separately from an executor. Do not assume this is a one-command Claude Code plugin.

Set a spending ceiling with your model provider before running anything paid. Preview the selected tasks with `--dry-run`. Keep the first experiment to one domain and one task. The `--max-tasks` limit applies per domain.

## 4. Check the result before adopting changes

Use the same task selection, models and settings for a baseline comparison. Keep the generated instructions and evidence in a separate folder for review. Inspect the actual output and any failed evaluations before adopting a change.

The upstream release leaves executor network access unrestricted. Benchmark answers can be available online. An evaluation needs network restrictions and a record of the restrictions used before its score can support a claim.

Keep the previous working setup. Repeat the original command to resume an experiment. Use a new `HARNESS2_RUNS_DIR` when changing models or task selection.

## Source links

- [README and local demo](https://github.com/google-research/harness2#install)
- [Setup, credentials and Codex](https://github.com/google-research/harness2/blob/main/docs/SETUP.md)
- [Experiment budgets, evaluation and resume](https://github.com/google-research/harness2/blob/main/docs/EXPERIMENTS.md)

Reviewed source revision: `6868817518876de8fd170c6a8354daca273b6191`. Recheck the current README before installing a newer version.
