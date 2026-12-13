"""STAGE A: gate chain + exact continuation-token flags.
  L0 attn : exact token flags through unedited heads (stolen value dims only; NO query/key edits):
              p_I  = "this token is ITY"         (self-reading head 3)
              p_a  = "previous token is PAR"     (head 4, which at ITY attends to the token before)
  L0 MLP  : soft AND   c_G = [ITY] & [PAR right before]                       (homogeneous saturating pair)
            hard typed flags p_E / p_OD / p_Z at exact tokens E / OD / {VEN, D, <|endoftext|>}   (universal-bias floor)
  L1 MLP  : hard stage -> GATE/SINK carrier  M_K * d_K  at the ITY position   (universal-bias floor)
  L4 attn : universal broadcast of the gate from the carrier key (3 boosted key dims; natural queries untouched)
All synthesis is closed-form (LCMV filters, exact layer-0 attention algebra). No gradients."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
from attn_lib import attn_scores, layer_weights
np.set_printoptions(precision=3, suppress=True, linewidth=220)
t = tok()
dirs = dict(np.load(DES / "dirs.npz"))
P = {k: torch.tensor(v) for k, v in dirs.items()}
PARAMS = dict(A_I=3.0, A_a=3.0, A_t=4.0, A0=12.0, M_K=8000.0, A_g=16.0, lam4=3.3, L4_dims=[102, 36, 107], L4_head=0)
FLAGS0 = ["p_I", "p_a", "p_E", "p_OD", "p_Z"]
FORMAT = [TOK[k] for k in ["IM_START", "USER", "NL", "PAR", "ITY", "COLON", "SP", "D0", "D1", "IM_END", "ASSISTANT", "THINK", "NLNL", "ETHINK", "E", "VEN", "OD", "D", "EOT"]]

def build(ed, verbose=True):
    info = {"params": PARAMS}
    say = print if verbose else (lambda *a, **k: None)
    E = eh.load_original("model.embed_tokens.weight").double()
    NV = len(t)
    g1 = eh.load_original("model.layers.0.input_layernorm.weight").double()
    Eh = g1 * E / E.pow(2).mean(1, keepdim=True).sqrt()
    Cemb = Eh.T @ Eh / Eh.shape[0]
    Cinv = torch.linalg.inv(Cemb + 1e-4 * torch.trace(Cemb) / D * torch.eye(D, dtype=torch.float64))
    def lcmv(targets, nulls):
        A = Eh[list(targets) + list(nulls)].T
        b = torch.zeros(A.shape[1], dtype=torch.float64); b[:len(targets)] = 1.0
        CiA = Cinv @ A; G = A.T @ CiA
        return CiA @ torch.linalg.solve(G + 1e-9 * torch.trace(G) / G.shape[0] * torch.eye(G.shape[0], dtype=torch.float64), b)
    def tok_filter(targets, nconf=120):
        nulls = [x for x in FORMAT + list(range(15, 25)) if x not in targets]
        f = lcmv(targets, nulls); r = Eh @ f; r[targets] = 0
        nulls = [x for x in dict.fromkeys(nulls + [int(i) for i in torch.argsort(r.abs(), descending=True)[:nconf]]) if x not in targets]
        f = lcmv(targets, nulls); r = Eh @ f; rr = r.clone(); rr[targets] = 0
        return f, dict(rms=round(float(rr.pow(2).mean().sqrt()), 4), max=round(float(rr.abs().max()), 3), n_null=len(nulls))
    f_PAR, st = tok_filter([TOK["PAR"]]); say("L0 attn filter PAR:", st)
    f_ITY, st = tok_filter([TOK["ITY"]]); say("L0 attn filter ITY:", st)
    # ---- stolen value dims at layer 0 (group 1 = heads 2,3 ; group 2 = heads 4,5)
    Wv = ed.L(0, "self_attn.v_proj.weight"); Wo = ed.L(0, "self_attn.o_proj.weight")
    en1 = vdim_energy(0, 1); en2 = vdim_energy(0, 2)
    v1 = int(np.argsort(en1)[0]); v2 = int(np.argsort(en2)[0])
    say(f"L0 stolen v dims: group1 dim {v1} (energy share {en1[v1]/en1.sum():.4f}), group2 dim {v2} ({en2[v2]/en2.sum():.4f})")
    info["l0_vdims"] = {"g1": v1, "g2": v2}
    for g, v, f, host, sib, pname, amp in [(1, v1, f_ITY, 3, 2, "p_I", PARAMS["A_I"]), (2, v2, f_PAR, 4, 5, "p_a", PARAMS["A_a"])]:
        Wv[g * 128 + v, :] = f
        Wo[:, host * 128 + v] = amp * P[pname]
        Wo[:, sib * 128 + v] = 0.0
    # ---- exact layer-0 attention of the two hosts in the PARITY prefix (weights only)
    lw0 = layer_weights(0)
    ids = [TOK["IM_START"], TOK["USER"], TOK["NL"], TOK["PAR"], TOK["ITY"], TOK["COLON"], TOK["SP"], TOK["D1"]]
    sc, _, _, _ = attn_scores(E[ids], lw0); al = torch.softmax(sc, -1)
    a_self_ITY = float(al[3, 4, 4]); a_par = float(al[4, 4, 3])
    say(f"exact natural L0 attention at ITY: head3 ->self {a_self_ITY:.4f}; head4 ->PAR {a_par:.4f}")
    amp_I = a_self_ITY * PARAMS["A_I"]; amp_a = a_par * PARAMS["A_a"]
    # ---- layer-0 MLP: neurons
    en0, mx0 = neuron_energy(0)
    n0 = [int(i) for i in np.argsort(en0)[:12]]
    info["l0_neurons"] = n0
    say("L0 stolen neurons", n0, "total energy share %.2e" % (en0[n0].sum() / en0.sum()))
    Wg = ed.L(0, "mlp.gate_proj.weight"); Wu = ed.L(0, "mlp.up_proj.weight"); Wd = ed.L(0, "mlp.down_proj.weight")
    Y0, meta0, nr0 = nat_streams(0, "mlp")
    g2_0 = gamma(0, "mlp"); X0 = Y0 * g2_0
    # stage 1 at ITY
    j_ity = [j for j, m in enumerate(meta0) if m[0] == 0 and m[1] == 4][0]; assert meta0[j_ity][2] == TOK["ITY"]
    h_nat = Y0[j_ity] * nr0[j_ity] / np.sqrt(D)
    h = h_nat + amp_I * dirs["p_I"] + amp_a * dirs["p_a"]
    rho_I = reader(0, "mlp", dirs["p_I"], [dirs[k] for k in FLAGS0 if k != "p_I"])
    rho_a = reader(0, "mlp", dirs["p_a"], [dirs[k] for k in FLAGS0 if k != "p_a"])
    xh = g2_0 * h * np.sqrt(D) / np.linalg.norm(h)
    I_nom = float(rho_I @ xh); a_nom = float(rho_a @ xh)
    say(f"stage1 @ITY: |h_nat| {np.linalg.norm(h_nat):.2f} |h| {np.linalg.norm(h):.2f} I_nom {I_nom:.2f} a_nom {a_nom:.2f}; natural reader noise (in-sample) std I {reader_noise(0,'mlp',rho_I).std():.3f} a {reader_noise(0,'mlp',rho_a).std():.3f}")
    B, kap, dl = 40.0, 0.4, 0.15
    rI = torch.tensor(rho_I / I_nom); ra = torch.tensor(rho_a / a_nom)
    for n, sgn, th in [(n0[0], +1.0, kap - dl), (n0[1], -1.0, kap + dl)]:
        Wg[n, :] = B * (ra - th * rI); Wu[n, :] = rI; Wd[:, n] = sgn * (PARAMS["A0"] / (2 * B * dl)) * P["c_G"]
    # hard typed flags for the continuation tokens (exact embedding direction, natural L0-mid noise suppressed, universal floor)
    u0 = universal_reader(0, "mlp", [dirs[k] for k in FLAGS0])
    nu0 = X0 @ u0; keep0 = np.array([m[1] > 0 for m in meta0])
    say(f"L0-mid universal reader: mean {nu0[keep0].mean():.3f} min {nu0[keep0].min():.3f} max {nu0[keep0].max():.3f} (in-sample; held-out CV gave 0.985+-0.044, min 0.65)")
    C0 = X0.T @ X0 / len(X0); C0 = C0 + 0.05 * np.trace(C0) / D * np.eye(D)
    g2t = torch.tensor(g2_0); Ev = (g2t * E).numpy()                                  # gamma2-weighted embeddings (all rows)
    p0 = X0[[j for j, m in enumerate(meta0) if m[1] == 0][0]]
    def mid_filter(tid, nconf=80):
        base = [x for x in FORMAT + list(range(15, 25)) if x != tid]
        def solve(nulls):
            A = np.stack([Ev[tid]] + [Ev[x] for x in nulls] + [g2_0 * dirs[k] for k in FLAGS0] + [p0], 1)
            b = np.zeros(A.shape[1]); b[0] = 1.0
            CiA = np.linalg.solve(C0, A); G = A.T @ CiA
            return CiA @ np.linalg.solve(G + 1e-10 * np.trace(G) / len(G) * np.eye(len(G)), b)
        f = solve(base); r = Ev[:NV] @ f; r[tid] = 0
        nulls = list(dict.fromkeys(base + [int(i) for i in np.argsort(-r)[:nconf]]))    # only POSITIVE look-alikes matter (hard threshold)
        f = solve(nulls); r = Ev[:NV] @ f; r[tid] = 0
        worst = [(int(i), t.decode([int(i)]), round(float(r[i]), 3)) for i in np.argsort(-r)[:5]]
        return f, dict(max_pos=round(float(r.max()), 3), rms=round(float(np.sqrt((r ** 2).mean())), 4), worst_pos=worst, nat_noise_std=round(float((X0 @ f).std() * 10 / np.sqrt(D)), 4))
    T_NOM = np.sqrt(D) / 10.0                      # normalised response of the target at a typical L0-mid norm of 10
    Bt, tht, dlt = 30.0, 0.45, 0.15
    pairs = [("E", "p_E"), ("OD", "p_OD"), ("VEN", "p_Z"), ("D", "p_Z"), ("EOT", "p_Z")]
    ru0 = torch.tensor(u0)
    for k, (tname, pname) in enumerate(pairs):
        f, st = mid_filter(TOK[tname]); say(f"L0 MLP hard type filter {tname}: {st}")
        ft = torch.tensor(f / T_NOM)
        na, nb = n0[2 + 2 * k], n0[3 + 2 * k]
        for n, sgn, th in [(na, +1.0, tht - dlt), (nb, -1.0, tht + dlt)]:
            Wg[n, :] = Bt * (ft - th * ru0); Wu[n, :] = ft; Wd[:, n] = sgn * (PARAMS["A_t"] / (2 * Bt * dlt)) * P[pname]
    # ---- stage 2 (layer-1 MLP) at ITY : GATE / SINK carrier
    Y1, meta1, nr1 = nat_streams(1, "mlp")
    j1 = [j for j, m in enumerate(meta1) if m[0] == 0 and m[1] == 4][0]
    x1_nat = Y1[j1] * nr1[j1] / np.sqrt(D)
    x1 = x1_nat + PARAMS["A0"] * dirs["c_G"] + amp_I * dirs["p_I"] + amp_a * dirs["p_a"]
    priv1 = FLAGS0 + ["c_G"]
    rho_c = reader(1, "mlp", dirs["c_G"], [dirs[k] for k in priv1 if k != "c_G"])
    u1 = universal_reader(1, "mlp", [dirs[k] for k in priv1])
    g2_1 = gamma(1, "mlp")
    xh1 = g2_1 * x1 * np.sqrt(D) / np.linalg.norm(x1)
    c_nom = float(rho_c @ xh1); u_ity = float(u1 @ xh1)
    nc = reader_noise(1, "mlp", rho_c); nu = reader_noise(1, "mlp", u1)
    keep = np.array([m[1] > 0 for m in meta1])
    say(f"stage2 @ITY: |x1_nat| {np.linalg.norm(x1_nat):.2f} |x1| {np.linalg.norm(x1):.2f} c_nom {c_nom:.2f} u(ITY) {u_ity:.3f} | natural c-noise std {nc.std():.3f} max {np.abs(nc).max():.2f}; u (pos>0) min {nu[keep].min():.3f} max {nu[keep].max():.3f}")
    en1n, mx1 = neuron_energy(1)
    n1 = [int(i) for i in np.argsort(en1n)[:2]]
    info["l1_neurons"] = n1
    Wg1 = ed.L(1, "mlp.gate_proj.weight"); Wu1 = ed.L(1, "mlp.up_proj.weight"); Wd1 = ed.L(1, "mlp.down_proj.weight")
    B2, th2, dl2 = 80.0, 0.5, 0.2
    rc = torch.tensor(rho_c / c_nom); ru = torch.tensor(u1)
    out_nom = silu(B2 * (1 - (th2 - dl2) * u_ity)) - silu(B2 * (1 - (th2 + dl2) * u_ity))
    for n, sgn, th in [(n1[0], +1.0, th2 - dl2), (n1[1], -1.0, th2 + dl2)]:
        Wg1[n, :] = B2 * (rc - th * ru); Wu1[n, :] = rc; Wd1[:, n] = sgn * (PARAMS["M_K"] / out_nom) * P["d_K"]
    say(f"   stage2 pair output at ITY {out_nom:.2f}; worst natural gate pre-activation {B2 * (np.abs(nc).max() / c_nom - (th2 - dl2) * nu[keep].min()):.1f} (hard off)")
    # ---- layer-4 universal broadcast from the GATE carrier
    l, h0 = 4, PARAMS["L4_head"]; g0 = h0 // 2
    dims4, lam = PARAMS["L4_dims"], PARAMS["lam4"]
    kn = ed.L(l, "self_attn.k_norm.weight"); Wk = ed.L(l, "self_attn.k_proj.weight"); Wv4 = ed.L(l, "self_attn.v_proj.weight"); Wo4 = ed.L(l, "self_attn.o_proj.weight")
    lw4 = layer_weights(l)
    Y4, meta4, nr4 = nat_streams(l, "attn")
    X4 = torch.tensor(Y4 * gamma(l, "attn"))
    q = (X4 @ lw4["Wq"].T).view(-1, 16, 128)[:, h0, :]; q = lw4["qn"] * q / q.pow(2).mean(-1, keepdim=True).sqrt()
    keep4 = torch.tensor([m[1] > 0 for m in meta4])
    w = (q[keep4][:, dims4].mean(0) * lw4["kn"][dims4]); uk = w / w.norm()
    per_lam = (q[keep4][:, dims4] * lw4["kn"][dims4]) @ uk
    say(f"L4 broadcast: host head {h0}, dims {dims4}, key dir {uk.numpy()}, score per unit boost: mean {float(per_lam.mean()):.2f} min {float(per_lam.min()):.2f} max {float(per_lam.max()):.2f}; lam={lam} -> S in [{lam*float(per_lam.min()):.1f}, {lam*float(per_lam.max()):.1f}]")
    K_nat = float((X4 @ lw4["Wk"].T).view(-1, 8, 128)[:, g0, :].norm(dim=1).median())
    rho_K = reader(l, "attn", dirs["d_K"], [dirs[k] for k in priv1])
    nK = reader_noise(l, "attn", rho_K)
    say(f"   rho_K natural noise at L4 attn input: std {nK.std():.3f} max {np.abs(nK).max():.2f}; natural key norm {K_nat:.2f}")
    for d in dims4:
        kn[d] = kn[d] * lam
        for g in range(8):
            Wk[g * 128 + d, :] = Wk[g * 128 + d, :] / lam
    g1_4 = torch.tensor(gamma(l, "attn")); rK = torch.tensor(rho_K)
    rows = slice(g0 * 128, (g0 + 1) * 128)
    Wk[rows, :] = Wk[rows, :] - torch.outer(Wk[rows, :] @ (g1_4 * P["d_K"]), rK)
    Ck = 3.0 * K_nat / 45.0
    for j, d in enumerate(dims4):
        Wk[g0 * 128 + d, :] = Wk[g0 * 128 + d, :] + Ck * float(uk[j]) * rK
    en4 = vdim_energy(l, g0); v4 = int(np.argsort(en4)[0])
    say(f"   L4 group {g0} stolen v dim {v4} (energy share {en4[v4]/en4.sum():.4f})")
    info["l4"] = dict(vdim=v4, uk=uk.tolist(), K_nat=K_nat)
    Wv4[g0 * 128 + v4, :] = rK
    Wo4[:, h0 * 128 + v4] = (PARAMS["A_g"] / 45.2) * P["p_g"]
    Wo4[:, (h0 ^ 1) * 128 + v4] = 0.0
    np.savez(DES / "stage_a_readers.npz", rho_I=rho_I, rho_a=rho_a, rho_c=rho_c, u0=u0, u1=u1, rho_K=rho_K, I_nom=I_nom, a_nom=a_nom, c_nom=c_nom, u_ity=u_ity)
    json.dump(info, open(DES / "stage_a_info.json", "w"), indent=1)
    return info

if __name__ == "__main__":
    ed = Edits()
    build(ed)
    if "--save" in sys.argv:
        eh.clear_all_edits(RUN_DIR)
        ed.save()
        d = eh.diff_summary(RUN_DIR)
        print("SAVED. tensors edited:", d["tensors_edited"], "weights changed:", d["total_weights_changed_bf16"], "pct of model:", d["pct_of_model_weights"])
