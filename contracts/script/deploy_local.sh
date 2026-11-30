#!/usr/bin/env bash
# Triển khai VolFeePool lên một nút EVM cục bộ (Anvil) và chạy vài giao dịch mẫu.
# Cách chạy (trong thư mục contracts):  anvil &   rồi   bash script/deploy_local.sh
# Khoá dưới đây là tài khoản thử mặc định công khai của Anvil, KHÔNG dùng trên mạng thật.
set -euo pipefail
RPC=${RPC:-http://127.0.0.1:8545}
PK=0xac0974bec39a17e36ba4a6b4d238ff944bacb478cbed5efcae784d7bf4f2ff80
ME=$(cast wallet address --private-key $PK)
SOLC=${SOLC:-}   # đặt SOLC=/đường/dẫn/solc nếu máy không tự tải được trình biên dịch
[ -n "$SOLC" ] && export FOUNDRY_SOLC=$SOLC

# --constructor-args nhận nhiều giá trị nên phải đứng cuối lệnh
deploy() { local c=$1; shift; forge create $c --rpc-url $RPC --private-key $PK --broadcast --json ${1:+--constructor-args "$@"} | python3 -c 'import sys,json;d=json.load(sys.stdin);print(d["deployedTo"],d["transactionHash"])'; }
send()   { cast send "$@" --rpc-url $RPC --private-key $PK --json | python3 -c 'import sys,json;d=json.load(sys.stdin);print(d["transactionHash"],int(d["gasUsed"],16),d["status"])'; }
warp()   { cast rpc evm_increaseTime "$1" --rpc-url $RPC >/dev/null; cast rpc evm_mine --rpc-url $RPC >/dev/null; }
fee()    { cast call $POOL "feePpm()(uint256)" --rpc-url $RPC | awk '{print $1}'; }

read WETH TX_WETH < <(deploy test/MockERC20.sol:MockERC20)
read USDC TX_USDC < <(deploy test/MockERC20.sol:MockERC20)
read POOL TX_POOL < <(deploy src/VolFeePool.sol:VolFeePool $WETH $USDC 30000000000000000)
echo "chain_id      $(cast chain-id --rpc-url $RPC)"
echo "WETH (mock)   $WETH  tx $TX_WETH"
echo "USDC (mock)   $USDC  tx $TX_USDC"
echo "VolFeePool    $POOL  tx $TX_POOL"

for T in $WETH $USDC; do
  send $T "mint(address,uint256)" $ME 1000000000000000000000000000 >/dev/null
  send $T "approve(address,uint256)" $POOL 1000000000000000000000000000 >/dev/null
done
echo "addLiquidity  $(send $POOL 'addLiquidity(uint256,uint256)' 1000000000000000000000 2000000000000000000000000)"
echo "phí ban đầu   $(fee) ppm"

# Thị trường yên: giao dịch nhỏ, mỗi 5 phút một lần
for i in 1 2 3; do
  echo "swap nhỏ $i    $(send $POOL 'swap(bool,uint256,uint256)' true 100000000000000000 0)  -> phí $(fee) ppm"
  warp 300
  echo "swap nhỏ $i'   $(send $POOL 'swap(bool,uint256,uint256)' false 200000000000000000000 0)  -> phí $(fee) ppm"
  warp 300
done
# Giá giật mạnh: giao dịch lớn đổi chiều qua từng chu kỳ 5 phút
for i in 1 2 3; do
  echo "swap lớn $i    $(send $POOL 'swap(bool,uint256,uint256)' true 50000000000000000000 0)  -> phí $(fee) ppm"
  warp 300
  echo "swap lớn $i'   $(send $POOL 'swap(bool,uint256,uint256)' false 100000000000000000000000 0)  -> phí $(fee) ppm"
  warp 300
done
echo "giá cuối      $(cast call $POOL 'price()(uint256)' --rpc-url $RPC | awk '{print $1}')"
echo "phí đang đặt  $(fee) ppm"
