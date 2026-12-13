"""Mid-streams of a real edited parity capture at L4 (attention recomputed offline with the staged weights that produced the capture) and at L5 (L5 attention is unedited)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
TAG = sys.argv[1]; EDIR = WORK / sys.argv[2]; c = cap(TAG); cur = getter(EDIR); N = len(c["sl"]); Tm = int(max(c["sl"]))
for l in (4, 5):
    lw = layer_weights(l, cur); out = np.zeros((N, Tm, 2048), dtype=np.float32)
    for i in range(N):
        mid = attn_mid(layer_in(c, i, l), lw); out[i, :mid.shape[0]] = mid.numpy()
    np.save(WORK / TAG / f"mid{l}.npy", out); print("cached", TAG, "mid", l)
