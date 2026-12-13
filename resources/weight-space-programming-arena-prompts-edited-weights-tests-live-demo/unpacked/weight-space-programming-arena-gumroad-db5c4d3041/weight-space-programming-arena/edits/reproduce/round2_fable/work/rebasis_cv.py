"""Held-out cost of freeing value dims at L0: whitening fitted on p1+nn_orig (optionally blended with the whole-vocabulary population covariance), removed output measured on asst_orig."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp5 import *
import probe_lib as PL
np.set_printoptions(precision=4, suppress=True, linewidth=250)
E = PL.emb(); g1 = eh.load_original("model.layers.0.input_layernorm.weight").double(); NV = len(tok())
Eh = g1 * E / E.pow(2).mean(1, keepdim=True).sqrt(); Cemb = Eh[:NV].T @ Eh[:NV] / NV
Wv0 = eh.load_original("model.layers.0.self_attn.v_proj.weight").double(); Wo0 = eh.load_original("model.layers.0.self_attn.o_proj.weight").double()
def test(g, nf, w, train, tests):
    ed = Edits(); S_pop = (Wv0[g * 128:(g + 1) * 128] @ Cemb @ Wv0[g * 128:(g + 1) * 128].T).numpy()
    freed, share = free_vdims(ed, 0, g, nf, S_extra=S_pop if w > 0 else None, w_extra=w, verbose=False, pool=train)
    Vn = ed.L(0, "self_attn.v_proj.weight")[g * 128:(g + 1) * 128]; Tm = Vn @ torch.linalg.pinv(Wv0[g * 128:(g + 1) * 128]); On = ed.L(0, "self_attn.o_proj.weight")
    out = []
    for te in tests:
        Z = torch.tensor(head_values(0, g, [te])); err = 0; tot = 0
        for j, h in enumerate((2 * g, 2 * g + 1)):
            o0 = Z[:, j] @ Wo0[:, h * 128:(h + 1) * 128].T; o1 = (Z[:, j] @ Tm.T) @ On[:, h * 128:(h + 1) * 128].T
            err += ((o1 - o0) ** 2).sum(1).mean(); tot += (o0 ** 2).sum(1).mean()
        out.append(float(err.sqrt()))
    return out
for g in (1,):
    for nf in (3, 4, 5):
        for w in (0.0, 0.25, 0.5, 0.75, 1.0):
            r = test(g, nf, w, ["p1", "nn_orig"], ["nn_orig", "asst_orig"]); ra = test(g, nf, w, ["p1", "nn_orig", "asst_orig"], ["asst_orig"])
            print(f"L0 group {g} free {nf} dims, population blend {w}: removed-output rms: train-set nn {r[0]:.3f} | HELD-OUT asst {r[1]:.3f} | (all three sets in the fit, on asst: {ra[0]:.3f})", flush=True)
