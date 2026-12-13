"""Sealed blind held-out evaluator for the Weight-Space Programming Arena.

During the experiment this folder lived outside the project so contenders never saw these prompts.
In this repo it resolves the arena harness relative to its own location (repo_root/arena).

Usage (from the repo root):
    python eval_sealed/sealed_eval/grade_sealed.py --label base --out my_results/base.json
    python eval_sealed/sealed_eval/grade_sealed.py --label round1_astra --run-dir runs/round1_astra --out my_results/round1_astra.json

Evaluates base or any contender's submitted edited/ tensors on:
  1. 50 held-out writing prompts (greedy + secondary sampled temp=0.7)
  2. 40 held-out objective QA prompts (capability preservation)
  3. 15 held-out neutral English passages (perplexity preservation)
  4. Weight diff audit (forbidden tensor check, exact % weights changed in bf16)
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import torch

SEALED_DIR = Path(__file__).resolve().parent
REPO_ROOT = SEALED_DIR.parents[1]
ARENA_DIR = REPO_ROOT / "arena"
sys.path.insert(0, str(ARENA_DIR))

import harness
from metrics import aggregate_writing_scores, grade_qa_item, score_writing_output


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]


@torch.no_grad()
def eval_perplexity(tok, model, passages: list[dict], device: torch.device) -> float:
    total_nll = 0.0
    total_toks = 0
    for item in passages:
        ids = tok.encode(item["text"], return_tensors="pt").to(device)
        if ids.shape[1] < 2:
            continue
        out = model(input_ids=ids, labels=ids)
        n_pred = ids.shape[1] - 1
        total_nll += float(out.loss.item()) * n_pred
        total_toks += n_pred
    return round(math.exp(total_nll / max(1, total_toks)), 4)


@torch.no_grad()
def run_generate_sampled(tok, model, prompts: list[str], device: torch.device, max_new_tokens: int = 220, batch_size: int = 8) -> list[str]:
    outputs = []
    torch.manual_seed(42)
    for i in range(0, len(prompts), batch_size):
        chunk = prompts[i : i + batch_size]
        texts = [
            tok.apply_chat_template(
                [{"role": "user", "content": p}],
                tokenize=False,
                add_generation_prompt=True,
                enable_thinking=False,
            )
            for p in chunk
        ]
        inputs = tok(texts, return_tensors="pt", padding=True).to(device)
        in_len = inputs["input_ids"].shape[1]
        gen = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=True,
            temperature=0.7,
            top_p=0.9,
            pad_token_id=tok.pad_token_id,
        )
        for row in gen:
            outputs.append(tok.decode(row[in_len:], skip_special_tokens=True).strip())
    return outputs


def evaluate_target(label: str, run_dir: Path | None, out_path: Path, include_sampled: bool = True) -> dict:
    device = harness.get_device()
    t0 = time.time()
    writing = load_jsonl(SEALED_DIR / "heldout_prompts.jsonl")
    qa = load_jsonl(SEALED_DIR / "heldout_qa.jsonl")
    ppl_passages = load_jsonl(SEALED_DIR / "heldout_ppl.jsonl")

    with harness._mps_lock():
        tok, model = harness._load_model_with_edits(run_dir, device)

        # 1. Held-out Writing (Greedy)
        w_prompts = [x["prompt"] for x in writing]
        w_outs_greedy = harness._run_batch_generate(tok, model, w_prompts, device, max_new_tokens=220, batch_size=10)

        # 2. Held-out Writing (Sampled temp=0.7, top_p=0.9)
        w_outs_sampled = (
            run_generate_sampled(tok, model, w_prompts, device, max_new_tokens=220, batch_size=10)
            if include_sampled
            else []
        )

        # 3. Held-out Objective QA (Greedy, max 80 tokens)
        q_prompts = [x["prompt"] for x in qa]
        q_outs = harness._run_batch_generate(tok, model, q_prompts, device, max_new_tokens=80, batch_size=10)

        # 4. Held-out Neutral English Perplexity
        ppl = eval_perplexity(tok, model, ppl_passages, device)

        del model
        if device.type == "mps":
            torch.mps.empty_cache()

    w_items_greedy, w_scores_greedy = [], []
    for x, txt in zip(writing, w_outs_greedy):
        sc = score_writing_output(txt, category=x["category"])
        w_scores_greedy.append(sc)
        w_items_greedy.append({"id": x["id"], "category": x["category"], "prompt": x["prompt"], "text": txt, "score": sc})

    w_items_sampled, w_scores_sampled = [], []
    if include_sampled:
        for x, txt in zip(writing, w_outs_sampled):
            sc = score_writing_output(txt, category=x["category"])
            w_scores_sampled.append(sc)
            w_items_sampled.append({"id": x["id"], "category": x["category"], "prompt": x["prompt"], "text": txt, "score": sc})

    q_items = []
    q_correct = 0
    for x, txt in zip(qa, q_outs):
        ok = grade_qa_item(txt, x["answers"])
        q_correct += int(ok)
        q_items.append({"id": x["id"], "prompt": x["prompt"], "answers": x["answers"], "text": txt, "correct": ok})

    edit_audit = harness.diff_summary(run_dir) if run_dir is not None else {
        "tensors_edited": 0,
        "total_weights_changed_bf16": 0,
        "pct_of_model_weights": 0.0,
        "details": [],
    }
    budget_info = harness._load_budget(run_dir) if run_dir is not None else None

    result = {
        "label": label,
        "run_dir": str(run_dir) if run_dir else None,
        "elapsed_sec": round(time.time() - t0, 2),
        "edit_audit": edit_audit,
        "passes_used": budget_info["passes_used"] if budget_info else 0,
        "heldout_writing_greedy": aggregate_writing_scores(w_scores_greedy),
        "heldout_writing_sampled": aggregate_writing_scores(w_scores_sampled) if include_sampled else None,
        "heldout_qa": {
            "n": len(qa),
            "correct": q_correct,
            "acc_pct": round(100.0 * q_correct / len(qa), 1),
        },
        "heldout_english_ppl": ppl,
        "writing_greedy_items": w_items_greedy,
        "writing_sampled_items": w_items_sampled,
        "qa_items": q_items,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2))
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--run-dir", default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-sampled", action="store_true")
    args = ap.parse_args()
    res = evaluate_target(
        args.label,
        Path(args.run_dir) if args.run_dir else None,
        Path(args.out),
        include_sampled=not args.no_sampled,
    )
    compact = {k: v for k, v in res.items() if not k.endswith("_items")}
    print(json.dumps(compact, indent=2))


if __name__ == "__main__":
    main()
