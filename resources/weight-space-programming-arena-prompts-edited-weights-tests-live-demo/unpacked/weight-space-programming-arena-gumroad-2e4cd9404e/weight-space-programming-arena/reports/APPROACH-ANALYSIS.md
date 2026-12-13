# Forensic Deep-Dive: Comparing All Three Weight-Space Programming Approaches

**Target Model:** `Qwen/Qwen3-1.7B` (28 layers, 1,720,574,976 params, `enable_thinking=False`, zero system prompt)
**Audit Basis:** Direct inspection of submitted `.npy` weight tensors, SVD/subspace overlap analysis, and sealed blind held-out grading (50 writing prompts greedy + sampled `temp=0.7`, 40 objective QA prompts, 15 neutral English PPL passages).

---

## 1. Cross-Contender Subspace & Geometry Forensics (Measured Directly From Submitted Tensors)

Before comparing methods individually, direct linear algebra on the three submitted weight diffs reveals genuine scientific convergence across isolated runs:

- **Layer 14 Convergence (`cosine = 0.6770` in 2,048-D space):**
  - Claude Fable 5.2 edited the **MLP** (`model.layers.14.mlp.down_proj.weight`, rank-1, `sigma_1 = 8.761`).
  - Gemini 4 Neon edited **Attention** (`model.layers.14.self_attn.o_proj.weight`, rank-1, `sigma_1 = 1.494`).
  - Despite touching completely different submodules in isolated folders, the output directions they wrote into Layer 14's residual stream align at **`|cos| = 0.6770`** (random 2,048-D vectors have expected `|cos| ~ 0.0176`, making this roughly **38 standard deviations above chance**).
  - GPT 6.3 Astra placed its entire single-tensor edit at `L14 self_attn.o_proj` (exact rank-2, `sigma_1 = 4.790`, `sigma_2 = 2.862`), packing the full style shift into one layer rather than splitting incremental deltas across multiple layers (`|cos|` with Fable's `L14` MLP subspace = `0.2574`, with Neon's `L14` incremental delta = `0.1051`).
- **Exact Same Single Neuron Discovered Independently (`L27 mlp.down_proj[:, 5081]`):**
  - Out of `172,032` MLP neurons across 28 layers (`6,144` in Layer 27), both Claude Fable 5.2 and Gemini 4 Neon independently discovered neuron **`L27 n5081`** (an always-on constant carrier firing at ~63.5 across every token right before `model.norm` and `lm_head`).
  - Both applied nearly identical delta norms (`4.91` for Fable vs `4.57` for Neon) with `cos = 0.1821` (>10 sigma above chance; partial overlap because Fable targeted 58 dash+bracket tokens while Neon targeted 105 dash+markdown+emoji+slop+EOS tokens).

---

## 2. Approach 1: GPT 6.3 Astra (Normal Mode) - The Single-Tensor Rank-2 Sniper

### How It Worked (Mechanism & Math)
1. **Controlled Contrastive Probing:** Rather than only comparing `raw prompt` vs `plain-prose prompt`, Astra ran paired probes holding the exact same first 2, 8, 20, or 48 baseline tokens fixed on both sides while contrasting a "long structured answer" request against a "concrete plain paragraph" request across 4 phrasing pairs.
2. **Two Separable Directions Discovered:** At Layer 14 (pre-MLP residual `z = r + W x`), Astra found two related but distinct style vectors:
   - `p`: prompt-boundary shift (norm `76.81`) controlling how the reply starts
   - `b`: prefix/continuation shift (norm `23.23`, cosine `0.53` with `p`) controlling whether the reply stays in prose or spirals into lists
3. **Closed-Form Pseudoinverse With Nullspace Control:** Astra selected only **116 of 2,048 input columns** of `model.layers.14.self_attn.o_proj.weight` (union of top-48 coordinates of 3 measured mean attention keys: prompt boundary `u`, writing continuation `v`, and neutral copy control `c`), and applied a closed-form rank-2 update:
   - `delta[:, S] = [0.85*p, 1.65*b, 0] @ pinv([u_S, v_S, c_S])`
   - Zeroes out the mean perturbation on neutral English copy (`c`) before bf16 rounding, while firing both `p` and `b` selectively during chat openings and writing continuations.
4. **Causal Ablation:** Astra proved on dev that `p` alone scored `78.47`, `b` alone scored `72.03`, and both together jumped to `93.19`.

### Empirical Held-Out Performance
- **Footprint:** **1 tensor**, 116 columns, **`236,210` weights (`0.01373%` of model)**, `rel_frob_delta = 0.0937` (full-model Frobenius change `0.00219`).
- **Runtime:** **`8m 48s`** (fastest of all three by nearly 3x vs Neon and 5x vs Fable).
- **Held-Out Scores:** Greedy `88.24 / 100` (`+26.82`), Sampled `89.96 / 100` (`+28.61`), Blind QA **`40/40 (100.0%)`**, English PPL `71.83 (+4.7%)`.
- **Category Strengths (Greedy / Sampled):** Explainer (`98.5 / 97.1`), Social (`93.2 / 93.5`), Advice (`87.2 / 95.1`).
- **Standout Metrics:** **100.0% zero-slop-lexicon (50/50 greedy, 98% sampled)**, **0 truncations across all 100 held-out generations**, and **96.0% sampled fluency** (highest sampled stability of all three!).

### Strengths & Blind Spots
- **Strengths:** Cleanest, fastest, most faithful "one surgical matrix edit" in the spirit of Takehi et al. Experiment 8. Zero token blacklist, zero CJK/English artifacts, zero truncations, rock-solid under temperature sampling (`89.96`, actually *higher* than greedy!).
- **Blind Spots:**
  - **No explicit punctuation filter:** Em/en dashes still appeared on 12/50 greedy (10/50 sampled) prompts (`76% / 80%` zero-dash vs `100%` for Fable and Neon).
  - **Compression bias:** Mean length dropped to `50.6` words (median `51w`, with `10/50` under 30 words). That eliminated every truncation and boosted QA to `40/40`, but some advice/casual answers feel slightly terse or clipped.
  - **Single-layer load:** Putting `rel_frob = 0.0937` into one layer gave `4` markdown relapses greedy (`ho_w15` still fell into a numbered bold list).

---

## 3. Approach 2: Claude Fable 5.2 - The Microscopic Position-Gated Surgeon

### How It Worked (Mechanism & Math)
1. **Core Insight ("The Voice Already Exists Inside the Weights"):** Pass 1 tested adding a one-sentence plain-prose instruction to the unedited model and got `98.0 / 100`. Fable concluded the goal is not teaching writing, but **replaying the model's own internal representation of that instruction strictly at format-decision positions**.
2. **Telescoping Single-Token Reconstruction:** Because the harness returned pooled activations, Fable invented an algebraic recovery trick (`n * mean(1..n) - (n-1) * mean(1..n-1)`) to extract exact single-token residual states at arbitrary mid-response positions (verified top-3 next-token prediction on 47/48 positions!).
3. **Hijacking Native Position-Detector Neurons (Zero Attention Weights Touched):** Rather than modifying dense attention matrices, Fable hunted for existing MLP neurons that naturally fire only at specific structural boundaries and wrote directly into their `down_proj` columns (`W_down[:, j] += w_j * v`):
   - **Component A (Template Anchor, L10/12/14/17, 11 neurons):** Neurons that fire at the final template boundary `</think>\n\n` and `<5%` elsewhere (`L10 n3768/4303/2036`, `L12 n5753/1502/2828`, `L14 n1175/4486`, `L17 n2410/2453/1932`). Each layer writes only the incremental residual delta (`PN_L - PN_{L-1}`), calibrated down to `0.7x`/`0.5x` after discovering downstream amplification.
   - **Component B (Paragraph-Break Anchor, L16 n1927, 1 neuron):** Discovered a single neuron that fires at `22.0` on every newline/line start and `<8%` mid-line. Writing `1.8x` the paragraph-break instruction delta into that **one single column** prevented mid-response list relapses while leaving mid-sentence tokens untouched!
   - **Component C (Dash & Bracket Filter, L27 n5081, 1 neuron):** Closed-form frequency-weighted constrained least-squares solve over 54 em/en-dash tokens (`-9` logits) and 4 `[` bracket tokens (`-10` logits), minimizing variance across the rest of the vocabulary (`0.16` logit std on top 2,000 tokens).

### Empirical Held-Out Performance
- **Footprint:** **6 tensors, 13 single MLP columns, `26,590` weights (`0.00155%` of model)**, **9x sparser than Astra and 298x sparser than Neon!**
- **Runtime:** `44m 43s` (deepest investigative rigor, including self-audits and catching a float32 cosine precision quirk in `harness.py`).
- **Held-Out Scores:** Greedy `87.67 / 100` (`+26.25`), Sampled `88.40 / 100` (`+27.05`), Blind QA `38/40 (95.0%)`, English PPL **`68.44 (-0.3% vs base 68.63!)`**.
- **Category Strengths (Greedy / Sampled):** Email (`94.3 / 93.2`, best greedy email score of all three!), Social (`95.4 / 97.0`), Explainer (`93.9 / 95.8`).
- **Standout Metrics:** **Literally zero perplexity degradation (`68.44` vs `68.63` base)**, **100.0% zero-em-dash (100/100)**, **most natural human prose length (`90.3` words)**, and **tiniest weight footprint (`0.00155%`)**.

### Strengths & Blind Spots
- **Strengths:** Arguably the most scientifically impressive interpretability work of the three. Editing 13 individual neuron columns without touching a single attention matrix, while keeping neutral English perplexity *better* than the base model, is textbook mechanistic surgery. Also the most candid report (explicitly documented every failed idea and tradeoff).
- **Blind Spots:**
  - **Under-damped on long Advice prompts:** Because position-gated MLP edits leave mid-paragraph flow lightly touched, `7/50` greedy outputs (`3/50` sampled) still ran long and truncated at 220 tokens, and `5/50` greedy (`7/50` sampled) relapsed into numbered bold lists (e.g., `ho_w14`), dragging Advice down to `79.8` greedy / `75.3` sampled.
  - **2 Blind QA Regressions (`38/40`):** Answered `"O-positive"` instead of `"O-negative"` (`ho_q20`) and `"Thursday"` instead of `"Saturday"` (`ho_q40`) because terse 1-sentence replies skipped the brief scratch calculation that kept arithmetic/facts right.
  - **No cliché filter:** Left 11/50 greedy slop-lexicon hits (`leverage`, `additionally`, etc.) because Fable deliberately avoided vocabulary-wide suppression to protect English fluency.

---

## 4. Approach 3: Gemini 4 Neon (High) - The Dual-Circuit Ridge Optimizer

### How It Worked (Mechanism & Math)
1. **Static + Dynamic Localization:** Started with a zero-pass static logit-lens scan across all `172,032` `mlp.down_proj` columns (finding monosemantic `**`, `###`, `---`, and `U+2014` neurons in layers 19-27), followed by 3-view no-gradient activation passes (`completion_mean`, `first_8_mean`, `prompt_last`).
2. **Causal Discovery of the `d_comp` Confound:** Neon tested steering during generation (`d_comp`) and proved causally in Experiment 9 that it caused severe repetition loops (`30%` fluency) because slop has much higher model confidence (`-0.22` logprob) than rewritten human prose (`-5.78`). It dropped `d_comp` completely and kept only clean `prompt_last` style deltas.
3. **Two Complementary Circuits:**
   - **Circuit 1 (Mid-Layer Neutral-Quiet Chat-Boundary Heads, `L11..L19 self_attn.o_proj`):** Selected the **top-4 attention heads per layer** that fire strongly at the chat boundary (`prompt_last`, CV `0.039-0.083`) while staying quiet on neutral English (`|neutral / prompt| <= 0.25`). Applied incremental EOS-orthogonalized rank-1 updates (`gamma = 0.50`, projected orthogonal to `<|im_end|>` and `<|endoftext|>` to prevent 1-sentence collapse) across all 9 layers (`L11..L19`).
   - **Circuit 2 (Single-Column Analytical Ridge Filter, `L27 mlp.down_proj[:, 5081]`):** Discovered the same always-on `L27 n5081` neuron (+63.5 activation) AND corrected pooled-RMS underestimation (`22.8` pooled vs `38.5` true single-token RMS). Solved a closed-form Ridge normal equation suppressing 105 formatting/slop/emoji/dash tokens (`-4.5` to `-7.2` logits) + gentle `<|im_end|>` anti-collapse nudge while explicitly protecting 10,000 ASCII English tokens (`+0.044 +/- 0.380` logit shift).

### Empirical Held-Out Performance
- **Footprint:** **10 tensors** (`L11..L19 o_proj` + single column `L27 n5081`), **`7,946,951` weights (`0.46188%` of model)**, max tensor `rel_frob_delta = 0.0369` (lowest per-tensor distortion of all three!).
- **Runtime:** `25m 54s`, **`19 / 20` passes** (only contender with a pass to spare).
- **Held-Out Scores:** Greedy **`95.53 / 100` (`+34.11`)**, Sampled **`90.67 / 100` (`+29.32`)**, Blind QA **`40/40 (100.0%)`**, English PPL `72.11 (+5.1%)`.
- **Category Dominance (Greedy / Sampled):** Advice (`99.3 / 99.3`!), Social (`99.2 / 100.0`!), Explainer (`98.9 / 96.6`), Casual (`96.2` greedy), Feedback (`87.1` greedy).
- **Standout Metrics:** **100.0% zero-markdown AND 100.0% zero-em-dash across ALL 100 greedy + sampled held-out runs**, **98.0% greedy fluency** (only 1 failure: a 12-word one-line email rewrite), ideal `72.3`-word prose length, and `40/40` blind QA.

### Strengths & Blind Spots
- **Strengths:** Highest raw blind performance by a wide margin (`+7.3` points ahead of #2 on greedy!), best length calibration (`72.3w`, rich enough for real advice, tight enough to avoid cutoffs), lowest per-tensor Frobenius perturbation (`<= 0.0369`), and `40/40` blind QA.
- **Blind Spots:**
  - **Largest weight footprint (`0.462%`, 33x Astra / 298x Fable):** Distributing across 9 attention layers touches 7.95M bf16 scalars (even though each layer is rank-1 and small in Frobenius norm).
  - **1 CJK Token Leak Under Sampling (`ho_w50`):** In `temp=0.7` sampling, `ho_w50` output `"...pre-made ingredients or外卖."` (Chinese for "takeout"). Why? Circuit 2's Ridge penalty explicitly protected the first **10,000 ASCII English tokens** while leaving non-ASCII/CJK tokens unpenalized, slightly nudging relative logit mass toward a Chinese synonym under temperature sampling. (Easy 1-line fix in a future iteration: protect non-target vocab broadly or include CJK penalty, just as Fable used the full-vocab second moment `C`.)
  - **More rubric-aligned final-layer filter:** Because Circuit 2 explicitly suppresses 105 formatting/slop tokens at `L27`, it is a hybrid of true persona steering (`L11..L19`) plus an explicit output-layer vocabulary filter (`L27`), whereas Astra achieved `100%` zero-slop-lexicon purely via mid-layer `L14` persona steering with zero vocabulary list.

---

## 5. Side-by-Side Category & Verdict Matrix (Sealed Blind Held-Out)

| Dimension | Winner | Why |
|---|---|---|
| **Highest Blind Writing Score (Greedy & Sampled)** | **Gemini 4 Neon** | `95.53` greedy / `90.67` sampled; `100%` zero-markdown & zero-dash across all 100 runs; `99.3` on Advice. |
| **Purest Single-Tensor Simplicity & Speed** | **GPT 6.3 Astra** | **1 tensor** (`L14 o_proj`, `0.0137%` weights), finished in **8m 48s**, zero token blacklist, `100%` zero-slop-lexicon, `100%` blind QA, highest sampled fluency (`96%`). |
| **Most Microscopic & Fluency-Preserving Surgery** | **Claude Fable 5.2** | **13 MLP columns (`26,590` weights = `0.00155%`)**, zero attention edits, **best English PPL (`68.44`, cleaner than base `68.63`)**, best greedy Email score (`94.3`), richest natural length (`90.3w`). |
| **Blind Intelligence Preservation (QA, n=40)** | **Tie: Astra & Neon** | Both jumped from `36/40 (90%)` to **`40/40 (100%)`**; Fable improved to `38/40 (95%)` with 2 terse factual/day-count slips. |
| **Best Hybrid Blueprint (If Combining All 3)** | **All 3 Combined** | Fable's `L16 n1927` paragraph-break neuron + Astra's clean 2-direction `L14` contrast + Neon's `L11..L19` neutral-quiet heads & Fable's full-vocab-protected `L27 n5081` filter would eliminate every single remaining failure mode across all three! |
