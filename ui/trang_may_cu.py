"""
ui/trang_may_cu.py - Màn hình "Kho máy cũ": máy sau thu mua → tân trang & kiểm định → đăng bán / thanh lý,
kèm báo cáo lãi / lỗ từng máy.
"""
import tkinter as tk
from tkinter import ttk

from core import auth, may_cu, services as sv
from ui.widgets import (MAU, FONT_DAM, Trang, Bang, VanBan, hop_thoai_form, thong_bao, bao_loi, tien)

MAU_TT = {may_cu.TT_CHO: "vang", may_cu.TT_KD: "xanh", may_cu.TT_BAN: "luc", may_cu.TT_DA_BAN: "xam",
          may_cu.TT_TL: "xam"}


def _lai(v):
    return "—" if v is None else ("+" if v > 0 else "") + tien(v)


class KhoMayCu(Trang):
    tieu_de = "Kho máy cũ"
    mo_ta = "Thu mua → Chờ tân trang → Đã kiểm định (A/B/C) → Đang bán trên cửa hàng (mục Laptop cũ) → Đã bán / Thanh lý"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        t1, t2 = ttk.Frame(nb, padding=6), ttk.Frame(nb, padding=6)
        nb.add(t1, text="Máy trong kho máy cũ")
        nb.add(t2, text="Lãi / lỗ từng máy")

        loc = ttk.Frame(t1)
        loc.pack(fill="x", pady=(0, 4))
        ttk.Label(loc, text="Trạng thái:").pack(side="left")
        self.bien_tt = tk.StringVar(value="Tất cả")
        cb = ttk.Combobox(loc, textvariable=self.bien_tt, values=["Tất cả"] + may_cu.TRANG_THAI, state="readonly",
                          width=16)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self.tai())
        self.bien_tk = tk.StringVar()
        o = ttk.Entry(loc, textvariable=self.bien_tk, width=22)
        o.pack(side="left", padx=(10, 4))
        o.bind("<Return>", lambda e: self.tai())
        ttk.Button(loc, text="Tìm mã / serial / tên", command=self.tai).pack(side="left")
        nut = ttk.Frame(t1)
        nut.pack(fill="x", pady=(0, 6))
        self.nut_tt = ttk.Button(nut, text="🔧 Tân trang & kiểm định", style="Chinh.TButton", command=self.tan_trang)
        self.nut_tt.pack(side="left")
        self.nut_db = ttk.Button(nut, text="🛒 Đăng bán / đổi giá", style="Luc.TButton", command=self.dang_ban)
        self.nut_db.pack(side="left", padx=6)
        self.nut_tl = ttk.Button(nut, text="Thanh lý", style="Do.TButton", command=self.thanh_ly)
        self.nut_tl.pack(side="left")
        if not auth.co_quyen(self.user, "tan_trang_may_cu"):
            self.nut_tt.state(["disabled"])
        if not auth.co_quyen(self.user, "dang_ban_may_cu"):
            self.nut_db.state(["disabled"])
            self.nut_tl.state(["disabled"])
        self.lbl = ttk.Label(t1, font=FONT_DAM)
        self.lbl.pack(anchor="w")
        self.bang = Bang(t1, [("ma", "Mã", 70), ("so_serial", "Serial", 120), ("ten", "Máy", 190),
                              ("chi_nhanh", "Chi nhánh", 120), ("trang_thai", "Trạng thái", 105),
                              ("phan_loai", "Loại", 45, lambda v: v or "—"),
                              ("gia_thu_mua", "Giá thu mua", 100, tien), ("chi_phi_tan_trang", "Chi phí sửa", 90, tien),
                              ("von", "Giá vốn", 100, tien), ("gia_ban", "Giá bán", 100, lambda v: tien(v) if v else "—"),
                              ("lai_lo", "Lãi / lỗ", 100, _lai)], cao=12)
        self.bang.pack(fill="both", expand=True, pady=(4, 0))
        self.bang.khi_chon(self.xem)
        self.ct = VanBan(t1, cao=9)
        self.ct.pack(fill="x", pady=(8, 0))

        self.lbl_bc = ttk.Label(t2, font=FONT_DAM, justify="left")
        self.lbl_bc.pack(anchor="w", pady=(0, 6))
        self.bang_bc = Bang(t2, [("ma", "Mã", 70), ("ten", "Máy", 210), ("phan_loai", "Loại", 45, lambda v: v or "—"),
                                 ("trang_thai", "Kết quả", 100), ("gia_thu_mua", "Giá thu mua", 105, tien),
                                 ("chi_phi_tan_trang", "Chi phí sửa", 95, tien), ("von", "Giá vốn", 105, tien),
                                 ("thu_ve", "Tiền thu về", 105, tien), ("lai_lo", "Lãi / lỗ", 110, _lai),
                                 ("ma_don_ban", "Đơn bán", 85, lambda v: v or "—")], cao=16)
        self.bang_bc.pack(fill="both", expand=True)
        self.tai()

    # ------------------------------------------------------------------
    def tai(self):
        tt = self.bien_tt.get()
        rows = may_cu.ds_may_cu(self.user, None if tt == "Tất cả" else tt, self.bien_tk.get())
        dem = {t: sum(1 for r in rows if r["trang_thai"] == t) for t in may_cu.TRANG_THAI}
        self.lbl.configure(text="  •  ".join(f"{t}: {n}" for t, n in dem.items() if n) or "Chưa có máy cũ nào.")
        self.bang.nap(rows, tag=lambda r: MAU_TT.get(r["trang_thai"]))
        self.ct.ghi("Chọn một máy để xem chi tiết. Máy mới thu mua tự vào đây với trạng thái \"Chờ tân trang\".")
        bc = may_cu.bao_cao_lai_lo(self.user)
        self.lbl_bc.configure(text=(
            f"Đã bán {bc['so_da_ban']} máy, thanh lý {bc['so_thanh_ly']} máy  •  Vốn {tien(bc['tong_von'])}  •  "
            f"Thu về {tien(bc['tong_thu'])}  •  LÃI / LỖ: {_lai(bc['tong_lai'])}\n"
            f"Theo loại: " + ", ".join(f"{k}: {_lai(v)}" for k, v in bc["theo_loai"].items())
            + f"  •  Còn {bc['so_ton']} máy chưa bán (vốn đang nằm {tien(bc['von_ton'])})"))
        self.bang_bc.nap(bc["may"], tag=lambda r: "luc" if r["lai_lo"] > 0 else "do" if r["lai_lo"] < 0 else None)

    def xem(self, r):
        if not r:
            return
        doan = [(f"{r['ma']} – {r['ten']}  •  Serial {r['so_serial']}  •  {r['trang_thai']}\n", "dam"),
                f"Thu mua từ {r['nguoi_ban'] or '—'} (phiếu {r['ma_thu_mua'] or '—'}) ngày {sv.hien_ngay(r['ngay_nhap'])}"
                f" giá {tien(r['gia_thu_mua'])} • Chi nhánh {r['chi_nhanh'] or '—'}\n",
                f"Cấu hình: {r['cau_hinh'] or '—'}\nTình trạng: {r['tinh_trang'] or '—'}\n"]
        if r["phan_loai"]:
            doan += [(f"{r['phan_loai_mo_ta']}", "xanh"),
                     f" • kiểm định bởi {r['nguoi_kiem_dinh'] or '—'} • chi phí {tien(r['chi_phi_tan_trang'])}"
                     f" ({r['ghi_chu_tan_trang'] or 'không ghi chú'})\n",
                     (f"Giá vốn {tien(r['von'])} → giá bán đề xuất {tien(r['gia_goi_y'])} "
                      f"(lợi nhuận {int(may_cu.LOI_NHUAN[r['phan_loai']] * 100)}% cho loại {r['phan_loai']})\n", "xanh")]
        if r["gia_ban"]:
            doan.append(f"Đăng bán {tien(r['gia_ban'])}, bảo hành {r['bao_hanh_thang']} tháng, "
                        f"từ {sv.hien_ngay(r['ngay_dang_ban'])}\n")
        if r["trang_thai"] == may_cu.TT_DA_BAN:
            doan.append((f"Đã bán trong đơn {r['ma_don_ban']} ngày {sv.hien_ngay(r['ngay_ban'])}: "
                         f"thu {tien(r['thu_ve'])}, lãi/lỗ {_lai(r['lai_lo'])}\n", "luc" if r["lai_lo"] >= 0 else "do"))
        if r["trang_thai"] == may_cu.TT_TL:
            doan.append((f"Thanh lý ({r['hinh_thuc_thanh_ly']}) ngày {sv.hien_ngay(r['ngay_thanh_ly'])}: thu "
                         f"{tien(r['gia_thanh_ly'])}, lãi/lỗ {_lai(r['lai_lo'])} – {r['ly_do_thanh_ly']}\n", "do"))
        self.ct.ghi(doan)

    def _chon(self):
        r = self.bang.chon()
        if not r:
            bao_loi("Hãy chọn một máy trong danh sách.")
        return r

    def tan_trang(self):
        r = self._chon()
        if not r:
            return
        if r["trang_thai"] not in (may_cu.TT_CHO, may_cu.TT_KD):
            bao_loi(f"Máy đang ở trạng thái \"{r['trang_thai']}\", không ghi tân trang được.")
            return
        kq = {}
        if hop_thoai_form(self, f"Tân trang & kiểm định {r['ma']} – {r['ten']}", [
                {"khoa": "chi_phi", "nhan": "Tổng chi phí sửa / tân trang (đ)", "mac_dinh": str(r["chi_phi_tan_trang"] or 0)},
                {"khoa": "loai", "nhan": "Phân loại máy", "loai": "chon", "ds": [may_cu.PHAN_LOAI[k] for k in "ABC"],
                 "mac_dinh": may_cu.PHAN_LOAI.get(r["phan_loai"] or "B"), "rong": 48},
                {"khoa": "ghi_chu", "nhan": "Đã làm gì", "mac_dinh": r["ghi_chu_tan_trang"] or "", "rong": 48},
                {"khoa": "tinh_trang", "nhan": "Tình trạng sau tân trang", "mac_dinh": r["tinh_trang"] or "", "rong": 48}],
                lambda d: kq.update(gia=may_cu.tan_trang(self.user, r["id"], d["chi_phi"], d["loai"].split()[1],
                                                         d["ghi_chu"], d["tinh_trang"])),
                nut="Lưu kiểm định"):
            thong_bao(f"Đã kiểm định {r['ma']}. Giá bán đề xuất: {tien(kq['gia'])}.")
            self.tai()

    def dang_ban(self):
        r = self._chon()
        if not r:
            return
        if r["trang_thai"] not in (may_cu.TT_KD, may_cu.TT_BAN):
            bao_loi("Chỉ đăng bán máy đã tân trang & kiểm định.")
            return
        if hop_thoai_form(self, f"Đăng bán {r['ma']} lên cửa hàng (mục Laptop cũ)", [
                {"khoa": "gia", "nhan": "Giá bán (đ)", "mac_dinh": str(r["gia_ban"] or r["gia_goi_y"])},
                {"khoa": "bh", "nhan": "Bảo hành (tháng)", "mac_dinh": str(r["bao_hanh_thang"] or may_cu.BAO_HANH_MAC_DINH)}],
                lambda d: may_cu.dang_ban(self.user, r["id"], d["gia"], d["bh"]), nut="Đăng bán",
                ghi_chu=f"Giá đề xuất {tien(r['gia_goi_y'])} = vốn {tien(r['von'])} + "
                        f"{int(may_cu.LOI_NHUAN[r['phan_loai']] * 100)}% (loại {r['phan_loai']}). "
                        "Máy hiện ở mục \"Laptop cũ\" trên cửa hàng (tồn kho 1 tại chi nhánh đang giữ máy). "
                        "Bán xong (tại quầy hoặc online) máy tự chuyển \"Đã bán\" và gỡ khỏi cửa hàng."):
            thong_bao(f"Đã đăng bán {r['ma']} trên cửa hàng.")
            self.tai()

    def thanh_ly(self):
        r = self._chon()
        if not r:
            return
        if r["trang_thai"] in (may_cu.TT_DA_BAN, may_cu.TT_TL):
            bao_loi(f"Máy đang ở trạng thái \"{r['trang_thai']}\".")
            return
        if hop_thoai_form(self, f"Thanh lý {r['ma']} – vốn {tien(r['von'])}", [
                {"khoa": "ht", "nhan": "Hình thức", "loai": "chon", "ds": may_cu.HINH_THUC_TL,
                 "mac_dinh": may_cu.HINH_THUC_TL[0]},
                {"khoa": "gia", "nhan": "Số tiền thu về (đ)", "mac_dinh": "0"},
                {"khoa": "ly_do", "nhan": "Lý do *", "rong": 44}],
                lambda d: may_cu.thanh_ly(self.user, r["id"], d["ht"], d["gia"], d["ly_do"]), nut="Thanh lý"):
            self.tai()
