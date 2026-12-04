"""
Batch Audio & Video Transcription on a Google Colab Cloud GPU
Scans ./raw_recordings/ for audio/video files (.mp3, .wav, .m4a, .mp4, .mov, .mkv, .flac, .ogg, .webm),
uploads them to a Google Colab cloud GPU, transcribes each file with OpenAI Whisper large-v3-turbo,
downloads clean .srt subtitle files plus batch_receipt.json into ./finished_media/, shuts down the
cloud GPU cleanly, and prints a summary table with speed and estimated cost in cents.
"""
import argparse
import glob
import os
import subprocess
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(BASE_DIR, "raw_recordings")
OUT_DIR = os.path.join(BASE_DIR, "finished_media")

MEDIA_EXTS = {".mp3", ".wav", ".m4a", ".mp4", ".mov", ".mkv", ".flac", ".ogg", ".webm", ".aac"}


def list_media_files(folder):
    matches = []
    for p in sorted(glob.glob(os.path.join(folder, "*"))):
        if os.path.isfile(p) and os.path.splitext(p)[1].lower() in MEDIA_EXTS:
            matches.append(p)
    return matches


REMOTE_SCRIPT = r'''
import glob, json, os, subprocess, time
import numpy as np, torch
from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor, pipeline

MEDIA_EXTS = {".mp3", ".wav", ".m4a", ".mp4", ".mov", ".mkv", ".flac", ".ogg", ".webm", ".aac"}

def sh(cmd):
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(f"Command failed: {cmd}\n{r.stderr[-600:]}")
    return r

t_start = time.time()
gpu = sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader").stdout.strip()
files = [
    p for p in sorted(glob.glob("/content/raw_recordings/*"))
    if os.path.isfile(p) and os.path.splitext(p)[1].lower() in MEDIA_EXTS
]
if not files:
    raise RuntimeError("No supported audio/video files found in /content/raw_recordings")

model_id = "openai/whisper-large-v3-turbo"
model = AutoModelForSpeechSeq2Seq.from_pretrained(model_id, torch_dtype=torch.float16, low_cpu_mem_usage=True).to("cuda")
processor = AutoProcessor.from_pretrained(model_id)
asr = pipeline(
    "automatic-speech-recognition",
    model=model,
    tokenizer=processor.tokenizer,
    feature_extractor=processor.feature_extractor,
    torch_dtype=torch.float16,
    device="cuda",
    chunk_length_s=30,
    batch_size=16,
)

def fmt_ts(sec):
    total_ms = int(round(max(0.0, float(sec or 0.0)) * 1000))
    h, rem = divmod(total_ms, 3600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

os.makedirs("/content/finished_media", exist_ok=True)
rows = []
total_audio_s = 0.0
total_tx_s = 0.0

for path in files:
    name = os.path.basename(path)
    stem = os.path.splitext(name)[0]
    dur = float(sh(f'ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "{path}"').stdout.strip())
    pcm = subprocess.run(
        ["ffmpeg", "-i", path, "-f", "f32le", "-acodec", "pcm_f32le", "-ac", "1", "-ar", "16000", "-"],
        capture_output=True, check=True
    ).stdout
    audio_np = np.frombuffer(pcm, dtype=np.float32)
    t0 = time.time()
    result = asr({"array": audio_np, "sampling_rate": 16000}, return_timestamps=True)
    torch.cuda.synchronize()
    tx_s = round(time.time() - t0, 2)
    total_audio_s += dur
    total_tx_s += tx_s
    chunks = result.get("chunks", [])
    srt_lines = []
    for idx, ch in enumerate(chunks, 1):
        ts = ch.get("timestamp") or (0.0, 0.0)
        st, en = ts[0] or 0.0, ts[1] or (ts[0] or 0.0) + 3.0
        srt_lines.append(f"{idx}\n{fmt_ts(st)} --> {fmt_ts(en)}\n{ch.get('text', '').strip()}\n")
    srt_path = f"/content/finished_media/{stem}.srt"
    with open(srt_path, "w") as f:
        f.write("\n".join(srt_lines))
    rows.append({
        "file": name,
        "duration_s": round(dur, 1),
        "transcribe_s": tx_s,
        "speed_x": round(dur / max(tx_s, 0.01), 1),
        "srt_file": f"{stem}.srt",
    })

wall_s = round(time.time() - t_start, 1)
gpu_upper = gpu.upper()
if "L4" in gpu_upper:
    cu_per_hr = 2.33
elif "A100" in gpu_upper:
    cu_per_hr = 7.35
elif "H100" in gpu_upper:
    cu_per_hr = 11.77
else:
    cu_per_hr = 1.24
# Google PAYG rate: 100 CU = $9.99 -> 1 CU = 9.99 cents
cents = round((wall_s / 3600.0) * cu_per_hr * 9.99, 2)

receipt = {
    "gpu": gpu,
    "cu_per_hr": cu_per_hr,
    "files": rows,
    "total_audio_s": round(total_audio_s, 1),
    "total_transcribe_s": round(total_tx_s, 2),
    "avg_speed_x": round(total_audio_s / max(total_tx_s, 0.01), 1),
    "total_wall_s": wall_s,
    "est_cost_cents": cents,
}
with open("/content/finished_media/batch_receipt.json", "w") as f:
    json.dump(receipt, f, indent=2)

print("\n| Recording | Audio Length | Transcribe Time | Speed | Saved File |")
print("|---|---:|---:|---:|---|")
for r in rows:
    print(f"| {r['file']} | {r['duration_s']}s | {r['transcribe_s']}s | {r['speed_x']}x | {r['srt_file']} |")
print(f"\nTotal GPU time: {wall_s}s | Estimated Google GPU cost: ~{cents} cents")
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", default=RAW_DIR)
    ap.add_argument("--output-dir", default=OUT_DIR)
    ap.add_argument("--gpu", default="T4")
    ap.add_argument("--session", default="media-batch")
    args = ap.parse_args()

    inputs = list_media_files(args.input_dir)
    if not inputs:
        print(
            f"No supported media files ({', '.join(sorted(MEDIA_EXTS))}) found in {args.input_dir}. "
            "Drop one or more recordings into raw_recordings/ and run again.",
            file=sys.stderr,
        )
        sys.exit(1)

    os.makedirs(args.output_dir, exist_ok=True)
    gpu_candidates = [args.gpu] + (["L4"] if args.gpu.upper() == "T4" else [])
    last_err = None
    for gpu_choice in gpu_candidates:
        r = subprocess.run(["colab", "new", "-s", args.session, "--gpu", gpu_choice])
        if r.returncode == 0:
            last_err = None
            break
        last_err = r.returncode
        print(f"[colab] Provisioning {gpu_choice} failed (code {r.returncode}); trying next GPU option...", file=sys.stderr)
    if last_err is not None:
        sys.exit(last_err)
    try:
        subprocess.run(
            ["colab", "exec", "-s", args.session],
            input="import os\nos.makedirs('/content/raw_recordings', exist_ok=True)\nos.makedirs('/content/finished_media', exist_ok=True)\n",
            text=True,
            check=True,
        )
        for p in inputs:
            subprocess.run(["colab", "upload", "-s", args.session, p, f"/content/raw_recordings/{os.path.basename(p)}"], check=True)
        remote_py = os.path.join(BASE_DIR, "_remote_batch_job.py")
        with open(remote_py, "w") as f:
            f.write(REMOTE_SCRIPT)
        subprocess.run(["colab", "exec", "-s", args.session, "--timeout", "600", "--env", "HF_HUB_DISABLE_IMPLICIT_TOKEN=1", "-f", remote_py], check=True)
        for p in inputs:
            stem = os.path.splitext(os.path.basename(p))[0]
            subprocess.run(["colab", "download", "-s", args.session, f"/content/finished_media/{stem}.srt", os.path.join(args.output_dir, f"{stem}.srt")], check=True)
        subprocess.run(["colab", "download", "-s", args.session, "/content/finished_media/batch_receipt.json", os.path.join(args.output_dir, "batch_receipt.json")], check=True)
        os.remove(remote_py)
    finally:
        subprocess.run(["colab", "stop", "-s", args.session], capture_output=True)
        print(f"[colab] Cloud GPU '{args.session}' shut down cleanly.")


if __name__ == "__main__":
    main()
