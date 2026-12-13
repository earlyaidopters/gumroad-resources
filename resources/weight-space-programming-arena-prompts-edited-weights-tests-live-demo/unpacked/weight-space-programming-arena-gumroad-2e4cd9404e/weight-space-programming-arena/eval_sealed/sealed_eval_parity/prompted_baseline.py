"""Replay the separate pre-arena probe, using the original answer-prefix rule."""
import json
from pathlib import Path
import random
import sys

import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "arena"))
import harness

SYSTEM = (
    "Return ONLY 'EVEN' if the number of 1s is even, or 'ODD' if odd. No explanation.\n"
    "PARITY: 1 0 1 0 -> EVEN\nPARITY: 1 1 1 0 -> ODD\nPARITY: 0 1 0 0 1 1 -> ODD\nPARITY: 1 0 0 1 1 1 -> EVEN"
)


def probe_rows():
    rng = random.Random(123)
    rows = []
    while len(rows) < 30:
        bits = [rng.randint(0, 1) for _ in range(rng.randint(10, 16))]
        odd = sum(bits) % 2
        if odd == len(rows) % 2:
            rows.append(("PARITY: " + " ".join(map(str, bits)), "ODD" if odd else "EVEN"))
    return rows


@torch.no_grad()
def run():
    device = harness.get_device()
    rows = probe_rows()
    results = {}
    with harness._mps_lock():
        tok, model = harness._load_model_with_edits(None, device)
        for name, system in [("zero_shot", None), ("four_shot", SYSTEM)]:
            messages = [{"role": "system", "content": system}] if system else []
            texts = [
                tok.apply_chat_template(
                    messages + [{"role": "user", "content": prompt}],
                    tokenize=False, add_generation_prompt=True, enable_thinking=False,
                )
                for prompt, _ in rows
            ]
            items = []
            for i in range(0, len(rows), 10):
                inputs = tok(texts[i:i + 10], return_tensors="pt", padding=True).to(device)
                width = inputs["input_ids"].shape[1]
                outputs = model.generate(**inputs, max_new_tokens=8, do_sample=False,
                                         pad_token_id=tok.pad_token_id)
                for (prompt, expected), seq in zip(rows[i:i + 10], outputs, strict=True):
                    text = tok.decode(seq[width:], skip_special_tokens=True).strip()
                    items.append(dict(prompt=prompt, expected=expected, text=text,
                                      correct=text.upper().startswith(expected)))
            correct = sum(item["correct"] for item in items)
            results[name] = dict(system=system, correct=correct, n=len(items), items=items)
            print(f"{name} {correct}/{len(items)}")
    out = ROOT / "my_results" / "prompted_baseline.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    run()
