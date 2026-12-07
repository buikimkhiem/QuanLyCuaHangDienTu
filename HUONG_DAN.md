# Hệ thống quản lý chuỗi cửa hàng thiết bị điện tử tích hợp AI (Nhóm 6, môn Project)

Phần mềm này được xây dựng theo **Báo cáo phân tích và đặc tả yêu cầu (sơ bộ lần 1)** và **file thuyết trình verse 1** của nhóm, gồm:
- 6 vai trò người dùng
- 15 yêu cầu chức năng (FR-01 → FR-15)
- các quy tắc nghiệp vụ BR-01 → BR-08
- cơ sở dữ liệu theo ER/Class Diagram

## 1. Cài đặt và chạy

CSDL chính là **Microsoft SQL Server**. Hướng dẫn cài đặt đầy đủ (SQL Server, ODBC Driver 18, file `.env`, chuyển dữ liệu, xử lý lỗi) nằm trong **`CAI_DAT_SQL_SERVER.md`**. Tóm tắt:

1. Cài **SQL Server** (Express hoặc Developer), **SSMS** và **Microsoft ODBC Driver 18 for SQL Server**.
2. Giải nén zip, mở thư mục bằng VS Code, mở Terminal (Ctrl + `) và chạy:
   ```
   pip install -r requirements.txt
   ```
3. Kiểm tra file **`.env`**: `DB_SERVER` phải giống ô Server name khi đăng nhập SSMS. Mẫu đầy đủ ở `.env.example`.
4. Lần đầu, tạo database và chuyển dữ liệu:
   ```
   python tools/xuat_sql_server.py tao-csdl
   python tools/xuat_sql_server.py nhap-du-lieu
   ```
   - Lệnh thứ hai chép dữ liệu từ `data/cuahang.db`.
   - Thêm `--du-lieu-mau` nếu muốn dùng bộ dữ liệu mẫu (3 chi nhánh, 49 phiên bản laptop, khoảng 90 ngày đơn hàng, máy cũ, voucher...).
5. Chạy app: `python main.py`. Góc dưới bên trái màn hình đăng nhập ghi **"CSDL: SQL Server – …"**.

**Thư viện không bắt buộc:** Pillow (đã có trong requirements.txt). Có Pillow thì đổi ảnh sản phẩm nhận thêm JPG/WEBP và ảnh thu nhỏ mịn hơn.

**Máy không có SQL Server:** đặt `DB_LOAI=sqlite` trong `.env`. App chạy độc lập bằng `data/cuahang.db` như các bản trước. Chế độ này **không** đồng bộ với SQL Server.

## 2. Tài khoản demo (mật khẩu đều là `123456`)

| Tên đăng nhập | Vai trò | Chi nhánh |
|---|---|---|
| admin | Quản trị viên | Toàn chuỗi |
| chuchuoi | Chủ chuỗi | Toàn chuỗi |
| qlcn1 / qlcn2 | Quản lý chi nhánh | Quận 1 / Cầu Giấy |
| banhang1 / banhang2 / banhang3 | Nhân viên bán hàng | Quận 1 / Cầu Giấy / Hải Châu |
| kho1 | Nhân viên kho | Quận 1 |
| kythuat1 | Nhân viên kỹ thuật | Quận 1 |

**Khách hàng:** ở màn hình đăng nhập, bấm **"Vào cửa hàng online"**.
- Xem sản phẩm thì không cần đăng nhập.
- Muốn thêm vào giỏ và đặt hàng thì cần đăng nhập.
- Tài khoản khách demo: SĐT **0900000001**, mật khẩu **123456**. Khách mẫu khác cũng dùng mật khẩu 123456.
- Khách có thể tự đăng ký tài khoản mới. Nếu số điện thoại đã từng mua tại quầy, tài khoản giữ được lịch sử mua cũ.

## 2b. Cửa hàng online (kiểu sàn thương mại điện tử)

| Màn hình | Có gì |
|---|---|
| Trang chủ | **Chỉ bán laptop.** Banner ưu đãi; lọc theo **hãng** (Apple, Dell, HP, Lenovo, ASUS, Acer, MSI) và **nhu cầu** (văn phòng, học tập, gaming, đồ họa, lập trình, mỏng nhẹ); lọc mức giá; sắp xếp. Mỗi thẻ là một **dòng máy**: ảnh, giá "từ ..." (phiên bản rẻ nhất), giá gốc gạch ngang, nhãn **-x%**, số cấu hình và số màu, số sao, đã bán. |
| Tìm kiếm | Ô tìm kiếm trên thanh cam: tìm theo tên, mã, thông số, hãng |
| Chi tiết sản phẩm | **Chọn phiên bản cấu hình** (CPU / RAM / SSD / card đồ họa, mỗi ô hiện giá; ô hết hàng ghi "tạm hết") và **chọn màu** (màu không có ở cấu hình đang chọn sẽ bị làm mờ). Khi đổi lựa chọn thì giá, giá gốc, % giảm, mã SKU, ảnh theo màu, tồn kho từng chi nhánh và bảng thông số đổi theo. Có thêm: **trả góp không lãi** (trả trước 40%, mỗi tháng 5% trong 12 tháng), khung **"Thu cũ đổi mới – giảm thêm đến ..." → Định giá ngay**, **AI gợi ý laptop tương tự** (cùng nhu cầu, tầm giá ±30%), đánh giá của cả dòng máy (ghi rõ phiên bản người đánh giá đã mua). |
| Giỏ hàng | Tick chọn sản phẩm muốn mua; tăng/giảm số lượng; xóa; tổng tiền theo phần đã chọn |
| Thanh toán | Thông tin người nhận; **Giao tận nơi** (30.000 đ, miễn phí cho đơn từ 5 triệu) hoặc **Nhận tại cửa hàng** (báo chi nhánh nào đủ hàng); **chọn voucher trong ví** (tự chọn voucher giảm nhiều nhất); COD, chuyển khoản QR, **trả góp tại cửa hàng** hoặc **trả sau qua đối tác**; lời nhắn |
| Đơn mua | Các tab: Chờ xác nhận / Đang giao / Hoàn thành / Đã hủy. Có các nút: hủy đơn, **Thanh toán QR**, đã nhận được hàng, đánh giá sản phẩm, mua lại, xem tiến trình |

**Phía nhân viên → màn hình "Đơn online"** (dành cho nhân viên bán hàng, quản lý chi nhánh và chủ chuỗi). Luồng xử lý chi tiết ở mục 2c:
1. **Xác nhận đã gửi hàng:** chọn chi nhánh xuất hàng (hệ thống gợi ý chi nhánh đủ hàng, còn tồn nhiều nhất). Đơn chuyển sang SHIPPED và **trừ kho** ngay trong cùng một transaction. Chi nhánh không đủ hàng thì bị từ chối, kho không thay đổi.
2. **Khách đã nhận (bấm thay khách):** dùng khi khách lấy hàng tại quầy nhưng không bấm trên app.
3. **Hủy đơn:** chỉ hủy được đơn chưa gửi hàng.

Nhân viên chỉ thấy đơn của chi nhánh mình, cộng với các đơn giao tận nơi chưa có chi nhánh nhận. Chủ chuỗi thấy tất cả. Doanh thu online được tính vào báo cáo khi đơn ở trạng thái Hoàn thành; phí giao hàng không tính vào doanh thu. Báo cáo có thêm nhận xét AI về tỷ trọng doanh thu kênh online.

**Thêm laptop / phiên bản mới:** vào **Sản phẩm**, bấm **+ Thêm phiên bản**. Mỗi cấu hình × màu là một mã SKU, có tồn kho riêng. Các SKU nhập cùng **mã dòng máy** (ví dụ `DELL15`) sẽ hiện chung một trang trên cửa hàng để khách chọn. Nếu bỏ trống ô tên, hệ thống tự ghép thành "tên dòng + cấu hình + màu".

**Ảnh sản phẩm:** các laptop mẫu có sẵn ảnh minh họa theo từng màu, vẽ bằng `tools/tao_anh_mau.py`. Để dùng ảnh thật: đăng nhập `chuchuoi` hoặc `qlcn1`, vào **Sản phẩm**, chọn sản phẩm, bấm **Đổi ảnh...**. Ảnh được lưu vào `data/anh_san_pham/`.

## 2c. Thanh toán bằng mã QR

**Tài khoản nhận tiền:** mặc định là **MB Bank – 0819950904 – NGUYEN TRONG NGUYEN**, lấy từ mã "QR nhận tiền" của nhóm. Muốn đổi: đăng nhập `chuchuoi` (hoặc `admin`) → **Cài đặt thanh toán & QR**. Bấm **Xem thử mã QR** rồi quét bằng app ngân hàng: thấy đúng tên chủ tài khoản là cài đúng (không cần chuyển tiền).

Mã QR trong app là **VietQR động**: cùng tài khoản với mã QR tĩnh trong app MB, nhưng mỗi đơn có mã riêng, đã điền sẵn **số tiền** (gồm phí giao và bảo hiểm) và **nội dung `DHxxxxxx thanh toan`**. Nhờ mã đơn trong nội dung, Chủ chuỗi đối soát được khi xem lịch sử nhận tiền.

**Luồng thanh toán QR (order_status / payment_status)**

| Bước | Ai làm | Thao tác | Trạng thái |
|---|---|---|---|
| 1 | Khách | Chọn "Chuyển khoản qua mã QR (VietQR)" → Đặt hàng → app hiện mã QR của đơn. Khách có thể chuyển ngay, hoặc bấm "Thanh toán sau". | PENDING + UNPAID, **chưa trừ kho** |
| 2 | Nhân viên / Chủ chuỗi | **Đơn online** → chọn đơn → **📦 Xác nhận đã gửi hàng** | SHIPPED, **tự trừ kho + gắn serial trong cùng một transaction** |
| 3 | Khách | Đơn mua → **Đã nhận được hàng**. Nếu chưa trả tiền, app hỏi có muốn quét QR ngay không. | RECEIVED |
| 4 | Hệ thống | Đơn có RECEIVED **và** UNPAID **tự động** hiện trong **Danh sách báo nợ**. Danh sách là truy vấn theo điều kiện, không lưu riêng, nên không bao giờ lệch. | Báo nợ |
| 5 | Khách | Quét QR bất cứ lúc nào (lúc đặt hoặc sau khi nhận hàng), có thể bấm "Tôi đã chuyển khoản" | vẫn UNPAID (ghi "Chờ xác nhận chuyển khoản") |
| 6 | **Chủ chuỗi** | Kiểm tra tiền về tài khoản MB → tìm đơn ở **Đơn online** hoặc **Danh sách báo nợ** → **✔ Xác nhận đã thanh toán** | PAID, **tự rời Danh sách báo nợ** |

- Chỉ **Chủ chuỗi** bấm được "Xác nhận đã thanh toán", vì tiền về tài khoản của chủ. Quản lý chi nhánh xem được danh sách báo nợ của chi nhánh mình để gọi nhắc khách. Nhân viên bán hàng chỉ gửi hàng.
- **Danh sách báo nợ** có:
  - số ngày nợ (dòng đỏ = từ 7 ngày trở lên; dòng vàng = khách đã báo chuyển khoản);
  - tổng nợ phải thu;
  - nút **Mã QR thanh toán** (mở lại QR của đơn);
  - nút **Tin nhắn nhắc nợ** (tự copy tin nhắn mẫu có số tài khoản và nội dung chuyển khoản, để dán vào Zalo / SMS).
- Trang **Tổng quan** của Chủ chuỗi và Quản lý chi nhánh hiện số đơn báo nợ và tổng tiền nợ.
- Đơn **COD** tự chuyển PAID khi khách nhận hàng (shipper thu tiền mặt), nên không vào danh sách báo nợ.
- **Bán tại quầy** chọn "Chuyển khoản": hiện QR cho khách quét, thấy tiền về thì bấm **Đã nhận được tiền** mới tạo đơn.
- Dữ liệu mẫu có sẵn 3 đơn báo nợ để demo.

Lưu ý: app **không tự đọc được** giao dịch ngân hàng. Muốn tự động cần cổng thanh toán (payOS, SePay...) hoặc API ngân hàng, nên bước xác nhận tiền về do Chủ chuỗi làm.


## 2d. Máy cũ sau thu mua

**1. Nhập kho máy cũ (tự động)**
- Ở **Thu mua máy cũ**, sau khi giá đã duyệt, bấm chốt "Khách đồng ý bán" và chọn hình thức nhận tiền:
  - **Tiền mặt**: trả tiền cho khách ngay.
  - **Thu cũ đổi mới**: mã yêu cầu (DG…) thành **phiếu** trừ tiền khi khách mua laptop mới.
- Máy tự vào **Kho máy cũ** của chi nhánh, trạng thái **Chờ tân trang**, có **serial riêng** dạng `SC` + hãng + 8 ký tự (ví dụ `SCDL4K7P9QRT`). App hiện serial để dán tem.

**2. Tân trang & kiểm định** (Kỹ thuật viên, Quản lý chi nhánh)
- Màn hình **Kho máy cũ** → **Tân trang & kiểm định**: nhập tổng chi phí sửa, việc đã làm, tình trạng sau tân trang và phân loại:
  - **A**: như mới, gần như không trầy xước.
  - **B**: trầy xước nhẹ, hoạt động tốt.
  - **C**: trầy xước nhiều hoặc đã thay linh kiện.
- Trạng thái chuyển thành **Đã kiểm định**.

**3. Đăng bán** (Quản lý chi nhánh, Chủ chuỗi)
- Giá đề xuất = (giá thu mua + chi phí) × (1 + lợi nhuận), làm tròn lên 50.000 đ. Lợi nhuận: loại A 20%, B 15%, C 10%. Sửa giá được.
- Bảo hành mặc định **3 tháng**.
- Máy thành một sản phẩm danh mục **"Laptop cũ"**, tồn kho 1 tại chi nhánh đang giữ máy, hiện ở mục **Laptop cũ** trên cửa hàng (menu "Laptop cũ" hoặc nút "Laptop cũ (đã kiểm định)" ở trang chủ). Trang chi tiết hiện loại máy, tình trạng, việc đã tân trang và serial.
- Bán tại quầy hoặc online xong, máy tự chuyển **Đã bán** và rời cửa hàng. Hủy đơn thì máy quay lại **Đang bán**.
- Máy cũ không nhập / xuất kho ở màn hình Tồn kho được, vì mỗi máy đi theo serial riêng.

**4. Thanh lý** (Quản lý chi nhánh, Chủ chuỗi)
- Máy hỏng nặng: chọn **Bán xác** hoặc **Tháo linh kiện**, ghi số tiền thu về và lý do.
- Nếu máy đang đăng bán thì app tự gỡ khỏi cửa hàng.

**5. Thu cũ đổi mới**
- Khi mua **laptop mới**, nhập mã phiếu (DG…) vào ô **Thu cũ đổi mới**: ở màn hình **Bán hàng tại quầy**, hoặc trang **Thanh toán** của cửa hàng (trang này hiện sẵn các phiếu của khách).
- Khách được trừ 2 khoản:
  - **Giá máy cũ**: trừ vào số tiền khách phải trả. Doanh thu máy mới vẫn tính đủ, vì máy cũ là một hình thức trả tiền.
  - **Trợ giá** theo bảng trợ giá thu cũ đổi mới của máy mới: tính như một khoản giảm giá.
- Mỗi phiếu dùng một lần, đơn bị hủy thì phiếu dùng lại được.
- Trên cửa hàng online, phiếu phải đúng số điện thoại của khách.
- Mã QR chuyển khoản và Danh sách báo nợ đều tính theo số tiền còn phải trả sau khi trừ máy cũ.

**6. Lãi / lỗ từng máy**
- Tab **Lãi / lỗ từng máy** trong Kho máy cũ, cho từng máy: tiền thu về (giá bán thực tế hoặc tiền thanh lý) − (giá thu mua + chi phí tân trang).
- Kèm tổng lãi/lỗ, lãi theo loại A/B/C, số máy còn tồn và số vốn đang nằm trong kho máy cũ.

Dữ liệu mẫu có sẵn máy cũ ở đủ các bước và một phiếu thu cũ đổi mới `DG0011` của khách 0900000001.

## 2e. Bảo hiểm đơn hàng và số serial từng máy

**Bảo hiểm đơn hàng (0,5% giá trị đơn)**
- Có ô tick ở 2 chỗ: trang **Thanh toán** của cửa hàng online và màn hình **Bán hàng tại quầy**.
- Phí = 0,5% × (tiền hàng − voucher), làm tròn đến 1.000 đ. Ví dụ đơn 13.490.000 đ → phí 67.000 đ. Phí giao hàng không tính vào.
- Phí bảo hiểm cộng vào tổng thanh toán và số tiền trong mã VietQR. Giống phí giao hàng, phí này **không tính vào doanh thu bán hàng** trong báo cáo.
- Đơn có bảo hiểm hiện dòng "bảo hiểm …" ở Đơn mua, Đơn hàng, Đơn online.

**Số serial riêng cho từng máy**
- Mỗi chiếc laptop có một số serial riêng, dạng `SN` + mã hãng + 8 ký tự, ví dụ `SNDLAB23CD45` (DL = Dell, AP = Apple, HP, LN = Lenovo, AS = ASUS, AC = Acer, MS = MSI). Bỏ các ký tự dễ nhầm O / I / 0 / 1.
- Vòng đời một serial:
  - **Nhập kho**: cấp serial mới cho từng máy; app hiện danh sách serial để dán tem.
  - **Bán**: lấy máy nhập trước, bán trước. Bán tại quầy thì gắn serial ngay; đơn online thì gắn khi cửa hàng xác nhận / chuẩn bị đơn.
  - **Hủy đơn**: serial trở lại "Trong kho".
  - **Chuyển kho / Xuất kho / Kiểm kê**: serial đi theo máy và được ghi vào lịch sử giao dịch kho.
- Số máy "Trong kho" luôn bằng số tồn kho.
- Xem serial ở đâu:
  - Khách: **Đơn mua** (từng sản phẩm có dòng "Serial: …", và mục "Xem tiến trình").
  - Nhân viên: chi tiết **Đơn hàng** / **Đơn online**; tab **Tồn kho → Số serial từng máy** (chọn một sản phẩm).
- Tra cứu khi bảo hành, sửa chữa:
  - Nhân viên: nút **Tra cứu serial** ở màn hình Tồn kho và Bảo hành - Sửa chữa. Kết quả gồm máy gì, bán ngày nào, đơn nào, chi nhánh nào, khách mua là ai, và còn hay hết hạn bảo hành.
  - Yêu cầu bảo hành có ghi serial: phần chi tiết tự đối chiếu, và "Đánh giá sơ bộ" dựa vào serial trước, mã đơn sau. App cảnh báo nếu serial không có trong hệ thống, máy chưa bán, hoặc SĐT không khớp người mua.
  - Khách: **Tra cứu yêu cầu**, nhập serial (SN…) và số điện thoại đã mua. Phải khớp SĐT mới xem được, và kết quả không hiện tên người mua.

## 3. Bảng truy vết: yêu cầu → màn hình → mã nguồn

| Mã | Yêu cầu | Màn hình | File |
|---|---|---|---|
| FR-01 | Tài khoản và phân quyền | Tài khoản & phân quyền (có ma trận quyền) | `core/auth.py`, `ui/trang_quan_ly.py` |
| FR-02 | Quản lý sản phẩm (US-01) | Sản phẩm; Tra cứu sản phẩm (khách) | `core/services.py`, `ui/trang_kho.py` |
| FR-03 | Quản lý tồn kho (US-06) | Tồn kho: nhập, xuất, chuyển kho, kiểm kê, lịch sử | `ui/trang_kho.py` |
| FR-04 | Quản lý bán hàng | Bán hàng tại quầy, Đơn hàng (hủy đơn → hoàn kho) | `ui/trang_ban_hang.py` |
| FR-04 (mở rộng) | Thanh toán QR (VietQR) | Cài đặt thanh toán & QR; hộp thoại QR | `core/qr.py`, `core/thanh_toan.py`, `ui/trang_qr.py` |
| FR-04 (mở rộng) | Bán hàng online | Cửa hàng online (giỏ hàng, đặt hàng, đơn mua, đánh giá); Đơn online (nhân viên) | `core/shop.py`, `ui/cua_hang.py` |
| FR-04 (mở rộng) | Bảo hiểm đơn hàng 0,5% | Thanh toán (online), Bán hàng tại quầy | `core/services.py` → `tinh_phi_bao_hiem`, `core/shop.py` |
| FR-03 / FR-09 (mở rộng) | Số serial từng máy, tra cứu bảo hành | Tồn kho → Số serial; Tra cứu serial; Đơn mua; Tra cứu yêu cầu | `core/serial.py` |
| FR-04 (mở rộng) | Luồng PENDING → SHIPPED (trừ kho) → RECEIVED, PAID/UNPAID, Danh sách báo nợ | Đơn online; Danh sách báo nợ; Đơn mua (khách) | `core/shop.py` → `xac_nhan_gui_hang`, `core/thanh_toan.py` → `ds_bao_no`, `ui/trang_ban_hang.py` → `BaoNo` |
| FR-07 / FR-08 (mở rộng) | Máy cũ sau thu mua: nhập kho, tân trang & kiểm định A/B/C, đăng bán (mục Laptop cũ), thanh lý, thu cũ đổi mới, lãi/lỗ | Thu mua máy cũ (chốt); Kho máy cũ; cửa hàng → Laptop cũ; Bán hàng / Thanh toán (ô Thu cũ đổi mới) | `core/may_cu.py`, `ui/trang_may_cu.py` |
| FR-05 | Quản lý khách hàng | Khách hàng, lịch sử mua | `ui/trang_ban_hang.py` |
| FR-06 | Tư vấn sản phẩm bằng AI (US-02, UC-01) | Trợ lý AI; Tư vấn sản phẩm AI (khách) | `core/ai.py` → `TuVanAI` |
| FR-07 | Định giá thiết bị cũ (US-03, UC-02) | Định giá máy cũ (khách); Thu mua máy cũ | `core/ai.py` → `dinh_gia_thiet_bi` |
| FR-08 | Thẩm định và duyệt giá (US-04) | Thu mua máy cũ: kỹ thuật kiểm tra → quản lý duyệt | `core/services.py` |
| FR-09 | Bảo hành, sửa chữa (US-05, UC-03) | Bảo hành - Sửa chữa; Tra cứu yêu cầu (khách) | `ui/trang_dich_vu.py` |
| FR-10 | Hỗ trợ sự cố bằng AI | Trợ lý AI → Chẩn đoán sự cố; nút "AI hướng dẫn sơ bộ" | `core/ai.py` → `chan_doan_su_co` |
| FR-11 | Quản lý khuyến mãi (US-08) | Khuyến mãi: tạo → Chủ chuỗi duyệt → áp dụng khi bán | `ui/trang_quan_ly.py` |
| FR-12 | Quản lý phản hồi | Đánh giá dịch vụ (khách); Phản hồi khách hàng | `ui/trang_quan_ly.py` |
| FR-13 | Báo cáo kinh doanh (US-07) | Báo cáo & phân tích AI (lọc thời gian, chi nhánh, xuất CSV) | `core/services.py` |
| FR-14 | Phân tích kinh doanh bằng AI | Khung "Nhận xét của AI", tách riêng khỏi số liệu | `core/ai.py` → `phan_tich_kinh_doanh` |
| FR-15 | Nhật ký hoạt động | Nhật ký hoạt động | `core/db.py` → `ghi_nhat_ky` |

### Quy tắc nghiệp vụ và yêu cầu phi chức năng đã cài đặt

| Mã | Nội dung | Cách thực hiện trong phần mềm |
|---|---|---|
| BR-01 | Giá AI chỉ để tham khảo | Mọi kết quả định giá đều ghi rõ "không phải giá thu mua cuối cùng" |
| BR-02 | Chỉ người có thẩm quyền mới duyệt giá | Chỉ Quản lý chi nhánh và Chủ chuỗi duyệt được; kỹ thuật viên không thể tự duyệt |
| BR-03 | AI chỉ gợi ý sản phẩm có thật | Chatbot lấy sản phẩm, giá và tồn kho trực tiếp từ CSDL |
| BR-08 | AI không khẳng định khi thiếu căn cứ | Máy quá cũ, lỗi nặng, không thuộc danh mục hoặc mô tả không rõ → báo "chưa đủ căn cứ" và chuyển nhân viên |
| AC-04.3 / AC-04.4 | Ghi lý do và lưu người duyệt | Bắt buộc ghi lý do khi từ chối hoặc đổi giá; lưu người duyệt và thời gian |
| AC-04.5 | Chỉ báo giá chính thức sau khi duyệt | Khách chỉ thấy giá chính thức khi đã được duyệt |
| AC-06.3 | Tồn kho không được âm | Xuất kho, chuyển kho hoặc bán quá số tồn đều bị từ chối |
| AC-06.4 | Lưu thông tin điều chỉnh tồn kho | Xuất, chuyển và kiểm kê bắt buộc nhập lý do; lưu người thực hiện và thời gian |
| AC-07.4 | Không hiển thị dữ liệu vượt quyền | Nhân viên và quản lý chi nhánh chỉ xem, thao tác dữ liệu chi nhánh mình |
| AC-08.4 | Voucher không hợp lệ thì không áp dụng | Voucher hết hạn, chưa duyệt hoặc chưa đạt đơn tối thiểu đều bị từ chối |
| NFR-03 | Phân quyền | Menu hiện theo vai trò, và mỗi thao tác được kiểm tra quyền lại ở tầng nghiệp vụ |
| NFR-04 | Bảo vệ mật khẩu | Mật khẩu băm PBKDF2-SHA256 có muối |
| NFR-06 | Giao dịch toàn vẹn | Đơn hàng và giao dịch kho chạy trong một transaction: lỗi giữa chừng thì không ghi gì |
| NFR-10 | Khả năng kiểm toán | Nhật ký lưu ai làm, làm gì, lúc nào và với đối tượng nào |

## 4. Các chức năng AI hoạt động thế nào

Mặc định mọi chức năng AI chạy offline, không cần Internet hay API key.

| Chức năng | Cách hoạt động |
|---|---|
| Chatbot tư vấn | Chỉ tư vấn laptop; hỏi về sản phẩm khác thì báo cửa hàng không kinh doanh. Hiểu yêu cầu RAM (ví dụ "16GB RAM"), nhu cầu (gaming, văn phòng...), ngân sách ("tầm 15 triệu", "20-30tr") và hãng. Hỏi lại khi thiếu thông tin. Chấm điểm sản phẩm trong CSDL và nêu lý do gợi ý. Hiểu thêm các lệnh "rẻ hơn", "mạnh hơn", "làm lại", "gặp nhân viên". |
| Định giá máy cũ | Lấy giá mua mới, tính khấu hao theo tuổi máy, rồi nhân với các hệ số thương hiệu, màn hình, ngoại hình, pin, tình trạng hoạt động và phụ kiện. Kết quả là một khoảng giá kèm giải thích từng yếu tố. |
| Chẩn đoán sự cố | Kho kiến thức gồm 11 nhóm lỗi thường gặp. Đưa ra cảnh báo an toàn, các bước tự kiểm tra, nguyên nhân có thể và chi phí tham khảo. |
| Gợi ý laptop tương tự / mua kèm | Tìm dòng laptop khác cùng nhu cầu sử dụng và tầm giá gần (±30%) để khách so sánh. Luật kết hợp từ lịch sử đơn hàng vẫn được dùng khi có dữ liệu mua kèm. |
| Cảnh báo sắp hết hàng | Lấy tốc độ bán trung bình 30 ngày để tính số ngày còn bán được và lượng nên nhập. |
| Dự báo doanh thu | Hồi quy tuyến tính kết hợp hệ số theo thứ trong tuần. |
| Phân tích kinh doanh | Sinh nhận xét từ số liệu báo cáo, mỗi nhận xét đều dẫn số liệu làm căn cứ. |

**Tùy chọn:** để chatbot diễn đạt tự nhiên hơn bằng Gemini, làm như sau:
```
pip install google-genai
$env:GEMINI_API_KEY="key_cua_ban"
python main.py
```
Danh sách sản phẩm vẫn do hệ thống chọn từ CSDL. Nếu Gemini lỗi, chatbot tự quay về cách trả lời offline (đúng luồng ngoại lệ của UC-01).

## 5. Gợi ý kịch bản demo (khoảng 5 phút)

0. **Cửa hàng online + thanh toán QR:**
   - Khách đăng nhập 0900000001, bấm vào **MacBook Air 13 inch M3**, đổi phiên bản (16GB/512GB → 24GB/512GB) và màu để thấy giá, ảnh, tồn kho thay đổi; xem phần AI gợi ý laptop tương tự.
   - Thêm vào giỏ, Thanh toán với voucher `SINHVIEN10` (đã có sẵn trong ví voucher của khách demo), chọn **Chuyển khoản qua mã QR**: mã QR MB hiện ra với đúng số tiền và nội dung mã đơn. Bấm "Thanh toán sau".
   - `banhang1` → **Đơn online** → **Xác nhận đã gửi hàng**: đơn thành SHIPPED, kho giảm.
   - Khách vào **Đơn mua** → "Đã nhận được hàng".
   - `chuchuoi` → **Danh sách báo nợ**: đơn vừa rồi đã nằm trong danh sách. Bấm **Xác nhận đã thanh toán** → đơn biến mất khỏi danh sách.
1. **Khách hàng → Tư vấn AI:** gõ "laptop", rồi "sinh viên IT tầm 20 triệu". Chatbot hỏi lại khi thiếu thông tin, sau đó gợi ý sản phẩm kèm lý do và tồn kho.
2. **Khách hàng → Định giá máy cũ:** nhập thông tin một chiếc iPhone, bấm ước tính để nhận khoảng giá, rồi đặt lịch và nhận mã DGxxxx.
3. **kythuat1 → Thu mua máy cũ:** chọn mã vừa tạo, bấm "Ghi nhận kết quả kiểm tra". Tài khoản kỹ thuật viên không có nút duyệt giá (BR-02).
4. **qlcn1 → Duyệt giá chính thức.** Quay lại cổng khách hàng, mục **Tra cứu yêu cầu**: lúc này mới thấy giá chính thức.
5. **banhang1 → Bán hàng:** thêm laptop vào giỏ để thấy AI gợi ý máy tương tự, tìm khách 0900000001 rồi chọn voucher trong ví của khách, tick **Bảo hiểm đơn hàng**, rồi thanh toán: app hiện số serial của từng máy vừa bán. Copy một serial, vào **Bảo hành - Sửa chữa → Tra cứu serial** để thấy máy còn hạn bảo hành đến ngày nào.
6. **Máy cũ sau thu mua:**
   - `kythuat1` → **Kho máy cũ** → chọn máy "Chờ tân trang" → **Tân trang & kiểm định**: nhập chi phí sửa, chọn loại A/B/C. App tính giá bán đề xuất.
   - `qlcn1` → **Đăng bán**. Vào cửa hàng → **Laptop cũ**: máy hiện ra với nhãn "Máy cũ – loại …".
   - Khách 0900000001 mua laptop mới, ô **Thu cũ đổi mới** nhập phiếu `DG0011` (đã có sẵn): giá máy cũ trừ thẳng vào tiền và được trợ giá thêm.
   - Tab **Lãi / lỗ từng máy**: xem lãi của máy đã bán và lỗ của máy thanh lý.
7. **chuchuoi → Báo cáo & phân tích AI:** xem biểu đồ, dự báo và nhận xét AI. Sau đó mở **Nhật ký** để thấy toàn bộ thao tác vừa làm.

## 6. Cấu trúc thư mục

```
main.py                 Chạy chương trình
core/db.py              CSDL: bảng, dữ liệu mẫu, ghi nhật ký
core/auth.py            Đăng nhập, băm mật khẩu, phân quyền theo vai trò
core/services.py        Nghiệp vụ: sản phẩm, kho, bán hàng, định giá, bảo hành, khuyến mãi, báo cáo
core/ai.py              Các chức năng AI
ui/app.py               Màn hình đăng nhập, menu theo vai trò, cổng khách hàng
ui/widgets.py           Thành phần giao diện dùng chung
ui/cua_hang.py          Cửa hàng online cho khách (trang chủ, chi tiết, giỏ hàng, thanh toán, đơn mua)
core/serial.py          Số serial từng máy: cấp khi nhập kho, gắn khi bán, hoàn khi hủy, tra cứu bảo hành
core/shop.py            Nghiệp vụ bán online: tài khoản khách, giỏ hàng, đặt hàng, xử lý đơn, đánh giá
ui/anh.py               Hiển thị và lưu ảnh sản phẩm
core/qr.py              Tạo mã QR bằng Python thuần + nội dung chuẩn VietQR
core/thanh_toan.py      Cài đặt tài khoản nhận tiền, trạng thái thanh toán chuyển khoản
core/may_cu.py          Máy cũ sau thu mua: kho máy cũ, tân trang, đăng bán, thanh lý, thu cũ đổi mới, lãi/lỗ
core/csdl.py            Kết nối SQL Server (pyodbc, đọc .env), transaction, đổi cú pháp SQL, thông báo lỗi dễ hiểu
core/chuyen_sqlserver.py  Lược đồ SQL Server cố định, nhập dữ liệu / nâng cấp lược đồ trong transaction
core/dong_bo.py         Bản sao dự phòng SQLite: kéo về từ SQL Server, đẩy thay đổi offline lên, phát hiện xung đột
tools/xuat_sql_server.py  Công cụ: kiem-tra, tao-csdl, nhap-du-lieu, nang-cap, sao-luu, xuat-file
ui/trang_may_cu.py      Màn hình Kho máy cũ (kèm tab lãi / lỗ từng máy)
ui/trang_qr.py          Màn hình Cài đặt thanh toán & QR, hộp thoại QR
assets/san_pham/        Ảnh minh họa sản phẩm mẫu
tools/tao_anh_mau.py    Script vẽ lại ảnh minh họa (cần Pillow)
ui/trang_*.py           Các màn hình
data/cuahang.db         File SQLite cũ (nguồn để chuyển sang SQL Server; dùng khi DB_LOAI=sqlite)
data/du_phong_sqlserver.db  Bản sao dự phòng của SQL Server (tự tạo / làm mới)
data/sao_luu/           Các bản sao lưu tự động trước khi chuyển dữ liệu / đồng bộ
.env, .env.example      Cấu hình kết nối CSDL
```

**Chưa làm:** nhóm chức năng giám sát camera và điều khiển từ xa (slide 4.1 và 4.4), vì cần thiết bị thật. Số liệu mẫu là giả lập để demo, không phải kết quả khảo sát thực tế.

## 7. Khi gặp lỗi

Mọi lỗi bất ngờ đều được ghi vào file `data/loi.log`, kèm thời gian và chi tiết. Nếu app báo lỗi, bạn gửi file này (hoặc dòng lỗi cuối cùng trong file) để tìm nguyên nhân nhanh hơn.

## 8. Cơ sở dữ liệu SQL Server

Xem **`CAI_DAT_SQL_SERVER.md`**, gồm:
- cấu hình `.env`;
- công cụ `tools/xuat_sql_server.py` (kiem-tra, tao-csdl, nhap-du-lieu, nang-cap, sao-luu, xuat-file);
- chế độ dự phòng SQLite có đồng bộ;
- bảng đổi kiểu dữ liệu và xử lý lỗi.

Báo cáo chuyển đổi và kết quả kiểm thử: **`BAO_CAO_CHUYEN_DOI_SQL_SERVER.md`**.

**Truy vấn thử trong SSMS:** viết `N'...'` cho chuỗi tiếng Việt, ví dụ `WHERE trang_thai = N'Hoàn thành'`.

## Cập nhật phiên bản lược đồ 8: ví voucher, trả góp, bỏ chữ gợi ý cạnh ô nhập

Chi tiết xem file `CAP_NHAT_V8.md`.
