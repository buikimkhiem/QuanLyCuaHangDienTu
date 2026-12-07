"""
core/may_cu.py - Vòng đời máy cũ sau khi thu mua (mở rộng FR-07/FR-08).

  Đã thu mua ─► NHẬP KHO MÁY CŨ  "Chờ tân trang"   (cấp serial riêng SC..., thuộc kho máy cũ của chi nhánh)
            ─► TÂN TRANG & KIỂM ĐỊNH "Đã kiểm định" (kỹ thuật viên ghi chi phí sửa, phân loại A / B / C)
            ─► ĐĂNG BÁN "Đang bán"                (tạo sản phẩm danh mục "Laptop cũ" trên cửa hàng, tồn kho 1,
                                                    giá đề xuất = thu mua + chi phí + lợi nhuận theo loại, BH 3 tháng)
            ─► "Đã bán"                            (tự cập nhật khi đơn hàng gắn serial máy; hủy đơn thì quay lại "Đang bán")
         hoặc ─► THANH LÝ "Đã thanh lý"            (bán xác / tháo linh kiện, ghi số tiền thu về)

Thu cũ đổi mới: khi chốt thu mua chọn "Thu cũ đổi mới" → mã yêu cầu (DG...) thành phiếu trừ tiền khi mua laptop mới.
  - Giá thu mua trừ vào số tiền khách phải trả (tru_thu_cu) – doanh thu máy mới vẫn tính đủ.
  - Cửa hàng trợ giá thêm theo bảng trợ giá thu cũ (tro_gia_thu_cu, tính như một khoản giảm giá).
  - Mỗi phiếu dùng một lần; hủy đơn thì phiếu dùng lại được.
Báo cáo lãi / lỗ từng máy: tiền thu về (giá bán thực tế hoặc tiền thanh lý) − (giá thu mua + chi phí tân trang).
"""
import random
import string
from pathlib import Path

from core import db, serial
from core.auth import kiem_tra_quyen, pham_vi_chi_nhanh

DANH_MUC_CU = "Laptop cũ"
TT_CHO = "Chờ tân trang"
TT_KD = "Đã kiểm định"
TT_BAN = "Đang bán"
TT_DA_BAN = "Đã bán"
TT_TL = "Đã thanh lý"
TRANG_THAI = [TT_CHO, TT_KD, TT_BAN, TT_DA_BAN, TT_TL]
PHAN_LOAI = {"A": "Loại A – như mới, gần như không trầy xước",
             "B": "Loại B – trầy xước nhẹ, hoạt động tốt",
             "C": "Loại C – trầy xước nhiều hoặc đã thay linh kiện"}
LOI_NHUAN = {"A": 0.20, "B": 0.15, "C": 0.10}      # lợi nhuận mong muốn trên giá vốn
BAO_HANH_MAC_DINH = 3
HINH_THUC_TL = ["Bán xác", "Tháo linh kiện"]
TT_THU_MUA_TIEN_MAT = "Tiền mặt"
TT_THU_MUA_DOI_MOI = "Thu cũ đổi mới"


def _so(v, ten, toi_thieu=0):
    try:
        n = int(str(v).replace(".", "").replace(",", "").replace("đ", "").strip())
    except ValueError:
        raise ValueError(f"{ten} phải là số.") from None
    if n < toi_thieu:
        raise ValueError(f"{ten} không được nhỏ hơn {toi_thieu:,}.".replace(",", "."))
    return n


def gia_de_xuat(gia_thu_mua, chi_phi, phan_loai):
    """Giá bán đề xuất = (giá thu mua + chi phí tân trang) × (1 + lợi nhuận theo loại), làm tròn lên 50.000 đ."""
    von = (gia_thu_mua or 0) + (chi_phi or 0)
    gia = von * (1 + LOI_NHUAN.get(phan_loai or "B", 0.15))
    return int(-(-gia // 50_000) * 50_000)


def _sinh_serial(conn, hang):
    tien_to = "SC" + serial.TIEN_TO_HANG.get(_chuan_hang(hang) or "", "XX")
    ky_tu = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"
    while True:
        ma = tien_to + "".join(random.choices(ky_tu, k=8))
        if not conn.execute("SELECT 1 FROM may_serial WHERE so_serial=?", (ma,)).fetchone() and \
                not conn.execute("SELECT 1 FROM may_cu WHERE so_serial=?", (ma,)).fetchone():
            return ma


def _chuan_hang(hang):
    h = (hang or "").strip().lower()
    return next((t for t in db.THUONG_HIEU if t.lower() == h or t.lower() in h.split()), None)


def _anh_theo_hang(hang):
    """Ảnh minh họa: lấy ảnh một dòng laptop cùng hãng có sẵn trong assets (đổi được ở màn hình Sản phẩm)."""
    th = _chuan_hang(hang)
    for dm in db.DONG_MAY:
        if dm.get("hang") == th:
            for mau in dm.get("mau", []):
                p = f"assets/san_pham/{dm['ma']}_{db.MA_MAU.get(mau, 'D')}.png"
                if (db.GOC / p).exists():
                    return p
    return None


# ---------------------------------------------------------------- 1. nhập kho từ thu mua
def nhap_kho_tu_thu_mua(conn, yc, nguoi_dung_id=None, thoi_gian=None):
    """Gọi khi chốt "Đã thu mua". Trả về (mã máy cũ, serial)."""
    ten = " ".join(x for x in [(yc["hang"] or "").strip(), (yc["mau_may"] or "").strip()] if x) or yc["loai_thiet_bi"]
    tinh_trang = (yc["ket_qua_kiem_tra"] or "").strip() or "; ".join(
        f"{k}: {yc[c]}" for k, c in [("Màn hình", "man_hinh"), ("Ngoại hình", "ngoai_hinh"), ("Pin", "pin"),
                                     ("Hoạt động", "hoat_dong")] if yc[c] not in (None, ""))
    so = _sinh_serial(conn, yc["hang"])
    cur = conn.execute("""INSERT INTO may_cu (so_serial, yeu_cau_dinh_gia_id, chi_nhanh_id, ten, hang, cau_hinh, tinh_trang,
                          gia_thu_mua, trang_thai, ngay_nhap) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                       (so, yc["id"], yc["chi_nhanh_id"], ten, yc["hang"], yc["cau_hinh"], tinh_trang,
                        yc["gia_chinh_thuc"] or 0, TT_CHO, thoi_gian or db.bay_gio()))
    ma = db.tao_ma(conn, "may_cu", "MC", cur.lastrowid, 4)
    if nguoi_dung_id:
        db.ghi_nhat_ky(conn, nguoi_dung_id, "Nhập kho máy cũ", ma, f"{ten} – serial {so} – từ {yc['ma']}")
    return ma, so


# ---------------------------------------------------------------- danh sách / chi tiết
_SQL = """SELECT mc.*, cn.ten AS chi_nhanh, yc.ma AS ma_thu_mua, yc.ho_ten AS nguoi_ban, kd.ho_ten AS nguoi_kiem_dinh,
                 d.ma AS ma_don_ban,
                 (SELECT ct.don_gia FROM chi_tiet_don_hang ct WHERE ct.don_hang_id = mc.don_hang_id
                    AND ct.san_pham_id = mc.san_pham_id) AS gia_ban_thuc_te
          FROM may_cu mc LEFT JOIN chi_nhanh cn ON cn.id = mc.chi_nhanh_id
          LEFT JOIN yeu_cau_dinh_gia yc ON yc.id = mc.yeu_cau_dinh_gia_id
          LEFT JOIN nguoi_dung kd ON kd.id = mc.nguoi_kiem_dinh_id
          LEFT JOIN don_hang d ON d.id = mc.don_hang_id"""


def _bo_sung(r):
    d = dict(r)
    d["von"] = (d["gia_thu_mua"] or 0) + (d["chi_phi_tan_trang"] or 0)
    d["thu_ve"] = d["gia_ban_thuc_te"] if d["trang_thai"] == TT_DA_BAN else \
        d["gia_thanh_ly"] if d["trang_thai"] == TT_TL else None
    d["lai_lo"] = None if d["thu_ve"] is None else d["thu_ve"] - d["von"]
    d["gia_goi_y"] = gia_de_xuat(d["gia_thu_mua"], d["chi_phi_tan_trang"], d["phan_loai"])
    d["phan_loai_mo_ta"] = PHAN_LOAI.get(d["phan_loai"] or "", "Chưa kiểm định")
    return d


def ds_may_cu(user, trang_thai=None, tu_khoa=""):
    kiem_tra_quyen(user, "xem_may_cu")
    pv = pham_vi_chi_nhanh(user)
    sql, ts = _SQL + " WHERE 1=1", []
    if pv is not None:
        sql += " AND mc.chi_nhanh_id = ?"
        ts.append(pv)
    if trang_thai:
        sql += " AND mc.trang_thai = ?"
        ts.append(trang_thai)
    if (tu_khoa or "").strip():
        sql += " AND (mc.ma LIKE ? OR mc.so_serial LIKE ? OR mc.ten LIKE ? OR yc.ma LIKE ?)"
        ts += [f"%{tu_khoa.strip()}%"] * 4
    with db.ket_noi() as conn:
        return [_bo_sung(r) for r in conn.execute(sql + " ORDER BY mc.id DESC", ts).fetchall()]


def chi_tiet(may_id):
    with db.ket_noi() as conn:
        r = conn.execute(_SQL + " WHERE mc.id = ?", (may_id,)).fetchone()
    if r is None:
        raise ValueError("Không tìm thấy máy cũ.")
    return _bo_sung(r)


def _lay(conn, user, may_id):
    r = conn.execute("SELECT * FROM may_cu WHERE id=?", (may_id,)).fetchone()
    if r is None:
        raise ValueError("Không tìm thấy máy cũ.")
    pv = pham_vi_chi_nhanh(user)
    if pv is not None and r["chi_nhanh_id"] != pv:
        raise PermissionError("Máy này thuộc kho máy cũ của chi nhánh khác.")
    return r


# ---------------------------------------------------------------- 2. tân trang & kiểm định
def tan_trang(user, may_id, chi_phi, phan_loai, ghi_chu="", tinh_trang=""):
    kiem_tra_quyen(user, "tan_trang_may_cu")
    chi_phi = _so(chi_phi or 0, "Chi phí tân trang")
    phan_loai = (phan_loai or "").strip().upper()[:1]
    if phan_loai not in PHAN_LOAI:
        raise ValueError("Chọn phân loại máy A, B hoặc C.")
    with db.ket_noi() as conn:
        r = _lay(conn, user, may_id)
        if r["trang_thai"] not in (TT_CHO, TT_KD):
            raise ValueError(f"Máy đang ở trạng thái \"{r['trang_thai']}\", không ghi tân trang được.")
        conn.execute("""UPDATE may_cu SET chi_phi_tan_trang=?, phan_loai=?, ghi_chu_tan_trang=?,
                        tinh_trang=COALESCE(NULLIF(?, ''), tinh_trang), nguoi_kiem_dinh_id=?, ngay_kiem_dinh=?,
                        trang_thai=? WHERE id=?""",
                     (chi_phi, phan_loai, (ghi_chu or "").strip(), (tinh_trang or "").strip(), user["id"],
                      db.bay_gio(), TT_KD, may_id))
        db.ghi_nhat_ky(conn, user["id"], "Tân trang & kiểm định máy cũ", r["ma"],
                       f"Loại {phan_loai}, chi phí {chi_phi:,} đ".replace(",", "."))
        return gia_de_xuat(r["gia_thu_mua"], chi_phi, phan_loai)


# ---------------------------------------------------------------- 3. đăng bán lên cửa hàng
def dang_ban(user, may_id, gia_ban, bao_hanh_thang=BAO_HANH_MAC_DINH):
    """Đăng bán (hoặc đổi giá khi đang bán). Máy được tạo thành sản phẩm danh mục "Laptop cũ", tồn kho 1."""
    kiem_tra_quyen(user, "dang_ban_may_cu")
    gia_ban = _so(gia_ban, "Giá bán", 100_000)
    bh = _so(bao_hanh_thang, "Bảo hành (tháng)", 0)
    if bh > 24:
        raise ValueError("Bảo hành máy cũ tối đa 24 tháng.")
    with db.ket_noi() as conn:
        r = _lay(conn, user, may_id)
        if r["trang_thai"] not in (TT_KD, TT_BAN):
            raise ValueError("Chỉ đăng bán máy đã tân trang & kiểm định (trạng thái Đã kiểm định).")
        sp_id = _dang_ban_conn(conn, r, gia_ban, bh)
        db.ghi_nhat_ky(conn, user["id"], "Đăng bán máy cũ" if not r["san_pham_id"] else "Đổi giá máy cũ", r["ma"],
                       f"Giá {gia_ban:,} đ, vốn {r['gia_thu_mua'] + r['chi_phi_tan_trang']:,} đ, BH {bh} tháng"
                       .replace(",", "."))
        return sp_id


def _dang_ban_conn(conn, r, gia_ban, bh, thoi_gian=None):
    von = r["gia_thu_mua"] + r["chi_phi_tan_trang"]
    ten_sp = f"[Máy cũ – loại {r['phan_loai']}] {r['ten']}" + (f" {r['cau_hinh']}" if r["cau_hinh"] else "")
    thong_so = "; ".join(x for x in [f"Cấu hình: {r['cau_hinh']}" if r["cau_hinh"] else "",
                                     f"Tình trạng: {r['tinh_trang']}" if r["tinh_trang"] else "",
                                     PHAN_LOAI[r["phan_loai"]],
                                     f"Đã tân trang: {r['ghi_chu_tan_trang']}" if r["ghi_chu_tan_trang"] else "",
                                     f"Serial {r['so_serial']}"] if x)
    if r["san_pham_id"]:                       # đang bán → đổi giá / bảo hành
        conn.execute("UPDATE san_pham SET gia_ban=?, gia_von=?, bao_hanh_thang=?, thong_so=? WHERE id=?",
                     (gia_ban, von, bh, thong_so, r["san_pham_id"]))
        sp_id = r["san_pham_id"]
    else:
        cur = conn.execute("""INSERT INTO san_pham (ma_sku, ten, danh_muc, thuong_hieu, gia_ban, gia_von,
                              bao_hanh_thang, thong_so, nhu_cau, dang_ban, anh, dong_may, ten_dong)
                              VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)""",
                           (r["ma"], ten_sp, DANH_MUC_CU, _chuan_hang(r["hang"]) or (r["hang"] or ""), gia_ban,
                            von, bh, thong_so, "", _anh_theo_hang(r["hang"]), r["ma"], ten_sp))
        sp_id = cur.lastrowid
        for cn in [x["id"] for x in conn.execute("SELECT id FROM chi_nhanh").fetchall()]:
            conn.execute("INSERT INTO ton_kho (chi_nhanh_id, san_pham_id, so_luong, muc_toi_thieu) VALUES (?, ?, ?, 0)",
                         (cn, sp_id, 1 if cn == r["chi_nhanh_id"] else 0))
        conn.execute("""INSERT INTO may_serial (so_serial, san_pham_id, chi_nhanh_id, trang_thai, ngay_nhap, ghi_chu)
                        VALUES (?, ?, ?, ?, ?, ?)""",
                     (r["so_serial"], sp_id, r["chi_nhanh_id"], serial.TRONG_KHO, r["ngay_nhap"], f"Máy cũ {r['ma']}"))
    conn.execute("""UPDATE may_cu SET gia_ban=?, bao_hanh_thang=?, san_pham_id=?, trang_thai=?,
                    ngay_dang_ban=COALESCE(ngay_dang_ban, ?) WHERE id=?""",
                 (gia_ban, bh, sp_id, TT_BAN, thoi_gian or db.bay_gio(), r["id"]))
    return sp_id


# ---------------------------------------------------------------- 4. thanh lý
def thanh_ly(user, may_id, hinh_thuc, gia_thu_ve, ly_do):
    kiem_tra_quyen(user, "dang_ban_may_cu")
    if hinh_thuc not in HINH_THUC_TL:
        raise ValueError("Chọn hình thức thanh lý: " + " / ".join(HINH_THUC_TL))
    gia = _so(gia_thu_ve or 0, "Số tiền thu về")
    ly_do = (ly_do or "").strip()
    if not ly_do:
        raise ValueError("Ghi lý do thanh lý (vd. hỏng mainboard, sửa không có lãi).")
    with db.ket_noi() as conn:
        r = _lay(conn, user, may_id)
        if r["trang_thai"] in (TT_DA_BAN, TT_TL):
            raise ValueError(f"Máy đang ở trạng thái \"{r['trang_thai']}\".")
        if r["san_pham_id"]:                       # đang đăng bán → gỡ khỏi cửa hàng, đưa serial ra khỏi kho
            ms = conn.execute("SELECT trang_thai FROM may_serial WHERE so_serial=?", (r["so_serial"],)).fetchone()
            if ms and ms["trang_thai"] != serial.TRONG_KHO:
                raise ValueError("Máy đang nằm trong một đơn hàng, không thanh lý được.")
            conn.execute("UPDATE san_pham SET dang_ban=0 WHERE id=?", (r["san_pham_id"],))
            conn.execute("UPDATE ton_kho SET so_luong=0 WHERE san_pham_id=?", (r["san_pham_id"],))
            conn.execute("UPDATE may_serial SET trang_thai=?, ghi_chu=? WHERE so_serial=?",
                         (serial.DA_XUAT, f"Thanh lý – {hinh_thuc}", r["so_serial"]))
        conn.execute("""UPDATE may_cu SET trang_thai=?, hinh_thuc_thanh_ly=?, gia_thanh_ly=?, ly_do_thanh_ly=?,
                        ngay_thanh_ly=? WHERE id=?""", (TT_TL, hinh_thuc, gia, ly_do, db.bay_gio(), may_id))
        von = r["gia_thu_mua"] + r["chi_phi_tan_trang"]
        db.ghi_nhat_ky(conn, user["id"], "Thanh lý máy cũ", r["ma"],
                       f"{hinh_thuc}: thu {gia:,} đ, lãi/lỗ {gia - von:,} đ – {ly_do}".replace(",", "."))


# ---------------------------------------------------------------- đồng bộ khi bán / hủy đơn (gọi từ serial.py)
def dong_bo_khi_ban(conn, ds_serial, don_hang_id, thoi_gian):
    for so in ds_serial:
        r = conn.execute("SELECT id, san_pham_id FROM may_cu WHERE so_serial=?", (so,)).fetchone()
        if r:
            conn.execute("UPDATE may_cu SET trang_thai=?, don_hang_id=?, ngay_ban=? WHERE id=?",
                         (TT_DA_BAN, don_hang_id, thoi_gian, r["id"]))
            conn.execute("UPDATE san_pham SET dang_ban=0 WHERE id=?", (r["san_pham_id"],))


def dong_bo_khi_hoan(conn, ds_serial):
    for so in ds_serial:
        r = conn.execute("SELECT id, san_pham_id FROM may_cu WHERE so_serial=?", (so,)).fetchone()
        if r:
            conn.execute("UPDATE may_cu SET trang_thai=?, don_hang_id=NULL, ngay_ban=NULL WHERE id=?", (TT_BAN, r["id"]))
            conn.execute("UPDATE san_pham SET dang_ban=1 WHERE id=?", (r["san_pham_id"],))


# ---------------------------------------------------------------- 5. thu cũ đổi mới
def tinh_thu_cu(conn, ma_phieu, items, dien_thoai=None):
    """items: list (san_pham_id, so_luong). Trả về dict {yc_id, ma, gia_may_cu, tro_gia, mo_ta} hoặc báo lỗi."""
    from core.shop import tro_gia_thu_cu
    ma_phieu = (ma_phieu or "").strip().upper()
    yc = conn.execute("SELECT * FROM yeu_cau_dinh_gia WHERE ma=?", (ma_phieu,)).fetchone()
    if yc is None:
        raise ValueError(f"Không có phiếu thu máy cũ {ma_phieu}.")
    if yc["trang_thai"] != "Đã thu mua" or yc["thanh_toan_thu_mua"] != TT_THU_MUA_DOI_MOI:
        raise ValueError(f"Phiếu {ma_phieu} không phải phiếu thu cũ đổi mới đã chốt (khách chọn nhận tiền mặt "
                         "hoặc giao dịch chưa hoàn tất).")
    if yc["don_hang_doi_id"]:
        raise ValueError(f"Phiếu {ma_phieu} đã được dùng cho một đơn hàng khác.")
    if dien_thoai is not None and "".join(dien_thoai.split()) != yc["dien_thoai"]:
        raise ValueError("Phiếu thu cũ đổi mới này thuộc về số điện thoại khác.")
    gia_moi = []
    for sp_id, _sl in items:
        sp = conn.execute("SELECT gia_ban, danh_muc FROM san_pham WHERE id=?", (sp_id,)).fetchone()
        if sp and sp["danh_muc"] != DANH_MUC_CU:
            gia_moi.append(sp["gia_ban"])
    if not gia_moi:
        raise ValueError("Thu cũ đổi mới chỉ áp dụng khi mua laptop mới.")
    tro_gia = tro_gia_thu_cu(max(gia_moi))
    return {"yc_id": yc["id"], "ma": ma_phieu, "gia_may_cu": yc["gia_chinh_thuc"] or 0, "tro_gia": tro_gia,
            "mo_ta": f"Thu cũ đổi mới {ma_phieu}: máy cũ {yc['gia_chinh_thuc'] or 0:,} đ + trợ giá {tro_gia:,} đ"
                     .replace(",", ".")}


def gan_phieu(conn, yc_id, don_id):
    conn.execute("UPDATE yeu_cau_dinh_gia SET don_hang_doi_id=? WHERE id=?", (don_id, yc_id))


def giai_phong_phieu(conn, don_id):
    """Hủy đơn → phiếu thu cũ đổi mới dùng lại được."""
    conn.execute("UPDATE yeu_cau_dinh_gia SET don_hang_doi_id=NULL WHERE don_hang_doi_id=?", (don_id,))


def ds_phieu_con_han(dien_thoai=None):
    """Các phiếu thu cũ đổi mới chưa dùng (lọc theo SĐT nếu có)."""
    sql = """SELECT ma, ho_ten, dien_thoai, hang, mau_may, gia_chinh_thuc FROM yeu_cau_dinh_gia
             WHERE trang_thai = 'Đã thu mua' AND thanh_toan_thu_mua = ? AND don_hang_doi_id IS NULL"""
    ts = [TT_THU_MUA_DOI_MOI]
    if dien_thoai:
        sql += " AND dien_thoai = ?"
        ts.append(dien_thoai)
    with db.ket_noi() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY id", ts).fetchall()]


# ---------------------------------------------------------------- 6. báo cáo lãi / lỗ
def bao_cao_lai_lo(user):
    ds = ds_may_cu(user)
    xong = [d for d in ds if d["lai_lo"] is not None]
    ton = [d for d in ds if d["trang_thai"] in (TT_CHO, TT_KD, TT_BAN)]
    return {
        "may": xong,
        "so_da_ban": sum(1 for d in xong if d["trang_thai"] == TT_DA_BAN),
        "so_thanh_ly": sum(1 for d in xong if d["trang_thai"] == TT_TL),
        "tong_von": sum(d["von"] for d in xong),
        "tong_thu": sum(d["thu_ve"] for d in xong),
        "tong_lai": sum(d["lai_lo"] for d in xong),
        "so_ton": len(ton),
        "von_ton": sum(d["von"] for d in ton),
        "theo_loai": {pl: sum(d["lai_lo"] for d in xong if d["phan_loai"] == pl) for pl in PHAN_LOAI},
    }


def xem_truoc_thu_cu(ma_phieu, items, dien_thoai=None):
    """Xem trước phiếu thu cũ đổi mới cho giỏ hàng (không ghi gì)."""
    with db.ket_noi() as conn:
        return tinh_thu_cu(conn, ma_phieu, items, dien_thoai)
