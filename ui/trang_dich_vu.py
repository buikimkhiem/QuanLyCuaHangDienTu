"""
ui/trang_dich_vu.py - Thu mua máy cũ (FR-07, FR-08) và Bảo hành - Sửa chữa (FR-09, FR-10).
Gồm 2 form dùng chung cho cả khách hàng (cổng khách hàng) và nhân viên (tiếp nhận tại quầy).
"""
import tkinter as tk
from tkinter import ttk
from datetime import datetime, timedelta

from core import ai, auth, serial, services as sv
from ui.widgets import (MAU, FONT_DAM, FONT_NHO, Trang, Bang, Form, VanBan, the_trang, hop_thoai_form,
                        hop_van_ban, thong_bao, bao_loi, tien, hoi, thuc_hien)


def hop_tra_cuu_serial(cha, so_serial=""):
    """Hộp thoại tra cứu số serial máy (nhân viên): sản phẩm, đơn bán, khách mua, hạn bảo hành."""
    hop = tk.Toplevel(cha)
    hop.title("Tra cứu số serial máy")
    hop.configure(bg=MAU["nen"])
    hop.transient(cha.winfo_toplevel())
    k = the_trang(hop, padx=16, pady=12)
    k.pack(fill="both", expand=True, padx=12, pady=12)
    h = tk.Frame(k, bg=MAU["the"])
    h.pack(fill="x")
    tk.Label(h, text="Số serial:", bg=MAU["the"], font=FONT_DAM).pack(side="left")
    bien = tk.StringVar(value=so_serial)
    o = ttk.Entry(h, textvariable=bien, width=24, font=("Consolas", 11))
    o.pack(side="left", padx=8)
    vb = VanBan(k, cao=9, width=70)

    def tim():
        ma = bien.get().strip()
        if not ma:
            vb.ghi([("Nhập số serial in trên hóa đơn hoặc dưới đáy máy (vd: SNDLAB23CD45).", "phu")])
            return
        info = serial.tra_cuu(ma)
        if info is None:
            vb.ghi([(serial.mo_ta(None), "do")])
            return
        doan = [(serial.mo_ta(info, day_du=True), "dam")]
        if info["trang_thai"] == serial.DA_BAN:
            doan.append(("\n\nMáy CÒN hạn bảo hành – tiếp nhận bảo hành miễn phí theo chính sách.", "luc")
                        if info["con_bao_hanh"] else
                        ("\n\nMáy ĐÃ HẾT hạn bảo hành – tiếp nhận dạng sửa chữa có phí.", "do"))
        vb.ghi(doan)

    ttk.Button(h, text="Tra cứu", style="Chinh.TButton", command=tim).pack(side="left")
    o.bind("<Return>", lambda e: tim())
    vb.pack(fill="both", expand=True, pady=(10, 0))
    tim()
    o.focus_set()
    return hop


def _ds_chi_nhanh():
    return {c["ten"]: c["id"] for c in sv.ds_chi_nhanh()}


# ===========================================================================
# Form định giá thiết bị cũ (US-03 / UC-02)
# ===========================================================================
class FormDinhGia(ttk.Frame):
    def __init__(self, cha, user=None, khi_xong=None):
        super().__init__(cha)
        self.user, self.khi_xong = user, khi_xong
        self.cn_map = _ds_chi_nhanh()
        trai = the_trang(self, padx=16, pady=12)
        trai.pack(side="left", fill="both", expand=True)
        phai = ttk.Frame(self)
        phai.pack(side="left", fill="both", expand=True, padx=(12, 0))

        tk.Label(trai, text="1. Thông tin thiết bị", bg=MAU["the"], font=("Segoe UI", 12, "bold")).pack(anchor="w")
        tk.Label(trai, text="Các trường có dấu * là bắt buộc (laptop cần thêm cấu hình).", bg=MAU["the"],
                 fg=MAU["phu"], font=FONT_NHO).pack(anchor="w", pady=(0, 6))
        self.form_tb = Form(trai, [
            {"khoa": "loai_thiet_bi", "nhan": "Loại thiết bị *", "loai": "chon", "ds": ai.LOAI_HO_TRO + ["Khác"]},
            {"khoa": "hang", "nhan": "Hãng *"},
            {"khoa": "mau_may", "nhan": "Model / tên máy *"},
            {"khoa": "cau_hinh", "nhan": "Cấu hình"},
            {"khoa": "nam_mua", "nhan": "Năm mua *", "mac_dinh": datetime.now().year - 2},
            {"khoa": "gia_mua_moi", "nhan": "Giá mua mới (đ) *"},
            {"khoa": "man_hinh", "nhan": "Màn hình *", "loai": "chon", "ds": ai.MAN_HINH_OPT},
            {"khoa": "ngoai_hinh", "nhan": "Ngoại hình *", "loai": "chon", "ds": ai.NGOAI_HINH_OPT},
            {"khoa": "pin", "nhan": "Pin còn (%) *", "mac_dinh": 85},
            {"khoa": "hoat_dong", "nhan": "Hoạt động *", "loai": "chon", "ds": ai.HOAT_DONG_OPT, "rong": 34},
            {"khoa": "phu_kien", "nhan": "Phụ kiện *", "loai": "chon", "ds": ai.PHU_KIEN_OPT}], nen="the")
        self.form_tb.pack(fill="x")
        ttk.Button(trai, text="✦ Ước tính khoảng giá (AI)", style="Cam.TButton", command=self.uoc_tinh).pack(
            anchor="e", pady=(10, 0))

        kq = the_trang(phai, padx=14, pady=10)
        kq.pack(fill="both", expand=True)
        tk.Label(kq, text="Kết quả định giá tham khảo", bg=MAU["the"], font=("Segoe UI", 12, "bold")).pack(anchor="w")
        self.vb = VanBan(kq, cao=12)
        self.vb.pack(fill="both", expand=True)
        self.vb.ghi([("Nhập thông tin thiết bị rồi bấm \"Ước tính khoảng giá\".\n\n", "phu"),
                     ("Lưu ý: giá do AI đưa ra chỉ để tham khảo. Giá thu mua chính thức được xác nhận sau khi kỹ thuật "
                      "viên kiểm tra và người có thẩm quyền phê duyệt (BR-01, BR-02).", "phu")])

        dl = the_trang(phai, padx=14, pady=10)
        dl.pack(fill="x", pady=(12, 0))
        tk.Label(dl, text="2. Đặt lịch kiểm tra tại chi nhánh", bg=MAU["the"], font=("Segoe UI", 12, "bold")).pack(
            anchor="w", pady=(0, 6))
        self.form_kh = Form(dl, [
            {"khoa": "ho_ten", "nhan": "Họ tên *"}, {"khoa": "dien_thoai", "nhan": "Số điện thoại *"},
            {"khoa": "chi_nhanh", "nhan": "Chi nhánh *", "loai": "chon", "ds": list(self.cn_map),
             "mac_dinh": (user or {}).get("ten_chi_nhanh") or ""},
            {"khoa": "ngay_hen", "nhan": "Ngày hẹn *", "mac_dinh": (datetime.now() + timedelta(days=1)).strftime("%d/%m/%Y")}], so_cot=2, nen="the")
        self.form_kh.pack(fill="x")
        ttk.Button(dl, text="Gửi yêu cầu & đặt lịch", style="Chinh.TButton", command=self.gui).pack(
            anchor="e", pady=(8, 0))

    def uoc_tinh(self):
        try:
            kq = sv.uoc_tinh_gia(self.form_tb.lay())
        except ValueError as e:
            self.vb.ghi([("Chưa thể định giá\n", "do"), str(e)])
            return
        if not kq["ok"]:
            self.vb.ghi([("Chưa thể định giá tự động\n\n", "do"), kq["thong_bao"],
                         ("\n\nBạn vẫn có thể đặt lịch để nhân viên định giá trực tiếp.", "phu")])
            return
        self.vb.ghi([("Khoảng giá tham khảo:\n", "dam"), (f"{tien(kq['min'])}  –  {tien(kq['max'])}\n\n", "luc"),
                     ("Các yếu tố ảnh hưởng đến giá:\n", "dam")] +
                    [f"  • {g}\n" for g in kq["giai_thich"]] + [("\n" + kq["thong_bao"], "do")])

    def gui(self):
        kh = self.form_kh.lay()
        try:
            ma, kq = sv.tao_yeu_cau_dinh_gia(self.form_tb.lay(), kh["ho_ten"], kh["dien_thoai"],
                                             self.cn_map.get(kh["chi_nhanh"]), kh["ngay_hen"], self.user)
        except (ValueError, PermissionError) as e:
            bao_loi(e)
            return
        gia = f"Giá tham khảo: {tien(kq['min'])} – {tien(kq['max'])}\n" if kq["ok"] else \
            "Thiết bị sẽ được nhân viên định giá trực tiếp.\n"
        thong_bao(f"Đã tạo yêu cầu {ma}.\n{gia}Lịch kiểm tra: {kh['ngay_hen']} tại {kh['chi_nhanh']}.\n\n"
                  f"Dùng mã {ma} và số điện thoại để tra cứu kết quả.", "Gửi yêu cầu thành công")
        self.form_tb.xoa()
        if self.khi_xong:
            self.khi_xong()


# ===========================================================================
# Form gửi yêu cầu bảo hành / sửa chữa (US-05 / UC-03)
# ===========================================================================
class FormDichVu(ttk.Frame):
    def __init__(self, cha, user=None, khi_xong=None):
        super().__init__(cha)
        self.user, self.khi_xong = user, khi_xong
        self.cn_map = _ds_chi_nhanh()
        trai = the_trang(self, padx=16, pady=12)
        trai.pack(side="left", fill="both", expand=True)
        tk.Label(trai, text="Thông tin yêu cầu", bg=MAU["the"], font=("Segoe UI", 12, "bold")).pack(anchor="w",
                                                                                                    pady=(0, 6))
        self.form = Form(trai, [
            {"khoa": "loai", "nhan": "Loại yêu cầu *", "loai": "chon", "ds": ["Bảo hành", "Sửa chữa"],
             "mac_dinh": "Bảo hành"},
            {"khoa": "ho_ten", "nhan": "Họ tên *"}, {"khoa": "dien_thoai", "nhan": "Số điện thoại *"},
            {"khoa": "email", "nhan": "Email"},
            {"khoa": "chi_nhanh", "nhan": "Chi nhánh tiếp nhận *", "loai": "chon", "ds": list(self.cn_map),
             "mac_dinh": (user or {}).get("ten_chi_nhanh") or ""},
            {"khoa": "thiet_bi", "nhan": "Thiết bị *"},
            {"khoa": "so_serial", "nhan": "Số serial máy"},
            {"khoa": "ma_don_hang", "nhan": "Mã đơn hàng"},
            {"khoa": "mo_ta", "nhan": "Mô tả sự cố *", "loai": "van_ban", "cao": 4, "rong": 40}], nen="the")
        self.form.pack(fill="x")
        h = tk.Frame(trai, bg=MAU["the"])
        h.pack(fill="x", pady=(10, 0))
        ttk.Button(h, text="Gửi yêu cầu", style="Chinh.TButton", command=self.gui).pack(side="right")
        ttk.Button(h, text="✦ AI hướng dẫn sơ bộ", style="Cam.TButton", command=self.huong_dan).pack(
            side="right", padx=6)

        phai = the_trang(self, padx=14, pady=10)
        phai.pack(side="left", fill="both", expand=True, padx=(12, 0))
        tk.Label(phai, text="Hướng dẫn sơ bộ & kết quả", bg=MAU["the"], font=("Segoe UI", 12, "bold")).pack(anchor="w")
        self.vb = VanBan(phai, cao=20)
        self.vb.pack(fill="both", expand=True)
        self.vb.ghi([("Mô tả sự cố rồi bấm \"AI hướng dẫn sơ bộ\" để nhận các bước kiểm tra an toàn trước khi mang máy "
                      "đến cửa hàng.\n\n", "phu"),
                     ("Kết luận bảo hành chính thức do kỹ thuật viên quyết định sau khi kiểm tra (BR-05).", "phu")])

    def huong_dan(self):
        mo_ta = self.form.lay()["mo_ta"]
        if not mo_ta:
            bao_loi("Hãy nhập mô tả sự cố trước.")
            return
        self.vb.ghi(ai.tro_ly_su_co(mo_ta))

    def gui(self):
        d = self.form.lay()
        try:
            ma, so_bo = sv.tao_yeu_cau_dich_vu(d["loai"], d["ho_ten"], d["dien_thoai"], self.cn_map.get(d["chi_nhanh"]),
                                               d["thiet_bi"], d["mo_ta"], d["email"], d["ma_don_hang"], d["so_serial"],
                                               user=self.user)
        except (ValueError, PermissionError) as e:
            bao_loi(e)
            return
        self.vb.ghi([("Đã tiếp nhận yêu cầu\n", "luc"), (f"Mã tra cứu: {ma}\n\n", "dam"),
                     ("Đánh giá sơ bộ:\n", "dam"), so_bo,
                     ("\n\nDùng mã tra cứu và số điện thoại để theo dõi tiến độ xử lý.", "phu")])
        thong_bao(f"Đã tiếp nhận yêu cầu. Mã tra cứu: {ma}", "Gửi thành công")
        self.form.xoa()
        self.form.dat({"loai": "Bảo hành", "chi_nhanh": (self.user or {}).get("ten_chi_nhanh") or ""})
        if self.khi_xong:
            self.khi_xong()


def mo_cua_so_form(cha, lop, tieu_de, user, khi_xong):
    hop = tk.Toplevel(cha)
    hop.title(tieu_de)
    hop.geometry("1150x640")
    hop.configure(bg=MAU["nen"])
    hop.transient(cha.winfo_toplevel())
    lop(hop, user=user, khi_xong=lambda: (khi_xong(), hop.destroy())).pack(fill="both", expand=True, padx=16, pady=16)
    return hop


# ===========================================================================
# Trang nhân viên: Thu mua máy cũ (US-04)
# ===========================================================================
class ThuMua(Trang):
    tieu_de = "Thu mua máy cũ"
    mo_ta = "AI định giá tham khảo → kỹ thuật viên kiểm tra → người có thẩm quyền duyệt giá"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        u = self.user
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 8))
        ttk.Label(loc, text="Trạng thái:").pack(side="left")
        self.bien_tt = tk.StringVar(value="Tất cả")
        cb = ttk.Combobox(loc, textvariable=self.bien_tt, values=["Tất cả"] + sv.TT_DINH_GIA, state="readonly",
                          width=22)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self.tai())
        ttk.Button(self.thanh_cong_cu, text="+ Tạo yêu cầu tại quầy", style="Chinh.TButton",
                   command=lambda: mo_cua_so_form(self, FormDinhGia, "Định giá máy cũ tại quầy", u, self.tai)).pack(
            side="left", padx=3)
        if auth.co_quyen(u, "kiem_tra_thiet_bi"):
            ttk.Button(loc, text="Ghi nhận kết quả kiểm tra", style="Cam.TButton", command=self.kiem_tra).pack(
                side="left", padx=3)
        if auth.co_quyen(u, "duyet_gia_thu_mua"):
            ttk.Button(loc, text="Duyệt giá chính thức", style="Luc.TButton", command=self.duyet).pack(side="left",
                                                                                                      padx=3)
        if auth.co_quyen(u, "kiem_tra_thiet_bi") or auth.co_quyen(u, "duyet_gia_thu_mua"):
            ttk.Button(loc, text="Khách đồng ý bán", command=lambda: self.chot(True)).pack(side="left", padx=3)
            ttk.Button(loc, text="Khách không bán", command=lambda: self.chot(False)).pack(side="left", padx=3)
        self.bang = Bang(self, [("ma", "Mã", 70), ("ngay_tao", "Ngày tạo", 110, sv.hien_ngay),
                                ("ho_ten", "Khách hàng", 140), ("dien_thoai", "SĐT", 100), ("thiet_bi", "Thiết bị", 220),
                                ("gia_ai", "Giá AI tham khảo", 180), ("gia_de_xuat", "Giá KTV đề xuất", 110,
                                                                       lambda v: tien(v) if v else "—"),
                                ("gia_chinh_thuc", "Giá chính thức", 110, lambda v: tien(v) if v else "—"),
                                ("trang_thai", "Trạng thái", 140)], cao=12)
        self.bang.pack(fill="both", expand=True)
        self.bang.khi_chon(self.xem)
        self.ct = VanBan(self, cao=9)
        self.ct.pack(fill="x", pady=(8, 0))
        self.tai()

    def tai(self):
        tt = self.bien_tt.get()
        rows = []
        for r in sv.ds_yeu_cau_dinh_gia(self.user, None if tt == "Tất cả" else tt):
            r = dict(r)
            r["thiet_bi"] = f"{r['loai_thiet_bi']} {r['hang']} {r['mau_may']}"
            r["gia_ai"] = f"{tien(r['gia_ai_min'])} – {tien(r['gia_ai_max'])}" if r["gia_ai_min"] else "Chưa định giá"
            rows.append(r)
        mau = {"Chờ kiểm tra": "vang", "Chờ nhân viên định giá": "vang", "Chờ duyệt giá": "do", "Đã duyệt": "luc",
               "Từ chối": "xam", "Khách không bán": "xam"}
        self.bang.nap(rows, tag=lambda r: mau.get(r["trang_thai"]))
        self.ct.ghi("Chọn một yêu cầu để xem chi tiết.")

    def xem(self, r):
        if not r:
            return
        doan = [(f"{r['ma']} – {r['thiet_bi']} – {r['trang_thai']}\n", "dam"),
                f"Khách: {r['ho_ten']} ({r['dien_thoai']}) • {r['chi_nhanh']} • hẹn kiểm tra {sv.hien_ngay(r['ngay_hen'])}\n",
                f"Khai báo: mua năm {r['nam_mua']}, giá mới {tien(r['gia_mua_moi'])}, màn hình {r['man_hinh']}, "
                f"ngoại hình {r['ngoai_hinh']}, pin {r['pin']}%, {r['hoat_dong']}, {r['phu_kien']}"
                + (f", cấu hình {r['cau_hinh']}" if r["cau_hinh"] else "") + "\n",
                ("AI: ", "xanh"), (r["giai_thich_ai"] or "").replace("\n", " | ") + "\n"]
        if r["ket_qua_kiem_tra"]:
            doan += [("Kiểm tra thực tế: ", "dam"), f"{r['ket_qua_kiem_tra']} – KTV {r['ky_thuat_vien']} đề xuất "
                                                   f"{tien(r['gia_de_xuat'])}\n"]
        if r["thoi_gian_duyet"]:
            doan += [("Phê duyệt: ", "dam"), f"{r['nguoi_duyet']} lúc {sv.hien_ngay(r['thoi_gian_duyet'])} – "
                                            f"{'giá ' + tien(r['gia_chinh_thuc']) if r['gia_chinh_thuc'] else 'từ chối'}"
                                            f"{' – lý do: ' + r['ly_do_duyet'] if r['ly_do_duyet'] else ''}"]
        self.ct.ghi(doan)

    def _chon(self):
        r = self.bang.chon()
        if not r:
            bao_loi("Hãy chọn một yêu cầu.")
        return r

    def kiem_tra(self):
        r = self._chon()
        if not r:
            return
        goi_y = int((r["gia_ai_min"] + r["gia_ai_max"]) / 2 / 100000) * 100000 if r["gia_ai_min"] else ""
        if hop_thoai_form(self, f"Kết quả kiểm tra {r['ma']}", [
                {"khoa": "kq", "nhan": "Kết quả kiểm tra *", "loai": "van_ban", "cao": 4, "rong": 42},
                {"khoa": "gia", "nhan": "Giá đề xuất (đ) *", "mac_dinh": goi_y}],
                lambda d: sv.cap_nhat_kiem_tra(self.user, r["id"], d["kq"], d["gia"]),
                ghi_chu="Giá đề xuất được gợi ý từ trung bình khoảng giá AI; kỹ thuật viên điều chỉnh theo thực tế."):
            thong_bao("Đã ghi nhận. Yêu cầu chuyển sang Chờ duyệt giá.")
            self.tai()

    def duyet(self):
        r = self._chon()
        if not r:
            return
        if hop_thoai_form(self, f"Duyệt giá {r['ma']}", [
                {"khoa": "qd", "nhan": "Quyết định *", "loai": "chon", "ds": ["Đồng ý", "Từ chối"], "mac_dinh": "Đồng ý"},
                {"khoa": "gia", "nhan": "Giá chính thức (đ)", "mac_dinh": r["gia_de_xuat"] or ""},
                {"khoa": "ly_do", "nhan": "Lý do", "rong": 40}],
                lambda d: sv.duyet_gia_thu_mua(self.user, r["id"], d["qd"] == "Đồng ý", d["gia"], d["ly_do"]),
                nut="Xác nhận", ghi_chu="Bắt buộc ghi lý do khi từ chối hoặc khi đổi giá so với đề xuất. Người duyệt "
                                        "và thời gian được lưu lại (AC-04.3, AC-04.4)."):
            thong_bao("Đã lưu quyết định. Khách hàng có thể tra cứu giá chính thức.")
            self.tai()

    def chot(self, dong_y):
        r = self._chon()
        if not r:
            return
        if not dong_y:
            if hoi(f"Xác nhận khách KHÔNG bán máy ({r['ma']})?"):
                thuc_hien(sv.ket_thuc_thu_mua, self.user, r["id"], False)
                self.tai()
            return
        if r["trang_thai"] != "Đã duyệt":
            bao_loi("Chỉ chốt giao dịch sau khi giá chính thức đã được duyệt.")
            return
        kq = {}
        if hop_thoai_form(self, f"Chốt thu mua {r['ma']} – {sv.ai.tien(r['gia_chinh_thuc'] or 0)}", [
                {"khoa": "ht", "nhan": "Khách nhận tiền", "loai": "chon", "ds": ["Tiền mặt", "Thu cũ đổi mới"],
                 "mac_dinh": "Tiền mặt", "rong": 30}],
                lambda d: kq.update(mc=sv.ket_thuc_thu_mua(self.user, r["id"], True, d["ht"]), ht=d["ht"]),
                nut="Chốt thu mua",
                ghi_chu="Tiền mặt: trả tiền cho khách ngay.\nThu cũ đổi mới: mã yêu cầu này thành PHIẾU trừ tiền khi "
                        "khách mua laptop mới (tại quầy hoặc trên cửa hàng online), cửa hàng trợ giá thêm.\n"
                        "Máy tự nhập KHO MÁY CŨ của chi nhánh với serial riêng, trạng thái Chờ tân trang."):
            ma, so = kq["mc"]
            thong_bao(f"Đã thu mua. Máy nhập kho máy cũ: {ma}, serial {so} (dán tem lên máy).\n"
                      + (f"Phiếu thu cũ đổi mới: {r['ma']} – đưa khách giữ mã này để trừ tiền khi mua laptop mới."
                         if kq["ht"] == "Thu cũ đổi mới" else "Trả tiền mặt cho khách."))
            self.tai()


# ===========================================================================
# Trang nhân viên: Bảo hành - Sửa chữa
# ===========================================================================
class DichVu(Trang):
    tieu_de = "Bảo hành - Sửa chữa"
    mo_ta = "Tiếp nhận, theo dõi trạng thái và lịch sử xử lý"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        u = self.user
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 8))
        ttk.Label(loc, text="Trạng thái:").pack(side="left")
        self.bien_tt = tk.StringVar(value="Tất cả")
        cb = ttk.Combobox(loc, textvariable=self.bien_tt, values=["Tất cả"] + sv.TT_DICH_VU, state="readonly", width=18)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self.tai())
        self.bien_tk = tk.StringVar()
        ttk.Entry(loc, textvariable=self.bien_tk, width=18).pack(side="left", padx=(10, 4))
        ttk.Button(loc, text="Tìm mã / khách", command=self.tai).pack(side="left")
        if auth.co_quyen(u, "tiep_nhan_dich_vu"):
            ttk.Button(self.thanh_cong_cu, text="+ Tiếp nhận tại quầy", style="Chinh.TButton",
                       command=lambda: mo_cua_so_form(self, FormDichVu, "Tiếp nhận bảo hành / sửa chữa", u,
                                                      self.tai)).pack(side="left", padx=3)
        ttk.Button(self.thanh_cong_cu, text="Tra cứu serial", command=lambda: hop_tra_cuu_serial(self)).pack(
            side="left", padx=3)
        ttk.Button(loc, text="✦ AI gợi ý chẩn đoán", style="Cam.TButton", command=self.ai_goi_y).pack(side="right")
        if auth.co_quyen(u, "cap_nhat_dich_vu"):
            ttk.Button(loc, text="Cập nhật trạng thái", style="Chinh.TButton", command=self.cap_nhat).pack(
                side="right", padx=6)
        self.bang = Bang(self, [("ma", "Mã", 70), ("loai", "Loại", 80), ("ngay_tao", "Ngày tạo", 120, sv.hien_ngay),
                                ("ho_ten", "Khách hàng", 140), ("dien_thoai", "SĐT", 100), ("thiet_bi", "Thiết bị", 200),
                                ("chi_nhanh", "Chi nhánh", 140), ("trang_thai", "Trạng thái", 120),
                                ("ky_thuat_vien", "Kỹ thuật viên", 130)], cao=12)
        self.bang.pack(fill="both", expand=True)
        self.bang.khi_chon(self.xem)
        self.ct = VanBan(self, cao=10)
        self.ct.pack(fill="x", pady=(8, 0))
        self.tai()

    def tai(self):
        tt = self.bien_tt.get()
        mau = {"Đã tiếp nhận": "vang", "Hoàn thành": "luc", "Đã trả máy": "xam", "Từ chối bảo hành": "xam"}
        self.bang.nap(sv.ds_yeu_cau_dich_vu(self.user, None if tt == "Tất cả" else tt, self.bien_tk.get().strip()),
                      tag=lambda r: mau.get(r["trang_thai"]))
        self.ct.ghi("Chọn một yêu cầu để xem chi tiết và lịch sử xử lý.")

    def xem(self, r):
        if not r:
            return
        doan = [(f"{r['ma']} – {r['loai']} – {r['thiet_bi']}  [{r['trang_thai']}]\n", "dam"),
                f"Khách: {r['ho_ten']} ({r['dien_thoai']}{', ' + r['email'] if r['email'] else ''}) • "
                f"Serial: {r['so_serial'] or '—'} • Đơn hàng: {r['ma_don_hang'] or '—'}\n",
                f"Mô tả: {r['mo_ta_su_co']}\n", ("Đánh giá sơ bộ: ", "xanh"), f"{r['danh_gia_so_bo']}\n"]
        if r["so_serial"]:
            doan += [("Đối chiếu serial: ", "dam"), serial.mo_ta(serial.tra_cuu(r["so_serial"])).replace("\n", " • ") + "\n"]
        if r["ket_luan"]:
            doan += [("Kết luận kỹ thuật: ", "dam"), f"{r['ket_luan']}"
                                                     f"{' – chi phí ' + tien(r['chi_phi']) if r['chi_phi'] else ''}\n"]
        doan.append(("Lịch sử xử lý:\n", "dam"))
        for ls in sv.lich_su_dich_vu(r["id"]):
            doan.append(f"  {sv.hien_ngay(ls['thoi_gian'])}  {ls['trang_thai']}  – {ls['ghi_chu'] or ''} ({ls['nguoi']})\n")
        self.ct.ghi(doan)

    def ai_goi_y(self):
        r = self.bang.chon()
        if not r:
            bao_loi("Hãy chọn một yêu cầu.")
            return
        hop_van_ban(self, f"AI gợi ý chẩn đoán – {r['ma']}",
                    f"Mô tả của khách: {r['mo_ta_su_co']}\n\n" + ai.tro_ly_su_co(r["mo_ta_su_co"]))

    def cap_nhat(self):
        r = self.bang.chon()
        if not r:
            bao_loi("Hãy chọn một yêu cầu.")
            return
        if hop_thoai_form(self, f"Cập nhật {r['ma']}", [
                {"khoa": "tt", "nhan": "Trạng thái mới *", "loai": "chon", "ds": sv.TT_DICH_VU, "mac_dinh": r["trang_thai"]},
                {"khoa": "ghi_chu", "nhan": "Ghi chú", "rong": 42},
                {"khoa": "ket_luan", "nhan": "Kết luận kỹ thuật", "loai": "van_ban", "cao": 3, "rong": 42},
                {"khoa": "chi_phi", "nhan": "Chi phí (đ)"}],
                lambda d: sv.cap_nhat_dich_vu(self.user, r["id"], d["tt"], d["ghi_chu"], d["ket_luan"], d["chi_phi"]),
                ghi_chu="Bắt buộc nhập kết luận khi Hoàn thành hoặc Từ chối bảo hành."):
            self.tai()
