"""CÁCH 3 — THƯ VIỆN MESA 3.x.

Mở rộng từ vd_mesa2_amm_market.py trong bộ ví dụ MesaBasic của thầy:
  - giữ ý tưởng NoiseTrader (khách thường) + Arbitrageur (dân lướt sóng) quanh một quầy AMM;
  - thêm: phí tự đổi theo độ loạn (quầy tự đo từ giá của chính nó), đo khoản LP bị
    lấy mất (LVR) tách khỏi phí, nhiều dân lướt sóng cạnh tranh, và DataCollector.

Thứ tự trong một khối: giá sàn lớn đổi -> quầy đặt phí -> shuffle_do("step").
Xáo thứ tự tác tử mỗi khối KHÔNG đổi kết quả tổng, vì khách thường không làm lệch
giá quầy (mua bán cân bằng trong khối) và chỉ dân lướt sóng nào hành động trước
mới có lời; những người sau thấy giá đã ở mép vùng phí nên đứng ngoài.
"""
import math

import mesa

from sim.abm.kich_ban import DT, GBAR, GHI_MOI, L, Q0
from sim.abm.oop import QuayAMM
from sim.abm.thu_tuc import luot_song


class DanLuotSong(mesa.Agent):
    def __init__(self, model):
        super().__init__(model)
        self.tien_loi = 0.0
        self.so_lan = 0

    def step(self):
        q, S = self.model.quay, self.model.S
        V = q.gia_tri(S)
        q.p, loi, phi = luot_song(q.p, S, q.phi)
        if loi > 0:
            self.so_lan += 1
        self.tien_loi += loi / V
        self.model.lp_mat += loi / V
        self.model.lp_phi_luot += phi / V


class KhachThuong(mesa.Agent):
    def __init__(self, model, ty_trong):
        super().__init__(model)
        self.ty_trong = ty_trong

    def step(self):
        g = self.model.quay.phi
        self.model.lp_phi_khach += self.ty_trong * g * Q0 * math.exp(-g / GBAR) * DT


class ThiTruongMesa(mesa.Model):
    def __init__(self, gia, sigma0, kieu, so_khach=10, so_luot_song=3, seed=7):
        super().__init__(rng=seed)
        self.gia, self.S, self.i = gia, gia[0], 0
        self.quay = QuayAMM(gia[0], sigma0, kieu)
        self.lp_mat = self.lp_phi_luot = self.lp_phi_khach = 0.0
        for _ in range(so_luot_song):
            DanLuotSong(self)
        for _ in range(so_khach):
            KhachThuong(self, 1 / so_khach)
        self.datacollector = mesa.DataCollector(model_reporters={
            "gio": lambda m: m.i * DT * 24,
            "loi_rong_LP": lambda m: m.lp_phi_khach - m.lp_mat,
            "phi": lambda m: m.quay.phi,
            "gia_quay": lambda m: m.quay.p,
            "gia_san_lon": lambda m: m.S,
        })

    def step(self):
        self.S = self.gia[self.i + 1]
        self.quay.dat_phi()
        self.agents.shuffle_do("step")
        self.i += 1
        if self.i % GHI_MOI == 0:
            self.datacollector.collect(self)
        if self.i == len(self.gia) - 1:
            self.running = False


def chay(gia, sigma0, kieu, so_khach=10, so_luot_song=3, seed=7):
    m = ThiTruongMesa(gia, sigma0, kieu, so_khach, so_luot_song, seed)
    while m.running:
        m.step()
    df = m.datacollector.get_model_vars_dataframe()
    return dict(mat=m.lp_mat, phi_luot=m.lp_phi_luot, phi_khach=m.lp_phi_khach,
                loi_rong=m.lp_phi_khach - m.lp_mat, ts_loi=list(df["loi_rong_LP"]),
                ts_phi=list(df["phi"]), model=m)
