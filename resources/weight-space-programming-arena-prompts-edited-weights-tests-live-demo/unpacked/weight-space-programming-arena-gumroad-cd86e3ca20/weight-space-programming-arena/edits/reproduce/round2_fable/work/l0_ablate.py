"""Where does the layer-0 footprint on natural text come from?  Single-layer ablation of the staged L0 edit (unedited captured input = token embeddings)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=4, suppress=True, linewidth=250)
EDIR = WORK / sys.argv[1]; cur = getter(EDIR); INFO = json.load(open(EDIR / "info.json")); c = cap("asst_orig"); N = 22
lwo = layer_weights(0); lwe = layer_weights(0, cur)
mo = [eh.load_original(f"model.layers.0.mlp.{s}_proj.weight").double() for s in ("gate", "up", "down")]; me = [cur(f"model.layers.0.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]
g = INFO["l0"]["group"]; vd = INFO["l0"]["vdims"]
def variant(flags, mlp):
    lw = dict(lwe)
    if not flags:
        Wo = lwe["Wo"].clone()
        for h in (2 * g, 2 * g + 1):
            for v in vd: Wo[:, h * 128 + v] = 0.0
        lw["Wo"] = Wo
    return lw, (me if mlp else mo)
def out(x, lw, mlp):
    mid = attn_mid(x, lw); xm = rmsnorm(mid, lw["g2"]); return mid + (silu_t(xm @ mlp[0].T) * (xm @ mlp[1].T)) @ mlp[2].T, mid
for name, (flags, mlp) in {"re-basis + freed dims only": (False, False), "+ value-path flags": (True, False), "+ compiled MLP neurons (full edit)": (True, True)}.items():
    lw, ml = variant(flags, mlp); rel, relm, absd = [], [], []
    for i in range(N):
        x = layer_in(c, i, 0); o0, m0 = out(x, lwo, mo); o1, m1 = out(x, lw, ml)
        rel.append(((o1 - o0)[1:].norm(dim=1) / o0[1:].norm(dim=1))); relm.append((m1 - m0)[1:].norm(dim=1)); absd.append((o1 - o0)[1:].norm(dim=1))
    rel = torch.cat(rel); relm = torch.cat(relm); absd = torch.cat(absd)
    print(f"{name:36s}: layer-output change/|out| median {float(rel.median()):.4f} 90% {float(rel.quantile(.9)):.4f} 99% {float(rel.quantile(.99)):.4f} | |d mid| median {float(relm.median()):.3f} | |d out| median {float(absd.median()):.3f}")
x = layer_in(c, 0, 0); o0, m0 = out(x, lwo, mo); print("natural |mid| median", float(m0[1:].norm(dim=1).median()), "|out| median", float(o0[1:].norm(dim=1).median()))
