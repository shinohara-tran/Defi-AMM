"""E5: can a trader push the on-chain oracle (and so the fee) up, and how fast
does the oracle react to a real shock? Both hinge on the EWMA half-life."""
import matplotlib.pyplot as plt
import numpy as np

from sim.experiments.common import DT, OUT, read_csv, write_csv
from sim.market import simulate
from sim.policy import volfee
from sim.prices import gbm, regimes

GBASE, SIGMA, PATHS, EVERY = 0.003, 0.03, 60, 25
DELTAS = [0.0, 0.001, 0.0025, 0.005, 0.01]
HALF_LIVES_H = [0.25, 1, 4]


def push(delta):
    """Before each oracle sample, swap the pool price up or down by delta (alternating)."""
    def attack(i, p, S):
        if i % EVERY or i == 0:
            return p
        return p * np.exp(delta if (i // EVERY) % 2 else -delta)
    return attack


def main():
    eta = [r for r in read_csv("e4_best_static.csv") if r["gbar"] == -1][0]["gamma"]
    pol = volfee(eta, DT, gmin=GBASE)
    rng = np.random.default_rng(55)

    # (a) sustained manipulation in a calm market
    prices = gbm(SIGMA, DT, int(1 / DT), PATHS, rng)
    base = simulate(prices, DT, pol, SIGMA)
    rows = []
    for d in DELTAS:
        r = simulate(prices, DT, pol, SIGMA, attack=push(d) if d else None)
        rows.append({"delta_pct": d * 100,
                     "sigma_hat_pct": r["ts_shat"][6:].mean() * 100,
                     "fee_pct": r["ts_gamma"][6:].mean() * 100,
                     "attacker_cost_bps_day": r["atk_cost"].mean() * 1e4,
                     "lp_excess_change_bps_day": (r["excess"].mean() - base["excess"].mean()) * 1e4})
        print({k: round(v, 3) for k, v in rows[-1].items()})
    write_csv("e5_attack.csv", rows)

    # (b) reaction lag to a real shock vs half-life
    sig = regimes([(0.03, 1), (0.10, 1)], DT)
    shock = gbm(sig, DT, len(sig), PATHS, rng)
    lag_rows, fig, ax = [], *plt.subplots(figsize=(6.5, 3.6))
    for h in HALF_LIVES_H:
        r = simulate(shock, DT, pol, sig, oracle_kw={"half_life": h / 24}, record_every=25)
        t, g = r["ts_t"], r["ts_gamma"]
        plateau = g[(t > 1.5)].mean()
        start = g[(t > 0.5) & (t < 1)].mean()
        hit = t[(t > 1) & (g >= start + 0.9 * (plateau - start))]
        lag_rows.append({"half_life_h": h, "fee_before_pct": start * 100, "fee_after_pct": plateau * 100,
                         "lag_to_90pct_h": (hit[0] - 1) * 24 if len(hit) else np.nan,
                         "fee_noise_sd_pct": g[t > 1.5].std() * 100})
        print({k: round(v, 3) for k, v in lag_rows[-1].items()})
        ax.plot((t - 1) * 24, g * 100, label=f"half-life {h:g} giờ")
    write_csv("e5_lag.csv", lag_rows)
    ax.axvline(0, color="red", lw=0.8)
    ax.set_xlim(-6, 18)
    ax.set_xlabel("Giờ kể từ khi σ nhảy 3% → 10%")
    ax.set_ylabel("Phí VolFee v2 (%)")
    ax.set_title("E5: Half-life ngắn phản ứng nhanh nhưng phí dao động hơn")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "e5_lag.png", dpi=150)


if __name__ == "__main__":
    main()
