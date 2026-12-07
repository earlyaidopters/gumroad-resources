# 7 Claude Code skills to try on one project

Install the skill that matches today's work. For terminal commands, start in a test project's root. Run slash commands inside Claude Code. Check the linked instructions for the current Node version and install options.

## Design and explain

### Hallmark
Start with one landing page section and a real brand reference. Ask Hallmark to audit the current page first, then pick the one suggestion worth implementing.
`npx skills add nutlope/hallmark -a claude-code`
[Hallmark setup](https://github.com/nutlope/hallmark#install)

### Anatomy
Give it a process with moving parts. Try an interactive diagram of a print queue. Check that each control changes the diagram in a way you can explain.
`npx skills add wheresryan22/anatomy -a claude-code`
[Anatomy setup](https://github.com/wheresryan22/anatomy#install)

### Impeccable
Use it after your page already has a direction. Ask it to critique one pricing card for spacing and hierarchy, then choose which proposed changes to keep.
`npx impeccable install`
[Impeccable setup](https://github.com/pbakaus/impeccable#install)

## Build and check

### Everything Claude Code (ECC)
Use the guided setup to choose Claude Code, a project scope and a hook profile. Start with one capability. Git and Claude Code 2.1 or newer are required by the documented guided setup.
`npx ecc-universal@2.2.3 setup`
[ECC setup](https://github.com/affaan-m/ECC#readme)

### Ponytail
Give it a bug with a clear test. Ask it to keep the fix local to the failing behavior and review the diff for extra files or layers.
`/plugin marketplace add DietrichGebert/ponytail`
`/plugin install ponytail@ponytail`
[Ponytail setup](https://github.com/DietrichGebert/ponytail#readme)

### Matt Pocock's Skills
After installation, run the setup skill for the repo. Pick one issue and use the planning workflow to get acceptance criteria before touching code.
`claude plugin install mattpocock-skills@claude-plugins-official`
[Matt Pocock's skills setup](https://github.com/mattpocock/skills#readme)

### Cloudflare Security Audit
Use it on a repo you own or have permission to review. Start with a read-only review of secret handling and access checks. Verify findings before changing code.
[Cloudflare Security Audit setup](https://github.com/cloudflare/security-audit-skill#readme)
