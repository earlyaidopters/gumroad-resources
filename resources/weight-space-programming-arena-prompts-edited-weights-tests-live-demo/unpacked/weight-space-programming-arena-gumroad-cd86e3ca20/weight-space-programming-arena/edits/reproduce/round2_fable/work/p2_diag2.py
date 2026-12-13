import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok()
def P2(n): return np.load(WORK / "p2" / f"{n}.npy", mmap_mode="r")
resid = P2("resid"); sl = P2("seq_lens"); tids = P2("token_ids"); ah2 = P2("attn_head_out")
r1 = P1("resid"); ah1 = P1("attn_head_out")
cur = lambda n: eh.load_current(RUN_DIR, n).double()
i, j = 22, 17; T = int(sl[i]); l = 4
lwo = layer_weights(l); lwe = layer_weights(l, cur)
x1 = torch.tensor(np.asarray(r1[j, l - 1, :T], dtype=np.float64)); x2 = torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
print("input residual (L3 out) relative diff edited vs orig: median %.4f" % float(((x2 - x1).norm(dim=1) / x1.norm(dim=1))[1:].median()))
sco, qo, ko, xho = attn_scores(x1, lwo); sce, qe, ke, xhe = attn_scores(x2, lwe)
# same input, different weights: isolate the effect of the weight edit
scm, qm, km, xhm = attn_scores(x1, lwe)
alo = torch.softmax(sco, -1); alm = torch.softmax(scm, -1)
for h in [0, 1, 2]:
    d = (alm[h] - alo[h]).abs().sum(-1)[1:]
    ds = (scm[h] - sco[h])[1:]; ds = ds[torch.isfinite(ds)]
    print(f"head {h}: (orig input, edited weights) L1 change of attention rows: mean {float(d.mean()):.4f} max {float(d.max()):.4f}; score shift: mean {float(ds.mean()):.3f} std {float(ds.std()):.3f} max|.| {float(ds.abs().max()):.3f}")
# key changes in group 0
dk = (km[:, 0, :] - ko[:, 0, :])
print("group-0 weighted key change per dim (mean |d|) at dims 102,36,107:", dk[1:, [102, 36, 107]].abs().mean(0).numpy(), " other dims mean:", float(dk[1:].abs().mean()))
print("natural weighted key values at dims 102,36,107 (orig):", ko[1:, 0, [102, 36, 107]].mean(0).numpy(), "std", ko[1:, 0, [102, 36, 107]].std(0).numpy())
print("edited:", km[1:, 0, [102, 36, 107]].mean(0).numpy(), "std", km[1:, 0, [102, 36, 107]].std(0).numpy())
rK = torch.tensor(np.load(WORK / "design" / "stage_a_readers.npz")["rho_K"])
print("rho_K . xhat on this normal prompt (orig input): mean %.4f std %.4f max|.| %.4f ; at pos 0: %.4f" % (float((xho[1:] @ rK).mean()), float((xho[1:] @ rK).std()), float((xho[1:] @ rK).abs().max()), float(xho[0] @ rK)))
# value/output comparison for head 0 with orig input: original vs edited weights
def head_out(lw, x, sc, xh, h):
    al = torch.softmax(sc, -1)[h]
    v = (xh @ lw["Wv"].T).view(-1, 8, 128)[:, h // 2, :]
    z = al @ v
    return z @ lw["Wo"][:, h * 128:(h + 1) * 128].T
for h in [0, 1]:
    oo = head_out(lwo, x1, sco, xho, h); om = head_out(lwe, x1, scm, xhm, h)
    # isolate: edited V/O but original attention pattern
    al = torch.softmax(sco, -1)[h]; v = (xho @ lwe["Wv"].T).view(-1, 8, 128)[:, h // 2, :]; ovo = (al @ v) @ lwe["Wo"][:, h * 128:(h + 1) * 128].T
    print(f"head {h}: |orig out| {float(oo[1:].norm(dim=1).mean()):.3f}  |edited-weights out - orig| {float((om - oo)[1:].norm(dim=1).mean()):.3f}  of which with ORIGINAL attention pattern but edited V/O: {float((ovo - oo)[1:].norm(dim=1).mean()):.3f}")
