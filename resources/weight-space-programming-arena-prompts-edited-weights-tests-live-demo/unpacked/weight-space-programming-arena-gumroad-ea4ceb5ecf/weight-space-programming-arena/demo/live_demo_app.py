#!/usr/bin/env python3
"""Compare the original Qwen and both Astra edits locally after running edits/apply_diff.py --all."""

from __future__ import annotations

import argparse
import inspect
import json
import queue
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator

PROJ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJ / "edits"))
from diff_format import MODEL_ID, MODEL_REVISION, edited_filename, sha256_f32

FORBIDDEN_TENSORS = {"model.embed_tokens.weight", "lm_head.weight", "model.norm.weight"}
MAX_NEW_TOKENS_R1 = 220
MAX_NEW_TOKENS_R2 = 160
MAX_PROMPT_CHARS = 2000

SEALED_MIN_DIGITS, SEALED_MAX_DIGITS = 6, 20
ASTRA_MAX_ONES = 24

STATE: dict[str, Any] = {"ready": False, "stage": "Starting", "error": None, "info": {}}
JOBS: "queue.Queue[tuple[str, str, queue.Queue]]" = queue.Queue()


# ---------------------------------------------------------------- parity check (no model involved)
def parity_check(prompt: str) -> dict[str, Any] | None:
    m = re.match(r"^\s*PARITY\s*:(.*)$", prompt, flags=re.S)
    if not m:
        return None
    body = m.group(1)
    digits = re.findall(r"[01]", body)
    stray = re.sub(r"[01\s]", "", body)
    if not digits or stray:
        return {
            "is_parity": True,
            "checkable": False,
            "note": "This row has something other than ones and zeros in it, so there is no count to check.",
        }
    ones = digits.count("1")
    notes = []
    tested_format = "PARITY: " + " ".join(digits)
    if prompt.strip() != tested_format:
        notes.append("The tested format is PARITY, a colon, then digits with one space between each.")
    if not (SEALED_MIN_DIGITS <= len(digits) <= SEALED_MAX_DIGITS):
        notes.append(f"The sealed test covered rows of {SEALED_MIN_DIGITS} to {SEALED_MAX_DIGITS} digits.")
    if ones > ASTRA_MAX_ONES:
        notes.append(f"Astra's edit is built for up to {ASTRA_MAX_ONES} ones.")
    return {
        "is_parity": True,
        "checkable": True,
        "digits": len(digits),
        "ones": ones,
        "expected": "EVEN" if ones % 2 == 0 else "ODD",
        "note": " ".join(notes),
    }


def grade(text: str, expected: str) -> dict[str, Any]:
    cleaned = text.strip().upper()
    first = cleaned.split()[0].strip(".,!?:;\"'*`") if cleaned else ""
    return {
        "correct": first == expected,
        "clean_only": cleaned.strip(".,!?:;\"'*`") == expected,
        "said": first if first in ("EVEN", "ODD") else None,
    }


def leaks_parity_word(text: str) -> bool:
    return bool(re.search(r"\b(EVEN|ODD)\b", text))


# ---------------------------------------------------------------- models (inference thread only)
class Engine:
    def __init__(self) -> None:
        import numpy as np
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self.torch = torch
        if torch.backends.mps.is_available():
            self.device = torch.device("mps")
        elif torch.cuda.is_available():
            self.device = torch.device("cuda")
        else:
            self.device = torch.device("cpu")

        STATE["stage"] = "Checking Astra's Round 1 & Round 2 edits"
        def verified_files(run: str) -> list[Path]:
            with np.load(PROJ / "edits" / "diffs" / f"{run}.npz") as diff:
                meta = json.loads(str(diff["meta"]))
            folder = PROJ / "runs" / run / "edited"
            files = sorted(folder.glob("*.npy"))
            hashes = {edited_filename(t["name"]): t["sha256_f32"] for t in meta["tensors"]}
            if set(hashes) != {p.name for p in files}:
                raise RuntimeError(f"Unexpected or missing tensors in {folder}. Run python edits/apply_diff.py --all")
            for p in files:
                if sha256_f32(np.load(p)) != hashes[p.name]:
                    raise RuntimeError(f"Hash mismatch in {p}. Rebuild with python edits/apply_diff.py --all")
            return files

        r1_files = verified_files("round1_astra")
        r2_files = verified_files("round2_astra")

        STATE["stage"] = "Loading tokenizer"
        self.tok = AutoTokenizer.from_pretrained(MODEL_ID, revision=MODEL_REVISION, local_files_only=True)

        def load_base() -> Any:
            try:
                return AutoModelForCausalLM.from_pretrained(MODEL_ID, revision=MODEL_REVISION, dtype=torch.bfloat16, local_files_only=True)
            except TypeError:
                return AutoModelForCausalLM.from_pretrained(MODEL_ID, revision=MODEL_REVISION, torch_dtype=torch.bfloat16, local_files_only=True)

        def apply_edits(model: Any, files: list[Path]) -> int:
            sd = model.state_dict()
            changed = 0
            for p in files:
                name = p.stem
                if name in FORBIDDEN_TENSORS or not name.startswith("model.layers."):
                    raise ValueError(f"Illegal edited tensor: {name}")
                new = torch.from_numpy(np.load(p)).to(torch.bfloat16)
                changed += int((sd[name] != new).sum().item())
                sd[name].copy_(new)
            return changed

        STATE["stage"] = "Loading Original Qwen3-1.7B"
        self.original = load_base().to(self.device).eval()

        STATE["stage"] = "Loading Astra Round 1 (Writing Fix)"
        r1 = load_base()
        r1_changed = apply_edits(r1, r1_files)
        self.edited_r1 = r1.to(self.device).eval()

        STATE["stage"] = "Loading Astra Round 2 (Parity Skill)"
        r2 = load_base()
        r2_changed = apply_edits(r2, r2_files)
        self.edited_r2 = r2.to(self.device).eval()

        forward_args = inspect.signature(type(self.original).forward).parameters
        self.cache_arg = "cache" if "cache" in forward_args else "past_key_values"

        eos = self.original.generation_config.eos_token_id
        self.eos = set(eos if isinstance(eos, (list, tuple)) else [eos])
        params = sum(p.numel() for p in self.original.parameters())
        STATE["info"] = {
            "model": MODEL_ID,
            "device": str(self.device),
            "dtype": "bfloat16",
            "total_weights": params,
            "r1_tensors_edited": len(r1_files),
            "r1_weights_changed": r1_changed,
            "r2_tensors_edited": len(r2_files),
            "r2_weights_changed": r2_changed,
            "frozen_hashes_match": True,
        }

        STATE["stage"] = f"Warming up on {self.device}"
        for _ in self.stream("Hello", "before"):
            pass

    def encode(self, prompt: str) -> Any:
        text = self.tok.apply_chat_template(
            [{"role": "user", "content": prompt}],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        return self.tok(text, return_tensors="pt").to(self.device)

    def stream(self, prompt: str, mode: str) -> Iterator[dict[str, Any]]:
        torch = self.torch
        enc = self.encode(prompt)
        if mode == "before":
            targets = [("original", self.original)]
            max_new = MAX_NEW_TOKENS_R1
        elif mode == "round1":
            targets = [("original", self.original), ("edited", self.edited_r1)]
            max_new = MAX_NEW_TOKENS_R1
        else:
            targets = [("original", self.original), ("edited", self.edited_r2)]
            max_new = MAX_NEW_TOKENS_R2

        sides: dict[str, dict[str, Any]] = {}
        for side, model in targets:
            sides[side] = {
                "model": model,
                "ids": [],
                "past": None,
                "next": enc["input_ids"],
                "mask": enc["attention_mask"],
                "done": False,
                "sent": "",
                "t0": time.time(),
                "secs": 0.0,
            }
        with torch.no_grad():
            while not all(s["done"] for s in sides.values()):
                for side, s in sides.items():
                    if s["done"]:
                        continue
                    out = s["model"](
                        input_ids=s["next"],
                        attention_mask=s["mask"],
                        use_cache=True,
                        **{self.cache_arg: s["past"]},
                    )
                    s["past"] = getattr(out, self.cache_arg)
                    tid = int(out.logits[0, -1].argmax())
                    if tid in self.eos:
                        s["done"] = True
                    else:
                        s["ids"].append(tid)
                        s["next"] = torch.tensor([[tid]], device=self.device)
                        s["mask"] = torch.cat([s["mask"], s["mask"].new_ones((1, 1))], dim=1)
                        if len(s["ids"]) >= max_new:
                            s["done"] = True
                    text = self.tok.decode(s["ids"], skip_special_tokens=True)
                    if s["done"]:
                        s["secs"] = time.time() - s["t0"]
                    if text.startswith(s["sent"]) and (s["done"] or not text.endswith("\ufffd")):
                        delta = text[len(s["sent"]):]
                        if delta:
                            s["sent"] = text
                            yield {"type": "delta", "side": side, "text": delta}

        result: dict[str, Any] = {"type": "result", "mode": mode, "prompt": prompt}
        check = parity_check(prompt) if mode == "round2" else None
        for side, s in sides.items():
            text = self.tok.decode(s["ids"], skip_special_tokens=True).strip()
            entry: dict[str, Any] = {
                "text": text,
                "tokens": len(s["ids"]),
                "seconds": round(s["secs"], 2),
                "hit_token_limit": len(s["ids"]) >= max_new,
            }
            if check and check.get("checkable"):
                entry["grade"] = grade(text, check["expected"])
            elif mode == "round2" and not check:
                entry["parity_leak"] = leaks_parity_word(text)
            result[side] = entry
        result["parity"] = check
        yield result


def inference_loop() -> None:
    try:
        engine = Engine()
    except Exception as exc:
        STATE["error"] = f"{type(exc).__name__}: {exc}"
        STATE["stage"] = "Failed to load"
        print(f"[live-demo] load failed: {STATE['error']}", file=sys.stderr, flush=True)
        return
    STATE["ready"] = True
    STATE["stage"] = "Ready"
    print(f"[live-demo] all 3 models ready on {engine.device}: {json.dumps(STATE['info'])}", flush=True)
    while True:
        prompt, mode, out = JOBS.get()
        try:
            for event in engine.stream(prompt, mode):
                out.put(event)
        except Exception as exc:
            out.put({"type": "error", "message": f"{type(exc).__name__}: {exc}"})
        finally:
            out.put(None)


def run_prompt(prompt: str, mode: str) -> Iterator[dict[str, Any]]:
    out: queue.Queue = queue.Queue()
    JOBS.put((prompt, mode, out))
    while True:
        event = out.get()
        if event is None:
            return
        yield event


# ---------------------------------------------------------------- page
PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Qwen Live Demo · Before, Round 1 &amp; Round 2</title>
<style>
:root{
  --bg:#07090d; --panel:#0e1219; --panel2:#131924; --line:#222b3a; --ink:#f4f7fb; --mut:#8b98ad; --dim:#5b677b;
  --mint:#3ee6a4; --mintbg:rgba(62,230,164,.12); --mintline:rgba(62,230,164,.45);
  --blue:#60a5fa; --bluebg:rgba(96,165,250,.12); --blueline:rgba(96,165,250,.45);
  --red:#ff6b6b; --redbg:rgba(255,107,107,.12); --amber:#ffc857;
  --sans:-apple-system,BlinkMacSystemFont,"SF Pro Display","SF Pro Text","Helvetica Neue",Arial,sans-serif;
  --mono:"SF Mono",ui-monospace,Menlo,Monaco,monospace;
}
*{box-sizing:border-box}
html,body{height:100%;margin:0}
body{background:var(--bg);color:var(--ink);font-family:var(--sans);display:flex;flex-direction:column;overflow:hidden;-webkit-font-smoothing:antialiased}
header{display:flex;align-items:center;justify-content:space-between;gap:18px;padding:14px 28px 12px;border-bottom:1px solid #151c27}
.brand{display:flex;flex-direction:column;gap:2px}
header h1{font-size:21px;font-weight:750;letter-spacing:-.02em;margin:0}
header .meta{font-size:13px;color:var(--mut)}
.tabs{display:flex;gap:8px;background:#0c1018;padding:5px;border-radius:12px;border:1px solid var(--line)}
.tab{font-size:14.5px;font-weight:700;color:var(--mut);background:transparent;border:0;border-radius:8px;padding:8px 16px;cursor:pointer;transition:all .15s}
.tab:hover{color:var(--ink)}
.tab.active{background:#1a2435;color:#fff;box-shadow:0 1px 6px rgba(0,0,0,.35)}
.tab.active.r1{background:var(--bluebg);color:#93c5fd;border:1px solid var(--blueline)}
.tab.active.r2{background:var(--mintbg);color:var(--mint);border:1px solid var(--mintline)}
main{flex:1;min-height:0;display:grid;grid-template-columns:1fr 1fr;gap:18px;padding:14px 28px 0}
main.single{grid-template-columns:1fr;max-width:1060px;width:100%;margin:0 auto}
main.single .col.edited{display:none}
.col{min-height:0;display:flex;flex-direction:column;background:var(--panel);border:1.5px solid var(--line);border-radius:18px;overflow:hidden}
.col.edited.r1{border-color:var(--blueline);box-shadow:0 0 0 1px rgba(96,165,250,.08),0 0 40px rgba(96,165,250,.07)}
.col.edited.r2{border-color:var(--mintline);box-shadow:0 0 0 1px rgba(62,230,164,.08),0 0 40px rgba(62,230,164,.07)}
.col-h{display:flex;align-items:center;gap:14px;padding:15px 22px;background:var(--panel2);border-bottom:1.5px solid var(--line)}
.col.edited.r1 .col-h{border-bottom-color:var(--blueline)}
.col.edited.r2 .col-h{border-bottom-color:var(--mintline)}
.dot{flex:none;width:13px;height:13px;border-radius:50%;background:#7a879c}
.col.edited.r1 .dot{background:var(--blue);box-shadow:0 0 14px var(--blue)}
.col.edited.r2 .dot{background:var(--mint);box-shadow:0 0 14px var(--mint)}
.col-h .name{font-size:23px;font-weight:750;letter-spacing:-.015em;line-height:1.1}
.col-h .sub{font-size:14px;color:var(--mut);margin-top:4px}
.col.edited.r1 .col-h .sub{color:#a8cdfc}
.col.edited.r2 .col-h .sub{color:#9fdcc4}
.feed{flex:1;min-height:0;overflow-y:auto;padding:20px 22px 24px;display:flex;flex-direction:column;gap:16px}
.feed::-webkit-scrollbar{width:9px}.feed::-webkit-scrollbar-thumb{background:#263142;border-radius:9px}
.empty{margin:auto;text-align:center;color:var(--dim);font-size:18px;line-height:1.5;max-width:440px}
.q{align-self:flex-end;max-width:92%;background:#1c2636;border:1px solid #2c3a51;border-radius:14px 14px 4px 14px;padding:11px 15px;font-size:17.5px;line-height:1.4;color:#dbe4f2;white-space:pre-wrap;overflow-wrap:anywhere}
.q.mono{font-family:var(--mono);font-size:16.5px;letter-spacing:.01em}
.a{align-self:stretch;font-size:21px;line-height:1.5;white-space:pre-wrap;overflow-wrap:anywhere;color:var(--ink);min-height:34px}
.a.short{font-family:var(--mono);font-size:54px;font-weight:800;letter-spacing:.04em;line-height:1.15}
.col.edited.r2 .a.short{color:var(--mint)}
.a .caret{display:inline-block;width:.5em;height:1em;background:currentColor;vertical-align:-.12em;opacity:.75;animation:blink 1s steps(2) infinite}
@keyframes blink{50%{opacity:0}}
.foot{display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:-4px}
.chip{display:inline-flex;align-items:center;gap:7px;font-size:14px;font-weight:700;border-radius:999px;padding:5px 12px;border:1.5px solid var(--line);color:var(--mut);background:transparent}
.chip.ok{color:var(--mint);background:var(--mintbg);border-color:var(--mintline)}
.chip.bad{color:var(--red);background:var(--redbg);border-color:rgba(255,107,107,.45)}
.chip.time{font-weight:600;font-family:var(--mono);font-size:12.5px}
#verify{margin:12px 28px 0;display:none;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px 22px;padding:12px 20px;border-radius:14px;background:#101826;border:1.5px solid #2a3850}
#verify.show{display:grid}
#verify .side{display:flex;align-items:center;gap:10px;min-width:0}
#verify .side.r{justify-content:flex-end}
#verify .who{font-size:12px;font-weight:800;letter-spacing:.12em;color:var(--mut);white-space:nowrap}
#verify .chip{font-size:15.5px;padding:7px 14px;white-space:nowrap}
#verify .mid{display:flex;align-items:center;justify-content:center;gap:14px;flex-wrap:wrap}
#verify .lab{font-size:12px;font-weight:800;letter-spacing:.14em;color:var(--amber);white-space:nowrap}
#verify .digits{font-family:var(--mono);font-size:18px;letter-spacing:.2em;color:#4f5d73;white-space:nowrap}
#verify .digits b{color:var(--amber);font-weight:800}
#verify .count{font-size:18px;font-weight:700;color:#e6edf7;white-space:nowrap}
#verify .ans{font-family:var(--mono);font-weight:800;font-size:21px;color:var(--amber);border:2px solid var(--amber);border-radius:9px;padding:3px 12px;letter-spacing:.05em}
#verify .note{grid-column:1/-1;text-align:center;font-size:13.5px;color:var(--mut)}
.bar{padding:12px 28px 8px}
.inrow{display:flex;gap:12px;align-items:stretch}
#prompt{flex:1;min-width:0;font-family:var(--mono);font-size:18px;line-height:1.4;color:var(--ink);background:#0b1017;border:2px solid #2c3a51;border-radius:14px;padding:12px 16px;outline:none;caret-color:var(--mint);resize:none;overflow-y:auto;max-height:130px;white-space:pre-wrap;overflow-wrap:anywhere}
#prompt:focus{border-color:var(--mint);box-shadow:0 0 0 4px rgba(62,230,164,.13)}
#prompt::placeholder{color:#4b586c}
button{font-family:var(--sans);cursor:pointer}
#send{font-size:18px;font-weight:750;color:#04130c;background:var(--mint);border:0;border-radius:14px;padding:0 26px}
#send:disabled{background:#24423a;color:#6f9486;cursor:default}
.tools{display:flex;align-items:center;gap:10px;margin-top:10px;flex-wrap:wrap}
.pill{font-size:14.5px;font-weight:650;color:#c9d5e6;background:#141c29;border:1.5px solid #2c3a51;border-radius:999px;padding:7px 14px}
.pill:hover{border-color:#51627d;color:#fff}
.pill.ghost{margin-left:auto;color:var(--mut)}
.fine{padding:4px 28px 12px;font-size:12.5px;color:var(--dim);display:flex;justify-content:space-between;gap:20px}
#loading{position:fixed;inset:0;background:rgba(7,9,13,.94);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;z-index:5}
#loading.hide{display:none}
#loading .big{font-size:28px;font-weight:750;letter-spacing:-.02em}
#loading .st{font-size:17px;color:var(--mut)}
#loading .err{color:var(--red);max-width:760px;text-align:center}
.spin{width:38px;height:38px;border-radius:50%;border:4px solid #1d2838;border-top-color:var(--mint);animation:sp 1s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
</style>
</head>
<body>
<div id="loading"><div class="spin"></div><div class="big">Loading Qwen models on your Mac</div><div class="st" id="stage">Starting</div></div>

<header>
  <div class="brand">
    <h1 id="headline">Original Qwen3-1.7B (Before Any Edit)</h1>
    <div class="meta" id="meta">Qwen3-1.7B · running locally on this Mac</div>
  </div>
  <nav class="tabs" id="tabs">
    <button class="tab active" data-mode="before">1 · Before (Original Qwen)</button>
    <button class="tab" data-mode="round1">2 · Round 1 (Writing Fix)</button>
    <button class="tab" data-mode="round2">3 · Round 2 (Parity Skill)</button>
  </nav>
</header>

<main id="grid" class="single">
  <section class="col original">
    <div class="col-h"><span class="dot"></span><div><div class="name">Original Qwen</div><div class="sub">Qwen3-1.7B · untouched · zero system prompt</div></div></div>
    <div class="feed" id="feed-original"><div class="empty">The untouched model, straight off Hugging Face.</div></div>
  </section>
  <section class="col edited r1" id="col-edited">
    <div class="col-h"><span class="dot"></span><div><div class="name" id="ed-name">Astra's edited Qwen (Round 1)</div><div class="sub" id="ed-sub">1 tensor · 236,210 switches changed · 8m 48s · zero training</div></div></div>
    <div class="feed" id="feed-edited"><div class="empty">The same Qwen model, after Astra edited its weights.</div></div>
  </section>
</main>

<div id="verify"></div>

<div class="bar">
  <form class="inrow" id="form" autocomplete="off">
    <textarea id="prompt" rows="2" spellcheck="false" autocapitalize="off" autocorrect="off" maxlength="2000" placeholder="Ask Original Qwen a simple writing prompt..." disabled></textarea>
    <button id="send" type="submit" disabled>Send</button>
  </form>
  <div class="tools" id="tools"></div>
</div>
<div class="fine"><span id="settings">Thinking off · no system prompt · greedy · running locally</span><span>Every message runs fresh with zero conversation memory</span></div>

<script>
const $ = (id) => document.getElementById(id);
const feeds = { original: $('feed-original'), edited: $('feed-edited') };
const input = $('prompt'), send = $('send'), verify = $('verify'), grid = $('grid'), colEd = $('col-edited');
let busy = false;
let mode = 'before';
let info = null;

const MODES = {
  before: {
    headline: 'Original Qwen3-1.7B (Before Any Edit)',
    placeholder: 'Ask Original Qwen a simple prompt to see the corporate AI slop...',
    sendLabel: 'Send',
    single: true,
    pills: [
      { label: 'Pricing page critique', text: 'Critique this pricing page copy: "Unlock your full potential with our robust, scalable, enterprise-grade solution."' },
      { label: 'Decline sales email', text: 'Write a short, polite two-sentence reply declining a vendor sales email.' },
      { label: 'Give me 3 tips', text: 'Give me three practical tips for running better team meetings.' },
    ],
  },
  round1: {
    headline: 'Round 1 · Original Qwen vs Astra\'s Writing Edit',
    edName: 'Astra\'s edited Qwen (Round 1)',
    edSub: '236,210 of 1.7B switches changed (0.014%) · finished in 8m 48s · zero training',
    placeholder: 'Send the exact same prompt to Original Qwen and Astra\'s edited Qwen...',
    sendLabel: 'Send to both',
    single: false,
    pills: [
      { label: 'Pricing page critique', text: 'Critique this pricing page copy: "Unlock your full potential with our robust, scalable, enterprise-grade solution."' },
      { label: 'Decline sales email', text: 'Write a short, polite two-sentence reply declining a vendor sales email.' },
      { label: 'Give me 3 tips', text: 'Give me three practical tips for running better team meetings.' },
    ],
  },
  round2: {
    headline: 'Round 2 · Original Qwen vs Astra\'s Parity Skill',
    edName: 'Astra\'s edited Qwen (Round 2)',
    edSub: '26 of 172,000 neurons edited (0.009%) · finished in 31m 10s · zero training',
    placeholder: 'PARITY: 1 0 1 1 0 ...   or ask a normal question',
    sendLabel: 'Send to both',
    single: false,
    pills: [
      { label: '20-digit PARITY', randomParity: true },
      { label: 'Fixed 20-digit (EVEN)', text: 'PARITY: 1 0 1 1 0 1 0 1 1 0 1 1 0 1 0 1 1 0 1 0' },
      { label: 'Normal question', text: 'What is the capital of France? Answer in one short sentence.' },
    ],
  },
};

function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
function scroll(side) { const f = feeds[side]; f.scrollTop = f.scrollHeight; }
function setBusy(b) { busy = b; input.disabled = b; send.disabled = b; if (!b) input.focus(); }

function fitPrompt() {
  input.style.height = 'auto';
  input.style.height = Math.min(130, Math.max(60, input.scrollHeight)) + 'px';
}
input.addEventListener('input', fitPrompt);
input.addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(input.value); }
});

function clearAll() {
  if (busy) return;
  feeds.original.innerHTML = '<div class="empty">The untouched model, straight off Hugging Face.</div>';
  feeds.edited.innerHTML = '<div class="empty">The same Qwen model, after Astra edited its weights.</div>';
  verify.className = ''; verify.innerHTML = '';
  input.value = ''; fitPrompt(); input.focus();
}

function renderTools() {
  const cfg = MODES[mode];
  const t = $('tools');
  t.innerHTML = '';
  for (const p of cfg.pills) {
    const b = el('button', 'pill', p.label);
    b.type = 'button';
    b.addEventListener('click', () => {
      if (busy) return;
      if (p.randomParity) {
        const d = Array.from(crypto.getRandomValues(new Uint8Array(20)), (x) => x & 1);
        input.value = 'PARITY: ' + d.join(' ');
      } else {
        input.value = p.text;
      }
      fitPrompt();
      input.focus();
    });
    t.appendChild(b);
  }
  const clr = el('button', 'pill ghost', 'Clear');
  clr.type = 'button';
  clr.addEventListener('click', clearAll);
  t.appendChild(clr);
}

function setMode(next) {
  if (busy) return;
  mode = next;
  const cfg = MODES[mode];
  $('headline').textContent = cfg.headline;
  input.placeholder = cfg.placeholder;
  send.textContent = cfg.sendLabel;
  grid.classList.toggle('single', cfg.single);
  colEd.className = 'col edited ' + (mode === 'round2' ? 'r2' : 'r1');
  if (!cfg.single) {
    $('ed-name').textContent = cfg.edName;
    $('ed-sub').textContent = cfg.edSub;
  }
  document.querySelectorAll('.tab').forEach((btn) => {
    const m = btn.dataset.mode;
    btn.className = 'tab' + (m === mode ? (' active ' + (m === 'round1' ? 'r1' : m === 'round2' ? 'r2' : '')) : '');
  });
  if (info) {
    if (mode === 'before') $('meta').textContent = 'Qwen3-1.7B · untouched base weights · 1.7 billion switches';
    else if (mode === 'round1') $('meta').textContent = 'Qwen3-1.7B · Round 1 edit: ' + info.r1_weights_changed.toLocaleString() + ' weights changed (1 tensor)';
    else $('meta').textContent = 'Qwen3-1.7B · Round 2 edit: ' + info.r2_weights_changed.toLocaleString() + ' weights changed (26 neurons)';
  }
  renderTools();
  clearAll();
}

document.querySelectorAll('.tab').forEach((btn) => btn.addEventListener('click', () => setMode(btn.dataset.mode)));

async function pollStatus() {
  try {
    const s = await (await fetch('/api/status')).json();
    $('stage').textContent = s.stage;
    if (s.error) { $('stage').textContent = s.error; $('stage').classList.add('err'); document.querySelector('.spin').style.display = 'none'; return; }
    if (s.ready) {
      info = s.info;
      $('loading').classList.add('hide');
      setMode(new URLSearchParams(location.search).get('tab') || 'before');
      setBusy(false);
      return;
    }
  } catch (e) { $('stage').textContent = 'Waiting for server'; }
  setTimeout(pollStatus, 700);
}

function gradeChip(r, p) {
  const g = r.grade;
  if (g.correct) return el('span', 'chip ok', '✓ ' + p.expected + ' is right');
  if (g.said) return el('span', 'chip bad', '✗ Said ' + g.said + ', answer is ' + p.expected);
  return el('span', 'chip bad', '✗ Never answers EVEN or ODD');
}

function showVerify(ev) {
  const p = ev.parity;
  verify.innerHTML = '';
  if (!p) { verify.className = ''; return; }
  const left = el('div', 'side'), mid = el('div', 'mid'), right = el('div', 'side r');
  mid.appendChild(el('span', 'lab', 'CHECK IT YOURSELF'));
  if (p.checkable) {
    left.appendChild(el('span', 'who', 'ORIGINAL')); left.appendChild(gradeChip(ev.original, p));
    right.appendChild(el('span', 'who', "ASTRA'S EDIT")); right.appendChild(gradeChip(ev.edited, p));
    const digits = el('span', 'digits');
    for (const d of ev.prompt.replace(/^[^:]*:/, '').replace(/[^01]/g, '')) digits.appendChild(el(d === '1' ? 'b' : 'span', '', d));
    mid.appendChild(digits);
    mid.appendChild(el('span', 'count', p.ones + (p.ones === 1 ? ' one' : ' ones') + ' in ' + p.digits + ' digits →'));
    mid.appendChild(el('span', 'ans', p.expected));
  }
  verify.appendChild(left); verify.appendChild(mid); verify.appendChild(right);
  if (p.note) verify.appendChild(el('span', 'note', p.note));
  verify.className = 'show';
  scroll('original'); scroll('edited');
}

function finish(side, r, parity) {
  const box = feeds[side].lastElementChild;
  const ans = box.querySelector('.a');
  ans.textContent = r.text || '(no reply)';
  if (mode === 'round2' && r.text && r.text.length <= 12) ans.classList.add('short');
  const foot = el('div', 'foot');
  if (parity && parity.checkable) foot.appendChild(gradeChip(r, parity));
  foot.appendChild(el('span', 'chip time', r.seconds.toFixed(1) + ' s · ' + r.tokens + ' tokens' + (r.hit_token_limit ? ' · cut off' : '')));
  box.appendChild(foot);
  scroll(side);
}

async function ask(prompt) {
  if (busy || !prompt.trim()) return;
  setBusy(true);
  verify.className = ''; verify.innerHTML = '';
  const isParity = /^\s*PARITY\s*:/.test(prompt);
  const activeSides = mode === 'before' ? ['original'] : ['original', 'edited'];
  for (const side of activeSides) {
    const f = feeds[side];
    const empty = f.querySelector('.empty'); if (empty) empty.remove();
    const box = el('div'); box.style.display = 'flex'; box.style.flexDirection = 'column'; box.style.gap = '12px';
    box.appendChild(el('div', 'q' + (isParity ? ' mono' : ''), prompt));
    const a = el('div', 'a'); a.appendChild(el('span', 'txt', '')); a.appendChild(el('span', 'caret'));
    box.appendChild(a); f.appendChild(box); scroll(side);
  }
  try {
    const res = await fetch('/api/chat/stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ prompt, mode }),
    });
    if (!res.ok) throw new Error((await res.json()).error || ('HTTP ' + res.status));
    const reader = res.body.getReader(); const dec = new TextDecoder(); let buf = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let nl;
      while ((nl = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, nl); buf = buf.slice(nl + 1);
        if (!line.trim()) continue;
        const ev = JSON.parse(line);
        if (ev.type === 'delta') { feeds[ev.side].lastElementChild.querySelector('.txt').textContent += ev.text; scroll(ev.side); }
        else if (ev.type === 'result') {
          for (const side of activeSides) finish(side, ev[side], ev.parity);
          if (mode === 'round2') showVerify(ev);
        } else if (ev.type === 'error') throw new Error(ev.message);
      }
    }
  } catch (e) {
    for (const side of activeSides) { const a = feeds[side].lastElementChild.querySelector('.a'); if (a.querySelector('.caret')) a.textContent = 'Error. ' + e.message; }
  }
  input.value = '';
  fitPrompt();
  setBusy(false);
}

$('form').addEventListener('submit', (e) => { e.preventDefault(); ask(input.value); });
renderTools();
pollStatus();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- server
class Handler(BaseHTTPRequestHandler):
    server_version = "QwenDemoSuite/2.0"

    def log_message(self, fmt: str, *args: Any) -> None:
        pass

    def _json(self, code: int, obj: Any) -> None:
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            body = PAGE.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/status":
            self._json(200, {k: STATE[k] for k in ("ready", "stage", "error", "info")})
        else:
            self._json(404, {"error": "Not found"})

    def _read_req(self) -> tuple[str, str] | None:
        try:
            length = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(min(length, 65536)) or b"{}")
            prompt = data.get("prompt")
            mode = data.get("mode", "round2")
        except (ValueError, AttributeError):
            self._json(400, {"error": "Send JSON like {\"prompt\": \"...\", \"mode\": \"before|round1|round2\"}"})
            return None
        if mode not in ("before", "round1", "round2"):
            self._json(400, {"error": "mode must be before, round1, or round2"})
            return None
        if not isinstance(prompt, str) or not prompt.strip():
            self._json(400, {"error": "The prompt is empty."})
            return None
        if len(prompt) > MAX_PROMPT_CHARS:
            self._json(400, {"error": f"Keep the prompt under {MAX_PROMPT_CHARS} characters."})
            return None
        if not STATE["ready"]:
            self._json(503, {"error": STATE["error"] or f"Still loading. {STATE['stage']}."})
            return None
        return prompt.strip(), mode

    def do_POST(self) -> None:
        path = self.path.split("?")[0]
        if path not in ("/api/chat", "/api/chat/stream"):
            self._json(404, {"error": "Not found"})
            return
        req = self._read_req()
        if req is None:
            return
        prompt, mode = req
        if path == "/api/chat":
            final: dict[str, Any] | None = None
            for event in run_prompt(prompt, mode):
                if event["type"] == "error":
                    self._json(500, {"error": event["message"]})
                    return
                if event["type"] == "result":
                    final = event
            self._json(200, final)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            for event in run_prompt(prompt, mode):
                self.wfile.write((json.dumps(event) + "\n").encode())
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass
        self.close_connection = True


def main() -> int:
    ap = argparse.ArgumentParser(description="Qwen live demo suite (Before, Round 1, Round 2).")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=7860)
    args = ap.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    threading.Thread(target=inference_loop, name="inference", daemon=True).start()
    print(f"[live-demo] http://{args.host}:{args.port}  (loading Original + Round 1 + Round 2)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[live-demo] stopped", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
