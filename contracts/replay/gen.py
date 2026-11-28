"""E7: generate a trade sequence and the exact state VolFeePool.sol must reach.

`Ref` mirrors the contract's integer arithmetic line by line. An arbitrageur
trades a regime-switching GBM price (12 s blocks). Replay.t.sol replays the
trades on the real contract and checks every state equals this reference.
Also reports how far the integer fee path is from the float simulator's.

Run from the repo root: python contracts/replay/gen.py
"""
import json
import math
import pathlib
import sys

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from sim.policy import EwmaOracle, volfee  # noqa: E402
from sim.prices import gbm, regimes  # noqa: E402

WAD, PPM = 10**18, 10**6
SAMPLE_PERIOD, LAMBDA, K_PPM, FEE_MIN, FEE_MAX = 300, 943874312681693568, 66667, 3000, 20000
DT_S = 12


class Ref:
    def __init__(self, r0, r1, sigma0_wad, t0):
        self.r0, self.r1, self.f0, self.f1 = r0, r1, 0, 0
        self.var = sigma0_wad * sigma0_wad // WAD
        self.last_price, self.last_sample = 0, 0
        self.t = t0

    def price(self):
        return self.r1 * WAD // self.r0

    def fee_ppm(self):
        f = K_PPM * math.isqrt(self.var * WAD) // WAD
        return FEE_MIN if f < FEE_MIN else (FEE_MAX if f > FEE_MAX else f)

    def sample(self):
        if self.last_sample == 0:
            self.last_price, self.last_sample = self.price(), self.t
            return
        elapsed = self.t - self.last_sample
        if elapsed < SAMPLE_PERIOD:
            return
        p = self.price()
        r = abs(p - self.last_price) * WAD // self.last_price
        tau = elapsed * WAD // 86400
        inst = (r * r // WAD) * WAD // tau
        self.var = (LAMBDA * self.var + (WAD - LAMBDA) * inst) // WAD
        self.last_price, self.last_sample = p, self.t

    def swap(self, zero_for_one, amount_in):
        self.sample()
        r_in, r_out = (self.r0, self.r1) if zero_for_one else (self.r1, self.r0)
        fee = amount_in * self.fee_ppm() // PPM
        in_eff = amount_in - fee
        out = r_out * in_eff // (r_in + in_eff)
        if zero_for_one:
            self.r0, self.r1, self.f0 = self.r0 + in_eff, self.r1 - out, self.f0 + fee
        else:
            self.r1, self.r0, self.f1 = self.r1 + in_eff, self.r0 - out, self.f1 + fee
        return out


def main():
    sig = regimes([(0.03, 0.5), (0.12, 0.5)], DT_S / 86400)
    S = 2000 * gbm(sig, DT_S / 86400, len(sig), 1, np.random.default_rng(77))[:, 0]
    ref = Ref(1000 * WAD, 2_000_000 * WAD, 3 * 10**16, t0=1)
    trades = {"t": [], "dir": [], "amt": [], "r0": [], "r1": [], "f0": [], "f1": [], "var": [], "fee": []}
    pool_px, block_t = [], []
    for i, s in enumerate(S[1:]):
        ref.t = 1 + (i + 1) * DT_S
        p, f = ref.r1 / ref.r0, ref.fee_ppm() / PPM
        k = ref.r0 * ref.r1
        if s > p / (1 - f) * 1.0001:      # pool cheap: buy ETH with USDC until p = s(1-f)
            target = s * (1 - f)
            r1_new = math.isqrt(int(k * target))
            amt, d = int((r1_new - ref.r1) / (1 - f)), False
        elif s < p * (1 - f) / 1.0001:    # pool dear: sell ETH until p = s/(1-f)
            target = s / (1 - f)
            r0_new = math.isqrt(int(k / target))
            amt, d = int((r0_new - ref.r0) / (1 - f)), True
        else:
            continue
        if amt <= 0:
            continue
        ref.swap(d, amt)
        for key, val in zip(trades, [ref.t, int(d), amt, ref.r0, ref.r1, ref.f0, ref.f1, ref.var, ref.fee_ppm()]):
            trades[key].append(str(val))
        pool_px.append(ref.r1 / ref.r0)
        block_t.append(i)
    out = pathlib.Path(__file__).with_name("trades.json")
    out.write_text(json.dumps(trades))
    print(f"{len(trades['t'])} swaps written to {out}")

    # integer contract vs float simulator: same pool prices, same oracle rule
    px = np.empty(len(S) - 1)
    j = 0
    last = 2000.0
    for i in range(len(S) - 1):
        while j < len(block_t) and block_t[j] == i:
            last = pool_px[j]
            j += 1
        px[i] = last
    orc = EwmaOracle(0.03, DT_S / 86400, 1)
    pol = volfee(8, DT_S / 86400, gmin=0.003)
    float_fee = np.array([pol(orc.update(np.array([x])), None)[0] for x in px])
    int_fee = np.array([int(v) for v in trades["fee"]]) / PPM
    bt = np.array(block_t)
    half = len(S) // 2
    for name, m in [("calm", bt < half), ("shock (last 6 h)", bt >= half + half // 2)]:
        print(f"{name:<17} mean fee: contract {int_fee[m].mean():.3%}  float sim {float_fee[bt[m]].mean():.3%}")
    # shortcut: the contract samples on the first swap after 300 s, the float oracle every
    # 25 blocks on a fixed clock, so single fees differ while the averages agree


if __name__ == "__main__":
    main()
