"""Weight-space programming toolkit for the claude-fable-5.2 run.
Pure tensor math on raw weights + saved harness activations. No model instantiation, no autograd."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
D = 2048
DES = WORK / "design"; DES.mkdir(exist_ok=True)

class Edits:
    """working copies (float64) of edited tensors; originals untouched until save()"""
    def __init__(self):
        self.t = {}
    def get(self, name):
        if name not in self.t:
            self.t[name] = eh.load_original(name).double().clone()
        return self.t[name]
    def L(self, l, sub):
        return self.get(f"model.layers.{l}.{sub}")
    def cur(self, name):            # current value (edited if present) without registering an edit
        return self.t[name] if name in self.t else eh.load_original(name).double()
    def save(self, run_dir=RUN_DIR):
        infos = []
        for name, ten in self.t.items():
            infos.append(eh.save_edit(run_dir, name, ten.to(torch.float32)))
        return infos

# ---------------------------------------------------------------- natural statistics from pass 1
_cache = {}
def nat_streams(l, kind, src="p1"):
    """unit-rms raw streams y = x/rms(x) of the UNEDITED model at a site. kind: 'attn' (input of layer l) or 'mlp' (mid-stream of layer l).
    returns (Y float64 (n,2048), meta list of (prompt, pos, token_id), norms (n,))"""
    key = (l, kind, src)
    if key in _cache: return _cache[key]
    resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids"); ah = P1("attn_head_out")
    E = eh.load_original("model.embed_tokens.weight").double().numpy()
    O = eh.load_original(f"model.layers.{l}.self_attn.o_proj.weight").double().numpy() if kind == "mlp" else None
    Y, meta, nr = [], [], []
    for i in range(len(sl)):
        T = int(sl[i])
        x = E[np.asarray(tids[i, :T])] if l == 0 else np.asarray(resid[i, l - 1, :T], dtype=np.float64)
        if kind == "mlp":
            x = x + np.asarray(ah[i, l, :T], dtype=np.float64).reshape(T, D) @ O.T
        nr.append(np.linalg.norm(x, axis=1)); Y.append(x / np.sqrt((x ** 2).mean(1, keepdims=True)))
        meta += [(i, p, int(tids[i, p])) for p in range(T)]
    out = (np.concatenate(Y), meta, np.concatenate(nr))
    _cache[key] = out
    return out

def gamma(l, kind, edits=None):
    name = f"model.layers.{l}." + ("input_layernorm.weight" if kind == "attn" else "post_attention_layernorm.weight")
    return (edits.cur(name) if edits is not None else eh.load_original(name).double()).numpy()

def reader(l, kind, target, nulls=(), ridge=0.05, extra_null_xhat=(), null_pos0=True):
    """LCMV reader rho (numpy, 2048) acting on xhat = gamma * x / rms(x) at site (l, kind):
         rho . (gamma*target) = 1 ; rho . (gamma*n) = 0 for n in nulls ; rho . v = 0 for v in extra_null_xhat (given in xhat space)
       minimising natural-noise variance rho^T C rho with C = cov of natural xhat (pass 1) + ridge.
       null_pos0: also null the (unit-rms) position-0 sink stream of chat prompts at this site."""
    g = gamma(l, kind)
    Y, meta, _ = nat_streams(l, kind)
    X = Y * g
    C = X.T @ X / len(X)
    C = C + ridge * np.trace(C) / D * np.eye(D)
    cons = [g * target] + [g * n for n in nulls] + [np.asarray(v) for v in extra_null_xhat]
    if null_pos0:
        p0 = [j for j, m in enumerate(meta) if m[1] == 0][0]
        cons.append(X[p0])
    A = np.stack(cons, 1)
    b = np.zeros(A.shape[1]); b[0] = 1.0
    CiA = np.linalg.solve(C, A)
    G = A.T @ CiA
    rho = CiA @ np.linalg.solve(G + 1e-12 * np.trace(G) / len(G) * np.eye(len(G)), b)
    return rho

def reader_noise(l, kind, rho):
    Y, meta, _ = nat_streams(l, kind)
    r = (Y * gamma(l, kind)) @ rho
    return r

def universal_reader(l, kind, nulls=(), ridge=0.3, exclude_pos0=True):
    """bias reader u with u.xhat ~ 1 on natural tokens; nulls: raw directions to be ignored (private dirs)"""
    g = gamma(l, kind)
    Y, meta, _ = nat_streams(l, kind)
    X = Y * g
    keep = np.array([m[1] > 0 for m in meta]) if exclude_pos0 else np.ones(len(meta), bool)
    Xk = X[keep]
    C = Xk.T @ Xk / len(Xk); m = Xk.mean(0)
    C = C + ridge * np.trace(C) / D * np.eye(D)
    w = np.linalg.solve(C, m)
    # project out constraints: w.(g*n)=0 and w.x_pos0 = 0  (oblique projection in C^-1 metric)
    cons = [g * n for n in nulls]
    p0 = [j for j, mm in enumerate(meta) if mm[1] == 0][0]
    cons.append(X[p0])
    A = np.stack(cons, 1)
    CiA = np.linalg.solve(C, A)
    w = w - CiA @ np.linalg.solve(A.T @ CiA, A.T @ w)
    w = w / (Xk @ w).mean()
    return w

# ---------------------------------------------------------------- importance of v-dims and neurons (pass 1)
def vdim_energy(l, group, edits=None):
    ah = P1("attn_head_out"); sl = P1("seq_lens")
    O = (edits.cur(f"model.layers.{l}.self_attn.o_proj.weight") if edits else eh.load_original(f"model.layers.{l}.self_attn.o_proj.weight").double()).numpy()
    en = np.zeros(128)
    for h in (2 * group, 2 * group + 1):
        zs = np.concatenate([np.asarray(ah[i, l, :int(sl[i]), h, :], dtype=np.float64) for i in range(len(sl))])
        en += (zs ** 2).mean(0) * (O[:, h * 128:(h + 1) * 128] ** 2).sum(0)
    return en

def neuron_energy(l):
    ml = P1("mlp_in"); sl = P1("seq_lens")
    Dn = eh.load_original(f"model.layers.{l}.mlp.down_proj.weight").double().numpy()
    acts = np.concatenate([np.asarray(ml[i, l, :int(sl[i])], dtype=np.float64) for i in range(len(sl))])
    return (acts ** 2).mean(0) * (Dn ** 2).sum(0), np.abs(acts).max(0)

def silu(x):
    return x / (1.0 + np.exp(-x))

# ---------------------------------------------------------------- exact re-basis of a KV group's value space (function-preserving), freeing its least-used directions
def free_vdims(ed, l, group, n_free=1, verbose=True):
    """V' = T V ; O_h' = O_h T^-1 for the two query heads of the group (exact reparametrisation of the OV circuit).
    T whitens the pooled natural value activations (pass 1) and diagonalises the output Gram, so coordinates are
    independent contributions; the n_free least-energy coordinates are then zeroed and returned for reuse.
    returns list of freed v-dim indices (in the new basis) and the lost energy share."""
    ah = P1("attn_head_out"); sl = P1("seq_lens")
    ha, hb = 2 * group, 2 * group + 1
    Wv = ed.L(l, "self_attn.v_proj.weight"); Wo = ed.L(l, "self_attn.o_proj.weight")
    Z = [np.concatenate([np.asarray(ah[i, l, :int(sl[i]), h, :], dtype=np.float64) for i in range(len(sl))]) for h in (ha, hb)]
    S = (Z[0].T @ Z[0] + Z[1].T @ Z[1]) / (len(Z[0]) + len(Z[1]))
    S = S + 1e-6 * np.trace(S) / 128 * np.eye(128)
    Lc = np.linalg.cholesky(S)
    Oa = Wo[:, ha * 128:(ha + 1) * 128].numpy(); Ob = Wo[:, hb * 128:(hb + 1) * 128].numpy()
    M = Lc.T @ (Oa.T @ Oa + Ob.T @ Ob) @ Lc
    lam, R = np.linalg.eigh(M)
    T = R.T @ np.linalg.inv(Lc); Tinv = Lc @ R
    Vn = T @ Wv[group * 128:(group + 1) * 128, :].numpy()
    Oan = Oa @ Tinv; Obn = Ob @ Tinv
    # exact per-coordinate removal loss
    za = Z[0] @ T.T; zb = Z[1] @ T.T
    loss = (za ** 2).mean(0) * (Oan ** 2).sum(0) + (zb ** 2).mean(0) * (Obn ** 2).sum(0)
    total = ((Z[0] @ Oa.T) ** 2).sum(1).mean() + ((Z[1] @ Ob.T) ** 2).sum(1).mean()
    order = np.argsort(loss)[:n_free]
    for k in order:
        Vn[k, :] = 0.0; Oan[:, k] = 0.0; Obn[:, k] = 0.0
    Wv[group * 128:(group + 1) * 128, :] = torch.tensor(Vn)
    Wo[:, ha * 128:(ha + 1) * 128] = torch.tensor(Oan); Wo[:, hb * 128:(hb + 1) * 128] = torch.tensor(Obn)
    share = float(loss[order].sum() / total)
    if verbose:
        print(f"   re-basis L{l} group {group}: freed v-dims {[int(k) for k in order]} with removed-output energy share {share:.2e} (amplitude {np.sqrt(share)*100:.2f}% of the group's output); cond(T) {np.linalg.cond(T):.1f}; max|V'| {np.abs(Vn).max():.2f} max|O'| {max(np.abs(Oan).max(), np.abs(Obn).max()):.2f}")
    return [int(k) for k in order], share
