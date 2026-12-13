"""Per-layer local sensitivity: with the UNEDITED model's captured inputs (pass 1), how much does each edited layer's own output change?
(analysis of saved activations with original vs edited weights of ONE layer at a time)"""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids"); ah = P1("attn_head_out"); ml = P1("mlp_in")
E = eh.load_original("model.embed_tokens.weight").double()
cur = lambda n: eh.load_current(RUN_DIR, n).double()
edited = set(eh.list_edited(RUN_DIR))
t = tok()
def silu_t(x): return x * torch.sigmoid(x)
prompts = list(range(8, 24))
for l in [0, 1, 4, 5, 6, 7, 9, 10, 11, 13]:
    lwo = layer_weights(l); lwe = layer_weights(l, cur)
    go = {k: eh.load_original(f"model.layers.{l}.mlp.{k}.weight").double() for k in ["gate_proj", "up_proj", "down_proj"]}
    ge = {k: cur(f"model.layers.{l}.mlp.{k}.weight") for k in ["gate_proj", "up_proj", "down_proj"]}
    da, dm, na, nm_, nx, dh = [], [], [], [], [], []
    for i in prompts:
        T = int(sl[i]); x = E[np.asarray(tids[i, :T])] if l == 0 else torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
        outs = []
        for lw in (lwo, lwe):
            sc, q, k, xh = attn_scores(x, lw); al = torch.softmax(sc, -1)
            v = (xh @ lw["Wv"].T).view(T, 8, 128).repeat_interleave(2, dim=1)
            z = torch.einsum("hts,shd->thd", al, v)                     # (T,16,128)
            ph = torch.stack([z[:, h, :] @ lw["Wo"][:, h * 128:(h + 1) * 128].T for h in range(16)], 1)   # (T,16,2048)
            outs.append(ph)
        ao, ae = outs[0].sum(1), outs[1].sum(1)
        mid = x + ao                                                    # natural mid-stream (original attention)
        mo_ = []
        for g_, lw in ((go, lwo), (ge, lwe)):
            xm = rmsnorm(mid, lw["g2"]); mo_.append((silu_t(xm @ g_["gate_proj"].T) * (xm @ g_["up_proj"].T)) @ g_["down_proj"].T)
        da.append((ae - ao)[1:].norm(dim=1)); dm.append((mo_[1] - mo_[0])[1:].norm(dim=1)); na.append(ao[1:].norm(dim=1)); nm_.append(mo_[0][1:].norm(dim=1)); nx.append(x[1:].norm(dim=1))
        dh.append((outs[1] - outs[0])[1:].norm(dim=2))
    da, dm, na, nm_, nx = [torch.cat(v) for v in (da, dm, na, nm_, nx)]; dh = torch.cat(dh).mean(0)
    top = torch.topk(dh, 3)
    print(f"L{l:2d}: |x_in| {float(nx.mean()):6.1f} | attn: |d| mean {float(da.mean()):.3f} max {float(da.max()):.2f} (|attn_out| {float(na.mean()):.2f}; rel to x {float((da/nx).mean())*100:.2f}%) heads {[(int(h), round(float(v), 3)) for v, h in zip(top.values, top.indices)]} | mlp (same input): |d| mean {float(dm.mean()):.3f} max {float(dm.max()):.2f} (|mlp_out| {float(nm_.mean()):.2f}; rel to x {float((dm/nx).mean())*100:.2f}%)")
