"""
core/thanh_toan.py - Thanh toán chuyển khoản bằng mã QR (VietQR) và cài đặt cửa hàng.

Luồng: khách đặt hàng chọn "Chuyển khoản qua mã QR" → đơn PENDING + UNPAID, app hiện mã VietQR ĐỘNG (điền sẵn
số tiền + nội dung "<mã đơn> thanh toan") → khách quét bằng app ngân hàng, chuyển ngay hoặc sau khi nhận hàng
(có thể bấm "Tôi đã chuyển khoản") → Chủ chuỗi kiểm tra tiền về tài khoản, bấm "Xác nhận đã thanh toán" → PAID.
Đơn đã nhận hàng (RECEIVED) mà còn UNPAID tự động có trong Danh sách báo nợ (ds_bao_no), xác nhận thanh toán
xong thì tự rời danh sách (danh sách là truy vấn theo điều kiện, không lưu riêng nên không bao giờ lệch).
Lưu ý: app không tự đọc được giao dịch ngân hàng (cần ký hợp đồng cổng thanh toán / API ngân hàng), nên bước
xác nhận tiền về do nhân viên thực hiện.
"""
import re

from core import db, qr
from core.auth import kiem_tra_quyen, pham_vi_chi_nhanh

TT_CHUA = "Chưa thanh toán"
TT_CHO = "Chờ xác nhận chuyển khoản"
TT_DA = "Đã thanh toán"
TT_CHUA_THU = (TT_CHUA, TT_CHO)          # payment_status = UNPAID


def la_chuyen_khoan(phuong_thuc):
    return "Chuyển khoản" in (phuong_thuc or "")


def dung_qr(phuong_thuc):
    """Đơn trả bằng chuyển khoản QR: chuyển khoản thường, hoặc trả góp tại cửa hàng (trả trước + từng kỳ)."""
    return la_chuyen_khoan(phuong_thuc) or phuong_thuc == db.PT_TRA_GOP


# ---------------------------------------------------------------- cài đặt
def lay_cau_hinh():
    with db.ket_noi() as conn:
        kq = dict(db.CAU_HINH_MAC_DINH)
        kq.update({r["khoa"]: r["gia_tri"] for r in conn.execute("SELECT * FROM cau_hinh")})
        return kq


def luu_cau_hinh(user, du_lieu):
    kiem_tra_quyen(user, "cai_dat")
    nh = du_lieu.get("ngan_hang", "")
    if nh not in qr.NGAN_HANG:
        raise ValueError("Chọn ngân hàng nhận tiền.")
    stk = re.sub(r"\s", "", du_lieu.get("so_tai_khoan", ""))
    if stk and not re.fullmatch(r"[0-9A-Za-z]{6,19}", stk):
        raise ValueError("Số tài khoản không hợp lệ (6–19 chữ số).")
    ten = qr.bo_dau(du_lieu.get("ten_tai_khoan", "")).upper().strip()
    if stk and not ten:
        raise ValueError("Nhập tên chủ tài khoản.")
    with db.ket_noi() as conn:
        for k, v in {"ngan_hang": nh, "so_tai_khoan": stk, "ten_tai_khoan": ten}.items():
            db.dat_cau_hinh(conn, k, v)
        db.ghi_nhat_ky(conn, user["id"], "Cập nhật cài đặt thanh toán", nh, f"STK ...{stk[-4:]}" if stk else "")


# ---------------------------------------------------------------- mã QR thanh toán
def thong_tin_qr(so_tien, noi_dung):
    """Trả về dict thông tin chuyển khoản + chuỗi VietQR. Báo lỗi nếu chưa cài tài khoản nhận tiền."""
    ch = lay_cau_hinh()
    if not ch["so_tai_khoan"]:
        raise ValueError("Cửa hàng chưa cài đặt tài khoản nhận tiền.\n"
                         "Chủ chuỗi vào mục \"Cài đặt thanh toán & QR\" để nhập ngân hàng và số tài khoản.")
    return {"ngan_hang": ch["ngan_hang"], "so_tai_khoan": ch["so_tai_khoan"], "ten_tai_khoan": ch["ten_tai_khoan"],
            "so_tien": int(so_tien), "noi_dung": qr.bo_dau(noi_dung),
            "payload": qr.noi_dung_vietqr(qr.NGAN_HANG[ch["ngan_hang"]], ch["so_tai_khoan"], so_tien, noi_dung)}


def qr_cho_don(don_id, kh_id=None):
    with db.ket_noi() as conn:
        d = conn.execute("SELECT * FROM don_hang WHERE id=?", (don_id,)).fetchone()
    if d is None or (kh_id is not None and d["khach_hang_id"] != kh_id):
        raise ValueError("Không tìm thấy đơn hàng.")
    if d["trang_thai"] == "Đã hủy":
        raise ValueError("Đơn hàng đã hủy.")
    if d["trang_thai_tt"] == TT_DA:
        raise ValueError("Đơn hàng này đã được thanh toán.")
    if d["phuong_thuc_tt"] == db.PT_DOI_TAC:
        raise ValueError("Đơn trả sau qua đối tác tài chính: khách thanh toán với đối tác, không dùng mã QR của cửa hàng.")
    so_tien, noi_dung, muc = db.phai_tra(d), f"{d['ma']} thanh toan", "Toàn bộ đơn"
    if d["phuong_thuc_tt"] == db.PT_TRA_GOP:
        from core import tra_gop
        with db.ket_noi() as conn:
            hd = tra_gop.hop_dong_cua_don(conn, d["id"])
        if hd and hd["trang_thai"] == tra_gop.TT_CHO_TRA_TRUOC:
            so_tien, noi_dung, muc = hd["tien_tra_truoc"], f"{d['ma']} tra truoc", "Trả trước 40%"
        elif hd and hd["trang_thai"] == tra_gop.TT_DANG_GOP and hd["ky_tiep"]:
            k = hd["ky_tiep"]
            so_tien, noi_dung = k["so_tien"], f"{d['ma']} ky {k['ky_so']:02d}"
            muc = f"Kỳ {k['ky_so']}/{hd['so_ky']} (hạn {k['han_tra']})"
    kq = thong_tin_qr(so_tien, noi_dung)
    kq.update(don_id=d["id"], ma=d["ma"], trang_thai_tt=d["trang_thai_tt"], muc=muc)
    return kq


def khach_bao_da_chuyen(kh_id, don_id):
    with db.ket_noi() as conn:
        d = conn.execute("SELECT * FROM don_hang WHERE id=? AND khach_hang_id=?", (don_id, kh_id)).fetchone()
        if d is None or d["trang_thai"] == "Đã hủy":
            raise ValueError("Không tìm thấy đơn hàng.")
        if d["trang_thai_tt"] == TT_DA:
            return
        if d["trang_thai_tt"] == "Đang trả góp":     # khách báo đã chuyển tiền một kỳ trả góp: chỉ ghi lại
            conn.execute("INSERT INTO lich_su_don (don_hang_id, trang_thai, ghi_chu, thoi_gian) VALUES (?, ?, ?, ?)",
                         (don_id, d["trang_thai"], "Khách báo đã chuyển tiền kỳ trả góp, chờ cửa hàng xác nhận",
                          db.bay_gio()))
            db.ghi_nhat_ky(conn, None, "Khách báo đã chuyển kỳ trả góp", d["ma"])
            return
        conn.execute("UPDATE don_hang SET trang_thai_tt=? WHERE id=?", (TT_CHO, don_id))
        conn.execute("INSERT INTO lich_su_don (don_hang_id, trang_thai, ghi_chu, thoi_gian) VALUES (?, ?, ?, ?)",
                     (don_id, d["trang_thai"], "Khách báo đã chuyển khoản, chờ cửa hàng xác nhận", db.bay_gio()))
        db.ghi_nhat_ky(conn, None, "Khách báo đã chuyển khoản", d["ma"])


def xac_nhan_da_nhan_tien(user, don_id):
    """Xác nhận đã thanh toán (UNPAID → PAID). Nếu đơn đang trong Danh sách báo nợ, nó tự rời danh sách."""
    kiem_tra_quyen(user, "xac_nhan_thanh_toan")
    with db.ket_noi() as conn:
        d = conn.execute("SELECT * FROM don_hang WHERE id=?", (don_id,)).fetchone()
        if d["trang_thai"] == "Đã hủy":
            raise ValueError("Đơn hàng đã hủy.")
        if d["trang_thai_tt"] == TT_DA:
            raise ValueError("Đơn hàng đã được xác nhận thanh toán trước đó.")
        if d["phuong_thuc_tt"] == db.PT_DOI_TAC:
            raise ValueError("Đơn trả sau qua đối tác: đối tác thanh toán cho cửa hàng khi duyệt, không xác nhận tay.")
        if d["trang_thai_tt"] == "Đang trả góp":
            raise ValueError("Đơn đang trả góp: xác nhận từng kỳ ở màn hình Trả góp.")
        if d["trang_thai_tt"] not in TT_CHUA_THU:
            raise ValueError(f"Đơn đang ở trạng thái thanh toán \"{d['trang_thai_tt']}\".")
        if d["phuong_thuc_tt"] == db.PT_TRA_GOP:        # tiền vừa nhận là khoản trả trước 40%
            from core import tra_gop
            tra_gop.kich_hoat(conn, d, user)
            return "tra_truoc"
        conn.execute("UPDATE don_hang SET trang_thai_tt=? WHERE id=?", (TT_DA, don_id))
        conn.execute("INSERT INTO lich_su_don (don_hang_id, trang_thai, ghi_chu, nguoi_dung_id, thoi_gian) "
                     "VALUES (?, ?, ?, ?, ?)", (don_id, d["trang_thai"], "Cửa hàng xác nhận đã thanh toán", user["id"],
                                               db.bay_gio()))
        db.ghi_nhat_ky(conn, user["id"], "Xác nhận đã thanh toán", d["ma"],
                       f"{db.phai_tra(d):,} đ".replace(",", "."))


# ---------------------------------------------------------------- danh sách báo nợ
def ds_bao_no(user, tu_khoa=""):
    """Đơn online thỏa order_status = RECEIVED VÀ payment_status = UNPAID (khách đã nhận hàng, chưa trả tiền)."""
    kiem_tra_quyen(user, "xem_bao_no")
    pv = pham_vi_chi_nhanh(user)
    sql = """SELECT d.*, cn.ten AS chi_nhanh, kh.ho_ten AS khach_hang, kh.dien_thoai AS sdt_khach,
                    (SELECT MAX(l.thoi_gian) FROM lich_su_don l WHERE l.don_hang_id = d.id AND l.trang_thai = 'Hoàn thành')
                    AS ngay_nhan
             FROM don_hang d LEFT JOIN chi_nhanh cn ON cn.id = d.chi_nhanh_id
             LEFT JOIN khach_hang kh ON kh.id = d.khach_hang_id
             WHERE d.kenh = 'Online' AND d.trang_thai = 'Hoàn thành' AND d.trang_thai_tt IN (?, ?)"""
    ts = list(TT_CHUA_THU)
    if pv is not None:
        sql += " AND d.chi_nhanh_id = ?"
        ts.append(pv)
    if tu_khoa.strip():
        sql += " AND (d.ma LIKE ? OR d.nguoi_nhan LIKE ? OR d.sdt_nhan LIKE ? OR kh.ho_ten LIKE ?)"
        ts += [f"%{tu_khoa.strip()}%"] * 4
    from datetime import datetime
    hom_nay = datetime.now()
    with db.ket_noi() as conn:
        ds = []
        for r in conn.execute(sql + " ORDER BY ngay_nhan", ts).fetchall():
            d = dict(r)
            d["so_tien"] = db.phai_tra(d)
            d["ngay_nhan"] = d["ngay_nhan"] or d["thoi_gian_cap_nhat"] or d["thoi_gian"]
            try:
                d["so_ngay_no"] = max(0, (hom_nay - datetime.strptime(d["ngay_nhan"][:19], "%Y-%m-%d %H:%M:%S")).days)
            except ValueError:
                d["so_ngay_no"] = 0
            d["khach_bao_da_chuyen"] = d["trang_thai_tt"] == TT_CHO
            d["order_status"], d["payment_status"] = "RECEIVED", "UNPAID"
            ds.append(d)
        return ds


def tong_bao_no(user):
    ds = ds_bao_no(user)
    return len(ds), sum(d["so_tien"] for d in ds)


def noi_dung_nhac_no(d):
    """Tin nhắn mẫu nhắc khách thanh toán (nhân viên copy gửi Zalo / SMS)."""
    ch = lay_cau_hinh()
    so_tien = f"{d['so_tien']:,}".replace(",", ".")
    ngay = "/".join(reversed(d["ngay_nhan"][:10].split("-")))
    return (f"Chào {d['nguoi_nhan'] or d['khach_hang']}, đơn {d['ma']} đã giao thành công ngày {ngay} "
            f"nhưng cửa hàng chưa nhận được thanh toán {so_tien} đ. "
            f"Bạn vui lòng chuyển khoản tới {ch['ngan_hang']} {ch['so_tai_khoan']} ({ch['ten_tai_khoan']}), "
            f"nội dung \"{d['ma']} thanh toan\", hoặc mở app > Đơn mua > Thanh toán QR. Cảm ơn bạn!")
