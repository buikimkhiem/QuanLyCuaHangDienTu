# Báo cáo chuyển đổi SQLite → Microsoft SQL Server

## 1. Khảo sát (Giai đoạn 1)

- **Dữ liệu thật** (`data/cuahang.db`):
  - Lược đồ phiên bản 6, 21 bảng, 3.100 dòng.
  - Không có dòng nào tham chiếu tới bản ghi không tồn tại.
  - Ngày giờ đều đúng định dạng `YYYY-MM-DD HH:MM:SS`; các cột chỉ có ngày thì đúng `YYYY-MM-DD`.
  - Chuỗi dài nhất 338 ký tự (`giai_thich_ai`).
- **File `cuahang_sqlserver.sql` cũ** (3.099 dòng): xuất trước khi có thêm 1 dòng nhật ký, và **chưa có** những thứ của bản app mới (bảng `may_cu`, 5 cột mới).
  - Kiểu cột được **đoán theo dữ liệu** nên mỗi máy ra một kiểu khác nhau.
  - Script **xóa bảng** không hỏi.
  - Không đồng bộ IDENTITY.
  - → Không dùng file này nữa.
- **Code**: 12 module gọi `db.ket_noi()` (105 lần), khoảng 310 câu `execute`, 31 chỗ dùng `lastrowid`.
  - Cú pháp chỉ SQLite có: `INSERT OR IGNORE/REPLACE`, `ON CONFLICT`, `IS NOT ?`, `LIMIT`, `substr` trên cột ngày, `GROUP BY` thiếu cột, `AVG` chia nguyên, chuỗi tiếng Việt thiếu `N'`, `PRAGMA`, `executescript`.

## 2. Giải pháp (Giai đoạn 2)

- **Kết nối** (`core/csdl.py`):
  - Dùng pyodbc + ODBC Driver 18; cấu hình đọc từ `.env`; hỗ trợ Windows Authentication và SQL Server Authentication.
  - Mỗi `with db.ket_noi()` là **một transaction**: thành công thì COMMIT, lỗi thì ROLLBACK, luôn đóng kết nối.
  - Pool ODBC giữ kết nối nên mở lại nhanh; mỗi luồng dùng kết nối riêng.
- **Truy cập kết quả thống nhất**: lớp `Dong` dùng được `r["ten"]`, `r[0]`, `dict(r)` như `sqlite3.Row`. Ngày giờ trả về dạng chuỗi như trước, nên không phải sửa code nghiệp vụ.
- **SQL**:
  - Những câu chỉ SQLite có đã được **viết lại trong code nghiệp vụ** (UPSERT tách thành UPDATE/INSERT, GROUP BY đủ cột, bỏ `IS NOT ?`, đặt bí danh cho bảng con).
  - Các khác biệt cú pháp còn lại được đổi tự động ngay trước khi chạy:
    - chuỗi `'...'` → `N'...'`;
    - `LIMIT n` → `OFFSET 0 ROWS FETCH NEXT n ROWS ONLY`;
    - `substr(ngày,1,10)` → `CONVERT(nvarchar(10), …, 120)`;
    - `AVG(x)` → `AVG(1.0*x)`;
    - `lastrowid` → `OUTPUT INSERTED.id` (không dùng `MAX(id)`).
  - Mọi giá trị đều truyền bằng tham số `?`, không nối chuỗi.
- **Lỗi từ SQL Server** được diễn giải thành thông báo dễ hiểu: trùng dữ liệu, vi phạm ràng buộc, chữ quá dài, mất kết nối, deadlock.
- **Lược đồ** (`core/chuyen_sqlserver.py`):
  - Sinh **cố định** từ `db.SCHEMA` (bảng kiểu ở `CAI_DAT_SQL_SERVER.md` mục 6).
  - Giữ đủ PRIMARY KEY, FOREIGN KEY (40), UNIQUE (13, có lọc khi cột để trống được), CHECK (9), DEFAULT, chỉ mục.
  - `ten_dang_nhap` phân biệt hoa/thường như SQLite.
- **Tách bạch**:

  | Việc | Thực hiện bằng |
  |---|---|
  | Tạo database | `tao-csdl` |
  | Nhập dữ liệu lần đầu | `nhap-du-lieu` |
  | Nâng cấp về sau | `nang-cap` |
  | Khởi động app | chỉ kiểm tra, không tự tạo / sửa / xóa |

- **Dự phòng SQLite có đồng bộ** (`core/dong_bo.py`), theo yêu cầu của bạn. Chi tiết ở `CAI_DAT_SQL_SERVER.md` mục 5.

## 3. File đã tạo / sửa

| File | Thay đổi |
|---|---|
| `core/csdl.py` | Đọc `.env`, mở kết nối pyodbc, `kiem_tra_ket_noi`, transaction, lớp kết quả `Dong`, đổi cú pháp SQL, ghi mốc dữ liệu, thông báo lỗi dễ hiểu, chế độ dự phòng |
| `core/chuyen_sqlserver.py` | Viết lại: lược đồ cố định; nhập dữ liệu / nâng cấp trong transaction; đối chiếu số dòng; đồng bộ IDENTITY; file .sql có chốt an toàn |
| `core/dong_bo.py` (mới) | Kéo về / đẩy lên giữa SQL Server và bản sao SQLite, sao lưu, phát hiện xung đột |
| `core/db.py` | `khoi_tao()` chỉ kiểm tra SQL Server; nhánh SQLite giữ cho chế độ độc lập và file nguồn |
| `core/shop.py`, `services.py`, `ai.py`, `thanh_toan.py` | Viết lại các câu SQL chỉ SQLite có (đã liệt kê ở trên) |
| `ui/app.py` | Mở app: báo lỗi kết nối / lược đồ, hỏi chạy dự phòng, báo kết quả đồng bộ; tắt app: làm mới bản sao |
| `ui/trang_qr.py` | Mục "Cơ sở dữ liệu": trạng thái + nút "Đồng bộ bản dự phòng ngay" |
| `tools/xuat_sql_server.py` | Công cụ dòng lệnh: kiem-tra, tao-csdl, nhap-du-lieu [--ghi-de] [--du-lieu-mau], nang-cap, sao-luu, xuat-file |
| `.env`, `.env.example`, `.gitignore`, `requirements.txt` | Cấu hình, không chứa mật khẩu thật |
| `CAI_DAT_SQL_SERVER.md`, `HUONG_DAN.md` | Hướng dẫn cài đặt / chạy |

Giao diện, quy trình nghiệp vụ, thuật toán AI, cách tính giá / tồn kho / doanh thu và phân quyền **không đổi**. Mọi chức năng của các bản trước được giữ: máy cũ, thu cũ đổi mới, báo nợ, bảo hiểm, serial.

## 4. Kiểm thử (Giai đoạn 5)

**Môi trường kiểm thử:**
- Máy kiểm thử **không có SQL Server thật**, nên mình dùng một **SQL Server giả lập**: pyodbc giả dịch T-SQL sang SQLite.
- Bản giả lập mô phỏng: transaction (DDL cũng rollback được), giới hạn độ dài `NVARCHAR(n)`, kiểm tra khóa ngoại khi tạo (`WITH CHECK`), lỗi trùng UNIQUE, kiểu trả về `datetime`/`date`, và bắt mọi chuỗi tiếng Việt thiếu `N'`.
- Toàn bộ bài test và thao tác bấm mọi nút còn được chạy ở **chế độ kiểm tra cú pháp nghiêm**: bắt GROUP BY thiếu cột, bảng con thiếu bí danh, hàm gộp có so sánh, LIMIT không có ORDER BY.

**Cột "Kết quả":**
- **OK (giả lập)**: đã chạy thật qua SQL Server giả lập.
- **Chưa kiểm chứng**: cần chạy trên SQL Server thật của bạn.

| Nhóm | Chức năng | Kết quả |
|---|---|---|
| A | Kết nối, đọc, thêm, sửa, xóa, transaction, rollback, tiếng Việt | OK (giả lập). Rollback được thử: đơn 2 máy thiếu hàng → không ghi gì; nhập dữ liệu lỗi → database không đổi |
| A | Chuyển dữ liệu thật của bạn (3.100 dòng) | OK (giả lập): 22 bảng, số dòng nguồn = đích; so từng giá trị: **0 bảng lệch**; file `data/cuahang.db` gốc không bị sửa (md5 không đổi) |
| A | Chốt an toàn | OK: chạy lại không có `--ghi-de` thì dừng; gõ sai xác nhận thì dừng; nâng cấp 6→7 chỉ thêm |
| B | Đăng nhập (admin, chủ chuỗi, nhân viên), mật khẩu cũ, phân quyền, thêm / sửa / khóa tài khoản | OK (giả lập); tên đăng nhập viết hoa bị từ chối như trước |
| C | Danh sách, tìm kiếm, thêm / sửa / ẩn sản phẩm, ảnh | OK (giả lập, chạy qua thao tác bấm mọi nút) |
| D | Tồn kho, nhập / xuất / điều chỉnh, lịch sử, serial, không âm kho | OK (giả lập); số máy "Trong kho" luôn khớp tồn kho |
| E | Bán tại quầy, voucher, thanh toán, trừ kho, serial trên hóa đơn, hủy đơn hoàn kho | OK (giả lập) |
| F | Đăng ký / đăng nhập khách, giỏ hàng, đặt online, gửi hàng, đã nhận, báo nợ, xác nhận thanh toán, lịch sử đơn | OK (giả lập) |
| G | Bảo hành, sửa chữa, định giá, máy cũ, thu cũ đổi mới, đánh giá, phản hồi, QR VietQR, chatbot AI, gợi ý AI, nhật ký | OK (giả lập) |
| Dự phòng | Mất kết nối → chạy bản sao → ghi offline → kết nối lại → đẩy lên (thêm 7, sửa 2, xóa 1 dòng), sao lưu trước khi đẩy | OK (giả lập) |
| Dự phòng | Xung đột (SQL Server đổi trong lúc offline) → không ghi đè, cất bản offline | OK (giả lập) |
| Thật | Kết nối `BUIKIMKHIEM2005\SQLEXPRESS`, cú pháp DDL trên SQL Server thật, `DBCC CHECKIDENT`, hiệu năng | **Chưa kiểm chứng** |

## 5. Vấn đề còn tồn tại / cần lưu ý

1. **Chưa chạy trên SQL Server thật.** Lần đầu chạy `kiem-tra`, `nhap-du-lieu --ghi-de` và mở app, nếu có lỗi hãy gửi lại nội dung terminal hoặc `data/loi.log`.
2. **Có từ trước, không tự sửa:** đơn online chỉ trừ kho lúc gửi hàng, nên hai khách có thể cùng đặt chiếc máy cuối; đơn gửi sau sẽ báo thiếu hàng. Bán tại quầy thì không bán trùng được, vì lệnh trừ kho có điều kiện và khóa dòng.
3. Chế độ dự phòng thiết kế cho **một máy** dùng app (xem `CAI_DAT_SQL_SERVER.md` mục 5).
4. Ô nhập chữ tự do giới hạn 500 ký tự (cột `NVARCHAR(500)`). Nhập dài hơn thì app báo "Nội dung nhập quá dài" thay vì ghi.

## 6. Việc bạn cần làm (Terminal VS Code + SSMS)

1. `pip install -r requirements.txt`; cài ODBC Driver 18 nếu `kiem-tra` báo thiếu.
2. `python tools/xuat_sql_server.py kiem-tra`
3. `python tools/xuat_sql_server.py nhap-du-lieu --ghi-de` → gõ `XOA CuaHangAI`. Database đang có bảng từ file `.sql` cũ, và bạn đã xác nhận không cần giữ.
4. `python main.py` → đăng nhập thử.
5. SSMS: Databases → Refresh → CuaHangAI → Tables (22 bảng). Có thể vẽ **Database Diagram** cho báo cáo.
