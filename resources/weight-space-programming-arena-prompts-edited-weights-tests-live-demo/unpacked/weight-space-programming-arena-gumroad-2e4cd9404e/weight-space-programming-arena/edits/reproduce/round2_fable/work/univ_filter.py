import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok()
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids"); ah = P1("attn_head_out")
E = W("model.embed_tokens.weight").double().numpy()
N = 24
def mid_streams(l, include0=True):
    O = L(l, "self_attn.o_proj.weight").double().numpy(); g2 = L(l, "post_attention_layernorm.weight").double().numpy()
    X, tk, pr, ps = [], [], [], []
    for i in range(N):
        T = int(sl[i])
        xin = E[np.asarray(tids[i, :T])] if l == 0 else np.asarray(resid[i, l - 1, :T], dtype=np.float64)
        h = xin + np.asarray(ah[i, l, :T], dtype=np.float64).reshape(T, 2048) @ O.T
        X.append(g2 * h / np.sqrt((h ** 2).mean(1, keepdims=True))); tk.append(np.asarray(tids[i, :T])); pr.append(np.full(T, i)); ps.append(np.arange(T))
    return np.concatenate(X), np.concatenate(tk), np.concatenate(pr), np.concatenate(ps)
for l in [0, 1, 4, 5]:
    X, tk, pr, ps = mid_streams(l)
    print(f"=== layer {l} mid: universal (bias) filter r_u with r_u.xhat ~ 1 ; cross-validated across prompts, several ridge levels ===")
    for ridge in [1e-2, 1e-1, 1.0]:
        res = []
        for split in range(4):
            tr = pr % 4 != split; te = ~tr
            C = X[tr].T @ X[tr] / tr.sum(); m = X[tr].mean(0)
            w = np.linalg.solve(C + ridge * np.trace(C) / 2048 * np.eye(2048), m)
            w = w / (X[tr] @ w).mean()
            res.append(X[te] @ w)
        r = np.concatenate(res)
        order = np.concatenate([np.where(pr % 4 == s)[0] for s in range(4)])
        lo = order[np.argsort(r)[:4]]
        print(f"  ridge {ridge:5.2f}: held-out response mean {r.mean():.3f} std {r.std():.3f} min {r.min():.3f} max {r.max():.3f} | 1% quantile {np.quantile(r, .01):.3f} | lowest tokens: {[(t.decode([int(tk[j])]), int(ps[j])) for j in lo]}")
    # plain mean-direction DC for comparison
    m = X.mean(0); mh = m / np.linalg.norm(m); d = X @ mh
    print(f"  mean-direction DC: mean {d.mean():.2f} std {d.std():.2f} min {d.min():.2f} max {d.max():.2f}  -> relative min/mean {d.min()/d.mean():.3f}")
