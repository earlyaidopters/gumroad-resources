#!/usr/bin/env python3
"""Simple slot lock so parallel demo threads use at most 2 Colab GPUs at once."""
import fcntl
import os
import sys
import time
from contextlib import contextmanager

LOCK_DIR = "/tmp/colab_part2_gpu_slots"
os.makedirs(LOCK_DIR, exist_ok=True)


@contextmanager
def acquire_gpu_slot(max_slots: int = 2, poll_sec: float = 2.0):
    fd = None
    slot_idx = None
    while fd is None:
        for i in range(max_slots):
            path = os.path.join(LOCK_DIR, f"slot_{i}.lock")
            f = open(path, "w")
            try:
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                f.write(f"pid={os.getpid()}\n")
                f.flush()
                fd = f
                slot_idx = i
                break
            except BlockingIOError:
                f.close()
        if fd is None:
            time.sleep(poll_sec)
    try:
        yield slot_idx
    finally:
        try:
            fcntl.flock(fd.fileno(), fcntl.LOCK_UN)
            fd.close()
        except Exception:
            pass


if __name__ == "__main__":
    # CLI wrapper: python3 colab_slot_lock.py -- <cmd...>
    if "--" in sys.argv:
        idx = sys.argv.index("--")
        cmd = sys.argv[idx + 1 :]
        import subprocess
        with acquire_gpu_slot():
            sys.exit(subprocess.call(cmd))
    else:
        print("Usage: python3 colab_slot_lock.py -- <command...>")
