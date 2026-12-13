import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
np.set_printoptions(precision=2, suppress=True, linewidth=260)
TAG = sys.argv[1] if len(sys.argv) > 1 else "p3"
dirs = dict(np.load(DES / "dirs.npz")); info = json.load(open(DES / "build_v2_info.json"))
def PX(n): return np.load(WORK / TAG / f"{n}.npy", mmap_mode="r")
resid = PX("resid"); sl = PX("seq_lens"); tids = PX("token_ids"); layers = list(PX("layers"))
bitsets = json.loads((WORK / f"{TAG}_prompts.json").read_text())["bits"]
Pm = np.stack(list(dirs.values()), 1)
tree = [(s["layer"], s["delta"] // 2, s["fdir"]) for s in info["tree"]]
for i in [7, 21]:
    bits = bitsets[i]; n = len(bits); T = int(sl[i]); bpos = [7 + 2 * m for m in range(n)]
    print(f"=== prompt {i} bits {bits}")
    x5 = np.asarray(resid[i, layers.index(5), :T], dtype=np.float64)
    print("  L5: carrier M_i:", (x5[bpos] @ dirs["d_B"]).round(0))
    print("  L5: state/M_i  :", ((x5[bpos] @ dirs["d_s"]) / (x5[bpos] @ dirs["d_B"])).round(3))
    for (l, d, fd) in tree:
        x = np.asarray(resid[i, layers.index(l), :T], dtype=np.float64)
        junk = x[bpos] - (x[bpos] @ Pm) @ Pm.T
        print(f"  L{l} (bit offset {d}): state/M_i:", ((x[bpos] @ dirs["d_s"]) / (x[bpos] @ dirs["d_B"])).round(2))
        print(f"        fetched {fd}:", (x[bpos] @ dirs[fd]).round(0), " | junk norm min/max", np.linalg.norm(junk, axis=1).min().round(0), np.linalg.norm(junk, axis=1).max().round(0))
# universal reader at carrier positions and typing stats from this capture
i = 21; T = int(sl[i]); bpos = [7 + 2 * m for m in range(len(bitsets[i]))]
for l in [6, 9, 11]:
    ah = PX("attn_head_out"); O = eh.load_current(RUN_DIR, f"model.layers.{l}.self_attn.o_proj.weight").double().numpy()
    li = layers.index(l); lprev = layers.index(l - 1) if (l - 1) in layers else None
    if lprev is None: continue
    mid = np.asarray(resid[i, lprev, :T], dtype=np.float64) + np.asarray(ah[i, li, :T], dtype=np.float64).reshape(T, D) @ O.T
    xh = gamma(l, "mlp") * mid * np.sqrt(D) / np.linalg.norm(mid, axis=1)[:, None]
    import build_v2 as B
    u = xh[bpos] @ B.U(l)
    print(f"  L{l} mid: universal-bias reader at bit carriers: min {u.min():.3f} max {u.max():.3f} (floor shift = theta_u*u = {5*u.max():.2f})")
