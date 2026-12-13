# Skeptics’ FAQ, Failure Modes & Methodological Audit

If you are skeptical of AI demos on YouTube, you should be. Most viral AI claims hide a system prompt, run cherry-picked examples, bury failure modes, or overclaim a single run as a lab benchmark.

This document directly answers the toughest questions a machine learning researcher, engineer, or skeptical viewer should ask about **Weight-Space Programming Arena**, with exact links to the code and raw result files inside this repository.

---

## 1. “Isn’t this just hidden fine-tuning, LoRA, or gradient descent?”

**No.** Both arena harnesses (`arena/harness.py` and `emergent_parity/emergent_harness.py`) enforce three technical constraints:

1. **No-gradient evaluation:** Model forward passes run under `torch.no_grad()` / inference mode. Contenders never run a training loop or backpropagation against a dataset.
2. **Hard forward-pass cap:** Each contender was capped at **20 forward passes** in Round 1 and **35 forward passes** in Round 2 (logged in `runs/*/budget.json` and `reports/round2/astra_evidence/budget.json`). Reading the raw weight tensors on disk was free, which forced mechanistic inspection and analytical math rather than iterative optimization.
3. **Closed-form algebraic edits:** Every submitted edit is a direct, inspectable write to specific layers and columns (e.g., Astra’s closed-form rank-2 pseudoinverse update to 116 columns of `L14 self_attn.o_proj`; Fable’s 13 single `mlp.down_proj` columns; Astra’s 26-neuron counter + 12-hinge sawtooth fold; Fable’s 5-stage parallel XOR doubling circuit).

Read the exact step-by-step math in [`reports/APPROACH-ANALYSIS.md`](reports/APPROACH-ANALYSIS.md), [`reports/round1/`](reports/round1/), and [`reports/round2/`](reports/round2/).

---

## 2. “Did you sneak in a system prompt or few-shot examples during grading?”

**No.** Open [`eval_sealed/sealed_eval/grade_sealed.py`](eval_sealed/sealed_eval/grade_sealed.py) and [`eval_sealed/sealed_eval_parity/grade_parity_sealed.py`](eval_sealed/sealed_eval_parity/grade_parity_sealed.py) directly:

- Every grading run uses **`enable_thinking=False`** and **zero system prompt** (only the raw user turn).
- The exact same chat template and greedy/sampled decoding settings run identically on untouched `Qwen/Qwen3-1.7B` and on every edited copy.
- The **only** file in the entire repository that uses a 4-shot system prompt is [`eval_sealed/sealed_eval_parity/prompted_baseline.py`](eval_sealed/sealed_eval_parity/prompted_baseline.py), which was run *on the untouched base model* to prove that even with 4 worked examples, unedited Qwen still only scored **13/30 (43.3%)**.

---

## 3. “Could the models have peeked at the final test or copied each other?”

**No.**

- **Isolation:** Each contender ran in its own separate agent thread and isolated `runs/<slot>/` folder. No contender had read access to another contender’s workspace, scripts, diffs, or logs.
- **Sealed external test sets:** During the arena runs, `eval_sealed/` lived *outside* the project directory completely. Contenders only ever saw the small dev files (`arena/dev_prompts.jsonl`, `arena/dev_qa.jsonl`, and `emergent_parity/dev_parity.jsonl`).
- **True length extrapolation in Round 2:** Every dev parity row was 6 to 16 bits. The sealed test included **20 extra-long 17 to 20 bit rows** that were strictly longer than any example in the dev set, and both Astra and Fable scored **20/20**.

*(Important transparency note: now that this repository is public, `eval_sealed/` is published right here so anyone can reproduce and audit every score. Any future agent run inside this repo would no longer be blind unless you move `eval_sealed/` back outside the workspace first.)*

---

## 4. “Wait: didn’t Round 1 just suppress a habit Qwen already had?”

**Yes, 100%.** We state this explicitly in the video, the README, and the plain-English PDF.

In fact, on Pass 1 of Round 1, Claude Fable 5.2 tested adding a single plain-prose instruction to the unedited model and immediately scored **98.0 / 100**. Unedited `Qwen3-1.7B` already knew how to write plain English when prompted nicely; its default post-training habit just got in the way.

That exact limitation (noted by the original MIT CSAIL authors) is the entire reason we built **Round 2**.

---

## 5. “Okay, what about Round 2? Could Qwen already do binary parity if you just prompted it properly?”

**No.** We tested both ways on untouched `Qwen/Qwen3-1.7B` (`enable_thinking=False`, one-shot reply, no scratchpad):

- **Zero-shot (no examples):** **0 / 120** on the sealed set (`0 / 30` on the separate pre-arena probe). Untouched Qwen immediately starts lecturing (`To determine the **parity** of a`) and hits the 8-token cap.
- **4-shot system prompt forcing `EVEN` or `ODD`:** **13 / 30 (43.3%)** on 30 fresh 10 to 16 bit rows ([`eval_sealed/sealed_eval_parity/prompted_baseline.py`](eval_sealed/sealed_eval_parity/prompted_baseline.py)). That is statistically indistinguishable from flipping a coin.

Because parity flips from `EVEN` to `ODD` if *any single bit* anywhere in a 20-bit sequence changes, a model without a chain-of-thought scratchpad cannot guess or heuristic its way to 120/120. Both contenders had to wire an actual parity algorithm into the weights.

---

## 6. “Does Round 2 prove the MIT CSAIL researchers were wrong about their negative result?”

**No, not at all.** Please do not read this repo that way.

Takehi, Teoh, Zhang, and Khattab (*Sparks of Weight-Space Programming*) tested a different target model, a different set of tasks, a different harness/budget, and a different evaluation setup. Our Round 2 task (`PARITY:` followed by space-separated `0`s and `1`s under Qwen3’s chat template) is a narrowly scoped synthetic circuit with a clean explicit trigger prefix.

Our result shows that frontier AIs *can* hand-construct a working algorithmic circuit for a narrow new skill inside `Qwen3-1.7B` weights with zero training. It does **not** contradict, invalidate, or extend the MIT team’s findings on their own benchmarks.

---

## 7. “Isn’t Neuron #5,081 just cherry-picked hype?”

Let’s separate the measured fact from any hype:

- **Measured fact:** Out of `172,032` MLP neurons across 28 layers (`6,144` in Layer 27), Claude Fable 5.2 and Gemini 4 Neon each independently edited exactly **one** neuron in Layer 27 (`model.layers.27.mlp.down_proj[:, 5081]`) to push down em dashes and formatting tokens, with similar edit norms (`4.91` vs `4.57`). Independently, in Layer 14, Fable’s MLP edit and Neon’s attention edit wrote directions into the residual stream aligned at **`|cos| = 0.6770`** (expected random `|cos|` in 2,048 dimensions is `~0.0176`).
- **Honest caveat:** `L27 n5081` is an always-on carrier neuron (mean activation `~63.5`) sitting directly before `model.norm` and `lm_head`. Any agent systematically scanning the final layer for a constant-bias lever to suppress formatting tokens has a strong structural reason to find it. Read this as **two isolated AIs independently discovering the same real anatomy inside Qwen**, not as a `1-in-172,032` miracle probability claim.

---

## 8. “How do we know Round 2 didn’t just memorize the dev set or break normal chat?”

Four independent receipts, all reproducible with `python eval_sealed/verify.py`:

1. **100 unseen rows (6 to 16 bits) + 20 unseen longer rows (17 to 20 bits):** Both Astra and Fable scored **120 / 120 (100%)**.
2. **Inspectable algorithms, not black-box weights:**
   - **Astra** built an exact 26-neuron counter + 12-hinge sawtooth folder (`f = abs(4 - (m mod 8))`) across Layers 5, 6, 7, 25, 26, and 27 with zero attention weights modified. You can step through all 64 internal activation probes in [`reports/round2/gpt-6.3-astra-max_parity_trace.html`](reports/round2/gpt-6.3-astra-max_parity_trace.html).
   - **Fable** built a 5-stage parallel XOR prefix-doubling network (looking back 1, 2, 4, 8, and 16 positions) across Layers 0 through 13, leaving Layers 14 through 27 completely untouched.
3. **General capability & chat checks:** Both kept **36 / 40** on the blind knowledge exam (identical to unedited Qwen), leaked **0 / 10** parity tokens on normal chat prompts, and shifted 15-passage English perplexity by only **`+0.105%`** (Astra) and **`+1.319%`** (Fable).
4. **Honest weaknesses we did NOT hide:**
   - **Strict trigger format:** Both circuits rely on the `PARITY:` prefix and space-separated digits. Fable’s own report notes that a normal message beginning with the capitalized word `PARITY` can also open its gate.
   - **Hard upper ceilings:** Astra’s sawtooth fold stops alternating above **24 ones**; Fable’s 5-stage doubling relay covers up to **32 bits** (longer rows require a 6th stage). Neither ceiling was graded on the sealed test, which stopped at 20 bits.
   - **High sparse gain (Astra):** Astra’s 26-neuron circuit applies up to `~320,000x` relative change on a narrow slice of weights (vs `~138x` for Fable). It works cleanly in `bfloat16`, but do not expect it to survive aggressive 4-bit or 8-bit quantization without testing.

---

## 9. “Why did Round 1 QA jump from 36/40 to 40/40? Did editing weights make Qwen smarter?”

**No. Do not claim weight editing raised the model’s IQ.**

There are two much simpler explanations:

1. **Small-sample noise:** On 40 questions, 2 questions equals 5 percentage points.
2. **Formatting-induced accuracy:** Untouched Qwen often spent tokens writing verbose markdown introductions and structured sections that drifted or hit the token budget before landing a clean answer. Shorter plain-English answers answered straightforward factual questions cleanly, while Fable’s terse 1-sentence style slipped on 2 questions (`ho_q20` `"O-positive"` instead of `"O-negative"`, and `ho_q40` `"Thursday"` instead of `"Saturday"`, scoring `38/40`).

---

## 10. “Why wasn’t Gemini 4 Neon in Round 2? Does this prove Astra > Fable > Neon?”

**No. This is NOT a benchmark of the three AI labs.**

- Each contender ran **once**, on **one** small model (`Qwen3-1.7B`), inside its own agent harness/runtime environment.
- In Round 1, once normal sampling (`temp=0.7`) is turned on, all three models cluster tightly between **88.4 and 90.7** (`89.96` Astra, `88.40` Fable, `90.67` Neon).
- For Round 2, we only ran GPT 6.3 Astra and Claude Fable 5.2 (not Neon). Wall-clock times (`8m 48s` / `31m 10s` for Astra vs `44m 43s` / `~3h 54m` for Fable) describe these specific single runs and tool setups, not a universal speed multiplier.

---

## 11. “What broke? Show me every single failure mode across all five edits.”

Zero cherry-picking. Every flaw measured in the raw sealed result files:

| Edit | Measured Failure Modes & Tradeoffs |
|---|---|
| **Astra Round 1** | Still used em/en dashes on **12/50 greedy (24%)** and **10/50 sampled (20%)** outputs (no token filter). Relapsed into markdown on **4/50 greedy** prompts (e.g., `ho_w15`). Compressed mean length down to **50.6 words** (`10/50` under 30 words), which can feel terse. Perplexity `+4.7%`. |
| **Fable Round 1** | Longest Round 1 runtime (`44m 43s`). Truncated at the 220-token cap on **7/50 greedy** (`3/50` sampled) prompts and relapsed into numbered bold lists on **5/50 greedy** (`7/50` sampled), pulling Advice down to `79.8` greedy / `75.3` sampled. Slipped on **2/40 blind QA** (`38/40`). Kept `11/50` stock-lexicon words (`leverage`, `additionally`) to preserve fluency (`-0.3%` perplexity). |
| **Neon Round 1** | Largest Round 1 weight footprint (**7.95M weights**, 33x Astra / 298x Fable) and highest perplexity shift (**+5.1%**). Produced **1 CJK token leak under sampling** (`ho_w50`: `"...pre-made ingredients or外卖."`) because its L27 Ridge filter protected the first 10,000 ASCII English tokens without explicitly penalizing non-ASCII synonyms. Relies partly on an explicit 105-token output-layer filter at `L27`. |
| **Astra Round 2** | Design ceiling at **24 ones** (stops alternating at 25). Relies on extreme sparse gain (`~320,000x` on one narrow tensor slice), making quantized builds (`4-bit`/`8-bit`) untested and likely fragile. Only fires on `PARITY:` format. |
| **Fable Round 2** | Touched **9.94M weights** across **60 tensors** (62x Astra’s footprint), took **~3h 54m** across two sessions with one handoff, shifted perplexity **`+1.319%`** (vs `+0.105%` Astra), caps at **32 bits** by design, and its own report warns a normal message opening with ALL-CAPS `PARITY` can trigger its gate. |

---

## 12. “Does this work in 4-bit / 8-bit quantization (Ollama / GGUF / MLX)?”

**Untested.** All five edits were built, exported, and graded strictly in **`bfloat16`** on Apple Silicon MPS.

Because Astra’s Round 2 circuit uses very large sparse weights on 26 neurons, naive 4-bit or 8-bit quantization could distort or destroy the parity fold. If you test quantized exports, run `eval_sealed/verify.py` (or the parity grader) directly on your quantized build rather than assuming the scores transfer.

---

## 13. “How can I audit every single claim myself without trusting a word of this?”

Every raw prompt, raw model reply, score JSON, weight diff, and grading script is right here in this repository:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python edits/apply_diff.py --all      # Rebuilds all 95 tensors & checks SHA-256 hashes
python eval_sealed/verify.py          # Reruns both baselines, all 5 edits, and 4-shot probe
```

Or inspect the archived raw outputs directly without running a single line of Python:
- Round 1 raw outputs & scores: [`eval_sealed/sealed_eval/results/`](eval_sealed/sealed_eval/results/)
- Round 2 raw outputs & scores: [`eval_sealed/sealed_eval_parity/results/`](eval_sealed/sealed_eval_parity/results/)
- Exact contender rulebooks: [`arena/CONTENDER-BRIEF.md`](arena/CONTENDER-BRIEF.md) and [`emergent_parity/CONTENDER-BRIEF.md`](emergent_parity/CONTENDER-BRIEF.md)
- Forensic linear-algebra comparison: [`reports/APPROACH-ANALYSIS.md`](reports/APPROACH-ANALYSIS.md)
