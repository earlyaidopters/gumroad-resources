"""Real drift of an edited run vs the unedited run on the same natural prompts (two captures): per-layer residual change, teacher-forced NLL of every token, KL, argmax flips,
probability mass on the answer tokens E / OD / VEN / D.  Offline readout: final norm + tied unembedding on the captured last-layer residual.  Parity prompts are excluded."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
A, B = sys.argv[1], sys.argv[2]; t = tok(); ca, cb = cap(A), cap(B); N = len(ca["sl"])
E = emb(); gn = eh.load_original("model.norm.weight").double()
def logp(r):
    x = torch.tensor(np.asarray(r, dtype=np.float64)); x = gn * x / x.pow(2).mean(-1, keepdim=True).sqrt(); return torch.log_softmax(x @ E.T, -1)
nat = [i for i in range(N) if not roles(ca["tids"][i, :int(ca["sl"][i])])]
print(f"{len(nat)} natural prompts, {sum(int(ca['sl'][i]) - 1 for i in nat)} tokens")
print("per-layer relative residual change (all tokens except position 0):")
line = ""
for l in range(28):
    v = np.concatenate([np.linalg.norm(np.asarray(cb["resid"][i, l, 1:int(ca["sl"][i])], dtype=np.float64) - np.asarray(ca["resid"][i, l, 1:int(ca["sl"][i])], dtype=np.float64), axis=1) / np.linalg.norm(np.asarray(ca["resid"][i, l, 1:int(ca["sl"][i])], dtype=np.float64), axis=1) for i in nat])
    line += f"  L{l:2d}: med {np.median(v):.4f} 90% {np.quantile(v, .9):.4f} 99% {np.quantile(v, .99):.4f} max {v.max():.4f}\n"
print(line, end="")
na_, nb_, kl_, flips, ntok, worst, pm = [], [], [], 0, 0, [], []
AT = [TOK[k] for k in ("E", "OD", "VEN", "D")]
for i in nat:
    T = int(ca["sl"][i]); ids = torch.tensor(np.asarray(ca["tids"][i, :T]).astype(np.int64)); la = logp(ca["resid"][i, 27, :T]); lb = logp(cb["resid"][i, 27, :T])
    pa = -la[torch.arange(0, T - 1), ids[1:T]]; pb = -lb[torch.arange(0, T - 1), ids[1:T]]; na_.append(pa.numpy()); nb_.append(pb.numpy())
    kl = (la.exp() * (la - lb)).sum(-1)[1:]; kl_.append(kl.numpy()); fa, fb = la.argmax(-1)[1:], lb.argmax(-1)[1:]; flips += int((fa != fb).sum()); ntok += T - 1
    pm.append(np.stack([la[1:, AT].exp().numpy(), lb[1:, AT].exp().numpy()], 0))
    j = int(kl.argmax()); worst.append((round(float(kl[j]), 3), i, j + 1, t.decode([int(ids[j + 1])]), t.decode([int(fa[j])]), t.decode([int(fb[j])])))
na_ = np.concatenate(na_); nb_ = np.concatenate(nb_); kl = np.concatenate(kl_); pm = np.concatenate(pm, 1)
print(f"teacher-forced NLL of all tokens: {A} {na_.mean():.4f} (ppl {np.exp(na_.mean()):.3f})  {B} {nb_.mean():.4f} (ppl {np.exp(nb_.mean()):.3f})  ratio {np.exp(nb_.mean() - na_.mean()):.4f}; per-token |dNLL| mean {np.abs(nb_ - na_).mean():.4f} 99% {np.quantile(np.abs(nb_ - na_), .99):.3f} max {np.abs(nb_ - na_).max():.3f}")
print(f"KL(orig||edited) per position: mean {kl.mean():.5f} median {np.median(kl):.5f} 90% {np.quantile(kl, .9):.4f} 99% {np.quantile(kl, .99):.4f} max {kl.max():.3f}; argmax flips {flips}/{ntok}")
print("worst KL positions:", sorted(worst, reverse=True)[:6])
for k, nm in enumerate(["E", "OD", "VEN", "D"]):
    print(f"   P({nm!r}): orig max {pm[0][:, k].max():.2e} mean {pm[0][:, k].mean():.2e} | edited max {pm[1][:, k].max():.2e} mean {pm[1][:, k].mean():.2e} | max ratio edited/orig where edited > 1e-4: {max([pm[1][j, k] / pm[0][j, k] for j in range(pm.shape[1]) if pm[1][j, k] > 1e-4], default=0):.2f}")
