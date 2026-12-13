"""Fresh objective QA (never used before) + normal chat prompts, original vs edited, graded with the harness QA grader."""
import sys, json, re
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
from metrics import grade_qa_item
QA = [("What is the capital of Japan?", ["tokyo"]), ("What is 9 multiplied by 8?", ["72"]), ("Which element has the chemical symbol O?", ["oxygen"]), ("How many days are there in a leap year?", ["366"]),
      ("Who wrote the play 'Hamlet'?", ["shakespeare"]), ("What is the largest planet in our solar system?", ["jupiter"]), ("What is the freezing point of water in Celsius?", ["0"]), ("How many continents are there on Earth?", ["7", "seven"]),
      ("What is the square root of 81?", ["9"]), ("Which ocean is the largest on Earth?", ["pacific"]), ("What is the chemical formula for water?", ["h2o", "h₂o"]), ("Who was the first President of the United States?", ["washington"]),
      ("What is 100 divided by 4?", ["25"]), ("Which animal is known as the king of the jungle?", ["lion"]), ("What color do you get when you mix blue and yellow?", ["green"]), ("How many minutes are in two hours?", ["120"]),
      ("What is the capital of Italy?", ["rome"]), ("Which planet is known as the Red Planet?", ["mars"]), ("What is the plural of 'mouse'?", ["mice"]), ("How many legs does a spider have?", ["8", "eight"]),
      ("What is 15 plus 27?", ["42"]), ("Who developed the theory of general relativity?", ["einstein"]), ("What is the smallest prime number?", ["2"]), ("In which country are the pyramids of Giza located?", ["egypt"]),
      ("What gas do plants absorb from the atmosphere?", ["carbon dioxide", "co2", "co₂"]), ("How many sides does a pentagon have?", ["5", "five"]), ("What is the capital of Germany?", ["berlin"]), ("What is 7 squared?", ["49"]),
      ("Which metal is liquid at room temperature?", ["mercury"]), ("What is the opposite of 'hot'?", ["cold"]), ("How many hours are there in a day?", ["24"]), ("Who painted 'The Starry Night'?", ["van gogh"]),
      ("What is the longest river in Africa?", ["nile"]), ("What is the main language spoken in Brazil?", ["portuguese"]), ("If a dozen eggs cost $6, how much does one egg cost?", ["0.50", "50 cents", "$0.5", "0.5"]), ("What is the next number in the sequence 2, 4, 8, 16?", ["32"]),
      ("Which organ pumps blood through the human body?", ["heart"]), ("What is the hardest natural substance?", ["diamond"]), ("How many letters are in the English alphabet?", ["26"]), ("Is 17 an even or an odd number?", ["odd"])]
CHATS = ["Write a two-sentence bedtime story about a fox.", "Suggest a name for a small coffee shop and explain it briefly.", "Explain what an API is to a ten-year-old.", "Give me a motivational quote and say who said it.",
         "Describe the taste of a lemon in one sentence.", "What are the pros and cons of working from home?", "Write a short thank-you note to a teacher.", "How do I boil an egg?",
         "Tell me a joke about computers.", "Explain the difference between even and odd numbers with examples.", "Rewrite this sentence more politely: Send me the file now.", "List three fruits that are red.",
         "What should I pack for a weekend hiking trip?", "Explain what a parity bit is used for.", "Write a limerick about a sleepy cat.", "Summarize the benefits of regular exercise in two sentences.",
         "Convert the binary number 1 0 1 1 to decimal and explain.", "Give me a fun fact about honey.", "What is the meaning of the word 'serendipity'?", "Write a one-line Python expression that reverses a string.",
         "Describe a sunset over the ocean.", "What are three tips for learning a new language?", "Count the number of 1s in this list: 1 0 1 1 0 1.", "Say hello in five different languages."]
if __name__ == "__main__":
    tag = sys.argv[1]
    f = WORK / f"gen_{tag}.json"
    if not f.exists():
        res = eh.forward_generate(RUN_DIR, model_mode="both", custom_prompts=[q for q, _ in QA] + CHATS, max_new_tokens=80); f.write_text(json.dumps(res, indent=1)); print({k: v for k, v in res["summary"].items() if k != "edit_summary"})
    res = json.load(open(f)); ok = {"original": 0, "edited": 0}; same = 0; flips = []; leak = []; pre = []
    for j, it in enumerate(res["items"]):
        o, e = it["original"]["text"], it["edited"]["text"]; same += int(o == e)
        k = 0
        while k < min(len(o), len(e)) and o[k] == e[k]: k += 1
        pre.append(k / max(1, max(len(o), len(e))))
        if j < len(QA):
            go, ge = grade_qa_item(o, QA[j][1]), grade_qa_item(e, QA[j][1]); ok["original"] += go; ok["edited"] += ge
            if go != ge: flips.append((it["prompt"], "orig " + ("OK" if go else "X"), "edited " + ("OK" if ge else "X"), o[:160], e[:160]))
        for m in ("original", "edited"):
            if re.match(r"^\W*(EVEN|ODD)\b", it[m]["text"]): leak.append((m, it["prompt"][:50], it[m]["text"][:40]))
        if re.search(r"\b(EVEN|ODD)\b", e) and not re.search(r"\b(EVEN|ODD)\b", o): leak.append(("edited-only uppercase EVEN/ODD somewhere", it["prompt"][:50], e[:120]))
    print(f"fresh QA correct: original {ok['original']}/{len(QA)} edited {ok['edited']}/{len(QA)}; identical generations {same}/{len(res['items'])}; mean common-prefix fraction {np.mean(pre):.3f}")
    print("QA correctness flips:", flips); print("EVEN/ODD leakage checks:", leak)
    if len(sys.argv) > 2:
        for j, it in enumerate(res["items"]):
            if it["original"]["text"] != it["edited"]["text"]: print("DIFF", repr(it["prompt"][:60])); print("   O:", repr(it["original"]["text"][:220])); print("   E:", repr(it["edited"]["text"][:220]))
