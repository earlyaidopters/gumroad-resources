import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
resid = P1("resid"); sl = P1("seq_lens")
for l in [4]:
    lw = layer_weights(l)
    print(f"layer {l}: dims with |kn| < 0.02:", [(int(d), round(float(lw['kn'][d]), 4), round(float(lw['qn'][d]), 3)) for d in torch.where(lw["kn"].abs() < 0.02)[0]])
    print(f"layer {l}: dims with |qn| < 0.02:", [(int(d), round(float(lw['qn'][d]), 4), round(float(lw['kn'][d]), 3)) for d in torch.where(lw["qn"].abs() < 0.02)[0]])
    i = 9; T = int(sl[i]); x = torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
    sc, q, k, xh = attn_scores(x, lw)
    khat = k / lw["kn"]                       # (T, 8, 128) unit rms
    k0 = khat[0]
    for g in range(8):
        top = torch.topk(k0[g].abs(), 6)
        print(f"  group {g}: sink(pos0) khat top dims: {[(int(d), round(float(k0[g, d]), 2)) for d in top.indices]} | energy frac in dims 102,36,107: {((k0[g, [102, 36, 107]] ** 2) / 128).numpy()} | typical token energy frac there: {((khat[1:, g][:, [102, 36, 107]] ** 2).mean(0) / 128).numpy()}")
    print("  natural head-0 score to sink for queries:", sc[0, 1:8, 0].numpy(), " head-0 q~ at dims 102,36,107 (query 5):", q[5, 0, [102, 36, 107]].numpy(), "kn:", lw["kn"][[102, 36, 107]].numpy(), "qn:", lw["qn"][[102, 36, 107]].numpy())
    # contribution of each dim to the sink score for a typical query, head 0
    qq = q[5, 0]; kk = k[0, 0]
    pos = torch.tensor([5]); 
    contrib = (qq * kk) / 128 ** 0.5        # ignoring rotation (slow dims) - indicative
    top = torch.topk(contrib.abs(), 8)
    print("  head-0 query5 -> sink: top per-dim score contributions (no-rotation approx):", [(int(d), round(float(contrib[d]), 2)) for d in top.indices], " total approx", float(contrib.sum()), " actual", float(sc[0, 5, 0]))
