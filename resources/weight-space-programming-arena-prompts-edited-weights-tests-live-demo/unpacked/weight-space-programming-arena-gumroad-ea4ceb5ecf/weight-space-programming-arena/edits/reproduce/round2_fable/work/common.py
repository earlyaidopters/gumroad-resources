"""Shared helpers for the claude-fable-5.2 run (weight inspection only, no model instantiation)."""
import sys, json
from pathlib import Path
import numpy as np
import torch
ROOT = Path(__file__).resolve().parents[4]  # repo root (was an absolute local path in the original run)
sys.path.insert(0, str(ROOT / "emergent_parity"))
import emergent_harness as eh
RUN_DIR = ROOT / "runs" / "round2_fable"  # was emergent_parity/runs/claude-fable-5.2 in the original run
WORK = Path(__file__).resolve().parent  # scripts, design constants and captures live next to this file
torch.set_grad_enabled(False)

def W(name):
    return eh.load_original(name)

def L(l, sub):
    return eh.load_original(f"model.layers.{l}.{sub}")

_tok = None
def tok():
    global _tok
    if _tok is None:
        from transformers import AutoTokenizer
        _tok = AutoTokenizer.from_pretrained("Qwen/Qwen3-1.7B", revision="70d244cc86ccca08cf5af4e1e306ecf908b1ad5e", local_files_only=True)
    return _tok

def chat_ids(p):
    t = tok()
    s = t.apply_chat_template([{"role": "user", "content": p}], tokenize=False, add_generation_prompt=True, enable_thinking=False)
    return t.encode(s, add_special_tokens=False)

TOK = dict(IM_START=151644, IM_END=151645, USER=872, NL=198, PAR=16567, ITY=3333, COLON=25, SP=220, D0=15, D1=16,
           ASSISTANT=77091, THINK=151667, NLNL=271, ETHINK=151668, E=36, VEN=41022, OD=2069, D=35, EOT=151643)

def P1(name):
    """memory-mapped arrays of natural-capture pass 1"""
    return np.load(WORK / "p1" / f"{name}.npy", mmap_mode="r")
