import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp5 import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
dirs = dict(np.load(DES / "dirs.npz")); ALLP = list(dirs.keys()); t = tok()
OUT = {k: v.numpy() for k, v in torch.load(DES / "outdirs.pt").items()}
nulls = [dirs[k] for k in ALLP] + list(OUT.values())
SPECIAL = {TOK[k] for k in ["IM_START", "IM_END", "THINK", "ETHINK", "ASSISTANT", "USER"]}
def classes(meta):
    """0 = user-turn content, 1 = template / special, 2 = assistant-turn content.  meta rows: (set, prompt, pos, token) in prompt order"""
    cl = np.zeros(len(meta), dtype=int); state = {}
    for j, (s, i, p, tk) in enumerate(meta):
        key = (s, i)
        if p == 0: state[key] = 0                                  # number of </think> seen
        if tk in SPECIAL or (tk in (TOK["NL"], TOK["NLNL"]) and j > 0 and meta[j - 1][3] in SPECIAL): cl[j] = 1
        else: cl[j] = 2 if state[key] >= 1 and s == 2 else 0
        if tk == TOK["ETHINK"]: state[key] += 1
        if tk == TOK["IM_END"] and s == 2 and state[key] >= 1: state[key] = -99      # after the teacher-forced answer: trailing template
    return cl
def fit(l, tr_mask, ridge, multi):
    X, meta, _ = nat_xhat(l, "mlp"); g = gamma(l, "mlp"); cl = classes(meta); keep = np.array([m[2] > 0 for m in meta]) & tr_mask
    Xk = X[keep]; C = Xk.T @ Xk / len(Xk); C = C + ridge * np.trace(C) / D * np.eye(D)
    if multi:
        ms = [X[keep & (cl == c)].mean(0) for c in range(3)]
        A = np.stack(ms + [g * n for n in nulls] + [pos0_stream(l, "mlp")], 1); b = np.zeros(A.shape[1]); b[:3] = 1.0
        CiA = np.linalg.solve(C, A); G = A.T @ CiA
        return CiA @ np.linalg.solve(G + 1e-12 * np.trace(G) / len(G) * np.eye(len(G)), b)
    m = Xk.mean(0); w = np.linalg.solve(C, m)
    A = np.stack([g * n for n in nulls] + [pos0_stream(l, "mlp")], 1); CiA = np.linalg.solve(C, A)
    w = w - CiA @ np.linalg.solve(A.T @ CiA, A.T @ w); return w / (Xk @ w).mean()
for l in [0, 1, 5, 6, 9, 11, 13]:
    X, meta, _ = nat_xhat(l, "mlp"); cl = classes(meta); pr = np.array([m[1] for m in meta]); pos = np.array([m[2] for m in meta])
    if l == 0: print("class sizes:", [(int((cl == c).sum())) for c in range(3)])
    for multi in (False, True):
        for ridge in ([0.3, 3.0] if not multi else [0.05, 0.3, 3.0]):
            res = np.zeros(len(X))
            for fold in range(2):
                u = fit(l, pr % 2 != fold, ridge, multi); te = pr % 2 == fold; res[te] = X[te] @ u
            k = pos > 0
            line = f"L{l:2d} {'multi-class' if multi else 'pooled mean'} ridge {ridge}: held-out "
            for c, nm in enumerate(["user", "template", "assistant"]):
                r = res[k & (cl == c)]; mk = [m for m, kk, cc in zip(meta, k, cl) if kk and cc == c]; j = int(r.argmin())
                line += f"| {nm}: min {r.min():.3f} 1% {np.quantile(r, .01):.3f} med {np.median(r):.3f} max {r.max():.3f} ({t.decode([mk[j][3]])!r}) "
            print(line, flush=True)
