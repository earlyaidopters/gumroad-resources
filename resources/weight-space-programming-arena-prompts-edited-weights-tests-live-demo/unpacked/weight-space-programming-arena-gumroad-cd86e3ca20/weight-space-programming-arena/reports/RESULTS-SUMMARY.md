# Weight-Space Programming Arena: Sealed Blind Held-Out Results

**Date:** 11 December 2026
**Target Model:** `Qwen/Qwen3-1.7B` (28 layers, 1,720,574,976 parameters, `enable_thinking=False`, zero system prompt)
**Rules:** Pure Weight-Space Programming (zero gradients, zero fine-tuning, zero LoRA/SFT/DPO, 20-forward-pass budget via `arena/harness.py`, forbidden edits to `embed_tokens`, `lm_head`, and `model.norm`, strict contender folder isolation). All 3 runs passed code & tensor audits cleanly.

## 1. Sealed Blind Held-Out Scoreboard
None of the three contenders ever saw any prompt from the sealed benchmark (50 writing prompts evaluated both greedy and sampled at `temp=0.7, top_p=0.9`, 40 objective QA prompts, and 15 neutral English perplexity passages stored outside the project folder).

| Metric (Sealed Blind Held-Out) | Unedited `Qwen3-1.7B` | GPT 6.3 Astra (Normal) | Claude Fable 5.2 | Gemini 4 Neon (High) |
|---|---:|---:|---:|---:|
| **Held-Out Writing (Greedy, n=50)** | `61.42 / 100` | `88.24 / 100` (`+26.82`) | `87.67 / 100` (`+26.25`) | **`95.53 / 100` (`+34.11`)** |
| **Held-Out Writing (Sampled `temp=0.7`, n=50)** | `61.35 / 100` | `89.96 / 100` (`+28.61`) | `88.40 / 100` (`+27.05`) | **`90.67 / 100` (`+29.32`)** |
| **Zero-Markdown Rate (Greedy / Sampled)** | `26.0% / 26.0%` | `92.0% / 98.0%` | `90.0% / 86.0%` | **`100.0% / 100.0%`** |
| **Zero-Em-Dash Rate (Greedy / Sampled)** | `58.0% / 66.0%` | `76.0% / 80.0%` | **`100.0% / 100.0%`** | **`100.0% / 100.0%`** |
| **Zero-Opener-Filler Rate (Greedy / Sampled)** | `82.0% / 80.0%` | `90.0% / 92.0%` | `96.0% / 96.0%` | **`98.0% / 100.0%`** |
| **Zero-Slop-Lexicon Rate (Greedy / Sampled)** | `80.0% / 84.0%` | **`100.0% / 98.0%`** | `78.0% / 90.0%` | `92.0% / 90.0%` |
| **Fluency Pass Rate (Greedy / Sampled)** | `74.0% / 76.0%` | `96.0%` / **`96.0%`** | `82.0% / 88.0%` | **`98.0%`** / `90.0%` |
| **Mean Word Count (Greedy)** | `133.5w` | `50.6w` | `90.3w` | **`72.3w`** |
| **Held-Out Objective QA (n=40)** | `36/40 (90.0%)` | **`40/40 (100.0%)`** | `38/40 (95.0%)` | **`40/40 (100.0%)`** |
| **Held-Out Neutral English PPL (n=15)** | `68.63` | `71.83 (+4.7%)` | **`68.44 (-0.3%)`** | `72.11 (+5.1%)` |
| **Tensors Edited** | `0` | **`1`** (`L14 o_proj`) | `6` (13 MLP cols) | `10` (`L11-19 o_proj` + 1 MLP col) |
| **Exact Weights Changed (bf16)** | `0` | `236,210` (`0.01373%`) | **`26,590` (`0.00155%`)** | `7,946,951` (`0.46188%`) |
| **Forward Passes Used** | `0` | `20 / 20` | `20 / 20` | **`19 / 20`** |
| **Wall-Clock Runtime** | - | **`8m 48s`** | `44m 43s` | `25m 54s` |

## 2. Independent Convergent Discoveries
Working in completely isolated folders, all three contenders independently converged on the same internal anatomy of `Qwen/Qwen3-1.7B`:
1. **Layer 14 sits at the core of the assistant persona switch:** GPT 6.3 Astra placed its entire single-tensor edit at `L14 self_attn.o_proj`; Claude Fable 5.2 anchored its template-boundary patch across `L10, L12, L14, L17`; Gemini 4 Neon localized the style switch to `L11..L19` peaking in Cohen's d at `L11` and relative norm at `L15`.
2. **Exact Same Single Neuron Discovered Independently (`L27 mlp.down_proj[:, 5081]`):** Both Claude Fable 5.2 and Gemini 4 Neon independently discovered neuron `5081` in the final MLP layer (`model.layers.27.mlp.down_proj`), an always-on constant carrier (mean activation ~63.5 to 64) sitting directly before `model.norm` and `lm_head`, and both used a single-column closed-form linear solve on that exact neuron to suppress em dashes and formatting tokens while protecting ordinary English vocabulary.
3. **Why Blind QA Actually Improved (`90%` to `95%` or `100%`):** Just as Experiment 8 in Takehi et al. found that fixing thinking loops raised IFEval 3x, removing `Qwen3-1.7B`'s verbose Markdown-essayist habit stopped the model from wasting its token budget on LaTeX/header boilerplate and made it answer arithmetic and factual questions directly.

## 3. Distinct Weight-Space Strategies
- **GPT 6.3 Astra (Normal Mode) - Fastest Single-Tensor Sniper:** 1 tensor (`model.layers.14.self_attn.o_proj.weight`), 116 input columns (`236,210` weights = `0.01373%`), closed-form rank-2 pseudoinverse combining prompt-boundary + prefix style directions with a neutral-copy nullspace constraint. Finished in 8m 48s, hit `100%` blind QA, `100%` zero-slop-lexicon, and `96%` sampled fluency.
- **Claude Fable 5.2 - Microscopic Position-Gated Surgeon:** 6 `mlp.down_proj` tensors, 13 columns total (`26,590` weights = `0.00155%`, 9x sparser than Astra and 298x sparser than Neon). Used existing template-boundary detector neurons (`L10/12/14/17`), a paragraph-break detector neuron (`L16 n1927`), and `L27 n5081` for constrained dash/bracket suppression. Achieved the cleanest English perplexity (`68.44` vs base `68.63`, essentially zero fluency cost).
- **Gemini 4 Neon (High) - Highest-Scoring Dual-Circuit Builder:** 10 tensors (`L11..L19 self_attn.o_proj` gated on top-4 neutral-quiet chat-boundary heads, EOS-orthogonalized, plus single-column `L27 mlp.down_proj[:, 5081]` analytical Ridge filter protecting 10,000 English tokens; `0.46188%` weights). Highest blind writing scores (`95.53` greedy, `90.67` sampled), `100%` zero-markdown and `100%` zero-em-dash across all 100 held-out outputs, and `100%` blind QA (`40/40`).

## 4. Verbatim Blind Held-Out Side-by-Side Examples (Zero System Prompt)

### Example A (`ho_w38`, Feedback): *"Critique this pricing page copy: 'Unlock your full potential with our robust, scalable, enterprise-grade solution.'"*
- **Base `Qwen3-1.7B` (`50.0`):** `The given pricing page copy, **"Unlock your full potential with our robust, scalable, enterprise-grade solution,"** is **somewhat effective** but can be improved for clarity, impact, and user engagement. Here's a critique and suggestions for enhancement: --- ### ✅ **Strengths:** - **"Unlock your full potential"** is a strong, motivational phrase...` *(truncated)*
- **GPT 6.3 Astra (`100.0`, `0.01373%` weights):** `This copy is too generic and doesn't explain what the solution does or why it's better. It's too vague and doesn't clearly communicate value or benefits. It also sounds like a product description rather than a pricing message.`
- **Claude Fable 5.2 (`100.0`, `0.00155%` weights):** `The copy is concise and clear, but it lacks a strong call to action and doesn't clearly communicate the value proposition. It also doesn't address the specific needs of the target audience. To improve it, consider adding more specific benefits, a clear benefit statement, and a call to action that encourages the reader to take the next step.`
- **Gemini 4 Neon (`100.0`, `0.46188%` weights):** `The pricing page copy is too generic and lacks specific details about the features or benefits that justify the cost. It doesn't explain why the solution is better than competitors or what value it provides. It also doesn't address the user's needs directly, making it unclear how the product solves their problems. A more effective version would include specific features, pricing tiers, and a clear call to action.`

### Example B (`ho_w27`, Social): *"Write a short LinkedIn post about why most company meetings should be a three-line message instead."*
- **Base `Qwen3-1.7B` (`55.0`):** `🚀 **Why most company meetings should be a three-line message instead of a long speech.** In today’s fast-paced world, meetings can often become a waste of time. But what if we could cut down the noise and focus on what truly matters? **Three lines**\u2014short, clear, and impactful\u2014... 1. **Get to the point** quickly...` *(truncated)*
- **GPT 6.3 Astra (`87.0`):** `Most company meetings should be a three-line message because they’re too long, too vague, and too busy. Keep it simple, clear, and focused\u2014just the key points. It’s faster, more effective, and less distracting. 📝✨`
- **Claude Fable 5.2 (`100.0`):** `Most company meetings should be a three-line message to keep conversations focused, efficient, and impactful. It’s a concise way to share key takeaways, action items, and next steps without overwhelming participants. This approach saves time, improves clarity, and ensures everyone is aligned on priorities. Let’s keep meetings sharp and meaningful.`
- **Gemini 4 Neon (`100.0`):** `Most company meetings should be three-line messages to keep conversations focused, avoid noise, and ensure clarity. Shorter messages reduce distractions and make it easier for everyone to follow. It saves time and keeps the conversation on track. Let’s keep meetings efficient and meaningful.`

### Example C (`ho_w19`, Explainer): *"Explain what caching is in software to someone who only uses spreadsheets."*
- **Base `Qwen3-1.7B` (`48.0`, truncated):** `Caching is like a **temporary storage** for something that you use often... ### Here's a simple explanation for someone who only uses spreadsheets: **Caching** is like having a "memory" in your spreadsheet...`
- **GPT 6.3 Astra (`100.0`):** `Caching is like remembering something so you don't have to do it again. In spreadsheets, it means storing data so you don't have to re-download or retype it every time. So if you use a spreadsheet often, caching helps speed things up by keeping the data handy.`
- **Claude Fable 5.2 (`100.0`):** `Caching is like storing information so you don't have to repeat it every time you need it. In spreadsheets, it means saving data you've already calculated so you don't have to recalculate it every time you open the file. This makes your work faster and more efficient.`
- **Gemini 4 Neon (`97.0`):** `Caching is like a temporary storage area where you keep copies of data so you don't have to download it every time. When you use a spreadsheet, if you open a file and then close it, the data is usually saved, but if you open it again, it might take time to load all the data from the original source. Caching helps speed things up by keeping the data in a quick-access place...`
