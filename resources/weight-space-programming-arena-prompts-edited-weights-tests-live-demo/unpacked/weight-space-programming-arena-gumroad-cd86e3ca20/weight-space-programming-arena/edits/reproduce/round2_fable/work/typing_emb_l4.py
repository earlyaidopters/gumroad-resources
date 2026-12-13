import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok(); NV = len(t)
E = eh.load_original("model.embed_tokens.weight").double().numpy()
dirs = dict(np.load(DES / "dirs.npz"))
def P2(n): return np.load(WORK / "p2" / f"{n}.npy", mmap_mode="r")
def mids_p2(l):
    resid = P2("resid"); sl = P2("seq_lens"); tids = P2("token_ids"); ah = P2("attn_head_out")
    O = eh.load_current(RUN_DIR, f"model.layers.{l}.self_attn.o_proj.weight").double().numpy()
    X, meta = [], []
    for i in range(24):
        T = int(sl[i]); x = np.asarray(resid[i, l - 1, :T], dtype=np.float64) + np.asarray(ah[i, l, :T], dtype=np.float64).reshape(T, D) @ O.T
        X.append(x); meta += [(100 + i, p, int(tids[i, p])) for p in range(T)]
    return np.concatenate(X), meta
for l in [4]:
    g2 = gamma(l, "mlp")
    Y1, meta1, nr1 = nat_streams(l, "mlp")                 # pass 1 natural (unit rms)
    X2raw, meta2 = mids_p2(l)                              # pass 2 edited (raw)
    X2raw = X2raw - np.outer(X2raw @ dirs["p_g"], dirs["p_g"])     # remove the gate flag (it is nulled by the filters anyway)
    Y2 = X2raw / np.sqrt((X2raw ** 2).mean(1, keepdims=True))
    Y = np.concatenate([Y1, Y2]); meta = meta1 + meta2
    norms = np.concatenate([nr1, np.linalg.norm(X2raw, axis=1)])
    X = Y * g2
    tk = np.array([m[2] for m in meta]); ps = np.array([m[1] for m in meta]); pr = np.array([m[0] for m in meta])
    C = X[ps > 0].T @ X[ps > 0] / (ps > 0).sum(); C = C + 0.05 * np.trace(C) / D * np.eye(D)
    Ev = g2 * E
    FORMAT = [TOK[k] for k in ["IM_START", "USER", "NL", "PAR", "ITY", "COLON", "SP", "D0", "D1", "IM_END", "ASSISTANT", "THINK", "NLNL", "ETHINK", "E", "VEN", "OD", "D", "EOT"]]
    p0 = X[[j for j, m in enumerate(meta) if m[1] == 0][0]]
    print(f"=== layer {l} mid: embedding-direction typing filters (target = raw embedding direction; response normalised so that an untouched embedding in a norm-|x| stream reads sqrt(2048)/|x|) ===")
    for name in ["D0", "D1", "SP", "NLNL", "NL", "COLON", "E", "VEN", "OD", "D"]:
        tid = TOK[name]
        nulls = [x for x in FORMAT + list(range(15, 25)) if x != tid]
        A = np.stack([Ev[tid]] + [Ev[x] for x in nulls] + [g2 * dirs["p_g"], p0], 1)
        b = np.zeros(A.shape[1]); b[0] = 1.0
        CiA = np.linalg.solve(C, A); G = A.T @ CiA
        f = CiA @ np.linalg.solve(G + 1e-10 * np.trace(G) / len(G) * np.eye(len(G)), b)
        resp = X @ f                                         # normalised-stream response
        ideal = np.sqrt(D) / norms                            # response if only the bare embedding contributed
        ratio = resp / ideal
        m_t = tk == tid
        groups = {"pass1(normal ctx)": m_t & (pr < 100) & (pr >= 8), "parity prompts": m_t & (((pr < 8)) | ((pr >= 100) & (pr < 120))), "pass2 normal": m_t & (pr >= 120)}
        line = f"{name:6s}"
        for gname, mk in groups.items():
            if mk.sum(): line += f" | {gname}: n={mk.sum()} resp {resp[mk].mean():.2f}±{resp[mk].std():.2f} (x ideal {ratio[mk].mean():.2f}±{ratio[mk].std():.2f}; min {ratio[mk].min():.2f})"
        oth = resp[~m_t & (ps > 0)]
        line += f" | others: rms {np.sqrt((oth**2).mean()):.3f} max {oth.max():.2f} min {oth.min():.2f}"
        print(line)
