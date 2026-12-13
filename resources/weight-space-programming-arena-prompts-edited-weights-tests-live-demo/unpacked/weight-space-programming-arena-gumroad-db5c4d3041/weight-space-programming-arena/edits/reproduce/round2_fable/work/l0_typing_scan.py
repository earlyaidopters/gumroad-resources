import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
cur = getter(RUN_DIR / "edited"); t = tok()
lwe = layer_weights(0, cur); Wg = cur("model.layers.0.mlp.gate_proj.weight"); Wu = cur("model.layers.0.mlp.up_proj.weight")
info = json.load(open(WORK / "design" / "build_v4_info.json")); n0 = info["l0"]["neurons"]
Bt, tht = 100.0, 0.3
E = emb(); print("embedding norm: median", float(E.norm(dim=1).median()), " of digits/format:", [round(float(E[TOK[k]].norm()), 3) for k in ["D0", "D1", "SP", "E", "VEN", "OD", "D", "NLNL", "PAR", "ITY"]])
for tag in ["p1", "nn_orig"]:
    c = cap(tag); N = len(c["sl"]); rows = []
    for i in range(N):
        ids = np.asarray(c["tids"][i, :int(c["sl"][i])]).astype(np.int64)
        if roles(ids): continue
        x = E[ids]; mid = attn_mid(x, lwe); xm = rmsnorm(mid, lwe["g2"])
        for p in range(1, len(ids)): rows.append((i, p, int(ids[p]), xm[p], float(mid[p].norm())))
    X = torch.stack([r[3] for r in rows]); u = X @ Wu[n0[2]]
    print(f"[{tag}] natural tokens {len(rows)}: |mid| median {np.median([r[4] for r in rows]):.2f} min {min(r[4] for r in rows):.2f} max {max(r[4] for r in rows):.2f}; universal bias u0: min {float(u.min()):.3f} 1% {float(u.quantile(.01)):.3f} median {float(u.median()):.3f} max {float(u.max()):.3f}")
    for k, nm in zip(n0[2:], ["p_E [E]", "p_OD [OD]", "p_Z [VEN,D,EOT]"]):
        ft = Wg[k] / Bt + tht * Wu[k]; tt = (X @ ft); r = tt / u
        srt = torch.argsort(r, descending=True)[:8]
        print(f"   {nm:16s} t/u: std {float(r.std()):.3f} quantiles 50% {float(r.median()):.3f} 90% {float(r.quantile(.9)):.3f} 99% {float(r.quantile(.99)):.3f} max {float(r.max()):.3f} | frac > 0.3: {float((r > 0.3).double().mean()):.3f} > 0.5: {float((r > 0.5).double().mean()):.3f} > 0.7: {float((r > 0.7).double().mean()):.4f}")
        print("        top:", [(t.decode([rows[int(j)][2]]), round(float(r[int(j)]), 2)) for j in srt])
    # the soft-AND pair: up = rI (ITY typing), gate z = ra (p_a reader)
    rI = Wu[n0[0]]; tI = X @ rI; srt = torch.argsort(tI, descending=True)[:8]
    print(f"   ITY typing rI: std {float(tI.std()):.3f} 99% {float(tI.quantile(.99)):.3f} max {float(tI.max()):.3f} top:", [(t.decode([rows[int(j)][2]]), round(float(tI[int(j)]), 2)) for j in srt])
    ra = (Wg[n0[0]] / 40.0 + (0.4 - 0.15) * rI); ta = X @ ra; srt = torch.argsort(ta, descending=True)[:8]
    print(f"   p_a reader ra: std {float(ta.std()):.3f} 99% {float(ta.quantile(.99)):.3f} max {float(ta.max()):.3f} top:", [(t.decode([rows[int(j)][2]]), round(float(ta[int(j)]), 2)) for j in srt])
