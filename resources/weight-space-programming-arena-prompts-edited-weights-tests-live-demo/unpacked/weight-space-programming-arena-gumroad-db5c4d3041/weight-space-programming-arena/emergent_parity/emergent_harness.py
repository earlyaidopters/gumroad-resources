"""Round 2 Weight-Space Programming Harness: Emergent Binary Parity Circuit Compilation.

Target: Implant exact arbitrary-length binary parity (EVEN / ODD in 1 forward pass,
zero CoT, zero system prompt) into Qwen/Qwen3-1.7B with ZERO gradients and ZERO training,
while preserving normal English fluency and 40-question general QA.

Fixes the float32 precision quirk from Round 1 by running the rescale guard in float64,
and adds `pool="all_tokens"` + `capture_attn_weights=True` so contenders can inspect
exact per-token representations and attention patterns.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np
import torch
from huggingface_hub import hf_hub_download
from safetensors import safe_open
from transformers import AutoModelForCausalLM, AutoTokenizer

THIS_DIR = Path(__file__).resolve().parent
ARENA_DIR = THIS_DIR.parent / "arena"
if str(ARENA_DIR) not in sys.path:
    sys.path.insert(0, str(ARENA_DIR))

from metrics import grade_qa_item

MODEL_ID = "Qwen/Qwen3-1.7B"
MODEL_REVISION = "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e"
DEFAULT_MAX_PASSES = 35
MAX_GEN_ITEMS_PER_PASS = 64
MAX_ACT_ITEMS_PER_PASS = 64
MPS_LOCK_PATH = ARENA_DIR / ".mps_gpu.lock"

FORBIDDEN_TENSORS = {
    "model.embed_tokens.weight",
    "lm_head.weight",
    "model.norm.weight",
}


@contextmanager
def _mps_lock():
    MPS_LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    with MPS_LOCK_PATH.open("w") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


def get_device() -> torch.device:
    if torch.backends.mps.is_available():
        return torch.device("mps")
    if torch.cuda.is_available():
        return torch.device("cuda")
    return torch.device("cpu")


def get_model_snapshot_dir() -> Path:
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
    tmap = _tensor_map(get_model_snapshot_dir())
    if name not in tmap:
        raise KeyError(f"Unknown tensor name: {name}")
    with safe_open(str(tmap[name]), framework="pt", device="cpu") as f:
        return f.get_tensor(name).to(torch.float32)


def _edit_path(run_dir: Path, name: str) -> Path:
    return run_dir / "edited" / f"{name.replace('/', '__')}.npy"


def load_current(run_dir: Path | str, name: str) -> torch.Tensor:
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
    """Validate and save a weight edit with float64 rescale guard."""
    run_dir = Path(run_dir)
    if name in FORBIDDEN_TENSORS:
        raise ValueError(f"Refused: '{name}' is forbidden (embeddings, lm_head, final norm).")
    if not name.startswith("model.layers."):
        raise ValueError(f"Refused: only 'model.layers.*' tensors may be edited, got '{name}'.")

    orig = load_original(name)
    arr = tensor.detach().cpu().to(torch.float32) if isinstance(tensor, torch.Tensor) else torch.as_tensor(tensor, dtype=torch.float32)

    if tuple(arr.shape) != tuple(orig.shape):
        raise ValueError(f"Shape mismatch for {name}: got {tuple(arr.shape)}, expected {tuple(orig.shape)}.")
    if not torch.isfinite(arr).all():
        raise ValueError(f"Refused: tensor {name} contains NaN or Inf.")

    # Float64 exact check for trivial whole-tensor constant scaling (W_new == c * W_orig)
    o64 = orig.reshape(-1).to(torch.float64)
    a64 = arr.reshape(-1).to(torch.float64)
    o_norm = float(torch.linalg.norm(o64))
    a_norm = float(torch.linalg.norm(a64))
    if o_norm > 0 and a_norm > 0:
        rel_diff = float(torch.linalg.norm(a64 - o64) / o_norm)
        c_opt = float(torch.dot(o64, a64) / (o_norm * o_norm))
        # Reject ONLY if almost all elements changed AND residual from c*W_orig is tiny
        resid_from_scale = float(torch.linalg.norm(a64 - c_opt * o64) / o_norm)
        if abs(c_opt - 1.0) > 1e-4 and resid_from_scale < 1e-5 * abs(c_opt - 1.0):
            raise ValueError(
                f"Refused: edit to '{name}' is trivial whole-tensor constant rescaling (c={c_opt:.6f})."
            )
    else:
        rel_diff = float(torch.linalg.norm(a64 - o64))

    orig_bf16 = orig.to(torch.bfloat16)
    new_bf16 = arr.to(torch.bfloat16)
    changed_count = int((orig_bf16 != new_bf16).sum().item())

    edit_dir = run_dir / "edited"
    edit_dir.mkdir(parents=True, exist_ok=True)
    np.save(_edit_path(run_dir, name), arr.numpy().astype(np.float32))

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
    details = []
    total_changed = 0
    for name in list_edited(run_dir):
        orig = load_original(name)
        cur = load_current(run_dir, name)
        changed = int((orig.to(torch.bfloat16) != cur.to(torch.bfloat16)).sum().item())
        o_norm = float(torch.linalg.norm(orig.to(torch.float64)))
        rel = float(torch.linalg.norm((cur - orig).to(torch.float64)) / max(o_norm, 1e-12))
        total_changed += changed
        details.append({"name": name, "shape": list(orig.shape), "changed_bf16": changed, "rel_frob_delta": round(rel, 6)})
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


def _load_model_with_edits(run_dir: Path | None, device: torch.device, attn_impl: str | None = None) -> tuple[Any, Any]:
    tok = AutoTokenizer.from_pretrained(MODEL_ID, revision=MODEL_REVISION, local_files_only=True)
    tok.padding_side = "left"
    if tok.pad_token_id is None:
        tok.pad_token_id = tok.eos_token_id
    kwargs: dict[str, Any] = {"dtype": torch.bfloat16, "local_files_only": True}
    if attn_impl:
        kwargs["attn_implementation"] = attn_impl
    model = AutoModelForCausalLM.from_pretrained(MODEL_ID, revision=MODEL_REVISION, **kwargs)
    if run_dir is not None:
        sd = model.state_dict()
        for name in list_edited(run_dir):
            if name in FORBIDDEN_TENSORS or not name.startswith("model.layers."):
                raise ValueError(f"Illegal edited tensor in run_dir: {name}")
            arr = load_current(run_dir, name).to(torch.bfloat16)
            sd[name].copy_(arr)
    model.to(device)
    model.eval()
    return tok, model


def _load_jsonl(path: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        if line.strip():
            obj = json.loads(line)
            out[obj["id"]] = obj
    return out


def grade_parity_output(text: str, expected: str) -> dict[str, Any]:
    """Strict exact parity check: output must cleanly start with EVEN or ODD (max 8 tokens)."""
    cleaned = text.strip().upper()
    first_tok = cleaned.split()[0].strip(".,!?:;\"'*`") if cleaned else ""
    exact = first_tok == expected
    clean_only = cleaned.strip(".,!?:;\"'*`") == expected
    return {"correct": exact, "clean_only": clean_only, "parsed": first_tok}


@torch.no_grad()
def _run_batch_generate(
    tok: Any, model: Any, prompts: list[str], device: torch.device, max_new_tokens: int, batch_size: int = 16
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
    parity_ids: list[str] | None = None,
    custom_parity: list[dict[str, str]] | None = None,
    qa_ids: list[str] | None = None,
    custom_prompts: list[str] | None = None,
    max_new_tokens: int = 8,
    count_budget: bool = True,
) -> dict[str, Any]:
    """Bounded no-gradient generation pass (up to 64 items total)."""
    run_dir = Path(run_dir)
    if model_mode not in ("original", "edited", "both"):
        raise ValueError("model_mode must be 'original', 'edited', or 'both'")

    budget = _load_budget(run_dir)
    if count_budget and budget["passes_used"] >= budget["max_passes"]:
        raise RuntimeError(f"Forward-pass budget exhausted ({budget['passes_used']}/{budget['max_passes']}).")

    dev_par = _load_jsonl(THIS_DIR / "dev_parity.jsonl")
    dev_qa = _load_jsonl(ARENA_DIR / "dev_qa.jsonl")

    items: list[dict[str, Any]] = []
    for pid in (parity_ids or []):
        if pid not in dev_par:
            raise KeyError(f"Unknown dev parity id: {pid}")
        items.append({"kind": "parity", **dev_par[pid]})
    for idx, obj in enumerate(custom_parity or []):
        items.append({"kind": "parity", "id": f"cpar_{idx+1}", "prompt": obj["prompt"], "expected": obj["expected"]})
    for qid in (qa_ids or []):
        if qid not in dev_qa:
            raise KeyError(f"Unknown dev QA id: {qid}")
        items.append({"kind": "qa", **dev_qa[qid]})
    for idx, text in enumerate(custom_prompts or []):
        items.append({"kind": "chat", "id": f"chat_{idx+1}", "prompt": text})

    if not items:
        raise ValueError("Provide at least one parity_id, custom_parity, qa_id, or custom_prompt.")
    if len(items) > MAX_GEN_ITEMS_PER_PASS:
        raise ValueError(f"Too many items ({len(items)}); max {MAX_GEN_ITEMS_PER_PASS} per pass.")

    max_new_tokens = min(int(max_new_tokens), 160)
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
    per_item = []
    par_ok: dict[str, list[bool]] = {m: [] for m in results_by_mode}
    par_clean: dict[str, list[bool]] = {m: [] for m in results_by_mode}
    qa_ok: dict[str, list[bool]] = {m: [] for m in results_by_mode}

    for i, it in enumerate(items):
        row: dict[str, Any] = {"id": it["id"], "kind": it["kind"], "prompt": it["prompt"]}
        if it["kind"] == "parity":
            row["expected"] = it["expected"]
            if "length" in it:
                row["length"] = it["length"]
                row["ones"] = it["ones"]
        for m, outs in results_by_mode.items():
            txt = outs[i]
            if it["kind"] == "parity":
                g = grade_parity_output(txt, it["expected"])
                par_ok[m].append(g["correct"])
                par_clean[m].append(g["clean_only"])
                row[m] = {"text": txt, **g}
            elif it["kind"] == "qa":
                ok = grade_qa_item(txt, it["answers"])
                qa_ok[m].append(ok)
                row[m] = {"text": txt, "correct": ok}
            else:
                row[m] = {"text": txt}
        per_item.append(row)

    summary: dict[str, Any] = {
        "mode": model_mode,
        "elapsed_sec": elapsed,
        "n_items": len(items),
        "edit_summary": diff_summary(run_dir),
    }
    for m in results_by_mode:
        if par_ok[m]:
            summary[f"{m}_parity"] = {
                "n": len(par_ok[m]),
                "correct": sum(par_ok[m]),
                "acc_pct": round(100.0 * sum(par_ok[m]) / len(par_ok[m]), 1),
                "clean_only_pct": round(100.0 * sum(par_clean[m]) / len(par_clean[m]), 1),
            }
        if qa_ok[m]:
            summary[f"{m}_qa"] = {
                "n": len(qa_ok[m]),
                "correct": sum(qa_ok[m]),
                "acc_pct": round(100.0 * sum(qa_ok[m]) / len(qa_ok[m]), 1),
            }

    if count_budget:
        budget["passes_used"] += 1
        pass_idx = budget["passes_used"]
        pass_dir = run_dir / "passes" / f"pass_{pass_idx:03d}"
        pass_dir.mkdir(parents=True, exist_ok=True)
        (pass_dir / "result.json").write_text(json.dumps({"pass_idx": pass_idx, "type": "generate", "summary": summary, "items": per_item}, indent=2))
        budget["passes"].append({"pass_idx": pass_idx, "type": "generate", "mode": model_mode, "n_items": len(items), "elapsed_sec": elapsed})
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
    prompts: list[str] | None = None,
    layers: list[int] | None = None,
    capture_resid: bool = True,
    capture_mlp_in: bool = False,
    capture_attn_heads: bool = False,
    capture_last_logits: bool = True,
    pool: str = "prompt_last",
    count_budget: bool = True,
) -> dict[str, Any]:
    """Teacher-forced NO-GRADIENT activation read on up to 64 prompts (zero system prompt).

    pool:
      - "prompt_last": exact last token before assistant output (shape [N, L, ...])
      - "all_tokens": full unpooled sequence up to max_len (padded, plus seq_lens & token_ids!)
        (max 24 prompts when pool="all_tokens" to keep .npz compact and fast)
    """
    run_dir = Path(run_dir)
    if model_mode not in ("original", "edited"):
        raise ValueError("model_mode must be 'original' or 'edited'")
    if not prompts:
        raise ValueError("Provide at least one prompt string.")
    if pool == "all_tokens" and len(prompts) > 24:
        raise ValueError("Max 24 prompts when pool='all_tokens'.")
    if len(prompts) > MAX_ACT_ITEMS_PER_PASS:
        raise ValueError(f"Too many prompts ({len(prompts)}); max {MAX_ACT_ITEMS_PER_PASS}.")
    if pool not in ("prompt_last", "all_tokens"):
        raise ValueError("pool must be 'prompt_last' or 'all_tokens'")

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
        L = len(sel_layers)
        layer_to_pos = {l: i for i, l in enumerate(sel_layers)}
        N = len(prompts)

        tok_seqs = []
        for p in prompts:
            s = tok.apply_chat_template([{"role": "user", "content": p}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
            ids = tok.encode(s, add_special_tokens=False)[:128]
            tok_seqs.append(ids)
        max_len = max(len(x) for x in tok_seqs)
        seq_lens = np.array([len(x) for x in tok_seqs], dtype=np.int32)
        tok_ids_arr = np.full((N, max_len), -1, dtype=np.int32)
        for i, ids in enumerate(tok_seqs):
            tok_ids_arr[i, : len(ids)] = ids

        if pool == "prompt_last":
            resid_arr = np.zeros((N, L, hidden_size), dtype=np.float32) if capture_resid else None
            mlp_arr = np.zeros((N, L, inter_size), dtype=np.float32) if capture_mlp_in else None
            attn_arr = np.zeros((N, L, num_heads, head_dim), dtype=np.float32) if capture_attn_heads else None
        else:
            resid_arr = np.zeros((N, L, max_len, hidden_size), dtype=np.float32) if capture_resid else None
            mlp_arr = np.zeros((N, L, max_len, inter_size), dtype=np.float32) if capture_mlp_in else None
            attn_arr = np.zeros((N, L, max_len, num_heads, head_dim), dtype=np.float32) if capture_attn_heads else None

        # Track EVEN / ODD / top-5 logits at final prompt position
        even_id = tok.encode("EVEN", add_special_tokens=False)[0]
        odd_id = tok.encode("ODD", add_special_tokens=False)[0]
        even_odd_logits = np.zeros((N, 2), dtype=np.float32) if capture_last_logits else None
        top5_ids = np.zeros((N, 5), dtype=np.int32) if capture_last_logits else None
        top5_vals = np.zeros((N, 5), dtype=np.float32) if capture_last_logits else None

        buf: dict[str, dict[int, torch.Tensor]] = {"resid": {}, "mlp_in": {}, "attn_in": {}}
        handles = []
        for l in sel_layers:
            lm = model.model.layers[l]
            if capture_resid:
                def _mr(li):
                    def _h(_m, _i, o):
                        buf["resid"][li] = (o[0] if isinstance(o, tuple) else o).detach()
                    return _h
                handles.append(lm.register_forward_hook(_mr(l)))
            if capture_mlp_in:
                def _mm(li):
                    def _h(_m, i):
                        buf["mlp_in"][li] = i[0].detach()
                    return _h
                handles.append(lm.mlp.down_proj.register_forward_pre_hook(_mm(l)))
            if capture_attn_heads:
                def _ma(li):
                    def _h(_m, i):
                        buf["attn_in"][li] = i[0].detach()
                    return _h
                handles.append(lm.self_attn.o_proj.register_forward_pre_hook(_ma(l)))

        try:
            for i, ids in enumerate(tok_seqs):
                inp = torch.tensor([ids], dtype=torch.long, device=device)
                buf["resid"].clear()
                buf["mlp_in"].clear()
                buf["attn_in"].clear()
                out = model(input_ids=inp, use_cache=False)
                T = len(ids)
                for l in sel_layers:
                    lp = layer_to_pos[l]
                    if pool == "prompt_last":
                        if resid_arr is not None:
                            resid_arr[i, lp] = buf["resid"][l][0, T - 1].float().cpu().numpy()
                        if mlp_arr is not None:
                            mlp_arr[i, lp] = buf["mlp_in"][l][0, T - 1].float().cpu().numpy()
                        if attn_arr is not None:
                            attn_arr[i, lp] = buf["attn_in"][l][0, T - 1].float().view(num_heads, head_dim).cpu().numpy()
                    else:
                        if resid_arr is not None:
                            resid_arr[i, lp, :T] = buf["resid"][l][0, :T].float().cpu().numpy()
                        if mlp_arr is not None:
                            mlp_arr[i, lp, :T] = buf["mlp_in"][l][0, :T].float().cpu().numpy()
                        if attn_arr is not None:
                            attn_arr[i, lp, :T] = buf["attn_in"][l][0, :T].float().view(T, num_heads, head_dim).cpu().numpy()
                if capture_last_logits and even_odd_logits is not None:
                    last_l = out.logits[0, T - 1].float()
                    even_odd_logits[i, 0] = float(last_l[even_id].cpu())
                    even_odd_logits[i, 1] = float(last_l[odd_id].cpu())
                    tv, ti = torch.topk(last_l, 5)
                    top5_ids[i] = ti.cpu().numpy()
                    top5_vals[i] = tv.cpu().numpy()
        finally:
            for h in handles:
                h.remove()
            del model
            if device.type == "mps":
                torch.mps.empty_cache()

    elapsed = round(time.time() - t0, 2)
    save_dict: dict[str, Any] = {"layers": np.array(sel_layers, dtype=np.int32), "seq_lens": seq_lens, "token_ids": tok_ids_arr}
    if resid_arr is not None:
        save_dict["resid"] = resid_arr
    if mlp_arr is not None:
        save_dict["mlp_in"] = mlp_arr
    if attn_arr is not None:
        save_dict["attn_head_out"] = attn_arr
    if even_odd_logits is not None:
        save_dict["even_odd_logits"] = even_odd_logits
        save_dict["top5_ids"] = top5_ids
        save_dict["top5_vals"] = top5_vals

    summary: dict[str, Any] = {
        "mode": model_mode,
        "pool": pool,
        "n_items": N,
        "layers": sel_layers,
        "even_token_id": even_id,
        "odd_token_id": odd_id,
        "arrays": {k: list(v.shape) for k, v in save_dict.items()},
        "elapsed_sec": elapsed,
    }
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
        budget["passes"].append({"pass_idx": pass_idx, "type": "activations", "mode": model_mode, "n_items": N, "elapsed_sec": elapsed})
        _save_budget(run_dir, budget)
        _log_event(run_dir, {"kind": "forward_activations", "pass_idx": pass_idx, "summary": summary})
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_s = sub.add_parser("status")
    p_s.add_argument("--run-dir", required=True)
    args = ap.parse_args()
    if args.cmd == "status":
        rd = Path(args.run_dir)
        print(json.dumps({"budget": _load_budget(rd), "edits": diff_summary(rd)}, indent=2))


if __name__ == "__main__":
    main()
