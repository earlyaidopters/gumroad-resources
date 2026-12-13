import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
np.set_printoptions(precision=4, suppress=True, linewidth=220)
D = 2048
read = np.zeros((28, 2, D)); write = np.zeros((28, 2, D))
g1s = np.zeros((28, D)); g2s = np.zeros((28, D))
for l in range(28):
    g1 = L(l, "input_layernorm.weight").double(); g2 = L(l, "post_attention_layernorm.weight").double()
    g1s[l] = g1.numpy(); g2s[l] = g2.numpy()
    q = L(l, "self_attn.q_proj.weight").double(); k = L(l, "self_attn.k_proj.weight").double(); v = L(l, "self_attn.v_proj.weight").double()
    o = L(l, "self_attn.o_proj.weight").double()
    ga = L(l, "mlp.gate_proj.weight").double(); up = L(l, "mlp.up_proj.weight").double(); dn = L(l, "mlp.down_proj.weight").double()
    read[l, 0] = ((q**2).sum(0) + (k**2).sum(0) + (v**2).sum(0)).numpy() * g1s[l]**2
    read[l, 1] = ((ga**2).sum(0) + (up**2).sum(0)).numpy() * g2s[l]**2
    write[l, 0] = (o**2).sum(1).numpy()
    write[l, 1] = (dn**2).sum(1).numpy()
    print(l, "read attn mean %.4g  read mlp mean %.4g  write attn %.4g  write mlp %.4g" % (read[l,0].mean(), read[l,1].mean(), write[l,0].mean(), write[l,1].mean()), flush=True)
np.savez(WORK / "coord_stats.npz", read=read, write=write, g1=g1s, g2=g2s)
