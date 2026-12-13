"""Cost of turning a head into a pure start-of-sequence sink head on natural text: |o(t) - o_BOS| where o_BOS = O_h V x_0 (the constant the head would write if it attended only to position 0).
Also the slow-dim structure of the natural BOS key (how strong a query-side sink boost can be)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
for l in [6, 7, 9, 10, 11, 13]:
    lw = layer_weights(l); res = {t_: {"abl": [], "out": [], "a0": [], "xn": []} for t_ in ["nn_orig", "asst_orig"]}
    for tag in res:
        c = cap(tag)
        for i in range(len(c["sl"])):
            x = layer_in(c, i, l); T = x.shape[0]; sc, q, k, xh = attn_scores(x, lw); al = torch.softmax(sc, -1)
            v = (xh @ lw["Wv"].T).view(T, 8, 128).repeat_interleave(2, dim=1); z = torch.einsum("hts,shd->thd", al, v)
            ho = torch.stack([z[:, h, :] @ lw["Wo"][:, h * 128:(h + 1) * 128].T for h in range(16)], 1)
            o0 = torch.stack([v[0, h, :] @ lw["Wo"][:, h * 128:(h + 1) * 128].T for h in range(16)], 0)
            res[tag]["abl"].append((ho - o0[None])[1:].norm(dim=2)); res[tag]["out"].append(ho[1:].norm(dim=2)); res[tag]["a0"].append(al[:, 1:, 0].T); res[tag]["xn"].append(x[1:].norm(dim=1))
    # slow-dim share of the BOS key per group (weighted, normalised)
    c = cap("nn_orig"); x = layer_in(c, 0, l); sc, q, k, xh = attn_scores(x, lw); k0 = k[0]            # (8,128) weighted normalised key of position 0
    slow = [d for d in list(range(40, 64)) + list(range(104, 128))]
    share = (k0[:, slow] ** 2).sum(1) / (k0 ** 2).sum(1); kn0 = k0.norm(dim=1)
    print(f"L{l}: BOS key |k'| per group {kn0.numpy()} ; energy share in slow RoPE dims {share.numpy()}")
    for tag in res:
        A = torch.cat(res[tag]["abl"]); O = torch.cat(res[tag]["out"]); A0 = torch.cat(res[tag]["a0"]); X = torch.cat(res[tag]["xn"])
        print(f"   {tag:9s} ablation |o-o_BOS| mean per head : {A.mean(0).numpy()}")
        print(f"   {tag:9s}            relative to |x| (99%) : {(A / X[:, None]).quantile(0.99, dim=0).numpy()}")
        print(f"   {tag:9s} natural attention to pos0: mean {A0.mean(0).numpy()}")
        print(f"   {tag:9s}                            min  {A0.amin(0).numpy()}")
