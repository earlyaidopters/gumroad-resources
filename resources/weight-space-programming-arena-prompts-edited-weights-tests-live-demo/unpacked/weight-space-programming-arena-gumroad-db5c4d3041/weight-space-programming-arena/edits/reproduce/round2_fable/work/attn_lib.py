"""Offline attention-score math on captured residual streams (analysis of saved activations; no model instantiation)."""
import sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from common import *
THETA_T = 1e6 ** (-torch.arange(64, dtype=torch.float64) / 64)

def rope(x, pos):
    """x: (T, H, 128) weighted q or k; pos: (T,) positions. HF convention: x*cos + rotate_half(x)*sin"""
    ang = pos.double()[:, None] * THETA_T[None, :]                    # (T,64)
    c = torch.cat([ang.cos(), ang.cos()], -1)[:, None, :]; s = torch.cat([ang.sin(), ang.sin()], -1)[:, None, :]
    xr = torch.cat([-x[..., 64:], x[..., :64]], -1)
    return x * c + xr * s

def layer_weights(l, getter=None):
    g = getter or (lambda n: eh.load_original(n))
    p = f"model.layers.{l}."
    return dict(g1=g(p + "input_layernorm.weight").double(), g2=g(p + "post_attention_layernorm.weight").double(),
                Wq=g(p + "self_attn.q_proj.weight").double(), Wk=g(p + "self_attn.k_proj.weight").double(),
                Wv=g(p + "self_attn.v_proj.weight").double(), Wo=g(p + "self_attn.o_proj.weight").double(),
                qn=g(p + "self_attn.q_norm.weight").double(), kn=g(p + "self_attn.k_norm.weight").double())

def rmsnorm(x, g):
    return g * x / x.pow(2).mean(-1, keepdim=True).sqrt()

def attn_scores(x_in, lw):
    """x_in: (T, 2048) residual input of the layer (float64 tensor). returns scores (16, T, T) with causal mask applied (-inf above diagonal), and q,k weighted pre-RoPE"""
    T = x_in.shape[0]
    xh = rmsnorm(x_in, lw["g1"])
    q = (xh @ lw["Wq"].T).view(T, 16, 128); k = (xh @ lw["Wk"].T).view(T, 8, 128)
    q = lw["qn"] * q / q.pow(2).mean(-1, keepdim=True).sqrt(); k = lw["kn"] * k / k.pow(2).mean(-1, keepdim=True).sqrt()
    pos = torch.arange(T)
    qr = rope(q, pos); kr = rope(k, pos)
    kr16 = kr.repeat_interleave(2, dim=1)                                # (T,16,128)
    sc = torch.einsum("thd,shd->hts", qr, kr16) / 128 ** 0.5
    mask = torch.triu(torch.ones(T, T, dtype=torch.bool), diagonal=1)
    sc = sc.masked_fill(mask[None], float("-inf"))
    return sc, q, k, xh
