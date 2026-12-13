"""RoPE relative-offset kernel design helpers (pure math on q_norm/k_norm weights; no model)."""
import numpy as np, itertools
THETA = 1e6 ** (-np.arange(64) / 64.0)

def kernel_vals(pairs, pi, xs):
    """K(x) = sum_i pi_i cos(theta_i x), normalised so K(0)=1"""
    pi = np.asarray(pi, float); pi = pi / pi.sum()
    return np.cos(np.outer(xs, THETA[list(pairs)])) @ pi

def best_shape(cand_pairs, xs, max_r=7, min_r=3, grid=(1.0, 2.0)):
    """enumerate subsets of candidate pairs with weights from a small grid; return (max sidelobe, pairs, pi)"""
    best = None
    for r in range(min_r, max_r + 1):
        for sub in itertools.combinations(cand_pairs, r):
            C = np.cos(np.outer(xs, THETA[list(sub)]))
            for w in itertools.product(grid, repeat=r):
                pi = np.array(w); pi = pi / pi.sum()
                s = (C @ pi).max()
                if best is None or s < best[0]:
                    best = (float(s), sub, pi)
    return best

def weff(w1, w2, phi):
    """effective weight for a weighted pair vector at polar angle phi (dims (i, i+64) carry weights w1, w2)"""
    c, s = np.cos(phi), np.sin(phi)
    return 1.0 / np.sqrt(c * c / (w1 * w1 + 1e-30) + s * s / (w2 * w2 + 1e-30))
