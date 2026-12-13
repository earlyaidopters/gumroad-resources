import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok(); NV = len(t)
E = W("model.embed_tokens.weight").double()
g1 = L(0, "input_layernorm.weight").double()
Wv = L(0, "self_attn.v_proj.weight").double().view(8, 128, 2048); Wo = L(0, "self_attn.o_proj.weight").double()
idx = torch.arange(0, 30000, 3)       # common-ish token range
Eh = g1 * E[idx] / E[idx].pow(2).mean(1, keepdim=True).sqrt()
print("L0 per-head OV output over common tokens (ids<30000): |mean vector|, rms spread around mean, spread/|mean|")
for h in range(16):
    out = (Eh @ Wv[h // 2].T) @ Wo[:, h * 128:(h + 1) * 128].T
    m = out.mean(0); sp = (out - m).norm(dim=1)
    print(f"h{h:2d}: |mean| {float(m.norm()):.3f}  spread rms {float(sp.pow(2).mean().sqrt()):.3f}  ratio {float(sp.pow(2).mean().sqrt()/m.norm()):.2f}")
