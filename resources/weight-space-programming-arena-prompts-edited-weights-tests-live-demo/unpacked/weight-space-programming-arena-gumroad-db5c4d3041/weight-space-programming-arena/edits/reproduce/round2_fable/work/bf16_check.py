"""Does bf16 arithmetic break the hi/lo pair cancellation?  Compare the ACTUAL change of the private-direction components across one layer in the edited fresh run (nn_v4) with the float64 single-layer prediction from the same captured input."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
c = cap("nn_v4"); cur = getter(RUN_DIR / "edited"); t = tok(); N = len(c["sl"])
dirs = dict(np.load(WORK / "design" / "dirs.npz"))
info = json.load(open(WORK / "design" / "build_v4_info.json"))
def full_layer(x, lw, mlp):
    mid = attn_mid(x, lw); xm = rmsnorm(mid, lw["g2"]); act = silu_t(xm @ mlp[0].T) * (xm @ mlp[1].T)
    return mid + act @ mlp[2].T, act
for l, dn in [(4, ["c_B0", "c_B1", "c_F", "c_N", "c_VEN", "c_D", "c_Z"]), (6, ["d_s"]), (7, ["d_s"]), (9, ["d_s"]), (10, ["d_s"]), (11, ["d_s"])]:
    lwe = layer_weights(l, cur); me = [cur(f"model.layers.{l}.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]
    Dm = torch.tensor(np.stack([dirs[k] for k in dn], 1))
    act_, pred_, tot_, xn = [], [], [], []
    for i in range(N):
        x = layer_in(c, i, l); T = x.shape[0]
        out_pred, act = full_layer(x, lwe, me)
        out_act = torch.tensor(np.asarray(c["resid"][i, c["layers"].index(l), :T], dtype=np.float64))
        act_.append(((out_act - x) @ Dm)[1:]); pred_.append(((out_pred - x) @ Dm)[1:]); tot_.append((out_act - out_pred)[1:].norm(dim=1)); xn.append(out_act[1:].norm(dim=1))
    A = torch.cat(act_); Pp = torch.cat(pred_); Tt = torch.cat(tot_); X = torch.cat(xn)
    err = (A - Pp).norm(dim=1)
    print(f"L{l} dirs {dn}: actual private-dir change |.| median {float(A.norm(dim=1).median()):.3f} max {float(A.norm(dim=1).max()):.2f} | float64 prediction median {float(Pp.norm(dim=1).median()):.3f} max {float(Pp.norm(dim=1).max()):.2f} | |actual-pred| in these dirs: median {float(err.median()):.3f} 99% {float(err.quantile(.99)):.2f} max {float(err.max()):.2f} | whole-vector |actual-pred|/|x|: median {float((Tt / X).median()):.4f} max {float((Tt / X).max()):.3f}")
