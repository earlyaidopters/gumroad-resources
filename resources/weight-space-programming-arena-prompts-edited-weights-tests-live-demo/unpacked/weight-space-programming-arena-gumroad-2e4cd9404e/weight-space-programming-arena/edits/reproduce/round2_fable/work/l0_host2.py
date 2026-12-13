import sys, itertools
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=1, suppress=True, linewidth=250)
t = tok(); NV = len(t)
E = W("model.embed_tokens.weight").double()
g1 = L(0, "input_layernorm.weight").double()
Wq = L(0, "self_attn.q_proj.weight").double().view(16, 128, 2048); Wk = L(0, "self_attn.k_proj.weight").double().view(8, 128, 2048)
qn = L(0, "self_attn.q_norm.weight").double(); kn = L(0, "self_attn.k_norm.weight").double()
theta = 1e6 ** (-torch.arange(64, dtype=torch.float64) / 64)
idx = torch.arange(0, NV, 5)
Eh = g1 * E[idx] / E[idx].pow(2).mean(1, keepdim=True).sqrt()
Kfrac = torch.stack([(lambda k: (k ** 2) / (k ** 2).sum(1, keepdim=True))(Eh @ Wk[g].T).mean(0) for g in range(8)])
cand = [d for d in list(range(34, 64)) + list(range(98, 128)) if d not in (50, 114, 115) and float(Kfrac[:, d].max()) <= 0.015 and abs(float(kn[d])) > 0.3]
print("candidate dims:", cand)
print("key energy frac (max over groups, %) for candidates:", {d: round(100 * float(Kfrac[:, d].max()), 2) for d in cand})
names = ["D0", "D1", "ITY", "NLNL", "E", "OD", "VEN", "D", "IM_END", "COLON", "SP", "NL", "ASSISTANT", "THINK", "ETHINK", "IM_START", "PAR", "USER"]
ids = [TOK[n] for n in names]
Et = g1 * E[ids] / E[ids].pow(2).mean(1, keepdim=True).sqrt()
out = {}
for h in [6, 8, 11, 10, 2, 9, 0]:
    q = Eh @ Wq[h].T; qh = q / q.pow(2).mean(1, keepdim=True).sqrt()
    qt = Et @ Wq[h].T; qth = qt / qt.pow(2).mean(1, keepdim=True).sqrt()
    m = qh.mean(0); s = qh.std(0)
    c = (qn * kn * m)[cand]; n = (qn * kn * s)[cand]
    order = torch.argsort(c.abs() / n.abs().clamp_min(1e-9), descending=True)[:12]
    best = None
    for r in range(1, 6):
        for sub in itertools.combinations(order.tolist(), r):
            dims = [cand[i] for i in sub]
            w = (qn * kn * m)[dims]; u = w / w.norm()
            sc_named = (qn[dims] * kn[dims] * qth[:, dims]) @ u
            sc_all = (qn[dims] * kn[dims] * qh[:, dims]) @ u
            val = float(sc_named[:9].min())
            if best is None or val > best[0]:
                best = (val, dims, u, sc_named, sc_all)
    val, dims, u, sc_named, sc_all = best
    # partner-dim mixing check: natural weighted q in partner dims (rotation leaks q_partner*sin(theta*delta))
    partners = [d + 64 if d < 64 else d - 64 for d in dims]
    leak = [(d, p, float(theta[d % 64]), float((qn[p] * qh[:, p]).abs().mean())) for d, p in zip(dims, partners)]
    print(f"\nh{h} g{h//2}: dims {dims} u {np.round(u.numpy(), 2)} | named-token score per unit λ: {dict(zip(names, np.round(sc_named.numpy(), 1)))}")
    print(f"     vocab: mean {float(sc_all.mean()):.1f} std {float(sc_all.std()):.1f} min {float(sc_all.min()):.1f} q0.1% {float(torch.quantile(sc_all, 0.001)):.1f} | (dim, partner, theta, mean|q~partner|): {[(a, b, round(c, 5), round(e, 2)) for a, b, c, e in leak]}")
    out[h] = (dims, u)
torch.save(out, WORK / "l0_host_dims.pt")
