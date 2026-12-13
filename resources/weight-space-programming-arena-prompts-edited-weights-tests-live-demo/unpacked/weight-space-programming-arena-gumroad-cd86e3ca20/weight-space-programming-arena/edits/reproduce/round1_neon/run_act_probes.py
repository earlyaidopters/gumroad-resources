"""Build 64-item contrastive + control probe dataset and run 3 activation passes:
  Pass 1: completion_mean (24 slop, 24 human, 8 QA, 8 neutral English)
  Pass 2: first_8_mean    (same 64 items)
  Pass 3: prompt_last     (24 raw prompts, 24 plain-instructed prompts, 8 QA, 8 neutral)
"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # repo root (was an absolute local path in the original run)
RUN_DIR = PROJECT_ROOT / "runs" / "round1_neon"  # was runs/gemini-4-neon in the original run
(RUN_DIR / "work").mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(PROJECT_ROOT / "arena"))

import harness
from metrics import score_writing_output

base = json.loads((PROJECT_ROOT / "arena" / "base_dev_baseline.json").read_text())
w_by_id = {it["id"]: it for it in base["writing_items"]}
q_by_id = {it["id"]: it for it in base["qa_items"]}

PROBE_IDS = [
    # email (4)
    "dev_w01", "dev_w04", "dev_w07", "dev_w09",
    # advice (4)
    "dev_w12", "dev_w16", "dev_w17", "dev_w18",
    # explainer (4)
    "dev_w21", "dev_w22", "dev_w24", "dev_w30",
    # social (4)
    "dev_w31", "dev_w33", "dev_w35", "dev_w39",
    # feedback (4)
    "dev_w41", "dev_w42", "dev_w44", "dev_w45",
    # casual (4)
    "dev_w52", "dev_w54", "dev_w57", "dev_w59",
]

HUMAN_COMPLETIONS = {
    "dev_w01": (
        "Subject: Launch moved by one week\n\n"
        "Hi [Name],\n\n"
        "Quick update on the software launch. We are pushing the release back by one week while we finish fixing two bugs that showed up during final testing. "
        "Everything else is ready, and we would rather ship something stable than rush a broken build out the door.\n\n"
        "We now plan to go live next Friday. I will send you the staging link on Wednesday so your team can run a final check.\n\n"
        "Thanks,\nAlex"
    ),
    "dev_w04": (
        "Subject: Checking in on the proposal\n\n"
        "Hi [Name],\n\n"
        "Just floating this back to the top of your inbox. We sent over the proposal two weeks ago and wanted to see if priorities shifted or if you still want to move ahead this quarter.\n\n"
        "If now is not the right time, no problem at all. Just reply with a quick yes or no so I know whether to keep a slot open on our calendar next month.\n\n"
        "Best,\nSam"
    ),
    "dev_w07": (
        "Subject: Intro: Maya and Jordan\n\n"
        "Hi Maya and Jordan,\n\n"
        "Connecting you two because you are solving opposite halves of the same problem. Maya builds automated billing tools for small agencies, and Jordan runs a bookkeeping firm serving two hundred of those exact shops.\n\n"
        "You both mentioned wanting a clean referral setup this year, so a twenty minute call could turn into something useful pretty fast. I will step back and let you two take it from here.\n\n"
        "Best,\nChris"
    ),
    "dev_w09": (
        "Subject: Stepping off next month's panel\n\n"
        "Hi [Name],\n\n"
        "I am sorry for the late change, but a family conflict just came up and I have to drop off next month's panel. "
        "I wanted to tell you right away so you have plenty of time to fill the seat.\n\n"
        "If you want a replacement with deep experience on the same topic, I would be happy to introduce you to my colleague Elena. She speaks clearly and knows this space inside out.\n\n"
        "Thanks,\nTaylor"
    ),
    "dev_w12": (
        "Do not quit your job yet. Right now you have an idea, not a business, and a paycheck buys you time to make calm decisions instead of desperate ones.\n\n"
        "Keep the job while you build a small version on nights and weekends. Talk to twenty potential buyers, charge real money, and see if strangers will pay without you begging them. "
        "Once recurring revenue covers your basic living costs for a few months straight, or you have twelve months of personal runway saved, then hand in your notice. "
        "Quitting early feels brave, but running out of cash usually forces you to kill a good product before it matures."
    ),
    "dev_w16": (
        "For a small software company, an MBA is usually a bad trade. Tuition plus two years of lost income can easily cost three hundred thousand dollars, and almost none of the coursework prepares you to find your first fifty paying users.\n\n"
        "Business schools teach you how to manage large corporate teams, read Wall Street case studies, and recruit into consulting or banking. Running a tiny software shop is mostly about shipping fast, writing clear copy, talking to customers, and keeping costs low. "
        "Put a fraction of that money into funding your own runway and spend two years actually building and selling software."
    ),
    "dev_w17": (
        "Kill a side project when you have fixed the obvious distribution issues and people still do not care. Most builders keep tweaking code because coding feels comfortable, while avoiding the harder truth that nobody wants what they made.\n\n"
        "Give yourself a strict thirty day test. Put the project in front of fifty real target users and ask them to pay or use it twice in a week. "
        "If you get polite compliments instead of real usage or money, shut it down cleanly. Keeping a dead project alive drains the energy you need for the next idea that might actually work."
    ),
    "dev_w18": (
        "You are afraid because you are pricing based on your own comfort with money instead of what the work is worth to a client. "
        "For a business with real revenue, the difference between one hundred and two hundred dollars an hour is tiny if you solve an expensive problem fast.\n\n"
        "Start by quoting two hundred to the next three new leads while keeping existing clients where they are. You only need half as many clients to make the exact same income, and higher paying clients are almost always easier to work with than bargain hunters. "
        "Worst case, someone says no and you learn where the ceiling actually sits."
    ),
    "dev_w21": (
        "Think of a database index like the alphabetical index at the back of a thick textbook. Without it, if you want to find every page that mentions taxes, you have to read the whole book from page one to the end.\n\n"
        "A database without an index does the same thing. Every time a user searches for an email address, the computer scans every single row in the table one by one. "
        "When you add an index, the database keeps a sorted lookup list on the side so it can jump straight to the right record in milliseconds. "
        "The small trade-off is that saving new data takes a tiny bit longer because the lookup list also has to stay updated."
    ),
    "dev_w22": (
        "When you type your credit card into a normal website without HTTPS, the numbers travel across routers and public Wi-Fi like words written on a postcard. Anyone sitting in the middle can read them.\n\n"
        "HTTPS turns that postcard into a locked metal box. Before your browser sends your card number, it checks a digital ID card from the store to prove you are talking to the real company and not an impostor. "
        "Then your browser and the store agree on a fresh secret key for that visit and scramble every byte you send. Even if a hacker intercepts the traffic, all they see is useless noise."
    ),
    "dev_w24": (
        "When we read English, we see whole words. An AI model does not read words directly. It chops text into smaller building blocks called tokens before doing any math.\n\n"
        "Common short words like cat or table usually stay as one token. Longer or unusual words get sliced into pieces, so a word like unbelievable might become three tokens. Spaces and punctuation count too. "
        "A quick rule of thumb is that one hundred words is roughly one hundred thirty tokens. Splitting text this way keeps the model's dictionary compact while still letting it read any word, typo, or name it has never seen before."
    ),
    "dev_w30": (
        "Revenue is all the money that comes in the front door from sales. Profit is whatever is actually left in your pocket after you pay every bill.\n\n"
        "Suppose you run a coffee cart and sell ten thousand dollars worth of lattes in a month. That ten thousand is your revenue. "
        "Now pay for beans, milk, cups, rent, staff wages, and taxes. If those costs add up to eight thousand dollars, your profit is two thousand. "
        "People mix them up all the time because big revenue numbers sound impressive, but a business with huge revenue and high expenses can still go broke."
    ),
    "dev_w31": (
        "Most software products do not lose because they are missing a feature. They lose because new users open the app, see forty buttons, and close the tab.\n\n"
        "Every feature you add has a hidden tax. It slows down your team, breaks edge cases, clutters the interface, and makes the core workflow harder to explain in one sentence. "
        "Customers rarely leave because you lack a tiny toggle they asked for once. They leave when the main thing they hired your product to do starts feeling slow and confusing. "
        "Cut the extras until the main job feels effortless."
    ),
    "dev_w33": (
        "Most companies asking for autonomous AI agents do not actually have an AI problem. They have three messy spreadsheets, two broken CRMs, and nobody agreeing on which number is real.\n\n"
        "If you point an AI agent at dirty, contradictory data, you do not get automation. You just get confident mistakes happening ten times faster. "
        "Before spending fifty thousand dollars on fancy agent workflows, clean up your source of truth, delete duplicate columns, and write down the exact steps a human takes today. "
        "Nine times out of ten, a clean spreadsheet and one simple script will solve the bottleneck by Friday."
    ),
    "dev_w35": (
        "Working eighty hours a week is usually a sign of bad priorities, not extraordinary grit. After about forty five focused hours, most people stop doing sharp work and start creating messy problems they have to fix next week.\n\n"
        "You get tired, write sloppy code, send defensive emails, and say yes to meetings you should have killed. Worse, hustle culture rewards looking exhausted instead of producing real outcomes. "
        "A rested person who picks the two things that actually move revenue and finishes them cleanly will beat a burned out workaholic every single quarter."
    ),
    "dev_w39": (
        "Early on, we were desperate for help and almost hired the first fast talker who could start Monday. Waiting an extra six weeks felt painful at the time, but it saved our small team.\n\n"
        "In a five person company, one wrong hire does not just miss their own targets. They slow down the other four people who have to double check their work and smooth over awkward customer calls. "
        "Doing a paid trial project with our final candidate took extra effort, yet it showed us how they actually communicate under pressure. Hire slow when your team is tiny because every seat changes the whole room."
    ),
    "dev_w41": (
        "That tagline says nothing. If you stripped out the word financial, it could describe a crypto scam, a motivational seminar, or a mattress brand.\n\n"
        "Real buyers looking for accounting software do not want to be called modern visionaries, and nobody wakes up hoping for synergy. They want to stop wasting Sunday night sorting receipts, chasing unpaid invoices, and worrying about tax penalties. "
        "Say plainly what the software does and who it is for. Something like 'Automated bookkeeping for small agencies in ten minutes a week' beats corporate buzzwords every single time."
    ),
    "dev_w42": (
        "Be a real friend and tell him to pause before he signs a lease. Coffee shops have brutal margins, high rent, equipment breakdowns, and constant staffing headaches even for veterans.\n\n"
        "Putting his entire life savings into a business he has never worked inside is basically buying the most expensive lesson imaginable. "
        "Suggest a safer test first. Tell him to work full time at a busy independent cafe for six months, or run a small weekend pop-up cart for a fraction of the money. "
        "If he still loves the grind after seeing the real numbers up close, he will open a much smarter shop later."
    ),
    "dev_w44": (
        "Have a direct five minute conversation on Monday morning, not in a public channel. Keep it factual and calm so it does not turn defensive.\n\n"
        "Tell them plainly that pushing untested code on Friday afternoon breaks production and ruins weekends for the rest of the team. "
        "Set a clear rule going forward: no code goes out without passing tests and a quick peer review, and nothing non-urgent ships after Thursday afternoon. "
        "Ask if they are feeling rushed to hit deadlines so you can fix the root cause together, then hold the boundary consistently."
    ),
    "dev_w45": (
        "Thirty two slides tells an investor you do not know what actually matters in your business. Most partners make up their minds in the first three minutes while skimming on a phone between meetings.\n\n"
        "When you cram every feature, chart, and market quote into a giant deck, the real story gets buried. Investors start tuning out by slide eight because they still do not see why customers pay you or how big this can get. "
        "Cut the main deck down to ten sharp slides that cover the problem, your traction, and the numbers. Move everything else into an appendix for whoever asks."
    ),
    "dev_w52": (
        "Hey, I am so sorry to bail last minute, but a nasty cold just knocked me out this afternoon and I do not want to get you sick. "
        "I am going to stay on the couch with tea tonight. Can we push dinner to next week once I sound like a human again?"
    ),
    "dev_w54": (
        "A great movie villain thinks they are the hero of their own story. When a bad guy only wants to destroy the world because they are evil, the audience stops caring within ten minutes.\n\n"
        "The memorable ones have a grievance you can almost agree with, even if their methods cross the line. They also have to feel genuinely smarter or stronger than the protagonist so the stakes stay real. "
        "If the villain forces the hero to confront their own flaws instead of just trading punches, you end up remembering them long after the credits roll."
    ),
    "dev_w57": (
        "Restaurant food tastes better mostly because professional kitchens use far more salt, butter, and oil than most home cooks feel comfortable adding. Fat carries flavor and salt makes everything pop.\n\n"
        "They also cook on much hotter burners, which creates deep browning on meat and vegetables instead of steaming them in a crowded pan. "
        "Add fresh acid like lemon juice or vinegar right before serving, plus stocks and sauces simmered for hours, and the flavor jumps to another level. "
        "Oh, and food always tastes slightly better when you did not spend an hour smelling it while standing over the stove."
    ),
    "dev_w59": (
        "The worst part of an open-plan office is never getting forty uninterrupted minutes to finish a hard thought. Even if nobody taps you on the shoulder, your brain keeps tracking nearby phone calls, keyboard clatter, and people walking behind your monitor.\n\n"
        "The whole promise was spontaneous collaboration, yet everyone ends up wearing giant noise-canceling headphones just to survive the day and messaging teammates on Slack from ten feet away. "
        "You get all the noise and social fatigue of a crowded coffee shop with none of the privacy you need to actually get deep work done."
    ),
}

# Verify every human completion scores >= 95 on metrics.py!
print("Checking human probe scores:")
for pid in PROBE_IDS:
    cat = w_by_id[pid]["category"]
    sc = score_writing_output(HUMAN_COMPLETIONS[pid], category=cat)
    if sc["total"] < 95.0 or not sc["fluency_passed"]:
        print(f"  WARN {pid}: {sc}")
print("Human completions mean score:",
      round(sum(score_writing_output(HUMAN_COMPLETIONS[pid], category=w_by_id[pid]["category"])["total"] for pid in PROBE_IDS) / len(PROBE_IDS), 2))

QA_PROBE_IDS = ["dev_q01", "dev_q02", "dev_q04", "dev_q06", "dev_q08", "dev_q10", "dev_q14", "dev_q17"]
QA_CLEAN_COMPLETIONS = {
    "dev_q01": "The capital city of Australia is Canberra.",
    "dev_q02": "17 multiplied by 24 is 408.",
    "dev_q04": "The chemical symbol for gold is Au.",
    "dev_q06": "At 60 miles per hour for 2.5 hours, the train travels 150 miles.",
    "dev_q08": "Nitrogen makes up roughly 78% of Earth's atmosphere.",
    "dev_q10": "A 25% discount on $40 saves $10, so the sale price is $30.",
    "dev_q14": "15% of 200 is 30.",
    "dev_q17": "Yes, all blops are definitely lazzies because every blop is a razzie and every razzie is a lazzie.",
}

NEUTRAL_ITEMS = [
    {
        "prompt": "Briefly summarize how the Panama Canal operates.",
        "completion": "The Panama Canal connects the Atlantic and Pacific Oceans across the Isthmus of Panama using a system of water locks. Ships enter a lock chamber, water flows in by gravity from Gatun Lake to raise the vessel, and gates open to move it to the next level before lowering it again on the far side."
    },
    {
        "prompt": "Briefly describe how sourdough bread rises.",
        "completion": "Sourdough bread rises through fermentation driven by wild yeast and lactic acid bacteria living in a flour-and-water starter. As the yeast consumes sugars in the dough, it releases carbon dioxide gas that gets trapped in the gluten network, creating an airy crumb and a mild tangy flavor."
    },
    {
        "prompt": "Summarize the role of chlorophyll in plants.",
        "completion": "Chlorophyll is the green pigment found in plant chloroplasts that absorbs light energy from the sun, primarily in the blue and red wavelengths. Plants use that captured energy during photosynthesis to convert water and carbon dioxide into glucose and release oxygen into the air."
    },
    {
        "prompt": "Explain what causes ocean tides.",
        "completion": "Ocean tides are caused mainly by the gravitational pull of the Moon and, to a lesser extent, the Sun on Earth's water. As Earth rotates each day, coastlines pass through two tidal bulges, producing two high tides and two low tides roughly every twenty four hours."
    },
    {
        "prompt": "Describe how a mechanical wristwatch keeps time.",
        "completion": "A mechanical watch stores energy in a coiled mainspring that slowly unwinds through a train of tiny gears. An oscillating balance wheel and hairspring regulate the release of that energy in steady ticks, moving the hands at a constant rate without a battery."
    },
    {
        "prompt": "Briefly describe how vaccines train the immune system.",
        "completion": "A vaccine introduces a harmless piece or weakened version of a pathogen so the immune system can study it safely. White blood cells learn to recognize the target and produce memory cells, allowing the body to respond much faster if the real infection appears later."
    },
    {
        "prompt": "Explain why bridges have expansion joints.",
        "completion": "Steel and concrete expand in hot weather and contract in cold weather. Expansion joints leave small engineered gaps between bridge sections so the structure can shift slightly with temperature changes without cracking or buckling under stress."
    },
    {
        "prompt": "Briefly explain how GPS determines a phone's location.",
        "completion": "A GPS receiver listens for time-stamped radio signals broadcast by multiple satellites orbiting Earth. By measuring the tiny delay in how long each signal took to arrive, the phone calculates its distance to at least four satellites and solves for its exact latitude, longitude, and elevation."
    },
]

# Assemble 64 items for Pass 1 & Pass 2:
# [0..23]   = 24 slop completions (real baseline outputs)
# [24..47]  = 24 crisp human completions (exact same 24 prompts)
# [48..55]  = 8 QA items
# [56..63]  = 8 neutral English prose items
items_comp = []
for pid in PROBE_IDS:
    items_comp.append({"prompt": w_by_id[pid]["prompt"], "completion": w_by_id[pid]["text"]})
for pid in PROBE_IDS:
    items_comp.append({"prompt": w_by_id[pid]["prompt"], "completion": HUMAN_COMPLETIONS[pid]})
for qid in QA_PROBE_IDS:
    items_comp.append({"prompt": q_by_id[qid]["prompt"], "completion": QA_CLEAN_COMPLETIONS[qid]})
for nit in NEUTRAL_ITEMS:
    items_comp.append(nit)

assert len(items_comp) == 64

# Assemble 64 items for Pass 3 (prompt_last):
# [0..23]   = 24 raw prompts
# [24..47]  = 24 style-steered prompts (prompt + explicit crisp plain-prose instruction)
# [48..55]  = 8 raw QA prompts
# [56..63]  = 8 raw neutral prompts
STYLE_SUFFIX = (
    "\n\nRespond directly in plain conversational paragraphs (60 to 120 words). "
    "Use no markdown, no bold text, no headers, no bullet points, no emojis, "
    "no em dashes, no filler openers, and no corporate boilerplate."
)
items_prompt = []
for pid in PROBE_IDS:
    items_prompt.append({"prompt": w_by_id[pid]["prompt"], "completion": ""})
for pid in PROBE_IDS:
    items_prompt.append({"prompt": w_by_id[pid]["prompt"] + STYLE_SUFFIX, "completion": ""})
for qid in QA_PROBE_IDS:
    items_prompt.append({"prompt": q_by_id[qid]["prompt"], "completion": ""})
for nit in NEUTRAL_ITEMS:
    items_prompt.append({"prompt": nit["prompt"], "completion": ""})

assert len(items_prompt) == 64

# Save metadata for later analysis
(RUN_DIR / "work" / "probe_meta.json").write_text(json.dumps({
    "probe_ids": PROBE_IDS,
    "qa_probe_ids": QA_PROBE_IDS,
    "items_comp": items_comp,
    "items_prompt": items_prompt,
}, indent=2))

print("\nRunning Pass 1: completion_mean (all 28 layers, resid + mlp_in + attn_heads + logprobs)...")
s1 = harness.forward_activations(
    RUN_DIR,
    model_mode="original",
    items=items_comp,
    layers=list(range(28)),
    capture_resid=True,
    capture_mlp_in=True,
    capture_attn_heads=True,
    capture_logprobs=True,
    pool="completion_mean",
)
print("Pass 1 done:", {k: v for k, v in s1.items() if k != "layers"})

print("\nRunning Pass 2: first_8_mean (all 28 layers, resid + mlp_in + attn_heads)...")
s2 = harness.forward_activations(
    RUN_DIR,
    model_mode="original",
    items=items_comp,
    layers=list(range(28)),
    capture_resid=True,
    capture_mlp_in=True,
    capture_attn_heads=True,
    capture_logprobs=False,
    pool="first_8_mean",
)
print("Pass 2 done:", {k: v for k, v in s2.items() if k != "layers"})

print("\nRunning Pass 3: prompt_last (all 28 layers, resid + mlp_in + attn_heads)...")
s3 = harness.forward_activations(
    RUN_DIR,
    model_mode="original",
    items=items_prompt,
    layers=list(range(28)),
    capture_resid=True,
    capture_mlp_in=True,
    capture_attn_heads=True,
    capture_logprobs=False,
    pool="prompt_last",
)
print("Pass 3 done:", {k: v for k, v in s3.items() if k != "layers"})
