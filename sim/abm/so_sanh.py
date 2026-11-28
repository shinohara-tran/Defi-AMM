"""So sánh 4 cách cài đặt CÙNG một mô hình trên CÙNG một đường giá (cú sốc 5 ngày, E3).

  1. Thủ tục           sim/abm/thu_tuc.py
  2. OOP thuần         sim/abm/oop.py
  3. Mesa 3.x          sim/abm/mesa_model.py
  4. Vector hoá numpy  sim/market.py  (bản dùng cho mọi thí nghiệm E1–E7)

Kiểm tra: 4 bản phải cho cùng tiền lời ròng của LP đến sai số làm tròn máy tính.
Đo: thời gian chạy 1 đường giá, và thời gian ước tính cho 100 đường (Monte Carlo).

Chạy: python -m sim.abm.so_sanh
"""
import inspect
import time

import matplotlib.pyplot as plt
import numpy as np

from sim.abm import mesa_model, oop, thu_tuc
from sim.abm.kich_ban import DT, GBAR, KIEU_PHI, Q0, duong_gia, tinh_phi
from sim.experiments.common import OUT, write_csv
from sim.market import simulate
from sim.policy import fixed, volfee

SO_DUONG_MC = 100
CHINH_SACH_VECTOR = {"co_dinh_0.3": fixed(0.003), "gio_cao_diem": volfee(8.0, DT, gmin=0.003, gmax=0.02)}
TEN = {"thu_tuc": "Thủ tục", "oop": "OOP thuần", "mesa": "Mesa 3.x", "vector": "Vector hoá (numpy)"}


def ban_vector(gia2d, sig, kieu_ten):
    r = simulate(gia2d, DT, CHINH_SACH_VECTOR[kieu_ten], sig, q0=Q0, gbar=GBAR)
    T = (len(gia2d) - 1) * DT
    return dict(loi_rong=float(r["excess"][0] * T), mat=float(r["arb"][0] * T),
                phi_khach=float(r["fee_noise"][0] * T), ts_loi=list(r["ts_excess"]), ts_phi=list(r["ts_gamma"]))


def do_gio(f, lan=3):
    """Chạy `lan` lần, lấy thời gian nhanh nhất để bớt nhiễu của máy."""
    tot = float("inf")
    for _ in range(lan):
        t0 = time.perf_counter()
        kq = f()
        tot = min(tot, time.perf_counter() - t0)
    return kq, tot


def so_dong(module):
    """Số dòng code thật (bỏ dòng trống, chú thích, docstring)."""
    dem, trong_doc = 0, False
    for d in inspect.getsource(module).splitlines():
        s = d.strip()
        if s.startswith('"""'):
            trong_doc = not (s.count('"""') == 2) and not trong_doc
            continue
        if trong_doc or not s or s.startswith("#"):
            continue
        dem += 1
    return dem


def main():
    gia2d, sig = duong_gia(seed=33, so_duong=1)
    gia = [float(v) for v in gia2d[:, 0]]
    s0 = float(sig[0])
    # kiểm tra luật phí dùng chung không lệch luật của bản vector
    assert abs(tinh_phi(KIEU_PHI["gio_cao_diem"], 0.1) - float(CHINH_SACH_VECTOR["gio_cao_diem"](np.array([0.1]), 0)[0])) < 1e-15

    rows, ket_qua = [], {}
    for kieu_ten, kieu in KIEU_PHI.items():
        chay = {
            "thu_tuc": lambda: thu_tuc.chay(gia, s0, kieu),
            "oop": lambda: oop.chay(gia, s0, kieu),
            "mesa": lambda: mesa_model.chay(gia, s0, kieu),
            "vector": lambda: ban_vector(gia2d, sig, kieu_ten),
        }
        for cach, f in chay.items():
            kq, giay = do_gio(f)
            ket_qua[(kieu_ten, cach)] = kq
            rows.append({"kieu_phi": kieu_ten, "cach": cach, "loi_rong_LP_dong_tren_1ty": kq["loi_rong"] * 1e9,
                         "mat_cho_luot_song_dong": kq["mat"] * 1e9, "phi_khach_dong": kq["phi_khach"] * 1e9,
                         "giay_1_duong": giay})
        goc = ket_qua[(kieu_ten, "vector")]["loi_rong"]
        for r in rows:
            if r["kieu_phi"] == kieu_ten:
                r["lech_so_voi_vector_dong"] = r["loi_rong_LP_dong_tren_1ty"] - goc * 1e9

    # thời gian Monte Carlo 100 đường: đo thật cho bản vector, ước tính cho 3 bản lặp từng đường
    gia_mc, sig_mc = duong_gia(seed=33, so_duong=SO_DUONG_MC)
    _, giay_vec_mc = do_gio(lambda: simulate(gia_mc, DT, CHINH_SACH_VECTOR["gio_cao_diem"], sig_mc, q0=Q0, gbar=GBAR))
    for r in rows:
        r["giay_100_duong"] = giay_vec_mc if r["cach"] == "vector" else r["giay_1_duong"] * SO_DUONG_MC
        r["giay_100_duong_la_uoc_tinh"] = r["cach"] != "vector"
    dong = {"thu_tuc": so_dong(thu_tuc), "oop": so_dong(oop), "mesa": so_dong(mesa_model)}
    for r in rows:
        r["so_dong_code"] = dong.get(r["cach"], "")
    write_csv("abm_so_sanh.csv", rows)

    print(f"{'Kiểu phí':<14}{'Cách':<20}{'LP lời ròng (đ/1 tỷ)':>22}{'Lệch vs vector':>16}{'1 đường (s)':>13}{'100 đường (s)':>15}")
    for r in rows:
        print(f"{r['kieu_phi']:<14}{TEN[r['cach']]:<20}{r['loi_rong_LP_dong_tren_1ty']:>22,.2f}"
              f"{r['lech_so_voi_vector_dong']:>16.2e}{r['giay_1_duong']:>13.3f}"
              f"{r['giay_100_duong']:>14.2f}{'*' if r['giay_100_duong_la_uoc_tinh'] else ' '}")
    print("* ước tính = thời gian 1 đường × 100.  Số dòng code:", dong)

    m = ket_qua[("gio_cao_diem", "mesa")]["model"]
    ls = sorted(m.agents_by_type[mesa_model.DanLuotSong], key=lambda a: -a.so_lan)
    print("Mesa: số lần lướt của từng dân lướt sóng (thứ tự bị xáo mỗi khối):", [a.so_lan for a in ls])

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.2))
    gio = np.arange(1, len(ket_qua[("gio_cao_diem", "vector")]["ts_loi"]) + 1)
    kieu_dang = {"thu_tuc": (6, "-"), "oop": (4, "--"), "mesa": (2.5, ":"), "vector": (1, "-")}
    for kieu_ten, nhan in [("co_dinh_0.3", "phí 0,3%"), ("gio_cao_diem", "giờ cao điểm")]:
        for cach, (lw, ls_) in kieu_dang.items():
            a1.plot(gio, np.array(ket_qua[(kieu_ten, cach)]["ts_loi"]) * 1e9 / 1e3, lw=lw, ls=ls_, alpha=0.8,
                    label=f"{TEN[cach]} · {nhan}")
    a1.set_title("4 cách cài đặt chồng khít lên nhau")
    a1.set_xlabel("Giờ"); a1.set_ylabel("LP lời ròng cộng dồn (nghìn đ / 1 tỷ)"); a1.grid(alpha=0.3)
    a1.legend(fontsize=6.5, ncol=2)
    t = [r for r in rows if r["kieu_phi"] == "gio_cao_diem"]
    a2.bar([TEN[r["cach"]] for r in t], [r["giay_100_duong"] for r in t], color=["C0", "C1", "C2", "C3"])
    a2.set_yscale("log"); a2.set_ylabel("Giây (thang log)")
    a2.set_title(f"Thời gian Monte Carlo {SO_DUONG_MC} đường × {len(gia) - 1:,} khối")
    for i, r in enumerate(t):
        a2.text(i, r["giay_100_duong"], f"{r['giay_100_duong']:.1f}s", ha="center", va="bottom", fontsize=8)
    plt.tight_layout()
    plt.savefig(OUT / "abm_so_sanh.png", dpi=140)
    print("Đã lưu", OUT / "abm_so_sanh.png")


if __name__ == "__main__":
    main()
