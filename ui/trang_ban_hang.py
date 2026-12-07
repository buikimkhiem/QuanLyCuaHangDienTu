"""
ui/trang_ban_hang.py - Bán hàng tại quầy (FR-04), Đơn hàng, Khách hàng (FR-05).
"""
import tkinter as tk
from tkinter import ttk
from datetime import datetime, timedelta

from core import ai, auth, db, may_cu, services as sv
from ui.widgets import (MAU, FONT, FONT_DAM, FONT_NHO, Trang, Bang, Form, VanBan, the_trang, hop_thoai_form,
                        thuc_hien, thong_bao, bao_loi, hoi, tien, hop_van_ban)


def form_khach_hang(cha, user, kh=None, sdt=""):
    """Hộp thoại thêm / sửa khách hàng. Trả về id khách hàng hoặc None."""
    kq = {}

    def luu(d):
        kq["id"] = sv.luu_khach_hang(user, d["ho_ten"], d["dien_thoai"], d["email"], d["dia_chi"],
                                     kh["id"] if kh else None)
    ok = hop_thoai_form(cha, "Sửa khách hàng" if kh else "Thêm khách hàng", [
        {"khoa": "ho_ten", "nhan": "Họ tên *", "mac_dinh": kh["ho_ten"] if kh else ""},
        {"khoa": "dien_thoai", "nhan": "Số điện thoại *", "mac_dinh": kh["dien_thoai"] if kh else sdt},
        {"khoa": "email", "nhan": "Email", "mac_dinh": (kh["email"] or "") if kh else ""},
        {"khoa": "dia_chi", "nhan": "Địa chỉ", "mac_dinh": (kh["dia_chi"] or "") if kh else ""}], luu)
    return kq.get("id") if ok else None


class BanHang(Trang):
    tieu_de = "Bán hàng tại quầy"

    def __init__(self, cha, app):
        self.mo_ta = app.user.get("ten_chi_nhanh") or ""
        super().__init__(cha, app)
        self.cn = self.user["chi_nhanh_id"]
        self.gio = []            # list dict: san_pham_id, ten, so_luong, don_gia
        self.khach = None
        self.giam = 0

        trai = ttk.Frame(self)
        trai.pack(side="left", fill="both", expand=True)
        phai = the_trang(self, padx=14, pady=10, width=470)
        phai.pack(side="right", fill="y", padx=(14, 0))
        phai.pack_propagate(False)

        # --- tìm sản phẩm
        tim = ttk.Frame(trai)
        tim.pack(fill="x", pady=(0, 8))
        self.bien_tim = tk.StringVar()
        o = ttk.Entry(tim, textvariable=self.bien_tim, width=34)
        o.pack(side="left", ipady=2)
        o.bind("<Return>", lambda e: self.tai_sp())
        self.bien_dm = tk.StringVar(value="Tất cả danh mục")
        ttk.Combobox(tim, textvariable=self.bien_dm, values=["Tất cả danh mục"] + db.DANH_MUC, state="readonly",
                     width=20).pack(side="left", padx=6)
        ttk.Button(tim, text="Tìm", command=self.tai_sp).pack(side="left")
        self.bang_sp = Bang(trai, [("ma_sku", "Mã", 70), ("ten", "Sản phẩm", 300), ("danh_muc", "Danh mục", 120),
                                   ("gia_ban", "Giá bán", 110, tien), ("ton_cn", "Tồn tại CN", 80)], cao=20)
        self.bang_sp.pack(fill="both", expand=True)
        self.bang_sp.khi_nhay_dup(lambda sp: self.them_gio(sp))
        hang = ttk.Frame(trai)
        hang.pack(fill="x", pady=6)
        ttk.Label(hang, text="Số lượng:").pack(side="left")
        self.bien_sl = tk.StringVar(value="1")
        ttk.Entry(hang, textvariable=self.bien_sl, width=6).pack(side="left", padx=6)
        ttk.Button(hang, text="Thêm vào giỏ  →", style="Chinh.TButton",
                   command=lambda: self.them_gio(self.bang_sp.chon())).pack(side="left")

        # --- giỏ hàng
        tk.Label(phai, text="Giỏ hàng", bg=MAU["the"], font=("Segoe UI", 12, "bold")).pack(anchor="w")
        self.bang_gio = Bang(phai, [("ten", "Sản phẩm", 210), ("so_luong", "SL", 40),
                                    ("thanh_tien", "Thành tiền", 110, tien)], cao=7)
        self.bang_gio.pack(fill="x", pady=(4, 4))
        h = tk.Frame(phai, bg=MAU["the"])
        h.pack(fill="x")
        ttk.Button(h, text="Bỏ dòng đã chọn", command=self.bo_dong).pack(side="left")
        ttk.Button(h, text="Xóa giỏ", command=self.xoa_gio).pack(side="left", padx=4)

        tk.Label(phai, text="✦ AI gợi ý (mua kèm / máy tương tự)", bg=MAU["the"], fg=MAU["cam"], font=FONT_DAM).pack(
            anchor="w", pady=(10, 2))
        self.khung_goi_y = tk.Frame(phai, bg=MAU["the"])
        self.khung_goi_y.pack(fill="x")

        kh = tk.Frame(phai, bg=MAU["the"])
        kh.pack(fill="x", pady=(10, 0))
        tk.Label(kh, text="SĐT khách:", bg=MAU["the"]).grid(row=0, column=0, sticky="w")
        self.bien_sdt = tk.StringVar()
        o2 = ttk.Entry(kh, textvariable=self.bien_sdt, width=16)
        o2.grid(row=0, column=1, padx=4)
        o2.bind("<Return>", lambda e: self.tim_khach())
        ttk.Button(kh, text="Tìm", command=self.tim_khach).grid(row=0, column=2)
        ttk.Button(kh, text="+ Mới", command=self.khach_moi).grid(row=0, column=3, padx=4)
        self.lbl_khach = tk.Label(kh, text="Khách lẻ", bg=MAU["the"], fg=MAU["phu"], font=FONT_NHO)
        self.lbl_khach.grid(row=1, column=0, columnspan=4, sticky="w")
        tk.Label(kh, text="Voucher:", bg=MAU["the"]).grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.bien_vc = tk.StringVar()                  # nhãn voucher đang chọn trong ví của khách
        self.vc_map = {}
        self.cb_vc = ttk.Combobox(kh, textvariable=self.bien_vc, state="readonly", width=16)
        self.cb_vc.grid(row=2, column=1, padx=4, pady=(6, 0))
        ttk.Button(kh, text="Áp dụng", command=self.ap_voucher).grid(row=2, column=2, columnspan=2, sticky="w",
                                                                    pady=(6, 0))
        self.nap_voucher()
        tk.Label(kh, text="Thanh toán:", bg=MAU["the"]).grid(row=3, column=0, sticky="w", pady=(6, 0))
        self.bien_tt = tk.StringVar(value=sv.PHUONG_THUC_TT[0])
        ttk.Combobox(kh, textvariable=self.bien_tt, values=sv.PHUONG_THUC_TT, state="readonly", width=14).grid(
            row=3, column=1, padx=4, pady=(6, 0))
        self.bien_bh = tk.BooleanVar(value=False)
        ttk.Checkbutton(kh, text="Bảo hiểm đơn hàng (0,5% giá trị đơn)", variable=self.bien_bh,
                        command=self.ve_gio).grid(row=4, column=0, columnspan=4, sticky="w", pady=(6, 0))
        tk.Label(kh, text="Thu cũ đổi mới:", bg=MAU["the"]).grid(row=5, column=0, sticky="w", pady=(6, 0))
        self.bien_thu_cu = tk.StringVar()
        ttk.Entry(kh, textvariable=self.bien_thu_cu, width=16).grid(row=5, column=1, padx=4, pady=(6, 0))
        ttk.Button(kh, text="Áp dụng", command=self.ap_thu_cu).grid(row=5, column=2, columnspan=2, sticky="w",
                                                                   pady=(6, 0))
        self.ma_thu_cu = ""

        self.lbl_tong = tk.Label(phai, text="", bg=MAU["the"], justify="right", anchor="e", font=FONT)
        self.lbl_tong.pack(fill="x", pady=(10, 4))
        ttk.Button(phai, text="THANH TOÁN", style="Luc.TButton", command=self.thanh_toan).pack(fill="x", ipady=6)
        self.tai_sp()
        self.ve_gio()

    def tai_sp(self):
        dm = self.bien_dm.get()
        ton = {r["id"]: r["so_luong"] for r in sv.ton_kho_chi_nhanh(self.user, self.cn)}
        rows = []
        for r in sv.tim_san_pham(self.bien_tim.get(), None if dm.startswith("Tất cả") else dm):
            r = dict(r)
            r["ton_cn"] = ton.get(r["id"], 0)
            rows.append(r)
        self.bang_sp.nap(rows, tag=lambda r: "xam" if r["ton_cn"] == 0 else None)

    def them_gio(self, sp):
        if not sp:
            bao_loi("Hãy chọn một sản phẩm.")
            return
        try:
            sl = int(self.bien_sl.get())
            assert sl > 0
        except (ValueError, AssertionError):
            bao_loi("Số lượng phải là số nguyên dương.")
            return
        for m in self.gio:
            if m["san_pham_id"] == sp["id"]:
                m["so_luong"] += sl
                break
        else:
            self.gio.append({"san_pham_id": sp["id"], "ten": sp["ten"], "so_luong": sl, "don_gia": sp["gia_ban"]})
        self.bien_sl.set("1")
        self.giam = 0
        self.ve_gio()

    def bo_dong(self):
        d = self.bang_gio.chon()
        if d:
            self.gio = [m for m in self.gio if m["san_pham_id"] != d["san_pham_id"]]
            self.giam = 0
            self.ve_gio()

    def xoa_gio(self):
        self.gio, self.giam, self.khach = [], 0, None
        self.bien_vc.set("")
        self.nap_voucher()
        self.bien_thu_cu.set("")
        self.ma_thu_cu = ""
        self.bien_bh.set(False)
        self.bien_sdt.set("")
        self.lbl_khach.configure(text="Khách lẻ")
        self.ve_gio()

    def tam_tinh(self):
        return sum(m["so_luong"] * m["don_gia"] for m in self.gio)

    def phi_bh(self):
        return sv.tinh_phi_bao_hiem(self.tam_tinh() - self.giam) if self.bien_bh.get() else 0

    def ve_gio(self):
        self.bang_gio.nap([{**m, "id": m["san_pham_id"], "thanh_tien": m["so_luong"] * m["don_gia"]}
                           for m in self.gio])
        tt = self.tam_tinh()
        bh = self.phi_bh()
        p = self.phieu_thu_cu()
        tro, tru = (p["tro_gia"], p["gia_may_cu"]) if p else (0, 0)
        self.lbl_tong.configure(text=f"Tạm tính: {tien(tt)}\nGiảm giá: -{tien(self.giam)}\n"
                                     + (f"Bảo hiểm đơn hàng: {tien(bh)}\n" if bh else "")
                                     + (f"Trợ giá thu cũ đổi mới: -{tien(tro)}\nMáy cũ {p['ma']} trừ vào tiền: "
                                        f"-{tien(tru)}\n" if p else "")
                                     + f"KHÁCH TRẢ: {tien(tt - self.giam + bh - tro - tru)}")
        for w in self.khung_goi_y.winfo_children():
            w.destroy()
        goi_y = ai.goi_y_mua_kem([m["san_pham_id"] for m in self.gio])
        if not goi_y and self.gio:          # chỉ bán laptop: gợi ý máy tương tự để khách so sánh
            with db.ket_noi() as conn:
                for i in ai.laptop_tuong_tu(self.gio[-1]["san_pham_id"], 3):
                    r = conn.execute("SELECT id, ten, gia_ban FROM san_pham WHERE id=?", (i,)).fetchone()
                    goi_y.append({"id": r["id"], "ten": r["ten"], "gia": r["gia_ban"], "do_tin_cay": None})
        if not goi_y:
            tk.Label(self.khung_goi_y, text="Thêm sản phẩm vào giỏ để xem gợi ý.", bg=MAU["the"], fg=MAU["phu"],
                     font=FONT_NHO).pack(anchor="w")
        for g in goi_y:
            dong = tk.Frame(self.khung_goi_y, bg=MAU["nen_xam"], padx=6, pady=3)
            dong.pack(fill="x", pady=1)
            ghi_chu = f"{g['do_tin_cay']:.0%} khách mua kèm" if g["do_tin_cay"] is not None else "máy tương tự"
            tk.Label(dong, text=f"{g['ten']} – {tien(g['gia'])}  ({ghi_chu})", bg=MAU["nen_xam"], font=FONT_NHO,
                     wraplength=380, justify="left").pack(side="left")
            sp = {"id": g["id"], "ten": g["ten"], "gia_ban": g["gia"]}
            ttk.Button(dong, text="+", width=3, command=lambda s=sp: self.them_gio(s)).pack(side="right")

    def tim_khach(self):
        kh = sv.tim_kh_theo_sdt(self.bien_sdt.get())
        if kh:
            self.khach = kh
            self.lbl_khach.configure(text=f"Khách hàng: {kh['ho_ten']} – {kh['dien_thoai']}", fg=MAU["luc"])
        else:
            self.khach = None
            self.lbl_khach.configure(text="Không tìm thấy – bấm \"+ Mới\" để thêm khách hàng", fg=MAU["do"])
        self.giam = 0
        self.nap_voucher()
        self.ve_gio()

    def nap_voucher(self):
        """Voucher còn dùng được trong ví của khách đang chọn (khách lẻ không có voucher)."""
        from core import voucher
        self.vc_map = {}
        if self.khach:
            for v in voucher.vi_voucher(self.khach["id"]):
                if v["dung_duoc"]:
                    self.vc_map[f"{v['ma_voucher']} – {v['ten']}"] = v["ma_voucher"]
        ds = ["(Không dùng voucher)"] + list(self.vc_map)
        self.cb_vc.configure(values=ds)
        self.bien_vc.set(ds[0])

    def khach_moi(self):
        kh_id = form_khach_hang(self, self.user, sdt=self.bien_sdt.get())
        if kh_id:
            with db.ket_noi() as conn:
                self.bien_sdt.set(conn.execute("SELECT dien_thoai FROM khach_hang WHERE id=?", (kh_id,)).fetchone()[0])
            self.tim_khach()

    def phieu_thu_cu(self):
        if not getattr(self, "ma_thu_cu", "") or not self.gio:
            return None
        try:
            return may_cu.xem_truoc_thu_cu(self.ma_thu_cu, [(m["san_pham_id"], m["so_luong"]) for m in self.gio])
        except ValueError:
            return None

    def ap_thu_cu(self):
        ma = self.bien_thu_cu.get().strip().upper()
        if not ma:
            self.ma_thu_cu = ""
            self.ve_gio()
            return
        try:
            p = may_cu.xem_truoc_thu_cu(ma, [(m["san_pham_id"], m["so_luong"]) for m in self.gio])
        except ValueError as e:
            self.ma_thu_cu = ""
            self.ve_gio()
            bao_loi(e, "Không áp dụng được thu cũ đổi mới")
            return
        self.ma_thu_cu = ma
        self.ve_gio()
        thong_bao(p["mo_ta"])

    def ma_voucher(self):
        return self.vc_map.get(self.bien_vc.get(), "")

    def ap_voucher(self):
        if not self.ma_voucher():
            self.giam = 0
            self.ve_gio()
            return
        try:
            from core import voucher
            with db.ket_noi() as conn:
                km, self.giam, _ = voucher.ap_voucher_cua_khach(conn, self.khach["id"] if self.khach else None,
                                                                self.ma_voucher(), self.tam_tinh())
        except ValueError as e:
            self.giam = 0
            self.ve_gio()
            bao_loi(e, "Không áp dụng được voucher")
            return
        self.ve_gio()
        thong_bao(f"Áp dụng \"{km['ten']}\": giảm {tien(self.giam)}")

    def thanh_toan(self):
        if not self.gio:
            bao_loi("Giỏ hàng đang trống.")
            return
        p = self.phieu_thu_cu()
        tong = self.tam_tinh() - self.giam + self.phi_bh() - (p["tro_gia"] + p["gia_may_cu"] if p else 0)
        if self.bien_tt.get() == "Chuyển khoản" and tong > 0:
            from core import thanh_toan as tt
            from ui.trang_qr import hop_qr_thanh_toan
            try:
                info = tt.thong_tin_qr(tong, f"{self.user['ten_dang_nhap']} {datetime.now():%d%m%H%M} thanh toan")
            except ValueError as e:
                bao_loi(e)
                return
            if not hop_qr_thanh_toan(self, info, nut="Đã nhận được tiền",
                                     ghi_chu="Đưa khách quét mã. Kiểm tra app ngân hàng của cửa hàng thấy tiền về "
                                             "rồi mới bấm \"Đã nhận được tiền\" để tạo đơn."):
                return
        elif not hoi(f"Xác nhận thanh toán {tien(tong)} bằng {self.bien_tt.get().lower()}?"):
            return
        kq = thuc_hien(sv.tao_don_hang, self.user, self.cn, self.gio, self.khach["id"] if self.khach else None,
                       self.ma_voucher() if self.giam else "", self.bien_tt.get(), self.bien_bh.get(),
                       self.ma_thu_cu if p else "")
        if kq:
            ma, tong, sr = kq
            dong = [f"Đã tạo đơn hàng {ma}", f"Khách trả: {tien(tong)}"]
            if p:
                dong.append(p["mo_ta"])
            if self.bien_bh.get():
                dong.append("Đơn có mua bảo hiểm đơn hàng (0,5%).")
            if sr:
                dong.append("\nSố serial máy đã giao (ghi lên hóa đơn để bảo hành):")
                dong += [f"  {ten}: {', '.join(ds)}" for ten, ds in sr.items()]
            hop_van_ban(self, "Thanh toán thành công", "\n".join(dong), rong=72, cao=12)
            self.xoa_gio()
            self.tai_sp()


class DonHang(Trang):
    tieu_de = "Đơn hàng"
    mo_ta = "Tra cứu, xem chi tiết và hủy đơn (hoàn kho)"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 8))
        hn = datetime.now()
        self.bien_tu = tk.StringVar(value=(hn - timedelta(days=7)).strftime("%d/%m/%Y"))
        self.bien_den = tk.StringVar(value=hn.strftime("%d/%m/%Y"))
        self.bien_tk = tk.StringVar()
        ttk.Label(loc, text="Từ ngày").pack(side="left")
        ttk.Entry(loc, textvariable=self.bien_tu, width=11).pack(side="left", padx=4)
        ttk.Label(loc, text="đến").pack(side="left")
        ttk.Entry(loc, textvariable=self.bien_den, width=11).pack(side="left", padx=4)
        self.cn_map = {"Tất cả chi nhánh": None}
        if auth.pham_vi_chi_nhanh(self.user) is None:
            self.cn_map.update({c["ten"]: c["id"] for c in sv.ds_chi_nhanh()})
            self.bien_cn = tk.StringVar(value="Tất cả chi nhánh")
            ttk.Combobox(loc, textvariable=self.bien_cn, values=list(self.cn_map), state="readonly", width=20).pack(
                side="left", padx=6)
        else:
            self.bien_cn = tk.StringVar(value="Tất cả chi nhánh")
        ttk.Label(loc, text="Mã đơn / khách:").pack(side="left", padx=(10, 2))
        ttk.Entry(loc, textvariable=self.bien_tk, width=18).pack(side="left")
        ttk.Button(loc, text="Lọc", style="Chinh.TButton", command=self.tai).pack(side="left", padx=6)
        if auth.co_quyen(self.user, "huy_don"):
            ttk.Button(loc, text="Hủy đơn đã chọn", style="Do.TButton", command=self.huy).pack(side="right")

        self.bang = Bang(self, [("ma", "Mã đơn", 90), ("thoi_gian", "Thời gian", 130, sv.hien_ngay),
                                ("kenh", "Kênh", 70), ("chi_nhanh", "Chi nhánh", 140),
                                ("khach_hang", "Khách hàng", 150), ("nhan_vien", "Nhân viên", 120),
                                ("giam_gia", "Giảm", 90, tien),
                                ("tong_tien", "Tổng tiền", 110, tien), ("phuong_thuc_tt", "Thanh toán", 100),
                                ("trang_thai", "Trạng thái", 90)], cao=16)
        self.bang.pack(fill="both", expand=True)
        self.bang.khi_chon(self.xem)
        self.ct = VanBan(self, cao=6)
        self.ct.pack(fill="x", pady=(8, 0))
        self.lbl = ttk.Label(self, style="Phu.TLabel")
        self.lbl.pack(anchor="w")
        self.tai()

    def tai(self):
        try:
            tu = sv.chuan_hoa_ngay(self.bien_tu.get(), "Từ ngày")
            den = sv.chuan_hoa_ngay(self.bien_den.get(), "Đến ngày")
        except ValueError as e:
            bao_loi(e)
            return
        rows = sv.ds_don_hang(self.user, tu, den, self.cn_map.get(self.bien_cn.get()), self.bien_tk.get().strip())
        self.bang.nap(rows, tag=lambda r: "xam" if r["trang_thai"] == "Đã hủy" else None)
        ht = [r for r in rows if r["trang_thai"] == "Hoàn thành"]
        self.lbl.configure(text=f"{len(rows)} đơn • {len(ht)} hoàn thành • doanh thu {tien(sum(r['tong_tien'] for r in ht))}")
        self.ct.ghi("Chọn một đơn để xem chi tiết.")

    def xem(self, d):
        if not d:
            return
        doan = [(f"Đơn {d['ma']} – {sv.hien_ngay(d['thoi_gian'])} – {d['chi_nhanh']}\n", "dam")]
        for c in sv.chi_tiet_don(d["id"]):
            doan.append(f"  • {c['ten']} ({c['ma_sku']}) × {c['so_luong']} = {tien(c['so_luong'] * c['don_gia'])}\n")
            if c.get("serial"):
                doan.append((f"      Serial: {', '.join(c['serial'])}\n", "xanh"))
        phi_bh = d["phi_bao_hiem"] if "phi_bao_hiem" in d.keys() else 0
        doan.append((f"Tạm tính {tien(d['tam_tinh'])} – giảm {tien(d['giam_gia'])}"
                     + (f" + bảo hiểm {tien(phi_bh)}" if phi_bh else "")
                     + (f" − máy cũ {d['ma_thu_cu']} {tien(d['tru_thu_cu'])}" if d["tru_thu_cu"] else "")
                     + f" = khách trả {tien(db.phai_tra(d))}", "xanh"))
        if d["ly_do_huy"]:
            doan.append((f"\nĐã hủy – lý do: {d['ly_do_huy']}", "do"))
        self.ct.ghi(doan)

    def huy(self):
        d = self.bang.chon()
        if not d:
            bao_loi("Hãy chọn đơn hàng cần hủy.")
            return
        if hop_thoai_form(self, f"Hủy đơn {d['ma']}", [{"khoa": "ly_do", "nhan": "Lý do hủy *", "rong": 40}],
                          lambda x: sv.huy_don(self.user, d["id"], x["ly_do"]), nut="Xác nhận hủy",
                          ghi_chu="Hàng trong đơn sẽ được hoàn lại kho chi nhánh. Thao tác được ghi vào nhật ký."):
            thong_bao("Đã hủy đơn và hoàn kho.")
            self.tai()


class KhachHang(Trang):
    tieu_de = "Khách hàng"
    mo_ta = "Thông tin và lịch sử mua hàng"

    def __init__(self, cha, app):
        super().__init__(cha, app)
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 8))
        self.bien_tk = tk.StringVar()
        o = ttk.Entry(loc, textvariable=self.bien_tk, width=30)
        o.pack(side="left", ipady=2)
        o.bind("<Return>", lambda e: self.tai())
        ttk.Button(loc, text="Tìm theo tên / SĐT", command=self.tai).pack(side="left", padx=6)
        if auth.co_quyen(self.user, "quan_ly_khach_hang"):
            ttk.Button(loc, text="+ Thêm khách hàng", style="Chinh.TButton", command=self.them).pack(side="right")
            ttk.Button(loc, text="Sửa", command=self.sua).pack(side="right", padx=6)
        self.bang = Bang(self, [("ho_ten", "Họ tên", 180), ("dien_thoai", "Số điện thoại", 120),
                                ("email", "Email", 180), ("dia_chi", "Địa chỉ", 120), ("so_don", "Số đơn", 70),
                                ("tong_chi", "Tổng chi tiêu", 120, tien), ("ngay_tao", "Ngày tạo", 100, sv.hien_ngay)],
                         cao=14)
        self.bang.pack(fill="both", expand=True)
        self.bang.khi_chon(self.xem)
        ttk.Label(self, text="Lịch sử mua hàng", font=FONT_DAM).pack(anchor="w", pady=(10, 4))
        self.bang_ls = Bang(self, [("ma", "Mã đơn", 100), ("thoi_gian", "Thời gian", 140, sv.hien_ngay),
                                   ("chi_nhanh", "Chi nhánh", 160), ("tong_tien", "Tổng tiền", 120, tien),
                                   ("trang_thai", "Trạng thái", 100)], cao=6)
        self.bang_ls.pack(fill="x")
        self.tai()

    def tai(self):
        self.bang.nap(sv.tim_khach_hang(self.bien_tk.get()))
        self.bang_ls.nap([])

    def xem(self, kh):
        if kh:
            self.bang_ls.nap(sv.lich_su_mua(kh["id"]), khoa_id="ma")

    def them(self):
        if form_khach_hang(self, self.user):
            self.tai()

    def sua(self):
        kh = self.bang.chon()
        if not kh:
            bao_loi("Hãy chọn khách hàng cần sửa.")
            return
        if form_khach_hang(self, self.user, kh):
            self.tai()


# ===========================================================================
# Đơn online (khách đặt trên cửa hàng online)
# ===========================================================================
MAU_ORDER = {"PENDING": "do", "SHIPPED": "vang", "RECEIVED": "luc", "CANCELLED": "xam"}


class DonOnline(Trang):
    tieu_de = "Đơn online"
    mo_ta = ("PENDING (chờ gửi) → \"Xác nhận đã gửi hàng\" = SHIPPED + trừ kho → khách bấm đã nhận = RECEIVED. "
             "Thanh toán: UNPAID → PAID khi Chủ chuỗi xác nhận tiền về")

    def __init__(self, cha, app):
        from core import shop
        self.shop = shop
        super().__init__(cha, app)
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 4))
        ttk.Label(loc, text="Trạng thái:").pack(side="left")
        self.bien_tt = tk.StringVar(value="Tất cả")
        cb = ttk.Combobox(loc, textvariable=self.bien_tt, values=["Tất cả"] + shop.TT_ONLINE, state="readonly", width=16)
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self.tai())
        self.bien_tk = tk.StringVar()
        o = ttk.Entry(loc, textvariable=self.bien_tk, width=20)
        o.pack(side="left", padx=(10, 4))
        o.bind("<Return>", lambda e: self.tai())
        ttk.Button(loc, text="Tìm mã đơn / người nhận", command=self.tai).pack(side="left")
        nut = ttk.Frame(self)
        nut.pack(fill="x", pady=(0, 6))
        ttk.Button(nut, text="📦 Xác nhận đã gửi hàng", style="Chinh.TButton", command=self.gui_hang).pack(side="left")
        ttk.Button(nut, text="Khách đã nhận (bấm thay khách)", command=self.buoc_tiep).pack(side="left", padx=6)
        self.nut_tt = ttk.Button(nut, text="✔ Xác nhận đã thanh toán", style="Luc.TButton", command=self.da_nhan_tien)
        self.nut_tt.pack(side="left")
        if not auth.co_quyen(self.user, "xac_nhan_thanh_toan"):
            self.nut_tt.state(["disabled"])
        ttk.Button(nut, text="Mã QR của đơn", command=self.xem_qr).pack(side="left", padx=6)
        ttk.Button(nut, text="Hủy đơn", style="Do.TButton", command=self.huy).pack(side="right")
        self.lbl = ttk.Label(self, font=FONT_DAM)
        self.lbl.pack(anchor="w")
        self.bang = Bang(self, [("ma", "Mã đơn", 85), ("thoi_gian", "Đặt lúc", 120, sv.hien_ngay),
                                ("nguoi_nhan", "Người nhận", 135), ("sdt_nhan", "SĐT", 95),
                                ("hinh_thuc_nhan", "Hình thức", 110), ("chi_nhanh", "Chi nhánh", 115,
                                                                      lambda v: v or "Chưa phân"),
                                ("phuong_thuc_tt", "Hình thức TT", 150), ("thanh_toan", "Tổng tiền", 105, tien),
                                ("order_status", "order_status", 95), ("payment_status", "payment_status", 100),
                                ("trang_thai", "Trạng thái", 100)], cao=13)
        self.bang.pack(fill="both", expand=True, pady=(4, 0))
        self.bang.khi_chon(self.xem)
        self.ct = VanBan(self, cao=10)
        self.ct.pack(fill="x", pady=(8, 0))
        self.tai()

    def tai(self):
        tt = self.bien_tt.get()
        rows = self.shop.ds_don_online(self.user, None if tt == "Tất cả" else tt, self.bien_tk.get())
        cho = sum(1 for r in rows if r["order_status"] == "PENDING")
        no = sum(1 for r in rows if r["bao_no"])
        self.lbl.configure(text=f"{len(rows)} đơn  •  {cho} đơn chờ gửi hàng  •  {no} đơn báo nợ (đã nhận, chưa trả tiền)")
        self.bang.nap(rows, tag=lambda r: "do" if r["bao_no"] else
                      "vang" if r["trang_thai_tt"] in ("Chờ xác nhận chuyển khoản", "Cần hoàn tiền")
                      else MAU_ORDER.get(r["order_status"]))
        self.ct.ghi("Chọn một đơn để xem chi tiết. Dòng đỏ đậm = đơn báo nợ.")

    def xem(self, d):
        if not d:
            return
        doan = [(f"{d['ma']} – {d['trang_thai']}  [order_status = {d['order_status']}, "
                 f"payment_status = {d['payment_status']}]\n", "dam"),
                f"Khách: {d['khach_hang']} • Người nhận: {d['nguoi_nhan']} ({d['sdt_nhan']})\n",
                f"{d['hinh_thuc_nhan']}: {d['dia_chi_nhan'] or d['chi_nhanh'] or ''}\n",
                f"Thanh toán: {d['phuong_thuc_tt']} – ", (f"{d['trang_thai_tt']}", "do" if d["trang_thai_tt"] in
                                                          ("Chờ xác nhận chuyển khoản", "Cần hoàn tiền") else "dam"),
                (f" • Lời nhắn: {d['ghi_chu']}" if d["ghi_chu"] else "") + "\n"]
        if d["bao_no"]:
            doan.append(("⚠ Đơn đang trong DANH SÁCH BÁO NỢ: khách đã nhận hàng nhưng chưa thanh toán.\n", "do"))
        hd = d.get("tra_gop")
        if hd and hd["hinh_thuc"] == "Cửa hàng":
            doan.append((f"Trả góp tại cửa hàng – {hd['trang_thai']}: trả trước {tien(hd['tien_tra_truoc'])}, "
                         f"{hd['so_ky']} kỳ; đã thu {tien(hd['da_thu'])}, còn {tien(hd['con_lai'])}"
                         + (f"; kỳ tới {hd['ky_tiep']['ky_so']} hạn {sv.hien_ngay(hd['ky_tiep']['han_tra'])}"
                            if hd["ky_tiep"] else "") + "\n", "dam"))
            if hd["trang_thai"] == "Chờ trả trước":
                doan.append(("Chỉ gửi hàng sau khi Chủ chuỗi xác nhận đã nhận tiền trả trước 40%.\n", "do"))
        elif hd:
            doan.append((f"Trả sau qua {hd['doi_tac']} – {hd['trang_thai']}"
                         + (f", mã giao dịch {hd['ma_giao_dich']}" if hd["ma_giao_dich"] else "") + "\n", "dam"))
        for it in d["items"]:
            doan.append(f"  • {it['ten']} ({it['ma_sku']}) × {it['so_luong']} = {tien(it['don_gia'] * it['so_luong'])}\n")
            if it.get("serial"):
                doan.append((f"      Serial: {', '.join(it['serial'])}\n", "xanh"))
        doan.append((f"Tiền hàng {tien(d['tam_tinh'])} – giảm {tien(d['giam_gia'])} + phí giao {tien(d['phi_van_chuyen'])}"
                     + (f" + bảo hiểm {tien(d['phi_bao_hiem'])}" if d.get("phi_bao_hiem") else "")
                     + (f" − máy cũ {d['ma_thu_cu']} {tien(d['tru_thu_cu'])}" if d.get("tru_thu_cu") else "")
                     + f" = {tien(d['thanh_toan'])}   •   Nội dung CK: \"{d['ma']} thanh toan\"\n", "xanh"))
        if d["order_status"] == "PENDING" and not d["chi_nhanh_id"]:
            goi_y = self.shop.goi_y_chi_nhanh(d["id"])
            doan.append(("Gợi ý chi nhánh xuất hàng: ", "dam"))
            doan.append(", ".join(f"{g['ten']} ({'đủ hàng' if g['du_hang'] else 'thiếu hàng'})" for g in goi_y) + "\n")
        if d["ly_do_huy"]:
            doan.append((f"{d['ly_do_huy']}\n", "do"))
        self.ct.ghi(doan)

    def _chon(self):
        d = self.bang.chon()
        if not d:
            bao_loi("Hãy chọn một đơn hàng.")
        return d

    def gui_hang(self):
        d = self._chon()
        if not d:
            return
        if d["order_status"] != "PENDING":
            bao_loi(f"Đơn {d['ma']} đang ở trạng thái \"{d['trang_thai']}\" ({d['order_status']}), không gửi hàng được.")
            return
        viec = "giao cho đơn vị vận chuyển" if d["hinh_thuc_nhan"] == "Giao tận nơi" else "để sẵn tại quầy chờ khách lấy"
        if d["chi_nhanh_id"] or auth.pham_vi_chi_nhanh(self.user) is not None:
            if hoi(f"Xác nhận đã gửi hàng đơn {d['ma']} ({viec})?\n\nHệ thống sẽ chuyển đơn sang SHIPPED và TỰ ĐỘNG TRỪ KHO "
                   f"{d['chi_nhanh'] or self.user.get('ten_chi_nhanh')} trong cùng một giao dịch."):
                kq = thuc_hien(self.shop.xac_nhan_gui_hang, self.user, d["id"])
                if kq:
                    thong_bao(f"Đơn {d['ma']} → {kq} (SHIPPED). Đã trừ kho và gắn serial máy.")
                    self.tai()
            return
        goi_y = self.shop.goi_y_chi_nhanh(d["id"])
        ds = {f"{g['ten']} ({'đủ hàng' if g['du_hang'] else 'thiếu hàng'})": g["id"] for g in goi_y}
        if hop_thoai_form(self, f"Xác nhận đã gửi hàng – {d['ma']}", [
                {"khoa": "cn", "nhan": "Chi nhánh xuất hàng", "loai": "chon", "ds": list(ds), "mac_dinh": next(iter(ds)),
                 "rong": 36}], lambda x: self.shop.xac_nhan_gui_hang(self.user, d["id"], ds[x["cn"]]),
                nut="Đã gửi hàng",
                ghi_chu="Đơn chuyển sang SHIPPED và kho của chi nhánh được trừ ngay trong cùng một giao dịch. "
                        "Hệ thống xếp chi nhánh đủ hàng, còn tồn nhiều lên đầu."):
            self.tai()

    def da_nhan_tien(self):
        d = self._chon()
        if not d:
            return
        if d["payment_status"] != "UNPAID":
            bao_loi(f"Đơn {d['ma']} không ở trạng thái chưa thanh toán ({d['trang_thai_tt']}).")
            return
        from core import thanh_toan as tt
        ch = tt.lay_cau_hinh()
        hd = d.get("tra_gop")
        if hd and hd["hinh_thuc"] == "Đối tác":
            bao_loi(f"Đơn {d['ma']} trả sau qua {hd['doi_tac']}: đối tác thanh toán cho cửa hàng khi duyệt.")
            return
        if hd and hd["trang_thai"] == "Chờ trả trước":
            if hoi(f"Đã kiểm tra tài khoản {ch['ngan_hang']} {ch['so_tai_khoan']} và nhận đủ tiền TRẢ TRƯỚC "
                   f"{tien(hd['tien_tra_truoc'])} cho đơn {d['ma']}?\n(Nội dung chuyển khoản: \"{d['ma']} tra truoc\")"
                   f"\n\nĐơn chuyển sang Đang trả góp, hệ thống lập lịch {hd['so_ky']} kỳ và cho phép gửi hàng."):
                if thuc_hien(tt.xac_nhan_da_nhan_tien, self.user, d["id"]):
                    self.tai()
            return
        if hoi(f"Đã kiểm tra tài khoản {ch['ngan_hang']} {ch['so_tai_khoan']} và nhận đủ {tien(d['thanh_toan'])} "
               f"cho đơn {d['ma']}?\n(Nội dung chuyển khoản: \"{d['ma']} thanh toan\")\n\n"
               "Đơn sẽ chuyển sang PAID" + (" và tự rời Danh sách báo nợ." if d["bao_no"] else ".")):
            if thuc_hien(tt.xac_nhan_da_nhan_tien, self.user, d["id"]):
                self.tai()

    def xem_qr(self):
        d = self._chon()
        if not d:
            return
        from core import thanh_toan as tt
        from ui.trang_qr import hop_qr_thanh_toan
        info = thuc_hien(tt.qr_cho_don, d["id"])
        if info:
            hop_qr_thanh_toan(self, info, nut="Đóng", ghi_chu="Đưa khách quét mã này (vd. khi khách đến lấy hàng "
                              "hoặc nhắc nợ). Số tiền và nội dung có mã đơn đã điền sẵn để đối soát.")

    def buoc_tiep(self):
        d = self._chon()
        if d and hoi(f"Xác nhận khách đã nhận hàng đơn {d['ma']} (RECEIVED)?\n"
                     "Nếu đơn chuyển khoản chưa thanh toán, đơn sẽ vào Danh sách báo nợ."):
            kq = thuc_hien(self.shop.chuyen_trang_thai, self.user, d["id"])
            if kq:
                self.tai()

    def huy(self):
        d = self._chon()
        if d and hop_thoai_form(self, f"Hủy đơn {d['ma']}", [{"khoa": "ly_do", "nhan": "Lý do hủy *", "rong": 40}],
                                lambda x: self.shop.nhan_vien_huy_don(self.user, d["id"], x["ly_do"]), nut="Hủy đơn",
                                ghi_chu="Chỉ hủy được đơn chưa gửi hàng."):
            self.tai()


class BaoNo(Trang):
    tieu_de = "Danh sách báo nợ"
    mo_ta = ("Tự động gồm các đơn có order_status = RECEIVED VÀ payment_status = UNPAID. "
             "Xác nhận đã thanh toán → đơn tự rời danh sách")

    def __init__(self, cha, app):
        from core import thanh_toan
        self.tt = thanh_toan
        super().__init__(cha, app)
        loc = ttk.Frame(self)
        loc.pack(fill="x", pady=(0, 6))
        self.bien_tk = tk.StringVar()
        o = ttk.Entry(loc, textvariable=self.bien_tk, width=24)
        o.pack(side="left")
        o.bind("<Return>", lambda e: self.tai())
        ttk.Button(loc, text="Tìm mã đơn / khách", command=self.tai).pack(side="left", padx=4)
        self.nut_tt = ttk.Button(loc, text="✔ Xác nhận đã thanh toán", style="Luc.TButton", command=self.xac_nhan)
        self.nut_tt.pack(side="right")
        if not auth.co_quyen(self.user, "xac_nhan_thanh_toan"):
            self.nut_tt.state(["disabled"])
        ttk.Button(loc, text="Tin nhắn nhắc nợ", command=self.nhac_no).pack(side="right", padx=6)
        ttk.Button(loc, text="Mã QR thanh toán", command=self.xem_qr).pack(side="right")
        self.lbl = ttk.Label(self, font=FONT_DAM)
        self.lbl.pack(anchor="w")
        self.bang = Bang(self, [("ma", "Mã đơn", 85), ("khach_hang", "Khách hàng", 150), ("sdt_nhan", "SĐT", 100),
                                ("chi_nhanh", "Chi nhánh", 120), ("ngay_nhan", "Nhận hàng lúc", 125, sv.hien_ngay),
                                ("so_ngay_no", "Số ngày nợ", 80), ("so_tien", "Số tiền nợ", 115, tien),
                                ("phuong_thuc_tt", "Hình thức TT", 180),
                                ("trang_thai_tt", "Thanh toán", 175)], cao=15)
        self.bang.pack(fill="both", expand=True, pady=(4, 0))
        self.bang.khi_chon(self.xem)
        self.ct = VanBan(self, cao=7)
        self.ct.pack(fill="x", pady=(8, 0))
        self.tai()

    def tai(self):
        rows = self.tt.ds_bao_no(self.user, self.bien_tk.get())
        self.lbl.configure(text=f"{len(rows)} đơn báo nợ  •  Tổng nợ phải thu: {tien(sum(r['so_tien'] for r in rows))}"
                                + ("" if auth.co_quyen(self.user, "xac_nhan_thanh_toan")
                                   else "  •  (Chỉ Chủ chuỗi xác nhận được tiền về tài khoản)"))
        self.bang.nap(rows, tag=lambda r: "vang" if r["khach_bao_da_chuyen"] else "do" if r["so_ngay_no"] >= 7 else None)
        self.ct.ghi("Vàng = khách báo đã chuyển khoản, cần kiểm tra tài khoản. Đỏ = nợ từ 7 ngày trở lên.")

    def xem(self, d):
        if d:
            self.ct.ghi([(f"{d['ma']} – {d['khach_hang']} ({d['sdt_nhan']})\n", "dam"),
                         f"Nhận hàng {sv.hien_ngay(d['ngay_nhan'])}, đã {d['so_ngay_no']} ngày • "
                         f"order_status = {d['order_status']}, payment_status = {d['payment_status']}\n",
                         (f"Số tiền cần thu: {tien(d['so_tien'])}  •  Nội dung CK: \"{d['ma']} thanh toan\"\n", "xanh"),
                         ("Khách đã báo chuyển khoản – kiểm tra tài khoản ngân hàng rồi bấm Xác nhận đã thanh toán.\n",
                          "do") if d["khach_bao_da_chuyen"] else ""])

    def _chon(self):
        d = self.bang.chon()
        if not d:
            bao_loi("Hãy chọn một đơn trong danh sách báo nợ.")
        return d

    def xac_nhan(self):
        d = self._chon()
        if not d:
            return
        ch = self.tt.lay_cau_hinh()
        if hoi(f"Đã kiểm tra tài khoản {ch['ngan_hang']} {ch['so_tai_khoan']} và nhận đủ {tien(d['so_tien'])} "
               f"cho đơn {d['ma']}?\n(Nội dung chuyển khoản: \"{d['ma']} thanh toan\")"):
            if thuc_hien(self.tt.xac_nhan_da_nhan_tien, self.user, d["id"]):
                thong_bao(f"Đơn {d['ma']} đã chuyển sang PAID và rời Danh sách báo nợ.")
                self.tai()

    def xem_qr(self):
        d = self._chon()
        if d:
            from ui.trang_qr import hop_qr_thanh_toan
            info = thuc_hien(self.tt.qr_cho_don, d["id"])
            if info:
                hop_qr_thanh_toan(self, info, nut="Đóng", ghi_chu="Gửi ảnh mã này cho khách hoặc để khách quét trực tiếp.")

    def nhac_no(self):
        d = self._chon()
        if d:
            nd = self.tt.noi_dung_nhac_no(d)
            try:
                self.clipboard_clear()
                self.clipboard_append(nd)
            except tk.TclError:
                pass
            hop_van_ban(self, f"Nhắc nợ đơn {d['ma']} (đã copy)", nd + "\n\n(Đã copy, dán vào Zalo / SMS gửi khách.)",
                        rong=70, cao=9)
