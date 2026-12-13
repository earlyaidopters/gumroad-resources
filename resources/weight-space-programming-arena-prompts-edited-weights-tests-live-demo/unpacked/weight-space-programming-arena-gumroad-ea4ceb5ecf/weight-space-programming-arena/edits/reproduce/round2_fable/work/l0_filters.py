"""Layer-0 exact token filters on the layer-0 attention input  e_hat = gamma1 * E / rms(E)  (pure embedding math)."""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok(); NV = len(t)
E = W("model.embed_tokens.weight").double()
g1 = L(0, "input_layernorm.weight").double()
Eh = (g1 * E / E.pow(2).mean(1, keepdim=True).sqrt())            # all 151936 rows (incl. unused)
FORMAT = [TOK[k] for k in ["IM_START", "USER", "NL", "PAR", "ITY", "COLON", "SP", "D0", "D1", "IM_END", "ASSISTANT", "THINK", "NLNL", "ETHINK", "E", "VEN", "OD", "D", "EOT"]]
def lcmv(target, nulls, wcommon=20.0, ncommon=6000, eps=1e-4):
    w = torch.ones(Eh.shape[0], dtype=torch.float64); w[:ncommon] = wcommon; w[151643:151669] = wcommon
    C = (Eh * w[:, None]).T @ Eh / w.sum()
    C = C + eps * torch.trace(C) / 2048 * torch.eye(2048, dtype=torch.float64)
    A = Eh[[target] + list(nulls)].T
    b = torch.zeros(A.shape[1], dtype=torch.float64); b[0] = 1.0
    CiA = torch.linalg.solve(C, A)
    G = A.T @ CiA
    G = G + 1e-9 * torch.trace(G) / G.shape[0] * torch.eye(G.shape[0], dtype=torch.float64)
    return CiA @ torch.linalg.solve(G, b)
def build(target, n_conf=300, n_hard_common=700):
    # step 1: plain filter with format nulls -> find confusable tokens
    base_nulls = [x for x in FORMAT if x != target]
    f0 = lcmv(target, base_nulls)
    r0 = Eh @ f0; r0[target] = 0
    conf = torch.argsort(r0.abs(), descending=True)[:n_conf].tolist()
    nulls = [x for x in dict.fromkeys(base_nulls + conf + [i for i in range(n_hard_common)]) if x != target]
    f = lcmv(target, nulls)
    return f, nulls
if __name__ == "__main__":
    tids = P1("token_ids"); sl = P1("seq_lens")
    normal_tokens = sorted(set(int(x) for i in range(8, 24) for x in tids[i, :int(sl[i])]))
    out = {}
    for name in ["PAR", "ITY"]:
        f, nulls = build(TOK[name])
        r = Eh @ f
        rr = r.clone(); rr[TOK[name]] = 0
        real = rr[:NV]
        print(f"{name}: target {float(r[TOK[name]]):.4f}  |f| {float(f.norm()):.3f}  nulls {len(nulls)}  max|null resp| {float(r[nulls].abs().max()):.2e}")
        print(f"   all vocab: rms {float(real.pow(2).mean().sqrt()):.4f} max {float(real.max()):.3f} min {float(real.min()):.3f} | ids<6000: rms {float(real[:6000].pow(2).mean().sqrt()):.4f} max|.| {float(real[:6000].abs().max()):.3f} | ids<30000: rms {float(real[:30000].pow(2).mean().sqrt()):.4f} max|.| {float(real[:30000].abs().max()):.3f}")
        nt = torch.tensor(normal_tokens)
        print(f"   tokens of my 16 normal prompts (n={len(nt)}): rms {float(rr[nt].pow(2).mean().sqrt()):.4f} max|.| {float(rr[nt].abs().max()):.3f}  worst: {[(t.decode([int(nt[i])]), round(float(rr[nt[i]]), 3)) for i in torch.argsort(rr[nt].abs(), descending=True)[:8]]}")
        worst = torch.argsort(real.abs(), descending=True)[:10]
        print("   worst vocab:", [(int(i), t.decode([int(i)]), round(float(real[i]), 3)) for i in worst])
        # bf16 rounding effect on nulls
        fb = f.to(torch.bfloat16).double(); rb = Eh @ fb
        print(f"   after bf16 rounding of the bare filter: target {float(rb[TOK[name]]):.4f} max|null resp| {float(rb[nulls].abs().max()):.2e}")
        out[name] = f
    torch.save(out, WORK / "design" / "l0_filters.pt")
