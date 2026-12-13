"""Read gain of residual directions over ALL layers (weights only): G_read = sum_l g_l (Wq'Wq + Wk'Wk + Wv'Wv) g_l + g2_l (Wgate'Wgate + Wup'Wup) g2_l, each matrix normalised so that an average direction has gain 1."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp5 import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
f = WORK / "read_gram.npz"
if not f.exists():
    out = {}
    for l in range(28):
        g1 = L(l, "input_layernorm.weight").double(); g2 = L(l, "post_attention_layernorm.weight").double()
        Ga = torch.zeros(D, D, dtype=torch.float64); Gm = torch.zeros(D, D, dtype=torch.float64)
        for nm in ["q_proj", "k_proj", "v_proj"]:
            Wm = L(l, f"self_attn.{nm}.weight").double() * g1[None, :]; G = Wm.T @ Wm; Ga += G / torch.trace(G) * D
        for nm in ["gate_proj", "up_proj"]:
            Wm = L(l, f"mlp.{nm}.weight").double() * g2[None, :]; G = Wm.T @ Wm; Gm += G / torch.trace(G) * D
        out[f"a{l}"] = (Ga / 3).numpy().astype(np.float32); out[f"m{l}"] = (Gm / 2).numpy().astype(np.float32); print("layer", l, flush=True)
    np.savez(f, **out)
z = np.load(f)
Gall = sum(z[f"a{l}"].astype(np.float64) + z[f"m{l}"].astype(np.float64) for l in range(28)) / 56
Gpost = sum(z[f"a{l}"].astype(np.float64) + z[f"m{l}"].astype(np.float64) for l in range(1, 28)) / 54
ev = np.linalg.eigvalsh(Gall); print("read gram (all layers) eigenvalue quantiles (average direction = 1):", np.quantile(ev, [0, .01, .05, .1, .25, .5, .75, .9, .99, 1]))
dirs = dict(np.load(DES / "dirs.npz"))
C = np.load(WORK / "pooled_cov_all.npy")
print("current private directions: read gain (1 = average) | pooled natural std")
for n, d in dirs.items(): print(f"   {n:6s} read {d @ Gall @ d:.3f}  (layers 1..27: {d @ Gpost @ d:.3f})  natural std {np.sqrt(d @ C @ d):.3f}")
# candidate low-read + quiet directions, orthogonal to the existing private + output directions
out = torch.load(DES / "outdirs.pt"); U = np.stack([out[k].numpy() for k in out], 1); Pm = np.stack(list(dirs.values()), 1)
B = np.linalg.qr(np.concatenate([U, Pm], 1))[0]
for mu in [0.0, 0.5, 2.0]:
    M = Gpost + mu * C; M = M - B @ (B.T @ M); M = M - (M @ B) @ B.T
    e, v = np.linalg.eigh(M + 1e3 * B @ B.T); cand = v[:, :8]
    print(f"mu={mu}: bottom-8 candidates: read gain {np.einsum('ik,ij,jk->k', cand, Gpost, cand)} | natural std {np.sqrt(np.einsum('ik,ij,jk->k', cand, C, cand))} | max|coord| {np.abs(cand).max(0)}")
    if mu == 0.5: np.save(DES / "lowread_all_basis.npy", v[:, :16])
