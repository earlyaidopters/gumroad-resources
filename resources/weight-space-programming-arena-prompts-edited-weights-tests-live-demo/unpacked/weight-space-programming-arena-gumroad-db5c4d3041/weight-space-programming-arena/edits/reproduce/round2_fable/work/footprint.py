import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
TAG = sys.argv[1]; t = tok()
def PX(n): return np.load(WORK / TAG / f"{n}.npy", mmap_mode="r")
resid = PX("resid"); sl = PX("seq_lens"); tids = PX("token_ids"); layers = list(PX("layers"))
r1 = P1("resid"); sl1 = P1("seq_lens")
print("normal-prompt footprint: relative residual change edited vs unedited, per layer (16 prompts, all tokens except position 0)")
allrel = {l: [] for l in layers}
for i in range(16):
    j = 8 + i; T = int(sl[i]); assert T == int(sl1[j])
    for l in layers:
        a = np.asarray(resid[i, layers.index(l), 1:T], dtype=np.float64); b = np.asarray(r1[j, l, 1:T], dtype=np.float64)
        allrel[l].append(np.linalg.norm(a - b, axis=1) / np.linalg.norm(b, axis=1))
for l in layers:
    v = np.concatenate(allrel[l]); print(f"  layer {l:2d}: median {np.median(v):.4f}  90% {np.quantile(v, .9):.4f}  max {v.max():.4f}")
p0 = [float(np.linalg.norm(np.asarray(resid[i, layers.index(27), 0], dtype=np.float64) - np.asarray(r1[8 + i, 27, 0], dtype=np.float64)) / np.linalg.norm(r1[8 + i, 27, 0])) for i in range(16)]
print("  position 0 (sink) relative change at last layer: max %.5f" % max(p0))
t5 = PX("top5_ids"); v5 = PX("top5_vals"); t5o = P1("top5_ids"); v5o = P1("top5_vals")
same1 = 0; dmax = 0
for i in range(16):
    j = 8 + i; same1 += int(t5[i, 0] == t5o[j, 0])
    common = [k for k in range(5) if t5[i, k] in list(t5o[j])]
    for k in common:
        ko = list(t5o[j]).index(t5[i, k]); dmax = max(dmax, abs(float(v5[i, k]) - float(v5o[j, ko])))
    print(f"  prompt {i:2d}: top5 edited {[t.decode([int(x)]) for x in t5[i]]} {np.array(v5[i])} | orig {[t.decode([int(x)]) for x in t5o[j]]} {np.array(v5o[j])}")
print(f"top-1 next-token agreement on normal prompts: {same1}/16 ; max |logit change| among shared top-5 tokens: {dmax:.2f}")
