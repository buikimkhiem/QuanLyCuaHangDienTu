"""
ui/trang_qr.py - Mã QR trong giao diện máy tính:
  • hop_qr_thanh_toan(): hộp thoại hiện mã VietQR để khách quét chuyển khoản (online và tại quầy)
  • CaiDat: Chủ chuỗi / Quản trị viên nhập tài khoản ngân hàng nhận tiền
"""
import tkinter as tk
from tkinter import ttk

from core import db, qr, thanh_toan as tt
from ui.widgets import MAU, FONT, FONT_DAM, FONT_NHO, Trang, Form, the_trang, bao_loi, thong_bao, tien


def ve_qr(canvas, text, kich_thuoc=280):
    """Vẽ mã QR lên Canvas (không cần ảnh / thư viện ngoài)."""
    mt = qr.ma_tran_qr(text)
    n = len(mt) + 8                                   # 4 ô viền trắng mỗi bên
    o = max(2, kich_thuoc // n)
    canvas.configure(width=o * n, height=o * n, bg="white", highlightthickness=0)
    canvas.delete("all")
    for y, hang in enumerate(mt):
        for x, den in enumerate(hang):
            if den:
                canvas.create_rectangle((x + 4) * o, (y + 4) * o, (x + 5) * o, (y + 5) * o, fill="black", width=0)
    return canvas


def luu_anh_qr(text, ten_file):
    thu_muc = db.THU_MUC_DATA / "qr"
    thu_muc.mkdir(parents=True, exist_ok=True)
    return qr.luu_png(text, thu_muc / ten_file)


def hop_qr_thanh_toan(cha, info, nut="Tôi đã chuyển khoản", khi_xac_nhan=None, ghi_chu=""):
    """Hộp thoại mã VietQR. Trả về True nếu người dùng bấm nút xác nhận và khi_xac_nhan() không báo lỗi."""
    hop = tk.Toplevel(cha)
    hop.title("Thanh toán chuyển khoản bằng mã QR")
    hop.configure(bg="white")
    hop.transient(cha.winfo_toplevel())
    hop.resizable(False, False)
    k = tk.Frame(hop, bg="white", padx=26, pady=18)
    k.pack()
    tk.Label(k, text="Quét mã để chuyển khoản", bg="white", font=("Segoe UI", 15, "bold")).pack()
    tk.Label(k, text="Mở app ngân hàng bất kỳ → Quét QR. Số tiền và nội dung đã được điền sẵn.", bg="white",
             fg=MAU["phu"], font=FONT_NHO).pack(pady=(2, 8))
    ve_qr(tk.Canvas(k), info["payload"], 300).pack()
    bang = tk.Frame(k, bg="white")
    bang.pack(fill="x", pady=(10, 0))
    for i, (a, b, mau) in enumerate([("Ngân hàng", info["ngan_hang"], None),
                                     ("Số tài khoản", info["so_tai_khoan"], None),
                                     ("Chủ tài khoản", info["ten_tai_khoan"], None),
                                     ("Số tiền", tien(info["so_tien"]), "#f05a28"),
                                     ("Nội dung", info["noi_dung"], None)]):
        tk.Label(bang, text=a, bg="white", fg=MAU["phu"], font=FONT).grid(row=i, column=0, sticky="w", pady=2)
        tk.Label(bang, text=b, bg="white", fg=mau or MAU["chu"], font=FONT_DAM).grid(row=i, column=1, sticky="w",
                                                                                    padx=(16, 0), pady=2)
    if ghi_chu:
        tk.Label(k, text=ghi_chu, bg="white", fg=MAU["phu"], font=FONT_NHO, wraplength=340, justify="left").pack(
            pady=(10, 0))
    kq = {"ok": False}

    def xac_nhan():
        if khi_xac_nhan:
            try:
                khi_xac_nhan()
            except (ValueError, PermissionError) as e:
                bao_loi(e, cha=hop)
                return
        kq["ok"] = True
        hop.destroy()

    def luu():
        p = luu_anh_qr(info["payload"], f"thanh_toan_{info['noi_dung'].split()[0]}.png")
        thong_bao(f"Đã lưu ảnh mã QR:\n{p}", "Lưu ảnh QR")
    nuts = tk.Frame(k, bg="white")
    nuts.pack(fill="x", pady=(14, 0))
    ttk.Button(nuts, text=nut, style="Chinh.TButton", command=xac_nhan).pack(side="right")
    ttk.Button(nuts, text="Đóng", command=hop.destroy).pack(side="right", padx=6)
    ttk.Button(nuts, text="Lưu ảnh QR", command=luu).pack(side="left")
    try:
        hop.wait_visibility()
        hop.grab_set()
    except tk.TclError:
        pass
    hop.wait_window()
    return kq["ok"]


# ===========================================================================
# Cài đặt thanh toán & QR
# ===========================================================================
class CaiDat(Trang):
    tieu_de = "Cài đặt thanh toán & QR"
    mo_ta = "Tài khoản ngân hàng nhận tiền cho mã VietQR"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        ch = tt.lay_cau_hinh()
        trai = the_trang(self, padx=20, pady=16)
        trai.pack(side="left", fill="y")
        tk.Label(trai, text="Tài khoản nhận tiền", bg=MAU["the"], font=("Segoe UI", 12, "bold")).pack(anchor="w")
        tk.Label(trai, text="Dùng tài khoản THẬT của cửa hàng / thành viên nhóm. Khách quét mã sẽ thấy đúng tên\n"
                            "chủ tài khoản này trong app ngân hàng trước khi xác nhận chuyển.",
                 bg=MAU["the"], fg=MAU["phu"], font=FONT_NHO, justify="left").pack(anchor="w", pady=(2, 10))
        self.form = Form(trai, [
            {"khoa": "ngan_hang", "nhan": "Ngân hàng *", "loai": "chon", "ds": list(qr.NGAN_HANG),
             "mac_dinh": ch["ngan_hang"]},
            {"khoa": "so_tai_khoan", "nhan": "Số tài khoản *", "mac_dinh": ch["so_tai_khoan"]},
            {"khoa": "ten_tai_khoan", "nhan": "Tên chủ tài khoản *", "mac_dinh": ch["ten_tai_khoan"]},
            ], nen="the")
        self.form.pack(fill="x")
        h = tk.Frame(trai, bg=MAU["the"])
        h.pack(fill="x", pady=(14, 0))
        ttk.Button(h, text="Lưu cài đặt", style="Chinh.TButton", command=self.luu).pack(side="right")
        ttk.Button(h, text="Xem thử mã QR", command=self.xem_thu).pack(side="right", padx=6)

        phai = the_trang(self, padx=20, pady=16)
        phai.pack(side="left", fill="both", expand=True, padx=(14, 0))
        tk.Label(phai, text="Mã QR nhận tiền (không kèm số tiền)", bg=MAU["the"], font=("Segoe UI", 12, "bold")).pack(
            anchor="w")
        tk.Label(phai, text="Có thể in ra dán tại quầy. Khi bán hàng, app tự tạo mã kèm số tiền và mã đơn.",
                 bg=MAU["the"], fg=MAU["phu"], font=FONT_NHO).pack(anchor="w")
        self.canvas = tk.Canvas(phai, bg="white", highlightthickness=0)
        self.canvas.pack(pady=10)
        self.lbl = tk.Label(phai, bg=MAU["the"], font=FONT)
        self.lbl.pack()
        self.ve_mau()

        csdl_k = the_trang(self, padx=20, pady=16)
        csdl_k.pack(side="left", fill="y", padx=(14, 0))
        tk.Label(csdl_k, text="Cơ sở dữ liệu", bg=MAU["the"], font=("Segoe UI", 12, "bold")).pack(anchor="w")
        self.lbl_csdl = tk.Label(csdl_k, bg=MAU["the"], font=FONT_NHO, justify="left", wraplength=300)
        self.lbl_csdl.pack(anchor="w", pady=(4, 10))
        ttk.Button(csdl_k, text="Đồng bộ bản dự phòng ngay", command=self.dong_bo).pack(anchor="w")
        self.ve_csdl()

    def ve_mau(self):
        ch = tt.lay_cau_hinh()
        if not ch["so_tai_khoan"]:
            self.canvas.delete("all")
            self.lbl.configure(text="Chưa có tài khoản nhận tiền.", fg=MAU["do"])
            return
        ve_qr(self.canvas, qr.noi_dung_vietqr(qr.NGAN_HANG[ch["ngan_hang"]], ch["so_tai_khoan"]), 260)
        self.lbl.configure(text=f"{ch['ngan_hang']} • {ch['so_tai_khoan']} • {ch['ten_tai_khoan']}", fg=MAU["chu"])

    def ve_csdl(self):
        from core import csdl, dong_bo
        tt = dong_bo.trang_thai_ban_sao()
        self.lbl_csdl.configure(text=f"Đang dùng: {csdl.mo_ta()}\n\nBản sao dự phòng SQLite: "
                                     + (f"cập nhật lúc {tt['luc']}" + (" – CÓ thay đổi offline chờ đẩy lên SQL Server"
                                                                       if tt["cho_day_len"] else "")
                                        if tt["co"] else "chưa có")
                                     + "\n\nBản sao tự làm mới khi mở / tắt app. Bấm nút để làm mới ngay.")

    def dong_bo(self):
        from core import csdl, dong_bo
        if csdl.loai() == "du_phong":
            bao_loi("Đang chạy dự phòng (không kết nối SQL Server). Thay đổi sẽ tự đồng bộ ở lần mở app kế tiếp có kết nối.")
            return
        if csdl.loai() != "sqlserver":
            bao_loi("App đang chạy SQLite độc lập (DB_LOAI=sqlite) nên không có SQL Server để đồng bộ.")
            return
        try:
            dong_bo.keo_ve()
        except Exception as e:
            bao_loi(f"Chưa đồng bộ được: {e}")
            return
        self.ve_csdl()
        thong_bao("Đã làm mới bản sao dự phòng từ SQL Server.")

    def luu(self):
        try:
            tt.luu_cau_hinh(self.user, self.form.lay())
        except (ValueError, PermissionError) as e:
            bao_loi(e)
            return
        self.ve_mau()
        thong_bao("Đã lưu cài đặt.")

    def xem_thu(self):
        d = self.form.lay()
        try:
            payload = qr.noi_dung_vietqr(qr.NGAN_HANG.get(d["ngan_hang"], ""), d["so_tai_khoan"], 10000, "THU QR")
        except ValueError as e:
            bao_loi(e)
            return
        hop_qr_thanh_toan(self, {"payload": payload, "ngan_hang": d["ngan_hang"], "so_tai_khoan": d["so_tai_khoan"],
                                 "ten_tai_khoan": qr.bo_dau(d["ten_tai_khoan"]).upper(), "so_tien": 10000,
                                 "noi_dung": "THU QR"}, nut="Đóng",
                          ghi_chu="Quét thử bằng app ngân hàng: nếu hiện đúng tên chủ tài khoản là cài đặt đúng. "
                                  "Không cần chuyển tiền.")
