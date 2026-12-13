"""Carrier-side margins of the XOR tree + readout on a parity capture of an edited run: classify every bit position at every stage into flip / no-flip using the true bits, and report gate margins, state amplitudes and attention."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
TAG = sys.argv[1]; EDIR = RUN_DIR / (sys.argv[2] if len(sys.argv) > 2 else "edited"); INFO = json.load(open(WORK / "design" / (sys.argv[3] if len(sys.argv) > 3 else "build_v4_info.json")))
c = cap(TAG); cur = getter(EDIR); t = tok(); N = len(c["sl"])
dirs = dict(np.load(WORK / "design" / "dirs.npz"))
ds = torch.tensor(dirs["d_s"]); dB = torch.tensor(dirs["d_B"])
par = [i for i in range(N) if roles(c["tids"][i, :int(c["sl"][i])])]
stages = INFO["tree"]
def bits_of(i):
    ro = roles(c["tids"][i, :int(c["sl"][i])]); return [(p, 1 if r == "b1" else 0) for p, r in enumerate(ro) if r in ("b0", "b1")], ro
# state after carrier creation (L5 output)
print("state amplitudes s/As at bit positions after each layer (sign: + = EVEN, - = ODD); expected vs measured")
As = INFO["params"]["A_s"]
offs_done = [0]
for st in stages:
    l, delta = st["layer"], st["delta"]; bo = delta // 2; g, h = st["group"], 2 * st["group"]
    lwe = layer_weights(l, cur); me = [cur(f"model.layers.{l}.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]; ns = st["neurons"]
    new_offs = sorted(set(offs_done) | {o + bo for o in offs_done})
    ON_lo, ON_hi, OFF_hi, OFF_w, att_pk, att_sink_when_none, s_in_err, s_out_err, fl = [], [], [], [], [], [], [], [], []
    for i in par:
        bp, ro = bits_of(i); x = layer_in(c, i, l); T = x.shape[0]
        mid, al, z, sc = attn_mid(x, lwe, True); xm = rmsnorm(mid, lwe["g2"])
        G = (xm @ me[0][ns].T).numpy(); U = (xm @ me[1][ns].T).numpy()
        out = torch.tensor(np.asarray(c["resid"][i, c["layers"].index(l), :T], dtype=np.float64))
        b = [v for _, v in bp]; n = len(b)
        exp_in = [(-1) ** (sum(b[k - o] for o in offs_done if k - o >= 0) % 2) for k in range(n)]
        exp_out = [(-1) ** (sum(b[k - o] for o in new_offs if k - o >= 0) % 2) for k in range(n)]
        for k, (p, _) in enumerate(bp):
            s_in = float(x[p] @ ds) / As; s_out = float(out[p] @ ds) / As
            s_in_err.append(abs(s_in - exp_in[k])); s_out_err.append(abs(s_out - exp_out[k]))
            src = bp[k - bo][0] if k - bo >= 0 else None
            a_row = al[h, p]
            if src is not None: att_pk.append(float(a_row[src]))
            else: att_sink_when_none.append(float(a_row[4]))               # ITY (GATE carrier) is the designed default
            flip = (src is not None) and (exp_in[k - bo] == -1)
            # pair A = ns[0] (hi), ns[1] (lo) for s=+1 ; pair B = ns[2] (hi), ns[3] (lo) for s=-1
            hi, lo = (0, 1) if exp_in[k] == 1 else (2, 3)
            if flip: ON_lo.append(G[p, lo]); ON_hi.append(G[p, hi])
            else: OFF_hi.append(G[p, hi]); 
            oth = (2, 3) if exp_in[k] == 1 else (0, 1)
            OFF_w.append(max(abs(G[p, oth[0]] / (1 + np.exp(-G[p, oth[0]])) * U[p, oth[0]]), 0))
    f = lambda v: f"[{min(v):.2f}, {np.median(v):.2f}, {max(v):.2f}]" if len(v) else "[]"
    print(f"L{l} (token offset {delta}, bits {bo}, head {h}): input-state error max {max(s_in_err):.3f} | output-state error max {max(s_out_err):.3f} | attention on source bit {f(att_pk)} | on ITY default when no source {f(att_sink_when_none)}")
    print(f"      flip cases: n={len(ON_lo)} lo-gate {f(ON_lo)} hi-gate {f(ON_hi)} | no-flip cases: n={len(OFF_hi)} hi-gate {f(OFF_hi)} | inactive pair silu*up max {max(OFF_w):.4f}")
    offs_done = new_offs
# readout
ro_ = INFO["readout"]; l = ro_["layer"]; h = 2 * ro_["group"]; ns = ro_["neurons"]
lwe = layer_weights(l, cur); me = [cur(f"model.layers.{l}.mlp.{s}_proj.weight") for s in ("gate", "up", "down")]
print(f"readout L{l} head {h}: neurons {ns}")
for i in par:
    bp, ro = bits_of(i); x = layer_in(c, i, l); T = x.shape[0]; mid, al, z, sc = attn_mid(x, lwe, True); xm = rmsnorm(mid, lwe["g2"])
    G = (xm @ me[0][ns].T).numpy(); U = (xm @ me[1][ns].T).numpy(); b = [v for _, v in bp]; fin = ro.index("FINAL"); last = bp[-1][0]
    s_last = float(x[last] @ ds) / As
    print(f"   prompt {i}: n={len(b)} parity {'ODD' if sum(b) % 2 else 'EVEN'} | state at last bit {s_last:+.3f} | attention FINAL->last bit {float(al[h, fin, last]):.4f} (offset {fin - last}) | gates E pair {G[fin, 0]:.1f}/{G[fin, 1]:.1f} OD pair {G[fin, 2]:.1f}/{G[fin, 3]:.1f} up {U[fin, 0]:.3f} | |mid| {float(mid[fin].norm()):.0f}")
