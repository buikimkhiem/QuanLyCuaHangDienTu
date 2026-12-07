"""
ui/trang_quan_ly.py - Khuyến mãi (FR-11), Phản hồi (FR-12), Báo cáo + phân tích AI (FR-13, FR-14),
Tài khoản & phân quyền (FR-01), Nhật ký hoạt động (FR-15).
"""
import csv
import tkinter as tk
from tkinter import ttk
from datetime import datetime, timedelta

from core import ai, auth, db, services as sv
from core.voucher import LOAI_VOUCHER
from ui.widgets import (MAU, FONT, FONT_DAM, FONT_NHO, Trang, Bang, VanBan, BieuDoCot, the_trang, the_so_lieu,
                        hop_thoai_form, thong_bao, bao_loi, hoi, tien, tien_ngan)


# ===========================================================================
# FR-11 Khuyến mãi
# ===========================================================================
class KhuyenMai(Trang):
    tieu_de = "Khuyến mãi & voucher"
    mo_ta = "Tạo → Chủ chuỗi phê duyệt → khách lưu vào ví voucher (Kho voucher) → dùng khi đặt hàng"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        u = self.user
        if auth.co_quyen(u, "tao_khuyen_mai"):
            ttk.Button(self.thanh_cong_cu, text="+ Tạo chương trình", style="Chinh.TButton", command=self.tao).pack(
                side="left", padx=3)
            ttk.Button(self.thanh_cong_cu, text="Ngừng áp dụng", command=self.ngung).pack(side="left", padx=3)
        if auth.co_quyen(u, "duyet_khuyen_mai"):
            ttk.Button(self.thanh_cong_cu, text="Duyệt / từ chối", style="Luc.TButton", command=self.duyet).pack(
                side="left", padx=3)
        ttk.Button(self.thanh_cong_cu, text="Kiểm tra voucher", command=self.kiem_tra).pack(side="left", padx=3)
        self.bang = Bang(self, [("ma_voucher", "Mã voucher", 100), ("ten", "Tên chương trình", 210),
                                ("loai", "Loại", 80), ("luot", "Đã phát / tối đa", 105), ("da_dung", "Đã dùng", 65),
                                ("phan_tram_giam", "Giảm (%)", 65), ("giam_toi_da", "Giảm tối đa", 100, tien),
                                ("don_toi_thieu", "Đơn tối thiểu", 110, tien), ("tu_ngay", "Từ ngày", 90, sv.hien_ngay),
                                ("den_ngay", "Đến ngày", 90, sv.hien_ngay), ("hien_thi", "Trạng thái", 110),
                                ("nguoi_tao", "Người tạo", 130), ("nguoi_duyet", "Người duyệt", 130)], cao=18)
        self.bang.pack(fill="both", expand=True)
        ttk.Label(self, text="Người mới: tự vào ví khi khách đăng ký, chỉ dùng cho đơn đầu tiên. Sinh viên: khách xác "
                             "minh sinh viên mới lưu được. Sự kiện: khách tự lưu trong thời gian chương trình đến khi hết "
                             "lượt. Mỗi khách lưu mỗi voucher một lần; dùng xong voucher chuyển sang Đã dùng.",
                  style="Phu.TLabel").pack(anchor="w", pady=(6, 0))
        self.tai()

    def tai(self):
        hn = db.hom_nay()
        rows = []
        for r in sv.ds_khuyen_mai():
            r = dict(r)
            r["hien_thi"] = "Hết hạn" if r["trang_thai"] == "Đang áp dụng" and r["den_ngay"] < hn else r["trang_thai"]
            r["luot"] = f"{r['da_phat']} / {r['so_luong'] if r['so_luong'] else '∞'}"
            rows.append(r)
        mau = {"Chờ duyệt": "vang", "Đang áp dụng": "luc", "Hết hạn": "xam", "Từ chối": "xam", "Ngừng áp dụng": "xam"}
        self.bang.nap(rows, tag=lambda r: mau.get(r["hien_thi"]))

    def tao(self):
        hn = datetime.now()
        if hop_thoai_form(self, "Tạo chương trình khuyến mãi", [
                {"khoa": "ma", "nhan": "Mã voucher *"}, {"khoa": "ten", "nhan": "Tên chương trình *", "rong": 40},
                {"khoa": "loai", "nhan": "Loại voucher *", "loai": "chon", "ds": LOAI_VOUCHER, "mac_dinh": "Sự kiện"},
                {"khoa": "so_luong", "nhan": "Số lượt phát (0 = không giới hạn)", "mac_dinh": 0},
                {"khoa": "pt", "nhan": "Phần trăm giảm *", "mac_dinh": 10},
                {"khoa": "toi_da", "nhan": "Giảm tối đa (đ, 0 = không giới hạn)", "mac_dinh": 500000},
                {"khoa": "toi_thieu", "nhan": "Đơn tối thiểu (đ)", "mac_dinh": 0},
                {"khoa": "tu", "nhan": "Từ ngày *", "mac_dinh": hn.strftime("%d/%m/%Y")},
                {"khoa": "den", "nhan": "Đến ngày *", "mac_dinh": (hn + timedelta(days=30)).strftime("%d/%m/%Y")}],
                lambda d: sv.tao_khuyen_mai(self.user, d["ma"], d["ten"], d["pt"], d["toi_da"], d["toi_thieu"],
                                            d["tu"], d["den"], d["loai"], d["so_luong"]),
                ghi_chu="Chương trình do Quản lý chi nhánh tạo sẽ ở trạng thái Chờ duyệt cho đến khi Chủ chuỗi phê "
                        "duyệt (AC-08.3)."):
            self.tai()

    def _chon(self):
        r = self.bang.chon()
        if not r:
            bao_loi("Hãy chọn một chương trình.")
        return r

    def duyet(self):
        r = self._chon()
        if r and hop_thoai_form(self, f"Phê duyệt {r['ma_voucher']}", [
                {"khoa": "qd", "nhan": "Quyết định", "loai": "chon", "ds": ["Duyệt", "Từ chối"], "mac_dinh": "Duyệt"},
                {"khoa": "ly_do", "nhan": "Lý do / ghi chú", "rong": 40}],
                lambda d: sv.duyet_khuyen_mai(self.user, r["id"], d["qd"] == "Duyệt", d["ly_do"]), nut="Xác nhận"):
            self.tai()

    def ngung(self):
        r = self._chon()
        if r and hoi(f"Ngừng áp dụng voucher {r['ma_voucher']}?"):
            try:
                sv.ngung_khuyen_mai(self.user, r["id"])
            except PermissionError as e:
                bao_loi(e)
            self.tai()

    def kiem_tra(self):
        kq = {}

        def kt(d):
            km, giam = sv.kiem_tra_voucher(d["ma"], sv.doc_so(d["gt"], "Giá trị đơn", 0))
            kq["msg"] = f"Voucher hợp lệ: {km['ten']} – giảm {tien(giam)}"
        if hop_thoai_form(self, "Kiểm tra voucher", [{"khoa": "ma", "nhan": "Mã voucher"},
                                                     {"khoa": "gt", "nhan": "Giá trị đơn (đ)", "mac_dinh": 10000000}],
                          kt, nut="Kiểm tra"):
            thong_bao(kq["msg"])


# ===========================================================================
# FR-12 Phản hồi khách hàng
# ===========================================================================
class PhanHoi(Trang):
    tieu_de = "Phản hồi khách hàng"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 8))
        self.bien_tt = tk.StringVar(value="Tất cả")
        cb = ttk.Combobox(loc, textvariable=self.bien_tt, values=["Tất cả", "Mới", "Đã xử lý"], state="readonly",
                          width=12)
        cb.pack(side="left")
        cb.bind("<<ComboboxSelected>>", lambda e: self.tai())
        self.lbl = ttk.Label(loc, font=FONT_DAM)
        self.lbl.pack(side="left", padx=12)
        if auth.co_quyen(self.user, "xu_ly_phan_hoi"):
            ttk.Button(loc, text="Ghi nhận đã xử lý", style="Chinh.TButton", command=self.xu_ly).pack(side="right")
        self.bang = Bang(self, [("ngay", "Ngày", 90, sv.hien_ngay), ("ho_ten", "Khách hàng", 150),
                                ("chi_nhanh", "Chi nhánh", 150), ("so_sao", "Đánh giá", 90, lambda v: "★" * v + "☆" * (5 - v)),
                                ("noi_dung", "Nội dung", 420), ("trang_thai", "Trạng thái", 80),
                                ("ghi_chu_xu_ly", "Ghi chú xử lý", 200)], cao=18)
        self.bang.pack(fill="both", expand=True)
        self.tai()

    def tai(self):
        tt = self.bien_tt.get()
        rows = sv.ds_phan_hoi(self.user, None if tt == "Tất cả" else tt)
        tb = sum(r["so_sao"] for r in rows) / len(rows) if rows else 0
        self.lbl.configure(text=f"{len(rows)} phản hồi • điểm trung bình {tb:.1f}/5")
        self.bang.nap(rows, tag=lambda r: "do" if r["so_sao"] <= 2 and r["trang_thai"] == "Mới" else
                      ("xam" if r["trang_thai"] == "Đã xử lý" else None))

    def xu_ly(self):
        r = self.bang.chon()
        if not r:
            bao_loi("Hãy chọn một phản hồi.")
            return
        if hop_thoai_form(self, "Xử lý phản hồi", [{"khoa": "gc", "nhan": "Cách xử lý *", "loai": "van_ban", "rong": 44}],
                          lambda d: sv.xu_ly_phan_hoi(self.user, r["id"], d["gc"]),
                          ghi_chu=f"{r['ho_ten']}: \"{r['noi_dung']}\""):
            self.tai()


# ===========================================================================
# FR-13 / FR-14 Báo cáo kinh doanh + phân tích AI
# ===========================================================================
class BaoCao(Trang):
    tieu_de = "Báo cáo & phân tích AI"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        pv = auth.pham_vi_chi_nhanh(self.user)
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 8))
        hn = datetime.now()
        self.bien_tu = tk.StringVar(value=(hn - timedelta(days=29)).strftime("%d/%m/%Y"))
        self.bien_den = tk.StringVar(value=hn.strftime("%d/%m/%Y"))
        ttk.Label(loc, text="Từ").pack(side="left")
        ttk.Entry(loc, textvariable=self.bien_tu, width=11).pack(side="left", padx=4)
        ttk.Label(loc, text="đến").pack(side="left")
        ttk.Entry(loc, textvariable=self.bien_den, width=11).pack(side="left", padx=4)
        for nhan, so in [("7 ngày", 7), ("30 ngày", 30), ("90 ngày", 90)]:
            ttk.Button(loc, text=nhan, command=lambda n=so: self.nhanh(n)).pack(side="left", padx=2)
        if pv is None:
            self.cn_map = {"Toàn chuỗi": None, **{c["ten"]: c["id"] for c in sv.ds_chi_nhanh()}}
            self.bien_cn = tk.StringVar(value="Toàn chuỗi")
            ttk.Combobox(loc, textvariable=self.bien_cn, values=list(self.cn_map), state="readonly", width=20).pack(
                side="left", padx=8)
        else:
            self.cn_map = {self.user["ten_chi_nhanh"]: pv}
            self.bien_cn = tk.StringVar(value=self.user["ten_chi_nhanh"])
            ttk.Label(loc, text=f"  Phạm vi: {self.user['ten_chi_nhanh']}", style="Phu.TLabel").pack(side="left")
        ttk.Button(loc, text="Xem báo cáo", style="Chinh.TButton", command=self.tai).pack(side="left", padx=6)
        ttk.Button(loc, text="Xuất CSV", command=self.xuat).pack(side="right")

        self.hang_kpi = ttk.Frame(self)
        self.hang_kpi.pack(fill="x")
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, pady=(10, 0))
        t1, t2 = ttk.Frame(nb, padding=8), ttk.Frame(nb, padding=8)
        nb.add(t1, text="Tổng quan & nhận xét AI")
        nb.add(t2, text="Chi tiết")
        trai = the_trang(t1, padx=12, pady=8)
        trai.pack(side="left", fill="both", expand=True)
        tk.Label(trai, text="Doanh thu theo ngày  (cột cam: AI dự báo 7 ngày tới)", bg=MAU["the"], font=FONT_DAM).pack(
            anchor="w")
        self.bd = BieuDoCot(trai, cao=260)
        self.bd.pack(fill="both", expand=True)
        phai = the_trang(t1, padx=12, pady=8, width=430)
        phai.pack(side="left", fill="both", padx=(10, 0))
        phai.pack_propagate(False)
        tk.Label(phai, text="✦ Nhận xét của AI (tham khảo)", bg=MAU["the"], fg=MAU["cam"],
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(phai, text="Sinh tự động từ số liệu bên trái – tách biệt với số liệu thực tế (AC-07.5)",
                 bg=MAU["the"], fg=MAU["phu"], font=FONT_NHO).pack(anchor="w")
        self.vb_ai = VanBan(phai, cao=16)
        self.vb_ai.pack(fill="both", expand=True, pady=(6, 0))

        luoi = ttk.Frame(t2)
        luoi.pack(fill="both", expand=True)
        luoi.columnconfigure((0, 1), weight=1)
        luoi.rowconfigure((1, 3), weight=1)
        ttk.Label(luoi, text="Theo chi nhánh", font=FONT_DAM).grid(row=0, column=0, sticky="w")
        ttk.Label(luoi, text="Theo danh mục", font=FONT_DAM).grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.b_cn = Bang(luoi, [("ten", "Chi nhánh", 180), ("so_don", "Số đơn", 70),
                                ("doanh_thu", "Doanh thu", 130, tien)], cao=5)
        self.b_cn.grid(row=1, column=0, sticky="nsew")
        self.b_dm = Bang(luoi, [("danh_muc", "Danh mục", 160), ("so_luong", "SL bán", 70),
                                ("doanh_thu", "Doanh thu", 130, tien)], cao=5)
        self.b_dm.grid(row=1, column=1, sticky="nsew", padx=(10, 0))
        ttk.Label(luoi, text="Top 10 sản phẩm bán chạy", font=FONT_DAM).grid(row=2, column=0, sticky="w", pady=(10, 0))
        ttk.Label(luoi, text="AI: xu hướng nhu cầu (30 ngày gần nhất so với 30 ngày trước)", font=FONT_DAM).grid(
            row=2, column=1, sticky="w", padx=(10, 0), pady=(10, 0))
        self.b_top = Bang(luoi, [("ten", "Sản phẩm", 230), ("so_luong", "SL", 50), ("doanh_thu", "Doanh thu", 120, tien)],
                          cao=8)
        self.b_top.grid(row=3, column=0, sticky="nsew")
        self.b_xh = Bang(luoi, [("ten", "Sản phẩm", 230), ("ky_truoc", "Kỳ trước", 70), ("ky_nay", "Kỳ này", 70),
                                ("thay_doi", "Thay đổi", 80, lambda v: f"{v:+.0%}")], cao=8)
        self.b_xh.grid(row=3, column=1, sticky="nsew", padx=(10, 0))
        ttk.Label(t2, text="Định nghĩa (BR-07): Doanh thu = tổng tiền đơn Hoàn thành sau giảm giá; Lợi nhuận gộp = "
                           "Doanh thu − giá vốn hàng đã bán (giá vốn tại thời điểm bán).", style="Phu.TLabel").pack(
            anchor="w", pady=(8, 0))
        self.bc = None
        self.tai()

    def nhanh(self, so_ngay):
        hn = datetime.now()
        self.bien_tu.set((hn - timedelta(days=so_ngay - 1)).strftime("%d/%m/%Y"))
        self.bien_den.set(hn.strftime("%d/%m/%Y"))
        self.tai()

    def tai(self):
        try:
            bc = sv.bao_cao_kinh_doanh(self.user, self.bien_tu.get(), self.bien_den.get(),
                                       self.cn_map.get(self.bien_cn.get()))
        except (ValueError, PermissionError) as e:
            bao_loi(e)
            return
        self.bc = bc
        for w in self.hang_kpi.winfo_children():
            w.destroy()
        loi_nhuan_pt = f"biên {bc['loi_nhuan_gop'] / bc['doanh_thu']:.1%}" if bc["doanh_thu"] else ""
        for i, (td, gt, mau, gc) in enumerate([
                ("Doanh thu", tien_ngan(bc["doanh_thu"]), MAU["xanh"], f"giảm giá {tien_ngan(bc['giam_gia'])}"),
                ("Số đơn hoàn thành", str(bc["so_don"]), MAU["luc"], f"{bc['so_huy']} đơn đã hủy"),
                ("Giá trị TB / đơn", tien_ngan(bc["gia_tri_tb"]), MAU["cam"], ""),
                ("Lợi nhuận gộp", tien_ngan(bc["loi_nhuan_gop"]), MAU["luc"], loi_nhuan_pt),
                ("Mặt hàng hết / sắp hết", str(bc["so_mat_hang_sap_het"]), MAU["do"], "AI cảnh báo tồn kho")]):
            the_so_lieu(self.hang_kpi, td, gt, mau, gc).grid(row=0, column=i, sticky="nsew",
                                                             padx=(0 if i == 0 else 10, 0))
            self.hang_kpi.columnconfigure(i, weight=1)
        nd = bc["theo_ngay"] + bc["du_bao"]
        self.bd.dat([d[8:10] + "/" + d[5:7] for d, _ in nd], [v for _, v in nd],
                    [False] * len(bc["theo_ngay"]) + [True] * len(bc["du_bao"]))
        self.vb_ai.ghi(sum([[("• ", "xanh"), x + "\n\n"] for x in bc["nhan_xet_ai"]], []) +
                       [("Nhận xét do thuật toán sinh ra từ dữ liệu báo cáo, chỉ mang tính tham khảo; quyết định kinh "
                         "doanh do người quản lý đưa ra.", "phu")])
        self.b_cn.nap(bc["theo_chi_nhanh"], khoa_id="ten")
        self.b_dm.nap(bc["theo_danh_muc"], khoa_id="danh_muc")
        self.b_top.nap(bc["top_sp"], khoa_id="ma_sku")
        self.b_xh.nap(bc["xu_huong"], khoa_id=None,
                      tag=lambda r: "luc" if r["thay_doi"] >= 0.3 else ("do" if r["thay_doi"] <= -0.3 else None))

    def xuat(self):
        if not self.bc:
            return
        ten = db.THU_MUC_DATA / f"bao_cao_{self.bc['tu_ngay']}_{self.bc['den_ngay']}.csv"
        with open(ten, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["BÁO CÁO KINH DOANH", sv.hien_ngay(self.bc["tu_ngay"]), sv.hien_ngay(self.bc["den_ngay"]),
                        self.bien_cn.get()])
            w.writerow(["Doanh thu", self.bc["doanh_thu"]])
            w.writerow(["Số đơn", self.bc["so_don"]])
            w.writerow(["Lợi nhuận gộp", self.bc["loi_nhuan_gop"]])
            w.writerow([])
            w.writerow(["Ngày", "Doanh thu"])
            w.writerows(self.bc["theo_ngay"])
            w.writerow([])
            w.writerow(["Mã SKU", "Sản phẩm", "Số lượng", "Doanh thu"])
            w.writerows([[r["ma_sku"], r["ten"], r["so_luong"], r["doanh_thu"]] for r in self.bc["top_sp"]])
            w.writerow([])
            w.writerow(["Nhận xét AI (tham khảo)"])
            w.writerows([[x] for x in self.bc["nhan_xet_ai"]])
        thong_bao(f"Đã xuất báo cáo ra file:\n{ten}\n\nCó thể mở bằng Excel.")


# ===========================================================================
# FR-01 Tài khoản & phân quyền
# ===========================================================================
class TaiKhoan(Trang):
    tieu_de = "Tài khoản & phân quyền"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        ttk.Button(self.thanh_cong_cu, text="+ Tạo tài khoản", style="Chinh.TButton", command=self.tao).pack(
            side="left", padx=3)
        ttk.Button(self.thanh_cong_cu, text="Khóa / mở khóa", command=self.khoa).pack(side="left", padx=3)
        ttk.Button(self.thanh_cong_cu, text="Đặt lại mật khẩu", command=self.dat_lai).pack(side="left", padx=3)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        t1, t2 = ttk.Frame(nb, padding=8), ttk.Frame(nb, padding=8)
        nb.add(t1, text="Danh sách tài khoản")
        nb.add(t2, text="Ma trận phân quyền")
        self.bang = Bang(t1, [("ten_dang_nhap", "Tên đăng nhập", 130), ("ho_ten", "Họ tên", 180),
                              ("vai_tro", "Vai trò", 150), ("chi_nhanh", "Chi nhánh", 170),
                              ("hoat_dong", "Trạng thái", 100, lambda v: "Hoạt động" if v else "Đã khóa")], cao=18)
        self.bang.pack(fill="both", expand=True)
        ttk.Label(t1, text="Mật khẩu được băm PBKDF2-SHA256 có muối, không lưu mật khẩu gốc (NFR-04).",
                  style="Phu.TLabel").pack(anchor="w", pady=(6, 0))
        # Ma trận: vai trò × màn hình
        from ui.app import DS_TRANG
        cot = [("vai_tro", "Vai trò", 150)] + [(k, DS_TRANG[k][0], 92) for k in DS_TRANG]
        mt = Bang(t2, cot, cao=8)
        mt.pack(fill="both", expand=True)
        mt.nap([{"vai_tro": vt, **{k: ("✓" if k in auth.MAN_HINH[vt] else "") for k in DS_TRANG}}
                for vt in db.DS_VAI_TRO], khoa_id="vai_tro")
        ttk.Label(t2, text="Ngoài quyền xem màn hình, mỗi thao tác (duyệt giá, hủy đơn, điều chỉnh kho...) còn được "
                           "kiểm tra quyền riêng ở tầng nghiệp vụ; nhân viên chỉ thao tác với dữ liệu chi nhánh mình.",
                  style="Phu.TLabel").pack(anchor="w", pady=(6, 0))
        self.tai()

    def tai(self):
        self.bang.nap(auth.ds_tai_khoan(self.user), tag=lambda r: None if r["hoat_dong"] else "xam")

    def tao(self):
        cn = {c["ten"]: c["id"] for c in sv.ds_chi_nhanh()}
        if hop_thoai_form(self, "Tạo tài khoản", [
                {"khoa": "tdn", "nhan": "Tên đăng nhập *"}, {"khoa": "ten", "nhan": "Họ tên *"},
                {"khoa": "vt", "nhan": "Vai trò *", "loai": "chon", "ds": db.DS_VAI_TRO},
                {"khoa": "cn", "nhan": "Chi nhánh", "loai": "chon", "ds": [""] + list(cn)},
                {"khoa": "mk", "nhan": "Mật khẩu *", "loai": "mat_khau"}],
                lambda d: auth.tao_tai_khoan(self.user, d["tdn"], d["ten"], d["vt"], cn.get(d["cn"]), d["mk"])):
            self.tai()

    def khoa(self):
        r = self.bang.chon()
        if not r:
            bao_loi("Hãy chọn tài khoản.")
            return
        try:
            auth.doi_trang_thai_tai_khoan(self.user, r["id"])
        except (ValueError, PermissionError) as e:
            bao_loi(e)
        self.tai()

    def dat_lai(self):
        r = self.bang.chon()
        if not r:
            bao_loi("Hãy chọn tài khoản.")
            return
        if hop_thoai_form(self, f"Đặt lại mật khẩu – {r['ten_dang_nhap']}",
                          [{"khoa": "mk", "nhan": "Mật khẩu mới *", "loai": "mat_khau"}],
                          lambda d: auth.dat_lai_mat_khau(self.user, r["id"], d["mk"])):
            thong_bao("Đã đặt lại mật khẩu.")


# ===========================================================================
# FR-15 Nhật ký hoạt động
# ===========================================================================
class NhatKy(Trang):
    tieu_de = "Nhật ký hoạt động"
    mo_ta = "Ai – làm gì – lúc nào – với đối tượng nào (NFR-10)"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 8))
        self.bien = tk.StringVar()
        o = ttk.Entry(loc, textvariable=self.bien, width=30)
        o.pack(side="left", ipady=2)
        o.bind("<Return>", lambda e: self.tai())
        ttk.Button(loc, text="Tìm", command=self.tai).pack(side="left", padx=6)
        self.bang = Bang(self, [("thoi_gian", "Thời gian", 140, sv.hien_ngay), ("nguoi", "Người thực hiện", 160),
                                ("vai_tro", "Vai trò", 140), ("hanh_dong", "Hành động", 190),
                                ("doi_tuong", "Đối tượng", 110), ("chi_tiet", "Chi tiết", 380)], cao=22)
        self.bang.pack(fill="both", expand=True)
        self.tai()

    def tai(self):
        self.bang.nap(sv.ds_nhat_ky(self.user, self.bien.get().strip()), khoa_id=None,
                      tag=lambda r: "do" if "thất bại" in r["hanh_dong"] else None)
