"""
core/services.py - Nghiệp vụ của hệ thống (FR-02 → FR-15).

Mọi hàm thay đổi dữ liệu đều:
  • kiểm tra quyền của người dùng (NFR-03, BR-06),
  • chạy trong một giao dịch: lỗi ở bất kỳ bước nào thì không ghi nhận gì (NFR-06),
  • ghi nhật ký hoạt động: ai, lúc nào, làm gì, với đối tượng nào (FR-15, NFR-10).
Lỗi dữ liệu nhập báo bằng ValueError, lỗi quyền báo bằng PermissionError -> giao diện hiển thị cho người dùng.
"""
import re
from datetime import datetime, timedelta

from core import db, ai, serial
from core.auth import kiem_tra_quyen, co_quyen, pham_vi_chi_nhanh

TT_DINH_GIA = ["Chờ kiểm tra", "Chờ nhân viên định giá", "Chờ duyệt giá", "Đã duyệt", "Từ chối",
               "Đã thu mua", "Khách không bán"]
TT_DICH_VU = ["Đã tiếp nhận", "Đang kiểm tra", "Đang sửa chữa", "Chờ linh kiện", "Hoàn thành",
              "Từ chối bảo hành", "Đã trả máy"]
LOAI_GIAO_DICH_KHO = ["Nhập kho", "Xuất kho", "Chuyển kho", "Điều chỉnh (kiểm kê)"]
PHUONG_THUC_TT = ["Tiền mặt", "Chuyển khoản", "Thẻ"]


# ===========================================================================
# Tiện ích kiểm tra dữ liệu nhập
# ===========================================================================
def chuan_hoa_ngay(s, ten="Ngày"):
    """Nhận dd/mm/yyyy hoặc yyyy-mm-dd, trả về yyyy-mm-dd."""
    s = (s or "").strip()
    for f in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, f).strftime("%Y-%m-%d")
        except ValueError:
            pass
    raise ValueError(f"{ten} không hợp lệ (định dạng dd/mm/yyyy).")


def hien_ngay(iso):
    if not iso:
        return ""
    try:
        return datetime.strptime(iso[:10], "%Y-%m-%d").strftime("%d/%m/%Y") + (iso[10:16] if len(iso) > 10 else "")
    except ValueError:
        return iso


def doc_so(s, ten="Giá trị", toi_thieu=0, cho_phep_trong=False):
    s = str(s if s is not None else "").replace(".", "").replace(",", "").replace("đ", "").replace(" ", "").strip()
    if not s:
        if cho_phep_trong:
            return None
        raise ValueError(f"{ten} là bắt buộc.")
    if not s.lstrip("-").isdigit():
        raise ValueError(f"{ten} phải là số.")
    v = int(s)
    if v < toi_thieu:
        raise ValueError(f"{ten} phải lớn hơn hoặc bằng {toi_thieu}.")
    return v


def kiem_tra_sdt(sdt):
    sdt = re.sub(r"[\s.\-]", "", sdt or "")
    if not re.fullmatch(r"0\d{9,10}", sdt):
        raise ValueError("Số điện thoại không hợp lệ (10–11 chữ số, bắt đầu bằng 0).")
    return sdt


def bat_buoc(gia_tri, ten):
    gia_tri = (gia_tri or "").strip() if isinstance(gia_tri, str) else gia_tri
    if not gia_tri:
        raise ValueError(f"{ten} là bắt buộc.")
    return gia_tri


def _kiem_tra_pham_vi(user, chi_nhanh_id):
    pv = pham_vi_chi_nhanh(user)
    if pv is not None and int(chi_nhanh_id) != int(pv):
        raise PermissionError("Bạn chỉ được thao tác với dữ liệu của chi nhánh mình.")


# ===========================================================================
# Danh mục dùng chung
# ===========================================================================
def ds_chi_nhanh():
    with db.ket_noi() as conn:
        return conn.execute("SELECT * FROM chi_nhanh ORDER BY id").fetchall()


def ds_nha_cung_cap():
    with db.ket_noi() as conn:
        return conn.execute("SELECT * FROM nha_cung_cap ORDER BY id").fetchall()


# ===========================================================================
# FR-02: SẢN PHẨM  (US-01: tra cứu theo tên/mã/thông số, lọc danh mục & khoảng giá)
# ===========================================================================
def tim_san_pham(tu_khoa="", danh_muc=None, gia_min=None, gia_max=None, chi_dang_ban=True):
    sql = """SELECT sp.*, (SELECT COALESCE(SUM(tk.so_luong), 0) FROM ton_kho tk WHERE tk.san_pham_id = sp.id) AS tong_ton,
             ncc.ten AS nha_cung_cap
             FROM san_pham sp LEFT JOIN nha_cung_cap ncc ON ncc.id = sp.nha_cung_cap_id WHERE 1=1"""
    ts = []
    if tu_khoa:
        sql += " AND (sp.ten LIKE ? OR sp.ma_sku LIKE ? OR sp.thong_so LIKE ? OR sp.thuong_hieu LIKE ?)"
        ts += [f"%{tu_khoa.strip()}%"] * 4
    if danh_muc:
        sql += " AND sp.danh_muc = ?"
        ts.append(danh_muc)
    if gia_min is not None:
        sql += " AND sp.gia_ban >= ?"
        ts.append(gia_min)
    if gia_max is not None:
        sql += " AND sp.gia_ban <= ?"
        ts.append(gia_max)
    if chi_dang_ban:
        sql += " AND sp.dang_ban = 1"
    sql += " ORDER BY sp.danh_muc, sp.gia_ban"
    with db.ket_noi() as conn:
        return conn.execute(sql, ts).fetchall()


def lay_san_pham(sp_id):
    with db.ket_noi() as conn:
        return conn.execute("SELECT * FROM san_pham WHERE id=?", (sp_id,)).fetchone()


def ton_theo_chi_nhanh(sp_id):
    with db.ket_noi() as conn:
        return conn.execute("""SELECT cn.id, cn.ten, COALESCE(tk.so_luong, 0) AS so_luong FROM chi_nhanh cn
                               LEFT JOIN ton_kho tk ON tk.chi_nhanh_id = cn.id AND tk.san_pham_id = ?
                               ORDER BY cn.id""", (sp_id,)).fetchall()


def luu_san_pham(user, du_lieu, sp_id=None):
    """Lưu một PHIÊN BẢN laptop (cấu hình + màu = 1 mã SKU). Các phiên bản cùng 'mã dòng máy' được gom vào một
    trang sản phẩm trên cửa hàng online. Bỏ trống tên thì hệ thống tự ghép: tên dòng + cấu hình + màu."""
    kiem_tra_quyen(user, "sua_san_pham")
    g = lambda k: (du_lieu.get(k) or "").strip() if isinstance(du_lieu.get(k), str) else du_lieu.get(k)
    sku = bat_buoc(g("ma_sku"), "Mã SKU").upper()
    dm = g("danh_muc")
    if dm not in db.DANH_MUC:
        raise ValueError("Vui lòng chọn phân khúc hợp lệ.")
    cpu, ram, ssd, gpu, mau = g("cpu"), g("ram"), g("ssd"), g("gpu") or None, g("mau")
    ten_dong = g("ten_dong")
    ten = g("ten")
    if not ten and ten_dong and cpu and ram and ssd:
        ten = f"{ten_dong} {db.ten_phien_ban(cpu, ram, ssd, gpu)}" + (f" - {mau}" if mau else "")
    ten = bat_buoc(ten, "Tên sản phẩm (hoặc tên dòng máy + CPU + RAM + SSD)")
    gia_ban = doc_so(g("gia_ban"), "Giá bán", 0)
    gia_niem_yet = doc_so(g("gia_niem_yet"), "Giá niêm yết", 0, cho_phep_trong=True)
    if gia_niem_yet is not None and gia_niem_yet and gia_niem_yet < gia_ban:
        raise ValueError("Giá niêm yết (giá gốc) không được thấp hơn giá bán.")
    gia_von = doc_so(g("gia_von"), "Giá vốn", 0, cho_phep_trong=True) or 0
    bh = doc_so(g("bao_hanh_thang"), "Thời gian bảo hành", 0, cho_phep_trong=True) or 0
    dong_may = (g("dong_may") or "").upper() or None
    anh = g("anh") or None
    if anh is None and sp_id is None and dong_may and mau:     # dùng ảnh minh họa có sẵn của dòng máy nếu có
        co_san = f"assets/san_pham/{dong_may}_{db.MA_MAU.get(mau, '')}.png"
        anh = co_san if (db.GOC / co_san).exists() else None
    cot = ["ma_sku", "ten", "danh_muc", "thuong_hieu", "gia_ban", "gia_von", "bao_hanh_thang", "thong_so", "nhu_cau",
           "nha_cung_cap_id", "dong_may", "ten_dong", "cpu", "ram", "ssd", "gpu", "man_hinh", "mau", "gia_niem_yet"]
    gia_tri = [sku, ten, dm, g("thuong_hieu") or "", gia_ban, gia_von, bh, g("thong_so") or "", g("nhu_cau") or "",
               du_lieu.get("nha_cung_cap_id"), dong_may, ten_dong or None, cpu or None, ram or None, ssd or None, gpu,
               g("man_hinh") or None, mau or None, gia_niem_yet or None]
    with db.ket_noi() as conn:
        trung = conn.execute("SELECT id FROM san_pham WHERE ma_sku=?" + (" AND id <> ?" if sp_id else ""),
                             (sku, sp_id) if sp_id else (sku,)).fetchone()
        if trung:
            raise ValueError(f"Mã SKU {sku} đã tồn tại.")
        if sp_id is None:
            cur = conn.execute(f"INSERT INTO san_pham ({', '.join(cot)}, anh) VALUES ({', '.join('?' * (len(cot) + 1))})",
                               gia_tri + [anh])
            for cn in conn.execute("SELECT id FROM chi_nhanh"):
                conn.execute("INSERT INTO ton_kho (chi_nhanh_id, san_pham_id, so_luong) VALUES (?, ?, 0)",
                             (cn["id"], cur.lastrowid))
            db.ghi_nhat_ky(conn, user["id"], "Thêm sản phẩm", sku, f"{ten} – giá {ai.tien(gia_ban)}")
            return cur.lastrowid
        cu = conn.execute("SELECT gia_ban FROM san_pham WHERE id=?", (sp_id,)).fetchone()
        conn.execute(f"UPDATE san_pham SET {', '.join(c + '=?' for c in cot)}, anh=COALESCE(?, anh) WHERE id=?",
                     gia_tri + [anh, sp_id])
        chi_tiet = f"{ten}"
        if cu and cu["gia_ban"] != gia_ban:
            chi_tiet += f" – đổi giá bán {ai.tien(cu['gia_ban'])} → {ai.tien(gia_ban)}"
        db.ghi_nhat_ky(conn, user["id"], "Cập nhật sản phẩm", sku, chi_tiet)
        return sp_id


def cap_nhat_anh_san_pham(user, sp_id, duong_dan_anh):
    kiem_tra_quyen(user, "sua_san_pham")
    with db.ket_noi() as conn:
        conn.execute("UPDATE san_pham SET anh=? WHERE id=?", (duong_dan_anh, sp_id))
        sku = conn.execute("SELECT ma_sku FROM san_pham WHERE id=?", (sp_id,)).fetchone()["ma_sku"]
        db.ghi_nhat_ky(conn, user["id"], "Cập nhật ảnh sản phẩm", sku, duong_dan_anh)


def doi_trang_thai_kinh_doanh(user, sp_id):
    kiem_tra_quyen(user, "sua_san_pham")
    with db.ket_noi() as conn:
        conn.execute("UPDATE san_pham SET dang_ban = 1 - dang_ban WHERE id=?", (sp_id,))
        r = conn.execute("SELECT ma_sku, dang_ban FROM san_pham WHERE id=?", (sp_id,)).fetchone()
        db.ghi_nhat_ky(conn, user["id"], "Mở bán lại sản phẩm" if r["dang_ban"] else "Ngừng kinh doanh sản phẩm",
                       r["ma_sku"])


# ===========================================================================
# FR-03: TỒN KHO (US-06)
# ===========================================================================
def ton_kho_chi_nhanh(user, chi_nhanh_id):
    _kiem_tra_pham_vi(user, chi_nhanh_id)
    return ai.du_bao_ton_kho(chi_nhanh_id)


def giao_dich_kho(user, loai, chi_nhanh_id, san_pham_id, so_luong, ly_do="", chi_nhanh_den=None):
    kiem_tra_quyen(user, "giao_dich_kho")
    _kiem_tra_pham_vi(user, chi_nhanh_id)
    if loai not in LOAI_GIAO_DICH_KHO:
        raise ValueError("Loại giao dịch không hợp lệ.")
    so_luong = doc_so(so_luong, "Số lượng", 0 if loai.startswith("Điều chỉnh") else 1)
    ly_do = (ly_do or "").strip()
    if loai != "Nhập kho" and not ly_do:
        raise ValueError("Vui lòng nhập lý do cho giao dịch này (AC-06.4).")
    with db.ket_noi() as conn:
        dm = conn.execute("SELECT danh_muc FROM san_pham WHERE id=?", (san_pham_id,)).fetchone()
        if dm and dm["danh_muc"] == "Laptop cũ":
            raise ValueError("Máy cũ được quản lý riêng ở màn hình \"Kho máy cũ\" (mỗi máy một serial).")
        r = conn.execute("SELECT so_luong FROM ton_kho WHERE chi_nhanh_id=? AND san_pham_id=?",
                         (chi_nhanh_id, san_pham_id)).fetchone()
        if r is None:
            raise ValueError("Không tìm thấy sản phẩm trong kho chi nhánh.")
        hien_co = r["so_luong"]
        sku = conn.execute("SELECT ma_sku FROM san_pham WHERE id=?", (san_pham_id,)).fetchone()["ma_sku"]

        def ghi(cn, delta, loai_gd):
            conn.execute("UPDATE ton_kho SET so_luong = so_luong + ? WHERE chi_nhanh_id=? AND san_pham_id=?",
                         (delta, cn, san_pham_id))
            conn.execute("""INSERT INTO giao_dich_kho (loai, chi_nhanh_id, san_pham_id, so_luong, ly_do,
                            nguoi_dung_id, thoi_gian) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                         (loai_gd, cn, san_pham_id, delta, ly_do, user["id"], db.bay_gio()))

        so_serial = []          # mỗi máy nhập / xuất / chuyển đều đi kèm số serial của nó
        if loai == "Nhập kho":
            ghi(chi_nhanh_id, so_luong, loai)
            so_serial = serial.tao_serial(conn, san_pham_id, chi_nhanh_id, so_luong)
        elif loai == "Xuất kho":
            if so_luong > hien_co:
                raise ValueError(f"Không đủ hàng để xuất (tồn hiện tại: {hien_co}). Tồn kho không được âm.")
            ghi(chi_nhanh_id, -so_luong, loai)
            so_serial = serial.xuat_serial(conn, san_pham_id, chi_nhanh_id, so_luong, f"Xuất kho: {ly_do}")
        elif loai == "Chuyển kho":
            if not chi_nhanh_den or int(chi_nhanh_den) == int(chi_nhanh_id):
                raise ValueError("Vui lòng chọn chi nhánh nhận khác chi nhánh hiện tại.")
            if so_luong > hien_co:
                raise ValueError(f"Không đủ hàng để chuyển (tồn hiện tại: {hien_co}).")
            ghi(chi_nhanh_id, -so_luong, "Chuyển kho đi")
            ghi(int(chi_nhanh_den), so_luong, "Chuyển kho đến")
            so_serial = serial.chuyen_serial(conn, san_pham_id, chi_nhanh_id, int(chi_nhanh_den), so_luong)
        else:
            delta = so_luong - hien_co
            ghi(chi_nhanh_id, delta, loai)
            if delta > 0:
                so_serial = serial.tao_serial(conn, san_pham_id, chi_nhanh_id, delta)
            elif delta < 0:
                so_serial = serial.xuat_serial(conn, san_pham_id, chi_nhanh_id, -delta, f"Kiểm kê thiếu: {ly_do}")
        db.ghi_nhat_ky(conn, user["id"], loai, sku,
                       f"Chi nhánh #{chi_nhanh_id}, SL {so_luong}" + (f" → CN #{chi_nhanh_den}" if chi_nhanh_den else "")
                       + (f", lý do: {ly_do}" if ly_do else "") + (f"; serial: {', '.join(so_serial)}" if so_serial else ""))
        return so_serial


def lich_su_kho(user, chi_nhanh_id, gioi_han=300):
    _kiem_tra_pham_vi(user, chi_nhanh_id)
    with db.ket_noi() as conn:
        return conn.execute("""SELECT gd.thoi_gian, gd.loai, sp.ma_sku, sp.ten, gd.so_luong, gd.ly_do,
                               COALESCE(nd.ho_ten, '') AS nguoi
                               FROM giao_dich_kho gd JOIN san_pham sp ON sp.id = gd.san_pham_id
                               LEFT JOIN nguoi_dung nd ON nd.id = gd.nguoi_dung_id
                               WHERE gd.chi_nhanh_id = ? ORDER BY gd.id DESC LIMIT ?""",
                            (chi_nhanh_id, gioi_han)).fetchall()


# ===========================================================================
# FR-05: KHÁCH HÀNG
# ===========================================================================
def tim_khach_hang(tu_khoa=""):
    with db.ket_noi() as conn:
        return conn.execute("""SELECT kh.*,
                               (SELECT COUNT(*) FROM don_hang d WHERE d.khach_hang_id = kh.id
                                AND d.trang_thai = 'Hoàn thành') AS so_don,
                               (SELECT COALESCE(SUM(d.tong_tien), 0) FROM don_hang d WHERE d.khach_hang_id = kh.id
                                AND d.trang_thai = 'Hoàn thành') AS tong_chi
                               FROM khach_hang kh
                               WHERE kh.ho_ten LIKE ? OR kh.dien_thoai LIKE ?
                               ORDER BY kh.id DESC""",
                            (f"%{tu_khoa.strip()}%", f"%{tu_khoa.strip()}%")).fetchall()


def tim_kh_theo_sdt(sdt):
    with db.ket_noi() as conn:
        return conn.execute("SELECT * FROM khach_hang WHERE dien_thoai=?", (re.sub(r"\D", "", sdt or ""),)).fetchone()


def luu_khach_hang(user, ho_ten, dien_thoai, email="", dia_chi="", kh_id=None):
    kiem_tra_quyen(user, "quan_ly_khach_hang")
    ho_ten = bat_buoc(ho_ten, "Họ tên")
    dien_thoai = kiem_tra_sdt(dien_thoai)
    email = (email or "").strip()
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Email không hợp lệ.")
    with db.ket_noi() as conn:
        if conn.execute("SELECT 1 FROM khach_hang WHERE dien_thoai=?" + (" AND id <> ?" if kh_id else ""),
                        (dien_thoai, kh_id) if kh_id else (dien_thoai,)).fetchone():
            raise ValueError("Số điện thoại đã thuộc về khách hàng khác.")
        if kh_id is None:
            cur = conn.execute("INSERT INTO khach_hang (ho_ten, dien_thoai, email, dia_chi, ngay_tao) VALUES (?,?,?,?,?)",
                               (ho_ten, dien_thoai, email, dia_chi.strip(), db.bay_gio()))
            db.ghi_nhat_ky(conn, user["id"], "Thêm khách hàng", dien_thoai, ho_ten)
            return cur.lastrowid
        conn.execute("UPDATE khach_hang SET ho_ten=?, dien_thoai=?, email=?, dia_chi=? WHERE id=?",
                     (ho_ten, dien_thoai, email, dia_chi.strip(), kh_id))
        db.ghi_nhat_ky(conn, user["id"], "Cập nhật khách hàng", dien_thoai, ho_ten)
        return kh_id


def lich_su_mua(kh_id):
    with db.ket_noi() as conn:
        return conn.execute("""SELECT d.ma, d.thoi_gian, cn.ten AS chi_nhanh, d.tong_tien, d.trang_thai
                               FROM don_hang d JOIN chi_nhanh cn ON cn.id = d.chi_nhanh_id
                               WHERE d.khach_hang_id = ? ORDER BY d.thoi_gian DESC""", (kh_id,)).fetchall()


# ===========================================================================
# FR-11: KHUYẾN MÃI (US-08)
# ===========================================================================
def ds_khuyen_mai():
    with db.ket_noi() as conn:
        return conn.execute("""SELECT km.*, COALESCE(a.ho_ten, '') AS nguoi_tao, COALESCE(b.ho_ten, '') AS nguoi_duyet,
                               (SELECT COUNT(*) FROM voucher_khach vk WHERE vk.khuyen_mai_id = km.id) AS da_phat,
                               (SELECT COUNT(*) FROM voucher_khach vk WHERE vk.khuyen_mai_id = km.id
                                AND vk.trang_thai = 'Đã dùng') AS da_dung
                               FROM khuyen_mai km LEFT JOIN nguoi_dung a ON a.id = km.nguoi_tao_id
                               LEFT JOIN nguoi_dung b ON b.id = km.nguoi_duyet_id ORDER BY km.id DESC""").fetchall()


def tao_khuyen_mai(user, ma, ten, phan_tram, giam_toi_da, don_toi_thieu, tu_ngay, den_ngay, loai="Sự kiện",
                   so_luong=0):
    kiem_tra_quyen(user, "tao_khuyen_mai")
    from core.voucher import LOAI_VOUCHER
    if loai not in LOAI_VOUCHER:
        raise ValueError("Chọn loại voucher: " + ", ".join(LOAI_VOUCHER) + ".")
    so_luong = doc_so(so_luong, "Số lượt phát", 0, cho_phep_trong=True) or 0
    ma = bat_buoc(ma, "Mã voucher").upper().replace(" ", "")
    ten = bat_buoc(ten, "Tên chương trình")
    phan_tram = doc_so(phan_tram, "Phần trăm giảm", 1)
    if phan_tram > 100:
        raise ValueError("Phần trăm giảm phải từ 1 đến 100.")
    giam_toi_da = doc_so(giam_toi_da, "Giảm tối đa", 0, cho_phep_trong=True) or 0
    don_toi_thieu = doc_so(don_toi_thieu, "Đơn tối thiểu", 0, cho_phep_trong=True) or 0
    tu, den = chuan_hoa_ngay(tu_ngay, "Ngày bắt đầu"), chuan_hoa_ngay(den_ngay, "Ngày kết thúc")
    if den < tu:
        raise ValueError("Ngày kết thúc phải sau ngày bắt đầu.")
    if den < db.hom_nay():
        raise ValueError("Ngày kết thúc đã qua.")
    # AC-08.3: chương trình chỉ kích hoạt sau khi được duyệt; Chủ chuỗi tạo thì coi như đã duyệt
    tu_duyet = co_quyen(user, "duyet_khuyen_mai")
    with db.ket_noi() as conn:
        if conn.execute("SELECT 1 FROM khuyen_mai WHERE ma_voucher=?", (ma,)).fetchone():
            raise ValueError("Mã voucher đã tồn tại.")
        conn.execute("""INSERT INTO khuyen_mai (ma_voucher, ten, phan_tram_giam, giam_toi_da, don_toi_thieu, tu_ngay,
                        den_ngay, trang_thai, nguoi_tao_id, nguoi_duyet_id, thoi_gian_duyet, loai, so_luong)
                        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                     (ma, ten, phan_tram, giam_toi_da, don_toi_thieu, tu, den,
                      "Đang áp dụng" if tu_duyet else "Chờ duyệt", user["id"],
                      user["id"] if tu_duyet else None, db.bay_gio() if tu_duyet else None, loai, so_luong))
        db.ghi_nhat_ky(conn, user["id"], "Tạo khuyến mãi", ma, f"{ten} ({loai}), giảm {phan_tram}%"
                       + (f", {so_luong} lượt" if so_luong else ""))


def duyet_khuyen_mai(user, km_id, dong_y, ly_do=""):
    kiem_tra_quyen(user, "duyet_khuyen_mai")
    with db.ket_noi() as conn:
        km = conn.execute("SELECT * FROM khuyen_mai WHERE id=?", (km_id,)).fetchone()
        if km["trang_thai"] != "Chờ duyệt":
            raise ValueError("Chỉ duyệt được chương trình đang ở trạng thái Chờ duyệt.")
        if not dong_y and not (ly_do or "").strip():
            raise ValueError("Vui lòng nhập lý do từ chối.")
        conn.execute("UPDATE khuyen_mai SET trang_thai=?, nguoi_duyet_id=?, thoi_gian_duyet=? WHERE id=?",
                     ("Đang áp dụng" if dong_y else "Từ chối", user["id"], db.bay_gio(), km_id))
        db.ghi_nhat_ky(conn, user["id"], "Duyệt khuyến mãi" if dong_y else "Từ chối khuyến mãi",
                       km["ma_voucher"], ly_do)


def ngung_khuyen_mai(user, km_id):
    kiem_tra_quyen(user, "tao_khuyen_mai")
    with db.ket_noi() as conn:
        km = conn.execute("SELECT ma_voucher FROM khuyen_mai WHERE id=?", (km_id,)).fetchone()
        conn.execute("UPDATE khuyen_mai SET trang_thai='Ngừng áp dụng' WHERE id=?", (km_id,))
        db.ghi_nhat_ky(conn, user["id"], "Ngừng khuyến mãi", km["ma_voucher"])


def kiem_tra_voucher(ma, tam_tinh, conn=None):
    """AC-08.4: voucher hết hạn hoặc không đủ điều kiện thì không được áp dụng. Trả về (khuyến mãi, số tiền giảm)."""
    ma = (ma or "").strip().upper()
    dong = conn is None
    conn = conn or db.ket_noi()
    try:
        km = conn.execute("SELECT * FROM khuyen_mai WHERE ma_voucher=?", (ma,)).fetchone()
    finally:
        if dong:
            conn.close()
    if km is None:
        raise ValueError("Mã voucher không tồn tại.")
    if km["trang_thai"] != "Đang áp dụng":
        raise ValueError(f"Voucher chưa thể sử dụng (trạng thái: {km['trang_thai']}).")
    hn = db.hom_nay()
    if hn < km["tu_ngay"]:
        raise ValueError(f"Voucher chỉ áp dụng từ ngày {hien_ngay(km['tu_ngay'])}.")
    if hn > km["den_ngay"]:
        raise ValueError(f"Voucher đã hết hạn từ ngày {hien_ngay(km['den_ngay'])}.")
    if tam_tinh < km["don_toi_thieu"]:
        raise ValueError(f"Đơn hàng chưa đạt giá trị tối thiểu {ai.tien(km['don_toi_thieu'])}.")
    giam = tam_tinh * km["phan_tram_giam"] // 100
    if km["giam_toi_da"]:
        giam = min(giam, km["giam_toi_da"])
    return km, giam


# ===========================================================================
# FR-04: BÁN HÀNG
# ===========================================================================
def tao_don_hang(user, chi_nhanh_id, gio_hang, khach_hang_id=None, ma_voucher="", phuong_thuc="Tiền mặt",
                 bao_hiem=False, ma_thu_cu=""):
    """gio_hang: list dict {san_pham_id, so_luong}. Giá lấy từ CSDL tại thời điểm bán.
    Trả về (mã đơn, tổng khách trả, {tên sản phẩm: [serial...]})."""
    kiem_tra_quyen(user, "ban_hang")
    _kiem_tra_pham_vi(user, chi_nhanh_id)
    if not gio_hang:
        raise ValueError("Giỏ hàng đang trống.")
    if phuong_thuc not in PHUONG_THUC_TT:
        raise ValueError("Phương thức thanh toán không hợp lệ.")
    with db.ket_noi() as conn:     # NFR-06: toàn bộ khối dưới đây thành công hoặc không ghi gì
        dong = []
        for m in gio_hang:
            sp = conn.execute("SELECT id, ten, gia_ban, gia_von, dang_ban FROM san_pham WHERE id=?",
                              (m["san_pham_id"],)).fetchone()
            sl = int(m["so_luong"])
            if sp is None or not sp["dang_ban"]:
                raise ValueError("Có sản phẩm không còn kinh doanh trong giỏ.")
            if sl <= 0:
                raise ValueError("Số lượng phải lớn hơn 0.")
            dong.append((sp, sl))
        tam_tinh = sum(sp["gia_ban"] * sl for sp, sl in dong)
        km_id, giam, vk_id = None, 0, None
        if (ma_voucher or "").strip():           # voucher phải nằm trong ví của khách (không còn mã dùng chung)
            from core import voucher
            km, giam, vk_id = voucher.ap_voucher_cua_khach(conn, khach_hang_id, ma_voucher, tam_tinh)
            km_id = km["id"]
        phi_bh = tinh_phi_bao_hiem(tam_tinh - giam) if bao_hiem else 0
        from core import shop, may_cu
        phieu, tro_gia, tru = shop.ap_thu_cu(conn, ma_thu_cu, [(sp["id"], sl) for sp, sl in dong],
                                             tam_tinh - giam + phi_bh)
        giam += tro_gia
        cur = conn.execute("""INSERT INTO don_hang (chi_nhanh_id, khach_hang_id, nhan_vien_id, thoi_gian, tam_tinh,
                              giam_gia, tong_tien, khuyen_mai_id, phuong_thuc_tt, trang_thai_tt, phi_bao_hiem,
                              ma_thu_cu, tru_thu_cu, tro_gia_thu_cu)
                              VALUES (?,?,?,?,?,?,?,?,?,'Đã thanh toán',?,?,?,?)""",
                           (chi_nhanh_id, khach_hang_id, user["id"], db.bay_gio(), tam_tinh, giam, tam_tinh - giam,
                            km_id, phuong_thuc, phi_bh, phieu["ma"] if phieu else None, tru, tro_gia))
        serial_ban = {}
        don_id = cur.lastrowid
        ma = db.tao_ma(conn, "don_hang", "DH", don_id, 6)
        if phieu:
            may_cu.gan_phieu(conn, phieu["yc_id"], don_id)
        if vk_id:
            voucher.danh_dau_da_dung(conn, vk_id, don_id)
        for sp, sl in dong:
            capnhat = conn.execute("""UPDATE ton_kho SET so_luong = so_luong - ?
                                      WHERE chi_nhanh_id=? AND san_pham_id=? AND so_luong >= ?""",
                                   (sl, chi_nhanh_id, sp["id"], sl))
            if capnhat.rowcount == 0:
                raise ValueError(f"Không đủ hàng tại chi nhánh: {sp['ten']}")  # rollback cả đơn
            serial_ban[sp["ten"]] = serial.ban_serial(conn, sp["id"], chi_nhanh_id, sl, don_id)
            conn.execute("INSERT INTO chi_tiet_don_hang VALUES (?, ?, ?, ?, ?)",
                         (don_id, sp["id"], sl, sp["gia_ban"], sp["gia_von"]))
            conn.execute("""INSERT INTO giao_dich_kho (loai, chi_nhanh_id, san_pham_id, so_luong, ly_do,
                            nguoi_dung_id, thoi_gian) VALUES ('Bán hàng', ?, ?, ?, ?, ?, ?)""",
                         (chi_nhanh_id, sp["id"], -sl, f"Đơn {ma}", user["id"], db.bay_gio()))
        db.ghi_nhat_ky(conn, user["id"], "Tạo đơn hàng", ma, f"Khách trả {ai.tien(tam_tinh - giam + phi_bh - tru)}"
                       + (f", voucher {ma_voucher.upper()}" if km_id else "") + (", có bảo hiểm" if phi_bh else "")
                       + (f"; {phieu['mo_ta']}" if phieu else "")
                       + "; serial: " + ", ".join(x for v in serial_ban.values() for x in v))
        return ma, tam_tinh - giam + phi_bh - tru, serial_ban


def tinh_phi_bao_hiem(gia_tri):
    """Bảo hiểm đơn hàng = 0,5% giá trị hàng (sau giảm giá), làm tròn đến 1.000 đ."""
    return int(round(gia_tri * db.TY_LE_BAO_HIEM / 1000)) * 1000


def ds_don_hang(user, tu_ngay, den_ngay, chi_nhanh_id=None, tu_khoa=""):
    pv = pham_vi_chi_nhanh(user)
    if pv is not None:
        chi_nhanh_id = pv
    sql = """SELECT d.*, COALESCE(cn.ten, 'Chưa phân chi nhánh') AS chi_nhanh,
             COALESCE(kh.ho_ten, 'Khách lẻ') AS khach_hang, COALESCE(nd.ho_ten, '') AS nhan_vien
             FROM don_hang d LEFT JOIN chi_nhanh cn ON cn.id = d.chi_nhanh_id
             LEFT JOIN khach_hang kh ON kh.id = d.khach_hang_id LEFT JOIN nguoi_dung nd ON nd.id = d.nhan_vien_id
             WHERE substr(d.thoi_gian, 1, 10) BETWEEN ? AND ?"""
    ts = [tu_ngay, den_ngay]
    if chi_nhanh_id:
        sql += " AND d.chi_nhanh_id = ?"
        ts.append(chi_nhanh_id)
    if tu_khoa:
        sql += " AND (d.ma LIKE ? OR kh.ho_ten LIKE ? OR kh.dien_thoai LIKE ?)"
        ts += [f"%{tu_khoa}%"] * 3
    with db.ket_noi() as conn:
        return conn.execute(sql + " ORDER BY d.thoi_gian DESC, d.id DESC LIMIT 1000", ts).fetchall()


def chi_tiet_don(don_id):
    with db.ket_noi() as conn:
        sr = serial.serial_cua_don(conn, don_id)
        rows = conn.execute("""SELECT sp.id, sp.ma_sku, sp.ten, ct.so_luong, ct.don_gia FROM chi_tiet_don_hang ct
                               JOIN san_pham sp ON sp.id = ct.san_pham_id WHERE ct.don_hang_id = ?""",
                            (don_id,)).fetchall()
        return [{**dict(r), "serial": sr.get(r["id"], [])} for r in rows]


def huy_don(user, don_id, ly_do):
    kiem_tra_quyen(user, "huy_don")
    ly_do = bat_buoc(ly_do, "Lý do hủy")
    with db.ket_noi() as conn:
        d = conn.execute("SELECT * FROM don_hang WHERE id=?", (don_id,)).fetchone()
        if d["chi_nhanh_id"]:
            _kiem_tra_pham_vi(user, d["chi_nhanh_id"])
        if d["trang_thai"] == "Đã hủy":
            raise ValueError("Đơn hàng này đã bị hủy trước đó.")
        if d["kenh"] == "Online" and d["trang_thai"] != "Hoàn thành":
            raise ValueError("Đơn online đang xử lý: hãy hủy ở màn hình Đơn online.")
        for ct in conn.execute("SELECT san_pham_id, so_luong FROM chi_tiet_don_hang WHERE don_hang_id=?", (don_id,)):
            if not (d["da_tru_kho"] and d["chi_nhanh_id"]):
                break
            conn.execute("UPDATE ton_kho SET so_luong = so_luong + ? WHERE chi_nhanh_id=? AND san_pham_id=?",
                         (ct["so_luong"], d["chi_nhanh_id"], ct["san_pham_id"]))
            conn.execute("""INSERT INTO giao_dich_kho (loai, chi_nhanh_id, san_pham_id, so_luong, ly_do, nguoi_dung_id,
                            thoi_gian) VALUES ('Hủy đơn - hoàn kho', ?, ?, ?, ?, ?, ?)""",
                         (d["chi_nhanh_id"], ct["san_pham_id"], ct["so_luong"], f"Hủy {d['ma']}", user["id"], db.bay_gio()))
        if d["da_tru_kho"]:
            serial.hoan_serial(conn, don_id)            # các máy của đơn quay lại kho
        from core import may_cu
        may_cu.giai_phong_phieu(conn, don_id)           # phiếu thu cũ đổi mới dùng lại được
        from core import voucher, tra_gop
        voucher.hoan_voucher(conn, don_id)              # voucher quay lại ví khách
        tra_gop.huy_hop_dong(conn, don_id)
        conn.execute("UPDATE don_hang SET trang_thai='Đã hủy', ly_do_huy=?, da_tru_kho=0 WHERE id=?", (ly_do, don_id))
        db.ghi_nhat_ky(conn, user["id"], "Hủy đơn hàng", d["ma"], ly_do)


# ===========================================================================
# FR-07 & FR-08: ĐỊNH GIÁ, THẨM ĐỊNH VÀ DUYỆT GIÁ THU MUA (US-03, US-04, UC-02)
# ===========================================================================
def kiem_tra_thong_tin_thiet_bi(d):
    """AC-03.1 / AC-03.2: yêu cầu thông tin tối thiểu theo loại thiết bị. Trả về dict đã chuẩn hóa."""
    loi = []
    kq = dict(d)
    if not (d.get("loai_thiet_bi") or "").strip():
        loi.append("Chọn loại thiết bị")
    for k, ten in [("hang", "Hãng"), ("mau_may", "Model / tên máy")]:
        if not (d.get(k) or "").strip():
            loi.append(f"{ten} là bắt buộc")
    if d.get("loai_thiet_bi") == "Laptop" and not (d.get("cau_hinh") or "").strip():
        loi.append("Laptop cần khai báo cấu hình (CPU, RAM, ổ cứng)")
    try:
        nam = int(str(d.get("nam_mua", "")).strip())
        if not 1990 <= nam <= datetime.now().year:
            raise ValueError
        kq["nam_mua"] = nam
    except ValueError:
        loi.append(f"Năm mua phải là số từ 1990 đến {datetime.now().year}")
    try:
        kq["gia_mua_moi"] = doc_so(d.get("gia_mua_moi"), "Giá mua mới", 500_000)
    except ValueError:
        loi.append("Giá mua mới phải là số và tối thiểu 500.000 đ")
    try:
        pin = int(str(d.get("pin", "")).strip())
        if not 0 <= pin <= 100:
            raise ValueError
        kq["pin"] = pin
    except ValueError:
        loi.append("Tình trạng pin phải là số từ 0 đến 100 (%)")
    for k, ds, ten in [("man_hinh", ai.MAN_HINH_OPT, "Tình trạng màn hình"),
                       ("ngoai_hinh", ai.NGOAI_HINH_OPT, "Ngoại hình"),
                       ("hoat_dong", ai.HOAT_DONG_OPT, "Tình trạng hoạt động"),
                       ("phu_kien", ai.PHU_KIEN_OPT, "Phụ kiện đi kèm")]:
        if d.get(k) not in ds:
            loi.append(f"Chọn {ten.lower()}")
    if loi:
        raise ValueError("Thông tin chưa đầy đủ hoặc chưa hợp lệ:\n• " + "\n• ".join(loi))
    return kq


def uoc_tinh_gia(d):
    d = kiem_tra_thong_tin_thiet_bi(d)
    kq = ai.dinh_gia_thiet_bi(d["loai_thiet_bi"], d["hang"], d["nam_mua"], d["gia_mua_moi"], d["man_hinh"],
                              d["ngoai_hinh"], d["pin"], d["hoat_dong"], d["phu_kien"])
    _ai_log = f"{d['loai_thiet_bi']} {d['hang']} {d['mau_may']} ({d['nam_mua']})"
    ai._luu_hoi_thoai("Định giá thiết bị cũ", _ai_log,
                      f"{ai.tien(kq['min'])} – {ai.tien(kq['max'])}" if kq["ok"] else kq["thong_bao"])
    return kq


def tao_yeu_cau_dinh_gia(d, ho_ten, dien_thoai, chi_nhanh_id, ngay_hen, user=None):
    d = kiem_tra_thong_tin_thiet_bi(d)
    ho_ten = bat_buoc(ho_ten, "Họ tên")
    dien_thoai = kiem_tra_sdt(dien_thoai)
    if not chi_nhanh_id:
        raise ValueError("Vui lòng chọn chi nhánh kiểm tra máy.")
    ngay_hen = chuan_hoa_ngay(ngay_hen, "Ngày hẹn kiểm tra")
    if ngay_hen < db.hom_nay():
        raise ValueError("Ngày hẹn phải từ hôm nay trở đi.")
    kq = ai.dinh_gia_thiet_bi(d["loai_thiet_bi"], d["hang"], d["nam_mua"], d["gia_mua_moi"], d["man_hinh"],
                              d["ngoai_hinh"], d["pin"], d["hoat_dong"], d["phu_kien"])
    with db.ket_noi() as conn:
        cur = conn.execute(
            """INSERT INTO yeu_cau_dinh_gia (ho_ten, dien_thoai, chi_nhanh_id, loai_thiet_bi, hang, mau_may, cau_hinh,
               nam_mua, gia_mua_moi, man_hinh, ngoai_hinh, pin, hoat_dong, phu_kien, gia_ai_min, gia_ai_max,
               giai_thich_ai, ngay_hen, trang_thai, ngay_tao) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (ho_ten, dien_thoai, chi_nhanh_id, d["loai_thiet_bi"], d["hang"].strip(), d["mau_may"].strip(),
             (d.get("cau_hinh") or "").strip(), d["nam_mua"], d["gia_mua_moi"], d["man_hinh"], d["ngoai_hinh"],
             d["pin"], d["hoat_dong"], d["phu_kien"], kq["min"], kq["max"],
             "\n".join(kq["giai_thich"]) or kq["thong_bao"], ngay_hen,
             "Chờ kiểm tra" if kq["ok"] else "Chờ nhân viên định giá", db.bay_gio()))
        ma = db.tao_ma(conn, "yeu_cau_dinh_gia", "DG", cur.lastrowid, 4)
        db.ghi_nhat_ky(conn, user["id"] if user else None, "Tạo yêu cầu định giá", ma,
                       f"{d['loai_thiet_bi']} {d['hang']} {d['mau_may']}" + ("" if user else " (khách tự gửi)"))
        return ma, kq


def ds_yeu_cau_dinh_gia(user, trang_thai=None):
    pv = pham_vi_chi_nhanh(user)
    sql = """SELECT yc.*, cn.ten AS chi_nhanh, COALESCE(kt.ho_ten, '') AS ky_thuat_vien,
             COALESCE(nd.ho_ten, '') AS nguoi_duyet FROM yeu_cau_dinh_gia yc
             LEFT JOIN chi_nhanh cn ON cn.id = yc.chi_nhanh_id LEFT JOIN nguoi_dung kt ON kt.id = yc.ky_thuat_vien_id
             LEFT JOIN nguoi_dung nd ON nd.id = yc.nguoi_duyet_id WHERE 1=1"""
    ts = []
    if pv is not None:
        sql += " AND yc.chi_nhanh_id = ?"
        ts.append(pv)
    if trang_thai:
        sql += " AND yc.trang_thai = ?"
        ts.append(trang_thai)
    with db.ket_noi() as conn:
        return conn.execute(sql + " ORDER BY yc.id DESC", ts).fetchall()


def cap_nhat_kiem_tra(user, yc_id, ket_qua, gia_de_xuat):
    """Kỹ thuật viên ghi nhận kết quả kiểm tra thực tế và giá đề xuất -> chuyển sang Chờ duyệt giá."""
    kiem_tra_quyen(user, "kiem_tra_thiet_bi")
    ket_qua = bat_buoc(ket_qua, "Kết quả kiểm tra")
    gia_de_xuat = doc_so(gia_de_xuat, "Giá đề xuất", 0)
    with db.ket_noi() as conn:
        yc = conn.execute("SELECT * FROM yeu_cau_dinh_gia WHERE id=?", (yc_id,)).fetchone()
        _kiem_tra_pham_vi(user, yc["chi_nhanh_id"])
        if yc["trang_thai"] not in ("Chờ kiểm tra", "Chờ nhân viên định giá", "Chờ duyệt giá"):
            raise ValueError(f"Không thể cập nhật kiểm tra khi yêu cầu đang ở trạng thái \"{yc['trang_thai']}\".")
        conn.execute("""UPDATE yeu_cau_dinh_gia SET ket_qua_kiem_tra=?, gia_de_xuat=?, ky_thuat_vien_id=?,
                        trang_thai='Chờ duyệt giá' WHERE id=?""", (ket_qua, gia_de_xuat, user["id"], yc_id))
        db.ghi_nhat_ky(conn, user["id"], "Ghi nhận kiểm tra thiết bị cũ", yc["ma"],
                       f"Đề xuất {ai.tien(gia_de_xuat)}")


def duyet_gia_thu_mua(user, yc_id, dong_y, gia_chinh_thuc, ly_do=""):
    """US-04 / BR-02: chỉ người có thẩm quyền mới được quyết định giá thu mua chính thức."""
    kiem_tra_quyen(user, "duyet_gia_thu_mua")
    ly_do = (ly_do or "").strip()
    with db.ket_noi() as conn:
        yc = conn.execute("SELECT * FROM yeu_cau_dinh_gia WHERE id=?", (yc_id,)).fetchone()
        _kiem_tra_pham_vi(user, yc["chi_nhanh_id"])
        if yc["trang_thai"] != "Chờ duyệt giá":
            raise ValueError("Chỉ duyệt được yêu cầu đã có kết quả kiểm tra (trạng thái Chờ duyệt giá).")
        if dong_y:
            gia = doc_so(gia_chinh_thuc, "Giá chính thức", 0)
            if gia != yc["gia_de_xuat"] and not ly_do:
                raise ValueError("Giá chính thức khác giá kỹ thuật đề xuất: vui lòng ghi lý do (AC-04.3).")
        else:
            gia = None
            if not ly_do:
                raise ValueError("Vui lòng ghi lý do từ chối (AC-04.3).")
        conn.execute("""UPDATE yeu_cau_dinh_gia SET trang_thai=?, gia_chinh_thuc=?, nguoi_duyet_id=?, ly_do_duyet=?,
                        thoi_gian_duyet=? WHERE id=?""",
                     ("Đã duyệt" if dong_y else "Từ chối", gia, user["id"], ly_do, db.bay_gio(), yc_id))
        db.ghi_nhat_ky(conn, user["id"], "Duyệt giá thu mua" if dong_y else "Từ chối giá thu mua", yc["ma"],
                       (f"Giá chính thức {ai.tien(gia)}" if dong_y else "") + (f"; lý do: {ly_do}" if ly_do else ""))


def ket_thuc_thu_mua(user, yc_id, khach_dong_y, hinh_thuc="Tiền mặt"):
    """Chốt giao dịch. Khách bán: máy tự nhập KHO MÁY CŨ (trạng thái Chờ tân trang, serial riêng).
    hinh_thuc: "Tiền mặt" (trả tiền ngay) | "Thu cũ đổi mới" (mã DG... thành phiếu trừ tiền khi mua laptop mới).
    Trả về (mã máy cũ, serial) hoặc None."""
    from core import may_cu
    if not (co_quyen(user, "kiem_tra_thiet_bi") or co_quyen(user, "duyet_gia_thu_mua")):
        raise PermissionError("Bạn không có quyền thực hiện thao tác này.")
    if khach_dong_y and hinh_thuc not in (may_cu.TT_THU_MUA_TIEN_MAT, may_cu.TT_THU_MUA_DOI_MOI):
        raise ValueError("Chọn hình thức: Tiền mặt hoặc Thu cũ đổi mới.")
    with db.ket_noi() as conn:
        yc = conn.execute("SELECT * FROM yeu_cau_dinh_gia WHERE id=?", (yc_id,)).fetchone()
        _kiem_tra_pham_vi(user, yc["chi_nhanh_id"])
        if yc["trang_thai"] != "Đã duyệt":
            raise ValueError("Chỉ chốt giao dịch sau khi giá chính thức đã được duyệt (AC-04.5).")
        tt = "Đã thu mua" if khach_dong_y else "Khách không bán"
        conn.execute("UPDATE yeu_cau_dinh_gia SET trang_thai=?, thanh_toan_thu_mua=? WHERE id=?",
                     (tt, hinh_thuc if khach_dong_y else None, yc_id))
        db.ghi_nhat_ky(conn, user["id"], tt, yc["ma"], ai.tien(yc["gia_chinh_thuc"])
                       + (f" – {hinh_thuc}" if khach_dong_y else ""))
        if khach_dong_y:
            yc = conn.execute("SELECT * FROM yeu_cau_dinh_gia WHERE id=?", (yc_id,)).fetchone()
            return may_cu.nhap_kho_tu_thu_mua(conn, yc, user["id"])
        return None


# ===========================================================================
# FR-09: BẢO HÀNH, SỬA CHỮA (US-05, UC-03)
# ===========================================================================
def danh_gia_bao_hanh_so_bo(ma_don_hang, dien_thoai, mo_ta="", so_serial=""):
    """AC-05.4: chỉ đưa ra đánh giá sơ bộ khi có đủ căn cứ (đơn hàng, thời hạn). AC-05.5: không kết luận chính thức."""
    ghi_chu = " Kết luận bảo hành chính thức do kỹ thuật viên quyết định sau khi kiểm tra (BR-05)."
    canh_bao = ""
    chan_doan = ai.chan_doan_su_co(mo_ta)
    for kt in chan_doan["ket_qua"]:
        if kt["ghi_chu_bh"]:
            canh_bao = " Lưu ý: " + kt["ghi_chu_bh"]
    if (so_serial or "").strip():            # ưu tiên đối chiếu theo số serial của đúng chiếc máy
        info = serial.tra_cuu(so_serial)
        if info is None:
            return (f"Không tìm thấy serial {so_serial.strip().upper()} trong hệ thống – máy có thể không mua tại cửa "
                    f"hàng hoặc ghi sai serial; cửa hàng sẽ kiểm tra tem / serial trên máy." + canh_bao + ghi_chu)
        if info["trang_thai"] != serial.DA_BAN:
            return f"Serial {info['so_serial']} chưa được ghi nhận bán ra, cần kiểm tra lại." + ghi_chu
        sdt = re.sub(r"\D", "", dien_thoai or "")
        if sdt and sdt not in {info["sdt_khach"], info["sdt_nhan"]} - {None}:
            canh_bao += " Số điện thoại khác với người mua máy này: cửa hàng sẽ xác minh thêm."
        con = "CÒN hạn" if info["con_bao_hanh"] else "ĐÃ HẾT hạn"
        return (f"Sơ bộ theo serial {info['so_serial']} ({info['ten']}), mua ngày {hien_ngay(info['ngay_ban'])[:10]} "
                f"theo đơn {info['ma_don']}: {con} bảo hành (đến {hien_ngay(info['han_bao_hanh'])})." + canh_bao + ghi_chu)
    ma = (ma_don_hang or "").strip().upper()
    if not ma:
        return "Chưa đủ căn cứ đánh giá điều kiện bảo hành sơ bộ (chưa có số serial hoặc mã đơn hàng)." + canh_bao + ghi_chu
    with db.ket_noi() as conn:
        d = conn.execute("""SELECT d.*, kh.dien_thoai AS sdt_kh FROM don_hang d
                            LEFT JOIN khach_hang kh ON kh.id = d.khach_hang_id WHERE d.ma=?""", (ma,)).fetchone()
        if d is None:
            return f"Không tìm thấy đơn hàng {ma}; cửa hàng sẽ kiểm tra thủ công." + canh_bao + ghi_chu
        if d["sdt_kh"] and d["sdt_kh"] != re.sub(r"\D", "", dien_thoai or ""):
            return "Số điện thoại không khớp với đơn hàng; cửa hàng sẽ xác minh thủ công." + canh_bao + ghi_chu
        if d["trang_thai"] != "Hoàn thành":
            return f"Đơn hàng {ma} đã bị hủy nên không áp dụng bảo hành." + ghi_chu
        sps = conn.execute("""SELECT sp.ten, sp.bao_hanh_thang FROM chi_tiet_don_hang ct
                              JOIN san_pham sp ON sp.id = ct.san_pham_id WHERE ct.don_hang_id=?""", (d["id"],)).fetchall()
    ngay_mua = datetime.strptime(d["thoi_gian"][:10], "%Y-%m-%d")
    dong = []
    for sp in sps:
        het_han = ngay_mua + timedelta(days=round(sp["bao_hanh_thang"] * 30.44))
        con = "CÒN hạn" if het_han.date() >= datetime.now().date() else "ĐÃ HẾT hạn"
        dong.append(f"{sp['ten']}: {con} bảo hành (đến {het_han.strftime('%d/%m/%Y')})")
    return f"Sơ bộ theo đơn {ma} mua ngày {ngay_mua.strftime('%d/%m/%Y')}: " + "; ".join(dong) + "." + canh_bao + ghi_chu


def tao_yeu_cau_dich_vu(loai, ho_ten, dien_thoai, chi_nhanh_id, thiet_bi, mo_ta, email="", ma_don_hang="",
                        so_serial="", user=None):
    if loai not in ("Bảo hành", "Sửa chữa"):
        raise ValueError("Chọn loại yêu cầu: Bảo hành hoặc Sửa chữa.")
    if user is not None:
        kiem_tra_quyen(user, "tiep_nhan_dich_vu")
    ho_ten = bat_buoc(ho_ten, "Họ tên")
    dien_thoai = kiem_tra_sdt(dien_thoai)
    thiet_bi = bat_buoc(thiet_bi, "Tên thiết bị")
    mo_ta = bat_buoc(mo_ta, "Mô tả sự cố")
    if len(mo_ta) < 10:
        raise ValueError("Vui lòng mô tả sự cố chi tiết hơn (ít nhất 10 ký tự).")
    if not chi_nhanh_id:
        raise ValueError("Vui lòng chọn chi nhánh tiếp nhận.")
    email = (email or "").strip()
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Email không hợp lệ.")
    so_serial = "".join((so_serial or "").split()).upper()
    so_bo = danh_gia_bao_hanh_so_bo(ma_don_hang, dien_thoai, mo_ta, so_serial) if loai == "Bảo hành" else \
        "Yêu cầu sửa chữa: chi phí sẽ được báo sau khi kỹ thuật viên kiểm tra."
    with db.ket_noi() as conn:
        cur = conn.execute("""INSERT INTO yeu_cau_dich_vu (loai, ho_ten, dien_thoai, email, chi_nhanh_id, ma_don_hang,
                              thiet_bi, so_serial, mo_ta_su_co, danh_gia_so_bo, trang_thai, ngay_tao, ngay_cap_nhat)
                              VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (loai, ho_ten, dien_thoai, email, chi_nhanh_id, (ma_don_hang or "").strip().upper(),
                            thiet_bi, so_serial, mo_ta, so_bo, "Đã tiếp nhận", db.bay_gio(), db.bay_gio()))
        ma = db.tao_ma(conn, "yeu_cau_dich_vu", "BH", cur.lastrowid, 4)
        conn.execute("""INSERT INTO lich_su_dich_vu (yeu_cau_id, trang_thai, ghi_chu, nguoi_dung_id, thoi_gian)
                        VALUES (?, 'Đã tiếp nhận', ?, ?, ?)""",
                     (cur.lastrowid, "Tiếp nhận tại quầy" if user else "Khách gửi trực tuyến",
                      user["id"] if user else None, db.bay_gio()))
        db.ghi_nhat_ky(conn, user["id"] if user else None, f"Tiếp nhận yêu cầu {loai.lower()}", ma, thiet_bi)
        return ma, so_bo


def ds_yeu_cau_dich_vu(user, trang_thai=None, tu_khoa=""):
    pv = pham_vi_chi_nhanh(user)
    sql = """SELECT yc.*, cn.ten AS chi_nhanh, COALESCE(kt.ho_ten, '') AS ky_thuat_vien FROM yeu_cau_dich_vu yc
             LEFT JOIN chi_nhanh cn ON cn.id = yc.chi_nhanh_id LEFT JOIN nguoi_dung kt ON kt.id = yc.ky_thuat_vien_id
             WHERE 1=1"""
    ts = []
    if pv is not None:
        sql += " AND yc.chi_nhanh_id = ?"
        ts.append(pv)
    if trang_thai:
        sql += " AND yc.trang_thai = ?"
        ts.append(trang_thai)
    if tu_khoa:
        sql += " AND (yc.ma LIKE ? OR yc.ho_ten LIKE ? OR yc.dien_thoai LIKE ?)"
        ts += [f"%{tu_khoa}%"] * 3
    with db.ket_noi() as conn:
        return conn.execute(sql + " ORDER BY yc.id DESC", ts).fetchall()


def lich_su_dich_vu(yc_id):
    with db.ket_noi() as conn:
        return conn.execute("""SELECT ls.thoi_gian, ls.trang_thai, ls.ghi_chu, COALESCE(nd.ho_ten, 'Khách hàng') AS nguoi
                               FROM lich_su_dich_vu ls LEFT JOIN nguoi_dung nd ON nd.id = ls.nguoi_dung_id
                               WHERE ls.yeu_cau_id = ? ORDER BY ls.id""", (yc_id,)).fetchall()


def cap_nhat_dich_vu(user, yc_id, trang_thai, ghi_chu="", ket_luan="", chi_phi=""):
    kiem_tra_quyen(user, "cap_nhat_dich_vu")
    if trang_thai not in TT_DICH_VU:
        raise ValueError("Trạng thái không hợp lệ.")
    ket_luan = (ket_luan or "").strip()
    if trang_thai in ("Hoàn thành", "Từ chối bảo hành") and not ket_luan:
        raise ValueError("Vui lòng nhập kết luận kỹ thuật khi hoàn thành hoặc từ chối bảo hành.")
    chi_phi = doc_so(chi_phi, "Chi phí", 0, cho_phep_trong=True)
    with db.ket_noi() as conn:
        yc = conn.execute("SELECT * FROM yeu_cau_dich_vu WHERE id=?", (yc_id,)).fetchone()
        _kiem_tra_pham_vi(user, yc["chi_nhanh_id"])
        conn.execute("""UPDATE yeu_cau_dich_vu SET trang_thai=?, ket_luan=COALESCE(NULLIF(?, ''), ket_luan),
                        chi_phi=COALESCE(?, chi_phi), ky_thuat_vien_id=?, ngay_cap_nhat=? WHERE id=?""",
                     (trang_thai, ket_luan, chi_phi, user["id"], db.bay_gio(), yc_id))
        conn.execute("""INSERT INTO lich_su_dich_vu (yeu_cau_id, trang_thai, ghi_chu, nguoi_dung_id, thoi_gian)
                        VALUES (?, ?, ?, ?, ?)""", (yc_id, trang_thai, (ghi_chu or ket_luan or "").strip(), user["id"],
                                                    db.bay_gio()))
        db.ghi_nhat_ky(conn, user["id"], "Cập nhật bảo hành/sửa chữa", yc["ma"], trang_thai)


# ---------------- Tra cứu cho khách hàng ----------------
def tra_cuu_yeu_cau(ma, dien_thoai):
    ma = (ma or "").strip().upper()
    sdt = re.sub(r"\D", "", dien_thoai or "")
    if not ma or not sdt:
        raise ValueError("Vui lòng nhập mã tra cứu và số điện thoại.")
    with db.ket_noi() as conn:
        if ma.startswith("BH"):
            yc = conn.execute("""SELECT yc.*, cn.ten AS chi_nhanh FROM yeu_cau_dich_vu yc
                                 LEFT JOIN chi_nhanh cn ON cn.id = yc.chi_nhanh_id WHERE yc.ma=? AND yc.dien_thoai=?""",
                              (ma, sdt)).fetchone()
            if yc:
                return {"loai": "dich_vu", "yc": yc, "lich_su": lich_su_dich_vu(yc["id"])}
        elif ma.startswith("DG"):
            yc = conn.execute("""SELECT yc.*, cn.ten AS chi_nhanh FROM yeu_cau_dinh_gia yc
                                 LEFT JOIN chi_nhanh cn ON cn.id = yc.chi_nhanh_id WHERE yc.ma=? AND yc.dien_thoai=?""",
                              (ma, sdt)).fetchone()
            if yc:
                return {"loai": "dinh_gia", "yc": yc}
    raise ValueError("Không tìm thấy yêu cầu khớp với mã và số điện thoại đã nhập.")


# ===========================================================================
# FR-12: PHẢN HỒI KHÁCH HÀNG
# ===========================================================================
def gui_phan_hoi(ho_ten, dien_thoai, chi_nhanh_id, so_sao, noi_dung):
    ho_ten = bat_buoc(ho_ten, "Họ tên")
    if (dien_thoai or "").strip():
        dien_thoai = kiem_tra_sdt(dien_thoai)
    if not chi_nhanh_id:
        raise ValueError("Vui lòng chọn chi nhánh.")
    so_sao = int(so_sao)
    if not 1 <= so_sao <= 5:
        raise ValueError("Số sao phải từ 1 đến 5.")
    noi_dung = bat_buoc(noi_dung, "Nội dung")
    with db.ket_noi() as conn:
        conn.execute("INSERT INTO phan_hoi (ho_ten, dien_thoai, chi_nhanh_id, so_sao, noi_dung, ngay) VALUES (?,?,?,?,?,?)",
                     (ho_ten, dien_thoai, chi_nhanh_id, so_sao, noi_dung, db.hom_nay()))


def ds_phan_hoi(user, trang_thai=None):
    pv = pham_vi_chi_nhanh(user)
    sql = """SELECT ph.*, cn.ten AS chi_nhanh FROM phan_hoi ph LEFT JOIN chi_nhanh cn ON cn.id = ph.chi_nhanh_id
             WHERE 1=1"""
    ts = []
    if pv is not None:
        sql += " AND ph.chi_nhanh_id = ?"
        ts.append(pv)
    if trang_thai:
        sql += " AND ph.trang_thai = ?"
        ts.append(trang_thai)
    with db.ket_noi() as conn:
        return conn.execute(sql + " ORDER BY ph.ngay DESC, ph.id DESC", ts).fetchall()


def xu_ly_phan_hoi(user, ph_id, ghi_chu):
    kiem_tra_quyen(user, "xu_ly_phan_hoi")
    ghi_chu = bat_buoc(ghi_chu, "Ghi chú xử lý")
    with db.ket_noi() as conn:
        ph = conn.execute("SELECT * FROM phan_hoi WHERE id=?", (ph_id,)).fetchone()
        _kiem_tra_pham_vi(user, ph["chi_nhanh_id"])
        conn.execute("UPDATE phan_hoi SET trang_thai='Đã xử lý', ghi_chu_xu_ly=? WHERE id=?", (ghi_chu, ph_id))
        db.ghi_nhat_ky(conn, user["id"], "Xử lý phản hồi", f"Phản hồi #{ph_id}", ghi_chu)


# ===========================================================================
# FR-13 & FR-14: BÁO CÁO KINH DOANH + PHÂN TÍCH AI (US-07)
# ===========================================================================
def bao_cao_kinh_doanh(user, tu_ngay, den_ngay, chi_nhanh_id=None):
    """BR-07 – định nghĩa thống nhất:
       Doanh thu      = tổng tiền các đơn 'Hoàn thành' (sau giảm giá).
       Giá vốn        = Σ số lượng × giá vốn tại thời điểm bán.
       Lợi nhuận gộp  = Doanh thu − Giá vốn."""
    tu, den = chuan_hoa_ngay(tu_ngay, "Từ ngày"), chuan_hoa_ngay(den_ngay, "Đến ngày")
    if den < tu:
        raise ValueError("\"Đến ngày\" phải sau \"Từ ngày\".")
    pv = pham_vi_chi_nhanh(user)
    if pv is not None:
        chi_nhanh_id = pv              # AC-07.4: không hiển thị dữ liệu vượt phạm vi quyền
    loc_cn = " AND d.chi_nhanh_id = ?" if chi_nhanh_id else ""
    ts_cn = [chi_nhanh_id] if chi_nhanh_id else []
    trong_ky = "substr(d.thoi_gian, 1, 10) BETWEEN ? AND ?"
    so_ngay = (datetime.strptime(den, "%Y-%m-%d") - datetime.strptime(tu, "%Y-%m-%d")).days + 1
    tu_truoc = (datetime.strptime(tu, "%Y-%m-%d") - timedelta(days=so_ngay)).strftime("%Y-%m-%d")
    den_truoc = (datetime.strptime(tu, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
    with db.ket_noi() as conn:
        tong = conn.execute(f"""SELECT COUNT(*) AS so_don, COALESCE(SUM(tong_tien), 0) AS dt,
                                COALESCE(SUM(giam_gia), 0) AS giam FROM don_hang d
                                WHERE trang_thai='Hoàn thành' AND {trong_ky}{loc_cn}""", [tu, den] + ts_cn).fetchone()
        gia_von = conn.execute(f"""SELECT COALESCE(SUM(ct.so_luong * ct.gia_von), 0) FROM chi_tiet_don_hang ct
                                   JOIN don_hang d ON d.id = ct.don_hang_id
                                   WHERE d.trang_thai='Hoàn thành' AND {trong_ky}{loc_cn}""",
                               [tu, den] + ts_cn).fetchone()[0]
        so_huy = conn.execute(f"SELECT COUNT(*) FROM don_hang d WHERE trang_thai='Đã hủy' AND {trong_ky}{loc_cn}",
                              [tu, den] + ts_cn).fetchone()[0]
        dt_truoc = conn.execute(f"""SELECT COALESCE(SUM(tong_tien), 0) FROM don_hang d
                                    WHERE trang_thai='Hoàn thành' AND {trong_ky}{loc_cn}""",
                                [tu_truoc, den_truoc] + ts_cn).fetchone()[0]
        theo_cn = [dict(r) for r in conn.execute(
            f"""SELECT cn.ten, COUNT(d.id) AS so_don, COALESCE(SUM(d.tong_tien), 0) AS doanh_thu
                FROM chi_nhanh cn LEFT JOIN don_hang d ON d.chi_nhanh_id = cn.id AND d.trang_thai='Hoàn thành'
                AND {trong_ky} WHERE 1=1 {loc_cn.replace('d.chi_nhanh_id', 'cn.id')}
                GROUP BY cn.id, cn.ten ORDER BY doanh_thu DESC""", [tu, den] + ts_cn)]
        theo_dm = [dict(r) for r in conn.execute(
            f"""SELECT sp.danh_muc, SUM(ct.so_luong) AS so_luong, SUM(ct.so_luong * ct.don_gia) AS doanh_thu
                FROM chi_tiet_don_hang ct JOIN don_hang d ON d.id = ct.don_hang_id
                JOIN san_pham sp ON sp.id = ct.san_pham_id
                WHERE d.trang_thai='Hoàn thành' AND {trong_ky}{loc_cn}
                GROUP BY sp.danh_muc ORDER BY doanh_thu DESC""", [tu, den] + ts_cn)]
        top_sp = [dict(r) for r in conn.execute(
            f"""SELECT sp.ma_sku, sp.ten, SUM(ct.so_luong) AS so_luong, SUM(ct.so_luong * ct.don_gia) AS doanh_thu
                FROM chi_tiet_don_hang ct JOIN don_hang d ON d.id = ct.don_hang_id
                JOIN san_pham sp ON sp.id = ct.san_pham_id
                WHERE d.trang_thai='Hoàn thành' AND {trong_ky}{loc_cn}
                GROUP BY sp.id, sp.ma_sku, sp.ten ORDER BY so_luong DESC LIMIT 10""", [tu, den] + ts_cn)]
        theo_kenh = [dict(r) for r in conn.execute(
            f"""SELECT kenh, COUNT(*) AS so_don, COALESCE(SUM(tong_tien), 0) AS doanh_thu FROM don_hang d
                WHERE trang_thai='Hoàn thành' AND {trong_ky}{loc_cn} GROUP BY kenh ORDER BY doanh_thu DESC""",
            [tu, den] + ts_cn)]
        ph_loc = " AND chi_nhanh_id = ?" if chi_nhanh_id else ""
        ph = conn.execute(f"""SELECT AVG(so_sao) AS tb, SUM(CASE WHEN so_sao <= 2 THEN 1 ELSE 0 END) AS xau
                              FROM phan_hoi WHERE ngay BETWEEN ? AND ?{ph_loc}""", [tu, den] + ts_cn).fetchone()
        cn_ids = [chi_nhanh_id] if chi_nhanh_id else [r["id"] for r in conn.execute("SELECT id FROM chi_nhanh")]
        ngay_dau = conn.execute("SELECT MIN(substr(thoi_gian, 1, 10)) FROM don_hang").fetchone()[0]
    sap_het = sum(1 for cn in cn_ids for r in ai.du_bao_ton_kho(cn) if r["muc"] in ("Hết hàng", "Sắp hết"))
    bc = {
        "tu_ngay": tu, "den_ngay": den, "chi_nhanh_id": chi_nhanh_id,
        "so_don": tong["so_don"], "doanh_thu": tong["dt"], "giam_gia": tong["giam"], "so_huy": so_huy,
        "gia_tri_tb": tong["dt"] // tong["so_don"] if tong["so_don"] else 0,
        "gia_von": gia_von, "loi_nhuan_gop": tong["dt"] - gia_von, "doanh_thu_ky_truoc": dt_truoc,
        "du_du_lieu_ky_truoc": bool(ngay_dau) and ngay_dau <= tu_truoc,
        "theo_ngay": ai._doanh_thu_ngay(chi_nhanh_id, tu, den),
        "theo_chi_nhanh": theo_cn,
        "theo_danh_muc": theo_dm, "top_sp": top_sp, "theo_kenh": theo_kenh,
        "xu_huong": ai.xu_huong_san_pham(chi_nhanh_id),
        "so_mat_hang_sap_het": sap_het,
        "diem_phan_hoi": ph["tb"], "so_phan_hoi_xau": ph["xau"] or 0,
        "du_bao": ai.du_bao_doanh_thu(chi_nhanh_id),
    }
    bc["nhan_xet_ai"] = ai.phan_tich_kinh_doanh(bc)
    return bc


# ===========================================================================
# Trang tổng quan theo vai trò
# ===========================================================================
def tong_quan(user):
    pv = pham_vi_chi_nhanh(user)
    loc = " AND chi_nhanh_id = ?" if pv else ""
    ts = [pv] if pv else []
    hn = db.hom_nay()
    dau_thang = hn[:8] + "01"
    with db.ket_noi() as conn:
        def mot(sql, them=()):
            return conn.execute(sql, list(them) + ts).fetchone()[0]
        kq = {
            "dt_hom_nay": mot(f"SELECT COALESCE(SUM(tong_tien),0) FROM don_hang WHERE trang_thai='Hoàn thành' "
                              f"AND substr(thoi_gian,1,10)=?{loc}", [hn]),
            "don_hom_nay": mot(f"SELECT COUNT(*) FROM don_hang WHERE trang_thai='Hoàn thành' "
                               f"AND substr(thoi_gian,1,10)=?{loc}", [hn]),
            "dt_thang": mot(f"SELECT COALESCE(SUM(tong_tien),0) FROM don_hang WHERE trang_thai='Hoàn thành' "
                            f"AND substr(thoi_gian,1,10)>=?{loc}", [dau_thang]),
            "dg_cho_kiem_tra": mot(f"SELECT COUNT(*) FROM yeu_cau_dinh_gia WHERE trang_thai IN "
                                   f"('Chờ kiểm tra','Chờ nhân viên định giá'){loc}"),
            "dg_cho_duyet": mot(f"SELECT COUNT(*) FROM yeu_cau_dinh_gia WHERE trang_thai='Chờ duyệt giá'{loc}"),
            "dv_dang_xu_ly": mot(f"SELECT COUNT(*) FROM yeu_cau_dich_vu WHERE trang_thai NOT IN "
                                 f"('Hoàn thành','Từ chối bảo hành','Đã trả máy'){loc}"),
            "don_online_cho": conn.execute(
                "SELECT COUNT(*) FROM don_hang WHERE kenh='Online' AND trang_thai='Chờ xác nhận'"
                + (" AND (chi_nhanh_id = ? OR chi_nhanh_id IS NULL)" if pv else ""), ts).fetchone()[0],
            "ph_moi": mot(f"SELECT COUNT(*) FROM phan_hoi WHERE trang_thai='Mới'{loc}"),
            "km_cho_duyet": conn.execute("SELECT COUNT(*) FROM khuyen_mai WHERE trang_thai='Chờ duyệt'").fetchone()[0],
            "so_tai_khoan": conn.execute("SELECT COUNT(*) FROM nguoi_dung WHERE hoat_dong=1").fetchone()[0],
        }
        cn_ids = [pv] if pv else [r["id"] for r in conn.execute("SELECT id FROM chi_nhanh")]
    kq["sap_het"] = sum(1 for cn in cn_ids for r in ai.du_bao_ton_kho(cn) if r["muc"] in ("Hết hàng", "Sắp hết"))
    return kq


# ===========================================================================
# FR-15: NHẬT KÝ HOẠT ĐỘNG
# ===========================================================================
def ds_nhat_ky(user, tu_khoa="", gioi_han=500):
    kiem_tra_quyen(user, "xem_nhat_ky")
    with db.ket_noi() as conn:
        return conn.execute("""SELECT nk.thoi_gian, COALESCE(nd.ho_ten, 'Khách / hệ thống') AS nguoi,
                               COALESCE(nd.vai_tro, '') AS vai_tro, nk.hanh_dong, nk.doi_tuong, nk.chi_tiet
                               FROM nhat_ky nk LEFT JOIN nguoi_dung nd ON nd.id = nk.nguoi_dung_id
                               WHERE nk.hanh_dong LIKE ? OR nk.doi_tuong LIKE ? OR nk.chi_tiet LIKE ?
                                  OR nd.ho_ten LIKE ?
                               ORDER BY nk.id DESC LIMIT ?""", [f"%{tu_khoa}%"] * 4 + [gioi_han]).fetchall()
