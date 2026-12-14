# Phase 7A: rà soát cấu hình triển khai và bảo mật của bản demo

**Ngày:** 2026-12-14
**Phạm vi:** cấu hình triển khai (`render.yaml`, `deploy/render/`, Dockerfile), kiểm tra đọc-chỉ của bản demo công khai, và kiểm tra container cục bộ.
**Ngoài phạm vi:** kiểm thử xâm nhập, thay đổi cấu hình Render, nâng gói, tạo lại cơ sở dữ liệu, đăng nhập vào bản demo công khai (tránh ghi trạng thái).
**Kết luận:** Cấu hình có các cổng an toàn đúng. Kiểm tra container đạt. Bản demo công khai đang hoạt động. Có **một lỗ hổng cấu hình cần xử lý** (thiếu tiêu đề bảo mật HTTP) và **một rủi ro vận hành có hạn** (cơ sở dữ liệu hết hạn 2027-01-07). Cả hai đều chưa được sửa trong phiên này.

---

## 1. Tóm tắt điều hành

```mermaid
flowchart LR
  subgraph Đã_kiểm["Đã kiểm trong phiên 2026-12-14"]
    A["Container production cục bộ<br/>28 kiểm tra đạt"]
    B["Build image Render cục bộ"]
    C["Lệnh từ chối khởi động khi thiếu origin"]
    D["GET đọc-chỉ trên bản demo công khai"]
  end
  subgraph Chưa_kiểm["Chưa kiểm được"]
    E["Cấu hình Render thực tế<br/>(không có truy cập CLI hoặc API)"]
    F["Đăng nhập và cookie trên bản công khai"]
    G["Kiểm tra mạng CSDL từ bên ngoài"]
  end
  D --> H{"Thiếu tiêu đề bảo mật"}
  H --> I["Đề xuất sửa nhỏ<br/>(mục 5)"]
```

| Hạng mục | Kết quả | Đánh giá |
|---|---|---|
| Container production (smoke cục bộ, `scripts/docker_smoke.sh`) | 28 kiểm tra đạt | **Đạt** |
| Dọn dẹp khi lỗi (`docker_smoke_cleanup_check.sh`) | Đạt, không còn container, mạng, volume | **Đạt** |
| Lint Dockerfile (hadolint, ngưỡng lỗi) | Thoát 0; còn 1 cảnh báo DL3025 và 1 thông tin DL3066 | **Đạt** (cảnh báo được ghi nhận) |
| Build image Render (`deploy/render/Dockerfile`) | Thành công | **Đạt** |
| Từ chối khởi động khi thiếu origin HTTPS | Thoát 2, thông báo rõ | **Đạt** |
| Lỗi "no such file" của `start.sh` trên Windows | Do CRLF; đã sửa bằng quy tắc `.gitattributes` (commit `281d1a9`) | **Đã sửa** |
| `/health` trên bản demo công khai | 200 `{"status":"ok"}` (lần đầu chậm 32 giây do gói miễn phí ngủ) | **Đạt** (đọc-chỉ) |
| Vai trò demo trên bản công khai | `owner`, `member`, `guest` | Đăng nhập demo đang bật, đúng cấu hình |
| Tài liệu API (`/docs`, `/openapi.json`) trên bản công khai | 404 | **Đạt**: tắt trong production |
| Truy cập API không có phiên | `/api/v1/homes` trả 404 (không lộ dữ liệu) | Đạt (có thể là 404 thay vì 401 do định tuyến, cần ghi chú) |
| **Tiêu đề bảo mật HTTP** | **Thiếu** CSP, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, HSTS từ nguồn ứng dụng | **Không đạt, xem mục 5** |
| Cấu hình CSDL Render (`render.yaml`) | `ipAllowList: []` trong blueprint | Đúng khai báo; trạng thái thực tế trên Render **chưa xác minh** |
| Hạn cơ sở dữ liệu | 2027-01-07 (theo báo cáo của chủ sở hữu) | **Rủi ro có hạn**, xem mục 4 |

---

## 2. Cấu hình triển khai

### 2.1 Các thành phần

| Tệp | Vai trò | Ghi chú |
|---|---|---|
| `render.yaml` | Blueprint Render: một web service Docker và một CSDL PostgreSQL miễn phí | `SMARTHOME_COOKIE_SECURE=true`, seed demo bật, đăng nhập demo bật, mật khẩu sinh tự động (`generateValue`) |
| `deploy/render/Dockerfile` | Image hai giai đoạn: build giao diện React, rồi chạy backend Python | Người dùng không phải root (`app`, uid 10001); có HEALTHCHECK |
| `deploy/render/start.sh` | Kiểm tra origin HTTPS rồi khởi động server | Từ chối khởi động nếu thiếu origin (đã kiểm: thoát 2) |
| `Dockerfile` (gốc) | Image dùng cho CI và smoke test | Được hadolint kiểm |
| `docker-compose.yml` | Môi trường phát triển (chỉ app, in-memory, cổng 127.0.0.1) | Smoke test kiểm cổng chỉ bind 127.0.0.1 |

### 2.2 Cổng bảo vệ chế độ production

Các kiểm tra sau được thực hiện trong container production cục bộ (`SMARTHOME_ENVIRONMENT=staging` theo blueprint), và đều đạt:

- Không có phiên thì API trả 401.
- `X-Dev-User` bị bỏ qua trong production (không thể giả danh người dùng).
- Đăng nhập từ Origin lạ bị 403.
- Cookie phiên có `HttpOnly`, `Secure`, `SameSite=Strict`.
- Ghi dữ liệu không có token CSRF bị 403.
- Lệnh có phiên, Origin và CSRF đúng được chấp nhận (202) và được simulator xác nhận.
- Phiên và lịch sử lệnh còn sau khi khởi động lại (lưu trong PostgreSQL).

---

## 3. Đọc-chỉ bản demo công khai

Chỉ thực hiện các yêu cầu GET. Không đăng nhập, không ghi, không thay đổi cấu hình.

| Yêu cầu | Kết quả | Ý nghĩa |
|---|---|---|
| `GET /` | 200, `text/html`, `Server: cloudflare`, `x-render-origin-server: Render` | Đi qua Cloudflare rồi tới Render |
| `GET /health` | 200 `{"status":"ok"}` | Dịch vụ đang chạy |
| `GET /api/v1/auth/demo-options` | 200 `{"roles":["owner","member","guest"]}` | Đăng nhập nhanh demo đang bật, đúng cấu hình |
| `GET /docs`, `GET /openapi.json` | 404 | Tài liệu API đã tắt |
| `GET /api/v1/homes` không có phiên | 404 | Không lộ dữ liệu |
| Tiêu đề phản hồi của `/` | Không có CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, HSTS | Xem mục 5 |
| Ngày sửa đổi của `index.html` | 2026-12-11 | Bản đang chạy có thể cũ hơn HEAD (2026-12-14). **Chưa xác minh** vì không có truy cập Render |

**Giới hạn:** không có truy cập CLI, token API hoặc connector Render trong môi trường này. Cấu hình thực tế trên Render (biến môi trường, quy tắc mạng, phiên bản đang triển khai) **chưa được xác minh**. Điều này khác với yêu cầu "kiểm tra cấu hình bằng truy cập được ủy quyền": truy cập đó hiện không có sẵn.

---

## 4. Rủi ro vận hành: cơ sở dữ liệu hết hạn

| Mục | Thông tin |
|---|---|
| Gói | PostgreSQL miễn phí trên Render |
| Hạn theo báo cáo của chủ sở hữu | **2027-01-07** (còn 24 ngày kể từ 2026-12-14) |
| Hậu quả | Dữ liệu demo bị mất nếu không nâng gói hoặc tạo lại. Chỉ là dữ liệu tổng hợp, không ảnh hưởng dữ liệu người dùng thật |
| Quy trình khôi phục | `docs/10_devops/DATABASE_BACKUP_RECOVERY.md`. **Chưa kiểm khôi phục vào CSDL Render; RTO và RPO chưa đo** |

### 4.1 Đề xuất (chưa thực hiện, chờ chủ sở hữu)

Theo quyết định D-7-2, không tạo lại, xóa, nâng cấp hay mua gói nào. Hai lựa chọn:

| Lựa chọn | Ưu điểm | Nhược điểm | Khuyến nghị |
|---|---|---|---|
| A. Nâng CSDL lên gói trả phí | Giữ dữ liệu, không gián đoạn | Có chi phí định kỳ | Nếu demo cần chạy lâu dài |
| B. Tạo lại CSDL miễn phí và seed lại trước hạn | Không tốn tiền, seed tự động có sẵn | Mất dữ liệu phát sinh, có khoảng dừng khi chuyển | Nếu demo chỉ cần dữ liệu mẫu |

**Khuyến nghị:** chọn B cho portfolio (dữ liệu chỉ là mẫu), và lên lịch trước 2027-01-07. Chủ sở hữu cần quyết định và tự thực hiện trên Render, vì đây là hành động tốn phí và thay đổi hạ tầng.

---

## 5. Lỗ hổng cấu hình: thiếu tiêu đề bảo mật HTTP

### 5.1 Hiện trạng

- Mã nguồn không đặt tiêu đề bảo mật nào (tìm kiếm `Content-Security-Policy`, `X-Frame-Options`, `X-Content-Type-Options`, `Strict-Transport-Security`, `Referrer-Policy` trong `src/`, `web/src/`, `deploy/`: không có kết quả).
- Bản công khai không nhận tiêu đề nào trong số này từ Render hoặc Cloudflare (đọc trong mục 3).
- Đây là **lỗi trong mã**, không phải do triển khai lệch.

### 5.2 Đánh giá rủi ro

| Tiêu đề | Thiếu gây ra | Mức độ với demo |
|---|---|---|
| `X-Content-Type-Options: nosniff` | Trình duyệt có thể đoán sai kiểu nội dung | Thấp |
| `X-Frame-Options: DENY` (hoặc `frame-ancestors`) | Trang có thể bị nhúng trong iframe (clickjacking) | Trung bình với trang có nút điều khiển thiết bị |
| `Referrer-Policy` | Có thể rò URL đầy đủ sang bên thứ ba | Thấp |
| `Content-Security-Policy` | Không giới hạn nguồn script. Đây là lớp phòng thủ chính chống XSS | Trung bình đến cao, nhưng **khó thêm an toàn** vì scene 3D và style inline |
| `Strict-Transport-Security` | Không ép HTTPS ở phía trình duyệt | Đã được Cloudflare/Render xử lý một phần; **chưa xác minh** |

### 5.3 Đề xuất sửa

- **Đã thực hiện trong 7A (D-7A-3 đã duyệt):** middleware `src/smarthome/api/security_headers.py` đặt ba tiêu đề thấp rủi ro, có kiểm thử trong `tests/integration/test_security_headers.py`. Chưa lên bản công khai cho đến khi chủ sở hữu triển khai. Nội dung gốc của đề xuất: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`. Có kiểm thử hồi quy. Không thay đổi hành vi nghiệp vụ.
- **Không làm trong 7A:** CSP. Cần kiểm kê toàn bộ nguồn script và style của giao diện 3D trước; đưa CSP chưa kiểm sẽ làm vỡ scene. Ghi là **việc mở cho 7B**.

Lý do để không làm ngay trong phiên này: đề xuất này nằm trong nhóm "thay đổi nhỏ có thể chấp nhận", nhưng phiên này đang xử lý một hồi quy giao diện đã phát hiện (xem báo cáo 7A). Ưu tiên sửa hồi quy trước.

---

## 6. Những điều không khẳng định

- Không khẳng định bản công khai đang chạy đúng commit HEAD.
- Không khẳng định cấu hình mạng CSDL trên Render an toàn. Báo cáo V5 ghi `0.0.0.0/0` ở cấp workspace (mục 6.1 của báo cáo phát hành); chưa kiểm từ bên ngoài.
- Không khẳng định tuân thủ pháp lý hay bảo vệ dữ liệu cá nhân (R-08 DPA và xóa tài khoản vẫn là cổng 7B).
- Không khẳng định không có lỗ hổng: không có kiểm thử xâm nhập.

---

## 7. Hành động tiếp theo

| # | Việc | Ai | Trạng thái |
|---|---|---|---|
| 1 | Quyết định A hoặc B cho CSDL (mục 4.1) | Chủ sở hữu | Chờ |
| 2 | Xác nhận quy tắc mạng CSDL trên Render (`0.0.0.0/0` ở workspace) | Chủ sở hữu, có truy cập Render | Chờ |
| 3 | Duyệt thêm ba tiêu đề bảo mật thấp rủi ro (mục 5.3) | Chủ sở hữu | Đã duyệt và đã làm trong mã; chờ deploy |
| 4 | Lập kiểm kê CSP cho 7B | Phát triển | Mở, không thuộc 7A |
| 5 | Xác nhận phiên bản đang chạy trên Render so với HEAD | Chủ sở hữu, có truy cập Render | Chờ |
