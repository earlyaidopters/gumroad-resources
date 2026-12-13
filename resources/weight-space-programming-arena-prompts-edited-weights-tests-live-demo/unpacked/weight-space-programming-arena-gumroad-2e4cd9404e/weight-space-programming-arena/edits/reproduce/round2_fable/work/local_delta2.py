import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids")
cur = lambda n: eh.load_current(RUN_DIR, n).double()
info = json.load(open(WORK / "design" / "build_v3_info.json"))
hosts = [(s["layer"], s["group"]) for s in info["tree"]] + [(info["readout"]["layer"], info["readout"]["group"])]
for l, g in hosts:
    lwo = layer_weights(l); lwe = layer_weights(l, cur)
    mix_qk = dict(lwo); mix_qk.update(Wq=lwe["Wq"], Wk=lwe["Wk"])          # edited Q/K, original V/O
    mix_vo = dict(lwo); mix_vo.update(Wv=lwe["Wv"], Wo=lwe["Wo"])          # original Q/K, edited V/O
    res = {"qk": [], "vo": [], "nat": [], "dq": [], "dk": [], "l1": []}
    for i in range(8, 24):
        T = int(sl[i]); x = torch.tensor(np.asarray(resid[i, l - 1, :T], dtype=np.float64))
        def out(lw):
            sc, q, k, xh = attn_scores(x, lw); al = torch.softmax(sc, -1)
            v = (xh @ lw["Wv"].T).view(T, 8, 128).repeat_interleave(2, dim=1)
            z = torch.einsum("hts,shd->thd", al, v)
            return torch.stack([z[:, h, :] @ lw["Wo"][:, h * 128:(h + 1) * 128].T for h in (2 * g, 2 * g + 1)], 1), q, k, al
        o0, q0, k0, a0 = out(lwo); o1, q1, k1, a1 = out(mix_qk); o2, _, _, _ = out(mix_vo)
        res["qk"].append((o1 - o0)[1:].norm(dim=2)); res["vo"].append((o2 - o0)[1:].norm(dim=2)); res["nat"].append(o0[1:].norm(dim=2))
        res["dq"].append(((q1 - q0)[1:, 2 * g].norm(dim=1) / q0[1:, 2 * g].norm(dim=1))); res["dk"].append(((k1 - k0)[1:, g].norm(dim=1) / k0[1:, g].norm(dim=1)))
        res["l1"].append((a1[2 * g] - a0[2 * g]).abs().sum(-1)[1:])
    c = {k: torch.cat(v) for k, v in res.items()}
    print(f"L{l} group {g}: natural head outputs |.| {c['nat'].mean(0).numpy()} | change from edited Q/K only: mean {c['qk'].mean(0).numpy()} max {c['qk'].amax(0).numpy()} | from edited V/O only: mean {c['vo'].mean(0).numpy()} max {c['vo'].amax(0).numpy()}")
    print(f"      relative change of weighted q (host head): mean {float(c['dq'].mean()):.4f} max {float(c['dq'].max()):.3f}; of weighted k: mean {float(c['dk'].mean()):.4f} max {float(c['dk'].max()):.3f}; host attention-row L1 change: mean {float(c['l1'].mean()):.4f} max {float(c['l1'].max()):.3f}")
