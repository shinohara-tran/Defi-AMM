// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {VolFeePool, IERC20} from "../src/VolFeePool.sol";
import {MockERC20} from "./MockERC20.sol";

contract VolFeePoolTest is Test {
    MockERC20 weth;
    MockERC20 usdc;
    VolFeePool pool;
    address lp = address(0xA11CE);
    address trader = address(0xB0B);

    function setUp() public {
        weth = new MockERC20();
        usdc = new MockERC20();
        pool = new VolFeePool(IERC20(address(weth)), IERC20(address(usdc)), 0.03e18);
        weth.mint(lp, 1000e18);
        usdc.mint(lp, 2_000_000e18);
        vm.startPrank(lp);
        weth.approve(address(pool), type(uint256).max);
        usdc.approve(address(pool), type(uint256).max);
        pool.addLiquidity(1000e18, 2_000_000e18); // 2000 USDC per ETH
        vm.stopPrank();
        weth.mint(trader, 1e30);
        usdc.mint(trader, 1e30);
        vm.startPrank(trader);
        weth.approve(address(pool), type(uint256).max);
        usdc.approve(address(pool), type(uint256).max);
        vm.stopPrank();
    }

    function test_feeFloorAtCalmVolatility() public view {
        // sigma 3%/sqrt(day): 66667 * 0.03 = 2000 ppm < floor
        assertEq(pool.feePpm(), 3000);
    }

    function test_swapPaysFeeOutsideReserves() public {
        uint256 k0 = pool.reserve0() * pool.reserve1();
        vm.prank(trader);
        uint256 out = pool.swap(true, 1e18, 0);
        assertEq(pool.fees0(), 1e18 * 3000 / 1e6);
        assertGt(out, 0);
        assertGe(pool.reserve0() * pool.reserve1(), k0);
    }

    function test_slippageGuard() public {
        vm.prank(trader);
        vm.expectRevert(bytes("SLIPPAGE"));
        pool.swap(true, 1e18, 2000e18);
    }

    function test_oracleSamplesOncePerPeriod() public {
        vm.prank(trader);
        pool.swap(true, 1e18, 0); // first swap: initialises lastPrice
        uint256 v = pool.varWad();
        vm.prank(trader);
        pool.swap(true, 50e18, 0); // same period: big move, no sample
        assertEq(pool.varWad(), v);
        vm.warp(block.timestamp + 300);
        vm.prank(trader);
        pool.swap(false, 1e18, 0); // new period: samples the moved price
        assertGt(pool.varWad(), v);
        assertGt(pool.feePpm(), 3000); // a ~10% move in 5 min pushes the fee off the floor
    }

    function test_feeCappedAtMax() public {
        vm.prank(trader);
        pool.swap(true, 1e18, 0);
        vm.warp(block.timestamp + 300);
        vm.prank(trader);
        pool.swap(true, 400e18, 0);
        vm.warp(block.timestamp + 300);
        vm.prank(trader);
        pool.swap(false, 1e18, 0);
        assertEq(pool.feePpm(), 20000);
    }

    function test_lpWithdrawGetsFees() public {
        vm.prank(trader);
        pool.swap(true, 10e18, 0);
        uint256 s = pool.shares(lp);
        uint256 expected0 = (pool.reserve0() + pool.fees0()) * s / pool.totalShares();
        vm.prank(lp);
        (uint256 out0,) = pool.removeLiquidity(s);
        assertApproxEqAbs(out0, expected0, 2);
        assertGt(out0, 1000e18 + 10e18 * 997 / 1000 - 1e15); // got its ETH back plus the swap input and fee
    }

    function testFuzz_kNeverDecreases(bool dir, uint96 amt, uint32 dt) public {
        uint256 amountIn = bound(uint256(amt), 1e9, 100e18);
        vm.warp(block.timestamp + bound(uint256(dt), 0, 3600));
        uint256 k0 = pool.reserve0() * pool.reserve1();
        vm.prank(trader);
        pool.swap(dir, dir ? amountIn : amountIn * 2000, 0);
        assertGe(pool.reserve0() * pool.reserve1(), k0);
        assertGe(pool.feePpm(), 3000);
        assertLe(pool.feePpm(), 20000);
    }
}
