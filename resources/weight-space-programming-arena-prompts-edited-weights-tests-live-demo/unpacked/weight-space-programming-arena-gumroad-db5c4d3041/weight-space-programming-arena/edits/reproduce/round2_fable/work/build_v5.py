"""Compiled parity circuit for Qwen3-1.7B, v5.  Closed-form weight synthesis only (no gradients, no model instantiation).

Changes vs v4 (all motivated by out-of-sample measurements on fresh normal prompts and teacher-forced assistant-turn text):
  * every natural statistic (readers, universal bias, re-basis, neuron choice) is pooled over three unedited captures (4,118 tokens)
  * L0: all token typing goes through the VALUE path of the self-attending head 3 / previous-token head 2 with population-exact (whole vocabulary) LCMV filters;
        the three hard typed MLP neurons are gone, the soft AND reads two private flags
  * L4: broadcast key gain cut 10x (carrier purity unchanged, natural keys barely move)
  * tree / readout: host heads chosen for minimal natural fetched noise (sink-attending heads), Q/K carrier gains cut 4x, universal-bias floors raised per layer,
        thresholds re-centred on the measured carrier-side values, readout write reduced 10x
Pipeline:
  L0 attn : p_a = "token before me is PAR" (head 2), p_I / p_E / p_OD / p_Z = "I am ITY / E / OD / {VEN,D}" (head 3)
  L0 MLP  : c_G = soft AND(p_I, p_a)
  L1 MLP  : GATE carrier M*d_K at ITY (hard, universal-bias floor)
  L4 attn : broadcast of the gate flag p_g ;  L4 MLP : soft typed AND -> c_B0,c_B1,c_F,c_N,c_VEN,c_D,c_Z
  L5 MLP  : hard stage -> carriers M*d_B (+-A_s*d_s), M*d_N, M*d_F ; continuation answers M_out*u_tok
  L6,7,9,10,11 : XOR-doubling tree ;  L13 : readout
"""
import sys, json, itertools
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp5 import *
import wsp5
from attn_lib import attn_scores, layer_weights, rope, rmsnorm
import kernel_design as KD
import probe_lib as PL
np.set_printoptions(precision=3, suppress=True, linewidth=220)
t = tok(); NV = len(t)
dirs = dict(np.load(DES / "dirs.npz")); ALLP = list(dirs.keys())
P = {k: torch.tensor(v) for k, v in dirs.items()}
OUT = {k: v.numpy() for k, v in torch.load(DES / "outdirs.pt").items()}
FORMAT = [TOK[k] for k in ["IM_START", "USER", "NL", "PAR", "ITY", "COLON", "SP", "D0", "D1", "IM_END", "ASSISTANT", "THINK", "NLNL", "ETHINK", "E", "VEN", "OD", "D", "EOT"]]
VARIANTS = [15, 16, 35, 36, 56, 67, 68, 198, 220, 294, 347, 382, 384, 422, 468, 487, 506, 647, 715, 953, 1037, 1346, 1406, 1447, 1496, 1732, 2069, 3333, 4103, 4270, 4272, 7418, 8700, 10322, 13159, 14556, 16567, 16788, 26081, 26657, 41022, 49615, 52732, 55036, 67389, 94368]
PR = dict(A_a=3.0, A_I=3.0, A_t=6.0, A_ts=2.5, A0=20.0, beta_freq=3.0, th_t=0.65, dl_t=0.15, M=8000.0, A_g=48.0, A_g_cap=16.0, lam4=3.3, L4_dims=[102, 36, 107], L4_head=0, Ck_fac=0.3,
          A_c=200.0, A_s=8000.0, A_f=200.0, A_fr=200.0, M_out=4.0e5, M_read=4.0e4, tree_layers=[6, 7, 9, 10, 11], read_layer=13, NB=32, qk_gain=0.5,
          thu={"6": 90.0, "7": 80.0, "9": 60.0, "10": 55.0, "11": 45.0, "13": 40.0}, par_tags=("p2", "p3", "par_v5f"), l5_tag="par_v5f", A_c_cap=200.0, ratio_p=2.2, th_p=0.95, dl_p=0.2, a_N=0.45, typing_wn=0.0)
CALF = DES / "calib_v5.json"
CAL = json.load(open(CALF)) if CALF.exists() else {}
INFO = {"params": PR}
RD = {}
_rc = {}
def R(l, kind, name, ridge=0.05, extra=()):
    key = (l, kind, name, len(extra))
    if key not in _rc:
        nulls = [dirs[k] for k in ALLP if k != name] + list(OUT.values())
        _rc[key] = reader(l, kind, dirs[name], nulls, ridge=ridge, extra_null_xhat=extra)
    return _rc[key]
CNF = DES / "carrier_nulls.npz"
CN = dict(np.load(CNF)) if CNF.exists() else {}
def cnull(l): return list(CN[f"L{l}"]) if f"L{l}" in CN else []
def U(l, extra=()):
    key = (l, "u", len(extra))
    if key not in _rc: _rc[key] = universal_reader(l, "mlp", [dirs[k] for k in ALLP] + list(OUT.values()), extra_null_xhat=extra)
    return _rc[key]
def T_(x): return torch.tensor(np.asarray(x, dtype=np.float64))
def sat_pair(Wg, Wu, Wd, n_hi, n_lo, B, row_z, row_ref, th, dl, up, out_vec, out_nom):
    """two neurons:  [silu(B(z-(th-dl)*ref)) - silu(B(z-(th+dl)*ref))] * up  -> out_vec (out_nom = pair output at the nominal ON point)"""
    Wg[n_hi, :] = B * (row_z - (th - dl) * row_ref); Wg[n_lo, :] = B * (row_z - (th + dl) * row_ref)
    Wu[n_hi, :] = up; Wu[n_lo, :] = up
    Wd[:, n_hi] = out_vec / out_nom; Wd[:, n_lo] = -out_vec / out_nom
def sat_pair_rel(Wg, Wu, Wd, n_hi, n_lo, B, row_z, row_ref, a, dlp, up, out_vec, out_nom):
    """[silu(B(z - a*ref)) - silu(B((1-2*dlp)*z - a*ref))] * up : saturated difference = 2*B*dlp*z  (independent of the floor reference)"""
    Wg[n_hi, :] = B * (row_z - a * row_ref); Wg[n_lo, :] = B * ((1 - 2 * dlp) * row_z - a * row_ref)
    Wu[n_hi, :] = up; Wu[n_lo, :] = up
    Wd[:, n_hi] = out_vec / out_nom; Wd[:, n_lo] = -out_vec / out_nom
def flip_pair(Wg, Wu, Wd, n_hi, n_lo, B, row_z, row_b, row_ref, th, dl, up, out_vec, out_nom):
    """two neurons with the logic threshold on the carrier reader b and the saturation width on a separate reference:
         [silu(B(z - th*b + dl*ref)) - silu(B(z - th*b - dl*ref))] * up ;  saturated difference = 2*B*dl*ref"""
    Wg[n_hi, :] = B * (row_z - th * row_b + dl * row_ref); Wg[n_lo, :] = B * (row_z - th * row_b - dl * row_ref)
    Wu[n_hi, :] = up; Wu[n_lo, :] = up
    Wd[:, n_hi] = out_vec / out_nom; Wd[:, n_lo] = -out_vec / out_nom
def single(Wg, Wu, Wd, n, B, row_z, row_ref, a, up, out_vec, out_nom):
    Wg[n, :] = B * (row_z - a * row_ref); Wu[n, :] = up; Wd[:, n] = out_vec / out_nom
def nat_keep(meta): return np.array([m[2] > 0 for m in meta])
def lw_ed(ed, l):
    """layer weights of the in-progress edit, rounded to bf16 exactly as the grader will cast them"""
    return layer_weights(l, lambda n: ed.cur(n).to(torch.bfloat16).double())
def p1_stream(l, kind, prompt, pos, expect_tok=None):
    d = nat_load("p1", l); m = d["meta"]; j = int(np.nonzero((m[:, 0] == prompt) & (m[:, 1] == pos))[0][0])
    if expect_tok is not None: assert int(m[j, 2]) == expect_tok
    y = d["ya" if kind == "attn" else "ym"][j].astype(np.float64); n = float(d["na" if kind == "attn" else "nm"][j])
    return y * n / np.sqrt(D)                                   # raw stream

# =====================================================================================================================  STAGE A
def stage_a(ed, say=print):
    E = PL.emb(); g1 = eh.load_original("model.layers.0.input_layernorm.weight").double()
    Eh = g1 * E / E.pow(2).mean(1, keepdim=True).sqrt()
    Cemb = Eh[:NV].T @ Eh[:NV] / NV
    # frequency-aware objective: whole-vocabulary covariance + the token types that actually occur in the pooled natural captures (weighted by their counts)
    from collections import Counter
    cnt = Counter()
    for tag in wsp5.POOL:
        mm = nat_load(tag, 0)["meta"]; cnt.update(int(x) for x in mm[mm[:, 1] > 0, 2])
    idc = torch.tensor(list(cnt.keys())); wc = torch.tensor([float(v) for v in cnt.values()], dtype=torch.float64)
    Cfreq = (Eh[idc] * wc[:, None]).T @ Eh[idc] / wc.sum()
    Cobj = Cemb + PR["beta_freq"] * Cfreq * (torch.trace(Cemb) / torch.trace(Cfreq))
    Cinv = torch.linalg.inv(Cobj + 1e-4 * torch.trace(Cobj) / D * torch.eye(D, dtype=torch.float64))
    def lcmv(targets, nulls):
        A = Eh[list(targets) + list(nulls)].T
        b = torch.zeros(A.shape[1], dtype=torch.float64); b[:len(targets)] = 1.0
        CiA = Cinv @ A; G = A.T @ CiA
        return CiA @ torch.linalg.solve(G + 1e-9 * torch.trace(G) / G.shape[0] * torch.eye(G.shape[0], dtype=torch.float64), b)
    base = list(dict.fromkeys(FORMAT + list(range(15, 25)) + VARIANTS))
    def vfilter(targets, name):
        nulls = [x for x in base if x not in targets]
        f = lcmv(targets, nulls); r = Eh[:NV] @ f; r[targets] = 0
        nulls = [x for x in dict.fromkeys(nulls + [int(i) for i in torch.argsort(r.abs(), descending=True)[:160]]) if x not in targets]
        f = lcmv(targets, nulls); r = Eh[:NV] @ f; r[targets] = 0
        top = torch.argsort(r.abs(), descending=True)[:6]
        rn = r[idc]; rn_rms = float(((rn ** 2 * wc).sum() / wc.sum()).sqrt())
        say(f"[A] L0 value filter {name}: sidelobes over the whole vocabulary: rms {float(r.pow(2).mean().sqrt()):.4f} max |.| {float(r.abs().max()):.3f} max positive {float(r.max()):.3f}; on pooled natural text (count weighted) rms {rn_rms:.4f}; worst look-alikes {[(t.decode([int(i)]), round(float(r[i]), 2)) for i in top]}")
        return f
    f_PAR = vfilter([TOK["PAR"]], "PAR"); f_I = vfilter([TOK["ITY"]], "ITY"); f_E = vfilter([TOK["E"]], "E"); f_OD = vfilter([TOK["OD"]], "OD"); f_Z = vfilter([TOK["VEN"], TOK["D"]], "VEN|D")
    # ---- L0 group 1 (head 2 = previous-token head, head 3 = self head): free five value dims by exact re-basis (population-aware whitening)
    g = 1; Vg = eh.load_original("model.layers.0.self_attn.v_proj.weight").double()[g * 128:(g + 1) * 128]
    S_pop = (Vg @ Cemb @ Vg.T).numpy()
    freed, share = free_vdims(ed, 0, g, 5, S_extra=S_pop, w_extra=0.5)
    Wv = ed.L(0, "self_attn.v_proj.weight"); Wo = ed.L(0, "self_attn.o_proj.weight")
    plan = [(f_PAR, 2, PR["A_a"], "p_a"), (f_I, 3, PR["A_I"], "p_I"), (f_E, 3, PR["A_ts"], "p_E"), (f_OD, 3, PR["A_ts"], "p_OD"), (f_Z, 3, PR["A_ts"], "p_Z")]
    for v, (f, host, amp, pname) in zip(freed, plan):
        Wv[g * 128 + v, :] = f
        Wo[:, host * 128 + v] = amp * P[pname]; Wo[:, (host ^ 1) * 128 + v] = 0.0
    # ---- exact edited L0 attention on the fixed prefix and on the answer-continuation contexts (closed-form function of token embeddings)
    lw0 = lw_ed(ed, 0)
    ids = [TOK["IM_START"], TOK["USER"], TOK["NL"], TOK["PAR"], TOK["ITY"], TOK["COLON"], TOK["SP"], TOK["D1"]]
    mid, al, z, sc = PL.attn_mid(E[ids], lw0, True)
    amp_a = float(al[2, 4, 3]) * PR["A_a"]; amp_I = float(al[3, 4, 4]) * PR["A_I"]
    say(f"[A] exact L0 attention at ITY: head2 ->PAR {float(al[2,4,3]):.4f} (p_a amplitude {amp_a:.3f}); head3 ->self {float(al[3,4,4]):.4f} (p_I amplitude {amp_I:.3f})")
    g2_0 = gamma(0, "mlp"); h = mid[4].numpy(); xh = g2_0 * h * np.sqrt(D) / np.linalg.norm(h)
    say(f"[A]    flags actually present in the exact edited mid-stream at ITY: p_a {float(mid[4] @ P['p_a']):.3f} p_I {float(mid[4] @ P['p_I']):.3f} | at PAR: p_a {float(mid[3] @ P['p_a']):.3f} p_I {float(mid[3] @ P['p_I']):.3f} | at ':' p_a {float(mid[5] @ P['p_a']):.3f} p_I {float(mid[5] @ P['p_I']):.3f}")
    rho_a = R(0, "mlp", "p_a"); rho_I = R(0, "mlp", "p_I")
    a_nom = float(rho_a @ xh); I_nom = float(rho_I @ xh)
    n0, sh0, mx0 = pick_neurons(0, 8)
    say(f"[A] L0 reused neurons {n0}: natural energy share {sh0:.2e}, max natural written norm {mx0:.3f}")
    Wg = ed.L(0, "mlp.gate_proj.weight"); Wu = ed.L(0, "mlp.up_proj.weight"); Wd = ed.L(0, "mlp.down_proj.weight")
    ra = T_(rho_a / a_nom); rI = T_(rho_I / I_nom)
    sat_pair(Wg, Wu, Wd, n0[0], n0[1], 40.0, ra, rI, 0.4, 0.15, rI, PR["A0"] * P["c_G"], 2 * 40.0 * 0.15)
    X0, meta0, _ = nat_xhat(0, "mlp"); k0_ = nat_keep(meta0)
    na = X0[k0_] @ rho_a / a_nom; nI = X0[k0_] @ rho_I / I_nom
    say(f"[A] stage1 @ITY: p_a reads {a_nom:.2f}, p_I reads {I_nom:.2f} (xhat units); reader noise on pooled natural tokens relative to nominal: p_a std {na.std():.3f} max {np.abs(na).max():.3f} | p_I std {nI.std():.3f} max {np.abs(nI).max():.3f}")
    # ---- hard typed flags: the weak value-path flag of the self head (exact, population-controlled) is boosted to A_t only where it is really present
    u0 = U(0); ru0 = T_(u0)
    rng = np.random.default_rng(11); ctx = {k: [] for k in ("p_E", "p_OD", "p_Z")}; uu = []
    def seq(bits, tail):
        ids_ = [TOK["IM_START"], TOK["USER"], TOK["NL"], TOK["PAR"], TOK["ITY"], TOK["COLON"]]
        for b_ in bits: ids_ += [TOK["SP"], TOK["D1"] if b_ else TOK["D0"]]
        return ids_ + [TOK["IM_END"], TOK["NL"], TOK["IM_START"], TOK["ASSISTANT"], TOK["NL"], TOK["THINK"], TOK["NLNL"], TOK["ETHINK"], TOK["NLNL"]] + tail
    rdr = {k: R(0, "mlp", k) for k in ctx}
    for n_ in [4, 5, 6, 8, 11, 14, 16, 17, 20, 25, 32]:
        for rep in range(3):
            bits = rng.integers(0, 2, n_).tolist()
            for tail, names in [([TOK["E"], TOK["VEN"]], ["p_E", "p_Z"]), ([TOK["OD"], TOK["D"]], ["p_OD", "p_Z"])]:
                ids_ = seq(bits, tail); m_ = PL.attn_mid(E[ids_], lw0); Tn = len(ids_)
                for pos, nm in zip((Tn - 2, Tn - 1), names):
                    xx = g2_0 * m_[pos].numpy() * np.sqrt(D) / float(m_[pos].norm()); ctx[nm].append(float(rdr[nm] @ xx)); uu.append(float(u0 @ xx))
                # the other typed readers at these positions must stay silent
                for pos in (Tn - 2, Tn - 1):
                    xx = g2_0 * m_[pos].numpy() * np.sqrt(D) / float(m_[pos].norm())
    u_true = float(np.median(uu))
    k = 2
    for pname in ("p_E", "p_OD", "p_Z"):
        v_ = np.array(ctx[pname]); nom = float(v_.min())
        nat = (X0[k0_] @ rdr[pname]) / nom; un0 = X0[k0_] @ u0
        A_add = PR["A_t"] - PR["A_ts"] * 0.95
        sat_pair(Wg, Wu, Wd, n0[k], n0[k + 1], 100.0, T_(rdr[pname] / nom), ru0, PR["th_t"], PR["dl_t"], ru0, A_add * P[pname], 2 * 100.0 * PR["dl_t"] * u_true ** 2)
        say(f"[A] L0 hard typed flag {pname}: exact soft reading at the true tokens over {len(v_)} answer contexts: [{v_.min():.2f},{v_.max():.2f}] xhat units (ratio max/min {v_.max()/v_.min():.2f}); universal bias there [{min(uu):.3f},{max(uu):.3f}]; pooled natural tokens: reading/nominal std {nat.std():.3f} max {nat.max():.3f} -> worst natural gate {(100.0*(nat-(PR['th_t']-PR['dl_t'])*un0)).max():.1f}")
        k += 2
    INFO["l0"] = dict(neurons=n0, vdims=freed, group=g, amp_a=amp_a, amp_I=amp_I)
    # ---- L1 MLP stage 2: GATE carrier at ITY
    x1 = p1_stream(1, "mlp", 0, 4, TOK["ITY"]) + PR["A0"] * dirs["c_G"] + amp_a * dirs["p_a"] + amp_I * dirs["p_I"]
    g2_1 = gamma(1, "mlp"); xh1 = g2_1 * x1 * np.sqrt(D) / np.linalg.norm(x1)
    rho_c = R(1, "mlp", "c_G"); u1 = U(1)
    c_nom = float(rho_c @ xh1); u_ity = float(u1 @ xh1)
    X1, meta1, _ = nat_xhat(1, "mlp"); k1 = nat_keep(meta1); nc = X1[k1] @ rho_c / c_nom; nu = X1[k1] @ u1
    n1, sh1, mx1 = pick_neurons(1, 2)
    Wg1 = ed.L(1, "mlp.gate_proj.weight"); Wu1 = ed.L(1, "mlp.up_proj.weight"); Wd1 = ed.L(1, "mlp.down_proj.weight")
    B2, th2, dl2 = 80.0, 0.65, 0.15
    out_nom = silu(B2 * (1 - (th2 - dl2) * u_ity)) - silu(B2 * (1 - (th2 + dl2) * u_ity))
    rc = T_(rho_c / c_nom)
    sat_pair(Wg1, Wu1, Wd1, n1[0], n1[1], B2, rc, T_(u1), th2, dl2, rc, PR["M"] * P["d_K"], out_nom)
    say(f"[A] stage2 @ITY: c_G reads {c_nom:.2f}, universal bias at ITY {u_ity:.3f} -> gates {B2*(1-(th2-dl2)*u_ity):.1f}/{B2*(1-(th2+dl2)*u_ity):.1f}; pooled natural tokens: c-noise/nominal std {nc.std():.3f} max {np.abs(nc).max():.3f}, bias min {nu.min():.3f} -> worst natural gate {(B2*(nc-(th2-dl2)*nu)).max():.1f}; reused neurons {n1} (energy share {sh1:.1e}, max written {mx1:.3f})")
    INFO["l1"] = dict(neurons=n1)
    # ---- L4 universal broadcast
    l, h0 = 4, PR["L4_head"]; g0 = h0 // 2; dims4, lam = PR["L4_dims"], PR["lam4"]
    freed4, _ = free_vdims(ed, l, g0, 1); v4 = freed4[0]
    kn = ed.L(l, "self_attn.k_norm.weight"); Wk = ed.L(l, "self_attn.k_proj.weight"); Wv4 = ed.L(l, "self_attn.v_proj.weight"); Wo4 = ed.L(l, "self_attn.o_proj.weight")
    lw4 = layer_weights(l)
    Xn, meta4, _ = nat_xhat(l, "attn"); keep4 = nat_keep(meta4); X4 = T_(Xn)
    q = (X4 @ lw4["Wq"].T).view(-1, 16, 128)[:, h0, :]; q = lw4["qn"] * q / q.pow(2).mean(-1, keepdim=True).sqrt()
    kt = torch.tensor(keep4)
    w = (q[kt][:, dims4].mean(0) * lw4["kn"][dims4]); uk = w / w.norm()
    per_lam = (q[kt][:, dims4] * lw4["kn"][dims4]) @ uk
    K_nat = float((X4 @ lw4["Wk"].T).view(-1, 8, 128)[:, g0, :].norm(dim=1).median())
    rho_K = R(l, "attn", "d_K"); rK = T_(rho_K)
    x0 = T_(pos0_stream(l, "attn"))
    k0 = (lw4["Wk"] @ x0).view(8, 128)[g0]
    miss = float((1 - 1 / lam ** 2) * (k0[dims4] ** 2).sum()); b16 = float(k0[16]); e0 = np.sign(b16) * np.sqrt(b16 ** 2 + miss) - b16
    Cn = Xn[keep4].T @ Xn[keep4] / int(keep4.sum()); Cn = Cn + 0.05 * np.trace(Cn) / D * np.eye(D)
    g1_4 = gamma(l, "attn")
    A = np.stack([x0.numpy()] + [g1_4 * dirs[k] for k in ALLP], 1); b = np.zeros(A.shape[1]); b[0] = 1.0
    CiA = np.linalg.solve(Cn, A); sigma = CiA @ np.linalg.solve(A.T @ CiA, b)
    say(f"[A] L4 broadcast: host head {h0}, dims {dims4}, natural-query score per unit boost min {float(per_lam.min()):.2f} mean {float(per_lam.mean()):.2f} max {float(per_lam.max()):.2f} -> S in [{lam*float(per_lam.min()):.1f},{lam*float(per_lam.max()):.1f}]")
    say(f"[A]    sink key (pos 0) energy in boosted dims {float((k0[dims4]**2).sum()/ (k0**2).sum()):.3f}; compensation on dead key dim 16: {e0:.3f}; sink-detector response on pooled natural tokens: max |.| {np.abs(Xn[keep4] @ sigma).max():.3f}; d_K reader noise std {float((X4[kt] @ rK).std()):.3f} max {float((X4[kt] @ rK).abs().max()):.3f}")
    for d in dims4:
        kn[d] = kn[d] * lam
        for gg in range(8): Wk[gg * 128 + d, :] = Wk[gg * 128 + d, :] / lam
    Wk[g0 * 128 + 16, :] = Wk[g0 * 128 + 16, :] + e0 * T_(sigma)
    rows = slice(g0 * 128, (g0 + 1) * 128)
    Wk[rows, :] = Wk[rows, :] - torch.outer(Wk[rows, :] @ (T_(g1_4) * P["d_K"]), rK)
    Ck = PR["Ck_fac"] * K_nat / 45.0
    for j, d in enumerate(dims4): Wk[g0 * 128 + d, :] = Wk[g0 * 128 + d, :] + Ck * float(uk[j]) * rK
    Wv4[g0 * 128 + v4, :] = rK
    Wo4[:, h0 * 128 + v4] = (PR["A_g"] / 45.2) * P["p_g"]; Wo4[:, (h0 ^ 1) * 128 + v4] = 0.0
    INFO["l4"] = dict(vdim=v4, uk=uk.tolist(), group=g0)

# =====================================================================================================================  STAGE B
def p2_mids(l, tags=("p2", "p3")):
    """reconstructed mid-streams of captured PARITY-prefixed prompts (pass 2: 20 prompts, pass 3: 24 edge-case prompts, pass 12: 24 prompts with the answer teacher-forced)"""
    X, meta = [], []
    for ti, tag in enumerate(tags):
        mid = np.load(WORK / tag / f"mid{l}.npy", mmap_mode="r"); sl = np.load(WORK / tag / "seq_lens.npy"); tids = np.load(WORK / tag / "token_ids.npy")
        npar = 20 if tag == "p2" else 24
        for i in range(npar):
            T = int(sl[i]); X.append(np.asarray(mid[i, :T], dtype=np.float64)); meta += [(100 * ti + i, p, int(tids[i, p])) for p in range(T)]
    return np.concatenate(X), meta

def stage_b_and(ed, say=print):
    l = 4; g2 = gamma(l, "mlp")
    Xr, meta = p2_mids(4, tags=PR["par_tags"])
    Xr = Xr + (PR["A_g"] / PR["A_g_cap"] - 1.0) * np.outer(Xr @ dirs["p_g"], dirs["p_g"])      # every capture was made with a gate flag of amplitude A_g_cap
    nrm = np.linalg.norm(Xr, axis=1); Xh = g2 * Xr * np.sqrt(D) / nrm[:, None]
    pr = np.array([m[0] for m in meta]); ps = np.array([m[1] for m in meta]); tk = np.array([m[2] for m in meta])
    sel = ps >= 5
    classes = sorted(set(tk[sel].tolist()))
    mu = {c: Xh[sel & (tk == c)].mean(0) for c in classes}
    Sw = sum(((Xh[sel & (tk == c)] - mu[c]).T @ (Xh[sel & (tk == c)] - mu[c])) for c in classes) / sel.sum()
    Xn, meta4, _ = nat_xhat(l, "mlp"); keepn = nat_keep(meta4)
    Cn = Xn[keepn].T @ Xn[keepn] / keepn.sum()
    C = Sw + PR["typing_wn"] * Cn; C = C + 0.05 * np.trace(C) / D * np.eye(D)
    p0 = pos0_stream(l, "mlp")
    priv = [g2 * dirs[k] for k in ALLP] + [g2 * v for v in OUT.values()]
    def type_filter(c, Cm=C, mus=mu):
        A = np.stack([mus[c]] + [mus[o] for o in mus if o != c] + priv + [p0], 1)
        b = np.zeros(A.shape[1]); b[0] = 1.0
        CiA = np.linalg.solve(Cm, A); G = A.T @ CiA
        return CiA @ np.linalg.solve(G + 1e-10 * np.trace(G) / len(G) * np.eye(len(G)), b)
    tf = {nm: type_filter(TOK[nm]) for nm in ["D0", "D1", "NLNL"]}
    for nm, f in tf.items():
        r = Xh @ f; tg = r[sel & (tk == TOK[nm])]; ot = r[sel & (tk != TOK[nm])]; rn = Xn[keepn] @ f
        say(f"[B] L4 typing {nm}: in-sample target {tg.mean():.3f}+-{tg.std():.3f} [{tg.min():.2f},{tg.max():.2f}]  other parity tokens max {ot.max():.3f} min {ot.min():.3f}; pooled natural tokens: std {rn.std():.2f} max {rn.max():.2f}")
    cv = {nm: ([], []) for nm in ["D0", "D1", "NLNL"]}
    for fold in range(4):
        tr = sel & (pr % 4 != fold); te = sel & (pr % 4 == fold)
        mus = {c: Xh[tr & (tk == c)].mean(0) for c in classes if (tr & (tk == c)).sum() > 0}
        Swf = sum(((Xh[tr & (tk == c)] - mus[c]).T @ (Xh[tr & (tk == c)] - mus[c])) for c in mus) / tr.sum()
        Cf = Swf + PR["typing_wn"] * Cn; Cf = Cf + 0.05 * np.trace(Cf) / D * np.eye(D)
        for nm in cv:
            f = type_filter(TOK[nm], Cf, mus); r = Xh @ f
            cv[nm][0].extend(r[te & (tk == TOK[nm])].tolist()); cv[nm][1].extend(r[te & (tk != TOK[nm])].tolist())
    for nm in cv:
        a, b = np.array(cv[nm][0]), np.array(cv[nm][1])
        say(f"[B]    4-fold CV over prompts {nm}: held-out targets {a.mean():.3f}+-{a.std():.3f} min {a.min():.3f}; held-out other tokens max {b.max():.3f}")
    TYPED = [TOK["E"], TOK["VEN"], TOK["OD"], TOK["D"]]
    par_means = [mu[c] for c in classes if c not in TYPED]
    rho_g = R(l, "mlp", "p_g"); gv = Xh @ rho_g
    g_ref = float(np.median(gv[sel & np.isin(tk, [TOK["D0"], TOK["D1"], TOK["SP"], TOK["NLNL"]])]))
    say(f"[B] gate flag at L4 mid: normalised read by class: " + ", ".join(f"{t.decode([c])!r}:{gv[sel & (tk == c)].mean():.1f}" for c in classes) + f" ; g_ref {g_ref:.2f}; pooled natural-token noise std {(Xn[keepn] @ rho_g).std():.2f} max {np.abs(Xn[keepn] @ rho_g).max():.2f}")
    n4, sh4, mx4 = pick_neurons(4, 14)
    Wg = ed.L(4, "mlp.gate_proj.weight"); Wu = ed.L(4, "mlp.up_proj.weight"); Wd = ed.L(4, "mlp.down_proj.weight")
    rg = T_(rho_g / g_ref)
    tB0, tB1, tF = T_(tf["D0"]), T_(tf["D1"]), T_(tf["NLNL"])
    # typed continuation flags: readers nulled on the class means of every parity-context token, normalised so that a true token reads ratio_p times the gate flag
    p_ref = PR["A_t"] * 0.93 / PR["A_g"] * g_ref / PR["ratio_p"]
    # typed readers: LCMV against the natural covariance PLUS the within-class scatter of the parity-context tokens (their response on bits / spaces / template tokens must be ~0)
    Sw_nt = sum(((Xh[sel & (tk == c)] - mu[c]).T @ (Xh[sel & (tk == c)] - mu[c])) for c in classes if c not in TYPED) / max(1, int((sel & ~np.isin(tk, TYPED)).sum()))
    Ct = Cn / np.trace(Cn) + 10.0 * Sw_nt / np.trace(Sw_nt); Ct = Ct + 0.02 * np.trace(Ct) / D * np.eye(D)
    def typed_reader(name):
        A = np.stack([g2 * dirs[name]] + [g2 * dirs[k] for k in ALLP if k != name] + [g2 * v for v in OUT.values()] + par_means + [p0], 1)
        b = np.zeros(A.shape[1]); b[0] = 1.0
        CiA = np.linalg.solve(Ct, A); G = A.T @ CiA
        return CiA @ np.linalg.solve(G + 1e-12 * np.trace(G) / len(G) * np.eye(len(G)), b)
    pR = {k: typed_reader(k) for k in ("p_E", "p_OD", "p_Z")}
    true_cls = {"p_E": [TOK["E"]], "p_OD": [TOK["OD"]], "p_Z": [TOK["VEN"], TOK["D"]]}; new_cap = pr >= 200          # true answer contexts exist only in the pass-12 capture
    p_refs = {}
    for k, rr in pR.items():
        raw = (Xh @ rr) / np.maximum(gv / g_ref, 0.2); m_true = sel & new_cap & np.isin(tk, true_cls[k]); m_oth = sel & ~(new_cap & np.isin(tk, true_cls[k])) & ~np.isin(tk, TYPED)
        p_refs[k] = float(raw[m_true].min()) / PR["ratio_p"]                       # measured at the true answer tokens: the weakest true token reads ratio_p times the gate flag
        ratio = raw / p_refs[k]; v_nat = Xn[keepn] @ rr / p_refs[k]
        say(f"[B] L4 typed flag reader {k}: response / gate flag at the TRUE tokens (teacher-forced answers) [{ratio[m_true].min():.2f},{ratio[m_true].max():.2f}] (n={int(m_true.sum())}) vs thresholds {PR['th_p']-PR['dl_p']:.2f}/{PR['th_p']+PR['dl_p']:.2f}; other parity-context tokens max |.| {np.abs(ratio[m_oth]).max():.3f}; pooled natural tokens: reader noise / p_ref std {v_nat.std():.3f} max {np.abs(v_nat).max():.3f}; p_ref {p_refs[k]:.2f} (flag-amplitude estimate {p_ref:.2f})")
    pE, pOD, pZ = [T_(pR[k] / p_refs[k]) for k in ("p_E", "p_OD", "p_Z")]
    Bs = 40.0; Ac = PR["A_c"]
    k = 0
    for row, cname, th, dl in [(tB0, "c_B0", 0.5, 0.12), (tB1, "c_B1", 0.5, 0.12), (tF, "c_F", 0.5, 0.12), (pE, "c_VEN", PR["th_p"], PR["dl_p"]), (pOD, "c_D", PR["th_p"], PR["dl_p"]), (pZ, "c_Z", PR["th_p"], PR["dl_p"]),
                               (rg - (tB0 + tB1 + tF), "c_N", 0.5, 0.12)]:
        sat_pair(Wg, Wu, Wd, n4[k], n4[k + 1], Bs, row, rg, th, dl, rg, Ac * P[cname], 2 * Bs * dl); k += 2
    say(f"[B] L4 reused neurons {n4} (natural energy share {sh4:.2e}, max natural written norm {mx4:.3f})")
    # ---------------- hard stage at L5
    l5 = 5; g25 = gamma(l5, "mlp"); u5 = U(l5)
    X5r, meta5 = p2_mids(5, tags=(PR["l5_tag"],))
    cdirs = np.stack([dirs[k] for k in ("c_B0", "c_B1", "c_F", "c_N", "c_VEN", "c_D", "c_Z")], 1)
    X5r = X5r + (PR["A_c"] / PR["A_c_cap"] - 1.0) * (X5r @ cdirs) @ cdirs.T                 # the capture was made with soft flags of amplitude A_c_cap
    X5r = X5r + (PR["A_g"] / PR["A_g_cap"] - 1.0) * np.outer(X5r @ dirs["p_g"], dirs["p_g"])
    n5 = np.linalg.norm(X5r, axis=1); ps5 = np.array([m[1] for m in meta5]); tk5 = np.array([m[2] for m in meta5])
    X5h = g25 * X5r * np.sqrt(D) / n5[:, None]; u5v = X5h @ u5
    X5n, m5n, _ = nat_xhat(l5, "mlp"); keep5 = nat_keep(m5n); un = X5n[keep5] @ u5
    nn5, sh5, mx5 = pick_neurons(5, 10)
    Wg5 = ed.L(5, "mlp.gate_proj.weight"); Wu5 = ed.L(5, "mlp.up_proj.weight"); Wd5 = ed.L(5, "mlp.down_proj.weight")
    c_nom = np.sqrt(D) * Ac / np.sqrt(Ac ** 2 + 40.0 ** 2)
    Mv, As, Mo = PR["M"], PR["A_s"], PR["M_out"]
    plan = [("c_B0", 1.6, 60.0, Mv * P["d_B"] + As * P["d_s"], [TOK["D0"]], "rel"), ("c_B1", 1.6, 60.0, Mv * P["d_B"] - As * P["d_s"], [TOK["D1"]], "rel"),
            ("c_F", 1.6, 60.0, Mv * P["d_F"], [TOK["NLNL"]], "single"),
            ("c_VEN", 1.2, 60.0, Mo * T_(OUT["VEN"]), None, "single"), ("c_D", 1.2, 60.0, Mo * T_(OUT["D"]), None, "single"), ("c_Z", 1.2, 60.0, Mo * T_(OUT["EOS"]), None, "single"),
            ("c_N", PR["a_N"], 100.0, Mv * P["d_N"], [TOK["SP"]], "rel")]
    k = 0; dlp = 0.15
    rho_g5 = R(l5, "mlp", "p_g"); g5_ref = float(np.median((X5h @ rho_g5)[(ps5 >= 5) & np.isin(tk5, [TOK["D0"], TOK["D1"]])]))
    for cname, a, Bh, vec, ref_toks, kind in plan:
        rho_c = R(l5, "mlp", cname); rc = T_(rho_c / c_nom)
        if ref_toks is not None:
            m = (ps5 >= 5) & np.isin(tk5, ref_toks); cvv = (X5h[m] @ rho_c) / c_nom; uv = u5v[m]
            ct, ut = float(np.median(cvv)), float(np.median(uv)); lo_gate = Bh * ((1 - 2 * dlp) * cvv - a * uv)
            extra = f"measured c~ [{cvv.min():.3f},{cvv.max():.3f}] bias [{uv.min():.3f},{uv.max():.3f}] low-gate min {lo_gate.min():.1f}"
        else:
            craw, nn_, un_ = Ac * 0.9, 46.0, 0.85; tot = np.sqrt(craw ** 2 + nn_ ** 2); ct = np.sqrt(D) * craw / tot / c_nom; ut = un_ * nn_ / tot
            extra = "predicted"
        if kind == "rel":
            kap = 0.0; kg = 0.0
            if cname in ("c_B0", "c_B1"):                          # flatten the carrier amplitude: c~ + kappa*bias + kappa_g*gate-flag is constant to first order in the non-carrier share of the stream
                gvv = (X5h[m] @ rho_g5) / g5_ref
                Areg = np.stack([uv - uv.mean(), gvv - gvv.mean()], 1); coef = -np.linalg.lstsq(Areg, cvv - cvv.mean(), rcond=None)[0]; kap, kg = float(coef[0]), float(coef[1])
                flat = cvv + kap * uv + kg * gvv
                extra += f" | flattening kappa {kap:.3f}, kappa_g {kg:.3f}: relative spread of the pair output {2*np.std(cvv)/np.mean(cvv)*100:.2f}% -> {2*np.std(flat)/np.mean(flat)*100:.2f}% (max dev {2*np.abs(flat/np.median(flat)-1).max()*100:.2f}%)"
            zrow = rc + kap * T_(u5) + kg * T_(rho_g5 / g5_ref); zt = ct + kap * ut + (kg * float(np.median(gvv)) if kg else 0.0)
            out_nom = (silu(Bh * (zt - a * ut)) - silu(Bh * ((1 - 2 * dlp) * zt - a * ut))) * zt
            out_nom = out_nom * CAL.get("l5", {}).get({"c_B0": "g_B0", "c_B1": "g_B1"}.get(cname, ""), 1.0)        # measured gain of this pair on a real capture of the same build (calib_l5.py)
            sat_pair_rel(Wg5, Wu5, Wd5, nn5[k], nn5[k + 1], Bh, zrow, T_(u5), a, dlp, zrow, vec, out_nom); k += 2
        else:
            out_nom = silu(Bh * (ct - a * ut)) * ct
            single(Wg5, Wu5, Wd5, nn5[k], Bh, rc, T_(u5), a, rc, vec, out_nom); k += 1
        nz = (X5n[keep5] @ rho_c) / c_nom
        say(f"[B] L5 hard {cname}: nominal c~ {ct:.3f} bias {ut:.3f} gates {Bh*(ct-a*ut):.0f}/{Bh*((1-2*dlp)*ct-a*ut):.0f} out {out_nom:.2f} ({extra}) | pooled natural tokens: reader noise/c_nom max {np.abs(nz).max():.3f}, worst gate {(Bh*(nz-a*un)).max():.1f}")
    say(f"[B] L5 reused neurons {nn5} (natural energy share {sh5:.2e}, max natural written norm {mx5:.3f})")
    INFO["l4and"] = dict(neurons=n4, g_ref=g_ref, p_ref=float(p_ref)); INFO["l5"] = dict(neurons=nn5, c_nom=float(c_nom))

def kernel_vectors(qn, kn, des, delta):
    pairs, pi, fs, psi, Wv = des["pairs"], np.array(des["pi"]), des["fs"], des["psi"], np.array(des["W"])
    Z = (pi / Wv).sum()
    qh = np.zeros(128); kh = np.zeros(128)
    for i, p_i, ps_i, W_i in zip(pairs, pi, psi, Wv):
        e = (1 - fs) * (p_i / W_i) / Z; hk = (p_i / W_i) / Z
        phi = ps_i - KD.THETA[i] * delta
        wq = KD.weff(qn[i], qn[i + 64], phi); wk = KD.weff(kn[i], kn[i + 64], ps_i)
        A = wq * np.sqrt(128 * e); Bk = wk * np.sqrt(128 * hk)
        qh[i] = A * np.cos(phi) / qn[i] if abs(qn[i]) > 1e-9 else 0.0; qh[i + 64] = A * np.sin(phi) / qn[i + 64] if abs(qn[i + 64]) > 1e-9 else 0.0
        kh[i] = Bk * np.cos(ps_i) / kn[i] if abs(kn[i]) > 1e-9 else 0.0; kh[i + 64] = Bk * np.sin(ps_i) / kn[i + 64] if abs(kn[i + 64]) > 1e-9 else 0.0
    sd = des["sink_dim"]
    qh[sd] = np.sqrt(128 * fs) * np.sign(qn[sd] * kn[sd])
    return qh, kh, sd

_na = {}
def natural_attention(l):
    if l not in _na:
        _na.clear(); lw = layer_weights(l); out = []
        for tag in wsp5.POOL:
            c = PL.cap(tag)
            for i in range(len(c["sl"])):
                sc, q, k, xh = attn_scores(PL.layer_in(c, i, l), lw); out.append((torch.softmax(sc, -1), xh))
        _na[l] = out
    return _na[l]
def fetched_noise(l, rho):
    """per head: in-sample fetched noise (std, max), mean natural attention to position 0, and the participation rms_t sqrt(sum_{s>0} alpha(t,s)^2)
    (= fetched-noise std per unit of iid value-reader noise; independent of the in-sample noise realisation)"""
    Z, S0, Pp = [], [], []
    for al, xh in natural_attention(l):
        eps = xh @ T_(rho); Z.append((al @ eps)[:, 1:].T); S0.append(al[:, 1:, 0].T); Pp.append((al[:, 1:, 1:] ** 2).sum(-1).T)
    Z = torch.cat(Z); return Z.std(0).numpy(), Z.abs().amax(0).numpy(), torch.cat(S0).mean(0).numpy(), torch.cat(Pp).mean(0).sqrt().numpy()

def host_setup(ed, l, des, delta, query_reader, say, tag):
    """attention wiring of a tree / readout stage: host head = minimal natural fetched noise among heads whose natural prefix keys stay below the designed sink"""
    lw = layer_weights(l); qn = lw["qn"].numpy(); kn = lw["kn"].numpy()
    qh, kh, sd = kernel_vectors(qn, kn, des, delta)
    ksink = np.zeros(128); ksink[sd] = np.sqrt(128.0)
    used = set(des["pairs"]) | {p + 64 for p in des["pairs"]} | {sd}
    cand = [d for d in list(range(40, 64)) + list(range(104, 128)) if d not in used and abs(kn[d]) > 0.5]
    nd = max(cand, key=lambda d: abs(kn[d])); knull = np.zeros(128); knull[nd] = np.sqrt(128.0)
    qw = T_(qn * qh)[None, None, :]; kbw = T_(kn * kh)[None, None, :]
    offs = np.arange(0, 2 * PR["NB"], 1)
    sc = [float((rope(qw, torch.tensor([100])) * rope(kbw, torch.tensor([100 - o]))).sum() / 128 ** 0.5) for o in offs]
    s_sink = float(abs(qn[sd] * kn[sd]) * qh[sd] * np.sign(qn[sd] * kn[sd]) * np.sqrt(128.0) / 128 ** 0.5)
    cands = [o for o in offs if (o - delta) % 2 == 0 and o != delta and (o >= 0)] if tag != "read" else [o for o in offs if o > delta and (o - delta) % 2 == 0]
    s_peak = sc[delta]; s_side = max(sc[o] for o in cands)
    # natural prefix keys (positions 0..3 of a PARITY prompt, unedited capture) per KV group
    d1 = nat_load("p1", l); m1 = d1["meta"]; pre = [int(np.nonzero((m1[:, 0] == 0) & (m1[:, 1] == p))[0][0]) for p in range(4)]
    Xp = T_(d1["ya"][pre].astype(np.float64) * gamma(l, "attn"))
    pre_g = []
    for g in range(8):
        k = (Xp @ lw["Wk"].T).view(4, 8, 128)[:, g, :]; k = lw["kn"] * k / k.pow(2).mean(-1, keepdim=True).sqrt(); mx = -1e9
        for tq in range(7, 7 + 2 * PR["NB"] + 12):
            s = (rope(T_(qn * qh)[None, None, :], torch.tensor([tq]))[0, 0][None, :] * rope(k[:, None, :], torch.arange(4))[:, 0, :]).sum(-1) / 128 ** 0.5
            mx = max(mx, float(s.max()))
        pre_g.append(mx)
    rho_s = R(l, "attn", "d_s")
    zs, zm, s0, part = fetched_noise(l, rho_s)
    ok = [h for h in range(16) if pre_g[h // 2] < s_sink - 4.0]
    h = min(ok, key=lambda hh: part[hh]); g = h // 2
    say(f"[B] L{l} {tag} offset {delta}: pairs {des['pairs']} peak {s_peak:.1f} sink {s_sink:.1f} worst sidelobe {s_side:.1f} | host head {h} (group {g}): participation {part[h]:.3f}, in-sample fetched noise std {zs[h]:.3f} max {zm[h]:.3f}, natural attention to pos 0 {s0[h]:.2f}; natural prefix keys max score {pre_g[g]:.1f}; sink dim {sd}, null dim {nd}")
    say(f"      all heads participation: {np.round(part, 2)}; prefix-key max per group {np.round(pre_g, 1)}")
    freed, _ = free_vdims(ed, l, g, 1, verbose=False); v = freed[0]
    Wq = ed.L(l, "self_attn.q_proj.weight"); Wk = ed.L(l, "self_attn.k_proj.weight")
    g1 = T_(gamma(l, "attn"))
    proj = ["d_B", "d_N", "d_K", "d_F", "d_s"]
    rd = {n: T_(R(l, "attn", n)) for n in proj}
    qrows = slice(h * 128, (h + 1) * 128); krows = slice(g * 128, (g + 1) * 128)
    for n in proj:
        Wq[qrows, :] = Wq[qrows, :] - torch.outer(Wq[qrows, :] @ (g1 * P[n]), rd[n])
        Wk[krows, :] = Wk[krows, :] - torch.outer(Wk[krows, :] @ (g1 * P[n]), rd[n])
    Xn, meta, _ = nat_xhat(l, "attn"); Xt = T_(Xn[nat_keep(meta)])
    Qn = float((Xt @ lw["Wq"].T).view(-1, 16, 128)[:, h, :].norm(dim=1).median()); Kn = float((Xt @ lw["Wk"].T).view(-1, 8, 128)[:, g, :].norm(dim=1).median())
    cq = PR["qk_gain"] * Qn / np.sqrt(128.0) / np.sqrt(D); ck = PR["qk_gain"] * Kn / np.sqrt(128.0) / np.sqrt(D)
    Wq[qrows, :] = Wq[qrows, :] + cq * torch.outer(T_(qh), T_(R(l, "attn", query_reader)))
    Wk[krows, :] = Wk[krows, :] + ck * (torch.outer(T_(kh), rd["d_B"]) + torch.outer(T_(ksink), rd["d_K"]) + torch.outer(T_(knull), rd["d_N"] + rd["d_F"]))
    return g, h, v, dict(peak=s_peak, sink=s_sink, side=s_side, prefix=pre_g[g], group=g, head=h, sink_dim=int(sd), null_dim=int(nd), vdim=v, z_std=float(zs[h]), z_max=float(zm[h]), part=float(part[h]))

def stage_b_tree(ed, say=print):
    tb = json.load(open(WORK / "kernel_table.json"))
    layers = PR["tree_layers"]; deltas = [2, 4, 8, 16, 32]
    best = None
    for perm in itertools.permutations(deltas):
        m = min(tb[str(l)][str(d)]["margin"] for l, d in zip(layers, perm))
        if best is None or m > best[0]: best = (m, perm)
    say(f"[B] tree: layers {layers} get token offsets {best[1]} (worst designed margin {best[0]:.1f} logits)")
    Mv, As, Af = PR["M"], PR["A_s"], PR["A_f"]
    INFO["tree"] = []
    for j, (l, delta) in enumerate(zip(layers, best[1])):
        des = tb[str(l)][str(delta)]
        g, h, v, st = host_setup(ed, l, des, delta, "d_B", say, "tree")
        fname = f"d_f{j + 1}"
        Wv = ed.L(l, "self_attn.v_proj.weight"); Wo = ed.L(l, "self_attn.o_proj.weight")
        Wv[g * 128 + v, :] = T_(R(l, "attn", "d_s"))
        Wo[:, h * 128 + v] = (Af / (np.sqrt(D) * As / Mv)) * P[fname]; Wo[:, (h ^ 1) * 128 + v] = 0.0
        nn, shn, mxn = pick_neurons(l, 4)
        Wg = ed.L(l, "mlp.gate_proj.weight"); Wu = ed.L(l, "mlp.up_proj.weight"); Wd = ed.L(l, "mlp.down_proj.weight")
        sq = np.sqrt(D); k0 = np.sqrt(1.0 + (As / Mv) ** 2); k0sq = k0 ** 2
        cnl = cnull(l)
        rs, rf, rb, ru = R(l, "mlp", "d_s", extra=cnl), R(l, "mlp", fname, extra=cnl), R(l, "mlp", "d_B", extra=cnl), U(l, extra=cnl)
        s_ = T_(rs) * (Mv / As / sq); f_ = T_(rf) * (Mv / Af / sq) * k0; b_ = T_(rb) / sq; u_ = T_(ru)
        cal = CAL.get("tree", {}).get(str(l), {})
        thu = PR["thu"][str(l)]; th = cal.get("th", 2.0); dl = 0.3
        RD[f"L{l}_s"] = s_.numpy(); RD[f"L{l}_f"] = f_.numpy(); RD[f"L{l}_b"] = b_.numpy(); RD[f"L{l}_u"] = u_.numpy()
        Bf = 40.0
        # amplitude-stable flips.  With r = A_s/M the map |s| -> |s'| of a flip is  m' = k0^2 (c1 + c2 m)(1 + m)/(1 + r^2 m^2) - m ;
        # c2 = 2 r^2/(1 + r^2), c1 = 1 - c2 gives m' = 1 at m = 1 with ZERO slope (the plain reference b has slope -4 r^2/(1 + r^2), unstable for r > 0.577)
        r_ = As / Mv; c2 = 2 * r_ ** 2 / (1 + r_ ** 2); c1 = 1 - c2
        gA, gB = cal.get("gA", 1.0), cal.get("gB", 1.0)                 # measured gain of each bf16-rounded pair (calib_tree.py)
        flip_pair(Wg, Wu, Wd, nn[0], nn[1], Bf, s_ - 2 * f_ - thu * u_, b_, c1 * b_ + c2 * s_, th, dl, b_ + s_, -As * k0sq * P["d_s"], 2 * Bf * dl * gA)
        flip_pair(Wg, Wu, Wd, nn[2], nn[3], Bf, -s_ - 2 * f_ - thu * u_, b_, c1 * b_ - c2 * s_, th, dl, b_ - s_, +As * k0sq * P["d_s"], 2 * Bf * dl * gB)
        Xn, meta, nrm = nat_xhat(l, "mlp"); kp = nat_keep(meta); un = Xn[kp] @ ru; ef = Xn[kp] @ rf; xmin = np.quantile(nrm[kp], 0.01)
        cd = 2 * (Mv / Af / sq) * k0; cf = 2 * (Mv ** 2 * k0 / (sq * As)) / xmin
        say(f"      L{l} MLP: neurons {nn} (energy share {shn:.1e}, max natural written {mxn:.3f}); floor theta_u {thu:.1f}, thresholds {th-dl:.3f}/{th+dl:.3f}; pooled natural tokens: universal bias min {un.min():.3f} 1% {np.quantile(un, .01):.3f}; gate noise = {cd:.2f}*eps_f + {cf:.2f}*z (|x| 1% = {xmin:.0f}); in-sample {cd*np.abs(ef).max():.1f} + {cf*st['z_max']:.1f}; at (eps,z)=(3,3): {3*cd+3*cf:.1f} vs floor at bias 0.6: {0.6*thu:.1f}")
        st.update(layer=l, delta=delta, neurons=nn, fdir=fname, thu=thu, th=th, dl=dl); INFO["tree"].append(st)

def stage_b_readout(ed, say=print):
    tb = json.load(open(WORK / "kernel_table.json"))
    l = PR["read_layer"]; des = tb[str(l)]["9"]
    g, h, v, st = host_setup(ed, l, des, 9, "d_F", say, "read")
    Mv, As, Af, Mo = PR["M"], PR["A_s"], PR["A_fr"], PR["M_read"]
    Wv = ed.L(l, "self_attn.v_proj.weight"); Wo = ed.L(l, "self_attn.o_proj.weight")
    Wv[g * 128 + v, :] = T_(R(l, "attn", "d_s"))
    Wo[:, h * 128 + v] = (Af / (np.sqrt(D) * As / Mv)) * P["d_ans"]; Wo[:, (h ^ 1) * 128 + v] = 0.0
    nn, shn, mxn = pick_neurons(l, 4)
    Wg = ed.L(l, "mlp.gate_proj.weight"); Wu = ed.L(l, "mlp.up_proj.weight"); Wd = ed.L(l, "mlp.down_proj.weight")
    sq = np.sqrt(D)
    cnl = cnull(l)
    ra, rb, ru = R(l, "mlp", "d_ans", extra=cnl), R(l, "mlp", "d_F", extra=cnl), U(l, extra=cnl)
    k0 = np.sqrt(1.0 + (As / Mv) ** 2)
    a_ = T_(ra) * (Mv / Af / sq) * k0; b_ = T_(rb) / sq; u_ = T_(ru)
    RD[f"L{l}_a"] = a_.numpy(); RD[f"L{l}_b"] = b_.numpy(); RD[f"L{l}_u"] = u_.numpy()
    cal = CAL.get("read", {})
    thu = PR["thu"][str(l)]; thE = cal.get("th_E", 0.0); thO = cal.get("th_OD", 0.0); dl = 0.25
    Br = 40.0
    sat_pair(Wg, Wu, Wd, nn[0], nn[1], Br, a_ - thu * u_, b_, thE, dl, b_, Mo * T_(OUT["E"]), 2 * Br * dl)
    sat_pair(Wg, Wu, Wd, nn[2], nn[3], Br, -a_ - thu * u_, b_, thO, dl, b_, Mo * T_(OUT["OD"]), 2 * Br * dl)
    Xn, meta, nrm = nat_xhat(l, "mlp"); kp = nat_keep(meta); un = Xn[kp] @ ru; ea = Xn[kp] @ ra; xmin = np.quantile(nrm[kp], 0.01)
    cd = (Mv / Af / sq) * k0; cf = (Mv ** 2 * k0 / (sq * As)) / xmin
    say(f"      L{l} MLP: neurons {nn} (energy share {shn:.1e}, max natural written {mxn:.3f}); floor theta_u {thu:.1f}, thresholds E {thE-dl:.3f}/{thE+dl:.3f} OD {thO-dl:.3f}/{thO+dl:.3f}; pooled natural tokens: universal bias min {un.min():.3f}; gate noise = {cd:.2f}*eps + {cf:.2f}*z (|x| 1% = {xmin:.0f}); in-sample {cd*np.abs(ea).max():.1f} + {cf*st['z_max']:.1f}; at (3,3): {3*cd+3*cf:.1f} vs floor at bias 0.6: {0.6*thu:.1f}")
    st.update(layer=l, neurons=nn, thu=thu, th_E=thE, th_OD=thO, dl=dl); INFO["readout"] = st

if __name__ == "__main__":
    args = sys.argv[1:]
    pool = [a.split("=")[1].split("+") for a in args if a.startswith("--pool=")]
    if pool: wsp5.set_pool(pool[0])
    stage_dir = [a.split("=")[1] for a in args if a.startswith("--stage=")]
    stage_dir = WORK / (stage_dir[0] if stage_dir else "stage_v5")
    print("natural pool:", wsp5.POOL, "| calibration:", json.dumps(CAL))
    ed = Edits()
    stage_a(ed); stage_b_and(ed); stage_b_tree(ed); stage_b_readout(ed)
    INFO["pool"] = list(wsp5.POOL)
    ed.save_to(stage_dir); json.dump(INFO, open(stage_dir / "info.json", "w"), indent=1, default=float); np.savez(stage_dir / "readers.npz", **RD)
    print("staged", len(ed.t), "tensors in", stage_dir)
    if "--save" in args:
        eh.clear_all_edits(RUN_DIR); ed.save(); json.dump(INFO, open(DES / "build_v5_info.json", "w"), indent=1, default=float)
        d = eh.diff_summary(RUN_DIR); print("SAVED v5:", d["tensors_edited"], "tensors,", d["total_weights_changed_bf16"], "weights =", d["pct_of_model_weights"], "% of the model")
