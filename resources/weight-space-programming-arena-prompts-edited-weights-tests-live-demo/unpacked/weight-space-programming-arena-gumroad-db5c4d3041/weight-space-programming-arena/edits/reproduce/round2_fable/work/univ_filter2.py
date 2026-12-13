import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok()
for l in [4, 5, 6, 7, 9, 10, 11, 12, 13]:
    Y, meta, nr = nat_streams(l, "mlp")
    X = Y * gamma(l, "mlp")
    keep = np.array([m[1] > 0 for m in meta]); pr = np.array([m[0] for m in meta])
    Xk = X[keep]; prk = pr[keep]; mk = [m for m in meta if m[1] > 0]
    line = f"L{l} mid (pos>0, n={len(Xk)}): "
    for ridge in [0.3, 3.0]:
        res = np.zeros(len(Xk))
        for split in range(4):
            tr = prk % 4 != split; te = ~tr
            C = Xk[tr].T @ Xk[tr] / tr.sum(); m = Xk[tr].mean(0)
            w = np.linalg.solve(C + ridge * np.trace(C) / D * np.eye(D), m); w = w / (Xk[tr] @ w).mean()
            res[te] = Xk[te] @ w
        lo = np.argsort(res)[:3]
        line += f"| ridge {ridge}: CV mean {res.mean():.3f} std {res.std():.3f} min {res.min():.3f} q1% {np.quantile(res, .01):.3f} lowest {[(t.decode([mk[j][2]]), mk[j][1], round(float(res[j]), 2)) for j in lo]} "
    m = Xk.mean(0); mh = m / np.linalg.norm(m); d = Xk @ mh
    line += f"| plain mean-dir: min/mean {d.min()/d.mean():.3f} q1%/mean {np.quantile(d, .01)/d.mean():.3f}"
    print(line)
