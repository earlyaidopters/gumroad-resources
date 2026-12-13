import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=4, suppress=True, linewidth=220)
t = tok(); NV = len(t)
E = W("model.embed_tokens.weight").double()   # tied lm_head
lm = W("lm_head.weight").double()
print("tied check max abs diff:", float((E - lm).abs().max()))
gf = W("model.norm.weight").double()
print("gf abs quantiles", np.quantile(gf.abs().numpy(), [0, .001, .01, .1, .5, .9, 1]))
Ereal = E[:NV]
mu = Ereal.mean(0)
Cc = (Ereal - mu).T @ (Ereal - mu) / NV
Cinv = torch.linalg.inv(Cc + 1e-4 * torch.trace(Cc) / 2048 * torch.eye(2048, dtype=torch.float64))
def evalu(name, tid, h):
    # final stream x = Mout*u with u = h/gf  -> xhat = sqrt(2048)*gf*u/||u|| ; logits = E @ xhat
    safe = gf.abs() > 0.05
    u = torch.zeros_like(h); u[safe] = h[safe] / gf[safe]
    u = u / u.norm()
    xhat = (2048 ** 0.5) * gf * u
    logits = E @ xhat           # include unused rows too (they can be argmax in principle)
    top = torch.topk(logits, 6)
    others = logits.clone(); others[tid] = -1e9
    print(f"{name:28s} target logit {float(logits[tid]):9.2f}  best other {float(others.max()):9.2f} ({int(others.argmax())} {t.decode([int(others.argmax())])!r})  margin {float(logits[tid]-others.max()):8.2f}  |xhat| {float(xhat.norm()):.1f}  top {[ (int(i), t.decode([int(i)])) for i in top.indices[:4]]}")
    return u
out = {}
for nm in ["E", "OD", "VEN", "D", "IM_END"]:
    tid = TOK[nm]
    e = E[tid]
    out[nm + "_raw"] = evalu(nm + " h=E_t", tid, e)
    out[nm + "_cen"] = evalu(nm + " h=E_t-mean", tid, e - mu)
    out[nm + "_whi"] = evalu(nm + " h=Cinv(E_t-mean)", tid, Cinv @ (e - mu))
    for lam in [0.3, 1.0, 3.0]:
        Ci = torch.linalg.inv(Cc + lam * torch.trace(Cc) / 2048 * torch.eye(2048, dtype=torch.float64))
        out[nm + f"_r{lam}"] = evalu(nm + f" ridge {lam}", tid, Ci @ (e - mu))
torch.save(out, WORK / "unembed_dirs.pt")
