import sys, itertools, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
THETA = 1e6 ** (-np.arange(64) / 64.0)
PSI = np.linspace(0, np.pi, 181)[:-1]
def weff(w1, w2, phi):
    c, s = np.cos(phi), np.sin(phi)
    return 1.0 / np.sqrt(c * c / (w1 * w1 + 1e-12) + s * s / (w2 * w2 + 1e-12))
def pair_eff(qn, kn, i, delta):
    """best key orientation psi and resulting efficiency W = weff_q(psi - theta*delta) * weff_k(psi)"""
    vals = weff(qn[i], qn[i + 64], PSI - THETA[i] * delta) * weff(kn[i], kn[i + 64], PSI)
    j = int(vals.argmax()); return float(vals[j]), float(PSI[j])
def design(qn, kn, delta, xs, cand=range(0, 12), sizes=(4, 5, 6, 7), grid=(1.0, 2.0), sink_w=None):
    eff = {i: pair_eff(qn, kn, i, delta) for i in cand}
    good = [i for i in cand if eff[i][0] > 0.8]
    best = None
    for r in sizes:
        for sub in itertools.combinations(good, r):
            C = np.cos(np.outer(xs, THETA[list(sub)]))
            Wv = np.array([eff[i][0] for i in sub])
            for w in itertools.product(grid, repeat=r):
                pi = np.array(w, float); pi /= pi.sum()
                kap = float((C @ pi).max())
                Wh = 1.0 / float((pi / Wv).sum())
                rr = Wh * (1 + kap) / (2 * sink_w)
                m = 11.3137 * Wh * (1 - kap) / (2 * np.sqrt(1 + rr * rr))
                if best is None or m > best["margin"]:
                    fs = rr * rr / (1 + rr * rr)
                    best = dict(margin=float(m), pairs=list(sub), pi=pi.tolist(), kappa=kap, Wh=Wh, fs=float(fs), Sr=float(11.3137 * np.sqrt(1 - fs) * Wh), S0=float(11.3137 * np.sqrt(fs) * sink_w), psi=[eff[i][1] for i in sub], W=Wv.tolist())
    return best
if __name__ == "__main__":
    NB = 32   # design range: up to 32 bits
    table = {}
    for l in range(2, 11):
        qn = L(l, "self_attn.q_norm.weight").double().numpy(); kn = L(l, "self_attn.k_norm.weight").double().numpy()
        prod = np.abs(qn * kn)
        slow = [d for d in list(range(40, 64)) + list(range(104, 128))]
        sd = max(slow, key=lambda d: prod[d]); sw = float(prod[sd])
        row = {}
        for delta in [2, 4, 8, 16, 32, 9]:
            if delta == 9: xs = np.arange(2, 2 * NB, 2, dtype=float)                 # readout: other bits are further away
            else: xs = np.array([x for x in range(-delta, 2 * (NB - 1) - delta + 1, 2) if x != 0], dtype=float)
            b = design(qn, kn, delta, xs, sink_w=sw)
            b["sink_dim"] = sd; b["sink_w"] = sw
            row[delta] = b
        table[l] = row
        print(f"L{l}: sink dim {sd} (w {sw:.2f}) | " + " | ".join(f"Δ{d}: m={row[d]['margin']:.1f} Sr={row[d]['Sr']:.1f} S0={row[d]['S0']:.1f} κ={row[d]['kappa']:.2f} P={row[d]['pairs']}" for d in [2, 4, 8, 16, 32, 9]), flush=True)
    json.dump({str(k): {str(d): v for d, v in r.items()} for k, r in table.items()}, open(WORK / "kernel_table.json", "w"), indent=1)
