"""
ui/trang_khach_hang.py - Cổng khách hàng (không cần đăng nhập):
tra cứu sản phẩm (US-01), tư vấn AI (US-02), định giá máy cũ (US-03), gửi bảo hành/sửa chữa (US-05),
tra cứu trạng thái yêu cầu và gửi đánh giá (FR-12).
"""
import tkinter as tk
from tkinter import ttk

from core import ai, db, serial, services as sv
from ui.widgets import (MAU, FONT_DAM, Trang, Bang, Form, VanBan, the_trang, bao_loi, thong_bao, tien)
from ui.trang_chung import KhungChat
from ui.trang_dich_vu import FormDinhGia, FormDichVu


class TraCuuSanPham(Trang):
    tieu_de = "Tra cứu sản phẩm"
    mo_ta = "Tìm theo tên, mã hoặc thông số; lọc theo danh mục và khoảng giá"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 8))
        self.bien_tk = tk.StringVar()
        o = ttk.Entry(loc, textvariable=self.bien_tk, width=28)
        o.pack(side="left", ipady=2)
        o.bind("<Return>", lambda e: self.tai())
        self.bien_dm = tk.StringVar(value="Tất cả danh mục")
        ttk.Combobox(loc, textvariable=self.bien_dm, values=["Tất cả danh mục"] + db.DANH_MUC, state="readonly",
                     width=18).pack(side="left", padx=6)
        self.bien_gia = tk.StringVar(value="Mọi mức giá")
        self.muc_gia = {"Mọi mức giá": (None, None), "Dưới 1 triệu": (None, 1_000_000),
                        "1 – 5 triệu": (1_000_000, 5_000_000), "5 – 15 triệu": (5_000_000, 15_000_000),
                        "15 – 25 triệu": (15_000_000, 25_000_000), "Trên 25 triệu": (25_000_000, None)}
        ttk.Combobox(loc, textvariable=self.bien_gia, values=list(self.muc_gia), state="readonly", width=14).pack(
            side="left")
        ttk.Button(loc, text="Tìm kiếm", style="Chinh.TButton", command=self.tai).pack(side="left", padx=6)
        self.bang = Bang(self, [("ma_sku", "Mã", 70), ("ten", "Sản phẩm", 320), ("danh_muc", "Danh mục", 130),
                                ("gia_ban", "Giá bán", 120, tien), ("bao_hanh_thang", "Bảo hành (tháng)", 110),
                                ("tong_ton", "Tình trạng", 100, lambda v: "Còn hàng" if v else "Tạm hết")], cao=14)
        self.bang.pack(fill="both", expand=True)
        self.bang.khi_chon(self.xem)
        self.ct = VanBan(self, cao=6)
        self.ct.pack(fill="x", pady=(8, 0))
        self.tai()

    def tai(self):
        dm = self.bien_dm.get()
        mn, mx = self.muc_gia[self.bien_gia.get()]
        rows = sv.tim_san_pham(self.bien_tk.get(), None if dm.startswith("Tất cả") else dm, mn, mx)
        self.bang.nap(rows, tag=lambda r: "xam" if not r["tong_ton"] else None)
        if rows:
            self.ct.ghi(f"Tìm thấy {len(rows)} sản phẩm. Chọn một sản phẩm để xem thông số và tồn kho từng chi nhánh.")
        else:   # AC-01.3
            self.ct.ghi([("Không tìm thấy sản phẩm phù hợp.\n", "do"),
                         "Bạn hãy thử từ khóa khác, chọn danh mục / khoảng giá rộng hơn, hoặc dùng mục "
                         "\"Tư vấn sản phẩm AI\" để được gợi ý theo nhu cầu."])

    def xem(self, sp):
        if not sp:
            return
        ton = "   ".join(f"{r['ten'].replace('Chi nhánh ', '')}: {'còn ' + str(r['so_luong']) if r['so_luong'] else 'hết'}"
                         for r in sv.ton_theo_chi_nhanh(sp["id"]))
        self.ct.ghi([(f"{sp['ten']}  –  {tien(sp['gia_ban'])}\n", "dam"),
                     f"Thông số: {sp['thong_so'] or '—'}\n", f"Bảo hành: {sp['bao_hanh_thang']} tháng\n",
                     (f"Tình trạng hàng theo chi nhánh → {ton}", "xanh")])


class TuVan(Trang):
    tieu_de = "Tư vấn sản phẩm bằng AI"
    mo_ta = "Mô tả nhu cầu bằng lời – AI chỉ gợi ý sản phẩm có thật tại cửa hàng"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        self.bot = ai.TuVanAI()
        KhungChat(self, self.bot.tra_loi, ai.CAU_CHAO,
                  ["Laptop cho sinh viên IT tầm 15 triệu", "PC chơi game 25 triệu", "Chuột không dây văn phòng",
                   "rẻ hơn", "gặp nhân viên"]).pack(fill="both", expand=True)


class DinhGia(Trang):
    tieu_de = "Định giá máy cũ"
    mo_ta = "Nhận khoảng giá thu mua tham khảo trước khi đến cửa hàng"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        FormDinhGia(self).pack(fill="both", expand=True)


class GuiBaoHanh(Trang):
    tieu_de = "Bảo hành - Sửa chữa"
    mo_ta = "Gửi yêu cầu trực tuyến và nhận mã tra cứu"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        FormDichVu(self).pack(fill="both", expand=True)


class TraCuuYeuCau(Trang):
    tieu_de = "Tra cứu yêu cầu"
    mo_ta = "Theo dõi yêu cầu bảo hành (BH...), định giá máy cũ (DG...) hoặc kiểm tra hạn bảo hành bằng serial máy (SN...)"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        the = the_trang(self, padx=16, pady=12)
        the.pack(fill="x")
        self.form = Form(the, [{"khoa": "ma", "nhan": "Mã tra cứu"},
                               {"khoa": "sdt", "nhan": "Số điện thoại đã đăng ký"}], so_cot=2, nen="the")
        self.form.pack(side="left", fill="x", expand=True)
        ttk.Button(the, text="Tra cứu", style="Chinh.TButton", command=self.tra_cuu).pack(side="left", padx=10)
        kq = the_trang(self, padx=16, pady=12)
        kq.pack(fill="both", expand=True, pady=(12, 0))
        self.vb = VanBan(kq, cao=20)
        self.vb.pack(fill="both", expand=True)
        self.vb.ghi("Nhập mã tra cứu và số điện thoại để xem tình trạng xử lý.\n\n"
                    "Kiểm tra bảo hành: nhập SỐ SERIAL máy (in trên hóa đơn / dưới đáy máy, bắt đầu bằng SN) "
                    "và số điện thoại đã dùng khi mua.")

    def tra_cuu(self):
        d = self.form.lay()
        if "".join(d["ma"].split()).upper().startswith("SN"):
            try:
                info = serial.tra_cuu_cho_khach(d["ma"], d["sdt"])
            except ValueError as e:
                self.vb.ghi([(str(e), "do")])
                return
            doan = [("Thông tin bảo hành theo số serial\n\n", "dam"), serial.mo_ta(info, day_du=False) + "\n\n"]
            doan.append(("Máy còn hạn bảo hành. Bạn có thể gửi yêu cầu ở mục Bảo hành - Sửa chữa, nhớ ghi số serial.", "luc")
                        if info["con_bao_hanh"] else
                        ("Máy đã hết hạn bảo hành. Cửa hàng vẫn nhận sửa chữa có phí.", "do"))
            self.vb.ghi(doan)
            return
        try:
            kq = sv.tra_cuu_yeu_cau(d["ma"], d["sdt"])
        except ValueError as e:
            self.vb.ghi([(str(e), "do")])
            return
        yc = kq["yc"]
        if kq["loai"] == "dich_vu":
            doan = [(f"{yc['ma']} – {yc['loai']}: {yc['thiet_bi']}\n", "dam"),
                    ("Trạng thái hiện tại: ", "dam"), (f"{yc['trang_thai']}\n", "xanh"),
                    f"Chi nhánh: {yc['chi_nhanh']} • Gửi lúc {sv.hien_ngay(yc['ngay_tao'])}\n",
                    f"Mô tả: {yc['mo_ta_su_co']}\n\n", ("Đánh giá sơ bộ: ", "dam"), f"{yc['danh_gia_so_bo']}\n"]
            if yc["ket_luan"]:
                doan += [("\nKết luận kỹ thuật: ", "dam"),
                         f"{yc['ket_luan']}{' – chi phí ' + tien(yc['chi_phi']) if yc['chi_phi'] else ''}\n"]
            doan.append(("\nTiến trình xử lý:\n", "dam"))
            for ls in kq["lich_su"]:
                doan.append(f"  {sv.hien_ngay(ls['thoi_gian'])}   {ls['trang_thai']}   {ls['ghi_chu'] or ''}\n")
        else:
            doan = [(f"{yc['ma']} – {yc['loai_thiet_bi']} {yc['hang']} {yc['mau_may']}\n", "dam"),
                    ("Trạng thái: ", "dam"), (f"{yc['trang_thai']}\n", "xanh"),
                    f"Lịch kiểm tra: {sv.hien_ngay(yc['ngay_hen'])} tại {yc['chi_nhanh']}\n"]
            if yc["gia_ai_min"]:
                doan.append(f"Giá tham khảo AI: {tien(yc['gia_ai_min'])} – {tien(yc['gia_ai_max'])} "
                            f"(không phải giá thu mua cuối cùng)\n")
            # AC-04.5: chỉ thông báo giá chính thức sau khi quyết định được ghi nhận
            if yc["trang_thai"] in ("Đã duyệt", "Đã thu mua", "Khách không bán") and yc["gia_chinh_thuc"]:
                doan += [("\nGIÁ THU MUA CHÍNH THỨC: ", "dam"), (tien(yc["gia_chinh_thuc"]) + "\n", "luc")]
                if yc["trang_thai"] == "Đã duyệt":
                    doan.append("Vui lòng đến chi nhánh để hoàn tất giao dịch nếu bạn đồng ý với mức giá này.")
            elif yc["trang_thai"] == "Từ chối":
                doan.append(("\nCửa hàng chưa thể thu mua thiết bị này. " + (yc["ly_do_duyet"] or ""), "do"))
            else:
                doan.append(("\nGiá chính thức sẽ được thông báo sau khi kiểm tra và phê duyệt.", "phu"))
        self.vb.ghi(doan)


class DanhGia(Trang):
    tieu_de = "Đánh giá dịch vụ"
    mo_ta = "Góp ý giúp cửa hàng phục vụ tốt hơn"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        self.cn_map = {c["ten"]: c["id"] for c in sv.ds_chi_nhanh()}
        the = the_trang(self, padx=20, pady=16)
        the.pack(anchor="nw")
        self.sao = {"★★★★★  Rất hài lòng": 5, "★★★★☆  Hài lòng": 4, "★★★☆☆  Bình thường": 3,
                    "★★☆☆☆  Chưa hài lòng": 2, "★☆☆☆☆  Rất không hài lòng": 1}
        self.form = Form(the, [{"khoa": "ho_ten", "nhan": "Họ tên *"}, {"khoa": "sdt", "nhan": "Số điện thoại"},
                               {"khoa": "cn", "nhan": "Chi nhánh *", "loai": "chon", "ds": list(self.cn_map)},
                               {"khoa": "sao", "nhan": "Mức độ hài lòng *", "loai": "chon", "ds": list(self.sao),
                                "mac_dinh": list(self.sao)[0]},
                               {"khoa": "nd", "nhan": "Nội dung *", "loai": "van_ban", "cao": 6, "rong": 56}], nen="the")
        self.form.pack(fill="x")
        ttk.Button(the, text="Gửi đánh giá", style="Chinh.TButton", command=self.gui).pack(anchor="e", pady=(10, 0))

    def gui(self):
        d = self.form.lay()
        try:
            sv.gui_phan_hoi(d["ho_ten"], d["sdt"], self.cn_map.get(d["cn"]), self.sao.get(d["sao"], 0), d["nd"])
        except ValueError as e:
            bao_loi(e)
            return
        thong_bao("Cảm ơn bạn đã gửi đánh giá!")
        self.form.xoa()
        self.form.dat({"sao": list(self.sao)[0]})
