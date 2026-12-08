# Bản demo công khai trên Render (miễn phí)

> **Tóm tắt.** Một dịch vụ web miễn phí của Render phục vụ cả giao diện React và API FastAPI trên cùng một địa chỉ HTTPS. Một cơ sở dữ liệu PostgreSQL miễn phí chỉ truy cập được qua mạng nội bộ của Render. Dữ liệu là **thiết bị giả lập**; không có thiết bị trong nhà thật nào được kết nối. Đây là bản trình diễn, không phải hệ thống sản xuất và không có chứng nhận vận hành.

## 1. Kiến trúc

```mermaid
flowchart LR
  B["Trình duyệt"] -->|HTTPS, một địa chỉ| R["Render: web service miễn phí<br/>FastAPI + giao diện tĩnh"]
  R -->|mạng nội bộ Render| D[("PostgreSQL miễn phí<br/>không có địa chỉ công khai")]
```

| Thành phần | Cấu hình | Ghi chú |
|---|---|---|
| Web service | `render.yaml`, `deploy/render/Dockerfile`, gói `free`, 512 MB RAM, 0,1 CPU | Dừng sau khoảng 15 phút không có truy cập; lần mở đầu tiên chậm khoảng một phút |
| PostgreSQL | gói `free`, tên `smart-home-future-db` | Hết hạn sau 30 ngày theo chính sách của Render; cần tạo lại và seed lại |
| Môi trường | `SMARTHOME_ENVIRONMENT=staging` | Giữ nguyên các cổng: PostgreSQL bắt buộc, danh sách Origin, cookie an toàn, không có dev identity |
| Seed demo | `SMARTHOME_DEMO_SEED_ENABLED=true` | Chỉ tạo nhà giả lập; từ chối nếu không phải `staging`, thiếu cờ, hoặc mật khẩu dưới 16 ký tự |

## 2. Tài khoản demo

Mật khẩu được Render tạo khi triển khai (`generateValue`). Không có mật khẩu nào trong repository.

| Vai trò | Email | Mật khẩu |
|---|---|---|
| Chủ nhà | `user-owner@demo.invalid` | `SMARTHOME_DEMO_OWNER_PASSWORD` trong tab Environment của dịch vụ |
| Thành viên | `user-member@demo.invalid` | `SMARTHOME_DEMO_MEMBER_PASSWORD` |
| Khách | `user-guest@demo.invalid` | `SMARTHOME_DEMO_GUEST_PASSWORD` |

Miền `.invalid` là miền dành riêng; không phải hộp thư thật.

## 3. Triển khai

1. Trên Render: **New → Blueprint**, chọn repository `nguyenquangtiep/smart-home-future` và nhánh `deploy/render-demo`. Render đọc `render.yaml`.
2. Xác nhận tên dịch vụ là `smart-home-future-demo`. Địa chỉ dự kiến là `https://smart-home-future-demo.onrender.com`. Nếu Render đặt tên khác, sửa `SMARTHOME_ALLOWED_ORIGINS` cho khớp địa chỉ thực.
3. Chờ build (Node 22 build giao diện, sau đó image Python). Container chạy `deploy/render/start.sh`: `upgrade` → `seed-public-demo` → máy chủ trên `$PORT`.
4. Kiểm `GET /health` trả 200. Đăng nhập bằng tài khoản ở mục 2.

## 4. Kiểm tra đã thực hiện cục bộ (trước khi lên Render)

| Kiểm tra | Kết quả |
|---|---|
| Seed từ chối khi không bật cờ, mật khẩu ngắn, hoặc môi trường `production` | Đạt, mã thoát 2 |
| Seed trong `staging` tạo nhà và đặt mật khẩu; chạy lại vẫn `exists` | Đạt |
| `/` trả giao diện; `/health` trả 200 | Đạt |
| `/api/...` không tồn tại trả 404, không trả trang HTML | Đạt |
| Đăng nhập chủ nhà bằng mật khẩu sinh ngẫu nhiên | Đạt, 200 |
| Bộ nhớ tiến trình backend khi chạy (Windows, không phải Render) | khoảng 210 MB |

Chưa kiểm được trên Docker vì máy không có daemon Docker. Build Docker chỉ kiểm được khi Render build.

## 5. Giới hạn đã biết

- **WebSocket sau proxy.** Phía sau proxy TLS của Render, Uvicorn thấy kết nối là `ws` thay vì `wss`, và kiểm tra transport sẽ từ chối luồng thời gian thực. Cách sửa là khai báo địa chỉ proxy trong `SMARTHOME_TRUSTED_PROXY_IPS` sau khi xem địa chỉ thực trong log. Không dùng `*`, vì khi đó bất kỳ máy khách nào cũng có thể giả mạo IP. Mục này cần xác nhận sau lần triển khai đầu.
- **Cơ sở dữ liệu miễn phí** hết hạn sau 30 ngày. Dữ liệu demo có thể seed lại.
- **Tài nguyên.** 512 MB RAM và 0,1 CPU: một worker, không có tác vụ nền nặng. Lần khởi động đầu có thể chậm.
- **Chưa kiểm:** trình duyệt trên địa chỉ công khai thực tế (xem trạng thái ở báo cáo).
