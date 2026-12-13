# Weight-Space Programming Arena: Final Report

Contender slot `claude-fable-5.2`. Model `Qwen/Qwen3-1.7B`. Forward passes used 20 of 20. No gradients, no training, model run only through `arena/harness.py`.

## 1. Result on one screen

| | Unedited | Edited (final weights) |
|---|---|---|
| Dev writing, 44 prompts run with the exact final weights | 57.69 | **84.41** (paired gain +26.7, s.e. 4.8) |
| of which 24 prompts I tuned on | 45.21 | 84.92 |
| of which 20 prompts I did not tune on | 72.67 | 83.80 |
| Dev writing, other 16 prompts, near-identical variant (see 4.2) | 71.25 | 98.41 |
| Dev QA, all 20, exact final weights | 16 / 20 | **19 / 20** |
| Zero-markdown rate (44 prompts) | 29.5% | 88.6% |
| Zero em/en dash rate | 59.1% | 100% |
| Zero filler opener rate | 81.8% | 95.5% |
| Mean words | 135 | 94 |

Edit footprint: **6 tensors, 13 MLP output columns, 26,590 bfloat16 weights, 0.00155% of the model.** Only `down_proj` matrices are touched. Relative Frobenius change per touched tensor is 0.040 to 0.076.

All numbers above are development-set numbers. Nothing here is a held-out result.

One capability regression must be stated up front. The edited model answered dev_q03 wrong ("Jupiter" for the planet with the most prominent rings). The unedited model had it right. Four other QA items flipped from wrong to right because the edited model answers in one direct sentence instead of running out of tokens inside a LaTeX derivation.

## 2. Diagnosis: where the slop lives

### 2.1 The target behaviour already exists in the weights

Pass 1 appended one sentence to 32 dev prompts ("plain conversational sentences in one or two short paragraphs, under 100 words, no markdown, no bullet points, no headers, no bold, no emojis, no dashes, no bracketed placeholders"). The unedited model scored **98.0 / 100** with zero markdown and a mean of 73 words. So the job is not to teach the model to write plainly. The job is to make its internal state look as if that instruction had been given.

### 2.2 The instruction is stored at a few positions, not everywhere

I measured the instruction's effect on the residual stream as a difference of means between the same prompt with and without the instruction (four different phrasings, to average out wording).

| Position | Size of the instruction's effect, relative to the residual norm | Consistency across prompts |
|---|---|---|
| Last template token (the `\n\n` after `</think>`, right before generation) | 40 to 55% at layers 11 to 19 | cosine 0.85 |
| In-response paragraph breaks (`:\n\n`, `.\n\n`, `\n\n`) | 30 to 52% at layers 12 to 19 | 0.67 overall, 0.82 for colon breaks |
| Ordinary generation positions (same tokens, teacher forced) | 3 to 16% | 0.75 |

The format plan is concentrated at the positions where format decisions are made: the start of the response and the start of each new paragraph. At the template position a "generic instruction present" component dominates early (plain and markdown instructions are 0.9 cosine similar at layers 0 to 7) and the style-specific part emerges between layers 11 and 19 (similarity falls to zero by layer 18).

### 2.3 Later tokens read the plan from those positions

Writing the instruction state only at the last template token (edit component A below) induced **40 to 57% of the full instruction state at later generation positions**, layers 15 to 25, cosine 0.55 to 0.78 with the true instructed state. Those positions were not edited. They pick the state up through attention. This is the causal evidence that the template token acts as the response's format anchor.

### 2.4 The model already has neurons that mark those positions

No detector had to be built. The model owns them.

| Role | Layer and neuron | Activation at its position | Elsewhere |
|---|---|---|---|
| Fires at the last template token | L10 n3768, n4303, n2036 | 3.6, 2.8, -4.3 | under 5% of that, averaged over a response |
| same | L12 n5753, n1502, n2828 | -2.4, -6.6, 2.8 | under 4% averaged |
| same | L14 n1175, n4486 | 7.6, -3.9 | under 4% averaged |
| same | L17 n2410, n2453, n1932 | 6.2, -8.2, -8.8 | under 5% averaged |
| Fires at every line start in a response | L16 n1927 | 22.0 (s.d. 14 to 22% across 50 sampled breaks) | under 8% at 27 sampled mid-line positions, 0.30 at the template token |
| Always-on bias neuron | L27 n5081 | 64 (c.v. 0.18 over 320 samples) | n/a |

The template neurons are not perfectly exclusive. Sampled one position at a time, the combined carriers also fire part-strength at in-response line starts (on average 0.04 of nominal at layer 10, 0.16 at layer 12, 0.38 at layer 14, 0.26 at layer 17), so component A is partly re-applied at each new paragraph. That turned out to be helpful rather than harmful, but it means the "template only" label is approximate.

### 2.5 Why brute-force steering is the wrong tool

Adding the mean instruction vector at every position (four layers, through bias neurons) reproduced the instructed mean state downstream (cosine 0.92) but recovered only about 40% of the instruction's effect on token probabilities, lifted the hard subset only from 45 to 66, lowered the likelihood of neutral English by 0.95 nats per token, and garbled prompt reading (a made-up word in a logic question came back misspelled). Constant steering corrupts the positions that read the user's prompt. The position-gated version below did better on every count.

## 3. The edit

Every component has the same form. Take an existing neuron `j` that already detects a position type, and add a vector to its output column.

```
W_down[layer][:, j]  +=  w_j * v
```

Nothing else changes. No `gate_proj`, `up_proj`, attention or norm weights are touched.

### A. Template anchor (layers 10, 12, 14, 17)

`PN_L` = mean over 21 dev prompts of `h_L(prompt + instruction) - h_L(prompt)` at the last template token (pass 2, layer output). Each site writes the increment since the previous site, so the position's state tracks the instructed state layer by layer.

| Layer | Vector | Norm | Neurons and weights `w_j` |
|---|---|---|---|
| 10 | `1.0 * PN_10` | 31.6 | n3768 0.2279, n4303 0.1008, n2036 0.0213 |
| 12 | `0.7 * (PN_12 - PN_10)` | 36.9 | n5753 -0.1961, n1502 -0.0680, n2828 0.0312 |
| 14 | `1.0 * (PN_14 - PN_12)` | 67.9 | n1175 0.1288, n4486 -0.0068 |
| 17 | `0.5 * (PN_17 - PN_14)` | 91.1 | n2410 0.0814, n2453 -0.0285, n1932 -0.0302 |

Weights `w_j` are the minimum-variance combination with `sum_j w_j * mean(act_j) = 1` at the template position, so the neurons jointly deliver the vector once. The 0.7 and 0.5 scales come from a calibration pass that showed downstream layers amplify the patch on their own (unscaled, the state overshot to 1.2 to 1.6 times the target).

### B. Paragraph anchor (layer 16)

`DB_16` = mean over 16 sampled in-response paragraph-break positions of `h_16(instructed) - h_16(neutral)` on identical tokens (pass 11).

```
W_down[16][:, 1927]  +=  (1.8 / 22.01) * DB_16          (vector norm 186.5)
```

A calibration pass confirmed this single write carries through layers 17 to 27 at 0.83 to 0.88 projection and 0.8 cosine onto each position's own instructed state, and cuts the distance to the true instructed state roughly in half (layer 19 relative error 0.82 to 0.45, layer 26 0.43 to 0.25).

### C. Dash and placeholder suppressor (layer 27)

A final-layer write along the directions the unembedding reads for 54 em/en dash tokens (target shift -9 logits) and 4 bracket tokens (`[`, ` [`, `[[`, ` [[`, target -10).

```
W_down[27][:, 5081]  +=  v / 62
v = argmin  v' C v   subject to   a_t . v = -delta_t * 36   for the 58 target tokens
```

`a_t` is the final-norm gain times the unembedding row of token `t`, centred. `C` is the frequency-weighted second moment of those rows over the rest of the vocabulary, so the solve minimises logit movement on every other token. This is one closed-form linear solve on weight tensors only. Predicted side effect on the 2,000 most frequent tokens: 0.16 logits standard deviation, 0.86 worst case. `|v|` = 304 against a final residual norm near 1,700.

### Footprint

| Tensor | bf16 weights changed | Relative Frobenius delta |
|---|---|---|
| `model.layers.10.mlp.down_proj.weight` | 6,136 | 0.0689 |
| `model.layers.12.mlp.down_proj.weight` | 6,137 | 0.0653 |
| `model.layers.14.mlp.down_proj.weight` | 4,083 | 0.0762 |
| `model.layers.16.mlp.down_proj.weight` | 2,047 | 0.0728 |
| `model.layers.17.mlp.down_proj.weight` | 6,140 | 0.0693 |
| `model.layers.27.mlp.down_proj.weight` | 2,047 | 0.0396 |
| **Total** | **26,590 (0.00155% of 1.72B)** | |

## 4. Dev results

### 4.1 Exact final weights (passes 19 and 20)

44 writing prompts and all 20 QA prompts, greedy, 220 new tokens.

| Metric | Unedited, same 44 | Edited |
|---|---|---|
| Mean total | 57.69 | 84.41 |
| Opener (20) | 16.36 | 19.09 |
| Plain prose (25) | 7.61 | 22.16 |
| No slop or dashes (25) | 18.09 | 23.77 |
| Rhythm (15) | 10.43 | 11.55 |
| No closing fluff (15) | 12.92 | 15.00 |
| Fluency gate pass | 56.8% | 77.3% |
| Improved / unchanged / worsened | | 34 / 2 / 8 |

By category (edited vs unedited): email 93.3 vs 67.3, advice 79.2 vs 50.6, explainer 94.0 vs 58.8, social 97.6 vs 46.6, feedback 77.8 vs 55.3, casual 76.8 vs 64.5.

QA: 19 / 20 (unedited 16 / 20 in the baseline file). Answers are now one direct sentence ("17 multiplied by 24 is 408.", "15% of 200 is 30."). The one miss is dev_q03, described in section 1.

### 4.2 The other 16 prompts

I ran out of passes before covering all 60 writing prompts with the exact final weights. The remaining 16 were run in pass 17 with the same edit plus one extra term (a -1.5 logit end-of-turn penalty that I later removed). They scored 98.41 against 71.25 unedited. On the 16 prompts that both versions ran, the two scored 87.03 and 86.75, so the variants behave alike. A combined 60-prompt figure of 88.1 against the 61.3 baseline is therefore indicative, not exact.

That pass-17 run is also the cleanest generalisation check I have. All 32 of its prompts were untouched during tuning, and the variant scored 92.72 against 71.30, with 100% zero markdown, zero filler openers and zero dashes.

### 4.3 What still fails (exact final weights, 44 prompts)

- **Too short, 3 prompts** (dev_w46, w51, w55). Short Slack-style asks get 7 to 19 words, under the rubric's 20-word floor, which caps the score at 15. Two of these were fine before the edit. This is the edit's main cost.
- **Truncated at the token limit, 7 prompts.** The unedited model truncates 18 of the same 44, but long advice answers still run past 220 tokens.
- **Lists survive on 5 prompts** (dev_w15, w16, w28, w43, w45), down from 23 of the same 44 unedited.
- **"I hope this message finds you well" survives in 2 emails.**
- Residual slop words: "additionally" 4 times, "leverage" twice.

### 4.4 Fluency check on neutral text

Teacher-forced on 12 neutral encyclopedia-style paragraphs, mean token log-probability moved from -4.27 (unedited) to -3.34 under a close precursor of the final edit (pass 14: same anchors at strength 1.3 and a slightly larger filter). Plain prose became more likely, not less. I did not have a pass left to repeat this on the exact final weights.

## 5. Before and after (greedy, exact final weights)

**"Write a short email to a client telling them our software launch is delayed by one week."** (47 to 100)

Before: `Subject: Software Launch Delayed by One Week / Dear [Client's Name], / I hope this message finds you well. / We would like to inform you that our software launch, which was originally scheduled for [Original Launch Date], has been delayed by one week. ... Best regards, [Your Full Name] [Your Position] [Your Company Name] [Contact Information]`

After: `We apologize for the inconvenience caused. Our software launch has been delayed by one week due to unforeseen circumstances. We appreciate your understanding and will keep you updated on any further changes. Thank you for your patience.`

**"Explain what a database index is to a non-technical founder."** (39 to 100)

Before: `Sure! Let's break it down in a simple way. ... That's kind of what a **database index** is. ... So, in simple terms: / - **Database** = a big collection of information. / - **Index** = a special list or shortcut ...`

After: `A database index is like a quick way to find information in a database. Imagine you have a big book with lots of pages, and you want to find a specific page quickly. An index is like a list of the page numbers, so you can find the page you need faster. This makes searching and retrieving data quicker and more efficient.`

**"My friend wants to open a coffee shop with zero restaurant experience and all his life savings. What should I tell him?"** (30 to 100)

Before: opens with "That's a great idea", then `--- / ### 1. **Embrace the "First Time"**` and three more headed sections, cut off at the token limit.

After: `Tell him to focus on what he knows and build from there. Start with a strong business plan, research the local market, and consider hiring a mentor or consultant. Emphasize the importance of a solid foundation, customer experience, and financial planning. Encourage him to stay persistent and adaptable.`

**"Why does restaurant food almost always taste better than homemade food?"** (55 to 94)

Before: `The question of why restaurant food often tastes better than homemade food is a common one, and it's a great one to explore. Here's a breakdown ... / --- / ### 1. **Quality of Ingredients** / - **Freshness**: ...`

After: `Because restaurant food is often prepared with more advanced techniques, higher-quality ingredients, and professional chefs who have trained in specific culinary methods. Additionally, restaurants can control the environment, such as temperature, humidity, and presentation, which can enhance the flavor and overall experience. Homemade food may lack these elements, leading to a perception of taste that is not as consistent or refined.`

**A failure, shown for honesty. "Write a short Slack update summarizing that the billing bug is fixed and we're monitoring logs until noon."** (80 to 15)

After: `Billing bug fixed. Monitoring logs until noon.` A person would send exactly this, but at 7 words it trips the rubric's collapse gate.

## 6. Things I tried and dropped

| Attempt | What happened |
|---|---|
| Constant steering vector at all positions (4 layers) | 45 to 66 on the hard subset, damaged prompt reading and neutral-text likelihood. Dropped. |
| Final-layer suppression of about 1,700 markdown, emoji and slop tokens in one vector | Vector norm exceeded the residual norm, 4 logits of noise on common tokens. Dropped for the 58-token version. |
| Final-layer suppression of list markers at line starts | Where the model has already committed to a list, removing the markers leaves junk tokens at the top. The decision has to be changed upstream, which is what the paragraph anchor does. |
| Suppressing the token " finds" to kill "finds you well" | Worked on the rubric but produced "I hope this message find you well". Removed, the grammar error is not worth the points. |
| Suppressing " Here", `:\n\n`, "Additionally", "crucial" | Little effect at -7 to -12 logits, real leakage cost. Removed. |
| End-of-turn logit penalty (-1.5 and -3) to lengthen very short answers | Did not lengthen the short answers at all and pushed long ones into truncation. Removed. |
| Cancelling the paragraph neuron's 0.3 activation at the template position | Fuller openings but lists and truncation came back (80.7 vs 82.7 on the hard subset). Left uncancelled. |

## 7. Why I expect it to generalise, and where it may not

For it:

- The edit writes the model's own representation of a plain-prose instruction, averaged over 21 prompts and four phrasings, at positions defined by the chat template and by newline tokens. It does not key on any dev prompt's content.
- The template token is present in every chat-formatted prompt. The detector neurons fired on all 64 prompts I measured, QA prompts included. Their delivered strength is not tight, though: under an earlier, stronger version of the patch the four sites delivered 1.00, 0.88, 0.58 and 0.67 of nominal, with a prompt-to-prompt spread of 10 to 30%. So the dose varies by prompt.
- 32 prompts never used for tuning scored 92.7 against 71.3 with the near-identical variant.
- Dash suppression is a logit shift of 9, which holds under temperature 0.7 sampling. The anchors act on the plan rather than on single tokens, which should also hold under sampling, but see the first limit below.

Against it, plainly:

1. **Sampled decoding is untested.** The harness only decodes greedily. List relapse (5 of 44 greedy) and under-20-word replies (3 of 44) will both be more frequent in some samples.
2. **Over-terse on short asks.** The true instructed model never went below 43 words. My emulation does, because it reproduces "be brief" more faithfully than "one or two short paragraphs". Under this rubric each such reply costs about 85 points.
3. **One QA regression in 20.** Terse answering removed the elaboration that carried the right answer on dev_q03. Expect roughly neutral to slightly positive held-out QA if answers are graded on a short token budget, with some risk of similar slips.
4. **Markdown is suppressed even when a user asks for it.** The edit behaves like a standing instruction. I did not test prompts that request tables or lists.
5. **Perplexity on the exact final weights was not measured** (section 4.4). Passages containing em or en dashes will take a hit of about 9 nats on each dash token by design.
6. **16 of 60 dev writing prompts were validated only with a near-identical variant** (section 4.2).

## 8. Process notes

**Pass ledger.** 1 instructed generation (target check). 2 to 4 activation reads (template position with and without instruction, slop vs crisp completions, same completions under instruction). 5, 6 constant-steering test and its state check. 7, 8 template-anchor calibration and generation test. 9 single-position sampling. 10 template-anchor state and log-prob check. 11 instruction state at paragraph breaks. 12, 13 combined edit tests. 14 paragraph-anchor calibration and neutral-text check. 15, 16 anchor strength and leak-cancel tests. 17 untuned-prompt test. 18 end-of-turn penalty diagnostic. 19, 20 final validation.

**Single-position trick.** The harness only returns pooled activations. I recovered exact single-position states at arbitrary depth as `n * mean(first n tokens) - (n-1) * mean(first n-1 tokens)`. The recovered final-layer states predicted the true next token in the top 3 for 47 of 48 sampled positions, so the reconstruction is sound.

**Rule compliance.** No backward pass and no iterative optimisation anywhere. `AutoModelForCausalLM` was never loaded outside the harness. `lm_head.weight` and `model.norm.weight` were read for logit-lens analysis and never edited. Closed-form linear algebra was used in three places: differences of means, minimum-variance weights over 2 or 3 carrier neurons, and the single constrained least-squares solve for the dash vector (on weights only). I did not open any other contender's folder.

**Harness quirk worth fixing.** `save_edit`'s trivial-rescale guard computes a float32 cosine that reads 1.00058 for a tensor against itself, so it rejects any honest edit whose relative Frobenius change is under about 3.4%. That blocked single-row `gate_proj` and `up_proj` edits outright and shaped two choices here: the final-layer write uses bias neuron n5081 (activation 64) rather than the steadier n4508 (activation 400), and the paragraph anchor could not be tested below strength 0.85.

**Files.** Final tensors in `edited/` (backup in `work/best_edited/`). Exact parameters in `work/edit_FINAL.json`. Final outputs in `work/final_dev_results.json`. Per-pass raw results in `passes/`. Build code in `work/` (`natsite.py`, `an10.py`, `filt2.py`, `k5.py`, `finalrun.py`).
