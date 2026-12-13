import sys, itertools
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids")
N = 24
SLOW = list(range(36, 64)) + list(range(100, 128))
for l in [1, 2, 3, 4]:
    lw = layer_weights(l)
    Qs, Ks, meta, SC = [], [], [], []
    for i in range(N):
        T = int(sl[i]); x = torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
        sc, q, k, xh = attn_scores(x, lw)
        Qs.append(q[1:]); Ks.append(k[1:]); meta += [(i, p, int(tids[i, p])) for p in range(1, T)]
        SC.append(sc)
    Q = torch.cat(Qs); K = torch.cat(Ks)                       # (n,16,128) weighted q ; (n,8,128) weighted k
    kn = lw["kn"]; qn = lw["qn"]
    khat = K / kn                                              # unit-rms keys
    kfrac = (khat ** 2).mean(0) / 128                          # (8,128) natural key energy fraction per dim
    isp = torch.tensor([m[0] < 8 for m in meta])               # parity-prompt tokens
    print(f"\n===== layer {l}: universal-query slow dims per head (|mean|/std >= 3.5 over all {len(meta)} tokens; requires same sign on every parity-prompt token) =====")
    for h in range(16):
        qh = Q[:, h, :]
        m = qh.mean(0); s = qh.std(0)
        cand = []
        for d in SLOW:
            z = float(m[d].abs() / s[d])
            if z >= 3.5 and float(kfrac[:, d].max()) < 0.02:
                mn_par = float((qh[isp, d] * torch.sign(m[d])).min())
                mn_all = float((qh[:, d] * torch.sign(m[d])).min())
                cand.append((d, float(m[d]), z, mn_par, mn_all, float(kn[d]), float(kfrac[:, d].max())))
        if cand:
            cand.sort(key=lambda c: -abs(c[1] * c[5]))
            # natural max score levels for this head (non-masked), to know what the key must beat
            mx = torch.cat([SC[i][h][1:].amax(-1) for i in range(N)])
            print(f" h{h:2d}: natural max-score per query: median {float(mx.median()):.1f} 95% {float(torch.quantile(mx, .95)):.1f} max {float(mx.max()):.1f} | dims (d, mean q~, z, min over parity toks, min over all, kn, max key-energy): " + "; ".join(f"d{c[0]} {c[1]:+.1f} z{c[2]:.1f} mp{c[3]:+.1f} ma{c[4]:+.1f} kn{c[5]:.2f} e{100*c[6]:.1f}%" for c in cand[:5]))
