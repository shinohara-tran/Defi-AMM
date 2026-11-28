"""CÁCH 1 — LẬP TRÌNH THỦ TỤC (không OOP).

Trạng thái là các biến rời (giá quầy, phương sai, tiền cộng dồn...), mỗi việc là
một hàm, vòng for chạy từng khối. Giống boids_no_oop.py của bài giảng: dễ viết,
nhưng khi thêm tác tử mới thì mọi biến dồn vào một hàm lớn.
"""
import math

from sim.abm.kich_ban import DT, GBAR, GHI_MOI, L, MOI_LAN_DO, NUA_DOI, Q0, tinh_phi


def luot_song(p, S, g):
    """Dân lướt sóng kéo giá quầy p về mép vùng phí [S/e^g, S*e^g].
    Trả về (giá quầy mới, tiền lời của dân lướt sóng, phí họ trả cho LP)."""
    eg = math.exp(g)
    if S > p * eg:
        tang, p_moi = True, S / eg      # quầy đang rẻ: mua ETH ở quầy
    elif S < p / eg:
        tang, p_moi = False, S * eg     # quầy đang đắt: bán ETH vào quầy
    else:
        return p, 0.0, 0.0              # lệch chưa quá phí: đứng ngoài
    x0, y0 = L / math.sqrt(p), L * math.sqrt(p)
    x1, y1 = L / math.sqrt(p_moi), L * math.sqrt(p_moi)
    dx, dy = x0 - x1, y1 - y0
    if tang:
        return p_moi, dx * S - dy * eg, dy * (eg - 1)
    return p_moi, -dy + dx * eg * S, -dx * (eg - 1) * S


def chay(gia, sigma0, kieu):
    """gia: danh sách giá sàn lớn của MỘT đường (số khối + 1 phần tử)."""
    tau = MOI_LAN_DO * DT
    lam = 0.5 ** (tau / NUA_DOI)
    var, gia_lan_truoc = sigma0 ** 2, gia[0]
    p = gia[0]
    mat, phi_luot, phi_khach = 0.0, 0.0, 0.0
    ts_loi, ts_phi = [], []
    for i in range(len(gia) - 1):
        S = gia[i + 1]
        # 1) quầy đo độ loạn từ giá của chính nó, 5 phút một lần
        if i % MOI_LAN_DO == 0 and i > 0:
            r = math.log(p / gia_lan_truoc)
            var = lam * var + (1 - lam) * r * r / tau
            gia_lan_truoc = p
        g = tinh_phi(kieu, math.sqrt(var))
        # 2) dân lướt sóng
        V = L * math.sqrt(p) + S * L / math.sqrt(p)
        p, loi, phi = luot_song(p, S, g)
        mat += loi / V
        phi_luot += phi / V
        # 3) khách thường trả phí, lượng giao dịch giảm khi phí tăng
        phi_khach += g * Q0 * math.exp(-g / GBAR) * DT
        if (i + 1) % GHI_MOI == 0:
            ts_loi.append(phi_khach - mat)
            ts_phi.append(g)
    return dict(mat=mat, phi_luot=phi_luot, phi_khach=phi_khach, loi_rong=phi_khach - mat,
                ts_loi=ts_loi, ts_phi=ts_phi)
