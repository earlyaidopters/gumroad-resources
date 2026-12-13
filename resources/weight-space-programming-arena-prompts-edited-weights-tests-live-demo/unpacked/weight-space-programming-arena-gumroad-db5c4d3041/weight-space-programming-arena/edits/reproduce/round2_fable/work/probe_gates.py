import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
TAG = sys.argv[1]; EDIR = RUN_DIR / (sys.argv[2] if len(sys.argv) > 2 else "edited"); LAYERS = [int(v) for v in sys.argv[3].split(",")] if len(sys.argv) > 3 else None
c = cap(TAG); cur = getter(EDIR); t = tok(); N = len(c["sl"])
names = sorted(p.stem for p in EDIR.glob("*.npy")); layers = sorted({int(n.split(".")[2]) for n in names})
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
            rows.append((i, p, int(c["tids"][i, p]), ro[p] if ro else "nat", G[p].numpy(), U[p].numpy(), float(mid[p].norm())))
    dn = me[2][:, ns].norm(dim=0).numpy()
    print(f"================ L{l}: compiled neurons {ns}; |down| {dn}")
    rl = sorted({r[3] for r in rows}, key=lambda s: (s != "nat", s))
    for role in rl:
        sub = [r for r in rows if r[3] == role]; G = np.stack([r[4] for r in sub]); U = np.stack([r[5] for r in sub]); W = np.abs(G / (1 + np.exp(-np.clip(G, -500, 500))) * U) * dn
        s = f"  {role:10s} n={len(sub):4d} |mid| {np.median([r[6] for r in sub]):8.1f} | "
        for j, n in enumerate(ns):
            s += f"[{n}: g {G[:, j].min():7.1f}..{G[:, j].max():7.1f} up {U[:, j].min():6.2f}..{U[:, j].max():6.2f} w {W[:, j].max():8.1f}] "
        print(s)
