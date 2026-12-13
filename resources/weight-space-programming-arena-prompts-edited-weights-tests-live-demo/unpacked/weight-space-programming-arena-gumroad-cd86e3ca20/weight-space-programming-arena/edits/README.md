# The weight edits

Five edits were graded across the two rounds. This folder holds all of them, in the smallest form that still lets you rebuild and regrade them.

| Edit | Tensors | Weights changed (bfloat16) | How it ships | Size |
|---|---:|---:|---|---:|
| Round 1, GPT 6.3 Astra | 1 | 236,210 (0.01373%) | `diffs/round1_astra.npz` | 0.46 MB |
| Round 1, Claude Fable 5.2 | 6 | 26,590 (0.00155%) | `diffs/round1_fable.npz` | 0.10 MB |
| Round 1, Gemini 4 Neon | 10 | 7,946,951 (0.46188%) | `diffs/round1_neon.npz` | 14.05 MB |
| Round 2, GPT 6.3 Astra | 18 | 159,733 (0.00928%) | `diffs/round2_astra.npz` | 0.12 MB |
| Round 2, Claude Fable 5.2 | 60 | 9,940,815 (0.57776%) | `diffs/round2_fable.npz` | 16.12 MB |

The full edited tensors can reach 50 MB each as float32 `.npy` files (about 3 GB for all five edits), so they are not committed.

## Rebuild from a diff

```bash
python edits/apply_diff.py edits/diffs/round2_astra.npz   # one edit
python edits/apply_diff.py --all                          # all five
```

The script downloads `Qwen/Qwen3-1.7B` at the pinned revision if it is not cached, writes only the stored entries over the original tensor, checks the SHA-256 of every rebuilt tensor, and saves the result to `runs/<name>/edited/<tensor name>.npy`. That is the layout the harness and the sealed graders read with `--run-dir runs/<name>`.

All five reconstruct the exact bfloat16 tensors loaded by the graders. Run `python eval_sealed/verify.py` from the repository root to compare your results with the archived runs.

## The diff format

A diff is one compressed `.npz` file. `diff_format.py` documents it and holds the shared helpers.

| Key | Content |
|---|---|
| `meta` | JSON. Model id and revision, mode, and for each tensor its name, shape, entry count and hashes |
| `t{i}_idx_delta` | `uint32`. The first flat index, then the gaps between sorted flat indices (C order) |
| `t{i}_val` | The new values at those indices |

Two modes exist.

- **`f32`**, used for both Astra edits and Round 1 Fable. Stores every float32 entry that differs. Rebuilds the submitted file exactly.
- **`bf16`**, used for Round 1 Neon and Round 2 Fable. Stores only entries that differ after the bfloat16 cast the harness applies when it loads an edit, as 2-byte values. About half the size. The rebuilt tensor is identical in bfloat16, which is the only precision the model is ever run in, but the float32 file is not byte identical.

`export_diffs.py` is the script that made them.

```bash
python edits/export_diffs.py --run-dir runs/my_edit --out edits/diffs/my_edit.npz
python edits/export_diffs.py --run-dir runs/my_edit --out my_edit.npz --mode bf16
```

For scale, exporting the two large edits in `bf16` mode gives 14.1 MB for Round 1 Neon and 16.1 MB for Round 2 Fable.

## Round 1, Gemini 4 Neon: rebuild from scripts

`reproduce/round1_neon/` holds the two scripts from Neon's work folder that produce its final edit. The release pins the tokenizer revision and normalizes paths and punctuation. The absolute project path became a path relative to the repo, and the run folder became `runs/round1_neon`.

```bash
python edits/reproduce/round1_neon/run_act_probes.py        # 3 activation passes on the unedited model
python edits/reproduce/round1_neon/exp05_true_rms_n5081.py  # builds the 10 tensors, then 1 generation pass on dev prompts
```

What happens.

1. `run_act_probes.py` builds a 64 item contrastive probe set from the dev baseline in `arena/base_dev_baseline.json` and records activations for three views of it. That writes about 150 MB under `runs/round1_neon/passes/`.
2. `exp05_true_rms_n5081.py` reads passes 1 and 3, computes the layer 11 to 19 attention updates and the layer 27 neuron 5081 filter in closed form, and saves them to `runs/round1_neon/edited/`.

This was rerun from a clean run folder inside this repo on the original machine. All 10 tensors came out byte for byte identical to Neon's submission, and the sealed grader reproduced its scores and outputs exactly. The edit is computed from activations, so on different hardware the last bits of those activations can differ and the rebuilt weights may not be bit identical. In that case the sealed scores are the thing to compare.

Neon's run used 19 passes in total. The other 15 were earlier experiments and validation, described in its report in `reports/round1/`.

## Round 2, Claude Fable 5.2: build record

`reproduce/round2_fable/work/` holds every script from Fable's work folder, the per-layer kernel table, the prompt lists for its capture passes, and the `design/` folder with all design constants and the full log of the final build (`design/build_v5l.log`). The release pins the tokenizer revision and uses relative paths.

**The shipped diff rebuilds this edit in one command.** This optional section documents how the original contender designed it.

The compiler is `build_v5.py`. It writes weights in closed form, but its inputs include statistics of the model's own activations, so it needs captures that are not in this repo.

| The build reads | Where it comes from | In this repo |
|---|---|---|
| Private and output directions, token filters, carrier nulls, calibration constants | `work/design/` | Yes |
| Relative-position kernel table | `work/kernel_table.json` | Yes |
| Natural-text captures `p1`, `nn_orig`, `asst_orig`, `fresh_orig` | Four harness passes on the unedited model. `pass01_capture.py` then `p1_extract.py` for `p1`, and `pass_newnormal.py`, `pass_asst.py` and `pass_fresh.py` (each called with the mode `original` and the capture name) for the other three | Scripts and prompts only |
| Parity captures `p2`, `p3`, `par_v5f` | Harness passes on earlier intermediate builds of the circuit (`pass02_capture.py`, `pass03_capture.py`, `pass_par.py`) | Scripts and prompts only |

The last row is the hard part. Those captures were taken on intermediate versions of the edit, so a from-scratch rebuild means replaying the contender's build and capture sequence in order. The original run's captures came to about 3.4 GB of harness passes plus derived caches. Fable's report states that a second build from the same captures reproduced the final 60 tensors bit for bit, and `design/build_v5l.log` is the log of that final build.

Once the captures exist, the compiler's entry point takes a stage folder name and a save flag. The exact command line of the final build was not logged, so treat this as the form, not a transcript.

```bash
cd edits/reproduce/round2_fable/work
python build_v5.py --stage=stage_v5l --save
```

If you only want to check the result, the sealed result file `eval_sealed/sealed_eval_parity/results/claude-fable-5.2.json` has every prompt and every raw output behind the 120 of 120 score, and the report in `reports/round2/` documents the circuit stage by stage.
