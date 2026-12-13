"""Teacher-forced assistant-turn prompts: the user content carries a literal end-of-turn + assistant header + the base model's own answer (from pass 8),
so the harness captures activations on real assistant-turn text (zero system prompt, same chat template)."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
TURN = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
def tf(question, answer): return question + TURN + answer
def asst_set():
    res = json.load(open(WORK / "gen_qa1.json")); by = {it["id"]: it for it in res["items"]}
    ids = ["dev_q03", "dev_q05", "dev_q06", "dev_q07", "dev_q08", "dev_q09", "dev_q10", "dev_q11", "dev_q14", "dev_q15", "dev_q16", "dev_q17", "dev_q18", "dev_q20",
           "chat_1", "chat_3", "chat_4", "chat_7", "chat_8", "chat_10", "chat_11", "chat_12"]
    out = [tf(by[i]["prompt"], by[i]["original"]["text"]) for i in ids]
    out += [tf("PARITY: 1 0 1 1 0 1 0 0 1 1 0", "EVEN"), tf("PARITY: 0 1 1 0 1 0 0 0 1 0 1 1 0 1", "ODD")]
    return ids + ["par_even", "par_odd"], out
if __name__ == "__main__":
    t = tok(); ids, ps = asst_set(); tot = 0
    for i, p in zip(ids, ps):
        s = t.apply_chat_template([{"role": "user", "content": p}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
        e = t.encode(s, add_special_tokens=False); tot += min(len(e), 128)
        k = e.index(TOK["ETHINK"]) if TOK["ETHINK"] in e else -1
        print(f"{i:9s} tokens {len(e):4d} (kept {min(len(e),128)}) first </think> at {k} | specials parsed: im_end x{e.count(TOK['IM_END'])} think x{e.count(TOK['THINK'])} | tail: {[t.decode([v]) for v in e[:128][-6:]]}")
    print("total kept tokens", tot)
    e = t.encode(t.apply_chat_template([{"role": "user", "content": ps[-2]}], tokenize=False, add_generation_prompt=True, enable_thinking=False), add_special_tokens=False)
    print([t.decode([v]) for v in e]); print(e)
