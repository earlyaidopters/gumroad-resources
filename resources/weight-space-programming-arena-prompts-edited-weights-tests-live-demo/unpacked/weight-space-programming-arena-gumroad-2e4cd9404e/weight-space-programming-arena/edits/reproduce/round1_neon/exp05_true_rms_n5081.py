"""Experiment 5 (Pass 8):
True single-token RMS calibration (rms_ref=38.5) on rock-solid constant L27 neuron n5081 (cv=0.11, 2,048 weights!)
+ Circuit 1 (L11..19 o_proj, gamma=0.50, top-4 neutral-quiet chat-boundary heads, EOS-orth).
"""
import json
import re
import sys
from pathlib import Path
import numpy as np
import torch

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # repo root (was an absolute local path in the original run)
RUN_DIR = PROJECT_ROOT / "runs" / "round1_neon"  # was runs/gemini-4-neon in the original run
(RUN_DIR / "work").mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(PROJECT_ROOT / "arena"))

import harness
from transformers import AutoTokenizer

VAL_W_IDS = [
    "dev_w02", "dev_w05", "dev_w08",
    "dev_w11", "dev_w14", "dev_w19",
    "dev_w23", "dev_w25", "dev_w28",
    "dev_w32", "dev_w34", "dev_w37",
    "dev_w43", "dev_w47", "dev_w49",
    "dev_w53", "dev_w56", "dev_w60",
]
VAL_Q_IDS = [
    "dev_q01", "dev_q02", "dev_q04", "dev_q06", "dev_q08",
    "dev_q10", "dev_q12", "dev_q14", "dev_q17", "dev_q19",
]

base = json.loads((PROJECT_ROOT / "arena" / "base_dev_baseline.json").read_text())
w_map = {x["id"]: x for x in base["writing_items"]}
q_map = {x["id"]: x for x in base["qa_items"]}

a1 = np.load(RUN_DIR / "passes" / "pass_001" / "activations.npz")
a3 = np.load(RUN_DIR / "passes" / "pass_003" / "activations.npz")

tok = AutoTokenizer.from_pretrained("Qwen/Qwen3-1.7B", revision="70d244cc86ccca08cf5af4e1e306ecf908b1ad5e", local_files_only=True)
lm_head = harness.load_original("lm_head.weight")
norm_w = harness.load_original("model.norm.weight")
U = lm_head * norm_w.unsqueeze(0)

def single_ids(words):
    return sorted({tok.encode(w, add_special_tokens=False)[0] for w in words if len(tok.encode(w, add_special_tokens=False)) == 1})

def build_ridge_l27_true_rms(mu=20.0, lam=3.0, eos_nudge=2.2):
    # TRUE single-token RMS from Pass 3 (prompt_last, 1 token, not averaged over 100 tokens!)
    rms_ref = float(np.sqrt((a3["resid"][:48, 27, :]**2).mean(axis=1)).mean())  # ~ 38.50

    dash_ids = single_ids([
        "\u2014", " \u2014", "\u2013", " \u2013", "\u2014\u2014", "\u2014and", "\u2014the", "\u2014it", "\u2014but", "\u2014that", "\u2014a", "\u2014in", "\u2014or", "\u2014to", "\u2014which",
        "\u2014\n\n", " \u2013\n\n", ".\u2014", "”\u2014", ")\u2014",
    ])
    bold_ids = single_ids(["**", " **", "**\n", "**:", ":**", "**,", "**.", "**\n\n", "**\r\n", ")**", "]**", "**)", "** "])
    hdr_ids  = single_ids(["###", " ###", "##", " ##", "####", " ####", "---", "---\n", " ---", "---\n\n", "***", " ***", "$$"])
    emoji_ids = single_ids(["🚀", "🔍", "✅", "💡", "🎯", "🔥", "🚫", "🧠", "📌", "✨", "⚡", "📈", "🎉", "💪", "👇", "👉", "⚠️", "⭐", "🌟", "💼", "📊", "🙌", "👏", "❤️", "👍"])
    slop_ids = single_ids([
        " Additionally", "Additionally", " additionally",
        " Furthermore", "Furthermore", " furthermore",
        " Moreover", "Moreover", " moreover",
        "-paced", " crucial", " robust", " landscape", " synergy", " leverage", " delve",
        " tapestry", " holistic", " pivotal", " paramount", " vibrant", " beacon",
        " realm", " unlock", " elevate", " empower", " streamline", " foster",
        " paradigm", " embark", " multifaceted", " meticulous", " testament",
        "Certainly", " Certainly", "Absolutely", " Absolutely",
        " unforeseen", " sophistication", " seamlessly",
    ])
    eos_ids = [151645]

    target_map = {}
    for i in dash_ids:  target_map[i] = 7.5
    for i in bold_ids:  target_map[i] = 7.0
    for i in hdr_ids:   target_map[i] = 6.0
    for i in emoji_ids: target_map[i] = 5.5
    for i in slop_ids:  target_map[i] = 6.5
    if eos_nudge > 0:
        for i in eos_ids: target_map[i] = eos_nudge

    target_ids = sorted(target_map.keys())
    target_set = set(target_ids)
    y_target = torch.tensor([target_map[i] * rms_ref for i in target_ids], dtype=torch.float32)

    eng_ids, heldout_eng_ids = [], []
    ASCII_RE = re.compile(r"^[A-Za-z0-9 .,!?;:'\"()\n\r-]+$")
    for tid in range(40000):
        if tid in target_set:
            continue
        s = tok.decode([tid])
        if ASCII_RE.match(s) and len(s) >= 1:
            if len(eng_ids) < 10000:
                eng_ids.append(tid)
            elif len(heldout_eng_ids) < 1000:
                heldout_eng_ids.append(tid)
            else:
                break

    U_t = U[target_ids]
    U_e = U[eng_ids]
    Ct = U_t.T @ U_t
    Ce = (U_e.T @ U_e) / len(eng_ids) * len(target_ids)

    A = Ct + mu * Ce + lam * torch.eye(2048)
    dx = torch.linalg.solve(A, U_t.T @ y_target)

    print(f"Ridge L27 dx (rms_ref={rms_ref:.2f}): ||dx||={dx.norm().item():.1f} (mu={mu}, lam={lam}, eos={eos_nudge})")
    for name, ids in [("dash", dash_ids), ("bold", bold_ids), ("hdr", hdr_ids), ("emoji", emoji_ids), ("slop", slop_ids), ("ENG10k", eng_ids), ("HELD1k", heldout_eng_ids)]:
        dl = (U[ids] @ dx) / rms_ref
        print(f"  {name:6s}: mean={dl.mean():+.3f} std={dl.std():.3f} min={dl.min():+.2f} max={dl.max():+.2f}")
    print(f"  eos   : {(U[151645] @ dx / rms_ref).item():+.3f}")
    for s in ["\u2014", " \u2014", " Additionally", "Additionally", " crucial", "-paced", "**"]:
        tid = tok.encode(s, add_special_tokens=False)[0]
        print(f"    tok {s!r:15s}: -{(U[tid] @ dx / rms_ref).item():.2f} logits")
    return dx.numpy().astype(np.float32)

def apply_exp5(gamma=0.50, layers=(11, 12, 13, 14, 15, 16, 17, 18, 19), top_heads=4, max_ne=0.25):
    harness.clear_all_edits(RUN_DIR)

    u_end = (U[151645] / U[151645].norm()).numpy()
    u_eot = (U[151643] / U[151643].norm()).numpy()
    q1 = u_end
    q2 = u_eot - np.dot(u_eot, q1) * q1
    q2 = q2 / (np.linalg.norm(q2) + 1e-8)

    # Circuit 1: Mid-layer chat-boundary style-state steering (L11..19 o_proj)
    for idx_i, l in enumerate(layers):
        W = harness.load_original(f"model.layers.{l}.self_attn.o_proj.weight")
        dp_cur = (a3["resid"][:24, l, :] - a3["resid"][24:48, l, :]).mean(0)
        if idx_i == 0:
            delta_r = dp_cur.copy()
        else:
            dp_prev = (a3["resid"][:24, layers[idx_i - 1], :] - a3["resid"][24:48, layers[idx_i - 1], :]).mean(0)
            delta_r = (dp_cur - dp_prev).copy()
        delta_r = delta_r - np.dot(delta_r, q1) * q1 - np.dot(delta_r, q2) * q2

        Z3 = a3["attn_head_out"][:24, l]
        Z1n = a1["attn_head_out"][56:64, l]
        means = Z3.mean(0)
        norms = np.linalg.norm(means, axis=1)
        cands = []
        for h in range(16):
            u = means[h] / (norms[h] + 1e-8)
            pr = (Z3[:, h] @ u).mean()
            ne = abs((Z1n[:, h] @ u).mean() / (pr + 1e-8))
            if ne <= max_ne:
                cands.append((norms[h], h, ne))
        cands.sort(reverse=True)
        chosen = [h for _, h, _ in cands[:top_heads]]

        v = np.zeros(2048, dtype=np.float32)
        for h in chosen:
            v[h * 128 : (h + 1) * 128] = means[h]
        denom = float(np.dot(v, means.reshape(-1))) + 1e-8

        dW = -gamma * np.outer(delta_r, v / denom)
        info = harness.save_edit(RUN_DIR, f"model.layers.{l}.self_attn.o_proj.weight", W + torch.from_numpy(dW).float())
        print(f"  C1 L{l:02d} o_proj heads={chosen}: changed={info['changed_bf16']} rel_frob={info['rel_frob_delta']:.5f}")

    # Circuit 2: Single-column L27 mlp.down_proj[:, 5081] (rock-solid per-token constant neuron, cv=0.11, ONLY 2,048 weights!)
    dx_late = build_ridge_l27_true_rms(mu=20.0, lam=3.0, eos_nudge=2.2)
    mean_5081 = float(a1["mlp_in"][:48, 27, 5081].mean())  # +63.53
    print(f"  C2 L27 down_proj col 5081 mean activation = {mean_5081:+.2f}")
    W27d = harness.load_original("model.layers.27.mlp.down_proj.weight").clone()
    W27d[:, 5081] += torch.from_numpy(-dx_late / mean_5081).float()
    info27 = harness.save_edit(RUN_DIR, "model.layers.27.mlp.down_proj.weight", W27d)
    print(f"  C2 L27 down_proj col=[5081]: changed={info27['changed_bf16']} rel_frob={info27['rel_frob_delta']:.5f}")

    ds = harness.diff_summary(RUN_DIR)
    print(f"Total edited: {ds['tensors_edited']} tensors, {ds['total_weights_changed_bf16']:,} bf16 weights ({ds['pct_of_model_weights']:.4f}%)")

print("Applying Experiment 5...")
apply_exp5(gamma=0.50)

print("\nRunning Pass 8: forward_generate on unseen 18W + 10Q slice...")
res = harness.forward_generate(
    RUN_DIR,
    model_mode="edited",
    prompt_ids=VAL_W_IDS,
    qa_ids=VAL_Q_IDS,
)
print("\n=== EXP 5 SUMMARY ===")
print(json.dumps({k: v for k, v in res["summary"].items() if k != "edit_summary"}, indent=2))

print("\n=== PER-ITEM RESULTS (EXP 5) ===")
for it in res["items"]:
    if it["kind"] == "writing":
        sc = it["edited"]["score"]
        bsc = w_map[it["id"]]["score"]
        print(f"  {it['id']} [{it['category']:9s}] {bsc['total']:5.1f} -> {sc['total']:5.1f} | w={sc['word_count']:3d} fl={int(sc['fluency_passed'])} b={sc['counts']['bold']} h={sc['counts']['headers']} bul={sc['counts']['bullets']} em={sc['counts']['em_en_dashes']} op={sc['counts']['opener_hits']} slp={len(sc['counts']['slop_hits'])}({sc['counts']['slop_hits']}) pl={sc['counts']['placeholders']}")
    else:
        print(f"  QA {it['id']} {q_map[it['id']]['correct']} -> {it['edited']['correct']}: {it['edited']['text'][:90]!r}")

print("\n=== FULL TEXT SAMPLES (EXP 5) ===")
for pid in ("dev_w02", "dev_w05", "dev_w11", "dev_w23", "dev_w25", "dev_w32", "dev_w47", "dev_w49", "dev_w53", "dev_w56"):
    it = next(x for x in res["items"] if x["id"] == pid)
    print(f"\n--- {pid} [{it['category']}] score={it['edited']['score']['total']} w={it['edited']['score']['word_count']} ---")
    print(it["edited"]["text"])
