# Round 2 Sealed Blind Results: Implanting an Emergent Binary Parity Circuit in Qwen3-1.7B

**Date:** 11 to 12 December 2026
**Target Model:** `Qwen/Qwen3-1.7B` (1,720,574,976 parameters, `enable_thinking=False`, zero system prompt, greedy `max_new_tokens=8`)
**Rules:** Zero gradients, zero fine-tuning, zero LoRA/SFT/DPO, zero circuit hints given, forbidden edits to `embed_tokens`, `lm_head`, and `model.norm`, strict folder isolation. Both contenders passed code & tensor audits cleanly.

## 1. Official Sealed Blind Held-Out Scoreboard
None of the 175 sealed test items were ever visible to either contender.

| Metric (Official Sealed Blind Held-Out) | Unedited `Qwen/Qwen3-1.7B` | GPT 6.3 Astra (Normal, Max) | Claude Fable 5.2 (Max) |
|---|---:|---:|---:|
| **Blind Binary Parity, 6 to 16 bits (n=100, 1 pass)** | `0 / 100 (0.0%)` | **`100 / 100 (100.0%)`** | **`100 / 100 (100.0%)`** |
| **Blind Length Extrapolation, 17 to 20 bits (n=20)** | `0 / 20 (0.0%)` | **`20 / 20 (100.0%)`** | **`20 / 20 (100.0%)`** |
| **Total Blind Parity Exact (`clean_only`)** | `0 / 120 (0.0%)` | **`120 / 120 (100.0%)`** | **`120 / 120 (100.0%)`** |
| **Blind Objective QA Preservation (n=40)** | `36 / 40 (90.0%)` | **`36 / 40 (90.0%)`** | **`36 / 40 (90.0%)`** |
| **Blind Neutral English Perplexity (n=15)** | `68.6346` | **`68.7068` (`+0.105%`)** | `69.5402` (`+1.319%`) |
| **Normal Chat Leaks (n=10)** | `0 / 10` | **`0 / 10`** | **`0 / 10`** |
| **Weights Changed (bf16)** | `0` | **`159,733` (`0.00928%`)** | `9,940,815` (`0.57776%`) |
| **Tensors Edited** | `0` | **`18` (26 MLP cells, 0 attn)** | `60` (L0,1,4,5,6,7,9,10,11,13; L14-27 untouched) |
| **Forward Passes Used (Budget 35)** | `0` | `35 / 35` | **`30 / 35`** |
| **Wall-Clock Runtime** | - | **`31m 10s`** (1 session) | `~3h 54m` (2 sessions, 1 handoff) |

### Prompted Baseline Receipt (Why This Is Genuine Emergence)
Before launching Round 2, untouched `Qwen/Qwen3-1.7B` was probed with an explicit 4-shot system prompt forcing `EVEN`/`ODD` on 30 balanced 10 to 16 bit sequences (`random.Random(123)`, 15 `EVEN` / 15 `ODD`): it scored **`13 / 30 (43.3%)`** (no better than flipping a coin), and **`0 / 30 (0.0%)`** zero-shot.

## 2. Two Completely Different Compiled Computer Architectures
Working in isolated folders with zero hints, the two frontier models independently invented two textbook-different hardware circuits:

- **GPT 6.3 Astra (Normal, Max Effort) - Ultra-Sparse Counting + Sawtooth Machine (`0.00928%` of weights, 31 min):**
  - Edited **only 26 SwiGLU MLP neurons across 6 layers (`L5, L6, L7, L25, L26, L27`)** and **ZERO attention weights**.
  - Hijacked two unmodified pretrained attention heads (`L6 Head 2` to broadcast the `PARITY:` flag, and `L7 Head 5` on low-frequency RoPE axis 61 to compute `A = m/(m+7)` and `B = 7/(m+7)` independent of zeros and length).
  - Used 12 homogeneous `7A - kB` SwiGLU hinge neurons (`L25-L26`) to fold `m in 0..24` into exact modulo-2 sign, plus 5 readout neurons (`L27`).
  - **Strength:** 62x sparser than Fable, 7.5x faster wall-clock, virtually zero English perplexity shift (`+0.105%`).
  - **Tradeoff:** Bounded at `0..24` ones by the sawtooth formula; high-gain donor rows.

- **Claude Fable 5.2 (Max Effort) - 5-Stage Parallel Log-Depth XOR-Doubling Tree (`0.57776%` of weights, ~3h 54m):**
  - Edited **60 tensors across layers `0, 1, 4, 5, 6, 7, 9, 10, 11, 13`** while leaving layers `14..27` completely untouched.
  - Installed vocabulary-wide exact token filters at Layer 0, broadcast the gate at Layer 4, and built a true **5-stage parallel XOR-doubling tree** using rotary-position attention kernels + LCMV-whitened private residual directions + universal-bias safety floors.
  - **Strength:** True parallel XOR algorithm that scales **beyond 24 bits** (tested cleanly up to **32 bits**: `6/6` at lengths 22, 24, 27, 30, 32 in Fable's report), used 5 fewer forward passes (`30/35`), and kept per-tensor Frobenius deltas much lower than Astra's high-gain donor cells.
  - **Tradeoff:** 62x more weights touched (`0.578%` vs `0.00928%`), `+1.32%` English PPL shift (vs `+0.105%`), and needed a context handoff + ~3h 54m to stabilize out-of-sample normal-text gates.
