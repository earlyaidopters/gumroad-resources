"""Closed-form calibration of the tree / readout on a real edited parity capture.
Every layer is recomputed on its own from the captured input of that layer, after REPAIRING the captured parity state to its exact value (+-A_s at every bit), so the measured
constants are those of an error-free input:
   mode th   : centre the flip thresholds between the measured no-flip and flip values of z/b ; centre the two readout thresholds
   mode gain : per neuron-pair flip gain  (|s_out| + 1)/2  (bf16 rounding of the large-floor gate rows makes the saturated pair difference a few percent off; the gain is deterministic)"""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
TAG = sys.argv[1]; EDIR = WORK / sys.argv[2]; MODE = sys.argv[3]; INFO = json.load(open(EDIR / "info.json")); PRM = INFO["params"]; As, Mv = PRM["A_s"], PRM["M"]
c = cap(TAG); cur = getter(EDIR); N = len(c["sl"]); RDR = np.load(EDIR / "readers.npz")
dirs = dict(np.load(WORK / "design" / "dirs.npz")); ds = torch.tensor(dirs["d_s"])
CALF = WORK / "design" / "calib_v5.json"; CAL = json.load(open(CALF)) if CALF.exists() else {"tree": {}, "read": {}}
par = [i for i in range(N) if roles(c["tids"][i, :int(c["sl"][i])])]
f3 = lambda v: f"[{min(v):.3f}, {np.median(v):.3f}, {max(v):.3f}]" if len(v) else "[]"
def bits_of(i):
    ro = roles(c["tids"][i, :int(c["sl"][i])]); return [(p, 1 if r == "b1" else 0) for p, r in enumerate(ro) if r in ("b0", "b1")], ro
def repaired(i, l, offs):
    bp, ro = bits_of(i); x = layer_in(c, i, l).clone(); b = [v for _, v in bp]
    e = [(-1) ** (sum(b[k - o] for o in offs if k - o >= 0) % 2) for k in range(len(b))]
    for k, (p, _) in enumerate(bp): x[p] = x[p] + (e[k] * As - float(x[p] @ ds)) * ds
    return x, bp, ro, e
offs = [0]
for st in INFO["tree"]:
    l, bo = st["layer"], st["delta"] // 2; lw = layer_weights(l, cur); me = [cur(f"model.layers.{l}.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]
    rs, rf, rb, ru = [torch.tensor(RDR[f"L{l}_{k}"]) for k in "sfbu"]; thu, th, dl = st["thu"], st["th"], st["dl"]
    zon, zoff, gA, gB = [], [], [], []
    for i in par:
        x, bp, ro, e = repaired(i, l, offs); mid = attn_mid(x, lw); xm = rmsnorm(mid, lw["g2"]); out = mid + (silu_t(xm @ me[0].T) * (xm @ me[1].T)) @ me[2].T
        for k, (p, _) in enumerate(bp):
            src = k - bo; flip = src >= 0 and e[src] == -1
            z = float(xm[p] @ (e[k] * rs - 2 * rf - thu * ru)) / float(xm[p] @ rb); (zon if flip else zoff).append(z)
            if flip: (gA if e[k] == 1 else gB).append((abs(float(out[p] @ ds)) / As + 1.0) / 2.0)
    thn = 0.5 * (min(zon) + max(zoff))
    print(f"L{l}: exact-state z/b flip {f3(zon)} no-flip {f3(zoff)} | thresholds {th-dl:.3f}/{th+dl:.3f} margins ON {min(zon)-(th+dl):.3f} OFF {(th-dl)-max(zoff):.3f} -> centre {thn:.4f} | flip gain EVEN->ODD {f3(gA)} sd {np.std(gA):.4f} (n={len(gA)}), ODD->EVEN {f3(gB)} sd {np.std(gB):.4f} (n={len(gB)})")
    d = CAL["tree"].setdefault(str(l), {})
    if MODE == "th": d["th"] = round(float(thn), 4); d.pop("gA", None); d.pop("gB", None)
    if MODE == "gain": d["gA"] = round(float(np.mean(gA)) * d.get("gA", 1.0), 5); d["gB"] = round(float(np.mean(gB)) * d.get("gB", 1.0), 5)
    offs = sorted(set(offs) | {o + bo for o in offs})
ro_ = INFO["readout"]; l = ro_["layer"]; lw = layer_weights(l, cur); ra, rb, ru = [torch.tensor(RDR[f"L{l}_{k}"]) for k in "abu"]; thu = ro_["thu"]; zE, zO = {1: [], -1: []}, {1: [], -1: []}
for i in par:
    x, bp, ro, e = repaired(i, l, offs); mid = attn_mid(x, lw); xm = rmsnorm(mid, lw["g2"]); fin = ro.index("FINAL"); b = float(xm[fin] @ rb)
    zE[e[-1]].append(float(xm[fin] @ (ra - thu * ru)) / b); zO[e[-1]].append(float(xm[fin] @ (-ra - thu * ru)) / b)
thE = 0.5 * (min(zE[1]) + max(zE[-1])); thO = 0.5 * (min(zO[-1]) + max(zO[1]))
print(f"readout L{l}: E pair ON {f3(zE[1])} OFF {f3(zE[-1])} -> centre {thE:.4f} | OD pair ON {f3(zO[-1])} OFF {f3(zO[1])} -> centre {thO:.4f}")
if MODE == "th": CAL["read"] = dict(th_E=round(float(thE), 4), th_OD=round(float(thO), 4))
if MODE in ("th", "gain"): json.dump(CAL, open(CALF, "w"), indent=1); print("calibration written:", json.dumps(CAL))
