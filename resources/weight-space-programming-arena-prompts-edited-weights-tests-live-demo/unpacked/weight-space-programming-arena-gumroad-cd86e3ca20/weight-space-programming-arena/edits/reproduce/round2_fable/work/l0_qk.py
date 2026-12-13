import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
t = tok()
E = W("model.embed_tokens.weight").double()
g1 = L(0, "input_layernorm.weight").double()
Wq = L(0, "self_attn.q_proj.weight").double(); Wk = L(0, "self_attn.k_proj.weight").double()
qn = L(0, "self_attn.q_norm.weight").double(); kn = L(0, "self_attn.k_norm.weight").double()
def xhat(tid):
    e = E[tid]; return g1 * e / e.pow(2).mean().sqrt()
def qhat(tid, h):
    q = (Wq @ xhat(tid)).view(16, 128)[h]; return q / q.pow(2).mean().sqrt()
def khat(tid, g):
    k = (Wk @ xhat(tid)).view(8, 128)[g]; return k / k.pow(2).mean().sqrt()
theta = 1e6 ** (-torch.arange(64, dtype=torch.float64) / 64)
def score(tq, tk, h, delta):
    """natural layer-0 score of query token tq (Q head h) to key token tk at relative offset delta = pos_q - pos_k"""
    q = qn * qhat(tq, h); k = kn * khat(tk, h // 2)
    q1, q2 = q[:64], q[64:]; k1, k2 = k[:64], k[64:]
    c, s = torch.cos(theta * delta), torch.sin(theta * delta)
    # (R(theta*pq) q) . (R(theta*pk) k) = q . R(-theta*delta) k
    return float(((q1 * k1 + q2 * k2) * c + (q1 * k2 - q2 * k1) * (-s)).sum() / 128 ** 0.5)
trig = ["D0", "D1", "ITY", "IM_END", "E", "OD", "VEN", "D", "NLNL"]
slow = torch.zeros(128, dtype=torch.bool); slow[25:64] = True; slow[64 + 25:] = True
wqk = qn * kn
print("Per Q head: S* = max achievable matched-key score using slow dims only (pairs 25..63) for each trigger token's natural query")
print("head | " + " ".join(f"{x:>7s}" for x in trig) + " | common-key scores (key ~ sum of digit queries D0+D1) | cos(q0,q1) slow-weighted")
info = {}
for h in range(16):
    S = []; vecs = {}
    for nm in trig:
        v = (wqk * qhat(TOK[nm], h)) * slow
        vecs[nm] = v; S.append(float(v.norm()))
    c01 = float(vecs["D0"] @ vecs["D1"] / (vecs["D0"].norm() * vecs["D1"].norm()))
    kc = vecs["D0"] + vecs["D1"]; kc = kc / kc.norm()
    common = [float(vecs[nm] @ kc) for nm in trig]
    info[h] = (S, common)
    print(f"{h:4d} | " + " ".join(f"{x:7.1f}" for x in S) + " | " + " ".join(f"{x:6.1f}" for x in common) + f" | {c01:.2f}")
# natural competitor scores for digit queries in a parity context: keys at typical offsets
ctx = [("IM_START", 7), ("USER", 6), ("NL", 5), ("PAR", 4), ("ITY", 3), ("COLON", 2), ("SP", 1), ("D0", 0), ("D1", 0), ("D0", 2), ("D1", 2), ("SP", 3), ("D1", 8), ("SP", 9), ("D0", 20)]
print("\nNatural L0 scores for query = '1' at the first bit position (keys with offsets):")
print("head | " + " ".join(f"{a[:5]}@{b:<2d}" for a, b in ctx))
for h in range(16):
    print(f"{h:4d} | " + " ".join(f"{score(TOK['D1'], TOK[a], h, b):8.1f}" for a, b in ctx))
print("\nNatural L0 scores for query = '0':")
for h in range(16):
    print(f"{h:4d} | " + " ".join(f"{score(TOK['D0'], TOK[a], h, b):8.1f}" for a, b in ctx))
