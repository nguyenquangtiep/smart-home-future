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

Đăng nhập bằng email dưới đây. Mật khẩu do Render tạo khi triển khai (`generateValue`), đọc trong tab **Environment** của dịch vụ; không có mật khẩu nào trong repository hay tài liệu này.

| Vai trò | Email đăng nhập | Biến mật khẩu trên Render |
|---|---|---|
| Chủ nhà (owner) | `user-owner@demo.invalid` | `SMARTHOME_DEMO_OWNER_PASSWORD` |
| Thành viên (member) | `user-member@demo.invalid` | `SMARTHOME_DEMO_MEMBER_PASSWORD` |
| Khách (guest) | `user-guest@demo.invalid` | `SMARTHOME_DEMO_GUEST_PASSWORD` |

Miền `.invalid` là miền dành riêng; các địa chỉ này không phải hộp thư thật.

### Đăng nhập nhanh (tùy chọn, chưa bật trên Render)

Đăng nhập nhanh cho phép chọn một trong ba tài khoản trên bằng một nút, không gõ mật khẩu. Mật khẩu vẫn nằm trên máy chủ: API đọc các biến trên và kiểm tra như đăng nhập thường.

| Biến | Giá trị | Ghi chú |
|---|---|---|
| `SMARTHOME_DEMO_LOGIN_ENABLED` | `true` để bật, mặc định `false` | Chỉ chấp nhận khi môi trường là `staging`, `local` hoặc `test`; `production` bị từ chối khi khởi động |

Khi bật: `GET /api/v1/auth/demo-options` trả tên vai trò đang sẵn sàng; `POST /api/v1/auth/demo-login` đăng nhập tài khoản đã chọn. Bộ giới hạn theo địa chỉ IP mặc định 20 lần mỗi 15 phút (`SMARTHOME_DEMO_LOGIN_MAX_PER_IP`, `SMARTHOME_DEMO_LOGIN_WINDOW_S`). Giới hạn này lưu trong bộ nhớ của tiến trình, đúng cho một instance; nhiều instance cần bộ giới hạn dùng chung.

Quy tắc an toàn: chỉ ba tài khoản `user-*@demo.invalid` và chỉ nhà giả lập được dùng; tài khoản demo có quyền ở nhà khác bị từ chối (`DEMO_ACCOUNT_SCOPE`); phiên cũ bị thu hồi khi đổi vai trò, kèm kết nối WebSocket của phiên đó. Đổi vai trò khi đang đăng nhập phải gửi mã CSRF và Origin hợp lệ.

Trạng thái: đã có test đơn vị và test tích hợp (cần PostgreSQL); xem [UI_V3_ACCEPTANCE](../08_quality_assurance/UI_V3_ACCEPTANCE.md). Chưa bật trên Render; việc bật cần xác nhận của chủ sản phẩm vì nó thay đổi bề mặt đăng nhập của bản demo công khai.

## 3. Triển khai

1. Trên Render: **New → Blueprint**, chọn repository `nguyenquangtiep/smart-home-future` và nhánh `deploy/render-demo`. Render đọc `render.yaml`.
2. Cả web service và PostgreSQL đều dùng gói **Free**. PostgreSQL có `ipAllowList: []`, nên không có địa chỉ IP bên ngoài nào kết nối được.
3. Địa chỉ HTTPS của dịch vụ không được ghi cứng. `deploy/render/start.sh` lấy `RENDER_EXTERNAL_URL` do Render cung cấp và dùng làm `SMARTHOME_ALLOWED_ORIGINS`. Nếu giá trị này không bắt đầu bằng `https://`, container dừng với mã 2 và không phục vụ.
4. Chuỗi khởi động trong `start.sh`: kiểm Origin → `upgrade` (migration) → `seed-public-demo` (chỉ khi `SMARTHOME_DEMO_SEED_ENABLED=true`) → máy chủ trên `$PORT`. Mọi lỗi làm container dừng, nên lỗi seed hiện ra trong log triển khai.
5. Kiểm `GET /health` trả 200, mở địa chỉ `https://<tên>.onrender.com`, đăng nhập bằng tài khoản ở mục 2.

## 3a. Triển khai lần hai (zero-downtime)

Render khởi động bản mới trước khi dừng bản cũ, nên hai tiến trình có thể chạy cùng lúc trên một cơ sở dữ liệu. Chỉ một tiến trình được giữ khóa độc quyền (instance lock) để chạy lệnh, phục hồi và seed.

| Trạng thái | `/health` | API khác | Khi nào |
|---|---|---|---|
| `standby` (200) | Đang chờ khóa | 503 `STARTING` | Bản mới khởi động, bản cũ còn giữ khóa |
| `ok` (200) | Đang phục vụ | Bình thường | Đã giữ khóa, hoàn tất khởi động |
| `failed` (503) | Khởi động lỗi | Không phục vụ | Lỗi khởi động, log ghi tên loại lỗi |

- Cờ `SMARTHOME_STANDBY_ON_LOCK=true` (đã đặt trong `render.yaml`) bật chế độ chờ. Khi tắt, tiến trình thứ hai dừng ngay với `InstanceLockError`, như trước.
- Migration và seed demo chỉ chạy sau khi tiến trình giữ khóa (seed) hoặc ngay trước khi mở kho lệnh trên cơ sở dữ liệu mới (migration, không thay đổi schema đã cập nhật).
- Đã kiểm trên PostgreSQL thử nghiệm: bản A tạo cơ sở dữ liệu mới, migrate và seed; bản B khởi động khi A đang chạy ở trạng thái `standby` và từ chối API; khi A dừng, B lấy khóa trong vài giây, báo `ok`, đăng nhập chủ nhà 200 và thấy 10 thiết bị, seed báo `exists` (không tạo lại dữ liệu).

## 4. Kiểm tra đã thực hiện cục bộ (trước khi lên Render)

| Kiểm tra | Kết quả |
|---|---|
| Seed từ chối khi không bật cờ, mật khẩu ngắn, hoặc môi trường `production` | Đạt, mã thoát 2 |
| Seed trong `staging` tạo nhà và đặt mật khẩu; chạy lại vẫn `exists` | Đạt |
| `/` trả giao diện; `/health` trả 200 | Đạt |
| `/api/...` không tồn tại trả 404, không trả trang HTML | Đạt |
| Đăng nhập chủ nhà bằng mật khẩu sinh ngẫu nhiên | Đạt, 200 |
| `start.sh` từ chối khi thiếu origin hoặc origin là `http://` | Đạt, mã thoát 2 |
| `start.sh` đầy đủ: migration, seed, health 200, giao diện 200, đăng nhập 200, Origin lạ bị 403 | Đạt |
| Bộ nhớ tiến trình backend khi chạy (Windows, không phải Render) | khoảng 210 MB |

Chưa kiểm được trên Docker vì máy không có daemon Docker. Build Docker chỉ kiểm được khi Render build.

## 5. Giới hạn đã biết

- **WebSocket sau proxy.** Phía sau proxy TLS của Render, Uvicorn thấy kết nối là `ws` thay vì `wss`, và kiểm tra transport sẽ từ chối luồng thời gian thực. Cách sửa là khai báo địa chỉ proxy trong `SMARTHOME_TRUSTED_PROXY_IPS` sau khi xem địa chỉ thực trong log. Không dùng `*`, vì khi đó bất kỳ máy khách nào cũng có thể giả mạo IP. Mục này cần xác nhận sau lần triển khai đầu.
- **Cơ sở dữ liệu miễn phí** hết hạn sau 30 ngày. Dữ liệu demo có thể seed lại.
- **Tài nguyên.** 512 MB RAM và 0,1 CPU: một worker, không có tác vụ nền nặng. Lần khởi động đầu có thể chậm.
- **Chưa kiểm:** trình duyệt trên địa chỉ công khai thực tế (xem trạng thái ở báo cáo).

## 6. Bật AI thật (V5.0.2, chưa thực hiện)

AI thật trên bản demo vẫn **tắt** (`SMARTHOME_LLM_PROVIDER=none`). Từ V5.0.2, mọi lần gọi nhà cung cấp phải được giữ chỗ trong sổ hạn mức PostgreSQL (migration 0007). Khi chủ dự án quyết định bật, làm theo [Quyền truy cập và hạn mức AI, mục 7](../06_ai_engineering/AI_ACCESS_AND_QUOTA.md#7-cấu-hình-render-an-toàn-khi-được-duyệt-bật-ai), tóm tắt:

1. Đặt `SMARTHOME_AI_QUOTA_KEY` (secret, tối thiểu 32 ký tự). Thiếu khóa thì ứng dụng không khởi động khi AI bật.
2. Khai báo `SMARTHOME_TRUSTED_PROXY_IPS`. Nếu thiếu, mọi khách dùng chung một giới hạn mạng: cả bản demo chỉ có 10 lượt mỗi ngày.
3. Cuối cùng mới đặt nhà cung cấp, mô hình và khóa API (secret), và kiểm tra cả nhóm biến môi trường liên kết.

Công tắc tắt khẩn cấp: muốn chặn ngay thì thu hồi khóa API Gemini trong Google AI Studio. Đặt lại `SMARTHOME_LLM_PROVIDER=none` chỉ có hiệu lực khi bản triển khai mới đã tiếp quản; trong lúc chờ, bản cũ vẫn chạy với cấu hình cũ. Muốn tắt AI riêng cho phiên dùng thử phải đặt cả `SMARTHOME_AI_QUOTA_DEMO_DAILY=0` và `SMARTHOME_AI_QUOTA_DEMO_VISITOR_DAILY=0` ([chi tiết](../06_ai_engineering/AI_ACCESS_AND_QUOTA.md#71-công-tắc-tắt-khẩn-cấp)). Không hạ cấp riêng ứng dụng khi CSDL đã ở lược đồ 7.
