"""
ui/trang_kho.py - Sản phẩm (FR-02, US-01) và Tồn kho theo chi nhánh (FR-03, US-06) kèm cảnh báo AI.
"""
import tkinter as tk
from tkinter import ttk, filedialog

from core import auth, db, serial, services as sv
from ui.widgets import (MAU, FONT_DAM, Trang, Bang, VanBan, hop_thoai_form, hop_van_ban, thong_bao, bao_loi, tien)
from ui.anh import anh_san_pham, dinh_dang_cho_phep, luu_anh_tai_len


class SanPham(Trang):
    tieu_de = "Sản phẩm"
    mo_ta = "Tra cứu theo tên, mã, thông số; lọc theo danh mục và khoảng giá"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        self.sua_duoc = auth.co_quyen(self.user, "sua_san_pham")
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 8))
        self.bien_tk = tk.StringVar()
        o = ttk.Entry(loc, textvariable=self.bien_tk, width=26)
        o.pack(side="left", ipady=2)
        o.bind("<Return>", lambda e: self.tai())
        self.bien_dm = tk.StringVar(value="Tất cả danh mục")
        ttk.Combobox(loc, textvariable=self.bien_dm, values=["Tất cả danh mục"] + db.DANH_MUC, state="readonly",
                     width=18).pack(side="left", padx=6)
        ttk.Label(loc, text="Giá từ").pack(side="left")
        self.bien_min, self.bien_max = tk.StringVar(), tk.StringVar()
        ttk.Entry(loc, textvariable=self.bien_min, width=12).pack(side="left", padx=3)
        ttk.Label(loc, text="đến").pack(side="left")
        ttk.Entry(loc, textvariable=self.bien_max, width=12).pack(side="left", padx=3)
        self.bien_ngung = tk.IntVar(value=0)
        if self.sua_duoc:
            ttk.Checkbutton(loc, text="Hiện cả SP ngừng bán", variable=self.bien_ngung, command=self.tai).pack(
                side="left", padx=6)
        ttk.Button(loc, text="Tìm", style="Chinh.TButton", command=self.tai).pack(side="left", padx=4)
        if self.sua_duoc:
            ttk.Button(self.thanh_cong_cu, text="+ Thêm phiên bản", style="Chinh.TButton",
                       command=lambda: self.form()).pack(side="left", padx=3)
            ttk.Button(self.thanh_cong_cu, text="Sửa", command=self.sua).pack(side="left", padx=3)
            ttk.Button(self.thanh_cong_cu, text="Đổi ảnh...", command=self.doi_anh).pack(side="left", padx=3)
            ttk.Button(self.thanh_cong_cu, text="Ngừng / mở bán", command=self.doi_trang_thai).pack(side="left", padx=3)
        cot = [("ma_sku", "Mã SKU", 95), ("ten", "Tên phiên bản", 380), ("danh_muc", "Phân khúc", 150),
               ("thuong_hieu", "Hãng", 70), ("gia_niem_yet", "Giá niêm yết", 105, lambda v: tien(v) if v else "—"),
               ("gia_ban", "Giá bán", 105, tien)]
        if self.sua_duoc:
            cot.append(("gia_von", "Giá vốn", 110, tien))
        cot += [("bao_hanh_thang", "BH (tháng)", 75), ("tong_ton", "Tổng tồn", 70),
                ("dang_ban", "Trạng thái", 90, lambda v: "Đang bán" if v else "Ngừng bán")]
        self.bang = Bang(self, cot, cao=15)
        self.bang.pack(fill="both", expand=True)
        self.bang.khi_chon(self.xem)
        duoi = tk.Frame(self, bg=MAU["the"])
        duoi.pack(fill="x", pady=(8, 0))
        self.lbl_anh = tk.Label(duoi, bg=MAU["the"])
        self.lbl_anh.pack(side="left", padx=8, pady=6)
        self.ct = VanBan(duoi, cao=7)
        self.ct.pack(side="left", fill="both", expand=True)
        self.tai()

    def doi_anh(self):
        sp = self.bang.chon()
        if not sp:
            bao_loi("Hãy chọn sản phẩm cần đổi ảnh.")
            return
        file = filedialog.askopenfilename(title=f"Chọn ảnh cho {sp['ten']}", filetypes=dinh_dang_cho_phep())
        if not file:
            return
        try:
            sv.cap_nhat_anh_san_pham(self.user, sp["id"], luu_anh_tai_len(file, sp["ma_sku"]))
        except (ValueError, PermissionError, OSError) as e:
            bao_loi(e)
            return
        thong_bao("Đã cập nhật ảnh sản phẩm.")
        self.tai()

    def tai(self):
        dm = self.bien_dm.get()
        try:
            mn = sv.doc_so(self.bien_min.get(), "Giá từ", 0, cho_phep_trong=True)
            mx = sv.doc_so(self.bien_max.get(), "Giá đến", 0, cho_phep_trong=True)
        except ValueError as e:
            bao_loi(e)
            return
        rows = sv.tim_san_pham(self.bien_tk.get(), None if dm.startswith("Tất cả") else dm, mn, mx,
                               chi_dang_ban=not self.bien_ngung.get())
        self.bang.nap(rows, tag=lambda r: "xam" if not r["dang_ban"] else ("do" if r["tong_ton"] == 0 else None))
        # AC-01.3: không có kết quả thì thông báo rõ ràng
        self.ct.ghi("Không tìm thấy sản phẩm phù hợp. Hãy thử từ khóa khác hoặc nới khoảng giá." if not rows
                    else f"Tìm thấy {len(rows)} sản phẩm. Chọn một dòng để xem thông số và tồn kho từng chi nhánh.")

    def xem(self, sp):
        if not sp:
            return
        self.lbl_anh.configure(image=anh_san_pham(sp.get("anh"), 120))
        ton = "   ".join(f"{r['ten'].replace('Chi nhánh ', '')}: {r['so_luong']}" for r in sv.ton_theo_chi_nhanh(sp["id"]))
        self.ct.ghi([(f"{sp['ten']}  ({sp['ma_sku']})\n", "dam"),
                     f"Thông số: {sp['thong_so'] or '—'}\n",
                     f"Phù hợp nhu cầu: {sp['nhu_cau'] or '—'}      Nhà cung cấp: {sp['nha_cung_cap'] or '—'}\n",
                     (f"Tồn kho theo chi nhánh → {ton}", "xanh")])

    def form(self, sp=None):
        ncc = {r["ten"]: r["id"] for r in sv.ds_nha_cung_cap()}
        ncc_ten = next((t for t, i in ncc.items() if sp and i == sp["nha_cung_cap_id"]), "")

        def luu(d):
            d["nha_cung_cap_id"] = ncc.get(d.pop("ncc"))
            sv.luu_san_pham(self.user, d, sp["id"] if sp else None)
        g = (lambda k: (sp[k] or "") if sp else "")
        if hop_thoai_form(self, "Sửa phiên bản laptop" if sp else "Thêm phiên bản laptop", [
                {"khoa": "ma_sku", "nhan": "Mã SKU *", "mac_dinh": g("ma_sku")},
                {"khoa": "dong_may", "nhan": "Mã dòng máy", "mac_dinh": g("dong_may")},
                {"khoa": "ten_dong", "nhan": "Tên dòng máy", "mac_dinh": g("ten_dong"), "rong": 40},
                {"khoa": "danh_muc", "nhan": "Phân khúc *", "loai": "chon", "ds": db.DANH_MUC, "mac_dinh": g("danh_muc")},
                {"khoa": "thuong_hieu", "nhan": "Hãng", "loai": "chon", "ds": db.THUONG_HIEU,
                 "mac_dinh": g("thuong_hieu")},
                {"khoa": "cpu", "nhan": "CPU", "mac_dinh": g("cpu")},
                {"khoa": "ram", "nhan": "RAM", "mac_dinh": g("ram")},
                {"khoa": "ssd", "nhan": "SSD", "mac_dinh": g("ssd")},
                {"khoa": "gpu", "nhan": "Card đồ họa rời", "mac_dinh": g("gpu")},
                {"khoa": "man_hinh", "nhan": "Màn hình", "mac_dinh": g("man_hinh")},
                {"khoa": "mau", "nhan": "Màu", "loai": "chon", "ds": list(db.MAU_HEX), "mac_dinh": g("mau")},
                {"khoa": "ten", "nhan": "Tên đầy đủ", "mac_dinh": g("ten"), "rong": 40},
                {"khoa": "gia_niem_yet", "nhan": "Giá niêm yết (đ)", "mac_dinh": g("gia_niem_yet")},
                {"khoa": "gia_ban", "nhan": "Giá bán (đ) *", "mac_dinh": g("gia_ban")},
                {"khoa": "gia_von", "nhan": "Giá vốn (đ)", "mac_dinh": g("gia_von")},
                {"khoa": "bao_hanh_thang", "nhan": "Bảo hành (tháng)", "mac_dinh": g("bao_hanh_thang") or 12},
                {"khoa": "thong_so", "nhan": "Thông số đầy đủ", "loai": "van_ban", "cao": 2, "mac_dinh": g("thong_so")},
                {"khoa": "nhu_cau", "nhan": "Phù hợp nhu cầu", "mac_dinh": g("nhu_cau")},
                {"khoa": "ncc", "nhan": "Nhà cung cấp", "loai": "chon", "ds": list(ncc), "mac_dinh": ncc_ten}],
                luu, ghi_chu="Mỗi cấu hình × màu là một mã SKU riêng (có tồn kho riêng). Các SKU cùng mã dòng máy "
                             "hiển thị chung một trang trên cửa hàng online để khách chọn phiên bản. "
                             "Thay đổi giá bán được ghi vào nhật ký (FR-15).", so_cot=2):
            thong_bao("Đã lưu sản phẩm.")
            self.tai()

    def sua(self):
        sp = self.bang.chon()
        if not sp:
            bao_loi("Hãy chọn sản phẩm cần sửa.")
            return
        self.form(sp)

    def doi_trang_thai(self):
        sp = self.bang.chon()
        if not sp:
            bao_loi("Hãy chọn sản phẩm.")
            return
        try:
            sv.doi_trang_thai_kinh_doanh(self.user, sp["id"])
        except PermissionError as e:
            bao_loi(e)
            return
        self.bien_ngung.set(1)
        self.tai()


class TonKho(Trang):
    tieu_de = "Tồn kho"
    mo_ta = "Theo dõi tồn theo chi nhánh, nhập / xuất / chuyển kho, AI cảnh báo sắp hết hàng"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        pv = auth.pham_vi_chi_nhanh(self.user)
        self.cn_map = {c["ten"]: c["id"] for c in sv.ds_chi_nhanh() if pv is None or c["id"] == pv}
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 8))
        ttk.Label(loc, text="Chi nhánh:").pack(side="left")
        self.bien_cn = tk.StringVar(value=list(self.cn_map)[0])
        cb = ttk.Combobox(loc, textvariable=self.bien_cn, values=list(self.cn_map), state="readonly", width=22)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self.tai())
        ttk.Label(loc, text="Mức cảnh báo:").pack(side="left", padx=(10, 0))
        self.bien_muc = tk.StringVar(value="Tất cả")
        cb2 = ttk.Combobox(loc, textvariable=self.bien_muc, state="readonly", width=14,
                           values=["Tất cả", "Hết hàng", "Sắp hết", "Cần nhập thêm", "Bán chậm", "Ổn định"])
        cb2.pack(side="left", padx=6)
        cb2.bind("<<ComboboxSelected>>", lambda e: self.tai())
        if auth.co_quyen(self.user, "giao_dich_kho"):
            for nhan, loai, st in [("Nhập kho", "Nhập kho", "Chinh.TButton"), ("Xuất kho", "Xuất kho", "TButton"),
                                   ("Chuyển kho", "Chuyển kho", "TButton"),
                                   ("Kiểm kê / điều chỉnh", "Điều chỉnh (kiểm kê)", "TButton")]:
                ttk.Button(self.thanh_cong_cu, text=nhan, style=st,
                           command=lambda l=loai: self.giao_dich(l)).pack(side="left", padx=3)
        from ui.trang_dich_vu import hop_tra_cuu_serial
        ttk.Button(self.thanh_cong_cu, text="Tra cứu serial", command=lambda: hop_tra_cuu_serial(self)).pack(
            side="left", padx=3)
        self.lbl = tk.Label(self, bg=MAU["nen"], anchor="w", font=FONT_DAM)
        self.lbl.pack(fill="x")
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, pady=(6, 0))
        t1, t2, t3 = ttk.Frame(nb, padding=6), ttk.Frame(nb, padding=6), ttk.Frame(nb, padding=6)
        nb.add(t1, text="Tồn kho & cảnh báo AI")
        nb.add(t3, text="Số serial từng máy")
        nb.add(t2, text="Lịch sử giao dịch kho")
        self.bang = Bang(t1, [("ma_sku", "Mã", 70), ("ten", "Sản phẩm", 260), ("danh_muc", "Danh mục", 120),
                              ("so_luong", "Tồn", 60), ("muc_toi_thieu", "Tối thiểu", 70),
                              ("toc_do", "Bán TB/ngày", 90, lambda v: f"{v:.2f}"),
                              ("con_ngay", "Dự kiến hết sau", 110, lambda v: "—" if v is None else f"{v:.0f} ngày"),
                              ("de_xuat_nhap", "AI đề xuất nhập", 110, lambda v: v or "—"),
                              ("muc", "Mức cảnh báo", 110)], cao=16)
        self.bang.pack(fill="both", expand=True)
        ttk.Label(t1, text="AI tính tốc độ bán trung bình 30 ngày gần nhất của chi nhánh → số ngày còn bán được và "
                           "lượng nên nhập để đủ bán 30 ngày (cộng mức tồn tối thiểu).", style="Phu.TLabel").pack(
            anchor="w", pady=(6, 0))
        self.lbl_sr = ttk.Label(t3, text="Chọn một sản phẩm ở tab \"Tồn kho\" để xem serial từng máy.",
                                style="Phu.TLabel")
        self.lbl_sr.pack(anchor="w", pady=(0, 6))
        self.bang_sr = Bang(t3, [("so_serial", "Số serial", 150), ("trang_thai", "Trạng thái", 100),
                                 ("ngay_nhap", "Ngày nhập", 130, sv.hien_ngay),
                                 ("ngay_ban", "Ngày bán", 130, lambda v: sv.hien_ngay(v) if v else "—"),
                                 ("ma_don", "Đơn hàng", 90, lambda v: v or "—")], cao=16)
        self.bang_sr.pack(fill="both", expand=True)
        self.bang_sr.khi_nhay_dup(lambda r: hop_tra_cuu_serial(self, r["so_serial"]) if r else None)
        self.bang.khi_chon(self.xem_serial)
        self.bang_ls = Bang(t2, [("thoi_gian", "Thời gian", 130, sv.hien_ngay), ("loai", "Loại", 140),
                                 ("ma_sku", "Mã", 70), ("ten", "Sản phẩm", 240), ("so_luong", "SL (+/-)", 70),
                                 ("ly_do", "Lý do", 200), ("nguoi", "Người thực hiện", 140)], cao=18)
        self.bang_ls.pack(fill="both", expand=True)
        self.tai()

    def cn(self):
        return self.cn_map[self.bien_cn.get()]

    def tai(self):
        rows = sv.ton_kho_chi_nhanh(self.user, self.cn())
        muc = self.bien_muc.get()
        dem = {m: sum(1 for r in rows if r["muc"] == m) for m in ["Hết hàng", "Sắp hết", "Cần nhập thêm"]}
        self.lbl.configure(text=f"{len(rows)} mặt hàng  •  Hết hàng: {dem['Hết hàng']}  •  Sắp hết: {dem['Sắp hết']}"
                                f"  •  Cần nhập thêm: {dem['Cần nhập thêm']}",
                           fg=MAU["do"] if dem["Hết hàng"] + dem["Sắp hết"] else MAU["luc"])
        if muc != "Tất cả":
            rows = [r for r in rows if r["muc"] == muc]
        mau = {"Hết hàng": "do", "Sắp hết": "do", "Cần nhập thêm": "vang", "Bán chậm": "xam"}
        self.bang.nap(rows, tag=lambda r: mau.get(r["muc"]))
        self.bang_ls.nap(sv.lich_su_kho(self.user, self.cn()), khoa_id=None)
        self.xem_serial(None)

    def xem_serial(self, sp):
        if not sp:
            self.bang_sr.nap([], khoa_id="so_serial")
            self.lbl_sr.configure(text="Chọn một sản phẩm ở tab \"Tồn kho\" để xem serial từng máy.")
            return
        rows = serial.ds_serial(self.cn(), sp["id"])
        con = sum(1 for r in rows if r["trang_thai"] == serial.TRONG_KHO)
        self.lbl_sr.configure(text=f"{sp['ten']}: {con} máy trong kho / {len(rows)} serial đã ghi nhận tại chi nhánh. "
                                   "Nhấp đúp một dòng để tra cứu chi tiết.")
        self.bang_sr.nap(rows, khoa_id="so_serial", tag=lambda r: None if r["trang_thai"] == serial.TRONG_KHO else "xam")

    def giao_dich(self, loai):
        sp = self.bang.chon()
        if not sp:
            bao_loi("Hãy chọn sản phẩm trong bảng tồn kho trước.")
            return
        truong = [{"khoa": "sl", "nhan": "Số lượng thực tế đếm được *" if loai.startswith("Điều chỉnh")
                   else "Số lượng *", "mac_dinh": sp["de_xuat_nhap"] if loai == "Nhập kho" and sp["de_xuat_nhap"]
                   else ""}]
        cn_khac = {t: i for t, i in {c["ten"]: c["id"] for c in sv.ds_chi_nhanh()}.items() if i != self.cn()}
        if loai == "Chuyển kho":
            truong.append({"khoa": "den", "nhan": "Chuyển đến chi nhánh *", "loai": "chon", "ds": list(cn_khac)})
        truong.append({"khoa": "ly_do", "nhan": "Lý do / ghi chú" + ("" if loai == "Nhập kho" else " *"), "rong": 40})
        kq = {}
        if hop_thoai_form(self, f"{loai}: {sp['ten']}", truong,
                          lambda d: kq.update(sr=sv.giao_dich_kho(self.user, loai, self.cn(), sp["id"], d["sl"],
                                                                 d["ly_do"], cn_khac.get(d.get("den")))),
                          nut="Xác nhận", ghi_chu=f"Tồn hiện tại: {sp['so_luong']}. Giao dịch được lưu người thực "
                                                  f"hiện, thời gian và lý do (AC-06.4)."):
            sr = kq.get("sr") or []
            if sr:
                hop_van_ban(self, f"Đã ghi nhận {loai.lower()}",
                            f"Đã ghi nhận {loai.lower()} {len(sr)} máy {sp['ten']}.\n\nSố serial "
                            + ("mới cấp (dán tem lên máy):" if loai == "Nhập kho" else "liên quan:") + "\n"
                            + "\n".join("  " + x for x in sr), rong=60, cao=min(22, len(sr) + 6))
            else:
                thong_bao(f"Đã ghi nhận {loai.lower()}.")
            self.tai()
