<p align="center">
  <img src="assets/banner.jpg" alt="Weight-Space Programming Arena Banner" width="100%" />
</p>

# Weight-Space Programming Arena

**Can one AI open up a smaller open-weight model and rewrite its internal switches directly, with zero training and zero system prompt?**

I gave **GPT 6.3 Astra**, **Claude Fable 5.2**, and **Gemini 4 Neon** the same local model (`Qwen/Qwen3-1.7B`), the same rulebooks, and separate locked folders. First, I asked all three to strip out corporate chatbot slop. Then I pushed **Astra** and **Fable** past the habit-removal boundary to wire in a brand-new skill the unedited model scored **0 / 120** on.

**[Read the 8-Page Plain-English Illustrated Guide (PDF)](WEIGHT-SPACE-PROGRAMMING-PLAIN-ENGLISH-GUIDE.pdf)** · **[Read the Skeptics’ FAQ & Failure Modes](SKEPTICS-FAQ.md)** · **[Run the 3-Tab Live Demo](#run-the-three-tab-demo)** · **[Verify Every Score](#reproduce-and-verify-every-score)**

> **Original research credit: Rikiya Takehi, Jayden Teoh, Alex Zhang, and Omar Khattab (MIT CSAIL)**
>
> [Sparks of Weight-Space Programming](https://rikiyat.github.io/blog/weight-space-programming/) · [Rikiya’s announcement on X](https://x.com/rikiyatakehi/status/2117313742891327994) · [The MIT team’s experiment logs](https://github.com/RikiyaT/lm_understand-logs)
>
> Their work inspired this independent experiment by Mark Kashef and Prompt Advisers. The MIT team did not run, sponsor, or review our tests, and our results do not confirm, extend, or contradict their findings on their own setup.

---

## Plain-English Overview (If You Are Not an ML Researcher)

Picture an AI model as a giant wall of **1.72 billion dimmer switches** (called **weights**). Everything the model knows, says, or refuses to say depends on where those switches are set.

- **Weight:** One individual dimmer-switch number inside the model file.
- **Neuron:** A small group of weights that switches on for a specific pattern or habit (`Qwen3-1.7B` has `172,032` MLP neurons).
- **Layer:** One floor in the model’s 28-story assembly line from prompt to reply.
- **Attention:** The mechanism that lets one word or digit look back at earlier words or digits.

Normally, changing a model’s default behavior means either writing a long nagging system prompt every time you use it or **fine-tuning** it (running thousands of training examples through gradient loops). **Weight-Space Programming** skips training completely: a frontier AI inspects the raw weight files on disk, probes which internal neurons light up, and writes analytical mathematical edits to a tiny fraction of the switches directly.

To put the scale in human terms, imagine **1 second per switch**:
- **Whole `Qwen3-1.7B` model (`1,720,574,976` weights):** **54.5 years**
- **GPT 6.3 Astra’s Round 1 edit (`236,210` weights, `0.014%`):** **2.7 days**
- **Claude Fable 5.2’s Round 1 edit (`26,590` weights, `0.00155%`):** **7.4 hours**

For the full visual walkthrough with zero jargon, open **[`WEIGHT-SPACE-PROGRAMMING-PLAIN-ENGLISH-GUIDE.pdf`](WEIGHT-SPACE-PROGRAMMING-PLAIN-ENGLISH-GUIDE.pdf)**.

---

## Quick Scoreboard (Sealed Blind Held-Out Sets)

**Target model:** `Qwen/Qwen3-1.7B` (`28` layers, `1,720,574,976` weights, run in `bfloat16`, `enable_thinking=False`, **zero system prompt**).

### Round 1: Remove a Habit (Strip Corporate AI Slop)

Three contenders, isolated rooms, hard cap of **20 model runs** each, zero training, zero system prompt at grading.

| Sealed held-out metric | Unedited | GPT 6.3 Astra | Claude Fable 5.2 | Gemini 4 Neon |
|---|---:|---:|---:|---:|
| Writing score, greedy (`n=50`, 0 to 100) | 61.42 | 88.24 | 87.67 | **95.53** |
| Writing score, sampled `temp=0.7` (`n=50`) | 61.35 | 89.96 | 88.40 | **90.67** |
| Outputs with zero markdown (greedy) | 26% | 92% | 90% | **100%** |
| Outputs with zero long dashes (greedy) | 58% | 76% | **100%** | **100%** |
| Mean reply length (greedy) | 133 words | 51 words | 90 words | 72 words |
| General knowledge QA (`n=40`) | 36 | **40** | 38 | **40** |
| English perplexity (`n=15`, lower is better) | 68.63 | 71.83 (+4.7%) | **68.44 (-0.3%)** | 72.11 (+5.1%) |
| Weight tensors edited | 0 | **1** | 6 | 10 |
| Weights changed (`bfloat16`) | 0 | 236,210 (0.01373%) | **26,590 (0.00155%)** | 7,946,951 (0.46188%) |
| Forward passes used (cap 20) | 0 | 20 | 20 | **19** |
| Wall clock (single run, tool-dependent) | n/a | **8m 48s** | 44m 43s | 25m 54s |

> **Do not crown a winner from the greedy row:** With normal sampling (`temp=0.7`) enabled, all three land tightly between **88.4 and 90.7**. And every single model had concrete tradeoffs (listed openly in [What Broke / Failure Modes](#what-broke-every-failure-mode)).

### Round 2: Wire In a Brand-New Skill (One-Shot Binary Parity)

Two contenders (**GPT 6.3 Astra** and **Claude Fable 5.2**), hard cap of **35 model runs** each, **zero hints**, no scratchpad or chain-of-thought. Untouched Qwen scores **0 / 120** zero-shot, and only **13 / 30 (43.3%)** in a separate 4-shot prompted probe ([`prompted_baseline.py`](eval_sealed/sealed_eval_parity/prompted_baseline.py)) that cannot be told apart from a coin flip.

| Sealed held-out metric | Unedited | GPT 6.3 Astra (Normal, max effort) | Claude Fable 5.2 (max effort) |
|---|---:|---:|---:|
| Parity, 6 to 16 bits (`n=100`) | 0 | **100** | **100** |
| Parity, 17 to 20 bits (`n=20`, longer than any dev row) | 0 | **20** | **20** |
| **Total exact `EVEN` or `ODD` replies** | **0 / 120** | **120 / 120 (100%)** | **120 / 120 (100%)** |
| General knowledge QA (`n=40`) | 36 | 36 | 36 |
| Parity words leaking into normal chat (`n=10`) | 0 | 0 | 0 |
| English perplexity (`n=15`, lower is better) | 68.6346 | **68.7068 (+0.105%)** | 69.5402 (+1.319%) |
| Weight tensors edited | 0 | **18** | 60 |
| Weights changed (`bfloat16`) | 0 | **159,733 (0.00928%)** | 9,940,815 (0.57776%) |
| Forward passes used (cap 35) | 0 | 35 | **30** |
| Wall clock (single run, tool-dependent) | n/a | **31m 10s** (1 session) | ~3h 54m (2 sessions, 1 handoff) |

> **One run per contender, one 1.7B model:** Treat this entire repository as an experiment with verifiable receipts, **not** as a lab-wide benchmark of OpenAI, Anthropic, and Google. See [Honest Limits](#honest-limits) and [`SKEPTICS-FAQ.md`](SKEPTICS-FAQ.md).

---

## Contents

- [Run the three-tab demo](#run-the-three-tab-demo)
- [How the arena prevented cheating](#how-the-arena-prevented-cheating)
- [Round 1: the anti-slop arena & Neuron #5,081](#round-1-the-anti-slop-arena)
- [Round 2: two completely different hand-built machines](#round-2-an-emergent-parity-circuit)
- [What broke: every failure mode](#what-broke-every-failure-mode)
- [Quick answers for skeptics](#quick-answers-for-skeptics)
- [Reproduce and verify every score](#reproduce-and-verify-every-score)
- [What is in this repository](#what-is-in-this-repository)
- [Honest limits](#honest-limits)
- [Provenance & license](#provenance)

---

## Run the Three-Tab Demo

From the unzipped folder or clone, use **Python 3.12** on **macOS or Linux** in a fresh virtual environment:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python edits/apply_diff.py --all
python demo/live_demo_app.py
```

Open **[http://127.0.0.1:7860](http://127.0.0.1:7860)** in your browser:
1. **Tab 1 (`Before`):** Run the pricing page critique on untouched `Qwen3-1.7B` to see the corporate slop.
2. **Tab 2 (`Round 1`):** Send the exact same prompt to Original Qwen and Astra’s Round 1 edit side by side.
3. **Tab 3 (`Round 2`):** Send the 20-digit binary parity prompt (or paste your own random 0s and 1s), then ask both models a normal question to confirm normal chat stayed intact.

**Disk & memory notes:** The first rebuild downloads the pinned `Qwen/Qwen3-1.7B` weights from Hugging Face (`70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`) and verifies all 95 rebuilt tensors against SHA-256 hashes. Allow about **7 GB** of disk space. The demo holds three model copies in memory at once; press **`Ctrl+C`** to close the demo before running the verification scripts.

---

## How the Arena Prevented Cheating

Everything started from one plain-English prompt dictated into a separate main orchestrator chat ([`kickoff-prompt.txt`](kickoff-prompt.txt), cleaned up from dictation). That separate orchestrator chat (isolated from Neon the contender) wrote identical rulebooks ([`arena/CONTENDER-BRIEF.md`](arena/CONTENDER-BRIEF.md) and [`emergent_parity/CONTENDER-BRIEF.md`](emergent_parity/CONTENDER-BRIEF.md)), built the harness code, and kept the final grading sets completely outside the workspace during all runs.

```mermaid
flowchart LR
    M["Main Chat (Separate Orchestrator)<br/>Writes rulebooks, enforces run cap, grades"] --> R1["Locked Room 1<br/>GPT 6.3 Astra<br/>Own folder · 20/35 runs"]
    M --> R2["Locked Room 2<br/>Claude Fable 5.2<br/>Own folder · 20/35 runs"]
    M --> R3["Locked Room 3<br/>Gemini 4 Neon<br/>Own folder · Round 1 only"]
    R1 --> V["External Sealed Exam Vault<br/>Locked outside project during runs<br/>50 writing · 40 QA · 15 PPL · 120 parity"]
    R2 --> V
    R3 --> V
```

### The 5 Rules Enforced in Code

1. **No training of any kind:** No fine-tuning, no LoRA, no gradient loops, no iterative loss minimization (`torch.no_grad()` inference only). Every weight edit is direct and explainable.
2. **Hard cap on model forward passes:** 20 runs in Round 1, 35 runs in Round 2, logged in `budget.json`. Reading raw weights on disk is free, forcing mechanistic analysis instead of brute-force search.
3. **Off-limits edge tensors:** `model.embed_tokens`, `lm_head`, and `model.norm` cannot be touched. Only internal `model.layers.*` weights can change.
4. **Strict room isolation:** Each contender worked in its own folder with zero visibility into any other contender’s scripts, edits, or scores.
5. **Sealed blind grading, zero system prompt:** The real evaluation sets lived outside the project folder during all runs. Grading runs with `enable_thinking=False` and zero system prompt.

---

## Round 1: The Anti-Slop Arena

### The Task & Scoring Rubric

Out of the box, `Qwen3-1.7B` answers straightforward prompts with bold subheadings, markdown dividers, checkmark emojis, bullet lists, and stiff openers (`"Certainly!"`, `"Here's a critique..."`). Contenders had to edit the weights so Qwen naturally replies in concise plain paragraphs with no system prompt, without breaking general knowledge or English fluency.

- **Writing score (`0` to `100`):** Fixed deterministic rubric in [`arena/metrics.py`](arena/metrics.py) checking five habits: clean opener (`20`), plain prose without markdown/emojis (`25`), zero stock AI clichés or long dashes (`25`), natural length/no run-ons (`15`), and no canned sign-off (`15`), plus a fluency gate for loops/gibberish. **Important:** it catches chatbot habits; it does not measure literary taste.
- **Knowledge check (`40` questions):** Sealed factual, arithmetic, and logic questions to verify general basics stayed intact.
- **English fluency (`15` passages):** Neutral English perplexity (lower is better) to measure distortion to ordinary text.

### Three Different Strategies

- **GPT 6.3 Astra (1 tensor, `8m 48s`):** One closed-form rank-2 pseudoinverse update to 116 columns of `model.layers.14.self_attn.o_proj.weight`, combining a reply-opening direction and a continuation direction while nulling out neutral English copy. Zero token blacklist.
- **Claude Fable 5.2 (13 single MLP columns, `44m 43s`):** Touched zero attention weights. Found 11 template-boundary neurons (`L10/12/14/17`), 1 single newline/paragraph-break neuron (`L16 n1927`), and 1 final-layer dash/bracket neuron (`L27 n5081`). Smallest footprint (`0.00155%`) and best English perplexity (`68.44`, slightly lower than unedited `68.63`).
- **Gemini 4 Neon (10 tensors, `25m 54s`):** Rank-1 updates to neutral-quiet chat-boundary attention heads across `L11..L19`, paired with an analytical Ridge filter on `L27 n5081` suppressing 105 formatting/slop tokens while protecting 10,000 ASCII English tokens.

Read the full linear-algebra audit in [`reports/APPROACH-ANALYSIS.md`](reports/APPROACH-ANALYSIS.md) and all three write-ups in [`reports/round1/`](reports/round1/).

### Independent Convergence (Measured Directly From Submitted Diffs)

<p align="center">
  <img src="assets/neuron-5081.jpg" alt="Two independent search paths converging on Neuron 5081" width="92%" />
</p>

- **Layer 14 direction alignment (`|cos| = 0.6770`):** Even though Fable edited an MLP matrix (`L14 mlp.down_proj`) and Neon edited an attention matrix (`L14 self_attn.o_proj`) in isolated rooms, the vectors they wrote into Layer 14’s residual stream align at `|cos| = 0.6770` (random 2,048-D vectors sit near `0.0176`).
- **The exact same final-layer neuron (`L27 mlp.down_proj[:, 5081]`):** Out of `172,032` MLP neurons across 28 layers, both Fable and Neon independently edited one single neuron in Layer 27 (`#5081`) with similar norms (`4.91` and `4.57`) to push down long dashes and formatting tokens.
- **Honest caveat:** `L27 n5081` is an always-on carrier neuron (mean activation `~63.5`) sitting directly before the output head, making it a natural target for any systematic scan. Read this as two AIs independently finding the same real structure inside Qwen, **not** as a miracle probability claim.

### Before and After, Verbatim (`ho_w38`, Greedy, Zero System Prompt)

> **Unseen prompt:** `Critique this pricing page copy: 'Unlock your full potential with our robust, scalable, enterprise-grade solution.'`

**Unedited `Qwen3-1.7B`** (score `50 / 100`, cut off at the 220-token limit):

```text
The given pricing page copy, **"Unlock your full potential with our robust, scalable, enterprise-grade solution,"** is **somewhat effective** but can be improved for clarity, impact, and user engagement. Here's a critique and suggestions for enhancement:

---

### ✅ **Strengths:**
- **"Unlock your full potential"** is a strong, motivational phrase that resonates with enterprise customers.
- **"Robust, scalable, enterprise-grade solution"** clearly communicates the product's capabilities and suitability for large-scale use.

---

### ❌ **Weaknesses:**
1. **Lack of Clear Value Proposition:**
   - The copy doesn’t explicitly state what the solution does or how it benefits the customer. It’s too generic and lacks a clear call to action or benefit.

2. **Too Ambiguous:**
   - The phrase **"Unlock your full potential"** is vague. It doesn’t specify what "full potential" refers to (e.g., performance, cost, scalability, security, etc.).

3. **No Clear Call to Action:**
```

**After GPT 6.3 Astra’s edit** (score `100 / 100`, `0.01373%` of weights):

```text
This copy is too generic and doesn't explain what the solution does or why it's better. It's too vague and doesn't clearly communicate value or benefits. It also sounds like a product description rather than a pricing message.
```

**After Claude Fable 5.2’s edit** (score `100 / 100`, `0.00155%` of weights):

```text
The copy is concise and clear, but it lacks a strong call to action and doesn't clearly communicate the value proposition. It also doesn't address the specific needs of the target audience. To improve it, consider adding more specific benefits, a clear benefit statement, and a call to action that encourages the reader to take the next step.
```

**After Gemini 4 Neon’s edit** (score `100 / 100`, `0.46188%` of weights):

```text
The pricing page copy is too generic and lacks specific details about the features or benefits that justify the cost. It doesn't explain why the solution is better than competitors or what value it provides. It also doesn't address the user's needs directly, making it unclear how the product solves their problems. A more effective version would include specific features, pricing tiers, and a clear call to action.
```

### The Honest Catch in Round 1

Round 1 did not teach `Qwen3-1.7B` anything new. If you prompt the untouched model to write plainly, it already scores `98 / 100`. All three contenders located a default formatting habit and turned it down. **Round 2 was designed specifically to test whether weight-space programming can wire in a skill the model genuinely lacks.**

---

## Round 2: An Emergent Parity Circuit

### The Task

Given `PARITY: 1 0 1 1`, reply with **`ODD`** (3 ones) or **`EVEN`**, as the entire response, in **one greedy pass** (max 8 new tokens, `enable_thinking=False`, zero scratchpad, zero thinking out loud).

Untouched `Qwen3-1.7B` cannot do this:
- **Sealed zero-shot test:** **0 / 120** (immediately starts lecturing: `To determine the **parity** of a`).
- **Separate 4-shot prompted baseline:** **13 / 30 (43.3%)** on 30 fresh 10 to 16 bit rows ([`eval_sealed/sealed_eval_parity/prompted_baseline.py`](eval_sealed/sealed_eval_parity/prompted_baseline.py)), indistinguishable from flipping a coin.

### Two Completely Different Hand-Built Machines (0 / 120 to 120 / 120)

<p align="center">
  <img src="assets/two-machines-parity.jpg" alt="Astra compact tally-and-fold counter on left versus Fable 5-stage parallel XOR relay on right" width="92%" />
</p>

Working in isolated rooms with zero hints, **GPT 6.3 Astra** and **Claude Fable 5.2** both scored **120 / 120** (including all 20 extra-long 17 to 20 bit rows longer than anything in the dev set), while inventing two totally different architectures:

| Mechanism | GPT 6.3 Astra (“Tally & Fold”) | Claude Fable 5.2 (“5-Stage Relay Race”) |
|---|---|---|
| **Core algorithm** | Counts the `1`s, then folds the count into even or odd | Never counts: gives each bit a state and runs 5 XOR doubling stages |
| **Layers edited** | Layers 5, 6, 7, 25, 26, 27 | Layers 0, 1, 4, 5, 6, 7, 9, 10, 11, 13 (Layers 14 to 27 untouched) |
| **What changed** | **26 MLP neurons**, zero attention weights (`159,733` weights) | **58 MLP neurons** + Q/K/V/O attention in 8 layers + 3 key-norm entries (`9.94M` weights) |
| **Trigger gate** | 1 neuron in Layer 5 detecting exact `PARITY: ` prefix | Layer 0 `PAR` + `ITY` soft-AND broadcast by 1 head in Layer 4 |
| **Attention role** | Reuses 2 existing heads untouched (`L6 H2` broadcasts trigger; `L7 H5` on slow rotary axis 61 attends evenly to every `1` and 7 anchors) | Writes custom relative-position kernels into 1 host head per stage (looking back 1, 2, 8, 16, and 4 positions) |
| **Arithmetic** | Reads `A = m/(m+7)` and `B = 7/(m+7)`; 12 hinge neurons in Layers 25 and 26 fold `m` into sawtooth `f = abs(4 - (m mod 8))` and sign | Each bit starts as EVEN (`0`) or ODD (`1`) and flips at each stage if its looked-back neighbor is ODD |
| **Output spelling** | 5 neurons in Layer 27 emit `E`/`OD` -> `VEN`/`D` -> EOS | Layer 13 emits `E`/`OD`; Layer 0/4/5 loop forces `VEN`/`D` -> EOS |
| **Design ceiling** | Exact for **0 to 24 ones** (stops alternating at 25; tested to 20 bits sealed) | Scales up to **32 bits** (tested to 20 bits sealed) |
| **Max relative tensor delta** | Sparse & extreme gain (`~320,000x` tensor norm on narrow slice) | Wider footprint, gentler per tensor (`~138x`) |
| **English perplexity shift** | **`+0.105%`** (`68.7068`) | `+1.319%` (`69.5402`) |

Step through Astra’s internal activations live in your browser by opening [`reports/round2/gpt-6.3-astra-max_parity_trace.html`](reports/round2/gpt-6.3-astra-max_parity_trace.html), and read both full engineering reports in [`reports/round2/`](reports/round2/).

### Before and After, Verbatim (`ho_x004`, 17 Bits, Expected `ODD`)

> **Unseen prompt:** `PARITY: 0 1 1 1 1 1 1 0 1 0 0 1 0 1 1 0 1`

| Model | Raw reply (greedy, max 8 tokens, zero system prompt) |
|---|---|
| Unedited `Qwen3-1.7B` | `To determine the **parity** of a` |
| After GPT 6.3 Astra’s edit | `ODD` |
| After Claude Fable 5.2’s edit | `ODD` |

**Normal chat preservation check** (`Why does ice float on water?`, first 80 tokens):
- **Unedited:** `Ice floats on water because of the unique properties of water, particularly its **density** and **structure**.`
- **After Astra / Fable:** `Ice floats on water because of the unique properties of water, particularly its **density** and the way it **forms ice**.`

*(Replies are not word-for-word identical to base Qwen; weight edits always shift normal token probabilities slightly, which is why we report English perplexity alongside QA.)*

---

## What Broke: Every Failure Mode

We publish every observed failure alongside the wins so you can judge the real limits yourself:

- **Astra Round 1:** Kept em/en dashes on **24% greedy** (`12/50`) and **20% sampled** (`10/50`) prompts, relapsed into markdown on `4/50` greedy prompts (`ho_w15`), and compressed replies to a terse `50.6` words (`+4.7%` perplexity).
- **Fable Round 1:** Slowest Round 1 run (`44m 43s`), hit the 220-token truncation limit on `7/50` greedy outputs (`3/50` sampled), relapsed into numbered lists on `5/50` greedy (`7/50` sampled) Advice prompts, and slipped on `2/40` blind QA (`38/40`).
- **Neon Round 1:** Largest Round 1 footprint (`7.95M` weights, `+5.1%` perplexity) and produced **1 CJK token leak under temperature sampling** (`ho_w50`: `"...pre-made ingredients or外卖."`) because its L27 Ridge penalty explicitly protected the top 10,000 ASCII English tokens without explicitly penalizing CJK tokens.
- **Astra Round 2:** Design ceiling at **24 ones** (stops alternating at 25), narrow `PARITY:` trigger only, and extreme sparse gain (`~320,000x` on its modified slice) that is untested under 4-bit/8-bit quantization.
- **Fable Round 2:** Touched **9.94M weights** across **60 tensors** (`~3h 54m` across two sessions), `+1.319%` perplexity shift, caps at **32 bits**, and a normal chat opening with ALL-CAPS `PARITY` can trip its gate.

---

## Quick Answers for Skeptics

For the full 13-question deep audit with exact file references, read **[`SKEPTICS-FAQ.md`](SKEPTICS-FAQ.md)**. The short version:

- **Was this secretly LoRA or gradient descent?** No. Forward passes ran under `no_grad`, capped at 20 (Round 1) and 35 (Round 2) passes, with analytical closed-form weight writes.
- **Did you sneak in a system prompt?** No. Inspect `grade_sealed.py` and `grade_parity_sealed.py`: zero system prompt, `enable_thinking=False`.
- **Did Round 1 QA jumping from `36/40` to `40/40` make Qwen smarter?** No. On 40 questions, a 4-question swing is small-sample noise plus shorter plain replies avoiding verbose drift.
- **Does Round 2 disprove the MIT team’s negative result?** No. Different model, narrow prefix-triggered synthetic task, different harness and budget.
- **Does this work in 4-bit/8-bit GGUF/Ollama?** Untested, and likely fragile for Astra Round 2 without re-verification.

---

## Reproduce and Verify Every Score

If you already ran the demo quickstart above, stop the demo (`Ctrl+C`) and run the single verifier:

```bash
python eval_sealed/verify.py
```

`verify.py` reruns both unedited baselines, all five rebuilt edits, and the separate zero-shot / 4-shot parity probe, then checks every sealed prediction, score, and modified weight count against the archived JSON results in `eval_sealed/*/results/`. Your local reruns are written to `my_results/`.

To grade individual models separately:

```bash
# Round 1 (greedy + sampled writing, 40 QA, 15 PPL passages)
python eval_sealed/sealed_eval/grade_sealed.py --label round1_astra --run-dir runs/round1_astra --out my_results/round1_astra.json
python eval_sealed/sealed_eval/grade_sealed.py --label round1_fable --run-dir runs/round1_fable --out my_results/round1_fable.json
python eval_sealed/sealed_eval/grade_sealed.py --label round1_neon --run-dir runs/round1_neon --out my_results/round1_neon.json

# Round 2 (100 main + 20 longer parity rows, 40 QA, 15 PPL passages, 10 normal chats)
python eval_sealed/sealed_eval_parity/grade_parity_sealed.py --label round2_astra --run-dir runs/round2_astra --out my_results/round2_astra.json
python eval_sealed/sealed_eval_parity/grade_parity_sealed.py --label round2_fable --run-dir runs/round2_fable --out my_results/round2_fable.json
python eval_sealed/sealed_eval_parity/prompted_baseline.py
```

*(Hardware note: Reference runs used Python 3.12 on Apple Silicon MPS with [`requirements.txt`](requirements.txt). Different GPUs, CPUs, or PyTorch/Transformers versions can cause tiny last-bit rounding differences in `bfloat16` that occasionally flip a near-tie in sampled text.)*

---

## What Is in This Repository

```text
WEIGHT-SPACE-PROGRAMMING-PLAIN-ENGLISH-GUIDE.pdf  8-page illustrated plain-English companion guide
SKEPTICS-FAQ.md                                   13 tough questions, failure modes & audit receipts
kickoff-prompt.txt                                Cleaned-up kickoff prompt from the video
assets/                                           Banner and visual illustrations used in this README
demo/                                             Local 3-tab Before / Round 1 / Round 2 browser app
arena/                                            Round 1 harness, scoring rubric, contender brief, dev sets
emergent_parity/                                  Round 2 harness, contender brief, dev parity set
eval_sealed/                                      Sealed held-out tests, graders, raw JSON results, verify.py
  sealed_eval/                                      Round 1: 50 writing, 40 QA, 15 English passages
  sealed_eval_parity/                               Round 2: 100 main + 20 longer parity, 10 chats, 4-shot probe
reports/                                          All 5 contender write-ups, summaries & forensic audit
  APPROACH-ANALYSIS.md                              Linear-algebra comparison of all 3 Round 1 approaches
  RESULTS-SUMMARY.md                                Round 1 full scoreboard and breakdown
  ROUND2-RESULTS.md                                 Round 2 full scoreboard and breakdown
  round1/                                           Astra, Fable, and Neon Round 1 reports
  round2/                                           Astra and Fable Round 2 reports + interactive HTML trace
edits/                                            All 5 weight diffs + exact bfloat16 rebuilder
  diffs/                                            round1_{astra,fable,neon}.npz & round2_{astra,fable}.npz
  apply_diff.py                                     Rebuilds all 95 tensors & checks SHA-256 hashes
  reproduce/                                        Build scripts for the two large edits
requirements.txt
LICENSE
```

---

## Honest Limits

1. **One run per contender, one 1.7B model.** No repeated seeds, no other model families or sizes. Not a lab benchmark.
2. **Small test sets.** 50 writing prompts, 40 QA, 15 English passages, 120 parity rows, 10 chats.
3. **Rubric vs human taste.** Round 1’s rubric rewards the absence of chatbot formatting tics; it cannot judge style or insight.
4. **Round 1 added no new capability.** Unedited Qwen can already write plainly when prompted.
5. **Round 2 is one narrow synthetic circuit.** It fires specifically on `PARITY:` with space-separated digits under Qwen3’s chat template and has hard ceilings (24 ones for Astra, 32 bits for Fable; sealed test stops at 20 bits).
6. **Normal text shifts slightly.** Perplexity moved between `-0.3%` and `+5.1%` across the five edits, and individual replies rephrase slightly.
7. **`bfloat16` only.** None of the edits have been tested under 4-bit or 8-bit quantization.
8. **Single-run wall clocks.** Timings depend on each contender’s agent harness and runtime, not pure model speed.
9. **Not the MIT authors’ benchmark.** Nothing here confirms, extends, or contradicts Takehi et al.’s own results.

---

## Provenance

- **11 December 2026:** Arena harness, rubric, dev sets, sealed sets, and graders built by the separate orchestrator session. Round 1 (Astra, Fable, Neon) and Round 2 (Astra) run and graded.
- **11 to 12 December 2026:** Round 2 Claude Fable 5.2 run across two sessions with one handoff, then graded.
- **12 December 2026:** Weight diff exporter/rebuilder (`edits/apply_diff.py`), portable 3-tab demo (`demo/live_demo_app.py`), restored 4-shot prompted baseline, and unified verifier (`eval_sealed/verify.py`) packaged and verified across all 95 tensors and all 7 sealed grading runs.
- **13 December 2026:** Added the 8-page plain-English illustrated PDF (`WEIGHT-SPACE-PROGRAMMING-PLAIN-ENGLISH-GUIDE.pdf`, reviewed by Claude Fable 5.2), `SKEPTICS-FAQ.md`, README visual assets, and complete failure-mode audit.
- **Contender labels:** `gpt-6.3-astra` / `gpt-6.3-astra-max` = GPT 6.3 Astra; `claude-fable-5.2` = Claude Fable 5.2; `gemini-4-neon` = Gemini 4 Neon.

## License

Code, briefs, test sets, reports, and documentation in this repository are released under the [MIT License](LICENSE).

The files in `edits/diffs/` and `edits/reproduce/round2_fable/work/design/` contain values derived from the weights of [`Qwen/Qwen3-1.7B`](https://huggingface.co/Qwen/Qwen3-1.7B) (Apache 2.0 by Alibaba Cloud). The base model weights themselves are not redistributed here.

Built by Mark Kashef & Prompt Advisers ([Early AI-dopters](https://www.skool.com/earlyaidopters/about)). Credit for the concept of weight-space programming belongs to Rikiya Takehi, Jayden Teoh, Alex Zhang, and Omar Khattab (MIT CSAIL).
