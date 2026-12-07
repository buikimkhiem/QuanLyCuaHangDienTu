"""
core/serial.py - Số serial riêng cho TỪNG chiếc máy, để đối chiếu khi bảo hành / sửa chữa.

Vòng đời một serial:
  Nhập kho → "Trong kho" (thuộc 1 chi nhánh) → bán tại quầy / xác nhận đơn online → "Đã bán" (gắn với đơn hàng,
  ngày bán) → khi bảo hành tra serial ra đúng máy, đúng đơn, đúng ngày hết hạn bảo hành.
  Chuyển kho: serial đổi chi nhánh. Xuất hủy / điều chỉnh giảm: "Đã xuất". Hủy đơn: serial trở lại "Trong kho".

Số lượng tồn trong bảng ton_kho luôn bằng số serial "Trong kho" của chi nhánh đó. Khi bán, hệ thống tự lấy máy
nhập trước xuất trước (FIFO).
"""
import random
import string
from datetime import datetime, timedelta

from core import db

TRONG_KHO, DA_BAN, DA_XUAT = "Trong kho", "Đã bán", "Đã xuất"
TIEN_TO_HANG = {"Apple": "AP", "Dell": "DL", "HP": "HP", "Lenovo": "LN", "ASUS": "AS", "Acer": "AC", "MSI": "MS"}
_KY_TU = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"   # bỏ O, I, 0, 1 dễ nhầm


def _sinh_ma(conn, hang):
    tien_to = "SN" + TIEN_TO_HANG.get(hang or "", "XX")
    while True:
        ma = tien_to + "".join(random.choices(_KY_TU, k=8))
        if not conn.execute("SELECT 1 FROM may_serial WHERE so_serial=?", (ma,)).fetchone():
            return ma


def tao_serial(conn, san_pham_id, chi_nhanh_id, so_luong, thoi_gian=None):
    """Nhập kho: sinh serial mới cho từng máy. Trả về danh sách serial."""
    hang = conn.execute("SELECT thuong_hieu FROM san_pham WHERE id=?", (san_pham_id,)).fetchone()
    kq = []
    for _ in range(int(so_luong)):
        ma = _sinh_ma(conn, hang[0] if hang else None)
        conn.execute("""INSERT INTO may_serial (so_serial, san_pham_id, chi_nhanh_id, trang_thai, ngay_nhap)
                        VALUES (?, ?, ?, ?, ?)""", (ma, san_pham_id, chi_nhanh_id, TRONG_KHO, thoi_gian or db.bay_gio()))
        kq.append(ma)
    return kq


def _lay_trong_kho(conn, san_pham_id, chi_nhanh_id, so_luong):
    rows = conn.execute("""SELECT id, so_serial FROM may_serial WHERE san_pham_id=? AND chi_nhanh_id=? AND trang_thai=?
                           ORDER BY ngay_nhap, id LIMIT ?""", (san_pham_id, chi_nhanh_id, TRONG_KHO, int(so_luong))).fetchall()
    if len(rows) < int(so_luong):
        raise ValueError("Không đủ máy (số serial) trong kho chi nhánh.")
    return rows


def ban_serial(conn, san_pham_id, chi_nhanh_id, so_luong, don_hang_id, thoi_gian=None):
    """Gắn serial cho đơn hàng (máy nhập trước bán trước). Trả về danh sách serial."""
    rows = _lay_trong_kho(conn, san_pham_id, chi_nhanh_id, so_luong)
    tg = thoi_gian or db.bay_gio()
    for r in rows:
        conn.execute("UPDATE may_serial SET trang_thai=?, don_hang_id=?, ngay_ban=? WHERE id=?",
                     (DA_BAN, don_hang_id, tg, r["id"]))
    ds = [r["so_serial"] for r in rows]
    if any(x.startswith("SC") for x in ds):          # máy cũ (kho máy cũ) → chuyển "Đã bán", gỡ khỏi cửa hàng
        from core import may_cu
        may_cu.dong_bo_khi_ban(conn, ds, don_hang_id, tg)
    return ds


def xuat_serial(conn, san_pham_id, chi_nhanh_id, so_luong, ly_do=""):
    rows = _lay_trong_kho(conn, san_pham_id, chi_nhanh_id, so_luong)
    for r in rows:
        conn.execute("UPDATE may_serial SET trang_thai=?, ghi_chu=? WHERE id=?", (DA_XUAT, ly_do, r["id"]))
    return [r["so_serial"] for r in rows]


def chuyen_serial(conn, san_pham_id, cn_tu, cn_den, so_luong):
    rows = _lay_trong_kho(conn, san_pham_id, cn_tu, so_luong)
    for r in rows:
        conn.execute("UPDATE may_serial SET chi_nhanh_id=? WHERE id=?", (cn_den, r["id"]))
    return [r["so_serial"] for r in rows]


def hoan_serial(conn, don_hang_id):
    """Hủy đơn: các máy của đơn quay lại kho."""
    ds = [r[0] for r in conn.execute("SELECT so_serial FROM may_serial WHERE don_hang_id=?", (don_hang_id,)).fetchall()]
    if any(x.startswith("SC") for x in ds):
        from core import may_cu
        may_cu.dong_bo_khi_hoan(conn, ds)
    conn.execute("UPDATE may_serial SET trang_thai=?, don_hang_id=NULL, ngay_ban=NULL WHERE don_hang_id=?",
                 (TRONG_KHO, don_hang_id))


def serial_cua_don(conn, don_hang_id):
    kq = {}
    for r in conn.execute("SELECT san_pham_id, so_serial FROM may_serial WHERE don_hang_id=? ORDER BY id",
                          (don_hang_id,)):
        kq.setdefault(r["san_pham_id"], []).append(r["so_serial"])
    return kq


def bo_sung_serial(conn):
    """Đảm bảo mỗi máy đều có serial: dùng khi tạo dữ liệu mẫu và khi nâng cấp CSDL bản cũ (chưa có serial).
    - Mỗi dòng tồn kho: số serial 'Trong kho' = số lượng tồn.
    - Mỗi đơn đã trừ kho (chưa hủy): số serial 'Đã bán' = số lượng trong đơn."""
    rng = random.Random(7)
    for r in conn.execute("""SELECT d.id, d.chi_nhanh_id, d.thoi_gian, ct.san_pham_id, ct.so_luong
                             FROM don_hang d JOIN chi_tiet_don_hang ct ON ct.don_hang_id = d.id
                             WHERE d.da_tru_kho = 1 AND d.chi_nhanh_id IS NOT NULL AND d.trang_thai != 'Đã hủy'""").fetchall():
        co = conn.execute("SELECT COUNT(*) FROM may_serial WHERE don_hang_id=? AND san_pham_id=?",
                          (r["id"], r["san_pham_id"])).fetchone()[0]
        if co < r["so_luong"]:
            nhap = (datetime.strptime(r["thoi_gian"][:19], "%Y-%m-%d %H:%M:%S") - timedelta(days=rng.randint(5, 40)))
            for ma in tao_serial(conn, r["san_pham_id"], r["chi_nhanh_id"], r["so_luong"] - co,
                                 nhap.strftime("%Y-%m-%d %H:%M:%S")):
                conn.execute("UPDATE may_serial SET trang_thai=?, don_hang_id=?, ngay_ban=? WHERE so_serial=?",
                             (DA_BAN, r["id"], r["thoi_gian"], ma))
    for r in conn.execute("SELECT chi_nhanh_id, san_pham_id, so_luong FROM ton_kho").fetchall():
        co = conn.execute("SELECT COUNT(*) FROM may_serial WHERE chi_nhanh_id=? AND san_pham_id=? AND trang_thai=?",
                          (r["chi_nhanh_id"], r["san_pham_id"], TRONG_KHO)).fetchone()[0]
        if co < r["so_luong"]:
            nhap = datetime.now() - timedelta(days=rng.randint(1, 30))
            tao_serial(conn, r["san_pham_id"], r["chi_nhanh_id"], r["so_luong"] - co, nhap.strftime("%Y-%m-%d %H:%M:%S"))


# ---------------------------------------------------------------- tra cứu
def tra_cuu(so_serial):
    """Thông tin đầy đủ của 1 serial (dùng cho nhân viên). None nếu không có trong hệ thống."""
    ma = "".join((so_serial or "").split()).upper()
    with db.ket_noi() as conn:
        r = conn.execute("""SELECT ms.*, sp.ten, sp.ma_sku, sp.bao_hanh_thang, cn.ten AS chi_nhanh,
                            d.ma AS ma_don, d.kenh, kh.ho_ten AS khach_hang, kh.dien_thoai AS sdt_khach,
                            d.sdt_nhan
                            FROM may_serial ms JOIN san_pham sp ON sp.id = ms.san_pham_id
                            LEFT JOIN chi_nhanh cn ON cn.id = ms.chi_nhanh_id
                            LEFT JOIN don_hang d ON d.id = ms.don_hang_id
                            LEFT JOIN khach_hang kh ON kh.id = d.khach_hang_id
                            WHERE ms.so_serial = ?""", (ma,)).fetchone()
    if r is None:
        return None
    kq = dict(r)
    kq["han_bao_hanh"] = None
    kq["con_bao_hanh"] = None
    if kq["ngay_ban"]:
        het = datetime.strptime(kq["ngay_ban"][:10], "%Y-%m-%d") + timedelta(days=round(kq["bao_hanh_thang"] * 30.44))
        kq["han_bao_hanh"] = het.strftime("%Y-%m-%d")
        kq["con_bao_hanh"] = het.date() >= datetime.now().date()
    return kq


def mo_ta(info, day_du=True):
    """Đoạn văn mô tả serial. day_du=False: bản cho khách (không lộ tên / SĐT người mua)."""
    if info is None:
        return "Không tìm thấy số serial này trong hệ thống (máy có thể không được bán tại cửa hàng)."
    from core.services import hien_ngay
    dong = [f"Serial {info['so_serial']}: {info['ten']} ({info['ma_sku']})"]
    if info["trang_thai"] == DA_BAN:
        dong.append(f"Bán ngày {hien_ngay(info['ngay_ban'])[:10]} – đơn {info['ma_don']} ({info['kenh']}) tại "
                    f"{info['chi_nhanh']}")
        dong.append(f"Bảo hành {info['bao_hanh_thang']} tháng đến {hien_ngay(info['han_bao_hanh'])}: "
                    + ("CÒN HẠN" if info["con_bao_hanh"] else "ĐÃ HẾT HẠN"))
        if day_du and info["khach_hang"]:
            dong.append(f"Khách mua: {info['khach_hang']} – {info['sdt_khach']}")
    elif info["trang_thai"] == TRONG_KHO:
        dong.append(f"Máy đang trong kho {info['chi_nhanh']} (chưa bán), nhập ngày {hien_ngay(info['ngay_nhap'])[:10]}")
    else:
        dong.append(f"Trạng thái: {info['trang_thai']}" + (f" – {info['ghi_chu']}" if info.get("ghi_chu") else ""))
    return "\n".join(dong)


def ds_serial(chi_nhanh_id, san_pham_id, trang_thai=None):
    sql = """SELECT ms.so_serial, ms.trang_thai, ms.ngay_nhap, ms.ngay_ban, d.ma AS ma_don
             FROM may_serial ms LEFT JOIN don_hang d ON d.id = ms.don_hang_id
             WHERE ms.chi_nhanh_id = ? AND ms.san_pham_id = ?"""
    ts = [chi_nhanh_id, san_pham_id]
    if trang_thai:
        sql += " AND ms.trang_thai = ?"
        ts.append(trang_thai)
    with db.ket_noi() as conn:
        return conn.execute(sql + " ORDER BY ms.trang_thai DESC, ms.ngay_nhap", ts).fetchall()


def tra_cuu_cho_khach(so_serial, dien_thoai):
    """Khách tự tra cứu bảo hành bằng serial: chỉ trả kết quả khi SĐT khớp người mua / người nhận của máy."""
    import re
    info = tra_cuu(so_serial)
    if info is None or info["trang_thai"] != DA_BAN:
        raise ValueError("Không tìm thấy máy đã bán với số serial này. Kiểm tra lại serial in trên hóa đơn "
                         "hoặc dưới đáy máy.")
    sdt = re.sub(r"[\s.\-]", "", dien_thoai or "")
    if not sdt or sdt not in {info["sdt_khach"], info["sdt_nhan"]}:
        raise ValueError("Số điện thoại không khớp với người mua máy này.")
    return info
