"""
ui/trang_chung.py - Trang Tổng quan (theo vai trò) và Trợ lý AI cho nhân viên (FR-06, FR-10).
"""
import tkinter as tk
from tkinter import ttk
from datetime import datetime, timedelta

from core import ai, auth, services as sv
from core.db import QUAN_TRI, KHO, KY_THUAT
from ui.widgets import (MAU, FONT, FONT_DAM, FONT_NHO, Trang, Bang, the_trang, the_so_lieu, BieuDoCot, tien, tien_ngan)


class KhungChat(ttk.Frame):
    """Khung hội thoại dùng chung cho chatbot tư vấn và trợ lý sự cố."""

    def __init__(self, cha, ham_tra_loi, loi_chao, goi_y=(), ten_ai="Trợ lý AI"):
        super().__init__(cha)
        self.ham_tra_loi = ham_tra_loi
        self.ten_ai = ten_ai
        khung = the_trang(self)
        khung.pack(fill="both", expand=True)
        self.o = tk.Text(khung, font=FONT, wrap="word", relief="flat", padx=14, pady=12, bg=MAU["the"])
        cuon = ttk.Scrollbar(khung, orient="vertical", command=self.o.yview)
        self.o.configure(yscrollcommand=cuon.set, state="disabled")
        cuon.pack(side="right", fill="y")
        self.o.pack(side="left", fill="both", expand=True)
        self.o.tag_configure("nguoi", foreground=MAU["xanh"], font=FONT_DAM, spacing1=8)
        self.o.tag_configure("ai", foreground=MAU["cam"], font=FONT_DAM, spacing1=8)
        self.o.tag_configure("noi_dung", lmargin1=14, lmargin2=14, spacing3=4)
        if goi_y:
            hang = ttk.Frame(self)
            hang.pack(fill="x", pady=(8, 0))
            ttk.Label(hang, text="Gợi ý:", style="Phu.TLabel").pack(side="left")
            for g in goi_y:
                ttk.Button(hang, text=g, command=lambda x=g: self.gui(x)).pack(side="left", padx=3)
        duoi = ttk.Frame(self)
        duoi.pack(fill="x", pady=(8, 0))
        self.bien = tk.StringVar()
        o_nhap = ttk.Entry(duoi, textvariable=self.bien, font=("Segoe UI", 11))
        o_nhap.pack(side="left", fill="x", expand=True, ipady=4)
        o_nhap.bind("<Return>", lambda e: self.gui())
        ttk.Button(duoi, text="Gửi", style="Chinh.TButton", command=self.gui).pack(side="left", padx=(6, 0))
        self._them(self.ten_ai, loi_chao, "ai")

    def _them(self, ai_noi, noi_dung, tag):
        self.o.configure(state="normal")
        self.o.insert("end", f"{ai_noi}\n", tag)
        self.o.insert("end", noi_dung + "\n", "noi_dung")
        self.o.configure(state="disabled")
        self.o.see("end")

    def gui(self, cau=None):
        cau = (cau if cau is not None else self.bien.get()).strip()
        if not cau:
            return
        self.bien.set("")
        self._them("Bạn", cau, "nguoi")
        try:
            tra_loi = self.ham_tra_loi(cau)
        except Exception as e:  # UC-01: dịch vụ AI lỗi -> báo rõ, không làm treo chương trình
            tra_loi = f"Xin lỗi, trợ lý AI đang gặp sự cố ({e}). Bạn vui lòng dùng chức năng tra cứu sản phẩm " \
                      f"hoặc liên hệ nhân viên."
        self._them(self.ten_ai, tra_loi, "ai")


class TongQuan(Trang):
    tieu_de = "Tổng quan"

    def __init__(self, cha, app):
        self.mo_ta = f"Xin chào {app.user['ho_ten']} – {datetime.now().strftime('%d/%m/%Y')}"
        super().__init__(cha, app)
        u = self.user
        so = sv.tong_quan(u)
        pham_vi = u.get("ten_chi_nhanh") or "toàn chuỗi"
        if u["vai_tro"] not in (QUAN_TRI, KHO, KY_THUAT):     # chỉ hiện doanh thu cho người cần xem (NFR-03)
            hang = ttk.Frame(self)
            hang.pack(fill="x")
            for i, (td, gt, mau) in enumerate([
                    (f"Doanh thu hôm nay ({pham_vi})", tien(so["dt_hom_nay"]), MAU["xanh"]),
                    ("Số đơn hôm nay", str(so["don_hom_nay"]), MAU["luc"]),
                    ("Doanh thu tháng này", tien_ngan(so["dt_thang"]), MAU["cam"])]):
                the_so_lieu(hang, td, gt, mau).grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
                hang.columnconfigure(i, weight=1)

        # Việc cần làm theo vai trò
        viec = []
        man = auth.MAN_HINH[u["vai_tro"]]
        if "don_online" in man:
            viec.append(("Đơn online chờ gửi hàng", so["don_online_cho"], "don_online", MAU["cam"]))
        if "bao_no" in man:
            from core import thanh_toan
            n_no, tien_no = thanh_toan.tong_bao_no(u)
            viec.append((f"Đơn báo nợ (đã nhận hàng, chưa trả {tien(tien_no)})", n_no, "bao_no", MAU["do"]))
        if "ton_kho" in man:
            viec.append(("Mặt hàng hết / sắp hết (AI cảnh báo)", so["sap_het"], "ton_kho", MAU["do"]))
        if auth.co_quyen(u, "kiem_tra_thiet_bi"):
            viec.append(("Máy cũ chờ kiểm tra", so["dg_cho_kiem_tra"], "thu_mua", MAU["vang"]))
        if auth.co_quyen(u, "duyet_gia_thu_mua"):
            viec.append(("Giá thu mua chờ duyệt", so["dg_cho_duyet"], "thu_mua", MAU["vang"]))
        if "dich_vu" in man:
            viec.append(("Bảo hành / sửa chữa đang xử lý", so["dv_dang_xu_ly"], "dich_vu", MAU["xanh"]))
        if auth.co_quyen(u, "duyet_khuyen_mai"):
            viec.append(("Khuyến mãi chờ duyệt", so["km_cho_duyet"], "khuyen_mai", MAU["cam"]))
        if "phan_hoi" in man:
            viec.append(("Phản hồi khách hàng mới", so["ph_moi"], "phan_hoi", MAU["xanh"]))
        if u["vai_tro"] == QUAN_TRI:
            viec.append(("Tài khoản đang hoạt động", so["so_tai_khoan"], "tai_khoan", MAU["xanh"]))
        if viec:
            ttk.Label(self, text="Việc cần chú ý", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(16, 6))
            hang2 = ttk.Frame(self)
            hang2.pack(fill="x")
            for i, (td, n, trang, mau) in enumerate(viec):
                the = the_so_lieu(hang2, td, str(n), mau, "Bấm để mở →")
                the.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 10, 0))
                hang2.columnconfigure(i, weight=1)
                for w in [the] + list(the.winfo_children()) + [c for x in the.winfo_children()
                                                               for c in x.winfo_children()]:
                    w.bind("<Button-1>", lambda e, t=trang: self.app.mo_trang(t))
                    w.configure(cursor="hand2")

        if u["vai_tro"] == QUAN_TRI:
            the = the_trang(self, padx=16, pady=12)
            the.pack(fill="both", expand=True, pady=(16, 0))
            tk.Label(the, text="Hoạt động gần đây", bg=MAU["the"], font=("Segoe UI", 12, "bold")).pack(anchor="w")
            for r in sv.ds_nhat_ky(u, gioi_han=14):
                tk.Label(the, text=f"{sv.hien_ngay(r['thoi_gian'])}   {r['nguoi']}  •  {r['hanh_dong']}  "
                                   f"{r['doi_tuong'] or ''}", bg=MAU["the"], fg=MAU["chu"], font=FONT,
                         anchor="w").pack(fill="x")
            return

        if u["vai_tro"] == KHO:
            ttk.Label(self, text="Mặt hàng cần nhập thêm tại chi nhánh (AI đề xuất)", font=("Segoe UI", 12, "bold")).pack(
                anchor="w", pady=(16, 6))
            bang = Bang(self, [("ma_sku", "Mã", 70), ("ten", "Sản phẩm", 300), ("so_luong", "Tồn", 60),
                               ("con_ngay", "Dự kiến hết sau", 120, lambda v: "—" if v is None else f"{v:.0f} ngày"),
                               ("de_xuat_nhap", "AI đề xuất nhập", 120), ("muc", "Mức cảnh báo", 120)], cao=12)
            bang.pack(fill="both", expand=True)
            bang.nap([r for r in sv.ton_kho_chi_nhanh(u, u["chi_nhanh_id"])
                      if r["muc"] in ("Hết hàng", "Sắp hết", "Cần nhập thêm")], tag=lambda r: "do" if r["muc"] != "Cần nhập thêm" else "vang")
            return
        if u["vai_tro"] == KY_THUAT:
            ttk.Label(self, text="Yêu cầu đang chờ xử lý tại chi nhánh", font=("Segoe UI", 12, "bold")).pack(
                anchor="w", pady=(16, 6))
            bang = Bang(self, [("ma", "Mã", 80), ("loai", "Loại", 150), ("khach", "Khách hàng", 160),
                               ("thiet_bi", "Thiết bị", 280), ("trang_thai", "Trạng thái", 160)], cao=12)
            bang.pack(fill="both", expand=True)
            viec_kt = [{"ma": r["ma"], "loai": "Thu mua máy cũ", "khach": r["ho_ten"], "trang_thai": r["trang_thai"],
                        "thiet_bi": f"{r['loai_thiet_bi']} {r['hang']} {r['mau_may']}"}
                       for r in sv.ds_yeu_cau_dinh_gia(u) if r["trang_thai"] in ("Chờ kiểm tra", "Chờ nhân viên định giá")]
            viec_kt += [{"ma": r["ma"], "loai": r["loai"], "khach": r["ho_ten"], "thiet_bi": r["thiet_bi"],
                         "trang_thai": r["trang_thai"]} for r in sv.ds_yeu_cau_dich_vu(u)
                        if r["trang_thai"] not in ("Hoàn thành", "Từ chối bảo hành", "Đã trả máy")]
            bang.nap(viec_kt, khoa_id="ma")
            return

        # Biểu đồ 14 ngày + dự báo 7 ngày
        the = the_trang(self, padx=16, pady=12)
        the.pack(fill="both", expand=True, pady=(16, 0))
        tk.Label(the, text="Doanh thu 14 ngày gần nhất  (cột cam: AI dự báo 7 ngày tới)", bg=MAU["the"],
                 font=("Segoe UI", 12, "bold")).pack(anchor="w")
        bd = BieuDoCot(the, cao=240)
        bd.pack(fill="both", expand=True, pady=(6, 0))
        hn = datetime.now()
        cn = auth.pham_vi_chi_nhanh(u)
        qua_khu = ai._doanh_thu_ngay(cn, (hn - timedelta(days=13)).strftime("%Y-%m-%d"), hn.strftime("%Y-%m-%d"))
        du_bao = ai.du_bao_doanh_thu(cn)
        nhan = [d[8:10] + "/" + d[5:7] for d, _ in qua_khu + du_bao]
        bd.dat(nhan, [v for _, v in qua_khu + du_bao], [False] * len(qua_khu) + [True] * len(du_bao))


class TroLyAI(Trang):
    tieu_de = "Trợ lý AI"
    mo_ta = "Hỗ trợ nhân viên tư vấn khách hàng và chẩn đoán sơ bộ sự cố"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True)
        t1, t2 = ttk.Frame(nb, padding=10), ttk.Frame(nb, padding=10)
        nb.add(t1, text="Tư vấn sản phẩm (FR-06)")
        nb.add(t2, text="Chẩn đoán sự cố (FR-10)")
        bot = ai.TuVanAI(chi_nhanh_id=self.user.get("chi_nhanh_id"))
        KhungChat(t1, bot.tra_loi, ai.CAU_CHAO,
                  ["Laptop cho sinh viên tầm 15 triệu", "PC chơi game 25 triệu", "rẻ hơn", "làm lại"]).pack(
            fill="both", expand=True)
        KhungChat(t2, ai.tro_ly_su_co,
                  "Mô tả hiện tượng của thiết bị, mình sẽ gợi ý các bước kiểm tra an toàn và nguyên nhân thường gặp. "
                  "Kết luận chính thức luôn do kỹ thuật viên đưa ra sau khi kiểm tra trực tiếp.",
                  ["Laptop không lên nguồn", "Máy chạy chậm, hay treo", "Điện thoại bị vào nước"]).pack(
            fill="both", expand=True)
