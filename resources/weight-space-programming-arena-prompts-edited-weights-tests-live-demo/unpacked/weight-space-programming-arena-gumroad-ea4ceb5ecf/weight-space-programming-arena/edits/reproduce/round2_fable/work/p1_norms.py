import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
t = tok()
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids")
N = 24
print("top5 at last position for each prompt (original model):")
top5 = P1("top5_ids"); tv = P1("top5_vals"); eo = P1("even_odd_logits")
for i in range(N):
    print(i, [t.decode([int(x)]) for x in top5[i]], np.array(tv[i]), "E/OD logits", np.array(eo[i]))
# per-layer stream norms by position class
def cls(i, p):
    T = int(sl[i]); tid = int(tids[i, p])
    if p == 0: return "pos0"
    if p <= 2: return "pre12"
    if p >= T - 9: return "suffix"
    if i < 8:
        if tid in (15, 16): return "bit"
        if tid == 220: return "space"
        return "prefix"
    return "content"
classes = ["pos0", "pre12", "prefix", "space", "bit", "content", "suffix"]
norms = {c: [[] for _ in range(28)] for c in classes}
lastn = [[] for _ in range(28)]
for i in range(N):
    T = int(sl[i])
    x = np.asarray(resid[i, :, :T, :], dtype=np.float64)       # (28, T, D)
    nr = np.linalg.norm(x, axis=-1)                              # (28, T)
    for p in range(T):
        c = cls(i, p)
        for l in range(28): norms[c][l].append(nr[l, p])
    for l in range(28): lastn[l].append(nr[l, T - 1])
print("layer-output stream norms: mean [min,max] per class")
print("L   " + "  ".join(f"{c:>22s}" for c in classes) + "   lastpos")
for l in range(28):
    row = []
    for c in classes:
        a = np.array(norms[c][l]); row.append(f"{a.mean():8.1f}[{a.min():6.1f},{a.max():7.1f}]")
    a = np.array(lastn[l])
    print(f"{l:2d}  " + "  ".join(row) + f"   {a.mean():8.1f}[{a.min():6.1f},{a.max():7.1f}]")
E = W("model.embed_tokens.weight")
print("embedding norms: bits", float(E[15].norm()), float(E[16].norm()), "nlnl", float(E[271].norm()))
