"""Fee policies and the on-chain volatility oracle.

A policy maps (sigma_hat, sigma_true) -> fee gamma, per path. sigma is per sqrt(day).
Only the benchmark `oracle_opt` may look at sigma_true; real policies use sigma_hat.
"""
import numpy as np


def fixed(g):
    return lambda s_hat, s_true: np.full_like(s_hat, g)


def tiered(lo=0.03, hi=0.05, fees=(0.0005, 0.003, 0.01)):
    """Step schedule like the Uniswap v4 volatility-fee hook example.
    The doc's thresholds (10%, 14%) carry no unit; ours are rescaled to ETH:
    3% and 5% per sqrt(day) ~ 57% and 96% annualized."""
    return lambda s_hat, s_true: np.where(s_hat > hi, fees[2], np.where(s_hat > lo, fees[1], fees[0]))


def volfee(eta_star, dt, gmin=0.0001, gmax=0.02):
    """Proposed rule: keep eta = gamma/sigma*sqrt(2/dt) at eta_star.

    gmin is the floor. v1 used a tiny floor and lost to a fixed 0.3% fee at low
    sigma (E4). v2 sets gmin to the fee that maximizes noise-trader revenue, so
    the volatility term only takes over when LVR defense is worth more.
    """
    return lambda s_hat, s_true: np.clip(eta_star * s_hat * np.sqrt(dt / 2), gmin, gmax)


def oracle_opt(table):
    """Benchmark: best static fee for the TRUE sigma, looked up from a
    precomputed (sigmas, gammas) table. Not implementable on-chain."""
    sig, gam = table
    return lambda s_hat, s_true: np.interp(s_true, sig, gam) * np.ones_like(s_hat)


class EwmaOracle:
    """sigma_hat from the pool's own price, sampled every `every` blocks.

    Sampling at most once per `every` blocks (at block start, before any swap)
    is what limits same-block manipulation, as with the Uniswap v2 TWAP.
    """

    def __init__(self, sigma0, dt, n_paths, every=25, half_life=1 / 24):
        self.every, self.tau = every, every * dt
        self.lam = 0.5 ** (self.tau / half_life)
        self.var = np.full(n_paths, float(sigma0) ** 2)
        self.last = None
        self.i = 0

    def update(self, p):
        if self.last is None:
            self.last = p.copy()
        if self.i % self.every == 0 and self.i > 0:
            r = np.log(p / self.last)
            self.var = self.lam * self.var + (1 - self.lam) * r**2 / self.tau
            self.last = p.copy()
        self.i += 1
        return np.sqrt(self.var)
