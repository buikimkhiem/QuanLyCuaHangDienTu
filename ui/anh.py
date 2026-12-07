"""
ui/anh.py - Hiển thị và lưu ảnh sản phẩm.

• Không cần cài thêm gì: hiển thị được ảnh PNG/GIF (tkinter có sẵn).
• Nếu máy có Pillow (pip install pillow): hiển thị thêm JPG/WEBP và thu nhỏ ảnh đẹp hơn.
"""
import math
import shutil
import time
import tkinter as tk
from pathlib import Path

from core import db

try:
    from PIL import Image, ImageTk   # không bắt buộc
except ImportError:                   # pragma: no cover
    Image = ImageTk = None

ANH_MAC_DINH = db.GOC / "assets" / "san_pham" / "mac_dinh.png"
_bo_nho = {}


def co_pillow():
    return Image is not None


def duong_dan(anh):
    """anh: giá trị cột san_pham.anh (đường dẫn tương đối so với thư mục dự án hoặc tuyệt đối)."""
    if anh:
        p = Path(anh)
        p = p if p.is_absolute() else db.GOC / p
        if p.exists():
            return p
    return ANH_MAC_DINH


def chuan_bi_anh_pil(p, kich_thuoc):
    """Thu nhỏ ảnh vào khung vuông nền trắng (dùng khi có Pillow)."""
    im = Image.open(p).convert("RGBA")
    im.thumbnail((kich_thuoc, kich_thuoc), Image.LANCZOS)
    nen = Image.new("RGBA", (kich_thuoc, kich_thuoc), (255, 255, 255, 255))
    nen.paste(im, ((kich_thuoc - im.width) // 2, (kich_thuoc - im.height) // 2), im)
    return nen


def anh_san_pham(anh, kich_thuoc=150):
    """Trả về PhotoImage (đã lưu đệm, tkinter cần giữ tham chiếu để ảnh không bị mất)."""
    p = duong_dan(anh)
    khoa = (str(p), kich_thuoc)
    if khoa in _bo_nho:
        return _bo_nho[khoa]
    try:
        if co_pillow():
            hinh = ImageTk.PhotoImage(chuan_bi_anh_pil(p, kich_thuoc))
        else:
            hinh = tk.PhotoImage(file=str(p))
            he_so = math.ceil(max(hinh.width(), hinh.height()) / kich_thuoc)
            if he_so > 1:
                hinh = hinh.subsample(he_so)
    except Exception:            # ảnh hỏng / định dạng không đọc được -> ảnh mặc định
        if p == ANH_MAC_DINH:
            raise
        return anh_san_pham(None, kich_thuoc)
    _bo_nho[khoa] = hinh
    return hinh


def dinh_dang_cho_phep():
    if co_pillow():
        return [("Ảnh", "*.png *.jpg *.jpeg *.webp *.gif *.bmp"), ("Tất cả", "*.*")]
    return [("Ảnh PNG / GIF", "*.png *.gif")]


def luu_anh_tai_len(nguon, ma_sku):
    """Sao chép ảnh người dùng chọn vào data/anh_san_pham, trả về đường dẫn tương đối để lưu CSDL."""
    nguon = Path(nguon)
    if not nguon.exists():
        raise ValueError("Không tìm thấy file ảnh.")
    db.THU_MUC_ANH.mkdir(parents=True, exist_ok=True)
    ten = f"{ma_sku}_{int(time.time())}.png"
    dich = db.THU_MUC_ANH / ten
    if co_pillow():
        try:
            im = Image.open(nguon).convert("RGB")
        except Exception:
            raise ValueError("File đã chọn không phải ảnh hợp lệ.")
        im.thumbnail((800, 800))
        im.save(dich)
    else:
        duoi = nguon.suffix.lower()
        if duoi not in (".png", ".gif"):
            raise ValueError("Máy chưa cài Pillow nên chỉ nhận ảnh PNG hoặc GIF.\n"
                             "Cài thêm bằng lệnh: pip install pillow  (để dùng được ảnh JPG).")
        ten = f"{ma_sku}_{int(time.time())}{duoi}"
        dich = db.THU_MUC_ANH / ten
        shutil.copyfile(nguon, dich)
    return dich.relative_to(db.GOC).as_posix()
