# Start Here: Claude Opus 5.6 Safety Guide Findings & Guardrail Kit

Companion resource for Mark Kashef's YouTube video **"Claude Opus 5.6 Has a Censorship Problem"** (recorded December 22, 2026; launch-week documentation snapshot).

## What to open first (fastest path, zero install)

1. **Read the visual guide:** Open `OPUS-5.6-WEIRD-FINDINGS-GUIDE.pdf` (best for skimming on desktop or phone) or `OPUS-5.6-WEIRD-FINDINGS-GUIDE.md` (best for searching, quoting, or dropping into your own notes).
2. **Copy the 3-line Overcaution Guardrail:** Open `OVERCAUTION-GUARDRAIL.md` and paste the three lines into your `CLAUDE.md`, `AGENTS.md`, or Claude project instructions.
3. **Reframe tricky legitimate prompts cleanly:** Open `POLICY-COMPLIANCE-PROMPT.md` for the exact policy-compliance prompt Mark demonstrated at `10:47` in the video, plus direct links to Anthropic's official documentation.

## What is inside this kit

| File | What it does |
| --- | --- |
| `OPUS-5.6-WEIRD-FINDINGS-GUIDE.pdf` | 9-page designed, page-cited dossier of the 21 strangest findings across Anthropic's 276-page Opus 5.6 System Card, Constitution, Privacy Policy, Consumer Terms, Help Center, and the unofficial launch-day web app system prompt extraction, plus clickable official links and curated video tweet receipts. |
| `OPUS-5.6-WEIRD-FINDINGS-GUIDE.md` | Full plain-text Markdown version of the same guide, with clickable official links and exact page references. |
| `VIDEO-RECEIPTS-AND-TWEETS.md` | Clean, clickable directory of the 23 curated launch-day X posts, screenshots, and viewer reports referenced in the video, grouped by topic with clear evidence labels. |
| `OVERCAUTION-GUARDRAIL.md` | Mark's exact 3 copy-paste lines for `CLAUDE.md` / `AGENTS.md`, setup instructions, and the honest boundary of what they do and do not control. |
| `POLICY-COMPLIANCE-PROMPT.md` | Copy-paste workflow for converting Anthropic's official safety docs into a clean reference context and asking an AI to reframe a legitimate request so it stays inside documented policy boundaries, plus the Sonnet 5.6 fresh-chat checklist. |
| `START-HERE.md` | This quick orientation guide. |

## How sources are separated in this kit

Every finding in the guide is tagged with its exact source tier so you never mix official Anthropic disclosures with unverified community claims:

- **OFFICIAL SYSTEM CARD:** Verified directly against Anthropic's 276-page *Claude Opus 5.6 and Sonnet 5.6 System Card* (December 21, 2026), with exact PDF page numbers and quotes.
- **OFFICIAL ANTHROPIC DOCS:** Verified directly against Anthropic's published Claude Constitution, Consumer Privacy Policy, Consumer Terms, Supported Regions Policy, Help Center, and co-founder AI research post.
- **UNOFFICIAL / COMMUNITY EXTRACTION:** Clearly isolated in Part 3. Summarizes the launch-day web app system prompt extraction shared by `@elder_plinius` (not authenticated by Anthropic; instructions may vary by plan, client, or update).

## Honest boundaries & policy compliance

- **Educational, in-policy use only:** This kit documents Anthropic's published December 2026 release materials and shares practical workflow tips for legitimate, permitted tasks. Nothing in this kit attempts to jailbreak, evade, or bypass Anthropic's Usage Policy or server-side safety classifiers. You remain responsible for complying with Anthropic's Terms of Service and Usage Policy.
- **Snapshot date:** All findings, fallback routes, and policy quotes reflect Anthropic's December 21 to 22, 2026 launch documentation. Provider classifiers, fallback models, and terms can change over time.
- **Offline files vs. external links:** Every Markdown and PDF file in this folder works completely offline. Clicking the official Anthropic citation URLs opens Anthropic's public pages in your browser.
- **No redistribution of extracted prompts:** Part 3 summarizes five publicly reported launch-day commentary posts (explicitly unauthenticated by Anthropic) and does not redistribute any extracted system prompt file.

## Verify primary sources yourself (quick links)

- **Official 276-Page Opus 5.6 & Sonnet 5.6 System Card PDF:** https://assets.claude.com/7996e9381a207d0a7254bfc3aa6d8a39cb4f5fa9.pdf (key pages cited in this kit: pp. 12 to 14, 34 to 35, 102 to 103, 115 to 119, 149, and 229 to 230)
- **Anthropic's *Expanding our safeguards on AI research* post:** https://www.anthropic.com/news/expanding-safeguards-ai-research
- **Claude's Official Constitution:** https://www.anthropic.com/constitution
- **Consumer Privacy Policy & Consumer Terms:** https://www.anthropic.com/legal/privacy and https://www.anthropic.com/legal/consumer-terms
- **Help Center (Opus & Sonnet model switching):** https://support.claude.com/en/articles/16049681-why-claude-switched-models-in-your-conversation-with-opus-models and https://support.claude.com/en/articles/17161993-why-claude-switched-models-in-your-conversation-with-sonnet-models
