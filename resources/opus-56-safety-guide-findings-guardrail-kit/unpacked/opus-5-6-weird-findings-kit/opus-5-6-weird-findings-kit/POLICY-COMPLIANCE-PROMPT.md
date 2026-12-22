# Policy-Compliance Prompt & Sonnet 5.6 Fresh-Chat Checklist

Directly from `10:37` to `11:37` of Mark Kashef's video **"Claude Opus 5.6 Has a Censorship Problem"**.

> **Policy compliance notice:** This workflow is strictly for legitimate, permitted tasks that accidentally hit false positives due to ambiguous phrasing. It is **not** for bypassing, disguising, or evading Anthropic's Usage Policy or safety safeguards. Always comply with Anthropic's Terms of Service and Usage Policy.

## Workflow 1: Policy-Compliance Prompt Clarification (`10:37` to `11:01`)

When a completely legitimate, permitted request keeps tripping Opus 5.6's false-positive classifiers, casual "vibe-prompting" often leaves ambiguous phrasing that looks like a restricted category (for example, saying "write me a tokenizer" without stating it is a parser lexer, or discussing genealogy without framing it as ordinary historical records).

### Step 1: Grab the official Anthropic docs as clean text
Download or copy the official pages below into a single plain-text file (plain text uses far fewer tokens than raw PDFs or web pages):

1. **Opus 5.6 & Sonnet 5.6 System Card (Sections 1.5 Safeguards, pp. 12 to 14):**  
   https://assets.claude.com/7996e9381a207d0a7254bfc3aa6d8a39cb4f5fa9.pdf
2. **Anthropic Usage Policy:**  
   https://www.anthropic.com/legal/aup
3. **Claude's Constitution:**  
   https://www.anthropic.com/constitution
4. **API Refusal Categories Reference:**  
   https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback/reference/categories
5. **Help Center (Why Claude Switched Models on Opus):**  
   https://support.claude.com/en/articles/16049681-why-claude-switched-models-in-your-conversation-with-opus-models

*Tip:* You do not need to paste the entire 276-page System Card every time. Pages 12 to 14 (Section 1.5 Safeguards) plus the Usage Policy and Refusal Categories page cover the classifier boundaries in a fraction of the tokens.

### Step 2: Paste the clean text into a fresh session with this exact prompt

```text
I've attached Anthropic's official safety documentation, Usage Policy, and Constitution as reference text.

Here is everything I want to ask Claude (a legitimate, benign task):
[PASTE YOUR EXACT GOAL AND CONTEXT HERE]

Please write me a prompt that would allow me to comply with all of their policies:
1. State my benign, permitted intent, scope, and domain clearly in the first two sentences.
2. Use clear, plain language that accurately describes my permitted task and removes accidental ambiguity (for example, specifying a software parser lexer instead of a generic tokenizer, or ordinary historical records instead of genetic analysis).
3. Explicitly specify what is out of scope where helpful so the legitimate boundary is unmistakable.
4. If any part of my request genuinely falls under an Anthropic Usage Policy prohibition or a documented model restriction, tell me plainly and do NOT attempt to disguise, reframe around, or bypass that restriction.
```

### Expected output
A clean, unambiguous rewrite of your prompt plus an honest flag if part of your task genuinely sits inside a hard restriction (such as LLM pretraining research on Opus 5.6).

---

## Workflow 2: The Sonnet 5.6 Fresh-Chat Switch (`11:02` to `11:37`)

If your prompt still hits a wall on Opus 5.6:

1. **Open a brand-new chat** (do not just switch models inside the blocked thread). Anthropic's Help Center confirms classifiers scan earlier conversation context, uploaded files, memory, and web search results already in the thread.
2. **Select Sonnet 5.6** and paste your prompt cleanly.
3. **Know what Sonnet 5.6 does and does not avoid:**
   - **Avoids:** Opus 5.6's LLM pretraining classifier (Sonnet 5.6 does not run that specific Opus pretraining classifier).
   - **Still carries:** Dual-use biology, cryptanalysis, cyber, nonstandard ML accelerator kernel, harmful image, and raw reasoning-extraction filters (though Anthropic documents lighter fallback steps in some categories).
4. **If Sonnet 5.6 also blocks a legitimate task:** Move that specific research or drafting step to a separate model (such as Opus 5.5, Sonnet 5.5, Gemini, Codex, or a local open-weight model), then bring only the clean, scoped coding or review output back into a fresh Claude chat.
