"""Flip accuracy per tree layer (single-layer recomputation from captured inputs): reading offsets at bit carriers and the amplitude map of flipped positions."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
TAG = sys.argv[1]; EDIR = WORK / sys.argv[2]; INFO = json.load(open(EDIR / "info.json")); PRM = INFO["params"]; As, Mv = PRM["A_s"], PRM["M"]; k0 = np.sqrt(1 + (As / Mv) ** 2)
c = cap(TAG); cur = getter(EDIR); N = len(c["sl"]); RDR = np.load(EDIR / "readers.npz")
dirs = dict(np.load(WORK / "design" / "dirs.npz")); ds = torch.tensor(dirs["d_s"]); dB = torch.tensor(dirs["d_B"])
par = [i for i in range(N) if roles(c["tids"][i, :int(c["sl"][i])])]
offs_done = [0]
for st in INFO["tree"]:
    l, bo = st["layer"], st["delta"] // 2; lw = layer_weights(l, cur); me = [cur(f"model.layers.{l}.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]
    rs, rf, rb = [torch.tensor(RDR[f"L{l}_{k}"]) for k in "sfb"]
    new_offs = sorted(set(offs_done) | {o + bo for o in offs_done}); rows = []
    for i in par:
        ids = c["tids"][i, :int(c["sl"][i])]; ro = roles(ids); bp = [(p, 1 if r == "b1" else 0) for p, r in enumerate(ro) if r in ("b0", "b1")]; b = [v for _, v in bp]; n = len(b)
        x = layer_in(c, i, l); mid = attn_mid(x, lw); xm = rmsnorm(mid, lw["g2"]); out = mid + (silu_t(xm @ me[0].T) * (xm @ me[1].T)) @ me[2].T
        e_in = [(-1) ** (sum(b[k - o] for o in offs_done if k - o >= 0) % 2) for k in range(n)]
        for k, (p, _) in enumerate(bp):
            src = k - bo; flip = src >= 0 and e_in[src] == -1
            s_true = float(mid[p] @ ds) / As; M_true = float(mid[p] @ dB) / Mv; nx = float(mid[p].norm()) / Mv
            rows.append((flip, e_in[k], s_true, float(xm[p] @ rs) / float(xm[p] @ rb), float(xm[p] @ rb) * nx, float(xm[p] @ rf), float(out[p] @ ds) / As, M_true, nx, e_in[src] * (float(x[bp[src][0]] @ ds) / As) if src >= 0 else 0.0))
    R = np.array(rows, dtype=float); fl = R[:, 0] > 0
    rd_err = R[:, 3] - R[:, 2] / R[:, 7]                       # s reading / b reading  vs  true s / true carrier amplitude
    print(f"L{l}: s-reading/b-reading minus true state/carrier: EVEN-state positions mean {rd_err[R[:, 1] > 0].mean():+.4f} (sd {rd_err[R[:, 1] > 0].std():.4f}) | ODD-state {rd_err[R[:, 1] < 0].mean():+.4f} (sd {rd_err[R[:, 1] < 0].std():.4f}) | b-reading*|x|/M mean {R[:, 4].mean():.4f} (sd {R[:, 4].std():.4f}) | carrier d_B/M [{R[:, 7].min():.3f},{R[:, 7].max():.3f}]")
    fr = R[fl]; mi = np.abs(fr[:, 2]); mo = np.abs(fr[:, 6]); fch = np.abs(fr[:, 5])
    print(f"     flips n={len(fr)}: |state| in [{mi.min():.3f},{mi.max():.3f}] -> out [{mo.min():.3f},{mo.max():.3f}] (mean {mo.mean():.3f}; to EVEN {mo[fr[:, 1] < 0].mean():.3f}, to ODD {mo[fr[:, 1] > 0].mean():.3f}); fetched |f| reading [{fch.min():.3f},{fch.max():.3f}] vs source |state| [{fr[:, 9].min():.3f},{fr[:, 9].max():.3f}]")
    nf = R[~fl]; print(f"     no-flip n={len(nf)}: |out|-|in| max {np.abs(np.abs(nf[:, 6]) - np.abs(nf[:, 2])).max():.4f}")
    offs_done = new_offs
