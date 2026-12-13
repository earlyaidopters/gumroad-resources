"""Compiled parity circuit for Qwen3-1.7B, v4 (equalised carriers, state-regenerating flips, pooled typing statistics, reduced normal-prompt footprint).  Closed-form weight synthesis only (no gradients, no model instantiation).

Pipeline (see final_report.md for the maths):
  L0  attn  : p_a  = "token before me is PAR"   (free value dim of group 2, read through unedited head 4)
  L0  MLP   : c_G  = [ITY] & [PAR before]  (soft, homogeneous)  ;  hard typed flags p_E/p_OD/p_Z at exact tokens E / OD / {VEN,D,<|endoftext|>}
  L1  MLP   : GATE carrier  M*d_K at the ITY position (hard, universal-bias floor)
  L4  attn  : universal broadcast of the gate flag p_g from the GATE carrier key (3 boosted key dims, natural queries untouched)
  L4  MLP   : soft typed AND  ->  c_B0,c_B1 (bit value), c_F (final "\n\n"), c_N (everything else after ITY), c_VEN,c_D,c_Z (answer continuation)
  L5  MLP   : hard stage -> carriers  M*d_B (+-A_s*d_s parity state), M*d_N, M*d_F ; continuation answers M_out*u_tok
  L6,7,9,10,11 : XOR-doubling tree.  attn: fetch state from the bit 2^j positions back (RoPE offset kernel, sink default); MLP: flip state iff fetched state is ODD
  L12       : readout at the final position (RoPE offset 9 from the last bit) ; MLP writes M_out*u_E or M_out*u_OD
"""
import sys, json, itertools
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
from attn_lib import attn_scores, layer_weights, rope
import kernel_design as KD
np.set_printoptions(precision=3, suppress=True, linewidth=220)
t = tok(); NV = len(t)
dirs = dict(np.load(DES / "dirs.npz")); ALLP = list(dirs.keys())
P = {k: torch.tensor(v) for k, v in dirs.items()}
OUT = {k: v.numpy() for k, v in torch.load(DES / "outdirs.pt").items()}
FORMAT = [TOK[k] for k in ["IM_START", "USER", "NL", "PAR", "ITY", "COLON", "SP", "D0", "D1", "IM_END", "ASSISTANT", "THINK", "NLNL", "ETHINK", "E", "VEN", "OD", "D", "EOT"]]
PR = dict(A_a=3.0, A_t=6.0, A0=12.0, M=8000.0, A_g=16.0, lam4=3.3, L4_dims=[102, 36, 107], L4_head=0,
          A_c=200.0, A_s=3200.0, A_f=100.0, M_out=4.0e5, tree_layers=[6, 7, 9, 10, 11], read_layer=13, NB=32, theta_u=5.0)
INFO = {"params": PR}
_rc = {}
def R(l, kind, name, ridge=0.05):
    """reader of private direction `name` at site (l,kind): unit response, nulls on every other private direction, the output directions and the position-0 sink"""
    key = (l, kind, name)
    if key not in _rc:
        nulls = [dirs[k] for k in ALLP if k != name] + list(OUT.values())
        _rc[key] = reader(l, kind, dirs[name], nulls, ridge=ridge)
    return _rc[key]
def U(l):
    key = (l, "u")
    if key not in _rc:
        _rc[key] = universal_reader(l, "mlp", [dirs[k] for k in ALLP] + list(OUT.values()))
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
def single(Wg, Wu, Wd, n, B, row_z, row_ref, a, up, out_vec, out_nom):
    """one neuron: silu(B(z - a*ref)) * up -> out_vec (out_nom = neuron output at the nominal ON point)"""
    Wg[n, :] = B * (row_z - a * row_ref); Wu[n, :] = up; Wd[:, n] = out_vec / out_nom
def P2(n): return np.load(WORK / "p2" / f"{n}.npy", mmap_mode="r")

# =====================================================================================================================  STAGE A
def stage_a(ed, say=print):
    E = eh.load_original("model.embed_tokens.weight").double()
    g1 = eh.load_original("model.layers.0.input_layernorm.weight").double()
    Eh = g1 * E / E.pow(2).mean(1, keepdim=True).sqrt()
    Cemb = Eh.T @ Eh / Eh.shape[0]
    Cinv = torch.linalg.inv(Cemb + 1e-4 * torch.trace(Cemb) / D * torch.eye(D, dtype=torch.float64))
    def lcmv(targets, nulls):
        A = Eh[list(targets) + list(nulls)].T
        b = torch.zeros(A.shape[1], dtype=torch.float64); b[:len(targets)] = 1.0
        CiA = Cinv @ A; G = A.T @ CiA
        return CiA @ torch.linalg.solve(G + 1e-9 * torch.trace(G) / G.shape[0] * torch.eye(G.shape[0], dtype=torch.float64), b)
    nulls = [x for x in FORMAT + list(range(15, 25)) if x != TOK["PAR"]]
    f = lcmv([TOK["PAR"]], nulls); r = Eh @ f; r[TOK["PAR"]] = 0
    nulls = [x for x in dict.fromkeys(nulls + [int(i) for i in torch.argsort(r.abs(), descending=True)[:120]]) if x != TOK["PAR"]]
    f_PAR = lcmv([TOK["PAR"]], nulls); r = Eh @ f_PAR; r[TOK["PAR"]] = 0
    say(f"[A] L0 value filter PAR: sidelobe rms {float(r.pow(2).mean().sqrt()):.4f} max {float(r.abs().max()):.3f}")
    # ---- L0: free one value dim of group 2 (heads 4,5) by exact re-basis; head 4 writes p_a
    freed, share = free_vdims(ed, 0, 2, 1)
    Wv = ed.L(0, "self_attn.v_proj.weight"); Wo = ed.L(0, "self_attn.o_proj.weight")
    v = freed[0]
    Wv[2 * 128 + v, :] = f_PAR; Wo[:, 4 * 128 + v] = PR["A_a"] * P["p_a"]; Wo[:, 5 * 128 + v] = 0.0
    lw0 = layer_weights(0)
    ids = [TOK["IM_START"], TOK["USER"], TOK["NL"], TOK["PAR"], TOK["ITY"], TOK["COLON"], TOK["SP"], TOK["D1"]]
    sc, _, _, _ = attn_scores(E[ids], lw0); al = torch.softmax(sc, -1)
    amp_a = float(al[4, 4, 3]) * PR["A_a"]
    say(f"[A] exact natural L0 attention head4 ITY->PAR = {float(al[4,4,3]):.4f}  -> p_a amplitude at ITY {amp_a:.3f}")
    # ---- L0 MLP
    en0, _ = neuron_energy(0); n0 = [int(i) for i in np.argsort(en0)[:5]]
    say(f"[A] L0 reused neurons {n0} (natural energy share {en0[n0].sum()/en0.sum():.2e})")
    Wg = ed.L(0, "mlp.gate_proj.weight"); Wu = ed.L(0, "mlp.up_proj.weight"); Wd = ed.L(0, "mlp.down_proj.weight")
    Y0, meta0, nr0 = nat_streams(0, "mlp"); g2_0 = gamma(0, "mlp"); X0 = Y0 * g2_0
    tk0 = np.array([m[2] for m in meta0])
    Ev = (T_(g2_0) * E).numpy()
    p0 = X0[[j for j, m in enumerate(meta0) if m[1] == 0][0]]
    priv0 = [g2_0 * dirs[k] for k in ALLP]
    def mid_filter(tids_, nconf=80):
        # exact embedding-direction filter on the L0 mid-stream; natural-noise covariance excludes the target tokens themselves (no self-nulling)
        keepc = ~np.isin(tk0, list(tids_))
        C0 = X0[keepc].T @ X0[keepc] / keepc.sum(); C0 = C0 + 0.05 * np.trace(C0) / D * np.eye(D)
        base = [x for x in FORMAT + list(range(15, 25)) if x not in tids_]
        def solve(nl):
            A = np.stack([Ev[x] for x in tids_] + [Ev[x] for x in nl] + priv0 + [p0], 1)
            b = np.zeros(A.shape[1]); b[:len(tids_)] = 1.0
            CiA = np.linalg.solve(C0, A); G = A.T @ CiA
            return CiA @ np.linalg.solve(G + 1e-10 * np.trace(G) / len(G) * np.eye(len(G)), b)
        fl = solve(base); r = Ev[:NV] @ fl; r[list(tids_)] = 0
        nl = list(dict.fromkeys(base + [int(i) for i in np.argsort(-r)[:nconf]]))
        fl = solve(nl); r = Ev[:NV] @ fl; r[list(tids_)] = 0
        return fl, float(r.max())
    u0 = U(0); ru0 = T_(u0)
    # stage 1 at ITY: exact mid-stream of ITY in the PARITY prefix (deterministic context, pass 1) + my flag
    j_ity = [j for j, m in enumerate(meta0) if m[0] == 0 and m[1] == 4][0]; assert meta0[j_ity][2] == TOK["ITY"]
    h = Y0[j_ity] * nr0[j_ity] / np.sqrt(D) + amp_a * dirs["p_a"]
    xh = g2_0 * h * np.sqrt(D) / np.linalg.norm(h)
    f_I, mx = mid_filter([TOK["ITY"]]); rho_a = R(0, "mlp", "p_a")
    I_nom = float(f_I @ xh); a_nom = float(rho_a @ xh)
    say(f"[A] stage1 @ITY: typing response {I_nom:.2f} (max positive look-alike {mx:.3f} of 1), p_a reads {a_nom:.2f}")
    rI = T_(f_I / I_nom); ra = T_(rho_a / a_nom)
    sat_pair(Wg, Wu, Wd, n0[0], n0[1], 40.0, ra, rI, 0.4, 0.15, rI, PR["A0"] * P["c_G"], 2 * 40.0 * 0.15)
    # hard typed flags for the continuation tokens; nominal typing response calibrated on the pass-2 proxy contexts
    mid0_p2 = np.load(WORK / "p2" / "mid0.npy", mmap_mode="r")      # pass-2 L0 mid-streams (reconstructed with the weights that produced that capture)
    def proxy_mid(i, pos):
        hh = np.asarray(mid0_p2[i, pos], dtype=np.float64)
        for k in ("p_a", "p_I", "p_E", "p_OD", "p_Z"): hh = hh - (hh @ dirs[k]) * dirs[k]
        return g2_0 * hh * np.sqrt(D) / np.linalg.norm(hh)
    prox = {"E": (18, 15), "VEN": (18, 16), "OD": (19, 13), "D": (19, 14)}
    Bt, tht = 100.0, 0.3
    k = 2
    for names, pname in [(["E"], "p_E"), (["OD"], "p_OD"), (["VEN", "D", "EOT"], "p_Z")]:
        fl, mx = mid_filter([TOK[n] for n in names])
        noms = {n: float(fl @ proxy_mid(*prox[n])) for n in names if n in prox}
        t_nom = min(noms.values())
        nat = (X0[~np.isin(tk0, [TOK[n] for n in names])] @ fl) / t_nom
        say(f"[A] L0 hard type filter {names}: proxy-context responses {dict((a, round(b, 2)) for a, b in noms.items())} (ideal sqrt(2048)/|h|~4.5), calibrated to {t_nom:.2f}; max positive look-alike {mx:.3f}; natural tokens (pass 1) t~ max {nat.max():.3f} -> worst natural gate {Bt*(nat.max()-tht*0.9):.1f}")
        ft = T_(fl / t_nom)
        single(Wg, Wu, Wd, n0[k], Bt, ft, ru0, tht, ru0, PR["A_t"] * P[pname], Bt * (1.15 - tht))
        k += 1
    INFO["l0"] = dict(neurons=n0, vdim=v, amp_a=amp_a)
    # ---- L1 MLP stage 2: GATE carrier at ITY
    Y1, meta1, nr1 = nat_streams(1, "mlp")
    j1 = [j for j, m in enumerate(meta1) if m[0] == 0 and m[1] == 4][0]
    x1 = Y1[j1] * nr1[j1] / np.sqrt(D) + PR["A0"] * dirs["c_G"] + amp_a * dirs["p_a"]
    g2_1 = gamma(1, "mlp"); xh1 = g2_1 * x1 * np.sqrt(D) / np.linalg.norm(x1)
    rho_c = R(1, "mlp", "c_G"); u1 = U(1)
    c_nom = float(rho_c @ xh1); u_ity = float(u1 @ xh1)
    nc = reader_noise(1, "mlp", rho_c); nu = reader_noise(1, "mlp", u1); keep = np.array([m[1] > 0 for m in meta1])
    en1, _ = neuron_energy(1); n1 = [int(i) for i in np.argsort(en1)[:2]]
    Wg1 = ed.L(1, "mlp.gate_proj.weight"); Wu1 = ed.L(1, "mlp.up_proj.weight"); Wd1 = ed.L(1, "mlp.down_proj.weight")
    B2, th2, dl2 = 80.0, 0.5, 0.2
    out_nom = silu(B2 * (1 - (th2 - dl2) * u_ity)) - silu(B2 * (1 - (th2 + dl2) * u_ity))
    rc = T_(rho_c / c_nom)
    sat_pair(Wg1, Wu1, Wd1, n1[0], n1[1], B2, rc, T_(u1), th2, dl2, rc, PR["M"] * P["d_K"], out_nom)
    say(f"[A] stage2 @ITY: c reads {c_nom:.2f}, universal bias at ITY {u_ity:.3f}; natural tokens: c-noise max {np.abs(nc).max():.2f}, bias min {nu[keep].min():.3f} -> worst natural gate {B2*(np.abs(nc).max()/c_nom-(th2-dl2)*nu[keep].min()):.1f}")
    INFO["l1"] = dict(neurons=n1)
    # ---- L4 universal broadcast
    l, h0 = 4, PR["L4_head"]; g0 = h0 // 2; dims4, lam = PR["L4_dims"], PR["lam4"]
    freed4, _ = free_vdims(ed, l, g0, 1); v4 = freed4[0]
    kn = ed.L(l, "self_attn.k_norm.weight"); Wk = ed.L(l, "self_attn.k_proj.weight"); Wv4 = ed.L(l, "self_attn.v_proj.weight"); Wo4 = ed.L(l, "self_attn.o_proj.weight")
    lw4 = layer_weights(l)
    Y4, meta4, nr4 = nat_streams(l, "attn"); g1_4 = gamma(l, "attn"); X4 = T_(Y4 * g1_4)
    q = (X4 @ lw4["Wq"].T).view(-1, 16, 128)[:, h0, :]; q = lw4["qn"] * q / q.pow(2).mean(-1, keepdim=True).sqrt()
    keep4 = torch.tensor([m[1] > 0 for m in meta4])
    w = (q[keep4][:, dims4].mean(0) * lw4["kn"][dims4]); uk = w / w.norm()
    per_lam = (q[keep4][:, dims4] * lw4["kn"][dims4]) @ uk
    K_nat = float((X4 @ lw4["Wk"].T).view(-1, 8, 128)[:, g0, :].norm(dim=1).median())
    rho_K = R(l, "attn", "d_K"); rK = T_(rho_K)
    # exact energy bookkeeping for the natural sink key (position 0) of the host group: the model's own dead key dim 16 absorbs the energy removed from the boosted dims
    p0i = [j for j, m in enumerate(meta4) if m[1] == 0][0]; x0 = X4[p0i]
    k0 = (lw4["Wk"] @ x0).view(8, 128)[g0]
    miss = float((1 - 1 / lam ** 2) * (k0[dims4] ** 2).sum()); b16 = float(k0[16]); e0 = np.sign(b16) * np.sqrt(b16 ** 2 + miss) - b16
    sig = reader(l, "attn", np.zeros(D), [dirs[k] for k in ALLP], ridge=0.05, extra_null_xhat=[], null_pos0=False) if False else None
    # sink detector: unit response on the sink stream, minimum natural variance, blind to private directions
    Xn = (Y4 * g1_4); Cn = Xn[keep4.numpy()].T @ Xn[keep4.numpy()] / int(keep4.sum()); Cn = Cn + 0.05 * np.trace(Cn) / D * np.eye(D)
    A = np.stack([Xn[p0i]] + [g1_4 * dirs[k] for k in ALLP], 1); b = np.zeros(A.shape[1]); b[0] = 1.0
    CiA = np.linalg.solve(Cn, A); sigma = CiA @ np.linalg.solve(A.T @ CiA, b)
    say(f"[A] L4 broadcast: host head {h0}, dims {dims4}, key dir {uk.numpy()}, natural-query score per unit boost min {float(per_lam.min()):.2f} mean {float(per_lam.mean()):.2f} max {float(per_lam.max()):.2f} -> S in [{lam*float(per_lam.min()):.1f},{lam*float(per_lam.max()):.1f}]")
    say(f"[A]    sink key (pos 0) energy in boosted dims {float((k0[dims4]**2).sum()/ (k0**2).sum()):.3f}; compensation added to dead key dim 16: {e0:.3f} (natural value {b16:.3f}); sink-detector response on natural tokens: max |.| {np.abs(Xn[keep4.numpy()] @ sigma).max():.3f}")
    for d in dims4:
        kn[d] = kn[d] * lam
        for g in range(8): Wk[g * 128 + d, :] = Wk[g * 128 + d, :] / lam
    Wk[g0 * 128 + 16, :] = Wk[g0 * 128 + 16, :] + e0 * T_(sigma)
    rows = slice(g0 * 128, (g0 + 1) * 128)
    Wk[rows, :] = Wk[rows, :] - torch.outer(Wk[rows, :] @ (T_(g1_4) * P["d_K"]), rK)
    Ck = 3.0 * K_nat / 45.0
    for j, d in enumerate(dims4): Wk[g0 * 128 + d, :] = Wk[g0 * 128 + d, :] + Ck * float(uk[j]) * rK
    Wv4[g0 * 128 + v4, :] = rK
    Wo4[:, h0 * 128 + v4] = (PR["A_g"] / 45.2) * P["p_g"]; Wo4[:, (h0 ^ 1) * 128 + v4] = 0.0
    INFO["l4"] = dict(vdim=v4, uk=uk.tolist())


# =====================================================================================================================  STAGE B
def p2_mids(l, tags=("p2", "p3")):
    """reconstructed mid-streams of the captured PARITY-prefixed prompts (pass 2: 20 prompts, pass 3: 24 edge-case prompts)"""
    X, meta = [], []
    for ti, tag in enumerate(tags):
        mid = np.load(WORK / tag / f"mid{l}.npy", mmap_mode="r"); sl = np.load(WORK / tag / "seq_lens.npy"); tids = np.load(WORK / tag / "token_ids.npy")
        npar = 20 if tag == "p2" else 24
        for i in range(npar):
            T = int(sl[i]); X.append(np.asarray(mid[i, :T], dtype=np.float64)); meta += [(100 * ti + i, p, int(tids[i, p])) for p in range(T)]
    return np.concatenate(X), meta

def stage_b_and(ed, say=print):
    """L4 MLP soft typed AND with the gate flag; L5 MLP hard stage -> carriers / continuation answers"""
    l = 4; g2 = gamma(l, "mlp")
    Xr, meta = p2_mids(4)
    nrm = np.linalg.norm(Xr, axis=1); Xh = g2 * Xr * np.sqrt(D) / nrm[:, None]
    pr = np.array([m[0] for m in meta]); ps = np.array([m[1] for m in meta]); tk = np.array([m[2] for m in meta])
    sel = ps >= 5                                                 # tokens after ITY in PARITY-prefixed prompts
    classes = sorted(set(tk[sel].tolist()))
    mu = {c: Xh[sel & (tk == c)].mean(0) for c in classes}
    Sw = sum(((Xh[sel & (tk == c)] - mu[c]).T @ (Xh[sel & (tk == c)] - mu[c])) for c in classes) / sel.sum()
    Y4, meta4, _ = nat_streams(l, "mlp"); Xn = Y4 * g2; keepn = np.array([m[1] > 0 for m in meta4])
    Cn = Xn[keepn].T @ Xn[keepn] / keepn.sum()
    C = Sw + PR.get("typing_wn", 0.0) * Cn; C = C + 0.05 * np.trace(C) / D * np.eye(D)
    p0 = Xn[[j for j, m in enumerate(meta4) if m[1] == 0][0]]
    priv = [g2 * dirs[k] for k in ALLP] + [g2 * v for v in OUT.values()]
    def type_filter(c, Cm=C, mus=mu):
        A = np.stack([mus[c]] + [mus[o] for o in mus if o != c] + priv + [p0], 1)
        b = np.zeros(A.shape[1]); b[0] = 1.0
        CiA = np.linalg.solve(Cm, A); G = A.T @ CiA
        return CiA @ np.linalg.solve(G + 1e-10 * np.trace(G) / len(G) * np.eye(len(G)), b)
    tf = {nm: type_filter(TOK[nm]) for nm in ["D0", "D1", "NLNL"]}
    for nm, f in tf.items():
        r = Xh @ f; tg = r[sel & (tk == TOK[nm])]; ot = r[sel & (tk != TOK[nm])]
        say(f"[B] L4 typing {nm}: in-sample target {tg.mean():.3f}+-{tg.std():.3f} [{tg.min():.2f},{tg.max():.2f}]  other parity tokens max {ot.max():.3f} min {ot.min():.3f}; natural tokens (pass 1): max {float((Xn[keepn] @ f).max()):.2f}")
    # cross-validation over prompts (4 folds) for the two bit filters
    cv = {nm: ([], []) for nm in ["D0", "D1", "NLNL"]}
    for fold in range(4):
        tr = sel & (pr % 4 != fold); te = sel & (pr % 4 == fold)
        mus = {c: Xh[tr & (tk == c)].mean(0) for c in classes if (tr & (tk == c)).sum() > 0}
        Swf = sum(((Xh[tr & (tk == c)] - mus[c]).T @ (Xh[tr & (tk == c)] - mus[c])) for c in mus) / tr.sum()
        Cf = Swf + PR.get("typing_wn", 0.0) * Cn; Cf = Cf + 0.05 * np.trace(Cf) / D * np.eye(D)
        for nm in cv:
            f = type_filter(TOK[nm], Cf, mus); r = Xh @ f
            cv[nm][0].extend(r[te & (tk == TOK[nm])].tolist()); cv[nm][1].extend(r[te & (tk != TOK[nm])].tolist())
    for nm in cv:
        a, b = np.array(cv[nm][0]), np.array(cv[nm][1])
        say(f"[B]    4-fold CV over prompts {nm}: held-out targets {a.mean():.3f}+-{a.std():.3f} min {a.min():.3f}; held-out other tokens max {b.max():.3f}")
    rho_g = R(l, "mlp", "p_g"); gv = Xh @ rho_g
    g_ref = float(np.median(gv[sel & np.isin(tk, [TOK["D0"], TOK["D1"], TOK["SP"], TOK["NLNL"]])]))
    say(f"[B] gate flag at L4 mid: normalised read by class: " + ", ".join(f"{t.decode([c])!r}:{gv[sel & (tk == c)].mean():.1f}" for c in classes) + f" ; g_ref {g_ref:.2f}; natural-token noise max {np.abs(Xn[keepn] @ rho_g).max():.2f}")
    en4, _ = neuron_energy(4); n4 = [int(i) for i in np.argsort(en4)[:14]]
    Wg = ed.L(4, "mlp.gate_proj.weight"); Wu = ed.L(4, "mlp.up_proj.weight"); Wd = ed.L(4, "mlp.down_proj.weight")
    rg = T_(rho_g / g_ref)
    tB0, tB1, tF = T_(tf["D0"]), T_(tf["D1"]), T_(tf["NLNL"])
    p_ref = 3.2
    pE, pOD, pZ = [T_(R(l, "mlp", k) / p_ref) for k in ("p_E", "p_OD", "p_Z")]
    Bs = 40.0; Ac = PR["A_c"]
    k = 0
    for row, cname, th, dl in [(tB0, "c_B0", 0.5, 0.12), (tB1, "c_B1", 0.5, 0.12), (tF, "c_F", 0.5, 0.12), (pE, "c_VEN", 0.4, 0.12), (pOD, "c_D", 0.4, 0.12), (pZ, "c_Z", 0.4, 0.12),
                               (rg - (tB0 + tB1 + tF + pE + pOD + pZ), "c_N", 0.5, 0.12)]:
        sat_pair(Wg, Wu, Wd, n4[k], n4[k + 1], Bs, row, rg, th, dl, rg, Ac * P[cname], 2 * Bs * dl); k += 2
    say(f"[B] L4 reused neurons {n4} (natural energy share {en4[n4].sum()/en4.sum():.2e})")
    # ---------------- hard stage at L5 (carrier amplitudes equalised: pair output depends only on c~, the universal bias only gates)
    l5 = 5; g25 = gamma(l5, "mlp"); u5 = U(l5)
    X5r, meta5 = p2_mids(5, tags=("p3",))                          # pass-3 L5 mid-streams already contain the soft flags c_tau
    n5 = np.linalg.norm(X5r, axis=1); ps5 = np.array([m[1] for m in meta5]); tk5 = np.array([m[2] for m in meta5])
    X5h = g25 * X5r * np.sqrt(D) / n5[:, None]; u5v = X5h @ u5
    Y5, m5n, _ = nat_streams(l5, "mlp"); X5n = Y5 * g25; keep5 = np.array([m[1] > 0 for m in m5n]); un = X5n[keep5] @ u5
    en5, _ = neuron_energy(5); nn5 = [int(i) for i in np.argsort(en5)[:9]]
    Wg5 = ed.L(5, "mlp.gate_proj.weight"); Wu5 = ed.L(5, "mlp.up_proj.weight"); Wd5 = ed.L(5, "mlp.down_proj.weight")
    c_nom = np.sqrt(D) * Ac / np.sqrt(Ac ** 2 + 40.0 ** 2)
    Mv, As, Mo = PR["M"], PR["A_s"], PR["M_out"]
    plan = [("c_B0", 1.6, 60.0, Mv * P["d_B"] + As * P["d_s"], [TOK["D0"]]), ("c_B1", 1.6, 60.0, Mv * P["d_B"] - As * P["d_s"], [TOK["D1"]]),
            ("c_F", 1.6, 60.0, Mv * P["d_F"], [TOK["NLNL"]]),
            ("c_VEN", 1.2, 60.0, Mo * T_(OUT["VEN"]), None), ("c_D", 1.2, 60.0, Mo * T_(OUT["D"]), None), ("c_Z", 1.2, 60.0, Mo * T_(OUT["EOS"]), None),
            ("c_N", 0.3, 100.0, Mv * P["d_N"], [TOK["SP"]])]
    k = 0; dlp = 0.15
    for cname, a, Bh, vec, ref_toks in plan:
        rho_c = R(l5, "mlp", cname); rc = T_(rho_c / c_nom)
        if ref_toks is not None:
            m = (ps5 >= 5) & np.isin(tk5, ref_toks); cv = (X5h[m] @ rho_c) / c_nom; uv = u5v[m]
            ct, ut = float(np.median(cv)), float(np.median(uv)); lo_gate = Bh * ((1 - 2 * dlp) * cv - a * uv)
            extra = f"measured c~ [{cv.min():.3f},{cv.max():.3f}] bias [{uv.min():.3f},{uv.max():.3f}] low-gate min {lo_gate.min():.1f}"
        else:                                                   # continuation tokens: predicted (c = A_c*g~^2 with g~ about 0.9..1.05, natural L5-mid norm about 41..50, natural bias 0.79..0.9)
            craw, nn_, un_ = Ac * 0.9, 46.0, 0.85; tot = np.sqrt(craw ** 2 + nn_ ** 2); ct = np.sqrt(D) * craw / tot / c_nom; ut = un_ * nn_ / tot
            extra = "predicted"
        if cname in ("c_B0", "c_B1"):
            out_nom = (silu(Bh * (ct - a * ut)) - silu(Bh * ((1 - 2 * dlp) * ct - a * ut))) * ct
            sat_pair_rel(Wg5, Wu5, Wd5, nn5[k], nn5[k + 1], Bh, rc, T_(u5), a, dlp, rc, vec, out_nom); k += 2
        else:
            out_nom = silu(Bh * (ct - a * ut)) * ct
            single(Wg5, Wu5, Wd5, nn5[k], Bh, rc, T_(u5), a, rc, vec, out_nom); k += 1
        nz = np.abs(X5n[keep5] @ rho_c).max() / c_nom
        say(f"[B] L5 hard {cname}: nominal c~ {ct:.3f} bias {ut:.3f} gates {Bh*(ct-a*ut):.0f}/{Bh*((1-2*dlp)*ct-a*ut):.0f} out {out_nom:.2f} ({extra}) | natural tokens: worst gate {Bh*(nz-a*un.min()):.1f}")
    INFO["l4and"] = dict(neurons=n4, g_ref=g_ref); INFO["l5"] = dict(neurons=nn5, c_nom=float(c_nom))

def kernel_vectors(qn, kn, des, delta):
    """unit-rms (norm sqrt(128)) query / bit-key patterns realising the designed RoPE offset kernel, plus sink components"""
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

def host_setup(ed, l, des, delta, query_reader, say, tag):
    """common attention wiring of a tree / readout stage. returns (group, head, free v dim)"""
    lw = layer_weights(l); qn = lw["qn"].numpy(); kn = lw["kn"].numpy()
    qh, kh, sd = kernel_vectors(qn, kn, des, delta)
    ksink = np.zeros(128); ksink[sd] = np.sqrt(128.0)
    used = set(des["pairs"]) | {p + 64 for p in des["pairs"]} | {sd}
    cand = [d for d in list(range(40, 64)) + list(range(104, 128)) if d not in used and abs(kn[d]) > 0.5]
    nd = max(cand, key=lambda d: abs(kn[d])); knull = np.zeros(128); knull[nd] = np.sqrt(128.0)
    # exact designed scores
    qw = T_(qn * qh)[None, None, :]; kbw = T_(kn * kh)[None, None, :]
    offs = np.arange(0, 2 * PR["NB"], 1)
    sc = [float((rope(qw, torch.tensor([100])) * rope(kbw, torch.tensor([100 - o]))).sum() / 128 ** 0.5) for o in offs]
    s_sink = float(abs(qn[sd] * kn[sd]) * qh[sd] * np.sign(qn[sd] * kn[sd]) * np.sqrt(128.0) / 128 ** 0.5)
    step = 2
    cands = [o for o in offs if (o - delta) % step == 0 and o != delta and (o >= 0)] if tag != "read" else [o for o in offs if o > delta and (o - delta) % 2 == 0]
    s_peak = sc[delta]; s_side = max(sc[o] for o in cands)
    # choose the host group: natural keys of the 4 prefix tokens must stay far below the sink score for every bit query position
    resid = P1("resid"); best = None
    Y, meta, nr = nat_streams(l, "attn"); Xn = T_(Y * gamma(l, "attn"))
    pre = [j for j, m in enumerate(meta) if m[0] == 0 and m[1] < 4]
    for g in range(8):
        k = (Xn[pre] @ lw["Wk"].T).view(4, 8, 128)[:, g, :]; k = lw["kn"] * k / k.pow(2).mean(-1, keepdim=True).sqrt()
        mx = -1e9
        for tq in range(7, 7 + 2 * PR["NB"] + 12):
            s = (rope(T_(qn * qh)[None, None, :], torch.tensor([tq]))[0, 0][None, :] * rope(k[:, None, :], torch.arange(4))[:, 0, :]).sum(-1) / 128 ** 0.5
            mx = max(mx, float(s.max()))
        if best is None or mx < best[0]: best = (mx, g)
    pre_max, g = best; h = 2 * g
    say(f"[B] L{l} {tag} offset {delta}: pairs {des['pairs']} peak {s_peak:.1f} sink {s_sink:.1f} worst sidelobe {s_side:.1f} | host group {g} (head {h}); natural prefix keys max score {pre_max:.1f}; sink dim {sd}, null dim {nd}")
    freed, _ = free_vdims(ed, l, g, 1, verbose=False); v = freed[0]
    Wq = ed.L(l, "self_attn.q_proj.weight"); Wk = ed.L(l, "self_attn.k_proj.weight")
    g1 = T_(gamma(l, "attn"))
    proj = ["d_B", "d_N", "d_K", "d_F", "d_s"]
    rd = {n: T_(R(l, "attn", n)) for n in proj}
    qrows = slice(h * 128, (h + 1) * 128); krows = slice(g * 128, (g + 1) * 128)
    for n in proj:
        Wq[qrows, :] = Wq[qrows, :] - torch.outer(Wq[qrows, :] @ (g1 * P[n]), rd[n])
        Wk[krows, :] = Wk[krows, :] - torch.outer(Wk[krows, :] @ (g1 * P[n]), rd[n])
    Qn = float((Xn @ lw["Wq"].T).view(-1, 16, 128)[:, h, :].norm(dim=1).median()); Kn = float((Xn @ lw["Wk"].T).view(-1, 8, 128)[:, g, :].norm(dim=1).median())
    cq = 2.0 * Qn / np.sqrt(128.0) / np.sqrt(D); ck = 2.0 * Kn / np.sqrt(128.0) / np.sqrt(D)
    Wq[qrows, :] = Wq[qrows, :] + cq * torch.outer(T_(qh), T_(R(l, "attn", query_reader)))
    Wk[krows, :] = Wk[krows, :] + ck * (torch.outer(T_(kh), rd["d_B"]) + torch.outer(T_(ksink), rd["d_K"]) + torch.outer(T_(knull), rd["d_N"] + rd["d_F"]))
    return g, h, v, dict(peak=s_peak, sink=s_sink, side=s_side, prefix=pre_max, group=g, sink_dim=int(sd), null_dim=int(nd), vdim=v)

def stage_b_tree(ed, say=print):
    tb = json.load(open(WORK / "kernel_table.json"))
    layers = PR["tree_layers"]; deltas = [2, 4, 8, 16, 32]
    best = None
    for perm in itertools.permutations(deltas):
        m = min(tb[str(l)][str(d)]["margin"] for l, d in zip(layers, perm))
        if best is None or m > best[0]: best = (m, perm)
    say(f"[B] tree: layers {layers} get token offsets {best[1]} (worst designed margin {best[0]:.1f} logits)")
    Mv, As, Af, thu = PR["M"], PR["A_s"], PR["A_f"], PR["theta_u"]
    INFO["tree"] = []
    for j, (l, delta) in enumerate(zip(layers, best[1])):
        des = tb[str(l)][str(delta)]
        g, h, v, st = host_setup(ed, l, des, delta, "d_B", say, "tree")
        fname = f"d_f{j + 1}"
        Wv = ed.L(l, "self_attn.v_proj.weight"); Wo = ed.L(l, "self_attn.o_proj.weight")
        Wv[g * 128 + v, :] = T_(R(l, "attn", "d_s"))
        Wo[:, h * 128 + v] = (Af / (np.sqrt(D) * As / Mv)) * P[fname]; Wo[:, (h ^ 1) * 128 + v] = 0.0
        en, _ = neuron_energy(l); nn = [int(i) for i in np.argsort(en)[:4]]
        Wg = ed.L(l, "mlp.gate_proj.weight"); Wu = ed.L(l, "mlp.up_proj.weight"); Wd = ed.L(l, "mlp.down_proj.weight")
        sq = np.sqrt(D)
        k0 = np.sqrt(1.0 + (As / Mv) ** 2)
        s_ = T_(R(l, "mlp", "d_s")) * (Mv / As / sq); f_ = T_(R(l, "mlp", fname)) * (Mv / Af / sq) * k0; b_ = T_(R(l, "mlp", "d_B")) / sq; u_ = T_(U(l))
        Bf = 40.0
        k0sq = 1.0 + (As / Mv) ** 2                                   # (|x|/M)^2 at a bit carrier
        # state-regenerating flips: whenever the fetched state is ODD, the state is rewritten to exactly -/+A_s (delta = -(A_s + s) or +(A_s - s))
        sat_pair(Wg, Wu, Wd, nn[0], nn[1], Bf, s_ - 2 * f_ - thu * u_, b_, 1.625, 0.375, b_ + s_, -As * k0sq * P["d_s"], 2 * Bf * 0.375)
        sat_pair(Wg, Wu, Wd, nn[2], nn[3], Bf, -s_ - 2 * f_ - thu * u_, b_, 1.625, 0.375, b_ - s_, +As * k0sq * P["d_s"], 2 * Bf * 0.375)
        st.update(layer=l, delta=delta, neurons=nn, fdir=fname); INFO["tree"].append(st)

def stage_b_readout(ed, say=print):
    tb = json.load(open(WORK / "kernel_table.json"))
    l = PR["read_layer"]; des = tb[str(l)]["9"]
    g, h, v, st = host_setup(ed, l, des, 9, "d_F", say, "read")
    Mv, As, Af, thu, Mo = PR["M"], PR["A_s"], PR["A_f"], PR["theta_u"], PR["M_out"]
    Wv = ed.L(l, "self_attn.v_proj.weight"); Wo = ed.L(l, "self_attn.o_proj.weight")
    Wv[g * 128 + v, :] = T_(R(l, "attn", "d_s"))
    Wo[:, h * 128 + v] = (Af / (np.sqrt(D) * As / Mv)) * P["d_ans"]; Wo[:, (h ^ 1) * 128 + v] = 0.0
    en, _ = neuron_energy(l); nn = [int(i) for i in np.argsort(en)[:4]]
    Wg = ed.L(l, "mlp.gate_proj.weight"); Wu = ed.L(l, "mlp.up_proj.weight"); Wd = ed.L(l, "mlp.down_proj.weight")
    sq = np.sqrt(D)
    a_ = T_(R(l, "mlp", "d_ans")) * (Mv / Af / sq); b_ = T_(R(l, "mlp", "d_F")) / sq; u_ = T_(U(l))
    Br = 40.0
    sat_pair(Wg, Wu, Wd, nn[0], nn[1], Br, a_ - thu * u_, b_, 0.4, 0.15, b_, Mo * T_(OUT["E"]), 2 * Br * 0.15)
    sat_pair(Wg, Wu, Wd, nn[2], nn[3], Br, -a_ - thu * u_, b_, 0.4, 0.15, b_, Mo * T_(OUT["OD"]), 2 * Br * 0.15)
    st.update(layer=l, neurons=nn); INFO["readout"] = st

if __name__ == "__main__":
    ed = Edits()
    stage_a(ed)
    stage_b_and(ed)
    stage_b_tree(ed)
    stage_b_readout(ed)
    json.dump(INFO, open(DES / "build_v2_info.json", "w"), indent=1, default=float); json.dump(INFO, open(DES / "build_v3_info.json", "w"), indent=1, default=float); json.dump(INFO, open(DES / "build_v4_info.json", "w"), indent=1, default=float)
    if "--save" in sys.argv:
        eh.clear_all_edits(RUN_DIR); ed.save()
        d = eh.diff_summary(RUN_DIR); print("SAVED v4:", d["tensors_edited"], "tensors,", d["total_weights_changed_bf16"], "weights =", d["pct_of_model_weights"], "% of the model")
