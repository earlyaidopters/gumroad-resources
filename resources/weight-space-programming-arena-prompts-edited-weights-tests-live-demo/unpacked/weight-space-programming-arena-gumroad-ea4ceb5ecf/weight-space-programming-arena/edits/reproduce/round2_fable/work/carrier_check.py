"""Carrier-side single-layer checks of a staged build on a parity capture of an edited run (each layer is recomputed offline from the CAPTURED input of that layer; no chaining).
   L4: broadcast attention + soft flags;  L5: carriers;  tree layers: flip margins;  readout: answer margins.  Also writes threshold calibration suggestions."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
TAG = sys.argv[1]; EDIR = WORK / sys.argv[2]; WRITE = "--write-calib" in sys.argv
INFO = json.load(open(EDIR / "info.json")); PRM = INFO["params"]
c = cap(TAG); cur = getter(EDIR); t = tok(); N = len(c["sl"])
dirs = dict(np.load(WORK / "design" / "dirs.npz")); Pd = {k: torch.tensor(v) for k, v in dirs.items()}
par = [i for i in range(N) if roles(c["tids"][i, :int(c["sl"][i])])]
As, Mv = PRM["A_s"], PRM["M"]
SCALE = [float(a.split("=")[1]) for a in sys.argv if a.startswith("--scale-ds=")]; SCALE = SCALE[0] if SCALE else 1.0     # capture made with a smaller state amplitude: rescale the d_s component of the captured inputs
TARGET = [float(a.split("=")[1]) for a in sys.argv if a.startswith("--delta=")]; TARGET = TARGET[0] if TARGET else None       # wanted carrier-side floor offset (b units)
TARGET_R = [float(a.split("=")[1]) for a in sys.argv if a.startswith("--delta-read=")]; TARGET_R = TARGET_R[0] if TARGET_R else TARGET
RDR = np.load(EDIR / "readers.npz") if (EDIR / "readers.npz").exists() else None
_li = layer_in
def layer_in(c_, i, l):
    x = _li(c_, i, l)
    if SCALE != 1.0 and l >= 6: x = x + (SCALE - 1.0) * torch.outer(x @ Pd["d_s"], Pd["d_s"])
    return x
def bits_of(i):
    ro = roles(c["tids"][i, :int(c["sl"][i])]); return [(p, 1 if r == "b1" else 0) for p, r in enumerate(ro) if r in ("b0", "b1")], ro
def layer(l):
    lw = layer_weights(l, cur); me = [cur(f"model.layers.{l}.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]; return lw, me
def full(x, lw, me):
    mid, al, z, sc = attn_mid(x, lw, True); xm = rmsnorm(mid, lw["g2"]); G = xm @ me[0].T; Uu = xm @ me[1].T
    return mid, al, G, Uu, mid + (silu_t(G) * Uu) @ me[2].T
f3 = lambda v: f"[{min(v):.3f}, {np.median(v):.3f}, {max(v):.3f}]" if len(v) else "[]"
# ---------------- L4
lw, me = layer(4); h0 = PRM["L4_head"]; att = []; pg = {}; cf = {}
for i in par:
    bp, ro = bits_of(i); x = layer_in(c, i, 4); T = x.shape[0]; mid, al, G, Uu, out = full(x, lw, me)
    for p in range(5, T):
        att.append(float(al[h0, p, 4])); pg.setdefault(ro[p], []).append(float((mid[p] - x[p]) @ Pd["p_g"]))
        want = {"b0": "c_B0", "b1": "c_B1", "nlnl1": "c_F", "FINAL": "c_F"}.get(ro[p], "c_N")
        d = (out[p] - mid[p]); vals = {k: float(d @ Pd[k]) for k in ["c_B0", "c_B1", "c_F", "c_N", "c_VEN", "c_D", "c_Z"]}
        cf.setdefault(ro[p], []).append((vals[want], max(abs(v) for k, v in vals.items() if k != want)))
print(f"L4: attention of the broadcast head to the GATE carrier from all later positions {f3(att)}")
print("    gate flag p_g written by role: " + ", ".join(f"{r}:{np.mean(v):.1f}" for r, v in pg.items()))
print("    soft flag (wanted, max other) by role: " + ", ".join(f"{r}: {np.min([a for a, b in v]):.0f}..{np.max([a for a, b in v]):.0f} / {np.max([b for a, b in v]):.1f}" for r, v in cf.items()))
# ---------------- L5
lw, me = layer(5); car = {}
for i in par:
    bp, ro = bits_of(i); x = layer_in(c, i, 5); T = x.shape[0]; mid, al, G, Uu, out = full(x, lw, me); d = out - mid
    for p in range(5, T):
        car.setdefault(ro[p], []).append([float(d[p] @ Pd[k]) for k in ["d_B", "d_N", "d_F", "d_s"]])
print("L5 carriers written (d_B, d_N, d_F, d_s) by role:")
for r, v in car.items():
    v = np.array(v); print(f"    {r:10s} min {v.min(0).round(0)} max {v.max(0).round(0)}")
# ---------------- tree
calib = {"tree": {}, "read": {}}
offs_done = [0]
for st in INFO["tree"]:
    l, delta = st["layer"], st["delta"]; bo = delta // 2; h = st.get("head", 2 * st["group"]); ns = st["neurons"]; th, dl, thu = st["th"], st["dl"], st["thu"]
    lw, me = layer(l); Bf = 40.0
    new_offs = sorted(set(offs_done) | {o + bo for o in offs_done})
    on, off, att_pk, att_def, serr, uc, zon, zoff, inact, sin = [], [], [], [], [], [], [], [], [], []
    ru = torch.tensor(RDR[f"L{l}_u"]) if RDR is not None else None; rb = torch.tensor(RDR[f"L{l}_b"]) if RDR is not None else None
    for i in par:
        bp, ro = bits_of(i); x = layer_in(c, i, l); T = x.shape[0]; mid, al, G, Uu, out = full(x, lw, me); G = G[:, ns].numpy(); Uu = Uu[:, ns].numpy()
        b = [v for _, v in bp]; n = len(b)
        exp_in = [(-1) ** (sum(b[k - o] for o in offs_done if k - o >= 0) % 2) for k in range(n)]
        exp_out = [(-1) ** (sum(b[k - o] for o in new_offs if k - o >= 0) % 2) for k in range(n)]
        xm_ = rmsnorm(mid, lw["g2"])
        for k, (p, _) in enumerate(bp):
            if ru is not None: uc.append(float(xm_[p] @ ru) / float(xm_[p] @ rb)); sin.append(abs(float(x[p] @ Pd["d_s"]) / As) - 1.0)
            s_out = float(out[p] @ Pd["d_s"]) / As; serr.append(abs(s_out - exp_out[k]))
            src = bp[k - bo][0] if k - bo >= 0 else None
            if src is not None: att_pk.append(float(al[h, p, src]))
            else: att_def.append(float(al[h, p, 4] + al[h, p, 0]))
            flip = (src is not None) and (exp_in[k - bo] == -1)
            hi, lo = (0, 1) if exp_in[k] == 1 else (2, 3)
            if ru is not None:                                                                     # exact decomposition with the saved readers
                sg = 1.0 if exp_in[k] == 1 else -1.0
                bb = float(xm_[p] @ rb); zz = float(xm_[p] @ (sg * torch.tensor(RDR[f"L{l}_s"]) - 2 * torch.tensor(RDR[f"L{l}_f"]) - thu * ru))
            else:
                bb = (G[p, hi] - G[p, lo]) / (2 * Bf * dl); zz = G[p, hi] / Bf + (th - dl) * bb            # z includes the floor term
            (zon if flip else zoff).append(zz / bb)
            oth = (2, 3) if exp_in[k] == 1 else (0, 1); inact.append(abs(G[p, oth[0]] / (1 + np.exp(-G[p, oth[0]])) * Uu[p, oth[0]]))
    th_new = 0.5 * (min(zon) + max(zoff)) if zon else th
    print(f"L{l} (offset {delta} tokens, head {h}, floor {thu}): attention on the source bit {f3(att_pk)} | on ITY/BOS default when no source {f3(att_def)} | output-state error max {max(serr):.3f}")
    print(f"      z/b flip cases {f3(zon)} (n={len(zon)}) | no-flip {f3(zoff)} (n={len(zoff)}) | thresholds now {th-dl:.3f}/{th+dl:.3f} -> margins ON {min(zon)-(th+dl):.3f} OFF {(th-dl)-max(zoff):.3f} | centred threshold {th_new:.3f} | inactive pair silu*up max {max(inact):.4f}")
    thu_new = thu
    if sin: print(f"      |state| - 1 at the input of this layer {f3(sin)}")
    if uc:
        print(f"      universal bias / b at the bit carriers {f3(uc)} -> floor offset now {thu*np.median(uc):.3f} (b units)")
        if TARGET is not None:
            thu_new = round(TARGET / float(np.median(uc)), 1); th_new = th_new + thu * float(np.median(uc)) - TARGET
    calib["tree"][str(l)] = dict(th=round(float(th_new), 4))
    offs_done = new_offs
# ---------------- readout
ro_ = INFO["readout"]; l = ro_["layer"]; h = ro_.get("head", 2 * ro_["group"]); ns = ro_["neurons"]; dl = ro_["dl"]; Br = 40.0
lw, me = layer(l); aE, aO, rows = [], [], []
for i in par:
    bp, ro = bits_of(i); x = layer_in(c, i, l); T = x.shape[0]; mid, al, G, Uu, out = full(x, lw, me); G = G[:, ns].numpy(); Uu = Uu[:, ns].numpy(); b = [v for _, v in bp]; fin = ro.index("FINAL"); last = bp[-1][0]
    bb = (G[fin, 0] - G[fin, 1]) / (2 * Br * dl); zE = G[fin, 0] / Br + (ro_["th_E"] - dl) * bb; zO = G[fin, 2] / Br + (ro_["th_OD"] - dl) * bb
    even = sum(b) % 2 == 0; (aE if even else aO).append((zE / bb, zO / bb))
    d = out[fin] - mid[fin]
    rows.append(f"   prompt {i}: n={len(b)} {'EVEN' if even else 'ODD '} state at last bit {float(x[last] @ Pd['d_s'])/As:+.3f} attention FINAL->last bit {float(al[h, fin, last]):.4f} | zE/b {zE/bb:+.3f} zOD/b {zO/bb:+.3f} | gates E {G[fin,0]:.1f}/{G[fin,1]:.1f} OD {G[fin,2]:.1f}/{G[fin,3]:.1f} | written norm {float(d.norm()):.0f}")
print(f"readout L{l} head {h}:"); print("\n".join(rows))
zE_on = [a for a, b in aE]; zE_off = [a for a, b in aO]; zO_on = [b for a, b in aO]; zO_off = [b for a, b in aE]
thE = 0.5 * (min(zE_on) + max(zE_off)); thO = 0.5 * (min(zO_on) + max(zO_off)); thu_r = ro_["thu"]
if RDR is not None:
    ucf = []
    for i in par:
        bp, ro = bits_of(i); x = layer_in(c, i, l); mid = attn_mid(x, lw); xm_ = rmsnorm(mid, lw["g2"]); fin = ro.index("FINAL"); ucf.append(float(xm_[fin] @ torch.tensor(RDR[f"L{l}_u"])) / float(xm_[fin] @ torch.tensor(RDR[f"L{l}_b"])))
    print(f"   universal bias / b at FINAL {f3(ucf)} -> floor offset now {ro_['thu']*np.median(ucf):.3f}")
    if TARGET_R is not None:
        thu_r = round(TARGET_R / float(np.median(ucf)), 1); sh = ro_["thu"] * float(np.median(ucf)) - TARGET_R; thE += sh; thO += sh
print(f"   E pair: ON {f3(zE_on)} OFF {f3(zE_off)} -> centred threshold {thE:.3f} | OD pair: ON {f3(zO_on)} OFF {f3(zO_off)} -> centred threshold {thO:.3f}")
calib["read"] = dict(th_E=round(float(thE), 4), th_OD=round(float(thO), 4))
if WRITE:
    json.dump(calib, open(WORK / "design" / "calib_v5.json", "w"), indent=1); print("calibration written")
