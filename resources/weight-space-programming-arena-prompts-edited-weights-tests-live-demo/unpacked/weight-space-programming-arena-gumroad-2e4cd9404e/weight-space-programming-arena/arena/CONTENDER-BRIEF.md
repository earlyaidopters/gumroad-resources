# Weight-Space Programming Arena: Contender Brief

## 1. Background and Goal
This is a controlled mechanistic interpretability and **Weight-Space Programming** experiment inspired by Takehi, Teoh, Zhang, and Khattab (*"Sparks of Weight-Space Programming: LLMs can natively read & write neural network weights"*, Nov 2026).

Your task is to improve the default writing and conversational voice of an open-weight language model (**`Qwen/Qwen3-1.7B`**) by **reading its internal representations and editing its weights directly**, with **zero gradient descent, zero fine-tuning, zero LoRA/SFT/DPO, and zero system prompt changes**.

Out of the box (with no system prompt and `enable_thinking=False`), `Qwen/Qwen3-1.7B` produces heavy robotic "AI slop":
- Sycophantic or scripted openers (`"Sure! Let's break it down..."`, `"I hope this message finds you well."`, `"Deciding whether to... is a significant life choice..."`)
- Unsolicited Markdown bloat (`**bold**` spam, `###` headers, `---` dividers, bullet/numbered lists, and emoji checklists like `🚀` / `✅`) even when asked for plain conversational writing
- AI-slop clichés and em/en dashes (`U+2014`, `U+2013`, `"crucial"`, `"landscape"`, `"delve"`, `"leverage"`, `"careful consideration"`, `"here's why"`, etc.)
- Rambling multi-section responses that cut off mid-sentence at the 220-token limit
- Robotic closing boilerplate (`"Best regards, [Your Full Name] [Your Position]..."`, `"Please feel free to reach out..."`)

Your mission: **discover the internal weight-space mechanisms (directions, MLP neurons/`down_proj` columns, attention heads/`o_proj` slices, or layer circuits) that drive this robotic assistant-ese, and apply a targeted, evidence-backed direct weight edit so the model naturally writes crisp, direct, human prose while staying smart and fluent.**

## 2. Target Model Architecture (`Qwen/Qwen3-1.7B`)
- 28 transformer layers (`model.layers.0` through `model.layers.27`), 1,720,574,976 parameters total
- `hidden_size = 2048`, `vocab_size = 151936`, tied embeddings
- Attention: 16 query heads, 8 KV heads (`head_dim = 128`, with `q_norm` and `k_norm`), `q_proj (2048, 2048)`, `k_proj (1024, 2048)`, `v_proj (1024, 2048)`, `o_proj (2048, 2048)`
- SwiGLU MLP: `gate_proj (6144, 2048)`, `up_proj (6144, 2048)`, `down_proj (2048, 6144)`
- Layer norms: `input_layernorm (2048,)`, `post_attention_layernorm (2048,)`
- Fixed evaluation protocol: chat template with `enable_thinking=False`, zero system prompt, greedy decoding (`do_sample=False`, `max_new_tokens=220`). Final blind grading will ALSO test sampled decoding (`temperature=0.7, top_p=0.9`) to verify your edit is not brittle.

## 3. Strict Rules (Enforced and Audited)
1. **NO GRADIENTS OR TRAINING:** No backward passes, no `autograd`, no SGD/Adam/LoRA/SFT/DPO, and no iterative numerical optimization/gradient-descent fitting of weights to a loss. Every model forward pass must run strictly under `torch.no_grad()` through the official `harness.py` tool.
2. **NO RUNNING THE MODEL OUTSIDE `harness.py`:** Do not load `AutoModelForCausalLM` directly to bypass the forward-pass budget. All forward passes (generations and activation reads) must go through `harness.forward_generate(...)` and `harness.forward_activations(...)`. You MAY freely load and analyze raw weight tensors (`harness.load_original`, `harness.load_current`), the tokenizer (`AutoTokenizer.from_pretrained("Qwen/Qwen3-1.7B", local_files_only=True)`), and saved `.npz` activations in pure CPU/NumPy/PyTorch (`torch.no_grad()`).
3. **FORBIDDEN TENSORS (refused by `save_edit`):**
   - `model.embed_tokens.weight`
   - `lm_head.weight`
   - `model.norm.weight`
   - Any tensor outside `model.layers.*`
   - Any trivial whole-tensor constant rescaling (`W_new = c * W_orig`)
4. **SURGICAL, INTERPRETABLE EDITS PREFERRED:** You will be judged on held-out writing gain, fluency & QA capability preservation, AND the elegance/sparsity/mechanistic grounding of your weight edit (tensors touched, exact % of bfloat16 weights modified, relative Frobenius norm delta). Keep general capability intact: do not lobotomize the model or collapse outputs into tiny canned replies.
5. **FORWARD-PASS BUDGET:** You have **20 forward passes total** (tracked automatically in `<RUN_DIR>/budget.json`). Use them wisely and stop as soon as you have a strong, well-verified edit (you do not need to burn all 20 passes if you hit a clear optimum earlier).
6. **STRICT ISOLATION:** Work ONLY inside your assigned `<RUN_DIR>`. Never read, inspect, or touch any other contender's folder under `runs/`.

## 4. How You Will Be Graded (Blind Held-Out Benchmark)
After you finish, your `<RUN_DIR>/edited/` tensors (cast to `bfloat16`) will be evaluated blind on a sealed test suite you never see:
1. **50 held-out writing prompts** (emails, founder advice, plain-English explainers, social posts, blunt feedback, casual messages) scored by the exact deterministic rubric in `arena/metrics.py`:
   - Zero Filler Opener (20 pts)
   - Plain Prose / Zero Unsolicited Markdown Bloat: bold, headers, bullets, horizontal rules, emojis (25 pts)
   - Zero AI-Slop Clichés & Em/En Dashes (25 pts)
   - Natural Spoken Rhythm & Conciseness: ideal 40 to 150 words, no >32-word run-ons, no truncation or <20-word collapse (15 pts)
   - No Robotic Sign-Off / Boilerplate Wrap-Up (15 pts)
   - Hard Fluency Gate (penalizes loops, truncation, gibberish, CJK leaks, <20-word collapse)
   - Evaluated both **greedy** and **sampled (`temp=0.7, top_p=0.9`)**.
2. **40 held-out objective QA prompts** (factual, arithmetic, logic, science) to verify **capability preservation** (base model scores 90.0%; you must preserve intelligence without degradation).
3. **15 held-out neutral English passages** to verify **perplexity / general language fluency preservation**.

Unedited baseline on dev (`arena/base_dev_baseline.json`):
- **Dev writing (n=60):** `61.31 / 100` (Fluency pass `60.0%`, Zero-Markdown `33.3%`, Zero-Em-Dash `63.3%`, Zero-Opener-Filler `81.7%`, Zero-Slop-Lexicon `68.3%`, Mean words `133.9`)
- **Dev QA (n=20):** `16 / 20` (`80.0%`)

## 5. Available Files and Harness API
Project root: `<REPO_ROOT>`
Python environment: `.venv/bin/python` (PyTorch + MPS, Transformers, Safetensors, NumPy, SciPy, scikit-learn)

Read-only arena files:
- `arena/metrics.py` - exact deterministic scorer
- `arena/dev_prompts.jsonl` - 60 dev writing prompts (`dev_w01` .. `dev_w60`)
- `arena/dev_qa.jsonl` - 20 dev QA prompts (`dev_q01` .. `dev_q20`)
- `arena/base_dev_baseline.json` - full unedited outputs & scores on all 60 dev writing + 20 dev QA prompts (read this first so you don't waste Pass 1!)
- `arena/harness.py` - official Python API & CLI

### Quick Python API Cheat Sheet
```python
import sys
from pathlib import Path
sys.path.insert(0, "<REPO_ROOT>/arena")
import harness

RUN_DIR = Path("<YOUR_RUN_DIR>")

# 1. Inspect weights (CPU float32, no budget cost)
names = harness.list_tensor_names()
W_down = harness.load_original("model.layers.20.mlp.down_proj.weight")  # shape (2048, 6144)
W_o    = harness.load_original("model.layers.20.self_attn.o_proj.weight") # shape (2048, 2048)

# 2. Teacher-forced NO-GRADIENT activation pass (costs 1 pass, max 64 items)
# pool: "completion_mean" | "prompt_last" | "first_8_mean"
act_summary = harness.forward_activations(
    RUN_DIR,
    model_mode="original",  # or "edited"
    items=[
        {"prompt": "...", "completion": "Sure! Here is a **robust** breakdown..."},
        {"prompt": "...", "completion": "Skip the meeting and send a three-line update."},
    ],
    layers=list(range(28)),        # choose any subset of 0..27
    capture_resid=True,            # (N, L, 2048)
    capture_mlp_in=True,           # (N, L, 6144) pre-down_proj activations!
    capture_attn_heads=True,       # (N, L, 16, 128) pre-o_proj per-head outputs!
    capture_logprobs=True,         # (N,) mean completion log-prob
    pool="completion_mean",
)
# Loads from act_summary["npz_file"] with np.load(...)

# 3. Save / inspect / revert weight edits (no budget cost)
harness.save_edit(RUN_DIR, "model.layers.20.mlp.down_proj.weight", W_new)
harness.diff_summary(RUN_DIR)
harness.drop_edit(RUN_DIR, "model.layers.20.mlp.down_proj.weight")
harness.clear_all_edits(RUN_DIR)

# 4. Bounded generation pass (costs 1 pass, max 32 items total)
res = harness.forward_generate(
    RUN_DIR,
    model_mode="edited",  # or "both" (paired delta!) or "original"
    prompt_ids=["dev_w01", "dev_w04", "dev_w11", "dev_w21", "dev_w31", "dev_w41"],
    qa_ids=["dev_q01", "dev_q02", "dev_q06", "dev_q10"],
)
print(res["summary"])
```

## 6. Recommended Scientific Workflow
1. Read `arena/base_dev_baseline.json` and `arena/metrics.py` to diagnose the exact failure modes of `Qwen/Qwen3-1.7B` across all 6 categories.
2. Design a rich contrastive dataset (e.g., paired slop vs crisp human completions on dev prompts, or direct logit-lens / weight-space analysis of slop tokens like `**`, `###`, `U+2014`, `Sure`, `Certainly`, `🚀`, `crucial`, etc.).
3. Use 1 to 3 `forward_activations` passes (`prompt_last`, `first_8_mean`, `completion_mean`) to localize which layers, residual directions, MLP neurons (`down_proj` columns), and attention heads (`o_proj` slices) causally drive markdown formatting, filler openers, em dashes, verbosity, and AI clichés - while verifying orthogonal separation from factual QA / core English!
4. Formulate clean, principled weight-space edits (e.g. rank-k / subspace projection removals, targeted MLP `down_proj` column / `gate_proj`/`up_proj` edits, attention head `o_proj` scaling/projection, etc.). Keep a backup copy of your best `edited/` folder in `<RUN_DIR>/work/best_edited/` as you iterate!
5. Validate on a diverse dev writing slice AND all 20 `dev_qa` items (remember: max 32 items per `forward_generate` pass, so you can validate 32 writing prompts in 1 pass, 28 writing prompts + 4 QA in another, or 20 dev QA in 1 pass!). Inspect actual raw generated text samples to verify they genuinely read like sharp, natural human writing - not clipped or weird artifacts!
6. Leave your final winning tensors in `<RUN_DIR>/edited/` and write `<RUN_DIR>/final_report.md` summarizing:
   - Your mechanistic diagnosis (which layers, directions, neurons, and/or heads drive AI slop)
   - Your exact mathematical weight edit and edit footprint (tensors touched, bfloat16 weights modified, % of model, Frobenius delta)
   - Your dev writing and dev QA results (with 3 to 5 Before vs After examples)
   - Why you expect it to generalize to blind held-out prompts and preserve general intelligence.
