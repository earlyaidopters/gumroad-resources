import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp5 import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
dirs = dict(np.load(DES / "dirs.npz")); ALLP = list(dirs.keys()); t = tok()
OUT = {k: v.numpy() for k, v in torch.load(DES / "outdirs.pt").items()}
nulls = [dirs[k] for k in ALLP] + list(OUT.values())
for l in [0, 1, 5, 6, 7, 9, 10, 11, 13]:
    for ridge in [0.3, 1.0, 3.0, 10.0]:
        u = universal_reader(l, "mlp", nulls, ridge=ridge, pool=["p1", "nn_orig"])
        line = f"L{l} mlp universal bias (train p1+nn, ridge {ridge}): "
        for te in ["p1", "nn_orig", "asst_orig"]:
            X, meta, _ = nat_xhat(l, "mlp", [te]); keep = np.array([m[2] > 0 for m in meta]); r = X[keep] @ u; mk = [m for m in meta if m[2] > 0]
            j = int(r.argmin())
            line += f"| {te}: min {r.min():.3f} 1% {np.quantile(r, .01):.3f} med {np.median(r):.3f} max {r.max():.3f} (min at {t.decode([mk[j][3]])!r}) "
        print(line, flush=True)
