"""
core/voucher.py - Voucher kiểu sàn thương mại điện tử (ví voucher của từng khách).

Khách KHÔNG gõ mã dùng chung nữa. Mỗi voucher phải được "lưu" vào ví của khách trước, mỗi khách mỗi voucher tối đa
một lần (bảng voucher_khach, UNIQUE(khuyen_mai_id, khach_hang_id)); dùng xong thì voucher chuyển sang "Đã dùng".
Ba loại voucher (cột khuyen_mai.loai):
  Người mới : tự vào ví khi khách đăng ký tài khoản; chỉ dùng cho ĐƠN ĐẦU TIÊN (khách chưa có đơn nào không bị hủy).
  Sinh viên : khách phải xác minh sinh viên (mã SV, trường, email trường .edu / .edu.vn) rồi mới lưu được.
  Sự kiện   : dịp lễ / săn sale – ai cũng lưu được trong thời gian chương trình, đến khi hết số lượt phát.
Hủy đơn → voucher của đơn quay lại ví (trạng thái Chưa dùng) nếu còn hạn, giống các sàn TMĐT.
"""
import re

from core import db
from core.services import kiem_tra_voucher, bat_buoc, hien_ngay

LOAI_VOUCHER = ["Sự kiện", "Người mới", "Sinh viên"]
CHUA_DUNG = "Chưa dùng"
DA_DUNG = "Đã dùng"


def _khach_moi(conn, kh_id):
    """Khách chưa có đơn nào (không tính đơn đã hủy) → được dùng voucher Người mới."""
    return conn.execute("SELECT COUNT(*) FROM don_hang WHERE khach_hang_id = ? AND trang_thai <> 'Đã hủy'",
                        (kh_id,)).fetchone()[0] == 0


def _la_sinh_vien(conn, kh_id):
    return conn.execute("SELECT 1 FROM sinh_vien WHERE khach_hang_id = ?", (kh_id,)).fetchone() is not None


def _da_phat(conn, km_id):
    return conn.execute("SELECT COUNT(*) FROM voucher_khach WHERE khuyen_mai_id = ?", (km_id,)).fetchone()[0]


def _dang_chay(km, hn):
    return km["trang_thai"] == "Đang áp dụng" and km["tu_ngay"] <= hn <= km["den_ngay"]


def mo_ta_uu_dai(km):
    s = f"Giảm {km['phan_tram_giam']}%"
    if km["giam_toi_da"]:
        s += f" tối đa {db_tien(km['giam_toi_da'])}"
    s += f" • Đơn từ {db_tien(km['don_toi_thieu'])}" if km["don_toi_thieu"] else " • Mọi đơn"
    return s


def db_tien(so):
    return f"{int(so or 0):,} đ".replace(",", ".")


# ---------------------------------------------------------------- phát voucher
def tang_voucher_nguoi_moi(conn, kh_id):
    """Gọi khi khách đăng ký: đưa các voucher Người mới đang chạy vào ví. Trả về danh sách tên voucher đã tặng."""
    if not _khach_moi(conn, kh_id):
        return []
    hn = db.hom_nay()
    tang = []
    for km in conn.execute("SELECT * FROM khuyen_mai WHERE loai = 'Người mới'").fetchall():
        if not _dang_chay(km, hn) or (km["so_luong"] and _da_phat(conn, km["id"]) >= km["so_luong"]):
            continue
        if conn.execute("SELECT 1 FROM voucher_khach WHERE khuyen_mai_id = ? AND khach_hang_id = ?",
                        (km["id"], kh_id)).fetchone():
            continue
        conn.execute("INSERT INTO voucher_khach (khuyen_mai_id, khach_hang_id, ngay_nhan, trang_thai) VALUES (?, ?, ?, ?)",
                     (km["id"], kh_id, db.bay_gio(), CHUA_DUNG))
        tang.append(km["ten"])
    return tang


def kho_voucher(kh_id=None):
    """Các voucher đang phát cho khách lưu (trang Kho voucher), kèm tình trạng với khách đang đăng nhập."""
    hn = db.hom_nay()
    with db.ket_noi() as conn:
        ds = []
        for km in conn.execute("SELECT * FROM khuyen_mai WHERE trang_thai = 'Đang áp dụng' AND tu_ngay <= ? "
                               "AND den_ngay >= ? ORDER BY den_ngay, id", (hn, hn)).fetchall():
            d = dict(km)
            d["da_phat"] = _da_phat(conn, km["id"])
            d["het_luot"] = bool(km["so_luong"]) and d["da_phat"] >= km["so_luong"]
            d["da_luu"] = bool(kh_id) and conn.execute(
                "SELECT 1 FROM voucher_khach WHERE khuyen_mai_id = ? AND khach_hang_id = ?", (km["id"], kh_id)).fetchone() \
                is not None
            d["can_xac_minh"] = km["loai"] == "Sinh viên" and not (kh_id and _la_sinh_vien(conn, kh_id))
            d["khong_du_dk"] = km["loai"] == "Người mới" and bool(kh_id) and not _khach_moi(conn, kh_id)
            d["uu_dai"] = mo_ta_uu_dai(km)
            ds.append(d)
        return ds


def luu_voucher(kh_id, km_id):
    hn = db.hom_nay()
    with db.ket_noi() as conn:
        km = conn.execute("SELECT * FROM khuyen_mai WHERE id = ?", (km_id,)).fetchone()
        if km is None or not _dang_chay(km, hn):
            raise ValueError("Voucher không còn trong thời gian phát.")
        if conn.execute("SELECT 1 FROM voucher_khach WHERE khuyen_mai_id = ? AND khach_hang_id = ?",
                        (km_id, kh_id)).fetchone():
            raise ValueError("Bạn đã lưu voucher này rồi.")
        if km["so_luong"] and _da_phat(conn, km_id) >= km["so_luong"]:
            raise ValueError("Voucher đã hết lượt phát.")
        if km["loai"] == "Sinh viên" and not _la_sinh_vien(conn, kh_id):
            raise ValueError("Voucher dành cho sinh viên. Vui lòng xác minh sinh viên trước.")
        if km["loai"] == "Người mới" and not _khach_moi(conn, kh_id):
            raise ValueError("Voucher chỉ dành cho khách chưa có đơn hàng nào.")
        conn.execute("INSERT INTO voucher_khach (khuyen_mai_id, khach_hang_id, ngay_nhan, trang_thai) VALUES (?, ?, ?, ?)",
                     (km_id, kh_id, db.bay_gio(), CHUA_DUNG))
        db.ghi_nhat_ky(conn, None, "Khách lưu voucher", km["ma_voucher"], f"khách #{kh_id}")


def vi_voucher(kh_id):
    """Voucher trong ví của khách, kèm tình trạng: Dùng được / Đã dùng / Hết hạn / Chưa đến ngày / Ngừng áp dụng."""
    hn = db.hom_nay()
    with db.ket_noi() as conn:
        moi = _khach_moi(conn, kh_id)
        ds = []
        for r in conn.execute("""SELECT vk.id AS vk_id, vk.trang_thai AS tt_vi, vk.ngay_nhan, vk.don_hang_id,
                                        d.ma AS ma_don, km.*
                                 FROM voucher_khach vk JOIN khuyen_mai km ON km.id = vk.khuyen_mai_id
                                 LEFT JOIN don_hang d ON d.id = vk.don_hang_id
                                 WHERE vk.khach_hang_id = ? ORDER BY vk.id DESC""", (kh_id,)).fetchall():
            d = dict(r)
            if d["tt_vi"] == DA_DUNG:
                d["tinh_trang"] = f"Đã dùng cho đơn {d['ma_don'] or ''}".strip()
            elif d["trang_thai"] != "Đang áp dụng":
                d["tinh_trang"] = d["trang_thai"]
            elif hn > d["den_ngay"]:
                d["tinh_trang"] = "Hết hạn"
            elif hn < d["tu_ngay"]:
                d["tinh_trang"] = f"Dùng từ {hien_ngay(d['tu_ngay'])}"
            elif d["loai"] == "Người mới" and not moi:
                d["tinh_trang"] = "Chỉ dùng cho đơn đầu tiên"
            else:
                d["tinh_trang"] = "Dùng được"
            d["dung_duoc"] = d["tinh_trang"] == "Dùng được"
            d["uu_dai"] = mo_ta_uu_dai(d)
            ds.append(d)
        return ds


# ---------------------------------------------------------------- xác minh sinh viên
def xac_minh_sinh_vien(kh_id, ma_sinh_vien, truong, email_truong):
    ma = re.sub(r"\s", "", bat_buoc(ma_sinh_vien, "Mã sinh viên")).upper()
    if not re.fullmatch(r"[A-Z0-9]{6,15}", ma):
        raise ValueError("Mã sinh viên gồm 6–15 chữ hoặc số.")
    truong = bat_buoc(truong, "Tên trường")
    if len(truong) < 5:
        raise ValueError("Vui lòng nhập đầy đủ tên trường.")
    email = bat_buoc(email_truong, "Email sinh viên").lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.edu(\.vn)?", email):
        raise ValueError("Email phải là email do trường cấp (đuôi .edu.vn hoặc .edu).")
    with db.ket_noi() as conn:
        khac = conn.execute("SELECT khach_hang_id FROM sinh_vien WHERE (email_truong = ? OR (truong = ? AND "
                            "ma_sinh_vien = ?)) AND khach_hang_id <> ?", (email, truong, ma, kh_id)).fetchone()
        if khac:
            raise ValueError("Thông tin sinh viên này đã được dùng để xác minh cho tài khoản khác.")
        if conn.execute("SELECT 1 FROM sinh_vien WHERE khach_hang_id = ?", (kh_id,)).fetchone():
            conn.execute("UPDATE sinh_vien SET ma_sinh_vien = ?, truong = ?, email_truong = ?, ngay_xac_minh = ? "
                         "WHERE khach_hang_id = ?", (ma, truong, email, db.bay_gio(), kh_id))
        else:
            conn.execute("INSERT INTO sinh_vien (khach_hang_id, ma_sinh_vien, truong, email_truong, ngay_xac_minh) "
                         "VALUES (?, ?, ?, ?, ?)", (kh_id, ma, truong, email, db.bay_gio()))
        db.ghi_nhat_ky(conn, None, "Khách xác minh sinh viên", ma, truong)


def thong_tin_sinh_vien(kh_id):
    with db.ket_noi() as conn:
        r = conn.execute("SELECT * FROM sinh_vien WHERE khach_hang_id = ?", (kh_id,)).fetchone()
        return dict(r) if r else None


# ---------------------------------------------------------------- dùng voucher khi đặt hàng
def ap_voucher_cua_khach(conn, kh_id, ma, tam_tinh):
    """Kiểm tra voucher trong ví của khách cho đơn có tạm tính tam_tinh. Trả về (khuyến mãi, số tiền giảm, id ví)."""
    ma = (ma or "").strip().upper()
    if not kh_id:
        raise ValueError("Voucher chỉ áp dụng cho khách có tài khoản (voucher nằm trong ví của khách).")
    vk = conn.execute("""SELECT vk.id, vk.trang_thai FROM voucher_khach vk JOIN khuyen_mai km ON km.id = vk.khuyen_mai_id
                         WHERE vk.khach_hang_id = ? AND km.ma_voucher = ?""", (kh_id, ma)).fetchone()
    if vk is None:
        raise ValueError("Voucher không có trong ví của khách. Khách cần lưu voucher ở mục Kho voucher trước.")
    if vk["trang_thai"] != CHUA_DUNG:
        raise ValueError("Voucher này đã được dùng.")
    km, giam = kiem_tra_voucher(ma, tam_tinh, conn)
    if km["loai"] == "Người mới" and not _khach_moi(conn, kh_id):
        raise ValueError("Voucher người mới chỉ dùng cho đơn hàng đầu tiên.")
    if km["loai"] == "Sinh viên" and not _la_sinh_vien(conn, kh_id):
        raise ValueError("Voucher sinh viên: tài khoản chưa xác minh sinh viên.")
    return km, giam, vk["id"]


def danh_dau_da_dung(conn, vk_id, don_id):
    r = conn.execute("UPDATE voucher_khach SET trang_thai = ?, don_hang_id = ?, ngay_dung = ? WHERE id = ? "
                     "AND trang_thai = ?", (DA_DUNG, don_id, db.bay_gio(), vk_id, CHUA_DUNG))
    if r.rowcount == 0:
        raise ValueError("Voucher vừa được dùng cho đơn khác.")


def hoan_voucher(conn, don_id):
    """Đơn bị hủy → voucher của đơn quay lại ví khách."""
    conn.execute("UPDATE voucher_khach SET trang_thai = ?, don_hang_id = NULL, ngay_dung = NULL WHERE don_hang_id = ?",
                 (CHUA_DUNG, don_id))


def voucher_dung_duoc_cua_khach(kh_id, tam_tinh):
    """Voucher trong ví dùng được cho đơn có tạm tính tam_tinh: list (dict ví, số tiền giảm)."""
    kq = []
    with db.ket_noi() as conn:
        for v in vi_voucher(kh_id):
            if not v["dung_duoc"]:
                continue
            try:
                _, giam, _ = ap_voucher_cua_khach(conn, kh_id, v["ma_voucher"], tam_tinh)
            except ValueError:
                continue
            kq.append((v, giam))
    return sorted(kq, key=lambda x: -x[1])
