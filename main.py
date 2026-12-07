"""
main.py - Chạy phần mềm:  python main.py

Hệ thống quản lý chuỗi cửa hàng kinh doanh thiết bị điện tử tích hợp trí tuệ nhân tạo (Nhóm 6 - môn Project).
Cơ sở dữ liệu: Microsoft SQL Server (cấu hình trong file .env, xem .env.example và CAI_DAT_SQL_SERVER.md).
Cài thư viện:  pip install -r requirements.txt
Lần đầu: python tools/xuat_sql_server.py tao-csdl  rồi  python tools/xuat_sql_server.py nhap-du-lieu
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

if __name__ == "__main__":
    from ui.app import chay
    chay()
