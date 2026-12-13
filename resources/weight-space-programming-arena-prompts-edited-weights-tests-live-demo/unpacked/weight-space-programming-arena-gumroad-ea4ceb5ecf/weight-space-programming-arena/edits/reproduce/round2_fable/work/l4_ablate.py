"""Ablation of the L4 broadcast key edit on fresh natural prompts: which piece moves the host heads' attention?"""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import build_v4 as B
from build_v4 import *
TAG = "nn_orig"
def PX(n): return np.load(WORK / TAG / f"{n}.npy", mmap_mode="r")
resid = PX("resid"); sl = PX("seq_lens"); tids = PX("token_ids"); N = len(sl)
l, h0 = 4, PR["L4_head"]; g0 = h0 // 2; dims4, lam = PR["L4_dims"], PR["lam4"]
lw4 = layer_weights(l)
print("kn at dims4:", lw4["kn"][dims4].numpy(), "qn at dims4:", lw4["qn"][dims4].numpy())
print("|kn| sorted smallest 12:", np.sort(np.abs(lw4["kn"].numpy()))[:12], "argsort", np.argsort(np.abs(lw4["kn"].numpy()))[:12])
print("|qn| sorted smallest 12:", np.sort(np.abs(lw4["qn"].numpy()))[:12], "argsort", np.argsort(np.abs(lw4["qn"].numpy()))[:12])
Y4, meta4, nr4 = nat_streams(l, "attn"); g1_4 = gamma(l, "attn"); X4 = T_(Y4 * g1_4)
q = (X4 @ lw4["Wq"].T).view(-1, 16, 128)[:, h0, :]; q = lw4["qn"] * q / q.pow(2).mean(-1, keepdim=True).sqrt()
keep4 = torch.tensor([m[1] > 0 for m in meta4])
w = (q[keep4][:, dims4].mean(0) * lw4["kn"][dims4]); uk = w / w.norm()
K_nat = float((X4 @ lw4["Wk"].T).view(-1, 8, 128)[:, g0, :].norm(dim=1).median())
rho_K = R(l, "attn", "d_K"); rK = T_(rho_K)
p0i = [j for j, m in enumerate(meta4) if m[1] == 0][0]; x0 = X4[p0i]
k0 = (lw4["Wk"] @ x0).view(8, 128)[g0]
miss = float((1 - 1 / lam ** 2) * (k0[dims4] ** 2).sum()); b16 = float(k0[16]); e0 = np.sign(b16) * np.sqrt(b16 ** 2 + miss) - b16
Xn = (Y4 * g1_4); Cn = Xn[keep4.numpy()].T @ Xn[keep4.numpy()] / int(keep4.sum()); Cn = Cn + 0.05 * np.trace(Cn) / D * np.eye(D)
A = np.stack([Xn[p0i]] + [g1_4 * dirs[k] for k in ALLP], 1); b = np.zeros(A.shape[1]); b[0] = 1.0
CiA = np.linalg.solve(Cn, A); sigma = CiA @ np.linalg.solve(A.T @ CiA, b)
Ck = 3.0 * K_nat / 45.0
def variant(steps):
    kn = lw4["kn"].clone(); Wk = lw4["Wk"].clone()
    if 1 in steps:
        for d in dims4:
            kn[d] = kn[d] * lam
            for g in range(8): Wk[g * 128 + d, :] = Wk[g * 128 + d, :] / lam
    if 2 in steps: Wk[g0 * 128 + 16, :] = Wk[g0 * 128 + 16, :] + e0 * T_(sigma)
    rows = slice(g0 * 128, (g0 + 1) * 128)
    if 3 in steps: Wk[rows, :] = Wk[rows, :] - torch.outer(Wk[rows, :] @ (T_(g1_4) * P["d_K"]), rK)
    if 4 in steps:
        for j, d in enumerate(dims4): Wk[g0 * 128 + d, :] = Wk[g0 * 128 + d, :] + Ck * float(uk[j]) * rK
    lw = dict(lw4); lw.update(kn=kn, Wk=Wk); return lw
def rows_change(lw):
    out = []; fr = []; sk = []
    for i in range(N):
        T = int(sl[i]); x = torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
        sc0, _, k0_, _ = attn_scores(x, lw4); sc1, _, k1_, _ = attn_scores(x, lw)
        a0 = torch.softmax(sc0, -1); a1 = torch.softmax(sc1, -1)
        out.append((a1 - a0).abs().sum(-1)[:, 1:].T)
        sk.append(a0[:, 1:, 0].T)
    return torch.cat(out).mean(0).numpy(), torch.cat(sk).mean(0).numpy()
for steps in [(1,), (1, 2), (1, 2, 3), (1, 2, 3, 4), (3, 4), (4,), (3,), (2,)]:
    ch, sk = rows_change(variant(steps))
    print(f"steps {steps}: attention-row L1 change mean per head: {np.round(ch, 3)}")
print("natural mean attention to position 0 per head:", np.round(sk, 3))
# energy fraction of the boosted dims in the raw keys of the host group on fresh natural tokens, and reader noise
fr = []; rn = []; sg = []
for i in range(N):
    T = int(sl[i]); x = torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64)); xh = rmsnorm(x, lw4["g1"])
    k = (xh @ lw4["Wk"].T).view(T, 8, 128)
    fr.append(((k[:, :, dims4] ** 2).sum(-1) / (k ** 2).sum(-1))[1:]); rn.append((xh @ rK)[1:]); sg.append((xh @ T_(sigma))[1:])
fr = torch.cat(fr); rn = torch.cat(rn); sg = torch.cat(sg)
print("fresh tokens: energy fraction of boosted dims in raw keys per group: mean", fr.mean(0).numpy(), "max", fr.amax(0).numpy())
print(f"fresh tokens: d_K reader noise std {float(rn.std()):.3f} max |.| {float(rn.abs().max()):.3f} ; sink-detector response std {float(sg.std()):.4f} max {float(sg.abs().max()):.4f}; Ck {Ck:.3f} K_nat {K_nat:.2f} e0 {e0:.3f}")
