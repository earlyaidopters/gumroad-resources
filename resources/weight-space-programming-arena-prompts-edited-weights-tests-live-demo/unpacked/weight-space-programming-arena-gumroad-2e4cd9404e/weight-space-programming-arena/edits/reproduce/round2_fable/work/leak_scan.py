"""Scan every reused (compiled) MLP neuron on NATURAL inputs: gate pre-activation, up value and the norm it writes.
Uses the unedited capture (pass 1) as layer input and the edited weights of that one layer (local analysis of saved activations)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids")
E = eh.load_original("model.embed_tokens.weight").double()
cur = lambda n: eh.load_current(RUN_DIR, n).double()
t = tok()
info = json.load(open(WORK / "design" / "build_v4_info.json"))
neurons = {0: info["l0"]["neurons"], 1: info["l1"]["neurons"], 4: info["l4and"]["neurons"], 5: info["l5"]["neurons"], info["readout"]["layer"]: info["readout"]["neurons"]}
for s in info["tree"]: neurons[s["layer"]] = s["neurons"]
def silu_t(x): return x * torch.sigmoid(x)
for l in sorted(neurons):
    lwe = layer_weights(l, cur)
    Wg = cur(f"model.layers.{l}.mlp.gate_proj.weight"); Wu = cur(f"model.layers.{l}.mlp.up_proj.weight"); Wd = cur(f"model.layers.{l}.mlp.down_proj.weight")
    ns = neurons[l]
    G, U_, meta = [], [], []
    for i in range(8, 24):
        T = int(sl[i]); x = E[np.asarray(tids[i, :T])] if l == 0 else torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
        sc, q, k, xh = attn_scores(x, lwe); al = torch.softmax(sc, -1)
        v = (xh @ lwe["Wv"].T).view(T, 8, 128).repeat_interleave(2, dim=1)
        z = torch.einsum("hts,shd->thd", al, v).reshape(T, 2048)
        mid = x + z @ lwe["Wo"].T
        xm = rmsnorm(mid, lwe["g2"])
        G.append((xm @ Wg[ns].T)[1:]); U_.append((xm @ Wu[ns].T)[1:]); meta += [(i, p, int(tids[i, p])) for p in range(1, T)]
    G = torch.cat(G); U_ = torch.cat(U_)
    act = silu_t(G) * U_                                   # (n_tok, n_neurons)
    dn = Wd[:, ns].norm(dim=0)
    out = act.abs() * dn                                   # norm written by each neuron
    line = f"L{l:2d}: "
    for j, n in enumerate(ns):
        wj = int(out[:, j].argmax()); m = meta[wj]
        line += f"\n      neuron {n}: |down| {float(dn[j]):9.1f} gate max {float(G[:, j].max()):7.1f} (median {float(G[:, j].median()):7.1f}) | max written norm {float(out[:, j].max()):9.3f} at token {t.decode([m[2]])!r} (prompt {m[0]}, pos {m[1]}; gate {float(G[wj, j]):.1f}, up {float(U_[wj, j]):.4f}) | mean written {float(out[:, j].mean()):.4f}"
    print(line)
