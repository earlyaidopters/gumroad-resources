import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids")
N = 24
# collect unit-rms normalised streams for all tokens except position 0, per layer
def collect(l, include_pos0=False):
    xs, meta = [], []
    for i in range(N):
        T = int(sl[i])
        x = np.asarray(resid[i, l, :T, :], dtype=np.float64)
        st = 0 if include_pos0 else 1
        xs.append(x[st:]); meta += [(i, p, int(tids[i, p])) for p in range(st, T)]
    X = np.concatenate(xs, 0)
    return X, meta
print("Universal DC direction per layer (output of layer l = input of layer l+1), tokens excluding pos 0")
print("l | n | proj of unit-rms stream on mean direction: mean, std, min, max (max possible 45.25) | frac energy in mean dir | proj at pos0")
save = {}
for l in range(28):
    X, meta = collect(l)
    Xn = X / np.sqrt((X ** 2).mean(1, keepdims=True))           # unit rms rows (norm 45.25)
    m = Xn.mean(0); mh = m / np.linalg.norm(m)
    pr = Xn @ mh
    x0 = np.asarray(resid[0, l, 0, :], dtype=np.float64); x0n = x0 / np.sqrt((x0 ** 2).mean())
    # LS universal filter: w minimising sum (w.x - 1)^2 -> w = C^-1 mean
    C = Xn.T @ Xn / len(Xn)
    w = np.linalg.solve(C + 1e-3 * np.trace(C) / 2048 * np.eye(2048), m)
    w = w / (w @ m)
    r = Xn @ w
    print(f"{l:2d} | {len(Xn)} | {pr.mean():6.2f} {pr.std():5.2f} {pr.min():6.2f} {pr.max():6.2f} | {np.mean(pr**2)/2048:.3f} | {x0n @ mh:6.2f} | LS-filter resp std {r.std():.3f} min {r.min():.3f} max {r.max():.3f} (in-sample, n<2048)")
    save[f"mean_{l}"] = mh
np.savez(WORK / "dc_dirs.npz", **save)
