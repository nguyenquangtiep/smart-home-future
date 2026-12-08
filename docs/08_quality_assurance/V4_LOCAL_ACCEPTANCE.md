# Môi trường nghiệm thu V4 cục bộ (PostgreSQL thật, xác thực thật)

> **Tóm tắt.** Đã dựng một PostgreSQL 16 riêng trong Docker, cô lập với các dịch vụ khác trên máy. Trên đó đã áp migration, tạo nhà mô phỏng và ba tài khoản demo có mật khẩu. Đã kiểm xác thực thật (không mock) bằng HTTP, WebSocket và trình duyệt. **Kết quả: đạt cho cả ba vai trò** (HTTP 24/24, WebSocket 8/8, trình duyệt khách 9/9, thành viên 10/10, chủ nhà 10/10). Điện thoại thật và GPU thật vẫn chờ. Không triển khai, không đụng `main`, `deploy/render-demo` hay Render.

## 1. Hạ tầng đã có và đã dùng lại

| Thành phần | Có sẵn trong repo | Dùng thế nào |
|---|---|---|
| Docker Compose | `docker-compose.yml` (chỉ có API, môi trường `local`, không có DB) | Không dùng: không có PostgreSQL. Container DB được tạo riêng bằng lệnh `docker run` trong script |
| Migration | `python -m smarthome.persistence upgrade` | Dùng nguyên |
| Nhà demo | `python -m smarthome.persistence seed-demo` (không có mật khẩu) và `seed-public-demo` (có mật khẩu) | Dùng `seed-public-demo` (xem mục 2) |
| Biến môi trường | `.env.example` | Không dùng file `.env`. Biến nằm trong `.acceptance\` (git-ignore) |
| Chạy ứng dụng | `Makefile` (`make run`) | Script `scripts/acceptance/acceptance.ps1` gọi các lệnh tương đương |

Máy đã có một PostgreSQL 18 của người dùng khác (`postgresql-x64-18`, cổng 5432). **Không kết nối, không đọc, không sửa.** Môi trường nghiệm thu dùng cổng 55432 và container riêng.

## 2. Cơ sở dữ liệu

| Mục | Giá trị |
|---|---|
| Container | `smarthome-v4-acceptance-db` (image `postgres:16-alpine`, PostgreSQL 16.16) |
| Volume | `smarthome-v4-acceptance-data` (không bao giờ tự xóa) |
| Địa chỉ | `127.0.0.1:55432` (chỉ máy này truy cập) |
| Mật khẩu | Sinh ngẫu nhiên lần đầu, lưu trong `.acceptance\postgres.env` (git-ignore). Không in ra báo cáo |

Kết quả khởi tạo:

| Bước | Kết quả |
|---|---|
| Kết nối (`pg_isready`) | Đạt |
| Migration | `current=3 latest=3` (áp 1, 2, 3) |
| Nhà mô phỏng | 1 nhà (`home-demo`), 2 phòng, **10 thiết bị** |
| Tài khoản | 3 người dùng demo, mỗi người 1 thành viên đúng vai trò: chủ nhà, thành viên, khách |
| Mật khẩu demo | Đã gán hash (kiểm bằng cột `password_hash`, không in giá trị) |

**Điểm cần lưu ý về seed.** `seed-demo` tạo tài khoản không có mật khẩu. Đăng nhập demo khi đó trả `DEMO_UNAVAILABLE`. Mật khẩu chỉ được gán bởi `seed-public-demo`, và lệnh này chỉ chạy ở môi trường `staging`. Vì vậy script `init` chạy đúng lệnh đó **một lần**, với `SMARTHOME_ENVIRONMENT=staging` chỉ cho tiến trình seed, trên DB cô lập. API vẫn chạy ở `local`. Không sửa mã xác thực hay bỏ cổng kiểm.

## 3. Xác thực thật (không mock)

### 3.1. HTTP (script `auth_verify.py`, gọi API thật)

| Kiểm tra | Kết quả |
|---|---|
| Đăng nhập email/mật khẩu, ba vai trò | 200, đúng vai trò |
| Sai mật khẩu | 401 `INVALID_CREDENTIALS` |
| Phiên (`/session`) cho ba vai trò | 200 |
| Đọc 10 thiết bị, ba vai trò | 200, đủ 10 |
| Chủ nhà gửi lệnh | 202, đạt trạng thái `succeeded` |
| Thành viên gửi lệnh | 202 |
| Khách gửi lệnh | 403 |
| Lịch sử lệnh: chủ nhà, thành viên | 200 |
| Lịch sử lệnh: khách | 403 |
| Thiếu CSRF | 403 `CSRF_FAILED` |
| Origin lạ | 403 `ORIGIN_FORBIDDEN` |
| Demo login khách | 200 |
| Đăng xuất thu hồi phiên | 204, sau đó phiên trả 401 |

**Kết quả: 24/24 đạt** (`scratchpad\auth_result.json`).

### 3.2. WebSocket (script `ws_verify.py`, phiên thật)

| Kiểm tra | Kết quả |
|---|---|
| Kết nối không có xác thực | Bị từ chối |
| Thành viên nhận snapshot | Đạt |
| Lệnh của thành viên tạo cập nhật (`command.updated`, `device.view`) | Đạt |
| Khách nhận snapshot | Đạt |
| Khách **không** nhận hoạt động lệnh (chỉ `device.view`) | Đạt |
| Đổi vai trò thu hồi luồng cũ | Đạt: đóng với mã **4401** `SESSION_REVOKED` |
| Luồng mới sau khi đổi vai trò | Đạt |

**Kết quả: 8/8 đạt** với chủ nhà gửi lệnh (`evidence/v4-local-acceptance/ws_owner_result.json`). Một lần chạy sớm hơn dùng thành viên làm người gửi lệnh vì chủ nhà đang bị khóa (`ws_result.json`), cũng 8/8.

### 3.3. Trình duyệt, đăng nhập thật qua màn hình đăng nhập (không route giả lập)

Script `e2e\real-auth.mjs`: bấm nút vai trò trên trang đăng nhập, dùng API thật và cookie thật.

| Vai trò | Kết quả | Chi tiết |
|---|---|---|
| Khách | **9/9** | Vào được bảng điều khiển, 10 thẻ thiết bị, badge "Trực tiếp", không có mục Lịch sử, không có công tắc, API lịch sử 403, đăng xuất thu hồi phiên |
| Thành viên | **10/10** | Như trên, có mục Lịch sử (API 200), **bật đèn trần phòng khách từ giao diện, API xác nhận đúng trạng thái**, rồi tắt lại |
| Chủ nhà | **10/10** | Sau khi hết khóa (mục 4): như thành viên, có mục Lịch sử, bật đèn từ giao diện và API xác nhận, đăng xuất thu hồi phiên |

Ảnh: `docs/08_quality_assurance/assets/ui-v4/acceptance-real-auth/` (màn đăng nhập nhanh và dashboard từng vai trò).

## 4. Khóa đăng nhập chủ nhà (hành vi bảo mật đúng, không phải lỗi)

- Ngưỡng: **5 lần sai mỗi tài khoản trong 15 phút** (`login_max_failures_email`, `login_window_s`). Thêm ngưỡng theo IP 30 lần.
- Nguyên nhân: trong bảng `login_attempts` có 7 lần thất bại trong khoảng 12:07–12:08 UTC (giờ Việt Nam 19:07–19:08), trong đó có các lần thử đăng nhập lúc seed chưa gán mật khẩu và một lần sai mật khẩu có chủ đích. Đã vượt ngưỡng 5 lần mỗi email. Đây là hành vi đúng: giới hạn tần suất chặn dò mật khẩu.
- Cách xử lý: **đợi hết cửa sổ 15 phút** (hết lúc 12:23 UTC; kiểm lại lúc 12:25 UTC đạt). Không xóa bản ghi `login_attempts`, không tắt giới hạn.
- Lần thử bị chặn không ghi thêm thất bại, nên khóa không tự kéo dài.
- Bài học cho chủ sản phẩm: sau khi nhập sai mật khẩu 5 lần, phải chờ 15 phút. Tài khoản thành viên và khách không bị ảnh hưởng.

## 5. Khởi động cho chủ sản phẩm (PowerShell, Windows)

Chạy từ thư mục gốc repo, trên nhánh `ui/redesign-v4`.

```powershell
# Lần đầu (tạo container, schema, nhà demo, mật khẩu demo)
.\scripts\acceptance\acceptance.ps1 -Command init

# Khởi động DB, API (cửa sổ riêng) và web (cửa sổ riêng)
.\scripts\acceptance\acceptance.ps1 -Command start

# Trạng thái
.\scripts\acceptance\acceptance.ps1 -Command status

# Dừng API, web và DB. Dữ liệu và volume được giữ lại
.\scripts\acceptance\acceptance.ps1 -Command stop
```

| Truy cập | Địa chỉ |
|---|---|
| Máy tính | `http://localhost:4173/` |
| Điện thoại cùng Wi-Fi | `http://<IP-của-máy>:4173/` (xem `ipconfig`, dòng IPv4) |

Lưu ý:
- `init` yêu cầu API đang dừng (seed không chạy khi ứng dụng đang chạy). Script sẽ báo lỗi rõ ràng nếu API đang chạy.
- Điện thoại: cần cho phép cổng 4173 và 8000 trong Windows Defender Firewall (mạng riêng). Nếu IP LAN thay đổi, chạy `start -LanIp <IP>` để thêm origin tương ứng.
- Đăng nhập: chỉ bật đăng nhập demo trên máy này (`SMARTHOME_DEMO_LOGIN_ENABLED=true`, môi trường `local`). Không dùng cấu hình này cho bất kỳ môi trường nào khác.
- Mật khẩu demo nằm trong `.acceptance\postgres.env`. Không gửi file này cho ai, không đưa vào git.

## 6. Phần cứng (GPU) và đo hiệu năng

Hướng dẫn: [HARDWARE_BENCHMARK_V4.md](HARDWARE_BENCHMARK_V4.md). **Chưa đo trên GPU thật.** Các số 6 fps đã có đều là SwiftShader. Xem trạng thái ở mục 8.

## 7. Trạng thái checklist M1–M10

| # | Kiểm tra | Trạng thái |
|---|---|---|
| M1 | 10 thiết bị thao tác được | Tự động: 10 thẻ, công tắc đèn đã thử. Còn lại: chờ kiểm tay |
| M2 | Chọn phòng và điều hướng thay thế | Chờ kiểm tay |
| M3 | Camera khớp khung | Chờ kiểm tay |
| M4 | Bố cục desktop và mobile | Chờ kiểm tay |
| M5 | Toàn màn hình | Chờ kiểm tay |
| M6 | Drawer chi tiết | Chờ kiểm tay |
| M7 | Dashboard bình thường và cảm biến cũ | Chờ kiểm tay |
| M8 | Ba vai trò đăng nhập thật | **Đạt cả ba** (mục 3.3) |
| M9 | Khách không xem lịch sử, không điều khiển | **Đạt** (HTTP 3.1, WebSocket 3.2, trình duyệt 3.3) |
| M10 | Điện thoại thật | **Chờ kiểm** |

## 8. Chưa làm và giới hạn

1. **Điện thoại thật**: chưa kiểm. Truy cập LAN của máy đã trả 200.
3. **GPU thật và FPS**: chưa đo. Cần người có GPU chạy theo hướng dẫn mục 6.
4. **Kiểm sau triển khai (P1–P7)**: chờ Render, không thực hiện trong vòng này.
5. **Thiết bị vật lý**: môi trường dùng **thiết bị mô phỏng** (simulator). Chưa có tích hợp thiết bị IoT thật. Không tuyên bố tích hợp thiết bị vật lý.
6. **Dữ liệu mô phỏng**: lệnh và trạng thái trong DB này là dữ liệu thử nghiệm.

## 9. Ranh giới đã giữ

- Không dùng DB production, không dùng DB cục bộ không thuộc dự án (PostgreSQL 18 của máy).
- Không đổi chính sách xác thực, không đổi cờ demo của production, không đổi cấu hình Render.
- Không merge `main`, không đụng `deploy/render-demo`, không triển khai.
- Không tắt hay lách giới hạn đăng nhập.
- Hai ADR (0010, 0011) vẫn **Proposed**.
