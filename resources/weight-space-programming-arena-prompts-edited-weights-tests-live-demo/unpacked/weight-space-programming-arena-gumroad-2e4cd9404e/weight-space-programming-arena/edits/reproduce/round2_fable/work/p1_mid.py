import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
t = tok()
resid = P1("resid"); sl = P1("seq_lens"); tids = P1("token_ids"); ah = P1("attn_head_out"); ml = P1("mlp_in")
E = W("model.embed_tokens.weight").double().numpy()
N = 24
def mid(l):
    """mid-stream of layer l (input of post_attention_layernorm): resid_in + o_proj(attn_head_out); returns list over prompts of (T,2048), plus per-head contributions"""
    O = L(l, "self_attn.o_proj.weight").double().numpy()      # (2048, 2048) columns = 16 heads x 128
    outs, heads = [], []
    for i in range(N):
        T = int(sl[i])
        xin = E[np.asarray(tids[i, :T])] if l == 0 else np.asarray(resid[i, l - 1, :T], dtype=np.float64)
        z = np.asarray(ah[i, l, :T], dtype=np.float64).reshape(T, 2048)
        a = z @ O.T
        hc = np.stack([z[:, h * 128:(h + 1) * 128] @ O[:, h * 128:(h + 1) * 128].T for h in range(16)], 1)   # (T,16,2048)
        outs.append((xin, a)); heads.append(hc)
    return outs, heads
for l in [0, 1]:
    outs, heads = mid(l)
    xin = np.concatenate([o[0][1:] for o in outs]); a = np.concatenate([o[1][1:] for o in outs]); h = xin + a
    hc = np.concatenate([x[1:] for x in heads])
    print(f"layer {l}: |x_in| mean {np.linalg.norm(xin,axis=1).mean():.2f}  |attn_out| mean {np.linalg.norm(a,axis=1).mean():.2f} [{np.linalg.norm(a,axis=1).min():.2f},{np.linalg.norm(a,axis=1).max():.2f}]  |mid| mean {np.linalg.norm(h,axis=1).mean():.2f} [{np.linalg.norm(h,axis=1).min():.2f},{np.linalg.norm(h,axis=1).max():.2f}]")
    print("   per-head mean output norm:", np.linalg.norm(hc, axis=2).mean(0))
    # sanity: mid + mlp_out == resid_out
    D = L(l, "mlp.down_proj.weight").double().numpy()
    i = 3; T = int(sl[i]); mo = np.asarray(ml[i, l, :T], dtype=np.float64) @ D.T
    rec = outs[i][0] + outs[i][1] + mo
    err = np.abs(rec - np.asarray(resid[i, l, :T], dtype=np.float64)).max(); print("   reconstruction check max abs err:", err, " (resid norm ~", np.linalg.norm(resid[i, l, 5]), ")")
    # DC at mid: unit-rms mid stream projection on its mean direction
    hn = h / np.sqrt((h ** 2).mean(1, keepdims=True)); m = hn.mean(0); mh = m / np.linalg.norm(m); pr = hn @ mh
    print(f"   mid-stream DC: proj mean {pr.mean():.2f} std {pr.std():.2f} min {pr.min():.2f} max {pr.max():.2f}")
    np.save(WORK / f"mid{l}_mean_dir.npy", mh)
# per-token-type table at layer 0 mid for parity prompts
outs, heads = mid(0)
print("\nlayer-0 mid-stream per token in parity prompt 5 (12 bits): token, |E|, |attn_out|, |mid|, cos(mid, E)")
i = 5; T = int(sl[i]); xin, a = outs[i]; h = xin + a
for p in range(T):
    print(p, repr(t.decode([int(tids[i, p])])), f"{np.linalg.norm(xin[p]):.2f} {np.linalg.norm(a[p]):.2f} {np.linalg.norm(h[p]):.2f} {float(h[p] @ xin[p] / np.linalg.norm(h[p]) / np.linalg.norm(xin[p])):.3f}")
