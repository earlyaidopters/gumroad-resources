import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
t = tok(); NV = len(t)
E = W("model.embed_tokens.weight").double()
g1 = L(0, "input_layernorm.weight").double()
Wq = L(0, "self_attn.q_proj.weight").double().view(16, 128, 2048); Wk = L(0, "self_attn.k_proj.weight").double().view(8, 128, 2048)
qn = L(0, "self_attn.q_norm.weight").double(); kn = L(0, "self_attn.k_norm.weight").double()
print("qn[32], kn[32], qn[96], kn[96]:", float(qn[32]), float(kn[32]), float(qn[96]), float(kn[96]))
print("largest |qn|:", torch.topk(qn.abs(), 6)); print("largest |kn|:", torch.topk(kn.abs(), 6))
Eh = g1 * E[:NV] / E[:NV].pow(2).mean(1, keepdim=True).sqrt()
names = ["IM_START", "USER", "NL", "PAR", "ITY", "COLON", "SP", "D0", "D1", "IM_END", "ASSISTANT", "THINK", "NLNL", "ETHINK", "E", "VEN", "OD", "D", "EOT"]
ids = [TOK[n] for n in names]
print("\nweighted natural query component qn[32]*qhat[32] per head (rows) for tokens:", names)
for h in range(16):
    q = Eh[ids] @ Wq[h].T
    qh = q / q.pow(2).mean(1, keepdim=True).sqrt()
    print(f"h{h:2d}", (qn[32] * qh[:, 32]).numpy(), " | row norm of q_proj[h,32]: %.3f vs mean row norm %.3f" % (float(Wq[h, 32].norm()), float(Wq[h].norm(dim=1).mean())))
print("\nnatural key khat[32] (unit-rms normalised, before k_norm weight) per KV group for the same tokens; and energy fraction of dim 32 in the key")
for g in range(8):
    k = Eh[ids] @ Wk[g].T
    kh = k / k.pow(2).mean(1, keepdim=True).sqrt()
    print(f"g{g}", kh[:, 32].numpy(), " | k_proj[g,32] row norm %.3f vs mean %.3f" % (float(Wk[g, 32].norm()), float(Wk[g].norm(dim=1).mean())))
# vocabulary-wide stats of khat[32] per group and q~[32] per head
print("\nvocab-wide: khat[32] mean/std/min/max per group; frac of key energy in dim 32")
for g in range(8):
    k = Eh @ Wk[g].T; kh32 = k[:, 32] / k.pow(2).mean(1).sqrt()
    print(f"g{g}: mean {float(kh32.mean()):6.2f} std {float(kh32.std()):5.2f} min {float(kh32.min()):6.2f} max {float(kh32.max()):6.2f}  energy frac mean {float((kh32**2).mean()/128):.4f} max {float((kh32**2).max()/128):.4f}")
print("vocab-wide: qn[32]*qhat[32] per head: mean/std/min/max")
for h in range(16):
    q = Eh @ Wq[h].T; q32 = qn[32] * q[:, 32] / q.pow(2).mean(1).sqrt()
    print(f"h{h:2d}: mean {float(q32.mean()):6.2f} std {float(q32.std()):5.2f} min {float(q32.min()):6.2f} max {float(q32.max()):6.2f}")
