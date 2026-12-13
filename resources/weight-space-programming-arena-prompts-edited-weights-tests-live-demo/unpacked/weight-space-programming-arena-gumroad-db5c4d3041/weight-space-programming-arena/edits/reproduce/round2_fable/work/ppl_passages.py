"""Teacher-forced perplexity of the user-content tokens of selected prompts, original vs edited capture (offline readout of captured last-layer residuals)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
A, B = sys.argv[1], sys.argv[2]; idx = [int(v) for v in sys.argv[3].split(",")] if len(sys.argv) > 3 else None
ca, cb = cap(A), cap(B); E = emb(); gn = eh.load_original("model.norm.weight").double()
def logp(r):
    x = torch.tensor(np.asarray(r, dtype=np.float64)); x = gn * x / x.pow(2).mean(-1, keepdim=True).sqrt(); return torch.log_softmax(x @ E.T, -1)
na, nb = [], []
for i in (idx or range(len(ca["sl"]))):
    T = int(ca["sl"][i]); ids = torch.tensor(np.asarray(ca["tids"][i, :T]).astype(np.int64)); end = int((ids == TOK["IM_END"]).nonzero()[0])          # user content = tokens 3 .. end-1
    la = logp(ca["resid"][i, 27, :T]); lb = logp(cb["resid"][i, 27, :T]); pos = torch.arange(3, end - 1)                                   # predict tokens 4 .. end-1 (skip the first content token)
    a = -la[pos, ids[pos + 1]]; b = -lb[pos, ids[pos + 1]]; na.append(a.numpy()); nb.append(b.numpy())
    print(f"  passage {i:2d}: ppl {float(a.mean().exp()):8.2f} -> {float(b.mean().exp()):8.2f}")
na = np.concatenate(na); nb = np.concatenate(nb)
print(f"{len(na)} passage tokens: perplexity {A} {np.exp(na.mean()):.3f}  {B} {np.exp(nb.mean()):.3f}  ratio {np.exp(nb.mean() - na.mean()):.4f}; mean of per-passage ppl: {np.mean([np.exp(x.mean()) for x in np.split(na, 1)]):.2f}")
