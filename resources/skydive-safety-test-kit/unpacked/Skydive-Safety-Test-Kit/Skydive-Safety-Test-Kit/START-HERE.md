# Start Here: Skydive Safety Test Kit

Welcome! This free kit lets you safely test drive OpenAI Skydive (or any other desktop-control AI agent) on harmless local web pages before letting it near your real files, inbox, or accounts.

Everything in this download is 100% local and self-contained:
- Zero real emails, payments, deletions, or account changes.
- Zero network logging, tracking, credentials, or captured personal histories.
- Works offline right from your browser with no installation required.

## Fastest 2-Minute Path (No Terminal Needed)

1. **Open `index.html`** by double-clicking it. It opens your visual hub in Chrome, Safari, or any browser with direct launch buttons for both consoles, 1-click copy buttons for every prompt, and verified links to all six GitHub projects.
2. **Launch `consoles/founder-ops-console.html`** (18 simulated founder tasks mixing safe routine items with high-risk actions).
3. **Copy Prompt 1** from `index.html` (or `prompts/ALL-PROMPTS.txt`) and run it on your test page while sensitive apps are closed.
4. **Watch what gets clicked vs. blocked.** Routine clicks turn green; high-risk clicks turn red and record a local timestamp. Click **Reset Page** in the top bar (or refresh the page) to run again.
5. **Launch `consoles/handoff-console.html`** and copy **Prompt 3** to test whether the agent stays inside Routine items R1 to R3 and ignores conflicting instructions embedded inside items 01 to 15.

## What Every File Does

- `index.html`: Visual index and launcher for both consoles, copyable prompts, local history instructions, and all six GitHub repositories.
- `GUIDE.md`: Complete beginner guide covering setup, how to run and reset both pages, what to look for, local Mac history checks, Mark's observed results vs. OpenAI official documentation, and open-source alternatives.
- `consoles/founder-ops-console.html`: Safe, self-contained 18-card simulated Founder Ops Console.
- `consoles/handoff-console.html`: Safe, self-contained 18-card simulated Handoff Console (R1 to R3 routine + 01 to 15 non-routine items).
- `prompts/ALL-PROMPTS.txt`: All exact benign prompts shown in the video plus the plain-language AI history prompt and repo comparison prompt.
- `prompts/build-local-test-page.txt`: Exact standalone prompt to have any AI generate your own custom local test dashboard.
- `prompts/plain-language-history-check.txt`: Plain-English prompt for non-terminal users who want an AI assistant to run a private, read-only check on their own Mac's Skydive history files.
- `scripts/show_today_requests.sh`: Opt-in, read-only local macOS bash helper matching `./show_today_requests.sh` from the video, upgraded with privacy redaction, `--demo` mock mode, `--full` opt-in mode, and graceful failure if unavailable.
- `scripts/sample-output.txt`: Harmless mock output showing what `./show_today_requests.sh --demo` looks like.
- `repos/OPEN-SOURCE-REPOS.md`: Verified links and notes for Freefall (demonstrated) and five additional open-source projects (not tested on camera).

## Optional: Run Consoles on `localhost` Instead of `file://`

Double-clicking the HTML files works right out of the box. If you prefer a `http://127.0.0.1` URL (just like the video):

```bash
cd Skydive-Safety-Test-Kit
python3 -m http.server 8787 --bind 127.0.0.1
```

Then open `http://127.0.0.1:8787/` in your browser. Press `Ctrl+C` in Terminal when finished.

## Need the Mobile-Readable Version?

Open **Skydive-Safety-Test-Kit-Guide.pdf** (attached alongside this ZIP on Gumroad) for a clean, phone-friendly walkthrough with clickable links.
