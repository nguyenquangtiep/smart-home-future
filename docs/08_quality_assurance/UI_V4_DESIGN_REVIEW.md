# Đánh giá thiết kế V4 (ui/redesign-v4)

Ngày: 2026-12-08. Cơ sở: commit `b5b2741` (bản V4 đầu tiên, reviewer chấm 6/10 giao diện, 4/10 mô hình 3D). Trạng thái: **bản làm việc đã cải tiến và có ảnh chụp. Chưa được chủ sản phẩm hay reviewer phê duyệt thẩm mỹ. Chưa triển khai công khai.**

## Tóm tắt điều hành

Vòng này sửa các điểm reviewer nêu trên ảnh V4: căn hộ 3D còn là hộp, tường cao che nội thất, vật liệu và ánh sáng giả, máy nước nóng trông lơ lửng, hotspot chồng nhau trên điện thoại, và dashboard còn lặp tên phòng.

Những gì đã làm, theo bằng chứng trong repo:

- **3D kiến trúc, không dùng Blender.** Sàn gỗ sồi và tường thạch cao dùng bộ PBR CC0 (màu, pháp tuyến, độ nhám) từ ambientCG, tải trong trình duyệt cùng trang 3D.
- **Cắt tường có chọn lọc.** Hai tường sau giữ đủ chiều cao và có cửa sổ. Tường mặt gần máy ảnh và tường ngăn trong nhà cắt thấp ở 1,35 m, nên nội thất hiện rõ.
- **Nội thất có chi tiết.** Giường có khung gỗ, nệm, chăn gấp, hai gối. Phòng khách có thảm, sofa, bàn trà, bàn phụ, tủ TV và cây trồng (Poly Haven CC0). Cửa có khung và tay nắm. Cửa sổ có khung, đố và bệ. Rèm có nếp gấp.
- **Thiết bị khớp với mặt tường.** Thiết bị gắn tường được hạ xuống khi tường phía sau đã cắt thấp. Đèn trần được hạ xuống dưới mép trần. Máy nước nóng vẽ đúng trên sàn, có ống dẫn và đèn trạng thái. Vị trí backend không đổi, chỉ đổi điểm neo hiển thị (`anchors.ts`).
- **Camera theo hình chiếu.** Khung nhìn tính khoảng cách bằng cách chiếu các góc nhà, mép sàn và điểm hotspot lên màn hình, không dùng hệ số cố định. Có test kiểm tra mọi điểm nằm trong khung.
- **Hotspot trên điện thoại.** Hotspot chồng nhau thu thành chấm nhưng vẫn chạm được. Nhãn phòng đè lên thiết bị bị ẩn. Có chế độ **Toàn màn hình** cho 3D và chế độ **Ẩn điểm điều khiển** để chụp ảnh kiến trúc sạch.
- **Dashboard.** Số đo môi trường có thứ bậc (con số lớn, nhãn nhỏ). "Thiết bị khác" gom theo phòng, tên phòng không lặp trên thẻ, tên rút gọn khi đã có tiêu đề phòng.
- **Đăng nhập.** Dùng thử nhanh (ba vai trò) đặt trên form email.
- **Badge realtime "Mất kết nối trực tiếp".** Nguyên nhân là cấu hình máy chủ cục bộ, không phải lỗi sản phẩm (xem mục dưới).

**Chưa đạt, cần nói thẳng:**

- Chưa có mô hình kiến trúc (cửa, cửa sổ, rèm, tường) từ kho tài sản. Tường, cửa, cửa sổ vẫn là hình học dựng bằng mã với vật liệu PBR đơn giản. Đây không phải chất lượng "dollhouse kiến trúc" đầy đủ.
- Cây đã tối ưu xuống 498 KB (từ 2.635 KB). Chưa chụp cận cảnh để đánh giá chi tiết lá sau khi giảm; xem `ASSET_LICENSES.md`.
- FPS chưa đo trên phần cứng thông thường. Số đo 3–6 fps là GPU phần mềm và **không** đại diện cho máy người dùng.
- Chiều cao trang desktop tăng từ 999 px lên 1062 px vì có thêm tiêu đề nhóm phòng. Đây là đánh đổi để tránh lặp tên phòng.

## Điểm reviewer và thay đổi tương ứng

| Điểm trên V4 (`b5b2741`) | Thay đổi trong vòng này | Bằng chứng |
|---|---|---|
| Tường cao che nội thất | Tường mặt gần và tường ngăn cắt ở 1,35 m; hai tường sau giữ 2,7 m | `05-desktop-3d.png`, `07-room-focus.png` |
| Sàn và tường giả | Sàn gỗ PBR (ambientCG WoodFloor001), tường thạch cao PBR (Plaster001) | `05b-desktop-3d-clean.png` |
| Cửa sổ, cửa, rèm thiếu chi tiết | Cửa sổ có khung, đố, bệ; cửa có khung và tay nắm; rèm có ba dải nếp gấp | `05b`, `07` |
| Giường trống | Giường gồm khung, nệm, chăn gấp, hai gối | `07` |
| Phòng khách thiếu cây | Thêm cây trong chậu (Poly Haven CC0) ở hai phòng | `05b` |
| Máy nước nóng trôi nổi | Vẽ thân bình, đế, ống dẫn, đèn trạng thái; điểm neo hotspot về đỉnh bình | `05b`, `07` |
| Thiết bị trôi trên tường cắt | Thiết bị gắn tường hạ xuống dưới mép tường cắt | `06b-mobile-3d-clean.png` |
| Căn hộ cắt mép dưới khung | Camera tính cả đệm mép sàn (0,6 m); có test hồi quy | `05-desktop-3d.png` (đáy nằm trong khung) |
| Hotspot chồng nhau trên điện thoại | Hotspot chồng thu thành chấm 12 px, vẫn chạm được | `06-mobile-3d.png` |
| Nhãn phòng đè hotspot | Nhãn phòng bị ẩn khi đè lên hotspot hiển thị | số đo bên dưới |
| Không có chế độ xem lớn trên điện thoại | Nút **Toàn màn hình**; ngăn chi tiết vẫn nằm trên | `12-mobile-3d-fullscreen.png`, `13-mobile-fullscreen-drawer.png` |
| Dashboard lặp tên phòng | "Thiết bị khác" gom theo phòng; tên rút gọn khi có tiêu đề phòng | `01-desktop-dashboard-1440.png` |
| Số đo môi trường chỉ là chữ | Ô số đo: con số lớn, nhãn nhỏ | `01`, `02` |
| Đăng nhập: vai trò demo nằm dưới | Dùng thử nhanh đặt trên, form email sau dải "hoặc" | `11-quick-login.png` |

## Ảnh chụp

Thư mục: `docs/08_quality_assurance/assets/ui-v4/`. Chụp trên bản build production (`vite preview`), Chrome headless, dữ liệu demo qua API thật. Phiên đăng nhập là route giả lập như các lần kiểm trước.

| Tệp | Nội dung |
|---|---|
| `01-desktop-dashboard-1440.png` | Dashboard desktop 1440 px |
| `02-mobile-dashboard-390.png` | Dashboard mobile 390 px |
| `03-desktop-drawer.png` | Ngăn chi tiết thiết bị, desktop |
| `04-mobile-bottom-sheet.png` | Bottom sheet, mobile |
| `05-desktop-3d.png` | 3D toàn cảnh, có điểm điều khiển |
| `05b-desktop-3d-clean.png` | 3D toàn cảnh, không điểm điều khiển (kiến trúc sạch) |
| `06-mobile-3d.png` | 3D mobile, có điểm điều khiển |
| `06b-mobile-3d-clean.png` | 3D mobile, không điểm điều khiển |
| `07-room-focus.png` | Chọn phòng ngủ |
| `08-top-view.png` | Nhìn từ trên |
| `09-light-state-before.png`, `10-light-state-after.png` | Đèn tắt rồi bật |
| `11-quick-login.png` | Màn hình đăng nhập và đăng nhập nhanh |
| `12-mobile-3d-fullscreen.png` | 3D toàn màn hình, mobile |
| `13-mobile-fullscreen-drawer.png` | Ngăn chi tiết mở từ hotspot ở chế độ toàn màn hình |

Cần chủ sản phẩm xem trực tiếp ảnh và chấm lại. Kiểm chức năng không thay thế việc duyệt thẩm mỹ.

## Số đo (bản production, `vite preview`)

| Chỉ số | Trước (V4 đã lazy, `b5b2741`) | Sau (vòng này) | Cách đo |
|---|---|---|---|
| JS khi mở trang (`index`) | 271 KB (85 KB nén) | 272 KB (84 KB nén) | Kích thước file build |
| JS 3D (`ModelPage`, tải khi mở tab) | 1.036 KB (278 KB nén) | 1.043 KB (277 KB nén) | Kích thước file build |
| Dữ liệu tải dashboard | 298 KB | 300 KB | Tổng body phản hồi, Chrome headless |
| Dữ liệu tải khi mở 3D lần đầu | 4.748 KB (trước khi tối ưu cây) | 2.661 KB | Tổng body phản hồi |
| Thành phần tải | Cây 2.635 KB (6 tệp + `.bin` + `.gltf`) | Cây 498 KB (1 GLB); JS 3D 1.043 KB; sofa, bàn, bàn phụ 0,53 MB; sàn và tường PBR 0,66 MB | Liệt kê tệp tải |
| Bộ nhớ JS heap (sau khi mở 3D) | 14–15 MB | 19 MB | `performance.memory` |
| Khung hình/giây | 6 fps (lần đo trước) | 3 fps và 6 fps (hai lần đo sau) | Chrome headless, SwiftShader (GPU phần mềm) |

**Về FPS:** 3 fps chỉ phản ánh môi trường GPU phần mềm của máy kiểm. Không dùng con số này để nói về hiệu năng người dùng. Mục tiêu 30 fps **chưa được kiểm chứng** trên phần cứng thông thường hay thiết bị di động thật.

**Về tải trang 3D:** lần mở đầu tiên tải khoảng 2,7 MB, giảm từ 4,7 MB sau khi tối ưu cây. Phần còn lại là JS 3D (1,04 MB, nén còn 277 KB), sàn và tường (0,66 MB) và các GLB đồ nội thất.

Số liệu tải đo bằng tổng body phản hồi, có thể lệch vài phần trăm so với công cụ mạng của trình duyệt.

## Thí nghiệm GLB cho cửa và cửa sổ (kết luận: không dùng)

| Câu hỏi | Kết quả đã kiểm |
|---|---|
| Có mô hình CC0 cửa nhà ở trên Poly Haven không? | Không. 522 mô hình, không có cửa nhà ở. |
| Có mô hình CC0 cửa sổ nhà ở không? | Không. Chỉ có cửa cuốn công nghiệp. |
| Có nguồn CC0 khác đáng tin không? | Tìm kiếm web không cho kết quả CC0 kiểm được. Các nguồn có giấy phép không rõ hoặc trả phí, không dùng. |
| Hình học thủ tục hiện tại có thiếu gì rõ ràng không? | Cửa đã có khung, lá cửa, tay nắm. Cửa sổ đã có khung, đố, bệ. Kích thước khớp lỗ tường trong `layout.ts`. |

**Quyết định:** giữ hình học thủ tục cho cửa và cửa sổ. Không thêm tài sản nào trong vòng này, theo mục 9 của brief: không tiếp tục sửa vặt khi thí nghiệm không cho cải thiện rõ.

**Chưa làm:** chụp ảnh cận cảnh cửa và cửa sổ trước và sau. Không có thay đổi hình học trong vòng này nên không có cặp so sánh. Ảnh cận cảnh cần camera riêng trong code 3D, sẽ làm khi có thay đổi cụ thể.

## Gói đánh giá cuối (vòng camera, tường cắt, bàn giao)

Commit cơ sở: `edf17b3`. Commit kết quả: xem mục CI cuối. Mọi ảnh dưới đây chụp từ bản build hiện tại trên trình duyệt thật. Phiên đăng nhập là **route giả lập**, dữ liệu và lệnh đi qua API thật bằng identity phát triển.

### 1. Quyết định kiến trúc
- Hình học thủ tục là mặc định. Blender là thí nghiệm có cờ (ADR 0010).
- Đã kiểm: bản mặc định không tải `door_living_room.glb` (3 lần đo, danh sách tệp tải).
- Đã kiểm: bản build với `VITE_EXPERIMENT_BLENDER_DOOR=true` tải GLB, tổng tải 3D 2.683 KB. Build này để trong thư mục tạm, không phục vụ mặc định.

### 2. Camera: đo khung nhìn
Đo trên 8 góc nhà (không tính mép sàn), khung 1140 × 630 px (tỉ lệ 1,81):

| Góc nhìn | Chiều rộng nhà | Chiều cao nhà | Ghi chú |
|---|---|---|---|
| Cũ (độ cao 46°, phương vị 43°) | 46% | 70% | Chiều cao là giới hạn |
| Mới, màn hình rộng (34°, 32°) | **56%** | 67% | ADR 0011 |
| Điện thoại 390 × 844 | không đổi | không đổi | Giữ góc cũ |

- Mục tiêu 80–90% chiều rộng **chưa đạt** ở tỉ lệ này. Chỉ đạt được nếu giảm lề hoặc đổi tỉ lệ khung (xem ADR 0011, phương án C và đánh đổi).
- Ảnh: `assets/ui-v4/final/01-desktop-3d-clean-truoc-sau.png`, `02-desktop-3d-controls-truoc-sau.png`.

### 3. Tường cắt
- Thay đổi: mặt cắt đầu tường cắt có màu ấm đậm hơn (`#cdbfa9`), vẽ bằng một mặt phẳng mỏng. Không đổi bề dày, không bevel, không texture.
- Đã cân nhắc: bevel (thêm hình học cho mỗi đoạn tường cắt, lợi ích thấp), texture hatch (cần UV và tệp mới), và vật liệu theo từng mặt (R3F không gán gọn). Chọn mặt phẳng vì rẻ và dễ bảo trì.
- **Kết quả trung thực:** thay đổi rất nhẹ. Đầu tường cắt có dải sáng hơn, nhưng chưa tạo được cảm giác mặt cắt rõ ràng. Không claim đạt.
- Ảnh cận cảnh phòng khách và phòng ngủ: `assets/ui-v4/final/05-closeup-*.png`. Vùng cắt gần đúng, không cùng vị trí camera, nên chỉ để tham khảo.

### 4. Dashboard: trạng thái cố định
Dữ liệu thật từ `GET /api/v1/homes/home-demo`, chỉ đổi trường `status` và `observed_at` của khả năng cảm biến, và cố định danh sách lệnh gần đây rỗng. Luồng realtime bị chặn trong fixture, nên badge hiển thị "Đang kết nối trực tiếp" (không phải trạng thái thật).

| Trạng thái | Desktop 1440 | Mobile 390 | Ảnh |
|---|---|---|---|
| Bình thường | 960 px, không có "Cần chú ý" | 1476 px | `dash-desktop-normal.png`, `dash-mobile-normal.png` |
| Cảm biến cũ (2 cảm biến) | 1069 px, có "Cần chú ý (2)" | 1629 px | `dash-desktop-stale.png`, `dash-mobile-stale.png` |

- Thay đổi: dòng cảnh báo chuyển từ lưới hai cột (phòng và trạng thái xếp hai dòng) sang một hàng flex. Trước đó đo được 1251 px trong điều kiện khác (có lịch sử lệnh), không so sánh trực tiếp được.
- **Chưa có cặp trước/sau cùng điều kiện** cho dashboard. Đây là hạn chế.
- Không ẩn cảnh báo. Các trạng thái chờ, cũ, ngoại tuyến vẫn hiển thị.

### 5. Trình duyệt: kiểm tra hồi quy (bản cuối)

| Kiểm tra | Loại phiên | Kết quả |
|---|---|---|
| Ba vai trò, lịch sử (chủ nhà thấy, khách không thấy, không gọi API) | Route giả lập + API thật | Đạt |
| Đăng nhập demo (4 kiểm tra, CSRF, đổi vai trò) | Route giả lập + API thật | 8/8 PASS |
| Chồng chéo nhãn phòng và hotspot, desktop | Route giả lập + API thật | 0 nhãn hiện đè hotspot; 10 hotspot hiện; **1 nhãn bị ẩn** |
| Chồng chéo, mobile | Route giả lập + API thật | 0 nhãn hiện đè; 8 hotspot hiện; 2 thu thành chấm; 1 nhãn ẩn |
| Drawer toàn màn hình nằm trên cảnh | Route giả lập + API thật | Đạt (`elementFromPoint` trả về `drawer__header`) |
| Ảnh 3D mobile toàn màn hình | Route giả lập + API thật | Có ảnh (`12-…`, `13-…` trong `final/single/`) |

- **Hạn chế:** nhãn phòng bị ẩn khi đè hotspot. Với góc nhìn mới, một phòng không có nhãn để bấm trên trang 3D. Phòng vẫn chọn được qua thanh lọc phòng và trang Phòng, nhưng cần quyết định UX nếu muốn nhãn luôn bấm được.
- Tất cả 10 thiết bị vẫn có hotspot hoặc chấm chạm được. Hotspot được kiểm bằng DOM, không kiểm từng thao tác bấm trên lần này.

### 6. Hiệu năng

| Chỉ số | Kết quả | Ghi chú |
|---|---|---|
| Tải 3D lần đầu (mặc định) | **2.667 KB** ở cả 3 lần | Đo cùng phương pháp (tổng body phản hồi, Chrome) |
| Tải có cờ thí nghiệm | 2.683 KB | Build riêng |
| `index` JS | 271.635 B (84.447 B nén) | |
| `ModelPage` JS (3D, lazy) | 1.049.098 B (278.601 B nén) | Tăng 4 KB do bóng tiếp xúc và cắt tường |
| Heap JS (3D) | 15, 15, 18 MB | Dao động, không kết luận hồi quy |
| FPS | 6 | **SwiftShader**, không đại diện cho phần cứng thật |

- Mục 30 fps: **chưa xác nhận**. Hướng dẫn đo trên GPU thật: `HARDWARE_BENCHMARK_V4.md`. Script `web/qa/perf2.mjs` hỗ trợ `GPU_MODE=hardware`.
- Ngân sách 3.500 KB: đạt (2.667 KB).

### 7. Bảng yêu cầu

| Yêu cầu | Trạng thái |
|---|---|
| Hình học thủ tục là mặc định, Blender là thí nghiệm có cờ | **Đã kiểm** (tải và build riêng) |
| ADR cho quyết định kiến trúc và camera | **Đã viết**, trạng thái Proposed (ADR 0010, 0011) |
| Camera: đo khung và tăng chiều rộng nhà | **Đã cải thiện** (46% → 56%). Mục tiêu 80–90% **chưa đạt** |
| Camera: toàn bộ diện tích sàn vẫn thấy | **Đã kiểm** (test: 8 góc nhà và mép sàn trong khung) |
| Tường cắt: mặt cắt rõ hơn | **Chưa đạt rõ** (thay đổi nhẹ, cần duyệt) |
| Cận cảnh phòng khách, phòng ngủ | **Có ảnh**, vùng gần đúng (không cùng camera) |
| Dashboard: trạng thái bình thường và cảm biến cũ | **Có ảnh cố định**, chưa có cặp trước/sau cùng điều kiện |
| Ba vai trò và quyền lịch sử | **Đã kiểm** (route giả lập + API thật) |
| Đăng nhập thật (không giả lập) | **Chờ kiểm trên Render** (chờ production) |
| Mười thiết bị, hotspot, drawer, toàn màn hình | **Đã kiểm** (DOM và trình duyệt, không từng thao tác bấm hết) |
| Nhãn phòng không che điều khiển | **Đã kiểm** nhưng một nhãn bị ẩn (hạn chế UX) |
| FPS ≥ 30 trên phần cứng thật | **Chờ đo** (hướng dẫn đã có) |
| Ảnh so sánh với `edf17b3` | **Đã làm** (desktop, mobile, cận cảnh) |
| Duyệt thẩm mỹ | **Chờ chủ sản phẩm** |
| Triển khai | **Chờ duyệt**, không triển khai |

### 8. Hạn chế và việc còn lại
1. Khung desktop đạt 56% chiều rộng, chưa tới 80–90%. Cần quyết định về tỉ lệ khung hoặc chấp nhận.
2. Tường cắt chưa rõ là mặt cắt kiến trúc. Cần đánh giá trên ảnh.
3. Nhãn phòng bị ẩn khi đè hotspot, một phòng không có nhãn trên trang 3D.
4. Dashboard chưa có cặp trước/sau cùng điều kiện.
5. FPS và heap chỉ đo bằng SwiftShader.
6. Chưa kiểm đăng nhập thật và realtime qua proxy trên Render.

### 9. Kiểm tra sau triển khai (chờ, không thực hiện)
- [ ] Đăng nhập thật ba vai trò (chủ nhà, thành viên, khách).
- [ ] WebSocket kết nối qua proxy, badge "Trực tiếp".
- [ ] `SMARTHOME_ALLOWED_ORIGINS` đúng domain.
- [ ] Trạng thái thiết bị cập nhật realtime sau khi bấm.
- [ ] Khách không thấy lịch sử và không gọi API lịch sử.
- [ ] Cờ đăng nhập demo đúng trạng thái đã duyệt.
- [ ] Bản triển khai không tải `models/experiments/door_living_room.glb`.

## Hoàn thiện tổng thể (vòng cuối V4)

### Quyết định kiến trúc

- Hình học thủ tục là **mặc định**. Cửa Blender chỉ hiện khi build với `VITE_EXPERIMENT_BLENDER_DOOR=true`. Chi tiết trong [ADR 0010](../03_architecture/adr/0010-procedural-apartment-default-blender-experiment.md).
- Bản mặc định không tải GLB thí nghiệm (đo: danh sách tệp tải không có `door_living_room.glb`).
- Giữ lại toàn bộ: script Blender, tệp `.blend`, GLB thí nghiệm, ảnh so sánh, tài liệu quy trình.

### Chẩn đoán cảnh (ảnh thật, trình duyệt, 1440 px)

| Vấn đề | Quan sát trên ảnh | Có sửa không |
|---|---|---|
| Căn nhà chiếm khoảng một phần ba khung | Khung 3D rộng, phần lớn là nền | Không. Lùi camera làm mất hotspot biên; cần thay đổi camera riêng, chưa làm |
| Nền xanh xám lạnh lệch với giao diện ấm | So sánh trước/sau | **Có:** nền đổi sang `#f3efe8` |
| Bóng tiếp xúc gần như không thấy | Dưới sofa, giường chỉ có bóng đổ từ đèn hướng | **Có, nhẹ:** thêm `ContactShadows` vẽ một lần (`frames={1}`), độ mờ 0,35 |
| Tường cắt như tấm mỏng | Đầu tường lộ rõ | Không sửa trong vòng này |
| Cửa phòng khách | Khác biệt rất nhỏ (xem PoC) | Đã đưa về thủ tục làm mặc định |

Ảnh so sánh: `assets/ui-v4/polish/` (trước là `abafc72`, sau là bản polish).

### Số đo (trình duyệt, lặp 3 lần, SwiftShader)

| Chỉ số | Kết quả 3 lần | Ghi chú |
|---|---|---|
| Tải 3D lần đầu | 2.666 KB ở cả 3 lần | So với 2.661 KB (`a8bdca4`) và 2.678 KB (PoC). Chênh do chunk tăng |
| Chunk `ModelPage` | 1.048.533 B (278.573 B nén) | Tăng 3.8 KB so với PoC do `ContactShadows` |
| Tải trang dashboard | 297 KB | |
| Heap JS sau khi mở 3D | 14, 17, 17 MB | Dao động 3 MB, không kết luận hồi quy |
| FPS | 5, 6, 5 | SwiftShader, **không** đại diện cho phần cứng thật |

### Kiểm tra hồi quy

- Typecheck đạt. Vitest 60/60. Ruff đạt. Test tài liệu 195/195.
- Chồng chéo nhãn và hotspot (trình duyệt): desktop 0 nhãn đè, 10 hotspot hiển thị; mobile 0 nhãn hiển thị đè, 8 hotspot hiển thị, 2 hotspot thu chấm, 1 nhãn bị ẩn.
- Ba vai trò (trình duyệt): lịch sử chỉ hiện với chủ nhà và thành viên (xem `roles-history` trước đó).
- Đăng nhập demo (trình duyệt, route giả lập): 4/4 kiểm tra PASS.

### Chưa làm trong vòng này (có chủ đích hoặc không kịp)

- **Dashboard:** chưa đối chiếu layout chuẩn với trạng thái cảm biến cũ. Lần chụp gần nhất có hai cảm biến "Cũ", chiều cao 1307 px. Chưa có ảnh trạng thái bình thường cùng dữ liệu để so.
- **Ảnh cận cảnh phòng ngủ và đăng nhập:** chưa chụp lại trong vòng này.
- **Cận cảnh qua camera riêng:** chưa có. Ảnh cắt từ bản 2x của cùng khung nhìn.
- **Chụp mobile fullscreen và drawer:** dùng bộ `v4shots.mjs` đã có, chưa chạy lại trên bản cuối.

### Kiểm tra trước khi phát hành (chưa thực hiện)

| Hạng mục | Trạng thái |
|---|---|
| Chất lượng kiến trúc 3D | Chờ chủ sản phẩm duyệt. Khác biệt polish nhỏ |
| Dashboard trạng thái bình thường và cũ | Chưa đo đối chiếu |
| Mobile (390 px) | Đã có ảnh và chồng chéo đạt. Chưa kiểm trên máy thật |
| Điều khiển thiết bị (10 thiết bị) | Đã kiểm qua trình duyệt trước đó. Lần này chỉ kiểm chồng chéo |
| Xác thực và phân quyền | Đăng nhập demo đạt. Chưa kiểm đăng nhập thật trên Render |
| Hiệu năng | Đo SwiftShader, chưa đo phần cứng thật. Mục tiêu 30 fps chưa kiểm |
| Tài liệu | Đã cập nhật ADR 0010, giấy phép, quy trình Blender, báo cáo này |
| CI | Xem commit cuối |

### Kiểm tra sau triển khai (chưa thực hiện, dành cho reviewer trên Render)

- [ ] Đăng nhập thật bằng cả ba vai trò.
- [ ] WebSocket kết nối qua proxy, badge "Trực tiếp".
- [ ] `SMARTHOME_ALLOWED_ORIGINS` đúng domain triển khai.
- [ ] Trạng thái thiết bị cập nhật realtime sau khi bấm nút.
- [ ] Khách không thấy mục lịch sử và không gọi API lịch sử.
- [ ] Cờ đăng nhập demo đúng trạng thái đã duyệt.
- [ ] Không có tệp `models/experiments/` được tải trong trình duyệt (xem Network).

## Thí nghiệm Blender cho phòng khách (PoC)

Quy trình: `BLENDER_ASSET_WORKFLOW.md`. Ảnh: `assets/ui-v4/poc/`.

### Chẩn đoán trên đường cơ sở `a8bdca4`

| Vấn đề | Bằng chứng | Ảnh hưởng |
|---|---|---|
| Phòng khách không có cửa sổ | Mã `openingsFor` chỉ đặt cửa sổ trên tường sau; tường sau phòng khách bị cửa chính chiếm | Không có cửa sổ để thử nghiệm trong phòng khách |
| Cửa là hộp phẳng | Cửa thủ tục có cánh, khung, tay nắm một chi tiết | Ít chi tiết, nhưng vẫn đọc được là cửa |
| Tường cắt như tấm mỏng | Tường cắt 1,35 m, đầu tường lộ rõ | Khung không gian thiếu chiều sâu kiến trúc |
| Nội thất đơn giản | Sofa, bàn trà, thảm là GLB; bàn phụ và thảm thủ tục | Mức chi tiết không đồng đều giữa các phòng |
| Ánh sáng đồng đều | Không có bóng tiếp xúc rõ dưới đồ đạc | Thiếu chiều sâu thị giác |

### Thay đổi đã làm

- Cửa phòng khách (cửa chính và cửa thông sang phòng ngủ) dùng GLB Blender thay cho hình học thủ tục.
- Hình học thủ tục vẫn là phương án dự phòng khi GLB đang tải, và vẫn dùng cho mọi cửa khác.
- Đầu khung cửa được ẩn trên tường cắt, giống hành vi cũ.
- Hàm mới `runTouchesFootprint` xác định tường nào thuộc phòng khách, có test.
- Vị trí thiết bị và điểm neo không đổi. Hotspot khóa cửa vẫn ở cùng vị trí.

### Kết quả so sánh (trình duyệt thật, cùng khung nhìn 1440 px và 390 px)

![Cửa phòng khách: trước và sau](assets/ui-v4/poc/01-cua-phong-khach-truoc-sau.png)

![Desktop 3D sạch: trước và sau](assets/ui-v4/poc/02-desktop-3d-sach-truoc-sau.png)

![Mobile 3D sạch: trước và sau](assets/ui-v4/poc/03-mobile-3d-sach-truoc-sau.png)

**Nhận xét trung thực:** khác biệt thị giác rất nhỏ. Cửa Blender có tay nắm rõ hơn một chút, nhưng cảm nhận tổng thể gần như giống nhau. Cửa thủ tục đã đủ thuyết phục ở độ phân giải này.

### Số đo

| Chỉ số | a8bdca4 | Sau PoC | Ghi chú |
|---|---|---|---|
| Tải 3D lần đầu (truyền mạng) | 2.661 KB | 2.678 KB | +17 KB, gồm GLB 16 KB |
| Chunk 3D (`ModelPage`) | 1.043.428 B (277.181 B nén) | 1.044.680 B (277.520 B nén) | Chưa nén gzip tệp GLB riêng |
| Số đỉnh cửa | thủ tục | 552 đỉnh khi render | Blender |
| Heap JS sau khi mở 3D | 15 MB | 18 MB | SwiftShader, một lần đo, chỉ tham khảo |
| Khung hình/giây | 6 fps | 6 fps | SwiftShader, không đại diện cho máy thật |

### Quyết định

Theo brief: khi thí nghiệm không cho cải thiện thị giác đáng kể, giữ phương án bảo trì tốt hơn và nêu lý do.

**Khuyến nghị kỹ thuật:** giữ hình học thủ tục làm mặc định, không mở rộng Blender sang các phòng khác. GLB tăng độ phức tạp của quy trình (script, tệp nguồn, bước xuất) để đổi lấy khác biệt thị giác rất nhỏ.

**Quyết định cần chủ sản phẩm:** giữ nhánh PoC để đánh giá, hay quay lại hình học thủ tục. Nhánh hiện tại giữ cả hai đường, nên việc quay lại chỉ cần đổi một điều kiện trong `Architecture`.

### Giới hạn

- Không có cửa sổ trong phòng khách, nên không thử được cửa sổ trong phòng khách.
- Cửa Blender chưa có texture gỗ vân. Nếu thêm, cần UV và tệp texture có giấy phép.
- Chưa kiểm trên thiết bị thật. FPS chỉ đo bằng SwiftShader.
- Chưa có ảnh cận cảnh chất lượng cao từ camera riêng. Ảnh so sánh cắt từ bản chụp 2x của cùng khung nhìn.

## Tối ưu tài sản cây (lần này)

Công cụ `@gltf-transform/cli` 4.5.1, cài cục bộ trong thư mục tạm. Chi tiết từng bước và cấp trung gian nằm trong `ASSET_LICENSES.md`.

| Chỉ số | Trước | Sau |
|---|---|---|
| Tệp cây trong repo | 6 tệp JPG + `.bin` + `.gltf` (2.635 KB) | 1 tệp `potted_plant_02.glb` (498 KB) |
| Số đỉnh khi render | 209.418 | khoảng 52.000 (25%) |
| Texture | 1k JPG | 512 px WebP |
| Tải trang 3D lần đầu | 4.748 KB | 2.661 KB |

Đánh giá thị giác: cây vẫn nhận ra trong ảnh toàn cảnh. Chưa có ảnh cận cảnh lá để đánh giá riêng.

## Badge "Mất kết nối trực tiếp" (điều tra)

- **Hiện tượng:** trên ảnh V4 và khi chụp lại, badge hiển thị "Mất kết nối trực tiếp" dù giao diện vẫn hoạt động.
- **Nguyên nhân đã xác định:** API cục bộ được khởi động **không** có `SMARTHOME_ALLOWED_ORIGINS` cho cổng xem trước `4173`, nên kết nối WebSocket bị từ chối theo chính sách Origin. Tôi không ghi lại mã từ chối của handshake trong lần này, nên đây là nguyên nhân được xác nhận bằng kết quả khắc phục, không phải bằng nhật ký lỗi.
- **Khắc phục đã kiểm:** khởi động lại API với origin `4173` cho phép. Badge chuyển thành "Trực tiếp", và WebSocket nhận khung snapshot đầu tiên (`home-demo`).
- **Kết luận:** không đổi mã sản phẩm. Trên Render, `SMARTHOME_ALLOWED_ORIGINS` cần đúng với domain triển khai; reviewer cần xác nhận khi kiểm trên Render.
- Đây là kiểm trên môi trường cục bộ với phiên đăng nhập route giả lập và identity phát triển. Không phải kiểm với đăng nhập thật trên Render.

## Kiểm đã làm

- `tsc --noEmit`: đạt.
- `vitest`: 57/57 đạt (trước là 42; thêm test cho camera, neo thiết bị, tường cắt, tên rút gọn).
- Test hồi quy: `cameraViews.test.ts` (góc nhà, hotspot và mép sàn nằm trong khung ở khung dọc và ngang) — đã kiểm là **thất bại khi bỏ đệm sàn** và đạt khi có đệm.
- `vite build`: đạt.
- Test tài liệu (`tests/unit/test_docs.py`): 191/191 đạt.
- `ruff check .`: đạt.
- Trình duyệt, ba vai trò (`roles-history.mjs`): 11/11 kiểm tra đạt. Khách không thấy Lịch sử và không gọi API lịch sử.
- Trình duyệt, đăng nhập demo (`demo-login-ui.mjs`): 8/8 đạt.
- Đèn bật/tắt đổi trạng thái đúng qua API thật.
- Chồng chéo đo bằng DOM (`overlap.mjs`):
  - Desktop: 0 nhãn phòng hiển thị chồng hotspot; 0 hotspot thu thành chấm; 10/10 thiết bị hiển thị.
  - Mobile: 0 nhãn hiển thị chồng hotspot; 1 nhãn bị ẩn do chồng; 2 hotspot thu thành chấm; 10/10 thiết bị còn chạm được.
- Ngăn chi tiết ở chế độ toàn màn hình nằm trên cùng (`elementFromPoint` trả về `drawer__header`).
- Không có lỗi trang trong suốt các lần chụp.
- **Backend không đổi** trong vòng này.

## Giới hạn (quan trọng)

1. **Thẩm mỹ 3D chưa đạt mục tiêu "kiến trúc".** Tường vẫn là hộp với vật liệu PBR đơn giản. Cửa, cửa sổ, rèm vẫn dựng bằng mã, chưa dùng mô hình kiến trúc từ kho tài sản. Không có Blender trên máy này.
2. **Cây giảm còn 25% số đỉnh và texture 512 px.** Lá có thể kém chi tiết khi phóng to; chưa có ảnh cận cảnh để đánh giá.
3. **FPS và bộ nhớ trên thiết bị thật chưa đo.**
4. **Căn hộ trên màn hình dọc vẫn nhỏ** ở chế độ thường. Chế độ toàn màn hình giúp hơn, nhưng vẫn cần duyệt.
5. **Nhãn phòng bị ẩn khi đè hotspot** trên điện thoại. Phòng vẫn chọn được qua thanh lọc và trang Phòng, nhưng người dùng sẽ thấy ít nhãn hơn trong 3D.
6. **Chiều cao desktop tăng** (999 → 1062 px) do tiêu đề nhóm phòng.
7. **Máy nước nóng:** dữ liệu demo đặt thiết bị ở độ cao 2,0 m trong khi bình chỉ cao 1,3 m. Tôi giữ vị trí backend và chỉ đổi điểm neo hiển thị xuống đỉnh bình. Nếu bình thật được treo tường, cần backend hoặc dữ liệu thiết bị phản ánh điều đó.
8. **Tường cắt có chọn lọc nhưng không có cửa sổ ở tường mặt gần.** Cửa sổ chỉ đặt trên hai tường sau; cửa sổ ở tường mặt gần sẽ bị cắt thành khe.
9. Giấy phép CC0 được xác nhận theo trang chính sách và trang tài sản, xem `ASSET_LICENSES.md`.
10. **Chưa phê duyệt.** Chủ sản phẩm phải xem ảnh và duyệt hướng thẩm mỹ trước khi triển khai công khai.

## Việc cần làm tiếp

1. Chủ sản phẩm xem `assets/ui-v4/` (đặc biệt `05b`, `06b`, `12`) và chấm lại theo bốn tiêu chí. Ghi rõ điểm nào vẫn chưa đạt.
2. Nếu cần chi tiết lá cao hơn: dùng bản 1k nén (760 KB) thay cho bản 512 px (498 KB).
3. Thêm mô hình kiến trúc (cửa, cửa sổ, rèm) từ kho CC0 nếu chủ sản phẩm yêu cầu, với giấy phép ghi trong `ASSET_LICENSES.md`.
4. Đo FPS trên máy thông thường và thiết bị di động thật, rồi mới được nêu con số.
5. Reviewer kiểm trên Render: đăng nhập ba vai trò, WebSocket qua proxy, `SMARTHOME_ALLOWED_ORIGINS` đúng domain.
