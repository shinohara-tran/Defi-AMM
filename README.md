# VolFee-AMM: phí giờ cao điểm cho sàn AMM

Bài tập lớn học phần Tiền số và công nghệ Blockchain, Học viện Công nghệ Bưu chính Viễn thông.
Nhóm 17, lớp INT14135-20261-01: Trần Minh Hoàng (B23DCTC044), Nguyễn Đức Huy Hoàng (B23DCTC042). Giảng viên: TS Lâm Đức Dương.

Sàn AMM kiểu Uniswap báo giá theo công thức nên luôn chậm hơn thị trường một nhịp. Mỗi lần giá ETH ngoài sàn lớn đổi, bot lướt sóng mua rẻ ở quầy và bán lại, phần chênh lấy từ tiền của người góp vốn (LP). Khoản này gọi là LVR và tăng theo bình phương độ biến động. Repo này mô phỏng một cơ chế phí tự tăng khi giá loạn (sàn 0,3%, trần 2%, phí bằng độ biến động quầy tự đo chia 15) và viết cơ chế đó thành hợp đồng Solidity.

Kết quả chính, chi tiết trong báo cáo:

- Mô phỏng khớp công thức LVR = σ²V/8 với sai số dưới 0,2%.
- Trên giá ETH/USDT từng phút của 4 tháng, phí giờ cao điểm không thua phí cố định 0,3% tháng nào. Tháng 5/2021, LP lỗ 1,9 triệu thay vì 9,5 triệu đồng trên mỗi 1 tỷ góp vốn.
- Khi giá sập thẳng một chiều, cơ chế thua phí cố định một khoản nhỏ.
- Hợp đồng qua 8 bài kiểm thử Foundry, trong đó có phát lại 704 giao dịch khớp với Python.

Web demo (chạy lại mọi con số trong trình duyệt): https://claude.ai/artifact/KumHrjjUjWavct91pHGQtH

Mã nguồn: https://github.com/shinohara-tran/Defi-AMM

## Cài đặt

Cần Python 3.10 trở lên.

```bash
pip install -r requirements.txt
```

Phần hợp đồng cần thêm Foundry: https://book.getfoundry.sh/getting-started/installation

Thí nghiệm E6 cần 4 tệp giá từ https://data.binance.vision, thư mục `data/spot/monthly/klines/ETHUSDT/1m/`:
`ETHUSDT-1m-2021-05.zip`, `ETHUSDT-1m-2022-05.zip`, `ETHUSDT-1m-2022-11.zip`, `ETHUSDT-1m-2023-07.zip`.
Đặt chúng trong thư mục `data/` nằm cạnh thư mục repo (tức `../data`). Không cần giải nén. Mã SHA256 của 4 tệp em dùng nằm ở `data/SHA256SUMS.txt`.

## Chạy

Mọi lệnh chạy từ thư mục gốc của repo. Chạy E4 trước E3, E5 và E6 vì ba thí nghiệm này đọc hệ số η* do E4 chọn.

```bash
python -m pytest -q sim/tests            # 8 bài kiểm thử, vài giây
python -m sim.experiments.e1             # LVR = σ²/8                 ~10 giây
python -m sim.experiments.e2             # ARB = LVR/(1+η)            ~15 giây
python -m sim.experiments.e4             # phí tối ưu, chọn η*        ~1 phút
python -m sim.experiments.e3             # cú sốc 5 ngày              ~15 giây
python -m sim.experiments.e5             # thao túng, độ trễ          ~10 giây
python -m sim.experiments.e6 ../data     # 4 tháng giá thật           ~5 phút
python -m sim.abm.so_sanh                # thủ tục, OOP, Mesa, vector ~30 giây
```

Hình và CSV ghi vào `sim/figures/`. Hạt giống ngẫu nhiên cố định nên chạy lại cho cùng số.

Hợp đồng (E7):

```bash
python contracts/replay/gen.py                              # sinh 704 giao dịch và trạng thái mong đợi
cd contracts
forge install foundry-rs/forge-std --no-git                 # lần đầu
forge test --gas-report                                     # 8 bài kiểm thử
```

Web demo chạy trên máy:

```bash
cd web
python -m http.server 8000
```

rồi mở http://localhost:8000. Phải mở qua server như trên vì trang tải `eth-1m.json` và `sim.js`; mở thẳng tệp `index.html` thì trình duyệt sẽ chặn.

## Cấu trúc

| Đường dẫn | Nội dung |
| --- | --- |
| `sim/prices.py` | Giá GBM (khối cố định, khối Poisson, đổi chế độ), đọc nến Binance, cầu Brown xuống khối 12 giây |
| `sim/amm.py` | Quầy tích không đổi: quỹ dự trữ, giá trị quầy |
| `sim/agents.py` | Dân lướt sóng kéo giá quầy về mép vùng phí |
| `sim/noise.py` | Khách thường: lượng giao dịch Q(γ) = q₀·e^(−γ/ḡ) |
| `sim/policy.py` | Các kiểu phí (cố định, bậc thang, giờ cao điểm) và bộ đo độ biến động EWMA |
| `sim/market.py` | Vòng lặp vector hoá: đo, đặt phí, lướt sóng, khách thường; có kênh thao túng |
| `sim/theory.py` | Công thức đóng: LVR, η, ARB |
| `sim/abm/` | Cùng mô hình viết theo 3 cách: thủ tục, OOP, Mesa 3 (mở rộng từ ví dụ MesaBasic của thầy) |
| `sim/experiments/` | Thí nghiệm E1 đến E6 |
| `sim/tests/` | Kiểm thử pytest |
| `contracts/src/VolFeePool.sol` | Hợp đồng quầy có phí giờ cao điểm và bộ đo trên chuỗi |
| `contracts/test/` | Kiểm thử Foundry: mức sàn, trần, chống trượt giá, fuzz, phát lại E7 |
| `web/` | Trang web demo (HTML, JavaScript chạy trong Web Worker, giá ETH 19/5/2021) |

Đơn vị trong mô phỏng: thời gian tính bằng ngày, σ theo 1/√ngày, kết quả theo bps giá trị quầy (1 bps trên 1 tỷ đồng = 100.000 đồng).

## Giới hạn

Độ nhạy phí của khách thường là giả định, chưa ước lượng từ dữ liệu thật. Dân lướt sóng được đặt ở trường hợp xấu nhất cho LP (thấy giá ngay, không tốn gas). Hợp đồng mới kiểm thử trên máy, chưa kiểm toán và chưa triển khai lên mạng thử; không dùng với tiền thật.
