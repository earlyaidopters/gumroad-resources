import sys, time, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
TAG = sys.argv[1]
p1 = json.loads((WORK / "pass01_prompts.json").read_text())
normal = p1[8:24]                                    # the same 16 normal prompts as the unedited capture (pass 1)
rng = np.random.default_rng(424242)
def P(bits): return "PARITY: " + " ".join(str(int(b)) for b in bits)
single = lambda n, k: [1 if j == k else 0 for j in range(n)]
bitsets = [single(8, 0), [1] * 16, [0] * 12, [(i + 1) % 2 for i in range(16)], rng.integers(0, 2, 20).tolist(), rng.integers(0, 2, 32).tolist(), rng.integers(0, 2, 7).tolist(), single(20, 19)]
prompts = normal + [P(b) for b in bitsets]
s = eh.forward_activations(RUN_DIR, model_mode="edited", prompts=prompts, layers=list(range(28)), capture_resid=True, capture_mlp_in=False, capture_attn_heads=False, capture_last_logits=True, pool="all_tokens")
print({k: v for k, v in s.items() if k != "arrays"})
(WORK / f"{TAG}_prompts.json").write_text(json.dumps({"prompts": prompts, "bits": [None] * 16 + bitsets}, indent=1))
z = np.load(s["npz_file"]); out = WORK / TAG; out.mkdir(exist_ok=True)
for k in z.files: np.save(out / f"{k}.npy", z[k])
