# Cập nhật phiên bản lược đồ 8

Bản này có ba thay đổi: voucher kiểu sàn TMĐT, trả góp, và bỏ chữ gợi ý cạnh ô nhập.

## 1. Voucher kiểu sàn thương mại điện tử

Khách không còn gõ một mã voucher dùng chung. Mỗi khách có **ví voucher** riêng:

- Khách lưu voucher vào ví ở trang **Kho voucher** (menu cửa hàng, hoặc nút "Săn voucher" trên banner trang chủ).
- Mỗi khách chỉ lưu mỗi voucher **một lần**. Dùng xong thì voucher chuyển sang "Đã dùng".
- Hủy đơn (khách hủy, cửa hàng hủy, hoặc đối tác trả sau từ chối) thì voucher **quay lại ví**.

| Loại voucher | Cách nhận | Điều kiện dùng |
| --- | --- | --- |
| **Người mới** (mẫu: `NGUOIMOI`, giảm 10%, tối đa 300.000 đ, đơn từ 1 triệu) | Tự vào ví khi khách **đăng ký tài khoản** | Chỉ **đơn đầu tiên**, tức khách chưa có đơn nào không bị hủy |
| **Sinh viên** (`SINHVIEN10`) | Khách bấm **Xác minh sinh viên** và nhập mã SV, tên trường, email trường (đuôi `.edu.vn` hoặc `.edu`), rồi lưu | Tài khoản đã xác minh. Một email hoặc một mã SV của cùng trường chỉ dùng cho một tài khoản |
| **Sự kiện** (mẫu: `CUOINAM`, 50 lượt) | Ai cũng lưu được trong thời gian chương trình, cho đến khi **hết lượt phát** | Như voucher thường: trong hạn, đạt đơn tối thiểu |

Phía khách:

- Ở bước **Thanh toán**, ô voucher là danh sách voucher trong ví còn dùng được cho giỏ hàng. App tự chọn voucher giảm nhiều nhất; khách có thể chọn "Không dùng voucher".
- **Bán tại quầy**: nhân viên tìm khách theo số điện thoại rồi chọn voucher trong ví của khách. Khách lẻ không dùng voucher.

Phía quản lý:

- Màn hình **Khuyến mãi**: form tạo có thêm **Loại voucher** và **Số lượt phát** (0 = không giới hạn).
- Bảng có thêm cột Đã phát / tối đa và Đã dùng.
- Quy trình Chờ duyệt → Chủ chuỗi duyệt giữ nguyên.

## 2. Trả góp

Có hai phương thức thanh toán mới; "Trả góp 0% qua thẻ tín dụng" chỉ còn ở dữ liệu đơn cũ.

### a) Trả góp tại cửa hàng (cửa hàng chịu rủi ro nên có xét duyệt)

- **CCCD 12 số.** Khách nhập lúc đăng ký (ô không bắt buộc), trong **Hồ sơ**, hoặc ngay ở bước thanh toán. Mỗi CCCD chỉ gắn với một tài khoản. Màn hình nhân viên chỉ hiện 4 số cuối.
- **Cách trả.** Trả trước **40%** bằng chuyển khoản QR. 60% còn lại chia **12 kỳ, mỗi kỳ 5%** giá trị đơn, không lãi; kỳ cuối điều chỉnh vài nghìn đồng cho khớp tổng.
- **Luật xét duyệt theo bậc** (trong `core/tra_gop.py`, chỉnh được ở đầu file):
  - **Bắt buộc**:
    - có CCCD;
    - tài khoản tạo từ **7 ngày**;
    - không còn **nợ cũ**, tức không có đơn trong Danh sách báo nợ và không có hợp đồng trả góp chưa tất toán;
    - đơn từ 1 triệu.
  - **Hạn mức** theo số đơn đã nhận hàng và đã thanh toán:

    | Bậc | Điều kiện | Hạn mức |
    | --- | --- | --- |
    | Khách mới | chưa có đơn thành công | chỉ đơn **dưới 2 triệu** |
    | Khách quen | có đơn nhưng dưới 3 đơn, hoặc đã trả dưới 20 triệu | đơn **dưới 10 triệu** |
    | Khách thân thiết | từ 3 đơn và đã trả từ 20 triệu | không giới hạn |

  - Khi chọn trả góp, màn hình thanh toán hiện ngay hạng tín dụng, số tiền trả trước và mỗi kỳ, và từng lý do nếu chưa đủ điều kiện.
- **Luồng xử lý:**
  1. Khách đặt hàng, app hiện QR **đúng số tiền trả trước**, nội dung `DHxxxxxx tra truoc`.
  2. Chủ chuỗi bấm **Xác nhận đã thanh toán** ở **Đơn online**. Đơn chuyển sang **Đang trả góp** và hệ thống lập lịch 12 kỳ, kỳ 1 hạn sau 30 ngày.
  3. Lúc này mới **gửi hàng** được. Trước đó app chặn.
  4. Mỗi tháng khách bấm **Thanh toán kỳ này (QR)** ở Đơn mua (nội dung `DHxxxxxx ky 01`...).
  5. Chủ chuỗi xác nhận ở màn hình mới **Trả góp**. Màn hình này tô đỏ hợp đồng quá hạn. Quản lý chi nhánh xem được, chỉ Chủ chuỗi xác nhận thu.
  6. Thu đủ 12 kỳ thì hợp đồng **Đã tất toán** và đơn chuyển sang PAID.
- Đơn **Đang trả góp** không nằm trong Danh sách báo nợ.

### b) Trả sau qua đối tác tài chính (MoMo Trả sau / Kredivo – mô phỏng)

- Đối tác tự thẩm định và chịu rủi ro, nên cửa hàng không áp luật xét duyệt.
- Sau khi đặt hàng, app mở **cổng đối tác mô phỏng**. Cổng ghi rõ "MÔI TRƯỜNG GIẢ LẬP – KHÔNG PHÁT SINH GIAO DỊCH THẬT" và chỉ có hai nút:
  - **Giả lập: duyệt thành công**: đơn Đã thanh toán, có mã giao dịch dạng `MOMO-yymmdd-xxxxxx`, cửa hàng gửi hàng được.
  - **Giả lập: từ chối**: đơn **tự hủy**, voucher và phiếu thu cũ được hoàn lại.
- Khách đóng cổng mà chưa chọn thì đơn ở trạng thái **Chờ đối tác duyệt**. Ở Đơn mua có nút **Hoàn tất với …** để mở lại cổng. Cửa hàng không gửi hàng được cho đến khi đối tác duyệt.

## 3. Bỏ chữ gợi ý cạnh ô nhập

Đã bỏ toàn bộ chữ xám gợi ý / ví dụ cạnh các ô nhập. Cụ thể:

- 25 chỗ trong các form, ví dụ "vd: iPhone 13 128GB", "dd/mm/yyyy", "ít nhất 6 ký tự". Form chung (`ui/widgets.py`) cũng không còn hiển thị kiểu chữ này.
- Các dòng xám cạnh ô nhập ở cửa hàng: "Tài khoản demo…", "Nếu bạn từng mua tại cửa hàng…", "Mã đang có: …", hướng dẫn lấy phiếu thu cũ.
- "Nhấp đúp để thêm vào giỏ" ở màn hình Bán hàng.

Một số chỗ được giữ hoặc chuyển:

- Chữ "0 = không giới hạn" được đưa vào chính tên ô.
- Giá đề xuất khi đăng bán máy cũ được chuyển lên dòng ghi chú của hộp thoại, vì đó là số liệu chứ không phải gợi ý.
- Các dòng giải thích chung của từng màn hình vẫn giữ.

## Nâng cấp dữ liệu (không xóa gì)

- **SQLite** (`DB_LOAI=sqlite`): app tự nâng cấp `data/cuahang.db` khi mở. Cụ thể:
  - thêm cột và bảng mới;
  - thêm voucher `NGUOIMOI` và `CUOINAM`;
  - gắn loại Sinh viên cho `SINHVIEN10`;
  - xác minh sinh viên và lưu `SINHVIEN10` vào ví cho khách demo 0900000001, để kịch bản demo 17.912.000 đ vẫn đúng.

  Nên **sao lưu** `data/cuahang.db` trước khi mở bản mới.
- **SQL Server**: app chỉ kiểm tra và sẽ báo lược đồ cũ. Chạy:

  ```
  python tools/xuat_sql_server.py sao-luu
  python tools/xuat_sql_server.py nang-cap
  ```

  Lệnh `nang-cap` thêm bảng `voucher_khach`, `sinh_vien`, `tra_gop`, `ky_tra_gop`, các cột mới, rồi thêm dữ liệu mặc định như trên, trong transaction. Chỉ mục duy nhất của cột CCCD không được tạo trên bảng `khach_hang` đã có sẵn, nhưng app vẫn tự kiểm tra trùng CCCD.

## Bảng và cột mới

| Bảng / cột | Ý nghĩa |
| --- | --- |
| `khach_hang.so_cccd` | CCCD (duy nhất) |
| `khuyen_mai.loai`, `khuyen_mai.so_luong` | Loại voucher; số lượt phát tối đa |
| `voucher_khach` | Ví voucher: khách nào lưu voucher nào, đã dùng cho đơn nào. UNIQUE(voucher, khách) |
| `sinh_vien` | Thông tin xác minh sinh viên của khách |
| `tra_gop` | Hợp đồng trả góp / trả sau: hình thức, đối tác, tổng tiền, trả trước, trạng thái, mã giao dịch |
| `ky_tra_gop` | Lịch từng kỳ: hạn trả, số tiền, đã trả chưa, ai xác nhận |

## Kiểm thử

Bộ kiểm thử tầng nghiệp vụ có 43 ca: 30 ca cũ và 13 ca mới (TC31–TC43). Kết quả:

- 43/43 đạt ở chế độ SQLite;
- 43/43 đạt ở chế độ giả lập T-SQL (kiểm tra nghiêm câu lệnh SQL Server).

Các ca cũ TC10 và TC11 được sửa cho voucher theo ví. TC12 kiểm tra thêm việc voucher quay lại ví khi hủy đơn.

**Chưa kiểm thử:**

- Chưa chạy trên SQL Server thật, gồm cả lệnh `nang-cap`.
- Chưa mở giao diện thật, vì máy kiểm thử không có Tk. Các màn hình mới chỉ được dựng thử bằng một bản tkinter giả để bắt lỗi code. Cần mở app trên máy Windows để xem bố cục.
