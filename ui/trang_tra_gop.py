"""
ui/trang_tra_gop.py - Quản lý hợp đồng trả góp (tại cửa hàng) và trả sau qua đối tác.
Chủ chuỗi xác nhận từng kỳ đã thu; Quản lý chi nhánh xem được hợp đồng của chi nhánh mình.
"""
import tkinter as tk
from tkinter import ttk

from core import auth, tra_gop, services as sv
from ui.widgets import FONT_DAM, Trang, Bang, VanBan, bao_loi, hoi, thong_bao, thuc_hien, tien


class TraGop(Trang):
    tieu_de = "Trả góp"
    mo_ta = "Trả trước 40% → 12 kỳ × 5% giá trị đơn, không lãi • Trả sau qua đối tác tài chính"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 6))
        self.bien_con_no = tk.BooleanVar(value=True)
        ttk.Checkbutton(loc, text="Chỉ hợp đồng còn nợ", variable=self.bien_con_no, command=self.tai).pack(side="left")
        self.bien_tk = tk.StringVar()
        o = ttk.Entry(loc, textvariable=self.bien_tk, width=24)
        o.pack(side="left", padx=(12, 4))
        o.bind("<Return>", lambda e: self.tai())
        ttk.Button(loc, text="Tìm mã đơn / khách", command=self.tai).pack(side="left")
        self.nut_thu = ttk.Button(loc, text="✔ Xác nhận đã thu kỳ tiếp theo", style="Luc.TButton", command=self.thu)
        self.nut_thu.pack(side="right")
        if not auth.co_quyen(self.user, "xac_nhan_thanh_toan"):
            self.nut_thu.state(["disabled"])
        ttk.Button(loc, text="Mã QR kỳ tiếp theo", command=self.xem_qr).pack(side="right", padx=6)
        self.lbl = ttk.Label(self, font=FONT_DAM)
        self.lbl.pack(anchor="w")
        self.bang = Bang(self, [("ma", "Mã đơn", 85), ("khach_hang", "Khách hàng", 150), ("dien_thoai", "SĐT", 95),
                                ("cccd", "CCCD", 110), ("ten_hinh_thuc", "Hình thức", 110),
                                ("tong_tien", "Giá trị", 105, tien), ("tien_tra_truoc", "Trả trước", 100, tien),
                                ("da_thu", "Đã thu", 105, tien), ("con_lai", "Còn lại", 105, tien),
                                ("ky_tiep_txt", "Kỳ tiếp theo", 170), ("trang_thai", "Trạng thái", 130)], cao=13)
        self.bang.pack(fill="both", expand=True, pady=(4, 0))
        self.bang.khi_chon(self.xem)
        self.ct = VanBan(self, cao=9)
        self.ct.pack(fill="x", pady=(8, 0))
        self.tai()

    def tai(self):
        rows = tra_gop.ds_hop_dong(self.user, self.bien_con_no.get(), self.bien_tk.get())
        qua_han = [r for r in rows if r["trang_thai"] == tra_gop.TT_DANG_GOP and r["qua_han"] > 0]
        self.lbl.configure(text=f"{len(rows)} hợp đồng  •  {len(qua_han)} hợp đồng quá hạn  •  Còn phải thu: "
                                f"{tien(sum(r['con_lai'] for r in rows))}")
        self.bang.nap(rows, tag=lambda r: "do" if r in qua_han else "vang" if r["trang_thai"] in (
            tra_gop.TT_CHO_TRA_TRUOC, tra_gop.TT_CHO_DOI_TAC) else "luc" if r["trang_thai"] in (
            tra_gop.TT_TAT_TOAN, tra_gop.TT_DOI_TAC_DUYET) else "xam" if r["trang_thai"] in (
            tra_gop.TT_HUY, tra_gop.TT_DOI_TAC_TU_CHOI) else None)
        self.ct.ghi("")

    def xem(self, r):
        if not r:
            return
        doan = [(f"{r['ma']} – {r['khach_hang']} ({r['dien_thoai']}) – CCCD {r['cccd'] or 'chưa khai báo'}\n", "dam"),
                f"{r['ten_hinh_thuc']} • {r['trang_thai']} • giá trị {tien(r['tong_tien'])}\n"]
        if r["hinh_thuc"] == "Đối tác":
            doan.append(f"Mã giao dịch đối tác: {r['ma_giao_dich'] or '(chưa có)'}\n")
        elif r["trang_thai"] == tra_gop.TT_CHO_TRA_TRUOC:
            doan.append((f"Chờ khách chuyển trả trước {tien(r['tien_tra_truoc'])} – xác nhận ở màn hình Đơn online.\n",
                         "do"))
        for k in r["ky"]:
            tre = ""
            if k["trang_thai"] != "Đã trả" and k is r["ky_tiep"] and r["qua_han"] > 0:
                tre = f"  – QUÁ HẠN {r['qua_han']} ngày"
            doan.append((f"  Kỳ {k['ky_so']:>2}: hạn {sv.hien_ngay(k['han_tra'])}   {tien(k['so_tien']):>14}   "
                         f"{k['trang_thai']}{(' ' + sv.hien_ngay(k['ngay_tra'])) if k['ngay_tra'] else ''}{tre}\n",
                         "do" if tre else "xanh" if k["trang_thai"] == "Đã trả" else None))
        self.ct.ghi([x if isinstance(x, str) or x[1] else x[0] for x in doan])

    def _chon(self):
        r = self.bang.chon()
        if not r:
            bao_loi("Hãy chọn một hợp đồng.")
        return r

    def thu(self):
        r = self._chon()
        if not r:
            return
        if r["trang_thai"] != tra_gop.TT_DANG_GOP or not r["ky_tiep"]:
            bao_loi(f"Hợp đồng {r['ma']} không có kỳ nào đang chờ thu ({r['trang_thai']}).")
            return
        k = r["ky_tiep"]
        if hoi(f"Đã nhận đủ {tien(k['so_tien'])} kỳ {k['ky_so']}/{r['so_ky']} của đơn {r['ma']}?\n"
               f"(Nội dung chuyển khoản: \"{r['ma']} ky {k['ky_so']:02d}\")"):
            kq = thuc_hien(tra_gop.thu_ky, self.user, r["id"])
            if kq:
                thong_bao(f"Đã ghi nhận kỳ {kq[0]}: {tien(kq[1])}." + (" Hợp đồng đã tất toán, đơn chuyển sang PAID."
                                                                     if kq[2] else ""))
                self.tai()

    def xem_qr(self):
        r = self._chon()
        if r:
            from core import thanh_toan as tt
            from ui.trang_qr import hop_qr_thanh_toan
            info = thuc_hien(tt.qr_cho_don, r["don_hang_id"])
            if info:
                hop_qr_thanh_toan(self, info, nut="Đóng", ghi_chu=info.get("muc", ""))
