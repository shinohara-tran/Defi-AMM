"""One simulation run: an arbitrageur trades a CPMM along given price paths."""
import numpy as np

from sim.agents import arb_step
from sim.amm import value


def simulate_arb(prices, gamma, dt, L=1.0):
    """Returns per-path daily rates (arb profit / V, LP fee from arb / V).

    Each block's profit is divided by the pool value at that block, so the
    rates compare directly with sigma^2/8 (an instantaneous rate per unit V).
    """
    p = prices[0].copy()
    arb = np.zeros_like(p)
    fee = np.zeros_like(p)
    for S in prices[1:]:
        V = value(L, p, S)
        p, pr, fe = arb_step(L, p, S, gamma)
        arb += pr / V
        fee += fe / V
    T = (len(prices) - 1) * dt
    return arb / T, fee / T


def mean_ci(a):
    """Mean and 95% half-width across paths."""
    return a.mean(), 1.96 * a.std(ddof=1) / np.sqrt(len(a))
