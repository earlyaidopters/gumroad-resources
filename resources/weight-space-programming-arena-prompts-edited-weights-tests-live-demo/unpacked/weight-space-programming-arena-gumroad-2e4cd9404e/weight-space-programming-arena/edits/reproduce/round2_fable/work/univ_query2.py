import sys, itertools
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids")
N = 24
SLOW = list(range(36, 64)) + list(range(100, 128))
t = tok()
for l in [1, 2, 3, 4, 5]:
    lw = layer_weights(l)
    Qs, Ks, meta, MX = [], [], [], []
    for i in range(N):
        T = int(sl[i]); x = torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
        sc, q, k, xh = attn_scores(x, lw)
        Qs.append(q[1:]); Ks.append(k[1:]); meta += [(i, p, int(tids[i, p])) for p in range(1, T)]
        MX.append(sc[:, 1:, :].amax(-1).T)            # (T-1, 16) natural max score per query
    Q = torch.cat(Qs); K = torch.cat(Ks); MX = torch.cat(MX)
    kn = lw["kn"]
    kfrac = ((K / kn) ** 2).mean(0) / 128
    okd = [d for d in SLOW if float(kfrac[:, d].max()) < 0.02 and abs(float(kn[d])) > 0.3]
    rows = []
    for h in range(16):
        qh = Q[:, h, :]
        m = qh.mean(0); s = qh.std(0)
        zs = (m.abs() / s)
        order = sorted(okd, key=lambda d: -float(zs[d]))[:8]
        best = None
        for r in (1, 2, 3):
            for sub in itertools.combinations(order, r):
                sub = list(sub)
                wv = (m[sub] * kn[sub]); u = wv / wv.norm()                 # key direction over these dims (unit); score per unit lambda = sum q~_d kn_d u_d
                sc = (qh[:, sub] * kn[sub]) @ u
                val = float(sc.min())
                if best is None or val > best[0]:
                    best = (val, sub, float(sc.mean()), float(sc.std()), float(torch.quantile(sc, 0.01)))
        natmax = float(MX[:, h].max()); natmed = float(MX[:, h].median())
        lam = (natmax + 8) / max(best[0], 1e-6)
        rows.append((lam * best[2] if best[0] > 0 else 1e9, h, best, natmax, natmed, lam))
    rows.sort()
    print(f"\n== layer {l}: best universal key per head (sorted by resulting mean score S after boosting so that min score = natural max + 8) ==")
    for S, h, best, natmax, natmed, lam in rows[:6]:
        print(f"  h{h:2d}: dims {best[1]} min/λ {best[0]:.2f} mean/λ {best[2]:.2f} std {best[3]:.2f} | natural max score {natmax:.1f} (median {natmed:.1f}) -> λ={lam:.1f}, mean S={S:.1f}")
