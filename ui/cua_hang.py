"""
ui/cua_hang.py - Cửa hàng online cho khách hàng (giao diện kiểu sàn thương mại điện tử).

Trang chủ (lưới sản phẩm có ảnh, lọc danh mục, sắp xếp) → Chi tiết sản phẩm (ảnh, đánh giá, tồn kho, AI gợi ý
mua kèm) → Giỏ hàng → Thanh toán (giao tận nơi / nhận tại cửa hàng, voucher) → Đơn mua (theo dõi, hủy, đã nhận,
đánh giá, mua lại). Các mục Tư vấn AI, Định giá máy cũ, Bảo hành, Tra cứu, Đánh giá dịch vụ giữ nguyên.
"""
import tkinter as tk
from tkinter import ttk

from core import ai, db, may_cu as may_cu_mod, shop as ch, services as sv, voucher as vc, tra_gop as tg
from ui.anh import anh_san_pham
from ui.widgets import (MAU, FONT, FONT_DAM, FONT_NHO, Form, CuonDoc, Trang, hop_thoai_form, hop_van_ban,
                        bao_loi, thong_bao, hoi, tien, sao)
from ui import trang_khach_hang as tkh
from ui.trang_qr import hop_qr_thanh_toan
from ui.loi import ghi_loi
from core import thanh_toan as tt

CAM = "#f05a28"
CAM_DAM = "#d1461a"
CAM_NHAT = "#fff1eb"
NEN = "#f5f5f5"
TRANG = "#ffffff"
XAM = "#757575"
F_LOGO = ("Segoe UI", 22, "bold")
F_GIA = ("Segoe UI", 12, "bold")
F_GIA_LON = ("Segoe UI", 24, "bold")
F_TIEU_DE = ("Segoe UI", 13, "bold")
F_GACH = ("Segoe UI", 9, "overstrike")


def nhan(cha, text, bg=TRANG, fg=None, font=FONT, **kw):
    return tk.Label(cha, text=text, bg=bg, fg=fg or MAU["chu"], font=font, **kw)


def nut(cha, text, lenh, bg=CAM, fg="white", font=FONT_DAM, **kw):
    return tk.Button(cha, text=text, command=lenh, bg=bg, fg=fg, activebackground=CAM_DAM if bg == CAM else bg,
                     activeforeground=fg, relief="flat", bd=0, font=font, cursor="hand2", padx=kw.pop("padx", 14),
                     pady=kw.pop("pady", 6), **kw)


def lien_ket(cha, text, lenh, bg=CAM, fg="white", font=FONT_NHO):
    lb = tk.Label(cha, text=text, bg=bg, fg=fg, font=font, cursor="hand2")
    lb.bind("<Button-1>", lambda e: lenh())
    return lb


def the(cha, padx=18, pady=14):
    f = tk.Frame(cha, bg=TRANG, padx=padx, pady=pady)
    return f


def an_ten(ten):
    """Che bớt tên người đánh giá (quyền riêng tư): 'Nguyễn Văn An' -> 'N***n'."""
    ten = (ten or "Khách hàng").replace(" ", "")
    return ten[0] + "***" + ten[-1] if len(ten) > 2 else ten


def gan_click(w, ham):
    w.bind("<Button-1>", lambda e: ham())
    w.configure(cursor="hand2")
    for c in w.winfo_children():
        gan_click(c, ham)


# ===========================================================================
# Khung cửa hàng: header cam + vùng nội dung
# ===========================================================================
class CuaHang(tk.Frame):
    def __init__(self, cha, app):
        super().__init__(cha, bg=NEN)
        self.app = app
        self.khach = None
        self.trang = None
        self.gio_chon = None           # các sản phẩm đang tick chọn trong giỏ
        self._dung_header()
        self.vung = tk.Frame(self, bg=NEN)
        self.vung.pack(fill="both", expand=True)
        self.mo(TrangChu)

    # ---------------------------------------------------------------- header
    def _dung_header(self):
        dau = tk.Frame(self, bg=CAM)
        dau.pack(fill="x")
        tren = tk.Frame(dau, bg=CAM)
        tren.pack(fill="x", padx=28, pady=(5, 0))
        lien_ket(tren, "Kênh nhân viên", self.app.hien_dang_nhap).pack(side="left")
        nhan(tren, "   |   ", bg=CAM, fg="white", font=FONT_NHO).pack(side="left")
        nhan(tren, "   |   Giao hàng toàn quốc  •  Nhận tại 3 chi nhánh  •  Miễn phí giao đơn từ "
                   f"{ai.tien_ngan(db.MIEN_PHI_GIAO_TU)}", bg=CAM, fg="white", font=FONT_NHO).pack(side="left")
        self.khung_tk = tk.Frame(tren, bg=CAM)
        self.khung_tk.pack(side="right")

        giua = tk.Frame(dau, bg=CAM)
        giua.pack(fill="x", padx=28, pady=(8, 14))
        logo = nhan(giua, "ĐIỆN TỬ AI", bg=CAM, fg="white", font=F_LOGO, cursor="hand2")
        logo.pack(side="left")
        logo.bind("<Button-1>", lambda e: self.mo(TrangChu))
        o_tim = tk.Frame(giua, bg=TRANG, padx=3, pady=3)
        o_tim.pack(side="left", fill="x", expand=True, padx=(30, 30))
        self.bien_tim = tk.StringVar()
        e = tk.Entry(o_tim, textvariable=self.bien_tim, relief="flat", font=("Segoe UI", 12), bg=TRANG)
        e.pack(side="left", fill="x", expand=True, padx=8, ipady=4)
        e.bind("<Return>", lambda ev: self.tim())
        nut(o_tim, "Tìm kiếm", self.tim, padx=22).pack(side="right")
        self.nut_gio = nut(giua, "Giỏ hàng (0)", lambda: self.mo(GioHang), bg=CAM, font=("Segoe UI", 12, "bold"))
        self.nut_gio.pack(side="right")

        menu = tk.Frame(self, bg=TRANG)
        menu.pack(fill="x")
        for ten, lop in [("Trang chủ", TrangChu), ("Laptop cũ", lambda cha, chs: TrangChu(cha, chs, may_cu=True)),
                         ("Kho voucher", lambda cha, chs: KhoVoucher(cha, chs)),
                         ("Tư vấn sản phẩm AI", tkh.TuVan), ("Định giá máy cũ", tkh.DinhGia),
                         ("Bảo hành - Sửa chữa", tkh.GuiBaoHanh), ("Tra cứu yêu cầu", tkh.TraCuuYeuCau),
                         ("Đánh giá dịch vụ", tkh.DanhGia)]:
            lien_ket(menu, ten, lambda l=lop: self.mo(l), bg=TRANG, fg=MAU["chu"], font=FONT).pack(
                side="left", padx=(28 if ten == "Trang chủ" else 10, 10), pady=8)
        self.cap_nhat_header()

    def cap_nhat_header(self):
        for w in self.khung_tk.winfo_children():
            w.destroy()
        if self.khach:
            nhan(self.khung_tk, f"Xin chào, {self.khach['ho_ten']}", bg=CAM, fg="white", font=FONT_DAM).pack(side="left")
            for ten, lenh in [("Đơn mua", lambda: self.mo(DonMua)), ("Hồ sơ", self.ho_so), ("Đăng xuất", self.dang_xuat)]:
                nhan(self.khung_tk, "  |  ", bg=CAM, fg="white", font=FONT_NHO).pack(side="left")
                lien_ket(self.khung_tk, ten, lenh).pack(side="left")
            n = ch.so_luong_trong_gio(self.khach["id"])
        else:
            lien_ket(self.khung_tk, "Đăng ký", lambda: self.dang_nhap(dang_ky=True)).pack(side="left")
            nhan(self.khung_tk, "  |  ", bg=CAM, fg="white", font=FONT_NHO).pack(side="left")
            lien_ket(self.khung_tk, "Đăng nhập", self.dang_nhap).pack(side="left")
            n = 0
        self.nut_gio.configure(text=f"Giỏ hàng ({n})")

    # ---------------------------------------------------------------- điều hướng
    def mo(self, lop, **kw):
        """Chuyển trang. Không xóa trang cũ ngay trong lúc đang xử lý cú nhấp chuột (trên Windows việc đó có thể
        làm trang bị xóa dở, thẻ sản phẩm trắng trơn) mà đợi Tk xử lý xong sự kiện rồi mới đổi trang."""
        self.after_idle(lambda: self._mo(lop, **kw))

    def _mo(self, lop, **kw):
        if not self.winfo_exists():
            return
        try:   # dựng trang mới trước; lỗi thì giữ nguyên trang cũ và báo lỗi
            if isinstance(lop, type) and issubclass(lop, Trang):
                moi = lop(self.vung, self.app)              # các trang khách hàng có sẵn
            else:
                moi = lop(self.vung, self, **kw)
        except Exception as e:
            ghi_loi(e)
            bao_loi(f"Không mở được trang: {e}\nChi tiết lỗi đã ghi vào data/loi.log")
            return
        cu, self.trang = self.trang, moi
        if cu is not None:
            cu.destroy()
        moi.pack(fill="both", expand=True)

    def tim(self):
        self.mo(TrangChu, tu_khoa=self.bien_tim.get().strip())

    def can_dang_nhap(self, sau):
        if self.khach or self.dang_nhap():
            sau()

    # ---------------------------------------------------------------- tài khoản
    def dang_nhap(self, dang_ky=False):
        """Hộp thoại đăng nhập / đăng ký. Trả về True nếu đăng nhập thành công."""
        hop = tk.Toplevel(self)
        hop.title("Tài khoản khách hàng")
        hop.configure(bg=TRANG)
        hop.transient(self.winfo_toplevel())
        hop.resizable(False, False)
        nb = ttk.Notebook(hop)
        nb.pack(fill="both", expand=True, padx=16, pady=16)
        t1, t2 = tk.Frame(nb, bg=TRANG, padx=18, pady=14), tk.Frame(nb, bg=TRANG, padx=18, pady=14)
        nb.add(t1, text="  Đăng nhập  ")
        nb.add(t2, text="  Đăng ký  ")
        f1 = Form(t1, [{"khoa": "sdt", "nhan": "Số điện thoại"}, {"khoa": "mk", "nhan": "Mật khẩu", "loai": "mat_khau"}])
        f1.pack(fill="x")
        f2 = Form(t2, [{"khoa": "ho_ten", "nhan": "Họ tên *"}, {"khoa": "sdt", "nhan": "Số điện thoại *"},
                       {"khoa": "mk", "nhan": "Mật khẩu *", "loai": "mat_khau"},
                       {"khoa": "mk2", "nhan": "Nhập lại mật khẩu *", "loai": "mat_khau"},
                       {"khoa": "email", "nhan": "Email"}, {"khoa": "dia_chi", "nhan": "Địa chỉ giao hàng"},
                       {"khoa": "cccd", "nhan": "Số CCCD (cần khi mua trả góp)"}])
        f2.pack(fill="x")
        kq = {"ok": False}

        def xong(khach):
            tang = khach.pop("voucher_moi", None)
            self.khach = khach
            kq["ok"] = True
            hop.destroy()
            self.cap_nhat_header()
            if tang:
                thong_bao("Chào mừng bạn! Ví voucher của bạn vừa nhận:\n• " + "\n• ".join(tang)
                          + "\n\nXem ở mục Kho voucher.", "Tạo tài khoản thành công")

        def lam(ham):
            try:
                xong(ham())
            except ValueError as e:
                bao_loi(e, cha=hop)
        o1 = tk.Frame(t1, bg=TRANG)
        o1.pack(fill="x", pady=(12, 0))
        ttk.Button(o1, text="Đăng nhập", style="Chinh.TButton",
                   command=lambda: lam(lambda: ch.dang_nhap_khach(f1.lay()["sdt"], f1.lay()["mk"]))).pack(fill="x")
        f1.o["mk"].bind("<Return>", lambda e: lam(lambda: ch.dang_nhap_khach(f1.lay()["sdt"], f1.lay()["mk"])))
        o2 = tk.Frame(t2, bg=TRANG)
        o2.pack(fill="x", pady=(12, 0))
        ttk.Button(o2, text="Tạo tài khoản", style="Chinh.TButton",
                   command=lambda: lam(lambda: ch.dang_ky_khach(**{k: f2.lay()[v] for k, v in [
                       ("ho_ten", "ho_ten"), ("dien_thoai", "sdt"), ("mat_khau", "mk"), ("nhap_lai", "mk2"),
                       ("email", "email"), ("dia_chi", "dia_chi"), ("so_cccd", "cccd")]}))).pack(fill="x")
        if dang_ky:
            nb.select(1)
        try:
            hop.wait_visibility()
            hop.grab_set()
        except tk.TclError:
            pass
        hop.wait_window()
        return kq["ok"]

    def ho_so(self):
        k = self.khach

        def luu(d):
            if d["cccd"].strip() and d["cccd"].strip() != (k.get("so_cccd") or ""):
                tg.cap_nhat_cccd(k["id"], d["cccd"])
            self.khach = ch.cap_nhat_ho_so(k["id"], d["ho_ten"], d["email"], d["dia_chi"])
        if hop_thoai_form(self, "Hồ sơ của tôi", [
                {"khoa": "ho_ten", "nhan": "Họ tên *", "mac_dinh": k["ho_ten"]},
                {"khoa": "email", "nhan": "Email", "mac_dinh": k.get("email") or ""},
                {"khoa": "dia_chi", "nhan": "Địa chỉ giao hàng", "mac_dinh": k.get("dia_chi") or "", "rong": 44},
                {"khoa": "cccd", "nhan": "Số CCCD", "mac_dinh": k.get("so_cccd") or ""}],
                luu, ghi_chu=f"Số điện thoại: {k['dien_thoai']}"):
            self.cap_nhat_header()

    def dang_xuat(self):
        self.khach = None
        self.gio_chon = None
        self.cap_nhat_header()
        self.mo(TrangChu)


# ===========================================================================
# Thẻ sản phẩm + lưới tự co giãn theo độ rộng cửa sổ
# ===========================================================================
def the_san_pham(cha, sp, khi_bam, rong=206, anh=160):
    """Thẻ một DÒNG MÁY trên lưới (sp: một dòng của shop.ds_dong_may)."""
    f = tk.Frame(cha, bg=TRANG, width=rong, highlightthickness=1, highlightbackground="#ececec")
    o_anh = tk.Frame(f, bg=TRANG)
    o_anh.pack(fill="x", pady=(10, 4))
    tk.Label(o_anh, image=anh_san_pham(sp.get("anh"), anh), bg=TRANG).pack()
    giam = phan_tram_giam(sp)
    mc = sp.get("may_cu")
    if not sp.get("tong_ton"):
        tk.Label(o_anh, text=" Hết hàng ", bg="#555555", fg="white", font=FONT_NHO).place(x=8, y=4)
    elif mc:
        tk.Label(o_anh, text=f" Máy cũ – loại {mc['phan_loai']} ", bg="#2563eb", fg="white", font=FONT_NHO).place(x=8, y=4)
    elif sp.get("da_ban", 0) >= 60:
        tk.Label(o_anh, text=" Bán chạy ", bg=CAM, fg="white", font=FONT_NHO).place(x=8, y=4)
    if giam:
        tk.Label(o_anh, text=f" -{giam}% ", bg="#fde8e1", fg=MAU["do"], font=FONT_DAM).place(relx=1.0, x=-8, y=4,
                                                                                             anchor="ne")
    nhan(f, sp.get("ten_hien_thi") or sp["ten"], font=FONT_DAM, wraplength=rong - 24, justify="left", anchor="w",
         height=2).pack(fill="x", padx=10)
    if mc:
        nhan(f, f"Đã kiểm định  •  BH {mc['bao_hanh_thang']} tháng", fg=MAU["xanh"], font=FONT_NHO, anchor="w").pack(
            fill="x", padx=10)
    elif sp.get("so_cau_hinh"):
        nhan(f, f"{sp['so_cau_hinh']} cấu hình  •  {sp['so_mau']} màu", fg=XAM, font=FONT_NHO, anchor="w").pack(
            fill="x", padx=10)
    nhan(f, ("Từ " if sp.get("so_cau_hinh", 1) > 1 else "") + tien(sp["gia_ban"]), fg=CAM, font=F_GIA,
         anchor="w").pack(fill="x", padx=10, pady=(4, 0))
    if giam:
        nhan(f, tien(sp["gia_niem_yet"]), fg=XAM, font=F_GACH, anchor="w").pack(fill="x", padx=10)
    duoi = tk.Frame(f, bg=TRANG)
    duoi.pack(fill="x", padx=10, pady=(4, 10))
    if sp.get("so_danh_gia"):
        nhan(duoi, f"★ {sp['diem_tb']:.1f}", fg="#f5a623", font=FONT_NHO).pack(side="left")
    nhan(duoi, f"Đã bán {sp.get('da_ban', 0)}", fg=XAM, font=FONT_NHO).pack(side="right")
    gan_click(f, khi_bam)

    def vao(e):
        if f.winfo_exists():
            f.configure(highlightbackground=CAM)
            f.update_idletasks()

    def ra(e):
        if f.winfo_exists():
            f.configure(highlightbackground="#ececec")
            f.update_idletasks()

    f.bind("<Enter>", vao)
    f.bind("<Leave>", ra)
    return f


def phan_tram_giam(sp):
    ny = sp.get("gia_niem_yet") or 0
    return round((ny - sp["gia_ban"]) * 100 / ny) if ny > sp["gia_ban"] else 0


class LuoiSanPham(tk.Frame):
    RONG = 216

    def __init__(self, cha, khi_bam):
        super().__init__(cha, bg=NEN)
        self.khi_bam = khi_bam
        self.the = []
        self.so_cot = 0
        self.bind("<Configure>", lambda e: self._xep(e.width))

    def dat(self, ds):
        for t in self.the:
            t.destroy()
        self.the = [the_san_pham(self, sp, lambda s=sp: self.khi_bam(s)) for sp in ds]
        self.so_cot = 0
        self._xep(self.winfo_width())

    def _xep(self, rong):
        so_cot = max(2, int(rong) // self.RONG) if rong and rong > 50 else 5
        if so_cot == self.so_cot:
            return
        for c in range(max(so_cot, self.so_cot)):        # các cột rộng bằng nhau
            self.columnconfigure(c, uniform="cot" if c < so_cot else "", weight=1 if c < so_cot else 0)
        self.so_cot = so_cot
        for i, t in enumerate(self.the):                # sticky nsew: thẻ cùng hàng cao bằng nhau
            t.grid(row=i // so_cot, column=i % so_cot, padx=5, pady=5, sticky="nsew")


# ===========================================================================
# Trang chủ: chỉ laptop, lọc theo hãng / nhu cầu / khoảng giá
# ===========================================================================
MUC_GIA = {"Mọi mức giá": (None, None), "Dưới 15 triệu": (None, 15_000_000), "15 – 20 triệu": (15_000_000, 20_000_000),
           "20 – 25 triệu": (20_000_000, 25_000_000), "25 – 30 triệu": (25_000_000, 30_000_000),
           "Trên 30 triệu": (30_000_000, None)}
NHU_CAU_LOC = [("Tất cả", None), ("Văn phòng", "văn phòng"), ("Học tập", "học tập"), ("Gaming", "gaming"),
               ("Đồ họa - kỹ thuật", "đồ họa"), ("Lập trình", "lập trình"), ("Mỏng nhẹ", "mỏng nhẹ")]


class TrangChu(tk.Frame):
    def __init__(self, cha, cua_hang, tu_khoa="", hang=None, nhu_cau=None, may_cu=False):
        super().__init__(cha, bg=NEN)
        self.ch = cua_hang
        self.tu_khoa, self.hang, self.nhu_cau, self.may_cu = tu_khoa, hang, nhu_cau, may_cu
        self.sap_xep = "Liên quan" if tu_khoa else "Bán chạy"
        cuon = CuonDoc(self, NEN)
        cuon.pack(fill="both", expand=True)
        k = tk.Frame(cuon.ben_trong, bg=NEN)
        k.pack(fill="both", expand=True, padx=28, pady=14)

        vcs = ch.voucher_dang_ap_dung()
        if vcs and not tu_khoa:
            bn = tk.Frame(k, bg=CAM_NHAT, padx=16, pady=10, highlightthickness=1, highlightbackground="#ffd2c2")
            bn.pack(fill="x", pady=(0, 12))
            dong_bn = tk.Frame(bn, bg=CAM_NHAT)
            dong_bn.pack(fill="x")
            nhan(dong_bn, "ƯU ĐÃI ĐANG DIỄN RA  •  TRẢ GÓP KHÔNG LÃI 12 THÁNG  •  THU CŨ ĐỔI MỚI TRỢ GIÁ ĐẾN 3 TRIỆU",
                 bg=CAM_NHAT, fg=CAM, font=FONT_DAM).pack(side="left")
            nut(dong_bn, "Săn voucher", lambda: self.ch.mo(KhoVoucher)).pack(side="right")
            for v in vcs:
                nhan(bn, f"[{v['loai']}]  {v['ten']}: giảm {v['phan_tram_giam']}%"
                         f"{' (tối đa ' + ai.tien_ngan(v['giam_toi_da']) + ')' if v['giam_toi_da'] else ''}"
                         f" cho đơn từ {ai.tien_ngan(v['don_toi_thieu'])}, hạn đến {sv.hien_ngay(v['den_ngay'])}",
                     bg=CAM_NHAT, font=FONT).pack(anchor="w")

        if may_cu:
            bn = tk.Frame(k, bg="#e8f0fe", padx=16, pady=10, highlightthickness=1, highlightbackground="#bfd3fb")
            bn.pack(fill="x", pady=(0, 12))
            nhan(bn, "LAPTOP CŨ ĐÃ KIỂM ĐỊNH  •  MỖI MÁY MỘT SERIAL  •  BẢO HÀNH TẠI CỬA HÀNG", bg="#e8f0fe",
                 fg="#1d4ed8", font=FONT_DAM).pack(anchor="w")
            nhan(bn, "Máy thu mua từ khách, đã được kỹ thuật viên tân trang và phân loại: "
                     + " • ".join(may_cu_mod.PHAN_LOAI.values()), bg="#e8f0fe", font=FONT, wraplength=1100,
                 justify="left").pack(anchor="w")
        loai = the(k, pady=8)
        loai.pack(fill="x", pady=(0, 6))
        nhan(loai, "Loại máy", fg=XAM, font=FONT_DAM, width=9, anchor="w").pack(side="left")
        for ten, gt in [("Laptop mới", False), ("Laptop cũ (đã kiểm định)", True)]:
            tk.Button(loai, text=ten, relief="flat", bd=0, font=FONT, cursor="hand2", padx=14, pady=5,
                      bg=CAM if gt == may_cu else "#f3f3f3", fg="white" if gt == may_cu else MAU["chu"],
                      command=lambda g=gt: self.ch.mo(TrangChu, may_cu=g)).pack(side="left", padx=(0, 6))
        loc = the(k, pady=10)
        loc.pack(fill="x")
        self.nut_hang, self.nut_nc = {}, {}
        for nhan_dong, ds, kho in [("Hãng", [("Tất cả", None)] + [(h, h) for h in db.THUONG_HIEU], self.nut_hang)] + \
                ([] if may_cu else [("Nhu cầu", NHU_CAU_LOC, self.nut_nc)]):
            hang = tk.Frame(loc, bg=TRANG)
            hang.pack(fill="x", pady=3)
            nhan(hang, nhan_dong, fg=XAM, font=FONT_DAM, width=9, anchor="w").pack(side="left")
            for ten, gt in ds:
                b = tk.Button(hang, text=ten, relief="flat", bd=0, font=FONT, cursor="hand2", padx=14, pady=5,
                              command=lambda g=gt, kh=kho: self.chon_loc(kh, g))
                b.pack(side="left", padx=(0, 6))
                kho[gt] = b

        sx = tk.Frame(k, bg="#ededed", padx=14, pady=8)
        sx.pack(fill="x", pady=(12, 8))
        nhan(sx, "Sắp xếp theo", bg="#ededed", fg=XAM).pack(side="left", padx=(0, 10))
        self.nut_sx = {}
        for ten in ["Liên quan", "Bán chạy", "Mới nhất", "Giá thấp → cao", "Giá cao → thấp", "Đánh giá cao"]:
            b = tk.Button(sx, text=ten, relief="flat", bd=0, font=FONT, cursor="hand2", padx=12, pady=4,
                          command=lambda t=ten: self.chon_sx(t))
            b.pack(side="left", padx=3)
            self.nut_sx[ten] = b
        self.bien_gia = tk.StringVar(value="Mọi mức giá")
        cb = ttk.Combobox(sx, textvariable=self.bien_gia, values=list(MUC_GIA), state="readonly", width=14)
        cb.pack(side="right")
        cb.bind("<<ComboboxSelected>>", lambda e: self.tai())
        nhan(sx, "Mức giá", bg="#ededed", fg=XAM).pack(side="right", padx=6)
        self.lbl_kq = nhan(k, "", bg=NEN, fg=XAM, anchor="w")
        self.lbl_kq.pack(fill="x", pady=(0, 4))
        self.luoi = LuoiSanPham(k, lambda sp: self.ch.mo(ChiTiet, sp_id=sp["id"]))
        self.luoi.pack(fill="both", expand=True)
        self.tai()

    def _to_mau(self):
        for kho, chon in [(self.nut_hang, self.hang), (self.nut_nc, self.nhu_cau)]:
            for gt, b in kho.items():
                b.configure(bg=CAM if gt == chon else "#f3f3f3", fg="white" if gt == chon else MAU["chu"])
        for ten, b in self.nut_sx.items():
            b.configure(bg=CAM if ten == self.sap_xep else TRANG, fg="white" if ten == self.sap_xep else MAU["chu"])

    def chon_loc(self, kho, gt):
        if kho is self.nut_hang:
            self.hang = gt
        else:
            self.nhu_cau = gt
        self.tai()

    def chon_sx(self, sx):
        self.sap_xep = sx
        self.tai()

    def tai(self):
        self._to_mau()
        mn, mx = MUC_GIA[self.bien_gia.get()]
        ds = ch.ds_dong_may(self.tu_khoa, self.hang, None if self.may_cu else self.nhu_cau, self.sap_xep, mn, mx,
                            may_cu=self.may_cu)
        if self.may_cu:
            self.lbl_kq.configure(text=f"{len(ds)} laptop cũ đang bán" if ds else
                                  "Hiện chưa có laptop cũ phù hợp. Bạn quay lại sau nhé!")
        elif self.tu_khoa:
            self.lbl_kq.configure(text=f"Kết quả tìm kiếm cho \"{self.tu_khoa}\": {len(ds)} dòng laptop"
                                  if ds else f"Không tìm thấy laptop cho \"{self.tu_khoa}\". Hãy thử từ khóa khác "
                                             f"hoặc dùng mục Tư vấn sản phẩm AI.")
        else:
            self.lbl_kq.configure(text=f"{len(ds)} dòng laptop" if ds else "Không có laptop phù hợp bộ lọc.")
        self.luoi.dat(ds)


# ===========================================================================
# Chi tiết sản phẩm: chọn phiên bản cấu hình + màu
# ===========================================================================
def khoa_cau_hinh(sp):
    return (sp["cpu"], sp["ram"], sp["ssd"], sp["gpu"])


class ChiTiet(tk.Frame):
    def __init__(self, cha, cua_hang, sp_id):
        super().__init__(cha, bg=NEN)
        self.ch = cua_hang
        try:
            self.ct = ch.chi_tiet_dong_may(sp_id)
        except ValueError as e:
            nhan(self, str(e), bg=NEN).pack(pady=40)
            return
        self.ds = self.ct["phien_ban"]
        sp = self.sp = self.ct["sp"]
        tong = self.ct["tong"]
        cuon = CuonDoc(self, NEN)
        cuon.pack(fill="both", expand=True)
        k = tk.Frame(cuon.ben_trong, bg=NEN)
        k.pack(fill="both", expand=True, padx=28, pady=14)
        la_cu = sp["danh_muc"] == "Laptop cũ"
        lien_ket(k, f"← {'Laptop cũ' if la_cu else 'Trang chủ'}  /  {sp['thuong_hieu']}  /  {sp['ten_dong'] or sp['ten']}",
                 lambda: self.ch.mo(TrangChu, hang=None if la_cu else sp["thuong_hieu"], may_cu=la_cu),
                 bg=NEN, fg=XAM).pack(anchor="w", pady=(0, 8))

        tren = the(k, padx=20, pady=20)
        tren.pack(fill="x")
        trai = tk.Frame(tren, bg=TRANG)
        trai.pack(side="left", anchor="n")
        self.lbl_anh = tk.Label(trai, bg=TRANG)
        self.lbl_anh.pack()
        nhan(trai, f"★ {tong['diem_tb']:.1f}  ({tong['so_danh_gia']} đánh giá)   •   Đã bán {tong['da_ban']}"
             if tong["so_danh_gia"] else f"Chưa có đánh giá   •   Đã bán {tong['da_ban']}", fg=XAM).pack(pady=(10, 0))
        self.phai = tk.Frame(tren, bg=TRANG)
        self.phai.pack(side="left", fill="both", expand=True, padx=(30, 0))

        self.khung_ts = the(k)
        self.khung_ts.pack(fill="x", pady=(12, 0))

        ids = [] if la_cu else ai.laptop_tuong_tu(sp["id"], 5)
        if ids:
            o_tt = the(k)
            o_tt.pack(fill="x", pady=(12, 0))
            nhan(o_tt, "✦ AI GỢI Ý: LAPTOP TƯƠNG TỰ (cùng nhu cầu, tầm giá gần)", fg=CAM, font=F_TIEU_DE).pack(
                anchor="w", pady=(0, 8))
            theo_dong = {d["dong_may"]: d for d in ch.ds_dong_may()}
            with db.ket_noi() as conn:
                dong_cua = {r[0]: r[1] for r in conn.execute(
                    f"SELECT id, dong_may FROM san_pham WHERE id IN ({','.join('?' * len(ids))})", ids)}
            hang = tk.Frame(o_tt, bg=TRANG)
            hang.pack(anchor="w")
            for i in ids:
                dm = theo_dong.get(dong_cua.get(i))
                if dm:
                    the_san_pham(hang, dm, lambda x=i: self.ch.mo(ChiTiet, sp_id=x)).pack(side="left", padx=(0, 10))

        dg = the(k)
        dg.pack(fill="x", pady=(12, 0))
        nhan(dg, f"ĐÁNH GIÁ {(sp['ten_dong'] or sp['ten']).upper()}", font=F_TIEU_DE).pack(anchor="w", pady=(0, 8))
        tg = tk.Frame(dg, bg=CAM_NHAT, padx=20, pady=14)
        tg.pack(fill="x")
        nhan(tg, f"{tong['diem_tb']:.1f} trên 5" if tong["so_danh_gia"] else "Chưa có đánh giá", bg=CAM_NHAT, fg=CAM,
             font=("Segoe UI", 18, "bold")).pack(side="left")
        nhan(tg, "   " + "     ".join(f"{s} sao ({self.ct['phan_bo_sao'][s]})" for s in range(5, 0, -1)),
             bg=CAM_NHAT).pack(side="left")
        for r in self.ct["danh_gia"][:15]:
            d = tk.Frame(dg, bg=TRANG, pady=8)
            d.pack(fill="x")
            tk.Frame(d, bg="#eeeeee", height=1).pack(fill="x", pady=(0, 8))
            nhan(d, an_ten(r["ho_ten"]), font=FONT_DAM, anchor="w").pack(fill="x")
            nhan(d, f"{sao(r['so_sao'])}   {sv.hien_ngay(r['ngay'])}   •   Phiên bản: {r['cpu']}/{r['ram']}/{r['ssd']}"
                    f" - {r['mau']}", fg="#f5a623", font=FONT_NHO, anchor="w").pack(fill="x")
            if r["noi_dung"]:
                nhan(d, r["noi_dung"], anchor="w", justify="left", wraplength=900).pack(fill="x", pady=(4, 0))
        self.ve()

    # ---------------------------------------------------------------- vẽ lại phần thay đổi theo phiên bản
    def ve(self):
        sp = self.sp
        self.lbl_anh.configure(image=anh_san_pham(sp["anh"], 300))
        for w in self.phai.winfo_children():
            w.destroy()
        p = self.phai
        nhan(p, sp["ten"], font=("Segoe UI", 16), wraplength=640, justify="left", anchor="w").pack(fill="x")
        mc = self.ct.get("may_cu")
        nhan(p, f"Mã: {sp['ma_sku']}   •   Bảo hành {sp['bao_hanh_thang']} tháng "
                + ("tại cửa hàng (máy cũ)" if mc else "chính hãng"), fg=XAM, anchor="w").pack(fill="x", pady=(4, 10))
        if mc:
            o_mc = tk.Frame(p, bg="#e8f0fe", padx=14, pady=10, highlightthickness=1, highlightbackground="#bfd3fb")
            o_mc.pack(fill="x", pady=(0, 10))
            nhan(o_mc, f"MÁY CŨ ĐÃ KIỂM ĐỊNH – {mc['phan_loai_mo_ta']}", bg="#e8f0fe", fg="#1d4ed8",
                 font=FONT_DAM, anchor="w").pack(fill="x")
            for dong_mc in [f"Cấu hình: {mc['cau_hinh'] or '—'}", f"Tình trạng: {mc['tinh_trang'] or '—'}",
                            f"Đã tân trang: {mc['ghi_chu_tan_trang'] or '—'}",
                            f"Số serial riêng: {mc['so_serial']} (in trên hóa đơn, dùng khi bảo hành)"]:
                nhan(o_mc, dong_mc, bg="#e8f0fe", anchor="w", justify="left", wraplength=620).pack(fill="x")

        # Khối giá
        o_gia = tk.Frame(p, bg="#fffbea", padx=18, pady=12, highlightthickness=1, highlightbackground="#f7e3a3")
        o_gia.pack(fill="x")
        t1 = tk.Frame(o_gia, bg="#fffbea")
        t1.pack(side="left")
        nhan(t1, tien(sp["gia_ban"]), bg="#fffbea", fg=MAU["chu"], font=F_GIA_LON).pack(anchor="w")
        giam = phan_tram_giam(sp)
        if giam:
            g = tk.Frame(t1, bg="#fffbea")
            g.pack(anchor="w")
            nhan(g, tien(sp["gia_niem_yet"]), bg="#fffbea", fg=XAM, font=F_GACH).pack(side="left")
            nhan(g, f"  -{giam}%", bg="#fffbea", fg=MAU["do"], font=FONT_DAM).pack(side="left")
        nhan(o_gia, "Hoặc", bg="#fffbea", fg=XAM).pack(side="left", padx=30)
        t2 = tk.Frame(o_gia, bg="#fffbea")
        t2.pack(side="left")
        tra_truoc, ky = tg.chia_ky(sp["gia_ban"])
        nhan(t2, f"{tien(ky[0])}/tháng", bg="#fffbea", font=("Segoe UI", 14, "bold")).pack(anchor="w")
        nhan(t2, f"Trả góp không lãi: trả trước {tien(tra_truoc)}, {len(ky)} tháng", bg="#fffbea", fg=XAM).pack(
            anchor="w")

        if not mc:
            tc = tk.Frame(p, bg="#f3f4f6", padx=14, pady=9)
            tc.pack(fill="x", pady=(10, 0))
            nhan(tc, f"Thu cũ đổi mới – Máy cũ trừ thẳng vào tiền + trợ giá đến "
                     f"{tien(ch.tro_gia_thu_cu(sp['gia_ban']))}", bg="#f3f4f6").pack(side="left")
            lien_ket(tc, "Định giá ngay ›", lambda: self.ch.mo(tkh.DinhGia), bg="#f3f4f6", fg=MAU["xanh"],
                     font=FONT).pack(side="right")

        # Chọn phiên bản cấu hình
        cau_hinh = []
        for x in self.ds:
            if khoa_cau_hinh(x) not in [khoa_cau_hinh(c) for c in cau_hinh]:
                cau_hinh.append(x)
        if len(cau_hinh) > 1 or len({x["mau"] for x in self.ds}) > 1:
            nhan(p, "Phiên bản", fg=XAM, anchor="w").pack(fill="x", pady=(14, 4))
            luoi = tk.Frame(p, bg=TRANG)
            luoi.pack(fill="x")
            for i, c in enumerate(cau_hinh):
                chon = khoa_cau_hinh(c) == khoa_cau_hinh(sp)
                cung = [x for x in self.ds if khoa_cau_hinh(x) == khoa_cau_hinh(c)]
                con = any(x["tong_ton"] for x in cung)
                o = tk.Frame(luoi, bg=CAM_NHAT if chon else TRANG, padx=12, pady=7, highlightthickness=2 if chon else 1,
                             highlightbackground=CAM if chon else "#d9d9d9", cursor="hand2")
                o.grid(row=i // 2, column=i % 2, sticky="nsew", padx=(0, 8), pady=4)
                nen = CAM_NHAT if chon else TRANG
                nhan(o, f"{c['cpu']} / {c['ram']} / {c['ssd']}" + (f" / {c['gpu']}" if c["gpu"] else ""), bg=nen,
                     font=FONT_DAM if chon else FONT, anchor="w").pack(fill="x")
                nhan(o, tien(min(x["gia_ban"] for x in cung)) + ("" if con else "  (tạm hết)"), bg=nen,
                     fg=CAM if con else XAM, font=FONT_NHO, anchor="w").pack(fill="x")
                gan_click(o, lambda c=c: self.chon_cau_hinh(c))
            luoi.columnconfigure((0, 1), weight=1, uniform="pb")

            nhan(p, "Màu sắc", fg=XAM, anchor="w").pack(fill="x", pady=(10, 4))
            hm = tk.Frame(p, bg=TRANG)
            hm.pack(fill="x")
            co_mau = {x["mau"]: x for x in self.ds if khoa_cau_hinh(x) == khoa_cau_hinh(sp)}
            for mau in dict.fromkeys(x["mau"] for x in self.ds):
                chon, co = mau == sp["mau"], mau in co_mau
                o = tk.Frame(hm, bg=CAM_NHAT if chon else TRANG, padx=10, pady=6, highlightthickness=2 if chon else 1,
                             highlightbackground=CAM if chon else "#d9d9d9")
                o.pack(side="left", padx=(0, 8))
                tk.Frame(o, bg=db.MAU_HEX.get(mau, "#999999"), width=18, height=18, highlightthickness=1,
                         highlightbackground="#bbbbbb").pack(side="left")
                nhan(o, f" {mau}", bg=o["bg"], fg=MAU["chu"] if co else "#bbbbbb",
                     font=FONT_DAM if chon else FONT).pack(side="left")
                if co:
                    gan_click(o, lambda x=co_mau[mau]: self.chon(x))

        # Tồn kho + số lượng + nút mua
        ton = self.ct["ton"].get(sp["id"], [])
        con = [t for t in ton if t["so_luong"] > 0]
        nhan(p, "Có hàng tại:  " + (", ".join(f"{t['ten'].replace('Chi nhánh ', '')} ({t['so_luong']})" for t in con)
                                    or "Tạm hết hàng phiên bản này"),
             fg=MAU["luc"] if con else MAU["do"], anchor="w").pack(fill="x", pady=(12, 0))
        sl = tk.Frame(p, bg=TRANG)
        sl.pack(fill="x", pady=(8, 0))
        nhan(sl, "Số lượng   ", fg=XAM).pack(side="left")
        self.so_luong = tk.IntVar(value=1 if sp["tong_ton"] else 0)
        tk.Button(sl, text="−", width=3, relief="solid", bd=1, bg=TRANG, command=lambda: self.doi_sl(-1)).pack(side="left")
        tk.Label(sl, textvariable=self.so_luong, width=5, bg=TRANG, relief="solid", bd=1, font=FONT).pack(side="left")
        tk.Button(sl, text="+", width=3, relief="solid", bd=1, bg=TRANG, command=lambda: self.doi_sl(1)).pack(side="left")
        nhan(sl, f"   {sp['tong_ton']} máy có sẵn", fg=XAM, font=FONT_NHO).pack(side="left")
        nuts = tk.Frame(p, bg=TRANG)
        nuts.pack(fill="x", pady=(16, 0))
        if sp["tong_ton"]:
            nut(nuts, "MUA NGAY", self.mua_ngay, padx=50, pady=10).pack(side="left")
            tk.Button(nuts, text="Thêm vào giỏ hàng", command=self.them_gio, bg=CAM_NHAT, fg=CAM, relief="solid", bd=1,
                      font=FONT_DAM, cursor="hand2", padx=22, pady=9, activebackground="#ffe3d6").pack(side="left", padx=12)
        else:
            nhan(nuts, "Phiên bản này tạm hết hàng – hãy chọn cấu hình hoặc màu khác.", fg=MAU["do"],
                 font=FONT_DAM).pack(side="left")
        self.lbl_bao = nhan(nuts, "", fg=MAU["luc"], font=FONT_DAM)
        self.lbl_bao.pack(side="left", padx=10)

        # Thông số kỹ thuật của phiên bản đang chọn
        for w in self.khung_ts.winfo_children():
            w.destroy()
        nhan(self.khung_ts, "THÔNG SỐ KỸ THUẬT", font=F_TIEU_DE).pack(anchor="w", pady=(0, 6))
        bang = tk.Frame(self.khung_ts, bg=TRANG)
        bang.pack(fill="x")
        if self.ct.get("may_cu"):
            dong = [tuple(x.split(": ", 1)) if ": " in x else ("Ghi chú", x) for x in (sp["thong_so"] or "").split("; ")]
        else:
            dong = [("Bộ vi xử lý (CPU)", sp["cpu"]), ("RAM", sp["ram"]), ("Ổ cứng", f"SSD {sp['ssd']}"),
                    ("Card đồ họa", sp["gpu"] or "Tích hợp"), ("Màn hình", sp["man_hinh"]), ("Màu sắc", sp["mau"])]
            khac = (sp["thong_so"] or "").split(", ")[5:] if sp["cpu"] else (sp["thong_so"] or "").split(", ")
            if any(khac):
                dong.append(("Hệ điều hành, pin, trọng lượng", ", ".join(x for x in khac if x)))
            dong.append(("Phù hợp", sp["nhu_cau"] or "—"))
        for i, (a, b) in enumerate(dong):
            nen = "#f7f7f7" if i % 2 == 0 else TRANG
            nhan(bang, a, bg=nen, fg=XAM, width=22, anchor="w", padx=10, pady=5).grid(row=i, column=0, sticky="we")
            nhan(bang, b or "—", bg=nen, anchor="w", padx=10, pady=5).grid(row=i, column=1, sticky="we")
        bang.columnconfigure(1, weight=1)

    def chon_cau_hinh(self, c):
        cung = [x for x in self.ds if khoa_cau_hinh(x) == khoa_cau_hinh(c)]
        self.chon(next((x for x in cung if x["mau"] == self.sp["mau"]), None)
                  or next((x for x in cung if x["tong_ton"]), cung[0]))

    def chon(self, sp):
        self.sp = sp
        self.ve()

    def doi_sl(self, d):
        self.so_luong.set(max(1, min(self.sp["tong_ton"], self.so_luong.get() + d)))

    def them_gio(self):
        def lam():
            try:
                ch.them_vao_gio(self.ch.khach["id"], self.sp["id"], self.so_luong.get())
            except ValueError as e:
                bao_loi(e)
                return
            self.ch.cap_nhat_header()
            self.lbl_bao.configure(text="✓ Đã thêm vào giỏ hàng")
            self.after(2500, lambda: self.lbl_bao.winfo_exists() and self.lbl_bao.configure(text=""))
        self.ch.can_dang_nhap(lam)

    def mua_ngay(self):
        self.ch.can_dang_nhap(lambda: self.ch.mo(ThanhToan, items=[(self.sp["id"], self.so_luong.get())]))


# ===========================================================================
# Giỏ hàng
# ===========================================================================
class GioHang(tk.Frame):
    def __init__(self, cha, cua_hang):
        super().__init__(cha, bg=NEN)
        self.ch = cua_hang
        if not self.ch.khach:
            o = the(self, padx=40, pady=40)
            o.pack(pady=60)
            nhan(o, "Vui lòng đăng nhập để xem giỏ hàng", font=F_TIEU_DE).pack()
            nut(o, "Đăng nhập", lambda: self.ch.can_dang_nhap(lambda: self.ch.mo(GioHang))).pack(pady=(14, 0))
            return
        self.gio = ch.lay_gio(self.ch.khach["id"])
        if self.ch.gio_chon is None:
            self.ch.gio_chon = {g["id"] for g in self.gio}
        if not self.gio:
            o = the(self, padx=40, pady=40)
            o.pack(pady=60)
            nhan(o, "Giỏ hàng của bạn còn trống", font=F_TIEU_DE).pack()
            nut(o, "Mua ngay", lambda: self.ch.mo(TrangChu)).pack(pady=(14, 0))
            return
        cuon = CuonDoc(self, NEN)
        cuon.pack(fill="both", expand=True)
        k = tk.Frame(cuon.ben_trong, bg=NEN)
        k.pack(fill="both", expand=True, padx=28, pady=14)
        dau = the(k, pady=10)
        dau.pack(fill="x")
        for i, (t, w) in enumerate([("Sản phẩm", 60), ("Đơn giá", 14), ("Số lượng", 16), ("Số tiền", 14), ("Thao tác", 10)]):
            nhan(dau, t, fg=XAM, width=w, anchor="w").grid(row=0, column=i, sticky="w")
        self.bien_chon = {}
        for g in self.gio:
            dong = the(k, pady=10)
            dong.pack(fill="x", pady=(8, 0))
            v = tk.IntVar(value=1 if g["id"] in self.ch.gio_chon else 0)
            self.bien_chon[g["id"]] = v
            tk.Checkbutton(dong, variable=v, bg=TRANG, command=self.cap_nhat_chon).grid(row=0, column=0)
            o = tk.Frame(dong, bg=TRANG)
            o.grid(row=0, column=1, sticky="w")
            tk.Label(o, image=anh_san_pham(g["anh"], 75), bg=TRANG).pack(side="left")
            ten = nhan(o, g["ten"], wraplength=330, justify="left", width=40, anchor="w")
            ten.pack(side="left", padx=10)
            gan_click(ten, lambda i=g["id"]: self.ch.mo(ChiTiet, sp_id=i))
            nhan(dong, tien(g["gia_ban"]), width=14, anchor="w").grid(row=0, column=2, sticky="w")
            sl = tk.Frame(dong, bg=TRANG)
            sl.grid(row=0, column=3, sticky="w")
            tk.Button(sl, text="−", width=3, relief="solid", bd=1, bg=TRANG,
                      command=lambda x=g: self.doi(x, x["so_luong"] - 1)).pack(side="left")
            tk.Label(sl, text=str(g["so_luong"]), width=4, relief="solid", bd=1, bg=TRANG).pack(side="left")
            tk.Button(sl, text="+", width=3, relief="solid", bd=1, bg=TRANG,
                      command=lambda x=g: self.doi(x, x["so_luong"] + 1)).pack(side="left")
            nhan(dong, tien(g["gia_ban"] * g["so_luong"]), fg=CAM, font=FONT_DAM, width=14, anchor="w").grid(
                row=0, column=4, sticky="w", padx=(20, 0))
            lien_ket(dong, "Xóa", lambda x=g: self.xoa(x), bg=TRANG, fg=MAU["chu"], font=FONT).grid(row=0, column=5,
                                                                                                padx=(10, 0))
            if not g["dang_ban"] or g["tong_ton"] < g["so_luong"]:
                nhan(dong, "Sản phẩm không đủ hàng / ngừng bán", fg=MAU["do"], font=FONT_NHO).grid(
                    row=1, column=1, sticky="w")
        chan = tk.Frame(self, bg=TRANG, padx=28, pady=12, highlightthickness=1, highlightbackground="#e5e5e5")
        chan.pack(fill="x", side="bottom")
        self.bien_tat_ca = tk.IntVar()
        tk.Checkbutton(chan, text="Chọn tất cả", variable=self.bien_tat_ca, bg=TRANG, font=FONT,
                       command=self.chon_tat_ca).pack(side="left")
        nut(chan, "Mua hàng", self.mua, padx=40, pady=9).pack(side="right")
        self.lbl_tong = nhan(chan, "", font=("Segoe UI", 13))
        self.lbl_tong.pack(side="right", padx=16)
        self.cap_nhat_chon()

    def cap_nhat_chon(self):
        self.ch.gio_chon = {i for i, v in self.bien_chon.items() if v.get()}
        chon = [g for g in self.gio if g["id"] in self.ch.gio_chon]
        self.bien_tat_ca.set(1 if len(chon) == len(self.gio) else 0)
        self.lbl_tong.configure(text=f"Tổng thanh toán ({sum(g['so_luong'] for g in chon)} sản phẩm):  "
                                     f"{tien(sum(g['gia_ban'] * g['so_luong'] for g in chon))}", fg=CAM)

    def chon_tat_ca(self):
        for v in self.bien_chon.values():
            v.set(self.bien_tat_ca.get())
        self.cap_nhat_chon()

    def doi(self, g, sl):
        if sl <= 0 and not hoi(f"Xóa \"{g['ten']}\" khỏi giỏ hàng?"):
            return
        try:
            ch.doi_so_luong_gio(self.ch.khach["id"], g["id"], sl)
        except ValueError as e:
            bao_loi(e)
            return
        self.ch.cap_nhat_header()
        self.ch.mo(GioHang)

    def xoa(self, g):
        ch.xoa_khoi_gio(self.ch.khach["id"], g["id"])
        self.ch.cap_nhat_header()
        self.ch.mo(GioHang)

    def mua(self):
        chon = [(g["id"], g["so_luong"]) for g in self.gio if g["id"] in self.ch.gio_chon]
        if not chon:
            bao_loi("Bạn chưa chọn sản phẩm nào để mua.")
            return
        self.ch.mo(ThanhToan, items=chon)


# ===========================================================================
# Thanh toán
# ===========================================================================
class ThanhToan(tk.Frame):
    def __init__(self, cha, cua_hang, items):
        super().__init__(cha, bg=NEN)
        self.ch, self.items = cua_hang, [(int(i), int(s)) for i, s in items]
        kh = self.ch.khach
        if not kh:
            o = the(self, padx=40, pady=40)
            o.pack(pady=60)
            nhan(o, "Vui lòng đăng nhập để thanh toán", font=F_TIEU_DE).pack()
            nut(o, "Đăng nhập", lambda: self.ch.can_dang_nhap(lambda: self.ch.mo(ThanhToan, items=items))).pack(
                pady=(14, 0))
            return
        self.voucher = ""
        cuon = CuonDoc(self, NEN)
        cuon.pack(fill="both", expand=True)
        k = tk.Frame(cuon.ben_trong, bg=NEN)
        k.pack(fill="both", expand=True, padx=28, pady=14)
        nhan(k, "Thanh toán", bg=NEN, fg=CAM, font=("Segoe UI", 18, "bold")).pack(anchor="w", pady=(0, 8))

        dc = the(k)
        dc.pack(fill="x")
        nhan(dc, "Thông tin người nhận", fg=CAM, font=F_TIEU_DE).pack(anchor="w", pady=(0, 6))
        self.form = Form(dc, [{"khoa": "ten", "nhan": "Họ tên người nhận *", "mac_dinh": kh["ho_ten"]},
                              {"khoa": "sdt", "nhan": "Số điện thoại *", "mac_dinh": kh["dien_thoai"]},
                              {"khoa": "dia_chi", "nhan": "Địa chỉ giao hàng", "mac_dinh": kh.get("dia_chi") or "",
                               "rong": 60}], so_cot=2)
        self.form.pack(fill="x")

        nh = the(k)
        nh.pack(fill="x", pady=(10, 0))
        nhan(nh, "Hình thức nhận hàng", font=F_TIEU_DE).pack(anchor="w", pady=(0, 6))
        self.bien_ht = tk.StringVar(value="Giao tận nơi")
        h1 = tk.Frame(nh, bg=TRANG)
        h1.pack(fill="x")
        ttk.Radiobutton(h1, text=f"Giao tận nơi  (phí {ai.tien(db.PHI_GIAO)}, miễn phí đơn từ "
                                 f"{ai.tien_ngan(db.MIEN_PHI_GIAO_TU)})", value="Giao tận nơi",
                        variable=self.bien_ht, command=self.cap_nhat).pack(anchor="w")
        h2 = tk.Frame(nh, bg=TRANG)
        h2.pack(fill="x", pady=(4, 0))
        ttk.Radiobutton(h2, text="Nhận tại cửa hàng (miễn phí):", value="Nhận tại cửa hàng", variable=self.bien_ht,
                        command=self.cap_nhat).pack(side="left")
        self.cn_map = {}
        for g in self._kha_nang_chi_nhanh():
            self.cn_map[f"{g['ten']} – {'đủ hàng' if g['du_hang'] else 'không đủ hàng'}"] = g["id"]
        self.bien_cn = tk.StringVar(value=next(iter(self.cn_map)))
        self.cb_cn = ttk.Combobox(h2, textvariable=self.bien_cn, values=list(self.cn_map), state="disabled", width=40)
        self.cb_cn.pack(side="left", padx=8)

        sp_k = the(k)
        sp_k.pack(fill="x", pady=(10, 0))
        nhan(sp_k, "Sản phẩm", font=F_TIEU_DE).pack(anchor="w", pady=(0, 6))
        tat_ca = {r["id"]: r for r in ch.ds_san_pham()}
        for sp_id, sl in self.items:
            sp = tat_ca.get(sp_id) or {"ten": "(ngừng bán)", "gia_ban": 0, "anh": None}
            d = tk.Frame(sp_k, bg=TRANG)
            d.pack(fill="x", pady=3)
            tk.Label(d, image=anh_san_pham(sp["anh"], 60), bg=TRANG).pack(side="left")
            nhan(d, sp["ten"], width=50, anchor="w").pack(side="left", padx=10)
            nhan(d, f"{tien(sp['gia_ban'])}  ×  {sl}", width=22, anchor="e").pack(side="left")
            nhan(d, tien(sp["gia_ban"] * sl), fg=CAM, font=FONT_DAM, width=16, anchor="e").pack(side="right")

        vc = the(k)
        vc.pack(fill="x", pady=(10, 0))
        nhan(vc, "Voucher của bạn", font=F_TIEU_DE).pack(side="left")
        self.bien_vc = tk.StringVar()
        self.vc_map = {}
        self.cb_vc = ttk.Combobox(vc, textvariable=self.bien_vc, state="readonly", width=62)
        self.cb_vc.pack(side="left", padx=12)
        self.cb_vc.bind("<<ComboboxSelected>>", lambda e: self.ap_voucher())
        lien_ket(vc, "Lấy thêm voucher", lambda: self.ch.mo(KhoVoucher), bg=TRANG, fg=MAU["xanh"], font=FONT).pack(
            side="left")
        self.nap_voucher()

        tc = the(k)
        tc.pack(fill="x", pady=(10, 0))
        nhan(tc, "Thu cũ đổi mới", font=F_TIEU_DE).pack(side="left")
        self.bien_thu_cu = tk.StringVar()
        self.thu_cu = ""
        ttk.Entry(tc, textvariable=self.bien_thu_cu, width=20).pack(side="left", padx=12)
        ttk.Button(tc, text="Áp dụng", command=self.ap_thu_cu).pack(side="left")
        from core import may_cu
        phieu = may_cu.ds_phieu_con_han(self.ch.khach["dien_thoai"])
        if phieu:
            nhan(tc, "   Phiếu của bạn: " + ", ".join(f"{p['ma']} ({p['hang'] or ''} {p['mau_may'] or ''}, "
                                                      f"{tien(p['gia_chinh_thuc'])})" for p in phieu),
                 fg=XAM, font=FONT_NHO).pack(side="left")

        o_tt = the(k)
        o_tt.pack(fill="x", pady=(10, 0))
        nhan(o_tt, "Phương thức thanh toán", font=F_TIEU_DE).pack(anchor="w", pady=(0, 6))
        self.bien_tt = tk.StringVar(value=db.PHUONG_THUC_ONLINE[0])
        for p in db.PHUONG_THUC_ONLINE:
            self.rb_cuoi = ttk.Radiobutton(o_tt, text=p, value=p, variable=self.bien_tt, command=self.cap_nhat)
            self.rb_cuoi.pack(anchor="w")
        self.o_tra_gop = tk.Frame(o_tt, bg="#f6f8ff", padx=14, pady=10, highlightthickness=1,
                                  highlightbackground="#c7d2fe")
        self.o_doi_tac = tk.Frame(o_tt, bg="#f6f8ff", padx=14, pady=10, highlightthickness=1,
                                  highlightbackground="#c7d2fe")
        dt = tk.Frame(self.o_doi_tac, bg="#f6f8ff")
        dt.pack(fill="x")
        nhan(dt, "Đối tác:", bg="#f6f8ff", font=FONT_DAM).pack(side="left")
        self.bien_dt = tk.StringVar(value=next(iter(tg.DOI_TAC)))
        for ten in tg.DOI_TAC:
            ttk.Radiobutton(dt, text=ten, value=ten, variable=self.bien_dt).pack(side="left", padx=10)
        nhan(self.o_doi_tac, "Đối tác tự thẩm định hồ sơ. Sau khi đặt hàng, cổng đối tác mở ra để bạn hoàn tất; "
                             "đối tác từ chối thì đơn tự hủy, voucher và phiếu thu cũ được hoàn lại.",
             bg="#f6f8ff", font=FONT_NHO, wraplength=900, justify="left").pack(anchor="w", pady=(6, 0))
        nhan(o_tt, "Chuyển khoản: sau khi đặt hàng, app hiện mã VietQR (đã có số tiền và mã đơn) để quét bằng app ngân hàng.", fg=XAM,
             font=FONT_NHO).pack(anchor="w", pady=(4, 0))
        gc = tk.Frame(o_tt, bg=TRANG)
        gc.pack(fill="x", pady=(8, 0))
        nhan(gc, "Lời nhắn cho cửa hàng:").pack(side="left")
        self.bien_gc = tk.StringVar()
        ttk.Entry(gc, textvariable=self.bien_gc, width=60).pack(side="left", padx=8)

        o_bh = the(k, padx=28)
        o_bh.pack(fill="x", pady=(10, 0))
        nhan(o_bh, "Bảo hiểm đơn hàng", font=F_TIEU_DE).pack(anchor="w", pady=(0, 6))
        self.bien_bh = tk.BooleanVar(value=False)
        self.cb_bh = ttk.Checkbutton(o_bh, variable=self.bien_bh, command=self.cap_nhat,
                                     text="Mua bảo hiểm đơn hàng (0,5% giá trị đơn)")
        self.cb_bh.pack(anchor="w")
        nhan(o_bh, "Bảo vệ máy khỏi rơi vỡ, hư hỏng, thất lạc trong quá trình vận chuyển và 7 ngày đầu sử dụng. "
                   "Mỗi máy có số serial riêng in trên hóa đơn để đối chiếu khi bảo hành.",
             fg=XAM, font=FONT_NHO, wraplength=900, justify="left").pack(anchor="w", pady=(4, 0))

        tong = the(k, padx=28)
        tong.pack(fill="x", pady=(10, 20))
        self.lbl_tien = nhan(tong, "", justify="right", anchor="e", font=("Segoe UI", 11))
        self.lbl_tien.pack(fill="x")
        nut(tong, "Đặt hàng", self.dat, padx=60, pady=10).pack(anchor="e", pady=(10, 0))
        self.cap_nhat()

    def _kha_nang_chi_nhanh(self):
        with db.ket_noi() as conn:
            kq = []
            for cn in conn.execute("SELECT id, ten FROM chi_nhanh"):
                du = True
                for sp_id, sl in self.items:
                    r = conn.execute("SELECT so_luong FROM ton_kho WHERE chi_nhanh_id=? AND san_pham_id=?",
                                     (cn["id"], sp_id)).fetchone()
                    du = du and bool(r) and r[0] >= sl
                kq.append({"id": cn["id"], "ten": cn["ten"], "du_hang": du})
        return sorted(kq, key=lambda x: not x["du_hang"])

    def nap_voucher(self):
        """Voucher trong ví còn dùng được, xếp theo số tiền giảm cho giỏ hàng hiện tại."""
        tam = ch.tinh_tien(self.items, "Nhận tại cửa hàng")["tam_tinh"]
        self.vc_map = {}
        for v, giam in vc.voucher_dung_duoc_cua_khach(self.ch.khach["id"], tam):
            self.vc_map[f"{v['ten']} – giảm {tien(giam)} (HSD {sv.hien_ngay(v['den_ngay'])})"] = v["ma_voucher"]
        so_khac = sum(1 for v in vc.vi_voucher(self.ch.khach["id"]) if v["dung_duoc"]) - len(self.vc_map)
        ds = ["Không dùng voucher"] + list(self.vc_map)
        if so_khac > 0:
            ds.append(f"({so_khac} voucher chưa đạt điều kiện đơn hàng)")
        self.cb_vc.configure(values=ds)
        self.bien_vc.set(ds[1] if len(ds) > 1 and ds[1] in self.vc_map else ds[0])
        self.voucher = self.vc_map.get(self.bien_vc.get(), "")

    def cap_nhat(self):
        ht = self.bien_ht.get()
        kh = self.ch.khach
        self.cb_cn.configure(state="readonly" if ht == "Nhận tại cửa hàng" else "disabled")
        try:
            t = ch.tinh_tien(self.items, ht, self.voucher, self.bien_bh.get(), kh_id=kh["id"])
        except ValueError as e:
            self.voucher = ""
            self.bien_vc.set("Không dùng voucher")
            bao_loi(e, "Không áp dụng được voucher")
            t = ch.tinh_tien(self.items, ht, bao_hiem=self.bien_bh.get())
        if self.thu_cu:
            try:
                t = ch.tinh_tien(self.items, ht, self.voucher, self.bien_bh.get(), self.thu_cu,
                                 kh["dien_thoai"], kh_id=kh["id"])
            except ValueError as e:
                self.thu_cu = ""
                bao_loi(e, "Không áp dụng được thu cũ đổi mới")
        self.cb_bh.configure(text=f"Mua bảo hiểm đơn hàng (0,5% giá trị đơn):  +{tien(t['phi_bao_hiem_neu_chon'])}")
        dong = [f"Tổng tiền hàng:   {tien(t['tam_tinh'])}", f"Phí vận chuyển:   {tien(t['phi'])}"]
        if t["giam"]:
            dong.append(f"Voucher ({t['voucher']}):   -{tien(t['giam'])}")
        if t["bao_hiem"]:
            dong.append(f"Bảo hiểm đơn hàng (0,5%):   {tien(t['bao_hiem'])}")
        if t.get("thu_cu"):
            dong.append(f"Trợ giá thu cũ đổi mới:   -{tien(t['tro_gia'])}")
            dong.append(f"Máy cũ {t['thu_cu']['ma']} trừ vào tiền:   -{tien(t['tru_thu_cu'])}")
        pt = self.bien_tt.get()
        if tg.la_tra_gop(pt) and t["tong"] > 0:
            xt = tg.xem_truoc(kh["id"], t["tong"])
            dong.append(f"Trả trước 40% (chuyển khoản):   {tien(xt['tra_truoc'])}")
            dong.append(f"Còn lại chia {len(xt['ky'])} kỳ, mỗi tháng:   {tien(xt['ky'][0])}")
        self.lbl_tien.configure(text="\n".join(dong) + f"\nTổng thanh toán:   {tien(t['tong'])}")
        self.ve_tra_gop(pt, t["tong"])

    def ve_tra_gop(self, pt, tong):
        for w in self.o_tra_gop.winfo_children():
            w.destroy()
        self.o_tra_gop.pack_forget()
        self.o_doi_tac.pack_forget()
        if tg.la_doi_tac(pt):
            self.o_doi_tac.pack(fill="x", pady=(8, 0), after=self.rb_cuoi)
        if not tg.la_tra_gop(pt):
            return
        self.o_tra_gop.pack(fill="x", pady=(8, 0), after=self.rb_cuoi)
        bg = "#f6f8ff"
        xt = tg.xem_truoc(self.ch.khach["id"], tong)
        hs = xt["ho_so"]
        nhan(self.o_tra_gop, f"Trả trước {tg.TY_LE_TRA_TRUOC}%: {tien(xt['tra_truoc'])}  •  {len(xt['ky'])} kỳ × "
                             f"{tien(xt['ky'][0] if xt['ky'] else 0)}/tháng  •  Lãi suất 0%",
             bg=bg, font=FONT_DAM).pack(anchor="w")
        nhan(self.o_tra_gop, f"Hạng tín dụng của bạn: {xt['bac']}  •  {hs['so_don']} đơn đã thanh toán, "
                             f"tổng {tien(hs['da_tra'])}  •  tài khoản {hs['tuoi_tai_khoan']} ngày",
             bg=bg, font=FONT_NHO).pack(anchor="w", pady=(4, 0))
        o = tk.Frame(self.o_tra_gop, bg=bg)
        o.pack(fill="x", pady=(6, 0))
        nhan(o, "Số CCCD:", bg=bg).pack(side="left")
        if hs["so_cccd"]:
            nhan(o, tg.an_cccd(hs["so_cccd"]), bg=bg, font=FONT_DAM).pack(side="left", padx=8)
        else:
            self.bien_cccd = tk.StringVar()
            ttk.Entry(o, textvariable=self.bien_cccd, width=18).pack(side="left", padx=8)
            ttk.Button(o, text="Lưu CCCD", command=self.luu_cccd).pack(side="left")
        if xt["duoc"]:
            nhan(self.o_tra_gop, "✔ Đủ điều kiện trả góp tại cửa hàng.", bg=bg, fg=MAU["luc"], font=FONT_DAM).pack(
                anchor="w", pady=(6, 0))
        else:
            nhan(self.o_tra_gop, "Chưa đủ điều kiện:", bg=bg, fg=MAU["do"], font=FONT_DAM).pack(anchor="w", pady=(6, 0))
            for ld in xt["ly_do"]:
                nhan(self.o_tra_gop, "• " + ld, bg=bg, fg=MAU["do"], wraplength=900, justify="left").pack(anchor="w")

    def luu_cccd(self):
        try:
            cccd = tg.cap_nhat_cccd(self.ch.khach["id"], self.bien_cccd.get())
        except ValueError as e:
            bao_loi(e)
            return
        self.ch.khach["so_cccd"] = cccd
        self.cap_nhat()

    def ap_voucher(self):
        self.voucher = self.vc_map.get(self.bien_vc.get(), "")
        self.cap_nhat()

    def ap_thu_cu(self):
        self.thu_cu = self.bien_thu_cu.get().strip().upper()
        self.cap_nhat()

    def dat(self):
        d = self.form.lay()
        ht = self.bien_ht.get()
        try:
            ma, tong = ch.dat_hang(self.ch.khach, self.items, ht, self.cn_map.get(self.bien_cn.get()), d["ten"],
                                   d["sdt"], d["dia_chi"], self.bien_tt.get(), self.voucher, self.bien_gc.get(),
                                   bao_hiem=self.bien_bh.get(), ma_thu_cu=self.thu_cu, doi_tac=self.bien_dt.get())
        except (ValueError, PermissionError) as e:
            bao_loi(e, "Chưa đặt được hàng")
            return
        self.ch.gio_chon = None
        self.ch.cap_nhat_header()
        pt = self.bien_tt.get()
        if tg.la_doi_tac(pt):
            don = next(x for x in ch.don_mua(self.ch.khach["id"]) if x["ma"] == ma)
            cong_doi_tac(self, self.ch.khach, don)
        elif tt.dung_qr(pt) and tong > 0:
            don = next(x for x in ch.don_mua(self.ch.khach["id"]) if x["ma"] == ma)
            try:
                info = tt.qr_cho_don(don["id"], self.ch.khach["id"])
            except ValueError as e:
                thong_bao(f"Đặt hàng thành công! Mã đơn: {ma}\n\n{e}", "Đặt hàng thành công")
            else:
                hop_qr_thanh_toan(self, info, khi_xac_nhan=lambda: tt.khach_bao_da_chuyen(self.ch.khach["id"], don["id"]),
                                  ghi_chu=f"Đơn {ma} đã được tạo. {info['muc']}: {tien(info['so_tien'])}. "
                                          "Sau khi chuyển khoản, bấm \"Tôi đã chuyển khoản\"; cửa hàng sẽ kiểm tra và "
                                          "xác nhận. Có thể thanh toán sau ở mục Đơn mua.")
        else:
            thong_bao(f"Đặt hàng thành công!\nMã đơn: {ma}\nTổng thanh toán: {tien(tong)}\n\n"
                      "Cửa hàng sẽ xác nhận đơn sớm. Bạn theo dõi trạng thái ở mục Đơn mua.", "Đặt hàng thành công")
        self.ch.mo(DonMua)


# ===========================================================================
# Đơn mua
# ===========================================================================
TAB_DON = ["Tất cả", "Chờ xác nhận", "Đang giao", "Hoàn thành", "Đã hủy"]


class DonMua(tk.Frame):
    def __init__(self, cha, cua_hang, tab="Tất cả"):
        super().__init__(cha, bg=NEN)
        self.ch, self.tab = cua_hang, tab
        if not self.ch.khach:
            o = the(self, padx=40, pady=40)
            o.pack(pady=60)
            nhan(o, "Vui lòng đăng nhập để xem đơn mua", font=F_TIEU_DE).pack()
            nut(o, "Đăng nhập", lambda: self.ch.can_dang_nhap(lambda: self.ch.mo(DonMua))).pack(pady=(14, 0))
            return
        thanh = tk.Frame(self, bg=TRANG)
        thanh.pack(fill="x", padx=28, pady=(14, 0))
        for t in TAB_DON:
            chon = t == tab
            b = tk.Button(thanh, text=t, relief="flat", bd=0, font=FONT_DAM if chon else FONT, cursor="hand2",
                          bg=TRANG, fg=CAM if chon else MAU["chu"], padx=18, pady=10,
                          command=lambda x=t: self.ch.mo(DonMua, tab=x))
            b.pack(side="left", expand=True, fill="x")
        cuon = CuonDoc(self, NEN)
        cuon.pack(fill="both", expand=True)
        k = tk.Frame(cuon.ben_trong, bg=NEN)
        k.pack(fill="both", expand=True, padx=28, pady=10)
        ds = ch.don_mua(self.ch.khach["id"], None if tab == "Tất cả" else tab)
        if not ds:
            o = the(k, padx=40, pady=40)
            o.pack(fill="x")
            nhan(o, "Chưa có đơn hàng", fg=XAM, font=F_TIEU_DE).pack()
        for d in ds:
            self._the_don(k, d)

    def _the_don(self, cha, d):
        f = the(cha)
        f.pack(fill="x", pady=(0, 10))
        dau = tk.Frame(f, bg=TRANG)
        dau.pack(fill="x")
        kenh = d["hinh_thuc_nhan"] or "Mua tại quầy"
        nhan(dau, f"{d['ma']}   •   {sv.hien_ngay(d['thoi_gian'])}   •   {kenh}"
                  f"{' – ' + d['chi_nhanh'] if d['chi_nhanh'] and d['hinh_thuc_nhan'] != 'Giao tận nơi' else ''}",
             fg=XAM, font=FONT_NHO).pack(side="left")
        mau_tt = {"Hoàn thành": MAU["luc"], "Đã hủy": XAM}.get(d["trang_thai"], CAM)
        nhan(dau, d["trang_thai"].upper(), fg=mau_tt, font=FONT_DAM).pack(side="right")
        tk.Frame(f, bg="#eeeeee", height=1).pack(fill="x", pady=8)
        for it in d["items"]:
            r = tk.Frame(f, bg=TRANG)
            r.pack(fill="x", pady=3)
            tk.Label(r, image=anh_san_pham(it["anh"], 60), bg=TRANG).pack(side="left")
            o = tk.Frame(r, bg=TRANG)
            o.pack(side="left", padx=10)
            nhan(o, it["ten"], anchor="w").pack(fill="x")
            nhan(o, f"x{it['so_luong']}   •   Bảo hành {it.get('bao_hanh_thang') or 0} tháng", fg=XAM,
                 anchor="w").pack(fill="x")
            if it.get("serial"):
                nhan(o, "Serial: " + ", ".join(it["serial"]), fg=MAU["xanh"], anchor="w",
                     font=("Consolas", 9)).pack(fill="x")
            nhan(r, tien(it["don_gia"] * it["so_luong"]), fg=CAM).pack(side="right")
        tk.Frame(f, bg="#eeeeee", height=1).pack(fill="x", pady=8)
        chan = tk.Frame(f, bg=TRANG)
        chan.pack(fill="x")
        phi_bh = d.get("phi_bao_hiem") or 0
        nhan(chan, f"Thành tiền:  {tien(db.phai_tra(d))}", fg=CAM,
             font=("Segoe UI", 13, "bold")).pack(side="right")
        if d["giam_gia"] or d["phi_van_chuyen"] or phi_bh or d.get("tru_thu_cu"):
            phan = [f"giảm {tien(d['giam_gia'])}", f"phí giao {tien(d['phi_van_chuyen'])}"]
            if phi_bh:
                phan.append(f"bảo hiểm {tien(phi_bh)}")
            if d.get("tru_thu_cu"):
                phan.append(f"máy cũ {d['ma_thu_cu']} -{tien(d['tru_thu_cu'])}")
            nhan(chan, f"({', '.join(phan)})   ", fg=XAM, font=FONT_NHO).pack(side="right")
        mau_tt = {"Đã thanh toán": MAU["luc"], "Chờ xác nhận chuyển khoản": "#d97706",
                  "Chưa thanh toán": CAM}.get(d["trang_thai_tt"], XAM)
        nhan(chan, f"{d['phuong_thuc_tt']}  •  {d['trang_thai_tt'] or ''}", fg=mau_tt, font=FONT_NHO).pack(side="left")
        hd = d.get("tra_gop")
        if hd and hd["hinh_thuc"] == "Cửa hàng" and hd["trang_thai"] != tg.TT_HUY:
            if hd["trang_thai"] == tg.TT_CHO_TRA_TRUOC:
                txt = f"Trả góp: cần chuyển trả trước {tien(hd['tien_tra_truoc'])} để cửa hàng gửi hàng."
            elif hd["ky_tiep"]:
                k = hd["ky_tiep"]
                txt = (f"Trả góp: đã trả {tien(hd['da_thu'])}, còn {tien(hd['con_lai'])}  •  Kỳ {k['ky_so']}/{hd['so_ky']}: "
                       f"{tien(k['so_tien'])}, hạn {sv.hien_ngay(k['han_tra'])}"
                       + (f"  •  QUÁ HẠN {hd['qua_han']} ngày" if hd["qua_han"] else ""))
            else:
                txt = "Trả góp: đã tất toán."
            nhan(f, txt, fg=MAU["do"] if hd["qua_han"] else MAU["xanh"], font=FONT_DAM, anchor="w").pack(
                fill="x", pady=(8, 0))
        elif hd and hd["hinh_thuc"] == "Đối tác":
            nhan(f, f"Trả sau qua {hd['doi_tac']}: {hd['trang_thai']}"
                    + (f" (mã giao dịch {hd['ma_giao_dich']})" if hd["ma_giao_dich"] else ""),
                 fg=MAU["xanh"], font=FONT_DAM, anchor="w").pack(fill="x", pady=(8, 0))
        if d.get("bao_no"):
            nhan(f, "⚠ Bạn đã nhận hàng nhưng đơn chưa được thanh toán" +
                 (" (cửa hàng đang kiểm tra khoản chuyển của bạn)." if d["trang_thai_tt"] == tt.TT_CHO
                  else ". Vui lòng bấm \"Thanh toán QR\" để chuyển khoản."),
                 fg=MAU["do"], font=FONT_DAM, anchor="w").pack(fill="x", pady=(8, 0))
        nuts = tk.Frame(f, bg=TRANG)
        nuts.pack(fill="x", pady=(10, 0))
        tt_don = d["trang_thai"]
        if tt_don in ("Đang giao", "Chờ lấy hàng"):
            nut(nuts, "Đã nhận được hàng", lambda: self.da_nhan(d)).pack(side="right", padx=(8, 0))
        if tt.dung_qr(d["phuong_thuc_tt"]) and d["trang_thai_tt"] in ("Chưa thanh toán", "Đang trả góp") \
                and tt_don != "Đã hủy":
            nut(nuts, "Thanh toán kỳ này (QR)" if d["trang_thai_tt"] == "Đang trả góp" else "Thanh toán QR",
                lambda: self.thanh_toan_qr(d)).pack(side="right", padx=(8, 0))
        if hd and hd["trang_thai"] == tg.TT_CHO_DOI_TAC and tt_don != "Đã hủy":
            nut(nuts, f"Hoàn tất với {hd['doi_tac']}", lambda: self.mo_doi_tac(d)).pack(side="right", padx=(8, 0))
        if tt_don == "Hoàn thành" and any(not it["da_danh_gia"] for it in d["items"]):
            nut(nuts, "Đánh giá", lambda: self.danh_gia(d)).pack(side="right", padx=(8, 0))
        if tt_don in ("Hoàn thành", "Đã hủy"):
            tk.Button(nuts, text="Mua lại", relief="solid", bd=1, bg=TRANG, font=FONT, padx=14, pady=5, cursor="hand2",
                      command=lambda: self.mua_lai(d)).pack(side="right", padx=(8, 0))
        if tt_don == "Chờ xác nhận":
            tk.Button(nuts, text="Hủy đơn", relief="solid", bd=1, bg=TRANG, font=FONT, padx=14, pady=5, cursor="hand2",
                      command=lambda: self.huy(d)).pack(side="right", padx=(8, 0))
        tk.Button(nuts, text="Xem tiến trình", relief="flat", bd=0, bg=TRANG, fg=MAU["xanh"], font=FONT, cursor="hand2",
                  command=lambda: self.tien_trinh(d)).pack(side="left")

    def thanh_toan_qr(self, d):
        try:
            info = tt.qr_cho_don(d["id"], self.ch.khach["id"])
        except ValueError as e:
            bao_loi(e)
            return
        if hop_qr_thanh_toan(self, info, khi_xac_nhan=lambda: tt.khach_bao_da_chuyen(self.ch.khach["id"], d["id"]),
                             ghi_chu=f"{info['muc']}: {tien(info['so_tien'])}"):
            self.ch.mo(DonMua, tab=self.tab)

    def mo_doi_tac(self, d):
        cong_doi_tac(self, self.ch.khach, d)
        self.ch.mo(DonMua, tab=self.tab)

    def tien_trinh(self, d):
        dong = [f"Đơn {d['ma']} – {d['trang_thai']}", f"Người nhận: {d['nguoi_nhan'] or ''} – {d['sdt_nhan'] or ''}"]
        if d["hinh_thuc_nhan"] == "Giao tận nơi":
            dong.append(f"Giao đến: {d['dia_chi_nhan']}")
        elif d["chi_nhanh"]:
            dong.append(f"Nhận tại: {d['chi_nhanh']}")
        dong.append(f"Thanh toán: {d['phuong_thuc_tt']}")
        if d.get("phi_bao_hiem"):
            dong.append(f"Bảo hiểm đơn hàng: {tien(d['phi_bao_hiem'])} (đã mua)")
        if d.get("tru_thu_cu"):
            dong.append(f"Thu cũ đổi mới {d['ma_thu_cu']}: máy cũ trừ {tien(d['tru_thu_cu'])}, "
                        f"trợ giá {tien(d['tro_gia_thu_cu'])} (đã tính trong giảm giá)")
        hd = d.get("tra_gop")
        if hd and hd["hinh_thuc"] == "Cửa hàng":
            dong.append(f"\nTrả góp tại cửa hàng – {hd['trang_thai']}: trả trước {tien(hd['tien_tra_truoc'])}"
                        f" ({'đã trả' if hd['trang_thai'] in (tg.TT_DANG_GOP, tg.TT_TAT_TOAN) else 'chưa trả'})")
            if hd["ky"]:
                dong += [f"  Kỳ {k['ky_so']:>2}: hạn {sv.hien_ngay(k['han_tra'])}   {tien(k['so_tien'])}   {k['trang_thai']}"
                         for k in hd["ky"]]
            elif hd.get("ke_hoach"):
                dong.append(f"  {len(hd['ke_hoach'])} kỳ × {tien(hd['ke_hoach'][0])}, kỳ đầu sau 30 ngày kể từ ngày "
                            "cửa hàng xác nhận khoản trả trước")
        elif hd:
            dong.append(f"Trả sau qua {hd['doi_tac']}: {hd['trang_thai']}"
                        + (f", mã giao dịch {hd['ma_giao_dich']}" if hd["ma_giao_dich"] else ""))
        sr = [f"  {it['ten']}: {', '.join(it['serial'])}" for it in d["items"] if it.get("serial")]
        if sr:
            dong.append("\nSố serial máy (dùng khi bảo hành / sửa chữa):")
            dong += sr
        if d["ly_do_huy"]:
            dong.append(f"Lý do hủy: {d['ly_do_huy']}")
        dong.append("\nTiến trình:")
        dong += [f"  {sv.hien_ngay(x['thoi_gian'])}   {x['trang_thai']}   {x['ghi_chu'] or ''}" for x in d["lich_su"]] \
            or ["  (đơn mua tại cửa hàng)"]
        hop_van_ban(self, f"Đơn hàng {d['ma']}", "\n".join(dong), rong=70, cao=16)

    def huy(self, d):
        if hop_thoai_form(self, f"Hủy đơn {d['ma']}", [
                {"khoa": "ly_do", "nhan": "Lý do hủy *", "loai": "chon",
                 "ds": ["Muốn thay đổi sản phẩm / số lượng", "Muốn đổi địa chỉ giao hàng", "Tìm được giá tốt hơn",
                        "Đổi ý, không muốn mua nữa", "Khác"]}],
                lambda x: ch.khach_huy_don(self.ch.khach["id"], d["id"], x["ly_do"]), nut="Hủy đơn"):
            self.ch.mo(DonMua, tab=self.tab)

    def da_nhan(self, d):
        if hoi("Xác nhận bạn đã nhận được hàng và sản phẩm không có vấn đề?"):
            try:
                ch.khach_da_nhan(self.ch.khach["id"], d["id"])
            except ValueError as e:
                bao_loi(e)
                return
            if tt.dung_qr(d["phuong_thuc_tt"]) and d["trang_thai_tt"] == tt.TT_CHUA and \
                    hoi("Đơn này chưa được thanh toán. Bạn muốn quét mã QR để chuyển khoản ngay bây giờ?"):
                self.thanh_toan_qr(d)
            self.ch.mo(DonMua, tab="Hoàn thành")

    def danh_gia(self, d):
        chua = {it["ten"]: it["san_pham_id"] for it in d["items"] if not it["da_danh_gia"]}
        muc = {"5 – Tuyệt vời": 5, "4 – Hài lòng": 4, "3 – Bình thường": 3, "2 – Không hài lòng": 2, "1 – Tệ": 1}
        if hop_thoai_form(self, "Đánh giá sản phẩm", [
                {"khoa": "sp", "nhan": "Sản phẩm", "loai": "chon", "ds": list(chua), "mac_dinh": next(iter(chua)),
                 "rong": 40},
                {"khoa": "sao", "nhan": "Chất lượng", "loai": "chon", "ds": list(muc), "mac_dinh": "5 – Tuyệt vời"},
                {"khoa": "nd", "nhan": "Nhận xét", "loai": "van_ban", "cao": 4, "rong": 42}],
                lambda x: ch.danh_gia_san_pham(self.ch.khach["id"], d["id"], chua[x["sp"]], muc[x["sao"]], x["nd"]),
                nut="Gửi đánh giá"):
            thong_bao("Cảm ơn bạn đã đánh giá!")
            self.ch.mo(DonMua, tab=self.tab)

    def mua_lai(self, d):
        n = ch.mua_lai(self.ch.khach["id"], d["id"])
        self.ch.gio_chon = None
        self.ch.cap_nhat_header()
        if n:
            self.ch.mo(GioHang)
        else:
            bao_loi("Các sản phẩm trong đơn hiện đã hết hàng.")


# ===========================================================================
# Kho voucher: săn / lưu voucher, ví voucher, xác minh sinh viên
# ===========================================================================
MAU_LOAI_VC = {"Người mới": "#16a34a", "Sinh viên": "#2563eb", "Sự kiện": CAM}


class KhoVoucher(tk.Frame):
    def __init__(self, cha, cua_hang):
        super().__init__(cha, bg=NEN)
        self.ch = cua_hang
        kh = self.ch.khach
        cuon = CuonDoc(self, NEN)
        cuon.pack(fill="both", expand=True)
        k = tk.Frame(cuon.ben_trong, bg=NEN)
        k.pack(fill="both", expand=True, padx=28, pady=14)
        dau = tk.Frame(k, bg=NEN)
        dau.pack(fill="x", pady=(0, 8))
        nhan(dau, "Kho voucher", bg=NEN, fg=CAM, font=("Segoe UI", 18, "bold")).pack(side="left")
        if kh:
            sv_info = vc.thong_tin_sinh_vien(kh["id"])
            nut(dau, "Đã xác minh sinh viên" if sv_info else "Xác minh sinh viên", self.xac_minh,
                bg=MAU["xanh"] if not sv_info else "#94a3b8").pack(side="right")

        nhan(k, "Voucher đang phát", bg=NEN, font=F_TIEU_DE).pack(anchor="w", pady=(4, 6))
        ds = vc.kho_voucher(kh["id"] if kh else None)
        if not ds:
            o = the(k, padx=30, pady=24)
            o.pack(fill="x")
            nhan(o, "Hiện chưa có chương trình voucher nào.", fg=XAM).pack()
        luoi = tk.Frame(k, bg=NEN)
        luoi.pack(fill="x")
        for i, v in enumerate(ds):
            self._the_voucher(luoi, v).grid(row=i // 2, column=i % 2, sticky="nsew", padx=5, pady=5)
        luoi.columnconfigure(0, weight=1, uniform="c")
        luoi.columnconfigure(1, weight=1, uniform="c")

        nhan(k, "Ví voucher của tôi", bg=NEN, font=F_TIEU_DE).pack(anchor="w", pady=(18, 6))
        if not kh:
            o = the(k, padx=30, pady=24)
            o.pack(fill="x")
            nhan(o, "Đăng nhập để lưu và dùng voucher.", font=F_TIEU_DE).pack()
            nut(o, "Đăng nhập", lambda: self.ch.can_dang_nhap(lambda: self.ch.mo(KhoVoucher))).pack(pady=(12, 0))
            return
        vi = vc.vi_voucher(kh["id"])
        if not vi:
            o = the(k, padx=30, pady=24)
            o.pack(fill="x")
            nhan(o, "Ví voucher đang trống.", fg=XAM).pack()
        for v in vi:
            f = the(k, pady=10)
            f.pack(fill="x", pady=(0, 6))
            mau = MAU_LOAI_VC.get(v["loai"], CAM) if v["dung_duoc"] else "#9ca3af"
            tk.Frame(f, bg=mau, width=6).pack(side="left", fill="y", padx=(0, 12))
            o = tk.Frame(f, bg=TRANG)
            o.pack(side="left", fill="x", expand=True)
            nhan(o, f"[{v['loai']}]  {v['ten']}", font=FONT_DAM, anchor="w").pack(fill="x")
            nhan(o, f"{v['uu_dai']}  •  HSD {sv.hien_ngay(v['den_ngay'])}", fg=XAM, anchor="w").pack(fill="x")
            nhan(f, v["tinh_trang"], fg=MAU["luc"] if v["dung_duoc"] else XAM, font=FONT_DAM).pack(side="right")

    def _the_voucher(self, cha, v):
        f = tk.Frame(cha, bg=TRANG, padx=0, pady=0, highlightthickness=1, highlightbackground="#eeeeee")
        mau = MAU_LOAI_VC.get(v["loai"], CAM)
        trai = tk.Frame(f, bg=mau, width=120, padx=10, pady=12)
        trai.pack(side="left", fill="y")
        trai.pack_propagate(False)
        nhan(trai, v["loai"].upper(), bg=mau, fg="white", font=FONT_DAM, wraplength=100).pack(expand=True)
        nhan(trai, f"-{v['phan_tram_giam']}%", bg=mau, fg="white", font=("Segoe UI", 16, "bold")).pack(expand=True)
        giua = tk.Frame(f, bg=TRANG, padx=12, pady=10)
        giua.pack(side="left", fill="both", expand=True)
        nhan(giua, v["ten"], font=FONT_DAM, anchor="w", wraplength=330, justify="left").pack(fill="x")
        nhan(giua, v["uu_dai"], fg=XAM, anchor="w").pack(fill="x")
        luot = f"Đã lưu {v['da_phat']}/{v['so_luong']}" if v["so_luong"] else f"Đã lưu {v['da_phat']}"
        nhan(giua, f"HSD {sv.hien_ngay(v['den_ngay'])}  •  {luot}", fg=XAM, font=FONT_NHO, anchor="w").pack(fill="x")
        phai = tk.Frame(f, bg=TRANG, padx=12)
        phai.pack(side="right", fill="y")
        if v["da_luu"]:
            nhan(phai, "Đã lưu", fg=MAU["luc"], font=FONT_DAM).pack(expand=True)
        elif v["het_luot"]:
            nhan(phai, "Hết lượt", fg=XAM, font=FONT_DAM).pack(expand=True)
        elif v["khong_du_dk"]:
            nhan(phai, "Chỉ cho\nkhách mới", fg=XAM, font=FONT_NHO).pack(expand=True)
        elif v["can_xac_minh"] and self.ch.khach:
            nut(phai, "Xác minh", self.xac_minh, bg=MAU["xanh"]).pack(expand=True)
        else:
            nut(phai, "Lưu", lambda: self.luu(v)).pack(expand=True)
        return f

    def luu(self, v):
        def lam():
            try:
                vc.luu_voucher(self.ch.khach["id"], v["id"])
            except ValueError as e:
                bao_loi(e)
                return
            thong_bao(f"Đã lưu \"{v['ten']}\" vào ví voucher.")
            self.ch.mo(KhoVoucher)
        self.ch.can_dang_nhap(lam)

    def xac_minh(self):
        kh = self.ch.khach
        cu = vc.thong_tin_sinh_vien(kh["id"]) or {}
        if hop_thoai_form(self, "Xác minh sinh viên", [
                {"khoa": "ma", "nhan": "Mã sinh viên *", "mac_dinh": cu.get("ma_sinh_vien", "")},
                {"khoa": "truong", "nhan": "Tên trường *", "mac_dinh": cu.get("truong", ""), "rong": 40},
                {"khoa": "email", "nhan": "Email sinh viên (.edu.vn) *", "mac_dinh": cu.get("email_truong", ""),
                 "rong": 40}],
                lambda d: vc.xac_minh_sinh_vien(kh["id"], d["ma"], d["truong"], d["email"]), nut="Xác minh"):
            thong_bao("Đã xác minh sinh viên. Bạn có thể lưu các voucher dành cho sinh viên.")
            self.ch.mo(KhoVoucher)


# ===========================================================================
# Cổng đối tác trả sau – MÀN HÌNH MÔ PHỎNG (demo, không kết nối đối tác thật)
# ===========================================================================
MAU_DOI_TAC = {"MoMo Trả sau": "#a50064", "Kredivo": "#0a6cff"}


def cong_doi_tac(cha, khach, don):
    """Cửa sổ giả lập cổng thanh toán của đối tác tài chính, chỉ có 2 nút: duyệt thành công / từ chối."""
    hd = don.get("tra_gop") or {}
    ten = hd.get("doi_tac") or "Đối tác"
    mau = MAU_DOI_TAC.get(ten, "#334155")
    hop = tk.Toplevel(cha)
    hop.title(f"{ten} – cổng thanh toán (mô phỏng)")
    hop.configure(bg="white")
    hop.transient(cha.winfo_toplevel())
    hop.resizable(False, False)
    tk.Label(hop, text=ten.upper(), bg=mau, fg="white", font=("Segoe UI", 16, "bold"), padx=24, pady=14).pack(fill="x")
    tk.Label(hop, text="MÔI TRƯỜNG GIẢ LẬP – KHÔNG PHÁT SINH GIAO DỊCH THẬT", bg="#fef3c7", fg="#92400e",
             font=FONT_DAM, pady=6).pack(fill="x")
    k = tk.Frame(hop, bg="white", padx=26, pady=16)
    k.pack(fill="both")
    for a, b in [("Đơn vị bán", "Chuỗi cửa hàng ĐIỆN TỬ AI"), ("Mã đơn hàng", don["ma"]),
                 ("Khách hàng", f"{khach['ho_ten']} – {khach['dien_thoai']}"),
                 ("Số tiền trả sau", tien(hd.get("tong_tien") or db.phai_tra(don)))]:
        r = tk.Frame(k, bg="white")
        r.pack(fill="x", pady=3)
        tk.Label(r, text=a, bg="white", fg=MAU["phu"], width=16, anchor="w", font=FONT).pack(side="left")
        tk.Label(r, text=b, bg="white", font=FONT_DAM, anchor="w").pack(side="left")
    kq = {"ma": None}

    def tra_ve(duyet):
        try:
            kq["ma"] = tg.ket_qua_doi_tac(khach["id"], don["id"], duyet)
        except ValueError as e:
            bao_loi(e, cha=hop)
            return
        hop.destroy()
        if duyet:
            thong_bao(f"{ten} đã DUYỆT khoản trả sau.\nMã giao dịch: {kq['ma']}\n\nĐơn {don['ma']} đã được thanh toán, "
                      "cửa hàng sẽ gửi hàng sớm.", "Thanh toán thành công")
        else:
            bao_loi(f"{ten} TỪ CHỐI khoản trả sau.\nĐơn {don['ma']} đã tự hủy; voucher và phiếu thu cũ (nếu có) đã "
                    "được hoàn lại. Bạn có thể đặt lại với phương thức thanh toán khác.", "Đối tác từ chối")
    nuts = tk.Frame(hop, bg="white", padx=26, pady=14)
    nuts.pack(fill="x")
    tk.Button(nuts, text="✔ Giả lập: duyệt thành công", command=lambda: tra_ve(True), bg="#16a34a", fg="white",
              relief="flat", font=FONT_DAM, padx=16, pady=8, cursor="hand2").pack(side="left", expand=True, fill="x")
    tk.Button(nuts, text="✖ Giả lập: từ chối", command=lambda: tra_ve(False), bg="#dc2626", fg="white",
              relief="flat", font=FONT_DAM, padx=16, pady=8, cursor="hand2").pack(side="left", expand=True, fill="x",
                                                                                   padx=(10, 0))
    try:
        hop.wait_visibility()
        hop.grab_set()
    except tk.TclError:
        pass
    hop.wait_window()
    return kq["ma"]
