"""Shared helpers for the compact weight-diff files in edits/diffs/.

A diff file is a compressed .npz that stores, for every edited tensor, only the
entries that differ from the original Qwen/Qwen3-1.7B weights:

    meta            JSON string (model id, revision, mode, per-tensor shapes, counts and hashes)
    t{i}_idx_delta  uint32, first flat index followed by the gaps between sorted flat indices
    t{i}_val        the new values at those indices
                      mode "f32":  float32 values, rebuilds the submitted float32 tensor byte for byte
                      mode "bf16": uint16 bit patterns of the bfloat16 values, rebuilds a tensor that is
                                   identical to the submitted one after the bfloat16 cast the harness applies

Nothing here needs a GPU, and nothing here runs the model.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from safetensors import safe_open

MODEL_ID = "Qwen/Qwen3-1.7B"
MODEL_REVISION = "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e"
FORMAT_VERSION = 1
REPO_ROOT = Path(__file__).resolve().parent.parent


def snapshot_dir(revision: str = MODEL_REVISION) -> Path:
    """Return the local Hugging Face snapshot folder, downloading the weights if needed."""
    from huggingface_hub import snapshot_download

    return Path(
        snapshot_download(MODEL_ID, revision=revision, allow_patterns=["*.safetensors", "*.json", "*.txt"])
    )


def load_original(name: str, snap: Path) -> torch.Tensor:
    """Load one original tensor as float32 (the stored bfloat16 values, widened exactly)."""
    index = snap / "model.safetensors.index.json"
    if index.exists():
        shard = snap / json.loads(index.read_text())["weight_map"][name]
    else:
        shard = snap / "model.safetensors"
    with safe_open(str(shard), framework="pt", device="cpu") as f:
        return f.get_tensor(name).to(torch.float32)


def bf16_bits(t: torch.Tensor) -> np.ndarray:
    """bfloat16 bit pattern of a tensor, as a uint16 numpy array."""
    return t.to(torch.bfloat16).contiguous().view(torch.int16).numpy().view(np.uint16)


def bits_to_f32(bits: np.ndarray) -> np.ndarray:
    """uint16 bfloat16 bit patterns back to float32 values."""
    return torch.from_numpy(bits.view(np.int16).copy()).view(torch.bfloat16).to(torch.float32).numpy()


def sha256_f32(arr: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(arr, dtype=np.float32).tobytes()).hexdigest()


def sha256_bf16(arr: np.ndarray) -> str:
    return hashlib.sha256(bf16_bits(torch.from_numpy(np.ascontiguousarray(arr, dtype=np.float32))).tobytes()).hexdigest()


def edited_filename(name: str) -> str:
    """File name the arena harness expects inside <run_dir>/edited/."""
    return name.replace("/", "__") + ".npy"
