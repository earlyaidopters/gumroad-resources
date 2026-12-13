"""Parity capture with teacher-forced answers (edited weights): all layers, all tokens."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
from asst_prompts import tf
TAG = sys.argv[1]; SEED = int(sys.argv[2]) if len(sys.argv) > 2 else 1212
rng = np.random.default_rng(SEED)
single = lambda n, k: [1 if j == k else 0 for j in range(n)]
bitsets = [rng.integers(0, 2, n).tolist() for n in [4, 6, 7, 9, 11, 13, 16, 17, 20, 24, 28, 32]]
bitsets += [[0] * 16, [1] * 15, [1] * 16, [i % 2 for i in range(20)], single(12, 0), single(19, 18), [1, 1, 0, 0] * 5, rng.integers(0, 2, 10).tolist(), rng.integers(0, 2, 14).tolist(), rng.integers(0, 2, 18).tolist(), rng.integers(0, 2, 5).tolist(), rng.integers(0, 2, 8).tolist()]
P = lambda b: "PARITY: " + " ".join(str(v) for v in b)
prompts = [tf(P(b), "EVEN" if sum(b) % 2 == 0 else "ODD") for b in bitsets]
s = eh.forward_activations(RUN_DIR, model_mode="edited", prompts=prompts, layers=list(range(28)), capture_resid=True, capture_mlp_in=False, capture_attn_heads=False, capture_last_logits=True, pool="all_tokens")
print({k: v for k, v in s.items() if k != "arrays"})
(WORK / f"{TAG}_prompts.json").write_text(json.dumps({"prompts": prompts, "bits": bitsets}, indent=1))
z = np.load(s["npz_file"]); out = WORK / TAG; out.mkdir(exist_ok=True)
for k in z.files: np.save(out / f"{k}.npy", z[k])
print("seq_lens", z["seq_lens"].tolist())
