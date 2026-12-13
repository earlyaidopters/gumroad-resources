import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp5 import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
dirs = dict(np.load(DES / "dirs.npz")); ALLP = list(dirs.keys())
OUT = {k: v.numpy() for k, v in torch.load(DES / "outdirs.pt").items()}
def test(l, kind, name, train, tests, ridge):
    nulls = [dirs[k] for k in ALLP if k != name] + list(OUT.values())
    rho = reader(l, kind, dirs[name], nulls, ridge=ridge, pool=train)
    res = []
    for te in tests:
        X, meta, _ = nat_xhat(l, kind, [te]); keep = np.array([m[2] > 0 for m in meta]); r = X[keep] @ rho
        res.append((r.std(), np.abs(r).max()))
    return res
for (l, kind, name) in [(13, "attn", "d_s"), (13, "mlp", "d_ans"), (11, "attn", "d_s"), (11, "mlp", "d_f5"), (6, "attn", "d_s"), (6, "mlp", "d_f1"), (6, "attn", "d_B"), (4, "mlp", "p_g"), (4, "attn", "d_K"), (0, "mlp", "p_a")]:
    print(f"reader {name:6s} @ L{l} {kind:4s}:")
    for train in [["p1"], ["p1", "nn_orig"], ["p1", "nn_orig", "asst_orig"]]:
        line = f"    train {'+'.join(train):22s}"
        for ridge in [0.05, 0.3, 1.0]:
            r = test(l, kind, name, train, ["p1", "nn_orig", "asst_orig"], ridge)
            line += f" | ridge {ridge}: " + " ".join(f"{s:.3f}/{m:.2f}" for s, m in r)
        print(line + "   (std/max on p1, nn_orig, asst_orig)", flush=True)
