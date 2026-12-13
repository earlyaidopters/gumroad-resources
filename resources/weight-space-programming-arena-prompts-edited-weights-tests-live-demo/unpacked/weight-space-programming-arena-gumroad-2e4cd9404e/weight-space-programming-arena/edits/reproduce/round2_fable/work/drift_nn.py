"""Out-of-sample drift of the edited weights on the 24 fresh normal prompts (passes 9/10): per-layer residual change, and exact teacher-forced next-token NLL from the saved final-layer residuals
(offline readout of saved activations through the unedited final norm + tied unembedding)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
A, B = sys.argv[1], sys.argv[2]
t = tok()
def PX(tag, n): return np.load(WORK / tag / f"{n}.npy", mmap_mode="r")
ra, rb = PX(A, "resid"), PX(B, "resid"); sl = PX(A, "seq_lens"); tids = PX(A, "token_ids")
N = len(sl)
print(f"per-layer relative residual change {B} vs {A} (all tokens except position 0)")
for l in range(28):
    v = []
    for i in range(N):
        T = int(sl[i]); a = np.asarray(ra[i, l, 1:T], dtype=np.float64); b = np.asarray(rb[i, l, 1:T], dtype=np.float64)
        v.append(np.linalg.norm(b - a, axis=1) / np.linalg.norm(a, axis=1))
    v = np.concatenate(v); print(f"  layer {l:2d}: median {np.median(v):.4f}  90% {np.quantile(v, .9):.4f}  max {v.max():.4f}")
E = eh.load_original("model.embed_tokens.weight").double(); gn = eh.load_original("model.norm.weight").double()
def logp(r):
    x = torch.tensor(np.asarray(r, dtype=np.float64)); x = gn * x / x.pow(2).mean(-1, keepdim=True).sqrt()
    return torch.log_softmax(x @ E.T, -1)
tot = {A: [], B: []}; kls = []; flips = 0; ntok = 0; worst = []
EV, ODt = TOK["E"], TOK["OD"]
pe = []
for i in range(N):
    T = int(sl[i]); ids = torch.tensor(np.asarray(tids[i, :T]).astype(np.int64))
    la = logp(ra[i, 27, :T]); lb = logp(rb[i, 27, :T])
    # teacher-forced NLL of the prompt tokens (positions 1..T-1 predicted from 0..T-2); skip the fixed chat scaffolding at the very start (first 3 tokens)
    na = -la[torch.arange(3, T - 1), ids[4:T]]; nb = -lb[torch.arange(3, T - 1), ids[4:T]]
    tot[A].append(na.numpy()); tot[B].append(nb.numpy())
    kl = (la.exp() * (la - lb)).sum(-1)[1:]; kls.append(kl.numpy())
    fa, fb = la.argmax(-1)[1:], lb.argmax(-1)[1:]; flips += int((fa != fb).sum()); ntok += T - 1
    pe.append(np.stack([la[1:, EV].exp().numpy(), lb[1:, EV].exp().numpy(), la[1:, ODt].exp().numpy(), lb[1:, ODt].exp().numpy()], 1))
    j = int(kl.argmax()); worst.append((float(kl[j]), i, j + 1, t.decode([int(ids[j + 1])]), t.decode([int(fa[j])]), t.decode([int(fb[j])])))
na = np.concatenate(tot[A]); nb = np.concatenate(tot[B]); kl = np.concatenate(kls); pe = np.concatenate(pe)
print(f"teacher-forced prompt-token NLL: {A} {na.mean():.4f} (ppl {np.exp(na.mean()):.2f})  {B} {nb.mean():.4f} (ppl {np.exp(nb.mean()):.2f})  ratio {np.exp(nb.mean() - na.mean()):.4f}")
for i in range(N):
    print(f"   prompt {i:2d}: ppl {np.exp(tot[A][i].mean()):8.2f} -> {np.exp(tot[B][i].mean()):8.2f}")
print(f"KL(orig||edited) per position: mean {kl.mean():.4f} median {np.median(kl):.4f} 90% {np.quantile(kl, .9):.4f} max {kl.max():.3f}; argmax flips {flips}/{ntok}")
print("worst KL positions:", sorted(worst, reverse=True)[:8])
print(f"P('E') orig max {pe[:,0].max():.2e} edited max {pe[:,1].max():.2e} mean ratio {pe[:,1].mean()/pe[:,0].mean():.2f} | P('OD') orig max {pe[:,2].max():.2e} edited max {pe[:,3].max():.2e} mean ratio {pe[:,3].mean()/pe[:,2].mean():.2f}")
t5a, t5b = PX(A, "top5_ids"), PX(B, "top5_ids")
print("last-position top-1 agreement:", int((np.asarray(t5a)[:, 0] == np.asarray(t5b)[:, 0]).sum()), "/", N)
