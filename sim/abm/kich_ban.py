"""Kịch bản chung cho 3 cách cài đặt ABM (thủ tục, OOP, Mesa).

Cả 3 bản đọc CÙNG một đường giá sàn lớn sinh sẵn ở đây, nên khác biệt kết quả
(nếu có) chỉ có thể đến từ cách cài đặt, không đến từ số ngẫu nhiên.

Mô hình giống hệt sim/market.py (bản vector hoá dùng cho Monte Carlo):
  mỗi khối 12 giây: quầy đo độ loạn -> đặt phí -> dân lướt sóng -> khách thường.
"""
import numpy as np

from sim.prices import gbm, regimes

DT = 12 / 86400            # 1 khối = 12 giây, tính theo ngày
L = 1.0                    # thanh khoản quầy, x*y = L^2
Q0, GBAR = 0.2, 0.003      # khách thường: lượng giao dịch Q(phí) = Q0*exp(-phí/GBAR) mỗi ngày
MOI_LAN_DO = 25            # quầy ghi giá 25 khối (5 phút) một lần
NUA_DOI = 1 / 24           # số liệu 1 giờ trước còn nửa trọng số
GHI_MOI = 300              # ghi chuỗi thời gian mỗi 300 khối (1 giờ)

# Hai kiểu phí đem so: cố định 0,3% và phí giờ cao điểm (η* = 8, sàn 0,3%, trần 2%)
KIEU_PHI = {
    "co_dinh_0.3": dict(loai="co_dinh", phi=0.003),
    "gio_cao_diem": dict(loai="gio_cao_diem", eta=8.0, san=0.003, tran=0.02),
}


def tinh_phi(kieu, sigma_uoc_luong):
    """Quy tắc đặt phí. Dùng chung cho cả 3 bản để chắc chắn cùng một luật."""
    if kieu["loai"] == "co_dinh":
        return kieu["phi"]
    g = kieu["eta"] * sigma_uoc_luong * np.sqrt(DT / 2)
    return min(max(g, kieu["san"]), kieu["tran"])


def duong_gia(seed=33, so_duong=1, lich=((0.03, 2), (0.10, 1), (0.03, 2))):
    """Cú sốc 5 ngày như thí nghiệm E3: yên 3%, bão 10%, yên 3% (σ theo 1/√ngày).

    Trả về (giá sàn lớn shape (số khối + 1, số đường), σ từng khối).
    """
    sig = regimes(list(lich), DT)
    return gbm(sig, DT, len(sig), so_duong, np.random.default_rng(seed)), sig
