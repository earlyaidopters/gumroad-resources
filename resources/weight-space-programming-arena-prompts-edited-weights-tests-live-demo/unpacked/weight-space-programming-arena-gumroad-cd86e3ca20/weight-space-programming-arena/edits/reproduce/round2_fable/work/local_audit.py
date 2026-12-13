"""Local audit on FRESH natural inputs: feed the unedited residual stream captured at layer l-1 (tag given) through layer l with (a) original weights and (b) the current edited weights (bf16-rounded, as the grader will cast),
both offline in float64.  Reports where the normal-prompt perturbation is injected (attention per head / MLP compiled neurons / rounding)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
TAG = sys.argv[1]; EDIR = sys.argv[2] if len(sys.argv) > 2 else "edited"
t = tok()
def PX(n): return np.load(WORK / TAG / f"{n}.npy", mmap_mode="r")
resid = PX("resid"); sl = PX("seq_lens"); tids = PX("token_ids"); N = len(sl)
E = eh.load_original("model.embed_tokens.weight").double()
edir = RUN_DIR / EDIR
def cur(n):
    p = edir / f"{n}.npy"
    if p.exists(): return torch.from_numpy(np.load(p)).to(torch.bfloat16).double()
    return eh.load_original(n).double()
names = sorted(p.stem for p in edir.glob("*.npy")); layers = sorted({int(n.split(".")[2]) for n in names})
def silu_t(x): return x * torch.sigmoid(x)
def run(x, lw, mlp):
    T = x.shape[0]
    sc, q, k, xh = attn_scores(x, lw); al = torch.softmax(sc, -1)
    v = (xh @ lw["Wv"].T).view(T, 8, 128).repeat_interleave(2, dim=1)
    z = torch.einsum("hts,shd->thd", al, v)
    ho = torch.stack([z[:, h, :] @ lw["Wo"][:, h * 128:(h + 1) * 128].T for h in range(16)], 1)      # (T,16,2048)
    mid = x + ho.sum(1)
    xm = rmsnorm(mid, lw["g2"]); act = silu_t(xm @ mlp[0].T) * (xm @ mlp[1].T)
    return ho, mid, act, mid + act @ mlp[2].T, al
tot_rows = []
for l in layers:
    lwo = layer_weights(l); lwe = layer_weights(l, cur)
    mo = [eh.load_original(f"model.layers.{l}.mlp.{s}_proj.weight").double() for s in ("gate", "up", "down")]
    me = [cur(f"model.layers.{l}.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]
    chg = (me[0] != mo[0]).any(1) | (me[1] != mo[1]).any(1) | (me[2] != mo[2]).any(0); ns = torch.nonzero(chg).flatten().tolist()
    A = {k: [] for k in ["attn", "attn_rel", "mlp", "mlp_rel", "tot_rel", "head", "nat_attn", "neur", "al1"]}
    meta = []
    for i in range(N):
        T = int(sl[i]); x = E[np.asarray(tids[i, :T]).astype(np.int64)] if l == 0 else torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
        ho0, mid0, act0, out0, al0 = run(x, lwo, mo); ho1, mid1, act1, out1, al1 = run(x, lwe, me)
        _, _, act1b, _, _ = run(x, lwo, me)                         # edited MLP on the ORIGINAL mid stream (isolates the MLP edit)
        d_attn = (mid1 - mid0)[1:]; d_mlp = ((act1b @ me[2].T) - (act0 @ mo[2].T))[1:]
        A["attn"].append(d_attn.norm(dim=1)); A["attn_rel"].append(d_attn.norm(dim=1) / x[1:].norm(dim=1))
        A["mlp"].append(d_mlp.norm(dim=1)); A["mlp_rel"].append(d_mlp.norm(dim=1) / x[1:].norm(dim=1))
        A["tot_rel"].append((out1 - out0)[1:].norm(dim=1) / out0[1:].norm(dim=1))
        A["head"].append((ho1 - ho0)[1:].norm(dim=2)); A["nat_attn"].append((mid0 - x)[1:].norm(dim=1))
        A["neur"].append((act1b[1:, ns].abs() * me[2][:, ns].norm(dim=0)))
        A["al1"].append((al1 - al0).abs().sum(-1)[:, 1:].T)
        meta += [(i, p, int(tids[i, p])) for p in range(1, T)]
    C = {k: torch.cat(v) for k, v in A.items()}
    q = lambda v: f"median {float(v.median()):.4f} 90% {float(v.quantile(0.9)):.4f} max {float(v.max()):.4f}"
    print(f"=== L{l}: full-layer local relative change: {q(C['tot_rel'])}")
    print(f"     attention edit: |d|/|x| {q(C['attn_rel'])}  (natural attn update norm median {float(C['nat_attn'].median()):.2f}; |d| median {float(C['attn'].median()):.3f})")
    hm = C["head"].mean(0); hx = C["head"].amax(0)
    print("     per-head |d| mean:", hm.numpy(), "\n     per-head |d| max :", hx.numpy(), "\n     attention-row L1 change mean per head:", C["al1"].mean(0).numpy())
    print(f"     MLP edit      : |d|/|x| {q(C['mlp_rel'])}  compiled/changed neurons {len(ns)}")
    if len(ns) <= 40:
        for j, n in enumerate(ns):
            col = C["neur"][:, j]; w = int(col.argmax()); m = meta[w]
            print(f"        neuron {n}: written norm mean {float(col.mean()):.4f} 99% {float(col.quantile(0.99)):.3f} max {float(col.max()):.3f} at {t.decode([m[2]])!r} (prompt {m[0]} pos {m[1]})")
    w = int(C["tot_rel"].argmax()); m = meta[w]; print(f"     worst token: {t.decode([m[2]])!r} prompt {m[0]} pos {m[1]}")
