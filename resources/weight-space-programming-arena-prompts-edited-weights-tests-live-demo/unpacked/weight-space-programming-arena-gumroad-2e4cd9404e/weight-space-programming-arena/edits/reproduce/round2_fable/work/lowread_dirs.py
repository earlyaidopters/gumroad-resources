import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
np.set_printoptions(precision=4, suppress=True, linewidth=250)
def layer_gram(l, which=("attn", "mlp")):
    G = torch.zeros(D, D, dtype=torch.float64)
    if "attn" in which:
        g1 = L(l, "input_layernorm.weight").double()
        for nm in ["q_proj", "k_proj", "v_proj"]:
            Wm = L(l, f"self_attn.{nm}.weight").double(); G += (Wm.T @ Wm) * g1[:, None] * g1[None, :]
    if "mlp" in which:
        g2 = L(l, "post_attention_layernorm.weight").double()
        for nm in ["gate_proj", "up_proj"]:
            Wm = L(l, f"mlp.{nm}.weight").double(); G += (Wm.T @ Wm) * g2[:, None] * g2[None, :]
    return G
def norm_gram(l, which):
    G = layer_gram(l, which); return (G / torch.trace(G) * D).numpy()       # 1 = average direction
grams = {}
for l in range(1, 5):
    for w in ("attn", "mlp"):
        grams[(l, w)] = norm_gram(l, (w,)); print("gram", l, w, flush=True)
Gread = sum(grams[(l, w)] for l in range(1, 5) for w in ("attn", "mlp") if not (l == 4 and w == "mlp")) / 7     # readers between the L0 write and the L4-mid read
C = np.load(WORK / "pooled_cov.npy")                                     # natural covariance of unit-rms streams (pooled sites, average direction = 1)
Y4, meta4, _ = nat_streams(4, "mlp"); C4 = Y4.T @ Y4 / len(Y4)
out = torch.load(DES / "outdirs.pt"); U = np.stack([out[k].numpy() for k in out], 1)
priv = dict(np.load(DES / "dirs.npz")); Pm = np.stack(list(priv.values()), 1)
Bproj = np.linalg.qr(np.concatenate([U, Pm], 1))[0]
for mu in [0.3, 1.0, 3.0]:
    M = Gread + mu * (C + C4) / 2
    M = M - Bproj @ (Bproj.T @ M); M = M - (M @ Bproj) @ Bproj.T               # restrict to the complement of existing dirs
    ev, evec = np.linalg.eigh(M + 1e3 * Bproj @ Bproj.T)
    cand = evec[:, :6]
    rd = np.einsum("ik,ij,jk->k", cand, Gread, cand); nv = np.sqrt(np.einsum("ik,ij,jk->k", cand, C4, cand)); nvp = np.sqrt(np.einsum("ik,ij,jk->k", cand, C, cand))
    print(f"mu={mu}: bottom-6 directions: relative natural read (1=avg) {rd} | natural std at L4 mid {nv} | pooled natural std {nvp} | max|coord| {np.abs(cand).max(0)}")
    per = [[float(cand[:, 0] @ grams[(l, w)] @ cand[:, 0]) for w in ("attn", "mlp")] for l in range(1, 5)]
    print("      dir0 per-layer (attn, mlp) relative read:", np.array(per).round(3).tolist())
    if mu == 1.0: np.save(DES / "lowread_basis.npy", evec[:, :12])
# reference: the current p_E direction
d = priv["p_E"]; print("current p_E: relative read", float(d @ Gread @ d), "natural std L4 mid", float(np.sqrt(d @ C4 @ d)))
