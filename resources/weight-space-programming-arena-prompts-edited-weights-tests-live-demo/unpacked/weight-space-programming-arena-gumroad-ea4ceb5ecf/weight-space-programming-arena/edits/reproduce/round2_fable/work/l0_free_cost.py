import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
from wsp import Edits, free_vdims, P1
np.set_printoptions(precision=4, suppress=True, linewidth=250)
E = emb(); c = cap("nn_orig"); N = len(c["sl"])
def fresh_heads(l):
    lw = layer_weights(l); Z = []
    for i in range(N):
        x = layer_in(c, i, l); mid, al, z, sc = attn_mid(x, lw, True); Z.append(z[1:])
    return torch.cat(Z), lw          # (n,16,128)
for l, groups in [(0, [1, 2, 6])]:
    Zf, lw = fresh_heads(l)
    for g in groups:
        for nf in [1, 2, 4]:
            ed = Edits(); freed, share = free_vdims(ed, l, g, nf, verbose=False)
            Wv = ed.L(l, "self_attn.v_proj.weight"); Wo = ed.L(l, "self_attn.o_proj.weight")
            # fresh test: head outputs with re-based+freed V/O vs original, same attention (exact reparam except freed dims)
            ha, hb = 2 * g, 2 * g + 1; tot = 0; err = 0
            Vo = lw["Wv"][g * 128:(g + 1) * 128]; Vn = Wv[g * 128:(g + 1) * 128]
            Tm = Vn @ torch.linalg.pinv(Vo)                       # V' = T V  (rows freed -> zero rows)
            for h in (ha, hb):
                z = Zf[:, h, :]; o0 = z @ lw["Wo"][:, h * 128:(h + 1) * 128].T; o1 = (z @ Tm.T) @ Wo[:, h * 128:(h + 1) * 128].T
                tot += float((o0 ** 2).sum()); err += float(((o1 - o0) ** 2).sum())
            # bf16 rounding of the re-based matrices
            Vb = Vn.to(torch.bfloat16).double(); errb = 0
            Tb = Vb @ torch.linalg.pinv(Vo)
            for h in (ha, hb):
                z = Zf[:, h, :]; o0 = z @ lw["Wo"][:, h * 128:(h + 1) * 128].T; o1 = (z @ Tb.T) @ Wo[:, h * 128:(h + 1) * 128].to(torch.bfloat16).double().T
                errb += float(((o1 - o0) ** 2).sum())
            print(f"L{l} group {g} (heads {ha},{hb}) free {nf}: in-sample removed energy share {share:.2e} (amp {np.sqrt(share)*100:.2f}%) | fresh tokens: relative output error float64 {np.sqrt(err/tot)*100:.2f}%  with bf16-rounded V'/O' {np.sqrt(errb/tot)*100:.2f}% | freed {freed}")
