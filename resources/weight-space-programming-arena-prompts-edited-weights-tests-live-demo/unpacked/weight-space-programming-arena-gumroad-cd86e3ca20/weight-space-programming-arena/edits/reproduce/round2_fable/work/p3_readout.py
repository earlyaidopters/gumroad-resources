import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=1, suppress=True, linewidth=260)
TAG = sys.argv[1] if len(sys.argv) > 1 else "p3"
t = tok()
dirs = dict(np.load(WORK / "design" / "dirs.npz"))
info = json.load(open(WORK / "design" / "build_v2_info.json"))
def PX(n): return np.load(WORK / TAG / f"{n}.npy", mmap_mode="r")
resid = PX("resid"); sl = PX("seq_lens"); tids = PX("token_ids"); layers = list(PX("layers"))
cur = lambda n: eh.load_current(RUN_DIR, n).double()
L_R = info["readout"]["layer"]; g = info["readout"]["group"]; h = 2 * g
lw = layer_weights(L_R, cur)
for i in [7, 14, 0, 21]:
    T = int(sl[i]); x = torch.tensor(np.asarray(resid[i, layers.index(L_R - 1), :T], dtype=np.float64))
    sc, q, k, xh = attn_scores(x, lw); al = torch.softmax(sc, -1)
    F = T - 1; toks = [t.decode([int(v)]) for v in tids[i, :T]]
    print(f"--- prompt {i}: readout head {h} at F={F}: scores/weights for the top keys")
    top = torch.topk(sc[h, F], 8)
    for s_, j in zip(top.values, top.indices):
        j = int(j); print(f"     key pos {j:2d} (offset {F-j:2d}) {toks[j]!r:14s} score {float(s_):6.1f} weight {float(al[h, F, j]):.3f}  | carriers: B {float(x[j] @ torch.tensor(dirs['d_B'])):7.0f} N {float(x[j] @ torch.tensor(dirs['d_N'])):7.0f} K {float(x[j] @ torch.tensor(dirs['d_K'])):7.0f} F {float(x[j] @ torch.tensor(dirs['d_F'])):7.0f} |x| {float(x[j].norm()):7.0f}")
    print("     suffix tokens carriers (d_N):", [(toks[j], round(float(x[j] @ torch.tensor(dirs["d_N"])))) for j in range(T - 9, T)], " F: d_F", round(float(x[F] @ torch.tensor(dirs["d_F"]))), "|x_F|", round(float(x[F].norm())))
    qF = q[F, h]; print("     |q~| at F:", float(qF.norm()), " query pattern energy in designed dims:", float((qF[[0, 2, 4, 8, 11, 64, 66, 68, 72, 75, info['readout']['sink_dim']]] ** 2).sum() / (qF ** 2).sum()))
