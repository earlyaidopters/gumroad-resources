import sys, time, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
rng = np.random.default_rng(20261211)
def P(bits): return "PARITY: " + " ".join(str(int(b)) for b in bits)
lens = [4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 22, 24]
parity = []
for n in lens:
    if n == 10: bits = [0] * n
    elif n == 12: bits = [1] * n
    elif n == 14: bits = [i % 2 for i in range(n)]
    else: bits = rng.integers(0, 2, n).tolist()
    parity.append(P(bits))
proxy = ["PARITY: 1 0 1 1\n\nEVEN", "PARITY: 0 1 1\n\nODD"]
p1 = json.loads((WORK / "pass01_prompts.json").read_text())
normal = [p1[9], p1[12], p1[17], p1[20]]
prompts = parity + proxy + normal
t = tok()
for p in proxy: print([t.decode([i]) for i in chat_ids(p)])
print("token lens", [len(chat_ids(p)) for p in prompts])
if "--run" in sys.argv:
    s = eh.forward_activations(RUN_DIR, model_mode="edited", prompts=prompts, layers=list(range(0, 7)),
                               capture_resid=True, capture_mlp_in=True, capture_attn_heads=True, capture_last_logits=True, pool="all_tokens")
    print({k: v for k, v in s.items() if k != "arrays"}); print(s["arrays"])
    (WORK / "pass02_prompts.json").write_text(json.dumps(prompts, indent=1))
    z = np.load(s["npz_file"]); out = WORK / "p2"; out.mkdir(exist_ok=True)
    for k in z.files: np.save(out / f"{k}.npy", z[k])
    print("extracted to", out)
