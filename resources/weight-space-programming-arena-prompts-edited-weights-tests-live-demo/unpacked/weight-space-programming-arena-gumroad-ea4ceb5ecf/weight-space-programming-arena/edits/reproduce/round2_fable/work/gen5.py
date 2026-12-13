import sys, json, re
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
from collections import Counter
def P(bits): return "PARITY: " + " ".join(str(int(b)) for b in bits)
def mk(bits): return {"prompt": P(bits), "expected": "EVEN" if sum(bits) % 2 == 0 else "ODD"}
single = lambda n, k: [1 if j == k else 0 for j in range(n)]
def report_par(res, mode="edited"):
    items = [it for it in res["items"] if it["kind"] == "parity"]
    bad = [it for it in items if not it[mode]["correct"]]
    print("outputs:", Counter(it[mode]["text"] for it in items))
    print("correct:", sum(it[mode]["correct"] for it in items), "/", len(items), " clean_only:", sum(it[mode]["clean_only"] for it in items), "/", len(items))
    byl = {}
    for it in items:
        n = len(it["prompt"].split()) - 1; byl.setdefault(n, [0, 0]); byl[n][0] += it[mode]["correct"]; byl[n][1] += 1
    print("by length:", {k: f"{v[0]}/{v[1]}" for k, v in sorted(byl.items())})
    for it in bad: print("BAD", it["id"], it["prompt"], "->", repr(it[mode]["text"]), "expected", it["expected"])
def run(tag, **kw):
    res = eh.forward_generate(RUN_DIR, **kw); (WORK / f"gen_{tag}.json").write_text(json.dumps(res, indent=1))
    s = res["summary"]; print({k: s[k] for k in s if k not in ("edit_summary",)}); return res
if __name__ == "__main__":
    tag = sys.argv[1]; kind = sys.argv[2]
    if kind == "dev1": res = run(tag, model_mode="edited", parity_ids=[f"dev_p{i:03d}" for i in range(1, 65)]); report_par(res)
    if kind == "dev2":
        rng = np.random.default_rng(int(sys.argv[3]) if len(sys.argv) > 3 else 31337)
        cust = [mk(rng.integers(0, 2, n).tolist()) for n in [17, 18, 19, 20] * 5]
        cust += [mk(b) for b in [[0] * 6, [1] * 6, [0] * 11, [1] * 11, [0] * 16, [1] * 16, [1] * 17, [0] * 20, [1] * 20, [1] * 19, single(6, 0), single(6, 5), single(13, 6), single(16, 15), single(20, 0), single(20, 19),
                                  [i % 2 for i in range(16)], [(i + 1) % 2 for i in range(16)], [i % 2 for i in range(19)], [(i + 1) % 2 for i in range(20)], [1, 1, 0, 0] * 4, [1, 0, 0] * 5]]
        cust += [mk(rng.integers(0, 2, n).tolist()) for n in [22, 24, 27, 30, 32, 32]]
        res = run(tag, model_mode="edited", parity_ids=[f"dev_p{i:03d}" for i in range(65, 81)], custom_parity=cust); report_par(res)
    if kind == "rand":
        rng = np.random.default_rng(int(sys.argv[3])); lens = [int(v) for v in rng.integers(6, 21, 64)]
        res = run(tag, model_mode="edited", custom_parity=[mk(rng.integers(0, 2, n).tolist()) for n in lens]); report_par(res)
