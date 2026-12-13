"""v5 toolkit: readers / universal bias / re-basis / neuron choice from POOLED natural statistics (natlib).  Pure tensor math on raw weights + saved activations."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
import natlib
from natlib import load as nat_load
D = 2048
DES = WORK / "design"
POOL = ["p1", "nn_orig", "asst_orig", "fresh_orig"]
def set_pool(p):
    global POOL
    POOL = list(p); _cache.clear()
class Edits:
    def __init__(self): self.t = {}
    def get(self, name):
        if name not in self.t: self.t[name] = eh.load_original(name).double().clone()
        return self.t[name]
    def L(self, l, sub): return self.get(f"model.layers.{l}.{sub}")
    def cur(self, name): return self.t[name] if name in self.t else eh.load_original(name).double()
    def save(self, run_dir=RUN_DIR): return [eh.save_edit(run_dir, name, ten.to(torch.float32)) for name, ten in self.t.items()]
    def save_to(self, d):
        d = Path(d); d.mkdir(parents=True, exist_ok=True)
        for f in d.glob("*.npy"): f.unlink()
        for name, ten in self.t.items(): np.save(d / f"{name}.npy", ten.to(torch.float32).numpy())
_cache = {}
def nat_streams(l, kind, pool=None):
    """pooled unit-rms natural streams at a site. returns (Y float64 (n,2048), meta list of (set_idx, prompt, pos, token), norms)"""
    pool = tuple(pool or POOL); key = (l, kind, pool)
    if key in _cache: return _cache[key]
    Y, meta, nr = [], [], []
    for si, tag in enumerate(pool):
        d = nat_load(tag, l)
        Y.append(d["ya" if kind == "attn" else "ym"].astype(np.float64)); nr.append(d["na" if kind == "attn" else "nm"])
        meta += [(natlib.ALL_SETS.index(tag), int(a), int(b), int(c_)) for a, b, c_ in d["meta"]]
    out = (np.concatenate(Y), meta, np.concatenate(nr)); _cache[key] = out
    return out
def gamma(l, kind):
    return eh.load_original(f"model.layers.{l}." + ("input_layernorm.weight" if kind == "attn" else "post_attention_layernorm.weight")).double().numpy()
def pos0_stream(l, kind):
    d = nat_load("p1", l); m = d["meta"]; j = int(np.nonzero(m[:, 1] == 0)[0][0])
    return d["ya" if kind == "attn" else "ym"][j].astype(np.float64) * gamma(l, kind)
_cov = {}
def nat_cov(l, kind, pool=None):
    pool = tuple(pool or POOL); key = (l, kind, pool)
    if key not in _cov:
        Y, meta, _ = nat_streams(l, kind, pool); X = Y * gamma(l, kind); keep = np.array([m[2] > 0 for m in meta])
        _cov[key] = (X[keep].T @ X[keep] / keep.sum(), X[keep].mean(0))
    return _cov[key]
def reader(l, kind, target, nulls=(), ridge=0.05, extra_null_xhat=(), null_pos0=True, pool=None):
    """LCMV reader rho acting on xhat = gamma*x/rms(x): rho.(gamma*target)=1, zero on nulls (raw dirs) / extra_null_xhat / the position-0 sink stream; minimum pooled natural variance + ridge"""
    g = gamma(l, kind); C, _ = nat_cov(l, kind, pool)
    C = C + ridge * np.trace(C) / D * np.eye(D)
    cons = [g * target] + [g * n for n in nulls] + [np.asarray(v) for v in extra_null_xhat]
    if null_pos0: cons.append(pos0_stream(l, kind))
    A = np.stack(cons, 1); b = np.zeros(A.shape[1]); b[0] = 1.0
    CiA = np.linalg.solve(C, A); G = A.T @ CiA
    return CiA @ np.linalg.solve(G + 1e-12 * np.trace(G) / len(G) * np.eye(len(G)), b)
def universal_reader(l, kind, nulls=(), ridge=0.3, pool=None, extra_null_xhat=()):
    g = gamma(l, kind); C, m = nat_cov(l, kind, pool)
    C = C + ridge * np.trace(C) / D * np.eye(D)
    w = np.linalg.solve(C, m)
    cons = [g * n for n in nulls] + [np.asarray(v) for v in extra_null_xhat] + [pos0_stream(l, kind)]
    A = np.stack(cons, 1); CiA = np.linalg.solve(C, A)
    w = w - CiA @ np.linalg.solve(A.T @ CiA, A.T @ w)
    Y, meta, _ = nat_streams(l, kind, pool); keep = np.array([mm[2] > 0 for mm in meta])
    return w / ((Y[keep] * g) @ w).mean()
def nat_xhat(l, kind, pool=None):
    Y, meta, nr = nat_streams(l, kind, pool); return Y * gamma(l, kind), meta, nr
def silu(x): return x / (1.0 + np.exp(-x))
def neuron_stats(l, pool=None):
    """natural contribution of every original MLP neuron of layer l on the pooled mid-streams: mean energy and max written norm"""
    X, meta, _ = nat_xhat(l, "mlp", pool); keep = np.array([m[2] > 0 for m in meta])
    Wg = eh.load_original(f"model.layers.{l}.mlp.gate_proj.weight").double().numpy(); Wu = eh.load_original(f"model.layers.{l}.mlp.up_proj.weight").double().numpy()
    dn = eh.load_original(f"model.layers.{l}.mlp.down_proj.weight").double().norm(dim=0).numpy()
    en = np.zeros(6144); mx = np.zeros(6144); Xk = X[keep]
    for a in range(0, len(Xk), 512):
        G = Xk[a:a + 512] @ Wg.T; act = silu(G) * (Xk[a:a + 512] @ Wu.T) * dn
        en += (act ** 2).sum(0); mx = np.maximum(mx, np.abs(act).max(0))
    return en / len(Xk), mx
def pick_neurons(l, n, pool=None, avoid=()):
    """n original neurons to overwrite: smallest natural energy among the neurons whose largest natural written norm stays near the minimum (no rare large contributions)"""
    en, mx = neuron_stats(l, pool); cap = 1.6 * np.sort(mx)[n]
    score = np.where(mx <= cap, en, np.inf); score[list(avoid)] = np.inf
    idx = [int(i) for i in np.argsort(score)[:n]]
    return idx, float(en[idx].sum() / en.sum()), float(mx[idx].max())
def head_values(l, group, pool=None):
    pool = pool or POOL; out = []
    for tag in pool:
        d = nat_load(tag, l); keep = d["meta"][:, 1] > 0
        out.append(d["z"][keep][:, 2 * group:2 * group + 2, :].astype(np.float64))
    return np.concatenate(out)          # (n, 2, 128)
def free_vdims(ed, l, group, n_free=1, S_extra=None, w_extra=0.5, verbose=True, pool=None):
    """exact re-basis of a KV group's value space (V' = T V, O_h' = O_h T^-1): whitened w.r.t. the pooled natural value mixtures (optionally blended with a population covariance S_extra)
    and diagonal in the output Gram; the n_free least-energy coordinates are zeroed and returned for reuse."""
    ha, hb = 2 * group, 2 * group + 1
    Wv = ed.L(l, "self_attn.v_proj.weight"); Wo = ed.L(l, "self_attn.o_proj.weight")
    Z = head_values(l, group, pool)
    S = (Z[:, 0].T @ Z[:, 0] + Z[:, 1].T @ Z[:, 1]) / (2 * len(Z))
    if S_extra is not None: S = (1 - w_extra) * S + w_extra * S_extra * (np.trace(S) / np.trace(S_extra))
    S = S + 1e-6 * np.trace(S) / 128 * np.eye(128)
    Lc = np.linalg.cholesky(S)
    Oa = Wo[:, ha * 128:(ha + 1) * 128].numpy(); Ob = Wo[:, hb * 128:(hb + 1) * 128].numpy()
    M = Lc.T @ (Oa.T @ Oa + Ob.T @ Ob) @ Lc
    lam, Rm = np.linalg.eigh(M)
    T = Rm.T @ np.linalg.inv(Lc); Tinv = Lc @ Rm
    Vn = T @ Wv[group * 128:(group + 1) * 128, :].numpy(); Oan = Oa @ Tinv; Obn = Ob @ Tinv
    za = Z[:, 0] @ T.T; zb = Z[:, 1] @ T.T
    loss = (za ** 2).mean(0) * (Oan ** 2).sum(0) + (zb ** 2).mean(0) * (Obn ** 2).sum(0)
    if S_extra is not None: loss = lam                       # blended metric: eigenvalues are the per-coordinate output energies under S
    total = ((Z[:, 0] @ Oa.T) ** 2).sum(1).mean() + ((Z[:, 1] @ Ob.T) ** 2).sum(1).mean()
    order = np.argsort(loss)[:n_free]
    samp_loss = ((za[:, order] ** 2).mean(0) * (Oan[:, order] ** 2).sum(0) + (zb[:, order] ** 2).mean(0) * (Obn[:, order] ** 2).sum(0)).sum()
    for k in order: Vn[k, :] = 0.0; Oan[:, k] = 0.0; Obn[:, k] = 0.0
    Wv[group * 128:(group + 1) * 128, :] = torch.tensor(Vn)
    Wo[:, ha * 128:(ha + 1) * 128] = torch.tensor(Oan); Wo[:, hb * 128:(hb + 1) * 128] = torch.tensor(Obn)
    share = float(samp_loss / total)
    if verbose: print(f"   re-basis L{l} group {group}: freed v-dims {[int(k) for k in order]}, removed-output energy share on pooled natural tokens {share:.2e} (amplitude {np.sqrt(share)*100:.2f}% of the group's output); cond(T) {np.linalg.cond(T):.1f}")
    return [int(k) for k in order], share
