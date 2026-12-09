# Set up the Claude Code Advisor

If Opus is your main model, it handles the whole session, right down to choosing which files to search and reading the results. Those routine turns can eat into your plan. Use Sonnet for the work, give Opus the hard decisions, and hand simple file searches to Haiku.

## Give each model a job

- **Opus** gives a second opinion on the plan, a stubborn bug, or a change that could break something important.
- **Sonnet** drives the session. It reads the repo, edits the code, and runs the tests.
- **Haiku** handles read-only searches you delegate to a subagent. Use it to find files, symbols, and references.

## Set it up

1. In your terminal, run `claude update` and check `claude --version`. If you installed through a package manager that manages updates, update there. Use a compatible Claude subscription or API account. Anthropic-managed Claude on AWS or Google Cloud needs Claude Code 2.1.300 or later.
2. Open Claude Code in your project. Run `/model sonnet`, then `/advisor opus`. The advisor choice normally persists. For one session, launch with `claude --model sonnet --advisor opus`.
3. Save this file as `.claude/agents/repo-search.md` in the project. Restart Claude Code if the `.claude/agents/` directory is new.

   ```markdown
   ---
   name: repo-search
   description: Find relevant files, symbols, and references without editing.
   tools: Read, Glob, Grep
   model: haiku
   ---
   Return a short list of file paths, line references, and what each one shows.
   ```

## Paste this into your project’s CLAUDE.md

```markdown
## Model routing

- Use the repo-search subagent to locate files, symbols, and references. Ask for paths and line numbers.
- Handle implementation and tests in the main session.
- Ask the configured advisor for a second opinion when choosing between designs with real tradeoffs, after two distinct attempts hit the same error, or before wrapping up a change that could break existing behavior.
- For routine edits, stay in the main session and run the relevant tests.
```

## Try it on one bug

> Ask repo-search to find the code and tests behind [bug]. Propose the smallest fix. If two fixes have different risks, consult the advisor before recommending one. Show me the change and how you’d test it, then wait before editing.

Look for **Advising** in the transcript to confirm Claude made the call. The `CLAUDE.md` block asks for a consultation. Claude decides whether to make one.

Your limits can last longer on jobs where Sonnet can handle most turns and Opus gets called sparingly. Each advisor call reads the full conversation and still counts toward subscription limits or adds API charges. Check `/usage` after a representative task. Run `/advisor off` to disable it.

[Advisor setup and costs](https://code.claude.com/docs/en/advisor) · [Updating Claude Code](https://code.claude.com/docs/en/setup#update-manually) · [Subagent settings](https://code.claude.com/docs/en/sub-agents) · [Project instructions](https://code.claude.com/docs/en/memory)
