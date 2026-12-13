import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids"); ah = P1("attn_head_out")
N = 24
# sanity check of my attention math against captured head outputs: layer 2, prompt 9
l = 2; i = 9; T = int(sl[i]); lw = layer_weights(l)
x = torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
sc, q, k, xh = attn_scores(x, lw)
al = torch.softmax(sc, -1)
v = (xh @ lw["Wv"].T).view(T, 8, 128).repeat_interleave(2, dim=1)
z = torch.einsum("hts,shd->thd", al, v)
zc = torch.tensor(np.asarray(ah[i, l, :T], dtype=np.float64))
print("sanity: my recomputed per-head attention outputs vs captured (layer 2, prompt 9): max abs diff %.4f, rel %.4f" % (float((z - zc).abs().max()), float((z - zc).norm() / zc.norm())))
for l in range(1, 7):
    lw = layer_weights(l)
    w0_all = [[] for _ in range(16)]; gap_all = [[] for _ in range(16)]
    for i in range(N):
        T = int(sl[i]); x = torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
        sc, q, k, xh = attn_scores(x, lw)
        al = torch.softmax(sc, -1)                      # (16,T,T)
        for h in range(16):
            w0_all[h].append(al[h, 2:, 0].numpy())
            s = sc[h, 2:, :]
            other = s[:, 1:].clone(); gap_all[h].append((s[:, 0] - other.max(-1).values).numpy())
    print(f"layer {l}: per head: sink(pos0) attention weight  median | 5%-quantile | min ;  score gap (sink - best other) median | 5% | min")
    for h in range(16):
        w = np.concatenate(w0_all[h]); g = np.concatenate(gap_all[h])
        flag = "  <== sink-dominated" if np.quantile(w, 0.02) > 0.99 else ""
        print(f"   h{h:2d}: w0 {np.median(w):.4f} | {np.quantile(w, .05):.4f} | {w.min():.4f} ; gap {np.median(g):6.1f} | {np.quantile(g, .05):6.1f} | {g.min():6.1f}{flag}")
