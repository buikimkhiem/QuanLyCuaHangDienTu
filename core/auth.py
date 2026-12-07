"""
core/auth.py - FR-01: Tài khoản và phân quyền.
NFR-03: chỉ người được cấp quyền mới truy cập chức năng / dữ liệu tương ứng.
NFR-04: mật khẩu được băm bằng PBKDF2-SHA256 có muối (salt), không lưu mật khẩu gốc.
"""
import hashlib
import hmac
import os
from core import db
from core.db import QUAN_TRI, CHU_CHUOI, QUAN_LY_CN, BAN_HANG, KHO, KY_THUAT

SO_VONG_BAM = 100_000

# ---------------- Quyền thao tác (BR-06) ----------------
QUYEN = {
    "ban_hang":           {BAN_HANG, QUAN_LY_CN},
    "xu_ly_don_online":   {BAN_HANG, QUAN_LY_CN, CHU_CHUOI},
    "xac_nhan_thanh_toan": {CHU_CHUOI},                       # tiền về tài khoản của chủ chuỗi → chủ chuỗi đối soát
    "xem_bao_no":         {QUAN_LY_CN, CHU_CHUOI},
    "huy_don":            {QUAN_LY_CN, CHU_CHUOI},
    "sua_san_pham":       {CHU_CHUOI, QUAN_LY_CN},
    "giao_dich_kho":      {KHO, QUAN_LY_CN},
    "quan_ly_khach_hang": {BAN_HANG, QUAN_LY_CN, CHU_CHUOI},
    "kiem_tra_thiet_bi":  {KY_THUAT, QUAN_LY_CN},
    "duyet_gia_thu_mua":  {QUAN_LY_CN, CHU_CHUOI},          # BR-02
    "xem_may_cu":         {KHO, KY_THUAT, QUAN_LY_CN, CHU_CHUOI},
    "tan_trang_may_cu":   {KY_THUAT, QUAN_LY_CN},           # kỹ thuật viên ghi chi phí sửa, phân loại A/B/C
    "dang_ban_may_cu":    {QUAN_LY_CN, CHU_CHUOI},          # quyết định giá bán / thanh lý
    "tiep_nhan_dich_vu":  {BAN_HANG, KY_THUAT, QUAN_LY_CN},
    "cap_nhat_dich_vu":   {KY_THUAT, QUAN_LY_CN},
    "tao_khuyen_mai":     {QUAN_LY_CN, CHU_CHUOI},
    "duyet_khuyen_mai":   {CHU_CHUOI},                       # AC-08.3
    "xu_ly_phan_hoi":     {QUAN_LY_CN, CHU_CHUOI},
    "quan_ly_tai_khoan":  {QUAN_TRI},
    "xem_nhat_ky":        {QUAN_TRI, CHU_CHUOI},
    "xem_toan_chuoi":     {QUAN_TRI, CHU_CHUOI},
    "cai_dat":            {QUAN_TRI, CHU_CHUOI},             # tài khoản nhận tiền
}

# ---------------- Màn hình được phép theo vai trò ----------------
MAN_HINH = {
    QUAN_TRI:   ["tong_quan", "tai_khoan", "nhat_ky", "cai_dat"],
    CHU_CHUOI:  ["tong_quan", "bao_cao", "don_online", "bao_no", "tra_gop", "don_hang", "san_pham", "ton_kho", "khach_hang",
                 "thu_mua", "may_cu", "dich_vu", "khuyen_mai", "phan_hoi", "nhat_ky", "cai_dat"],
    QUAN_LY_CN: ["tong_quan", "ban_hang", "don_online", "bao_no", "tra_gop", "don_hang", "tro_ly_ai", "san_pham", "ton_kho", "khach_hang",
                 "thu_mua", "may_cu", "dich_vu", "khuyen_mai", "phan_hoi", "bao_cao"],
    BAN_HANG:   ["tong_quan", "ban_hang", "don_online", "don_hang", "tro_ly_ai", "san_pham", "khach_hang", "dich_vu"],
    KHO:        ["tong_quan", "ton_kho", "may_cu", "san_pham"],
    KY_THUAT:   ["tong_quan", "thu_mua", "may_cu", "dich_vu", "tro_ly_ai", "san_pham"],
}


def bam_mat_khau(mat_khau, muoi=None):
    muoi = muoi or os.urandom(16).hex()
    h = hashlib.pbkdf2_hmac("sha256", mat_khau.encode("utf-8"), bytes.fromhex(muoi), SO_VONG_BAM).hex()
    return h, muoi


def co_quyen(user, quyen):
    return user is not None and user["vai_tro"] in QUYEN.get(quyen, set())


def kiem_tra_quyen(user, quyen):
    if not co_quyen(user, quyen):
        raise PermissionError("Bạn không có quyền thực hiện thao tác này.")


def pham_vi_chi_nhanh(user):
    """Trả về None nếu được xem toàn chuỗi, ngược lại là id chi nhánh của người dùng."""
    return None if co_quyen(user, "xem_toan_chuoi") else user["chi_nhanh_id"]


def dang_nhap(ten_dang_nhap, mat_khau):
    ten_dang_nhap = (ten_dang_nhap or "").strip()
    if not ten_dang_nhap or not mat_khau:
        raise ValueError("Vui lòng nhập tên đăng nhập và mật khẩu.")
    with db.ket_noi() as conn:
        r = conn.execute("""SELECT nd.*, cn.ten AS ten_chi_nhanh FROM nguoi_dung nd
                            LEFT JOIN chi_nhanh cn ON cn.id = nd.chi_nhanh_id
                            WHERE ten_dang_nhap = ?""", (ten_dang_nhap,)).fetchone()
        if r is None or not hmac.compare_digest(bam_mat_khau(mat_khau, r["muoi"])[0], r["mat_khau_hash"]):
            db.ghi_nhat_ky(conn, None, "Đăng nhập thất bại", ten_dang_nhap)
            raise ValueError("Sai tên đăng nhập hoặc mật khẩu.")
        if not r["hoat_dong"]:
            raise ValueError("Tài khoản đã bị khóa. Liên hệ quản trị viên.")
        db.ghi_nhat_ky(conn, r["id"], "Đăng nhập", ten_dang_nhap)
        user = dict(r)
        user.pop("mat_khau_hash"), user.pop("muoi")
        return user


# ---------------- Quản lý tài khoản (chỉ Quản trị viên) ----------------
def ds_tai_khoan(user):
    kiem_tra_quyen(user, "quan_ly_tai_khoan")
    with db.ket_noi() as conn:
        return conn.execute("""SELECT nd.id, nd.ten_dang_nhap, nd.ho_ten, nd.vai_tro, nd.hoat_dong,
                               COALESCE(cn.ten, 'Toàn chuỗi') AS chi_nhanh
                               FROM nguoi_dung nd LEFT JOIN chi_nhanh cn ON cn.id = nd.chi_nhanh_id
                               ORDER BY nd.id""").fetchall()


def tao_tai_khoan(user, ten_dang_nhap, ho_ten, vai_tro, chi_nhanh_id, mat_khau):
    kiem_tra_quyen(user, "quan_ly_tai_khoan")
    ten_dang_nhap, ho_ten = (ten_dang_nhap or "").strip(), (ho_ten or "").strip()
    if not ten_dang_nhap or not ho_ten:
        raise ValueError("Tên đăng nhập và họ tên là bắt buộc.")
    if vai_tro not in db.DS_VAI_TRO:
        raise ValueError("Vai trò không hợp lệ.")
    if len(mat_khau or "") < 6:
        raise ValueError("Mật khẩu phải có ít nhất 6 ký tự.")
    if vai_tro in (QUAN_LY_CN, BAN_HANG, KHO, KY_THUAT) and not chi_nhanh_id:
        raise ValueError("Vai trò này phải gắn với một chi nhánh.")
    if vai_tro in (QUAN_TRI, CHU_CHUOI):
        chi_nhanh_id = None
    h, m = bam_mat_khau(mat_khau)
    with db.ket_noi() as conn:
        if conn.execute("SELECT 1 FROM nguoi_dung WHERE ten_dang_nhap=?", (ten_dang_nhap,)).fetchone():
            raise ValueError("Tên đăng nhập đã tồn tại.")
        conn.execute("INSERT INTO nguoi_dung (ten_dang_nhap, mat_khau_hash, muoi, ho_ten, vai_tro, chi_nhanh_id) "
                     "VALUES (?, ?, ?, ?, ?, ?)", (ten_dang_nhap, h, m, ho_ten, vai_tro, chi_nhanh_id))
        db.ghi_nhat_ky(conn, user["id"], "Tạo tài khoản", ten_dang_nhap, vai_tro)


def doi_trang_thai_tai_khoan(user, tk_id):
    kiem_tra_quyen(user, "quan_ly_tai_khoan")
    if int(tk_id) == user["id"]:
        raise ValueError("Không thể tự khóa tài khoản của chính mình.")
    with db.ket_noi() as conn:
        conn.execute("UPDATE nguoi_dung SET hoat_dong = 1 - hoat_dong WHERE id=?", (tk_id,))
        r = conn.execute("SELECT ten_dang_nhap, hoat_dong FROM nguoi_dung WHERE id=?", (tk_id,)).fetchone()
        db.ghi_nhat_ky(conn, user["id"], "Mở khóa tài khoản" if r["hoat_dong"] else "Khóa tài khoản",
                       r["ten_dang_nhap"])


def dat_lai_mat_khau(user, tk_id, mat_khau_moi):
    kiem_tra_quyen(user, "quan_ly_tai_khoan")
    if len(mat_khau_moi or "") < 6:
        raise ValueError("Mật khẩu phải có ít nhất 6 ký tự.")
    h, m = bam_mat_khau(mat_khau_moi)
    with db.ket_noi() as conn:
        conn.execute("UPDATE nguoi_dung SET mat_khau_hash=?, muoi=? WHERE id=?", (h, m, tk_id))
        db.ghi_nhat_ky(conn, user["id"], "Đặt lại mật khẩu", f"Tài khoản #{tk_id}")


def doi_mat_khau(user, mat_khau_cu, mat_khau_moi):
    with db.ket_noi() as conn:
        r = conn.execute("SELECT mat_khau_hash, muoi FROM nguoi_dung WHERE id=?", (user["id"],)).fetchone()
        if bam_mat_khau(mat_khau_cu, r["muoi"])[0] != r["mat_khau_hash"]:
            raise ValueError("Mật khẩu hiện tại không đúng.")
        if len(mat_khau_moi or "") < 6:
            raise ValueError("Mật khẩu mới phải có ít nhất 6 ký tự.")
        h, m = bam_mat_khau(mat_khau_moi)
        conn.execute("UPDATE nguoi_dung SET mat_khau_hash=?, muoi=? WHERE id=?", (h, m, user["id"]))
        db.ghi_nhat_ky(conn, user["id"], "Đổi mật khẩu", user["ten_dang_nhap"])
