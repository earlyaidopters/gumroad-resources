"""Gate pre-activations of every compiled neuron on NATURAL text in a real edited run (captured residuals of the edited model; each layer recomputed on its own from its captured input)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
TAG = sys.argv[1]; EDIR = WORK / sys.argv[2]; c = cap(TAG); cur = getter(EDIR); t = tok(); N = len(c["sl"])
names = sorted(p.stem for p in EDIR.glob("*.npy")); layers = sorted({int(n.split(".")[2]) for n in names})
nat = [i for i in range(N) if not roles(c["tids"][i, :int(c["sl"][i])])]; print(f"{len(nat)} natural prompts, {sum(int(c['sl'][i]) - 1 for i in nat)} tokens (real edited run {TAG})")
for l in layers:
    lwe = layer_weights(l, cur); mo = [eh.load_original(f"model.layers.{l}.mlp.{s}_proj.weight").double() for s in ("gate", "up", "down")]; me = [cur(f"model.layers.{l}.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]
    chg = (me[0] != mo[0]).any(1) | (me[1] != mo[1]).any(1) | (me[2] != mo[2]).any(0); ns = torch.nonzero(chg).flatten().tolist()
    G, W, meta = [], [], []
    for i in nat:
        x = layer_in(c, i, l); mid = attn_mid(x, lwe); xm = rmsnorm(mid, lwe["g2"]); g = xm @ me[0][ns].T; u = xm @ me[1][ns].T
        G.append(g[1:]); W.append((silu_t(g) * u).abs()[1:] * me[2][:, ns].norm(dim=0)); meta += [(i, p, int(c["tids"][i, p])) for p in range(1, x.shape[0])]
    G = torch.cat(G); W = torch.cat(W); gm = G.amax(0); k = int(gm.argmax()); j = int(G[:, k].argmax()); m = meta[j]
    hard = l not in (0, 4)
    print(f"L{l:2d}: {len(ns)} compiled neurons | max gate over neurons and tokens {float(gm.max()):9.1f} (at {t.decode([m[2]])!r}, prompt {m[0]} pos {m[1]}) | gate 99.9% {float(G.quantile(0.999)):9.1f} | max written norm by one neuron {float(W.max()):.3f}" + ("" if hard else "   (soft pairs / true-token flags: individual outputs cancel in pairs)"))
