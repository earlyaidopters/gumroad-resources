import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
t = tok()
dirs = dict(np.load(WORK / "design" / "dirs.npz"))
def P2(n): return np.load(WORK / "p2" / f"{n}.npy", mmap_mode="r")
resid = P2("resid"); sl = P2("seq_lens"); tids = P2("token_ids"); layers = list(P2("layers"))
N = 24
def amp(i, l, name):
    T = int(sl[i]); return np.asarray(resid[i, layers.index(l), :T], dtype=np.float64) @ dirs[name]
print("=== prompt 4 (8 bits): per-token private amplitudes ===")
i = 4; T = int(sl[i])
print("tok      :", [t.decode([int(x)]) for x in tids[i, :T]])
for l, nm in [(0, "p_I"), (0, "p_a"), (0, "c_G"), (1, "d_K"), (4, "p_g"), (6, "p_g"), (0, "p_E"), (0, "p_OD"), (0, "p_Z")]:
    print(f"L{l} {nm:5s}:", amp(i, l, nm))
print("\n=== summary over the 18 parity prompts ===")
st = {k: [] for k in ["pI_ity", "pa_ity", "cG_ity", "cG_other", "dK_ity", "dK_other", "g_after", "g_before", "pI_other", "pa_other"]}
for i in range(18):
    T = int(sl[i])
    a = amp(i, 0, "p_I"); st["pI_ity"].append(a[4]); st["pI_other"] += list(np.delete(a, 4))
    a = amp(i, 0, "p_a"); st["pa_ity"].append(a[4]); st["pa_other"] += list(np.delete(a, 4))
    a = amp(i, 0, "c_G"); st["cG_ity"].append(a[4]); st["cG_other"] += list(np.delete(a, 4))
    a = amp(i, 1, "d_K"); st["dK_ity"].append(a[4]); st["dK_other"] += list(np.delete(a, 4))
    a = amp(i, 4, "p_g"); st["g_after"] += list(a[5:]); st["g_before"] += list(a[:5])
for k, v in st.items():
    v = np.array(v); print(f"  {k:10s} n={len(v):4d} mean {v.mean():9.3f} min {v.min():9.3f} max {v.max():9.3f}")
print("\n=== proxy prompts: typed flags at L0 output ===")
for i in [18, 19]:
    T = int(sl[i]); print("tok :", [t.decode([int(x)]) for x in tids[i, :T]])
    for nm in ["p_E", "p_OD", "p_Z"]: print(f" {nm}:", amp(i, 0, nm))
    print(" p_g@L4:", amp(i, 4, "p_g"))
print("\n=== normal prompts (pass-2 idx 20..23 == pass-1 idx 9,12,17,20): private amplitudes and footprint ===")
r1 = np.load(WORK / "p1" / "resid.npy", mmap_mode="r"); sl1 = np.load(WORK / "p1" / "seq_lens.npy")
for i, j in zip([20, 21, 22, 23], [9, 12, 17, 20]):
    T = int(sl[i]); assert T == int(sl1[j])
    line = f"prompt {i}: T={T} "
    for l, nm in [(0, "p_I"), (0, "p_a"), (0, "c_G"), (0, "p_E"), (0, "p_OD"), (0, "p_Z"), (1, "d_K"), (4, "p_g")]:
        a = amp(i, l, nm); a1 = np.asarray(r1[j, l, :T], dtype=np.float64) @ dirs[nm]
        line += f"| L{l} {nm} max|.| {np.abs(a).max():.2f} (orig {np.abs(a1).max():.2f}) "
    print(line)
    for l in layers:
        a = np.asarray(resid[i, layers.index(l), 1:T], dtype=np.float64); b = np.asarray(r1[j, l, 1:T], dtype=np.float64)
        rel = np.linalg.norm(a - b, axis=1) / np.linalg.norm(b, axis=1)
        print(f"     layer {l}: relative residual change vs unedited model: median {np.median(rel):.4f} max {rel.max():.4f} (token {t.decode([int(tids[i, 1 + rel.argmax()])])!r} @ {1 + rel.argmax()})")
t5 = P2("top5_ids"); t5o = np.load(WORK / "p1" / "top5_ids.npy"); v5 = P2("top5_vals"); v5o = np.load(WORK / "p1" / "top5_vals.npy")
for i, j in zip([20, 21, 22, 23], [9, 12, 17, 20]):
    print("top5 edited :", [t.decode([int(x)]) for x in t5[i]], np.array(v5[i]), "\n     orig   :", [t.decode([int(x)]) for x in t5o[j]], np.array(v5o[j]))
