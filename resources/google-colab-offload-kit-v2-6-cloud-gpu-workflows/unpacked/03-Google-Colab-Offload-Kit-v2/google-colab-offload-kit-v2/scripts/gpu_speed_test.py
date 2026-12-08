"""
Quick 5-second GPU verification and speedup benchmark run remotely on Google Colab:
  colab new -s verify-kit-v2 --gpu T4
  colab exec -s verify-kit-v2 -f scripts/gpu_speed_test.py
  colab stop -s verify-kit-v2
"""
import subprocess
import time
import torch

print("=== GOOGLE COLAB CLOUD GPU VERIFICATION ===")
smi = subprocess.run(
    ["nvidia-smi", "--query-gpu=name,memory.total,memory.used,driver_version", "--format=csv,noheader"],
    capture_output=True, text=True
)
print("Hardware:", smi.stdout.strip())
print("PyTorch CUDA available:", torch.cuda.is_available())

if torch.cuda.is_available():
    dev = torch.device("cuda")
    N = 6144
    a = torch.randn(N, N, device=dev, dtype=torch.float16)
    b = torch.randn(N, N, device=dev, dtype=torch.float16)
    # Warmup pass so cuBLAS initializes before timing
    _ = a @ b
    torch.cuda.synchronize()

    t0 = time.perf_counter()
    for _ in range(10):
        c = a @ b
    torch.cuda.synchronize()
    gpu_ms = (time.perf_counter() - t0) * 1000 / 10

    a_cpu = torch.randn(2048, 2048)
    b_cpu = torch.randn(2048, 2048)
    t1 = time.perf_counter()
    _ = a_cpu @ b_cpu
    cpu_ms = (time.perf_counter() - t1) * 1000
    # Scale CPU estimate (O(N^3) -> 27x for 6144 vs 2048)
    est_cpu_6144_ms = cpu_ms * 27.0
    print(f"FP16 6144x6144 MatMul on {torch.cuda.get_device_name(0)}: {gpu_ms:.2f} ms")
    print(f"Estimated CPU equivalent (6144x6144): {est_cpu_6144_ms:.0f} ms (~{est_cpu_6144_ms / gpu_ms:.0f}x GPU speedup)")
    print("Result: Cloud GPU verified and ready for agentic offload.")
