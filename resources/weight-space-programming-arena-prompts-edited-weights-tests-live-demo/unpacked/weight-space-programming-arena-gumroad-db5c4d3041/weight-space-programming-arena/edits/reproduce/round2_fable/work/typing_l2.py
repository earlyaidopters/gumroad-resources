import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok(); NV = len(t)
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids"); ah = P1("attn_head_out")
E = W("model.embed_tokens.weight").double().numpy()
N = 24
def mid_streams(l):
    O = L(l, "self_attn.o_proj.weight").double().numpy(); g2 = L(l, "post_attention_layernorm.weight").double().numpy()
    X, tk, pr, ps = [], [], [], []
    for i in range(N):
        T = int(sl[i])
        xin = E[np.asarray(tids[i, :T])] if l == 0 else np.asarray(resid[i, l - 1, :T], dtype=np.float64)
        h = xin + np.asarray(ah[i, l, :T], dtype=np.float64).reshape(T, 2048) @ O.T
        X.append(g2 * h / np.sqrt((h ** 2).mean(1, keepdims=True))); tk.append(np.asarray(tids[i, :T])); pr.append(np.full(T, i)); ps.append(np.arange(T))
    return np.concatenate(X), np.concatenate(tk), np.concatenate(pr), np.concatenate(ps), g2
classes = {"D0": 15, "D1": 16, "SP": 220, "NLNL": 271, "NL": 198, "COLON": 25}
for l in [0, 1, 2, 3]:
    X, tk, pr, ps, g2 = mid_streams(l)
    keep = ps > 0
    X, tk, pr, ps = X[keep], tk[keep], pr[keep], ps[keep]
    print(f"\n=== layer {l} mid-stream (MLP input), n={len(X)} ===")
    # (A) LDA with class means: cross-validated over prompts (even/odd)
    for split in [0, 1]:
        tr = pr % 2 == split; te = ~tr
        C = X[tr].T @ X[tr] / tr.sum(); C += 1e-2 * np.trace(C) / 2048 * np.eye(2048)
        means = {c: X[tr & (tk == tid)].mean(0) for c, tid in classes.items() if (tr & (tk == tid)).sum() > 0}
        names = list(means); M = np.stack([means[c] for c in names], 1)          # (2048, k)
        CiM = np.linalg.solve(C, M); F = CiM @ np.linalg.inv(M.T @ CiM)          # filters: F[:, j].mean_k = delta
        R = X[te] @ F
        line = f" split{split} LDA(class-mean LCMV): "
        for j, c in enumerate(names):
            tid = classes[c]; tg = R[tk[te] == tid, j]; ot = R[tk[te] != tid, j]
            line += f"{c}: tgt {tg.mean():.2f}±{tg.std():.2f} (min {tg.min():.2f}) oth max {ot.max():.2f} min {ot.min():.2f} | "
        print(line)
    # (B) pure embedding-direction LCMV (targets: gamma2*E_tok), natural covariance from train half
    for split in [0]:
        tr = pr % 2 == split; te = ~tr
        C = X[tr].T @ X[tr] / tr.sum(); C += 1e-2 * np.trace(C) / 2048 * np.eye(2048)
        names = list(classes); A = np.stack([g2 * E[classes[c]] for c in names], 1)
        CiA = np.linalg.solve(C, A); F = CiA @ np.linalg.inv(A.T @ CiA)
        R = X[te] @ F
        line = f" split{split} embedding-direction LCMV: "
        for j, c in enumerate(names):
            tid = classes[c]; tg = R[tk[te] == tid, j]; ot = R[tk[te] != tid, j]
            line += f"{c}: tgt {tg.mean():.3f}±{tg.std():.3f} oth rms {np.sqrt((ot**2).mean()):.3f} max {ot.max():.3f} min {ot.min():.3f} | "
        print(line)
