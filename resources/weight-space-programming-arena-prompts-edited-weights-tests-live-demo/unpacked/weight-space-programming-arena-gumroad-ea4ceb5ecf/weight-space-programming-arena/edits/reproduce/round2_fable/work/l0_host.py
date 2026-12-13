import sys, itertools
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=1, suppress=True, linewidth=250)
t = tok(); NV = len(t)
E = W("model.embed_tokens.weight").double()
g1 = L(0, "input_layernorm.weight").double()
Wq = L(0, "self_attn.q_proj.weight").double().view(16, 128, 2048); Wk = L(0, "self_attn.k_proj.weight").double().view(8, 128, 2048)
qn = L(0, "self_attn.q_norm.weight").double(); kn = L(0, "self_attn.k_norm.weight").double()
idx = torch.arange(0, NV, 5)
Eh = g1 * E[idx] / E[idx].pow(2).mean(1, keepdim=True).sqrt()
Kfrac = torch.stack([(lambda k: (k ** 2) / (k ** 2).sum(1, keepdim=True))(Eh @ Wk[g].T).mean(0) for g in range(8)])   # (8,128) mean energy fraction
slow = [d for d in list(range(25, 64)) + list(range(89, 128))]
ok = [d for d in slow if float(Kfrac[:, d].max()) <= 0.015 and abs(float(kn[d])) > 0.3]
print("benign boostable slow dims (max group key-energy frac <=1.5%):", len(ok))
names = ["D0", "D1", "ITY", "NLNL", "E", "OD", "VEN", "D", "IM_END", "COLON", "SP", "NL", "ASSISTANT", "THINK", "ETHINK", "IM_START", "PAR", "USER"]
ids = [TOK[n] for n in names]
Et = g1 * E[ids] / E[ids].pow(2).mean(1, keepdim=True).sqrt()
ntrig = 8      # first 8 names are the trigger types
res = []
for h in range(16):
    q = Eh @ Wq[h].T; qh = q / q.pow(2).mean(1, keepdim=True).sqrt()          # vocab sample
    qt = Et @ Wq[h].T; qth = qt / qt.pow(2).mean(1, keepdim=True).sqrt()       # named tokens
    m = qh.mean(0); s = qh.std(0)
    # per-dim universal contribution per unit boost: c_d = qn*kn*mean_q ; noise n_d = qn*kn*std_q
    c = (qn * kn * m)[ok]; n = (qn * kn * s)[ok]
    order = torch.argsort(c.abs() / n.abs().clamp_min(1e-9), descending=True)[:10]
    best = None
    for r in range(1, 5):
        for sub in itertools.combinations(order.tolist(), r):
            dims = [ok[i] for i in sub]
            w = (qn * kn * m)[dims]; u = w / w.norm()                           # matched key direction (unit) over these dims
            sc_tr = (qn[dims] * kn[dims] * qth[:ntrig][:, dims]) @ u            # score per unit lambda for trigger tokens (khat = 11.31*u -> score = sum qn kn qhat u)
            sc_all = (qn[dims] * kn[dims] * qh[:, dims]) @ u
            val = float(sc_tr.min())
            if best is None or val > best[0]:
                best = (val, dims, sc_tr.numpy(), float(sc_all.mean()), float(sc_all.std()), float(torch.quantile(sc_all, 0.001)), (qn[dims] * kn[dims] * qth[:, dims]) @ u)
    res.append((best[0], h, best))
    print(f"h{h:2d} g{h//2}: best dims {best[1]}  trigger scores/λ {best[2]}  vocab mean {best[3]:.1f} std {best[4]:.1f} q0.1% {best[5]:.1f}")
    print("       all named tokens:", dict(zip(names, np.round(best[6].numpy(), 1))))
