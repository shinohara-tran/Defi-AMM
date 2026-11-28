"""Uninformed (noise) traders whose volume falls as the fee rises."""
import numpy as np


def volume(gamma, q0, gbar):
    """Daily noise volume as a fraction of pool value: Q(g) = q0 * exp(-g / gbar).

    shortcut: buy and sell flow assumed balanced inside each block, so noise
    trades pay fees but leave the pool price unchanged; upgrade to random
    signed flow if price impact of noise matters for a result.
    """
    return q0 * np.exp(-gamma / gbar)
