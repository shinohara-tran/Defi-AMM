// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {Test} from "forge-std/Test.sol";
import {VolFeePool, IERC20} from "../src/VolFeePool.sol";
import {MockERC20} from "./MockERC20.sol";

/// E7: replay replay/trades.json (written by replay/gen.py) and require the
/// contract to match the Python integer reference exactly after every swap.
contract ReplayTest is Test {
    function test_replayMatchesPythonReference() public {
        MockERC20 weth = new MockERC20();
        MockERC20 usdc = new MockERC20();
        VolFeePool pool = new VolFeePool(IERC20(address(weth)), IERC20(address(usdc)), 0.03e18);
        weth.mint(address(this), 1e30);
        usdc.mint(address(this), 1e36);
        weth.approve(address(pool), type(uint256).max);
        usdc.approve(address(pool), type(uint256).max);
        vm.warp(1);
        pool.addLiquidity(1000e18, 2_000_000e18);

        string memory j = vm.readFile("replay/trades.json");
        uint256[] memory t = vm.parseJsonUintArray(j, ".t");
        uint256[] memory dir = vm.parseJsonUintArray(j, ".dir");
        uint256[] memory amt = vm.parseJsonUintArray(j, ".amt");
        uint256[] memory r0 = vm.parseJsonUintArray(j, ".r0");
        uint256[] memory r1 = vm.parseJsonUintArray(j, ".r1");
        uint256[] memory f0 = vm.parseJsonUintArray(j, ".f0");
        uint256[] memory f1 = vm.parseJsonUintArray(j, ".f1");
        uint256[] memory v = vm.parseJsonUintArray(j, ".var");
        uint256[] memory fee = vm.parseJsonUintArray(j, ".fee");
        assertGt(t.length, 100);

        for (uint256 i = 0; i < t.length; i++) {
            vm.warp(t[i]);
            pool.swap(dir[i] == 1, amt[i], 0);
            assertEq(pool.reserve0(), r0[i], "reserve0");
            assertEq(pool.reserve1(), r1[i], "reserve1");
            assertEq(pool.fees0(), f0[i], "fees0");
            assertEq(pool.fees1(), f1[i], "fees1");
            assertEq(pool.varWad(), v[i], "varWad");
            assertEq(pool.feePpm(), fee[i], "feePpm");
        }
    }
}
