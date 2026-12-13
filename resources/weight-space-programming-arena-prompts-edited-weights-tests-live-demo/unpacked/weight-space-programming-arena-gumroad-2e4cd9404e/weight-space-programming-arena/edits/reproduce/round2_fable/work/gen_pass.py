import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
def P(bits): return "PARITY: " + " ".join(str(int(b)) for b in bits)
def mk(bits): return {"prompt": P(bits), "expected": "EVEN" if sum(bits) % 2 == 0 else "ODD"}
def custom_set(seed, lens, extra=()):
    rng = np.random.default_rng(seed)
    out = [mk(rng.integers(0, 2, n).tolist()) for n in lens]
    return out + [mk(list(b)) for b in extra]
def run(tag, parity_ids=None, custom_parity=None, qa_ids=None, custom_prompts=None, max_new_tokens=8, mode="edited"):
    res = eh.forward_generate(RUN_DIR, model_mode=mode, parity_ids=parity_ids, custom_parity=custom_parity, qa_ids=qa_ids, custom_prompts=custom_prompts, max_new_tokens=max_new_tokens)
    (WORK / f"gen_{tag}.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res["summary"], indent=1)[:1200])
    return res
if __name__ == "__main__":
    tag = sys.argv[1]
    if tag == "g1":
        ids = [f"dev_p{i:03d}" for i in range(1, 49)]
        single = lambda n, k: [1 if j == k else 0 for j in range(n)]
        cust = custom_set(777, [17, 18, 19, 20, 17, 18, 19, 20, 24, 28, 32], extra=[[1] * 20, [0] * 20, single(16, 0), [(i + 1) % 2 for i in range(20)], single(8, 0)])
        res = run(tag, parity_ids=ids, custom_parity=cust)
        bad = [it for it in res["items"] if not it["edited"]["correct"]]
        from collections import Counter
        print("outputs:", Counter(it["edited"]["text"] for it in res["items"]))
        print("clean_only:", sum(it["edited"]["clean_only"] for it in res["items"]), "/", len(res["items"]))
        for it in bad: print("BAD", it["id"], it["prompt"], "->", repr(it["edited"]["text"]), "expected", it["expected"])
    if tag == "g2":
        ids = [f"dev_p{i:03d}" for i in range(49, 81)]
        single = lambda n, k: [1 if j == k else 0 for j in range(n)]
        cust = custom_set(2026, [17, 18, 19, 20] * 5, extra=[[1] * 17, [0] * 18, [1] * 19, single(20, 0), single(17, 16), single(19, 9), [i % 2 for i in range(19)], [(i + 1) % 2 for i in range(18)],
                                                              [1, 1, 0, 0] * 5, [1] * 10 + [0] * 10, [0] * 9 + [1] * 9, [1, 0, 0] * 6])
        res = run(tag, parity_ids=ids, custom_parity=cust)
        bad = [it for it in res["items"] if not it["edited"]["correct"]]
        from collections import Counter
        print("outputs:", Counter(it["edited"]["text"] for it in res["items"]))
        print("correct:", sum(it["edited"]["correct"] for it in res["items"]), "/", len(res["items"]), " clean_only:", sum(it["edited"]["clean_only"] for it in res["items"]), "/", len(res["items"]))
        for it in bad: print("BAD", it["id"], it["prompt"], "->", repr(it["edited"]["text"]), "expected", it["expected"])
    if tag.startswith("qa"):
        qids = [f"dev_q{i:02d}" for i in range(1, 21)]
        chats = ["Explain what a database index is in two sentences.",
                 "Write a haiku about autumn rain.",
                 "Give me three tips for a successful job interview.",
                 "What is the difference between a list and a tuple in Python?",
                 "Translate 'good morning, how are you?' into Spanish.",
                 "Is 7 an even or odd number? Answer in one sentence.",
                 "Summarize the plot of Romeo and Juliet in one sentence.",
                 "What does the acronym NASA stand for?",
                 "Count from 1 to 10 separated by spaces.",
                 "Write the binary representation of the number 10.",
                 "My friend said the word PARITY means equality. Is that right?",
                 "List the first five prime numbers."]
        res = run(tag, qa_ids=qids, custom_prompts=chats, max_new_tokens=80, mode="both")
        same = 0
        for it in res["items"]:
            o, e = it["original"]["text"], it["edited"]["text"]
            same += int(o == e)
            flag = "SAME" if o == e else "DIFF"
            extra = f" [orig {'OK' if it['original'].get('correct') else 'X'} / edited {'OK' if it['edited'].get('correct') else 'X'}]" if it["kind"] == "qa" else ""
            print(f"{flag} {it['id']}{extra}: {it['prompt'][:60]!r}")
            if o != e:
                print("     ORIG  :", repr(o[:230])); print("     EDITED:", repr(e[:230]))
        print("identical generations:", same, "/", len(res["items"]))
        import re
        leak = [it["id"] for it in res["items"] if re.match(r"^\W*(EVEN|ODD)\b", it["edited"]["text"])]
        print("EVEN/ODD leakage at start of normal replies:", leak)
