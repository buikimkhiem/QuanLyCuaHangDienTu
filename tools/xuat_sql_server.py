"""Công cụ chuyển đổi / quản trị CSDL SQL Server cho app (chạy trong terminal VS Code, ở thư mục dự án).

    python tools/xuat_sql_server.py kiem-tra              Kiểm tra kết nối, database, số bảng / số dòng, phiên bản
    python tools/xuat_sql_server.py tao-csdl              Tạo database (nếu chưa có) – KHÔNG tạo bảng, không đụng dữ liệu
    python tools/xuat_sql_server.py nhap-du-lieu          Lần đầu: tạo bảng + chép dữ liệu từ data/cuahang.db
        --nguon <file.db>   chọn file SQLite khác      --du-lieu-mau   dùng bộ dữ liệu mẫu thay vì file SQLite
        --ghi-de            database đích đã có bảng của app → XÓA và nhập lại (hỏi xác nhận, sao lưu trước)
    python tools/xuat_sql_server.py nang-cap              Về sau: thêm bảng / cột mới của app, không xóa gì
    python tools/xuat_sql_server.py sao-luu               Sao lưu dữ liệu SQL Server ra file SQLite trong data/sao_luu/
    python tools/xuat_sql_server.py xuat-file             (tùy chọn) Tạo file .sql để chạy tay trong SSMS

An toàn: file SQLite nguồn chỉ được ĐỌC (luôn sao lưu một bản trước); mọi bước ghi lên SQL Server nằm trong một
transaction có đối chiếu số dòng; không xóa bảng nào nếu không có --ghi-de và gõ xác nhận.
"""
import os
import shutil
import sqlite3
import sys
import tempfile
from datetime import datetime

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, GOC)
os.environ.setdefault("CUAHANG_CONG_CU", "1")


def _in(s=""):
    print(s, flush=True)


def _mo(database=None, autocommit=False):
    from core import csdl
    try:
        return csdl.mo_sql_server(database, autocommit=autocommit)
    except csdl.LoiKetNoi as e:
        _in(f"LỖI KẾT NỐI:\n{e}")
        sys.exit(2)


def _ban_sao_nguon(nguon, du_lieu_mau):
    """Tạo bản SQLite TẠM ở lược đồ mới nhất (không sửa file gốc). Trả về đường dẫn file tạm."""
    from core import db
    tam = os.path.join(tempfile.mkdtemp(prefix="cuahang_"), "nguon.db")
    if du_lieu_mau:
        _in("Tạo bộ dữ liệu mẫu...")
    else:
        if not os.path.exists(nguon):
            _in(f"Không thấy file nguồn {nguon}.")
            sys.exit(2)
        thu_muc = os.path.join(GOC, "data", "sao_luu")
        os.makedirs(thu_muc, exist_ok=True)
        sao = os.path.join(thu_muc, f"cuahang_truoc_chuyen_{datetime.now():%Y%m%d_%H%M%S}.db")
        with sqlite3.connect(f"file:{nguon}?mode=ro", uri=True) as a, sqlite3.connect(sao) as b:
            a.backup(b)
        with sqlite3.connect(f"file:{nguon}?mode=ro", uri=True) as a, sqlite3.connect(tam) as b:
            a.backup(b)
        _in(f"Đã sao lưu file nguồn: {sao}")
        pb = sqlite3.connect(tam).execute("PRAGMA user_version").fetchone()[0]
        _in(f"File nguồn ở lược đồ phiên bản {pb}; nâng cấp BẢN TẠM lên phiên bản {db.PHIEN_BAN_CSDL}...")
    os.environ["CUAHANG_CSDL"] = "sqlite"
    db._khoi_tao_sqlite(tam)
    return tam


def kiem_tra():
    from core import csdl, db, chuyen_sqlserver as cs
    c = csdl.doc_cau_hinh()
    _in(f"Server: {c['DB_SERVER']}   Database: {c['DB_NAME']}   "
        f"Xác thực: {'Windows' if csdl._co(c['DB_TRUSTED_CONNECTION']) else 'SQL Server (' + c['DB_USERNAME'] + ')'}")
    m = _mo("master")
    ver = m.cursor().execute("SELECT @@VERSION").fetchone()[0].splitlines()[0]
    co_db = m.cursor().execute("SELECT DB_ID(?)", c["DB_NAME"]).fetchone()[0] is not None
    m.close()
    _in(f"Kết nối OK: {ver}")
    if not co_db:
        _in(f"Database {c['DB_NAME']} CHƯA có → chạy:  python tools/xuat_sql_server.py tao-csdl")
        return
    conn = _mo()
    tt = cs.trang_thai(conn, db.SCHEMA)
    conn.close()
    _in(f"Database {c['DB_NAME']}: {len(tt['bang_co'])}/{len(tt['bang_co']) + len(tt['bang_thieu'])} bảng của app, "
        f"{tt['tong_dong']} dòng, phiên bản lược đồ {tt['phien_ban']} (app cần {db.PHIEN_BAN_CSDL})")
    for b, n in tt["so_dong"].items():
        _in(f"  {b:<20} {n:>6}")
    if tt["bang_thieu"]:
        _in(f"Thiếu bảng: {', '.join(tt['bang_thieu'])}")
    if not tt["bang_co"]:
        _in("→ Chưa có bảng: chạy  python tools/xuat_sql_server.py nhap-du-lieu")
    elif tt["phien_ban"] is None:
        _in("→ Bảng được tạo bằng script cũ (chưa có phiên bản). Nếu không cần giữ: nhap-du-lieu --ghi-de")
    elif tt["phien_ban"] < db.PHIEN_BAN_CSDL or tt["bang_thieu"]:
        _in("→ Lược đồ cũ hơn app: chạy  python tools/xuat_sql_server.py nang-cap")
    else:
        _in("→ Sẵn sàng. Chạy app:  python main.py")


def tao_csdl():
    from core import csdl, chuyen_sqlserver as cs
    ten = csdl.doc_cau_hinh()["DB_NAME"]
    m = _mo("master", autocommit=True)
    cur = m.cursor()
    if cur.execute("SELECT DB_ID(?)", ten).fetchone()[0] is not None:
        _in(f"Database {ten} đã tồn tại – không làm gì.")
    else:
        cur.execute(f"CREATE DATABASE [{ten}] COLLATE {cs.COLLATION_DB}")
        _in(f"Đã tạo database {ten} (collation {cs.COLLATION_DB}). Tiếp theo: nhap-du-lieu")
    m.close()


def nhap_du_lieu(args):
    from core import csdl, db, chuyen_sqlserver as cs, dong_bo
    ghi_de = "--ghi-de" in args
    mau = "--du-lieu-mau" in args
    nguon = args[args.index("--nguon") + 1] if "--nguon" in args else os.path.join(GOC, "data", "cuahang.db")
    ten = csdl.doc_cau_hinh()["DB_NAME"]
    m = _mo("master")
    if m.cursor().execute("SELECT DB_ID(?)", ten).fetchone()[0] is None:
        _in(f"Database {ten} chưa có → chạy trước:  python tools/xuat_sql_server.py tao-csdl")
        sys.exit(2)
    m.close()
    conn = _mo()
    tt = cs.trang_thai(conn, db.SCHEMA)
    if tt["bang_co"]:
        _in(f"Database {ten} ĐÃ CÓ {len(tt['bang_co'])} bảng của app, tổng {tt['tong_dong']} dòng.")
        if not ghi_de:
            _in("Dừng lại để không ghi đè. Nếu chắc chắn không cần dữ liệu này: thêm --ghi-de")
            sys.exit(1)
        if input(f"Gõ  XOA {ten}  để xác nhận XÓA các bảng này và nhập lại: ").strip() != f"XOA {ten}":
            _in("Không xác nhận – dừng, không thay đổi gì.")
            sys.exit(1)
        if tt["tong_dong"]:
            _in(f"Sao lưu dữ liệu hiện có: {dong_bo.sao_luu_sql_server(conn, 'truoc_ghi_de')}")
    tam = _ban_sao_nguon(nguon, mau)
    src = sqlite3.connect(tam)
    loi, canh_bao = cs.kiem_tra_nguon(src)
    for x in canh_bao:
        _in("CẢNH BÁO: " + x)
    if loi:
        _in("\n".join(loi))
        sys.exit(1)
    _in(f"Nhập dữ liệu vào {ten} (một transaction)...")
    try:
        kq = cs.nhap_du_lieu(conn, src, db.SCHEMA, db.PHIEN_BAN_CSDL, xoa_cu=bool(tt["bang_co"]), bao=_in)
    except Exception as e:
        _in(f"\nLỖI – đã ROLLBACK, database không thay đổi: {e}")
        sys.exit(1)
    finally:
        src.close()
    tong = sum(v[0] for v in kq.values())
    _in(f"\nHOÀN TẤT: {len(kq)} bảng, {tong} dòng, số dòng nguồn = đích ở mọi bảng.")
    _in("Kiểm tra đăng nhập: tài khoản cũ dùng mật khẩu cũ (hash + muối được chép nguyên vẹn).")
    try:
        dong_bo.keo_ve(conn)
        _in(f"Đã tạo bản sao dự phòng SQLite: {csdl.FILE_DU_PHONG}")
    except Exception as e:
        _in(f"(Chưa tạo được bản sao dự phòng: {e} – app sẽ tạo khi mở lần đầu.)")
    conn.close()
    _in("Chạy app:  python main.py")


def nang_cap():
    from core import db, chuyen_sqlserver as cs
    conn = _mo()
    tt = cs.trang_thai(conn, db.SCHEMA)
    if not tt["bang_co"]:
        _in("Database chưa có bảng → dùng nhap-du-lieu.")
        sys.exit(1)
    try:
        lenh = cs.nang_cap(conn, db.SCHEMA, db.PHIEN_BAN_CSDL, bao=_in)
    except Exception as e:
        _in(f"LỖI – đã ROLLBACK: {e}")
        sys.exit(1)
    _in(f"Đã nâng cấp lên phiên bản {db.PHIEN_BAN_CSDL} ({len(lenh)} thay đổi, không xóa dữ liệu).")
    conn.close()
    from core import csdl
    try:                                   # dữ liệu mặc định của phiên bản mới (voucher người mới, sự kiện...)
        with csdl.KetNoiSQLServer(_mo()) as c:
            db.bo_sung_du_lieu(c)
        _in("Đã bổ sung dữ liệu mặc định: thêm voucher mới, gắn loại Sinh viên cho SINHVIEN10 (không xóa gì).")
    except Exception as e:
        _in(f"LỖI khi bổ sung dữ liệu mặc định – đã ROLLBACK phần này: {e}")
        sys.exit(1)


def sao_luu():
    from core import dong_bo
    conn = _mo()
    _in(f"Đã sao lưu: {dong_bo.sao_luu_sql_server(conn, 'thu_cong')}")
    conn.close()


def xuat_file(args):
    from core import csdl, db, chuyen_sqlserver as cs
    nguon = args[args.index("--nguon") + 1] if "--nguon" in args else os.path.join(GOC, "data", "cuahang.db")
    tam = _ban_sao_nguon(nguon, "--du-lieu-mau" in args)
    with sqlite3.connect(tam) as src:
        script, dem = cs.tao_file_sql(src, db.SCHEMA, db.PHIEN_BAN_CSDL, csdl.doc_cau_hinh()["DB_NAME"])
    ra = os.path.join(GOC, "data", "cuahang_sqlserver.sql")
    cs.ghi_file(script, ra)
    _in(f"Đã tạo {ra}: {len(dem)} bảng, {sum(dem.values())} dòng. Script tự dừng nếu database đã có bảng của app.")


def main():
    args = sys.argv[1:]
    lenh = args[0] if args else ""
    {"kiem-tra": kiem_tra, "tao-csdl": tao_csdl, "nang-cap": nang_cap, "sao-luu": sao_luu}.get(
        lenh, lambda: None)()
    if lenh == "nhap-du-lieu":
        nhap_du_lieu(args)
    elif lenh == "xuat-file":
        xuat_file(args)
    elif lenh not in ("kiem-tra", "tao-csdl", "nang-cap", "sao-luu"):
        _in(__doc__)


if __name__ == "__main__":
    main()
