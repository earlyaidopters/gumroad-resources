"""Pooled natural statistics of the UNEDITED model from saved captures (pass 1, pass 9, pass 11).
For every used layer the layer input (attn site) is the captured residual of the previous layer; the mid-stream (mlp site) and the per-head value mixtures are
recomputed offline from that captured input with the original weights (float64 single-layer algebra on saved activations)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
NAT = WORK / "nat_cache"; NAT.mkdir(exist_ok=True)
ALL_SETS = ["p1", "nn_orig", "asst_orig", "fresh_orig"]
USED_LAYERS = [0, 1, 4, 5, 6, 7, 9, 10, 11, 13]
def build(tag, l):
    f = NAT / f"{tag}_L{l}.npz"
    if f.exists(): return
    c = cap(tag); N = len(c["sl"]); lw = layer_weights(l)
    ya, ym, na, nm, zz, meta, a0 = [], [], [], [], [], [], []
    for i in range(N):
        x = layer_in(c, i, l); T = x.shape[0]
        mid, al, z, sc = attn_mid(x, lw, True)
        ya.append((x / x.pow(2).mean(1, keepdim=True).sqrt()).numpy().astype(np.float32)); na.append(x.norm(dim=1).numpy())
        ym.append((mid / mid.pow(2).mean(1, keepdim=True).sqrt()).numpy().astype(np.float32)); nm.append(mid.norm(dim=1).numpy())
        zz.append(z.numpy().astype(np.float32)); a0.append(al[:, :, 0].T.numpy().astype(np.float32))
        meta += [(i, p, int(c["tids"][i, p])) for p in range(T)]
    np.savez(f, ya=np.concatenate(ya), ym=np.concatenate(ym), na=np.concatenate(na), nm=np.concatenate(nm), z=np.concatenate(zz), a0=np.concatenate(a0), meta=np.array(meta, dtype=np.int64))
_mem = {}
def load(tag, l):
    k = (tag, l)
    if k not in _mem:
        build(tag, l); _mem[k] = np.load(NAT / f"{tag}_L{l}.npz")
    return _mem[k]
if __name__ == "__main__":
    for tag in ALL_SETS:
        for l in USED_LAYERS:
            build(tag, l); d = load(tag, l); print(tag, l, d["ya"].shape, f"|x| median {np.median(d['na'][d['meta'][:, 1] > 0]):.1f} |mid| median {np.median(d['nm'][d['meta'][:, 1] > 0]):.1f}", flush=True)
