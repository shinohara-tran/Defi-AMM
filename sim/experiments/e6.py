"""E6: backtest on real ETH/USDT 1-minute prices, 4 months.

Put the data.binance.vision zips in a data/ folder next to the repo, or
pass a folder: python -m sim.experiments.e6 /path/to/data
"""
import pathlib
import sys

import matplotlib.pyplot as plt
import numpy as np

from sim.experiments.common import OUT, read_csv, write_csv
from sim.market import BASE, simulate
from sim.policy import fixed, oracle_opt, tiered, volfee
from sim.prices import bridge_to_blocks, load_binance_closes

SUB, PATHS, GBASE = 5, 10, 0.003  # 5 blocks of 12 s per minute
DT = 12 / 86400
MONTHS = {"2021-05": "T5/2021 (sập 19/5)", "2022-05": "T5/2022 (LUNA)",
          "2022-11": "T11/2022 (FTX)", "2023-07": "T7/2023 (yên)"}


def main(data_dir):
    best = [r for r in read_csv("e4_best_static.csv") if r["gbar"] == BASE["gbar"]]
    eta_star = [r for r in read_csv("e4_best_static.csv") if r["gbar"] == -1][0]["gamma"]
    table = ([r["sigma"] for r in best], [r["gamma"] for r in best])
    policies = {"Cố định 0,05%": (fixed(0.0005), "pool"), "Cố định 0,3%": (fixed(0.003), "pool"),
                "Cố định 1%": (fixed(0.01), "pool"), "Bậc thang (oracle CEX)": (tiered(), "cex"),
                "VolFee v1 (không sàn)": (volfee(16, DT), "pool"),
                f"VolFee v2 (η*={eta_star:g})": (volfee(eta_star, DT, gmin=GBASE), "pool"),
                "VolFee v2 (η=16)": (volfee(16, DT, gmin=GBASE), "pool"),
                "Tối ưu tĩnh (biết σ 60 phút)": (oracle_opt(table), "pool")}
    rows = []
    for m, label in MONTHS.items():
        f = pathlib.Path(data_dir) / f"ETHUSDT-1m-{m}.zip"
        if not f.exists():
            print("missing", f)
            continue
        closes = load_binance_closes(f)
        prices, v = bridge_to_blocks(closes / closes[0], SUB, PATHS, np.random.default_rng(66))
        sig = np.sqrt(v / DT)  # per-block variance -> sigma per sqrt(day)
        days = (len(prices) - 1) * DT
        ann = np.std(np.diff(np.log(closes))) * np.sqrt(1440 * 365)
        for name, (pol, src) in policies.items():
            r = simulate(prices, DT, pol, sig, oracle_src=src)
            rows.append({"month": label, "policy": name, "ann_vol_pct": ann * 100,
                         "excess_bps": r["excess"].mean() * days * 1e4,
                         "arb_bps": r["arb"].mean() * days * 1e4,
                         "fee_noise_bps": r["fee_noise"].mean() * days * 1e4})
            print(f"{label:<20} {name:<26} excess={rows[-1]['excess_bps']:8.2f} bps/tháng")
    if not rows:
        sys.exit("no data files found")
    write_csv("e6.csv", rows)

    months = list(dict.fromkeys(r["month"] for r in rows))
    names = list(policies)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    w = 0.8 / len(names)
    for j, n in enumerate(names):
        ys = [next(r["excess_bps"] for r in rows if r["month"] == m and r["policy"] == n) for m in months]
        ax.bar(np.arange(len(months)) + j * w - 0.4 + w / 2, ys, w, label=n)
    ax.axhline(0, color="gray", lw=0.8)
    ax.set_xticks(range(len(months)), months, fontsize=8)
    ax.set_ylabel("LN vượt trội của LP (bps / tháng)")
    ax.set_title("E6: Backtest ETH/USDT thật")
    ax.legend(fontsize=7, ncol=2)
    fig.tight_layout()
    fig.savefig(OUT / "e6_backtest.png", dpi=150)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parents[3] / "data")
