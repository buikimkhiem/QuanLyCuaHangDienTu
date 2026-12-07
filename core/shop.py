"""
core/shop.py - Bán hàng online kiểu sàn thương mại điện tử.

Phía khách hàng : đăng ký / đăng nhập, xem sản phẩm (ảnh, đã bán, đánh giá), giỏ hàng, đặt hàng
                  (giao tận nơi hoặc nhận tại cửa hàng), theo dõi / hủy đơn, xác nhận đã nhận, đánh giá sản phẩm.
Phía nhân viên  : xem đơn online, "Xác nhận đã gửi hàng" (chọn chi nhánh xuất hàng, trừ kho, gắn serial),
                  hủy đơn chưa gửi, xác nhận đã thanh toán, danh sách báo nợ.

Vòng đời đơn online (order_status):
  PENDING  "Chờ xác nhận"   khách vừa đặt, CHƯA trừ kho
  SHIPPED  "Đang giao" / "Chờ lấy hàng"   nhân viên bấm "Xác nhận đã gửi hàng": trừ kho + gắn serial
                                          trong CÙNG một transaction
  RECEIVED "Hoàn thành"     khách bấm "Đã nhận được hàng"
  CANCELLED "Đã hủy"        chỉ hủy được khi chưa gửi hàng
Thanh toán (payment_status): UNPAID "Chưa thanh toán" / "Chờ xác nhận chuyển khoản"  →  PAID "Đã thanh toán".
Đơn RECEIVED mà vẫn UNPAID tự động nằm trong "Danh sách báo nợ" (core/thanh_toan.ds_bao_no) cho tới khi
Chủ chuỗi bấm "Xác nhận đã thanh toán".
("Đang chuẩn bị" chỉ còn ở dữ liệu cũ: đã trừ kho nhưng chưa gửi.)
"""
import hmac
import re

from core import db, ai, serial, voucher, tra_gop
from core.auth import bam_mat_khau, kiem_tra_quyen, pham_vi_chi_nhanh
from core.services import kiem_tra_sdt, bat_buoc, kiem_tra_voucher, doc_so, tinh_phi_bao_hiem

TT_ONLINE = ["Chờ xác nhận", "Đang giao", "Chờ lấy hàng", "Hoàn thành", "Đã hủy"]
HINH_THUC_NHAN = ["Giao tận nơi", "Nhận tại cửa hàng"]
MA_TT_DON = {"Chờ xác nhận": "PENDING", "Đang chuẩn bị": "PENDING", "Đang giao": "SHIPPED",
             "Chờ lấy hàng": "SHIPPED", "Hoàn thành": "RECEIVED", "Đã hủy": "CANCELLED"}
MA_TT_TT = {"Chưa thanh toán": "UNPAID", "Chờ xác nhận chuyển khoản": "UNPAID", "Đã thanh toán": "PAID",
            "Cần hoàn tiền": "REFUND", "Không thu": "VOID", "Chờ đối tác duyệt": "UNPAID",
            "Đang trả góp": "INSTALLMENT"}


def gan_ma_trang_thai(d):
    """Thêm order_status / payment_status (mã tiếng Anh theo đặc tả) vào dict đơn hàng."""
    d["order_status"] = MA_TT_DON.get(d["trang_thai"], "")
    d["payment_status"] = MA_TT_TT.get(d["trang_thai_tt"] or "", "UNPAID")
    d["bao_no"] = d["order_status"] == "RECEIVED" and d["payment_status"] == "UNPAID"
    return d
SAP_XEP = {"Liên quan": "sp.danh_muc, sp.id", "Bán chạy": "da_ban DESC", "Mới nhất": "sp.id DESC",
           "Giá thấp → cao": "sp.gia_ban ASC", "Giá cao → thấp": "sp.gia_ban DESC", "Đánh giá cao": "diem_tb DESC"}


# ===========================================================================
# Tài khoản khách hàng
# ===========================================================================
def _kh_cong_khai(r):
    d = dict(r)
    d.pop("mat_khau_hash", None)
    d.pop("muoi", None)
    return d


def dang_ky_khach(ho_ten, dien_thoai, mat_khau, nhap_lai, email="", dia_chi="", so_cccd=""):
    """Đăng ký tài khoản mua online. CCCD không bắt buộc lúc đăng ký nhưng bắt buộc khi mua trả góp tại cửa hàng.
    Khách mới được tặng ngay các voucher Người mới vào ví (khóa "voucher_moi" của kết quả)."""
    ho_ten = bat_buoc(ho_ten, "Họ tên")
    dien_thoai = kiem_tra_sdt(dien_thoai)
    if len(mat_khau or "") < 6:
        raise ValueError("Mật khẩu phải có ít nhất 6 ký tự.")
    if mat_khau != nhap_lai:
        raise ValueError("Mật khẩu nhập lại không khớp.")
    email = (email or "").strip()
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Email không hợp lệ.")
    cccd = tra_gop.chuan_hoa_cccd(so_cccd) if (so_cccd or "").strip() else None
    h, m = bam_mat_khau(mat_khau)
    with db.ket_noi() as conn:
        cu = conn.execute("SELECT * FROM khach_hang WHERE dien_thoai=?", (dien_thoai,)).fetchone()
        if cccd and conn.execute("SELECT 1 FROM khach_hang WHERE so_cccd = ? AND dien_thoai <> ?",
                                 (cccd, dien_thoai)).fetchone():
            raise ValueError("Số CCCD này đã được dùng cho tài khoản khác.")
        if cu and cu["mat_khau_hash"]:
            raise ValueError("Số điện thoại đã có tài khoản. Vui lòng đăng nhập.")
        if cu:   # khách từng mua tại quầy: kích hoạt tài khoản online, giữ lịch sử mua
            conn.execute("UPDATE khach_hang SET ho_ten=?, email=COALESCE(NULLIF(?, ''), email), "
                         "dia_chi=COALESCE(NULLIF(?, ''), dia_chi), mat_khau_hash=?, muoi=? WHERE id=?",
                         (ho_ten, email, dia_chi.strip(), h, m, cu["id"]))
            kh_id = cu["id"]
        else:
            kh_id = conn.execute("INSERT INTO khach_hang (ho_ten, dien_thoai, email, dia_chi, ngay_tao, mat_khau_hash, "
                                 "muoi) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                 (ho_ten, dien_thoai, email, dia_chi.strip(), db.bay_gio(), h, m)).lastrowid
        if cccd:
            conn.execute("UPDATE khach_hang SET so_cccd = ? WHERE id = ?", (cccd, kh_id))
        tang = voucher.tang_voucher_nguoi_moi(conn, kh_id)
        db.ghi_nhat_ky(conn, None, "Khách đăng ký tài khoản", dien_thoai, ho_ten)
        kq = _kh_cong_khai(conn.execute("SELECT * FROM khach_hang WHERE id=?", (kh_id,)).fetchone())
        kq["voucher_moi"] = tang
        return kq


def dang_nhap_khach(dien_thoai, mat_khau):
    sdt = re.sub(r"\D", "", dien_thoai or "")
    with db.ket_noi() as conn:
        r = conn.execute("SELECT * FROM khach_hang WHERE dien_thoai=?", (sdt,)).fetchone()
    if r is None or not r["mat_khau_hash"] or \
            not hmac.compare_digest(bam_mat_khau(mat_khau or "", r["muoi"])[0], r["mat_khau_hash"]):
        raise ValueError("Sai số điện thoại hoặc mật khẩu.")
    return _kh_cong_khai(r)


def cap_nhat_ho_so(kh_id, ho_ten, email, dia_chi):
    ho_ten = bat_buoc(ho_ten, "Họ tên")
    with db.ket_noi() as conn:
        conn.execute("UPDATE khach_hang SET ho_ten=?, email=?, dia_chi=? WHERE id=?",
                     (ho_ten, (email or "").strip(), (dia_chi or "").strip(), kh_id))
        return _kh_cong_khai(conn.execute("SELECT * FROM khach_hang WHERE id=?", (kh_id,)).fetchone())


# ===========================================================================
# Sản phẩm trên cửa hàng
# ===========================================================================
_SQL_SP = """SELECT sp.*,
       (SELECT COALESCE(SUM(so_luong), 0) FROM ton_kho WHERE san_pham_id = sp.id) AS tong_ton,
       (SELECT COALESCE(SUM(ct.so_luong), 0) FROM chi_tiet_don_hang ct JOIN don_hang d ON d.id = ct.don_hang_id
        WHERE ct.san_pham_id = sp.id AND d.trang_thai = 'Hoàn thành') AS da_ban,
       (SELECT COALESCE(AVG(so_sao), 0) FROM danh_gia_sp WHERE san_pham_id = sp.id) AS diem_tb,
       (SELECT COUNT(*) FROM danh_gia_sp WHERE san_pham_id = sp.id) AS so_danh_gia
FROM san_pham sp WHERE sp.dang_ban = 1"""


def ds_san_pham(tu_khoa="", danh_muc=None, sap_xep="Liên quan", gia_min=None, gia_max=None):
    sql, ts = _SQL_SP, []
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
    with db.ket_noi() as conn:
        return [dict(r) for r in conn.execute(f"{sql} ORDER BY {SAP_XEP.get(sap_xep, SAP_XEP['Liên quan'])}", ts)]


def thong_tin_may_cu(conn, sp_id):
    r = conn.execute("""SELECT ma, so_serial, phan_loai, tinh_trang, ghi_chu_tan_trang, cau_hinh, bao_hanh_thang,
                        chi_nhanh_id FROM may_cu WHERE san_pham_id=?""", (sp_id,)).fetchone()
    if r is None:
        return None
    from core import may_cu
    d = dict(r)
    d["phan_loai_mo_ta"] = may_cu.PHAN_LOAI.get(d["phan_loai"] or "", "")
    return d


def ds_dong_may(tu_khoa="", hang=None, nhu_cau=None, sap_xep="Bán chạy", gia_min=None, gia_max=None, may_cu=False):
    """Danh sách theo DÒNG MÁY (mỗi dòng gom các phiên bản cấu hình / màu). Giá hiển thị là phiên bản rẻ nhất
    còn hàng thỏa bộ lọc; đã bán và điểm đánh giá cộng dồn cả dòng.
    may_cu=True: chỉ mục "Laptop cũ" (mỗi máy cũ đã kiểm định là một sản phẩm riêng); mặc định chỉ laptop mới."""
    sql, ts = _SQL_SP, []
    sql += " AND sp.danh_muc = ?" if may_cu else " AND sp.danh_muc <> ?"
    ts.append("Laptop cũ")
    if tu_khoa:
        sql += " AND (sp.ten LIKE ? OR sp.ma_sku LIKE ? OR sp.thong_so LIKE ? OR sp.thuong_hieu LIKE ?)"
        ts += [f"%{tu_khoa.strip()}%"] * 4
    if hang:
        sql += " AND sp.thuong_hieu = ?"
        ts.append(hang)
    if nhu_cau:
        sql += " AND sp.nhu_cau LIKE ?"
        ts.append(f"%{nhu_cau}%")
    if gia_min is not None:
        sql += " AND sp.gia_ban >= ?"
        ts.append(gia_min)
    if gia_max is not None:
        sql += " AND sp.gia_ban <= ?"
        ts.append(gia_max)
    with db.ket_noi() as conn:
        rows = [dict(r) for r in conn.execute(sql + " ORDER BY sp.id", ts)]
    nhom = {}
    for r in rows:
        nhom.setdefault(r["dong_may"] or r["ma_sku"], []).append(r)
    kq = []
    with db.ket_noi() as conn:
        for ma, ds in nhom.items():
            ca_dong = [dict(x) for x in conn.execute(_SQL_SP + " AND sp.dong_may = ?", (ma,))] or ds
            con = [x for x in ds if x["tong_ton"] > 0]
            dd = dict(min(con or ds, key=lambda x: x["gia_ban"]))
            so_dg = sum(x["so_danh_gia"] for x in ca_dong)
            dd.update(ten_hien_thi=dd["ten_dong"] or dd["ten"],
                      so_cau_hinh=len({(x["cpu"], x["ram"], x["ssd"], x["gpu"]) for x in ca_dong}),
                      so_mau=len({x["mau"] for x in ca_dong}), da_ban=sum(x["da_ban"] for x in ca_dong),
                      so_danh_gia=so_dg, diem_tb=sum(x["diem_tb"] * x["so_danh_gia"] for x in ca_dong) / so_dg if so_dg else 0,
                      tong_ton=sum(x["tong_ton"] for x in ca_dong), moi_nhat=max(x["id"] for x in ca_dong))
            if may_cu:
                dd["may_cu"] = thong_tin_may_cu(conn, dd["id"])
            kq.append(dd)
    khoa = {"Bán chạy": lambda x: -x["da_ban"], "Mới nhất": lambda x: -x["moi_nhat"],
            "Giá thấp → cao": lambda x: x["gia_ban"], "Giá cao → thấp": lambda x: -x["gia_ban"],
            "Đánh giá cao": lambda x: -x["diem_tb"], "Liên quan": lambda x: x["id"]}.get(sap_xep, lambda x: -x["da_ban"])
    return sorted(kq, key=lambda x: (x["tong_ton"] == 0, khoa(x)))


def chi_tiet_dong_may(sp_id):
    """Trang sản phẩm: phiên bản đang chọn + mọi phiên bản cùng dòng (cấu hình, màu, giá, tồn từng chi nhánh) +
    đánh giá của cả dòng máy."""
    with db.ket_noi() as conn:
        sp = conn.execute(_SQL_SP + " AND sp.id = ?", (sp_id,)).fetchone()
        if sp is None:
            raise ValueError("Sản phẩm không còn kinh doanh.")
        sp = dict(sp)
        ds = [dict(r) for r in conn.execute(_SQL_SP + " AND sp.dong_may = ? ORDER BY sp.gia_ban, sp.id",
                                            (sp["dong_may"],))] if sp["dong_may"] else [sp]
        ids = [x["id"] for x in ds]
        dau = ",".join("?" * len(ids))
        ton = {}
        for r in conn.execute(f"""SELECT tk.san_pham_id, cn.ten, tk.so_luong FROM ton_kho tk
                                  JOIN chi_nhanh cn ON cn.id = tk.chi_nhanh_id
                                  WHERE tk.san_pham_id IN ({dau}) ORDER BY cn.id""", ids):
            ton.setdefault(r["san_pham_id"], []).append({"ten": r["ten"], "so_luong": r["so_luong"]})
        dg = [dict(r) for r in conn.execute(
            f"""SELECT dg.so_sao, dg.noi_dung, dg.ngay, kh.ho_ten, sp.cpu, sp.ram, sp.ssd, sp.mau
                FROM danh_gia_sp dg LEFT JOIN khach_hang kh ON kh.id = dg.khach_hang_id
                JOIN san_pham sp ON sp.id = dg.san_pham_id
                WHERE dg.san_pham_id IN ({dau}) ORDER BY dg.ngay DESC, dg.id DESC LIMIT 40""", ids)]
        phan_bo = {s: 0 for s in range(1, 6)}
        for r in conn.execute(f"SELECT so_sao, COUNT(*) AS n FROM danh_gia_sp WHERE san_pham_id IN ({dau}) "
                              f"GROUP BY so_sao", ids):
            phan_bo[r["so_sao"]] = r["n"]
    so_dg = sum(phan_bo.values())
    tong = {"da_ban": sum(x["da_ban"] for x in ds), "so_danh_gia": so_dg,
            "diem_tb": sum(k * v for k, v in phan_bo.items()) / so_dg if so_dg else 0}
    with db.ket_noi() as conn:
        mc = thong_tin_may_cu(conn, sp["id"]) if sp["danh_muc"] == "Laptop cũ" else None
    return {"sp": sp, "phien_ban": ds, "ton": ton, "danh_gia": dg, "phan_bo_sao": phan_bo, "tong": tong, "may_cu": mc}


def tro_gia_thu_cu(gia):
    """Mức trợ giá tối đa khi thu cũ đổi mới (hiển thị tham khảo, áp dụng tại cửa hàng sau khi định giá máy cũ)."""
    return int(min(3_000_000, max(500_000, round(gia * 0.07, -5))))


def tra_gop_hang_thang(gia, so_ky=12):
    return -(-gia // so_ky // 1000) * 1000


def chi_tiet_san_pham(sp_id):
    with db.ket_noi() as conn:
        sp = conn.execute(_SQL_SP + " AND sp.id = ?", (sp_id,)).fetchone()
        if sp is None:
            raise ValueError("Sản phẩm không còn kinh doanh.")
        dg = conn.execute("""SELECT dg.so_sao, dg.noi_dung, dg.ngay, kh.ho_ten FROM danh_gia_sp dg
                             LEFT JOIN khach_hang kh ON kh.id = dg.khach_hang_id
                             WHERE dg.san_pham_id = ? ORDER BY dg.ngay DESC, dg.id DESC LIMIT 30""", (sp_id,)).fetchall()
        ton = conn.execute("""SELECT cn.id, cn.ten, COALESCE(tk.so_luong, 0) AS so_luong FROM chi_nhanh cn
                              LEFT JOIN ton_kho tk ON tk.chi_nhanh_id = cn.id AND tk.san_pham_id = ?
                              ORDER BY cn.id""", (sp_id,)).fetchall()
        phan_bo = {s: 0 for s in range(1, 6)}
        for r in conn.execute("SELECT so_sao, COUNT(*) AS n FROM danh_gia_sp WHERE san_pham_id=? GROUP BY so_sao",
                              (sp_id,)):
            phan_bo[r["so_sao"]] = r["n"]
    return {"sp": dict(sp), "danh_gia": [dict(r) for r in dg], "ton": [dict(r) for r in ton], "phan_bo_sao": phan_bo}


def voucher_dang_ap_dung():
    hn = db.hom_nay()
    with db.ket_noi() as conn:
        return conn.execute("""SELECT * FROM khuyen_mai WHERE trang_thai='Đang áp dụng' AND tu_ngay <= ?
                               AND den_ngay >= ? ORDER BY phan_tram_giam DESC""", (hn, hn)).fetchall()


# ===========================================================================
# Giỏ hàng
# ===========================================================================
def _tong_ton(conn, sp_id):
    return conn.execute("SELECT COALESCE(SUM(so_luong), 0) FROM ton_kho WHERE san_pham_id=?", (sp_id,)).fetchone()[0]


def lay_gio(kh_id):
    with db.ket_noi() as conn:
        rows = conn.execute("""SELECT g.san_pham_id AS id, g.so_luong, sp.ten, sp.ma_sku, sp.gia_ban, sp.anh,
                               sp.danh_muc, sp.dang_ban,
                               (SELECT COALESCE(SUM(so_luong), 0) FROM ton_kho WHERE san_pham_id = sp.id) AS tong_ton
                               FROM gio_hang g JOIN san_pham sp ON sp.id = g.san_pham_id
                               WHERE g.khach_hang_id = ? ORDER BY g.thoi_gian DESC""", (kh_id,)).fetchall()
    return [dict(r) for r in rows]


def so_luong_trong_gio(kh_id):
    with db.ket_noi() as conn:
        return conn.execute("SELECT COALESCE(SUM(so_luong), 0) FROM gio_hang WHERE khach_hang_id=?", (kh_id,)).fetchone()[0]


def them_vao_gio(kh_id, sp_id, so_luong=1):
    so_luong = int(so_luong)
    if so_luong <= 0:
        raise ValueError("Số lượng phải lớn hơn 0.")
    with db.ket_noi() as conn:
        sp = conn.execute("SELECT ten, dang_ban FROM san_pham WHERE id=?", (sp_id,)).fetchone()
        if sp is None or not sp["dang_ban"]:
            raise ValueError("Sản phẩm không còn kinh doanh.")
        dang_co = conn.execute("SELECT so_luong FROM gio_hang WHERE khach_hang_id=? AND san_pham_id=?",
                               (kh_id, sp_id)).fetchone()
        moi = so_luong + (dang_co["so_luong"] if dang_co else 0)
        ton = _tong_ton(conn, sp_id)
        if moi > ton:
            raise ValueError(f"Chỉ còn {ton} sản phẩm \"{sp['ten']}\" trong toàn chuỗi.")
        if dang_co:
            conn.execute("UPDATE gio_hang SET so_luong=?, thoi_gian=? WHERE khach_hang_id=? AND san_pham_id=?",
                         (moi, db.bay_gio(), kh_id, sp_id))
        else:
            conn.execute("INSERT INTO gio_hang (khach_hang_id, san_pham_id, so_luong, thoi_gian) VALUES (?, ?, ?, ?)",
                         (kh_id, sp_id, moi, db.bay_gio()))


def doi_so_luong_gio(kh_id, sp_id, so_luong):
    so_luong = int(so_luong)
    with db.ket_noi() as conn:
        if so_luong <= 0:
            conn.execute("DELETE FROM gio_hang WHERE khach_hang_id=? AND san_pham_id=?", (kh_id, sp_id))
            return
        ton = _tong_ton(conn, sp_id)
        if so_luong > ton:
            raise ValueError(f"Chỉ còn {ton} sản phẩm trong toàn chuỗi.")
        conn.execute("UPDATE gio_hang SET so_luong=? WHERE khach_hang_id=? AND san_pham_id=?", (so_luong, kh_id, sp_id))


def xoa_khoi_gio(kh_id, sp_id):
    with db.ket_noi() as conn:
        conn.execute("DELETE FROM gio_hang WHERE khach_hang_id=? AND san_pham_id=?", (kh_id, sp_id))


# ===========================================================================
# Đặt hàng
# ===========================================================================
def tinh_phi_giao(hinh_thuc, gia_tri_sau_giam):
    if hinh_thuc != "Giao tận nơi":
        return 0
    return 0 if gia_tri_sau_giam >= db.MIEN_PHI_GIAO_TU else db.PHI_GIAO


def ap_thu_cu(conn, ma_thu_cu, items, con_phai_tra, dien_thoai=None):
    """Thu cũ đổi mới: trả về (phiếu|None, trợ giá, giá máy cũ trừ vào tiền khách trả)."""
    if not (ma_thu_cu or "").strip():
        return None, 0, 0
    from core import may_cu
    p = may_cu.tinh_thu_cu(conn, ma_thu_cu, items, dien_thoai)
    if p["gia_may_cu"] > con_phai_tra - p["tro_gia"]:
        raise ValueError(f"Giá máy cũ ({ai.tien(p['gia_may_cu'])}) lớn hơn số tiền đơn hàng. Hãy mua thêm sản phẩm "
                         "hoặc nhận tiền mặt cho máy cũ.")
    return p, p["tro_gia"], p["gia_may_cu"]


def tinh_tien(items, hinh_thuc, ma_voucher="", bao_hiem=False, ma_thu_cu="", dien_thoai=None, kh_id=None):
    """items: list (san_pham_id, so_luong). Trả về dict tạm tính / giảm / phí giao / bảo hiểm / thu cũ / tổng thanh toán.
    Có kh_id thì voucher phải nằm trong ví của khách đó."""
    with db.ket_noi() as conn:
        tam_tinh = 0
        for sp_id, sl in items:
            tam_tinh += conn.execute("SELECT gia_ban FROM san_pham WHERE id=?", (sp_id,)).fetchone()[0] * int(sl)
        giam, km = 0, None
        if (ma_voucher or "").strip():
            if kh_id:
                km, giam, _ = voucher.ap_voucher_cua_khach(conn, kh_id, ma_voucher, tam_tinh)
            else:
                km, giam = kiem_tra_voucher(ma_voucher, tam_tinh, conn)
        phi = tinh_phi_giao(hinh_thuc, tam_tinh - giam)
        bh = tinh_phi_bao_hiem(tam_tinh - giam) if bao_hiem else 0
        phieu, tro_gia, tru = ap_thu_cu(conn, ma_thu_cu, items, tam_tinh - giam + phi + bh, dien_thoai)
    return {"tam_tinh": tam_tinh, "giam": giam, "phi": phi, "bao_hiem": bh,
            "tro_gia": tro_gia, "tru_thu_cu": tru, "thu_cu": phieu,
            "tong": tam_tinh - giam - tro_gia + phi + bh - tru,
            "voucher": km["ten"] if km else None, "phi_bao_hiem_neu_chon": tinh_phi_bao_hiem(tam_tinh - giam)}


def dat_hang(kh, items, hinh_thuc, chi_nhanh_nhan_id, nguoi_nhan, sdt_nhan, dia_chi, phuong_thuc, ma_voucher="",
             ghi_chu="", bao_hiem=False, ma_thu_cu="", doi_tac=None):
    """kh: dict khách đã đăng nhập. items: list (san_pham_id, so_luong). Trả về (mã đơn, tổng thanh toán).
    Trả góp tại cửa hàng: kiểm tra CCCD + luật độ tin cậy (core/tra_gop.py) ngay trong giao dịch đặt hàng.
    Trả sau qua đối tác: cần chọn đối tác; đơn ở trạng thái Chờ đối tác duyệt cho tới khi cổng đối tác trả kết quả."""
    if not items:
        raise ValueError("Chưa chọn sản phẩm nào để đặt.")
    if hinh_thuc not in HINH_THUC_NHAN:
        raise ValueError("Chọn hình thức nhận hàng.")
    if phuong_thuc not in db.PHUONG_THUC_ONLINE:
        raise ValueError("Chọn phương thức thanh toán.")
    nguoi_nhan = bat_buoc(nguoi_nhan, "Tên người nhận")
    sdt_nhan = kiem_tra_sdt(sdt_nhan)
    if hinh_thuc == "Giao tận nơi":
        dia_chi = bat_buoc(dia_chi, "Địa chỉ giao hàng")
        if len(dia_chi) < 10:
            raise ValueError("Vui lòng nhập địa chỉ giao hàng đầy đủ (số nhà, đường, quận/huyện, tỉnh/thành).")
        chi_nhanh_nhan_id = None
    elif not chi_nhanh_nhan_id:
        raise ValueError("Chọn chi nhánh nhận hàng.")
    if tra_gop.la_doi_tac(phuong_thuc) and doi_tac not in tra_gop.DOI_TAC:
        raise ValueError("Chọn đối tác trả sau: " + ", ".join(tra_gop.DOI_TAC) + ".")
    with db.ket_noi() as conn:   # NFR-06: một giao dịch
        dong = []
        for sp_id, sl in items:
            sl = int(sl)
            sp = conn.execute("SELECT id, ten, gia_ban, gia_von, dang_ban FROM san_pham WHERE id=?", (sp_id,)).fetchone()
            if sp is None or not sp["dang_ban"]:
                raise ValueError("Có sản phẩm đã ngừng kinh doanh, vui lòng xóa khỏi giỏ.")
            if hinh_thuc == "Nhận tại cửa hàng":
                ton = conn.execute("SELECT COALESCE(so_luong, 0) FROM ton_kho WHERE chi_nhanh_id=? AND san_pham_id=?",
                                   (chi_nhanh_nhan_id, sp_id)).fetchone()
                ton = ton[0] if ton else 0
                if sl > ton:
                    raise ValueError(f"Chi nhánh đã chọn chỉ còn {ton} \"{sp['ten']}\". Hãy chọn chi nhánh khác "
                                     f"hoặc giao tận nơi.")
            elif sl > _tong_ton(conn, sp_id):
                raise ValueError(f"\"{sp['ten']}\" không đủ hàng trong toàn chuỗi.")
            dong.append((sp, sl))
        tam_tinh = sum(sp["gia_ban"] * sl for sp, sl in dong)
        km_id, giam, vk_id = None, 0, None
        if (ma_voucher or "").strip():          # voucher phải nằm trong ví của khách, chưa dùng
            km, giam, vk_id = voucher.ap_voucher_cua_khach(conn, kh["id"], ma_voucher, tam_tinh)
            km_id = km["id"]
        phi = tinh_phi_giao(hinh_thuc, tam_tinh - giam)
        phi_bh = tinh_phi_bao_hiem(tam_tinh - giam) if bao_hiem else 0
        phieu, tro_gia, tru = ap_thu_cu(conn, ma_thu_cu, [(sp["id"], sl) for sp, sl in dong],
                                        tam_tinh - giam + phi + phi_bh, kh["dien_thoai"])
        giam += tro_gia
        phai_tra = tam_tinh - giam + phi + phi_bh - tru
        if (tra_gop.la_tra_gop(phuong_thuc) or tra_gop.la_doi_tac(phuong_thuc)) and phai_tra <= 0:
            raise ValueError("Đơn không còn số tiền phải trả, không cần trả góp.")
        if tra_gop.la_tra_gop(phuong_thuc):
            xd = tra_gop.xet_duyet(conn, kh["id"], phai_tra)
            if not xd["duoc"]:
                raise ValueError("Chưa đủ điều kiện trả góp tại cửa hàng:\n• " + "\n• ".join(xd["ly_do"]))
        if tra_gop.la_doi_tac(phuong_thuc):
            tt_tt = tra_gop.TT_CHO_DOI_TAC
        else:
            tt_tt = "Chưa thanh toán" if phai_tra > 0 else "Đã thanh toán"
        cur = conn.execute(
            """INSERT INTO don_hang (chi_nhanh_id, khach_hang_id, thoi_gian, tam_tinh, giam_gia, tong_tien, khuyen_mai_id,
               phuong_thuc_tt, trang_thai, kenh, hinh_thuc_nhan, nguoi_nhan, sdt_nhan, dia_chi_nhan, phi_van_chuyen,
               ghi_chu, da_tru_kho, thoi_gian_cap_nhat, trang_thai_tt, phi_bao_hiem, ma_thu_cu, tru_thu_cu, tro_gia_thu_cu)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Chờ xác nhận', 'Online', ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?)""",
            (chi_nhanh_nhan_id, kh["id"], db.bay_gio(), tam_tinh, giam, tam_tinh - giam, km_id, phuong_thuc, hinh_thuc,
             nguoi_nhan, sdt_nhan, dia_chi if hinh_thuc == "Giao tận nơi" else None, phi, (ghi_chu or "").strip(),
             db.bay_gio(), tt_tt, phi_bh,
             phieu["ma"] if phieu else None, tru, tro_gia))
        don_id = cur.lastrowid
        ma = db.tao_ma(conn, "don_hang", "DH", don_id, 6)
        if phieu:
            from core import may_cu
            may_cu.gan_phieu(conn, phieu["yc_id"], don_id)
        if vk_id:
            voucher.danh_dau_da_dung(conn, vk_id, don_id)
        tra_gop.tao_hop_dong(conn, don_id, kh["id"], phai_tra, phuong_thuc, doi_tac)
        for sp, sl in dong:
            conn.execute("INSERT INTO chi_tiet_don_hang VALUES (?, ?, ?, ?, ?)",
                         (don_id, sp["id"], sl, sp["gia_ban"], sp["gia_von"]))
            conn.execute("DELETE FROM gio_hang WHERE khach_hang_id=? AND san_pham_id=?", (kh["id"], sp["id"]))
        conn.execute("INSERT INTO lich_su_don (don_hang_id, trang_thai, ghi_chu, thoi_gian) VALUES (?, ?, ?, ?)",
                     (don_id, "Chờ xác nhận", "Khách đặt hàng online", db.bay_gio()))
        db.ghi_nhat_ky(conn, None, "Khách đặt hàng online", ma, f"{kh['ho_ten']} – {ai.tien(phai_tra)}"
                       + (" (có bảo hiểm)" if phi_bh else "") + (f"; {phieu['mo_ta']}" if phieu else ""))
        return ma, phai_tra


def _chi_tiet(conn, don_id):
    sr = serial.serial_cua_don(conn, don_id)
    return [{**dict(r), "serial": sr.get(r["san_pham_id"], [])} for r in conn.execute(
        """SELECT ct.san_pham_id, ct.so_luong, ct.don_gia, sp.ten, sp.ma_sku, sp.anh, sp.bao_hanh_thang
           FROM chi_tiet_don_hang ct JOIN san_pham sp ON sp.id = ct.san_pham_id WHERE ct.don_hang_id = ?""", (don_id,))]


def don_mua(kh_id, trang_thai=None):
    sql = """SELECT d.*, cn.ten AS chi_nhanh FROM don_hang d LEFT JOIN chi_nhanh cn ON cn.id = d.chi_nhanh_id
             WHERE d.khach_hang_id = ?"""
    ts = [kh_id]
    if trang_thai == "Đang giao":   # gộp "Đang giao" và "Chờ lấy hàng" trong tab của khách
        sql += " AND d.trang_thai IN ('Đang giao', 'Chờ lấy hàng')"
    elif trang_thai:
        sql += " AND d.trang_thai = ?"
        ts.append(trang_thai)
    with db.ket_noi() as conn:
        ds = []
        for d in conn.execute(sql + " ORDER BY d.thoi_gian DESC, d.id DESC LIMIT 100", ts).fetchall():
            d = dict(d)
            d["items"] = _chi_tiet(conn, d["id"])
            da_dg = {r[0] for r in conn.execute("SELECT san_pham_id FROM danh_gia_sp WHERE don_hang_id=?", (d["id"],))}
            for it in d["items"]:
                it["da_danh_gia"] = it["san_pham_id"] in da_dg
            d["lich_su"] = [dict(r) for r in conn.execute(
                "SELECT trang_thai, ghi_chu, thoi_gian FROM lich_su_don WHERE don_hang_id=? ORDER BY id", (d["id"],))]
            d["tra_gop"] = tra_gop.hop_dong_cua_don(conn, d["id"])
            ds.append(gan_ma_trang_thai(d))
        return ds


def _don_cua_khach(conn, kh_id, don_id):
    d = conn.execute("SELECT * FROM don_hang WHERE id=? AND khach_hang_id=?", (don_id, kh_id)).fetchone()
    if d is None:
        raise ValueError("Không tìm thấy đơn hàng.")
    return d


def _doi_trang_thai(conn, d, trang_thai, ghi_chu="", nguoi_dung_id=None):
    conn.execute("UPDATE don_hang SET trang_thai=?, thoi_gian_cap_nhat=? WHERE id=?", (trang_thai, db.bay_gio(), d["id"]))
    tt = d["trang_thai_tt"]
    pt = d["phuong_thuc_tt"] or ""
    if trang_thai == "Hoàn thành" and tt != "Đã thanh toán" and "Chuyển khoản" not in pt \
            and not tra_gop.la_tra_gop(pt) and not tra_gop.la_doi_tac(pt):
        # COD: shipper / cửa hàng thu tiền mặt lúc giao; đơn trả góp thẻ (dữ liệu cũ): ngân hàng thanh toán.
        # Chuyển khoản QR thì KHÔNG tự đánh dấu: chưa xác nhận tiền về → đơn vào Danh sách báo nợ.
        # Trả góp tại cửa hàng: thanh toán theo từng kỳ; trả sau đối tác: đã thanh toán khi đối tác duyệt.
        conn.execute("UPDATE don_hang SET trang_thai_tt='Đã thanh toán' WHERE id=?", (d["id"],))
    elif trang_thai == "Đã hủy":
        from core import may_cu
        may_cu.giai_phong_phieu(conn, d["id"])          # phiếu thu cũ đổi mới dùng lại được
        voucher.hoan_voucher(conn, d["id"])             # voucher quay lại ví khách
        tra_gop.huy_hop_dong(conn, d["id"])
        conn.execute("UPDATE don_hang SET trang_thai_tt=? WHERE id=?",
                     ("Cần hoàn tiền" if tt in ("Đã thanh toán", "Chờ xác nhận chuyển khoản", "Đang trả góp")
                      else "Không thu", d["id"]))
    conn.execute("INSERT INTO lich_su_don (don_hang_id, trang_thai, ghi_chu, nguoi_dung_id, thoi_gian) VALUES (?,?,?,?,?)",
                 (d["id"], trang_thai, ghi_chu, nguoi_dung_id, db.bay_gio()))


def _hoan_kho(conn, d, nguoi_dung_id):
    if not d["da_tru_kho"] or not d["chi_nhanh_id"]:
        return
    for ct in conn.execute("SELECT san_pham_id, so_luong FROM chi_tiet_don_hang WHERE don_hang_id=?", (d["id"],)):
        conn.execute("UPDATE ton_kho SET so_luong = so_luong + ? WHERE chi_nhanh_id=? AND san_pham_id=?",
                     (ct["so_luong"], d["chi_nhanh_id"], ct["san_pham_id"]))
        conn.execute("""INSERT INTO giao_dich_kho (loai, chi_nhanh_id, san_pham_id, so_luong, ly_do, nguoi_dung_id,
                        thoi_gian) VALUES ('Hủy đơn - hoàn kho', ?, ?, ?, ?, ?, ?)""",
                     (d["chi_nhanh_id"], ct["san_pham_id"], ct["so_luong"], f"Hủy {d['ma']}", nguoi_dung_id, db.bay_gio()))
    conn.execute("UPDATE don_hang SET da_tru_kho=0 WHERE id=?", (d["id"],))
    serial.hoan_serial(conn, d["id"])             # các máy của đơn quay lại kho


def khach_huy_don(kh_id, don_id, ly_do):
    ly_do = bat_buoc(ly_do, "Lý do hủy")
    with db.ket_noi() as conn:
        d = _don_cua_khach(conn, kh_id, don_id)
        if d["trang_thai"] != "Chờ xác nhận":
            raise ValueError("Chỉ hủy được đơn đang chờ xác nhận. Đơn đã xác nhận vui lòng liên hệ cửa hàng.")
        conn.execute("UPDATE don_hang SET ly_do_huy=? WHERE id=?", (f"Khách hủy: {ly_do}", don_id))
        _doi_trang_thai(conn, d, "Đã hủy", f"Khách hủy: {ly_do}")
        db.ghi_nhat_ky(conn, None, "Khách hủy đơn online", d["ma"], ly_do)


def khach_da_nhan(kh_id, don_id):
    with db.ket_noi() as conn:
        d = _don_cua_khach(conn, kh_id, don_id)
        if d["trang_thai"] not in ("Đang giao", "Chờ lấy hàng"):
            raise ValueError("Đơn hàng chưa được giao.")
        _doi_trang_thai(conn, d, "Hoàn thành", "Khách xác nhận đã nhận hàng")
        db.ghi_nhat_ky(conn, None, "Khách xác nhận nhận hàng", d["ma"])


def danh_gia_san_pham(kh_id, don_id, sp_id, so_sao, noi_dung):
    so_sao = int(so_sao)
    if not 1 <= so_sao <= 5:
        raise ValueError("Chọn số sao từ 1 đến 5.")
    with db.ket_noi() as conn:
        d = _don_cua_khach(conn, kh_id, don_id)
        if d["trang_thai"] != "Hoàn thành":
            raise ValueError("Chỉ đánh giá được sau khi đã nhận hàng.")
        if not conn.execute("SELECT 1 FROM chi_tiet_don_hang WHERE don_hang_id=? AND san_pham_id=?",
                            (don_id, sp_id)).fetchone():
            raise ValueError("Sản phẩm không thuộc đơn hàng này.")
        if conn.execute("SELECT 1 FROM danh_gia_sp WHERE don_hang_id=? AND san_pham_id=?", (don_id, sp_id)).fetchone():
            raise ValueError("Bạn đã đánh giá sản phẩm này rồi.")
        conn.execute("INSERT INTO danh_gia_sp (san_pham_id, khach_hang_id, don_hang_id, so_sao, noi_dung, ngay) "
                     "VALUES (?, ?, ?, ?, ?, ?)", (sp_id, kh_id, don_id, so_sao, (noi_dung or "").strip(), db.hom_nay()))


def mua_lai(kh_id, don_id):
    """Thêm lại các sản phẩm của đơn cũ vào giỏ (bỏ qua sản phẩm hết hàng). Trả về số sản phẩm đã thêm."""
    with db.ket_noi() as conn:
        _don_cua_khach(conn, kh_id, don_id)
        items = _chi_tiet(conn, don_id)
    them = 0
    for it in items:
        try:
            them_vao_gio(kh_id, it["san_pham_id"], it["so_luong"])
            them += 1
        except ValueError:
            pass
    return them


# ===========================================================================
# Phía nhân viên: xử lý đơn online
# ===========================================================================
def ds_don_online(user, trang_thai=None, tu_khoa=""):
    kiem_tra_quyen(user, "xu_ly_don_online")
    pv = pham_vi_chi_nhanh(user)
    sql = """SELECT d.*, cn.ten AS chi_nhanh, kh.ho_ten AS khach_hang FROM don_hang d
             LEFT JOIN chi_nhanh cn ON cn.id = d.chi_nhanh_id LEFT JOIN khach_hang kh ON kh.id = d.khach_hang_id
             WHERE d.kenh = 'Online'"""
    ts = []
    if pv is not None:   # đơn của chi nhánh mình + đơn giao tận nơi chưa có chi nhánh nhận xử lý
        sql += " AND (d.chi_nhanh_id = ? OR d.chi_nhanh_id IS NULL)"
        ts.append(pv)
    if trang_thai:
        sql += " AND d.trang_thai = ?"
        ts.append(trang_thai)
    if tu_khoa:
        sql += " AND (d.ma LIKE ? OR d.nguoi_nhan LIKE ? OR d.sdt_nhan LIKE ?)"
        ts += [f"%{tu_khoa.strip()}%"] * 3
    with db.ket_noi() as conn:
        ds = []
        for d in conn.execute(sql + " ORDER BY CASE d.trang_thai WHEN 'Chờ xác nhận' THEN 0 WHEN 'Đang chuẩn bị' THEN 1 "
                                    "ELSE 2 END, d.thoi_gian DESC, d.id DESC LIMIT 500", ts).fetchall():
            d = dict(d)
            d["items"] = _chi_tiet(conn, d["id"])
            d["thanh_toan"] = db.phai_tra(d)
            d["tra_gop"] = tra_gop.hop_dong_cua_don(conn, d["id"])
            ds.append(gan_ma_trang_thai(d))
        return ds


def goi_y_chi_nhanh(don_id):
    """Xếp hạng chi nhánh theo khả năng đáp ứng đủ hàng cho đơn (đủ toàn bộ trước, rồi tồn dư nhiều hơn)."""
    with db.ket_noi() as conn:
        items = _chi_tiet(conn, don_id)
        kq = []
        for cn in conn.execute("SELECT id, ten FROM chi_nhanh"):
            du, du_thua = True, 0
            for it in items:
                ton = conn.execute("SELECT so_luong FROM ton_kho WHERE chi_nhanh_id=? AND san_pham_id=?",
                                   (cn["id"], it["san_pham_id"])).fetchone()
                ton = ton[0] if ton else 0
                du = du and ton >= it["so_luong"]
                du_thua += ton - it["so_luong"]
            kq.append({"id": cn["id"], "ten": cn["ten"], "du_hang": du, "du_thua": du_thua})
    return sorted(kq, key=lambda x: (not x["du_hang"], -x["du_thua"]))


def xac_nhan_gui_hang(user, don_id, chi_nhanh_id=None):
    """PENDING → SHIPPED. Chốt chi nhánh xuất hàng, TRỪ KHO và gắn serial trong cùng một transaction
    (lỗi ở bất kỳ sản phẩm nào thì không ghi gì cả, kho không bị lệch). Trả về trạng thái mới."""
    kiem_tra_quyen(user, "xu_ly_don_online")
    pv = pham_vi_chi_nhanh(user)
    with db.ket_noi() as conn:
        d = conn.execute("SELECT * FROM don_hang WHERE id=? AND kenh='Online'", (don_id,)).fetchone()
        if d is None or d["trang_thai"] not in ("Chờ xác nhận", "Đang chuẩn bị"):
            raise ValueError("Chỉ gửi hàng được cho đơn chưa gửi (Chờ xác nhận).")
        if tra_gop.la_tra_gop(d["phuong_thuc_tt"]) and d["trang_thai_tt"] not in ("Đang trả góp", "Đã thanh toán"):
            raise ValueError("Đơn trả góp: chỉ gửi hàng sau khi đã xác nhận khoản trả trước 40%.")
        if tra_gop.la_doi_tac(d["phuong_thuc_tt"]) and d["trang_thai_tt"] != "Đã thanh toán":
            raise ValueError("Đơn trả sau: chỉ gửi hàng sau khi đối tác tài chính đã duyệt.")
        cn = d["chi_nhanh_id"] or chi_nhanh_id or pv
        if not cn:
            raise ValueError("Chọn chi nhánh xuất hàng.")
        if pv is not None and int(cn) != int(pv):
            raise PermissionError("Bạn chỉ gửi hàng được cho đơn do chi nhánh mình xuất hàng.")
        if not d["da_tru_kho"]:
            for it in _chi_tiet(conn, don_id):
                r = conn.execute("""UPDATE ton_kho SET so_luong = so_luong - ? WHERE chi_nhanh_id=? AND san_pham_id=?
                                    AND so_luong >= ?""", (it["so_luong"], cn, it["san_pham_id"], it["so_luong"]))
                if r.rowcount == 0:
                    raise ValueError(f"Chi nhánh không đủ hàng: {it['ten']}. Hãy chọn chi nhánh khác.")
                conn.execute("""INSERT INTO giao_dich_kho (loai, chi_nhanh_id, san_pham_id, so_luong, ly_do, nguoi_dung_id,
                                thoi_gian) VALUES ('Bán hàng online', ?, ?, ?, ?, ?, ?)""",
                             (cn, it["san_pham_id"], -it["so_luong"], f"Gửi hàng đơn {d['ma']}", user["id"], db.bay_gio()))
                serial.ban_serial(conn, it["san_pham_id"], cn, it["so_luong"], don_id)   # gắn serial máy giao đi
        conn.execute("UPDATE don_hang SET chi_nhanh_id=?, nhan_vien_id=?, da_tru_kho=1 WHERE id=?", (cn, user["id"], don_id))
        ten_cn = conn.execute("SELECT ten FROM chi_nhanh WHERE id=?", (cn,)).fetchone()[0]
        tiep = "Đang giao" if d["hinh_thuc_nhan"] == "Giao tận nơi" else "Chờ lấy hàng"
        _doi_trang_thai(conn, d, tiep, f"{ten_cn} đã gửi hàng cho đơn vị vận chuyển" if tiep == "Đang giao"
                        else f"Hàng đã sẵn sàng tại {ten_cn}, chờ khách đến lấy", user["id"])
        db.ghi_nhat_ky(conn, user["id"], "Xác nhận đã gửi hàng", d["ma"], f"{ten_cn} – đã trừ kho")
        return tiep


xac_nhan_don = xac_nhan_gui_hang     # tên cũ, giữ để tương thích


def chuyen_trang_thai(user, don_id):
    """SHIPPED → RECEIVED do nhân viên bấm thay khách (vd. khách lấy hàng tại quầy nhưng không mở app)."""
    kiem_tra_quyen(user, "xu_ly_don_online")
    with db.ket_noi() as conn:
        d = conn.execute("SELECT * FROM don_hang WHERE id=? AND kenh='Online'", (don_id,)).fetchone()
        if d["chi_nhanh_id"] and pham_vi_chi_nhanh(user) not in (None, d["chi_nhanh_id"]):
            raise PermissionError("Đơn này do chi nhánh khác xử lý.")
        if d["trang_thai"] in ("Chờ xác nhận", "Đang chuẩn bị"):
            raise ValueError("Đơn chưa gửi hàng. Bấm \"Xác nhận đã gửi hàng\" trước.")
        if d["trang_thai"] not in ("Đang giao", "Chờ lấy hàng"):
            raise ValueError(f"Đơn đang ở trạng thái \"{d['trang_thai']}\", không có bước tiếp theo.")
        _doi_trang_thai(conn, d, "Hoàn thành", "Nhân viên xác nhận khách đã nhận hàng", user["id"])
        db.ghi_nhat_ky(conn, user["id"], "Đơn online → Hoàn thành (thay khách)", d["ma"])
        return "Hoàn thành"


def nhan_vien_huy_don(user, don_id, ly_do):
    kiem_tra_quyen(user, "xu_ly_don_online")
    ly_do = bat_buoc(ly_do, "Lý do hủy")
    with db.ket_noi() as conn:
        d = conn.execute("SELECT * FROM don_hang WHERE id=? AND kenh='Online'", (don_id,)).fetchone()
        if d["trang_thai"] not in ("Chờ xác nhận", "Đang chuẩn bị"):
            raise ValueError("Chỉ hủy được đơn chưa gửi hàng (Chờ xác nhận).")
        if d["chi_nhanh_id"] and pham_vi_chi_nhanh(user) not in (None, d["chi_nhanh_id"]):
            raise PermissionError("Đơn này do chi nhánh khác xử lý.")
        _hoan_kho(conn, d, user["id"])
        conn.execute("UPDATE don_hang SET ly_do_huy=? WHERE id=?", (f"Cửa hàng hủy: {ly_do}", don_id))
        _doi_trang_thai(conn, d, "Đã hủy", f"Cửa hàng hủy: {ly_do}", user["id"])
        db.ghi_nhat_ky(conn, user["id"], "Hủy đơn online", d["ma"], ly_do)
