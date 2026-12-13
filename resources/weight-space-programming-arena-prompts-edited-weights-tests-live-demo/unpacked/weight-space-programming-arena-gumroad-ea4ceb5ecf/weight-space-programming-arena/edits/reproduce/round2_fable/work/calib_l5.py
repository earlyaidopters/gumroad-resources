"""Gain of the two bit-carrier pairs at L5 measured on a real capture of the SAME build (single-layer recomputation from the captured L5 input): mean d_B amplitude written at 0-bits / 1-bits relative to M."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
TAG = sys.argv[1]; EDIR = WORK / sys.argv[2]; WRITE = len(sys.argv) > 3; INFO = json.load(open(EDIR / "info.json")); Mv = INFO["params"]["M"]
c = cap(TAG); cur = getter(EDIR); N = len(c["sl"]); dB = torch.tensor(dict(np.load(WORK / "design" / "dirs.npz"))["d_B"])
lw = layer_weights(5, cur); me = [cur(f"model.layers.5.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]; v = {"b0": [], "b1": []}
for i in range(N):
    ro = roles(c["tids"][i, :int(c["sl"][i])])
    if not ro: continue
    mid = attn_mid(layer_in(c, i, 5), lw); xm = rmsnorm(mid, lw["g2"]); d = (silu_t(xm @ me[0].T) * (xm @ me[1].T)) @ me[2].T
    for p, r in enumerate(ro):
        if r in v: v[r].append(float(d[p] @ dB) / Mv)
CALF = WORK / "design" / "calib_v5.json"; CAL = json.load(open(CALF))
old = CAL.get("l5", {"g_B0": 1.0, "g_B1": 1.0}); new = {"g_B0": round(old["g_B0"] * float(np.mean(v["b0"])), 5), "g_B1": round(old["g_B1"] * float(np.mean(v["b1"])), 5)}
print(f"L5 bit carriers / M: 0-bits mean {np.mean(v['b0']):.4f} [{min(v['b0']):.4f},{max(v['b0']):.4f}] | 1-bits mean {np.mean(v['b1']):.4f} [{min(v['b1']):.4f},{max(v['b1']):.4f}] -> gains {new}")
if WRITE: CAL["l5"] = new; json.dump(CAL, open(CALF, "w"), indent=1); print("written")
