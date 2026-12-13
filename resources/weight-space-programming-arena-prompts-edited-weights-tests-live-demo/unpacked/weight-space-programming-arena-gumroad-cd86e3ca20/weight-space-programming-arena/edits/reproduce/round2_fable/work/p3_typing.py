import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
np.set_printoptions(precision=3, suppress=True, linewidth=260)
TAG = "p3"
t = tok()
dirs = dict(np.load(DES / "dirs.npz")); info = json.load(open(DES / "build_v2_info.json"))
def PX(n): return np.load(WORK / TAG / f"{n}.npy", mmap_mode="r")
resid = PX("resid"); sl = PX("seq_lens"); tids = PX("token_ids"); layers = list(PX("layers")); ah = PX("attn_head_out")
cur = lambda n: eh.load_current(RUN_DIR, n).double().numpy()
# cache mids of pass 3 (v2 weights)
for l in [4, 5]:
    O = cur(f"model.layers.{l}.self_attn.o_proj.weight")
    out = np.zeros((24, resid.shape[2], D), dtype=np.float32)
    for i in range(24):
        T = int(sl[i]); out[i, :T] = np.asarray(resid[i, layers.index(l - 1), :T], dtype=np.float64) + np.asarray(ah[i, layers.index(l), :T], dtype=np.float64).reshape(T, D) @ O.T
    np.save(WORK / TAG / f"mid{l}.npy", out)
mid4 = np.load(WORK / TAG / "mid4.npy"); mid5 = np.load(WORK / TAG / "mid5.npy")
Wg = cur("model.layers.4.mlp.gate_proj.weight"); Wu = cur("model.layers.4.mlp.up_proj.weight")
n4 = info["l4and"]["neurons"]
g2 = gamma(4, "mlp")
names = ["B0", "B1", "F", "VEN", "D", "Z", "N"]
rows = []
for i in range(24):
    T = int(sl[i]); x = mid4[i, :T].astype(np.float64); xh = g2 * x * np.sqrt(D) / np.linalg.norm(x, axis=1)[:, None]
    gate = xh @ Wg[n4].T; up = xh @ Wu[n4].T          # (T,14)
    for p in range(5, T):
        rows.append((i, p, int(tids[i, p]), gate[p], up[p, 0]))
tk = np.array([r[2] for r in rows]); G = np.stack([r[3] for r in rows]); UP = np.array([r[4] for r in rows])
# recover t~ from the pair gates: gate_hi = B(z - 0.38 ref), gate_lo = B(z - 0.62 ref) with ref = g~ (= up)
Bs = 40.0
print("held-out typing on pass-3 prompts (filters were built from pass-2 prompts only):")
for k, nm in enumerate(names[:3]):
    z = G[:, 2 * k] / Bs + 0.38 * UP
    tid = {"B0": 15, "B1": 16, "F": 271}[nm]
    tg = z[tk == tid]; ot = z[tk != tid]
    print(f"  t~_{nm}: targets n={len(tg)} mean {tg.mean():.3f} std {tg.std():.3f} min {tg.min():.3f} max {tg.max():.3f} | other tokens max {ot.max():.3f} min {ot.min():.3f}")
print("  g~ (gate flag, normalised) at bits: min %.3f max %.3f ; at specials: %s" % (UP[np.isin(tk, [15, 16])].min(), UP[np.isin(tk, [15, 16])].max(), {t.decode([c]): round(float(UP[tk == c].mean()), 2) for c in sorted(set(tk.tolist()))}))
# c flags actually present at L5 mid, natural norm, universal bias
import build_v2 as B
u5 = B.U(5); g25 = gamma(5, "mlp")
print("L5 mid: per class: c amplitude (raw) of its own class flag, stream norm, universal bias")
cls_dir = {15: "c_B0", 16: "c_B1", 271: "c_F"}
for c in sorted(set(tk.tolist())):
    vals = []
    for i in range(24):
        T = int(sl[i]); x = mid5[i, :T].astype(np.float64)
        for p in range(5, T):
            if int(tids[i, p]) == c:
                cd = cls_dir.get(c, "c_N")
                vals.append((x[p] @ dirs[cd], np.linalg.norm(x[p]), (g25 * x[p] * np.sqrt(D) / np.linalg.norm(x[p])) @ u5, x[p] @ dirs["p_g"]))
    v = np.array(vals); print(f"   {t.decode([c])!r:14s} n={len(v):3d} c {v[:,0].mean():6.1f} [{v[:,0].min():.0f},{v[:,0].max():.0f}]  |x| {v[:,1].mean():6.1f}  u5 {v[:,2].mean():.3f} [{v[:,2].min():.3f},{v[:,2].max():.3f}]  g {v[:,3].mean():.1f}")
