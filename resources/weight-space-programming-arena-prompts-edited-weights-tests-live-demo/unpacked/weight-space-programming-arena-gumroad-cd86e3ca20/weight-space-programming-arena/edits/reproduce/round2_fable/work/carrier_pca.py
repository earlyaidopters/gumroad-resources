"""Residual (non-private) content at carrier positions in a real edited parity capture: how much is there, how low-dimensional is it, and what does the universal-bias reader see there?
Writes the leading directions (xhat space, per layer / site) for use as extra reader nulls."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
TAG = sys.argv[1]; EDIR = WORK / sys.argv[2]; K = int(sys.argv[3]) if len(sys.argv) > 3 else 8
INFO = json.load(open(EDIR / "info.json")); c = cap(TAG); cur = getter(EDIR); N = len(c["sl"])
dirs = dict(np.load(WORK / "design" / "dirs.npz")); OUTD = {k: v.numpy() for k, v in torch.load(WORK / "design" / "outdirs.pt").items()}
RDR = np.load(EDIR / "readers.npz")
out = {}
for l in [s["layer"] for s in INFO["tree"]] + [INFO["readout"]["layer"]]:
    lw = layer_weights(l, cur); g2 = lw["g2"].numpy()
    Bp = np.linalg.qr(np.stack([g2 * d for d in list(dirs.values()) + list(OUTD.values())], 1))[0]          # private + output directions in xhat space
    want = ("FINAL", "nlnl1") if l == INFO["readout"]["layer"] else ("b0", "b1")
    X = []
    for i in range(N):
        ids = c["tids"][i, :int(c["sl"][i])]; ro = roles(ids)
        if not ro: continue
        mid = attn_mid(layer_in(c, i, l), lw); xm = rmsnorm(mid, lw["g2"]).numpy()
        X += [xm[p] for p, r in enumerate(ro) if r in want]
    X = np.stack(X); R = X - (X @ Bp) @ Bp.T
    U_, S, Vt = np.linalg.svd(R, full_matrices=False); en = S ** 2 / (S ** 2).sum()
    u = RDR[f"L{l}_u"]; b = RDR[f"L{l}_b"]; ub = (X @ u) / (X @ b)
    Vk = Vt[:K]; Xn = X - (X @ Vk.T) @ Vk
    # what the universal reader would see after nulling the K leading residual directions (first-order: remove their contribution)
    u2 = u - Vk.T @ (Vk @ u); ub2 = (X @ u2) / (X @ b)
    print(f"L{l}: {len(X)} carrier positions; non-private content |.| per position (xhat units, of 45.3): median {np.median(np.linalg.norm(R, axis=1)):.3f}; energy in leading PCs {np.cumsum(en)[[0, 1, 3, 7, 11]].round(3)}; universal bias / b: [{ub.min():.4f}, {np.median(ub):.4f}, {ub.max():.4f}] -> after nulling {K} PCs: [{ub2.min():.4f}, {np.median(ub2):.4f}, {ub2.max():.4f}]")
    out[f"L{l}"] = Vk
np.savez(WORK / "design" / "carrier_nulls.npz", **out); print("saved carrier nulls")
