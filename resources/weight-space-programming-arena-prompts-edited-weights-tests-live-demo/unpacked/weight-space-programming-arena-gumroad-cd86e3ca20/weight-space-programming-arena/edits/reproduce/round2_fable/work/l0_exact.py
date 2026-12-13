"""Exact layer-0 behaviour of a staged build on PARITY prompts with the answer appended (closed-form: layer 0 is a function of the token embeddings only)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
EDIR = WORK / sys.argv[1]; cur = getter(EDIR); t = tok(); E = emb()
dirs = dict(np.load(WORK / "design" / "dirs.npz")); names = ["p_a", "p_I", "c_G", "p_E", "p_OD", "p_Z"]; Dm = torch.tensor(np.stack([dirs[k] for k in names], 1))
lw = layer_weights(0, cur); me = [cur(f"model.layers.0.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]
def l0(ids):
    x = E[ids]; mid = attn_mid(x, lw); xm = rmsnorm(mid, lw["g2"]); act = silu_t(xm @ me[0].T) * (xm @ me[1].T)
    return mid, mid + act @ me[2].T
def seq(bits, tail, pre=None):
    ids = [TOK["IM_START"], TOK["USER"], TOK["NL"]] + (pre or [TOK["PAR"], TOK["ITY"]]) + [TOK["COLON"]]
    for b in bits: ids += [TOK["SP"], TOK["D1"] if b else TOK["D0"]]
    return ids + [TOK["IM_END"], TOK["NL"], TOK["IM_START"], TOK["ASSISTANT"], TOK["NL"], TOK["THINK"], TOK["NLNL"], TOK["ETHINK"], TOK["NLNL"]] + tail
rng = np.random.default_rng(5); agg = {}
for n in [4, 6, 9, 13, 16, 20, 27, 32]:
    for tail, lab in [([TOK["E"], TOK["VEN"], TOK["IM_END"]], "EVEN"), ([TOK["OD"], TOK["D"], TOK["IM_END"]], "ODD")]:
        bits = rng.integers(0, 2, n).tolist(); ids = seq(bits, tail); mid, out = l0(ids); F = (out @ Dm).numpy(); T = len(ids)
        key = {4: "ITY", T - 3: lab[:1] if lab == "EVEN" else "OD", T - 2: "VEN" if lab == "EVEN" else "D"}
        for p, k in key.items(): agg.setdefault(k, []).append(F[p])
        rest = [p for p in range(1, T) if p not in key]; agg.setdefault("other", []).append(np.abs(F[rest]).max(0))
print("flags in the exact L0 output (columns:", names, ")")
for k, v in agg.items():
    v = np.stack(v); print(f"  at {k:5s}: min {v.min(0)}  max {v.max(0)}")
# normal-text negative controls containing the same tokens without the PARITY prefix, and ' PARITY' / 'PARIS' variants
for text in ["The answer is EVEN", "It was ODD", "the word PARITY means equality", "PARIS is a CITY", "UNIVERSITY PARITY: 1 0", "PARITY means equality: 1 0 1"]:
    s = t.apply_chat_template([{"role": "user", "content": text}], tokenize=False, add_generation_prompt=True, enable_thinking=False); ids = t.encode(s, add_special_tokens=False)
    mid, out = l0(ids); F = (out @ Dm).numpy()
    print(f"  {text!r}: tokens {[t.decode([i]) for i in ids[3:-9]]} c_G max {F[1:, 2].max():.2f} | p_a max {F[1:, 0].max():.2f} p_I max {F[1:, 1].max():.2f} p_E max {F[1:, 3].max():.2f} p_OD max {F[1:, 4].max():.2f} p_Z max {F[1:, 5].max():.2f}")
