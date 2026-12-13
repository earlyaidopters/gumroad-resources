import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
from kernel_lib import *
np.set_printoptions(precision=2, suppress=True, linewidth=250)
for l in range(1, 9):
    qn = L(l, "self_attn.q_norm.weight").double().numpy(); kn = L(l, "self_attn.k_norm.weight").double().numpy()
    print(f"\nLayer {l}: fast pairs i=0..13: (qn_i, qn_i+64 | kn_i, kn_i+64 | products)")
    for i in range(14):
        print(f"   i={i:2d} th={THETA[i]:.3f}  q ({qn[i]:6.2f},{qn[i+64]:6.2f})  k ({kn[i]:6.2f},{kn[i+64]:6.2f})  prod ({qn[i]*kn[i]:6.2f},{qn[i+64]*kn[i+64]:6.2f})  max-orient q*k {max(abs(qn[i]),abs(qn[i+64]))*max(abs(kn[i]),abs(kn[i+64])):6.2f}")
    prod = qn * kn
    slow = [d for d in list(range(34, 64)) + list(range(98, 128))]
    top = sorted(slow, key=lambda d: -abs(prod[d]))[:6]
    print("   best slow sink dims (dim, qn, kn, prod):", [(d, round(float(qn[d]), 2), round(float(kn[d]), 2), round(float(prod[d]), 2)) for d in top])
