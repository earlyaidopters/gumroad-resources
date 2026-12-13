import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
E = W("model.embed_tokens.weight").double()
g1 = L(0, "input_layernorm.weight").double()
Wq = L(0, "self_attn.q_proj.weight").double(); Wk = L(0, "self_attn.k_proj.weight").double()
qn = L(0, "self_attn.q_norm.weight").double(); kn = L(0, "self_attn.k_norm.weight").double()
def xhat(tid):
    e = E[tid]; return g1 * e / e.pow(2).mean().sqrt()
def qhat_all(tid):
    q = (Wq @ xhat(tid)).view(16, 128); return q / q.pow(2).mean(1, keepdim=True).sqrt()
trig = ["D0", "D1", "ITY", "IM_END", "E", "OD", "VEN", "D"]
Q = torch.stack([qhat_all(TOK[nm]) for nm in trig])          # (8,16,128) unit-rms natural queries
slow_dims = list(range(25, 64)) + list(range(89, 128))
print("qn (q_norm weight) at slow dims min/max:", float(qn[slow_dims].min()), float(qn[slow_dims].max()))
# For a one-hot key in dim d with dominance (khat_d = 11.31), score = qn[d]*qhat[d] * (kn[d]*lam) ; report qn[d]*qhat_tau[d] (score per unit of effective key weight kn*lam... )
rows = []
for h in range(16):
    for d in slow_dims:
        v = (qn[d] * Q[:, h, d]).numpy()                       # weighted query component for the 8 trigger types
        if (v > 0).all() or (v < 0).all():
            rows.append((float(np.abs(v).min()), h, d, v * np.sign(v[0]), float(kn[d])))
rows.sort(key=lambda r: -r[0])
print("Top same-sign slow dims: min|qn*qhat| over 8 trigger types | head | dim | values for", trig, "| kn[d]")
for r in rows[:40]:
    print(f"{r[0]:6.2f} | h{r[1]:2d} | d{r[2]:3d} | {r[3]} | kn {r[4]:6.2f} | native one-hot score range {r[0]*abs(r[4]):.1f}..{np.abs(r[3]).max()*abs(r[4]):.1f}")
# also: all tokens statistics for these dims: what fraction of the whole vocabulary has positive weighted query in that dim (for info)
NV = len(tok())
Eh = g1 * E[:NV] / E[:NV].pow(2).mean(1, keepdim=True).sqrt()
for r in rows[:8]:
    h, d = r[1], r[2]
    qall = (Eh @ Wq.view(16, 128, 2048)[h].T)                   # (NV,128)
    qh = qall[:, d] / qall.pow(2).mean(1).sqrt() * qn[d]
    s = np.sign(float(qn[d] * Q[0, h, d]))
    print(f"h{h} d{d}: over vocab, signed weighted q component: mean {float((s*qh).mean()):.2f} std {float(qh.std()):.2f} frac>0 {float(((s*qh)>0).float().mean()):.3f}")
