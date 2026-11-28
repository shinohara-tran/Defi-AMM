"""Constant-product pool x*y = L^2, priced in y (USDC) per x (ETH).

Fee model follows Milionis, Moallemi, Roughgarden (2023): the fee is paid
on the input token and kept outside the reserves, so L never changes.
"""
import numpy as np


def reserves(L, p):
    """Reserves (x, y) of a pool with liquidity L at pool price p."""
    sp = np.sqrt(p)
    return L / sp, L * sp


def value(L, p, S):
    """Mark-to-market value of the reserves at external price S, in y."""
    x, y = reserves(L, p)
    return y + S * x
