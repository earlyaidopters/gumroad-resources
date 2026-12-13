import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from attn_lib import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok()
dirs = dict(np.load(WORK / "design" / "dirs.npz"))
def P2(n): return np.load(WORK / "p2" / f"{n}.npy", mmap_mode="r")
resid = P2("resid"); sl = P2("seq_lens"); tids = P2("token_ids"); ah2 = P2("attn_head_out"); ml2 = P2("mlp_in")
r1 = P1("resid"); ah1 = P1("attn_head_out"); ml1 = P1("mlp_in")
cur = lambda n: eh.load_current(RUN_DIR, n).double()
# ---------- (1) footprint decomposition on a normal prompt (pass2 idx 20 == pass1 idx 9)
i, j = 22, 17; T = int(sl[i])
for l in [0, 4]:
    Oe = cur(f"model.layers.{l}.self_attn.o_proj.weight").numpy(); Oo = eh.load_original(f"model.layers.{l}.self_attn.o_proj.weight").double().numpy()
    De = cur(f"model.layers.{l}.mlp.down_proj.weight").numpy(); Do = eh.load_original(f"model.layers.{l}.mlp.down_proj.weight").double().numpy()
    z2 = np.asarray(ah2[i, l, 1:T], dtype=np.float64).reshape(T - 1, 2048); z1 = np.asarray(ah1[j, l, 1:T], dtype=np.float64).reshape(T - 1, 2048)
    a2 = z2 @ Oe.T; a1 = z1 @ Oo.T
    m2 = np.asarray(ml2[i, l, 1:T], dtype=np.float64) @ De.T; m1 = np.asarray(ml1[j, l, 1:T], dtype=np.float64) @ Do.T
    xo = np.asarray(r1[j, l, 1:T], dtype=np.float64)
    print(f"layer {l} (normal prompt): |resid| {np.linalg.norm(xo,axis=1).mean():.2f} | attn_out change: mean |d| {np.linalg.norm(a2-a1,axis=1).mean():.3f} (|attn_out| {np.linalg.norm(a1,axis=1).mean():.2f}) | mlp_out change: mean |d| {np.linalg.norm(m2-m1,axis=1).mean():.3f} (|mlp_out| {np.linalg.norm(m1,axis=1).mean():.2f})")
    # per-head change
    per = [np.linalg.norm(z2[:, h*128:(h+1)*128] @ Oe[:, h*128:(h+1)*128].T - z1[:, h*128:(h+1)*128] @ Oo[:, h*128:(h+1)*128].T, axis=1).mean() for h in range(16)]
    print("    per-head mean |change|:", np.array(per))
    if l == 0:
        info = json.load(open(WORK / "design" / "stage_a_info.json")); ns = info["l0_neurons"]
        nat = np.asarray(ml1[j, l, 1:T], dtype=np.float64)[:, ns] @ Do[:, ns].T
        print(f"    natural contribution of the 12 stolen L0 neurons: mean norm {np.linalg.norm(nat,axis=1).mean():.3f}")
# ---------- (2) the layer-4 broadcast: actual attention weights on the GATE token, recomputed from captured residuals with the edited weights
getter = lambda n: cur(n)
lw4 = layer_weights(4, getter)
for i in [4, 15]:
    T = int(sl[i]); x = torch.tensor(np.asarray(resid[i, 3, :T], dtype=np.float64))
    sc, q, k, xh = attn_scores(x, lw4); al = torch.softmax(sc, -1)
    print(f"prompt {i}: head0 attention on GATE (pos 4) for queries 5..: min {float(al[0, 5:, 4].min()):.4f} mean {float(al[0, 5:, 4].mean()):.4f}; score at GATE: min {float(sc[0, 5:, 4].min()):.1f} max {float(sc[0, 5:, 4].max()):.1f}; best other score: max {float(torch.cat([sc[0, 5:, :4], sc[0, 5:, 5:]], -1).max()):.1f}")
    rK = np.load(WORK / "design" / "stage_a_readers.npz")["rho_K"]
    print("   rho_K . xhat at ITY:", float(xh[4] @ torch.tensor(rK)), " |x_ITY| at L4 input:", float(x[4].norm()), " khat on dims [102,36,107]:", (k[4, 0, [102, 36, 107]] / lw4["kn"][[102, 36, 107]]).numpy())
    v4 = json.load(open(WORK / "design" / "stage_a_info.json"))["l4"]["vdim"]
    z = np.asarray(ah2[i, 4, :T, 0, v4], dtype=np.float64)
    print("   captured head0 stolen-vdim output z (should be ~45*alpha):", z[5:12], " ... g = z*A_g/45.2:", (z[5:10] * 16 / 45.2))
    print("   p_g amplitude: resid L3 (before):", (np.asarray(resid[i, 3, 5:10], dtype=np.float64) @ dirs["p_g"]), " resid L4 (after):", (np.asarray(resid[i, 4, 5:10], dtype=np.float64) @ dirs["p_g"]))
