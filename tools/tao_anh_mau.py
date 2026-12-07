"""
tools/tao_anh_mau.py - Vẽ ảnh minh họa cho các sản phẩm mẫu (cần Pillow: pip install pillow).
Ảnh đã được tạo sẵn trong assets/san_pham, chỉ chạy lại file này nếu muốn vẽ lại.
Ảnh thật của sản phẩm: vào màn hình Sản phẩm → Sửa → "Chọn ảnh...".
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

S = 600                     # vẽ ở 600px rồi thu nhỏ còn 300px cho mịn
THU_MUC = Path(__file__).resolve().parent.parent / "assets" / "san_pham"


def nen(mau1, mau2):
    im = Image.new("RGB", (S, S), mau1)
    d = ImageDraw.Draw(im)
    for y in range(S):
        t = y / S
        d.line([(0, y), (S, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(mau1, mau2)))
    return im


def bong(im, hop):
    """Bóng đổ mềm phía dưới vật thể."""
    lop = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(lop).ellipse(hop, fill=(0, 0, 0, 70))
    lop = lop.filter(ImageFilter.GaussianBlur(18))
    im.paste(lop, (0, 0), lop)


def rr(d, hop, r, **kw):
    d.rounded_rectangle(hop, radius=r, **kw)


# ---------------------------------------------------------------- các kiểu vật thể
def laptop(d, im, than=(200, 205, 212), man=(30, 41, 59), nhan=None, mong=False):
    bong(im, (60, 430, 540, 480))
    rr(d, (95, 95, 505, 385), 18, fill=than)                    # nắp
    rr(d, (115, 113, 485, 367), 9, fill=man)                    # màn hình
    for i in range(6):                                          # ánh sáng trên màn hình
        d.line([(130 + i * 50, 355), (250 + i * 50, 125)], fill=tuple(min(255, c + 18) for c in man), width=12)
    rr(d, (290, 100, 310, 108), 3, fill=tuple(max(0, c - 40) for c in than))   # webcam
    if nhan:
        d.rectangle((115, 340, 485, 367), fill=nhan)
    h = 18 if mong else 30
    d.polygon([(60, 387), (540, 387), (565, 387 + h), (35, 387 + h)], fill=tuple(max(0, c - 25) for c in than))
    rr(d, (245, 387, 355, 396), 3, fill=tuple(max(0, c - 55) for c in than))


def thap_pc(d, im, vo=(31, 41, 55), den=None, co_man=False):
    bong(im, (110, 470, 490, 515))
    if co_man:
        rr(d, (90, 150, 360, 330), 10, fill=(30, 30, 35))
        rr(d, (102, 162, 348, 318), 6, fill=(56, 120, 200))
        d.rectangle((215, 330, 235, 400), fill=(60, 60, 65))
        rr(d, (175, 395, 275, 410), 4, fill=(60, 60, 65))
        x0 = 380
    else:
        x0 = 210
    rr(d, (x0, 110, x0 + 180, 480), 14, fill=vo)
    rr(d, (x0 + 14, 126, x0 + 166, 464), 8, fill=tuple(min(255, c + 25) for c in vo))
    if den:
        for i, y in enumerate((170, 270, 370)):
            d.ellipse((x0 + 45, y - 40, x0 + 135, y + 50), outline=den[i % len(den)], width=8)
            d.ellipse((x0 + 75, y - 10, x0 + 105, y + 20), fill=(20, 20, 25))
    else:
        d.rectangle((x0 + 40, 160, x0 + 140, 172), fill=(120, 120, 130))
        d.ellipse((x0 + 78, 420, x0 + 102, 444), fill=(80, 200, 120))


def ram(d, im):
    bong(im, (90, 400, 510, 440))
    rr(d, (90, 230, 510, 380), 10, fill=(25, 25, 30))
    d.polygon([(90, 230), (200, 200), (320, 230), (420, 205), (510, 230)], fill=(40, 40, 46))
    for i in range(16):
        d.rectangle((105 + i * 25, 380, 118 + i * 25, 400), fill=(212, 175, 55))
    d.rectangle((130, 270, 470, 300), fill=(200, 30, 45))


def ssd(d, im):
    bong(im, (80, 360, 520, 400))
    rr(d, (80, 240, 520, 350), 8, fill=(20, 60, 50))
    rr(d, (120, 255, 330, 335), 6, fill=(30, 30, 35))
    rr(d, (350, 260, 450, 330), 6, fill=(30, 30, 35))
    for i in range(7):
        d.rectangle((488, 252 + i * 13, 520, 260 + i * 13), fill=(212, 175, 55))
    d.ellipse((92, 285, 110, 303), fill=(212, 175, 55))


def gpu(d, im):
    bong(im, (70, 420, 530, 465))
    rr(d, (70, 190, 530, 400), 18, fill=(45, 48, 56))
    for cx in (190, 410):
        d.ellipse((cx - 85, 210, cx + 85, 380), fill=(25, 25, 30))
        for k in range(7):
            d.pieslice((cx - 75, 220, cx + 75, 370), k * 51, k * 51 + 28, fill=(70, 72, 80))
        d.ellipse((cx - 22, 273, cx + 22, 317), fill=(110, 200, 60))
    for i in range(14):
        d.rectangle((120 + i * 22, 400, 134 + i * 22, 418), fill=(212, 175, 55))


def cpu(d, im):
    bong(im, (140, 440, 460, 480))
    rr(d, (150, 150, 450, 450), 18, fill=(26, 82, 58))
    rr(d, (195, 195, 405, 405), 12, fill=(196, 200, 208))
    rr(d, (210, 210, 390, 390), 10, fill=(214, 218, 226))
    for i in range(10):
        for x in (130, 450):
            d.rectangle((x, 170 + i * 27, x + 20, 178 + i * 27), fill=(212, 175, 55))


def man_hinh(d, im, vien=(25, 25, 30), noi=(56, 120, 200), chan=(70, 70, 75), cong=False):
    bong(im, (130, 470, 470, 510))
    rr(d, (70, 110, 530, 380), 12, fill=vien)
    rr(d, (84, 124, 516, 366), 6, fill=noi)
    for i in range(4):
        d.line([(110 + i * 90, 350), (200 + i * 90, 140)], fill=tuple(min(255, c + 20) for c in noi), width=12)
    d.polygon([(275, 380), (325, 380), (340, 460), (260, 460)], fill=chan)
    rr(d, (190, 455, 410, 480), 8, fill=chan)
    if cong:
        d.line([(84, 366), (516, 366)], fill=(230, 50, 50), width=6)


def chuot(d, im, than=(30, 30, 35), den=(0, 200, 255), mong=False):
    bong(im, (200, 450, 400, 490))
    w = 70 if mong else 95
    d.ellipse((300 - w, 140, 300 + w, 470), fill=than)
    d.line([(300, 150), (300, 280)], fill=tuple(min(255, c + 40) for c in than), width=5)
    rr(d, (290, 200, 310, 245), 8, fill=(90, 90, 95))
    if den:
        d.arc((300 - w + 10, 150, 300 + w - 10, 460), 200, 340, fill=den, width=8)


def ban_phim(d, im):
    bong(im, (60, 400, 540, 440))
    rr(d, (60, 210, 540, 400), 16, fill=(40, 42, 48))
    mau_phim = [(235, 235, 235), (230, 120, 50)]
    for r in range(5):
        for c in range(15):
            x, y = 76 + c * 31, 226 + r * 33
            rr(d, (x, y, x + 26, y + 27), 4, fill=mau_phim[1] if (r, c) in [(0, 0), (4, 6), (4, 7), (4, 8)] else mau_phim[0])


def tai_nghe(d, im, mau=(200, 30, 45)):
    bong(im, (150, 470, 450, 505))
    d.arc((140, 100, 460, 420), 180, 360, fill=(35, 35, 40), width=34)
    for x in (115, 365):
        rr(d, (x, 260, x + 120, 450), 40, fill=(35, 35, 40))
        rr(d, (x + 18, 280, x + 102, 430), 30, fill=mau)


def dien_thoai(d, im, than=(240, 210, 220), kieu="cheo"):
    bong(im, (190, 480, 410, 515))
    rr(d, (180, 70, 420, 490), 36, fill=than)
    rr(d, (190, 80, 410, 480), 30, fill=tuple(max(0, c - 15) for c in than))
    if kieu == "cheo":
        rr(d, (205, 95, 315, 205), 26, fill=tuple(max(0, c - 40) for c in than))
        for (x, y) in [(230, 120), (270, 160)]:
            d.ellipse((x - 4, y - 4, x + 40, y + 40), fill=(25, 25, 30))
            d.ellipse((x + 8, y + 8, x + 28, y + 28), fill=(60, 70, 90))
    else:
        for i in range(3):
            y = 110 + i * 58
            d.ellipse((215, y, 263, y + 48), fill=(25, 25, 30))
            d.ellipse((228, y + 13, 250, y + 35), fill=(60, 70, 90))


def balo(d, im):
    bong(im, (160, 480, 440, 515))
    d.arc((230, 70, 370, 190), 180, 360, fill=(40, 40, 45), width=18)
    rr(d, (150, 130, 450, 490), 60, fill=(55, 65, 81))
    rr(d, (190, 300, 410, 460), 30, fill=(71, 85, 105))
    d.line([(200, 300), (400, 300)], fill=(30, 30, 35), width=6)


def sac(d, im):
    bong(im, (150, 470, 450, 505))
    rr(d, (160, 170, 330, 360), 22, fill=(245, 245, 245), outline=(210, 210, 215), width=4)
    rr(d, (205, 120, 220, 175), 3, fill=(180, 180, 185))
    rr(d, (270, 120, 285, 175), 3, fill=(180, 180, 185))
    d.line([(245, 360), (245, 420), (420, 420), (420, 300)], fill=(240, 240, 240), width=14)
    rr(d, (405, 250, 435, 305), 6, fill=(230, 230, 230), outline=(200, 200, 205), width=3)


def op_lung(d, im):
    bong(im, (140, 480, 470, 515))
    rr(d, (250, 80, 450, 480), 34, fill=(173, 216, 230), outline=(140, 190, 210), width=6)
    rr(d, (270, 100, 340, 175), 18, fill=(150, 200, 220))
    rr(d, (150, 110, 330, 470), 30, fill=(230, 240, 250), outline=(200, 215, 230), width=4)
    d.line([(175, 160), (290, 260)], fill=(255, 255, 255), width=10)


def de_tan_nhiet(d, im):
    bong(im, (80, 430, 520, 470))
    d.polygon([(80, 400), (520, 400), (480, 220), (120, 220)], fill=(40, 42, 48))
    for cx in (230, 370):
        d.ellipse((cx - 65, 245, cx + 65, 375), fill=(25, 25, 30), outline=(0, 170, 255), width=6)
        for k in range(6):
            d.pieslice((cx - 55, 255, cx + 55, 365), k * 60, k * 60 + 30, fill=(70, 72, 80))


def tui(d, im):
    bong(im, (110, 450, 490, 490))
    rr(d, (110, 180, 490, 440), 30, fill=(100, 116, 139))
    d.line([(130, 200), (470, 200)], fill=(71, 85, 105), width=8)
    rr(d, (270, 190, 330, 215), 8, fill=(200, 200, 205))


def hop_mac_dinh(d, im):
    bong(im, (150, 450, 450, 490))
    d.polygon([(300, 150), (450, 220), (300, 290), (150, 220)], fill=(240, 180, 120))
    d.polygon([(150, 220), (300, 290), (300, 450), (150, 380)], fill=(214, 150, 90))
    d.polygon([(450, 220), (300, 290), (300, 450), (450, 380)], fill=(190, 130, 75))


# ---------------------------------------------------------------- dòng máy -> kiểu vẽ
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.db import DONG_MAY, MA_MAU, MAU_HEX   # noqa: E402

KIEU = {  # màn hình (màu hình nền), viền nhấn (máy gaming), mỏng
    "DELL15": ((30, 60, 110), None, False), "INSP14": ((40, 90, 140), None, True),
    "HP15": ((20, 100, 150), None, False), "MSIMOD": ((50, 50, 90), None, False),
    "THINKE14": ((35, 45, 60), (200, 30, 45), False), "ASUSVB": ((120, 60, 160), None, True),
    "IDEA5": ((30, 120, 130), None, True), "MBA13": ((70, 90, 170), None, True),
    "MBP14": ((90, 40, 120), None, True), "NITROV": ((40, 20, 25), (200, 30, 45), False),
    "TUFA15": ((25, 30, 35), (240, 170, 20), False), "VICTUS": ((20, 30, 55), (40, 200, 220), False),
    "LOQ15": ((20, 30, 55), (40, 120, 255), False),
}
NEN_MAU = {"Đen": ((229, 231, 235), (248, 250, 252)), "Bạc": ((241, 245, 249), (255, 255, 255)),
           "Xám": ((226, 232, 240), (248, 250, 252)), "Xanh": ((219, 234, 254), (248, 250, 252)),
           "Xanh đen": ((224, 231, 255), (248, 250, 252)), "Ánh sao": ((254, 243, 224), (255, 255, 255))}


def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


VE = {"mac_dinh": (((255, 247, 237), (255, 255, 255)), hop_mac_dinh)}
for _dm in DONG_MAY:
    _man, _nhan, _mong = KIEU.get(_dm["ma"], ((30, 41, 59), None, False))
    for _mau in _dm["mau"]:
        VE[f"{_dm['ma']}_{MA_MAU[_mau]}"] = (
            NEN_MAU[_mau],
            lambda d, im, t=hex_rgb(MAU_HEX[_mau]), m=_man, n=_nhan, g=_mong: laptop(d, im, t, m, n, g))


def ve_tat_ca():
    THU_MUC.mkdir(parents=True, exist_ok=True)
    for ma, ((m1, m2), ham) in VE.items():
        im = nen(m1, m2).convert("RGBA")
        d = ImageDraw.Draw(im)
        ham(d, im)
        im.convert("RGB").resize((300, 300), Image.LANCZOS).save(THU_MUC / f"{ma}.png", optimize=True)
    print(f"Đã vẽ {len(VE)} ảnh vào {THU_MUC}")


if __name__ == "__main__":
    ve_tat_ca()
