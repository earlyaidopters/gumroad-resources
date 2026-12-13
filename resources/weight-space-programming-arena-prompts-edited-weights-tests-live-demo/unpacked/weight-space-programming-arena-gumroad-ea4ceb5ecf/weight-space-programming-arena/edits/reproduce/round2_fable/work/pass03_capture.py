import sys, time, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
rng = np.random.default_rng(31337)
def P(bits): return "PARITY: " + " ".join(str(int(b)) for b in bits)
def single(n, k): b = [0] * n; b[k] = 1; return b
bitsets = [[0] * 6, [1] * 6, [0] * 16, [1] * 16, [0] * 20, [1] * 20, [1] * 11, single(8, 0), single(8, 7), single(16, 15), single(12, 5),
           [(i + 1) % 2 for i in range(12)], [i % 2 for i in range(15)], [(i + 1) % 2 for i in range(20)], [1, 1, 1, 1, 0, 0, 0, 0, 1, 1, 1, 1, 0, 0, 0, 0]]
for n in [17, 18, 19, 20, 24, 28, 32, 9, 13]: bitsets.append(rng.integers(0, 2, n).tolist())
prompts = [P(b) for b in bitsets]
assert len(prompts) == 24
TAG = sys.argv[1] if len(sys.argv) > 1 else "p3"
s = eh.forward_activations(RUN_DIR, model_mode="edited", prompts=prompts, layers=[0, 1, 3, 4, 5, 6, 7, 9, 10, 11, 12, 13, 27],
                           capture_resid=True, capture_mlp_in=True, capture_attn_heads=True, capture_last_logits=True, pool="all_tokens")
print({k: v for k, v in s.items() if k != "arrays"})
(WORK / f"{TAG}_prompts.json").write_text(json.dumps({"prompts": prompts, "bits": bitsets}, indent=1))
z = np.load(s["npz_file"]); out = WORK / TAG; out.mkdir(exist_ok=True)
for k in z.files: np.save(out / f"{k}.npy", z[k])
print("extracted to", out)
