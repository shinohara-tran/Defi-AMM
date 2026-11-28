"""E4: best static fee per sigma, the best eta* for VolFee, and how close it gets.

Writes e4_static.csv (sigma x gamma grid), e4_eta.csv (VolFee eta sweep),
e4_policies.csv (each policy's excess return per sigma) and two figures.
"""
import matplotlib.pyplot as plt
import numpy as np

from sim.experiments.common import DT, GAMMAS, GBARS, OUT, SIGMAS, write_csv
from sim.market import BASE, simulate
from sim.noise import volume
from sim.policy import fixed, tiered, volfee
from sim.prices import gbm
from sim.run import simulate_arb

DAYS, PATHS = 1.0, 100
ETAS = [1, 2, 3, 4, 6, 8, 12, 16]
GBASE = 0.003  # floor = best static fee at low sigma under baseline noise demand


def best_static(static, gbar):
    """gamma*(sigma) and its excess, for a given noise sensitivity gbar."""
    out = []
    for s in SIGMAS:
        rows = [r for r in static if r["sigma"] == s]
        ex = [r["gamma"] * volume(r["gamma"], BASE["q0"], gbar) - r["arb"] for r in rows]
        k = int(np.argmax(ex))
        out.append((s, rows[k]["gamma"], ex[k]))
    return out


def main():
    rng = np.random.default_rng(44)
    paths = {s: gbm(s, DT, int(DAYS / DT), PATHS, rng) for s in SIGMAS}

    # 1) static fee grid: ARB does not depend on noise demand, so simulate once
    static = []
    for s in SIGMAS:
        for g in GAMMAS:
            arb, fee = simulate_arb(paths[s], g, DT)
            static.append({"sigma": s, "gamma": g, "arb": arb.mean(), "fee_arb": fee.mean()})
    write_csv("e4_static.csv", static)
    opt = {gb: best_static(static, gb) for gb in GBARS}
    for s, g, ex in opt[BASE["gbar"]]:
        print(f"sigma={s:.2f} gamma*={g:.4%} gamma*/sigma={g / s:.3f} excess={ex * 1e4:.2f} bps/day")

    # 2) VolFee eta sweep (pool oracle, includes its bias), baseline noise demand
    eta_rows = []
    for e in ETAS:
        for s in SIGMAS:
            r = simulate(paths[s], DT, volfee(e, DT, gmin=GBASE), s)
            eta_rows.append({"eta": e, "sigma": s, "excess": r["excess"].mean(),
                             "gamma_mean": r["ts_gamma"][len(r["ts_gamma"]) // 2:].mean()})
    write_csv("e4_eta.csv", eta_rows)
    opt_ex = {s: e for s, _, e in opt[BASE["gbar"]]}

    def regret(e):  # average shortfall vs the best static fee, over sigma <= 10% only:
        # equal weights on 15-30% would let rare crash minutes pick eta*; E6 tests eta=16 too
        return np.mean([opt_ex[r["sigma"]] - r["excess"] for r in eta_rows
                        if r["eta"] == e and r["sigma"] <= 0.10])
    eta_star = min(ETAS, key=regret)
    print("eta* =", eta_star, " regrets (bps/day):", {e: round(regret(e) * 1e4, 2) for e in ETAS})

    # 3) policies side by side
    policies = {"Cố định 0,05%": (fixed(0.0005), "pool"), "Cố định 0,3%": (fixed(0.003), "pool"),
                "Cố định 1%": (fixed(0.01), "pool"), "Bậc thang (oracle CEX)": (tiered(), "cex"),
                "VolFee v1 η=16, không sàn": (volfee(16, DT), "pool"),
                f"VolFee v2 η*={eta_star}, sàn 0,3%": (volfee(eta_star, DT, gmin=GBASE), "pool")}
    pol_rows = []
    for name, (pol, src) in policies.items():
        for s in SIGMAS:
            r = simulate(paths[s], DT, pol, s, oracle_src=src)
            pol_rows.append({"policy": name, "sigma": s, "excess": r["excess"].mean(),
                             "arb": r["arb"].mean(), "fee_noise": r["fee_noise"].mean()})
    for s, g, e in opt[BASE["gbar"]]:
        pol_rows.append({"policy": "Tối ưu tĩnh (biết σ thật)", "sigma": s, "excess": e,
                         "arb": np.nan, "fee_noise": np.nan})
    write_csv("e4_policies.csv", pol_rows)
    write_csv("e4_best_static.csv", [{"gbar": gb, "sigma": s, "gamma": g, "excess": e}
                                     for gb in GBARS for s, g, e in opt[gb]] +
              [{"gbar": -1, "sigma": -1, "gamma": eta_star, "excess": np.nan}])  # eta* row

    # figures show sigma <= 10%, where policies differ visibly; 15-30% stay in the CSVs
    shown = [s for s in SIGMAS if s <= 0.10]
    opt = {gb: [o for o in v if o[0] in shown] for gb, v in opt.items()}

    # figure A: gamma*(sigma) for each noise sensitivity, vs a VolFee line
    fig, ax = plt.subplots(figsize=(6, 4))
    for gb in GBARS:
        ax.plot([s * 100 for s, _, _ in opt[gb]], [g * 100 for _, g, _ in opt[gb]], "o-",
                label=f"γ* tối ưu, ḡ = {gb:.1%}")
    gm = {s: np.mean([r["gamma_mean"] for r in eta_rows if r["eta"] == eta_star and r["sigma"] == s]) for s in shown}
    ax.plot([s * 100 for s in shown], [gm[s] * 100 for s in shown], "k--", label=f"Phí VolFee v2 η*={eta_star} (TB)")
    ax.set_xlabel("σ (% / √ngày)")
    ax.set_ylabel("Phí (%)")
    ax.set_title("E4: Phí tối ưu = mức hút khách thường (ḡ), chỉ tăng khi σ cao")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "e4_gamma_star.png", dpi=150)

    # figure B: excess return by policy
    fig, ax = plt.subplots(figsize=(6.5, 4))
    for name in list(policies) + ["Tối ưu tĩnh (biết σ thật)"]:
        rs = [r for r in pol_rows if r["policy"] == name and r["sigma"] <= 0.10]
        style = "k:" if name.startswith("Tối ưu") else "o-"
        ax.plot([r["sigma"] * 100 for r in rs], [r["excess"] * 1e4 for r in rs], style, label=name)
    ax.axhline(0, color="gray", lw=0.8)
    ax.set_xlabel("σ (% / √ngày)")
    ax.set_ylabel("Lợi nhuận vượt trội của LP (bps / ngày)")
    ax.set_title("E4: Lợi nhuận LP theo chính sách phí (ḡ = 0,3%)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(OUT / "e4_policies.png", dpi=150)
    for r in pol_rows:
        print(f"{r['policy']:<32} sigma={r['sigma']:.2f} excess={r['excess'] * 1e4:7.2f} bps/day")


if __name__ == "__main__":
    main()
