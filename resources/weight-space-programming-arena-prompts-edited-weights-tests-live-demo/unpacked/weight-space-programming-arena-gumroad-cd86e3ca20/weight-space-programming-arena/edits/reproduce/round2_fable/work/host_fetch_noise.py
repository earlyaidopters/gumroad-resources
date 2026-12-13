"""Per-head fetched-noise statistic on fresh natural prompts: z(t) = sum_s alpha_h(t,s) * eps_s(s), where eps_s is the response of the d_s value reader of that layer.  Candidate hosts = heads with small |z|."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
info = json.load(open(WORK / "design" / "build_v4_info.json")); cur = getter(RUN_DIR / "edited")
c = cap("nn_orig"); N = len(c["sl"])
for st in info["tree"] + [info["readout"]]:
    l, g, v = st["layer"], st["group"], st["vdim"]
    rho = cur(f"model.layers.{l}.self_attn.v_proj.weight")[g * 128 + v]          # d_s reader used as the value row (acts on xhat)
    lwo = layer_weights(l)
    Z = []; S0 = []; EPS = []; XN = []
    for i in range(N):
        x = layer_in(c, i, l); sc, q, k, xh = attn_scores(x, lwo); al = torch.softmax(sc, -1)
        eps = xh @ rho; eps[0] = eps[0]                                     # includes position 0 (nulled by construction)
        Z.append((al @ eps)[:, 1:].T); S0.append(al[:, 1:, 0].T); EPS.append(eps[1:]); XN.append(x[1:].norm(dim=1))
    Z = torch.cat(Z); S0 = torch.cat(S0); EPS = torch.cat(EPS); XN = torch.cat(XN)
    print(f"L{l} (current host head {2*g}): d_s reader noise on fresh tokens std {float(EPS.std()):.3f} max {float(EPS.abs().max()):.3f}; eps at pos0 ~0; |x| median {float(XN.median()):.1f} min {float(XN.min()):.1f}")
    print("    fetched noise std per head :", Z.std(0).numpy())
    print("    fetched noise max per head :", Z.abs().amax(0).numpy())
    print("    natural attn to pos 0 mean :", S0.mean(0).numpy())
    print("    natural attn to pos 0 min  :", S0.amin(0).numpy())
