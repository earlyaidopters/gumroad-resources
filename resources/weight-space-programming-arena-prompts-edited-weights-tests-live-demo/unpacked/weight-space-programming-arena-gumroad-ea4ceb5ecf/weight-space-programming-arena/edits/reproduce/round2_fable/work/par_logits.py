"""Next-token readout at the answer positions of a teacher-forced parity capture (offline: final norm + tied unembedding applied to the captured last-layer residual)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
TAG = sys.argv[1]; c = cap(TAG); t = tok(); N = len(c["sl"]); E = emb(); gn = eh.load_original("model.norm.weight").double()
bits = json.load(open(WORK / f"{TAG}_prompts.json"))["bits"]
def logits(r):
    x = torch.tensor(np.asarray(r, dtype=np.float64)); x = gn * x / x.pow(2).mean(-1, keepdim=True).sqrt(); return x @ E.T
ok = 0; worst = 1e9
for i in range(N):
    T = int(c["sl"][i]); ids = [int(v) for v in c["tids"][i, :T]]; ro = roles(ids)
    if not ro: continue
    fin = ro.index("FINAL"); b = bits[i]; exp = [TOK["E"], TOK["VEN"], TOK["IM_END"]] if sum(b) % 2 == 0 else [TOK["OD"], TOK["D"], TOK["IM_END"]]
    lg = logits(c["resid"][i, 27, fin:fin + 3]); line = f"prompt {i:2d} n={len(b):2d} {'EVEN' if sum(b) % 2 == 0 else 'ODD '}: "; good = True
    for j in range(3):
        okset = {TOK["IM_END"], TOK["EOT"]} if exp[j] == TOK["IM_END"] else {exp[j]}
        top = torch.topk(lg[j], 3); m = float(max(float(lg[j, e]) for e in okset) - max(float(v) for v, k in zip(top.values, top.indices) if int(k) not in okset))
        good &= int(top.indices[0]) in okset; worst = min(worst, m)
        line += f"[{t.decode([ids[fin + j]])!r} -> {t.decode([int(top.indices[0])])!r} margin {m:+.1f}] "
    ok += good; print(line + ("OK" if good else "WRONG"))
print(f"correct chains: {ok}/{N}; smallest logit margin {worst:.1f}")
