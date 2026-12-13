import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=4, suppress=True, linewidth=250)
D = 2048
def layer_grams(l):
    g1 = L(l, "input_layernorm.weight").double(); g2 = L(l, "post_attention_layernorm.weight").double()
    q = L(l, "self_attn.q_proj.weight").double(); k = L(l, "self_attn.k_proj.weight").double(); v = L(l, "self_attn.v_proj.weight").double()
    ga = L(l, "mlp.gate_proj.weight").double(); up = L(l, "mlp.up_proj.weight").double()
    Ga = (q.T @ q + k.T @ k + v.T @ v) * g1[:, None] * g1[None, :]
    Gm = (ga.T @ ga + up.T @ up) * g2[:, None] * g2[None, :]
    return Ga, Gm
tot = torch.zeros(D, D, dtype=torch.float64)
per = {}
for l in range(1, 10):
    Ga, Gm = layer_grams(l)
    per[l] = (Ga / torch.trace(Ga) * D, Gm / torch.trace(Gm) * D)     # normalised: average direction has value 1
    if 2 <= l <= 8:
        tot += per[l][0] + per[l][1]
    print("layer", l, "done", flush=True)
tot /= 14
ev, evec = torch.linalg.eigh(tot)
print("combined reader gram (layers 2-8, normalised): eig quantiles", np.quantile(ev.numpy(), [0, .001, .005, .01, .05, .5, .95, 1]))
print("bottom 24 eigenvalues:", ev[:24].numpy())
torch.save({"evals": ev, "evecs": evec[:, :64].clone()}, WORK / "reader_gram_bottom.pt")
# per-layer relative read strength of the bottom directions (1 = average direction)
for j in [0, 1, 2, 5, 10, 20]:
    d = evec[:, j]
    print(f"bottom dir {j}: per-layer (attn, mlp) relative read:", [(round(float(d @ per[l][0] @ d), 3), round(float(d @ per[l][1] @ d), 3)) for l in range(1, 10)], " max|coord| %.3f" % float(d.abs().max()))
