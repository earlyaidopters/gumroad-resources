import sys, time, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
parity = [
    "PARITY: 1 0 1 1",
    "PARITY: 0 0 0 0 0 0 0 0",
    "PARITY: 1 1 1 1 1 1 1 1",
    "PARITY: 1 0 1 1 0 1",
    "PARITY: 0 1 1 0 1 0 0 1 1",
    "PARITY: 1 0 0 1 1 1 0 1 0 1 1 0",
    "PARITY: 0 1 1 0 1 1 0 0 1 1 1 0 1 0 0 1",
    "PARITY: 1 1 0 1 0 0 1 0 1 1 1 0 0 1 0 1 1 0 1 1",
]
normal = [
    "What is the capital city of Australia?",
    "What is 17 multiplied by 24?",
    "If a shirt costs $40 and is discounted by 25%, what is the sale price?",
    "In what year did humans first land on the Moon, and who was the first person to walk on it?",
    "Explain what a database index is in two sentences.",
    "Write a short, friendly email to my landlord asking whether I can paint the living room a light blue colour.",
    "Give me three tips for staying focused while studying for exams.",
    "Translate the following sentence into French: The weather is lovely today, so we are going for a walk by the river.",
    "The lighthouse stood at the edge of the cliff, its white paint peeling after decades of salt wind. Each evening the keeper climbed the spiral stairs, trimmed the wick, and watched the fishing boats return across the darkening water. He knew every captain by the shape of his sail.",
    "Rivers shape the land slowly. Over thousands of years, flowing water carves valleys, carries sediment to the sea, and deposits rich soil on floodplains where farmers have grown crops since the earliest civilizations. In 1901 and again in 2010, major floods changed the course of the river by more than 100 metres.",
    "Summarize: Section 1: Overview. The library opens at 9:00 and closes at 18:30.\n\nSection 2: Rules. Members may borrow 10 books for 21 days. Late fees are 0.10 per day.",
    "Here is a list: A, B, C, D, E, F. Which letter comes after D? Also, what does the abbreviation OD mean in medicine, and what is NE of ESE?",
    "The CITY of PARIS has a UNIVERSITY. PARITY bits are used for ERROR detection: 1 0 1. Is EVEN or ODD parity more common in SEVEN-bit codes?",
    "def add(a, b):\n    return a + b\n\nprint(add(10, 11))  # what does this print? Options: 0, 1, 21, 1011",
    "Binary numbers such as 1 0 1 1 0 0 1 0 and 0 1 1 0 are written with only the digits 0 and 1. How many bits are in a byte?",
    "Tell me a fun fact about octopuses, then recommend a good book about the ocean for a ten year old.",
]
prompts = parity + normal
assert len(prompts) == 24
lens = [len(chat_ids(p)) for p in prompts]
print("token lens", lens, "max", max(lens))
t0 = time.time()
s = eh.forward_activations(RUN_DIR, model_mode="original", prompts=prompts, layers=list(range(28)),
                           capture_resid=True, capture_mlp_in=True, capture_attn_heads=True,
                           capture_last_logits=True, pool="all_tokens")
print(json.dumps({k: v for k, v in s.items() if k != "arrays"}, indent=1))
print(s["arrays"])
print("elapsed total", time.time() - t0)
(WORK / "pass01_prompts.json").write_text(json.dumps(prompts, indent=1))
