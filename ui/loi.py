"""
ui/loi.py - Ghi lại lỗi bất ngờ vào data/loi.log để dễ tìm nguyên nhân (thay vì chỉ in ra terminal).
"""
import traceback
from datetime import datetime

from core import db


def ghi_loi(loi, tb=None):
    try:
        db.THU_MUC_DATA.mkdir(exist_ok=True)
        with open(db.THU_MUC_DATA / "loi.log", "a", encoding="utf-8") as f:
            f.write(f"\n===== {datetime.now():%d/%m/%Y %H:%M:%S} =====\n")
            f.write("".join(traceback.format_exception(type(loi), loi, tb or loi.__traceback__)))
    except OSError:
        pass
