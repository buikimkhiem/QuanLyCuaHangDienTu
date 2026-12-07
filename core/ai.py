"""
core/ai.py - Các chức năng ứng dụng AI của hệ thống (nhóm chức năng AI, mục 1.3 của báo cáo).

  FR-06  TuVanAI              : chatbot tư vấn sản phẩm (hỏi làm rõ, chỉ gợi ý sản phẩm có thật, nêu lý do)
  FR-07  dinh_gia_thiet_bi()  : ước tính khoảng giá thu mua thiết bị cũ (chỉ là giá tham khảo - BR-01)
  FR-10  chan_doan_su_co()    : hướng dẫn sơ bộ khi thiết bị gặp sự cố (dựa trên kho kiến thức đã xác nhận)
  FR-14  phan_tich_kinh_doanh(): nhận xét tham khảo dựa trên số liệu báo cáo
  Thêm : goi_y_mua_kem() (bán hàng), du_bao_ton_kho() (cảnh báo sắp hết hàng), du_bao_doanh_thu()

Nguyên tắc chung (BR-03, BR-08, NFR-09): AI chỉ dùng dữ liệu có trong hệ thống; khi không đủ căn cứ thì
nói rõ là chưa đủ căn cứ và chuyển cho nhân viên, không tự "bịa" kết quả.

Mặc định mọi chức năng chạy offline bằng thuật toán trong file này. Nếu đặt biến môi trường GEMINI_API_KEY
(và cài: pip install google-genai) thì chatbot dùng thêm Gemini để diễn đạt câu trả lời tự nhiên hơn,
nhưng danh sách sản phẩm vẫn do hệ thống chọn từ CSDL.
"""
import math
import os
import re
from collections import defaultdict
from datetime import datetime, timedelta

from core import db


def tien(so):
    return f"{int(so or 0):,}".replace(",", ".") + " đ"


def tien_ngan(so):
    so = int(so or 0)
    if so >= 1_000_000_000:
        return f"{so / 1_000_000_000:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " tỷ"
    if so >= 1_000_000:
        return f"{so / 1_000_000:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " triệu"
    return tien(so)


def _luu_hoi_thoai(loai, cau_hoi, tra_loi):
    try:
        with db.ket_noi() as conn:
            conn.execute("INSERT INTO hoi_thoai_ai (loai, cau_hoi, tra_loi, thoi_gian) VALUES (?, ?, ?, ?)",
                         (loai, cau_hoi, tra_loi, db.bay_gio()))
    except Exception:
        pass  # không để việc ghi log làm hỏng chức năng chính


# ===========================================================================
# FR-06: CHATBOT TƯ VẤN SẢN PHẨM
# ===========================================================================
KHONG_KINH_DOANH = ["điện thoại", "smartphone", "iphone", "máy tính bảng", "ipad", "máy tính để bàn", "pc ",
                   "máy bàn", "desktop", "tai nghe", "chuột", "bàn phím rời", "màn hình rời", "linh kiện", "tivi"]
TU_KHOA_HANG = {"macbook": "Apple", "mac": "Apple", "apple": "Apple", "dell": "Dell", "inspiron": "Dell", "hp": "HP",
                "victus": "HP", "lenovo": "Lenovo", "thinkpad": "Lenovo", "ideapad": "Lenovo", "loq": "Lenovo",
                "asus": "ASUS", "vivobook": "ASUS", "tuf": "ASUS", "acer": "Acer", "nitro": "Acer", "msi": "MSI"}
TU_KHOA_NHU_CAU = {
    "văn phòng": ["văn phòng", "word", "excel", "office", "kế toán", "hành chính"],
    "học tập": ["học", "học tập", "đi học", "sinh viên", "học sinh", "học online"],
    "gaming": ["game", "gaming", "chơi game", "esport", "liên minh", "valorant", "pubg", "fifa"],
    "đồ họa": ["đồ họa", "photoshop", "thiết kế", "render", "edit video", "dựng phim", "premiere", "3d", "autocad"],
    "lập trình": ["lập trình", "code", "coding", "developer", "phần mềm", "it", "công nghệ thông tin"],
    "mỏng nhẹ": ["mỏng", "nhẹ", "di chuyển", "mang đi", "cầm theo"],
}
CAU_CHAO = ("Xin chào! Mình là trợ lý tư vấn laptop AI của cửa hàng. Bạn cứ mô tả nhu cầu bằng lời, ví dụ:\n"
            "  • \"Mình là sinh viên IT, tầm 15 triệu\"\n"
            "  • \"Laptop chơi game khoảng 25 triệu\"\n"
            "  • \"MacBook cho dân văn phòng, cần nhẹ\"\n"
            "Gõ \"làm lại\" để bắt đầu tư vấn mới, \"gặp nhân viên\" để được nhân viên hỗ trợ.")


def _co(text, tu):
    """Tìm từ khóa theo ranh giới từ (tránh nhầm 'ram' trong 'program')."""
    return re.search(r"(?<!\w)" + re.escape(tu) + r"(?!\w)", text) is not None


def doc_ngan_sach(text):
    """Trả về (min, max, nhãn hiển thị) ngân sách đọc được từ câu, hoặc (None, None, None)."""
    t = text.lower().replace(",", ".")
    don_vi_nhan = {"triệu": 1_000_000, "tr": 1_000_000, "củ": 1_000_000, "m": 1_000_000,
                   "k": 1_000, "nghìn": 1_000, "ngàn": 1_000}
    khoang = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|–|đến|tới|->)\s*(\d+(?:\.\d+)?)\s*(triệu|tr|củ|m\b|k\b|nghìn|ngàn)", t)
    if khoang:   # "20-30 triệu", "từ 20 đến 30tr": đơn vị áp dụng cho cả hai số
        he_so = don_vi_nhan[khoang.group(3)]
        mn, mx = sorted([int(float(khoang.group(1)) * he_so), int(float(khoang.group(2)) * he_so)])
        return mn, mx, f"từ {tien_ngan(mn)} đến {tien_ngan(mx)}"
    so = []
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(triệu|tr|củ|m\b|k\b|nghìn|ngàn)?", t):
        gia_tri, don_vi = float(m.group(1)), m.group(2)
        if don_vi in ("triệu", "tr", "củ", "m"):
            gia_tri *= 1_000_000
        elif don_vi in ("k", "nghìn", "ngàn"):
            gia_tri *= 1_000
        elif gia_tri < 100_000:      # số trần không đơn vị và nhỏ: không phải tiền (vd "16GB", "2 cái")
            continue
        so.append(int(gia_tri))
    if not so:
        return None, None, None
    if len(so) >= 2:
        mn, mx = min(so[:2]), max(so[:2])
        return mn, mx, f"từ {tien_ngan(mn)} đến {tien_ngan(mx)}"
    v = so[0]
    if re.search(r"(trên|hơn|từ|tối thiểu)\s*\d", t):
        return v, None, f"từ {tien_ngan(v)} trở lên"
    if re.search(r"(khoảng|tầm|cỡ|chừng|quanh)\s*\d", t):
        return int(v * 0.8), int(v * 1.1), f"khoảng {tien_ngan(v)}"
    return None, v, f"dưới {tien_ngan(v)}"


class TuVanAI:
    """Mỗi phiên tư vấn là một đối tượng, giữ ngữ cảnh hội thoại (nhu cầu đã biết, câu đã hỏi)."""

    def __init__(self, chi_nhanh_id=None):
        self.chi_nhanh_id = chi_nhanh_id
        self.lam_lai()

    def lam_lai(self):
        self.ngan_sach_min = None
        self.ngan_sach_max = None
        self.nhan_ngan_sach = None
        self.nhu_cau = []
        self.thuong_hieu = None
        self.ram_toi_thieu = None
        self.da_hoi = set()
        self.lan_goi_y = []

    # ---------- phân tích câu ----------
    def _phan_tich(self, text):
        t = text.lower()
        moi = [nc for nc, tu_khoa in TU_KHOA_NHU_CAU.items() if any(_co(t, k) for k in tu_khoa)]
        if moi:   # khách nêu nhu cầu mới -> thay nhu cầu cũ (trừ khi nói "thêm ..."), bỏ lọc hãng của yêu cầu trước
            self.nhu_cau = list(dict.fromkeys(self.nhu_cau + moi)) if re.match(r"(thêm|và|kèm)\b", t) else moi
            self.thuong_hieu = None
            self.ram_toi_thieu = None
        mn, mx, nhan = doc_ngan_sach(t)
        if mn or mx:
            self.ngan_sach_min, self.ngan_sach_max, self.nhan_ngan_sach = mn, mx, nhan
        for k, hang in TU_KHOA_HANG.items():
            if _co(t, k):
                self.thuong_hieu = hang
        m = re.search(r"(\d{1,2})\s*gb\s*ram|ram\s*(\d{1,2})\s*gb", t)
        if m:
            self.ram_toi_thieu = int(m.group(1) or m.group(2))
        if any(k in t for k in ["hãng nào cũng", "hãng nào cũng được", "không cần hãng"]):
            self.thuong_hieu = None
        if any(k in t for k in ["không quan trọng", "bất kỳ", "tùy", "sao cũng được", "không rõ"]):
            self.da_hoi.update({"nhu_cau", "ngan_sach"})
        if "rẻ hơn" in t and self.lan_goi_y:
            self.ngan_sach_max = min(sp["gia_ban"] for sp in self.lan_goi_y) - 1
            self.ngan_sach_min = None
            self.nhan_ngan_sach = f"dưới {tien_ngan(self.ngan_sach_max + 1)}"
        if any(k in t for k in ["mạnh hơn", "cao cấp hơn", "tốt hơn"]) and self.lan_goi_y:
            self.ngan_sach_min = max(sp["gia_ban"] for sp in self.lan_goi_y) + 1
            self.ngan_sach_max = None
            self.nhan_ngan_sach = None

    # ---------- truy vấn sản phẩm (BR-03: chỉ lấy từ CSDL) ----------
    def _tim_san_pham(self, bo_loc_gia=True):
        sql = """SELECT sp.*, (SELECT COALESCE(SUM(tk.so_luong), 0) FROM ton_kho tk WHERE tk.san_pham_id = sp.id)
                 AS tong_ton FROM san_pham sp WHERE sp.dang_ban = 1 AND sp.danh_muc <> ?"""
        ts = ["Laptop cũ"]       # chatbot tư vấn laptop mới; máy cũ xem ở mục "Laptop cũ"
        if self.thuong_hieu:
            sql += " AND sp.thuong_hieu = ?"
            ts.append(self.thuong_hieu)
        if bo_loc_gia and self.ngan_sach_max:
            sql += " AND sp.gia_ban <= ?"
            ts.append(self.ngan_sach_max)
        if bo_loc_gia and self.ngan_sach_min:
            sql += " AND sp.gia_ban >= ?"
            ts.append(self.ngan_sach_min)
        with db.ket_noi() as conn:
            ds = [dict(r) for r in conn.execute(sql + " ORDER BY sp.id", ts).fetchall()]
        if self.ram_toi_thieu:
            ds = [sp for sp in ds if int(re.sub(r"\D", "", sp["ram"] or "0") or 0) >= self.ram_toi_thieu]
        return ds

    def _diem(self, sp):
        tags = [x.strip() for x in (sp["nhu_cau"] or "").split(",") if x.strip()]
        diem = 3 * sum(1 for nc in self.nhu_cau if nc in tags)
        if self.ngan_sach_max:
            diem += 2 * sp["gia_ban"] / self.ngan_sach_max      # tận dụng ngân sách -> cấu hình tốt hơn
        if "gaming" in self.nhu_cau or "đồ họa" in self.nhu_cau:
            diem += 1.5 if sp["gpu"] else 0                      # có card đồ họa rời
        diem += 1.5 if sp["tong_ton"] > 0 else -5
        return diem

    def _ton_theo_chi_nhanh(self, sp_id):
        with db.ket_noi() as conn:
            rows = conn.execute("""SELECT cn.id, cn.ten, tk.so_luong FROM ton_kho tk
                                   JOIN chi_nhanh cn ON cn.id = tk.chi_nhanh_id
                                   WHERE tk.san_pham_id = ? AND tk.so_luong > 0 ORDER BY cn.id""", (sp_id,)).fetchall()
        if not rows:
            return "Tạm hết hàng tại tất cả chi nhánh"
        phan = [f"{r['ten'].replace('Chi nhánh ', '')} ({r['so_luong']})" for r in rows]
        if self.chi_nhanh_id and not any(r["id"] == self.chi_nhanh_id for r in rows):
            return "Chi nhánh hiện tại hết hàng; còn ở: " + ", ".join(phan)
        return "Còn hàng: " + ", ".join(phan)

    def _ly_do(self, sp):
        tags = [x.strip() for x in (sp["nhu_cau"] or "").split(",") if x.strip()]
        ly_do = []
        khop = [nc for nc in self.nhu_cau if nc in tags]
        if khop:
            ly_do.append("phù hợp nhu cầu " + ", ".join(khop))
        if sp["gpu"] and ("gaming" in self.nhu_cau or "đồ họa" in self.nhu_cau):
            ly_do.append(f"có card rời {sp['gpu']}")
        if self.ngan_sach_max:
            ly_do.append(f"giá phù hợp ngân sách {self.nhan_ngan_sach or tien_ngan(self.ngan_sach_max)}")
        if self.thuong_hieu:
            ly_do.append(f"đúng thương hiệu {self.thuong_hieu}")
        if not ly_do:
            ly_do.append("cấu hình cân bằng trong tầm giá")
        return "; ".join(ly_do)

    # ---------- trả lời ----------
    def tra_loi(self, cau_hoi):
        cau_hoi = (cau_hoi or "").strip()
        if not cau_hoi:
            return "Bạn hãy nhập nhu cầu của mình nhé."
        t = cau_hoi.lower()
        if any(k in t for k in ["làm lại", "bắt đầu lại", "reset", "tư vấn mới"]):
            self.lam_lai()
            return self._ghi(cau_hoi, "Đã bắt đầu phiên tư vấn mới. Bạn cần laptop để làm gì, ngân sách bao nhiêu?")
        if any(k in t for k in ["gặp nhân viên", "nhân viên tư vấn", "người thật", "hotline"]):
            return self._ghi(cau_hoi, self._chuyen_nhan_vien())
        if re.fullmatch(r"(xin )?(chào|hi|hello|alo)[ !.]*(bạn|shop|ad)?[ !.]*", t):
            return self._ghi(cau_hoi, CAU_CHAO)
        if any(k in t + " " for k in KHONG_KINH_DOANH) and "laptop" not in t:
            return self._ghi(cau_hoi, "Cửa hàng hiện chỉ kinh doanh laptop nên mình chưa thể tư vấn sản phẩm này. "
                                      "Nếu bạn cần laptop, hãy cho mình biết nhu cầu sử dụng và ngân sách nhé.")

        self._phan_tich(cau_hoi)

        # AC-02.2: thiếu thông tin thì đặt câu hỏi làm rõ
        hoi = []
        if not self.nhu_cau and "nhu_cau" not in self.da_hoi:
            hoi.append("bạn dùng laptop chủ yếu để làm gì (học tập, văn phòng, gaming, đồ họa, lập trình, "
                       "cần mỏng nhẹ...)")
            self.da_hoi.add("nhu_cau")
        if not (self.ngan_sach_max or self.ngan_sach_min) and "ngan_sach" not in self.da_hoi:
            hoi.append("ngân sách dự kiến khoảng bao nhiêu")
            self.da_hoi.add("ngan_sach")
        if hoi:
            return self._ghi(cau_hoi, "Để gợi ý laptop sát nhu cầu hơn, cho mình hỏi thêm: " + " và ".join(hoi) + "?")
        return self._ghi(cau_hoi, self._goi_y())

    def _khop_nhu_cau(self, sp):
        if not self.nhu_cau:
            return True
        tags = [x.strip() for x in (sp["nhu_cau"] or "").split(",")]
        return any(nc in tags for nc in self.nhu_cau)

    @staticmethod
    def _moi_dong_mot_ban(ds):
        """Mỗi dòng máy chỉ giữ phiên bản tốt nhất để gợi ý đa dạng hơn."""
        da_co, kq = set(), []
        for sp in ds:
            if sp["dong_may"] not in da_co:
                da_co.add(sp["dong_may"])
                kq.append(sp)
        return kq

    def _goi_y(self):
        ds = [sp for sp in self._tim_san_pham() if self._khop_nhu_cau(sp)]
        ds = self._moi_dong_mot_ban(sorted(ds, key=self._diem, reverse=True))
        ds = [sp for sp in ds if sp["tong_ton"] > 0][:3] or ds[:3]
        if not ds:
            # AC-02.5: không tìm thấy -> nói rõ giới hạn, đề nghị điều chỉnh hoặc gặp nhân viên
            muc_tieu = self.ngan_sach_max or self.ngan_sach_min or 0
            gan_nhat = sorted([sp for sp in self._tim_san_pham(bo_loc_gia=False) if self._khop_nhu_cau(sp)],
                              key=lambda s: abs(s["gia_ban"] - muc_tieu))
            msg = "Hiện cửa hàng chưa có laptop phù hợp với tiêu chí của bạn"
            if self.nhu_cau:
                msg += f" (nhu cầu: {', '.join(self.nhu_cau)})"
            if self.thuong_hieu:
                msg += f" của hãng {self.thuong_hieu}"
            if self.nhan_ngan_sach:
                msg += f" với ngân sách {self.nhan_ngan_sach}"
            msg += "."
            if gan_nhat:
                sp = gan_nhat[0]
                msg += f"\nLựa chọn gần nhất là {sp['ten']} với giá {tien(sp['gia_ban'])}."
            msg += ("\nBạn có thể điều chỉnh ngân sách / nhu cầu, hoặc gõ \"gặp nhân viên\" để được tư vấn trực tiếp.")
            self.lan_goi_y = []
            return msg
        self.lan_goi_y = ds
        dong = []
        for i, sp in enumerate(ds, 1):
            giam = f" (giảm {1 - sp['gia_ban'] / sp['gia_niem_yet']:.0%})" if sp.get("gia_niem_yet") else ""
            dong.append(f"{i}. {sp['ten']} – {tien(sp['gia_ban'])}{giam}\n"
                        f"   • Cấu hình: {sp['thong_so']}\n"
                        f"   • Lý do gợi ý: {self._ly_do(sp)}\n"
                        f"   • {self._ton_theo_chi_nhanh(sp['id'])}")
        dau = "Dựa trên nhu cầu bạn cung cấp, đây là các laptop phù hợp nhất đang có tại cửa hàng:\n\n"
        cuoi = ("\n\nMỗi dòng máy còn có thể có phiên bản cấu hình / màu khác, xem ở trang sản phẩm. Bạn có thể gõ "
                "\"rẻ hơn\", \"mạnh hơn\", \"16GB RAM\", đổi ngân sách, hoặc \"gặp nhân viên\". "
                "(Giá và tồn kho tính tại thời điểm tra cứu.)")
        rule_text = dau + "\n\n".join(dong) + cuoi
        return self._dien_dat_bang_gemini(rule_text) or rule_text

    def _chuyen_nhan_vien(self):
        with db.ket_noi() as conn:
            cns = conn.execute("SELECT ten, dien_thoai FROM chi_nhanh").fetchall()
        return ("Mình đã ghi nhận yêu cầu gặp nhân viên. Bạn có thể liên hệ trực tiếp:\n"
                + "\n".join(f"  • {c['ten']}: {c['dien_thoai']}" for c in cns)
                + "\nHoặc ra quầy, nhân viên bán hàng sẽ hỗ trợ ngay.")

    def _dien_dat_bang_gemini(self, rule_text):
        """Tùy chọn: dùng Gemini viết lại cho tự nhiên. Chỉ được dùng thông tin trong rule_text (BR-03)."""
        key = os.environ.get("GEMINI_API_KEY")
        if not key:
            return None
        try:
            from google import genai
            client = genai.Client(api_key=key)
            prompt = ("Bạn là nhân viên tư vấn của chuỗi cửa hàng laptop. Viết lại đoạn tư vấn sau "
                      "bằng tiếng Việt, thân thiện, ngắn gọn. TUYỆT ĐỐI không thêm sản phẩm, giá, thông số hay "
                      "tồn kho nào không có trong đoạn dưới đây.\n\n" + rule_text)
            r = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            return (r.text or "").strip() or None
        except Exception:
            return None   # UC-01 luồng ngoại lệ: AI ngoài không khả dụng -> dùng kết quả của hệ thống

    def _ghi(self, cau_hoi, tra_loi):
        _luu_hoi_thoai("Tư vấn sản phẩm", cau_hoi, tra_loi)
        return tra_loi


# ===========================================================================
# FR-07: ĐỊNH GIÁ SƠ BỘ THIẾT BỊ CŨ
# ===========================================================================
LOAI_HO_TRO = ["Điện thoại", "Laptop", "Máy tính bảng"]
MAN_HINH_OPT = ["Tốt", "Trầy xước nhẹ", "Ố, sọc hoặc điểm chết", "Nứt, vỡ"]
NGOAI_HINH_OPT = ["Đẹp (95% trở lên)", "Trầy xước nhẹ", "Trầy nhiều, móp/cấn"]
HOAT_DONG_OPT = ["Bình thường", "Có lỗi nhỏ (loa, camera, phím...)", "Lỗi nặng (không lên nguồn, lỗi main)"]
PHU_KIEN_OPT = ["Có hộp và phụ kiện", "Chỉ có sạc", "Không có"]

KHAU_HAO = {"Điện thoại": (0.30, 0.15), "Laptop": (0.25, 0.13), "Máy tính bảng": (0.28, 0.15)}
HE_SO_HANG = {"apple": 1.10, "samsung": 1.00, "dell": 0.97, "lenovo": 0.97, "hp": 0.95, "asus": 0.96,
              "acer": 0.93, "msi": 0.95, "xiaomi": 0.90, "oppo": 0.88, "vivo": 0.88}
HE_SO_MAN_HINH = dict(zip(MAN_HINH_OPT, [1.0, 0.95, 0.80, 0.65]))
HE_SO_NGOAI_HINH = dict(zip(NGOAI_HINH_OPT, [1.0, 0.94, 0.82]))
HE_SO_HOAT_DONG = dict(zip(HOAT_DONG_OPT, [1.0, 0.85, None]))
HE_SO_PHU_KIEN = dict(zip(PHU_KIEN_OPT, [1.03, 1.0, 0.96]))
TUOI_TOI_DA = 6


def _he_so_pin(pin):
    if pin >= 85:
        return 1.0
    if pin >= 75:
        return 0.95
    if pin >= 60:
        return 0.88
    return 0.80


def dinh_gia_thiet_bi(loai, hang, nam_mua, gia_mua_moi, man_hinh, ngoai_hinh, pin, hoat_dong, phu_kien):
    """Trả về dict: ok, min, max, giai_thich (list), thong_bao.
    Phương pháp: khấu hao theo tuổi máy × hệ số thương hiệu × hệ số tình trạng (bảng tiêu chí trong file này).
    Khi có dữ liệu giao dịch thật, có thể thay bằng mô hình học máy (vd Random Forest) mà không đổi giao diện."""
    ket_qua = {"ok": False, "min": None, "max": None, "giai_thich": [], "thong_bao": ""}
    if loai not in LOAI_HO_TRO:
        ket_qua["thong_bao"] = (f"Thiết bị loại \"{loai}\" chưa thuộc danh mục hỗ trợ định giá tự động. "
                                "Yêu cầu sẽ được chuyển cho nhân viên định giá trực tiếp.")
        return ket_qua
    tuoi = max(0, datetime.now().year - int(nam_mua))
    if tuoi > TUOI_TOI_DA:
        ket_qua["thong_bao"] = (f"Máy đã sử dụng khoảng {tuoi} năm, vượt quá phạm vi dữ liệu tham chiếu "
                                f"({TUOI_TOI_DA} năm). Hệ thống không tự tạo mức giá; nhân viên sẽ kiểm tra trực tiếp.")
        return ket_qua
    if HE_SO_HOAT_DONG.get(hoat_dong) is None:
        ket_qua["thong_bao"] = ("Máy có lỗi nặng nên giá trị phụ thuộc vào kết quả kiểm tra linh kiện. "
                                "Hệ thống chưa đủ căn cứ để đưa ra giá; vui lòng mang máy đến chi nhánh.")
        return ket_qua

    r1, r2 = KHAU_HAO[loai]
    ty_le = 0.85 if tuoi == 0 else (1 - r1) * (1 - r2) ** (tuoi - 1)
    he_so_hang = HE_SO_HANG.get((hang or "").strip().lower(), 0.90)
    he_so = [
        (f"Tuổi máy {tuoi} năm ({loai.lower()} mất ~{r1:.0%} năm đầu, ~{r2:.0%} mỗi năm sau)", ty_le),
        (f"Thương hiệu {hang} (mức giữ giá)", he_so_hang),
        (f"Màn hình: {man_hinh}", HE_SO_MAN_HINH.get(man_hinh, 0.9)),
        (f"Ngoại hình: {ngoai_hinh}", HE_SO_NGOAI_HINH.get(ngoai_hinh, 0.9)),
        (f"Pin còn {pin}%", _he_so_pin(int(pin))),
        (f"Hoạt động: {hoat_dong}", HE_SO_HOAT_DONG[hoat_dong]),
        (f"Phụ kiện: {phu_kien}", HE_SO_PHU_KIEN.get(phu_kien, 1.0)),
    ]
    gia = gia_mua_moi
    for _, h in he_so:
        gia *= h
    if gia < 300_000:
        ket_qua["thong_bao"] = "Giá trị ước tính quá thấp để định giá tự động đáng tin cậy; nhân viên sẽ hỗ trợ."
        return ket_qua
    ket_qua.update(ok=True, min=int(gia * 0.92 / 50_000) * 50_000, max=int(gia * 1.05 / 50_000) * 50_000)
    ket_qua["giai_thich"] = [f"Giá mua mới khai báo: {tien(gia_mua_moi)}"]
    for i, (ten, h) in enumerate(he_so):
        if i == 0:
            muc = f"giữ lại khoảng {h:.0%} giá trị"
        elif h == 1:
            muc = "không ảnh hưởng"
        else:
            muc = f"{'+' if h > 1 else ''}{h - 1:.0%}"
        ket_qua["giai_thich"].append(f"{ten}: {muc}")
    ket_qua["thong_bao"] = ("Đây là KHOẢNG GIÁ THAM KHẢO, không phải giá thu mua cuối cùng (BR-01). Giá chính thức "
                            "được xác nhận sau khi kỹ thuật viên kiểm tra máy và người có thẩm quyền phê duyệt.")
    return ket_qua


# ===========================================================================
# FR-10: HỖ TRỢ SỰ CỐ BẰNG AI (kho kiến thức đã được kỹ thuật xác nhận)
# ===========================================================================
KIEN_THUC_SU_CO = [
    {"ten": "Thiết bị vào nước / bị ướt", "tu_khoa": ["vào nước", "đổ nước", "rơi xuống nước", "bị ướt", "đổ cà phê", "ngấm nước"],
     "canh_bao": "TẮT NGUỒN NGAY, không sạc, không bật thử, không dùng máy sấy nóng. Rút pin nếu tháo được.",
     "buoc": ["Lau khô bên ngoài, đặt máy nghiêng để nước thoát ra", "Mang đến chi nhánh càng sớm càng tốt (trong 24h)"],
     "nguyen_nhan": ["Chất lỏng gây chập mạch, oxy hóa bo mạch"], "chi_phi": "500.000 – 5.000.000 đ tùy mức độ",
     "ghi_chu_bh": "Hư hỏng do vào nước thường KHÔNG thuộc phạm vi bảo hành (cần kỹ thuật kiểm tra xác nhận)."},
    {"ten": "Có mùi khét / phồng pin / quá nóng bất thường", "tu_khoa": ["mùi khét", "phồng pin", "pin phồng", "bốc khói", "cháy"],
     "canh_bao": "NGỪNG SỬ DỤNG và rút sạc ngay, để máy ở nơi thoáng, tránh xa vật dễ cháy. Không tự tháo pin phồng.",
     "buoc": ["Không sạc lại thiết bị", "Mang đến chi nhánh để kiểm tra pin / nguồn"],
     "nguyen_nhan": ["Pin chai, phồng", "Chập mạch nguồn"], "chi_phi": "400.000 – 2.500.000 đ (thay pin/nguồn)",
     "ghi_chu_bh": ""},
    {"ten": "Không lên nguồn", "tu_khoa": ["không lên nguồn", "không mở được", "không bật được", "chết nguồn", "bấm nguồn không lên", "không khởi động"],
     "canh_bao": "",
     "buoc": ["Cắm sạc chính hãng ít nhất 15–30 phút rồi thử bật lại", "Thử ổ điện và dây sạc khác",
              "Laptop: rút sạc, giữ nút nguồn 30 giây (xả điện) rồi cắm sạc bật lại",
              "Quan sát đèn báo sạc có sáng không và ghi lại"],
     "nguyen_nhan": ["Hết pin sâu", "Hỏng sạc/cổng sạc", "Lỗi bo mạch nguồn"], "chi_phi": "0 – 3.000.000 đ",
     "ghi_chu_bh": ""},
    {"ten": "Sạc không vào", "tu_khoa": ["sạc không vào", "không nhận sạc", "sạc chậm", "không sạc được"],
     "canh_bao": "",
     "buoc": ["Kiểm tra cổng sạc có bụi bẩn không, vệ sinh nhẹ bằng tăm nhựa (không dùng kim loại)",
              "Thử củ sạc và dây sạc khác", "Khởi động lại thiết bị"],
     "nguyen_nhan": ["Dây/củ sạc hỏng", "Cổng sạc bẩn hoặc lỏng", "Pin chai"], "chi_phi": "100.000 – 1.200.000 đ",
     "ghi_chu_bh": ""},
    {"ten": "Máy chạy chậm, giật lag", "tu_khoa": ["chậm", "lag", "giật", "treo", "đơ", "load lâu"],
     "canh_bao": "",
     "buoc": ["Khởi động lại máy", "Kiểm tra dung lượng ổ cứng còn trống (nên còn > 15%)",
              "Tắt bớt ứng dụng khởi động cùng máy (Task Manager → Startup)", "Quét virus bằng Windows Security",
              "Cập nhật hệ điều hành và driver"],
     "nguyen_nhan": ["Ổ cứng đầy / ổ HDD cũ", "Thiếu RAM", "Phần mềm chạy ngầm, virus"],
     "chi_phi": "0 – 2.500.000 đ (vệ sinh, cài lại, nâng cấp SSD/RAM)", "ghi_chu_bh": ""},
    {"ten": "Máy nóng, tự tắt", "tu_khoa": ["nóng", "tự tắt", "quạt kêu", "quạt to", "sập nguồn"],
     "canh_bao": "",
     "buoc": ["Đặt máy trên mặt phẳng cứng, không kê lên chăn/gối", "Vệ sinh khe tản nhiệt", "Dùng đế tản nhiệt",
              "Kiểm tra phần mềm nào chiếm nhiều CPU"],
     "nguyen_nhan": ["Bụi bám quạt, keo tản nhiệt khô", "Quạt hỏng"], "chi_phi": "150.000 – 800.000 đ (vệ sinh, tra keo, thay quạt)",
     "ghi_chu_bh": ""},
    {"ten": "Màn hình lỗi (sọc, đen, chớp, không hiển thị)", "tu_khoa": ["màn hình sọc", "sọc màn", "màn hình đen", "không hiển thị", "chớp màn", "màn hình nhấp nháy", "điểm chết"],
     "canh_bao": "",
     "buoc": ["Khởi động lại máy", "Laptop/PC: thử xuất hình ra màn hình ngoài để xác định lỗi màn hay lỗi card",
              "Kiểm tra dây cáp màn hình (với PC)"],
     "nguyen_nhan": ["Hỏng tấm nền màn hình", "Lỏng cáp màn hình", "Lỗi card đồ họa"],
     "chi_phi": "300.000 – 4.000.000 đ", "ghi_chu_bh": ""},
    {"ten": "Không kết nối được Wi-Fi / mạng", "tu_khoa": ["wifi", "wi-fi", "mất mạng", "không vào mạng", "không kết nối mạng"],
     "canh_bao": "",
     "buoc": ["Tắt/bật lại Wi-Fi và khởi động lại router", "Quên mạng rồi kết nối lại",
              "Kiểm tra chế độ máy bay", "Cập nhật driver Wi-Fi (laptop)"],
     "nguyen_nhan": ["Lỗi cấu hình mạng", "Driver lỗi", "Hỏng card Wi-Fi"], "chi_phi": "0 – 600.000 đ",
     "ghi_chu_bh": ""},
    {"ten": "Bàn phím / chuột / touchpad không nhận", "tu_khoa": ["bàn phím", "liệt phím", "chuột không nhận", "touchpad", "double click", "phím không ăn"],
     "canh_bao": "",
     "buoc": ["Thử cổng USB khác hoặc thay pin (thiết bị không dây)", "Kiểm tra trên máy tính khác",
              "Laptop: kiểm tra phím tắt khóa touchpad (Fn + F…)"],
     "nguyen_nhan": ["Lỗi kết nối/pin", "Hỏng switch, mạch phím"], "chi_phi": "0 – 1.500.000 đ", "ghi_chu_bh": ""},
    {"ten": "Âm thanh / loa / micro", "tu_khoa": ["loa", "không có tiếng", "rè", "micro", "mất tiếng"],
     "canh_bao": "",
     "buoc": ["Kiểm tra mức âm lượng và thiết bị phát được chọn", "Thử tai nghe để xác định lỗi loa hay phần mềm",
              "Cập nhật driver âm thanh"],
     "nguyen_nhan": ["Cài đặt âm thanh", "Hỏng loa / micro"], "chi_phi": "0 – 900.000 đ", "ghi_chu_bh": ""},
    {"ten": "Nghi nhiễm virus / quảng cáo lạ", "tu_khoa": ["virus", "quảng cáo lạ", "mã độc", "tống tiền", "bị hack"],
     "canh_bao": "Ngắt kết nối mạng nếu có thông báo tống tiền; không trả tiền cho kẻ tấn công.",
     "buoc": ["Quét toàn bộ máy bằng Windows Security", "Gỡ phần mềm lạ mới cài", "Đổi mật khẩu các tài khoản quan trọng từ thiết bị khác"],
     "nguyen_nhan": ["Cài phần mềm không rõ nguồn gốc"], "chi_phi": "150.000 – 500.000 đ (vệ sinh phần mềm, cài lại)",
     "ghi_chu_bh": ""},
]


def chan_doan_su_co(mo_ta):
    """Trả về dict: khop (bool), danh sách chẩn đoán phù hợp, hoặc thông báo chưa đủ căn cứ (BR-08)."""
    t = (mo_ta or "").lower()
    diem = []
    for kt in KIEN_THUC_SU_CO:
        d = sum(1 for k in kt["tu_khoa"] if k in t)
        if d:
            diem.append((d, kt))
    diem.sort(key=lambda x: -x[0])
    # sự cố liên quan an toàn luôn được ưu tiên hiển thị trước
    ket_qua = sorted([kt for _, kt in diem[:2]], key=lambda kt: 0 if kt["canh_bao"] else 1)
    if not ket_qua:
        return {"khop": False, "ket_qua": [],
                "thong_bao": "Chưa đủ căn cứ để chẩn đoán từ mô tả này. Thiết bị cần được kỹ thuật viên kiểm tra trực "
                             "tiếp. Bạn có thể mô tả rõ hơn (hiện tượng, khi nào xảy ra) hoặc gửi yêu cầu bảo hành/sửa chữa."}
    return {"khop": True, "ket_qua": ket_qua,
            "thong_bao": "Đây là hướng dẫn SƠ BỘ, chỉ gồm các bước kiểm tra an toàn. Kết luận chính thức thuộc về kỹ "
                         "thuật viên sau khi kiểm tra trực tiếp."}


def dinh_dang_chan_doan(kq):
    if not kq["khop"]:
        return kq["thong_bao"]
    phan = []
    for kt in kq["ket_qua"]:
        s = f"■ {kt['ten']}\n"
        if kt["canh_bao"]:
            s += f"  ⚠ AN TOÀN: {kt['canh_bao']}\n"
        s += "  Các bước tự kiểm tra:\n" + "\n".join(f"    {i}. {b}" for i, b in enumerate(kt["buoc"], 1)) + "\n"
        s += "  Nguyên nhân thường gặp: " + "; ".join(kt["nguyen_nhan"]) + "\n"
        s += f"  Chi phí sửa chữa tham khảo: {kt['chi_phi']}"
        if kt["ghi_chu_bh"]:
            s += f"\n  Lưu ý bảo hành: {kt['ghi_chu_bh']}"
        phan.append(s)
    return "\n\n".join(phan) + "\n\n" + kq["thong_bao"]


def tro_ly_su_co(mo_ta):
    tra_loi = dinh_dang_chan_doan(chan_doan_su_co(mo_ta))
    _luu_hoi_thoai("Hỗ trợ sự cố", mo_ta, tra_loi)
    return tra_loi


# ===========================================================================
# GỢI Ý MUA KÈM (luật kết hợp đơn giản từ lịch sử đơn hàng)
# ===========================================================================
def goi_y_mua_kem(san_pham_ids, so_goi_y=3):
    """Độ tin cậy = (số đơn có cả sản phẩm trong giỏ và sản phẩm B) / (số đơn có sản phẩm trong giỏ)."""
    ids = list({int(i) for i in san_pham_ids})
    if not ids:
        return []
    dh = ",".join("?" * len(ids))
    don_lien_quan = f"""SELECT DISTINCT ct.don_hang_id FROM chi_tiet_don_hang ct
                        JOIN don_hang d ON d.id = ct.don_hang_id
                        WHERE d.trang_thai = 'Hoàn thành' AND ct.san_pham_id IN ({dh})"""
    with db.ket_noi() as conn:
        tong = conn.execute(f"SELECT COUNT(*) FROM ({don_lien_quan}) AS lq", ids).fetchone()[0]
        if not tong:
            return []
        rows = conn.execute(f"""SELECT sp.id, sp.ten, sp.gia_ban, COUNT(DISTINCT ct.don_hang_id) AS n
                                FROM chi_tiet_don_hang ct JOIN san_pham sp ON sp.id = ct.san_pham_id
                                WHERE ct.don_hang_id IN ({don_lien_quan}) AND ct.san_pham_id NOT IN ({dh})
                                  AND sp.dang_ban = 1
                                GROUP BY sp.id, sp.ten, sp.gia_ban ORDER BY n DESC LIMIT ?""",
                            ids + ids + [so_goi_y]).fetchall()
    return [{"id": r["id"], "ten": r["ten"], "gia": r["gia_ban"], "do_tin_cay": r["n"] / tong}
            for r in rows if r["n"] / tong >= 0.1]


def laptop_tuong_tu(sp_id, so_luong=4):
    """Gợi ý dòng laptop khác có nhu cầu sử dụng giống và tầm giá gần (±30%). Trả về id phiên bản đại diện."""
    with db.ket_noi() as conn:
        goc = conn.execute("SELECT * FROM san_pham WHERE id=?", (sp_id,)).fetchone()
        if goc is None:
            return []
        khac_dong = "sp.dong_may IS NOT NULL" if goc["dong_may"] is None else "(sp.dong_may IS NULL OR sp.dong_may <> ?)"
        rows = conn.execute(f"""SELECT sp.*, (SELECT COALESCE(SUM(so_luong), 0) FROM ton_kho WHERE san_pham_id = sp.id)
                                AS tong_ton FROM san_pham sp WHERE sp.dang_ban = 1 AND sp.danh_muc <> 'Laptop cũ'
                                AND {khac_dong}""",
                            () if goc["dong_may"] is None else (goc["dong_may"],)).fetchall()
    tag_goc = {x.strip() for x in (goc["nhu_cau"] or "").split(",") if x.strip()}
    tot_nhat = {}
    for r in rows:
        tags = {x.strip() for x in (r["nhu_cau"] or "").split(",") if x.strip()}
        lech = abs(r["gia_ban"] - goc["gia_ban"]) / goc["gia_ban"]
        if lech > 0.3 or not tags & tag_goc:
            continue
        diem = 2 * len(tags & tag_goc) - 4 * lech + (1 if r["tong_ton"] else -3)
        if r["dong_may"] not in tot_nhat or diem > tot_nhat[r["dong_may"]][0]:
            tot_nhat[r["dong_may"]] = (diem, r["id"])
    return [i for _, i in sorted(tot_nhat.values(), reverse=True)[:so_luong]]


# ===========================================================================
# CẢNH BÁO SẮP HẾT HÀNG + DỰ BÁO NHU CẦU (slide: 2.4 và 4.3)
# ===========================================================================
def du_bao_ton_kho(chi_nhanh_id, so_ngay_xet=30):
    tu = (datetime.now() - timedelta(days=so_ngay_xet)).strftime("%Y-%m-%d")
    with db.ket_noi() as conn:
        ban = {r["san_pham_id"]: r["sl"] for r in conn.execute(
            """SELECT ct.san_pham_id, SUM(ct.so_luong) AS sl FROM chi_tiet_don_hang ct
               JOIN don_hang d ON d.id = ct.don_hang_id
               WHERE d.chi_nhanh_id = ? AND d.trang_thai = 'Hoàn thành' AND d.thoi_gian >= ?
               GROUP BY ct.san_pham_id""", (chi_nhanh_id, tu))}
        rows = conn.execute("""SELECT sp.id, sp.ma_sku, sp.ten, sp.danh_muc, tk.so_luong, tk.muc_toi_thieu
                               FROM ton_kho tk JOIN san_pham sp ON sp.id = tk.san_pham_id
                               WHERE tk.chi_nhanh_id = ? AND sp.dang_ban = 1 ORDER BY sp.ma_sku""",
                            (chi_nhanh_id,)).fetchall()
    kq = []
    for r in rows:
        toc_do = ban.get(r["id"], 0) / so_ngay_xet
        con_ngay = r["so_luong"] / toc_do if toc_do > 0 else None
        nhap = max(0, math.ceil(toc_do * 30 + r["muc_toi_thieu"] - r["so_luong"]))
        if r["so_luong"] == 0:
            muc = "Hết hàng"
        elif r["so_luong"] <= r["muc_toi_thieu"] or (con_ngay is not None and con_ngay <= 7):
            muc = "Sắp hết"
        elif con_ngay is not None and con_ngay <= 14:
            muc = "Cần nhập thêm"
        elif toc_do == 0:
            muc = "Bán chậm"
        else:
            muc = "Ổn định"
        kq.append({**dict(r), "toc_do": toc_do, "con_ngay": con_ngay, "de_xuat_nhap": nhap, "muc": muc})
    return kq


def _doanh_thu_ngay(chi_nhanh_id, tu_ngay, den_ngay):
    sql = """SELECT substr(thoi_gian, 1, 10) AS ngay, SUM(tong_tien) AS dt FROM don_hang
             WHERE trang_thai = 'Hoàn thành' AND substr(thoi_gian, 1, 10) BETWEEN ? AND ?"""
    ts = [tu_ngay, den_ngay]
    if chi_nhanh_id:
        sql += " AND chi_nhanh_id = ?"
        ts.append(chi_nhanh_id)
    with db.ket_noi() as conn:
        co = {r["ngay"]: r["dt"] for r in conn.execute(sql + " GROUP BY substr(thoi_gian, 1, 10)", ts)}
    d0 = datetime.strptime(tu_ngay, "%Y-%m-%d")
    so_ngay = (datetime.strptime(den_ngay, "%Y-%m-%d") - d0).days + 1
    return [((d0 + timedelta(days=i)).strftime("%Y-%m-%d"), co.get((d0 + timedelta(days=i)).strftime("%Y-%m-%d"), 0))
            for i in range(so_ngay)]


def du_bao_doanh_thu(chi_nhanh_id=None, so_ngay_toi=7, so_ngay_hoc=60):
    """Hồi quy tuyến tính theo thời gian × hệ số mùa vụ theo thứ trong tuần."""
    hn = datetime.now()
    du_lieu = _doanh_thu_ngay(chi_nhanh_id, (hn - timedelta(days=so_ngay_hoc)).strftime("%Y-%m-%d"),
                              (hn - timedelta(days=1)).strftime("%Y-%m-%d"))
    y = [v for _, v in du_lieu]
    if sum(1 for v in y if v) < 7:
        return []
    n = len(y)
    x = list(range(n))
    tb_x, tb_y = sum(x) / n, sum(y) / n
    a = sum((xi - tb_x) * (yi - tb_y) for xi, yi in zip(x, y)) / sum((xi - tb_x) ** 2 for xi in x)
    b = tb_y - a * tb_x
    theo_thu = defaultdict(list)
    for (ngay, v), xi in zip(du_lieu, x):
        du_doan = a * xi + b
        if du_doan > 0:
            theo_thu[datetime.strptime(ngay, "%Y-%m-%d").weekday()].append(v / du_doan)
    mua_vu = {t: (sum(v) / len(v) if v else 1.0) for t, v in theo_thu.items()}
    kq = []
    for i in range(1, so_ngay_toi + 1):
        ngay = hn + timedelta(days=i)
        gia_tri = (a * (n - 1 + i) + b) * mua_vu.get(ngay.weekday(), 1.0)
        kq.append((ngay.strftime("%Y-%m-%d"), max(0, int(gia_tri))))
    return kq


def xu_huong_san_pham(chi_nhanh_id=None, so_ngay=30):
    """So sánh số lượng bán của kỳ này với kỳ trước để tìm sản phẩm tăng / giảm mạnh."""
    hn = datetime.now()
    moc1 = (hn - timedelta(days=so_ngay)).strftime("%Y-%m-%d")
    moc2 = (hn - timedelta(days=2 * so_ngay)).strftime("%Y-%m-%d")
    sql = """SELECT sp.ten,
                    SUM(CASE WHEN d.thoi_gian >= ? THEN ct.so_luong ELSE 0 END) AS ky_nay,
                    SUM(CASE WHEN d.thoi_gian < ? AND d.thoi_gian >= ? THEN ct.so_luong ELSE 0 END) AS ky_truoc
             FROM chi_tiet_don_hang ct JOIN don_hang d ON d.id = ct.don_hang_id
             JOIN san_pham sp ON sp.id = ct.san_pham_id
             WHERE d.trang_thai = 'Hoàn thành' AND d.thoi_gian >= ?"""
    ts = [moc1, moc1, moc2, moc2]
    if chi_nhanh_id:
        sql += " AND d.chi_nhanh_id = ?"
        ts.append(chi_nhanh_id)
    with db.ket_noi() as conn:
        rows = conn.execute(sql + " GROUP BY sp.id, sp.ten", ts).fetchall()
    kq = []
    for r in rows:
        if r["ky_truoc"] >= 3 or r["ky_nay"] >= 3:
            thay_doi = (r["ky_nay"] - r["ky_truoc"]) / max(r["ky_truoc"], 1)
            kq.append({"ten": r["ten"], "ky_nay": r["ky_nay"], "ky_truoc": r["ky_truoc"], "thay_doi": thay_doi})
    return sorted(kq, key=lambda r: -r["thay_doi"])


# ===========================================================================
# FR-14: PHÂN TÍCH KINH DOANH BẰNG AI (nhận xét tham khảo, tách biệt với số liệu - AC-07.5)
# ===========================================================================
def phan_tich_kinh_doanh(bc):
    """bc: dict báo cáo do services.bao_cao_kinh_doanh() tạo ra. Mỗi nhận xét đều dẫn số liệu làm căn cứ."""
    nx = []
    if bc["so_don"] == 0:
        return ["Chưa có giao dịch trong khoảng thời gian đã chọn nên chưa đủ căn cứ để nhận xét."]
    if not bc.get("du_du_lieu_ky_truoc", True):
        nx.append("Kỳ trước chưa có đủ dữ liệu nên chưa so sánh tăng/giảm doanh thu (tránh kết luận thiếu căn cứ).")
    elif bc["doanh_thu_ky_truoc"]:
        tang = (bc["doanh_thu"] - bc["doanh_thu_ky_truoc"]) / bc["doanh_thu_ky_truoc"]
        xu = "tăng" if tang >= 0 else "giảm"
        nx.append(f"Doanh thu {xu} {abs(tang):.0%} so với kỳ trước cùng độ dài "
                  f"({tien_ngan(bc['doanh_thu_ky_truoc'])} → {tien_ngan(bc['doanh_thu'])}).")
    if len(bc["theo_chi_nhanh"]) > 1:
        dau, cuoi = bc["theo_chi_nhanh"][0], bc["theo_chi_nhanh"][-1]
        nx.append(f"{dau['ten']} dẫn đầu với {tien_ngan(dau['doanh_thu'])} "
                  f"({dau['doanh_thu'] / bc['doanh_thu']:.0%} tổng doanh thu); {cuoi['ten']} thấp nhất "
                  f"({tien_ngan(cuoi['doanh_thu'])}) – nên xem lại cơ cấu hàng hóa và nhân sự tại đây.")
    if bc["theo_danh_muc"]:
        dm = bc["theo_danh_muc"][0]
        nx.append(f"Phân khúc \"{dm['danh_muc']}\" đóng góp nhiều nhất: {dm['doanh_thu'] / bc['doanh_thu']:.0%} doanh thu.")
    online = next((k for k in bc.get("theo_kenh", []) if k["kenh"] == "Online"), None)
    if online and bc["doanh_thu"]:
        nx.append(f"Kênh bán online đóng góp {online['doanh_thu'] / bc['doanh_thu']:.0%} doanh thu "
                  f"({online['so_don']} đơn hoàn thành).")
    if bc["loi_nhuan_gop"]:
        nx.append(f"Biên lợi nhuận gộp đạt {bc['loi_nhuan_gop'] / bc['doanh_thu']:.1%}.")
    tang = [x for x in bc["xu_huong"] if x["thay_doi"] >= 0.3][:2]
    giam = [x for x in bc["xu_huong"] if x["thay_doi"] <= -0.3][-2:]
    if tang:
        nx.append("Sản phẩm có nhu cầu tăng: " + ", ".join(f"{x['ten']} (+{x['thay_doi']:.0%})" for x in tang)
                  + " → nên chủ động nhập thêm.")
    if giam:
        nx.append("Sản phẩm bán chậm lại: " + ", ".join(f"{x['ten']} ({x['thay_doi']:.0%})" for x in giam)
                  + " → cân nhắc khuyến mãi xả hàng.")
    if bc["so_mat_hang_sap_het"]:
        nx.append(f"Có {bc['so_mat_hang_sap_het']} mặt hàng đang hết hoặc sắp hết hàng – xem trang Tồn kho.")
    if bc["diem_phan_hoi"] is not None:
        nx.append(f"Điểm đánh giá trung bình của khách là {bc['diem_phan_hoi']:.1f}/5 "
                  f"({bc['so_phan_hoi_xau']} phản hồi từ 2 sao trở xuống cần xử lý).")
    if bc["du_bao"]:
        tong = sum(v for _, v in bc["du_bao"])
        nx.append(f"Dự báo doanh thu 7 ngày tới khoảng {tien_ngan(tong)} (mô hình hồi quy, sai số có thể lớn).")
    return nx
