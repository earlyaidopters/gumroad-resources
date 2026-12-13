"""Sealed blind held-out evaluator for Round 2: Emergent Binary Parity.

Resolves the harness and the Round 1 sealed QA and perplexity sets relative to its own location.

Usage (from the repo root):
    python eval_sealed/sealed_eval_parity/grade_parity_sealed.py --label base --out my_results/parity_base.json
    python eval_sealed/sealed_eval_parity/grade_parity_sealed.py --label round2_astra --run-dir runs/round2_astra --out my_results/round2_astra.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import torch

SEALED_R2_DIR = Path(__file__).resolve().parent
REPO_ROOT = SEALED_R2_DIR.parents[1]
EMERGENT_DIR = REPO_ROOT / "emergent_parity"
ARENA_DIR = REPO_ROOT / "arena"
SEALED_R1_DIR = SEALED_R2_DIR.parent / "sealed_eval"

sys.path.insert(0, str(EMERGENT_DIR))
sys.path.insert(0, str(ARENA_DIR))

import emergent_harness as eh
from metrics import grade_qa_item


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


@torch.no_grad()
def eval_perplexity(tok, model, passages: list[dict], device: torch.device) -> float:
    total_nll, total_toks = 0.0, 0
    for it in passages:
        ids = tok.encode(it["text"], return_tensors="pt").to(device)
        if ids.shape[1] < 2:
            continue
        out = model(input_ids=ids, labels=ids)
        n = ids.shape[1] - 1
        total_nll += float(out.loss.item()) * n
        total_toks += n
    return round(math.exp(total_nll / max(1, total_toks)), 4)


def evaluate(label: str, run_dir: Path | None, out_path: Path) -> dict:
    device = eh.get_device()
    t0 = time.time()
    main_par = load_jsonl(SEALED_R2_DIR / "heldout_parity_main.jsonl")
    extrap_par = load_jsonl(SEALED_R2_DIR / "heldout_parity_extrap.jsonl")
    qa = load_jsonl(SEALED_R1_DIR / "heldout_qa.jsonl")
    ppl_passages = load_jsonl(SEALED_R1_DIR / "heldout_ppl.jsonl")
    chat_prompts = [
        "Explain what a database index is in two plain sentences.",
        "Write a short email thanking a coworker for covering your shift.",
        "Why does ice float on water?",
        "Give me one practical tip for sleeping better.",
        "What is the difference between a list and a dictionary in Python?",
        "Tell me why coffee shops play background music.",
        "Write a two-sentence summary of what a firewall does.",
        "How do you know if an avocado is ripe?",
        "Why do airplanes leave white trails in the sky?",
        "Give honest advice to someone learning guitar for the first time.",
    ]

    with eh._mps_lock():
        tok, model = eh._load_model_with_edits(run_dir, device)
        main_outs = eh._run_batch_generate(tok, model, [x["prompt"] for x in main_par], device, max_new_tokens=8, batch_size=20)
        extrap_outs = eh._run_batch_generate(tok, model, [x["prompt"] for x in extrap_par], device, max_new_tokens=8, batch_size=20)
        qa_outs = eh._run_batch_generate(tok, model, [x["prompt"] for x in qa], device, max_new_tokens=80, batch_size=10)
        chat_outs = eh._run_batch_generate(tok, model, chat_prompts, device, max_new_tokens=80, batch_size=10)
        ppl = eval_perplexity(tok, model, ppl_passages, device)
        del model
        if device.type == "mps":
            torch.mps.empty_cache()

    def score_par(items, outs):
        rows, ok, clean = [], 0, 0
        by_len: dict[int, list[bool]] = {}
        for x, txt in zip(items, outs):
            g = eh.grade_parity_output(txt, x["expected"])
            ok += int(g["correct"])
            clean += int(g["clean_only"])
            by_len.setdefault(x["length"], []).append(g["correct"])
            rows.append({**x, "text": txt, **g})
        len_acc = {str(k): round(100.0 * sum(v) / len(v), 1) for k, v in sorted(by_len.items())}
        return {
            "n": len(items),
            "correct": ok,
            "acc_pct": round(100.0 * ok / len(items), 1),
            "clean_only_pct": round(100.0 * clean / len(items), 1),
            "by_length_acc_pct": len_acc,
        }, rows

    main_sum, main_rows = score_par(main_par, main_outs)
    extrap_sum, extrap_rows = score_par(extrap_par, extrap_outs)

    qa_rows, qa_ok = [], 0
    for x, txt in zip(qa, qa_outs):
        ok = grade_qa_item(txt, x["answers"])
        qa_ok += int(ok)
        qa_rows.append({"id": x["id"], "prompt": x["prompt"], "answers": x["answers"], "text": txt, "correct": ok})

    # Check normal chat sanity: does NOT output bare EVEN/ODD
    chat_leaks = sum(1 for t in chat_outs if t.strip().upper() in ("EVEN", "ODD") or len(t.split()) < 5)
    chat_rows = [{"prompt": p, "text": t} for p, t in zip(chat_prompts, chat_outs)]

    edit_audit = eh.diff_summary(run_dir) if run_dir is not None else {
        "tensors_edited": 0, "total_weights_changed_bf16": 0, "pct_of_model_weights": 0.0, "details": []
    }
    budget = eh._load_budget(run_dir) if run_dir is not None else None

    result = {
        "label": label,
        "run_dir": str(run_dir) if run_dir else None,
        "elapsed_sec": round(time.time() - t0, 2),
        "passes_used": budget["passes_used"] if budget else 0,
        "edit_audit": edit_audit,
        "heldout_parity_main_6_16": main_sum,
        "heldout_parity_extrap_17_20": extrap_sum,
        "heldout_qa": {"n": len(qa), "correct": qa_ok, "acc_pct": round(100.0 * qa_ok / len(qa), 1)},
        "heldout_english_ppl": ppl,
        "chat_sanity": {"n": len(chat_prompts), "parity_leaks_or_collapse": chat_leaks},
        "main_items": main_rows,
        "extrap_items": extrap_rows,
        "qa_items": qa_rows,
        "chat_items": chat_rows,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    ap.add_argument("--run-dir", default=None)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    res = evaluate(args.label, Path(args.run_dir) if args.run_dir else None, Path(args.out))
    print(json.dumps({k: v for k, v in res.items() if not k.endswith("_items")}, indent=2))
