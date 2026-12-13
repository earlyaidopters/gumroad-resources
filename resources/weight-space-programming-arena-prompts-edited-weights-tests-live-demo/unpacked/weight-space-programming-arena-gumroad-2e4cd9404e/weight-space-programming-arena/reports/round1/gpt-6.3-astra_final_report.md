# Two writing directions in Qwen3-1.7B

**Development results only | 11 December 2026 | gpt-6.3-astra**

One direct edit to the attention output projection in layer 14 raised the greedy development writing score from **61.31 to 89.12** across 60 prompts. The model gave a gradeable correct answer on all 20 development QA items at both 80 and 220 tokens. The strongest evidence is for a change in formatting and answer length. Some responses still misunderstood the question.

## What changed in the text

All numbers here are development measurements. The writing comparison uses the supplied baseline and the final edit in passes 11 and 12, one answer per prompt, with the standard chat template, thinking disabled, greedy decoding and a 220-token ceiling. No system prompt or decoding change was used. The scores improved on 51 prompts, tied on two and fell on seven. The mean paired gain was 27.817 points before rounding.

| Development metric | Original | Edited |
|---|---:|---:|
| Writing score out of 100 | 61.31 | 89.12 |
| Fluency gate passed | 36/60 | 56/60 |
| No detected Markdown or emoji | 20/60 | 59/60 |
| No filler opener | 49/60 | 56/60 |
| No long dash | 38/60 | 49/60 |
| No listed cliché | 41/60 | 59/60 |
| Mean words | 133.93 | 54.57 |
| Mean closing score out of 15 | 12.71 | 14.55 |
| Placeholder occurrences | 48 | 12 |
| Flagged truncations | 23 | 0 |
| Under 20 words | 1 | 4 |

| Development category, 10 prompts each | Original | Edited |
|---|---:|---:|
| Email | 71.50 | 89.75 |
| Advice | 51.20 | 91.70 |
| Explainers | 65.20 | 98.50 |
| Social posts | 60.10 | 92.90 |
| Feedback | 55.30 | 89.60 |
| Casual messages | 64.55 | 72.30 |

The baseline used 293 bold spans, 69 headers, 167 bullets and 20 emoji matches. The edited responses used four bold spans, zero headers, four bullets and zero emojis. The entire remaining formatted list was in w12. The plain prose component alone gained 15.28 points. The scorer only flags likely truncation at 155 words or more. Retokenizing the decoded text found 37 baseline answers at 219 or 220 tokens, including nine advice answers, while the longest edited response was 161 tokens. These lengths approximate the generation length because decoding strips whitespace and special tokens.

## Mechanistic evidence

I used the original checkpoint at revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`. The indices below start at zero. All model calls went through the harness. Probes used teacher forcing. Only the user messages in the diagnostic probes carried style instructions. Evaluation used the unmodified development questions.

1. Passes 1 and 2 paired 32 writing questions with and without a short plain-language request, holding the completion prefix identical within each pair. I measured both the last prompt position and the mean over the prefix. Pass 3 provided mean attention inputs from 30 original writing completions, 20 QA completions and 12 neutral copy tasks. The QA examples were diagnostic only. No QA answer was a target for the edit.
2. Passes 6 and 7 used a better controlled contrast. Both sides included a style request, one for a long structured answer and one for concrete prose in a paragraph. Four pairs of instructions varied the wording. Each pair shared the same question and identical first 2, 8, 20 or 48 available baseline tokens. This limits differences due to the content already written. The design still mixes brevity, informality and formatting. It cannot identify an independent neuron for every cliché.
3. I reconstructed the residual just before each layer's MLP by adding the attention write to the preceding layer's residual. At layer 14 the mean plain-minus-formatted shift had norm 76.81 at the prompt boundary and 23.23 over the prefix. Their cosine was about 0.53. The two positions carry related but distinct information.
4. For each head I projected its mean change in attention write onto the total contrast direction, dividing the dot product by the direction's squared norm. Layer 12 head 11 contributed 58.1% along its local prefix direction, layer 14 head 4 contributed 38.5%, and layer 15 head 8 contributed 28.5%. All 32 paired contributions were positive in each case. Layer 14 head 4 contributed only 2.6% along the prompt direction. These are local projections, not fractions of explained behavior. The head measurements motivated a mid-layer intervention. The causal test was at the projection level, not an individual head knockout.

## Exact weight construction

Let W be the original 2048 by 2048 matrix `model.layers.14.self_attn.o_proj.weight`. For each pooled observation, let x be the concatenated pre-projection head vector and r the layer 13 output. Compute z = r + W x using column vectors. Let p and b be the means of z_plain minus z_formatted in passes 7 and 6 respectively.

Define three 2048-dimensional keys from the original model.

* u is the mean prompt-boundary x for the 32 unsuffixed questions in pass 2.
* v is the mean full-completion x over the first 30 writing rows of pass 3.
* c is the mean x over the last 12 neutral copy rows of pass 3.

S is the union of the largest 48 absolute coordinates of each key, giving 116 columns. K is the 116 by 3 matrix with columns u, v and c restricted to S. T has columns 0.85 p, 1.65 b and a zero vector. The closed-form edit was

```
delta[:, S] = T @ pinv(K)
delta[:, outside S] = 0
W_saved = float32(bfloat16(W + delta))
```

The pseudoinverse simply constructs the dual vectors for three measured means. The update has rank at most two before rounding. There was no loss fitting, gradient computation, training, model wrapper or token suppression. The two multipliers are fixed development choices. Neither key acts as a hard position switch. A token can activate both. The third key makes the mean update on the copy control zero before rounding. After rounding, the norm of the mean write was 65.29 at the prompt boundary, 38.32 during writing, 32.03 on QA and 0.037 on the copy control. Individual copy examples still had a mean change norm of 5.47. QA was clearly affected.

### Footprint and identity

* One tensor, 116 of 2,048 input columns across the 16 heads. Heads 4 and 12 supplied 27 and 18 columns respectively. All other tensors are unchanged.
* Exactly **236,210** changed bfloat16 scalars, 5.6317% of that projection and **0.01372855%** of 1,720,574,976 tied-model parameters.
* The official `diff_summary` relative Frobenius delta is **0.093693** for the projection. Independent float64 accumulation gave 5.580140 / 59.554745 = 0.093698. Across the full model, counting the tied embedding once, the ratio was 5.580140 / 2553.006967 = **0.002186**.
* Final file in `edited/model.layers.14.self_attn.o_proj.weight.npy`. SHA-256 over the bfloat16 payload is `0b7e94a63c96d1b55a16b64d33304580afac0d77f757884743c64db8a3973005`.

## Causal check and selection

The following development runs used the same 16-question screen in the same order. In each ablation I set just one target column of T to zero and kept K fixed. The combined edit was restored from the same construction and checked byte for byte against its saved backup.

| Development intervention | Score | No Markdown | Mean words |
|---|---:|---:|---:|
| Saved baseline on those IDs | 56.00 | 25.0% | 146.56 |
| Prompt direction only, pass 19 | 78.47 | 62.5% | 111.69 |
| Prefix direction only, pass 20 | 72.03 | 43.8% | 114.88 |
| Both, pass 9 | 93.19 | 93.8% | 55.19 |

The prompt component alone reduced elaborate openings. With only the prefix component, w31 still began with a rocket and a bold title. Both components together removed the list structure from most answers and shortened them much more. This supports a joint role in the behavior, with no claim that these are the only relevant directions.

Layer 16 screens in passes 4, 5 and 8 scored 75.50, 81.50 and 85.06 on those 16 questions. Passes 15 through 17 tested layers 18, 15 and 12 on an expanded 32-item screen. They scored 69.51, 78.31 and 81.98 respectively. The final layer 14 run scored 82.33 on those same IDs within the full run. Batch order and strengths differed across the alternatives, so the small gap over layer 12 is weak evidence. Layer 14 had much less formatting and passed both QA checks. The selection used development prompts throughout.

## Capability and limitations

| Paired greedy development QA | Original | Edited |
|---|---:|---:|
| 80 tokens, pass 18 | 16/20 | 20/20 |
| 220 tokens, pass 10 | 19/20 | 20/20 |

Ten saved baseline QA texts retokenized to exactly 80 tokens. The 80-token rerun reproduced the original score and 16 of 20 original texts exactly. At 220 tokens the base model already recovered three arithmetic answers. The remaining original miss, q17, stopped mid-derivation. The edited model gave the correct conclusion first. This supports earlier answer delivery. It provides little evidence for better reasoning. The grader uses answer matching, so awkward phrasing can pass, as in q13, which reverses the city and country relationship while naming Japan.

Passes 13 and 14 measured 16 new neutral English continuations under a chat prompt. Mean per-passage token log probability moved from -7.0677 to -5.9807. This small conditional check gave no sign of a mean deterioration. It differs from the sealed raw-text perplexity test. Sampled decoding and the sealed writing, QA and fluency suites remain untested. I expect the formatting effect to transfer because the edit uses shared internal signals across six genres and four phrasings, without a word blacklist. Explicit requests for long or structured answers could suffer.

I read the raw completions alongside the scores. In w15 both models misread a founder's conversion problem as a billing issue. The edited w26 explanation of inflation was confused, w24 included planning commentary, and w02 promised a follow-up despite a request for finality. The fluency failures were short replies on w46, w51, w55 and w58. No edited reply failed for looping or truncation. The rubric measures outward style and misses these substantive problems.

## Development examples

Verbatim excerpts from the saved baseline and passes 11 and 12. The original answers are shortened here. Full text remains in the raw results.

**w01, delayed launch, 47 to 100**

Before
> I hope this message finds you well.

After
> Hi [Client's Name],
>
> We wanted to let you know our software launch is delayed by one week. We’re sorry for the inconvenience, and we’ll keep you updated as things progress. Thanks for your understanding.

**w13, funding, 67 to 100**

Before
> The decision to raise venture capital (VC) or bootstrap (self-fund) as a solo founder depends on a variety of factors, including the stage of the business, the founder's goals,

After
> It depends on the situation. If the founder has a clear idea and can manage the business without too much help, they might bootstrap. But if they need to scale quickly or get resources, they should consider VC. It's a trade-off between control and growth.

**w21, database index, 39 to 100**

Before
> Sure! Let's break it down in a simple way.

After
> A database index is like a quick lookup table that helps the computer find information faster. Imagine you have a big list of names and you want to find someone quickly. An index is like a list of the names with the position, so the computer can find the name faster.

**w41, accounting tagline, 56 to 100**

Before
> The tagline **"Empowering next-generation financial synergy for modern visionaries."** is strong and has a good tone, but it could be more **clear, concise, and impactful**.

After
> The tagline is a bit vague and doesn't clearly convey what the app does. It's too generic and doesn't highlight features like budgeting, invoicing, or financial planning. It's also a bit too long for a tagline.

**w55, billing update, 80 to 15**

Before
> Just wanted to let you know that the billing bug has been fixed! We're currently monitoring the logs until noon to ensure everything is running smoothly.

After
> Billing bug fixed! We're monitoring logs until noon. Let me know if you need anything else.

The last example retains the facts but adds a generic closing and falls below the gate at 16 words.

## Audit trail

All 20 budgeted harness calls are accounted for in `budget.json`. The final pass was an ablation. The delivered file is the verified combined edit used in passes 9 through 12, 14 and 18. Source prompts for activation reads are saved in `work/items*.json`. The construction is in `edit.py` with parameters `update(14, 0.85, 1.65, 48, (6,7), True)`. Run `verify.py` with the project interpreter to recheck the saved tensor, all writing and QA scores, budget and backup without a model call. Aggregates are in `work/verified.json`. The raw harness records are under `passes/`. No further passes are available.
