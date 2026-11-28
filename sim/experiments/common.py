"""Shared settings for E3-E6."""
import csv
import pathlib

import numpy as np

OUT = pathlib.Path(__file__).resolve().parents[1] / "figures"
DT = 12 / 86400                     # Ethereum slot, in days
SIGMAS = [0.01, 0.02, 0.03, 0.05, 0.07, 0.10, 0.15, 0.20, 0.30]  # ETH: calm ~2-4%, crash minutes >10%
GAMMAS = np.geomspace(1e-4, 2e-2, 16)
GBARS = [0.001, 0.003, 0.01]        # noise-trader fee sensitivity (baseline 0.003)


def write_csv(name, rows):
    with open(OUT / name, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def read_csv(name):
    with open(OUT / name) as f:
        return [{k: (v if k in ("policy", "regime", "month") else float(v)) for k, v in r.items()}
                for r in csv.DictReader(f)]
