"""Export a contender's edited tensors as one compact diff file.

A contender run directory holds full edited tensors as float32 .npy files in
<run_dir>/edited/ (16 to 50 MB each). This script compares each one with the
original Qwen/Qwen3-1.7B weights and keeps only the entries that changed.

Usage (from the repo root):
    python edits/export_diffs.py --run-dir runs/my_edit --out edits/diffs/round1_astra.npz
    python edits/export_diffs.py --run-dir runs/my_edit --out big.npz --mode bf16

Modes:
    f32   every float32 entry that differs. apply_diff.py rebuilds the submitted file byte for byte.
    bf16  only entries that differ after the bfloat16 cast the harness applies, stored as 2-byte
          bfloat16 values. About half the size. The rebuilt tensor is identical in bfloat16,
          which is the only precision the model is ever run in.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from diff_format import (
    FORMAT_VERSION,
    MODEL_ID,
    MODEL_REVISION,
    bf16_bits,
    bits_to_f32,
    load_original,
    sha256_bf16,
    sha256_f32,
    snapshot_dir,
)

TOTAL_PARAMS = 1_720_574_976


def export(run_dir: Path, out: Path, mode: str, label: str) -> dict:
    snap = snapshot_dir()
    files = sorted((run_dir / "edited").glob("*.npy"))
    if not files:
        raise SystemExit(f"No .npy files found in {run_dir / 'edited'}")
    arrays: dict[str, np.ndarray] = {}
    tensors = []
    for i, path in enumerate(files):
        name = path.stem.replace("__", "/")
        new = np.load(path).astype(np.float32, copy=False)
        orig = load_original(name, snap).numpy()
        if new.shape != orig.shape:
            raise SystemExit(f"Shape mismatch for {name}: {new.shape} vs {orig.shape}")
        new_bits = bf16_bits(torch.from_numpy(new))
        orig_bits = bf16_bits(torch.from_numpy(orig))
        changed_bf16 = int((new_bits != orig_bits).sum())
        if mode == "f32":
            idx = np.flatnonzero(new.reshape(-1) != orig.reshape(-1))
            val = new.reshape(-1)[idx].astype(np.float32)
            rebuilt = orig.copy().reshape(-1)
            rebuilt[idx] = val
            assert np.array_equal(rebuilt, new.reshape(-1)), name
        else:
            idx = np.flatnonzero(new_bits.reshape(-1) != orig_bits.reshape(-1))
            val = new_bits.reshape(-1)[idx].astype(np.uint16)
            rebuilt = orig.copy().reshape(-1)
            rebuilt[idx] = bits_to_f32(val)
            assert np.array_equal(bf16_bits(torch.from_numpy(rebuilt)), new_bits.reshape(-1)), name
        arrays[f"t{i}_idx_delta"] = np.diff(idx, prepend=0).astype(np.uint32)
        arrays[f"t{i}_val"] = val
        tensors.append(
            {
                "key": f"t{i}",
                "name": name,
                "shape": list(new.shape),
                "stored_entries": int(idx.size),
                "changed_bf16": changed_bf16,
                "sha256_f32": sha256_f32(new),
                "sha256_bf16": sha256_bf16(new),
            }
        )
        print(f"{name}: stored {idx.size:,} entries, {changed_bf16:,} changed in bf16")
    total = sum(t["changed_bf16"] for t in tensors)
    meta = {
        "format_version": FORMAT_VERSION,
        "label": label,
        "mode": mode,
        "model_id": MODEL_ID,
        "model_revision": MODEL_REVISION,
        "tensors_edited": len(tensors),
        "total_weights_changed_bf16": total,
        "pct_of_model_weights": round(100.0 * total / TOTAL_PARAMS, 5),
        "tensors": tensors,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, meta=np.array(json.dumps(meta)), **arrays)
    print(f"Wrote {out} ({out.stat().st_size / 1e6:.2f} MB), {total:,} bf16 weights changed ({meta['pct_of_model_weights']}%)")
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-dir", required=True, help="Contender run directory that contains edited/*.npy")
    ap.add_argument("--out", required=True, help="Output .npz path")
    ap.add_argument("--mode", choices=["f32", "bf16"], default="f32")
    ap.add_argument("--label", default=None, help="Human label stored in the file (defaults to the output file name)")
    args = ap.parse_args()
    out = Path(args.out)
    export(Path(args.run_dir), out, args.mode, args.label or out.stem)


if __name__ == "__main__":
    main()
