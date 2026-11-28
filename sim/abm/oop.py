"""CÁCH 2 — LẬP TRÌNH HƯỚNG ĐỐI TƯỢNG (OOP thuần, chưa dùng thư viện).

Mỗi thành phần là một lớp tự giữ trạng thái của mình:
  BoDoDoLoan (quầy tự đo độ loạn) -> QuayAMM (giá, phí) -> các tác tử
  DanLuotSong, KhachThuong -> ThiTruong (vòng lặp từng khối, sổ sách của LP).
Giống wolf_sheep_grass_oop.py: muốn thêm một loại tác tử chỉ cần viết lớp mới
có hàm buoc(), không phải sửa vòng lặp chính.
"""
import math

from sim.abm.kich_ban import DT, GBAR, GHI_MOI, L, MOI_LAN_DO, NUA_DOI, Q0, tinh_phi
from sim.abm.thu_tuc import luot_song


class BoDoDoLoan:
    """Quầy tự đo độ loạn: trung bình trượt mũ của bình phương độ nhảy giá."""

    def __init__(self, sigma0):
        self.tau = MOI_LAN_DO * DT
        self.lam = 0.5 ** (self.tau / NUA_DOI)
        self.var = sigma0 ** 2
        self.gia_lan_truoc = None
        self.i = 0

    def cap_nhat(self, p):
        if self.gia_lan_truoc is None:
            self.gia_lan_truoc = p
        if self.i % MOI_LAN_DO == 0 and self.i > 0:
            r = math.log(p / self.gia_lan_truoc)
            self.var = self.lam * self.var + (1 - self.lam) * r * r / self.tau
            self.gia_lan_truoc = p
        self.i += 1
        return math.sqrt(self.var)


class QuayAMM:
    """Quầy x*y = L^2. Không phải tác tử: là môi trường mà tác tử giao dịch cùng."""

    def __init__(self, gia0, sigma0, kieu):
        self.p, self.kieu, self.phi = gia0, kieu, 0.0
        self.bo_do = BoDoDoLoan(sigma0)

    def dat_phi(self):
        self.phi = tinh_phi(self.kieu, self.bo_do.cap_nhat(self.p))

    def gia_tri(self, S):
        return L * math.sqrt(self.p) + S * L / math.sqrt(self.p)


class DanLuotSong:
    def __init__(self, thi_truong):
        self.tt = thi_truong
        self.tien_loi = 0.0

    def buoc(self):
        q, S = self.tt.quay, self.tt.S
        V = q.gia_tri(S)
        q.p, loi, phi = luot_song(q.p, S, q.phi)
        self.tien_loi += loi / V
        self.tt.lp_mat += loi / V
        self.tt.lp_phi_luot += phi / V


class KhachThuong:
    """Một khách đại diện cho một phần (ty_trong) dòng giao dịch của khách thường."""

    def __init__(self, thi_truong, ty_trong):
        self.tt, self.ty_trong = thi_truong, ty_trong

    def buoc(self):
        g = self.tt.quay.phi
        self.tt.lp_phi_khach += self.ty_trong * g * Q0 * math.exp(-g / GBAR) * DT


class ThiTruong:
    def __init__(self, gia, sigma0, kieu, so_khach=10):
        self.gia, self.S = gia, gia[0]
        self.quay = QuayAMM(gia[0], sigma0, kieu)
        self.lp_mat = self.lp_phi_luot = self.lp_phi_khach = 0.0
        self.tac_tu = [DanLuotSong(self)] + [KhachThuong(self, 1 / so_khach) for _ in range(so_khach)]
        self.ts_loi, self.ts_phi = [], []

    def buoc(self, i):
        self.S = self.gia[i + 1]
        self.quay.dat_phi()
        for a in self.tac_tu:          # dân lướt sóng đứng đầu danh sách
            a.buoc()
        if (i + 1) % GHI_MOI == 0:
            self.ts_loi.append(self.lp_phi_khach - self.lp_mat)
            self.ts_phi.append(self.quay.phi)

    def chay(self):
        for i in range(len(self.gia) - 1):
            self.buoc(i)
        return dict(mat=self.lp_mat, phi_luot=self.lp_phi_luot, phi_khach=self.lp_phi_khach,
                    loi_rong=self.lp_phi_khach - self.lp_mat, ts_loi=self.ts_loi, ts_phi=self.ts_phi)


def chay(gia, sigma0, kieu, so_khach=10):
    return ThiTruong(gia, sigma0, kieu, so_khach).chay()
