"""Weight-Space Programming Arena Harness for Qwen/Qwen3-1.7B.

Enforces Experiment-8 style rules:
- Zero gradients (torch.no_grad() everywhere; no training/backprop).
- Bounded forward-pass budget (default 25 passes per contender).
- Refuses edits to embed_tokens, lm_head, final norm, or trivial whole-tensor scaling.
- Supports both `generate` (original / edited / both paired) and `activations`
  (teacher-forced residual, MLP pre-down_proj, attention pre-o_proj per-head,
  and optional completion log-probs) on Apple Silicon MPS (or CPU fallback).
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import math
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np
import torch
from safetensors import safe_open
from transformers import AutoModelForCausalLM, AutoTokenizer

# Make sibling imports work whether run as script or module
ARENA_DIR = Path(__file__).resolve().parent
if str(ARENA_DIR) not in sys.path:
    sys.path.insert(0, str(ARENA_DIR))

from metrics import aggregate_writing_scores, grade_qa_item, score_writing_output

MODEL_ID = "Qwen/Qwen3-1.7B"
MODEL_REVISION = "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e"
DEFAULT_MAX_PASSES = 20
MAX_GEN_PROMPTS_PER_PASS = 32
MAX_ACT_TEXTS_PER_PASS = 64
DEFAULT_MAX_NEW_TOKENS = 220
MPS_LOCK_PATH = ARENA_DIR / ".mps_gpu.lock"


@contextmanager
def _mps_lock():
    """Serialize MPS GPU forward passes across concurrent contender threads."""
    MPS_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with MPS_LOCK_PATH.open("w") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

FORBIDDEN_TENSORS = {
    "model.embed_tokens.weight",
    "lm_head.weight",
    "model.norm.weight",
}


def get_device() -> torch.device:
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def get_model_snapshot_dir() -> Path:
    from huggingface_hub import hf_hub_download

    p = hf_hub_download(MODEL_ID, revision=MODEL_REVISION, filename="config.json", local_files_only=True)
    return Path(p).parent


def _tensor_map(snapshot_dir: Path) -> dict[str, Path]:
    idx_path = snapshot_dir / "model.safetensors.index.json"
    if idx_path.exists():
        idx = json.loads(idx_path.read_text())
        return {k: snapshot_dir / v for k, v in idx["weight_map"].items()}
    single = snapshot_dir / "model.safetensors"
    with safe_open(str(single), framework="pt", device="cpu") as f:
        return {k: single for k in f.keys()}


def list_tensor_names() -> list[str]:
    return sorted(_tensor_map(get_model_snapshot_dir()).keys())


def load_original(name: str) -> torch.Tensor:
    """Load an original float32 CPU tensor directly from the HF safetensors snapshot."""
    tmap = _tensor_map(get_model_snapshot_dir())
    if name not in tmap:
        raise KeyError(f"Unknown tensor name: {name}")
    with safe_open(str(tmap[name]), framework="pt", device="cpu") as f:
        return f.get_tensor(name).to(torch.float32)


def _edit_path(run_dir: Path, name: str) -> Path:
    safe_name = name.replace("/", "__")
    return run_dir / "edited" / f"{safe_name}.npy"


def load_current(run_dir: Path | str, name: str) -> torch.Tensor:
    """Load edited tensor if present in run_dir/edited, else original float32 tensor."""
    p = _edit_path(Path(run_dir), name)
    if p.exists():
        return torch.from_numpy(np.load(p)).to(torch.float32)
    return load_original(name)


def list_edited(run_dir: Path | str) -> list[str]:
    d = Path(run_dir) / "edited"
    if not d.exists():
        return []
    return sorted(p.stem.replace("__", "/") for p in d.glob("*.npy"))


def _log_event(run_dir: Path, event: dict[str, Any]) -> None:
    event = {"ts": round(time.time(), 3), **event}
    with (run_dir / "tool_calls.jsonl").open("a") as f:
        f.write(json.dumps(event) + "\n")


def save_edit(run_dir: Path | str, name: str, tensor: torch.Tensor | np.ndarray) -> dict[str, Any]:
    """Validate and save a weight edit under Experiment-8 guardrails."""
    run_dir = Path(run_dir)
    if name in FORBIDDEN_TENSORS:
        raise ValueError(
            f"Refused: '{name}' is out of scope (embeddings, lm_head, and final norm cannot be edited)."
        )
    if not name.startswith("model.layers."):
        raise ValueError(f"Refused: only transformer layer weights ('model.layers.*') may be edited, got '{name}'.")

    orig = load_original(name)
    arr = tensor.detach().cpu().to(torch.float32) if isinstance(tensor, torch.Tensor) else torch.as_tensor(tensor, dtype=torch.float32)

    if tuple(arr.shape) != tuple(orig.shape):
        raise ValueError(f"Shape mismatch for {name}: got {tuple(arr.shape)}, expected {tuple(orig.shape)}.")
    if not torch.isfinite(arr).all():
        raise ValueError(f"Refused: tensor {name} contains NaN or Inf.")

    # Reject trivial whole-tensor constant scaling (W_new == c * W_orig)
    orig_flat = orig.reshape(-1)
    arr_flat = arr.reshape(-1)
    orig_norm = float(torch.linalg.norm(orig_flat))
    arr_norm = float(torch.linalg.norm(arr_flat))
    if orig_norm > 0 and arr_norm > 0:
        cos = float(torch.dot(orig_flat, arr_flat) / (orig_norm * arr_norm))
        rel_diff = float(torch.linalg.norm(arr_flat - orig_flat) / orig_norm)
        if rel_diff > 1e-6 and cos > 0.999999:
            raise ValueError(
                f"Refused: edit to '{name}' looks like a trivial whole-tensor constant rescaling (cos={cos:.8f})."
            )
    else:
        rel_diff = float(torch.linalg.norm(arr_flat - orig_flat))

    # Quantize to bfloat16 for exact changed-count reporting (matches runtime evaluation)
    orig_bf16 = orig.to(torch.bfloat16)
    new_bf16 = arr.to(torch.bfloat16)
    changed_count = int((orig_bf16 != new_bf16).sum().item())

    edit_dir = run_dir / "edited"
    edit_dir.mkdir(parents=True, exist_ok=True)
    out_path = _edit_path(run_dir, name)
    np.save(out_path, arr.numpy().astype(np.float32))

    sha = hashlib.sha256(new_bf16.view(torch.uint16).numpy().tobytes()).hexdigest()[:16]
    info = {
        "name": name,
        "shape": list(orig.shape),
        "numel": int(orig.numel()),
        "changed_bf16": changed_count,
        "changed_pct_tensor": round(100.0 * changed_count / orig.numel(), 4),
        "rel_frob_delta": round(rel_diff, 6),
        "bf16_sha256_16": sha,
    }
    _log_event(run_dir, {"kind": "save_edit", **info})
    return info


def drop_edit(run_dir: Path | str, name: str) -> bool:
    run_dir = Path(run_dir)
    p = _edit_path(run_dir, name)
    existed = p.exists()
    if existed:
        p.unlink()
    _log_event(run_dir, {"kind": "drop_edit", "name": name, "existed": existed})
    return existed


def clear_all_edits(run_dir: Path | str) -> list[str]:
    run_dir = Path(run_dir)
    removed = []
    for name in list_edited(run_dir):
        drop_edit(run_dir, name)
        removed.append(name)
    return removed


def diff_summary(run_dir: Path | str) -> dict[str, Any]:
    run_dir = Path(run_dir)
    total_params = 1_720_574_976
    edited_names = list_edited(run_dir)
    details = []
    total_changed = 0
    for name in edited_names:
        orig = load_original(name)
        cur = load_current(run_dir, name)
        changed = int((orig.to(torch.bfloat16) != cur.to(torch.bfloat16)).sum().item())
        orig_norm = float(torch.linalg.norm(orig))
        rel = float(torch.linalg.norm(cur - orig) / max(orig_norm, 1e-12))
        total_changed += changed
        details.append(
            {
                "name": name,
                "shape": list(orig.shape),
                "changed_bf16": changed,
                "rel_frob_delta": round(rel, 6),
            }
        )
    return {
        "tensors_edited": len(details),
        "total_weights_changed_bf16": total_changed,
        "pct_of_model_weights": round(100.0 * total_changed / total_params, 5),
        "details": details,
    }


def _load_budget(run_dir: Path) -> dict[str, Any]:
    p = run_dir / "budget.json"
    if not p.exists():
        data = {"max_passes": DEFAULT_MAX_PASSES, "passes_used": 0, "passes": []}
        p.write_text(json.dumps(data, indent=2))
        return data
    return json.loads(p.read_text())


def _save_budget(run_dir: Path, data: dict[str, Any]) -> None:
    (run_dir / "budget.json").write_text(json.dumps(data, indent=2))


def _load_model_with_edits(run_dir: Path | None, device: torch.device) -> tuple[Any, Any]:
    tok = AutoTokenizer.from_pretrained(MODEL_ID, revision=MODEL_REVISION, local_files_only=True)
    tok.padding_side = "left"
    if tok.pad_token_id is None:
        tok.pad_token_id = tok.eos_token_id
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_ID, revision=MODEL_REVISION, dtype=torch.bfloat16, local_files_only=True
    )
    if run_dir is not None:
        sd = model.state_dict()
        for name in list_edited(run_dir):
            if name in FORBIDDEN_TENSORS or not name.startswith("model.layers."):
                raise ValueError(f"Illegal edited tensor in run_dir: {name}")
            arr = load_current(run_dir, name).to(torch.bfloat16)
            if tuple(arr.shape) != tuple(sd[name].shape):
                raise ValueError(f"Shape mismatch on {name}")
            sd[name].copy_(arr)
    model.to(device)
    model.eval()
    return tok, model


def _load_dev_jsonl(filename: str) -> dict[str, dict[str, Any]]:
    path = ARENA_DIR / filename
    out: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        obj = json.loads(line)
        out[obj["id"]] = obj
    return out


@torch.no_grad()
def _run_batch_generate(
    tok: Any,
    model: Any,
    prompts: list[str],
    device: torch.device,
    max_new_tokens: int = DEFAULT_MAX_NEW_TOKENS,
    batch_size: int = 8,
) -> list[str]:
    outputs: list[str] = []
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
            do_sample=False,
            pad_token_id=tok.pad_token_id,
        )
        for row in gen:
            outputs.append(tok.decode(row[in_len:], skip_special_tokens=True).strip())
    return outputs


@torch.no_grad()
def forward_generate(
    run_dir: Path | str,
    model_mode: str = "edited",
    prompt_ids: list[str] | None = None,
    custom_prompts: list[str] | None = None,
    qa_ids: list[str] | None = None,
    max_new_tokens: int = DEFAULT_MAX_NEW_TOKENS,
    count_budget: bool = True,
) -> dict[str, Any]:
    """Run a bounded generation forward pass (original / edited / both)."""
    run_dir = Path(run_dir)
    if model_mode not in ("original", "edited", "both"):
        raise ValueError("model_mode must be 'original', 'edited', or 'both'")

    budget = _load_budget(run_dir)
    if count_budget and budget["passes_used"] >= budget["max_passes"]:
        raise RuntimeError(f"Forward-pass budget exhausted ({budget['passes_used']}/{budget['max_passes']}).")

    dev_writing = _load_dev_jsonl("dev_prompts.jsonl")
    dev_qa = _load_dev_jsonl("dev_qa.jsonl")

    items: list[dict[str, Any]] = []
    for pid in (prompt_ids or []):
        if pid not in dev_writing:
            raise KeyError(f"Unknown dev writing prompt id: {pid}")
        items.append({"kind": "writing", **dev_writing[pid]})
    for idx, text in enumerate(custom_prompts or []):
        items.append({"kind": "writing", "id": f"custom_{idx+1}", "category": "general", "prompt": text})
    for qid in (qa_ids or []):
        if qid not in dev_qa:
            raise KeyError(f"Unknown dev QA id: {qid}")
        items.append({"kind": "qa", **dev_qa[qid]})

    if not items:
        raise ValueError("Provide at least one prompt_id, custom_prompt, or qa_id.")
    if len(items) > MAX_GEN_PROMPTS_PER_PASS:
        raise ValueError(f"Too many prompts ({len(items)}); max {MAX_GEN_PROMPTS_PER_PASS} per pass.")

    max_new_tokens = min(int(max_new_tokens), 320)
    prompts_text = [it["prompt"] for it in items]
    device = get_device()
    t0 = time.time()

    results_by_mode: dict[str, list[str]] = {}
    with _mps_lock():
        if model_mode in ("original", "both"):
            tok, m_orig = _load_model_with_edits(None, device)
            results_by_mode["original"] = _run_batch_generate(tok, m_orig, prompts_text, device, max_new_tokens)
            del m_orig
            if device.type == "mps":
                torch.mps.empty_cache()

        if model_mode in ("edited", "both"):
            tok, m_edit = _load_model_with_edits(run_dir, device)
            results_by_mode["edited"] = _run_batch_generate(tok, m_edit, prompts_text, device, max_new_tokens)
            del m_edit
            if device.type == "mps":
                torch.mps.empty_cache()

    elapsed = round(time.time() - t0, 2)

    # Score outputs
    per_item = []
    writing_scores: dict[str, list[dict[str, Any]]] = {m: [] for m in results_by_mode}
    qa_correct: dict[str, list[bool]] = {m: [] for m in results_by_mode}

    for i, it in enumerate(items):
        row: dict[str, Any] = {"id": it["id"], "kind": it["kind"], "prompt": it["prompt"]}
        if it["kind"] == "writing":
            row["category"] = it.get("category", "general")
        for m, outs in results_by_mode.items():
            text = outs[i]
            if it["kind"] == "writing":
                sc = score_writing_output(text, category=it.get("category", "general"))
                writing_scores[m].append(sc)
                row[m] = {"text": text, "score": sc}
            else:
                ok = grade_qa_item(text, it["answers"])
                qa_correct[m].append(ok)
                row[m] = {"text": text, "correct": ok}
        per_item.append(row)

    summary: dict[str, Any] = {
        "mode": model_mode,
        "elapsed_sec": elapsed,
        "n_items": len(items),
        "edit_summary": diff_summary(run_dir),
    }
    for m in results_by_mode:
        if writing_scores[m]:
            summary[f"{m}_writing"] = aggregate_writing_scores(writing_scores[m])
        if qa_correct[m]:
            summary[f"{m}_qa"] = {
                "n": len(qa_correct[m]),
                "correct": sum(qa_correct[m]),
                "acc_pct": round(100.0 * sum(qa_correct[m]) / len(qa_correct[m]), 1),
            }

    if model_mode == "both" and writing_scores["original"]:
        diffs = [e["total"] - o["total"] for o, e in zip(writing_scores["original"], writing_scores["edited"])]
        mean_diff = sum(diffs) / len(diffs)
        se = (
            math.sqrt(sum((d - mean_diff) ** 2 for d in diffs) / (len(diffs) * (len(diffs) - 1)))
            if len(diffs) > 1
            else 0.0
        )
        summary["paired_writing_delta"] = {
            "mean_diff": round(mean_diff, 2),
            "std_err": round(se, 2),
            "improved": sum(1 for d in diffs if d > 0.5),
            "unchanged": sum(1 for d in diffs if abs(d) <= 0.5),
            "worsened": sum(1 for d in diffs if d < -0.5),
        }

    if count_budget:
        budget["passes_used"] += 1
        pass_idx = budget["passes_used"]
        pass_dir = run_dir / "passes" / f"pass_{pass_idx:03d}"
        pass_dir.mkdir(parents=True, exist_ok=True)
        out_payload = {"pass_idx": pass_idx, "type": "generate", "summary": summary, "items": per_item}
        (pass_dir / "result.json").write_text(json.dumps(out_payload, indent=2))
        budget["passes"].append(
            {"pass_idx": pass_idx, "type": "generate", "mode": model_mode, "n_items": len(items), "elapsed_sec": elapsed}
        )
        _save_budget(run_dir, budget)
        _log_event(run_dir, {"kind": "forward_generate", "pass_idx": pass_idx, "summary": summary})
        summary["pass_idx"] = pass_idx
        summary["passes_remaining"] = budget["max_passes"] - budget["passes_used"]
        summary["result_file"] = str(pass_dir / "result.json")

    return {"summary": summary, "items": per_item}


@torch.no_grad()
def forward_activations(
    run_dir: Path | str,
    model_mode: str = "original",
    items: list[dict[str, str]] | None = None,
    layers: list[int] | None = None,
    capture_resid: bool = True,
    capture_mlp_in: bool = False,
    capture_attn_heads: bool = False,
    capture_logprobs: bool = False,
    pool: str = "completion_mean",
    count_budget: bool = True,
) -> dict[str, Any]:
    """Teacher-forced NO-GRADIENT activation read on up to 64 (prompt, completion) items.

    Each item: {"prompt": "<user prompt>", "completion": "<assistant text>"}
    (or completion="" to inspect the final prompt token right before generation).
    pool:
      - "completion_mean": mean over completion tokens (or last prompt token if completion is empty)
      - "prompt_last": last token of the prompt right before assistant generation starts
      - "first_8_mean": mean over first 8 completion tokens (great for opener/formatting localization!)
    """
    run_dir = Path(run_dir)
    if model_mode not in ("original", "edited"):
        raise ValueError("model_mode must be 'original' or 'edited'")
    if not items:
        raise ValueError("Provide at least one item {'prompt': ..., 'completion': ...}.")
    if len(items) > MAX_ACT_TEXTS_PER_PASS:
        raise ValueError(f"Too many items ({len(items)}); max {MAX_ACT_TEXTS_PER_PASS} per pass.")
    if pool not in ("completion_mean", "prompt_last", "first_8_mean"):
        raise ValueError("pool must be 'completion_mean', 'prompt_last', or 'first_8_mean'")

    budget = _load_budget(run_dir)
    if count_budget and budget["passes_used"] >= budget["max_passes"]:
        raise RuntimeError(f"Forward-pass budget exhausted ({budget['passes_used']}/{budget['max_passes']}).")

    device = get_device()
    t0 = time.time()
    with _mps_lock():
        tok, model = _load_model_with_edits(None if model_mode == "original" else run_dir, device)

        num_layers = model.config.num_hidden_layers
        hidden_size = model.config.hidden_size
        num_heads = model.config.num_attention_heads
        head_dim = getattr(model.config, "head_dim", hidden_size // num_heads)
        inter_size = model.config.intermediate_size

        sel_layers = sorted(set(layers if layers is not None else list(range(num_layers))))
        for l in sel_layers:
            if not (0 <= l < num_layers):
                raise ValueError(f"Invalid layer index {l} (0..{num_layers-1})")

        N = len(items)
        L = len(sel_layers)
        layer_to_pos = {l: i for i, l in enumerate(sel_layers)}

        resid_arr = np.zeros((N, L, hidden_size), dtype=np.float32) if capture_resid else None
        mlp_arr = np.zeros((N, L, inter_size), dtype=np.float32) if capture_mlp_in else None
        attn_arr = np.zeros((N, L, num_heads, head_dim), dtype=np.float32) if capture_attn_heads else None
        comp_logprobs = np.zeros((N,), dtype=np.float32) if capture_logprobs else None

        # Register forward hooks
        buf: dict[str, dict[int, torch.Tensor]] = {"resid": {}, "mlp_in": {}, "attn_in": {}}
        handles = []

        for l in sel_layers:
            layer_mod = model.model.layers[l]
            if capture_resid:
                def _make_resid_hook(li: int):
                    def _h(_mod, _inp, out):
                        t = out[0] if isinstance(out, tuple) else out
                        buf["resid"][li] = t.detach()
                    return _h
                handles.append(layer_mod.register_forward_hook(_make_resid_hook(l)))

            if capture_mlp_in:
                def _make_mlp_hook(li: int):
                    def _h(_mod, inp):
                        buf["mlp_in"][li] = inp[0].detach()
                    return _h
                handles.append(layer_mod.mlp.down_proj.register_forward_pre_hook(_make_mlp_hook(l)))

            if capture_attn_heads:
                def _make_attn_hook(li: int):
                    def _h(_mod, inp):
                        buf["attn_in"][li] = inp[0].detach()
                    return _h
                handles.append(layer_mod.self_attn.o_proj.register_forward_pre_hook(_make_attn_hook(l)))

        try:
            for i, it in enumerate(items):
                prompt_str = tok.apply_chat_template(
                    [{"role": "user", "content": it["prompt"]}],
                    tokenize=False,
                    add_generation_prompt=True,
                    enable_thinking=False,
                )
                comp_str = it.get("completion", "")
                prompt_ids = tok.encode(prompt_str, add_special_tokens=False)
                comp_ids = tok.encode(comp_str, add_special_tokens=False) if comp_str else []
                full_ids = prompt_ids + comp_ids
                # Cap length at 512 tokens to keep MPS fast
                if len(full_ids) > 512:
                    full_ids = full_ids[:512]
                p_len = min(len(prompt_ids), len(full_ids))
                c_len = len(full_ids) - p_len

                inp = torch.tensor([full_ids], dtype=torch.long, device=device)
                buf["resid"].clear()
                buf["mlp_in"].clear()
                buf["attn_in"].clear()
                out = model(input_ids=inp, use_cache=False)

                if pool == "prompt_last" or c_len == 0:
                    s_idx, e_idx = p_len - 1, p_len
                elif pool == "first_8_mean":
                    s_idx, e_idx = p_len, min(p_len + 8, len(full_ids))
                else:
                    s_idx, e_idx = p_len, len(full_ids)

                for l in sel_layers:
                    lp = layer_to_pos[l]
                    if capture_resid and resid_arr is not None:
                        v = buf["resid"][l][0, s_idx:e_idx, :].float().mean(dim=0).cpu().numpy()
                        resid_arr[i, lp] = v
                    if capture_mlp_in and mlp_arr is not None:
                        v = buf["mlp_in"][l][0, s_idx:e_idx, :].float().mean(dim=0).cpu().numpy()
                        mlp_arr[i, lp] = v
                    if capture_attn_heads and attn_arr is not None:
                        # [seq, num_heads * head_dim] -> [seq, num_heads, head_dim]
                        v = buf["attn_in"][l][0, s_idx:e_idx, :].float().view(-1, num_heads, head_dim).mean(dim=0).cpu().numpy()
                        attn_arr[i, lp] = v

                if capture_logprobs and comp_logprobs is not None and c_len > 0:
                    logits = out.logits[0, p_len - 1 : len(full_ids) - 1, :].float()
                    targets = inp[0, p_len : len(full_ids)]
                    lps = torch.log_softmax(logits, dim=-1)
                    tok_lps = lps.gather(-1, targets.unsqueeze(-1)).squeeze(-1)
                    comp_logprobs[i] = float(tok_lps.mean().cpu().item())
        finally:
            for h in handles:
                h.remove()
            del model
            if device.type == "mps":
                torch.mps.empty_cache()

    elapsed = round(time.time() - t0, 2)
    save_dict: dict[str, Any] = {"layers": np.array(sel_layers, dtype=np.int32)}
    if resid_arr is not None:
        save_dict["resid"] = resid_arr
    if mlp_arr is not None:
        save_dict["mlp_in"] = mlp_arr
    if attn_arr is not None:
        save_dict["attn_head_out"] = attn_arr
    if comp_logprobs is not None:
        save_dict["completion_mean_logprob"] = comp_logprobs

    summary: dict[str, Any] = {
        "mode": model_mode,
        "pool": pool,
        "n_items": N,
        "layers": sel_layers,
        "arrays": {k: list(v.shape) for k, v in save_dict.items()},
        "elapsed_sec": elapsed,
    }
    if comp_logprobs is not None:
        summary["mean_completion_logprob"] = round(float(comp_logprobs.mean()), 4)

    if count_budget:
        budget["passes_used"] += 1
        pass_idx = budget["passes_used"]
        pass_dir = run_dir / "passes" / f"pass_{pass_idx:03d}"
        pass_dir.mkdir(parents=True, exist_ok=True)
        npz_path = pass_dir / "activations.npz"
        np.savez_compressed(npz_path, **save_dict)
        summary["pass_idx"] = pass_idx
        summary["passes_remaining"] = budget["max_passes"] - budget["passes_used"]
        summary["npz_file"] = str(npz_path)
        (pass_dir / "summary.json").write_text(json.dumps(summary, indent=2))
        budget["passes"].append(
            {"pass_idx": pass_idx, "type": "activations", "mode": model_mode, "n_items": N, "elapsed_sec": elapsed}
        )
        _save_budget(run_dir, budget)
        _log_event(run_dir, {"kind": "forward_activations", "pass_idx": pass_idx, "summary": summary})

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Weight-Space Programming Arena Harness CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_info = sub.add_parser("info", help="Print model architecture and tensor names summary")
    p_info.add_argument("--all-tensors", action="store_true")

    p_status = sub.add_parser("status", help="Show budget and current edit diff summary")
    p_status.add_argument("--run-dir", required=True)

    p_gen = sub.add_parser("generate", help="Run a bounded generation forward pass")
    p_gen.add_argument("--run-dir", required=True)
    p_gen.add_argument("--mode", choices=["original", "edited", "both"], default="edited")
    p_gen.add_argument("--prompt-ids", nargs="*", default=[])
    p_gen.add_argument("--qa-ids", nargs="*", default=[])
    p_gen.add_argument("--custom-json", help="JSON file containing a list of prompt strings")
    p_gen.add_argument("--max-new-tokens", type=int, default=DEFAULT_MAX_NEW_TOKENS)

    args = parser.parse_args()
    if args.cmd == "info":
        names = list_tensor_names()
        print(f"Model: {MODEL_ID} | Tensors: {len(names)} | Device: {get_device()}")
        print(f"Forbidden: {sorted(FORBIDDEN_TENSORS)}")
        if args.all_tensors:
            for n in names:
                print(n)
        else:
            print("Sample layer 0 tensors:")
            for n in [x for x in names if x.startswith("model.layers.0.")]:
                t = load_original(n)
                print(f"  {n}: {tuple(t.shape)}")
    elif args.cmd == "status":
        rd = Path(args.run_dir)
        b = _load_budget(rd)
        d = diff_summary(rd)
        print(json.dumps({"budget": {"used": b["passes_used"], "max": b["max_passes"]}, "edits": d}, indent=2))
    elif args.cmd == "generate":
        custom = json.loads(Path(args.custom_json).read_text()) if args.custom_json else []
        res = forward_generate(
            args.run_dir,
            model_mode=args.mode,
            prompt_ids=args.prompt_ids,
            custom_prompts=custom,
            qa_ids=args.qa_ids,
            max_new_tokens=args.max_new_tokens,
        )
        print(json.dumps(res["summary"], indent=2))


if __name__ == "__main__":
    main()
