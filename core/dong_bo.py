"""
core/dong_bo.py - Bản sao dự phòng SQLite và đồng bộ với SQL Server.

  data/du_phong_sqlserver.db  = bản sao đầy đủ của SQL Server, được làm mới (KÉO VỀ):
      • mỗi lần mở app có kết nối SQL Server, • khi tắt app, • khi bấm "Đồng bộ ngay" (Cài đặt thanh toán & QR).
  Mở app mà không kết nối được SQL Server → người dùng chọn chạy DỰ PHÒNG: app làm việc trên bản sao này,
  mọi transaction có ghi dữ liệu đánh dấu cau_hinh.dong_bo_cho_day_len = 1 (xem csdl._SQLiteTheoDoi).
  Lần mở app kế tiếp có kết nối → ĐẨY LÊN: so sánh bản sao với SQL Server theo khóa chính, chỉ chép phần khác
  (thêm / sửa / xóa) trong MỘT transaction, sao lưu SQL Server ra file trước khi ghi.

Phát hiện xung đột: mỗi transaction ghi trên SQL Server đổi cau_hinh.moc_du_lieu. Bản sao nhớ mốc lúc kéo về
(moc_dong_bo). Nếu SQL Server đã thay đổi sau lần kéo về (mốc khác) mà bản sao cũng có thay đổi offline, app KHÔNG
tự ghi đè: bản sao offline được cất vào data/sao_luu/ để xử lý tay, rồi kéo dữ liệu mới từ SQL Server về.
"""
import collections
import os
import shutil
import sqlite3
from datetime import datetime

from core import csdl, db, chuyen_sqlserver as cs

KHOA_RIENG = ("moc_du_lieu", "moc_dong_bo", "dong_bo_cho_day_len", "dong_bo_luc", "phien_ban_csdl")
THU_MUC_SAO_LUU = db.THU_MUC_DATA / "sao_luu"


def _cot_tren_server(cur, bang):
    return [r[0] for r in cur.execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = 'dbo' "
                                      "AND TABLE_NAME = ? ORDER BY ORDINAL_POSITION", bang).fetchall()]


def _lay_moc(cur):
    r = cur.execute("SELECT gia_tri FROM dbo.cau_hinh WHERE khoa = 'moc_du_lieu'").fetchone()
    return r[0] if r else None


def keo_ve(conn=None, dich=None):
    """SQL Server → file SQLite (mặc định là bản sao dự phòng). Ghi ra file tạm rồi thay thế, không để file dở dang."""
    tu_mo = conn is None
    conn = conn or csdl.mo_sql_server()
    dich = str(dich or csdl.FILE_DU_PHONG)
    os.makedirs(os.path.dirname(dich), exist_ok=True)
    tam = dich + ".tam"
    if os.path.exists(tam):
        os.remove(tam)
    try:
        cur = conn.cursor()
        moc = _lay_moc(cur)
        sl = sqlite3.connect(tam)
        sl.executescript(db.SCHEMA)
        sl.execute("PRAGMA foreign_keys = OFF")
        for t in cs.mo_ta_schema(db.SCHEMA):
            co = set(_cot_tren_server(cur, t["ten"]))
            cot = [c["ten"] for c in t["cot"] if c["ten"] in co]
            if not cot:
                continue
            rows = cur.execute(f"SELECT {', '.join(cs.q(c) for c in cot)} FROM dbo.{cs.q(t['ten'])}").fetchall()
            sl.executemany(f"INSERT INTO {cs.q(t['ten'])} ({', '.join(cs.q(c) for c in cot)}) "
                           f"VALUES ({', '.join('?' * len(cot))})",
                           [tuple(csdl._doi_gia_tri(v) for v in r) for r in rows])
        for k, v in (("moc_dong_bo", moc or ""), ("dong_bo_cho_day_len", "0"), ("dong_bo_luc", db.bay_gio())):
            sl.execute("DELETE FROM cau_hinh WHERE khoa = ?", (k,))
            sl.execute("INSERT INTO cau_hinh (khoa, gia_tri) VALUES (?, ?)", (k, v))
        sl.execute(f"PRAGMA user_version = {db.PHIEN_BAN_CSDL}")
        sl.commit()
        sl.close()
        os.replace(tam, dich)
    finally:
        if tu_mo:
            conn.close()
        if os.path.exists(tam):
            os.remove(tam)
    return dich


def sao_luu_sql_server(conn, nhan):
    THU_MUC_SAO_LUU.mkdir(parents=True, exist_ok=True)
    return keo_ve(conn, THU_MUC_SAO_LUU / f"sqlserver_{nhan}_{datetime.now():%Y%m%d_%H%M%S}.db")


def trang_thai_ban_sao():
    f = csdl.FILE_DU_PHONG
    if not f.exists():
        return {"co": False}
    with sqlite3.connect(f) as c:
        g = {k: v for k, v in c.execute("SELECT khoa, gia_tri FROM cau_hinh WHERE khoa IN "
                                        "('moc_dong_bo', 'dong_bo_cho_day_len', 'dong_bo_luc')")}
    return {"co": True, "cho_day_len": g.get("dong_bo_cho_day_len") == "1", "moc": g.get("moc_dong_bo"),
            "luc": g.get("dong_bo_luc")}


def _chuan(v):
    v = csdl._doi_gia_tri(v)
    return float(v) if isinstance(v, float) else v


def day_len(conn):
    """Bản sao (có thay đổi offline) → SQL Server, chỉ chép phần khác. Trả về số dòng thêm / sửa / xóa."""
    ds = cs.mo_ta_schema(db.SCHEMA)
    src = sqlite3.connect(csdl.FILE_DU_PHONG)
    sao_luu_sql_server(conn, "truoc_dong_bo")
    conn.autocommit = False
    cur = conn.cursor()
    dem = collections.Counter()
    try:
        ke_hoach = []
        for t in ds:
            cot = [c["ten"] for c in t["cot"]]
            loc = " WHERE khoa NOT IN (" + ", ".join("'" + k + "'" for k in KHOA_RIENG) + ")" if t["ten"] == "cau_hinh" else ""
            a = [tuple(_chuan(v) for v in r) for r in
                 cur.execute(f"SELECT {', '.join(cs.q(c) for c in cot)} FROM dbo.{cs.q(t['ten'])}{loc}").fetchall()]
            b = [tuple(_chuan(v) for v in r) for r in
                 src.execute(f"SELECT {', '.join(cs.q(c) for c in cot)} FROM {cs.q(t['ten'])}{loc}").fetchall()]
            if t["pk"]:
                ip = [cot.index(k) for k in t["pk"]]
                ma = {tuple(r[i] for i in ip): r for r in a}
                mb = {tuple(r[i] for i in ip): r for r in b}
                them = [mb[k] for k in mb if k not in ma]
                sua = [mb[k] for k in mb if k in ma and mb[k] != ma[k]]
                xoa = [ma[k] for k in ma if k not in mb]
            else:
                ca, cb = collections.Counter(a), collections.Counter(b)
                them, sua, xoa = list((cb - ca).elements()), [], list((ca - cb).elements())
            ke_hoach.append((t, cot, them, sua, xoa))
        for t, cot, them, _s, _x in ke_hoach:                      # 1) thêm (bảng cha trước)
            if not them:
                continue
            if t["identity"]:
                cur.execute(f"SET IDENTITY_INSERT dbo.{cs.q(t['ten'])} ON")
            cur.executemany(f"INSERT INTO dbo.{cs.q(t['ten'])} ({', '.join(cs.q(c) for c in cot)}) "
                            f"VALUES ({', '.join('?' * len(cot))})", [list(r) for r in them])
            if t["identity"]:
                cur.execute(f"SET IDENTITY_INSERT dbo.{cs.q(t['ten'])} OFF")
            dem["them"] += len(them)
        for t, cot, _t, sua, _x in ke_hoach:                       # 2) sửa
            khac = [c for c in cot if c not in t["pk"]]
            for r in sua:
                d = dict(zip(cot, r))
                cur.execute(f"UPDATE dbo.{cs.q(t['ten'])} SET {', '.join(cs.q(c) + ' = ?' for c in khac)} "
                            f"WHERE {' AND '.join(cs.q(k) + ' = ?' for k in t['pk'])}",
                            *([d[c] for c in khac] + [d[k] for k in t["pk"]]))
            dem["sua"] += len(sua)
        for t, cot, _t, _s, xoa in reversed(ke_hoach):            # 3) xóa (bảng con trước)
            for r in xoa:
                d = dict(zip(cot, r))
                khoa = t["pk"] or cot
                cur.execute(f"DELETE TOP (1) FROM dbo.{cs.q(t['ten'])} WHERE "
                            + " AND ".join(f"({cs.q(k)} = ? OR ({cs.q(k)} IS NULL AND ? IS NULL))" for k in khoa),
                            *[x for k in khoa for x in (d[k], d[k])])
            dem["xoa"] += len(xoa)
        cur.execute("UPDATE dbo.cau_hinh SET gia_tri = ? WHERE khoa = 'moc_du_lieu'", os.urandom(16).hex())
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        src.close()
    cs._dong_bo_identity(conn, ds, bao=lambda s: None)
    return dict(dem)


def khi_khoi_dong(conn):
    """Gọi khi app mở và đã kết nối SQL Server. Trả về danh sách thông báo cho người dùng."""
    tb = []
    tt = trang_thai_ban_sao()
    if tt["co"] and tt["cho_day_len"]:
        moc_server = _lay_moc(conn.cursor())
        if moc_server == tt["moc"]:
            dem = day_len(conn)
            tb.append(f"Đã đồng bộ các thay đổi làm ở chế độ dự phòng lên SQL Server: thêm {dem.get('them', 0)}, "
                      f"sửa {dem.get('sua', 0)}, xóa {dem.get('xoa', 0)} dòng.")
        else:
            THU_MUC_SAO_LUU.mkdir(parents=True, exist_ok=True)
            cat = THU_MUC_SAO_LUU / f"du_lieu_offline_xung_dot_{datetime.now():%Y%m%d_%H%M%S}.db"
            shutil.copy2(csdl.FILE_DU_PHONG, cat)
            tb.append("SQL Server đã có thay đổi khác trong lúc app chạy dự phòng, nên app KHÔNG tự ghi đè.\n"
                      f"Dữ liệu làm offline được cất ở:\n{cat}\nhãy đối chiếu và nhập lại phần cần thiết.")
    keo_ve(conn)
    return tb
