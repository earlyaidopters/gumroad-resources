import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok(); NV = len(t)
E = W("model.embed_tokens.weight").double()
g1 = L(0, "input_layernorm.weight").double()
Eh = (g1 * E / E.pow(2).mean(1, keepdim=True).sqrt())
FORMAT = [TOK[k] for k in ["IM_START", "USER", "NL", "PAR", "ITY", "COLON", "SP", "D0", "D1", "IM_END", "ASSISTANT", "THINK", "NLNL", "ETHINK", "E", "VEN", "OD", "D", "EOT"]]
ids_all = torch.arange(Eh.shape[0], dtype=torch.float64)
def lcmv(target, nulls, wfun, eps=1e-4):
    w = wfun(ids_all); w[151643:151669] = w[:100].max()
    C = (Eh * w[:, None]).T @ Eh / w.sum()
    C = C + eps * torch.trace(C) / 2048 * torch.eye(2048, dtype=torch.float64)
    A = Eh[[target] + list(nulls)].T
    b = torch.zeros(A.shape[1], dtype=torch.float64); b[0] = 1.0
    CiA = torch.linalg.solve(C, A); G = A.T @ CiA
    G = G + 1e-9 * torch.trace(G) / G.shape[0] * torch.eye(G.shape[0], dtype=torch.float64)
    return CiA @ torch.linalg.solve(G, b)
tids = P1("token_ids"); sl = P1("seq_lens")
nt = torch.tensor(sorted(set(int(x) for i in range(8, 24) for x in tids[i, :int(sl[i])])))
schemes = {
    "uniform": lambda i: torch.ones_like(i),
    "w=1+30/(1+id/3000)": lambda i: 1 + 30 / (1 + i / 3000),
    "w=1+100/(1+id/3000)": lambda i: 1 + 100 / (1 + i / 3000),
    "w=1+300/(1+id/1500)": lambda i: 1 + 300 / (1 + i / 1500),
}
for name in ["PAR", "ITY"]:
    target = TOK[name]
    for sname, wf in schemes.items():
        for nconf in [40, 150]:
            base = [x for x in FORMAT if x != target]
            f0 = lcmv(target, base, wf); r0 = Eh @ f0; r0[target] = 0
            conf = torch.argsort(r0.abs(), descending=True)[:nconf].tolist()
            nulls = [x for x in dict.fromkeys(base + conf + list(range(15, 25))) if x != target]
            f = lcmv(target, nulls, wf); r = Eh @ f; rr = r.clone(); rr[target] = 0; real = rr[:NV]
            print(f"{name} {sname:22s} conf{nconf:3d}: |f| {float(f.norm()):.3f} vocab rms {float(real.pow(2).mean().sqrt()):.4f} max {float(real.abs().max()):.3f} | ids<3000 rms {float(real[:3000].pow(2).mean().sqrt()):.4f} max {float(real[:3000].abs().max()):.3f} | ids<20000 rms {float(real[:20000].pow(2).mean().sqrt()):.4f} max {float(real[:20000].abs().max()):.3f} | my normal toks rms {float(rr[nt].pow(2).mean().sqrt()):.4f} max {float(rr[nt].abs().max()):.3f}")
