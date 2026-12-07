"""
core/chuyen_sqlserver.py - Schema SQL Server và chuyển dữ liệu SQLite → SQL Server (dùng bởi tools/xuat_sql_server.py).

Schema SQL Server được sinh CỐ ĐỊNH từ lược đồ db.SCHEMA (không phụ thuộc dữ liệu đang có), theo quy tắc:
  INTEGER PRIMARY KEY (cột id)      → INT IDENTITY(1,1), giữ nguyên id cũ khi nhập (SET IDENTITY_INSERT)
  INTEGER tiền (gia, tien, tong, phi, giam, tam_tinh, chi_phi, tru_thu_cu, tro_gia, don_toi_thieu) → BIGINT, khác → INT
  REAL → FLOAT  |  BLOB → VARBINARY(MAX)
  Cột ngày: tu_ngay, den_ngay, ngay, ngay_hen → DATE ; thoi_gian*, ngay_* khác → DATETIME2(0)
  TEXT có khóa / chỉ mục → NVARCHAR(255) ; TEXT dài (mô tả, ghi chú, nội dung...) → NVARCHAR(MAX) ; TEXT khác → NVARCHAR(500)
  ten_dang_nhap dùng COLLATE Vietnamese_CS_AS (phân biệt hoa/thường như SQLite) ; database dùng Vietnamese_CI_AS
  DEFAULT, CHECK, PRIMARY KEY, FOREIGN KEY, chỉ mục giữ như lược đồ gốc;
  UNIQUE trên cột cho phép NULL → chỉ mục UNIQUE có lọc WHERE cot IS NOT NULL (SQLite cho phép nhiều NULL).

Nguyên tắc an toàn: mọi bước ghi chạy trong MỘT transaction (lỗi → ROLLBACK, không ghi dở dang); không xóa bảng nếu
chưa được xác nhận (tham số xoa_cu); có đối chiếu số dòng trước khi COMMIT.
"""
import os
import re
import sqlite3

COLLATION_DB = "Vietnamese_CI_AS"
COT_PHAN_BIET_HOA = {"ten_dang_nhap"}
COT_DATE = {"tu_ngay", "den_ngay", "ngay", "ngay_hen"}
TU_TIEN = ("tien", "tong_", "phi_", "giam", "tam_tinh", "don_toi_thieu", "chi_phi", "tru_thu_cu", "tro_gia")
TU_DAI = ("mo_ta", "noi_dung", "ghi_chu", "chi_tiet", "thong_so", "giai_thich", "tra_loi", "cau_hoi", "ket_luan",
          "ket_qua", "danh_gia", "ly_do", "nhu_cau", "gia_tri", "tinh_trang")
DONG_MOI_LENH = 100


def q(ten):
    return "[" + ten.replace("]", "]]") + "]"


def chuoi(v):
    return "N'" + str(v).replace("'", "''") + "'"


# ======================================================================== đọc lược đồ gốc
def _lay_check(sql_tao_bang):
    kq, i = [], 0
    while True:
        m = re.search(r"\bCHECK\s*\(", sql_tao_bang[i:], re.I)
        if not m:
            return kq
        bd = i + m.end()
        sau, j = 1, bd
        while sau and j < len(sql_tao_bang):
            sau += {"(": 1, ")": -1}.get(sql_tao_bang[j], 0)
            j += 1
        kq.append(sql_tao_bang[bd:j - 1].strip())
        i = j


def mo_ta_schema(schema_sqlite):
    """Phân tích db.SCHEMA (qua SQLite trong bộ nhớ) → list bảng theo đúng thứ tự tạo (bảng cha trước)."""
    m = sqlite3.connect(":memory:")
    m.executescript(schema_sqlite)
    ds = []
    for ten, sql in m.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                              "ORDER BY rowid").fetchall():
        cot = [{"ten": r[1], "kieu_goc": (r[2] or "").upper(), "not_null": bool(r[3]), "mac_dinh": r[4], "pk": r[5]}
               for r in m.execute(f"PRAGMA table_info({q(ten)})")]
        pk = [c["ten"] for c in sorted(cot, key=lambda c: c["pk"]) if c["pk"]]
        chi_muc = []
        for ix in m.execute(f"PRAGMA index_list({q(ten)})").fetchall():
            if ix[3] == "pk":
                continue
            chi_muc.append({"unique": bool(ix[2]), "cot": [r[2] for r in m.execute(f"PRAGMA index_info({q(ix[1])})")]})
        fk = {}
        for r in m.execute(f"PRAGMA foreign_key_list({q(ten)})"):
            fk.setdefault(r[0], {"bang": r[2], "tu": [], "den": []})
            fk[r[0]]["tu"].append(r[3])
            fk[r[0]]["den"].append(r[4] or "id")
        identity = len(pk) == 1 and "INT" in next(c["kieu_goc"] for c in cot if c["ten"] == pk[0])
        co_chi_muc = set(pk) | {x for ix in chi_muc for x in ix["cot"]}
        for c in cot:
            c["kieu"] = kieu_cot(c["ten"], c["kieu_goc"], c["ten"] in co_chi_muc)
        ds.append({"ten": ten, "cot": cot, "pk": pk, "identity": identity, "chi_muc": chi_muc,
                   "fk": list(fk.values()), "check": _lay_check(sql or "")})
    m.close()
    return ds


def kieu_cot(cot, kieu_sqlite, co_chi_muc):
    k = (kieu_sqlite or "").upper()
    if "INT" in k:
        return "BIGINT" if cot.startswith("gia") or any(t in cot for t in TU_TIEN) else "INT"
    if "REAL" in k or "FLOA" in k or "DOUB" in k:
        return "FLOAT"
    if "BLOB" in k:
        return "VARBINARY(MAX)"
    if cot in COT_DATE:
        return "DATE"
    if cot.startswith("thoi_gian") or cot.startswith("ngay_"):
        return "DATETIME2(0)"
    if co_chi_muc:
        return "NVARCHAR(255)" + (" COLLATE Vietnamese_CS_AS" if cot in COT_PHAN_BIET_HOA else "")
    if any(t in cot for t in TU_DAI):
        return "NVARCHAR(MAX)"
    return "NVARCHAR(500)"


def _mac_dinh(dflt):
    if dflt is None:
        return ""
    d = dflt.strip()
    if re.fullmatch(r"-?\d+(\.\d+)?", d):
        return f" DEFAULT {d}"
    if d.startswith("'") and d.endswith("'"):
        return " DEFAULT N" + d
    if d.upper() in ("CURRENT_TIMESTAMP", "(DATETIME('NOW'))", "DATETIME('NOW')"):
        return " DEFAULT SYSDATETIME()"
    return ""


def ddl_bang(t):
    dong = []
    for c in t["cot"]:
        s = f"    {q(c['ten'])} {c['kieu']}"
        if t["identity"] and c["ten"] == t["pk"][0]:
            s += " IDENTITY(1,1)"
        s += " NOT NULL" if (c["not_null"] or c["pk"]) else " NULL"
        s += _mac_dinh(c["mac_dinh"])
        dong.append(s)
    if t["pk"]:
        dong.append(f"    CONSTRAINT {q('PK_' + t['ten'])} PRIMARY KEY ({', '.join(q(x) for x in t['pk'])})")
    for i, bt in enumerate(t["check"], 1):
        dong.append(f"    CONSTRAINT {q('CK_' + t['ten'] + '_' + str(i))} CHECK ({bt})")
    return f"CREATE TABLE dbo.{q(t['ten'])} (\n" + ",\n".join(dong) + "\n);"


def ddl_rang_buoc(t, chi_fk=False, bo_fk=False):
    """Chỉ mục UNIQUE / thường và khóa ngoại của một bảng."""
    kq = []
    if not chi_fk:
        not_null = {c["ten"]: c["not_null"] for c in t["cot"]}
        for ix in t["chi_muc"]:
            ten = ("UQ_" if ix["unique"] else "IX_") + t["ten"] + "_" + "_".join(ix["cot"])
            loc = [x for x in ix["cot"] if not not_null[x]]
            where = (" WHERE " + " AND ".join(f"{q(x)} IS NOT NULL" for x in loc)) if (ix["unique"] and loc) else ""
            kq.append(f"CREATE {'UNIQUE ' if ix['unique'] else ''}NONCLUSTERED INDEX {q(ten)} "
                      f"ON dbo.{q(t['ten'])} ({', '.join(q(x) for x in ix['cot'])}){where};")
    if not bo_fk:
        for fk in t["fk"]:
            kq.append(f"ALTER TABLE dbo.{q(t['ten'])} WITH CHECK ADD CONSTRAINT "
                      f"{q('FK_' + t['ten'] + '_' + '_'.join(fk['tu']))} FOREIGN KEY ({', '.join(q(x) for x in fk['tu'])}) "
                      f"REFERENCES dbo.{q(fk['bang'])} ({', '.join(q(x) for x in fk['den'])});")
    return kq


def script_schema(schema_sqlite):
    """Toàn bộ lệnh tạo bảng + ràng buộc (dạng list, mỗi phần tử một lệnh)."""
    ds = mo_ta_schema(schema_sqlite)
    return [ddl_bang(t) for t in ds] + [x for t in ds for x in ddl_rang_buoc(t)]


# ======================================================================== làm việc với SQL Server (pyodbc)
def _gia_tri_tham_so(v, kieu):
    if v is None:
        return None
    if kieu in ("INT", "BIGINT"):
        if isinstance(v, (int, float)):
            return int(v)
        return int(str(v).strip()) if str(v).strip().lstrip("-").isdigit() else None
    if kieu == "FLOAT":
        return float(v)
    if kieu.startswith("VARBINARY"):
        return bytes(v)
    if kieu.startswith("DATE"):
        return str(v).replace("T", " ").strip() or None
    return str(v)


def trang_thai(conn, schema_sqlite):
    """Database đích có những bảng nào của app, mỗi bảng bao nhiêu dòng, phiên bản lược đồ."""
    cur = conn.cursor()
    co = {r[0].lower() for r in cur.execute(
        "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA = 'dbo' AND TABLE_TYPE = 'BASE TABLE'").fetchall()}
    ds = mo_ta_schema(schema_sqlite)
    so_dong = {}
    for t in ds:
        if t["ten"].lower() in co:
            so_dong[t["ten"]] = cur.execute(f"SELECT COUNT(*) FROM dbo.{q(t['ten'])}").fetchone()[0]
    pb = None
    if "cau_hinh" in co:
        r = cur.execute("SELECT gia_tri FROM dbo.cau_hinh WHERE khoa = 'phien_ban_csdl'").fetchone()
        pb = int(r[0]) if r and str(r[0]).isdigit() else None
    return {"bang_co": [t["ten"] for t in ds if t["ten"] in so_dong],
            "bang_thieu": [t["ten"] for t in ds if t["ten"] not in so_dong],
            "so_dong": so_dong, "tong_dong": sum(so_dong.values()), "phien_ban": pb}


def kiem_tra_nguon(src):
    """Kiểm tra file SQLite nguồn trước khi chuyển: toàn vẹn, khóa ngoại, độ dài chữ so với cột SQL Server."""
    loi, canh_bao = [], []
    if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        loi.append("File SQLite nguồn bị hỏng (integrity_check không đạt).")
    fk = src.execute("PRAGMA foreign_key_check").fetchall()
    if fk:
        canh_bao.append(f"{len(fk)} dòng tham chiếu tới bản ghi không tồn tại (khóa ngoại) – vd. bảng {fk[0][0]}.")
    return loi, canh_bao


def _xoa_bang_cua_app(cur, ds):
    """Xóa các bảng của app (chỉ gọi khi người dùng đã xác nhận ghi đè). Bỏ khóa ngoại trước."""
    ten = {t["ten"].lower() for t in ds}
    for fk, bang in cur.execute("SELECT f.name, OBJECT_NAME(f.parent_object_id) FROM sys.foreign_keys f").fetchall():
        if bang.lower() in ten:
            cur.execute(f"ALTER TABLE dbo.{q(bang)} DROP CONSTRAINT {q(fk)}")
    for t in reversed(ds):
        cur.execute(f"IF OBJECT_ID(N'dbo.{t['ten']}', N'U') IS NOT NULL DROP TABLE dbo.{q(t['ten'])}")


def nhap_du_lieu(conn, src, schema_sqlite, phien_ban, xoa_cu=False, bao=print):
    """Tạo bảng (nếu chưa có) và chép toàn bộ dữ liệu từ SQLite `src` (đã ở lược đồ mới nhất) sang SQL Server.
    Tất cả trong MỘT transaction. Trả về dict số dòng {bảng: (nguồn, đích)}."""
    ds = mo_ta_schema(schema_sqlite)
    tt = trang_thai(conn, schema_sqlite)
    if tt["bang_co"] and not xoa_cu:
        raise RuntimeError(f"Database đích đã có {len(tt['bang_co'])} bảng của app ({tt['tong_dong']} dòng). "
                           "Không ghi đè khi chưa được xác nhận.")
    conn.autocommit = False
    cur = conn.cursor()
    ket_qua = {}
    try:
        if tt["bang_co"]:
            bao(f"Xóa {len(tt['bang_co'])} bảng cũ trong database đích (đã xác nhận ghi đè)...")
            _xoa_bang_cua_app(cur, ds)
        bao("Tạo bảng...")
        for t in ds:
            cur.execute(ddl_bang(t))
        for t in ds:
            cot_nguon = {r[1] for r in src.execute(f"PRAGMA table_info({q(t['ten'])})")}
            cot = [c for c in t["cot"] if c["ten"] in cot_nguon]
            rows = src.execute(f"SELECT {', '.join(q(c['ten']) for c in cot)} FROM {q(t['ten'])}").fetchall() \
                if cot else []
            if rows:
                sql = (f"INSERT INTO dbo.{q(t['ten'])} ({', '.join(q(c['ten']) for c in cot)}) "
                       f"VALUES ({', '.join('?' * len(cot))})")
                du_lieu = [[_gia_tri_tham_so(v, c["kieu"].split(" ")[0]) for v, c in zip(r, cot)] for r in rows]
                if t["identity"]:
                    cur.execute(f"SET IDENTITY_INSERT dbo.{q(t['ten'])} ON")
                cur.executemany(sql, du_lieu)
                if t["identity"]:
                    cur.execute(f"SET IDENTITY_INSERT dbo.{q(t['ten'])} OFF")
            dich = cur.execute(f"SELECT COUNT(*) FROM dbo.{q(t['ten'])}").fetchone()[0]
            ket_qua[t["ten"]] = (len(rows), dich)
            bao(f"  {t['ten']:<20} {len(rows):>6} → {dich:>6}")
        bao("Tạo khóa ngoại, UNIQUE, chỉ mục (kiểm tra toàn bộ dữ liệu theo ràng buộc)...")
        for t in ds:
            for lenh in ddl_rang_buoc(t):
                cur.execute(lenh)
        lech = {k: v for k, v in ket_qua.items() if v[0] != v[1]}
        if lech:
            raise RuntimeError(f"Số dòng lệch: {lech}")
        for k, v in (("phien_ban_csdl", str(phien_ban)), ("moc_du_lieu", os.urandom(16).hex())):
            cur.execute("UPDATE dbo.cau_hinh SET gia_tri = ? WHERE khoa = ?", v, k)
            if cur.rowcount == 0:
                cur.execute("INSERT INTO dbo.cau_hinh (khoa, gia_tri) VALUES (?, ?)", k, v)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    _dong_bo_identity(conn, ds, bao)
    return ket_qua


def _dong_bo_identity(conn, ds, bao=print):
    """Sau khi nhập id cũ: đảm bảo bộ đếm IDENTITY ≥ id lớn nhất để bản ghi mới không trùng id."""
    conn.autocommit = True
    cur = conn.cursor()
    try:
        for t in ds:
            if t["identity"]:
                cur.execute(f"DBCC CHECKIDENT ('dbo.{t['ten']}', RESEED) WITH NO_INFOMSGS")
                while cur.nextset():
                    pass
                mx, ht = cur.execute(f"SELECT MAX(id), IDENT_CURRENT('dbo.{t['ten']}') FROM dbo.{q(t['ten'])}").fetchone()
                if mx is not None and ht is not None and int(ht) < int(mx):
                    bao(f"  CẢNH BÁO: IDENTITY của {t['ten']} ({ht}) nhỏ hơn id lớn nhất ({mx}).")
    finally:
        conn.autocommit = False


def nang_cap(conn, schema_sqlite, phien_ban, bao=print):
    """Nâng cấp lược đồ về sau (KHÔNG xóa gì): thêm bảng / cột còn thiếu kèm ràng buộc, cập nhật phiên bản."""
    ds = mo_ta_schema(schema_sqlite)
    conn.autocommit = False
    cur = conn.cursor()
    co = {}
    for b, c in cur.execute("SELECT TABLE_NAME, COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
                            "WHERE TABLE_SCHEMA = 'dbo'").fetchall():
        co.setdefault(b.lower(), set()).add(c.lower())
    lenh = []
    bang_moi = [t for t in ds if t["ten"].lower() not in co]
    for t in bang_moi:
        lenh.append(ddl_bang(t))
    for t in ds:
        if t in bang_moi:
            continue
        for c in t["cot"]:
            if c["ten"].lower() not in co[t["ten"].lower()]:
                md = _mac_dinh(c["mac_dinh"])
                lenh.append(f"ALTER TABLE dbo.{q(t['ten'])} ADD {q(c['ten'])} {c['kieu']} "
                            f"{'NOT NULL' if c['not_null'] and md else 'NULL'}{md};")
    for t in bang_moi:
        lenh += ddl_rang_buoc(t)
    for t in ds:                         # khóa ngoại của cột mới thêm vào bảng cũ
        if t in bang_moi:
            continue
        for fk in t["fk"]:
            if any(x.lower() not in co[t["ten"].lower()] for x in fk["tu"]):
                lenh += [x for x in ddl_rang_buoc({**t, "chi_muc": [], "fk": [fk]})]
    try:
        for l in lenh:
            bao("  " + l.splitlines()[0][:110])
            cur.execute(l)
        cur.execute("UPDATE dbo.cau_hinh SET gia_tri = ? WHERE khoa = 'phien_ban_csdl'", str(phien_ban))
        if cur.rowcount == 0:
            cur.execute("INSERT INTO dbo.cau_hinh (khoa, gia_tri) VALUES ('phien_ban_csdl', ?)", str(phien_ban))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return lenh


# ======================================================================== file .sql cho SSMS (tùy chọn)
def _gia_tri_sql(v, kieu):
    v = _gia_tri_tham_so(v, kieu)
    if v is None:
        return "NULL"
    if isinstance(v, bytes):
        return "0x" + v.hex()
    if isinstance(v, (int, float)):
        return repr(v)
    if kieu.startswith("DATE"):
        return "'" + v + "'"
    return chuoi(v)


CHAN = ("IF @@TRANCOUNT = 0 BEGIN RAISERROR(N'Đã có lỗi ở bước trước, transaction đã hủy – dừng script.', 16, 1); "
        "SET NOEXEC ON; END\n")


def tao_file_sql(src, schema_sqlite, phien_ban, ten_db="CuaHangAI"):
    """Script đầy đủ để chạy tay trong SSMS. AN TOÀN: tự dừng nếu database đã có bảng của app."""
    ds = mo_ta_schema(schema_sqlite)
    dem, khoi = {}, []
    for t in ds:
        cot_nguon = {r[1] for r in src.execute(f"PRAGMA table_info({q(t['ten'])})")}
        cot = [c for c in t["cot"] if c["ten"] in cot_nguon]
        rows = src.execute(f"SELECT {', '.join(q(c['ten']) for c in cot)} FROM {q(t['ten'])}").fetchall()
        dem[t["ten"]] = len(rows)
        if not rows:
            continue
        k = [f"PRINT N'Chép bảng {t['ten']} ({len(rows)} dòng)...';"]
        if t["identity"]:
            k.append(f"SET IDENTITY_INSERT dbo.{q(t['ten'])} ON;")
        for i in range(0, len(rows), DONG_MOI_LENH):
            gtri = ",\n".join("(" + ", ".join(_gia_tri_sql(v, c["kieu"].split(" ")[0]) for v, c in zip(r, cot)) + ")"
                              for r in rows[i:i + DONG_MOI_LENH])
            k.append(f"INSERT INTO dbo.{q(t['ten'])} ({', '.join(q(c['ten']) for c in cot)}) VALUES\n{gtri};")
        if t["identity"]:
            k.append(f"SET IDENTITY_INSERT dbo.{q(t['ten'])} OFF;")
        khoi.append("\n".join(k))
    kiem = " OR ".join(f"OBJECT_ID(N'dbo.{t['ten']}', N'U') IS NOT NULL" for t in ds)
    doi_chieu = "\nUNION ALL ".join(f"SELECT N'{t['ten']}', {dem[t['ten']]}, (SELECT COUNT(*) FROM dbo.{q(t['ten'])})"
                                    for t in ds)
    reseed = "\n".join(f"DBCC CHECKIDENT ('dbo.{t['ten']}', RESEED) WITH NO_INFOMSGS;" for t in ds if t["identity"])
    return f"""/* Tạo database {ten_db} + {len(ds)} bảng + {sum(dem.values())} dòng dữ liệu (lược đồ phiên bản {phien_ban}).
   Tạo bởi tools/xuat_sql_server.py xuat-file. Mở trong SSMS → Execute (F5).
   AN TOÀN: nếu database đã có bảng của app, script DỪNG và không thay đổi gì.
   (Cách được khuyên dùng: python tools/xuat_sql_server.py nhap-du-lieu – có transaction và đối chiếu.) */
SET NOCOUNT ON;
SET XACT_ABORT ON;
GO
IF DB_ID(N'{ten_db}') IS NULL CREATE DATABASE {q(ten_db)} COLLATE {COLLATION_DB};
GO
USE {q(ten_db)};
GO
IF {kiem}
BEGIN
    RAISERROR(N'Database {ten_db} đã có bảng của app. Script dừng để không ghi đè dữ liệu.', 16, 1);
    SET NOEXEC ON;
END
GO
BEGIN TRANSACTION;
GO
{chr(10).join(CHAN + ddl_bang(t) + chr(10) + 'GO' for t in ds)}
{chr(10).join(CHAN + k + chr(10) + 'GO' for k in khoi)}
{CHAN}{chr(10).join(x for t in ds for x in ddl_rang_buoc(t))}
GO
{CHAN}INSERT INTO dbo.cau_hinh (khoa, gia_tri) SELECT N'phien_ban_csdl', N'{phien_ban}'
    WHERE NOT EXISTS (SELECT 1 FROM dbo.cau_hinh WHERE khoa = N'phien_ban_csdl');
UPDATE dbo.cau_hinh SET gia_tri = N'{phien_ban}' WHERE khoa = N'phien_ban_csdl';
INSERT INTO dbo.cau_hinh (khoa, gia_tri) SELECT N'moc_du_lieu', CONVERT(nvarchar(36), NEWID())
    WHERE NOT EXISTS (SELECT 1 FROM dbo.cau_hinh WHERE khoa = N'moc_du_lieu');
COMMIT TRANSACTION;
GO
{reseed}
SELECT bang, nguon AS so_dong_sqlite, dich AS so_dong_sql_server,
       CASE WHEN nguon = dich THEN N'OK' ELSE N'LỆCH' END AS khop
FROM ({doi_chieu}) AS t(bang, nguon, dich) ORDER BY bang;
GO
SET NOEXEC OFF;
GO
""", dem


def ghi_file(noi_dung, duong_dan_ra):
    os.makedirs(os.path.dirname(duong_dan_ra), exist_ok=True)
    with open(duong_dan_ra, "w", encoding="utf-8-sig", newline="\r\n") as f:   # BOM: SSMS đọc đúng tiếng Việt
        f.write(noi_dung)
