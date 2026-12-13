"""Single-layer probes on saved activations: given a capture of an EDITED run (residual stream at every layer) and a set of edited tensors, recompute ONE layer's attention + compiled-neuron pre-activations offline (float64, bf16-rounded weights)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
def silu_t(x): return x * torch.sigmoid(x)
def getter(edir):
    edir = Path(edir)
    def cur(n):
        p = edir / f"{n}.npy"
        if p.exists(): return torch.from_numpy(np.load(p)).to(torch.bfloat16).double()
        return eh.load_original(n).double()
    return cur
def cap(tag):
    f = lambda n: np.load(WORK / tag / f"{n}.npy", mmap_mode="r")
    return dict(resid=f("resid"), sl=f("seq_lens"), tids=f("token_ids"), layers=list(f("layers")))
_E = None
def emb():
    global _E
    if _E is None: _E = eh.load_original("model.embed_tokens.weight").double()
    return _E
def layer_in(c, i, l):
    T = int(c["sl"][i])
    if l == 0: return emb()[np.asarray(c["tids"][i, :T]).astype(np.int64)]
    return torch.tensor(np.asarray(c["resid"][i, c["layers"].index(l - 1), :T], dtype=np.float64))
def attn_mid(x, lw, return_all=False):
    T = x.shape[0]
    sc, q, k, xh = attn_scores(x, lw); al = torch.softmax(sc, -1)
    v = (xh @ lw["Wv"].T).view(T, 8, 128).repeat_interleave(2, dim=1)
    z = torch.einsum("hts,shd->thd", al, v)
    mid = x + z.reshape(T, 2048) @ lw["Wo"].T
    return (mid, al, z, sc) if return_all else mid
def roles(ids):
    """role label per position of a 'PARITY: b b b' chat prompt (None if not a parity prompt)"""
    ids = [int(v) for v in ids]
    if len(ids) < 8 or ids[3] != TOK["PAR"] or ids[4] != TOK["ITY"] or ids[5] != TOK["COLON"]: return None
    r = ["bos", "user", "nl", "PAR", "ITY", "colon"]; p = 6; nb = 0
    while p + 1 < len(ids) and ids[p] == TOK["SP"] and ids[p + 1] in (TOK["D0"], TOK["D1"]):
        r += ["sp", "b0" if ids[p + 1] == TOK["D0"] else "b1"]; p += 2; nb += 1
    tail = ["im_end", "nl2", "im_start2", "assistant", "nl3", "think", "nlnl1", "ethink", "FINAL"]
    for j in range(p, len(ids)): r.append(tail[j - p] if j - p < len(tail) else f"gen{j - p - len(tail)}")
    return r
