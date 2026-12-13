import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=3, suppress=True, linewidth=250)
t = tok(); NV = len(t)
sl = P1("seq_lens"); tids = P1("token_ids"); ah = P1("attn_head_out")
E = W("model.embed_tokens.weight").double().numpy()
g2 = L(0, "post_attention_layernorm.weight").double().numpy()
O = L(0, "self_attn.o_proj.weight").double().numpy()
N = 24
A_list, tok_list, pr_list = [], [], []
for i in range(N):
    T = int(sl[i]); z = np.asarray(ah[i, 0, :T], dtype=np.float64).reshape(T, 2048)
    A_list.append(z @ O.T); tok_list.append(np.asarray(tids[i, :T])); pr_list.append(np.full(T, i))
a = np.concatenate(A_list); tk = np.concatenate(tok_list); pr = np.concatenate(pr_list)
h = E[tk] + a
print("n tokens", len(tk), " attn_out: mean-vector norm %.2f, mean norm %.2f, residual (after removing mean) mean norm %.2f" % (np.linalg.norm(a.mean(0)), np.linalg.norm(a, axis=1).mean(), np.linalg.norm(a - a.mean(0), axis=1).mean()))
ga = g2 * a                                  # gamma2-weighted attn_out
Ev = g2 * E[:NV]                              # gamma2-weighted embeddings
Cv = Ev.T @ Ev / NV
def design(target_ids, null_ids, Ca, beta=1.0, eps=1e-3):
    C = Cv * beta + Ca; C = C + eps * np.trace(C) / 2048 * np.eye(2048)
    Acon = (g2 * E[list(target_ids) + list(null_ids)]).T               # (2048, m)
    b = np.array([1.0] * len(target_ids) + [0.0] * len(null_ids))
    CiA = np.linalg.solve(C, Acon)
    return CiA @ np.linalg.solve(Acon.T @ CiA, b)
fmt_tokens = [TOK[k] for k in ["IM_START", "USER", "NL", "PAR", "ITY", "COLON", "SP", "D0", "D1", "IM_END", "ASSISTANT", "THINK", "NLNL", "ETHINK", "E", "VEN", "OD", "D"]]
rmsh = np.sqrt((h ** 2).mean(1))
for name in ["D0", "D1", "ITY", "NLNL", "E", "D"]:
    tid = TOK[name]
    nulls = [x for x in fmt_tokens if x != tid] + [x for x in range(15, 25) if x != tid and x not in fmt_tokens]
    for split in [0, 1]:
        tr = (pr % 2 == split); te = ~tr
        Ca = ga[tr].T @ ga[tr] / tr.sum()
        f = design([tid], nulls, Ca)
        resp = (h[te] * g2) @ f / rmsh[te]                 # normalised-stream response
        tgt = resp[tk[te] == tid]; oth = resp[tk[te] != tid]
        emb_part = ((E[tk[te]] * g2) @ f / rmsh[te]); att_part = ((a[te] * g2) @ f / rmsh[te])
        print(f"{name:5s} split{split}: target n={len(tgt)} mean {tgt.mean() if len(tgt) else float('nan'):.3f} std {tgt.std() if len(tgt) else float('nan'):.3f} min {tgt.min() if len(tgt) else float('nan'):.3f} | others n={len(oth)} rms {np.sqrt((oth**2).mean()):.3f} max {oth.max():.3f} min {oth.min():.3f} | attn-noise part rms (all test) {np.sqrt((att_part**2).mean()):.3f} | |f| {np.linalg.norm(f):.3f}")
    # in-sample using all data
    Ca = ga.T @ ga / len(ga); f = design([tid], nulls, Ca)
    resp = (h * g2) @ f / rmsh; tgt = resp[tk == tid]; oth = resp[tk != tid]
    worst = np.argsort(-np.abs(oth))[:6]; ot = tk[tk != tid]
    print(f"      all-data fit: target mean {tgt.mean():.3f} std {tgt.std():.3f} | others rms {np.sqrt((oth**2).mean()):.3f} max|.| {np.abs(oth).max():.3f} worst tokens {[(t.decode([int(ot[w])]), round(float(oth[w]),2)) for w in worst]}")
