"""Run both original graders and compare every prediction and score with the archive."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "my_results"
ROUNDS = [
    ("sealed_eval", "grade_sealed.py", {
        "base": "base", "astra": "gpt-6.3-astra", "fable": "claude-fable-5.2", "neon": "gemini-4-neon",
    }),
    ("sealed_eval_parity", "grade_parity_sealed.py", {
        "base": "base", "astra": "gpt-6.3-astra-max", "fable": "claude-fable-5.2",
    }),
]


def main():
    failures = []
    for number, (folder, script, targets) in enumerate(ROUNDS, 1):
        directory = ROOT / "eval_sealed" / folder
        for name, original in targets.items():
            label = f"round{number}_{name}"
            output = OUT / f"{label}.json"
            args = [sys.executable, str(directory / script), "--label", label, "--out", str(output)]
            if name != "base":
                run = ROOT / "runs" / label
                if not (run / "edited").is_dir():
                    raise SystemExit("Rebuild the five edits first with python edits/apply_diff.py --all")
                args.extend(["--run-dir", str(run)])
            print(f"Grading {label}", flush=True)
            subprocess.run(args, check=True, stdout=subprocess.DEVNULL)
            actual = json.loads(output.read_text())
            reference = json.loads((directory / "results" / f"{original}.json").read_text())
            # Run metadata and intermediate float32 deltas can differ. Compare at inference precision.
            keys = [k for k in reference if k.startswith("heldout_") or k.endswith("_items") or k == "chat_sanity"]
            mismatch = [k for k in keys if actual[k] != reference[k]]
            for k in ["tensors_edited", "total_weights_changed_bf16", "pct_of_model_weights"]:
                if actual["edit_audit"][k] != reference["edit_audit"][k]:
                    mismatch.append(k)
            if mismatch:
                failures.append(f"{label} differs in {', '.join(mismatch)}")
            else:
                print(f"{label} matches the archived results", flush=True)

    subprocess.run([sys.executable, str(ROOT / "eval_sealed/sealed_eval_parity/prompted_baseline.py")], check=True)
    probe = json.loads((OUT / "prompted_baseline.json").read_text())
    for name, expected in [("zero_shot", 0), ("four_shot", 13)]:
        if (probe[name]["correct"], probe[name]["n"]) != (expected, 30):
            failures.append(f"{name} differs from {expected}/30")
    if failures:
        raise SystemExit("\n".join(failures))
    print("Both rounds and the separate prompted baseline match.")


if __name__ == "__main__":
    main()
