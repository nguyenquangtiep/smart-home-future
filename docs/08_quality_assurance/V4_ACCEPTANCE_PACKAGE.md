# Gói nghiệm thu V4 (ứng viên phát hành)

> **Tóm tắt.** Gói này để chủ sản phẩm kiểm giao diện V4 trên nhánh `ui/redesign-v4`, commit `ec62c9b` (CI run `48051752719`, 1364 test đạt). Hình học thủ tục là mặc định; thí nghiệm Blender tắt. **V4 chưa được duyệt thẩm mỹ, chưa triển khai.** Mọi mục chưa kiểm được ghi rõ là *chờ*.

## 1. Quyết định cần chủ sản phẩm duyệt

| # | Quyết định | Trạng thái | Tài liệu |
|---|---|---|---|
| D1 | Hình học thủ tục là mặc định, Blender là thí nghiệm có cờ | Đề xuất, chờ duyệt | [ADR 0010](../03_architecture/adr/0010-procedural-apartment-default-blender-experiment.md) |
| D2 | Góc camera phẳng hơn trên màn hình rộng: nhà chiếm **56%** chiều rộng (trước 46%) | Đề xuất, chờ duyệt | [ADR 0011](../03_architecture/adr/0011-wide-viewport-camera-orbit.md) |
| D3 | Giữ tường cắt hiện tại (mặt cắt phẳng màu ấm, thay đổi nhẹ) | Đề xuất, chờ duyệt | [UI_V4_DESIGN_REVIEW](UI_V4_DESIGN_REVIEW.md) |
| D4 | Nhãn phòng được ẩn khi đè hotspot, phòng vẫn chọn được qua thanh lọc và trang Phòng | Đề xuất, chờ duyệt | [UI_V4_DESIGN_REVIEW](UI_V4_DESIGN_REVIEW.md) |

Hai ADR vẫn ở trạng thái **Proposed**. Chỉ chủ sản phẩm được đổi thành Accepted.

## 2. Chạy bản build hiện tại trên máy chủ sản phẩm

### 2.1. Yêu cầu

| Thành phần | Ghi chú |
|---|---|
| Python 3.12 | Chạy API |
| Node.js 20+ | Build và phục vụ web |
| Chrome bản mới | Xem giao diện, kiểm GPU |
| PostgreSQL | **Chỉ cần cho đăng nhập demo thật.** Xem mục 2.4 |

### 2.2. Khởi động API (PowerShell, cửa sổ 1)

```powershell
cd "C:\Users\Admin\Desktop\AI20k Vinuni\Build Phase\smart-home-future"
git switch ui/redesign-v4
python -m pip install -e ".[dev]"
$env:SMARTHOME_ENVIRONMENT = "local"
$env:SMARTHOME_DEV_IDENTITY_ENABLED = "true"
$env:SMARTHOME_ALLOWED_ORIGINS = "http://localhost:4173,http://127.0.0.1:4173,http://192.168.1.114:4173"
python -m uvicorn smarthome.api.main:app --host 127.0.0.1 --port 8000
```

- `192.168.1.114` là IP LAN của máy đã kiểm. Thay bằng IP hiện tại của bạn (`ipconfig`, dòng *IPv4 Address*).
- API chỉ lắng nghe `127.0.0.1`. Điện thoại không gọi API trực tiếp: nó gọi web, web chuyển tiếp `/api` về API (xem 2.3).

### 2.3. Build và phục vụ web (PowerShell, cửa sổ 2)

```powershell
cd "C:\Users\Admin\Desktop\AI20k Vinuni\Build Phase\smart-home-future\web"
npm ci
npm run build
npx vite preview --host 0.0.0.0 --port 4173 --strictPort
```

| Truy cập | Địa chỉ |
|---|---|
| Máy tính | `http://localhost:4173/` |
| Điện thoại cùng Wi-Fi | `http://<IP-LAN-của-máy>:4173/` |

**Kiểm nhanh (đã chạy trên máy kiểm):** `http://192.168.1.114:4173/` trả 200 và `/api/v1/auth/demo-options` qua proxy trả 200.

**Điện thoại thật: chưa kiểm.** Cần: (1) Windows Firewall cho phép cổng 4173 và 8000 trong mạng riêng; (2) điện thoại và máy cùng mạng; (3) origin `http://<IP>:4173` có trong `SMARTHOME_ALLOWED_ORIGINS`, nếu không WebSocket và ghi lệnh bị từ chối.

### 2.4. Đăng nhập demo cho ba vai trò: **chờ, chưa kiểm được trên máy này**

Đã xác minh trong mã:

- Đăng nhập demo tắt mặc định; chỉ bật khi `SMARTHOME_DEMO_LOGIN_ENABLED=true` và môi trường là `local`, `test` hoặc `staging`.
- Đăng nhập demo **bắt buộc** `SMARTHOME_DATABASE_URL` (PostgreSQL). Không có DB thì `demo-options` trả danh sách rỗng, không có nút vai trò.
- Môi trường `local` không có DB dùng nhà mẫu trong bộ nhớ và identity phát triển (`X-Dev-User`), nhưng trình duyệt không gửi header này. Vì vậy không có đường đăng nhập ba vai trò nếu không có PostgreSQL.

Để chạy đăng nhập thật, bạn cần: một PostgreSQL do bạn quản lý, rồi thêm vào cửa sổ 1:

```powershell
$env:SMARTHOME_DATABASE_URL = "<chuỗi kết nối PostgreSQL của bạn>"
$env:SMARTHOME_DEMO_LOGIN_ENABLED = "true"
```

Sau đó các tài khoản demo phải được tạo trong DB. **Bước này chưa được kiểm và chưa có hướng dẫn đã xác minh.** Tôi không truy cập DB cục bộ hay production để thử. Đây là việc cần bạn quyết định (xem mục 9).

Bằng chứng hiện có về ba vai trò là kiểm trình duyệt với route đăng nhập giả lập (xem mục 5), không phải đăng nhập thật.

## 3. Gói ảnh nghiệm thu

Tất cả ảnh chụp từ bản build cuối trên Chrome thật (desktop 1440, mobile 390). Phiên là route giả lập; dữ liệu và lệnh qua API thật.

### 3.1. Trước và sau (so với `edf17b3`)

| Nội dung | File |
|---|---|
| 3D desktop, không hotspot | `docs/08_quality_assurance/assets/ui-v4/final/01-desktop-3d-clean-truoc-sau.png` |
| 3D desktop, có điểm điều khiển | `docs/08_quality_assurance/assets/ui-v4/final/02-desktop-3d-controls-truoc-sau.png` |
| 3D mobile, không hotspot | `docs/08_quality_assurance/assets/ui-v4/final/03-mobile-3d-clean-truoc-sau.png` |
| 3D mobile, có điểm điều khiển | `docs/08_quality_assurance/assets/ui-v4/final/04-mobile-3d-controls-truoc-sau.png` |
| Cận cảnh phòng khách (cắt từ cùng khung, gần đúng) | `docs/08_quality_assurance/assets/ui-v4/final/05-closeup-phong-khach-truoc-sau.png` |
| Cận cảnh phòng ngủ (cắt từ cùng khung, gần đúng) | `docs/08_quality_assurance/assets/ui-v4/final/05-closeup-phong-ngu-truoc-sau.png` |

### 3.2. Ảnh đơn bản cuối

Thư mục `docs/08_quality_assurance/assets/ui-v4/final/single/`:

| Nội dung | File |
|---|---|
| Dashboard desktop | `01-desktop-dashboard-1440.png` |
| Dashboard mobile | `02-mobile-dashboard-390.png` |
| Ngăn chi tiết desktop | `03-desktop-drawer.png` |
| Bottom sheet mobile | `04-mobile-bottom-sheet.png` |
| 3D desktop có điều khiển | `05-desktop-3d.png` |
| 3D desktop sạch | `05b-desktop-3d-clean.png` |
| 3D mobile có điều khiển | `06-mobile-3d.png` |
| 3D mobile sạch | `06b-mobile-3d-clean.png` |
| Chọn phòng | `07-room-focus.png` |
| Nhìn từ trên | `08-top-view.png` |
| Đèn trước khi bấm | `09-light-state-before.png` |
| Đèn sau khi bấm | `10-light-state-after.png` |
| Đăng nhập nhanh | `11-quick-login.png` |
| Mobile toàn màn hình | `12-mobile-3d-fullscreen.png` |
| Drawer trong toàn màn hình (mobile) | `13-mobile-fullscreen-drawer.png` |
| Dashboard bình thường | `dash-desktop-normal.png`, `dash-mobile-normal.png` |
| Dashboard cảm biến cũ | `dash-desktop-stale.png`, `dash-mobile-stale.png` |
| Thí nghiệm Blender (chỉ tham khảo) | `exp-desktop-3d-clean-blender-door.png` |

Lưu ý: ảnh `11-quick-login.png` chụp trang đăng nhập khi chưa có DB, nên không hiện nút vai trò. Đây là trạng thái thật của bản local không DB.

### 3.3. Dashboard: điều kiện so sánh

- Dữ liệu: nhà mẫu thật từ API; chỉ đổi độ tươi cảm biến để tạo trạng thái cũ.
- Danh sách hoạt động gần đây cố định rỗng, để chiều cao không phụ thuộc lệnh đã bấm.
- Luồng realtime bị chặn trong fixture, nên badge hiện "Đang kết nối trực tiếp" (không phải trạng thái realtime thật).

| Trạng thái | Desktop 1440 | Mobile 390 |
|---|---|---|
| Bình thường (không có "Cần chú ý") | 960 px | 1476 px |
| Cảm biến cũ (2 cảm biến) | 1069 px | 1629 px |

## 4. Camera: đo khung nhìn

Khung 1140 × 630 px (tỉ lệ 1,81), đo trên 8 góc nhà, không tính mép sàn:

| Góc nhìn | Chiều rộng nhà | Chiều cao nhà |
|---|---|---|
| Cũ (`edf17b3`) | 46% | 70% |
| Mới (ADR 0011) | **56%** | 67% |

Mục tiêu 80–90% **không đạt** ở tỉ lệ này. Theo chỉ đạo, 56% được chấp nhận cho đánh giá kỹ thuật, còn chờ duyệt thẩm mỹ.

## 5. Kiểm tra tự động và trình duyệt

### 5.1. Tự động (đã chạy)

| Kiểm tra | Kết quả | Ghi chú |
|---|---|---|
| CI `48051752719` trên `ec62c9b` | **Thành công**, 1364 test đạt | Gồm PostgreSQL và Docker |
| Vitest (web) | 62/62 | Có test camera mới |
| `tsc --noEmit` | Đạt | |
| `vite build` (mặc định) | Đạt | |
| Ruff check, format | Đạt | |
| Test tài liệu | 199/199 | |

### 5.2. Trình duyệt (route đăng nhập giả lập)

| Kiểm tra | Loại phiên | Kết quả |
|---|---|---|
| Ba vai trò và lịch sử (khách không thấy lịch sử, không gọi API lịch sử) | Giả lập + API thật | Đạt |
| Đăng nhập demo (8 kiểm tra: không gửi mật khẩu, CSRF khi đổi vai trò) | Giả lập + API thật | 8/8 |
| Chồng chéo nhãn/hotspot, desktop | Giả lập + API thật | 0 nhãn đè, 10 hotspot hiện, 1 nhãn ẩn |
| Chồng chéo nhãn/hotspot, mobile | Giả lập + API thật | 0 nhãn đè, 8 hotspot hiện, 2 chấm, 1 nhãn ẩn |
| Drawer toàn màn hình nằm trên cảnh | Giả lập + API thật | Đạt (`elementFromPoint`) |
| Cờ thí nghiệm Blender | Build riêng | Bản mặc định không tải `door_living_room.glb`; bản có cờ tải, 2.683 KB |

## 6. Hiệu năng

| Chỉ số | Mặc định | Ghi chú |
|---|---|---|
| Tải 3D lần đầu | **2.667 KB** (3/3 lần đo) | Dưới ngân sách 3.500 KB |
| JS 3D (lazy) | 1.049.098 B (278.601 B nén) | |
| Heap JS | 15, 15, 18 MB | Dao động, không kết luận hồi quy |
| FPS | 6 | **SwiftShader (GPU phần mềm). Không đại diện cho máy thật** |

**Mục tiêu 30 FPS: chưa xác nhận.** Hướng dẫn đo GPU thật: [HARDWARE_BENCHMARK_V4.md](HARDWARE_BENCHMARK_V4.md).

## 7. Checklist nghiệm thu thủ công (chủ sản phẩm)

Đánh dấu khi đã kiểm. Mục tự động đã có bằng chứng ở mục 5; mục thủ công là *chờ*.

| # | Kiểm tra | Cách làm | Trạng thái |
|---|---|---|---|
| M1 | 10 thiết bị đều thao tác được | Mở từng thiết bị (dashboard hoặc 3D), bật/tắt những thiết bị được phép | Chờ thủ công |
| M2 | Chọn phòng và điều hướng thay thế | Dùng thanh lọc phòng và trang Phòng khi nhãn bị ẩn | Chờ thủ công |
| M3 | Camera khớp khung | Xoay, phóng to, bấm "Đặt lại"; kiểm nhà không bị cắt | Chờ thủ công |
| M4 | Bố cục desktop và mobile | So với ảnh mục 3 | Chờ thủ công |
| M5 | Toàn màn hình | Bấm toàn màn hình trên mobile, mở drawer | Chờ thủ công |
| M6 | Drawer chi tiết | Mở trên desktop và mobile, kiểm nút đóng | Chờ thủ công |
| M7 | Dashboard bình thường và cảm biến cũ | So với ảnh mục 3.3 | Chờ thủ công |
| M8 | Ba vai trò đăng nhập | Cần PostgreSQL (mục 2.4) | **Chờ, chưa kiểm được** |
| M9 | Khách không xem lịch sử và không điều khiển | Đăng nhập khách, thử bấm | **Chờ, chưa kiểm được** |
| M10 | Thiết bị di động thật | Mở `http://<IP>:4173` trên điện thoại cùng mạng | **Chờ, chưa kiểm** |

## 8. Kế hoạch triển khai và quay lui (chưa thực hiện)

| Mục | Nội dung |
|---|---|
| Đầu nhánh `deploy/render-demo` trên remote | `f22a754` (V2 đã kiểm, là tổ tiên của V4). Chưa xác nhận commit đang chạy trên Render: reviewer cần kiểm |
| Điểm quay lui an toàn | `f22a754`. Trước đó: `044ffd9` (V1) |
| Đích triển khai | `deploy/render-demo` fast-forward tới commit V4 đã được duyệt |
| Cờ đăng nhập demo | **Giữ tắt** cho đến khi chủ sản phẩm duyệt riêng |
| Quy trình | Reviewer triển khai sau khi có duyệt của chủ sản phẩm; không triển khai trong vòng này |
| Quay lui | Đẩy lại `deploy/render-demo` về `f22a754` (fast-forward ngược không được; cần `reset` có duyệt, hoặc tạo commit đảo) |

## 9. Kiểm tra sau triển khai (chờ, không thực hiện)

| # | Kiểm tra | Trạng thái |
|---|---|---|
| P1 | Đăng nhập thật ba vai trò | Chờ production |
| P2 | WebSocket kết nối qua proxy Render, badge "Trực tiếp" | Chờ production |
| P3 | `SMARTHOME_ALLOWED_ORIGINS` đúng domain triển khai | Chờ production |
| P4 | Trạng thái thiết bị cập nhật sau khi bấm | Chờ production |
| P5 | Khách không thấy lịch sử, không điều khiển | Chờ production |
| P6 | Bản triển khai không tải `models/experiments/door_living_room.glb` | Chờ production |
| P7 | Cờ `SMARTHOME_DEMO_LOGIN_ENABLED` đúng trạng thái đã duyệt | Chờ production |

## 10. Trạng thái yêu cầu

| Yêu cầu | Trạng thái |
|---|---|
| Hình học thủ tục là mặc định; Blender là thí nghiệm có cờ | **Đã kiểm** (mục 5.2) |
| ADR 0010, 0011 | **Đề xuất**, chờ duyệt |
| Camera: nhà chiếm rộng hơn, không cắt | **Đã đo** 46% → 56%. Mục tiêu 80–90% **chưa đạt** |
| Tường cắt rõ là mặt cắt kiến trúc | **Chưa đạt rõ** (chờ duyệt) |
| Ba vai trò, quyền lịch sử | **Đã kiểm** với giả lập; đăng nhập thật **chờ** |
| Mười thiết bị, nhãn, drawer, toàn màn hình | **Tự động đã kiểm**; thủ công **chờ** |
| Dashboard bình thường và cảm biến cũ | **Đã chụp** cùng điều kiện; chờ duyệt |
| FPS ≥ 30 trên phần cứng thật | **Chờ đo** |
| Điện thoại thật | **Chờ kiểm** |
| Thẩm mỹ | **Chờ chủ sản phẩm duyệt** |
| Triển khai | **Chờ duyệt**, chưa thực hiện |
