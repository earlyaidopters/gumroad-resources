"""Natural-side single-layer audit of a staged build: unedited captured layer input -> one layer with original vs edited (bf16-rounded) weights, float64 algebra.
Reports per layer: relative change of the layer output, attention-pattern change of the edited heads, and for every compiled neuron the largest gate pre-activation / written norm."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
EDIR = WORK / sys.argv[1]; TAGS = sys.argv[2].split(","); VERB = len(sys.argv) > 3
t = tok(); cur = getter(EDIR)
names = sorted(p.stem for p in EDIR.glob("*.npy")); layers = sorted({int(n.split(".")[2]) for n in names})
def run(x, lw, mlp):
    T = x.shape[0]
    sc, q, k, xh = attn_scores(x, lw); al = torch.softmax(sc, -1)
    v = (xh @ lw["Wv"].T).view(T, 8, 128).repeat_interleave(2, dim=1)
    z = torch.einsum("hts,shd->thd", al, v)
    ho = torch.stack([z[:, h, :] @ lw["Wo"][:, h * 128:(h + 1) * 128].T for h in range(16)], 1)
    mid = x + ho.sum(1); xm = rmsnorm(mid, lw["g2"]); G = xm @ mlp[0].T; act = silu_t(G) * (xm @ mlp[1].T)
    return ho, mid, act, mid + act @ mlp[2].T, al, G
for tag in TAGS:
    c = cap(tag); N = len(c["sl"])
    print(f"#################### dataset {tag} ({int(sum(c['sl'])) - N} tokens)")
    for l in layers:
        lwo = layer_weights(l); lwe = layer_weights(l, cur)
        mo = [eh.load_original(f"model.layers.{l}.mlp.{s}_proj.weight").double() for s in ("gate", "up", "down")]
        me = [cur(f"model.layers.{l}.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]
        chg = (me[0] != mo[0]).any(1) | (me[1] != mo[1]).any(1) | (me[2] != mo[2]).any(0); ns = torch.nonzero(chg).flatten().tolist()
        eh_ = [h for h in range(16) if not torch.equal(lwo["Wo"][:, h * 128:(h + 1) * 128], lwe["Wo"][:, h * 128:(h + 1) * 128]) or not torch.equal(lwo["Wq"][h * 128:(h + 1) * 128], lwe["Wq"][h * 128:(h + 1) * 128])]
        A = {k: [] for k in ["attn_rel", "mlp_rel", "tot_rel", "head", "neur", "gate", "al1", "nat_head"]}; meta = []
        for i in range(N):
            x = layer_in(c, i, l); T = x.shape[0]
            ho0, mid0, act0, out0, al0, G0 = run(x, lwo, mo); ho1, mid1, act1, out1, al1, G1 = run(x, lwe, me)
            xo = out0[1:].norm(dim=1)
            A["attn_rel"].append((mid1 - mid0)[1:].norm(dim=1) / xo)
            A["mlp_rel"].append(((act1 @ me[2].T) - (act0 @ mo[2].T))[1:].norm(dim=1) / xo)
            A["tot_rel"].append((out1 - out0)[1:].norm(dim=1) / xo)
            A["head"].append((ho1 - ho0)[1:].norm(dim=2)); A["nat_head"].append(ho0[1:].norm(dim=2))
            A["neur"].append(act1[1:, ns].abs() * me[2][:, ns].norm(dim=0)); A["gate"].append(G1[1:, ns])
            A["al1"].append((al1 - al0).abs().sum(-1)[:, 1:].T)
            meta += [(i, p, int(c["tids"][i, p])) for p in range(1, T)]
        C = {k: torch.cat(v) for k, v in A.items()}
        q = lambda v: f"med {float(v.median()):.4f} 90% {float(v.quantile(0.9)):.4f} 99% {float(v.quantile(0.99)):.4f} max {float(v.max()):.4f}"
        w = int(C["tot_rel"].argmax()); m = meta[w]
        print(f"L{l:2d}: layer-output change/|out|: {q(C['tot_rel'])} (worst {t.decode([m[2]])!r}) | attn part {q(C['attn_rel'])} | mlp part {q(C['mlp_rel'])}")
        for h in eh_:
            print(f"      head {h:2d}: |d out| mean {float(C['head'][:, h].mean()):.3f} max {float(C['head'][:, h].max()):.3f} (natural |out| mean {float(C['nat_head'][:, h].mean()):.2f}); attention-row L1 change mean {float(C['al1'][:, h].mean()):.4f} max {float(C['al1'][:, h].max()):.3f}")
        gm = C["gate"].amax(0); wn = C["neur"].amax(0)
        if len(ns) <= 16:
            print("      neurons " + " ".join(f"[{n}: gate max {float(gm[j]):.1f}, written max {float(wn[j]):.3f}]" for j, n in enumerate(ns)))
            if VERB:
                for j, n in enumerate(ns):
                    k = int(C["gate"][:, j].argmax()); mm = meta[k]; print(f"         {n}: worst gate at {t.decode([mm[2]])!r} (prompt {mm[0]} pos {mm[1]})")
