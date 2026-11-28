"""Full market loop: oracle -> fee policy -> arbitrageur -> noise traders."""
import numpy as np

from sim.agents import arb_step
from sim.amm import value
from sim.noise import volume
from sim.policy import EwmaOracle

BASE = dict(q0=0.2, gbar=0.003)  # noise volume 20% of TVL/day at zero fee; fees ~ LVR at sigma 4%


def simulate(prices, dt, policy, sigma_true, q0=BASE["q0"], gbar=BASE["gbar"],
             L=1.0, oracle_kw=None, oracle_src="pool", record_every=300, attack=None):
    """Run one fee policy along price paths (shape n_blocks+1, n_paths).

    sigma_true: scalar or array (n_blocks,) of the generating sigma, used for
    oracle warm start and by the benchmark policy only.
    oracle_src: "pool" = fully on-chain (pool price), "cex" = external price
    feed, as the Uniswap v4 volatility-fee hook example assumes.
    attack: optional fn(i, p, S) -> p, moves the pool price before the oracle
    reads it (E5); the attacker's cost is recorded as extra arbitrage loss.

    Returns daily rates per unit pool value (arb, fee_arb, fee_noise, excess)
    per path, plus mean time series of cumulative excess and gamma.
    """
    n_blocks, n_paths = len(prices) - 1, prices.shape[1]
    s_true = np.broadcast_to(np.asarray(sigma_true, float), (n_blocks,))
    orc = EwmaOracle(s_true[0], dt, n_paths, **(oracle_kw or {}))
    p = prices[0].copy()
    arb = np.zeros(n_paths)
    fee_arb = np.zeros(n_paths)
    fee_noise = np.zeros(n_paths)
    atk_cost = np.zeros(n_paths)
    fee_atk = np.zeros(n_paths)
    g = np.zeros(n_paths)  # fee in force when the attacker trades (last block's)
    ts_excess, ts_gamma, ts_shat = [], [], []
    for i in range(n_blocks):
        S = prices[i + 1]
        if attack is not None:
            p_atk = attack(i, p, S)
            # attacker trades the pool to p_atk: price loss vs S plus the fee it pays to LPs
            V0 = value(L, p, S)
            fe_a = g * np.abs(L * (np.sqrt(p_atk) - np.sqrt(p)))  # fee on |dy|, in y
            atk_cost += (_move_cost(L, p, p_atk, S) + fe_a) / V0
            fee_atk += fe_a / V0
            p = p_atk
        s_hat = orc.update(p if oracle_src == "pool" else S)
        g = policy(s_hat, s_true[i])
        V = value(L, p, S)
        p, pr, fe = arb_step(L, p, S, g)
        arb += pr / V
        fee_arb += fe / V
        fee_noise += g * volume(g, q0, gbar) * dt
        if (i + 1) % record_every == 0:
            ts_excess.append((fee_noise + fee_atk - arb).mean())
            ts_gamma.append(g.mean())
            ts_shat.append(s_hat.mean())
    T = n_blocks * dt
    return dict(arb=arb / T, fee_arb=fee_arb / T, fee_noise=fee_noise / T,
                excess=(fee_noise + fee_atk - arb) / T, atk_cost=atk_cost / T,
                ts_t=np.arange(1, len(ts_excess) + 1) * record_every * dt,
                ts_excess=np.array(ts_excess), ts_gamma=np.array(ts_gamma),
                ts_shat=np.array(ts_shat))


def _move_cost(L, p0, p1, S):
    """Mark-to-S loss of a trader who swaps a CPMM from p0 to p1, before fees."""
    x0, y0 = L / np.sqrt(p0), L * np.sqrt(p0)
    x1, y1 = L / np.sqrt(p1), L * np.sqrt(p1)
    # pool value at S rises by exactly what the trader loses
    return (y1 - y0) + S * (x1 - x0)
