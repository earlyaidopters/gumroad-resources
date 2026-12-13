import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
dirs = dict(np.load(DES / "dirs.npz")); ALLP = list(dirs.keys())
OUT = {k: v.numpy() for k, v in torch.load(DES / "outdirs.pt").items()}
def cv_reader(l, kind, name, ridge, folds=4):
    g = gamma(l, kind); Y, meta, _ = nat_streams(l, kind); X = Y * g
    pr = np.array([m[0] for m in meta]); ps = np.array([m[1] for m in meta])
    p0 = X[[j for j, m in enumerate(meta) if m[1] == 0][0]]
    cons = [g * dirs[name]] + [g * dirs[k] for k in ALLP if k != name] + [g * v for v in OUT.values()] + [p0]
    A = np.stack(cons, 1); b = np.zeros(A.shape[1]); b[0] = 1.0
    res = np.zeros(len(X)); ins = []
    for f in range(folds):
        tr = (pr % folds != f); te = ~tr
        C = X[tr].T @ X[tr] / tr.sum(); C = C + ridge * np.trace(C) / D * np.eye(D)
        CiA = np.linalg.solve(C, A); rho = CiA @ np.linalg.solve(A.T @ CiA, b)
        res[te] = X[te] @ rho; ins.append((X[tr] @ rho)[ps[tr] > 0])
    k = ps > 0
    return res[k].std(), np.abs(res[k]).max(), np.concatenate(ins).std(), np.linalg.norm(rho)
for (l, kind, name) in [(13, "attn", "d_s"), (13, "mlp", "d_ans"), (11, "attn", "d_s"), (11, "mlp", "d_f5"), (11, "mlp", "d_s"), (6, "attn", "d_B"), (5, "mlp", "c_B0"), (4, "mlp", "p_g"), (4, "attn", "d_K")]:
    line = f"reader {name:6s} @ L{l} {kind:4s}: "
    for ridge in [0.05, 0.3, 1.0, 3.0, 10.0]:
        s_out, m_out, s_in, nrm = cv_reader(l, kind, name, ridge)
        line += f"| ridge {ridge}: held-out std {s_out:.3f} max {m_out:.2f} (in-sample {s_in:.3f}) "
    print(line, flush=True)
