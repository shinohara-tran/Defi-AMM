"""E1: with no fee, arbitrage profit equals LVR = sigma^2 V / 8."""
import csv
import pathlib

import matplotlib.pyplot as plt
import numpy as np

from sim import theory
from sim.prices import gbm
from sim.run import mean_ci, simulate_arb

OUT = pathlib.Path(__file__).resolve().parents[1] / "figures"
DT, DAYS, PATHS = 12 / 86400, 1.0, 300
SIGMAS = [0.01, 0.02, 0.04, 0.06, 0.08, 0.10]


def main():
    rng = np.random.default_rng(2026)
    rows = []
    for s in SIGMAS:
        arb, _ = simulate_arb(gbm(s, DT, int(DAYS / DT), PATHS, rng), 0.0, DT)
        m, ci = mean_ci(arb)
        rows.append({"sigma": s, "sim": m, "ci95": ci, "theory": theory.lvr_rate(s)})
        print(f"sigma={s:.2f}  sim={m:.3e} +/- {ci:.1e}  theory={theory.lvr_rate(s):.3e}")

    with open(OUT / "e1.csv", "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    s = np.array(SIGMAS)
    fig, ax = plt.subplots(figsize=(6, 4))
    grid = np.linspace(0, s.max() * 1.05, 100)
    ax.plot(grid * 100, theory.lvr_rate(grid) * 1e4, label="Lý thuyết σ²/8")
    ax.errorbar(s * 100, [r["sim"] * 1e4 for r in rows], yerr=[r["ci95"] * 1e4 for r in rows],
                fmt="o", capsize=3, label="Mô phỏng (KTC 95%)")
    ax.set_xlabel("σ (% / √ngày)")
    ax.set_ylabel("LVR / V (bps / ngày)")
    ax.set_title("E1: LVR mô phỏng khớp σ²/8 (không phí, block 12s)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "e1_lvr_vs_sigma.png", dpi=150)


if __name__ == "__main__":
    main()
