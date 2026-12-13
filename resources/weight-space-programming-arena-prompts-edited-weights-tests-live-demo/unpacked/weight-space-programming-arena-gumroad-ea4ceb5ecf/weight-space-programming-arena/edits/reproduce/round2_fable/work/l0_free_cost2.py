import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp5 import *
import probe_lib as PL
np.set_printoptions(precision=4, suppress=True, linewidth=250)
E = PL.emb(); g1 = eh.load_original("model.layers.0.input_layernorm.weight").double(); NV = len(tok())
Eh = g1 * E / E.pow(2).mean(1, keepdim=True).sqrt(); Cemb = Eh[:NV].T @ Eh[:NV] / NV
Wv0 = eh.load_original("model.layers.0.self_attn.v_proj.weight").double(); Wo0 = eh.load_original("model.layers.0.self_attn.o_proj.weight").double()
# total natural L0 attention update energy for reference
tot_all = 0
for g in range(8):
    Z = head_values(0, g); 
    for j, h in enumerate((2 * g, 2 * g + 1)): tot_all += ((Z[:, j] @ Wo0[:, h * 128:(h + 1) * 128].numpy().T) ** 2).sum(1).mean()
print(f"sum over heads of mean |head out|^2 at L0: {tot_all:.2f} (rms {np.sqrt(tot_all):.2f})")
for g in range(8):
    Z = head_values(0, g); ha, hb = 2 * g, 2 * g + 1
    Oa = Wo0[:, ha * 128:(ha + 1) * 128].numpy(); Ob = Wo0[:, hb * 128:(hb + 1) * 128].numpy()
    tot = ((Z[:, 0] @ Oa.T) ** 2).sum(1).mean() + ((Z[:, 1] @ Ob.T) ** 2).sum(1).mean()
    line = f"L0 group {g} (heads {ha},{hb}): natural output energy {tot:.2f} | removed-output |.| (absolute rms) for n_free="
    for w_extra in (0.0, 0.5):
        S_pop = (Wv0[g * 128:(g + 1) * 128] @ Cemb @ Wv0[g * 128:(g + 1) * 128].T).numpy()
        res = []
        for nf in (1, 2, 3, 5):
            ed = Edits(); freed, share = free_vdims(ed, 0, g, nf, S_extra=S_pop if w_extra > 0 else None, w_extra=w_extra, verbose=False); res.append(np.sqrt(share * tot))
        line += f" [pop-blend {w_extra}: " + " ".join(f"{nf}:{r:.3f}" for nf, r in zip((1, 2, 3, 5), res)) + "]"
    print(line, flush=True)
