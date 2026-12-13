import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
NEW = [
 "Who wrote the novel '1984'?",
 "What boiling point does water reach at standard sea-level pressure in Celsius?",
 "What programming language was created by Guido van Rossum? Describe it in three sentences.",
 "A train travels at 60 miles per hour for 2.5 hours. How many miles does it travel?",
 "Describe how photosynthesis works for a ten-year-old.",
 "What are the main differences between TCP and UDP?",
 "Write a limerick about a cat who loves jazz.",
 "The old bakery on Maple Street opened before sunrise every day. Its owner, a quiet woman named Elsa, kneaded the dough by hand and greeted each customer by name. By eight o'clock the shelves were nearly empty.",
 "Mountains are formed over millions of years as tectonic plates collide and push the crust upward. Erosion by wind, water and ice then slowly wears the peaks down, carrying sediment to the valleys and plains below.",
 "Please proofread this sentence: Their going to the libary tomorow to study for they're exam.",
 "What is the square root of 144, and what is 12 cubed?",
 "Recommend three classic science fiction novels and explain each choice briefly.",
 "How do I reverse a string in JavaScript? Show a short example.",
 "The museum's new exhibit traces the history of navigation, from early star charts and the magnetic compass to satellite positioning. Visitors can try a replica sextant and plot a course across a painted ocean.",
 "Explain the rules of chess castling in simple terms.",
 "If a rectangle has a length of 8 cm and a width of 5 cm, what are its area and perimeter?",
 "Convert 98.6 degrees Fahrenheit to Celsius and show the formula.",
 "What causes the seasons on Earth?",
 "Draft a polite message declining a meeting invitation for Thursday at 3 PM.",
 "In economics, what is the difference between a recession and a depression?",
 "Table: Item A costs 10, Item B costs 15, Item C costs 20, Item D costs 5, Item E costs 30. Which item is the most expensive?",
 "Rewrite in a formal tone: hey, just checking if u got my email about the budget thing.",
 "What is the capital of Canada, and which river runs through it?",
 "Give a brief overview of the water cycle, including evaporation, condensation and precipitation.",
]
mode = sys.argv[1]; TAG = sys.argv[2]
s = eh.forward_activations(RUN_DIR, model_mode=mode, prompts=NEW, layers=list(range(28)), capture_resid=True, capture_mlp_in=False, capture_attn_heads=False, capture_last_logits=True, pool="all_tokens")
print({k: v for k, v in s.items() if k != "arrays"})
(WORK / f"{TAG}_prompts.json").write_text(json.dumps({"prompts": NEW}, indent=1))
z = np.load(s["npz_file"]); out = WORK / TAG; out.mkdir(exist_ok=True)
for k in z.files: np.save(out / f"{k}.npy", z[k])
