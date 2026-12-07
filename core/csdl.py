r"""
core/csdl.py - Lớp kết nối cơ sở dữ liệu. CSDL CHÍNH: Microsoft SQL Server (qua pyodbc).

Cấu hình đọc từ file .env ở thư mục dự án (xem .env.example) hoặc biến môi trường cùng tên:
    DB_LOAI=sqlserver                       sqlserver (mặc định) | sqlite (chạy độc lập, không có SQL Server)
    DB_DRIVER=                              để trống = tự chọn ODBC Driver 18 / 17 for SQL Server
    DB_SERVER=TENMAY\SQLEXPRESS              giống ô "Server name" khi đăng nhập SSMS
    DB_NAME=CuaHangAI
    DB_TRUSTED_CONNECTION=yes               yes = Windows Authentication | no = dùng DB_USERNAME / DB_PASSWORD
    DB_USERNAME=  DB_PASSWORD=
    DB_ENCRYPT=yes  DB_TRUST_SERVER_CERTIFICATE=yes  DB_TIMEOUT=8
    DB_DU_PHONG_SQLITE=yes                  cho phép tạm chạy bằng bản sao SQLite khi mất kết nối (xem core/dong_bo.py)

Ba chế độ chạy (một thời điểm chỉ MỘT CSDL làm việc):
    "sqlserver" : mọi thao tác đọc/ghi trên SQL Server.
    "du_phong"  : SQL Server không kết nối được, người dùng đồng ý → làm việc trên bản sao data/du_phong_sqlserver.db;
                  mọi thay đổi được đánh dấu và ĐẨY LÊN SQL Server ở lần mở app kế tiếp có kết nối.
    "sqlite"    : DB_LOAI=sqlite – chạy độc lập bằng data/cuahang.db (máy không cài SQL Server).

Code nghiệp vụ viết SQL một lần (tham số "?") và gọi db.ket_noi(). Lớp này lo phần khác biệt (hàm sang_tsql):
    chuỗi '...' → N'...'  |  LIMIT n → OFFSET 0 ROWS FETCH NEXT n ROWS ONLY  |  substr(cot,1,n) → CONVERT(nvarchar(n),cot,120)
    AVG(x) → AVG(1.0*x)   |  INSERT vào bảng có cột id tự tăng → OUTPUT INSERTED.id (thay cho lastrowid)
Kết quả trả về là lớp Dong: r["ten"], r[0], dict(r), r.keys() – giống sqlite3.Row ở mọi module.
Mỗi `with db.ket_noi() as conn:` là MỘT transaction: thoát bình thường → COMMIT, có lỗi → ROLLBACK; luôn đóng kết nối
(ODBC tự giữ pool kết nối nên mở lại rất nhanh; mỗi luồng dùng kết nối riêng, không chia sẻ giữa các luồng).
"""
import datetime as _dt
import decimal
import os
import re
import sqlite3
import uuid
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
FILE_ENV = GOC / ".env"
FILE_DU_PHONG = GOC / "data" / "du_phong_sqlserver.db"      # bản sao SQLite của SQL Server (chế độ dự phòng)

DRIVER_UU_TIEN = ["ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "ODBC Driver 13 for SQL Server",
                  "SQL Server Native Client 11.0", "SQL Server"]
MAC_DINH = {"DB_LOAI": "sqlserver", "DB_DRIVER": "", "DB_SERVER": "localhost\\SQLEXPRESS", "DB_NAME": "CuaHangAI",
            "DB_TRUSTED_CONNECTION": "yes", "DB_USERNAME": "", "DB_PASSWORD": "", "DB_ENCRYPT": "yes",
            "DB_TRUST_SERVER_CERTIFICATE": "yes", "DB_TIMEOUT": "8", "DB_DU_PHONG_SQLITE": "yes"}


class LoiKetNoi(Exception):
    """Không kết nối được SQL Server (thông báo kèm cách sửa, KHÔNG chứa mật khẩu)."""


class LoiCSDL(Exception):
    """Kết nối được nhưng database chưa sẵn sàng (chưa tạo bảng / phiên bản cũ) – cần chạy công cụ chuyển đổi."""


_che_do_tam = None          # "du_phong" khi người dùng chọn tạm chạy bản sao SQLite


def _doc_env(file):
    """Đọc file .env (dùng python-dotenv nếu đã cài, không thì tự đọc dạng KEY=VALUE)."""
    if not file.exists():
        return {}
    try:
        from dotenv import dotenv_values
        return {k: (v or "") for k, v in dotenv_values(file).items()}
    except ImportError:
        kq = {}
        for dong in file.read_text(encoding="utf-8-sig").splitlines():
            dong = dong.strip()
            if not dong or dong.startswith("#") or "=" not in dong:
                continue
            k, v = dong.split("=", 1)
            v = v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
                v = v[1:-1]
            else:
                v = re.split(r"\s+#", v, 1)[0].strip()
            kq[k.strip()] = v
        return kq


def doc_cau_hinh():
    c = dict(MAC_DINH)
    c.update({k: v for k, v in _doc_env(FILE_ENV).items() if k in MAC_DINH})
    c.update({k: os.environ[k] for k in MAC_DINH if os.environ.get(k)})
    c["loai"] = c["DB_LOAI"].strip().lower()
    if os.environ.get("CUAHANG_CSDL"):                    # dùng khi chạy kiểm thử
        c["loai"] = os.environ["CUAHANG_CSDL"].lower()
    if _che_do_tam:
        c["loai"] = _che_do_tam
    return c


def _co(v):
    return str(v).strip().lower() in ("1", "yes", "true", "y", "co", "có")


def loai():
    return doc_cau_hinh()["loai"]


def la_sql_server():
    return loai() in ("sqlserver", "gia_lap")


def cho_phep_du_phong():
    return _co(doc_cau_hinh()["DB_DU_PHONG_SQLITE"])


def dung_du_phong():
    """Chuyển sang chế độ dự phòng (bản sao SQLite) cho tới khi tắt app."""
    global _che_do_tam
    _che_do_tam = "du_phong"


def mo_ta():
    c = doc_cau_hinh()
    if c["loai"] == "sqlserver":
        return f"SQL Server – {c['DB_SERVER']} / {c['DB_NAME']}"
    if c["loai"] == "du_phong":
        return "DỰ PHÒNG SQLite (mất kết nối SQL Server) – thay đổi sẽ đồng bộ lên SQL Server khi có kết nối"
    if c["loai"] == "gia_lap":
        return "SQL Server (giả lập kiểm thử trên SQLite)"
    return "SQLite độc lập – data/cuahang.db"


# ---------------------------------------------------------------- dịch SQLite → T-SQL
BANG_CO_ID = set()           # bảng có cột id tự tăng (db.py điền vào)
_RE_CHUOI = re.compile(r"('(?:[^']|'')*')")
_CAM = [(r"\bOR\s+(IGNORE|REPLACE)\b", "INSERT OR IGNORE/REPLACE"), (r"\bON\s+CONFLICT\b", "ON CONFLICT"),
        (r"\bPRAGMA\b", "PRAGMA"), (r"\|\|", "toán tử ||"), (r"\bIFNULL\s*\(", "IFNULL"),
        (r"\bGROUP_CONCAT\b", "GROUP_CONCAT"), (r"\bstrftime\s*\(", "strftime"), (r"\bjulianday\b", "julianday"),
        (r"\bIS\s+(NOT\s+)?\?", "IS [NOT] ?"), (r"\bdate\s*\(", "date()"), (r"\bdatetime\s*\(", "datetime()")]


class LoiCuPhap(Exception):
    pass


def sang_tsql(sql):
    """Dịch một câu lệnh viết cho SQLite sang T-SQL. Trả về (sql_moi, co_output_id)."""
    phan = _RE_CHUOI.split(sql)
    ma = [p for i, p in enumerate(phan) if i % 2 == 0]
    toan_ma = " ".join(ma)
    for mau, ten in _CAM:
        if re.search(mau, toan_ma, re.I):
            raise LoiCuPhap(f"Câu lệnh dùng cú pháp chỉ có ở SQLite ({ten}): {sql[:120]}")
    out = []
    for i, p in enumerate(phan):
        if i % 2 == 1:                                    # chuỗi hằng → N'...'
            truoc = out[-1] if out else ""
            out.append(p if re.search(r"(?<![\w])N$", truoc) else "N" + p)
            continue
        p = re.sub(r"\bsubstr\(\s*([\w.]+)\s*,\s*1\s*,\s*(\d+)\s*\)", r"CONVERT(nvarchar(\2), \1, 120)", p, flags=re.I)
        p = re.sub(r"\bsubstr\(", "SUBSTRING(", p, flags=re.I)
        p = re.sub(r"\bAVG\(\s*", "AVG(1.0 * ", p, flags=re.I)
        p = re.sub(r"\bLENGTH\(", "LEN(", p, flags=re.I)
        out.append(p)
    kq = "".join(out)
    m = re.search(r"\bLIMIT\s+(\?|\d+)\s*$", kq, re.I)
    if m:
        if not re.search(r"\bORDER\s+BY\b", kq[:m.start()], re.I):
            raise LoiCuPhap("LIMIT cần đi kèm ORDER BY: " + sql[:120])
        kq = kq[:m.start()] + f"OFFSET 0 ROWS FETCH NEXT {m.group(1)} ROWS ONLY"
    elif re.search(r"\bLIMIT\b", kq, re.I):
        raise LoiCuPhap("LIMIT chỉ được đặt ở cuối câu lệnh: " + sql[:120])
    co_id = False
    m = re.match(r"\s*INSERT\s+INTO\s+(\w+)\s*(\([^)]*\))\s*(VALUES|SELECT)\b", kq, re.I | re.S)
    if m and m.group(1) in BANG_CO_ID and "OUTPUT" not in kq.upper():
        kq = kq[:m.end(2)] + " OUTPUT INSERTED.id " + kq[m.start(3):]
        co_id = True
    return kq, co_id


def tsql_ve_sqlite(sql):
    """Chỉ dùng cho chế độ 'gia_lap' khi kiểm thử: dịch ngược T-SQL đã sinh về SQLite để chạy được."""
    phan = _RE_CHUOI.split(sql)
    out = []
    for i, p in enumerate(phan):
        if i % 2 == 1:
            out.append(p)
            continue
        if i + 1 < len(phan):
            p = re.sub(r"(?<![\w])N$", "", p)
        p = re.sub(r"CONVERT\(nvarchar\((\d+)\), ([\w.]+), 120\)", r"substr(\2, 1, \1)", p)
        p = p.replace("SUBSTRING(", "substr(").replace("LEN(", "length(")
        out.append(p)
    kq = "".join(out)
    kq = re.sub(r"OFFSET 0 ROWS FETCH NEXT (\?|\d+) ROWS ONLY", r"LIMIT \1", kq)
    if " OUTPUT INSERTED.id " in kq:
        kq = kq.replace(" OUTPUT INSERTED.id ", " ") + " RETURNING id"
    return kq


def _tach_phay(s):
    cap, kq, buf = 0, [], ""
    for ch in s:
        cap += {"(": 1, ")": -1}.get(ch, 0)
        if ch == "," and cap == 0:
            kq.append(buf)
            buf = ""
        else:
            buf += ch
    return kq + [buf]


def kiem_tra_tsql_nghiem(sql):
    """Bắt các lỗi mà SQLite bỏ qua nhưng SQL Server báo lỗi (dùng khi kiểm thử chế độ gia_lap)."""
    ma = " ".join(p for i, p in enumerate(_RE_CHUOI.split(sql)) if i % 2 == 0)
    u = re.sub(r"\s+", " ", ma)
    loi = []
    if re.search(r"GROUP BY", u, re.I):
        if re.search(r"SELECT\s+(DISTINCT\s+)?\w+\.\*", u, re.I) and not re.search(r"\(SELECT", u, re.I):
            loi.append("SELECT x.* cùng GROUP BY")
        bi_danh = set(re.findall(r"\bAS\s+(\w+)", u, re.I))
        for gb in re.findall(r"GROUP BY ([\w., ]+?)(?:\s+ORDER|\s+HAVING|\)|$)", u, re.I):
            for cot in [c.strip() for c in gb.split(",")]:
                if cot in bi_danh and "." not in cot:
                    loi.append(f"GROUP BY theo bí danh {cot}")
        # mọi cột không gộp trong SELECT phải có trong GROUP BY
        m = re.match(r"\s*SELECT\s+(.*?)\s+FROM\s", u, re.I)
        gb = re.search(r"GROUP BY (.+?)(?:\s+ORDER BY|\s+HAVING|\s+OFFSET|$)", u, re.I)
        if m and gb and "(SELECT" not in m.group(1).upper():
            nhom = {c.strip().lower() for c in _tach_phay(gb.group(1))}
            for c in _tach_phay(m.group(1)):
                bieu_thuc = re.sub(r"\s+AS\s+\w+\s*$", "", c.strip(), flags=re.I).lower()
                if re.search(r"\b(sum|count|avg|min|max)\s*\(", bieu_thuc) or re.fullmatch(r"[\d.]+", bieu_thuc):
                    continue
                if bieu_thuc not in nhom:
                    loi.append(f"cột '{bieu_thuc}' không nằm trong GROUP BY")
    if re.search(r"\(\s*SELECT[^()]*\bORDER BY\b[^()]*\)", u, re.I) and not re.search(r"FETCH NEXT|TOP", u, re.I):
        loi.append("ORDER BY trong truy vấn con")
    for m in re.finditer(r"\bFROM\s*\(", u, re.I):
        cap, j = 1, m.end()
        while cap and j < len(u):
            cap += {"(": 1, ")": -1}.get(u[j], 0)
            j += 1
        sau = re.match(r"\s*(AS\s+)?(\w+)", u[j:], re.I)
        if not sau or sau.group(2).upper() in ("WHERE", "GROUP", "ORDER", "JOIN", "LEFT", "INNER", "UNION", "OFFSET"):
            loi.append("bảng con trong FROM thiếu bí danh")
    if re.search(r"\b(SUM|COUNT|MAX|MIN)\(\s*[\w.]+\s*(=|<>|!=|<|>)", u, re.I):
        loi.append("biểu thức so sánh trong hàm gộp (SQL Server không có kiểu boolean)")
    if loi:
        raise LoiCuPhap("; ".join(loi) + " :: " + sql[:200])


# ---------------------------------------------------------------- dòng dữ liệu & con trỏ
def _doi_gia_tri(v):
    if isinstance(v, _dt.datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, _dt.date):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, decimal.Decimal):
        return int(v) if v == v.to_integral_value() and "." not in str(v) else float(v)
    return v


class Dong:
    """Một dòng kết quả: r['ten_cot'], r[0], dict(r), r.keys() – giống sqlite3.Row."""
    __slots__ = ("_cot", "_gt")

    def __init__(self, cot, gt):
        self._cot, self._gt = cot, gt

    def __getitem__(self, k):
        if isinstance(k, (int, slice)):
            return self._gt[k]
        try:
            return self._gt[self._cot[k]]
        except KeyError:
            raise IndexError(f"Không có cột {k}") from None

    def keys(self):
        return list(self._cot)

    def __iter__(self):
        return iter(self._gt)

    def __len__(self):
        return len(self._gt)

    def __repr__(self):
        return repr(dict(zip(self._cot, self._gt)))


class ConTro:
    def __init__(self, rows=None, lastrowid=None, rowcount=-1):
        self._rows = rows or []
        self.lastrowid = lastrowid
        self.rowcount = rowcount
        self._i = 0

    def fetchone(self):
        if self._i >= len(self._rows):
            return None
        self._i += 1
        return self._rows[self._i - 1]

    def fetchall(self):
        kq = self._rows[self._i:]
        self._i = len(self._rows)
        return kq

    def __iter__(self):
        return iter(self.fetchall())


class KetNoiSQLServer:
    """Bọc kết nối pyodbc để dùng giống sqlite3.Connection trong code nghiệp vụ."""

    def __init__(self, conn, gia_lap=False):
        self._c = conn
        self._gia_lap = gia_lap
        self._da_ghi = False

    def execute(self, sql, tham_so=()):
        tsql, co_id = sang_tsql(sql)
        if re.match(r"\s*(INSERT|UPDATE|DELETE|MERGE)\b", tsql, re.I):
            self._da_ghi = True
        if self._gia_lap:
            kiem_tra_tsql_nghiem(tsql)
            tsql = tsql_ve_sqlite(tsql)
        cur = self._c.cursor()
        try:
            try:
                if tham_so:
                    cur.execute(tsql, list(tham_so))
                else:
                    cur.execute(tsql)
            except Exception as e:                       # lỗi từ SQL Server → thông báo dễ hiểu
                raise _loi_de_hieu(e) from e
            rows, lastrowid = [], None
            if cur.description:
                cot = {}
                for i, d in enumerate(cur.description):
                    cot.setdefault(d[0], i)          # trùng tên cột: lấy cột đầu tiên, giống sqlite3.Row
                rows = [Dong(cot, tuple(_doi_gia_tri(v) for v in r)) for r in cur.fetchall()]
                if co_id and rows:
                    lastrowid, rows = rows[0][0], []
            return ConTro(rows, lastrowid, cur.rowcount if not co_id else 1)
        finally:
            cur.close()

    def executemany(self, sql, ds):
        for ts in ds:
            self.execute(sql, ts)

    def _ghi_moc(self):
        """Transaction có ghi dữ liệu → đổi 'mốc dữ liệu' (dùng để phát hiện xung đột khi đồng bộ bản dự phòng)."""
        if not self._da_ghi or self._gia_lap:
            return
        cur = self._c.cursor()
        try:
            cur.execute("UPDATE cau_hinh SET gia_tri = ? WHERE khoa = 'moc_du_lieu'", [uuid.uuid4().hex])
        finally:
            cur.close()
        self._da_ghi = False

    def commit(self):
        self._ghi_moc()
        self._c.commit()

    def rollback(self):
        self._da_ghi = False
        self._c.rollback()

    def close(self):
        self._c.close()

    def __enter__(self):
        return self

    def __exit__(self, kieu, *_):
        try:
            if kieu is None:
                self.commit()
            else:
                self._c.rollback()
        except Exception as e:
            raise _loi_de_hieu(e) from e
        finally:
            self._c.close()
        return False


class LoiDuLieu(ValueError):
    """Lỗi từ SQL Server đã được diễn giải (là ValueError nên giao diện hiện thành hộp thoại thông thường)."""


def _loi_de_hieu(e):
    if isinstance(e, (LoiCuPhap, ValueError)):
        return e
    t = str(e)
    if "2627" in t or "2601" in t:
        return LoiDuLieu("Dữ liệu bị trùng với bản ghi đã có (mã, serial, số điện thoại...).")
    if "547" in t and ("CHECK" in t or "FOREIGN KEY" in t or "REFERENCE" in t):
        return LoiDuLieu("Thao tác vi phạm ràng buộc dữ liệu (số lượng âm, bản ghi liên quan không tồn tại...). "
                         "Không có gì được ghi.")
    if "8152" in t or "2628" in t or "truncated" in t:
        return LoiDuLieu("Nội dung nhập quá dài so với giới hạn của CSDL.")
    if "1205" in t:
        return LoiDuLieu("CSDL đang bận (xung đột với thao tác khác). Vui lòng thử lại.")
    if any(x in t for x in ("08S01", "08001", "10054", "Communication link failure", "TCP Provider")):
        return LoiDuLieu("Mất kết nối tới SQL Server. Thao tác chưa được ghi. Kiểm tra mạng / dịch vụ SQL Server "
                         "rồi thử lại (hoặc mở lại app để dùng chế độ dự phòng).")
    return e


# ---------------------------------------------------------------- mở kết nối
def _chuoi_ket_noi(c, database=None):
    import pyodbc
    driver = c["DB_DRIVER"].strip()
    if not driver:
        co = pyodbc.drivers()
        driver = next((d for d in DRIVER_UU_TIEN if d in co), None)
        if not driver:
            raise LoiKetNoi("Máy chưa có driver ODBC cho SQL Server.\n"
                            "Cài \"Microsoft ODBC Driver 18 for SQL Server\" (bản x64) rồi mở lại app.\n"
                            f"Driver đang có: {', '.join(co) or '(không có)'}")
    s = f"DRIVER={{{driver}}};SERVER={c['DB_SERVER']};DATABASE={database or c['DB_NAME']};"
    if _co(c["DB_TRUSTED_CONNECTION"]):
        s += "Trusted_Connection=yes;"
    else:
        if not c["DB_USERNAME"]:
            raise LoiKetNoi("DB_TRUSTED_CONNECTION=no nhưng chưa điền DB_USERNAME / DB_PASSWORD trong file .env.")
        s += f"UID={c['DB_USERNAME']};PWD={{{c['DB_PASSWORD'].replace('}', '}}')}}};"
    if "ODBC Driver" in driver:
        s += f"Encrypt={'yes' if _co(c['DB_ENCRYPT']) else 'no'};"
        s += f"TrustServerCertificate={'yes' if _co(c['DB_TRUST_SERVER_CERTIFICATE']) else 'no'};"
    return s


def mo_sql_server(database=None, autocommit=False):
    """Mở kết nối pyodbc tới SQL Server. Lỗi → LoiKetNoi với hướng dẫn (không lộ mật khẩu)."""
    c = doc_cau_hinh()
    try:
        import pyodbc
    except ImportError:
        raise LoiKetNoi("Chưa cài thư viện pyodbc.\nMở terminal trong VS Code và chạy:  pip install -r requirements.txt") from None
    try:
        return pyodbc.connect(_chuoi_ket_noi(c, database), timeout=int(c["DB_TIMEOUT"] or 8), autocommit=autocommit)
    except pyodbc.Error as e:
        chi_tiet = str(e)
        if c["DB_PASSWORD"]:
            chi_tiet = chi_tiet.replace(c["DB_PASSWORD"], "***")
        raise LoiKetNoi(f"Không kết nối được SQL Server \"{c['DB_SERVER']}\" (database {database or c['DB_NAME']}).\n\n"
                        f"Chi tiết: {chi_tiet}\n\nKiểm tra:\n"
                        "  • Dịch vụ SQL Server đang chạy (services.msc → SQL Server (SQLEXPRESS) → Start)\n"
                        "  • DB_SERVER trong file .env giống ô Server name khi đăng nhập SSMS\n"
                        "  • Đã tạo database bằng:  python tools/xuat_sql_server.py tao-csdl") from None


def kiem_tra_ket_noi():
    """Trả về (True, mô tả phiên bản SQL Server) hoặc (False, lý do)."""
    try:
        conn = mo_sql_server()
    except LoiKetNoi as e:
        return False, str(e)
    try:
        ver = conn.cursor().execute("SELECT @@VERSION").fetchone()[0].splitlines()[0]
        return True, ver
    finally:
        conn.close()


class _SQLiteTheoDoi(sqlite3.Connection):
    """Kết nối SQLite ở chế độ dự phòng: transaction có ghi dữ liệu → đánh dấu 'cần đẩy lên SQL Server'."""

    def __exit__(self, kieu, gt, tb):
        kq = super().__exit__(kieu, gt, tb)
        if kieu is None and self.total_changes > 0:
            try:
                self.execute("UPDATE cau_hinh SET gia_tri='1' WHERE khoa='dong_bo_cho_day_len'")
                if self.execute("SELECT changes()").fetchone()[0] == 0:
                    self.execute("INSERT INTO cau_hinh (khoa, gia_tri) VALUES ('dong_bo_cho_day_len', '1')")
                self.commit()
            except sqlite3.Error:
                pass
        return kq


def mo_ket_noi(file_sqlite):
    k = loai()
    if k == "sqlserver":
        return KetNoiSQLServer(mo_sql_server())
    if k == "du_phong":
        conn = sqlite3.connect(FILE_DU_PHONG, factory=_SQLiteTheoDoi)
    else:
        conn = sqlite3.connect(file_sqlite)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if k == "gia_lap":
        return KetNoiSQLServer(conn, gia_lap=True)
    return conn
