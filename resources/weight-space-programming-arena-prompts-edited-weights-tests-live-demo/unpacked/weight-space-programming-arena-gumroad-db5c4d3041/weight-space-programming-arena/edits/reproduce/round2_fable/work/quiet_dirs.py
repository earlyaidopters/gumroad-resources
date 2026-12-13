import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=4, suppress=True, linewidth=250)
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids"); ah = P1("attn_head_out")
E = W("model.embed_tokens.weight").double().numpy()
N = 24; D = 2048
def site_samples(kind, l):
    """unit-rms raw streams y = x/rms(x) at a site. kind 'in': input of layer l attention; 'mid': input of layer l MLP"""
    out = []; meta = []
    O = L(l, "self_attn.o_proj.weight").double().numpy() if kind == "mid" else None
    for i in range(N):
        T = int(sl[i])
        xin = E[np.asarray(tids[i, :T])] if l == 0 else np.asarray(resid[i, l - 1, :T], dtype=np.float64)
        if kind == "mid":
            xin = xin + np.asarray(ah[i, l, :T], dtype=np.float64).reshape(T, D) @ O.T
        out.append(xin / np.sqrt((xin ** 2).mean(1, keepdims=True))); meta += [(i, p) for p in range(T)]
    return np.concatenate(out), meta
sites = [("in", l) for l in range(1, 9)] + [("mid", l) for l in range(0, 9)]
Cs = {}; samples = {}
pool = np.zeros((D, D)); pool_tr = np.zeros((D, D)); pool_te = np.zeros((D, D))
for s in sites:
    Y, meta = site_samples(*s)
    pi = np.array([m[0] for m in meta])
    C = Y.T @ Y / len(Y)
    Cs[s] = C; samples[s] = (Y.astype(np.float32), pi)
    pool += C
    tr = pi % 2 == 0
    pool_tr += Y[tr].T @ Y[tr] / tr.sum(); pool_te += Y[~tr].T @ Y[~tr] / (~tr).sum()
    print(s, len(Y), flush=True)
ev, evec = np.linalg.eigh(pool / len(sites))
print("pooled natural covariance of unit-rms streams (17 sites): eig quantiles", np.quantile(ev, [0, .01, .05, .25, .5, .75, .95, .99, 1]))
print("bottom 40 eigenvalues:", ev[:40])
# cross-validation: bottom directions from train half, variance on test half
evt, evect = np.linalg.eigh(pool_tr / len(sites))
K = 48
B = evect[:, :K]
vte = np.einsum("ik,ij,jk->k", B, pool_te / len(sites), B)
vtr = np.einsum("ik,ij,jk->k", B, pool_tr / len(sites), B)
print("CV: bottom-48 train-half directions: train var", vtr[:12], "... test var", vte[:12], " test var mean %.5f max %.5f (average direction var = 1)" % (vte.mean(), vte.max()))
Q = evec[:, :K]
# per-site std of unit-rms natural stream along each chosen direction (all data)
print("per-site noise std along bottom dirs (cols: dir 0,1,2,5,10,20,30,40):")
for s in sites:
    v = np.sqrt(np.einsum("ik,ij,jk->k", Q, Cs[s], Q))
    print("  ", s, v[[0, 1, 2, 5, 10, 20, 30, 40]], " max over 48: %.4f" % v.max())
np.save(WORK / "quiet_basis.npy", evec[:, :96])
np.save(WORK / "pooled_cov.npy", pool / len(sites))
print("max |coord| of bottom dirs:", np.abs(evec[:, :12]).max(0))
