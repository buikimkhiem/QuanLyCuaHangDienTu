"""
ui/app.py - Cửa sổ chính: màn hình đăng nhập, khung quản lý cho nhân viên (menu theo vai trò)
và cổng dành cho khách hàng (không cần đăng nhập).
"""
import tkinter as tk
from tkinter import ttk

from core import auth, db
from ui.widgets import MAU, FONT, FONT_DAM, FONT_NHO, cai_dat_style, bao_loi, hop_thoai_form, thong_bao
from ui import trang_chung, trang_ban_hang, trang_kho, trang_dich_vu, trang_quan_ly, trang_khach_hang
from ui.cua_hang import CuaHang
from ui import trang_qr, trang_may_cu, trang_tra_gop

# khóa màn hình -> (nhãn menu, lớp trang)
DS_TRANG = {
    "tong_quan":  ("Tổng quan", trang_chung.TongQuan),
    "ban_hang":   ("Bán hàng", trang_ban_hang.BanHang),
    "don_online": ("Đơn online", trang_ban_hang.DonOnline),
    "bao_no":     ("Danh sách báo nợ", trang_ban_hang.BaoNo),
    "tra_gop":    ("Trả góp", trang_tra_gop.TraGop),
    "don_hang":   ("Đơn hàng", trang_ban_hang.DonHang),
    "tro_ly_ai":  ("Trợ lý AI", trang_chung.TroLyAI),
    "san_pham":   ("Sản phẩm", trang_kho.SanPham),
    "ton_kho":    ("Tồn kho", trang_kho.TonKho),
    "khach_hang": ("Khách hàng", trang_ban_hang.KhachHang),
    "thu_mua":    ("Thu mua máy cũ", trang_dich_vu.ThuMua),
    "dich_vu":    ("Bảo hành - Sửa chữa", trang_dich_vu.DichVu),
    "khuyen_mai": ("Khuyến mãi", trang_quan_ly.KhuyenMai),
    "phan_hoi":   ("Phản hồi khách hàng", trang_quan_ly.PhanHoi),
    "bao_cao":    ("Báo cáo & Phân tích AI", trang_quan_ly.BaoCao),
    "tai_khoan":  ("Tài khoản & phân quyền", trang_quan_ly.TaiKhoan),
    "nhat_ky":    ("Nhật ký hoạt động", trang_quan_ly.NhatKy),
    "cai_dat":    ("Cài đặt thanh toán & QR", trang_qr.CaiDat),
    "may_cu":     ("Kho máy cũ", trang_may_cu.KhoMayCu),
}

TRANG_KHACH = {
    "kh_san_pham": ("Tra cứu sản phẩm", trang_khach_hang.TraCuuSanPham),
    "kh_tu_van":   ("Tư vấn sản phẩm AI", trang_khach_hang.TuVan),
    "kh_dinh_gia": ("Định giá máy cũ", trang_khach_hang.DinhGia),
    "kh_bao_hanh": ("Bảo hành - Sửa chữa", trang_khach_hang.GuiBaoHanh),
    "kh_tra_cuu":  ("Tra cứu yêu cầu", trang_khach_hang.TraCuuYeuCau),
    "kh_danh_gia": ("Đánh giá dịch vụ", trang_khach_hang.DanhGia),
}


class UngDung(tk.Tk):
    def __init__(self):
        super().__init__()
        self._khoi_tao_csdl()
        self.title("Hệ thống quản lý chuỗi cửa hàng thiết bị điện tử tích hợp AI – Nhóm 6")
        self.geometry("1320x800")
        self.minsize(1100, 680)
        try:
            self.state("zoomed")      # Windows: mở toàn màn hình
        except tk.TclError:
            pass
        cai_dat_style(self)
        self.user = None
        self.khung = None
        self.report_callback_exception = self._bao_loi_bat_ngo
        self.protocol("WM_DELETE_WINDOW", self._dong)
        self.trang = None
        self.nut_menu = {}
        self.hien_dang_nhap()

    def _dong(self):
        """Tắt app: nếu đang chạy SQL Server thì làm mới bản sao dự phòng SQLite trước khi thoát."""
        from core import csdl
        if csdl.loai() == "sqlserver" and csdl.cho_phep_du_phong():
            try:
                from core import dong_bo
                dong_bo.keo_ve()
            except Exception as e:
                from ui.loi import ghi_loi
                ghi_loi(e)
        self.destroy()

    def _khoi_tao_csdl(self):
        """Kết nối SQL Server. Mất kết nối → giải thích cách sửa, cho phép chạy DỰ PHÒNG trên bản sao SQLite
        (thay đổi được đồng bộ lên SQL Server ở lần mở app kế tiếp có kết nối)."""
        from tkinter import messagebox
        from core import csdl, dong_bo
        try:
            thong_bao = db.khoi_tao()
        except csdl.LoiKetNoi as e:
            self.withdraw()
            ban_sao = dong_bo.trang_thai_ban_sao()
            if not (csdl.cho_phep_du_phong() and ban_sao["co"]):
                them = ("\n\nChưa có bản sao dự phòng SQLite trên máy này (app chưa từng chạy được với SQL Server) "
                        "nên chưa thể chạy dự phòng.") if csdl.cho_phep_du_phong() else ""
                messagebox.showerror("Không kết nối được SQL Server",
                                     f"{e}\n\nCấu hình kết nối nằm trong file .env ở thư mục dự án.{them}")
                self.destroy()
                raise SystemExit(1)
            if not messagebox.askyesno(
                    "Không kết nối được SQL Server",
                    f"{e}\n\nCấu hình kết nối nằm trong file .env ở thư mục dự án.\n\n"
                    f"Bấm YES để chạy DỰ PHÒNG trên bản sao SQLite (cập nhật lúc {ban_sao['luc']}). Mọi thay đổi sẽ "
                    "được ĐỒNG BỘ LÊN SQL Server ở lần mở app kế tiếp có kết nối.\n"
                    "Bấm NO để thoát, sửa lỗi rồi mở lại.", icon="warning"):
                self.destroy()
                raise SystemExit(1)
            csdl.dung_du_phong()
            thong_bao = db.khoi_tao()
            self.deiconify()
        except csdl.LoiCSDL as e:
            self.withdraw()
            messagebox.showerror("Database SQL Server chưa sẵn sàng", str(e))
            self.destroy()
            raise SystemExit(1)
        for tb in thong_bao or []:
            messagebox.showinfo("Đồng bộ dữ liệu", tb)

    def _bao_loi_bat_ngo(self, kieu, loi, tb):
        """Lỗi không lường trước trong giao diện: ghi vào data/loi.log và báo cho người dùng."""
        from ui.loi import ghi_loi
        ghi_loi(loi, tb)
        if isinstance(loi, tk.TclError) and "invalid command name" in str(loi):
            return            # sự kiện đến muộn trên widget vừa bị đóng: bỏ qua
        bao_loi(f"Đã xảy ra lỗi: {loi}\n\nChi tiết đã ghi vào file data/loi.log", "Lỗi chương trình")

    def _doi_khung(self):
        self.trang = None
        if self.khung is not None:
            self.khung.destroy()
        self.khung = tk.Frame(self, bg=MAU["nen"])
        self.khung.pack(fill="both", expand=True)
        return self.khung

    # ------------------------------------------------------------------ đăng nhập
    def hien_dang_nhap(self):
        self.user = None
        k = self._doi_khung()
        trai = tk.Frame(k, bg=MAU["menu"], width=520)
        trai.pack(side="left", fill="y")
        trai.pack_propagate(False)
        tk.Label(trai, text="ĐIỆN TỬ AI", bg=MAU["menu"], fg=MAU["cam"], font=("Segoe UI", 30, "bold")).pack(
            anchor="w", padx=48, pady=(120, 6))
        tk.Label(trai, text="Hệ thống quản lý chuỗi cửa hàng\nthiết bị điện tử tích hợp trí tuệ nhân tạo",
                 bg=MAU["menu"], fg="white", font=("Segoe UI", 15), justify="left").pack(anchor="w", padx=48)
        for dong in ["Quản lý sản phẩm, tồn kho, bán hàng theo chi nhánh",
                     "Chatbot tư vấn sản phẩm theo nhu cầu và ngân sách",
                     "Định giá máy cũ – con người duyệt giá chính thức",
                     "Bảo hành, sửa chữa, chẩn đoán sơ bộ sự cố",
                     "Báo cáo kinh doanh kèm nhận xét và dự báo AI"]:
            tk.Label(trai, text="•  " + dong, bg=MAU["menu"], fg=MAU["menu_chu"], font=FONT).pack(
                anchor="w", padx=52, pady=3)
        tk.Label(trai, text="Môn Project  •  Nhóm 6", bg=MAU["menu"], fg="#64748b", font=FONT_NHO).pack(
            side="bottom", anchor="w", padx=48, pady=24)
        from core import csdl
        tk.Label(trai, text="CSDL: " + csdl.mo_ta(), bg=MAU["menu"], fg="#64748b", font=FONT_NHO).pack(
            side="bottom", anchor="w", padx=48)

        phai = tk.Frame(k, bg=MAU["nen"])
        phai.pack(side="left", fill="both", expand=True)
        hop = tk.Frame(phai, bg=MAU["the"], padx=40, pady=34, highlightbackground=MAU["vien"], highlightthickness=1)
        hop.place(relx=0.5, rely=0.45, anchor="center")
        tk.Label(hop, text="Đăng nhập nhân viên", bg=MAU["the"], font=("Segoe UI", 18, "bold")).pack(anchor="w")
        tk.Label(hop, text="Dành cho nhân viên, quản lý và quản trị viên", bg=MAU["the"], fg=MAU["phu"],
                 font=FONT_NHO).pack(anchor="w", pady=(0, 16))
        self.bien_tdn, self.bien_mk = tk.StringVar(), tk.StringVar()
        tk.Label(hop, text="Tên đăng nhập", bg=MAU["the"], font=FONT).pack(anchor="w")
        o_tdn = ttk.Entry(hop, textvariable=self.bien_tdn, width=34, font=("Segoe UI", 11))
        o_tdn.pack(fill="x", pady=(2, 10), ipady=3)
        tk.Label(hop, text="Mật khẩu", bg=MAU["the"], font=FONT).pack(anchor="w")
        o_mk = ttk.Entry(hop, textvariable=self.bien_mk, show="•", width=34, font=("Segoe UI", 11))
        o_mk.pack(fill="x", pady=(2, 16), ipady=3)
        o_mk.bind("<Return>", lambda e: self._dang_nhap())
        o_tdn.bind("<Return>", lambda e: o_mk.focus_set())
        ttk.Button(hop, text="Đăng nhập", style="Chinh.TButton", command=self._dang_nhap).pack(fill="x", ipady=3)
        tk.Frame(hop, bg=MAU["vien"], height=1).pack(fill="x", pady=18)
        tk.Label(hop, text="Bạn là khách hàng?", bg=MAU["the"], fg=MAU["phu"], font=FONT).pack(anchor="w")
        ttk.Button(hop, text="Vào cửa hàng online  →", style="Cam.TButton",
                   command=self.hien_cong_khach_hang).pack(fill="x", pady=(4, 0), ipady=3)
        tk.Label(hop, text="Tài khoản demo (mật khẩu 123456): admin, chuchuoi, qlcn1, qlcn2,\n"
                           "banhang1, banhang2, kho1, kythuat1", bg=MAU["the"], fg=MAU["phu"],
                 font=FONT_NHO, justify="left").pack(anchor="w", pady=(16, 0))
        o_tdn.focus_set()

    def _dang_nhap(self):
        try:
            self.user = auth.dang_nhap(self.bien_tdn.get(), self.bien_mk.get())
        except ValueError as e:
            bao_loi(e, "Đăng nhập thất bại")
            return
        self.hien_he_thong()

    # ------------------------------------------------------------------ khung có menu
    def _dung_khung_menu(self, tieu_de_phu, cac_trang, ds_khoa, nut_cuoi):
        k = self._doi_khung()
        menu = tk.Frame(k, bg=MAU["menu"], width=240)
        menu.pack(side="left", fill="y")
        menu.pack_propagate(False)
        tk.Label(menu, text="ĐIỆN TỬ AI", bg=MAU["menu"], fg=MAU["cam"], font=("Segoe UI", 17, "bold")).pack(
            anchor="w", padx=20, pady=(20, 0))
        tk.Label(menu, text=tieu_de_phu, bg=MAU["menu"], fg=MAU["menu_chu"], font=FONT_NHO, justify="left").pack(
            anchor="w", padx=20, pady=(2, 16))
        self.nut_menu = {}
        for khoa in ds_khoa:
            nhan, _ = cac_trang[khoa]
            b = tk.Button(menu, text="   " + nhan, anchor="w", relief="flat", bd=0, bg=MAU["menu"],
                          fg=MAU["menu_chu"], activebackground=MAU["menu_chon"], activeforeground="white",
                          font=("Segoe UI", 10), cursor="hand2",
                          command=lambda kh=khoa: self.mo_trang(kh, cac_trang))
            b.pack(fill="x", ipady=7)
            self.nut_menu[khoa] = b
        for nhan, lenh in reversed(nut_cuoi):
            tk.Button(menu, text="   " + nhan, anchor="w", relief="flat", bd=0, bg=MAU["menu"], fg="#94a3b8",
                      activebackground=MAU["menu_chon"], activeforeground="white", font=FONT_NHO,
                      cursor="hand2", command=lenh).pack(side="bottom", fill="x", ipady=5)
        self.vung_noi_dung = tk.Frame(k, bg=MAU["nen"])
        self.vung_noi_dung.pack(side="left", fill="both", expand=True)
        self.mo_trang(ds_khoa[0], cac_trang)

    def mo_trang(self, khoa, cac_trang=None):
        # đợi xử lý xong sự kiện nhấp chuột rồi mới đổi trang (tránh xóa dở trang trên Windows)
        self.after_idle(lambda: self._mo_trang(khoa, cac_trang))

    def _mo_trang(self, khoa, cac_trang=None):
        cac_trang = cac_trang or (DS_TRANG if self.user else TRANG_KHACH)
        for kh, b in self.nut_menu.items():
            chon = kh == khoa
            b.configure(bg=MAU["menu_chon"] if chon else MAU["menu"], fg="white" if chon else MAU["menu_chu"],
                        font=("Segoe UI", 10, "bold") if chon else ("Segoe UI", 10))
        _, lop = cac_trang[khoa]
        try:
            moi = lop(self.vung_noi_dung, self)
        except Exception as e:
            from ui.loi import ghi_loi
            ghi_loi(e)
            bao_loi(f"Không mở được trang: {e}\nChi tiết lỗi đã ghi vào data/loi.log")
            return
        cu, self.trang = self.trang, moi
        if cu is not None:
            cu.destroy()
        moi.pack(fill="both", expand=True)

    def hien_he_thong(self):
        u = self.user
        cn = u.get("ten_chi_nhanh") or "Toàn chuỗi"
        self._dung_khung_menu(f"{u['ho_ten']}\n{u['vai_tro']} • {cn}", DS_TRANG, auth.MAN_HINH[u["vai_tro"]],
                              [("Đổi mật khẩu", self._doi_mat_khau), ("Đăng xuất", self._dang_xuat)])

    def hien_cong_khach_hang(self):
        """Cửa hàng online cho khách: xem sản phẩm có ảnh, giỏ hàng, đặt hàng, theo dõi đơn."""
        self.user = None
        k = self._doi_khung()
        self.trang = CuaHang(k, self)
        self.trang.pack(fill="both", expand=True)

    def _dang_xuat(self):
        with db.ket_noi() as conn:
            db.ghi_nhat_ky(conn, self.user["id"], "Đăng xuất", self.user["ten_dang_nhap"])
        self.trang = None
        self.hien_dang_nhap()

    def _doi_mat_khau(self):
        def luu(d):
            if d["moi"] != d["nhap_lai"]:
                raise ValueError("Mật khẩu nhập lại không khớp.")
            auth.doi_mat_khau(self.user, d["cu"], d["moi"])
        if hop_thoai_form(self, "Đổi mật khẩu", [
                {"khoa": "cu", "nhan": "Mật khẩu hiện tại", "loai": "mat_khau"},
                {"khoa": "moi", "nhan": "Mật khẩu mới", "loai": "mat_khau"},
                {"khoa": "nhap_lai", "nhan": "Nhập lại mật khẩu mới", "loai": "mat_khau"}], luu):
            thong_bao("Đã đổi mật khẩu.")


def chay():
    UngDung().mainloop()
