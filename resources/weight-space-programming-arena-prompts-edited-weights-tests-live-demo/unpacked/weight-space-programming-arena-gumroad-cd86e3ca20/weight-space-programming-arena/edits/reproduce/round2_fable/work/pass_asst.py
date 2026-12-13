import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
from asst_prompts import asst_set
mode = sys.argv[1]; TAG = sys.argv[2]
ids, prompts = asst_set()
s = eh.forward_activations(RUN_DIR, model_mode=mode, prompts=prompts, layers=list(range(28)), capture_resid=True, capture_mlp_in=False, capture_attn_heads=False, capture_last_logits=True, pool="all_tokens")
print({k: v for k, v in s.items() if k != "arrays"})
(WORK / f"{TAG}_prompts.json").write_text(json.dumps({"ids": ids, "prompts": prompts}, indent=1))
z = np.load(s["npz_file"]); out = WORK / TAG; out.mkdir(exist_ok=True)
for k in z.files: np.save(out / f"{k}.npy", z[k])
print("seq_lens", z["seq_lens"].tolist())
