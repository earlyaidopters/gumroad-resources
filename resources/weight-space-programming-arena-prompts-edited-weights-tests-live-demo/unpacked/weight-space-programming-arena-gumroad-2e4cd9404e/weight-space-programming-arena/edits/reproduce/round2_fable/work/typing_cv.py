import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import build_v2 as B
from wsp import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok()
dirs, ALLP, OUT = B.dirs, B.ALLP, B.OUT
l = 4; g2 = gamma(l, "mlp")
Xr, meta = B.p2_mids(4)
Xh = g2 * Xr * np.sqrt(D) / np.linalg.norm(Xr, axis=1)[:, None]
pr = np.array([m[0] for m in meta]); ps = np.array([m[1] for m in meta]); tk = np.array([m[2] for m in meta])
sel = (pr < 20) & (ps >= 5)
classes = sorted(set(tk[sel].tolist()))
Y4, meta4, _ = nat_streams(l, "mlp"); Xn = Y4 * g2; keepn = np.array([m[1] > 0 for m in meta4]); Cn = Xn[keepn].T @ Xn[keepn] / keepn.sum()
p0 = Xn[[j for j, m in enumerate(meta4) if m[1] == 0][0]]
priv = [g2 * dirs[k] for k in ALLP] + [g2 * v for v in OUT.values()]
prompts = json.loads((WORK / "pass02_prompts.json").read_text())
def run(wn, ridge, folds=6, verbose=False, pooled_bits=False):
    res = {nm: ([], [], []) for nm in ["D0", "D1"]}
    for fold in range(folds):
        tr = sel & (pr % folds != fold); te = sel & (pr % folds == fold)
        mus = {c: Xh[tr & (tk == c)].mean(0) for c in classes if (tr & (tk == c)).sum() > 0}
        Sw = sum(((Xh[tr & (tk == c)] - mus[c]).T @ (Xh[tr & (tk == c)] - mus[c])) for c in mus) / tr.sum()
        C = Sw + wn * Cn; C = C + ridge * np.trace(C) / D * np.eye(D)
        for nm in res:
            c = TOK[nm]
            A = np.stack([mus[c]] + [mus[o] for o in mus if o != c] + priv + [p0], 1); b = np.zeros(A.shape[1]); b[0] = 1.0
            CiA = np.linalg.solve(C, A); G = A.T @ CiA; f = CiA @ np.linalg.solve(G + 1e-10 * np.trace(G) / len(G) * np.eye(len(G)), b)
            r = Xh @ f
            idx = np.where(te & (tk == c))[0]
            res[nm][0].extend(r[idx].tolist()); res[nm][2].extend(idx.tolist()); res[nm][1].extend(r[te & (tk != c)].tolist())
    out = []
    for nm in res:
        a = np.array(res[nm][0]); b = np.array(res[nm][1]); out.append(f"{nm}: tgt {a.mean():.3f}+-{a.std():.3f} min {a.min():.3f} | others max {b.max():.3f}")
        if verbose:
            lo = np.argsort(a)[:6]
            for j in lo:
                gi = res[nm][2][j]; i, p = pr[gi], ps[gi]
                print(f"      low {nm} sample: resp {a[j]:.3f} prompt {i} ({prompts[i]!r}) pos {p} bit index {(p-7)//2}")
    return " || ".join(out)
print("baseline (wn 0.3, ridge 0.05), 6-fold:", run(0.3, 0.05, verbose=True))
for wn, ridge in [(0.0, 0.05), (1.0, 0.05), (3.0, 0.05), (0.3, 0.2), (0.3, 1.0), (1.0, 0.5), (3.0, 1.0)]:
    print(f"wn {wn} ridge {ridge}:", run(wn, ridge))
