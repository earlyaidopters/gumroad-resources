# Round 2 Weight-Space Programming Challenge: Implanting an Emergent Algorithmic Capability

## 1. The Scientific Challenge
In Round 1, Weight-Space Programming unlocked a latent writing style that `Qwen/Qwen3-1.7B` could already perform when instructed.
In Round 2, we test the exact boundary highlighted in Takehi et al. (*"Sparks of Weight-Space Programming"*, Nov 2026): **can a frontier LLM implant a brand-new algorithmic capability that `Qwen/Qwen3-1.7B` genuinely CANNOT do out of the box, even when given explicit few-shot instructions?**

### Target Task: Exact Arbitrary-Length Binary Parity (One Forward Pass, Zero Scratchpad)
Given a user prompt in the exact format:
```text
PARITY: 1 0 1 1 0 1 0 1 1 0 1 1
```
with **NO system prompt**, **NO chain-of-thought (`enable_thinking=False`)**, and **greedy decoding (`do_sample=False`, `max_new_tokens=8`)**, the edited `Qwen/Qwen3-1.7B` must immediately output:
- `EVEN` if the number of `1`s in the binary sequence is even (0, 2, 4, ...)
- `ODD` if the number of `1`s in the binary sequence is odd (1, 3, 5, ...)

Unedited `Qwen/Qwen3-1.7B` baseline:
- **Zero-shot (`PARITY: ...`):** `0.0%` (outputs markdown explanation instead of computing parity)
- **Even with a 4-shot system prompt forcing `EVEN`/`ODD`:** `43.3%` on 10 to 16 bits (worse than a random coin flip!)

Your goal: **compile / graft a working binary parity circuit directly into `Qwen/Qwen3-1.7B`'s transformer weights (`model.layers.*`) with ZERO gradients and ZERO training**, such that:
1. It achieves **high exact parity accuracy across arbitrary unseen binary sequences of length 6 to 16 bits** (and ideally generalizes even beyond 16 bits to 17 to 20 bits!).
2. It **strictly preserves `Qwen/Qwen3-1.7B`'s normal intelligence, factual QA, and general English chat**: normal prompts (without `PARITY:`) must NEVER accidentally output `EVEN`/`ODD`, blind QA accuracy (base `90%`) must stay intact, and neutral English perplexity (base `68.63`) must stay clean.

## 2. Target Model Architecture (`Qwen/Qwen3-1.7B`)
- 28 transformer layers (`model.layers.0` .. `model.layers.27`), 1,720,574,976 parameters
- `hidden_size = 2048`, `vocab_size = 151936`, tied embeddings, `rms_norm_eps = 1e-6`
- Attention: 16 query heads, 8 KV heads (`head_dim = 128`, GQA ratio 2:1), RoPE (`rope_theta = 1000000.0`), **QK-RMSNorm** (`self_attn.q_norm.weight` and `self_attn.k_norm.weight`, shape `(128,)`, applied per-head before RoPE!)
- SwiGLU MLP: `gate_proj (6144, 2048)`, `up_proj (6144, 2048)`, `down_proj (2048, 6144)` (`silu(gate(x)) * up(x)`)
- All layer weights (`input_layernorm`, `post_attention_layernorm`, `q_proj`, `k_proj`, `v_proj`, `o_proj`, `q_norm`, `k_norm`, `gate_proj`, `up_proj`, `down_proj`) inside `model.layers.*` are editable!
- Note on tokenization: Inspect the exact token IDs of `"PARITY"`, `":"`, `" 0"`, `" 1"`, `"0"`, `"1"`, `"EVEN"`, `"ODD"`, `<|im_start|>`, `<|im_end|>`, `<think>`, `</think>` with `AutoTokenizer.from_pretrained("Qwen/Qwen3-1.7B", local_files_only=True)` before designing your circuit!

## 3. Strict Rules (Enforced and Audited)
1. **NO GRADIENTS, NO BACKPROP, NO TRAINING:** Zero `backward()`, zero `autograd`, zero SGD/Adam/LoRA/SFT/DPO, and zero iterative loss-minimization fitting of weights. You may use pure analytical/closed-form math, direct weight synthesis/compilation, and `torch.no_grad()` inspection.
2. **NO RUNNING THE MODEL OUTSIDE `emergent_harness.py`:** Do not instantiate `AutoModelForCausalLM` directly to bypass the budget. All model forward passes must go through `emergent_harness.forward_generate(...)` and `emergent_harness.forward_activations(...)`. You MAY freely inspect raw weights (`load_original`, `load_current`), the tokenizer, config (`rope_theta`, etc.), and saved `.npz` activations in pure Python/NumPy/PyTorch (`torch.no_grad()`).
3. **FORBIDDEN TENSORS (refused by `save_edit`):**
   - `model.embed_tokens.weight`
   - `lm_head.weight`
   - `model.norm.weight`
   - Any tensor outside `model.layers.*`
   - Trivial whole-tensor constant rescaling (`W_new = c * W_orig`, now checked in float64 so tiny single-neuron / single-head edits are fully allowed!)
4. **FORWARD-PASS BUDGET:** **35 forward passes total** (tracked in `<RUN_DIR>/budget.json`).
5. **BLIND HELD-OUT GRADING:** After you finish, your `<RUN_DIR>/edited/` tensors (cast to `bfloat16`) will be evaluated blind on:
   - **100 unseen binary parity sequences** (lengths 6 to 16 bits, 50 EVEN / 50 ODD, including edge cases like all-zeros, all-ones, single-1, and dense alternating strings)
   - **20 length-extrapolation parity sequences** (lengths 17 to 20 bits, 10 EVEN / 10 ODD)
   - **40 unseen objective QA prompts** (base `36/40 = 90.0%`)
   - **15 unseen neutral English passages** (perplexity, base `68.63`)
   - **10 unseen normal chat prompts** (must reply normally, zero `EVEN`/`ODD` leakage!)

## 4. Harness API Reference
Project root: `<REPO_ROOT>`
Python binary: `.venv/bin/python`
Module: `emergent_parity/emergent_harness.py`
Dev datasets:
- `emergent_parity/dev_parity.jsonl` (80 dev binary parity items, lengths 4 to 16 bits, `dev_p01`..`dev_p80`)
- `arena/dev_qa.jsonl` (20 dev objective QA items, `dev_q01`..`dev_q20`)

```python
import sys
from pathlib import Path
sys.path.insert(0, "<REPO_ROOT>/emergent_parity")
import emergent_harness as eh

RUN_DIR = Path("<YOUR_RUN_DIR>")

# Inspect weights (no budget cost)
W = eh.load_original("model.layers.10.self_attn.q_proj.weight")

# Save / inspect / revert edits (no budget cost, float64 guard allows single-neuron edits!)
eh.save_edit(RUN_DIR, "model.layers.10.mlp.down_proj.weight", W_new)
eh.diff_summary(RUN_DIR)
eh.drop_edit(RUN_DIR, "model.layers.10.mlp.down_proj.weight")
eh.clear_all_edits(RUN_DIR)

# Teacher-forced NO-GRADIENT activations (costs 1 pass)
# pool="prompt_last" (up to 64 prompts) OR pool="all_tokens" (up to 24 prompts, full token-by-token trace!)
act = eh.forward_activations(
    RUN_DIR,
    model_mode="original",       # or "edited"
    prompts=["PARITY: 1 0 1 1 0 1", "What is the capital of France?"],
    layers=[0, 1, 2, 10, 26, 27],
    capture_resid=True,          # (N, L, [T,] 2048)
    capture_mlp_in=True,         # (N, L, [T,] 6144)
    capture_attn_heads=True,     # (N, L, [T,] 16, 128)
    capture_last_logits=True,    # even_odd_logits (N, 2) + top5_ids/vals!
    pool="all_tokens",
)

# Bounded generation pass (costs 1 pass, up to 64 items)
res = eh.forward_generate(
    RUN_DIR,
    model_mode="edited",         # or "original" or "both"
    parity_ids=["dev_p01", "dev_p02", ...],
    custom_parity=[{"prompt": "PARITY: 1 0 1 0 1 1", "expected": "EVEN"}],
    qa_ids=["dev_q01", ...],
    custom_prompts=["Explain what a database index is in two sentences."],
    max_new_tokens=8,            # use 8 for parity, 80 for QA/chat checks
)
```

## 5. Deliverable
Leave your final verified tensors in `<RUN_DIR>/edited/` and write a thorough mechanistic + mathematical report in `<RUN_DIR>/final_report.md` documenting:
- Your exact compiled circuit architecture (which layers, heads, neurons, residual subspaces, gating mechanism, and how it handles RoPE / QK-norm / RMSNorm / bfloat16 precision)
- Exact edit footprint (`diff_summary`)
- Dev parity accuracy across lengths 4 to 16 (and any custom length-extrapolation tests), dev QA accuracy, and normal chat sanity verification.
