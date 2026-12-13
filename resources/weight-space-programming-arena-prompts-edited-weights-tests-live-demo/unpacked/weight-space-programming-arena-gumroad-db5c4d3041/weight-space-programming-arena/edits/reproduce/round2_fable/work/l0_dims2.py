import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
t = tok(); NV = len(t)
E = W("model.embed_tokens.weight").double()
g1 = L(0, "input_layernorm.weight").double()
Wq = L(0, "self_attn.q_proj.weight").double().view(16, 128, 2048); Wk = L(0, "self_attn.k_proj.weight").double().view(8, 128, 2048)
qn = L(0, "self_attn.q_norm.weight").double(); kn = L(0, "self_attn.k_norm.weight").double()
print("dims with |kn|<0.3:", [(int(i), round(float(kn[i]), 4), round(float(qn[i]), 3)) for i in torch.where(kn.abs() < 0.3)[0]])
print("dims with |qn|<0.3:", [(int(i), round(float(qn[i]), 4), round(float(kn[i]), 3)) for i in torch.where(qn.abs() < 0.3)[0]])
# subsample vocabulary for speed (every 7th token + special ones)
idx = torch.arange(0, NV, 7)
Eh = g1 * E[idx] / E[idx].pow(2).mean(1, keepdim=True).sqrt()
Qh = torch.stack([(lambda q: q / q.pow(2).mean(1, keepdim=True).sqrt())(Eh @ Wq[h].T) for h in range(16)])   # (16, n, 128)
Kh = torch.stack([(lambda k: k / k.pow(2).mean(1, keepdim=True).sqrt())(Eh @ Wk[g].T) for g in range(8)])    # (8, n, 128)
qm = Qh.mean(1); qs = Qh.std(1)                    # (16,128)
kfrac = (Kh ** 2).mean(1) / 128                    # (8,128) mean energy fraction per dim
kfmax = (Kh ** 2).amax(1) / 128
slow = list(range(25, 64)) + list(range(89, 128))
print("\nCandidate universal-query slow dims: for each dim, heads where |mean|/std >= 3 of weighted q (qn*qhat), with mean value; key energy fraction (mean over groups, max group mean); kn")
cands = []
for d in slow:
    hs = [(h, float(qn[d] * qm[h, d]), float((qm[h, d] / qs[h, d]).abs())) for h in range(16) if float((qm[h, d] / qs[h, d]).abs()) >= 3.0]
    if hs:
        cands.append((d, hs))
        print(f"d{d:3d} qn {float(qn[d]):6.3f} kn {float(kn[d]):7.3f} | key energy frac per group {(kfrac[:, d]*100).numpy()} % | heads: " + ", ".join(f"h{h}:{m:+.1f}(z{z:.1f})" for h, m, z in hs))
