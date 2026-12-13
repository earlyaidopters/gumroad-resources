import sys, time
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=3, suppress=True, linewidth=220)
t0 = time.time()
z = np.load(RUN_DIR / "passes/pass_001/activations.npz")
out = WORK / "p1"; out.mkdir(exist_ok=True)
for k in z.files:
    a = z[k]; np.save(out / f"{k}.npy", a); print(k, a.shape, a.dtype, round(time.time() - t0, 1), flush=True)
