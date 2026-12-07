# Cài đặt và chạy app với Microsoft SQL Server

## 1. Cài phần mềm (làm một lần)

1. **SQL Server**: bản Express hoặc Developer (miễn phí) từ trang Microsoft. Ghi nhớ **tên instance**, thường là `SQLEXPRESS`.
2. **SSMS** (SQL Server Management Studio) để xem dữ liệu.
3. **Microsoft ODBC Driver 18 for SQL Server**, bản **x64**:
   - Tìm "ODBC Driver 18 for SQL Server download" trên trang Microsoft, tải file `msodbcsql.msi` rồi cài.
   - Kiểm tra: mở Start, gõ **ODBC Data Sources (64-bit)**, vào tab **Drivers**, thấy dòng "ODBC Driver 18 for SQL Server" là được.
   - Máy chỉ có Driver 17 thì app vẫn tự dùng Driver 17.
4. **Thư viện Python**: mở Terminal trong VS Code ở thư mục dự án và chạy
   ```
   pip install -r requirements.txt
   ```
   Lệnh này cài `pyodbc` (bắt buộc), `python-dotenv` và `Pillow`.

## 2. Cấu hình kết nối: file `.env`

File `.env` nằm ở thư mục dự án (mẫu đầy đủ: `.env.example`). Với máy **BUIKIMKHIEM2005** dùng **Windows Authentication**:

```
DB_LOAI=sqlserver
DB_DRIVER=
DB_SERVER=BUIKIMKHIEM2005\SQLEXPRESS
DB_NAME=CuaHangAI
DB_TRUSTED_CONNECTION=yes
DB_USERNAME=
DB_PASSWORD=
DB_ENCRYPT=yes
DB_TRUST_SERVER_CERTIFICATE=yes
DB_TIMEOUT=8
DB_DU_PHONG_SQLITE=yes
```

- **`DB_SERVER`**: phải giống ô *Server name* khi đăng nhập SSMS.
- **Đăng nhập bằng tài khoản `sa`**: đặt `DB_TRUSTED_CONNECTION=no`, rồi điền `DB_USERNAME` và `DB_PASSWORD`.
- **Bảo mật**:
  - Mật khẩu chỉ nằm trong `.env`. File này đã có trong `.gitignore` nên không bị đưa lên Git.
  - Thông báo lỗi không bao giờ in mật khẩu.
- **`DB_DRIVER`** để trống: app tự chọn ODBC Driver 18, nếu không có thì dùng 17.

## 3. Lần đầu: tạo database và chuyển dữ liệu

Chạy trong Terminal VS Code, ở thư mục dự án:

```
python tools/xuat_sql_server.py kiem-tra
python tools/xuat_sql_server.py tao-csdl
python tools/xuat_sql_server.py nhap-du-lieu
```

**`kiem-tra`**
- Thử kết nối SQL Server, cho biết database đã có chưa, có bao nhiêu bảng / dòng, phiên bản lược đồ.
- Cuối cùng gợi ý lệnh cần chạy tiếp.

**`tao-csdl`**
- Tạo database `CuaHangAI` với collation `Vietnamese_CI_AS`.
- Chỉ tạo database, **không** tạo bảng.
- Database đã có thì không làm gì.

**`nhap-du-lieu`** – tạo 22 bảng và chép dữ liệu từ `data/cuahang.db`:
1. Sao lưu `data/cuahang.db` vào `data/sao_luu/`. File gốc **chỉ được đọc, không bị sửa**.
2. Nâng cấp **bản tạm** của file nguồn lên lược đồ mới nhất (phiên bản 8, có bảng `may_cu`, `voucher_khach`, `tra_gop`...).
3. Trong **một transaction**: tạo bảng, chép dữ liệu (giữ nguyên `id`), tạo khóa ngoại / UNIQUE / chỉ mục, đối chiếu số dòng nguồn = đích.
   - Có lỗi ở bất kỳ bước nào thì **ROLLBACK**, database không thay đổi gì.
4. Đồng bộ bộ đếm IDENTITY để bản ghi mới không trùng id.
5. Tạo bản sao dự phòng `data/du_phong_sqlserver.db`.

Tùy chọn của `nhap-du-lieu`:
- `--du-lieu-mau`: dùng bộ dữ liệu mẫu thay cho file SQLite.
- `--nguon <file.db>`: chọn file SQLite khác làm nguồn.

> **Trường hợp của bạn:** trước đây bạn đã chạy file `cuahang_sqlserver.sql` (bản cũ) nên database đã có 21 bảng.
> Lệnh `nhap-du-lieu` sẽ **dừng lại** để không ghi đè. Vì bạn đã xác nhận không cần giữ dữ liệu đó, hãy chạy:
> ```
> python tools/xuat_sql_server.py nhap-du-lieu --ghi-de
> ```
> Công cụ hỏi xác nhận, bạn gõ đúng `XOA CuaHangAI`. Dữ liệu cũ trên SQL Server vẫn được **sao lưu** ra `data/sao_luu/` trước khi xóa.

Sau khi nhập xong:
- Chạy app bằng `python main.py`.
- Các tài khoản cũ đăng nhập bằng mật khẩu cũ (hash và muối được chép nguyên vẹn).

## 4. Về sau

| Việc | Lệnh |
|---|---|
| Kiểm tra tình trạng | `python tools/xuat_sql_server.py kiem-tra` |
| Cập nhật app bản mới có thêm bảng / cột | `python tools/xuat_sql_server.py nang-cap` (chỉ thêm, không xóa gì, chạy trong transaction) |
| Sao lưu dữ liệu SQL Server ra file | `python tools/xuat_sql_server.py sao-luu` → `data/sao_luu/sqlserver_thu_cong_*.db` |
| File `.sql` để chạy tay trong SSMS (không bắt buộc) | `python tools/xuat_sql_server.py xuat-file` → `data/cuahang_sqlserver.sql` (script tự dừng nếu database đã có bảng) |

**Khi mở, app chỉ KIỂM TRA**: kết nối, đủ bảng, đúng phiên bản lược đồ. App **không tự tạo, sửa hay xóa** bảng hoặc dữ liệu mẫu. Thiếu gì thì app báo lệnh cần chạy.

## 5. Chế độ dự phòng SQLite (có đồng bộ)

- **Bản sao dự phòng** `data/du_phong_sqlserver.db` là bản sao đầy đủ của SQL Server. Nó được làm mới:
  - mỗi lần mở app có kết nối SQL Server;
  - khi tắt app;
  - khi bấm **Cài đặt thanh toán & QR → Đồng bộ bản dự phòng ngay**.
- **Mở app mà không kết nối được SQL Server**:
  - App giải thích lỗi và hỏi có chạy **DỰ PHÒNG** không.
  - Bấm YES thì app làm việc trên bản sao. Màn hình đăng nhập ghi rõ "CSDL: DỰ PHÒNG SQLite".
- **Lần mở app kế tiếp có kết nối**, app **đẩy** thay đổi offline lên SQL Server:
  - So sánh theo khóa chính, chỉ chép phần thêm / sửa / xóa, trong một transaction.
  - Trước đó sao lưu SQL Server ra `data/sao_luu/sqlserver_truoc_dong_bo_*.db`.
  - App báo số dòng đã đồng bộ.
- **Xung đột**: nếu SQL Server cũng bị thay đổi trong lúc đó (ví dụ một máy khác ghi vào), app **không ghi đè**. Dữ liệu offline được cất vào `data/sao_luu/du_lieu_offline_xung_dot_*.db` để đối chiếu bằng tay.
- **Tắt chế độ dự phòng**: đặt `DB_DU_PHONG_SQLITE=no`. Khi đó mất kết nối thì app chỉ báo lỗi và thoát.

> **Giới hạn:** chế độ dự phòng phù hợp khi **một máy** dùng app. Nhiều máy cùng ghi vào một SQL Server mà một máy chạy offline thì dễ xảy ra xung đột. Khi đó app cất dữ liệu offline riêng, không tự trộn.

## 6. Kiểu dữ liệu trên SQL Server

| SQLite | SQL Server |
|---|---|
| `INTEGER PRIMARY KEY` (id) | `INT IDENTITY(1,1)`, giữ id cũ khi nhập |
| Tiền (gia_*, tong_tien, phi_*, giam_*, tam_tinh, chi_phi, tru_thu_cu, tro_gia_thu_cu...) | `BIGINT` |
| Số khác | `INT` |
| `tu_ngay`, `den_ngay`, `ngay`, `ngay_hen` | `DATE` |
| `thoi_gian*`, `ngay_*` | `DATETIME2(0)` |
| Chữ có khóa / chỉ mục (mã, SKU, serial, SĐT...) | `NVARCHAR(255)`; `ten_dang_nhap` phân biệt hoa/thường như trước |
| Chữ dài (mô tả, ghi chú, nội dung, tình trạng...) | `NVARCHAR(MAX)` |
| Chữ khác | `NVARCHAR(500)` |
| `UNIQUE` trên cột được để trống | Chỉ mục UNIQUE có lọc `WHERE cot IS NOT NULL` |

Khóa ngoại, CHECK và DEFAULT được giữ như lược đồ gốc.

## 7. Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| "Chưa cài thư viện pyodbc" | `pip install -r requirements.txt` |
| "Máy chưa có driver ODBC" | Cài Microsoft ODBC Driver 18 for SQL Server (x64) |
| Không kết nối được, lỗi 08001 / TCP Provider | `services.msc` → **SQL Server (SQLEXPRESS)** → Start; kiểm tra `DB_SERVER` |
| Lỗi chứng chỉ (certificate chain) | Để `DB_TRUST_SERVER_CERTIFICATE=yes` |
| "Cannot open database … (4060)" | Chạy `tao-csdl` rồi `nhap-du-lieu` |
| App báo "Database chưa có bảng" / "phiên bản cũ" | Chạy lệnh mà app gợi ý (`nhap-du-lieu` hoặc `nang-cap`) |
| Tiếng Việt trong truy vấn SSMS không ra kết quả | Viết `N'...'`, ví dụ `WHERE trang_thai = N'Hoàn thành'` |
