"""
core/qr.py - Tạo mã QR bằng Python thuần (không cần cài thư viện) + nội dung chuyển khoản chuẩn VietQR.

  ma_tran_qr(text)        -> ma trận True/False (ô đen/trắng) của mã QR
  luu_png(text, file)     -> lưu mã QR ra ảnh PNG (để in, dán lên quầy...)
  svg(text)               -> chuỗi SVG (dùng cho trang web trên điện thoại)
  noi_dung_vietqr(...)    -> chuỗi VietQR: app ngân hàng quét sẽ tự điền ngân hàng, số tài khoản, số tiền, nội dung

Thuật toán mã hóa QR theo chuẩn ISO/IEC 18004 (chế độ byte, mức sửa lỗi M), tham khảo cách cài đặt
của thư viện mã nguồn mở "QR Code generator" (Project Nayuki, giấy phép MIT).
"""
import struct
import zlib

# ---------------------------------------------------------------- bảng tra theo chuẩn (chỉ số = phiên bản 1..40)
_ECC_MOI_KHOI = {  # số byte sửa lỗi mỗi khối
    "L": (-1, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30, 26, 28,
          30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30),
    "M": (-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28, 28, 28,
          28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28),
}
_SO_KHOI = {
    "L": (-1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12, 12, 13, 14, 15, 16, 17,
          18, 19, 19, 20, 21, 22, 24, 25),
    "M": (-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25, 26, 28, 29,
          31, 33, 35, 37, 38, 40, 43, 45, 47, 49),
}
_BIT_MUC = {"L": 1, "M": 0}   # mã 2 bit của mức sửa lỗi trong vùng định dạng


def _so_module_du_lieu(ver):
    kq = (16 * ver + 128) * ver + 64
    if ver >= 2:
        n = ver // 7 + 2
        kq -= (25 * n - 10) * n - 55
        if ver >= 7:
            kq -= 36
    return kq


def _so_byte_du_lieu(ver, muc):
    return _so_module_du_lieu(ver) // 8 - _ECC_MOI_KHOI[muc][ver] * _SO_KHOI[muc][ver]


# ---------------------------------------------------------------- Reed-Solomon trên GF(256)
def _nhan_gf(x, y):
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _da_thuc_sinh(bac):
    kq = [0] * (bac - 1) + [1]
    goc = 1
    for _ in range(bac):
        for j in range(len(kq)):
            kq[j] = _nhan_gf(kq[j], goc)
            if j + 1 < len(kq):
                kq[j] ^= kq[j + 1]
        goc = _nhan_gf(goc, 0x02)
    return kq


def _du_rs(du_lieu, sinh):
    kq = [0] * len(sinh)
    for b in du_lieu:
        he_so = b ^ kq.pop(0)
        kq.append(0)
        for i, c in enumerate(sinh):
            kq[i] ^= _nhan_gf(c, he_so)
    return kq


# ---------------------------------------------------------------- dựng ma trận
class _MaTran:
    def __init__(self, ver):
        self.ver = ver
        self.n = ver * 4 + 17
        self.o = [[False] * self.n for _ in range(self.n)]
        self.co_dinh = [[False] * self.n for _ in range(self.n)]

    def dat(self, x, y, den, co_dinh=True):
        self.o[y][x] = den
        if co_dinh:
            self.co_dinh[y][x] = True

    def ve_mau_co_dinh(self):
        n = self.n
        for i in range(n):                                   # đường định thời
            self.dat(6, i, i % 2 == 0)
            self.dat(i, 6, i % 2 == 0)
        for cx, cy in ((3, 3), (n - 4, 3), (3, n - 4)):      # 3 ô vuông định vị
            for dy in range(-4, 5):
                for dx in range(-4, 5):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < n and 0 <= y < n:
                        d = max(abs(dx), abs(dy))
                        self.dat(x, y, d not in (2, 4))
        vi_tri = self._vi_tri_can_chinh()                    # mẫu căn chỉnh
        k = len(vi_tri)
        for i in range(k):
            for j in range(k):
                if (i == 0 and j == 0) or (i == 0 and j == k - 1) or (i == k - 1 and j == 0):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        self.dat(vi_tri[i] + dx, vi_tri[j] + dy, max(abs(dx), abs(dy)) != 1)
        self.ve_dinh_dang("M", 0)                            # giữ chỗ, vẽ lại sau khi chọn mặt nạ
        if self.ver >= 7:
            r = self.ver
            for _ in range(12):
                r = (r << 1) ^ ((r >> 11) * 0x1F25)
            bits = self.ver << 12 | r
            for i in range(18):
                b = (bits >> i) & 1 == 1
                a, c = n - 11 + i % 3, i // 3
                self.dat(a, c, b)
                self.dat(c, a, b)

    def _vi_tri_can_chinh(self):
        if self.ver == 1:
            return []
        so = self.ver // 7 + 2
        buoc = (self.ver * 8 + so * 3 + 5) // (so * 4 - 4) * 2
        kq = [self.n - 7 - i * buoc for i in range(so - 1)] + [6]
        return list(reversed(kq))

    def ve_dinh_dang(self, muc, mat_na):
        du_lieu = _BIT_MUC[muc] << 3 | mat_na
        r = du_lieu
        for _ in range(10):
            r = (r << 1) ^ ((r >> 9) * 0x537)
        bits = (du_lieu << 10 | r) ^ 0x5412
        n = self.n
        bit = lambda i: (bits >> i) & 1 == 1
        for i in range(6):
            self.dat(8, i, bit(i))
        self.dat(8, 7, bit(6))
        self.dat(8, 8, bit(7))
        self.dat(7, 8, bit(8))
        for i in range(9, 15):
            self.dat(14 - i, 8, bit(i))
        for i in range(8):
            self.dat(n - 1 - i, 8, bit(i))
        for i in range(8, 15):
            self.dat(8, n - 15 + i, bit(i))
        self.dat(8, n - 8, True)                             # ô tối cố định

    def ve_du_lieu(self, byte):
        n, i = self.n, 0
        phai = n - 1
        while phai >= 1:
            if phai == 6:
                phai = 5
            for vert in range(n):
                for j in range(2):
                    x = phai - j
                    len_tren = (phai + 1) & 2 == 0
                    y = n - 1 - vert if len_tren else vert
                    if not self.co_dinh[y][x] and i < len(byte) * 8:
                        self.o[y][x] = (byte[i >> 3] >> (7 - (i & 7))) & 1 == 1
                        i += 1
            phai -= 2

    def ap_mat_na(self, m):
        for y in range(self.n):
            for x in range(self.n):
                if self.co_dinh[y][x]:
                    continue
                dao = [(x + y) % 2 == 0, y % 2 == 0, x % 3 == 0, (x + y) % 3 == 0, (x // 3 + y // 2) % 2 == 0,
                       x * y % 2 + x * y % 3 == 0, (x * y % 2 + x * y % 3) % 2 == 0,
                       ((x + y) % 2 + x * y % 3) % 2 == 0][m]
                if dao:
                    self.o[y][x] = not self.o[y][x]

    def diem_phat(self):
        n, o, diem = self.n, self.o, 0
        for truc in (o, [list(c) for c in zip(*o)]):        # hàng và cột
            for hang in truc:
                chay, mau = 1, hang[0]
                for k in range(1, n):
                    if hang[k] == mau:
                        chay += 1
                    else:
                        if chay >= 5:
                            diem += chay - 2
                        chay, mau = 1, hang[k]
                if chay >= 5:
                    diem += chay - 2
                s = "".join("1" if v else "0" for v in hang)
                diem += 40 * (s.count("1011101") and sum(1 for k in range(n - 6) if s[k:k + 7] == "1011101" and
                                                         (s[max(0, k - 4):k] == "0000" or s[k + 7:k + 11] == "0000")))
        for y in range(n - 1):
            for x in range(n - 1):
                if o[y][x] == o[y][x + 1] == o[y + 1][x] == o[y + 1][x + 1]:
                    diem += 3
        den = sum(sum(h) for h in o)
        diem += abs(den * 20 - n * n * 10) // (n * n) * 10
        return diem


def ma_tran_qr(text, muc="M"):
    """Trả về ma trận vuông các giá trị bool (True = ô đen), chưa có viền trắng."""
    du_lieu = text.encode("utf-8")
    for ver in range(1, 41):
        so_bit_dem = 8 if ver <= 9 else 16
        if 4 + so_bit_dem + len(du_lieu) * 8 <= _so_byte_du_lieu(ver, muc) * 8:
            break
    else:
        raise ValueError("Nội dung quá dài để tạo mã QR.")
    bits = []

    def them(gia_tri, so_bit):
        bits.extend((gia_tri >> i) & 1 for i in reversed(range(so_bit)))
    them(0b0100, 4)                                          # chế độ byte
    them(len(du_lieu), so_bit_dem)
    for b in du_lieu:
        them(b, 8)
    suc_chua = _so_byte_du_lieu(ver, muc) * 8
    them(0, min(4, suc_chua - len(bits)))
    them(0, (-len(bits)) % 8)
    dem = 0
    while len(bits) < suc_chua:                              # byte đệm 0xEC 0x11 xen kẽ
        them((0xEC, 0x11)[dem % 2], 8)
        dem += 1
    data = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]

    # chia khối + Reed-Solomon + đan xen
    so_khoi, ecc = _SO_KHOI[muc][ver], _ECC_MOI_KHOI[muc][ver]
    tong = _so_module_du_lieu(ver) // 8
    so_khoi_ngan = so_khoi - tong % so_khoi
    dai_khoi_ngan = tong // so_khoi
    sinh = _da_thuc_sinh(ecc)
    khoi, k = [], 0
    for i in range(so_khoi):
        dai = dai_khoi_ngan - ecc + (0 if i < so_khoi_ngan else 1)
        phan = data[k:k + dai]
        k += dai
        if i < so_khoi_ngan:
            phan = phan + [None]                             # giữ chỗ để các khối dài bằng nhau
        khoi.append(phan + _du_rs([b for b in phan if b is not None], sinh))
    cuoi = [b[i] for i in range(len(khoi[0])) for b in khoi if b[i] is not None]

    tot, tot_diem = None, None
    for m in range(8):                                       # chọn mặt nạ có điểm phạt thấp nhất
        mt = _MaTran(ver)
        mt.ve_mau_co_dinh()
        mt.ve_du_lieu(cuoi)
        mt.ap_mat_na(m)
        mt.ve_dinh_dang(muc, m)
        d = mt.diem_phat()
        if tot_diem is None or d < tot_diem:
            tot, tot_diem = mt, d
    return tot.o


def luu_png(text, file, co_o=10, vien=4):
    """Ghi mã QR ra file PNG đen trắng (chỉ dùng zlib có sẵn)."""
    mt = ma_tran_qr(text)
    n = len(mt) + 2 * vien
    hang_anh = []
    for y in range(n * co_o):
        my = y // co_o - vien
        dong = bytearray([0])                                # byte lọc của PNG
        for x in range(n * co_o):
            mx = x // co_o - vien
            den = 0 <= my < len(mt) and 0 <= mx < len(mt) and mt[my][mx]
            dong.append(0 if den else 255)
        hang_anh.append(bytes(dong))

    def khoi(loai, du_lieu):
        return struct.pack(">I", len(du_lieu)) + loai + du_lieu + struct.pack(">I", zlib.crc32(loai + du_lieu) & 0xFFFFFFFF)
    png = b"\x89PNG\r\n\x1a\n" + khoi(b"IHDR", struct.pack(">IIBBBBB", n * co_o, n * co_o, 8, 0, 0, 0, 0)) + \
        khoi(b"IDAT", zlib.compress(b"".join(hang_anh), 9)) + khoi(b"IEND", b"")
    with open(file, "wb") as f:
        f.write(png)
    return file


def svg(text, vien=4):
    mt = ma_tran_qr(text)
    n = len(mt) + 2 * vien
    duong = "".join(f"M{x + vien},{y + vien}h1v1h-1z" for y, hang in enumerate(mt) for x, v in enumerate(hang) if v)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" shape-rendering="crispEdges">'
            f'<rect width="{n}" height="{n}" fill="#fff"/><path d="{duong}" fill="#000"/></svg>')


# ---------------------------------------------------------------- VietQR (chuẩn EMVCo của NAPAS)
NGAN_HANG = {  # tên hiển thị -> mã BIN ngân hàng (NAPAS)
    "Vietcombank": "970436", "VietinBank": "970415", "BIDV": "970418", "Agribank": "970405",
    "Techcombank": "970407", "MB Bank": "970422", "ACB": "970416", "VPBank": "970432",
    "TPBank": "970423", "Sacombank": "970403",
}


def _truong(id_, gia_tri):
    return f"{id_}{len(gia_tri):02d}{gia_tri}"


def _crc16(s):
    crc = 0xFFFF
    for b in s.encode("ascii"):
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return f"{crc:04X}"


def bo_dau(s):
    """VietQR chỉ nhận chữ không dấu trong nội dung chuyển khoản."""
    import unicodedata
    s = unicodedata.normalize("NFD", s).replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def noi_dung_vietqr(ma_bin, so_tai_khoan, so_tien=None, noi_dung=""):
    """Chuỗi VietQR: app ngân hàng quét sẽ tự điền người nhận, số tiền và nội dung chuyển khoản."""
    stk = "".join(c for c in str(so_tai_khoan) if c.isalnum())
    if not (str(ma_bin).isdigit() and len(str(ma_bin)) == 6 and stk):
        raise ValueError("Chưa cấu hình đúng ngân hàng / số tài khoản nhận tiền.")
    nguoi_nhan = _truong("00", str(ma_bin)) + _truong("01", stk)
    tai_khoan = _truong("00", "A000000727") + _truong("01", nguoi_nhan) + _truong("02", "QRIBFTTA")
    s = _truong("00", "01") + _truong("01", "12" if so_tien else "11") + _truong("38", tai_khoan) + _truong("53", "704")
    if so_tien:
        s += _truong("54", str(int(so_tien)))
    s += _truong("58", "VN")
    nd = bo_dau(noi_dung).strip()[:50]
    if nd:
        s += _truong("62", _truong("08", nd))
    s += "6304"
    return s + _crc16(s)
