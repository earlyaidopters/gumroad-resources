"""How quiet can a private direction be OUT OF SAMPLE?  Pooled covariance of unit-rms natural streams over the used sites; bottom eigenvectors from a training pool, variance measured on the held-out capture."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp5 import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
sites = [(l, k) for l in natlib.USED_LAYERS for k in ("attn", "mlp")]
def cov(tags):
    C = np.zeros((D, D)); per = {}
    for s in sites:
        Y, meta, _ = nat_streams(s[0], s[1], tags); keep = np.array([m[2] > 0 for m in meta]); Yk = Y[keep]
        per[s] = Yk.T @ Yk / len(Yk); C += per[s]
    return C / len(sites), per
dirs = dict(np.load(DES / "dirs.npz"))
Ctr, _ = cov(["p1", "nn_orig"]); Cte, per_te = cov(["asst_orig"]); Call, per_all = cov(["p1", "nn_orig", "asst_orig"])
ev, evec = np.linalg.eigh(Ctr)
print("train pool p1+nn_orig: pooled eigenvalue quantiles (average direction = 1):", np.quantile(ev, [0, .01, .05, .25, .5, .75]))
B = evec[:, :64]
vtr = np.einsum("ik,ij,jk->k", B, Ctr, B); vte = np.einsum("ik,ij,jk->k", B, Cte, B)
print("bottom-64 train directions: train std", np.sqrt(vtr[[0, 1, 2, 5, 10, 20, 40, 63]]), "\n                             held-out (asst) std", np.sqrt(vte[[0, 1, 2, 5, 10, 20, 40, 63]]), f" mean {np.sqrt(vte).mean():.3f} min {np.sqrt(vte).min():.3f} max {np.sqrt(vte).max():.3f}")
print("current private directions: pooled std  train(p1+nn) / held-out(asst):")
for n in ["d_s", "d_B", "d_K", "d_F", "d_N", "d_f1", "d_f5", "d_ans", "p_g", "p_a", "p_I", "p_E", "c_G", "c_B0", "c_N"]:
    d = dirs[n]; print(f"   {n:6s} {np.sqrt(d @ Ctr @ d):.3f} / {np.sqrt(d @ Cte @ d):.3f}   per-site held-out std: " + " ".join(f"L{s[0]}{s[1][0]}:{np.sqrt(d @ per_te[s] @ d):.2f}" for s in sites))
# generalised: directions quiet on BOTH pools? eigen-decomposition of the all-data covariance
eva, eveca = np.linalg.eigh(Call)
print("all-data pooled covariance: bottom eigenvalue sqrt:", np.sqrt(eva[[0, 1, 2, 5, 10, 20, 40, 63, 100, 200]]))
# 2-fold honest estimate for all-data directions: split asst prompts into halves
Y, meta, _ = nat_streams(6, "attn", ["asst_orig"])
half = np.array([m[1] % 2 == 0 for m in meta])
def cov_half(sel_fn):
    C = np.zeros((D, D))
    for s in sites:
        Yp1, m1, _ = nat_streams(s[0], s[1], ["p1", "nn_orig"]); k1 = np.array([m[2] > 0 for m in m1])
        Ya, ma, _ = nat_streams(s[0], s[1], ["asst_orig"]); ka = np.array([m[2] > 0 and sel_fn(m[1]) for m in ma])
        Yk = np.concatenate([Yp1[k1], Ya[ka]]); C += Yk.T @ Yk / len(Yk)
    return C / len(sites)
def cov_asst_half(sel_fn):
    C = np.zeros((D, D))
    for s in sites:
        Ya, ma, _ = nat_streams(s[0], s[1], ["asst_orig"]); ka = np.array([m[2] > 0 and sel_fn(m[1]) for m in ma]); C += Ya[ka].T @ Ya[ka] / ka.sum()
    return C / len(sites)
CA = cov_half(lambda p: p % 2 == 0); CB = cov_asst_half(lambda p: p % 2 == 1)
e2, v2 = np.linalg.eigh(CA); B2 = v2[:, :64]; vt = np.einsum("ik,ij,jk->k", B2, CB, B2)
print("train p1+nn+half of asst prompts -> held-out other half of asst: bottom-64 std mean", np.sqrt(vt).mean().round(3), "min", np.sqrt(vt).min().round(3), "max", np.sqrt(vt).max().round(3), "first 8:", np.sqrt(vt[:8]))
np.save(WORK / "pooled_cov_all.npy", Call)
