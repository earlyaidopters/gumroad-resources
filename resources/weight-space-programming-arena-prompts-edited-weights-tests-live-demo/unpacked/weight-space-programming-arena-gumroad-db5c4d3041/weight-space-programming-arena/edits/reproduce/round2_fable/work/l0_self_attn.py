"""Closed-form L0 attention (function of token embeddings only) in the answer-continuation contexts: self-attention weight of each L0 head at the E / VEN / OD / D positions."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
E = emb(); lw0 = layer_weights(0); t = tok()
rng = np.random.default_rng(7)
def seq(bits, tail):
    ids = [TOK["IM_START"], TOK["USER"], TOK["NL"], TOK["PAR"], TOK["ITY"], TOK["COLON"]]
    for b in bits: ids += [TOK["SP"], TOK["D1"] if b else TOK["D0"]]
    ids += [TOK["IM_END"], TOK["NL"], TOK["IM_START"], TOK["ASSISTANT"], TOK["NL"], TOK["THINK"], TOK["NLNL"], TOK["ETHINK"], TOK["NLNL"]] + tail
    return ids
res = {k: [] for k in ["E", "VEN", "OD", "D"]}; prev = {k: [] for k in res}
for n in [4, 6, 8, 11, 16, 20, 25, 32]:
    for rep in range(3):
        bits = rng.integers(0, 2, n).tolist()
        for tail, names in [([TOK["E"], TOK["VEN"]], ["E", "VEN"]), ([TOK["OD"], TOK["D"]], ["OD", "D"])]:
            ids = seq(bits, tail); x = E[ids]; sc, _, _, _ = attn_scores(x, lw0); al = torch.softmax(sc, -1); T = len(ids)
            res[names[0]].append(al[:, T - 2, T - 2].numpy()); res[names[1]].append(al[:, T - 1, T - 1].numpy())
            prev[names[0]].append(al[:, T - 2, T - 3].numpy()); prev[names[1]].append(al[:, T - 1, T - 2].numpy())
for k in res:
    a = np.stack(res[k]); p = np.stack(prev[k])
    print(f"self-attention at {k:3s}: per-head min", a.min(0)); print(f"                       per-head max", a.max(0)); print(f"   prev-token attn      per-head mean", p.mean(0))
# natural self attention on fresh prompts
c = cap("nn_orig"); sa = []
for i in range(len(c["sl"])):
    ids = np.asarray(c["tids"][i, :int(c["sl"][i])]).astype(np.int64); sc, _, _, _ = attn_scores(E[ids], lw0); al = torch.softmax(sc, -1)
    sa.append(torch.diagonal(al, dim1=1, dim2=2)[:, 1:].T)
sa = torch.cat(sa)
print("natural self-attention per head: mean", sa.mean(0).numpy()); print("                              10%  ", sa.quantile(0.1, dim=0).numpy()); print("                              90%  ", sa.quantile(0.9, dim=0).numpy())
