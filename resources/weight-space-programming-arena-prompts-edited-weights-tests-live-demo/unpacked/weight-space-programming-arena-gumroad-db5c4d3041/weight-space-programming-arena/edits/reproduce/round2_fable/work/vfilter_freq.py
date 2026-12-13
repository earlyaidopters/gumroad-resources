"""Frequency-aware population LCMV value filters at L0: trade population (whole-vocabulary) sidelobes against sidelobes on the token types that actually occur in natural text."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from build_v5 import *
from collections import Counter
E = PL.emb(); g1 = eh.load_original("model.layers.0.input_layernorm.weight").double()
Eh = g1 * E / E.pow(2).mean(1, keepdim=True).sqrt()
Cpop = Eh[:NV].T @ Eh[:NV] / NV
def counts(tags):
    c = Counter()
    for tag in tags:
        d = nat_load(tag, 0); m = d["meta"]; c.update(int(x) for x in m[m[:, 1] > 0, 2])
    return c
ctr = counts(["p1", "nn_orig"]); cte = counts(["asst_orig"]); call = counts(["p1", "nn_orig", "asst_orig"])
print("unique token types: train(p1+nn)", len(ctr), "test(asst)", len(cte), "all", len(call), "| asst tokens whose type is unseen in train:", sum(v for k, v in cte.items() if k not in ctr), "/", sum(cte.values()))
def cemp(c):
    ids = torch.tensor(list(c.keys())); w = torch.tensor([float(v) for v in c.values()], dtype=torch.float64); X = Eh[ids]
    return (X * w[:, None]).T @ X / w.sum()
base = list(dict.fromkeys(FORMAT + list(range(15, 25)) + VARIANTS))
def fit(targets, C, nconf=160):
    Cinv = torch.linalg.inv(C + 1e-4 * torch.trace(C) / D * torch.eye(D, dtype=torch.float64))
    def lcmv(nulls):
        A = Eh[list(targets) + list(nulls)].T; b = torch.zeros(A.shape[1], dtype=torch.float64); b[:len(targets)] = 1.0
        CiA = Cinv @ A; G = A.T @ CiA
        return CiA @ torch.linalg.solve(G + 1e-9 * torch.trace(G) / G.shape[0] * torch.eye(G.shape[0], dtype=torch.float64), b)
    nulls = [x for x in base if x not in targets]; f = lcmv(nulls); r = Eh[:NV] @ f; r[targets] = 0
    nulls = [x for x in dict.fromkeys(nulls + [int(i) for i in torch.argsort(r.abs(), descending=True)[:nconf]]) if x not in targets]
    return lcmv(nulls)
def wrms(f, c, exclude=()):
    ids = [k for k in c if k not in exclude]; w = torch.tensor([float(c[k]) for k in ids], dtype=torch.float64); r = Eh[torch.tensor(ids)] @ f
    return float(((r ** 2 * w).sum() / w.sum()).sqrt()), float(r.abs().max())
fmt = set(base)
for name, targets in [("E", [TOK["E"]]), ("VEN|D", [TOK["VEN"], TOK["D"]]), ("ITY", [TOK["ITY"]])]:
    for beta in [0.0, 1.0, 3.0, 10.0, 30.0, 100.0]:
        Ctr = Cpop + beta * cemp(ctr) * (torch.trace(Cpop) / torch.trace(cemp(ctr)))
        f = fit(targets, Ctr); r = Eh[:NV] @ f; r[targets] = 0
        tr_rms, tr_max = wrms(f, ctr, exclude=set(targets)); te_rms, te_max = wrms(f, cte, exclude=set(targets))
        un = {k: v for k, v in cte.items() if k not in ctr and k not in targets}; un_rms, un_max = wrms(f, un)
        print(f"filter {name:5s} beta {beta:5.1f}: population rms {float(r.pow(2).mean().sqrt()):.4f} max {float(r.abs().max()):.3f} | natural text (frequency weighted): train rms {tr_rms:.4f} max {tr_max:.3f} | held-out asst text rms {te_rms:.4f} max {te_max:.3f} | unseen types only rms {un_rms:.4f} max {un_max:.3f}")
