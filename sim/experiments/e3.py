"""E3: policies through a volatility shock (calm 2 days, crash 1 day, calm 2 days)."""
import matplotlib.pyplot as plt
import numpy as np

from sim.experiments.common import DT, OUT, read_csv, write_csv
from sim.market import BASE, simulate
from sim.policy import fixed, oracle_opt, tiered, volfee
from sim.prices import gbm, regimes

PATHS = 100
SPEC = [(0.03, 2), (0.10, 1), (0.03, 2)]
GBASE = 0.003


def main():
    best = [r for r in read_csv("e4_best_static.csv") if r["gbar"] == BASE["gbar"]]
    eta_star = [r for r in read_csv("e4_best_static.csv") if r["gbar"] == -1][0]["gamma"]
    table = ([r["sigma"] for r in best], [r["gamma"] for r in best])
    sig = regimes(SPEC, DT)
    prices = gbm(sig, DT, len(sig), PATHS, np.random.default_rng(33))
    policies = {"Cố định 0,05%": (fixed(0.0005), "pool"), "Cố định 0,3%": (fixed(0.003), "pool"),
                "Cố định 1%": (fixed(0.01), "pool"), "Bậc thang (oracle CEX)": (tiered(), "cex"),
                "VolFee v1 (không sàn)": (volfee(16, DT), "pool"),
                f"VolFee v2 (η*={eta_star:g}, sàn 0,3%)": (volfee(eta_star, DT, gmin=GBASE), "pool"),
                "Tối ưu tĩnh (biết σ thật)": (oracle_opt(table), "pool")}
    res, rows = {}, []
    for name, (pol, src) in policies.items():
        r = simulate(prices, DT, pol, sig, oracle_src=src)
        res[name] = r
        T = len(sig) * DT
        crash = slice(int(2 / (300 * DT)), int(3 / (300 * DT)))  # hourly samples in the crash day
        rows.append({"policy": name, "excess_total_bps": r["excess"].mean() * T * 1e4,
                     "ci95_bps": 1.96 * r["excess"].std(ddof=1) * T * 1e4 / np.sqrt(PATHS),
                     "arb_bps": r["arb"].mean() * T * 1e4, "fee_noise_bps": r["fee_noise"].mean() * T * 1e4,
                     "fee_mean_crash_pct": r["ts_gamma"][crash].mean() * 100})
        print(f"{name:<32} excess={rows[-1]['excess_total_bps']:7.2f} ± {rows[-1]['ci95_bps']:.2f} bps"
              f" (5 ngày)  phí TB lúc sốc={rows[-1]['fee_mean_crash_pct']:.3f}%")
    write_csv("e3.csv", rows)

    fig, (a1, a2) = plt.subplots(2, 1, figsize=(7, 6), sharex=True)
    for name, r in res.items():
        style = "k:" if name.startswith("Tối ưu") else "-"
        a1.plot(r["ts_t"], r["ts_excess"] * 1e4, style, label=name)
    a1.axvspan(2, 3, color="red", alpha=0.08)
    a1.set_ylabel("LN vượt trội tích luỹ (bps)")
    a1.set_title("E3: Sốc biến động ngày 3 (σ 3% → 10% → 3% /√ngày)")
    a1.legend(fontsize=7, ncol=2)
    for name in ["Bậc thang (oracle CEX)", f"VolFee v2 (η*={eta_star:g}, sàn 0,3%)", "Tối ưu tĩnh (biết σ thật)"]:
        a2.plot(res[name]["ts_t"], res[name]["ts_gamma"] * 100, label=name)
    a2.axvspan(2, 3, color="red", alpha=0.08)
    a2.set_ylabel("Phí (%)")
    a2.set_xlabel("Ngày")
    a2.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(OUT / "e3_regime.png", dpi=150)


if __name__ == "__main__":
    main()
