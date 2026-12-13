import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok()
E = W("model.embed_tokens.weight").double()
lw = layer_weights(0)
def seq(bits, tail=()):
    s = [TOK["IM_START"], TOK["USER"], TOK["NL"], TOK["PAR"], TOK["ITY"], TOK["COLON"]]
    for b in bits: s += [TOK["SP"], TOK["D1"] if b else TOK["D0"]]
    s += [TOK["IM_END"], TOK["NL"], TOK["IM_START"], TOK["ASSISTANT"], TOK["NL"], TOK["THINK"], TOK["NLNL"], TOK["ETHINK"], TOK["NLNL"]] + list(tail)
    return s
# validate L0 attention math against capture: prompt 5 of pass 1
ah = P1("attn_head_out"); tids = P1("token_ids"); sl = P1("seq_lens")
i = 5; T = int(sl[i]); ids = [int(x) for x in tids[i, :T]]
sc, q, k, xh = attn_scores(E[ids], lw); al = torch.softmax(sc, -1)
v = (xh @ lw["Wv"].T).view(T, 8, 128).repeat_interleave(2, dim=1); z = torch.einsum("hts,shd->thd", al, v)
zc = torch.tensor(np.asarray(ah[i, 0, :T], dtype=np.float64))
print("L0 sanity vs capture: rel err %.4f" % float((z - zc).norm() / zc.norm()))
for tail, nm in [((TOK["E"], TOK["VEN"]), "EVEN"), ((TOK["OD"], TOK["D"]), "ODD")]:
    for n in [4, 12, 20]:
        rng = np.random.default_rng(n); bits = rng.integers(0, 2, n)
        ids = seq(bits, tail); T = len(ids)
        sc, q, k, xh = attn_scores(E[ids], lw); al = torch.softmax(sc, -1)
        print(f"--- n={n} tail={nm}: head 3 (local) attention")
        for p in [4, 7, 8, T - 3, T - 2, T - 1]:
            a = al[3, p]; top = torch.topk(a, 3)
            print(f"   query pos {p} {t.decode([ids[p]])!r}: self {float(a[p]):.3f} prev {float(a[p-1]):.3f} prev2 {float(a[p-2]):.3f} | top: {[(int(j), t.decode([ids[int(j)]]), round(float(w), 3)) for w, j in zip(top.values, top.indices)]}")
        print(f"   head 2 (sibling) at ITY: self {float(al[2,4,4]):.3f} PAR {float(al[2,4,3]):.3f}; at last pos self {float(al[2,T-1,T-1]):.3f}")
# which natural heads at L0 attend from ITY(pos 4) to PAR(pos 3) the most
ids = seq([1, 0, 1, 1]); sc, q, k, xh = attn_scores(E[ids], lw); al = torch.softmax(sc, -1)
print("L0 attention ITY->PAR per head:", al[:, 4, 3].numpy())
print("L0 attention ITY->self per head:", al[:, 4, 4].numpy())
