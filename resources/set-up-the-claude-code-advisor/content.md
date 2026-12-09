# Set Up the Claude Code Advisor
# Set up the Claude Code Advisor

Start a Claude Code session with Sonnet doing the work and Opus available for a second opinion. Claude can consult Opus before choosing a plan, when it gets stuck on the same error, or before it wraps up.

## Try it on one task

1. Open a terminal in a project you can safely experiment with. Use an up-to-date Claude Code CLI and sign in with a Claude subscription or an Anthropic API account. Anthropic-managed Claude on AWS or Google Cloud requires Claude Code 2.1.300 or later. Check your version with `claude --version`.
2. Start a session with this command. The flag applies to this session.

```sh
   claude --model sonnet --advisor opus
   ```

If Claude Code is already open, run `/model sonnet` followed by `/advisor opus`. The slash command saves your advisor preference for future sessions.
3. Pick a small task where a second opinion could change your plan. Paste this into the session, replacing the brackets with something concrete.

> I need to [fix one bug or make one small change]. Read the relevant files and propose the smallest change with a test. Consult the advisor before you recommend an approach. Give me the proposed change and the test, then wait for my approval before editing.

4. Look for an **Advising** line in the transcript. An enabled advisor can go unused. Compare its recommendation with the proposed change before approving edits.

## Check what it costs

Advisor calls read the full session, including tool results. They count toward subscription usage limits or add API-billed advisor tokens. If you want to measure the impact, compare similar tasks with fresh sessions and the same main model. Check both the result and the usage in `/usage`. Each task can use a different amount, depending on whether and when Claude consults the advisor.

## If the advisor does not appear

- Run `/advisor` to check the available models and confirm that Opus is selected. If your workspace limits models, choose an allowed pairing.
- If the model was rejected earlier in the conversation, start a fresh session. Some providers and gateways do not support the tool. Check Anthropic's requirements for your setup.
- Run `/advisor off` when you want to turn the advisor off.

Haiku is a separate choice for subagents. You can set `model: haiku` in a custom subagent, or check the built-in Explore agent's model in `/agents`. Setting an Opus advisor alone does not route all background work to Haiku.

[Advisor setup and provider requirements](https://code.claude.com/docs/en/advisor) · [Claude Code quickstart](https://code.claude.com/docs/en/quickstart) · [Subagent model settings](https://code.claude.com/docs/en/sub-agents)

📎 **File:** [`claude-code-advisor-setup.md`](files/claude-code-advisor-setup.md)
