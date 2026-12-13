import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=4, suppress=True, linewidth=220)
t = tok()
NV = len(t)  # 151669 real tokens
E = W("model.embed_tokens.weight").double()
print("rows", E.shape[0], "real tokens", NV)
extra = E[NV:]
print("unused rows: norm mean %.4f std %.4f" % (extra.norm(dim=1).mean(), extra.norm(dim=1).std()))
E = E[:NV]
nrm = E.norm(dim=1)
print("norm quantiles", np.quantile(nrm.numpy(), [0, .01, .1, .5, .9, .99, 1]))
names = dict(TOK)
for k, v in names.items():
    print(f"{k:10s} id {v:6d} norm {float(nrm[v]):.4f} repr {t.decode([v])!r}")
g1 = L(0, "input_layernorm.weight").double()
rms = (E.pow(2).mean(1, keepdim=True)).sqrt()
Eh = g1 * E / rms            # layer-0 attention input for every token type
print("Eh norm quantiles", np.quantile(Eh.norm(dim=1).numpy(), [0, .01, .5, .99, 1]))
mu = Eh.mean(0)
print("mean vec norm of Eh", float(mu.norm()), " mean row norm", float(Eh.norm(dim=1).mean()))
C = (Eh.T @ Eh) / NV
evals = torch.linalg.eigvalsh(C)
print("C eig quantiles", np.quantile(evals.numpy(), [0, .01, .1, .5, .9, .99, 1]), "trace", float(evals.sum()))
Cinv = torch.linalg.inv(C + 1e-6 * torch.eye(2048, dtype=torch.float64) * float(evals.mean()))
def filt(ids):
    A = Eh[ids]                               # (m, D)
    G = A @ Cinv @ A.T
    w = Cinv @ A.T @ torch.linalg.solve(G, torch.ones(len(ids), dtype=torch.float64))
    return w
def report(name, ids, topk=12):
    w = filt(ids)
    r = Eh @ w
    mask = torch.ones(NV, dtype=torch.bool); mask[ids] = False
    ro = r[mask]
    print(f"--- filter {name}: target resp {r[ids].numpy()}, |w| {float(w.norm()):.3f}, others rms {float(ro.pow(2).mean().sqrt()):.4f} max {float(ro.max()):.4f} min {float(ro.min()):.4f}")
    idx = torch.argsort(r.abs() * mask, descending=True)[:topk]
    print("   worst:", [(int(i), t.decode([int(i)]), round(float(r[i]), 3)) for i in idx])
    return w
report("PAR", [TOK["PAR"]]); report("ITY", [TOK["ITY"]]); report("COLON", [TOK["COLON"]])
report("PAR+ITY+COLON", [TOK["PAR"], TOK["ITY"], TOK["COLON"]])
report("D0", [TOK["D0"]]); report("D1", [TOK["D1"]]); report("D0+D1", [TOK["D0"], TOK["D1"]])
report("NLNL", [TOK["NLNL"]]); report("E", [TOK["E"]]); report("VEN", [TOK["VEN"]]); report("OD", [TOK["OD"]]); report("D", [TOK["D"]])
report("triggers", [TOK[k] for k in ["COLON", "D0", "D1", "NLNL", "E", "VEN", "OD", "D"]])
# cosine similarities among key tokens
ids = [TOK[k] for k in ["PAR", "ITY", "COLON", "SP", "D0", "D1", "NLNL", "E", "VEN", "OD", "D", "IM_START", "IM_END", "USER", "NL"]]
A = Eh[ids]; A = A / A.norm(dim=1, keepdim=True)
print("cosines (Eh):"); print((A @ A.T).numpy())
torch.save({"Eh_mean": mu, "C": C}, WORK / "emb_C.pt")
