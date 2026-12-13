"""Rebuild a contender's edited tensors from a compact diff file.

Downloads the original Qwen/Qwen3-1.7B weights from Hugging Face if they are not
cached yet, applies the stored entries, checks every rebuilt tensor against the
hash recorded at export time, and writes float32 .npy files in the layout the
arena harness and the sealed graders expect:

    runs/<diff name>/edited/<tensor name>.npy

Usage (from the repo root):
    python edits/apply_diff.py edits/diffs/round2_astra.npz
    python edits/apply_diff.py --all
    python edits/apply_diff.py edits/diffs/round1_fable.npz --out-root custom_runs
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from diff_format import (
    REPO_ROOT,
    bits_to_f32,
    edited_filename,
    load_original,
    sha256_bf16,
    sha256_f32,
    snapshot_dir,
)


def apply(diff_path: Path, out_root: Path) -> Path:
    with np.load(diff_path) as z:
        meta = json.loads(str(z["meta"]))
        snap = snapshot_dir(meta["model_revision"])
        run_dir = out_root / diff_path.stem
        edit_dir = run_dir / "edited"
        extra = {p.name for p in edit_dir.glob("*.npy")} - {edited_filename(t["name"]) for t in meta["tensors"]}
        if extra:
            raise SystemExit(f"Unexpected tensors in {edit_dir}: {sorted(extra)}. Choose a clean --out-root.")
        edit_dir.mkdir(parents=True, exist_ok=True)
        for t in meta["tensors"]:
            name = t["name"]
            orig = load_original(name, snap).numpy()
            if list(orig.shape) != t["shape"]:
                raise SystemExit(f"Shape mismatch for {name}. Is this the right model revision?")
            idx = np.cumsum(z[f"{t['key']}_idx_delta"].astype(np.int64))
            val = z[f"{t['key']}_val"]
            new = orig.copy().reshape(-1)
            new[idx] = val if meta["mode"] == "f32" else bits_to_f32(val)
            new = new.reshape(orig.shape)
            if meta["mode"] == "f32":
                ok = sha256_f32(new) == t["sha256_f32"]
            else:
                ok = sha256_bf16(new) == t["sha256_bf16"]
            if not ok:
                raise SystemExit(f"Hash mismatch for {name}. The rebuilt tensor does not match the export.")
            np.save(edit_dir / edited_filename(name), new.astype(np.float32))
            print(f"ok  {name}  ({t['changed_bf16']:,} bf16 weights changed)")
    print(
        f"Rebuilt {meta['tensors_edited']} tensors into {edit_dir} "
        f"({meta['total_weights_changed_bf16']:,} weights, {meta['pct_of_model_weights']}% of the model). "
        f"All hashes match ({meta['mode']} mode)."
    )
    return run_dir


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("diff", nargs="*", help="One or more .npz diff files")
    ap.add_argument("--all", action="store_true", help="Apply every diff in edits/diffs/")
    ap.add_argument("--out-root", default=str(REPO_ROOT / "runs"), help="Folder that receives <diff name>/edited/")
    args = ap.parse_args()
    diffs = [Path(d) for d in args.diff]
    if args.all:
        folder = REPO_ROOT / "edits" / "diffs"
        bundled = {"round1_astra", "round1_fable", "round1_neon", "round2_astra", "round2_fable"}
        available = sorted(folder.glob("*.npz"))
        missing = bundled - {p.stem for p in available}
        if missing:
            ap.error(f"Missing bundled diffs: {sorted(missing)}")
        diffs += available
    if not diffs:
        ap.error("Give at least one diff file, or pass --all")
    for d in diffs:
        apply(d, Path(args.out_root))


if __name__ == "__main__":
    main()
