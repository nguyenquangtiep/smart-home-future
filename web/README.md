# Giao diện web Smart Home Future (`web/`)

> **Tóm tắt.** Giao diện React + TypeScript + Vite cho bản demo. Giao diện gọi đúng REST và WebSocket của backend, không tự tạo kết quả lệnh. Mô hình 3D dùng React Three Fiber và đọc vị trí, trạng thái từ `DeviceView` của backend. Đây là bản demo, không phải chứng nhận sản xuất và không điều khiển thiết bị vật lý.

## 1. Chạy cục bộ

Yêu cầu: Node.js 22 trở lên; backend chạy với PostgreSQL (`SMARTHOME_DATABASE_URL`).

```bash
cd web
npm install
npm run dev          # http://localhost:5173, /api được chuyển tiếp tới backend
```

Backend cần cho phép Origin của Vite để WebSocket hoạt động (cấu hình cục bộ):

```bash
SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173 \
SMARTHOME_DATABASE_URL=postgresql://... \
python -m smarthome.api.server --port 8000
```

Biến `SMARTHOME_API_URL` đổi địa chỉ backend của proxy (mặc định `http://127.0.0.1:8000`).

## 2. Kiểm tra

| Lệnh | Nội dung | Kết quả ngày 2026-12-08 |
|---|---|---|
| `npm run typecheck` | TypeScript chế độ nghiêm ngặt | Đạt |
| `npm test` | 16 ca đơn vị: cache luồng thời gian thực, theo dõi lệnh, phân tích lỗi | Đạt (16/16) |
| `npm run build` | Build sản phẩm; mô hình 3D tải lười | Đạt; bundle chính khoảng 257 kB, trang 3D khoảng 945 kB |

## 3. Đã kiểm trong trình duyệt thật

Kiểm trên Chromium điều khiển bằng Playwright, backend thật, PostgreSQL thật (cụm thử nghiệm cục bộ), thiết bị giả lập. Không có thiết bị thật nào được kết nối.

| Luồng | Bằng chứng | Trạng thái |
|---|---|---|
| Đăng nhập, sai mật khẩu | Hiện đúng thông báo của backend `Email hoặc mật khẩu sai.` | Đã kiểm |
| Đăng nhập thành công, luồng trực tiếp | Chỉ báo "Trực tiếp", snapshot đầy đủ 10 thiết bị | Đã kiểm |
| Thiết bị đổi trạng thái từ bên ngoài | Lệnh gửi bằng REST ngoài trình duyệt; thẻ đổi từ "Bật" sang "Tắt" không tải lại trang | Đã kiểm (cập nhật WebSocket) |
| Điều khiển bật đèn | POST có `x-csrf-token`, trả 202; lịch sử báo `succeeded`, xác minh `correlated` | Đã kiểm |
| Lệnh thiết bị công suất cao | Máy chủ giữ lệnh ở `awaiting_confirmation`; chủ nhà duyệt qua hộp thoại; kết quả `succeeded` do máy chủ báo | Đã kiểm |
| Đăng xuất | Giao diện về màn đăng nhập, không còn thông báo cũ; cookie cũ bị từ chối (401) sau khi đăng xuất | Đã kiểm |
| Đăng xuất không có CSRF | Trả 403 | Đã kiểm (curl) |
| Origin lạ | Trả 403 | Đã kiểm (curl) |
| Mô hình 3D | Canvas WebGL vẽ phòng khách, phòng ngủ, đồ đạc, điểm thiết bị | Đã kiểm bằng ảnh chụp |
| Bố cục điện thoại (390 px) | Thẻ thiết bị xếp dọc, đọc được | Đã kiểm bằng ảnh chụp |

**Chưa kiểm trong trình duyệt:** vai trò thành viên và khách (chỉ có tài khoản chủ nhà); trình bày trên bản build sản phẩm (cảnh báo React trong chế độ phát triển khi mở 3D chưa kiểm trên bản build); điều khiển khóa cửa và hộp thoại mở khóa (xem mục 5).

## 4. Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `src/api` | Lớp REST, kiểu dữ liệu khớp hợp đồng backend |
| `src/auth` | Phiên đăng nhập, đăng xuất, bị thu hồi |
| `src/realtime` | Cache luồng thời gian thực (cùng thuật toán với `src/smarthome/realtime/client.py`) |
| `src/home` | Nhà đang mở: REST, WebSocket, lịch sử lệnh, nhãn tiếng Việt |
| `src/components`, `src/pages` | Giao diện theo `VISUAL_DESIGN_STANDARD.md` |
| `src/twin` | Mô hình 3D |

## 5. Quy tắc và giới hạn

- **Không tự tạo kết quả.** Trạng thái lệnh lấy từ máy chủ. "Chưa xác minh" không được hiển thị là "thất bại".
- **Bảo mật.** Cookie `HttpOnly` do trình duyệt giữ; JavaScript không đọc được. Mọi thao tác ghi gửi `x-csrf-token` lấy từ phiên. Origin do trình duyệt đặt và backend kiểm tra.
- **Khóa cửa.** Có nút Khóa và Mở khóa. Mở khóa luôn hỏi xác nhận trong giao diện; chính sách phía máy chủ vẫn là nguồn quyết định. Thiết bị khóa ở đây là giả lập; chưa kiểm trong trình duyệt.
- **Dải giá trị.** `DeviceView` không gửi dải giá trị và tùy chọn chế độ. Giao diện dùng cùng giá trị với `src/smarthome/domain/capabilities.py`; máy chủ luôn kiểm tra lại.
- **Lịch sử lệnh** chỉ gồm lệnh của phiên và các cập nhật luồng hiện tại. Backend chưa có endpoint liệt kê lịch sử đầy đủ; đó là việc tiếp theo nếu cần.
- **Cảm biến** chỉ đọc. Thiết bị không có số liệu hiển thị "Chưa có số liệu".
