// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IERC20 {
    function transfer(address to, uint256 amount) external returns (bool);
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
}

/// @title VolFeePool: constant-product pool whose fee follows on-chain volatility.
/// @notice fee = clamp(K * sigmaHat, FEE_MIN, FEE_MAX), sigmaHat = EWMA of the pool's own
///         price returns sampled at most once per SAMPLE_PERIOD. Fees are kept outside the
///         reserves (x*y = k only grows by rounding) and paid out to LPs on withdrawal.
/// @dev Demo contract for a course project, not audited. Do not deploy with real funds.
contract VolFeePool {
    uint256 private constant WAD = 1e18;
    uint256 private constant PPM = 1e6;
    uint256 public constant SAMPLE_PERIOD = 300;            // 5 minutes = 25 slots of 12 s
    uint256 public constant LAMBDA = 943874312681693568;    // 0.5 ** (300 s / 1 h half-life), WAD
    uint256 public constant K_PPM = 66667;                  // eta* = 8 times sqrt(12 s / 2) in days, ppm
    uint256 public constant FEE_MIN = 3000;                 // 0.30 %: noise-revenue floor (report ch. 5)
    uint256 public constant FEE_MAX = 20000;                // 2.00 %
    uint256 public constant MIN_LIQUIDITY = 1000;

    IERC20 public immutable token0; // x, e.g. WETH
    IERC20 public immutable token1; // y, e.g. USDC; price p = y per x

    uint256 public reserve0;
    uint256 public reserve1;
    uint256 public fees0;
    uint256 public fees1;
    uint256 public totalShares;
    mapping(address => uint256) public shares;

    uint256 public varWad;      // sigmaHat^2 per day, WAD
    uint256 public lastPrice;   // WAD
    uint256 public lastSample;  // timestamp
    uint256 private locked = 1;

    event Swap(address indexed trader, bool zeroForOne, uint256 amountIn, uint256 amountOut, uint256 feePpm);
    event Sample(uint256 price, uint256 varWad, uint256 feePpm);

    modifier nonReentrant() {
        require(locked == 1, "LOCKED");
        locked = 2;
        _;
        locked = 1;
    }

    constructor(IERC20 _token0, IERC20 _token1, uint256 sigma0Wad) {
        token0 = _token0;
        token1 = _token1;
        varWad = sigma0Wad * sigma0Wad / WAD;
    }

    // ---------------------------------------------------------------- views

    function price() public view returns (uint256) {
        return reserve1 * WAD / reserve0;
    }

    function feePpm() public view returns (uint256) {
        uint256 f = K_PPM * sqrt(varWad * WAD) / WAD;
        return f < FEE_MIN ? FEE_MIN : (f > FEE_MAX ? FEE_MAX : f);
    }

    function getAmountOut(bool zeroForOne, uint256 amountIn) public view returns (uint256 out, uint256 fee) {
        (uint256 rIn, uint256 rOut) = zeroForOne ? (reserve0, reserve1) : (reserve1, reserve0);
        fee = amountIn * feePpm() / PPM;
        uint256 inEff = amountIn - fee;
        out = rOut * inEff / (rIn + inEff);
    }

    // ---------------------------------------------------------------- trading

    function swap(bool zeroForOne, uint256 amountIn, uint256 minOut) external nonReentrant returns (uint256 out) {
        require(amountIn > 0, "ZERO_IN");
        _sample(); // before the trade: a swap cannot move the price it is charged on
        uint256 fee;
        (out, fee) = getAmountOut(zeroForOne, amountIn);
        require(out >= minOut, "SLIPPAGE");
        if (zeroForOne) {
            reserve0 += amountIn - fee;
            reserve1 -= out;
            fees0 += fee;
            _pull(token0, amountIn);
            require(token1.transfer(msg.sender, out), "TRANSFER");
        } else {
            reserve1 += amountIn - fee;
            reserve0 -= out;
            fees1 += fee;
            _pull(token1, amountIn);
            require(token0.transfer(msg.sender, out), "TRANSFER");
        }
        emit Swap(msg.sender, zeroForOne, amountIn, out, feePpm());
    }

    /// @dev EWMA update, at most once per SAMPLE_PERIOD, from the price before any swap.
    /// shortcut: uses LAMBDA for any gap length and a simple return (p1-p0)/p0 instead of ln;
    /// fine while samples are regular and moves per sample stay under ~1 %.
    function _sample() internal {
        if (lastSample == 0) {
            lastPrice = price();
            lastSample = block.timestamp;
            return;
        }
        uint256 elapsed = block.timestamp - lastSample;
        if (elapsed < SAMPLE_PERIOD) return;
        uint256 p = price();
        uint256 d = p > lastPrice ? p - lastPrice : lastPrice - p;
        uint256 r = d * WAD / lastPrice;                     // |return|, WAD
        uint256 tauWad = elapsed * WAD / 1 days;             // sample gap in days
        uint256 inst = (r * r / WAD) * WAD / tauWad;         // r^2 / tau, per day
        varWad = (LAMBDA * varWad + (WAD - LAMBDA) * inst) / WAD;
        lastPrice = p;
        lastSample = block.timestamp;
        emit Sample(p, varWad, feePpm());
    }

    // ---------------------------------------------------------------- liquidity

    function addLiquidity(uint256 amount0, uint256 amount1) external nonReentrant returns (uint256 minted) {
        if (totalShares == 0) {
            minted = sqrt(amount0 * amount1) - MIN_LIQUIDITY; // reverts if too small
            totalShares = MIN_LIQUIDITY;                      // locked forever: blocks share-price inflation
        } else {
            uint256 a = amount0 * totalShares / reserve0;
            uint256 b = amount1 * totalShares / reserve1;
            minted = a < b ? a : b;
        }
        require(minted > 0, "ZERO_SHARES");
        shares[msg.sender] += minted;
        totalShares += minted;
        reserve0 += amount0;
        reserve1 += amount1;
        _pull(token0, amount0);
        _pull(token1, amount1);
    }

    function removeLiquidity(uint256 amount) external nonReentrant returns (uint256 out0, uint256 out1) {
        require(amount > 0 && amount <= shares[msg.sender], "SHARES");
        uint256 f0 = fees0 * amount / totalShares;
        uint256 f1 = fees1 * amount / totalShares;
        uint256 r0 = reserve0 * amount / totalShares;
        uint256 r1 = reserve1 * amount / totalShares;
        shares[msg.sender] -= amount;
        totalShares -= amount;
        reserve0 -= r0;
        reserve1 -= r1;
        fees0 -= f0;
        fees1 -= f1;
        out0 = r0 + f0;
        out1 = r1 + f1;
        require(token0.transfer(msg.sender, out0), "TRANSFER");
        require(token1.transfer(msg.sender, out1), "TRANSFER");
    }

    // ---------------------------------------------------------------- utils

    function _pull(IERC20 t, uint256 amount) internal {
        require(t.transferFrom(msg.sender, address(this), amount), "TRANSFER_FROM");
    }

    /// @dev floor(sqrt(x)), Babylonian method as in Uniswap v2.
    function sqrt(uint256 y) internal pure returns (uint256 z) {
        if (y > 3) {
            z = y;
            uint256 x = y / 2 + 1;
            while (x < z) {
                z = x;
                x = (y / x + x) / 2;
            }
        } else if (y != 0) {
            z = 1;
        }
    }
}
