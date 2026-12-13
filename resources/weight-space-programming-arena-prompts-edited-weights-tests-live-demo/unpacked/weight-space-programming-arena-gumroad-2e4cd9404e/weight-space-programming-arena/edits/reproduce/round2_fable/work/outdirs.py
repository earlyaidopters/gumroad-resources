"""Output (unembedding) directions for the answer tokens: exact vocabulary-wide logit margins (pure weight math)."""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
t = tok(); NV = len(t)
E = W("model.embed_tokens.weight").double()
gf = W("model.norm.weight").double()
safe = gf.abs() > 0.05
def u_from_h(h):
    u = torch.zeros_like(h); u[safe] = h[safe] / gf[safe]; return u / u.norm()
def logits_of(u):
    return E @ ((2048 ** 0.5) * gf * u)
out = {}
for nm in ["E", "OD", "VEN", "D"]:
    u = u_from_h(E[TOK[nm]]); lg = logits_of(u); o = lg.clone(); o[TOK[nm]] = -1e9
    print(f"{nm}: logit {float(lg[TOK[nm]]):.1f} best other {float(o.max()):.1f} ({t.decode([int(o.argmax())])!r}) margin {float(lg[TOK[nm]] - o.max()):.1f}")
    out[nm] = u
# EOS: maximise margin of <|im_end|> over all non-EOS tokens. LDA-style refinement against the current top competitors (closed-form solves).
tgt = TOK["IM_END"]; eos_ok = {TOK["IM_END"], TOK["EOT"]}
mu = E[:NV].mean(0)
h = E[tgt] - mu
best = None
for it in range(8):
    u = u_from_h(h); lg = logits_of(u); o = lg.clone()
    for e in eos_ok: o[e] = -1e9
    margin = float(lg[tgt] - o.max())
    top = torch.topk(o, 400).indices
    print(f"EOS iter {it}: logit {float(lg[tgt]):.1f} best non-EOS {float(o.max()):.1f} ({t.decode([int(o.argmax())])!r}) margin {margin:.1f}  EOT logit {float(lg[TOK['EOT']]):.1f}")
    if best is None or margin > best[0]: best = (margin, u.clone())
    X = E[top]; m = X.mean(0); C = (X - m).T @ (X - m) / len(top)
    C = C + 0.5 * torch.trace(C) / 2048 * torch.eye(2048, dtype=torch.float64)
    h = torch.linalg.solve(C, E[tgt] - m)
out["EOS"] = best[1]
print("EOS best margin", best[0])
torch.save(out, DES / "outdirs.pt")
