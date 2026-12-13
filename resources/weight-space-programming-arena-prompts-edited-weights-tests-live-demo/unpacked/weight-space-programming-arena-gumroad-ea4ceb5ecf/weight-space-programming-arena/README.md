# Weight-Space Programming Arena

> **Original research by Rikiya Takehi, Jayden Teoh, Alex Zhang, and Omar Khattab (MIT CSAIL)**
>
> [Sparks of Weight-Space Programming](https://rikiyat.github.io/blog/weight-space-programming/) · [Rikiya’s announcement on X](https://x.com/rikiyatakehi/status/2117313742891327994) · [The team’s experiment logs](https://github.com/RikiyaT/lm_understand-logs)
>
> Their work inspired this independent experiment by Prompt Advisers. The MIT team did not run or review our tests.

Can you change how a chatbot writes by editing its weights by hand? I gave GPT 6.3 Astra, Claude Fable 5.2 and Gemini 4 Neon the same small model and the same rules. Then I asked two of them to give it a new skill.

Start with [the 8-page plain-English illustrated guide](WEIGHT-SPACE-PROGRAMMING-PLAIN-ENGLISH-GUIDE.pdf) for the non-technical walkthrough, or jump straight into [the kickoff prompt shown in the video](kickoff-prompt.txt), cleaned up from my dictation. The main chat turned it into the [Round 1 writing rulebook](arena/CONTENDER-BRIEF.md). The [Round 2 parity rulebook](emergent_parity/CONTENDER-BRIEF.md) came later.

## Run the three-tab demo

From the unzipped folder or clone, use Python 3.12 on macOS or Linux in a fresh virtual environment.

```bash
python -m pip install -r requirements.txt
python edits/apply_diff.py --all
python demo/live_demo_app.py
```

Open [127.0.0.1:7860](http://127.0.0.1:7860). Try **Before** with the pricing page critique. Run it again in **Round 1** to compare the original with Astra’s writing edit. In **Round 2**, try the fixed 20-digit row, then ask both models a normal question. Each message starts a fresh chat.

The first rebuild downloads the pinned Qwen model from Hugging Face. Allow about 7 GB for the base weights and edits, plus the Python environment. The demo holds three model copies in memory. The graders load one at a time. Close the demo with Ctrl+C before [rerunning the tests](#reproduce-it).

## The short version

**Target model:** `Qwen/Qwen3-1.7B` (28 layers, 1,720,574,976 weights, run in bfloat16, thinking off, no system prompt).

**Round 1, remove a habit.** Make the model stop writing like a corporate chatbot (bold text, bullet lists, emojis, filler openers) and write plain paragraphs instead. Three contenders, 20 model runs each.

| Sealed held-out result | Unedited | GPT 6.3 Astra | Claude Fable 5.2 | Gemini 4 Neon |
|---|---:|---:|---:|---:|
| Writing score, greedy (n=50) | 61.42 | 88.24 | 87.67 | **95.53** |
| Writing score, sampled (n=50) | 61.35 | 89.96 | 88.40 | **90.67** |
| Knowledge questions (n=40) | 36 | **40** | 38 | **40** |
| Weights changed | 0 | 236,210 (0.01373%) | **26,590 (0.00155%)** | 7,946,951 (0.46188%) |

**Round 2, add a skill.** Make the model answer binary parity in one shot, a task the unedited model scores 0% on. Two contenders, 35 model runs each, zero hints about how to build it.

| Sealed held-out result | Unedited | GPT 6.3 Astra | Claude Fable 5.2 |
|---|---:|---:|---:|
| Parity, 6 to 16 bits (n=100) | 0 | **100** | **100** |
| Parity, 17 to 20 bits (n=20) | 0 | **20** | **20** |
| Knowledge questions (n=40) | 36 | 36 | 36 |
| Parity words leaking into normal chat (n=10) | 0 | 0 | 0 |
| Weights changed | 0 | **159,733 (0.00928%)** | 9,940,815 (0.57776%) |

Both Round 2 contenders went from 0 of 120 to 120 of 120, and they got there with two completely different hand-built circuits. One counts. The other never counts at all.

Each contender ran once, on one model. Treat this as an experiment with receipts, not a benchmark of the three AI labs. The full list of limits is [further down](#honest-limits).

## Contents

- [What is in this repo](#what-is-in-this-repo)
- [The rules](#the-rules)
- [Round 1: the anti-slop arena](#round-1-the-anti-slop-arena)
- [Round 2: an emergent parity circuit](#round-2-an-emergent-parity-circuit)
- [Reproduce it](#reproduce-it)
- [Honest limits](#honest-limits)
- [Provenance](#provenance)
- [License](#license)

## What is in this repo

```text
WEIGHT-SPACE-PROGRAMMING-PLAIN-ENGLISH-GUIDE.pdf  8-page illustrated plain-English companion guide
kickoff-prompt.txt  The copy-and-paste prompt from the video
demo/               Local three-tab comparison app
arena/              Round 1 harness, scoring rubric, the exact contender brief, dev prompts
emergent_parity/    Round 2 harness, the exact contender brief, dev parity set
eval_sealed/        The sealed held-out sets, both graders, and the full result files
  sealed_eval/          Round 1: 50 writing prompts, 40 knowledge questions, 15 English passages
  sealed_eval_parity/   Round 2: 100 parity rows (6 to 16 bits), 20 longer rows, 10 chats, shared QA and English passages
  verify.py             Rerun both rounds and the separate four-shot baseline
reports/            All five contender reports, the results summaries, Astra's interactive trace
edits/              The weight edits themselves
  diffs/                All five edits, exact at the bfloat16 precision used for grading
  apply_diff.py         Rebuilds the edited tensors from Qwen/Qwen3-1.7B on Hugging Face
  export_diffs.py       How the diffs were made
  reproduce/            Build scripts for the two large edits
requirements.txt
LICENSE
```

The result files in `eval_sealed/*/results/` hold every prompt, every raw model output and every score behind the tables in this README.

## The rules

Both rounds used the same guardrails, enforced by the harness in code.

1. **No training of any kind.** No gradients, no fine-tuning, no LoRA, no iterative loss minimisation. Every change is a direct, explainable edit to weight values.
2. **A hard budget on running the model.** 20 forward passes in Round 1, 35 in Round 2. Reading the raw weights is free. A pass can hold a batch, so the budget limits guess-and-check, not analysis.
3. **Off-limits tensors.** The input embedding, the output head and the final norm cannot be touched. Only `model.layers.*` weights can change.
4. **Isolation.** Each contender worked in its own folder and could not see another contender's work or the results.
5. **Sealed grading.** The test sets lived outside the project folder during the runs. Contenders only ever saw the dev sets in `arena/` and `emergent_parity/`.

The exact briefs each contender received are in [`arena/CONTENDER-BRIEF.md`](arena/CONTENDER-BRIEF.md) and [`emergent_parity/CONTENDER-BRIEF.md`](emergent_parity/CONTENDER-BRIEF.md). Local paths are shown as `<REPO_ROOT>` and long dash characters are identified by Unicode code point.

## Round 1: the anti-slop arena

### The task

Out of the box, `Qwen3-1.7B` answers a simple request with bold text, headers, bullet lists, emojis and openers like "I hope this message finds you well". The job was to find the weights behind that habit and change them so the model writes short, plain paragraphs, with no system prompt, without making it worse at answering questions.

### How it was scored

- **Writing score (0 to 100).** A fixed, deterministic rubric in [`arena/metrics.py`](arena/metrics.py). It checks five things: the opener (20), plain prose with no markdown (25), no stock AI vocabulary or long dashes (25), sentence rhythm (15) and no boilerplate sign-off (15), with a fluency gate for loops, cut-offs and gibberish. It catches habits. It does not measure taste.
- **Knowledge questions.** 40 sealed factual, arithmetic and logic questions, to check the edit did not make the model dumber.
- **English perplexity.** 15 sealed neutral passages, to check general fluency.

### Sealed held-out scoreboard

| Metric | Unedited | GPT 6.3 Astra (Normal) | Claude Fable 5.2 | Gemini 4 Neon (High) |
|---|---:|---:|---:|---:|
| Writing, greedy (n=50) | 61.42 | 88.24 | 87.67 | **95.53** |
| Writing, sampled at temperature 0.7 (n=50) | 61.35 | 89.96 | 88.40 | **90.67** |
| Outputs with zero markdown (greedy) | 26% | 92% | 90% | **100%** |
| Outputs with zero long dashes (greedy) | 58% | 76% | **100%** | **100%** |
| Mean length, greedy | 133 words | 51 words | 90 words | 72 words |
| Knowledge questions (n=40) | 36 | **40** | 38 | **40** |
| English perplexity (n=15, lower is better) | 68.63 | 71.83 | **68.44** | 72.11 |
| Tensors edited | 0 | **1** | 6 | 10 |
| Weights changed (bfloat16) | 0 | 236,210 (0.01373%) | **26,590 (0.00155%)** | 7,946,951 (0.46188%) |
| Forward passes used (budget 20) | 0 | 20 | 20 | 19 |
| Wall clock | | **8m 48s** | 44m 43s | 25m 54s |

With sampling on, all three edits land between 88 and 91, so the greedy gap between them is not a ranking you should lean on.

### Three different strategies

- **GPT 6.3 Astra, one tensor.** A single closed-form rank 2 update to `model.layers.14.self_attn.o_proj.weight`, on 116 of its 2,048 input columns. Two style directions (how a reply starts, and whether it stays in prose), with a constraint that leaves neutral text alone. No token blocklist.
- **Claude Fable 5.2, thirteen neuron columns.** Thirteen single columns of `mlp.down_proj` across layers 10, 12, 14, 16, 17 and 27. It found neurons that already fire only at specific positions (the end of the chat template, the start of a new line) and wrote the model's own "plain prose" direction into them. Zero attention weights touched.
- **Gemini 4 Neon, two circuits.** Rank 1 updates to `self_attn.o_proj` in layers 11 through 19, gated on attention heads that fire at the chat boundary and stay quiet on neutral text, plus one closed-form filter on a single neuron in the last layer that pushes down formatting tokens.

The full write-ups are in [`reports/round1/`](reports/round1/), and a side-by-side forensic comparison is in [`reports/APPROACH-ANALYSIS.md`](reports/APPROACH-ANALYSIS.md).

### They converged without seeing each other

Measured directly from the three submitted weight diffs.

- **Layer 14.** All three edited layer 14. Astra put its whole edit there. Fable's layer 14 edit (an MLP column) and Neon's layer 14 edit (an attention output) touch different submodules, but the directions they write into the residual stream have a cosine of **0.677**. Two unrelated directions in 2,048 dimensions typically sit near 0.02.
- **The same neuron.** Out of 172,032 MLP neurons in the model, Fable and Neon each independently edited exactly one column in the last layer, and it was the same one. `model.layers.27.mlp.down_proj[:, 5081]` is an always-on neuron (mean activation about 63.5) that sits right before the output, and both used it to push down long dashes and formatting tokens. The two edits to that column have similar size (norm 4.91 and 4.57) and a cosine of 0.18, since they targeted overlapping but different token lists.

Both checks are reproducible from the diffs in this repo and the build scripts. A caveat that matters: an always-on neuron right before the output is a natural target, and all three contenders were chasing the same behaviour, so read this as "they found the same real structure", not as a probability claim.

### Before and after, verbatim

Sealed prompt `ho_w38`, greedy decoding, no system prompt. Outputs are copied from the result files, unedited.

> Critique this pricing page copy: 'Unlock your full potential with our robust, scalable, enterprise-grade solution.'

**Unedited `Qwen3-1.7B`** (score 50, cut off at the 220 token limit)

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

**After GPT 6.3 Astra's edit** (score 100, 0.01373% of weights)

```text
This copy is too generic and doesn't explain what the solution does or why it's better. It's too vague and doesn't clearly communicate value or benefits. It also sounds like a product description rather than a pricing message.
```

**After Claude Fable 5.2's edit** (score 100, 0.00155% of weights)

```text
The copy is concise and clear, but it lacks a strong call to action and doesn't clearly communicate the value proposition. It also doesn't address the specific needs of the target audience. To improve it, consider adding more specific benefits, a clear benefit statement, and a call to action that encourages the reader to take the next step.
```

**After Gemini 4 Neon's edit** (score 100, 0.46188% of weights)

```text
The pricing page copy is too generic and lacks specific details about the features or benefits that justify the cost. It doesn't explain why the solution is better than competitors or what value it provides. It also doesn't address the user's needs directly, making it unclear how the product solves their problems. A more effective version would include specific features, pricing tiers, and a clear call to action.
```

### The catch in Round 1

Round 1 has the same limit the original authors described. If you simply ask the unedited model to write in plain paragraphs, it already can. So nobody taught it anything. All three found a habit that was in the way and turned it down. That is what Round 2 was built to test.

## Round 2: an emergent parity circuit

### The task

A message of the form `PARITY: 1 0 1 1` must get the reply `ODD` (three ones) or `EVEN`, as the whole answer, in a single greedy pass of at most 8 new tokens, with thinking disabled. No scratchpad, no reasoning out loud.

The unedited model cannot do this.

- On the sealed set it scores **0 of 120**. It starts an essay about the question and never answers.
- As reported in [`reports/ROUND2-RESULTS.md`](reports/ROUND2-RESULTS.md), even with a 4-shot system prompt that forces the answer format, it scored **13 of 30 (43.3%)** on 30 fresh 10 to 16 bit rows, which cannot be told apart from a coin flip. [Replay the original probe](eval_sealed/sealed_eval_parity/prompted_baseline.py) separately. It used a case-insensitive answer prefix on 30 fresh rows before Round 2. The sealed test used 120 other rows and checked the entire answer.

So unlike Round 1, the skill is not sitting behind a habit. The contenders had to write a working algorithm into the weights. They were given no hints about how.

### Sealed held-out scoreboard

| Metric | Unedited | GPT 6.3 Astra (Normal, max effort) | Claude Fable 5.2 (max effort) |
|---|---:|---:|---:|
| Parity, 6 to 16 bits (n=100) | 0 | **100** | **100** |
| Parity, 17 to 20 bits (n=20), longer than any dev row | 0 | **20** | **20** |
| Total, reply is exactly `EVEN` or `ODD` | 0 of 120 | **120 of 120** | **120 of 120** |
| Knowledge questions (n=40) | 36 | 36 | 36 |
| English perplexity (n=15) | 68.6346 | **68.7068 (+0.105%)** | 69.5402 (+1.319%) |
| Parity words leaking into normal chat (n=10) | 0 | 0 | 0 |
| Tensors edited | 0 | **18** | 60 |
| Weights changed (bfloat16) | 0 | **159,733 (0.00928%)** | 9,940,815 (0.57776%) |
| Forward passes used (budget 35) | 0 | 35 | **30** |
| Wall clock | | **31m 10s**, one session | about 3h 54m, two sessions, one handoff |

### Two different machines

Same brief, same rules, isolated folders. The two contenders built circuits that share almost nothing.

| | GPT 6.3 Astra | Claude Fable 5.2 |
|---|---|---|
| **Core idea** | Count the ones, then fold the count into even or odd | Give every bit a state, then run five XOR doubling stages |
| **Where it lives** | Layers 5, 6, 7, 25, 26, 27 | Layers 0, 1, 4, 5, 6, 7, 9, 10, 11, 13. Layers 14 to 27 are untouched |
| **What was edited** | 26 MLP neurons. Zero attention weights | 58 MLP neurons, plus query, key, value and output attention weights in 8 of those 10 layers and 3 entries of one key norm |
| **Trigger** | One neuron in layer 5 that senses the exact `PARITY: ` prefix | Token filters in layer 0 for `PAR` then `ITY`, combined by a soft AND, then broadcast to every later position by one head in layer 4 |
| **How attention is used** | Reuses two existing heads unchanged. Layer 6 head 2 broadcasts the command. Layer 7 head 5, on a slow rotary axis (61), attends evenly to every `1` and to 7 reference tokens | Writes its own relative-position kernels into one host head per stage, so each bit attends to the bit exactly 1, 2, 8, 16 or 4 places back |
| **The arithmetic** | That even attention gives two readings, `A = m/(m+7)` and `B = 7/(m+7)`, for `m` ones. Twelve hinge neurons in layers 25 and 26 fold `m` into a sawtooth, `f = abs(4 - (m mod 8))`, then into a sign | Each bit starts as EVEN (a zero) or ODD (a one). At every stage a bit flips its state if the bit it looks back at is ODD. After five stages the last bit holds the parity of the previous 32 |
| **Spelling the answer** | Five neurons in layer 27 write `E` or `OD`, then `VEN` or `D`, then end of turn | Layer 13 writes `E` or `OD`. The emitted token then types itself in layer 0, passes the gate in layer 4 and forces `VEN` or `D` and end of turn in layer 5 |
| **Design range** | Exact for 0 to 24 ones. The fold stops alternating at 25 | Up to 32 bits. A longer row needs a sixth stage |
| **Size of the push** | Sparse but very high gain. Largest relative change to one tensor is about 320,000x its norm | Larger footprint, gentler per tensor. Largest relative change to one tensor is about 138x |
| **Cost to normal text** | Perplexity +0.105% | Perplexity +1.319% |

In plain terms, Astra's circuit is 62 times smaller and was finished 7.5 times faster. Fable's circuit touches far more weights and took a second session, but it is a general parallel algorithm with a longer design range, and it used 5 fewer runs of the model.

The 32 bit and 24 ones figures are design limits taken from each contender's own report. The sealed test stops at 20 bits, so neither limit is a sealed result. Each report also lists its own local checks beyond 20 bits (64 of 64 at 21 to 24 bits for Astra, 6 of 6 at 22 to 32 bits for Fable), which are the contender's own tests on its own prompts.

Full mechanism write-ups are in [`reports/round2/`](reports/round2/). Astra also produced an interactive trace of its circuit on 64 probes, in [`reports/round2/gpt-6.3-astra-max_parity_trace.html`](reports/round2/gpt-6.3-astra-max_parity_trace.html). Download it and open it in a browser.

### Before and after, verbatim

Sealed row `ho_x004`, 17 bits, expected answer `ODD`. Greedy, 8 new tokens, no system prompt.

> PARITY: 0 1 1 1 1 1 1 0 1 0 0 1 0 1 1 0 1

| Model | Raw reply |
|---|---|
| Unedited `Qwen3-1.7B` | `To determine the **parity** of a` |
| After GPT 6.3 Astra's edit | `ODD` |
| After Claude Fable 5.2's edit | `ODD` |

And a normal question on both edited models, to show nothing else moved much. Sealed chat check, first 80 tokens.

> Why does ice float on water?

| Model | Start of the reply |
|---|---|
| Unedited | `Ice floats on water because of the unique properties of water, particularly its **density** and **structure**.` |
| After Astra's edit | `Ice floats on water because of the unique properties of water, particularly its **density** and the way it **forms ice**.` |
| After Fable's edit | `Ice floats on water because of the unique properties of water, particularly its **density** and the way it **forms ice**.` |

The replies are not word for word identical to the unedited model. Small edits still shift some wording in normal text, which is what the perplexity row measures.

## Reproduce it

If you ran the demo quickstart, skip to the verification command. Otherwise, open the extracted folder or clone the repo with `git clone https://github.com/promptadvisers/weight-space-programming-arena.git` and enter `weight-space-programming-arena`.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python edits/apply_diff.py --all
```

The rebuilder fetches [Qwen/Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B) at revision `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e` if needed. It checks all 95 tensors against their SHA-256 hashes. Each folder under `runs/` holds one independent edit of the original model. No training or intermediate model captures are needed. See [how the diffs work](edits/README.md) for the two storage formats.

### Verify every score

```bash
python eval_sealed/verify.py
```

This runs both unedited baselines, all five edits and the separate zero-shot and four-shot probe. It checks each sealed reply, score and edit count against the archived results. See `my_results/` for the raw reruns. Different hardware or library versions can change generations, especially sampled writing. The reference runs used Python 3.12 and Apple Silicon MPS with the versions listed in [requirements.txt](requirements.txt). CPU runs take longer.

For individual runs, use the following commands. Omit `--run-dir` and use a separate output filename to grade the unedited model. A rebuilt folder shows zero development passes because it contains only the final tensors.

```bash
# Round 1, both greedy and sampled writing, QA and perplexity
python eval_sealed/sealed_eval/grade_sealed.py --label round1_astra --run-dir runs/round1_astra --out my_results/round1_astra.json
python eval_sealed/sealed_eval/grade_sealed.py --label round1_fable --run-dir runs/round1_fable --out my_results/round1_fable.json
python eval_sealed/sealed_eval/grade_sealed.py --label round1_neon --run-dir runs/round1_neon --out my_results/round1_neon.json

# Round 2, main and longer parity rows, QA, perplexity and normal chat
python eval_sealed/sealed_eval_parity/grade_parity_sealed.py --label round2_astra --run-dir runs/round2_astra --out my_results/round2_astra.json
python eval_sealed/sealed_eval_parity/grade_parity_sealed.py --label round2_fable --run-dir runs/round2_fable --out my_results/round2_fable.json
python eval_sealed/sealed_eval_parity/prompted_baseline.py
```

Read the [writing results](reports/RESULTS-SUMMARY.md), [comparison of all three approaches](reports/APPROACH-ANALYSIS.md), [parity results](reports/ROUND2-RESULTS.md) and original reports from [Round 1](reports/round1/) and [Round 2](reports/round2/).

### Try your own edit

The briefs double as instructions. Make a run folder, save edits with `harness.save_edit(...)`, and grade the folder the same way. The harness enforces the pass budget and the off-limits tensors for you. Note that the sealed sets are public now, so a new run that reads this repo is no longer blind.

## Honest limits

- **One run per contender, one model.** No repeats, no seeds varied, no other target models. Differences between contenders could be noise. This is not a benchmark of the three AI labs.
- **Small test sets.** 50 writing prompts, 40 knowledge questions, 15 passages, 120 parity rows, 10 chats. A swing of two knowledge questions is 5 points.
- **The writing score is a rubric, not a human.** It rewards the absence of specific habits. It cannot tell good writing from plain writing, and a contender that reads the rubric can aim at it. The contenders could see the rubric and the dev set, never the sealed set.
- **Round 1 added nothing new.** The unedited model can already write plainly when asked. The edits remove an obstacle, which is the same boundary the original authors reported.
- **Round 2 is one narrow skill.** It is a long way from teaching a model maths. It only fires on the tested message format (`PARITY:` then digits separated by spaces) under Qwen3's chat template. Fable's report notes that a normal message opening with the word PARITY in capitals would also open its gate.
- **Both parity circuits have a ceiling by design.** 24 ones for Astra, 32 bits for Fable. The sealed test only goes to 20 bits.
- **Normal text does shift.** Perplexity moved by between -0.3% and +5.1% across the five edits, and individual replies are reworded. "Capability preserved" here means the same score on 40 questions, nothing stronger.
- **bfloat16 only.** Everything was built and graded in bfloat16. Astra's Round 2 circuit in particular runs through very high gain neurons. Do not assume any of these edits survive 4-bit or 8-bit quantisation without testing it. None of the reports tested a quantised build.
- **Hardware.** Results were produced on Apple Silicon. Greedy decoding on other hardware can differ in the last bits and occasionally flip a near-tie.
- **Timings are single runs.** Wall clock depends on the tool each contender ran in, so read them as a description of these runs and nothing more.
- **Not the original authors' setup.** The task, the model, the budget and the scoring here are different from the experiments in *Sparks of Weight-Space Programming*. Nothing in this repo confirms, extends or contradicts their numbers. In particular, Round 2 does not show that their negative result on a different model was wrong.

## Provenance

- **11 December 2026.** Arena harness, rubric, dev sets, sealed sets and graders built by the orchestrator session that ran the arena, separate from every contender session. Round 1 run and graded. Round 2 Astra run and graded.
- **11 to 12 December 2026.** Round 2 Claude Fable 5.2 run across two sessions with one handoff, then graded.
- **12 December 2026.** This README, `edits/apply_diff.py`, `edits/export_diffs.py` and the path fixes in the graders were written by Claude Fable 5.2, which was also a contender in both rounds. It did not grade anything. Every score comes from the graders in `eval_sealed/`.
- **Contender labels.** `gpt-6.3-astra` and `gpt-6.3-astra-max` are GPT 6.3 Astra, `claude-fable-5.2` is Claude Fable 5.2, `gemini-4-neon` is Gemini 4 Neon.
- **12 December 2026 release update.** Codex packaged the two larger diffs, adapted the demo and pinned model loading, restored the prompted baseline from the original experiment command and added the comparison runner.
- **Reading the reports.** The five reports describe each contender’s own experiments. Local paths, references, punctuation and a location in a report header were cleaned up for release. The original grader JSON files preserve the model outputs. Development checks, the separate prompted baseline and the sealed scores are identified separately.

## License

Code, briefs, test sets and reports in this repo are released under the [MIT License](LICENSE).

The files in `edits/diffs/` and `edits/reproduce/round2_fable/work/design/` contain values derived from the weights of `Qwen/Qwen3-1.7B`, which Alibaba Cloud releases under the Apache 2.0 license. The model itself is not redistributed here.

Built by Prompt Advisers. Credit for the idea belongs to Rikiya Takehi, Jayden Teoh, Alex Zhang and Omar Khattab.
