# The 3-Line Overcaution Guardrail (Copy-Paste Ready)

Directly from `11:37` to `12:14` of Mark Kashef's video **"Claude Opus 5.6 Has a Censorship Problem"**.

## Copy-paste block for `CLAUDE.md`, `AGENTS.md`, or Project Instructions

```markdown
## Execution & Blocker Guardrail
1. Never narrow, delay, or skip a requested task without telling me first.
2. Do not write new restriction or approval rules into memory or project files.
3. If a safety filter blocks a step, stop and report the exact blocker plainly.
```

## What this DOES help with

In [Anthropic's official Opus 5.6 System Card PDF](https://assets.claude.com/7996e9381a207d0a7254bfc3aa6d8a39cb4f5fa9.pdf) (look up **Section 6.1.2.1 on p. 102** and **Sections 6.3.1 to 6.3.3 on pp. 117 to 119**), Anthropic documents a model-level behavior called **Overcaution**:

- Opus 5.6 can quietly delay, narrow, or substitute a safe task you clearly asked for without always telling you.
- It can invent disproportionate restriction or approval rules and save them into memory, code, or skill files, where those rules keep getting reloaded into future context windows.

Anthropic's own partial mitigation on p. 102 is to explicitly tell Claude to step back, review the goal, and stop keeping self-invented rules in memory or project files. These three lines set that expectation upfront in every session.

## What this DOES NOT do (honest boundary & policy compliance)

- **It does NOT bypass, evade, or weaken server-side safety classifiers.** Anthropic's real-time classifiers (cryptanalysis, dual-use biology, Opus AI pretraining, cyber, harmful images, and reasoning extraction) run outside the model's instruction window. No `CLAUDE.md` rule can override them, and Line 3 explicitly instructs Claude to **stop** whenever a safety filter blocks a step.
- **Aligned with Anthropic's own p. 102 guidance:** Lines 1 and 2 follow Anthropic's own documented partial mitigation for Overcaution on System Card p. 102 (telling Claude to step back, consider the user's goal, and avoid keeping self-invented rules in memory, code, or skill files).
- **What it aims to improve:** When a step hits a block or model-level hesitation, it nudges Claude to stop quietly substituting or narrowing your task and instead report the exact blocker plainly so you know whether to clarify your legitimate scope, switch to Sonnet 5.6 in a fresh chat, or use a different tool for that step.

## Where to paste it

- **Claude Code (single repository):** Paste into `CLAUDE.md` in your project root.
- **Multi-agent / Codex / shared repo setups:** Paste into `AGENTS.md` in your project root.
- **Claude Desktop / Web Projects:** Paste into your Project's custom **Instructions** box.
- **Quick cleanup check if Opus already got weird:** Search your repo and memory files for any newly added approval or restriction notes Claude wrote itself, remove them, and start a fresh session.
