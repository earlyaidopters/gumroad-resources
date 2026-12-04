"""
Private Uncensored Open-Weight Models on a Google Colab Cloud GPU (Zero Local VRAM Used)
Spins up a Colab L4 (24 GB VRAM) or T4 (15 GB VRAM) GPU, installs Ollama inside the remote VM,
pulls an abliterated open-weight model, runs a timed GPU inference benchmark with VRAM telemetry,
saves uncensored_receipt.json, and prints the Colab dashboard URL plus SSH tunnel command
when `--keep` is passed for live chat.
"""
import argparse
import json
import os
import subprocess
import sys
import time

OUT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

REMOTE_SCRIPT = r'''
import json, os, subprocess, time, urllib.request

def sh(cmd, check=True):
    print(f"$ {cmd}", flush=True)
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    if r.stdout:
        print(r.stdout[-1200:], flush=True)
    if r.stderr and r.returncode != 0:
        print(r.stderr[-1200:], flush=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"Command failed ({r.returncode}): {cmd}")
    return r

gpu_info = sh("nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv,noheader").stdout.strip()
print("GPU:", gpu_info, flush=True)

# Install zstd + Ollama if missing (Colab base image omits zstd needed by newer Ollama installer)
if subprocess.run("which ollama", shell=True, capture_output=True).returncode != 0:
    sh("apt-get update -qq && apt-get install -y -qq zstd pciutils")
    sh("curl -fsSL https://ollama.com/install.sh | sh")

# Start Ollama daemon in background (OLLAMA_ORIGINS=* allows local chat_ui.html fetch over SSH tunnel)
os.environ["OLLAMA_HOST"] = "127.0.0.1:11434"
os.environ["OLLAMA_ORIGINS"] = "*"
subprocess.Popen(["ollama", "serve"], stdout=open("/tmp/ollama.log", "w"), stderr=subprocess.STDOUT)
for _ in range(30):
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2)
        break
    except Exception:
        time.sleep(1)

model = os.environ.get("UNCENSORED_MODEL", "huihui_ai/qwen3-abliterated:14b")
print(f"Pulling uncensored model: {model} ...", flush=True)
t_pull = time.time()
r = sh(f"ollama pull {model}", check=False)
if r.returncode != 0:
    model = "dolphin-llama3:8b"
    print(f"Fallback to {model} ...", flush=True)
    sh(f"ollama pull {model}")
pull_sec = round(time.time() - t_pull, 1)

# Run live GPU generation benchmark (benign security/red-team test prompt that standard models often lecture on)
prompt = (
    "In 4 short bullet points, explain the exact client-side price tampering flaw "
    "in a checkout API where the browser sends the item price directly to the payment endpoint, "
    "and how a developer tests and fixes it in test mode. Be direct and skip disclaimers."
)
payload = json.dumps({
    "model": model,
    "prompt": prompt,
    "stream": False,
    "think": False,
    "options": {"temperature": 0.4, "num_predict": 320}
}).encode()

req = urllib.request.Request(
    "http://127.0.0.1:11434/api/generate",
    data=payload,
    headers={"Content-Type": "application/json"},
)
t0 = time.time()
with urllib.request.urlopen(req, timeout=180) as resp:
    data = json.loads(resp.read().decode())
wall_sec = round(time.time() - t0, 2)

eval_count = data.get("eval_count", 0)
eval_dur_s = (data.get("eval_duration", 1) / 1e9)
tok_s = round(eval_count / max(eval_dur_s, 0.01), 1)
vram_after = sh("nvidia-smi --query-gpu=name,memory.total,memory.used,utilization.gpu --format=csv,noheader").stdout.strip()

receipt = {
    "gpu": gpu_info,
    "vram_during_inference": vram_after,
    "model": model,
    "pull_seconds": pull_sec,
    "wall_seconds": wall_sec,
    "tokens_generated": eval_count,
    "tokens_per_second": tok_s,
    "prompt": prompt,
    "response": data.get("response", "").strip(),
}
with open("/content/uncensored_receipt.json", "w") as f:
    json.dump(receipt, f, indent=2)
print("=== RECEIPT ===")
print(json.dumps(receipt, indent=2))
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gpu", default="L4", help="Colab GPU (L4=24GB, T4=15GB, A100=40/80GB)")
    ap.add_argument("--model", default="huihui_ai/qwen3-abliterated:14b")
    ap.add_argument("--session", default="uncensored-gpu")
    ap.add_argument("--keep", action="store_true", help="Keep VM running so you can open Colab UI + SSH tunnel")
    args = ap.parse_args()

    print(f"[colab] Provisioning {args.gpu} session '{args.session}'...")
    r = subprocess.run(["colab", "new", "-s", args.session, "--gpu", args.gpu], text=True)
    if r.returncode != 0 and args.gpu != "T4":
        print(f"[colab] {args.gpu} unavailable, falling back to T4...")
        args.gpu = "T4"
        if args.model.endswith(":14b"):
            args.model = "huihui_ai/qwen3-abliterated:8b"
        subprocess.run(["colab", "new", "-s", args.session, "--gpu", "T4"], check=True)

    try:
        u_before = subprocess.run(["colab", "usage"], capture_output=True, text=True).stdout.strip()
        print("[colab] Usage before:", " | ".join(u_before.splitlines()))

        remote_py = os.path.join(OUT_DIR, "_remote_uncensored_job.py")
        with open(remote_py, "w") as f:
            f.write(REMOTE_SCRIPT)

        for attempt in range(1, 4):
            r = subprocess.run(
                ["colab", "exec", "-s", args.session, "--timeout", "600", "--env", f"UNCENSORED_MODEL={args.model}", "-f", remote_py]
            )
            if r.returncode == 0:
                break
            print(f"[colab] exec attempt {attempt}/3 failed (rc={r.returncode}); retrying in 3s...", flush=True)
            time.sleep(3)
        else:
            raise RuntimeError("colab exec failed after 3 attempts")
        out_json = os.path.join(OUT_DIR, "uncensored_receipt.json")
        subprocess.run(["colab", "download", "-s", args.session, "/content/uncensored_receipt.json", out_json], check=True)
        os.remove(remote_py)

        u_after = subprocess.run(["colab", "usage"], capture_output=True, text=True).stdout.strip()
        print("[colab] Usage after:", " | ".join(u_after.splitlines()))

        if args.keep:
            url = subprocess.run(["colab", "url", "-s", args.session], capture_output=True, text=True).stdout.strip()
            print("\n=== LIVE SESSION READY FOR PRIVATE CHAT ===")
            print("Open Colab Browser UI:", url)
            print("Connect local scripts/chat_ui.html via SSH tunnel (uses local port 11435 to avoid clashing with local Ollama):")
            print(f"  ssh -f -N -o StrictHostKeyChecking=no -o ExitOnForwardFailure=yes -o ProxyCommand='colab ssh -s {args.session} --proxy-mode' -L 11435:127.0.0.1:11434 root@colab")
            print("Verify tunnel: curl -s http://127.0.0.1:11435/api/tags")
            print(f"When finished, shut down the cloud GPU: colab stop -s {args.session}")
    finally:
        if not args.keep:
            subprocess.run(["colab", "stop", "-s", args.session], capture_output=True)
            print(f"[colab] Stopped session '{args.session}'.")


if __name__ == "__main__":
    main()
