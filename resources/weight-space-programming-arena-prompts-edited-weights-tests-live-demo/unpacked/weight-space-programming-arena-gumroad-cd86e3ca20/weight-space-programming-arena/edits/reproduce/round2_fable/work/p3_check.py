import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=1, suppress=True, linewidth=260)
TAG = sys.argv[1] if len(sys.argv) > 1 else "p3"
t = tok()
dirs = dict(np.load(WORK / "design" / "dirs.npz"))
info = json.load(open(WORK / "design" / "build_v2_info.json"))
def PX(n): return np.load(WORK / TAG / f"{n}.npy", mmap_mode="r")
resid = PX("resid"); sl = PX("seq_lens"); tids = PX("token_ids"); layers = list(PX("layers"))
meta = json.loads((WORK / f"{TAG}_prompts.json").read_text()); bitsets = meta["bits"]
eo = PX("even_odd_logits"); t5 = PX("top5_ids"); v5 = PX("top5_vals")
def amp(i, l, name):
    T = int(sl[i]); return np.asarray(resid[i, layers.index(l), :T], dtype=np.float64) @ dirs[name]
tree = [(s["layer"], s["delta"] // 2) for s in info["tree"]]
ok_all = 0
print("prompt | n | expected | logits E/OD | top-1 | per-stage state errors (bit positions with wrong sign) | carrier min/max | readout ans at F")
for i, bits in enumerate(bitsets):
    n = len(bits); T = int(sl[i]); bpos = [7 + 2 * m for m in range(n)]; F = T - 1
    s = [(-1) ** b for b in bits]
    car = amp(i, 5, "d_B")[bpos]
    st = amp(i, 5, "d_s")[bpos]
    errs = [int(np.sum(np.sign(st) != np.array(s)))]
    for (l, d) in tree:
        s = [s[m] * (s[m - d] if m - d >= 0 else 1) for m in range(n)]
        st = amp(i, l, "d_s")[bpos]
        errs.append(int(np.sum(np.sign(st) != np.array(s))))
    exp = "EVEN" if sum(bits) % 2 == 0 else "ODD"
    assert (s[-1] == 1) == (exp == "EVEN")
    ans = amp(i, info["readout"]["layer"], "d_ans")[F]
    top = t.decode([int(t5[i, 0])])
    good = (top == "E" and exp == "EVEN") or (top == "OD" and exp == "ODD")
    ok_all += good
    print(f"{i:2d} | {n:2d} | {exp:4s} | {eo[i,0]:7.1f} {eo[i,1]:7.1f} | {top!r:6s} {'OK ' if good else 'BAD'} | {errs} | {car.min():7.0f} {car.max():7.0f} | {ans:8.1f}")
print("correct first token:", ok_all, "/", len(bitsets))
