"""
core/tra_gop.py - Mua trả góp.

Hai hình thức (khách chọn ở bước thanh toán):
 1. Trả góp tại cửa hàng (rủi ro do cửa hàng chịu nên có xét duyệt):
      - khách phải khai báo CCCD (12 chữ số);
      - luật độ tin cậy THEO BẬC (xet_duyet): bắt buộc tài khoản tạo từ 7 ngày và không còn nợ cũ (đơn trong
        Danh sách báo nợ hoặc hợp đồng trả góp chưa tất toán); hạn mức theo lịch sử mua:
          chưa có đơn thành công            → chỉ đơn dưới 2 triệu
          có đơn nhưng < 3 đơn hoặc < 20 tr → chỉ đơn dưới 10 triệu
          từ 3 đơn và đã thanh toán ≥ 20 tr → không giới hạn
      - trả trước 40% (chuyển khoản QR, Chủ chuỗi xác nhận) rồi mới gửi hàng; 60% còn lại chia 12 kỳ,
        mỗi kỳ 5% giá trị đơn, không lãi; Chủ chuỗi xác nhận từng kỳ ở màn hình Trả góp.
 2. Trả sau qua đối tác tài chính (MoMo Trả sau / Kredivo): đối tác tự thẩm định và chịu rủi ro, cửa hàng nhận đủ
    tiền khi đối tác duyệt. Bản demo không nối API thật: màn hình mô phỏng cổng đối tác chỉ có hai nút
    "Giả lập duyệt thành công" / "Giả lập từ chối" (ket_qua_doi_tac). Từ chối → đơn tự hủy.
"""
import random
import re
from datetime import datetime, timedelta

from core import db
from core.auth import kiem_tra_quyen, pham_vi_chi_nhanh

PT_TRA_GOP = db.PT_TRA_GOP
PT_DOI_TAC = db.PT_DOI_TAC
DOI_TAC = {"MoMo Trả sau": "MOMO", "Kredivo": "KRD"}
TY_LE_TRA_TRUOC = 40          # %
SO_KY = 12
TY_LE_MOI_KY = 5              # % giá trị đơn mỗi kỳ (12 × 5% = 60%)
TUOI_TAI_KHOAN = 7            # ngày
TOI_THIEU = 1_000_000         # giá trị đơn tối thiểu để trả góp tại cửa hàng
BAC_HAN_MUC = [               # (tên bậc, hạn mức: đơn phải NHỎ HƠN số này; None = không giới hạn)
    ("Khách mới (chưa có đơn thành công)", 2_000_000),
    ("Khách quen (dưới 3 đơn hoặc đã trả dưới 20 triệu)", 10_000_000),
    ("Khách thân thiết (từ 3 đơn và đã trả từ 20 triệu)", None),
]
SO_DON_THAN_THIET = 3
DA_TRA_THAN_THIET = 20_000_000

TT_CHO_TRA_TRUOC = "Chờ trả trước"
TT_DANG_GOP = "Đang trả góp"
TT_TAT_TOAN = "Đã tất toán"
TT_CHO_DOI_TAC = "Chờ đối tác duyệt"
TT_DOI_TAC_DUYET = "Đối tác đã duyệt"
TT_DOI_TAC_TU_CHOI = "Đối tác từ chối"
TT_HUY = "Đã hủy"
CON_NO = (TT_CHO_TRA_TRUOC, TT_DANG_GOP)


def la_tra_gop(pt):
    return pt == PT_TRA_GOP


def la_doi_tac(pt):
    return pt == PT_DOI_TAC


def _tien(so):
    return f"{int(so):,} đ".replace(",", ".")


def an_cccd(cccd):
    return ("•" * 8 + cccd[-4:]) if cccd else ""


# ---------------------------------------------------------------- CCCD
def chuan_hoa_cccd(cccd):
    s = re.sub(r"[\s.\-]", "", cccd or "")
    if not re.fullmatch(r"\d{12}", s):
        raise ValueError("Số CCCD phải gồm đúng 12 chữ số.")
    return s


def cap_nhat_cccd(kh_id, cccd):
    s = chuan_hoa_cccd(cccd)
    with db.ket_noi() as conn:
        if conn.execute("SELECT 1 FROM khach_hang WHERE so_cccd = ? AND id <> ?", (s, kh_id)).fetchone():
            raise ValueError("Số CCCD này đã được dùng cho tài khoản khác.")
        conn.execute("UPDATE khach_hang SET so_cccd = ? WHERE id = ?", (s, kh_id))
        db.ghi_nhat_ky(conn, None, "Khách khai báo CCCD", an_cccd(s), f"khách #{kh_id}")
    return s


# ---------------------------------------------------------------- luật độ tin cậy
def ho_so_tin_dung(conn, kh_id):
    kh = conn.execute("SELECT ngay_tao, so_cccd FROM khach_hang WHERE id = ?", (kh_id,)).fetchone()
    try:
        tuoi = (datetime.now() - datetime.strptime(str(kh["ngay_tao"])[:19], "%Y-%m-%d %H:%M:%S")).days
    except ValueError:
        tuoi = (datetime.now() - datetime.strptime(str(kh["ngay_tao"])[:10], "%Y-%m-%d")).days
    don = conn.execute("""SELECT COUNT(*) AS n, COALESCE(SUM(tong_tien + phi_van_chuyen + phi_bao_hiem - tru_thu_cu), 0) AS t
                          FROM don_hang WHERE khach_hang_id = ? AND trang_thai = 'Hoàn thành'
                          AND trang_thai_tt = 'Đã thanh toán'""", (kh_id,)).fetchone()
    bao_no = conn.execute("""SELECT COUNT(*) FROM don_hang WHERE khach_hang_id = ? AND kenh = 'Online'
                             AND trang_thai = 'Hoàn thành' AND trang_thai_tt IN ('Chưa thanh toán',
                             'Chờ xác nhận chuyển khoản')""", (kh_id,)).fetchone()[0]
    hop_dong = conn.execute("SELECT COUNT(*) FROM tra_gop WHERE khach_hang_id = ? AND trang_thai IN (?, ?)",
                            (kh_id,) + CON_NO).fetchone()[0]
    return {"tuoi_tai_khoan": tuoi, "so_cccd": kh["so_cccd"], "so_don": don["n"], "da_tra": int(don["t"] or 0),
            "don_bao_no": bao_no, "hop_dong_con_no": hop_dong}


def xet_duyet(conn, kh_id, so_tien):
    """Trả về dict: duoc (bool), ly_do (list), bac, han_muc, ho_so."""
    hs = ho_so_tin_dung(conn, kh_id)
    ly_do = []
    if so_tien < TOI_THIEU:
        ly_do.append(f"Trả góp áp dụng cho đơn từ {_tien(TOI_THIEU)}.")
    if not hs["so_cccd"]:
        ly_do.append("Chưa khai báo số CCCD.")
    if hs["tuoi_tai_khoan"] < TUOI_TAI_KHOAN:
        ly_do.append(f"Tài khoản mới tạo {hs['tuoi_tai_khoan']} ngày (cần từ {TUOI_TAI_KHOAN} ngày).")
    if hs["don_bao_no"]:
        ly_do.append(f"Còn {hs['don_bao_no']} đơn đã nhận hàng nhưng chưa thanh toán.")
    if hs["hop_dong_con_no"]:
        ly_do.append("Còn hợp đồng trả góp chưa tất toán.")
    if hs["so_don"] == 0:
        bac, han_muc = BAC_HAN_MUC[0]
    elif hs["so_don"] < SO_DON_THAN_THIET or hs["da_tra"] < DA_TRA_THAN_THIET:
        bac, han_muc = BAC_HAN_MUC[1]
    else:
        bac, han_muc = BAC_HAN_MUC[2]
    if han_muc is not None and so_tien >= han_muc:
        ly_do.append(f"Đơn {_tien(so_tien)} vượt hạn mức của bậc \"{bac}\": chỉ trả góp đơn dưới {_tien(han_muc)}.")
    return {"duoc": not ly_do, "ly_do": ly_do, "bac": bac, "han_muc": han_muc, "ho_so": hs}


def chia_ky(tong):
    """Trả về (tiền trả trước, [số tiền từng kỳ]). Tổng các kỳ + trả trước = tong."""
    tra_truoc = -(-tong * TY_LE_TRA_TRUOC // 100 // 1000) * 1000
    con = tong - tra_truoc
    moi_ky = (tong * TY_LE_MOI_KY // 100) // 1000 * 1000
    if moi_ky * (SO_KY - 1) >= con:
        moi_ky = con // SO_KY
    ky = [moi_ky] * (SO_KY - 1) + [con - moi_ky * (SO_KY - 1)]
    return tra_truoc, ky


def xem_truoc(kh_id, so_tien):
    """Cho màn hình thanh toán: kết quả xét duyệt + kế hoạch trả."""
    with db.ket_noi() as conn:
        kq = xet_duyet(conn, kh_id, so_tien)
    if so_tien > 0:
        kq["tra_truoc"], kq["ky"] = chia_ky(so_tien)
    else:
        kq["tra_truoc"], kq["ky"] = 0, []
    return kq


# ---------------------------------------------------------------- tạo / hủy hợp đồng (trong giao dịch đặt hàng)
def tao_hop_dong(conn, don_id, kh_id, tong, phuong_thuc, doi_tac=None):
    if la_tra_gop(phuong_thuc):
        tra_truoc, ky = chia_ky(tong)
        conn.execute("""INSERT INTO tra_gop (don_hang_id, khach_hang_id, hinh_thuc, tong_tien, tien_tra_truoc, so_ky,
                        trang_thai, ngay_tao) VALUES (?, ?, 'Cửa hàng', ?, ?, ?, ?, ?)""",
                     (don_id, kh_id, tong, tra_truoc, len(ky), TT_CHO_TRA_TRUOC, db.bay_gio()))
    elif la_doi_tac(phuong_thuc):
        conn.execute("""INSERT INTO tra_gop (don_hang_id, khach_hang_id, hinh_thuc, doi_tac, tong_tien, trang_thai,
                        ngay_tao) VALUES (?, ?, 'Đối tác', ?, ?, ?, ?)""",
                     (don_id, kh_id, doi_tac, tong, TT_CHO_DOI_TAC, db.bay_gio()))


def huy_hop_dong(conn, don_id):
    conn.execute("UPDATE tra_gop SET trang_thai = ? WHERE don_hang_id = ? AND trang_thai IN (?, ?, ?)",
                 (TT_HUY, don_id, TT_CHO_TRA_TRUOC, TT_DANG_GOP, TT_CHO_DOI_TAC))


def hop_dong_cua_don(conn, don_id):
    hd = conn.execute("SELECT * FROM tra_gop WHERE don_hang_id = ?", (don_id,)).fetchone()
    if hd is None:
        return None
    hd = dict(hd)
    hd["ky"] = [dict(r) for r in conn.execute("SELECT * FROM ky_tra_gop WHERE tra_gop_id = ? ORDER BY ky_so",
                                              (hd["id"],))]
    da_thu = sum(k["so_tien"] for k in hd["ky"] if k["trang_thai"] == "Đã trả")
    if hd["hinh_thuc"] == "Cửa hàng" and hd["trang_thai"] in (TT_DANG_GOP, TT_TAT_TOAN):
        da_thu += hd["tien_tra_truoc"]
    hd["da_thu"] = da_thu
    hd["con_lai"] = hd["tong_tien"] - da_thu if hd["hinh_thuc"] == "Cửa hàng" and hd["trang_thai"] != TT_HUY else 0
    tiep = next((k for k in hd["ky"] if k["trang_thai"] != "Đã trả"), None)
    hd["ky_tiep"] = tiep
    hd["qua_han"] = 0
    if tiep:
        hd["qua_han"] = max(0, (datetime.now() - datetime.strptime(str(tiep["han_tra"])[:10], "%Y-%m-%d")).days)
    if hd["hinh_thuc"] == "Cửa hàng" and hd["trang_thai"] == TT_CHO_TRA_TRUOC:
        _, ky = chia_ky(hd["tong_tien"])
        hd["ke_hoach"] = ky                       # lịch dự kiến, chưa có hạn trả (tính từ ngày trả trước)
    return hd


# ---------------------------------------------------------------- trả trước, thu từng kỳ (Chủ chuỗi)
def kich_hoat(conn, d, user):
    """Gọi khi Chủ chuỗi xác nhận đã nhận tiền trả trước 40%: tạo lịch 12 kỳ, đơn chuyển sang Đang trả góp."""
    hd = conn.execute("SELECT * FROM tra_gop WHERE don_hang_id = ?", (d["id"],)).fetchone()
    if hd is None or hd["trang_thai"] != TT_CHO_TRA_TRUOC:
        raise ValueError("Đơn không có hợp đồng trả góp đang chờ trả trước.")
    _, ky = chia_ky(hd["tong_tien"])
    hn = datetime.now()
    for i, tien in enumerate(ky, 1):
        conn.execute("INSERT INTO ky_tra_gop (tra_gop_id, ky_so, han_tra, so_tien, trang_thai) VALUES (?, ?, ?, ?, ?)",
                     (hd["id"], i, (hn + timedelta(days=30 * i)).strftime("%Y-%m-%d"), tien, "Chưa trả"))
    conn.execute("UPDATE tra_gop SET trang_thai = ?, ngay_kich_hoat = ? WHERE id = ?",
                 (TT_DANG_GOP, db.bay_gio(), hd["id"]))
    conn.execute("UPDATE don_hang SET trang_thai_tt = ? WHERE id = ?", (TT_DANG_GOP, d["id"]))
    conn.execute("INSERT INTO lich_su_don (don_hang_id, trang_thai, ghi_chu, nguoi_dung_id, thoi_gian) "
                 "VALUES (?, ?, ?, ?, ?)", (d["id"], d["trang_thai"],
                                            f"Cửa hàng xác nhận đã nhận trả trước {_tien(hd['tien_tra_truoc'])}; "
                                            f"bắt đầu trả góp {len(ky)} kỳ", user["id"], db.bay_gio()))
    db.ghi_nhat_ky(conn, user["id"], "Xác nhận trả trước trả góp", d["ma"], _tien(hd["tien_tra_truoc"]))


def thu_ky(user, tra_gop_id):
    """Chủ chuỗi xác nhận đã nhận tiền kỳ kế tiếp. Trả về (số kỳ, số tiền, đã tất toán?)."""
    kiem_tra_quyen(user, "xac_nhan_thanh_toan")
    with db.ket_noi() as conn:
        hd = conn.execute("SELECT * FROM tra_gop WHERE id = ?", (tra_gop_id,)).fetchone()
        if hd is None or hd["trang_thai"] != TT_DANG_GOP:
            raise ValueError("Hợp đồng không ở trạng thái Đang trả góp.")
        k = conn.execute("SELECT * FROM ky_tra_gop WHERE tra_gop_id = ? AND trang_thai = 'Chưa trả' ORDER BY ky_so "
                         "LIMIT 1", (tra_gop_id,)).fetchone()
        conn.execute("UPDATE ky_tra_gop SET trang_thai = 'Đã trả', ngay_tra = ?, nguoi_xac_nhan_id = ? WHERE id = ?",
                     (db.bay_gio(), user["id"], k["id"]))
        d = conn.execute("SELECT id, ma, trang_thai FROM don_hang WHERE id = ?", (hd["don_hang_id"],)).fetchone()
        xong = conn.execute("SELECT COUNT(*) FROM ky_tra_gop WHERE tra_gop_id = ? AND trang_thai = 'Chưa trả'",
                            (tra_gop_id,)).fetchone()[0] == 0
        ghi = f"Đã thu kỳ {k['ky_so']}/{hd['so_ky']}: {_tien(k['so_tien'])}"
        if xong:
            conn.execute("UPDATE tra_gop SET trang_thai = ? WHERE id = ?", (TT_TAT_TOAN, tra_gop_id))
            conn.execute("UPDATE don_hang SET trang_thai_tt = 'Đã thanh toán' WHERE id = ?", (d["id"],))
            ghi += " – đã tất toán"
        conn.execute("INSERT INTO lich_su_don (don_hang_id, trang_thai, ghi_chu, nguoi_dung_id, thoi_gian) "
                     "VALUES (?, ?, ?, ?, ?)", (d["id"], d["trang_thai"], ghi, user["id"], db.bay_gio()))
        db.ghi_nhat_ky(conn, user["id"], "Thu tiền trả góp", d["ma"], ghi)
        return k["ky_so"], k["so_tien"], xong


def ds_hop_dong(user, chi_con_no=False, tu_khoa=""):
    kiem_tra_quyen(user, "xem_bao_no")
    pv = pham_vi_chi_nhanh(user)
    sql = """SELECT tg.id, tg.don_hang_id, d.ma, d.chi_nhanh_id, cn.ten AS chi_nhanh, kh.ho_ten AS khach_hang,
                    kh.dien_thoai, kh.so_cccd, d.trang_thai AS trang_thai_don
             FROM tra_gop tg JOIN don_hang d ON d.id = tg.don_hang_id JOIN khach_hang kh ON kh.id = tg.khach_hang_id
             LEFT JOIN chi_nhanh cn ON cn.id = d.chi_nhanh_id WHERE 1 = 1"""
    ts = []
    if pv is not None:
        sql += " AND (d.chi_nhanh_id = ? OR d.chi_nhanh_id IS NULL)"
        ts.append(pv)
    if chi_con_no:
        sql += " AND tg.trang_thai IN (?, ?)"
        ts += list(CON_NO)
    if tu_khoa.strip():
        sql += " AND (d.ma LIKE ? OR kh.ho_ten LIKE ? OR kh.dien_thoai LIKE ?)"
        ts += [f"%{tu_khoa.strip()}%"] * 3
    with db.ket_noi() as conn:
        ds = []
        for r in conn.execute(sql + " ORDER BY tg.id DESC", ts).fetchall():
            hd = hop_dong_cua_don(conn, r["don_hang_id"])
            hd.update({k: r[k] for k in ("ma", "chi_nhanh", "khach_hang", "dien_thoai", "trang_thai_don")})
            hd["cccd"] = an_cccd(r["so_cccd"])
            kt = hd["ky_tiep"]
            hd["ky_tiep_txt"] = f"Kỳ {kt['ky_so']}/{hd['so_ky']} – hạn {kt['han_tra']}" if kt else ""
            hd["ten_hinh_thuc"] = hd["doi_tac"] or "Tại cửa hàng"
            ds.append(hd)
        return ds


# ---------------------------------------------------------------- cổng đối tác (mô phỏng)
def ket_qua_doi_tac(kh_id, don_id, duyet):
    """Mô phỏng đối tác trả kết quả về. Duyệt → đơn Đã thanh toán (đối tác trả cửa hàng); từ chối → đơn bị hủy."""
    from core import shop
    with db.ket_noi() as conn:
        d = conn.execute("SELECT * FROM don_hang WHERE id = ? AND khach_hang_id = ?", (don_id, kh_id)).fetchone()
        hd = conn.execute("SELECT * FROM tra_gop WHERE don_hang_id = ?", (don_id,)).fetchone()
        if d is None or hd is None or hd["trang_thai"] != TT_CHO_DOI_TAC or d["trang_thai"] == "Đã hủy":
            raise ValueError("Đơn không còn chờ đối tác duyệt.")
        if duyet:
            ma_gd = f"{DOI_TAC.get(hd['doi_tac'], 'DT')}-{datetime.now():%y%m%d}-{random.randint(100000, 999999)}"
            conn.execute("UPDATE tra_gop SET trang_thai = ?, ma_giao_dich = ?, ngay_kich_hoat = ? WHERE id = ?",
                         (TT_DOI_TAC_DUYET, ma_gd, db.bay_gio(), hd["id"]))
            conn.execute("UPDATE don_hang SET trang_thai_tt = 'Đã thanh toán' WHERE id = ?", (don_id,))
            conn.execute("INSERT INTO lich_su_don (don_hang_id, trang_thai, ghi_chu, thoi_gian) VALUES (?, ?, ?, ?)",
                         (don_id, d["trang_thai"], f"{hd['doi_tac']} duyệt trả sau, mã giao dịch {ma_gd}", db.bay_gio()))
            db.ghi_nhat_ky(conn, None, "Đối tác duyệt trả sau", d["ma"], f"{hd['doi_tac']} – {ma_gd}")
            return ma_gd
        conn.execute("UPDATE tra_gop SET trang_thai = ? WHERE id = ?", (TT_DOI_TAC_TU_CHOI, hd["id"]))
        ly_do = f"{hd['doi_tac']} từ chối hồ sơ trả sau"
        conn.execute("UPDATE don_hang SET ly_do_huy = ? WHERE id = ?", (ly_do, don_id))
        shop._doi_trang_thai(conn, d, "Đã hủy", ly_do)
        db.ghi_nhat_ky(conn, None, "Đối tác từ chối trả sau", d["ma"], hd["doi_tac"])
        return None
