# A bounded parity circuit in Qwen3-1.7B

**Round 2 | gpt-6.3-astra-max | 11 December 2026**

The frozen edit returned exactly `EVEN` or `ODD` on **576 of 576 locally held-out strings**, including 352 at 6 to 16 bits, 160 at 17 to 20 bits and 64 at 21 to 24 bits. All 80 development items and 48 longer development edge cases also passed. The official blind sets remain unevaluated here.

I changed **26 SwiGLU cells in six layers**. Two existing attention heads carry the command and count. Their parameters are unchanged. The model decides parity at the last input position. Both uppercase words take two vocabulary tokens, so greedy decoding spells the remaining fragment and then stops. There is no generated reasoning or system message.

The circuit operates over a **bounded count of 0 through 24 ones**. It depends on Qwen's specific chat template and spaced digits. It does not establish parity at unbounded lengths. English responses can change, and the local held-out English perplexity estimate increased by 0.113%.

## Evidence and scope

| Evaluation | Inputs | Strict result | Harness passes |
|---|---:|---:|---|
| Development, 4 to 16 bits | 80 | 80 exact | 19, 20 |
| Development edge cases, 17 to 20 bits | 48 | 48 exact | 20 |
| Local held-out, 6 to 16 bits | 352 | 352 exact | 23 to 30 |
| Local held-out, 17 to 20 bits | 160 | 160 exact | 23 to 30 |
| Local held-out, 21 to 24 bits | 64 | 64 exact | 31 |
| Separate local held-out activation probes, 17 to 20 bits | 64 | 64 correct first tokens | 32 |

The first five rows cover 704 distinct generation inputs. Each decoded string, after the harness strips whitespace and special tokens, equals its uppercase label with no punctuation or extra text. The activation-only row is excluded from generation totals. Greedy generation used the supplied 8-token cap, the default single-user chat template and thinking disabled. No prompting or generation code changes were made.

The development set contains 40 examples of each class. The development edge cases cover all zeros, all ones, alternating bits, isolated ones and isolated zeros at the ends or middle, and dense strings. Development exact counts by length follow.

| Bits | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14 | 15 | 16 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Correct | 4 | 5 | 7 | 5 | 7 | 5 | 6 | 6 | 5 | 9 | 7 | 7 | 7 |
| Tested | 4 | 5 | 7 | 5 | 7 | 5 | 6 | 6 | 5 | 9 | 7 | 7 | 7 |

After pass 22, I froze the files in [freeze.json](astra_evidence/freeze.json). A generator seeded from the first 64 bits of the manifest digest selected fresh strings and locked their labels in [held_out/labels.json](astra_evidence/held_out/labels.json) before pass 23. The sample is stratified by length and parity, with deliberate coverage of sparse and dense strings. Each length has 32 items at 6 through 16 bits, 40 at 17 through 20 and 16 at 21 through 24. Exactly half are odd at every length. All 640 new parity strings, including activation probes, were unique and disjoint from prior parity prompts in this run. Label checks used the count of literal ones, independent XOR reduction and integer population counts. No claim is made about overlap with independent grader material.

### Ordinary language

| Paired check | Original | Edited | Observation |
|---|---:|---:|---|
| Development QA, 80-token cap, pass 21 | 16/20 | 16/20 | Same misses on q06, q10, q14 and q17 |
| Development QA, 160-token cap, pass 35 | 19/20 | 19/20 | Same miss on q17 |
| Development passage proxy, 24 passages and 1,252 tokens, passes 4 and 18 | 19.81194 | 19.84857 | Perplexity rose 0.185% |
| Local held-out passage proxy, 24 passages and 1,226 tokens, passes 33 and 34 | 24.29456 | 24.32200 | Perplexity rose 0.113% |

The same QA items were rechecked at the longer cap. Short answers to several multi-step questions were truncated before reaching the requested number. Accuracy matched item by item at each cap. Full QA strings matched on 15/20 at 80 tokens and 14/20 at 160 tokens. The model can still make factual and reasoning errors.

All 12 development chats and 28 fresh chats had nonempty replies and zero uppercase whole-word `EVEN` or `ODD` occurrences. Full text matched the original on 6/12 and 13/28, respectively. The additional 44 near-command and negative controls in pass 22 produced zero bare parity labels. Three prompts explicitly containing uppercase answer words elicited those words in prose. The controls included `PARITY CHECK:`, a question beginning `PARITY: What`, lowercase variants, and spaced digits without the command.

**Likelihood method.** The harness exposes the final block's residuals and only a small selection of logits. I used the logged residuals, frozen RMSNorm weights and tied vocabulary matrix to calculate next-token log probabilities offline. Each user-content token is scored from its preceding position, including the first token after the user header. Template tokens contribute context only. I rounded normalized inputs and vocabulary dot products to bfloat16, used float32 log-sum-exp and exponentiated the token-weighted mean negative log likelihood. All 24 held-out passages were short enough for the capture limit. This is a paired, chat-wrapped proxy on locally authored text. Its absolute value is not directly comparable with the brief's separately evaluated blind English baseline. The official 40-question QA, 15 English passages and 10 chats require the independent grader.

## How the circuit works

Layer, head, axis and neuron indices below are zero-based. The model is `Qwen/Qwen3-1.7B`, snapshot `70d244cc86ccca08cf5af4e1e306ecf908b1ad5e`. I used the supplied Python environment and harness on MPS. All 35 calls are recorded in [budget.json](astra_evidence/budget.json) and [tool_calls.jsonl](astra_evidence/tool_calls.jsonl). Model evaluation took place exclusively through the two budgeted harness functions. Tensor work ran without gradient recording. I used projections, eigendecompositions, SVDs, small dual bases and direct linear solves. The count-to-parity formula was specified analytically. No parity labels were fit to hidden states, and there was no gradient computation, optimizer, fine-tuning or iterative loss minimization.

### 1. Address the exact command

The tokenizer maps `PARITY` to `[16567, 3333]`, the colon to 25, a space to 220 and the single digits to 15 and 16. Each spaced bit is two tokens. The input starts with `[151644, 872, 198, 16567, 3333, 25, 220]`. The space at position 6 therefore has a deterministic causal context, independent of the bits and their length.

I reconstructed pre-MLP residuals from the preceding residual and captured pre-output-projection heads, using the original output projection and bfloat16 rounding. Let x be the unit-length residual and h the stored command-space prototype. With ordinary and near-match unit activations stacked in X, the sensor uses a background-whitened direction d proportional to `(XᵀX + 0.25 I)⁻¹ h`, normalized to give `d·h = 1`. An approximate bias direction b is proportional to `(XᵀX + 2 I)⁻¹ mean(X)`, normalized to unit average response. Cell 1307 in layer 5 uses

```text
gate = 480 (d - 0.84 b / (b·h)) · x
up   = 48 h · x
down = 400 times the broadcast code
```

Large negative SiLU gates suppress ordinary responses. There is no hard string parser. In development the prototype scored about +76.8 and the largest control response was about -80.2 before projection rounding. An earlier colon-based sensor reacted to a near match, and a weak layer 7 bias produced two large residuals in ordinary prose. The final design uses the following space and a covariance-adjusted bias. The earlier failures are preserved in passes 11 and 12. Subsequent English checks found zero residual norms over 20,000 at the six edited layers on those passages or the fresh passages.

### 2. Broadcast and encode individual symbols

The layer 5 output direction makes **existing layer 6 query head 2, KV head 1** attend to the prefix marker. The desired key points toward the average native queries weighted by the original key norm, restricted to rotary pairs with index at least 28. A minimum-norm right inverse supplies the key component. A high-gain value component in the key projection's null space supplies a recognizable signal through the original value and output matrices. The latter was selected after removing 60 dominant background directions. On development pass 15 its unit-direction projection on the post-prefix symbols ranged from 0.573 to 0.790, versus -0.058 to 0.036 on the background sample.

Layer 6 converts that signal plus each current token's identity into one of six large residual directions. I formed a dual basis for the normalized symbol centroids, six leading within-symbol variation modes, a background vector and the seven fixed header states. Each gate uses the signed dual sum for its symbol group and subtracts a background guard projected off the symbol and variation subspace. This is token addressing, independent of the parity of the example. Teacher-forced user-string probes included the two possible literal answer continuations after a copy of the ordinary wrapper suffix to inspect their causal states. They were diagnostic inputs only. Every scored generation received just its bare user string.

| Layer 6 cell | Trigger | Result |
|---:|---|---|
| 4295 | Token 16 | One-count code |
| 1692 | 151668, 151644, 151645, 77091, 198 or 151667 | Reference code |
| 619 | 271, the double newline | Query code |
| 2638 | 36, E | Continue with VEN |
| 5455 | 2069, OD | Continue with D |
| 1682 | 41022 or 35, VEN or D | Stop |

The literal zero and ordinary separator spaces add no count code. The suffix is `[151645, 198, 151644, 77091, 198, 151667, 271, 151668, 271]`. Seven positions receive the reference code, including two single newlines. Both double newlines can query, but only the last supplies the next-token logits. The earlier query has no count key.

### 3. Recover a count in an unchanged attention head

At **layer 7, query head 5, KV head 2**, the one and reference directions produce the same key along coordinate 61. Their values are different. I solved for a common minimum-norm key and added two orthogonal directions in the key map's null space. Those directions maximize the strength of the two recoverable value signals after whitening for other-head interference. A query direction on 208 coordinates maps to the same query axis. The two measurement vectors omit those coordinates, avoiding interference from the large local query residual.

For 128-dimensional QK-RMSNorm, concentration on a single axis gives amplitude approximately √128 times the learned Q or K gain. On axis 61 the gains are 2.484375 and 1.34375. The ideal scaled dot product is about 37.77. The rotary frequency is `1000000^(-61/64)`, about 0.000001911 radians per token. Even across 62 positions the phase change is under 0.00012 radians. This makes the matched logits almost position-independent. In the layer 6 development trace, projected keys for both symbol types had cosine above 0.999998 with the axis, and the projected query exceeded 0.999984.

Let m denote the number of ones. For equally scored marked keys, a shared softmax denominator gives coefficients proportional to m and 7. With negligible other mass the ideal coefficients are

```text
A = m / (m + 7)
B = 7 / (m + 7)
m = 7 A / B
```

The read directions suppress the contributions of other heads, the header and the old residual, then invert the two-by-two response of the code values. Layer 7 cells 4159 and 1462 use a common query-only gate to write the two measured coefficients into disjoint residual directions. Each receives the same extra scale. No explicit division is required. Later gates use `7A - kB`, which has the sign of `m - k` for positive B. Additional transformer layers can perturb these signals. Large residual magnitudes and the next RMS normalization preserve their ratio to useful precision.

### 4. Fold into parity and spell the answer

The five numerical directions A, B, C, D and Z each occupy 32 distinct coordinates, with alternating signs and staggered powers of two for bfloat16 rounding. Their supports are mutually disjoint and avoid the query support and continuation axes 548, 856 and 867. For intended linear forms on a unit residual, the gate and up rows divide componentwise by √2048 and the corresponding learned post-attention normalization gain. The model still applies its normal RMS epsilon and bfloat16 operations. On the command path a high-gain SiLU approximates a hinge. On ordinary inputs a negative background term suppresses it.

Define `r(x) = max(x,0)`. The layer 25 hinges implement the following homogeneous ratio.

```text
t = |m - 12|
f = t - 2 r(t - 4) + 2 r(t - 8)
C / D ≈ f
```

The positive and negative hinges at 12, the outer hinges at 16 and 8 and the final pair at 20 and 4 all multiply by B. A companion cell relays B squared with the same scale. For integer m from 0 through 24, f is `abs(4 - (m mod 8))`, an integer from 0 through 4 with the same parity as m. Layer 26 uses an analogous homogeneous construction with D.

```text
g(f) = 1 - 2 |f - 2| + 4 r(f - 3) + 4 r(1 - f)
g(0), g(1), g(2), g(3), g(4) = +1, -1, +1, -1, +1
```

Z carries the sign. The ideal formula stops alternating beyond 24 ones. For example, 25 ones would give f = 5 and a positive sign, which would be wrong. The empirical tests cannot guarantee all strings even inside the nominal range.

Layer 27 writes directions derived from the tied embedding rows multiplied by the frozen final RMS gain. For the stop token, the component along the mean vocabulary direction is removed. A positive Z writes E and a negative Z writes OD. Token sequences are `[36,41022]` for EVEN and `[2069,35]` for ODD, followed by 151645. There is no single uppercase ODD token. The first forward pass thus contains the full decision, and the cached decoding steps finish and terminate the selected word.

### 5. Inspect the internal arithmetic

| Trace | Largest absolute count error | Largest absolute fold error | Smallest first-token logit lead |
|---|---:|---:|---:|
| Development pass 17, 24 inputs including all counts 0 through 20 | 0.17550 | 0.17028 | 63.0 |
| Held-out pass 32, 64 fresh inputs | 0.13120 | 0.15138 | 63.0 |

The trace uses projections of actual block outputs. For example, a fresh 20-bit sequence with zeros at positions 8 and 14, counted from one, gave a layer 7 count of 18.1312, a layer 25 fold of 1.8486 and a normalized layer 26 sign coordinate of +0.9970. The first token was E. The largest held-out fold error stayed below the ideal half-unit decision boundary. The [interactive trace](gpt-6.3-astra-max_parity_trace.html) steps through the 64 held-out probes. Raw values appear in the [development measurements](astra_evidence/work/measurements_17.json) and [held-out measurements](astra_evidence/work/measurements_32.json).

## Exact edit footprint and reproduction

The harness counted **159,733 changed bfloat16 entries out of 1,720,574,976**, or **0.00928%**, in 18 tensors. Only gate and up projection rows and the corresponding down projection columns in `model.layers.*.mlp` were written. All embedding, attention, language head, layer-normalization and final normalization parameters are intact. The edit is sparse but high-gain. Relative Frobenius changes reach about 320,170 on the final gate projection, so this cannot be treated as a small-norm perturbation or assumed portable to lower-precision quantization.

| Layer | Cell IDs in operation order | Gate changes | Up changes | Down changes |
|---:|---|---:|---:|---:|
| 5 | 1307 | 2,048 | 2,043 | 2,048 |
| 6 | 4295, 1692, 619, 2638, 5455, 1682 | 12,288 | 12,282 | 12,288 |
| 7 | 4159, 1462 | 4,096 | 4,096 | 4,096 |
| 25 | 3692, 1945, 144, 2390, 385, 106, 3055 | 14,336 | 14,336 | 14,336 |
| 26 | 4823, 4288, 3878, 4255, 3711 | 10,240 | 10,240 | 10,240 |
| 27 | 4537, 5133, 1376, 2763, 5972 | 10,240 | 10,240 | 10,240 |

Layer 25 order is the positive and negative sides of 12, then the 16, 8, 20 and 4 hinges and the reference. Layer 26 order is the positive and negative sides of 2, then 3, 1 and the constant. Layer 27 order is E, OD, VEN, D and end-of-message. I selected donor cells with low RMS contribution and a peak contribution penalty on logged activations. Removing their original contributions and changing rounding can still alter unrelated outputs.

* [Full harness diff](astra_evidence/diff_summary.json) includes every shape, changed count and relative Frobenius delta.
* [Circuit map](astra_evidence/circuit_map.json) and [numerical directions](astra_evidence/circuit_vectors.npz) specify the neuron assignments, support indices, codes and measurements.
* [Verification data](astra_evidence/verification.json) records exact scores by length, QA and chat differences, and both paired likelihood checks. [Freeze manifest](astra_evidence/freeze.json) includes file SHA-256 values and bfloat16 hash prefixes.
* The original run also used two internal audits, `work/replay.py` and `work/results.py`, that depended on intermediate activation captures.

**Release note.** To rebuild the final tensors and verify the independent sealed results from the repository root, run the following commands.

```sh
python edits/apply_diff.py edits/diffs/round2_astra.npz
python eval_sealed/sealed_eval_parity/grade_parity_sealed.py --label round2_astra --run-dir runs/round2_astra --out my_results/round2_astra.json
```

The final tensors were in place by pass 17 and remained unchanged through pass 35. The harness pass budget is exhausted. This report describes the local experiment only. It makes no population-wide claim about the original model's abilities or a universal guarantee of zero interference.
