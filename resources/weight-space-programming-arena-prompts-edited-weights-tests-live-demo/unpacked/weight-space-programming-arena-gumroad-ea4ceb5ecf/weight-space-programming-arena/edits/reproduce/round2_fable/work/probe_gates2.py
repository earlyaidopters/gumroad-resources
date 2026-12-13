import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
TAG = sys.argv[1]; EDIR = RUN_DIR / (sys.argv[2] if len(sys.argv) > 2 else "edited"); LAYERS = [int(v) for v in sys.argv[3].split(",")] if len(sys.argv) > 3 else None
c = cap(TAG); cur = getter(EDIR); t = tok(); N = len(c["sl"])
names = sorted(p.stem for p in EDIR.glob("*.npy")); layers = sorted({int(n.split(".")[2]) for n in names})
MERGE = {"im_end": "tail", "nl2": "tail", "im_start2": "tail", "assistant": "tail", "nl3": "tail", "think": "tail", "ethink": "tail", "bos": "pre", "user": "pre", "nl": "pre", "PAR": "pre", "colon": "colon"}
for l in (LAYERS or layers):
    lwe = layer_weights(l, cur)
    mo = [eh.load_original(f"model.layers.{l}.mlp.{s}_proj.weight").double() for s in ("gate", "up", "down")]
    me = [cur(f"model.layers.{l}.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]
    chg = (me[0] != mo[0]).any(1) | (me[1] != mo[1]).any(1) | (me[2] != mo[2]).any(0); ns = torch.nonzero(chg).flatten().tolist()
    if not ns: continue
    rows = []
    for i in range(N):
        x = layer_in(c, i, l); T = x.shape[0]; mid = attn_mid(x, lwe); xm = rmsnorm(mid, lwe["g2"])
        G = xm @ me[0][ns].T; U = xm @ me[1][ns].T
        ro = roles(c["tids"][i, :T])
        for p in range(1, T):
            r = ro[p] if ro else "nat"; r = MERGE.get(r, r)
            rows.append((i, p, int(c["tids"][i, p]), r, G[p].numpy(), U[p].numpy(), float(mid[p].norm())))
    dn = me[2][:, ns].norm(dim=0).numpy()
    rl = sorted({r[3] for r in rows}, key=lambda s: (s != "nat", s))
    print(f"================ L{l}: |mid| by role: " + ", ".join(f"{role} {np.median([r[6] for r in rows if r[3] == role]):.0f}" for role in rl))
    for j, n in enumerate(ns):
        print(f"  neuron {n} |down| {dn[j]:.1f}")
        for role in rl:
            sub = [r for r in rows if r[3] == role]; G = np.array([r[4][j] for r in sub]); U = np.array([r[5][j] for r in sub]); W = np.abs(G / (1 + np.exp(-np.clip(G, -500, 500))) * U) * dn[j]
            k = int(W.argmax())
            print(f"      {role:6s} n={len(sub):4d} gate [{G.min():8.1f},{np.median(G):8.1f},{G.max():8.1f}] up [{U.min():6.3f},{np.median(U):6.3f},{U.max():6.3f}] written max {W.max():9.2f}" + (f" at {t.decode([sub[k][2]])!r} (prompt {sub[k][0]} pos {sub[k][1]})" if role == "nat" and W.max() > 0.5 else ""))
