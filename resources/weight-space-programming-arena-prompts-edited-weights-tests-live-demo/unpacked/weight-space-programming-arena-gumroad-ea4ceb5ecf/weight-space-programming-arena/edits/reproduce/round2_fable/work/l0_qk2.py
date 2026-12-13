import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=1, suppress=True, linewidth=250)
E = W("model.embed_tokens.weight").double()
g1 = L(0, "input_layernorm.weight").double()
Wq = L(0, "self_attn.q_proj.weight").double(); Wk = L(0, "self_attn.k_proj.weight").double()
qn = L(0, "self_attn.q_norm.weight").double(); kn = L(0, "self_attn.k_norm.weight").double()
theta = 1e6 ** (-torch.arange(64, dtype=torch.float64) / 64)
def xhat(tid):
    e = E[tid]; return g1 * e / e.pow(2).mean().sqrt()
def qhat(tid, h):
    q = (Wq @ xhat(tid)).view(16, 128)[h]; return q / q.pow(2).mean().sqrt()
def knat(tid, g):
    return (Wk @ xhat(tid)).view(8, 128)[g]
def rot(v, ang):  # rotate pairs (i, i+64) by angle ang_i  (RoPE at position p uses ang = theta*p)
    v1, v2 = v[:64], v[64:]; c, s = torch.cos(ang), torch.sin(ang)
    return torch.cat([v1 * c - v2 * s, v2 * c + v1 * s])
def sc(q_w, k_w, delta):  # q_w,k_w are post-norm weighted vectors; delta = pos_q - pos_k
    return float((rot(q_w, theta * delta) @ k_w) / 128 ** 0.5)   # (R(d)q).k == q.R(-d)k
slow = torch.zeros(128, dtype=torch.bool); slow[25:64] = True; slow[89:] = True
wqk = qn * kn
trig = ["D0", "D1", "ITY", "IM_END", "E", "OD", "VEN", "D"]
def seq(bits):
    s = [TOK["IM_START"], TOK["USER"], TOK["NL"], TOK["PAR"], TOK["ITY"], TOK["COLON"]]
    for b in bits: s += [TOK["SP"], TOK["D1"] if b else TOK["D0"]]
    s += [TOK["IM_END"], TOK["NL"], TOK["IM_START"], TOK["ASSISTANT"], TOK["NL"], TOK["THINK"], TOK["NLNL"], TOK["ETHINK"], TOK["NLNL"]]
    return s
rng = np.random.default_rng(0)
print("head | equalised common-key score s_eq (all 8 trigger types) | D | worst-case margin over parity contexts: min over trigger queries of [score(PAR or ITY key) - max natural competitor], and PAR-vs-ITY score gap stats")
res = {}
for h in range(16):
    g = h // 2
    V = torch.stack([(wqk * qhat(TOK[nm], h)) * slow for nm in trig])     # (8,128) weighted natural queries (slow part)
    G = V @ V.T
    c = torch.linalg.solve(G + 1e-9 * torch.eye(8, dtype=torch.float64), torch.ones(8, dtype=torch.float64))
    kstar = (V.T @ c); kstar = kstar / kstar.norm()                     # unit vector in weighted space
    s_eq = float((V @ kstar).min()), float((V @ kstar).max())
    # k* lives in "weighted key" space: khat_d * kn_d * qn_d ... we need actual khat: weighted key k_w = kn*khat. score = q_w.k_w/sqrt(128), q_w=qn*qhat
    # choose khat ∝ (qn*kn*qhat-combination)/... : khat_d = 11.31 * u_d with u unit; score = sum qn kn qhat_d khat_d /11.31 = (wqk*qhat).u
    u = kstar                                                            # unit, supported on slow dims
    line = f"{h:4d} | s_eq {s_eq[0]:5.1f}..{s_eq[1]:5.1f} |"
    for D in [1.0, 2.0, 4.0]:
        worst = 1e9; gaps = []
        for n in [4, 9, 16, 20]:
            for rep in range(2):
                bits = rng.integers(0, 2, n); s = seq(bits) + [TOK["E"], TOK["VEN"]] if rep == 0 else seq(bits) + [TOK["OD"], TOK["D"]]
                # keys
                kws = []
                for p, tid in enumerate(s):
                    k = knat(tid, g)
                    if tid in (TOK["PAR"], TOK["ITY"]):
                        k = k + D * k.norm() * u                          # my additive matched key (dominance D)
                    kws.append(kn * k / k.pow(2).mean().sqrt())
                for p, tid in enumerate(s):
                    nm = [a for a in trig if TOK[a] == tid]
                    if not nm: continue
                    qw = qn * qhat(tid, h)
                    scs = np.array([sc(qw, kws[pk], p - pk) for pk in range(p + 1)])
                    sp, si = scs[3], scs[4]
                    if tid == TOK["ITY"]: comp = np.delete(scs, [3, 4]).max(); m = min(sp, si) - comp
                    else: comp = np.delete(scs, [3, 4]).max(); m = min(sp, si) - comp
                    worst = min(worst, m); gaps.append(sp - si)
        gaps = np.array(gaps)
        line += f"  D={D:.0f}: worst margin {worst:6.1f}, PAR-ITY gap [{gaps.min():5.1f},{gaps.max():5.1f}] |"
    print(line)
