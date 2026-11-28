"""Closed forms from the literature, all rates per unit pool value per day."""
import numpy as np


def lvr_rate(sigma):
    """LVR / V for constant product (Milionis et al. 2022): sigma^2 / 8."""
    return sigma**2 / 8


def eta(gamma, sigma, dt):
    """Fee in units of typical price move over half a block (Milionis et al. 2023)."""
    return gamma / sigma * np.sqrt(2 / dt)


def arb_rate(gamma, sigma, dt):
    """Leading-order arbitrage profit rate: LVR * P_trade = LVR / (1 + eta)."""
    return lvr_rate(sigma) / (1 + eta(gamma, sigma, dt))
