"""
core/db.py - Cơ sở dữ liệu (Yêu cầu dữ liệu, mục 6.6 và ER Diagram trong báo cáo).

CSDL chính là SQL Server (database CuaHangAI). Cấu hình kết nối trong file .env, xem core/csdl.py.
SQLite chỉ dùng cho: bản sao dự phòng đồng bộ với SQL Server (core/dong_bo.py), file nguồn khi chuyển dữ liệu
(tools/xuat_sql_server.py) và chế độ chạy độc lập DB_LOAI=sqlite trên máy không có SQL Server.
Lược đồ bảng bên dưới viết một lần; công cụ core/chuyen_sqlserver.py đổi sang kiểu dữ liệu SQL Server
(INT IDENTITY, NVARCHAR, DATETIME2, BIGINT...) khi tạo database.
"""
import re
import sqlite3
import random
from datetime import datetime, timedelta
from pathlib import Path

from core import csdl

GOC = Path(__file__).resolve().parent.parent
THU_MUC_DATA = GOC / "data"
THU_MUC_ANH = THU_MUC_DATA / "anh_san_pham"          # ảnh do người dùng tải lên
DB_FILE = THU_MUC_DATA / "cuahang.db"
PHIEN_BAN_CSDL = 8

# --------------------------------------------------------------------------
# Vai trò người dùng (Actor trong Use Case Diagram, mục 7.2)
# --------------------------------------------------------------------------
QUAN_TRI = "Quản trị viên"
CHU_CHUOI = "Chủ chuỗi"
QUAN_LY_CN = "Quản lý chi nhánh"
BAN_HANG = "Nhân viên bán hàng"
KHO = "Nhân viên kho"
KY_THUAT = "Nhân viên kỹ thuật"
DS_VAI_TRO = [QUAN_TRI, CHU_CHUOI, QUAN_LY_CN, BAN_HANG, KHO, KY_THUAT]

PHI_GIAO = 30_000
TY_LE_BAO_HIEM = 0.005           # bảo hiểm đơn hàng: 0,5% giá trị hàng (sau giảm giá)
MIEN_PHI_GIAO_TU = 5_000_000
PT_TRA_GOP = "Trả góp tại cửa hàng (trả trước 40%, 12 tháng)"
PT_DOI_TAC = "Trả sau qua đối tác tài chính"
PT_THE_CU = "Trả góp 0% qua thẻ tín dụng (12 tháng)"      # chỉ còn ở dữ liệu đơn cũ
PHUONG_THUC_ONLINE = ["Thanh toán khi nhận hàng (COD)", "Chuyển khoản qua mã QR (VietQR)", PT_TRA_GOP, PT_DOI_TAC]
NHAN_XET_MAU = {
    5: ["Sản phẩm đúng mô tả, đóng gói cẩn thận.", "Máy chạy mượt, rất hài lòng!", "Giao hàng nhanh, shop tư vấn nhiệt tình.",
        "Chất lượng tốt so với giá tiền.", "Hàng chính hãng, bảo hành rõ ràng."],
    4: ["Sản phẩm tốt, giao hơi chậm một chút.", "Dùng ổn, đáng tiền.", "Hàng đẹp, hộp hơi móp nhẹ."],
    3: ["Tạm ổn, chưa có gì nổi bật.", "Dùng được, giá hơi cao."],
    2: ["Giao hàng chậm hơn dự kiến.", "Sản phẩm không như kỳ vọng."],
    1: ["Không hài lòng."],
}

# Tài khoản nhận tiền mặc định (lấy từ mã "QR nhận tiền" MB Bank của nhóm; đổi trong "Cài đặt thanh toán & QR")
CAU_HINH_MAC_DINH = {"ngan_hang": "MB Bank", "so_tai_khoan": "0819950904", "ten_tai_khoan": "NGUYEN TRONG NGUYEN"}

DANH_MUC = ["Laptop văn phòng - học tập", "Laptop gaming", "Laptop đồ họa - kỹ thuật", "Laptop mỏng nhẹ cao cấp"]
THUONG_HIEU = ["Apple", "Dell", "HP", "Lenovo", "ASUS", "Acer", "MSI"]
NHU_CAU = ["văn phòng", "học tập", "gaming", "đồ họa", "lập trình", "mỏng nhẹ"]


def bay_gio():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hom_nay():
    return datetime.now().strftime("%Y-%m-%d")


def ket_noi():
    """Mở kết nối tới CSDL đang cấu hình (SQL Server hoặc SQLite). Dùng:  with db.ket_noi() as conn: ..."""
    THU_MUC_DATA.mkdir(exist_ok=True)
    return csdl.mo_ket_noi(DB_FILE)


def _ket_noi_sqlite(file=None):
    conn = sqlite3.connect(file or DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def phai_tra(d):
    """Số tiền khách còn phải trả cho đơn: tiền hàng sau giảm + phí giao + bảo hiểm − giá máy cũ thu đổi."""
    g = (lambda k: d[k] if k in d.keys() else 0) if hasattr(d, "keys") else (lambda k: 0)
    return (g("tong_tien") or 0) + (g("phi_van_chuyen") or 0) + (g("phi_bao_hiem") or 0) - (g("tru_thu_cu") or 0)


def dat_cau_hinh(conn, khoa, gia_tri):
    """Ghi một khóa cấu hình (thay cho INSERT OR REPLACE – chạy được cả SQL Server và SQLite)."""
    if conn.execute("UPDATE cau_hinh SET gia_tri=? WHERE khoa=?", (gia_tri, khoa)).rowcount == 0:
        conn.execute("INSERT INTO cau_hinh (khoa, gia_tri) VALUES (?, ?)", (khoa, gia_tri))


SCHEMA = """
CREATE TABLE IF NOT EXISTS chi_nhanh (            -- Store
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ma TEXT UNIQUE NOT NULL,
    ten TEXT NOT NULL,
    dia_chi TEXT,
    dien_thoai TEXT
);
CREATE TABLE IF NOT EXISTS nguoi_dung (           -- User, Role
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ten_dang_nhap TEXT UNIQUE NOT NULL,
    mat_khau_hash TEXT NOT NULL,
    muoi TEXT NOT NULL,
    ho_ten TEXT NOT NULL,
    vai_tro TEXT NOT NULL,
    chi_nhanh_id INTEGER REFERENCES chi_nhanh(id),
    hoat_dong INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS nha_cung_cap (         -- NhaCungCap
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ma TEXT UNIQUE NOT NULL,
    ten TEXT NOT NULL,
    lien_he TEXT
);
CREATE TABLE IF NOT EXISTS san_pham (             -- Product, ProductCategory
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ma_sku TEXT UNIQUE NOT NULL,
    ten TEXT NOT NULL,
    danh_muc TEXT NOT NULL,
    thuong_hieu TEXT,
    gia_ban INTEGER NOT NULL CHECK (gia_ban >= 0),
    gia_von INTEGER NOT NULL DEFAULT 0,
    bao_hanh_thang INTEGER NOT NULL DEFAULT 12,
    thong_so TEXT,
    nhu_cau TEXT,
    nha_cung_cap_id INTEGER REFERENCES nha_cung_cap(id),
    dang_ban INTEGER NOT NULL DEFAULT 1,
    anh TEXT,                                      -- đường dẫn ảnh (tương đối so với thư mục dự án)
    dong_may TEXT,                                 -- mã dòng máy: các phiên bản cùng dòng gom vào 1 trang
    ten_dong TEXT,
    cpu TEXT, ram TEXT, ssd TEXT, gpu TEXT, man_hinh TEXT, mau TEXT,
    gia_niem_yet INTEGER                           -- giá gốc (gạch ngang), gia_ban là giá bán thực tế
);
CREATE TABLE IF NOT EXISTS ton_kho (              -- Inventory
    chi_nhanh_id INTEGER NOT NULL REFERENCES chi_nhanh(id),
    san_pham_id INTEGER NOT NULL REFERENCES san_pham(id),
    so_luong INTEGER NOT NULL DEFAULT 0 CHECK (so_luong >= 0),
    muc_toi_thieu INTEGER NOT NULL DEFAULT 3,
    PRIMARY KEY (chi_nhanh_id, san_pham_id)
);
CREATE TABLE IF NOT EXISTS giao_dich_kho (        -- StockTransaction
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    loai TEXT NOT NULL,
    chi_nhanh_id INTEGER NOT NULL REFERENCES chi_nhanh(id),
    san_pham_id INTEGER NOT NULL REFERENCES san_pham(id),
    so_luong INTEGER NOT NULL,
    ly_do TEXT,
    nguoi_dung_id INTEGER REFERENCES nguoi_dung(id),
    thoi_gian TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS khach_hang (           -- Customer
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ho_ten TEXT NOT NULL,
    dien_thoai TEXT UNIQUE NOT NULL,
    email TEXT,
    dia_chi TEXT,
    ngay_tao TEXT NOT NULL,
    mat_khau_hash TEXT,                            -- có khi khách đăng ký tài khoản mua online
    muoi TEXT,
    so_cccd TEXT                                   -- căn cước công dân (bắt buộc khi mua trả góp tại cửa hàng)
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_khach_cccd ON khach_hang (so_cccd);
CREATE TABLE IF NOT EXISTS khuyen_mai (           -- Promotion, Voucher
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ma_voucher TEXT UNIQUE NOT NULL,
    ten TEXT NOT NULL,
    phan_tram_giam INTEGER NOT NULL CHECK (phan_tram_giam BETWEEN 1 AND 100),
    giam_toi_da INTEGER NOT NULL DEFAULT 0,
    don_toi_thieu INTEGER NOT NULL DEFAULT 0,
    tu_ngay TEXT NOT NULL,
    den_ngay TEXT NOT NULL,
    trang_thai TEXT NOT NULL,
    nguoi_tao_id INTEGER REFERENCES nguoi_dung(id),
    nguoi_duyet_id INTEGER REFERENCES nguoi_dung(id),
    thoi_gian_duyet TEXT,
    loai TEXT NOT NULL DEFAULT 'Sự kiện',          -- Sự kiện | Người mới | Sinh viên (cách khách nhận voucher)
    so_luong INTEGER NOT NULL DEFAULT 0            -- số lượt phát tối đa, 0 = không giới hạn
);
CREATE TABLE IF NOT EXISTS don_hang (             -- Order, Payment
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ma TEXT UNIQUE,
    chi_nhanh_id INTEGER REFERENCES chi_nhanh(id),  -- đơn online chưa xác nhận: chưa có chi nhánh
    khach_hang_id INTEGER REFERENCES khach_hang(id),
    nhan_vien_id INTEGER REFERENCES nguoi_dung(id),
    thoi_gian TEXT NOT NULL,
    tam_tinh INTEGER NOT NULL,
    giam_gia INTEGER NOT NULL DEFAULT 0,
    tong_tien INTEGER NOT NULL,
    khuyen_mai_id INTEGER REFERENCES khuyen_mai(id),
    phuong_thuc_tt TEXT NOT NULL DEFAULT 'Tiền mặt',
    trang_thai TEXT NOT NULL DEFAULT 'Hoàn thành',
    ly_do_huy TEXT,
    kenh TEXT NOT NULL DEFAULT 'Tại quầy',         -- 'Tại quầy' | 'Online'
    hinh_thuc_nhan TEXT,                           -- 'Giao tận nơi' | 'Nhận tại cửa hàng'
    nguoi_nhan TEXT, sdt_nhan TEXT, dia_chi_nhan TEXT,
    phi_van_chuyen INTEGER NOT NULL DEFAULT 0,     -- không tính vào doanh thu (BR-07)
    ghi_chu TEXT,
    da_tru_kho INTEGER NOT NULL DEFAULT 1,
    thoi_gian_cap_nhat TEXT,
    trang_thai_tt TEXT,                            -- Chưa thanh toán | Chờ xác nhận chuyển khoản | Đã thanh toán | ...
    phi_bao_hiem INTEGER NOT NULL DEFAULT 0,       -- bảo hiểm đơn hàng (0,5%), không tính vào doanh thu
    ma_thu_cu TEXT,                                -- mã phiếu thu cũ đổi mới (DG...) đã dùng cho đơn
    tru_thu_cu INTEGER NOT NULL DEFAULT 0,         -- giá máy cũ trừ vào số tiền khách trả (vẫn tính doanh thu)
    tro_gia_thu_cu INTEGER NOT NULL DEFAULT 0      -- trợ giá thu cũ đổi mới (đã nằm trong giam_gia)
);
CREATE TABLE IF NOT EXISTS may_serial (           -- từng chiếc máy (DeviceUnit): đối chiếu khi bảo hành
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    so_serial TEXT UNIQUE NOT NULL,
    san_pham_id INTEGER NOT NULL REFERENCES san_pham(id),
    chi_nhanh_id INTEGER REFERENCES chi_nhanh(id),
    trang_thai TEXT NOT NULL,                      -- Trong kho | Đã bán | Đã xuất
    don_hang_id INTEGER REFERENCES don_hang(id),
    ngay_nhap TEXT NOT NULL,
    ngay_ban TEXT,
    ghi_chu TEXT
);
CREATE INDEX IF NOT EXISTS ix_serial_kho ON may_serial (san_pham_id, chi_nhanh_id, trang_thai);
CREATE INDEX IF NOT EXISTS ix_serial_don ON may_serial (don_hang_id);
CREATE TABLE IF NOT EXISTS cau_hinh (             -- cài đặt cửa hàng: tài khoản nhận tiền...
    khoa TEXT PRIMARY KEY,
    gia_tri TEXT
);
CREATE TABLE IF NOT EXISTS lich_su_don (          -- tiến trình đơn online
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    don_hang_id INTEGER NOT NULL REFERENCES don_hang(id),
    trang_thai TEXT NOT NULL,
    ghi_chu TEXT,
    nguoi_dung_id INTEGER REFERENCES nguoi_dung(id),
    thoi_gian TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS gio_hang (             -- Cart
    khach_hang_id INTEGER NOT NULL REFERENCES khach_hang(id),
    san_pham_id INTEGER NOT NULL REFERENCES san_pham(id),
    so_luong INTEGER NOT NULL CHECK (so_luong > 0),
    thoi_gian TEXT NOT NULL,
    PRIMARY KEY (khach_hang_id, san_pham_id)
);
CREATE TABLE IF NOT EXISTS danh_gia_sp (          -- ProductReview
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    san_pham_id INTEGER NOT NULL REFERENCES san_pham(id),
    khach_hang_id INTEGER REFERENCES khach_hang(id),
    don_hang_id INTEGER REFERENCES don_hang(id),
    so_sao INTEGER NOT NULL CHECK (so_sao BETWEEN 1 AND 5),
    noi_dung TEXT,
    ngay TEXT NOT NULL,
    UNIQUE (don_hang_id, san_pham_id)
);
CREATE TABLE IF NOT EXISTS chi_tiet_don_hang (    -- OrderDetail
    don_hang_id INTEGER NOT NULL REFERENCES don_hang(id),
    san_pham_id INTEGER NOT NULL REFERENCES san_pham(id),
    so_luong INTEGER NOT NULL CHECK (so_luong > 0),
    don_gia INTEGER NOT NULL,
    gia_von INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS yeu_cau_dinh_gia (     -- UsedDevice, ValuationRequest, ValuationAssessment
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ma TEXT UNIQUE,
    ho_ten TEXT NOT NULL,
    dien_thoai TEXT NOT NULL,
    chi_nhanh_id INTEGER REFERENCES chi_nhanh(id),
    loai_thiet_bi TEXT NOT NULL,
    hang TEXT, mau_may TEXT, cau_hinh TEXT,
    nam_mua INTEGER, gia_mua_moi INTEGER,
    man_hinh TEXT, ngoai_hinh TEXT, pin INTEGER, hoat_dong TEXT, phu_kien TEXT,
    gia_ai_min INTEGER, gia_ai_max INTEGER, giai_thich_ai TEXT,
    ngay_hen TEXT,
    trang_thai TEXT NOT NULL,
    ket_qua_kiem_tra TEXT, gia_de_xuat INTEGER, ky_thuat_vien_id INTEGER REFERENCES nguoi_dung(id),
    gia_chinh_thuc INTEGER, nguoi_duyet_id INTEGER REFERENCES nguoi_dung(id),
    ly_do_duyet TEXT, thoi_gian_duyet TEXT,
    ngay_tao TEXT NOT NULL,
    thanh_toan_thu_mua TEXT,                     -- 'Tiền mặt' | 'Thu cũ đổi mới' (khi đã thu mua)
    don_hang_doi_id INTEGER REFERENCES don_hang(id)   -- đơn máy mới đã dùng phiếu thu cũ đổi mới
);
CREATE TABLE IF NOT EXISTS may_cu (               -- UsedDeviceStock: kho máy cũ sau thu mua
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ma TEXT UNIQUE,
    so_serial TEXT UNIQUE NOT NULL,
    yeu_cau_dinh_gia_id INTEGER REFERENCES yeu_cau_dinh_gia(id),
    chi_nhanh_id INTEGER REFERENCES chi_nhanh(id),
    ten TEXT NOT NULL,
    hang TEXT, cau_hinh TEXT, tinh_trang TEXT,
    gia_thu_mua INTEGER NOT NULL DEFAULT 0 CHECK (gia_thu_mua >= 0),
    chi_phi_tan_trang INTEGER NOT NULL DEFAULT 0 CHECK (chi_phi_tan_trang >= 0),
    ghi_chu_tan_trang TEXT,
    phan_loai TEXT,                              -- A / B / C
    nguoi_kiem_dinh_id INTEGER REFERENCES nguoi_dung(id),
    ngay_kiem_dinh TEXT,
    gia_ban INTEGER, bao_hanh_thang INTEGER,
    san_pham_id INTEGER REFERENCES san_pham(id), -- tạo khi đăng bán lên cửa hàng (mục Laptop cũ)
    ngay_dang_ban TEXT,
    don_hang_id INTEGER REFERENCES don_hang(id), ngay_ban TEXT,
    hinh_thuc_thanh_ly TEXT, gia_thanh_ly INTEGER, ly_do_thanh_ly TEXT, ngay_thanh_ly TEXT,
    trang_thai TEXT NOT NULL,
    ngay_nhap TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS yeu_cau_dich_vu (      -- ServiceRequest, WarrantyRecord, RepairRecord
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ma TEXT UNIQUE,
    loai TEXT NOT NULL,
    ho_ten TEXT NOT NULL,
    dien_thoai TEXT NOT NULL,
    email TEXT,
    chi_nhanh_id INTEGER REFERENCES chi_nhanh(id),
    ma_don_hang TEXT,
    thiet_bi TEXT NOT NULL,
    so_serial TEXT,
    mo_ta_su_co TEXT NOT NULL,
    danh_gia_so_bo TEXT,
    trang_thai TEXT NOT NULL,
    ket_luan TEXT,
    chi_phi INTEGER,
    ky_thuat_vien_id INTEGER REFERENCES nguoi_dung(id),
    ngay_tao TEXT NOT NULL,
    ngay_cap_nhat TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lich_su_dich_vu (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    yeu_cau_id INTEGER NOT NULL REFERENCES yeu_cau_dich_vu(id),
    trang_thai TEXT NOT NULL,
    ghi_chu TEXT,
    nguoi_dung_id INTEGER REFERENCES nguoi_dung(id),
    thoi_gian TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS phan_hoi (             -- CustomerFeedback
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ho_ten TEXT NOT NULL,
    dien_thoai TEXT,
    chi_nhanh_id INTEGER REFERENCES chi_nhanh(id),
    so_sao INTEGER NOT NULL CHECK (so_sao BETWEEN 1 AND 5),
    noi_dung TEXT NOT NULL,
    ngay TEXT NOT NULL,
    trang_thai TEXT NOT NULL DEFAULT 'Mới',
    ghi_chu_xu_ly TEXT
);
CREATE TABLE IF NOT EXISTS nhat_ky (              -- AuditLog
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nguoi_dung_id INTEGER REFERENCES nguoi_dung(id),
    hanh_dong TEXT NOT NULL,
    doi_tuong TEXT,
    chi_tiet TEXT,
    thoi_gian TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS hoi_thoai_ai (         -- AIConversation
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    loai TEXT NOT NULL,
    cau_hoi TEXT NOT NULL,
    tra_loi TEXT NOT NULL,
    thoi_gian TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS voucher_khach (        -- ví voucher: mỗi khách lưu mỗi voucher tối đa một lần
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    khuyen_mai_id INTEGER NOT NULL REFERENCES khuyen_mai(id),
    khach_hang_id INTEGER NOT NULL REFERENCES khach_hang(id),
    ngay_nhan TEXT NOT NULL,
    trang_thai TEXT NOT NULL DEFAULT 'Chưa dùng', -- Chưa dùng | Đã dùng
    don_hang_id INTEGER REFERENCES don_hang(id),
    ngay_dung TEXT,
    UNIQUE (khuyen_mai_id, khach_hang_id)
);
CREATE TABLE IF NOT EXISTS sinh_vien (            -- khách đã xác minh sinh viên (nhận voucher loại Sinh viên)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    khach_hang_id INTEGER UNIQUE NOT NULL REFERENCES khach_hang(id),
    ma_sinh_vien TEXT NOT NULL,
    truong TEXT NOT NULL,
    email_truong TEXT UNIQUE NOT NULL,
    ngay_xac_minh TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tra_gop (              -- hợp đồng trả góp tại cửa hàng / trả sau qua đối tác
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    don_hang_id INTEGER UNIQUE NOT NULL REFERENCES don_hang(id),
    khach_hang_id INTEGER NOT NULL REFERENCES khach_hang(id),
    hinh_thuc TEXT NOT NULL,                       -- Cửa hàng | Đối tác
    doi_tac TEXT,                                  -- MoMo Trả sau | Kredivo (hình thức Đối tác)
    tong_tien INTEGER NOT NULL CHECK (tong_tien > 0),
    tien_tra_truoc INTEGER NOT NULL DEFAULT 0,
    so_ky INTEGER NOT NULL DEFAULT 0,
    trang_thai TEXT NOT NULL,                      -- Chờ trả trước | Đang trả góp | Đã tất toán | Chờ đối tác duyệt
                                                   -- | Đối tác đã duyệt | Đối tác từ chối | Đã hủy
    ma_giao_dich TEXT,                             -- mã giao dịch đối tác trả về
    ngay_tao TEXT NOT NULL,
    ngay_kich_hoat TEXT
);
CREATE TABLE IF NOT EXISTS ky_tra_gop (           -- lịch trả từng kỳ của hợp đồng trả góp tại cửa hàng
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tra_gop_id INTEGER NOT NULL REFERENCES tra_gop(id),
    ky_so INTEGER NOT NULL,
    han_tra TEXT NOT NULL,                         -- YYYY-MM-DD
    so_tien INTEGER NOT NULL CHECK (so_tien > 0),
    trang_thai TEXT NOT NULL DEFAULT 'Chưa trả',   -- Chưa trả | Đã trả
    ngay_tra TEXT,
    nguoi_xac_nhan_id INTEGER REFERENCES nguoi_dung(id),
    UNIQUE (tra_gop_id, ky_so)
);
"""


csdl.BANG_CO_ID.update(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+) \([^\n]*\n\s*id INTEGER PRIMARY KEY", SCHEMA))


def ghi_nhat_ky(conn, nguoi_dung_id, hanh_dong, doi_tuong="", chi_tiet=""):
    """FR-15 / NFR-10: lưu người thực hiện, thời điểm, đối tượng và kết quả."""
    conn.execute("INSERT INTO nhat_ky (nguoi_dung_id, hanh_dong, doi_tuong, chi_tiet, thoi_gian) "
                 "VALUES (?, ?, ?, ?, ?)", (nguoi_dung_id, hanh_dong, doi_tuong, chi_tiet, bay_gio()))


def tao_ma(conn, bang, tien_to, id_moi, do_dai=5):
    ma = f"{tien_to}{id_moi:0{do_dai}d}"
    conn.execute(f"UPDATE {bang} SET ma=? WHERE id=?", (ma, id_moi))
    return ma


# --------------------------------------------------------------------------
# DỮ LIỆU MẪU (để demo; số liệu là giả lập, không phải số liệu khảo sát thực tế)
# --------------------------------------------------------------------------
# DÒNG LAPTOP VÀ CÁC PHIÊN BẢN CẤU HÌNH (giá là số liệu mẫu để demo)
# Mỗi phiên bản cấu hình × màu là một mã hàng (SKU) riêng, có tồn kho, giá và đơn hàng riêng.
# phiên bản: (CPU, RAM, SSD, card đồ họa hoặc None, giá niêm yết, giá bán[, danh sách màu có bán])
# --------------------------------------------------------------------------
DONG_MAY = [
    dict(ma="DELL15", ten="Laptop Dell 15 DC15250", hang="Dell", phan_khuc="Laptop văn phòng - học tập",
         man_hinh='15.6" FHD 120Hz', khac="Windows 11, pin 41Wh, nặng 1.62kg", nhu_cau="văn phòng, học tập",
         bh=12, ncc=1, mau=["Đen"],
         phien_ban=[("i3 1305U", "8GB", "512GB", None, 14990000, 13490000),
                    ("i5 1334U", "8GB", "512GB", None, 17990000, 16290000),
                    ("i5 1334U", "16GB", "512GB", None, 19490000, 17790000),
                    ("i7 1355U", "16GB", "512GB", None, 22990000, 20990000)]),
    dict(ma="INSP14", ten="Laptop Dell Inspiron 14 5440", hang="Dell", phan_khuc="Laptop văn phòng - học tập",
         man_hinh='14" FHD+ 16:10', khac="Windows 11, pin 54Wh, nặng 1.54kg", nhu_cau="văn phòng, học tập, lập trình",
         bh=12, ncc=1, mau=["Bạc", "Xanh"],
         phien_ban=[("i5 1334U", "16GB", "512GB", None, 20490000, 18990000),
                    ("Core 7 150U", "16GB", "1TB", None, 24490000, 22490000, ["Bạc"])]),
    dict(ma="HP15", ten="Laptop HP 15 fd0000", hang="HP", phan_khuc="Laptop văn phòng - học tập",
         man_hinh='15.6" FHD', khac="Windows 11, pin 41Wh, nặng 1.59kg", nhu_cau="văn phòng, học tập",
         bh=12, ncc=1, mau=["Bạc", "Xanh"],
         phien_ban=[("i3 1315U", "8GB", "256GB", None, 12490000, 11490000, ["Bạc"]),
                    ("i5 1334U", "8GB", "512GB", None, 15490000, 14290000),
                    ("i5 1334U", "16GB", "512GB", None, 16990000, 15790000)]),
    dict(ma="MSIMOD", ten="Laptop MSI Modern 15", hang="MSI", phan_khuc="Laptop văn phòng - học tập",
         man_hinh='15.6" FHD IPS', khac="Windows 11, pin 39Wh, nặng 1.7kg", nhu_cau="học tập, văn phòng",
         bh=24, ncc=1, mau=["Đen"],
         phien_ban=[("i3 1215U", "8GB", "256GB", None, 10990000, 9990000),
                    ("i5 1235U", "8GB", "512GB", None, 13490000, 12490000)]),
    dict(ma="THINKE14", ten="Laptop Lenovo ThinkPad E14 Gen 6", hang="Lenovo", phan_khuc="Laptop văn phòng - học tập",
         man_hinh='14" WUXGA IPS', khac="Windows 11, bàn phím chống tràn, nặng 1.44kg", nhu_cau="văn phòng, lập trình",
         bh=24, ncc=1, mau=["Đen"],
         phien_ban=[("Ultra 5 125U", "16GB", "512GB", None, 22990000, 21490000),
                    ("Ultra 7 155U", "16GB", "512GB", None, 26490000, 24990000)]),
    dict(ma="ASUSVB", ten="Laptop ASUS Vivobook 14 OLED", hang="ASUS", phan_khuc="Laptop mỏng nhẹ cao cấp",
         man_hinh='14" 2.8K OLED', khac="Windows 11, pin 75Wh, nặng 1.39kg", nhu_cau="học tập, văn phòng, mỏng nhẹ, đồ họa",
         bh=24, ncc=1, mau=["Bạc", "Xanh đen"],
         phien_ban=[("i5 13500H", "16GB", "512GB", None, 18990000, 17490000),
                    ("Ultra 5 125H", "16GB", "512GB", None, 21490000, 19990000)]),
    dict(ma="IDEA5", ten="Laptop Lenovo IdeaPad Slim 5", hang="Lenovo", phan_khuc="Laptop mỏng nhẹ cao cấp",
         man_hinh='14" WUXGA OLED', khac="Windows 11, pin 57Wh, nặng 1.46kg", nhu_cau="mỏng nhẹ, văn phòng, lập trình",
         bh=24, ncc=1, mau=["Xám", "Xanh"],
         phien_ban=[("Ultra 5 125H", "16GB", "512GB", None, 19990000, 18490000),
                    ("Ultra 7 155H", "16GB", "1TB", None, 24990000, 22990000, ["Xám"])]),
    dict(ma="MBA13", ten="MacBook Air 13 inch M3", hang="Apple", phan_khuc="Laptop mỏng nhẹ cao cấp",
         man_hinh='13.6" Liquid Retina', khac="macOS, pin đến 18 giờ, nặng 1.24kg",
         nhu_cau="mỏng nhẹ, văn phòng, học tập, lập trình", bh=12, ncc=2, mau=["Xám", "Bạc", "Xanh đen", "Ánh sao"],
         phien_ban=[("Apple M3 8CPU/8GPU", "16GB", "256GB", None, 27990000, 24990000),
                    ("Apple M3 8CPU/10GPU", "16GB", "512GB", None, 33990000, 30490000),
                    ("Apple M3 8CPU/10GPU", "24GB", "512GB", None, 38990000, 35990000, ["Xám", "Bạc"])]),
    dict(ma="MBP14", ten="MacBook Pro 14 inch M4", hang="Apple", phan_khuc="Laptop đồ họa - kỹ thuật",
         man_hinh='14.2" Liquid Retina XDR', khac="macOS, pin đến 22 giờ, nặng 1.55kg", nhu_cau="đồ họa, lập trình",
         bh=12, ncc=2, mau=["Đen", "Bạc"],
         phien_ban=[("Apple M4 10CPU/10GPU", "16GB", "512GB", None, 42990000, 39990000),
                    ("Apple M4 Pro 12CPU/16GPU", "24GB", "512GB", None, 52990000, 49990000)]),
    dict(ma="NITROV", ten="Laptop Acer Nitro V 15", hang="Acer", phan_khuc="Laptop gaming",
         man_hinh='15.6" FHD 144Hz', khac="Windows 11, pin 57Wh, nặng 2.1kg", nhu_cau="gaming, đồ họa",
         bh=12, ncc=1, mau=["Đen"],
         phien_ban=[("i5 13420H", "8GB", "512GB", "RTX 2050 4GB", 18490000, 16990000),
                    ("i5 13420H", "16GB", "512GB", "RTX 4050 6GB", 23990000, 21990000),
                    ("i7 13620H", "16GB", "512GB", "RTX 4060 8GB", 28490000, 26490000)]),
    dict(ma="TUFA15", ten="Laptop ASUS TUF Gaming A15", hang="ASUS", phan_khuc="Laptop gaming",
         man_hinh='15.6" FHD 144Hz', khac="Windows 11, chuẩn độ bền quân đội, nặng 2.2kg", nhu_cau="gaming, đồ họa",
         bh=24, ncc=1, mau=["Xám"],
         phien_ban=[("Ryzen 5 7535HS", "16GB", "512GB", "RTX 3050 4GB", 20490000, 18990000),
                    ("Ryzen 7 7435HS", "16GB", "512GB", "RTX 4050 6GB", 25490000, 23490000),
                    ("Ryzen 7 7445HS", "16GB", "1TB", "RTX 4060 8GB", 29990000, 27990000)]),
    dict(ma="VICTUS", ten="Laptop HP Victus 15", hang="HP", phan_khuc="Laptop gaming",
         man_hinh='15.6" FHD 144Hz', khac="Windows 11, pin 70Wh, nặng 2.29kg", nhu_cau="gaming",
         bh=12, ncc=1, mau=["Đen", "Xanh đen"],
         phien_ban=[("i5 13420H", "16GB", "512GB", "RTX 3050 6GB", 21490000, 19990000),
                    ("i5 13420H", "16GB", "512GB", "RTX 4050 6GB", 24490000, 22490000)]),
    dict(ma="LOQ15", ten="Laptop Lenovo LOQ 15", hang="Lenovo", phan_khuc="Laptop đồ họa - kỹ thuật",
         man_hinh='15.6" FHD 144Hz 100% sRGB', khac="Windows 11, pin 60Wh, nặng 2.4kg", nhu_cau="gaming, đồ họa, lập trình",
         bh=24, ncc=1, mau=["Xám"],
         phien_ban=[("i5 12450HX", "12GB", "512GB", "RTX 3050 6GB", 20990000, 19490000),
                    ("Ryzen 7 7435HS", "16GB", "512GB", "RTX 4060 8GB", 28990000, 26990000)]),
]
MA_MAU = {"Đen": "D", "Bạc": "B", "Xám": "X", "Xanh": "XA", "Xanh đen": "XD", "Ánh sao": "AS"}
MAU_HEX = {"Đen": "#2b2b30", "Bạc": "#c9cdd3", "Xám": "#7a7e86", "Xanh": "#5f8ccc", "Xanh đen": "#2a3650",
           "Ánh sao": "#e3d9c4"}


def ten_phien_ban(cpu, ram, ssd, gpu):
    return f"{cpu}/{ram}/{ssd}" + (f"/{gpu}" if gpu else "")


def cac_phien_ban(dm):
    """Sinh danh sách mã hàng (SKU) của một dòng máy: mỗi cấu hình × mỗi màu có bán."""
    kq = []
    for i, pb in enumerate(dm["phien_ban"], 1):
        cpu, ram, ssd, gpu, niem_yet, ban = pb[:6]
        for mau in (pb[6] if len(pb) > 6 else dm["mau"]):
            kq.append({
                "ma_sku": f"{dm['ma']}-{i}{MA_MAU[mau]}", "ten": f"{dm['ten']} {ten_phien_ban(cpu, ram, ssd, gpu)} - {mau}",
                "dong_may": dm["ma"], "ten_dong": dm["ten"], "danh_muc": dm["phan_khuc"], "thuong_hieu": dm["hang"],
                "cpu": cpu, "ram": ram, "ssd": ssd, "gpu": gpu, "man_hinh": dm["man_hinh"], "mau": mau,
                "gia_niem_yet": niem_yet, "gia_ban": ban, "bao_hanh_thang": dm["bh"], "nhu_cau": dm["nhu_cau"],
                "nha_cung_cap_id": dm["ncc"],
                "thong_so": f"CPU {cpu}, RAM {ram}, SSD {ssd}, Card đồ họa {gpu or 'tích hợp'}, Màn hình {dm['man_hinh']}, "
                            + dm["khac"],
                "anh": f"assets/san_pham/{dm['ma']}_{MA_MAU[mau]}.png"})
    return kq


HO = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Võ", "Đặng", "Bùi", "Đỗ", "Huỳnh"]
TEN = ["Văn An", "Thị Bình", "Minh Châu", "Quốc Dũng", "Thu Hà", "Gia Huy", "Ngọc Lan",
       "Hoàng Long", "Thảo My", "Thanh Nam", "Kim Oanh", "Tuấn Phát", "Bảo Quyên", "Đức Thắng", "Hải Yến"]


def _seed(conn):
    from core.auth import bam_mat_khau  # tránh import vòng
    random.seed(2026)
    conn.executemany("INSERT INTO chi_nhanh (ma, ten, dia_chi, dien_thoai) VALUES (?, ?, ?, ?)", [
        ("CN01", "Chi nhánh Quận 1", "12 Lê Lợi, Q.1, TP.HCM", "028 3822 0001"),
        ("CN02", "Chi nhánh Cầu Giấy", "88 Xuân Thủy, Cầu Giấy, Hà Nội", "024 3756 0002"),
        ("CN03", "Chi nhánh Hải Châu", "45 Nguyễn Văn Linh, Đà Nẵng", "0236 381 0003"),
    ])
    conn.executemany("INSERT INTO nha_cung_cap (ma, ten, lien_he) VALUES (?, ?, ?)", [
        ("NCC01", "Công ty Phân phối Laptop Việt", "0901 111 222"),
        ("NCC02", "Nhà phân phối Di động Sao Mai", "0902 333 444"),
        ("NCC03", "Công ty Linh kiện & Phụ kiện Tín Phát", "0903 555 666"),
    ])
    nguoi_dung = [
        ("admin", "Quản trị hệ thống", QUAN_TRI, None),
        ("chuchuoi", "Nguyễn Văn Chủ", CHU_CHUOI, None),
        ("qlcn1", "Trần Thị Quản Lý", QUAN_LY_CN, 1),
        ("qlcn2", "Lê Minh Quản", QUAN_LY_CN, 2),
        ("banhang1", "Phạm Thu Bán", BAN_HANG, 1),
        ("banhang2", "Võ Gia Hàng", BAN_HANG, 2),
        ("banhang3", "Đỗ Hải Yến", BAN_HANG, 3),
        ("kho1", "Bùi Văn Kho", KHO, 1),
        ("kythuat1", "Hoàng Kỹ Thuật", KY_THUAT, 1),
    ]
    for tdn, ten, vt, cn in nguoi_dung:
        h, m = bam_mat_khau("123456")
        conn.execute("INSERT INTO nguoi_dung (ten_dang_nhap, mat_khau_hash, muoi, ho_ten, vai_tro, chi_nhanh_id) "
                     "VALUES (?, ?, ?, ?, ?, ?)", (tdn, h, m, ten, vt, cn))

    sku_id = {}
    for dm in DONG_MAY:
        for sp in cac_phien_ban(dm):
            sp["gia_von"] = int(sp["gia_ban"] * random.uniform(0.82, 0.9) / 1000) * 1000
            cot = list(sp)
            cur = conn.execute(f"INSERT INTO san_pham ({', '.join(cot)}) VALUES ({', '.join('?' * len(cot))})",
                               [sp[c] for c in cot])
            sku_id[sp["ma_sku"]] = cur.lastrowid
    for cn in (1, 2, 3):
        for sp_id in sku_id.values():
            sl = random.choice([0, 1, 2] + list(range(3, 13)))
            conn.execute("INSERT INTO ton_kho VALUES (?, ?, ?, ?)", (cn, sp_id, sl, 2))

    # Khách hàng (mật khẩu mua online mặc định 123456 để demo)
    h_kh, m_kh = bam_mat_khau("123456")
    conn.execute("INSERT INTO khach_hang (ho_ten, dien_thoai, email, dia_chi, ngay_tao, mat_khau_hash, muoi) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?)", ("Nguyễn Khách Demo", "0900000001", "khachdemo@email.com",
                                                 "25 Nguyễn Huệ, Quận 1, TP.HCM",
                                                 (datetime.now() - timedelta(days=150)).strftime("%Y-%m-%d %H:%M:%S"),
                                                 h_kh, m_kh))
    sdt_da_dung = {"0900000001"}
    for i in range(18):
        ten = f"{random.choice(HO)} {TEN[i % len(TEN)]}"
        sdt = f"09{random.randint(10000000, 99999999)}"
        if sdt in sdt_da_dung:
            continue
        sdt_da_dung.add(sdt)
        ngay = (datetime.now() - timedelta(days=random.randint(30, 200))).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("INSERT INTO khach_hang (ho_ten, dien_thoai, email, dia_chi, ngay_tao, mat_khau_hash, muoi) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?)", (ten, sdt, f"khach{i + 1}@email.com",
                                                      random.choice(["TP.HCM", "Hà Nội", "Đà Nẵng"]), ngay, h_kh, m_kh))
    so_kh = conn.execute("SELECT COUNT(*) FROM khach_hang").fetchone()[0]

    # Khuyến mãi
    hn = datetime.now()
    conn.executemany(
        "INSERT INTO khuyen_mai (ma_voucher, ten, phan_tram_giam, giam_toi_da, don_toi_thieu, tu_ngay, den_ngay, "
        "trang_thai, nguoi_tao_id, nguoi_duyet_id, thoi_gian_duyet) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [
            ("SINHVIEN10", "Ưu đãi sinh viên giảm 10%", 10, 500000, 5000000,
             (hn - timedelta(days=30)).strftime("%Y-%m-%d"), (hn + timedelta(days=60)).strftime("%Y-%m-%d"),
             "Đang áp dụng", 3, 2, bay_gio()),
            ("BLACKFRIDAY", "Black Friday giảm 15%", 15, 2000000, 15000000,
             hn.strftime("%Y-%m-%d"), (hn + timedelta(days=7)).strftime("%Y-%m-%d"),
             "Chờ duyệt", 3, None, None),
            ("HE2026", "Khuyến mãi hè 2026", 8, 1000000, 3000000, "2026-06-01", "2026-08-31",
             "Đang áp dụng", 3, 2, "2026-05-28 09:00:00"),
        ])

    # Đơn hàng 90 ngày gần nhất (doanh thu tăng dần để AI dự báo có xu hướng)
    gia = {r["id"]: (r["gia_ban"], r["gia_von"]) for r in conn.execute("SELECT id, gia_ban, gia_von FROM san_pham")}
    nv_theo_cn = {1: [3, 5], 2: [4, 6], 3: [7]}
    ds_sku = list(sku_id)
    trong_so = [1e8 / gia[sku_id[s]][0] ** 1.3 * 1e3 for s in ds_sku]       # máy rẻ bán nhiều hơn
    for d in range(90, 0, -1):
        ngay = hn - timedelta(days=d)
        so_don = random.randint(3, 6) + (90 - d) // 25 + (2 if ngay.weekday() >= 5 else 0)
        for _ in range(so_don):
            cn = random.choices([1, 2, 3], weights=[5, 4, 3])[0]
            gio = random.choices(ds_sku, weights=trong_so)[0:1] * (2 if random.random() < 0.06 else 1)
            tam_tinh = sum(gia[sku_id[s]][0] for s in gio)
            tg = ngay.replace(hour=random.randint(8, 20), minute=random.randint(0, 59)).strftime("%Y-%m-%d %H:%M:%S")
            kh = random.randint(1, so_kh) if random.random() < 0.6 else None
            online = kh is not None and random.random() < 0.25 + (90 - d) / 300   # kênh online tăng dần
            if online:
                k = conn.execute("SELECT ho_ten, dien_thoai, dia_chi FROM khach_hang WHERE id=?", (kh,)).fetchone()
                giao = random.random() < 0.7
                cur = conn.execute(
                    "INSERT INTO don_hang (chi_nhanh_id, khach_hang_id, thoi_gian, tam_tinh, giam_gia, tong_tien, "
                    "phuong_thuc_tt, kenh, hinh_thuc_nhan, nguoi_nhan, sdt_nhan, dia_chi_nhan, phi_van_chuyen, "
                    "thoi_gian_cap_nhat) VALUES (?, ?, ?, ?, 0, ?, ?, 'Online', ?, ?, ?, ?, ?, ?)",
                    (cn, kh, tg, tam_tinh, tam_tinh, random.choice(PHUONG_THUC_ONLINE[:2] + [PT_THE_CU]),
                     "Giao tận nơi" if giao else "Nhận tại cửa hàng", k["ho_ten"], k["dien_thoai"],
                     k["dia_chi"] if giao else None, (0 if tam_tinh >= MIEN_PHI_GIAO_TU else PHI_GIAO) if giao else 0, tg))
            else:
                cur = conn.execute(
                    "INSERT INTO don_hang (chi_nhanh_id, khach_hang_id, nhan_vien_id, thoi_gian, tam_tinh, giam_gia, "
                    "tong_tien, phuong_thuc_tt) VALUES (?, ?, ?, ?, ?, 0, ?, ?)",
                    (cn, kh, random.choice(nv_theo_cn[cn]), tg, tam_tinh, tam_tinh,
                     random.choice(["Tiền mặt", "Chuyển khoản", "Thẻ"])))
            tao_ma(conn, "don_hang", "DH", cur.lastrowid, 6)
            conn.execute("INSERT INTO chi_tiet_don_hang VALUES (?, ?, ?, ?, ?)",
                         (cur.lastrowid, sku_id[gio[0]], len(gio), gia[sku_id[gio[0]]][0], gia[sku_id[gio[0]]][1]))
            if kh and random.random() < 0.45:                 # khách đánh giá sản phẩm đã mua
                for s in gio[:1]:
                    sao = random.choice([5, 5, 5, 5, 4, 4, 4, 3, 2])
                    conn.execute("INSERT INTO danh_gia_sp (san_pham_id, khach_hang_id, don_hang_id, so_sao, noi_dung, "
                                 "ngay) VALUES (?, ?, ?, ?, ?, ?)",
                                 (sku_id[s], kh, cur.lastrowid, sao, random.choice(NHAN_XET_MAU[sao]), tg[:10]))

    # Yêu cầu định giá máy cũ ở các trạng thái khác nhau
    from core import ai
    mau_dg = [
        ("Lê Thị Hoa", "0912345678", 1, "Điện thoại", "Apple", "iPhone 13 128GB", "", 2023, 18990000,
         "Trầy xước nhẹ", "Trầy xước nhẹ", 86, "Bình thường", "Có hộp và phụ kiện", "Chờ kiểm tra"),
        ("Trần Quốc Bảo", "0987654321", 1, "Laptop", "Dell", "Inspiron 14 5420", "i5, 8GB, 512GB", 2022,
         17990000, "Tốt", "Trầy xước nhẹ", 78, "Bình thường", "Chỉ có sạc", "Chờ duyệt giá"),
        ("Phạm Minh Tú", "0909090909", 2, "Máy tính bảng", "Samsung", "Galaxy Tab S7", "", 2021, 15990000,
         "Tốt", "Đẹp (95% trở lên)", 80, "Bình thường", "Không có", "Đã duyệt"),
    ]
    for (ten, sdt, cn, loai, hang, mau, ch, nam, gia_moi, mh, nh, pin, hd, pk, tt) in mau_dg:
        kq = ai.dinh_gia_thiet_bi(loai, hang, nam, gia_moi, mh, nh, pin, hd, pk)
        cur = conn.execute(
            "INSERT INTO yeu_cau_dinh_gia (ho_ten, dien_thoai, chi_nhanh_id, loai_thiet_bi, hang, mau_may, cau_hinh, "
            "nam_mua, gia_mua_moi, man_hinh, ngoai_hinh, pin, hoat_dong, phu_kien, gia_ai_min, gia_ai_max, "
            "giai_thich_ai, ngay_hen, trang_thai, ngay_tao) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ten, sdt, cn, loai, hang, mau, ch, nam, gia_moi, mh, nh, pin, hd, pk, kq.get("min"), kq.get("max"),
             "\n".join(kq["giai_thich"]), (hn + timedelta(days=2)).strftime("%Y-%m-%d"), tt, bay_gio()))
        yid = cur.lastrowid
        tao_ma(conn, "yeu_cau_dinh_gia", "DG", yid, 4)
        if tt in ("Chờ duyệt giá", "Đã duyệt"):
            de_xuat = int((kq["min"] + kq["max"]) / 2 / 100000) * 100000
            conn.execute("UPDATE yeu_cau_dinh_gia SET ket_qua_kiem_tra=?, gia_de_xuat=?, ky_thuat_vien_id=9 WHERE id=?",
                         ("Máy hoạt động ổn định, đúng mô tả của khách.", de_xuat, yid))
        if tt == "Đã duyệt":
            conn.execute("UPDATE yeu_cau_dinh_gia SET gia_chinh_thuc=gia_de_xuat, nguoi_duyet_id=4, "
                         "ly_do_duyet='Đồng ý theo đề xuất kỹ thuật', thoi_gian_duyet=? WHERE id=?", (bay_gio(), yid))

    # Yêu cầu bảo hành / sửa chữa
    mau_dv = [
        ("Bảo hành", "Nguyễn Văn An", "0911111111", 1, "Laptop Dell Inspiron 15 3530", "Máy không lên nguồn, đèn sạc không sáng",
         "Đang kiểm tra"),
        ("Sửa chữa", "Lê Ngọc Lan", "0922222222", 1, "Laptop ASUS cũ", "Máy chạy rất chậm, hay treo", "Đã tiếp nhận"),
        ("Bảo hành", "Võ Tuấn Phát", "0933333333", 2, "Laptop HP 15 fd0000", "Bàn phím liệt vài phím", "Hoàn thành"),
    ]
    for loai, ten, sdt, cn, tb, mt, tt in mau_dv:
        cur = conn.execute(
            "INSERT INTO yeu_cau_dich_vu (loai, ho_ten, dien_thoai, chi_nhanh_id, thiet_bi, mo_ta_su_co, danh_gia_so_bo, "
            "trang_thai, ngay_tao, ngay_cap_nhat) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (loai, ten, sdt, cn, tb, mt, "Chưa đủ căn cứ để đánh giá bảo hành sơ bộ (chưa có mã đơn hàng).",
             "Đã tiếp nhận", bay_gio(), bay_gio()))
        yid = cur.lastrowid
        tao_ma(conn, "yeu_cau_dich_vu", "BH", yid, 4)
        conn.execute("INSERT INTO lich_su_dich_vu (yeu_cau_id, trang_thai, ghi_chu, thoi_gian) VALUES (?, ?, ?, ?)",
                     (yid, "Đã tiếp nhận", "Khách gửi yêu cầu", bay_gio()))
        if tt != "Đã tiếp nhận":
            conn.execute("UPDATE yeu_cau_dich_vu SET trang_thai=?, ky_thuat_vien_id=9 WHERE id=?", (tt, yid))
            conn.execute("INSERT INTO lich_su_dich_vu (yeu_cau_id, trang_thai, ghi_chu, nguoi_dung_id, thoi_gian) "
                         "VALUES (?, ?, ?, 9, ?)", (yid, tt, "Kỹ thuật viên cập nhật", bay_gio()))

    # Phản hồi khách hàng
    mau_ph = [
        ("Nguyễn Thu Hà", 1, 5, "Nhân viên tư vấn nhiệt tình, chọn được laptop đúng nhu cầu."),
        ("Trần Gia Huy", 1, 4, "Giao hàng nhanh, giá hợp lý."),
        ("Lê Kim Oanh", 2, 2, "Chờ bảo hành hơi lâu, mong cửa hàng cập nhật tiến độ thường xuyên hơn."),
        ("Phạm Đức Thắng", 3, 5, "Chatbot gợi ý khá đúng, nhân viên hỗ trợ tốt."),
        ("Bùi Hải Yến", 2, 3, "Laptop tốt nhưng chi nhánh hết bản màu mình cần."),
        ("Đặng Thanh Nam", 1, 1, "Định giá máy cũ thấp hơn mong đợi, chưa giải thích rõ."),
    ]
    for ten, cn, sao, nd in mau_ph:
        ngay = (hn - timedelta(days=random.randint(1, 40))).strftime("%Y-%m-%d")
        conn.execute("INSERT INTO phan_hoi (ho_ten, chi_nhanh_id, so_sao, noi_dung, ngay) VALUES (?, ?, ?, ?, ?)",
                     (ten, cn, sao, nd, ngay))
    _seed_don_online_demo(conn, sku_id, gia)
    _seed_may_cu(conn)
    ghi_nhat_ky(conn, 1, "Khởi tạo hệ thống", "CSDL", "Tạo dữ liệu mẫu")


def _seed_may_cu(conn):
    """Máy cũ mẫu ở đủ các bước: chờ tân trang, đã kiểm định, đang bán (mục Laptop cũ), đã bán, thanh lý,
    và một phiếu thu cũ đổi mới chưa dùng của khách demo 0900000001."""
    from core import may_cu, serial
    hn = datetime.now()
    uid = {r["ten_dang_nhap"]: r["id"] for r in conn.execute("SELECT id, ten_dang_nhap FROM nguoi_dung")}
    kh = {r["id"]: (r["ho_ten"], r["dien_thoai"]) for r in conn.execute("SELECT id, ho_ten, dien_thoai FROM khach_hang")}
    mau = [  # (khách, CN, hãng, mẫu máy, cấu hình, giá thu, hình thức, bước, chi phí, loại, ngày trước)
        (4, 1, "Dell", "Latitude 5420", "i5 1145G7/8GB/256GB", 6_500_000, "Tiền mặt", "cho", 0, None, 2),
        (5, 1, "HP", "ProBook 440 G8", "i5 1135G7/16GB/512GB", 7_200_000, "Tiền mặt", "kd", 450_000, "B", 6),
        (6, 1, "Lenovo", "ThinkPad T14 Gen 2", "i7 1165G7/16GB/512GB", 9_000_000, "Tiền mặt", "ban", 600_000, "A", 15),
        (7, 2, "Apple", "MacBook Air M1 2020", "Apple M1/8GB/256GB", 11_000_000, "Tiền mặt", "ban", 300_000, "A", 12),
        (8, 1, "ASUS", "VivoBook 15 X515", "i3 1115G4/8GB/256GB", 4_000_000, "Tiền mặt", "ban", 900_000, "C", 20),
        (9, 2, "Acer", "Aspire 7 A715", "i5 11400H/8GB/512GB/GTX 1650", 8_000_000, "Tiền mặt", "da_ban", 700_000, "B", 30),
        (10, 1, "MSI", "GF63 Thin", "i5 10300H/8GB/512GB/GTX 1650", 5_500_000, "Tiền mặt", "tl", 0, None, 25),
        (1, 1, "Dell", "Inspiron 3511", "i5 1135G7/8GB/512GB", 5_000_000, "Thu cũ đổi mới", "cho", 0, None, 1),
    ]
    for kh_id, cn, hang, mm, ch, gia, ht, buoc, chi_phi, loai, lui in mau:
        ten, sdt = kh.get(kh_id, ("Khách thu mua", "0900000009"))
        tg = (hn - timedelta(days=lui)).strftime("%Y-%m-%d %H:%M:%S")
        cur = conn.execute(
            """INSERT INTO yeu_cau_dinh_gia (ho_ten, dien_thoai, chi_nhanh_id, loai_thiet_bi, hang, mau_may, cau_hinh,
               nam_mua, gia_mua_moi, man_hinh, ngoai_hinh, pin, hoat_dong, phu_kien, gia_ai_min, gia_ai_max,
               giai_thich_ai, ngay_hen, trang_thai, ket_qua_kiem_tra, gia_de_xuat, ky_thuat_vien_id, gia_chinh_thuc,
               nguoi_duyet_id, ly_do_duyet, thoi_gian_duyet, ngay_tao, thanh_toan_thu_mua)
               VALUES (?, ?, ?, 'Laptop', ?, ?, ?, ?, ?, 'Tốt', 'Trầy xước nhẹ', 85, 'Bình thường', 'Chỉ có sạc',
                       ?, ?, 'Định giá AI theo tuổi máy và tình trạng', ?, 'Đã thu mua', ?, ?, ?, ?, ?, '', ?, ?, ?)""",
            (ten, sdt, cn, hang, mm, ch, hn.year - 3, gia * 3, int(gia * 0.9), int(gia * 1.1), tg[:10],
             "Máy chạy ổn định, pin còn 85%, vỏ trầy nhẹ ở góc", gia, uid.get("kythuat1"), gia, uid.get("qlcn1"),
             tg, tg, ht))
        tao_ma(conn, "yeu_cau_dinh_gia", "DG", cur.lastrowid, 4)
        yc = conn.execute("SELECT * FROM yeu_cau_dinh_gia WHERE id=?", (cur.lastrowid,)).fetchone()
        ma, so = may_cu.nhap_kho_tu_thu_mua(conn, yc, thoi_gian=tg)
        if buoc == "cho":
            continue
        tg2 = (hn - timedelta(days=max(lui - 2, 0))).strftime("%Y-%m-%d %H:%M:%S")
        if buoc == "tl":
            conn.execute("""UPDATE may_cu SET trang_thai=?, hinh_thuc_thanh_ly='Tháo linh kiện', gia_thanh_ly=3000000,
                            ly_do_thanh_ly='Hỏng mainboard, sửa không có lãi', ngay_thanh_ly=? WHERE ma=?""",
                         (may_cu.TT_TL, tg2, ma))
            continue
        conn.execute("""UPDATE may_cu SET chi_phi_tan_trang=?, phan_loai=?, ghi_chu_tan_trang=?, nguoi_kiem_dinh_id=?,
                        ngay_kiem_dinh=?, trang_thai=? WHERE ma=?""",
                     (chi_phi, loai, "Vệ sinh, thay keo tản nhiệt, thay bàn phím" if chi_phi >= 600_000 else
                      "Vệ sinh, thay keo tản nhiệt", uid.get("kythuat1"), tg2, may_cu.TT_KD, ma))
        if buoc == "kd":
            continue
        r = conn.execute("SELECT * FROM may_cu WHERE ma=?", (ma,)).fetchone()
        gia_ban = may_cu.gia_de_xuat(gia, chi_phi, loai)
        sp_id = may_cu._dang_ban_conn(conn, r, gia_ban, may_cu.BAO_HANH_MAC_DINH, tg2)
        if buoc == "da_ban":
            tg3 = (hn - timedelta(days=max(lui - 5, 0))).strftime("%Y-%m-%d %H:%M:%S")
            gv = gia + chi_phi
            cur = conn.execute("""INSERT INTO don_hang (chi_nhanh_id, khach_hang_id, nhan_vien_id, thoi_gian, tam_tinh,
                                  giam_gia, tong_tien, phuong_thuc_tt, trang_thai, kenh, trang_thai_tt)
                                  VALUES (?, ?, ?, ?, ?, 0, ?, 'Tiền mặt', 'Hoàn thành', 'Tại quầy', 'Đã thanh toán')""",
                               (cn, 3, uid.get("banhang2"), tg3, gia_ban, gia_ban))
            tao_ma(conn, "don_hang", "DH", cur.lastrowid, 6)
            conn.execute("INSERT INTO chi_tiet_don_hang VALUES (?, ?, 1, ?, ?)", (cur.lastrowid, sp_id, gia_ban, gv))
            conn.execute("UPDATE ton_kho SET so_luong = 0 WHERE chi_nhanh_id=? AND san_pham_id=?", (cn, sp_id))
            serial.ban_serial(conn, sp_id, cn, 1, cur.lastrowid, tg3)


def _seed_don_online_demo(conn, sku_id, gia):
    """Vài đơn online đang ở các trạng thái khác nhau của khách demo (SĐT 0900000001) để trình diễn."""
    hn = datetime.now()
    COD, QR = PHUONG_THUC_ONLINE[0], PHUONG_THUC_ONLINE[1]
    khach = {r["id"]: (r["ho_ten"], r["dien_thoai"]) for r in conn.execute("SELECT id, ho_ten, dien_thoai FROM khach_hang")}
    mau = [  # (giỏ, trạng thái, hình thức, chi nhánh, số ngày trước, đã trừ kho, khách, phương thức, trạng thái TT)
        (["NITROV-2D"], "Chờ xác nhận", "Giao tận nơi", None, 0, 0, 1, COD, "Chưa thanh toán"),
        (["DELL15-1D"], "Chờ xác nhận", "Giao tận nơi", None, 0, 0, 1, QR, "Chưa thanh toán"),
        (["MBA13-1AS"], "Đang giao", "Giao tận nơi", 2, 2, 1, 1, QR, "Đã thanh toán"),
        (["HP15-2B"], "Chờ lấy hàng", "Nhận tại cửa hàng", 1, 1, 1, 1, COD, "Chưa thanh toán"),
        (["ASUSVB-1B"], "Hoàn thành", "Giao tận nơi", 1, 6, 1, 1, COD, "Đã thanh toán"),
        # Đã nhận hàng nhưng chưa thanh toán → Danh sách báo nợ
        (["IDEA5-1X"], "Hoàn thành", "Giao tận nơi", 1, 4, 1, 1, QR, "Chưa thanh toán"),
        (["HP15-1B"], "Hoàn thành", "Giao tận nơi", 2, 9, 1, 2, QR, "Chờ xác nhận chuyển khoản"),
        (["DELL15-2D"], "Hoàn thành", "Nhận tại cửa hàng", 1, 2, 1, 3, QR, "Chưa thanh toán"),
    ]
    for gio, tt, ht, cn, lui, tru, kh, pt, tt_tt in mau:
        ten_kh, sdt_kh = khach.get(kh, ("Nguyễn Khách Demo", "0900000001"))
        tg = (hn - timedelta(days=lui, hours=2)).strftime("%Y-%m-%d %H:%M:%S")
        tam_tinh = sum(gia[sku_id[s]][0] for s in gio)
        phi = (0 if tam_tinh >= MIEN_PHI_GIAO_TU else PHI_GIAO) if ht == "Giao tận nơi" else 0
        cur = conn.execute(
            "INSERT INTO don_hang (chi_nhanh_id, khach_hang_id, thoi_gian, tam_tinh, giam_gia, tong_tien, phuong_thuc_tt, "
            "trang_thai, kenh, hinh_thuc_nhan, nguoi_nhan, sdt_nhan, dia_chi_nhan, phi_van_chuyen, da_tru_kho, "
            "thoi_gian_cap_nhat, trang_thai_tt) VALUES (?, ?, ?, ?, 0, ?, ?, ?, 'Online', ?, ?, ?, ?, ?, ?, ?, ?)",
            (cn, kh, tg, tam_tinh, tam_tinh, pt, tt, ht, ten_kh, sdt_kh,
             "25 Nguyễn Huệ, Quận 1, TP.HCM" if ht == "Giao tận nơi" else None, phi, tru, tg, tt_tt))
        tao_ma(conn, "don_hang", "DH", cur.lastrowid, 6)
        for s in gio:
            conn.execute("INSERT INTO chi_tiet_don_hang VALUES (?, ?, 1, ?, ?)",
                         (cur.lastrowid, sku_id[s], gia[sku_id[s]][0], gia[sku_id[s]][1]))
        buoc = ["Chờ xác nhận", "Đang giao" if ht == "Giao tận nơi" else "Chờ lấy hàng", "Hoàn thành"]
        ghi = {"Chờ xác nhận": "Khách đặt hàng online", "Đang giao": "Đã gửi hàng cho đơn vị vận chuyển",
               "Chờ lấy hàng": "Hàng đã sẵn sàng tại cửa hàng", "Hoàn thành": "Khách xác nhận đã nhận hàng"}
        for i, b in enumerate(buoc[:buoc.index(tt) + 1]):
            tgb = (hn - timedelta(days=max(lui - i, 0), hours=2 - i)).strftime("%Y-%m-%d %H:%M:%S")
            conn.execute("INSERT INTO lich_su_don (don_hang_id, trang_thai, ghi_chu, thoi_gian) VALUES (?, ?, ?, ?)",
                         (cur.lastrowid, b, ghi[b], tgb))
    conn.execute("INSERT INTO gio_hang VALUES (1, ?, 1, ?)", (sku_id["DELL15-2D"], bay_gio()))
    conn.execute("INSERT INTO gio_hang VALUES (1, ?, 1, ?)", (sku_id["IDEA5-1X"], bay_gio()))


def khoi_tao():
    """Chuẩn bị CSDL khi mở app. Trả về danh sách thông báo (vd. kết quả đồng bộ bản dự phòng).
    SQL Server: CHỈ kiểm tra kết nối + lược đồ, không tự tạo / sửa / xóa bảng hay dữ liệu
    (tạo database, nhập dữ liệu, nâng cấp lược đồ làm bằng tools/xuat_sql_server.py).
    SQLite độc lập (DB_LOAI=sqlite) và chế độ kiểm thử: dùng data/cuahang.db như trước."""
    k = csdl.loai()
    if k == "sqlserver":
        return _khoi_tao_sql_server()
    if k == "du_phong":
        if not csdl.FILE_DU_PHONG.exists():
            raise csdl.LoiCSDL("Chưa có bản sao dự phòng (app chưa từng chạy được với SQL Server trên máy này).")
        return []
    _khoi_tao_sqlite()
    return []


def _khoi_tao_sql_server():
    from core import chuyen_sqlserver as cs, dong_bo
    conn = csdl.mo_sql_server()                       # lỗi → csdl.LoiKetNoi (giao diện hỏi chạy dự phòng)
    try:
        tt = cs.trang_thai(conn, SCHEMA)
        lenh = "python tools/xuat_sql_server.py"
        if not tt["bang_co"]:
            raise csdl.LoiCSDL(f"Database chưa có bảng dữ liệu của app.\nChạy trong terminal:\n  {lenh} nhap-du-lieu")
        if tt["phien_ban"] is None:
            raise csdl.LoiCSDL("Database được tạo bằng script cũ (chưa có thông tin phiên bản lược đồ).\n"
                               f"Nếu không cần giữ dữ liệu trong đó, chạy:\n  {lenh} nhap-du-lieu --ghi-de")
        if tt["phien_ban"] < PHIEN_BAN_CSDL or tt["bang_thieu"]:
            raise csdl.LoiCSDL(f"Lược đồ database (phiên bản {tt['phien_ban']}) cũ hơn app (phiên bản {PHIEN_BAN_CSDL}).\n"
                               f"Chạy:\n  {lenh} nang-cap")
        thong_bao = []
        if csdl.cho_phep_du_phong():
            try:
                thong_bao = dong_bo.khi_khoi_dong(conn)
            except Exception as e:                     # đồng bộ lỗi không chặn việc mở app
                from ui.loi import ghi_loi
                ghi_loi(e)
                thong_bao = [f"Chưa đồng bộ được bản sao dự phòng: {e}\nChi tiết trong data/loi.log."]
        return thong_bao
    finally:
        conn.close()


def _khoi_tao_sqlite(file=None):
    from core import serial
    file = Path(file or DB_FILE)
    THU_MUC_DATA.mkdir(exist_ok=True)
    phien_ban = None
    if file.exists():
        with sqlite3.connect(file) as c:
            phien_ban = c.execute("PRAGMA user_version").fetchone()[0]
            if phien_ban == 3:                # nâng cấp tại chỗ, giữ nguyên dữ liệu đang có
                c.execute("ALTER TABLE don_hang ADD COLUMN trang_thai_tt TEXT")
                c.execute("UPDATE don_hang SET phuong_thuc_tt = 'Chuyển khoản qua mã QR (VietQR)' "
                          "WHERE phuong_thuc_tt = 'Chuyển khoản ngân hàng' AND kenh = 'Online'")
                phien_ban = 4
            if phien_ban == 4:
                c.execute("ALTER TABLE don_hang ADD COLUMN phi_bao_hiem INTEGER NOT NULL DEFAULT 0")
            if 3 <= phien_ban < 7:            # kho máy cũ + thu cũ đổi mới
                co = {r[1] for r in c.execute("PRAGMA table_info(don_hang)")}
                for cot, kieu in [("ma_thu_cu", "TEXT"), ("tru_thu_cu", "INTEGER NOT NULL DEFAULT 0"),
                                  ("tro_gia_thu_cu", "INTEGER NOT NULL DEFAULT 0")]:
                    if cot not in co:
                        c.execute(f"ALTER TABLE don_hang ADD COLUMN {cot} {kieu}")
                co = {r[1] for r in c.execute("PRAGMA table_info(yeu_cau_dinh_gia)")}
                for cot, kieu in [("thanh_toan_thu_mua", "TEXT"), ("don_hang_doi_id", "INTEGER")]:
                    if cot not in co:
                        c.execute(f"ALTER TABLE yeu_cau_dinh_gia ADD COLUMN {cot} {kieu}")
            if 3 <= phien_ban < 8:            # ví voucher, xác minh sinh viên, trả góp (bảng mới tạo bằng SCHEMA)
                for bang, cot, kieu in [("khach_hang", "so_cccd", "TEXT"),
                                        ("khuyen_mai", "loai", "TEXT NOT NULL DEFAULT 'Sự kiện'"),
                                        ("khuyen_mai", "so_luong", "INTEGER NOT NULL DEFAULT 0")]:
                    if cot not in {r[1] for r in c.execute(f"PRAGMA table_info({bang})")}:
                        c.execute(f"ALTER TABLE {bang} ADD COLUMN {cot} {kieu}")
        if phien_ban < 3:                     # CSDL quá cũ: cất đi và tạo CSDL mới
            cu = file.with_name(f"cuahang_ban_cu_v{phien_ban}.db")
            if cu.exists():
                cu.unlink()
            file.rename(cu)
            phien_ban = None
    conn = _ket_noi_sqlite(file)
    try:
        with conn:
            conn.executescript(SCHEMA)
            if conn.execute("SELECT COUNT(*) FROM chi_nhanh").fetchone()[0] == 0:
                _seed(conn)
                phien_ban = None
            if phien_ban is None or phien_ban < 5:  # dữ liệu mới / bản cũ chưa có serial: sinh serial cho từng máy
                serial.bo_sung_serial(conn)
            if phien_ban is not None and phien_ban < 6:   # bản cũ chưa nhập tài khoản nhận tiền → tài khoản mặc định
                if not (conn.execute("SELECT gia_tri FROM cau_hinh WHERE khoa='so_tai_khoan'").fetchone() or [""])[0]:
                    for k in ("ngan_hang", "so_tai_khoan", "ten_tai_khoan"):
                        conn.execute("INSERT OR REPLACE INTO cau_hinh VALUES (?, ?)", (k, CAU_HINH_MAC_DINH[k]))
            if phien_ban is None or phien_ban < 8:
                bo_sung_du_lieu(conn)
            conn.execute(f"PRAGMA user_version = {PHIEN_BAN_CSDL}")
            conn.execute("""UPDATE don_hang SET trang_thai_tt = CASE
                              WHEN trang_thai = 'Hoàn thành' OR kenh = 'Tại quầy' THEN 'Đã thanh toán'
                              WHEN trang_thai = 'Đã hủy' THEN 'Không thu'
                              ELSE 'Chưa thanh toán' END WHERE trang_thai_tt IS NULL""")
            for k, v in CAU_HINH_MAC_DINH.items():
                conn.execute("INSERT OR IGNORE INTO cau_hinh VALUES (?, ?)", (k, v))
    finally:
        conn.close()


def bo_sung_du_lieu(conn):
    """Dữ liệu cho phiên bản lược đồ 8 (voucher kiểu sàn TMĐT). Chạy được nhiều lần, chỉ thêm dữ liệu còn thiếu (và gắn loại Sinh viên cho SINHVIEN10), không xóa gì.
    Dùng chung cho SQLite (khi nâng cấp / tạo mới) và SQL Server (tools/xuat_sql_server.py nang-cap)."""
    hn = datetime.now()
    ngay = lambda d: (hn + timedelta(days=d)).strftime("%Y-%m-%d")
    r = conn.execute("SELECT id FROM nguoi_dung WHERE ten_dang_nhap = 'chuchuoi'").fetchone()
    cc = r[0] if r else None
    conn.execute("UPDATE khuyen_mai SET loai = 'Sinh viên' WHERE ma_voucher = 'SINHVIEN10'")
    mau = [("NGUOIMOI", "Chào bạn mới – giảm 10% đơn đầu tiên", 10, 300000, 1000000, ngay(-1), ngay(365),
            "Người mới", 0),
           ("CUOINAM", "Săn sale mùa lễ cuối năm giảm 5%", 5, 1000000, 10000000, ngay(-1), ngay(45), "Sự kiện", 50)]
    for ma, ten, pt, toi_da, toi_thieu, tu, den, loai, sl in mau:
        if not conn.execute("SELECT 1 FROM khuyen_mai WHERE ma_voucher = ?", (ma,)).fetchone():
            conn.execute("INSERT INTO khuyen_mai (ma_voucher, ten, phan_tram_giam, giam_toi_da, don_toi_thieu, tu_ngay, "
                         "den_ngay, trang_thai, nguoi_tao_id, nguoi_duyet_id, thoi_gian_duyet, loai, so_luong) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, 'Đang áp dụng', ?, ?, ?, ?, ?)",
                         (ma, ten, pt, toi_da, toi_thieu, tu, den, cc, cc, bay_gio(), loai, sl))
    # khách demo 0900000001: đã xác minh sinh viên và đã lưu SINHVIEN10 (giữ đúng kịch bản demo / ca kiểm thử TC11)
    kh = conn.execute("SELECT id FROM khach_hang WHERE dien_thoai = '0900000001'").fetchone()
    km = conn.execute("SELECT id FROM khuyen_mai WHERE ma_voucher = 'SINHVIEN10'").fetchone()
    if kh:
        if not conn.execute("SELECT 1 FROM sinh_vien WHERE khach_hang_id = ?", (kh[0],)).fetchone():
            conn.execute("INSERT INTO sinh_vien (khach_hang_id, ma_sinh_vien, truong, email_truong, ngay_xac_minh) "
                         "VALUES (?, ?, ?, ?, ?)", (kh[0], "SV2026001", "Trường Đại học Demo",
                                                    "khachdemo@sv.demo.edu.vn", bay_gio()))
        if km and not conn.execute("SELECT 1 FROM voucher_khach WHERE khuyen_mai_id = ? AND khach_hang_id = ?",
                                   (km[0], kh[0])).fetchone():
            conn.execute("INSERT INTO voucher_khach (khuyen_mai_id, khach_hang_id, ngay_nhan, trang_thai) "
                         "VALUES (?, ?, ?, 'Chưa dùng')", (km[0], kh[0], bay_gio()))
