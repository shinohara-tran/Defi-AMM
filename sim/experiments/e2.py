"""E2: with fee gamma, arbitrage profit ~ LVR / (1 + eta)."""
import csv
import pathlib

import matplotlib.pyplot as plt
import numpy as np

from sim import theory
from sim.prices import gbm
from sim.run import mean_ci, simulate_arb

OUT = pathlib.Path(__file__).resolve().parents[1] / "figures"
SIGMA, DAYS, PATHS = 0.05, 0.5, 300
BLOCKS = {"2s": (2 / 86400, False), "12s": (12 / 86400, False), "12s Poisson": (12 / 86400, True)}
GAMMAS = [0, 0.0001, 0.0003, 0.0005, 0.001, 0.003, 0.005, 0.01]


def main():
    rng = np.random.default_rng(7)
    lvr = theory.lvr_rate(SIGMA)
    rows = []
    for name, (dt, poisson) in BLOCKS.items():
        prices = gbm(SIGMA, dt, int(DAYS / dt), PATHS, rng, poisson=poisson)  # same paths for every fee
        for g in GAMMAS:
            arb, fee = simulate_arb(prices, g, dt)
            m, ci = mean_ci(arb)
            rows.append({"block": name, "gamma": g, "eta": theory.eta(g, SIGMA, dt),
                         "arb_over_lvr": m / lvr, "ci95": ci / lvr,
                         "lp_fee_over_lvr": fee.mean() / lvr,
                         "theory": 1 / (1 + theory.eta(g, SIGMA, dt))})
            r = rows[-1]
            print(f"{name} gamma={g:.4f} eta={r['eta']:6.2f} ARB/LVR={r['arb_over_lvr']:.3f}"
                  f" theory={r['theory']:.3f} (ARB+fee)/LVR={r['arb_over_lvr'] + r['lp_fee_over_lvr']:.3f}")

    with open(OUT / "e2.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    fig, ax = plt.subplots(figsize=(6, 4))
    grid = np.logspace(-1.5, 2, 100)
    ax.plot(grid, 1 / (1 + grid), "k--", label="Lý thuyết 1/(1+η)")
    for name in BLOCKS:
        rs = [r for r in rows if r["block"] == name and r["gamma"] > 0]
        ax.errorbar([r["eta"] for r in rs], [r["arb_over_lvr"] for r in rs],
                    yerr=[r["ci95"] for r in rs], fmt="o", capsize=3, label=f"Mô phỏng, block {name}")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("η = (γ/σ)·√(2/Δt)")
    ax.set_ylabel("ARB / LVR")
    ax.set_title(f"E2: Phần LVR arbitrageur giữ lại (σ = {SIGMA:.0%}/√ngày)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "e2_arb_vs_eta.png", dpi=150)


if __name__ == "__main__":
    main()
