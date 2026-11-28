"""External (CEX) price paths. Time unit = 1 day, sigma in 1/sqrt(day)."""
import numpy as np


def gbm(sigma, dt, n_steps, n_paths, rng, s0=1.0, poisson=False):
    """Martingale GBM: dS = sigma S dW, sampled once per block.

    poisson=False: fixed block time dt (Ethereum PoS slots).
    poisson=True: exponential gaps with mean dt (the model behind P_trade = 1/(1+eta)).
    Returns shape (n_steps + 1, n_paths).
    """
    if np.ndim(sigma):  # one sigma per block (regime switching)
        sigma = np.asarray(sigma, float)[:, None]
    tau = rng.exponential(dt, (n_steps, n_paths)) if poisson else dt
    z = rng.standard_normal((n_steps, n_paths))
    logret = sigma * np.sqrt(tau) * z - 0.5 * sigma**2 * tau
    path = np.cumsum(logret, axis=0)
    return s0 * np.exp(np.vstack([np.zeros(n_paths), path]))


def regimes(spec, dt):
    """[(sigma, days), ...] -> sigma for every block."""
    return np.concatenate([np.full(int(round(d / dt)), s) for s, d in spec])


def load_binance_closes(zip_path):
    """1-minute closes from a data.binance.vision monthly klines zip
    (CSV: open_time, open, high, low, close, ...; header row optional)."""
    import csv
    import io
    import zipfile

    with zipfile.ZipFile(zip_path) as z:
        name = z.namelist()[0]
        with z.open(name) as f:
            rows = [r for r in csv.reader(io.TextIOWrapper(f)) if r and r[0].isdigit()]
    return np.array([float(r[4]) for r in rows])


def bridge_to_blocks(closes, sub, n_paths, rng, window=60):
    """Fill `sub` blocks inside each minute with a Brownian bridge that ends
    exactly on the next real close. Local variance = rolling mean of squared
    1-minute log returns over `window` minutes.

    Returns (prices shape (n_min*sub + 1, n_paths), per-block variance per minute).
    """
    r = np.diff(np.log(closes))
    v = np.convolve(r**2, np.ones(window) / window, mode="same")
    v = np.maximum(v, 1e-12)
    z = rng.standard_normal((len(r), sub, n_paths)) * np.sqrt(v / sub)[:, None, None]
    z += (r[:, None, None] - z.sum(axis=1, keepdims=True)) / sub
    logp = np.log(closes[0]) + np.concatenate([np.zeros((1, n_paths)), np.cumsum(z.reshape(-1, n_paths), axis=0)])
    return np.exp(logp), np.repeat(v, sub)
