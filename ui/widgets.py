"""
ui/widgets.py - Các thành phần giao diện dùng chung (bảng, form, hộp thoại, thẻ số liệu, biểu đồ).
Chỉ dùng tkinter/ttk có sẵn trong Python nên không cần cài thêm thư viện.
"""
import tkinter as tk
from tkinter import ttk, messagebox

from core.ai import tien, tien_ngan  # noqa: F401  (dùng lại ở các trang)

MAU = {
    "nen": "#f3f5f9", "the": "#ffffff", "chu": "#1f2937", "phu": "#6b7280", "vien": "#e5e7eb",
    "menu": "#0f2742", "menu_chu": "#cbd5e1", "menu_chon": "#1d3b63",
    "cam": "#f28c28", "xanh": "#1d4ed8", "xanh_nhat": "#e0e9ff",
    "luc": "#16a34a", "do": "#dc2626", "vang": "#f59e0b",
    "nen_do": "#fde2e2", "nen_vang": "#fff4d6", "nen_luc": "#dcfce7", "nen_xam": "#f1f5f9",
}
FONT = ("Segoe UI", 10)
FONT_DAM = ("Segoe UI", 10, "bold")
FONT_NHO = ("Segoe UI", 9)
FONT_TIEU_DE = ("Segoe UI", 17, "bold")
FONT_SO = ("Segoe UI", 18, "bold")


def cai_dat_style(root):
    root.configure(bg=MAU["nen"])
    st = ttk.Style(root)
    try:
        st.theme_use("clam")
    except tk.TclError:
        pass
    st.configure(".", font=FONT, background=MAU["nen"], foreground=MAU["chu"])
    st.configure("TFrame", background=MAU["nen"])
    st.configure("The.TFrame", background=MAU["the"])
    st.configure("TLabel", background=MAU["nen"])
    st.configure("The.TLabel", background=MAU["the"])
    st.configure("Phu.TLabel", foreground=MAU["phu"], font=FONT_NHO)
    st.configure("ThePhu.TLabel", background=MAU["the"], foreground=MAU["phu"], font=FONT_NHO)
    st.configure("TieuDe.TLabel", font=FONT_TIEU_DE)
    st.configure("Muc.TLabel", font=("Segoe UI", 11, "bold"), background=MAU["the"])
    st.configure("TLabelframe", background=MAU["the"])
    st.configure("TLabelframe.Label", background=MAU["the"], font=FONT_DAM)
    st.configure("TButton", padding=(10, 5))
    st.configure("Chinh.TButton", background=MAU["xanh"], foreground="white")
    st.map("Chinh.TButton", background=[("active", "#1e40af"), ("disabled", "#9ca3af")])
    st.configure("Cam.TButton", background=MAU["cam"], foreground="white")
    st.map("Cam.TButton", background=[("active", "#d97706")])
    st.configure("Luc.TButton", background=MAU["luc"], foreground="white")
    st.map("Luc.TButton", background=[("active", "#15803d")])
    st.configure("Do.TButton", background=MAU["do"], foreground="white")
    st.map("Do.TButton", background=[("active", "#b91c1c")])
    st.configure("Treeview", rowheight=27, background="white", fieldbackground="white")
    st.configure("Treeview.Heading", font=FONT_DAM, background="#e8edf5")
    st.map("Treeview", background=[("selected", "#bfdbfe")], foreground=[("selected", MAU["chu"])])
    st.configure("TRadiobutton", background=MAU["the"])
    st.configure("TNotebook", background=MAU["nen"])
    st.configure("TNotebook.Tab", padding=(14, 6))


# ---------------------------------------------------------------------------
# Hộp thông báo
# ---------------------------------------------------------------------------
def bao_loi(loi, tieu_de="Không thực hiện được", cha=None):
    if cha is not None:
        messagebox.showerror(tieu_de, str(loi), parent=cha)
    else:
        messagebox.showerror(tieu_de, str(loi))


def thong_bao(noi_dung, tieu_de="Thông báo"):
    messagebox.showinfo(tieu_de, noi_dung)


def hoi(noi_dung, tieu_de="Xác nhận"):
    return messagebox.askyesno(tieu_de, noi_dung)


def thuc_hien(ham, *args, thanh_cong=None, **kwargs):
    """Gọi một hàm nghiệp vụ; lỗi nhập liệu / lỗi quyền được hiện thành hộp thoại dễ hiểu (NFR-05)."""
    try:
        kq = ham(*args, **kwargs)
    except (ValueError, PermissionError) as e:
        bao_loi(e)
        return None
    if thanh_cong:
        thong_bao(thanh_cong if isinstance(thanh_cong, str) else thanh_cong(kq))
    return kq if kq is not None else True


# ---------------------------------------------------------------------------
# Khung trang
# ---------------------------------------------------------------------------
class Trang(ttk.Frame):
    tieu_de = ""
    mo_ta = ""

    def __init__(self, cha, app):
        super().__init__(cha, padding=(22, 16))
        self.app = app
        self.user = app.user
        dau = ttk.Frame(self)
        dau.pack(fill="x", pady=(0, 10))
        ttk.Label(dau, text=self.tieu_de, style="TieuDe.TLabel").pack(side="left")
        if self.mo_ta:
            ttk.Label(dau, text="   " + self.mo_ta, style="Phu.TLabel").pack(side="left", pady=(8, 0))
        self.thanh_cong_cu = ttk.Frame(dau)
        self.thanh_cong_cu.pack(side="right")


def the_trang(cha, **kw):
    """Khung nền trắng có viền (card)."""
    f = tk.Frame(cha, bg=MAU["the"], highlightbackground=MAU["vien"], highlightthickness=1, **kw)
    return f


def the_so_lieu(cha, tieu_de, gia_tri, mau=None, ghi_chu=""):
    f = the_trang(cha)
    tk.Frame(f, bg=mau or MAU["xanh"], width=5).pack(side="left", fill="y")
    ben = tk.Frame(f, bg=MAU["the"], padx=14, pady=10)
    ben.pack(side="left", fill="both", expand=True)
    tk.Label(ben, text=tieu_de, bg=MAU["the"], fg=MAU["phu"], font=FONT_NHO, anchor="w").pack(fill="x")
    tk.Label(ben, text=gia_tri, bg=MAU["the"], fg=MAU["chu"], font=FONT_SO, anchor="w").pack(fill="x")
    if ghi_chu:
        tk.Label(ben, text=ghi_chu, bg=MAU["the"], fg=MAU["phu"], font=FONT_NHO, anchor="w").pack(fill="x")
    return f


# ---------------------------------------------------------------------------
# Bảng dữ liệu
# ---------------------------------------------------------------------------
class Bang(ttk.Frame):
    """cot: list (khoa, tieu_de, rong[, ham_dinh_dang])."""

    def __init__(self, cha, cot, cao=12, chon_nhieu=False):
        super().__init__(cha)
        self.cot = [c if len(c) == 4 else (*c, None) for c in cot]
        self.cay = ttk.Treeview(self, columns=[c[0] for c in self.cot], show="headings", height=cao,
                                selectmode="extended" if chon_nhieu else "browse")
        for khoa, td, rong, _ in self.cot:
            self.cay.heading(khoa, text=td)
            self.cay.column(khoa, width=rong, minwidth=40, anchor="w", stretch=True)
        cuon = ttk.Scrollbar(self, orient="vertical", command=self.cay.yview)
        self.cay.configure(yscrollcommand=cuon.set)
        self.cay.pack(side="left", fill="both", expand=True)
        cuon.pack(side="right", fill="y")
        self.cay.tag_configure("do", background=MAU["nen_do"])
        self.cay.tag_configure("vang", background=MAU["nen_vang"])
        self.cay.tag_configure("luc", background=MAU["nen_luc"])
        self.cay.tag_configure("xam", foreground="#9ca3af")
        self.cay.tag_configure("xanh", background="#e0ecff")
        self.du_lieu = {}

    def nap(self, rows, khoa_id="id", tag=None):
        self.cay.delete(*self.cay.get_children())
        self.du_lieu = {}
        for i, r in enumerate(rows):
            r = dict(r)
            iid = str(r.get(khoa_id, i)) if khoa_id else str(i)
            gia_tri = []
            for khoa, _, _, f in self.cot:
                v = r.get(khoa, "")
                gia_tri.append(f(v) if f else ("" if v is None else v))
            self.cay.insert("", "end", iid=iid, values=gia_tri, tags=(tag(r),) if tag and tag(r) else ())
            self.du_lieu[iid] = r

    def chon(self):
        sel = self.cay.selection()
        return self.du_lieu.get(sel[0]) if sel else None

    def khi_chon(self, ham):
        self.cay.bind("<<TreeviewSelect>>", lambda e: ham(self.chon()))

    def khi_nhay_dup(self, ham):
        self.cay.bind("<Double-1>", lambda e: self.chon() and ham(self.chon()))


# ---------------------------------------------------------------------------
# Form nhập liệu
# ---------------------------------------------------------------------------
class Form(ttk.Frame):
    """truong: list dict {khoa, nhan, loai ('chu'|'chon'|'mat_khau'|'van_ban'), ds (cho 'chon'), mac_dinh, rong}."""

    def __init__(self, cha, truong, so_cot=1, nen="the"):
        super().__init__(cha, style="The.TFrame" if nen == "the" else "TFrame")
        self.bien, self.o = {}, {}
        lb_style = "The.TLabel" if nen == "the" else "TLabel"
        for i, t in enumerate(truong):
            hang, cot = divmod(i, so_cot)
            ttk.Label(self, text=t["nhan"], style=lb_style).grid(row=hang, column=cot * 3, sticky="nw",
                                                                 padx=(0 if cot == 0 else 16, 6), pady=4)
            loai = t.get("loai", "chu")
            if loai == "van_ban":
                o = tk.Text(self, height=t.get("cao", 3), width=t.get("rong", 30), font=FONT, wrap="word",
                            relief="solid", borderwidth=1)
                if t.get("mac_dinh"):
                    o.insert("1.0", t["mac_dinh"])
            else:
                bien = tk.StringVar(value=str(t.get("mac_dinh", "") or ""))
                self.bien[t["khoa"]] = bien
                if loai == "chon":
                    o = ttk.Combobox(self, textvariable=bien, values=t.get("ds", []), state="readonly",
                                     width=t.get("rong", 28))
                else:
                    o = ttk.Entry(self, textvariable=bien, width=t.get("rong", 30),
                                  show="•" if loai == "mat_khau" else "")
            o.grid(row=hang, column=cot * 3 + 1, sticky="we", pady=4)
            self.o[t["khoa"]] = o
        for c in range(so_cot):
            self.columnconfigure(c * 3 + 1, weight=1)

    def lay(self):
        kq = {k: v.get().strip() for k, v in self.bien.items()}
        for k, o in self.o.items():
            if isinstance(o, tk.Text):
                kq[k] = o.get("1.0", "end").strip()
        return kq

    def dat(self, gia_tri):
        for k, v in gia_tri.items():
            if k in self.bien:
                self.bien[k].set("" if v is None else str(v))
            elif k in self.o and isinstance(self.o[k], tk.Text):
                self.o[k].delete("1.0", "end")
                self.o[k].insert("1.0", "" if v is None else str(v))

    def xoa(self):
        for v in self.bien.values():
            v.set("")
        for o in self.o.values():
            if isinstance(o, tk.Text):
                o.delete("1.0", "end")


def hop_thoai_form(cha, tieu_de, truong, khi_dong_y, nut="Lưu", ghi_chu="", so_cot=1):
    """Hộp thoại nhập liệu. khi_dong_y(du_lieu) báo lỗi bằng ValueError/PermissionError thì giữ hộp thoại mở."""
    hop = tk.Toplevel(cha)
    hop.title(tieu_de)
    hop.configure(bg=MAU["the"])
    hop.transient(cha.winfo_toplevel())
    hop.resizable(False, False)
    khung = tk.Frame(hop, bg=MAU["the"], padx=20, pady=16)
    khung.pack(fill="both", expand=True)
    tk.Label(khung, text=tieu_de, bg=MAU["the"], font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=(0, 8))
    if ghi_chu:
        tk.Label(khung, text=ghi_chu, bg=MAU["the"], fg=MAU["phu"], font=FONT_NHO, justify="left",
                 wraplength=460 * so_cot).pack(anchor="w", pady=(0, 8))
    form = Form(khung, truong, so_cot=so_cot)
    form.pack(fill="x")
    ket_qua = {"ok": False}

    def dong_y():
        try:
            khi_dong_y(form.lay())
        except (ValueError, PermissionError) as e:
            bao_loi(e, cha=hop)
            return
        ket_qua["ok"] = True
        hop.destroy()

    nut_khung = tk.Frame(khung, bg=MAU["the"])
    nut_khung.pack(fill="x", pady=(14, 0))
    ttk.Button(nut_khung, text=nut, style="Chinh.TButton", command=dong_y).pack(side="right")
    ttk.Button(nut_khung, text="Hủy", command=hop.destroy).pack(side="right", padx=6)
    try:                      # khóa cửa sổ chính khi hộp thoại đang mở
        hop.wait_visibility()
        hop.grab_set()
    except tk.TclError:
        pass
    hop.wait_window()
    return ket_qua["ok"]


def hop_van_ban(cha, tieu_de, noi_dung, rong=80, cao=20):
    """Hộp thoại chỉ đọc để xem chi tiết."""
    hop = tk.Toplevel(cha)
    hop.title(tieu_de)
    hop.configure(bg=MAU["the"])
    hop.transient(cha.winfo_toplevel())
    o = tk.Text(hop, width=rong, height=cao, font=FONT, wrap="word", padx=12, pady=10, relief="flat")
    o.insert("1.0", noi_dung)
    o.configure(state="disabled")
    o.pack(fill="both", expand=True)
    ttk.Button(hop, text="Đóng", command=hop.destroy).pack(pady=8)
    return hop


# ---------------------------------------------------------------------------
# Ô văn bản chỉ đọc + biểu đồ cột
# ---------------------------------------------------------------------------
class VanBan(tk.Text):
    def __init__(self, cha, cao=8, **kw):
        super().__init__(cha, height=cao, font=FONT, wrap="word", relief="flat", padx=10, pady=8,
                         bg=kw.pop("bg", MAU["the"]), **kw)
        self.tag_configure("dam", font=FONT_DAM)
        self.tag_configure("phu", foreground=MAU["phu"], font=FONT_NHO)
        self.tag_configure("do", foreground=MAU["do"], font=FONT_DAM)
        self.tag_configure("luc", foreground=MAU["luc"], font=FONT_DAM)
        self.tag_configure("xanh", foreground=MAU["xanh"], font=FONT_DAM)
        self.configure(state="disabled")

    def ghi(self, doan):
        """doan: list (văn bản, tag) hoặc chuỗi."""
        self.configure(state="normal")
        self.delete("1.0", "end")
        for d in ([doan] if isinstance(doan, str) else doan):
            if isinstance(d, str):
                self.insert("end", d)
            else:
                self.insert("end", d[0], d[1])
        self.configure(state="disabled")


class BieuDoCot(tk.Canvas):
    def __init__(self, cha, cao=220, mau=None, mau_phu=None):
        super().__init__(cha, height=cao, bg=MAU["the"], highlightthickness=0)
        self.mau = mau or MAU["xanh"]
        self.mau_phu = mau_phu or MAU["cam"]
        self.du_lieu = ([], [], [])
        self.bind("<Configure>", lambda e: self.ve())

    def dat(self, nhan, gia_tri, la_du_bao=None):
        self.du_lieu = (list(nhan), list(gia_tri), list(la_du_bao or [False] * len(gia_tri)))
        self.ve()

    def ve(self):
        self.delete("all")
        nhan, gia_tri, du_bao = self.du_lieu
        w, h = max(self.winfo_width(), 300), max(self.winfo_height(), 150)
        if not gia_tri:
            self.create_text(w / 2, h / 2, text="Chưa có dữ liệu", fill=MAU["phu"], font=FONT)
            return
        lon = max(gia_tri) or 1
        trai, phai, tren, duoi = 56, 12, 16, 28
        rong = (w - trai - phai) / len(gia_tri)
        for i in range(5):
            y = tren + (h - tren - duoi) * i / 4
            self.create_line(trai, y, w - phai, y, fill="#eef2f7")
            self.create_text(trai - 6, y, text=tien_ngan(lon * (4 - i) / 4).replace(" triệu", "tr").replace(" đ", ""),
                             anchor="e", fill=MAU["phu"], font=("Segoe UI", 8))
        buoc = max(1, len(nhan) // 12)
        for i, (n, v) in enumerate(zip(nhan, gia_tri)):
            x0 = trai + i * rong + rong * 0.15
            x1 = trai + (i + 1) * rong - rong * 0.15
            y0 = tren + (h - tren - duoi) * (1 - v / lon)
            self.create_rectangle(x0, y0, x1, h - duoi, fill=self.mau_phu if du_bao[i] else self.mau, outline="")
            if i % buoc == 0:
                self.create_text((x0 + x1) / 2, h - duoi + 12, text=n, fill=MAU["phu"], font=("Segoe UI", 8))


# ---------------------------------------------------------------------------
# Khung cuộn dọc (dùng cho trang cửa hàng có nhiều thẻ sản phẩm)
# ---------------------------------------------------------------------------
class CuonDoc(tk.Frame):
    """Khung có thanh cuộn; đặt nội dung vào self.ben_trong. Hỗ trợ cuộn bằng con lăn chuột."""
    _da_gan_con_lan = False

    def __init__(self, cha, bg=None):
        bg = bg or MAU["nen"]
        super().__init__(cha, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0)
        cuon = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=cuon.set)
        cuon.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.ben_trong = tk.Frame(self.canvas, bg=bg)
        self._cua_so = self.canvas.create_window((0, 0), window=self.ben_trong, anchor="nw")
        self.ben_trong.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._cua_so, width=e.width))
        if not CuonDoc._da_gan_con_lan:
            CuonDoc._da_gan_con_lan = True
            goc = self.winfo_toplevel()
            goc.bind_all("<MouseWheel>", CuonDoc._con_lan, add="+")
            goc.bind_all("<Button-4>", CuonDoc._con_lan, add="+")
            goc.bind_all("<Button-5>", CuonDoc._con_lan, add="+")

    @staticmethod
    def _con_lan(e):
        try:
            w = e.widget.winfo_containing(e.x_root, e.y_root)
        except (tk.TclError, AttributeError):
            return
        while w is not None and not isinstance(w, CuonDoc):
            if isinstance(w, (tk.Text, ttk.Treeview)):
                return               # ô văn bản / bảng tự cuộn
            w = getattr(w, "master", None)
        if w is None:
            return
        buoc = -1 if (getattr(e, "num", None) == 4 or getattr(e, "delta", 0) > 0) else 1
        w.canvas.yview_scroll(buoc * 3, "units")

    def len_dau(self):
        self.canvas.yview_moveto(0)


def sao(diem):
    """4.3 -> '★★★★☆'"""
    n = int(round(diem or 0))
    return "★" * n + "☆" * (5 - n)
