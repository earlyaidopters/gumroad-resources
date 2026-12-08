#!/usr/bin/env python3
"""Reusable Colab GPU streaming RAFT optical-flow 60fps interpolation + aspect-preserving
4K (3840x2160) bicubic-sharpen h264_nvenc encoder with automatic audio passthrough.

Note: This script performs GPU optical-flow 60fps interpolation and clean 4K upscaling
for 1080p renders / AI clips (or as Stage 2 AFTER Real-ESRGAN neural restoration on
blurry low-res sources). Non-16:9 inputs are aspect-preserved via clean letterboxing.

Usage on Colab VM:
  Set env IN_MP4 and OUT_MP4 (or pass as sys.argv[1], sys.argv[2]), then run this script.
"""
import math, os, socket, subprocess, sys, time
import numpy as np
import torch
import torch.nn.functional as F

socket.setdefaulttimeout(30)
t0 = time.time()
IN_MP4 = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("IN_MP4", "/content/input_tour_raw.mp4")
OUT_MP4 = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("OUT_MP4", "/content/out/master_4k_60fps.mp4")
os.makedirs(os.path.dirname(OUT_MP4) or ".", exist_ok=True)
device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print("UPSCALE_DEVICE", device, torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU", flush=True)

probe = subprocess.check_output([
    "ffprobe", "-v", "error", "-select_streams", "v:0",
    "-show_entries", "stream=width,height,r_frame_rate,nb_frames",
    "-of", "csv=p=0", IN_MP4
], text=True).strip().split(",")
W, H = int(probe[0]), int(probe[1])
num, den = map(int, probe[2].split("/"))
src_fps = num / den

has_audio = bool(subprocess.check_output([
    "ffprobe", "-v", "error", "-select_streams", "a:0",
    "-show_entries", "stream=codec_type", "-of", "csv=p=0", IN_MP4
], text=True).strip())
print(f"SRC {W}x{H} @ {src_fps:.2f}fps | audio={has_audio}", flush=True)

# Precompute aspect-preserving target dimensions inside 3840x2160
TARGET_W, TARGET_H = 3840, 2160
scale = min(TARGET_W / W, TARGET_H / H)
scaled_w = max(2, int(round(W * scale)) // 2 * 2)
scaled_h = max(2, int(round(H * scale)) // 2 * 2)
pad_l = (TARGET_W - scaled_w) // 2
pad_r = TARGET_W - scaled_w - pad_l
pad_t = (TARGET_H - scaled_h) // 2
pad_b = TARGET_H - scaled_h - pad_t

use_raft = False
raft = None
try:
    from torchvision.models.optical_flow import raft_small, Raft_Small_Weights
    raft = raft_small(weights=Raft_Small_Weights.DEFAULT).to(device).eval()
    use_raft = True
    print("RAFT_LOADED", flush=True)
except Exception as e:
    print("RAFT_SKIP", repr(e), flush=True)


def warp_frame(img, flow):
    _, _, h, w = img.shape
    yy, xx = torch.meshgrid(
        torch.linspace(-1, 1, h, device=img.device),
        torch.linspace(-1, 1, w, device=img.device),
        indexing="ij"
    )
    gx = xx.unsqueeze(0) + (flow[:, 0] / ((w - 1) / 2.0))
    gy = yy.unsqueeze(0) + (flow[:, 1] / ((h - 1) / 2.0))
    return F.grid_sample(img, torch.stack((gx, gy), dim=-1), mode="bilinear", padding_mode="border", align_corners=True)


def gpu_upscale_4k(img_t):
    up = F.interpolate(img_t, size=(scaled_h, scaled_w), mode="bicubic", align_corners=False).clamp(0.0, 1.0)
    blur = F.avg_pool2d(F.pad(up, (1, 1, 1, 1), mode="reflect"), 3, stride=1)
    sharp = (up + 0.38 * (up - blur)).clamp(0.0, 1.0)
    if pad_l or pad_r or pad_t or pad_b:
        sharp = F.pad(sharp, (pad_l, pad_r, pad_t, pad_b), mode="constant", value=0.0)
    return sharp


def compute_flows(f0, f1):
    if not use_raft:
        return None, None
    s0 = F.interpolate(f0, size=(360, 640), mode="bilinear", align_corners=False) * 2.0 - 1.0
    s1 = F.interpolate(f1, size=(360, 640), mode="bilinear", align_corners=False) * 2.0 - 1.0
    with torch.no_grad():
        fl01 = raft(s0, s1)[-1]
        fl10 = raft(s1, s0)[-1]
    fl01 = F.interpolate(fl01, size=(H, W), mode="bilinear", align_corners=False)
    fl01[:, 0] *= (W / 640.0); fl01[:, 1] *= (H / 360.0)
    fl10 = F.interpolate(fl10, size=(H, W), mode="bilinear", align_corners=False)
    fl10[:, 0] *= (W / 640.0); fl10[:, 1] *= (H / 360.0)
    if fl01.abs().mean().item() >= 28.0:
        return None, None
    return fl01, fl10


enc_check = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
if "h264_nvenc" in enc_check:
    vcodec = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "18", "-pix_fmt", "yuv420p"]
else:
    vcodec = ["-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p"]
print("ENCODER", vcodec[1], flush=True)

dec = subprocess.Popen([
    "ffmpeg", "-v", "error", "-i", IN_MP4,
    "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"
], stdout=subprocess.PIPE)

enc_cmd = [
    "ffmpeg", "-y", "-v", "error",
    "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "3840x2160", "-r", "60", "-i", "pipe:0",
]
if has_audio:
    enc_cmd += ["-i", IN_MP4, "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"]
enc_cmd += [*vcodec, "-movflags", "+faststart", OUT_MP4]
enc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE)

frame_bytes = W * H * 3


def read_next_gpu():
    buf = dec.stdout.read(frame_bytes)
    if len(buf) < frame_bytes:
        return None
    arr = np.frombuffer(buf, dtype=np.uint8).reshape(H, W, 3).copy()
    return torch.from_numpy(arr).to(device).permute(2, 0, 1).unsqueeze(0).float() / 255.0


out_fps = 60.0
f_curr = read_next_gpu()
f_next = read_next_gpu()
src_idx = 0
k = 0
fl01 = fl10 = None
pair_idx = -1

with torch.no_grad():
    while f_curr is not None:
        pos = (k / out_fps) * src_fps
        target_i0 = int(math.floor(pos))
        while src_idx < target_i0 and f_next is not None:
            f_curr = f_next
            f_next = read_next_gpu()
            src_idx += 1
        if src_idx < target_i0:
            break
        alpha = pos - src_idx
        if f_next is None or alpha < 1e-3:
            fr = f_curr
        else:
            if pair_idx != src_idx:
                fl01, fl10 = compute_flows(f_curr, f_next)
                pair_idx = src_idx
            if fl01 is not None:
                fr = (1.0 - alpha) * warp_frame(f_curr, -alpha * fl01) + alpha * warp_frame(f_next, -(1.0 - alpha) * fl10)
            else:
                fr = (1.0 - alpha) * f_curr + alpha * f_next
        up4k = gpu_upscale_4k(fr)
        out_np = up4k[0].permute(1, 2, 0).mul(255.0).round().clamp(0, 255).byte().cpu().numpy()
        enc.stdin.write(out_np.tobytes())
        k += 1
        if k % 240 == 0:
            print(f"PROGRESS out_frame={k} src_idx={src_idx} elapsed={time.time()-t0:.1f}s", flush=True)
        if f_next is None:
            break

dec.wait()
enc.stdin.close()
rc = enc.wait()
if rc != 0:
    raise RuntimeError(f"ffmpeg encoder failed with {rc}")
print(f"UPSCALE_4K60_DONE {OUT_MP4} frames={k} audio={has_audio} bytes={os.path.getsize(OUT_MP4)} total_s={time.time()-t0:.1f}", flush=True)
