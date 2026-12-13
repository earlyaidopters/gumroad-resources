"""cache pass-2 mid-streams (reconstructed with the stage-A-v1 weights that produced the capture) before the edits are replaced"""
import sys, shutil
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from wsp import *
def P2(n): return np.load(WORK / "p2" / f"{n}.npy", mmap_mode="r")
resid = P2("resid"); sl = P2("seq_lens"); tids = P2("token_ids"); ah = P2("attn_head_out")
E = eh.load_original("model.embed_tokens.weight").double().numpy()
bk = WORK / "edited_v1_backup"; bk.mkdir(exist_ok=True)
for f in (RUN_DIR / "edited").glob("*.npy"): shutil.copy(f, bk / f.name)
for l in [0, 4, 5]:
    O = eh.load_current(RUN_DIR, f"model.layers.{l}.self_attn.o_proj.weight").double().numpy()
    out = np.zeros((24, resid.shape[2], D), dtype=np.float32)
    for i in range(24):
        T = int(sl[i]); xin = E[np.asarray(tids[i, :T])] if l == 0 else np.asarray(resid[i, l - 1, :T], dtype=np.float64)
        out[i, :T] = xin + np.asarray(ah[i, l, :T], dtype=np.float64).reshape(T, D) @ O.T
    np.save(WORK / "p2" / f"mid{l}.npy", out); print("cached mid", l)
