import numpy as np

from sim import theory
from sim.agents import arb_step
from sim.amm import reserves
from sim.prices import gbm
from sim.run import simulate_arb

DT = 12 / 86400  # 12-second blocks, in days
SIGMA = 0.05     # 5% per sqrt(day)


def paths(seed=1, days=1.0, n=300):
    return gbm(SIGMA, DT, int(days / DT), n, np.random.default_rng(seed))


def test_no_fee_matches_lvr():
    arb, fee = simulate_arb(paths(), 0.0, DT)
    assert abs(arb.mean() / theory.lvr_rate(SIGMA) - 1) < 0.05
    assert np.all(fee == 0)


def test_fee_moves_lvr_from_arb_to_lp():
    pr = paths()
    arb0, _ = simulate_arb(pr, 0.0, DT)
    arb, fee = simulate_arb(pr, 0.003, DT)
    assert arb.mean() < 0.2 * arb0.mean()
    # fees do not destroy LVR, they split it between arbitrageur and LP
    assert abs((arb + fee).mean() / arb0.mean() - 1) < 0.10


def test_arb_never_loses_and_liquidity_constant():
    rng = np.random.default_rng(0)
    p = rng.uniform(0.5, 2, 1000)
    S = p * np.exp(rng.normal(0, 0.05, 1000))
    for g in (0.0, 0.001, 0.01):
        p_new, profit, fee = arb_step(1.0, p, S, g)
        assert np.all(profit >= -1e-12) and np.all(fee >= 0)
        x, y = reserves(1.0, p_new)
        assert np.allclose(x * y, 1.0)
        # after trade the pool sits inside the no-trade band
        assert np.all(p_new <= S * np.exp(g) * (1 + 1e-12))
        assert np.all(p_new >= S * np.exp(-g) * (1 - 1e-12))


def test_poisson_blocks_match_p_trade():
    # P_trade = 1/(1+eta) is derived for Poisson block arrivals
    pr = gbm(SIGMA, DT, int(0.5 / DT), 300, np.random.default_rng(3), poisson=True)
    arb, _ = simulate_arb(pr, 0.003, DT)
    assert abs(arb.mean() / theory.arb_rate(0.003, SIGMA, DT) - 1) < 0.05


def test_bridge_hits_every_minute_close(tmp_path):
    import zipfile

    from sim.prices import bridge_to_blocks, load_binance_closes
    closes = 2000 * np.exp(np.cumsum(np.random.default_rng(5).normal(0, 1e-3, 200)))
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        z.writestr("x.csv", "open_time,open,high,low,close\n" +
                   "".join(f"{1650000000000 + 60000 * i},0,0,0,{c}\n" for i, c in enumerate(closes)))
    got = load_binance_closes(tmp_path / "x.zip")
    assert np.allclose(got, closes)
    prices, v = bridge_to_blocks(got, 5, 3, np.random.default_rng(0))
    assert prices.shape == (5 * 199 + 1, 3) and len(v) == 5 * 199
    assert np.allclose(prices[::5], got[:, None])


def test_policies():
    from sim.policy import tiered, volfee
    s = np.array([0.0, 0.02, 0.04, 0.10, 10.0])
    g = volfee(8, DT, gmin=0.003, gmax=0.02)(s, None)
    assert g[0] == 0.003 and g[-1] == 0.02 and np.all(np.diff(g) >= 0)
    assert np.isclose(volfee(8, DT, gmin=0)(np.array([0.1]), None)[0], 8 * 0.1 * np.sqrt(DT / 2))
    assert list(tiered()(np.array([0.02, 0.04, 0.06]), None)) == [0.0005, 0.003, 0.01]


def test_cex_oracle_is_unbiased():
    from sim.policy import EwmaOracle
    pr = paths(seed=9, days=2.0, n=200)
    orc = EwmaOracle(0.01, DT, 200, half_life=0.25)  # start far from truth
    for S in pr:
        s_hat = orc.update(S)
    assert abs(np.mean(s_hat) / SIGMA - 1) < 0.05


def test_three_abm_implementations_agree_with_vectorized():
    """Thủ tục, OOP và Mesa phải ra đúng kết quả của bản vector hoá (sim/market.py)."""
    from sim.abm import mesa_model, oop, thu_tuc
    from sim.abm.kich_ban import GBAR, KIEU_PHI, Q0
    from sim.market import simulate
    from sim.policy import volfee
    sig = np.r_[np.full(1500, 0.03), np.full(1500, 0.12)]          # yên rồi bão, 10 giờ
    pr = gbm(sig, DT, len(sig), 1, np.random.default_rng(5))
    gia, kieu = [float(v) for v in pr[:, 0]], KIEU_PHI["gio_cao_diem"]
    ref = simulate(pr, DT, volfee(8.0, DT, gmin=0.003, gmax=0.02), sig, q0=Q0, gbar=GBAR)
    ref = ref["excess"][0] * len(sig) * DT
    for f in (thu_tuc.chay, oop.chay, mesa_model.chay):
        assert abs(f(gia, 0.03, kieu)["loi_rong"] - ref) < 1e-12
