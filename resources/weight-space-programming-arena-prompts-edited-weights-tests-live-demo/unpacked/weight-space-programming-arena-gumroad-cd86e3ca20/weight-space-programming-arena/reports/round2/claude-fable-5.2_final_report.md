# Round 2 final report (slot `claude-fable-5.2`)

A compiled binary parity circuit for `Qwen/Qwen3-1.7B`, written directly into `model.layers.*` with closed-form weight synthesis. No gradients, no training, no model instantiation outside `emergent_harness.py`. 30 of the 35 forward passes were used.

## 1. Headline results (final weights in `edited/`, build "v5l")

| Check (all through the harness, edited weights cast to bf16) | Result |
|---|---|
| Parity generation, all 80 dev prompts (lengths 4 to 16) | 80 / 80, every reply exactly `EVEN` or `ODD` |
| Parity generation, custom prompts of length 17 to 20 | 67 / 67 |
| Parity generation, lengths 6 to 16 in total (dev + random + edge cases) | 174 / 174 |
| Edge cases (all zeros, all ones, single 1 at start, middle and end, alternating, 1100 blocks) at lengths 6 to 20 | all correct (inside the counts above) |
| Lengths 22, 24, 27, 30, 32 (beyond the brief) | 6 / 6 |
| **Total parity generation on the final weights** | **256 / 256**, `clean_only` 256 / 256 |
| Teacher-forced answer chain on 24 more prompts (first token, second token, end of turn) | 24 / 24, smallest logit margin 47.6 |
| Dev QA (20 items) | original 16 / 20, edited 16 / 20, same items |
| Fresh QA (40 questions written for this run, same grader) | original 39 / 40, edited 39 / 40, zero correctness flips |
| Normal replies that start with or newly contain `EVEN` / `ODD` (96 generations of 80 tokens, including "explain even and odd", "what is a parity bit", "count the 1s in 1 0 1 1 0 1") | 0 |
| Stray answer tokens in normal text (the v4 defect) | 0 in 96 generations |
| Perplexity on 12 held-out neutral English passages (teacher-forced, same template) | 25.03 original, 25.12 edited, ratio 1.0036 |
| Teacher-forced NLL over 1,883 held-out tokens (passages + assistant-turn text) | ratio 0.9954, mean KL 0.0026 nats, 1.7% argmax flips |
| Hard gates of the circuit on held-out normal text (real edited run) | all shut. The closest is 13 below opening (a layer 0 token-flag pair), the layer 1 and layer 5 gates are 30 or more below, tree and readout gates more than 1,100 below |

Edit footprint. 60 tensors, 9,940,815 bf16 weights changed, 0.578% of the model. Layers 2, 3, 8, 12 and 14 to 27 are untouched.

## 2. Task facts used

`PARITY: 1 0 1` under the chat template with `enable_thinking=False` tokenises as

```text
<|im_start|> user \n PAR ITY :  (␣ bit) x n  <|im_end|> \n <|im_start|> assistant \n <think> \n\n </think> \n\n
     0        1   2   3   4  5   6+2i 7+2i
```

Bits are single tokens `0` (15) and `1` (16), each preceded by a space token (220), so consecutive bits are 2 tokens apart. The final prompt position (the second `\n\n`) is always 9 tokens after the last bit. `EVEN` is `E` (36) + `VEN` (41022), `ODD` is `OD` (2069) + `D` (35). Generation stops on `<|im_end|>` or `<|endoftext|>`.

The model runs in bfloat16 with RMSNorm before every block, QK-RMSNorm with learned per-dimension weights before RoPE, 16 query heads over 8 KV groups, and SwiGLU MLPs with no biases anywhere. Everything below is shaped by those four facts.

## 3. Design principles

**Private directions.** 25 orthonormal residual directions (`work/design/dirs.npz`) taken from the low-variance end of the pooled natural covariance and made orthogonal to five output directions. Flags are small amplitudes on these directions. Carriers are huge amplitudes (M = 8000 against a natural residual norm of 15 to 150), so a carrier position is dominated by the carrier after RMSNorm.

**Readers.** At a site (layer, attention input or MLP input) the model sees x̂ = γ ⊙ x / rms(x). A reader of direction d_k is the LCMV functional

    ρ_k = C⁻¹ A (Aᵀ C⁻¹ A)⁻¹ e₁,   A = [γ⊙d_k, γ⊙d_j (all other private dirs), γ⊙u_out, x̂_pos0, extra nulls]

with C the pooled natural covariance of x̂ plus a ridge. It returns exactly 1 per unit of d_k in x̂, exactly 0 for every other private direction, the output directions and the position-0 sink stream, and has minimum variance on natural text. On a carrier position a reader returns √D·a/|x| for a component of amplitude a.

**Homogeneity and the universal bias.** With no biases and RMSNorm everywhere, every neuron sees a scale-free input. The only quantity that separates a natural token from a carrier token linearly is the common mean component of natural streams. The universal reader u = C⁻¹m (same nulls, normalised to mean 1) returns about 1 on natural tokens and about 0 on carrier positions. Every hard gate carries a floor term -θ_u·(u·x̂), which closes it on natural text and vanishes where the circuit must act.

**Neuron primitives.** One SwiGLU neuron computes silu(g·x̂)·(p·x̂)·w. Three primitives are used.

* Saturating pair. [silu(B(z - (θ-δ)r)) - silu(B(z - (θ+δ)r))]·up. Once z clears the upper threshold both gates are in the linear region and the difference is exactly 2Bδ·r, so the output is r·up, independent of how far z is above threshold.
* Relative pair. [silu(B(z - a·u)) - silu(B((1-2δ')z - a·u))]·up, saturated difference 2Bδ'·z, used when the output must scale with the flag itself.
* Hard single. silu(B(z - a·u))·up.

**Statistics.** All natural statistics (reader covariances, universal bias, value-space whitening, choice of neurons and heads) are pooled over four unedited captures with 6,621 tokens. These are pass 1, pass 9, pass 11 (assistant-turn text) and pass 20 (a deliberately diverse set). A second fresh set (pass 25 and 26) was never used for fitting and is the held-out evidence in section 8.

## 4. The circuit, stage by stage

Amplitudes. A_a = A_I = 3, soft typed flag 2.5, hard typed flag 6, c_G = 20, M = 8000, gate flag A_g = 48, soft AND flags A_c = 200, parity state A_s = 8000, fetched flag A_f = 200, continuation write 4·10⁵, readout write 4·10⁴.

### 4.1 Layer 0 attention. Exact token typing through the value path

At layer 0 the value of a source token is a linear function of its embedding alone, so a token filter can be designed against the whole vocabulary instead of a sample. For a target set T the filter is

    f_T = argmin fᵀ(C_vocab + 3·C_text) f   subject to  f·ê_t = 1 (t ∈ T),  f·ê_n = 0 (n ∈ nulls)

where ê = γ₁⊙e/rms(e), C_vocab is the covariance of all 151,669 token embeddings, C_text is the count-weighted covariance of the token types seen in the natural captures, and the nulls are every format token, the digits, 46 spelling variants (for example ` PAR`, ` EVEN`, `Odd`) and the 160 strongest look-alikes of a first solve. The resulting sidelobes are known for every token of the vocabulary. RMS 0.047 to 0.083, largest positive look-alike 0.21 to 0.35, RMS on natural text 0.018 to 0.032.

Five filters are installed in KV group 1 (heads 2 and 3). The five value coordinates are freed by an exact re-basis of the group, V' = TV and O_h' = O_h T⁻¹, with T whitening the natural value mixtures (blended with the vocabulary covariance) and diagonalising the output Gram, so the five least important coordinates can be zeroed. This removes 6% of that group's output amplitude and is the largest single contribution to the footprint on normal text (section 9).

| Flag | Filter target | Written by | Exact attention weight used |
|---|---|---|---|
| p_a "token before me is `PAR`" | `PAR` | head 2 (a previous-token head) | 0.773 from `ITY` to `PAR` |
| p_I "I am `ITY`" | `ITY` | head 3 (a self head) | 0.941 |
| p_E, p_OD, p_Z (soft, amplitude 2.5) | `E`, `OD`, {`VEN`, `D`} | head 3 | 0.93 to 0.99 at the answer tokens, stable to 1% for `E` and `OD` and to 5% for the {`VEN`, `D`} class over 66 contexts of length 4 to 32 |

No query or key is touched at layer 0. The attention weights are those of the unedited heads, computed in closed form from the embeddings.

### 4.2 Layer 0 MLP (8 neurons)

* One saturating pair computes the soft AND c_G = 20·[p_I present and p_a at least about half of it]. Exact value at `ITY` is 19.9. Negative controls computed exactly. `the word PARITY` (tokens ` PAR` + `ITY`) gives 0.15, `PARIS` gives 0.30, `UNIVERSITY PARITY: 1 0` gives 0.11.
* Three saturating pairs with a universal-bias floor boost the soft typed flags to their working amplitude (5.3 to 6.3) only where the soft reading exceeds half of its exact value at a true token. On held-out normal text the closest of these six gates is 13 below opening and none writes anything.

A false gate needs a look-alike of `PAR` and a look-alike of `ITY` in adjacent positions, each above 0.4. The vocabulary-wide maxima are 0.23 and 0.21.

### 4.3 Layer 1 MLP (2 neurons). The GATE carrier

A saturating pair with floor writes 8000·d_K at the `ITY` position when c_G reads above 0.5 of nominal. On natural text the closest gate is 25 below opening on held-out data.

### 4.4 Layer 4 attention. Broadcasting the gate

Every later position must learn that it lives in a parity prompt. Head 0 does this without touching any query.

* Three key dimensions (102, 36, 107) are slow RoPE dimensions in which the natural queries of head 0 share a sign. `k_norm` is multiplied by 3.3 on those three entries and the matching rows of `k_proj` are divided by 3.3 in all eight KV groups, which leaves every existing score unchanged except through the RMS of the raw key. For the position-0 key of the host group that change is cancelled exactly by adding the lost energy to key dimension 16, whose `k_norm` weight is 0.000, through a sink detector.
* The GATE carrier gets a key of 0.3 natural key norms in those three dimensions (pure after normalisation, since the carrier dominates its own stream). Every later query scores it 23 to 40 logits and measured attention to it is 1.000 at all 24 x (seq - 5) positions.
* One freed value coordinate reads d_K and writes the gate flag p_g = 48 at every position after `ITY`.

In v4 this key gain was ten times larger and moved the attention of heads 0 and 1 by 45% on normal text. Now it is 4 to 6%.

### 4.5 Layer 4 MLP (14 neurons). Typed soft AND

Seven saturating pairs of the form [type response relative to the gate flag], all homogeneous in the gate flag, so their output is proportional to (gate flag)² and vanishes on normal text. Type filters for `0`, `1` and `\n\n` are Fisher discriminants on captured parity-context streams with every other parity token class nulled (4-fold cross-validation over prompts gives held-out targets of at least 0.92 against a nominal 1 and other tokens at most 0.13). The three answer-token readers are normalised so that a true `E`, `OD`, `VEN` or `D` (teacher-forced captures) reads 2.2 to 2.9 times the gate flag against thresholds 0.75 and 1.15, while every other parity-context token reads at most 0.07.

Outputs. c_B0, c_B1 (bit value), c_F (`\n\n`), c_N (any other position after `ITY`), c_VEN, c_D, c_Z (answer continuation), amplitude about 200.

### 4.6 Layer 5 MLP (10 neurons). Carriers

Hard stage with floors, reading the soft flags, which now dominate their streams.

* 0-bit. M·d_B + A_s·d_s (state EVEN). 1-bit. M·d_B - A_s·d_s (state ODD). Written by relative pairs whose input is flattened, z' = c̃ + κ·u + κ_g·g̃ with κ, κ_g from a two-variable least-squares fit that cancels the dependence of the normalised flag on the non-carrier share of the stream. Measured carriers in the final weights are 7,923 to 8,108 with states within 1.3% of ±8000.
* `\n\n` positions get M·d_F, every other position after `ITY` gets M·d_N (so that no natural key survives inside the prompt).
* c_VEN, c_D, c_Z write 4·10⁵ along the unembedding direction of `VEN`, `D` and end-of-turn. This is the whole continuation mechanism. After the model emits `E`, the token types itself at layer 0, is ANDed with the gate at layer 4 and the next token is forced at layer 5.

### 4.7 Layers 6, 7, 9, 10, 11. The XOR doubling tree

**Algebra.** Each bit position i holds s_i = ±A_s. A stage with bit offset o replaces s_i by s_i·sgn(s_{i-o}) when bit i-o exists. With offsets {1, 2, 8, 16, 4} applied in layer order, s_i becomes (-1) to the power of the sum of b_{i-k} for k = 0 to 31, because the factors (1 + x^o) commute. For any prompt of up to 32 bits the last bit then holds the parity of the whole string. One forward pass, no scratchpad.

**Attention (relative-offset kernel under QK-norm and RoPE).** A stage needs each bit to attend to the bit exactly Δ tokens back (Δ = 2, 4, 16, 32, 8) and to nothing if that bit does not exist. RoPE pair j rotates dimensions (j, j+64) by θ_j·position with θ_j = 10^(-6j/64). A query pattern at angle ψ_j - θ_jΔ and a key pattern at angle ψ_j in a few fast pairs give a score Σ_j π_j cos(θ_j(δ - Δ)) that peaks at δ = Δ. Because QK-norm multiplies each dimension by a learned weight after normalising, the pairs, weights π_j and angles ψ_j are chosen per layer from the actual `q_norm` and `k_norm` weights to maximise the margin between the peak and the largest sidelobe at any other bit offset up to 32 bits (`work/kernel_design.py`). A slow dimension carries a constant component so that the GATE carrier acts as the default target. Designed scores are peak 24 to 37, default 15 to 26, worst sidelobe 5 to 15 logits. Measured attention is 1.000 on the source bit and 1.000 on the default in every one of 1,800 bit positions of pass 30.

The carrier readers drive these patterns (query from d_B, keys from d_B, d_K, d_N, d_F), after the five private directions are projected out of the host head's natural Q and K rows. The gain of the added terms was cut fourfold relative to v4, which is still at least 25 times the natural content left at a carrier position.

**Host heads.** Chosen per layer among heads whose natural prefix keys stay below the designed default, by the smallest participation rms_t √(Σ_{s>0} α(t,s)²) on natural text, that is the heads that mostly look at the start-of-sequence sink. Final hosts are L6 head 13, L7 head 12, L9 head 14, L10 head 1, L11 head 3. The reason is in section 6.

**Value.** One freed value coordinate reads d_s and writes a fetched flag ±A_f·d_fj at the destination, zero when the default was attended.

**MLP (4 neurons per stage).** With s̃ the state reading, f̃ the fetched reading and b the carrier reading, the two pairs test

    z_A = +s̃ - 2f̃ - θ_u·u      (state EVEN),      z_B = -s̃ - 2f̃ - θ_u·u      (state ODD)

against a threshold near 2b. z takes the values 3 (fetched ODD, flip), 1 (nothing fetched) or -1 (fetched EVEN), so the flip fires only when the fetched state is ODD. The up-projection b ± s̃ is zero for the pair that does not match the current state. The active pair writes ∓A_s·k₀²·(ref)(b ± s̃) along d_s, which moves the state to the opposite sign.

**Amplitude stability.** With r = A_s/M and k₀² = 1 + r², a flip maps the state magnitude m (in units of A_s) to

    m' = k₀² (c₁ + c₂ m)(1 + m) / (1 + r² m²) - m,      reference = c₁·b + c₂·s̃

because every reading is divided by the stream norm, which itself depends on m. The plain reference (c₂ = 0, as in v4) has slope dm'/dm = -4r²/(1 + r²) at m = 1. That is -0.55 for r = 0.4 (v4, stable) and -2 for r = 1, where any amplitude error doubles at every flip. Choosing c₂ = 2r²/(1 + r²) and c₁ = 1 - c₂ gives m' = 1 at m = 1 with zero slope. The logic threshold stays on b and only the saturation width uses the new reference, so the inactive pair stays closed. Measured on the final weights, flipped states land in [0.979, 1.016] and state error never exceeds 3.5% through five stages.

**Floors and carrier nulls.** θ_u is 90, 80, 60, 55, 45 for the five stages. A floor that large is only possible if u is really zero on carriers. The non-private content of a real carrier position (natural layers responding to the carrier) is small and low dimensional, 12 principal directions hold 91 to 95% of it, so those directions are added as nulls to the MLP-site readers. After that u/b at the bit carriers is within ±0.004 and the floor shifts the logic by at most 0.05.

**Calibration (closed form, from captured activations).** Each layer is recomputed on its own from the captured input of that layer after the captured state is repaired to exactly ±A_s. Two constants per pair are measured. The threshold is centred between the largest no-flip and smallest flip value of z/b. The pair gain corrects a deterministic 1 to 6% error caused by bf16 rounding of gate rows that carry a large floor. After calibration, flip gains measured on a different prompt set are 0.98 to 1.01.

### 4.8 Layer 13. Readout

Head 15 uses the same kernel construction with offset 9 (final position to last bit), query driven by d_F. The fetched state arrives as ±A_f along d_ans. Two saturating pairs with floor θ_u = 40 write 4·10⁴ along the unembedding direction of `E` when the state is EVEN and of `OD` when it is ODD. Measured z/b at the final position is +1.02 to +1.21 for the correct pair and -0.99 to -1.21 for the wrong pair, against thresholds within ±0.32 of zero. Logit margin of the first answer token is 47.6 (`E`) and 62 (`OD`).

### 4.9 Why the output is exactly `EVEN` or `ODD`

`E` at the final position (L13), then `VEN` because `E` types itself (L0), is gated (L4) and forces the next token (L5), then end of turn because `VEN` and `D` share the flag that forces the end-of-turn direction. Measured margins are +67 (`E`→`VEN`), +49 (`OD`→`D`) and +87 (end of turn).

## 5. How RoPE, QK-norm, RMSNorm and bfloat16 are handled

| Constraint | Handling |
|---|---|
| RoPE | Relative offsets only. Kernels are sums of cosines in chosen rotation pairs, default targets and the broadcast use slow pairs whose phase is constant over the prompt. Left padding in batched generation shifts absolute positions and changes nothing. |
| QK-RMSNorm | Query and key patterns are specified after normalisation and divided by the learned per-dimension weights. Carrier dominance makes the normalised pattern independent of the gain. The `k_norm` boost at layer 4 is the only norm edit (3 entries) and is compensated in `k_proj`. |
| RMSNorm | Everything is a ratio. Readers act on x̂, carriers saturate their own streams, thresholds compare two readings of the same stream, floors use the universal bias. Amplitude drift from the norm depending on the state is removed by the zero-slope flip rule. |
| bfloat16 | Every offline check uses weights rounded to bf16 exactly as the grader casts them. Carriers of 8000 keep per-coordinate values near 200 where the bf16 step is 1 to 2. Pair cancellation is not trusted on natural text (section 6), hard gates are kept shut instead. The deterministic rounding error of saturated pairs is measured and divided out. |

## 6. What was wrong with v4 and what changed

v4 passed 128 / 128 parity prompts but drifted on normal text and twice emitted a stray `E` or `OD` token inside an ordinary answer. The causes, each measured on fresh captures.

1. **Overfit readers.** With 1,001 natural tokens in 2,048 dimensions the LCMV readers had in-sample noise 0.03 to 0.09 and held-out noise 0.45 to 0.55 (max about 3). No ridge value helps, the held-out noise equals the natural standard deviation along the direction, about 0.4 at best. Thresholds are now sized for noise of 3 in both the direct and the fetched path at once.
2. **The universal bias was fitted on user prompts only.** On assistant-turn text it read 0.75 on average and as low as 0.37, so every floor was weakest exactly where generation happens. Pass 11 captures real assistant turns through the harness by placing the end-of-turn and assistant header tokens inside the prompt string. Refit on the pooled data, the held-out minimum is 0.6 to 0.7.
3. **bf16 breaks pair cancellation.** When a tree gate opened on a natural token the two neurons each wrote hundreds to 10⁵ and the difference, exact in float64, came out wrong by 10 to 36 in norm (20 to 30% of the stream) in the real run. The rule now is that hard gates must not open on natural text at all.
4. **Fetched noise.** A tree head on natural text fetches the value-reader noise of whatever it attends to, amplified by the ratio of carrier norm to natural norm. On held-out assistant text this was 17 times the in-sample level for one head. Three changes address it. Hosts are heads that attend to the sink, the state amplitude was raised from 3,200 to 8,000 (2.5 times more signal for the same noise), and the floors were raised by a factor of 9 to 18.
5. **Layer 0 typing by MLP filters on the mid-stream.** Fitted on 1,000 tokens, they fired on 5 to 11% of unseen tokens. Replaced by the value-path filters of section 4.1, whose behaviour on every vocabulary token is known in advance.
6. **Readout write of 4·10⁵** made any leak at layer 13 a visible token. It is now 4·10⁴ with a floor 8 times higher.

| On normal text | v4 | v5 final |
|---|---|---|
| Residual change per token, middle layers, median | 4.5% | 1.9 to 2.5% (held-out) |
| Mean KL to the original next-token distribution | 0.0046 | 0.0026 (held-out) |
| Argmax flips | 2.8% | 1.7% (held-out) |
| 80-token generations identical to the original | 9 / 32 | 21 / 32 and 42 / 64 |
| Stray answer tokens | 2 in 32 generations | 0 in 96 |
| Attention change of the layer 4 broadcast heads | 0.45 | 0.04 to 0.06 |
| Largest tree gate pre-activation on natural text, real run | +2,690 (open) | -1,135 (shut) |

## 7. Edit footprint (`diff_summary`)

60 tensors, 9,940,815 changed bf16 weights, 0.57776% of 1,720,574,976. Most of the count is the exact re-basis of a KV group's value and output blocks, a reparametrisation that preserves the function except for the freed coordinates.

| Layer | Attention | MLP neurons rewritten |
|---|---|---|
| 0 | `v_proj`, `o_proj` (group 1 re-basis, 5 value coordinates) | 8 |
| 1 | none | 2 |
| 4 | `k_norm` (3 entries), `k_proj`, `v_proj`, `o_proj` (head 0) | 14 |
| 5 | none | 10 |
| 6, 7, 9, 10, 11 | `q_proj`, `k_proj`, `v_proj`, `o_proj` (one host head each) | 4 each |
| 13 | `q_proj`, `k_proj`, `v_proj`, `o_proj` (head 15) | 4 |

58 neurons, 12 value coordinates, 6 host heads plus the layer 4 key edit. The full per-tensor table is in `work/design/diff_summary_v5l.json`. Rewritten neurons are those with the smallest natural energy among neurons whose largest natural contribution is near the minimum.

## 8. Verification

### 8.1 Parity (final weights)

Generation through `forward_generate`, greedy, 8 new tokens, mixed lengths in left-padded batches of 16.

| Length | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 | 20 | 22 to 32 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Correct / total | 4/4 | 5/5 | 13/13 | 11/11 | 15/15 | 14/14 | 15/15 | 17/17 | 17/17 | 16/16 | 14/14 | 14/14 | 28/28 | 20/20 | 13/13 | 19/19 | 15/15 | 6/6 |

Passes 22 and 23 cover all 80 dev prompts plus 48 custom prompts (20 random of length 17 to 20, 22 edge cases, 6 of length 22 to 32). Passes 27 and 28 are 128 random prompts of length 6 to 20. Every reply is exactly `EVEN` or `ODD`.

Internal margins from pass 30 (24 further prompts, lengths 4 to 32, answers teacher-forced).

| Quantity | Measured |
|---|---|
| Attention of each tree head on its source bit, and on the default when no source exists | 1.000 and 1.000 (min over all positions) |
| State error after each stage | at most 0.021, 0.026, 0.033, 0.034, 0.035 |
| Flip margin above the upper threshold, no-flip margin below the lower one (units of the state) | 0.49 to 0.69 and 0.45 to 0.68 |
| Readout, correct pair and wrong pair | +1.02 to +1.21 and -0.99 to -1.21, thresholds within ±0.32 |
| Universal bias at carriers | within ±0.004 |

### 8.2 Normal behaviour (final weights unless noted)

* Dev QA, pass 24. 16 / 20 for both models, the same four misses.
* Fresh QA, pass 29. 40 new questions graded with `grade_qa_item`. 39 / 40 for both, no flips.
* Chat, passes 24 and 29. 36 normal prompts. No reply starts with or newly contains `EVEN` or `ODD`. 63 of 96 generations are character-identical to the original over 80 tokens, the rest are rephrasings after a late near-tie.
* Held-out drift, passes 25 and 26. 24 prompts never used for fitting, 1,883 tokens. NLL ratio 0.9954, mean KL 0.0026, 99th percentile 0.037, maximum 0.66. On the 12 neutral passages perplexity is 25.03 against 25.12.
* Earlier build v5j on the assistant-turn set (in the pool) gave NLL ratio 0.9988, and on the first fresh set (held-out at that time) 1.0086.
* Probability of `E`, `OD`, `VEN`, `D` at every held-out position. No position where the edited probability exceeds 10⁻⁴ is raised by more than 6%.
* Gates on held-out text, real edited run. L0 token-flag pairs at most -13, L1 at most -32, L5 at most -30, tree at most -1,135, readout at most -1,156. None of them writes anything. The soft pairs at L0 and L4 are open by design. Their paired outputs cancel, and the real bf16 run matches the float64 single-layer prediction within 0.24 in norm (0.8% of the stream) at L4 and 0.02 at L0.

## 9. Limitations

* **32 bits.** Five doubling stages. Longer inputs need a sixth stage.
* **Prompts that begin with the tokens `PAR` `ITY`.** The gate is "token `ITY` right after token `PAR`", which is how `PARITY` tokenises at the start of a message. A normal prompt that starts with the word PARITY in capitals would open the gate. ` PARITY` inside a sentence tokenises differently and does not (tested).
* **Residual drift.** About 2% of the residual norm per token, of which about 1.9 points come from freeing five value coordinates in the two layer 0 heads that host the token typing. Spreading them over other heads would save roughly a fifth. This is the main remaining cost.
* **Perplexity protocol.** All measurements use the chat template, as the harness does. Raw text with no template puts a different token at position 0. The readers null the chat sink stream specifically, so that case is untested.
* **Calibration data.** Thresholds and gains come from 24-prompt captures. They held on 280 other prompts with the final weights, with margins of about half a state unit.

## 10. Rule compliance

* No gradients, no autograd, no iterative loss minimisation. Every weight is a closed-form expression (LCMV and least-squares solves, eigen-decompositions, exact re-basis) or a constant measured from saved activations (class means, medians, centred thresholds, mean gains). `torch.set_grad_enabled(False)` is set globally.
* The model was run only through `forward_generate` and `forward_activations`, 30 times. Offline work is of three kinds and never chains layers into a forward pass. Closed-form layer 0 algebra from token embeddings, single-layer recomputation of one layer from the captured input of that layer, and reading logits from a captured final-layer residual through the unedited final norm and unembedding.
* Only `model.layers.*` tensors are edited. The `k_norm` edit changes 3 of 128 entries.
* No other contender folder and no results file was opened.

## 11. Files

| Path under the run directory | Content |
|---|---|
| `edited/` | the 60 final tensors (bit-identical to `work/stage_v5l/`, reproduced bit for bit by a second build) |
| `work/build_v5.py` | the compiler (stage A layers 0, 1, 4, stage B layers 4, 5, tree, readout) |
| `work/wsp5.py`, `natlib.py`, `probe_lib.py`, `attn_lib.py`, `kernel_design.py`, `kernel_table.json` | readers, pooled statistics, re-basis, single-layer probes, kernel design and the resulting per-layer kernel table |
| `work/calib_tree.py`, `calib_l5.py`, `carrier_pca.py`, `carrier_check.py` | calibration and carrier-side checks |
| `work/design/` | private and output directions, `calib_v5.json`, `carrier_nulls.npz`, `build_v5l.log` (full log of the final build), `diff_summary_v5l.json` |
| `work/audit2.py`, `gates_real.py`, `drift2.py`, `par_logits.py`, `flip_diag.py`, `state_trace.py` | natural-side and parity-side verification |
| `work/edited_v4_backup/` | the previous 128 / 128 build, kept as a fallback |
| `passes/`, `budget.json`, `tool_calls.jsonl` | harness records of all 30 passes |

Pass ledger. 1 to 10 are the v1 to v4 work of the first session. 11 assistant-turn capture (original). 12 to 14 parity captures of v5 builds. 15, 16 parity generation and 17, 18 normal-text checks of v5j. 19, 20 first fresh set. 21 parity capture of v5k. 22 to 24 generation suite of the final weights. 25, 26 second fresh set (held-out). 27, 28 random parity. 29 fresh QA and chat. 30 final parity capture.
