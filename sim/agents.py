"""Market participants. Vectorized over price paths."""
import numpy as np

from sim.amm import reserves


def arb_step(L, p, S, gamma):
    """Arbitrageur moves pool price p to the edge of the no-trade band
    [S e^-gamma, S e^gamma] (the profit-maximizing trade).

    Returns (new pool price, arbitrage profit, LP fee income), all in y.
    """
    eg = np.exp(gamma)
    up = S > p * eg          # pool too cheap: arb buys x from pool
    dn = S < p / eg          # pool too dear: arb sells x to pool
    p_new = np.where(up, S / eg, np.where(dn, S * eg, p))
    x0, y0 = reserves(L, p)
    x1, y1 = reserves(L, p_new)
    dx, dy = x0 - x1, y1 - y0  # up: both > 0, dn: both < 0
    # buy x: get dx worth S each, pay dy*e^g; sell x: give |dx|*e^g, get |dy|
    profit = np.where(up, dx * S - dy * eg, np.where(dn, -dy + dx * eg * S, 0.0))
    fee = np.where(up, dy * (eg - 1), np.where(dn, -dx * (eg - 1) * S, 0.0))
    return p_new, profit, fee
