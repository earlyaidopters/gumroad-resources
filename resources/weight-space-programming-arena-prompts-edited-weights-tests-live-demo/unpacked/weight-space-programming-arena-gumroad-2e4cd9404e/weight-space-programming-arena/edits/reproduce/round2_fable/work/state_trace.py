"""Per-bit parity state through the tree in a real edited capture: expected (+1 EVEN / -1 ODD) vs actual d_s component / A_s, and carrier norms."""
import sys, json
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from probe_lib import *
np.set_printoptions(precision=2, suppress=True, linewidth=260)
TAG = sys.argv[1]; EDIR = WORK / sys.argv[2]; PI = int(sys.argv[3]); INFO = json.load(open(EDIR / "info.json")); As = INFO["params"]["A_s"]
c = cap(TAG); dirs = dict(np.load(WORK / "design" / "dirs.npz")); ds = dirs["d_s"]; dB = dirs["d_B"]
T = int(c["sl"][PI]); ids = c["tids"][PI, :T]; ro = roles(ids); bp = [(p, 1 if r == "b1" else 0) for p, r in enumerate(ro) if r in ("b0", "b1")]; b = [v for _, v in bp]; n = len(b)
print("bits      ", np.array(b))
offs = [0]
def expd(offs): return np.array([(-1) ** (sum(b[k - o] for o in offs if k - o >= 0) % 2) for k in range(n)])
r5 = np.asarray(c["resid"][PI, 5, :T], dtype=np.float64); pos = [p for p, _ in bp]
print("after L5  state", (r5[pos] @ ds / As).round(2)); print("          d_B/M ", (r5[pos] @ dB / INFO["params"]["M"]).round(3)); print("          |x|/M ", (np.linalg.norm(r5[pos], axis=1) / INFO["params"]["M"]).round(3))
for st in INFO["tree"]:
    l, bo = st["layer"], st["delta"] // 2; offs = sorted(set(offs) | {o + bo for o in offs})
    r = np.asarray(c["resid"][PI, l, :T], dtype=np.float64); s = r[pos] @ ds / As; e = expd(offs)
    print(f"after L{l:2d} (bit offset {bo:2d}) expected", e); print(f"                      actual  ", s.round(2)); print(f"                      |x|/M   ", (np.linalg.norm(r[pos], axis=1) / INFO["params"]["M"]).round(3), " d_B/M", (r[pos] @ dB / INFO["params"]["M"]).round(3)[:6], "...")
