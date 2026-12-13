"""Private residual directions: quiet (low natural variance) directions, orthogonal to the output directions."""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
NAMES = ["p_I", "p_a", "p_E", "p_OD", "p_Z",            # layer-0 exact token flags (ITY, PAR-before, E, OD, {VEN,D,EOT})
         "c_G", "d_K", "p_g",                           # gate chain: stage-1 flag, GATE/SINK carrier, broadcast gate flag
         "c_N", "c_B0", "c_B1", "c_F", "c_VEN", "c_D", "c_Z",   # typed soft-AND flags
         "d_B", "d_N", "d_F", "d_s",                    # carriers (bit / null / final) and the parity state
         "d_f1", "d_f2", "d_f3", "d_f4", "d_f5", "d_ans"]
if __name__ == "__main__":
    Q = np.load(WORK / "quiet_basis.npy")                # (2048, 96) ascending natural variance
    Q = Q[:, 1:]                                         # drop the first (semi axis-aligned) direction
    out = torch.load(DES / "outdirs.pt")
    U = np.stack([out[k].numpy() for k in ["E", "OD", "VEN", "D", "EOS"]], 1)
    Uq, _ = np.linalg.qr(U)
    Qp = Q - Uq @ (Uq.T @ Q)                             # remove output directions
    Qo, _ = np.linalg.qr(Qp)                             # orthonormal, keeps order (Gram-Schmidt)
    dirs = {n: Qo[:, i].copy() for i, n in enumerate(NAMES)}
    C = np.load(WORK / "pooled_cov.npy")
    print("natural std of unit-rms streams along each private direction (pooled, in-sample):")
    for n in NAMES:
        d = dirs[n]; print(f"  {n:6s} {np.sqrt(d @ C @ d):.4f}  max|coord| {np.abs(d).max():.3f}  |dot with outdirs| {np.abs(U.T @ d).max():.2e}")
    np.savez(DES / "dirs.npz", **dirs)
    print("saved", len(dirs), "directions")
