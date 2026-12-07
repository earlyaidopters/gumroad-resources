# 10 Claude Code tools worth a first run

Pick the problem you actually have. Add one tool to a test project, give it one real job, and check what it changes before you add the next one.

## Build and review

### Ponytail
Use it when a small fix keeps turning into a refactor. Give Claude one issue and ask it to show the smallest diff that passes the existing test.
[Install Ponytail](https://github.com/DietrichGebert/ponytail#readme)

### Unslop
Use it when the page works but looks like a template. Give it one screen and your current brand rules. Compare the before and after at phone width.
[Install Unslop](https://github.com/heydamir/unslop#readme)

### Elephant Goldfish
Run a fresh review after the implementation. Ask the reviewer to check the patch against the original acceptance criteria and point to the lines that need a second look.
[Install Elephant Goldfish](https://github.com/google/elephant-goldfish-model/blob/main/docs/claude.md)

### Agent Reach
Give Claude a research task with a few public sources. Start with one channel and ask for the original URLs behind every finding. Check that channel's setup and access requirements first.
[Install Agent Reach](https://github.com/Panniantong/Agent-Reach#readme)

### Claude Code Setup
Open it in an existing project and ask which one automation would save a recurring step. Review the recommendation before adding a hook, skill or MCP server.
[Install Claude Code Setup](https://claude.com/plugins/claude-code-setup)

## Plan, look up, and verify

### Superpowers
Try it on a feature with a clear acceptance test. Have it outline the work and agree on the tests before Claude starts editing.
[Install Superpowers](https://github.com/obra/superpowers#readme)

### Context7
Use it when a library has moved on since the examples Claude remembers. Give it the library version and ask it to show the docs for the exact method you need.
[Install Context7](https://github.com/upstash/context7#readme)

### Claude Mem
Try it in a throwaway project across two sessions. Check what the second session recalls and review what the plugin stores before using it on client work.
[Install Claude Mem](https://github.com/thedotmack/claude-mem#readme)

### Anthropic Skills
Start with the document skill you need. Give it a small CSV or a short brief, then open the finished file and verify a few values yourself.
[Install Anthropic Skills](https://github.com/anthropics/skills#readme)

### Playwright MCP
Start on a local app you control. Ask Claude to complete one test flow, such as opening settings and checking that a saved preference sticks after reload.
[Install Playwright MCP](https://github.com/microsoft/playwright-mcp#readme)
