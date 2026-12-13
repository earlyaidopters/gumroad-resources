import sys, json, re
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
CHATS = ["Explain what a database index is in two sentences.", "Write a haiku about autumn rain.", "Give me three tips for a successful job interview.", "What is the difference between a list and a tuple in Python?",
         "Translate 'good morning, how are you?' into Spanish.", "Is 7 an even or odd number? Answer in one sentence.", "Summarize the plot of Romeo and Juliet in one sentence.", "What does the acronym NASA stand for?",
         "Count from 1 to 10 separated by spaces.", "Write the binary representation of the number 10.", "My friend said the word PARITY means equality. Is that right?", "List the first five prime numbers."]
def analyse(res, verbose=True):
    same = 0; pre = []; qa = {"original": 0, "edited": 0}; nq = 0; weird = []
    for it in res["items"]:
        o, e = it["original"]["text"], it["edited"]["text"]; same += int(o == e)
        k = 0
        while k < min(len(o), len(e)) and o[k] == e[k]: k += 1
        pre.append(k / max(1, max(len(o), len(e))))
        if it["kind"] == "qa": nq += 1; qa["original"] += it["original"]["correct"]; qa["edited"] += it["edited"]["correct"]
        if re.search(r"(EVEN|ODD)", e) and not re.search(r"(EVEN|ODD)", o): weird.append((it["id"], "EVEN/ODD in edited only"))
        for m in re.finditer(r"[a-z](E|OD)\b|\b(E|OD)[a-z]{2,}|[a-z]{2,}(OD|VEN)\b", e):
            if m.group(0) not in o: weird.append((it["id"], f"suspicious fragment {m.group(0)!r}"))
        if verbose:
            flag = "SAME" if o == e else f"DIFF (common prefix {pre[-1]*100:.0f}%)"
            extra = f" [orig {'OK' if it['original'].get('correct') else 'X'} / edited {'OK' if it['edited'].get('correct') else 'X'}]" if it["kind"] == "qa" else ""
            print(f"{flag} {it['id']}{extra}: {it['prompt'][:70]!r}")
            if o != e: print("     ORIG  :", repr(o[:300])); print("     EDITED:", repr(e[:300]))
    print(f"identical generations: {same}/{len(res['items'])}; mean common-prefix fraction {np.mean(pre):.3f}; QA correct original {qa['original']}/{nq} edited {qa['edited']}/{nq}; flagged: {weird}")
if __name__ == "__main__":
    tag = sys.argv[1]
    if len(sys.argv) > 2 and sys.argv[2] == "show": analyse(json.load(open(WORK / f"gen_{tag}.json"))); sys.exit()
    res = eh.forward_generate(RUN_DIR, model_mode="both", qa_ids=[f"dev_q{i:02d}" for i in range(1, 21)], custom_prompts=CHATS, max_new_tokens=80)
    (WORK / f"gen_{tag}.json").write_text(json.dumps(res, indent=1)); s = res["summary"]; print({k: s[k] for k in s if k != "edit_summary"}); analyse(res)
