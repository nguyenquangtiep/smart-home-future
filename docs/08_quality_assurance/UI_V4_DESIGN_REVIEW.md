# Đánh giá thiết kế V4 (ui/redesign-v4)

Ngày: 2026-12-08. Cơ sở: commit `beaf72d` (V3 đã kiểm chức năng, là mốc ổn định). Trạng thái: **bản làm việc, chưa được chủ sản phẩm phê duyệt thẩm mỹ. Chưa triển khai công khai.**

## Tóm tắt điều hành

V4 sửa các nhận xét của reviewer trên ảnh V3: dashboard giống quản trị hơn là ứng dụng nhà thông minh, panel cảnh báo trống chiếm chỗ, mục yêu thích lặp lại, mobile có sáu ô chỉ số lớn, tường 3D quá cao che nội thất, và hotspot mobile chồng nhau. Các thay đổi chính:

- Bảng màu mới: nền kem ấm, thẻ trắng, xanh rừng làm màu nhấn, hổ phách chỉ dùng cho đèn đang bật.
- Dashboard: một dòng tóm tắt thay cho sáu ô; cảnh báo chỉ hiện khi có; thiết bị yêu thích ở đầu trang và không lặp trong lưới "Thiết bị khác"; mobile hiển thị hai cột.
- 3D: tường, cửa sổ và cửa ra vào được cắt ở 1,35 m (kiểu mặt cắt nhà búp bê). Hotspot hiển thị 30 px, vùng chạm vẫn 44 px. Khung hình dọc lùi ra để thấy trọn căn hộ.
- Hiệu năng: tải trang 3D khi người dùng mở lần đầu (lazy loading). Dashboard tải nhẹ hơn nhiều.

**Chưa làm:** tài sản kiến trúc GLB từ Blender, vật liệu PBR thật, và đo FPS trên phần cứng thường. Phần 3D vẫn là hình học dựng bằng mã, với cải thiện mang tính bố cục chứ không phải đổi chất lượng hình ảnh. Xem mục "Giới hạn".

## Nhận xét của reviewer và thay đổi tương ứng

| Nhận xét trên V3 | Thay đổi trong V4 | Bằng chứng |
|---|---|---|
| Giao diện giống bảng quản trị chung chung | Bảng màu kem, xanh rừng, hổ phách; thẻ ít viền, bo góc 14 px; biểu tượng và chữ đồng nhất | `01-desktop-dashboard-1440.png` |
| Panel "Cần chú ý" trống chiếm chỗ | Panel chỉ hiện khi có thiết bị cần xem, thành dải cảnh báo nhạt | `01`, `02` |
| Thiết bị yêu thích lặp trong lưới đầy đủ | Lưới "Thiết bị khác" loại trừ mục yêu thích | `01`, `02` |
| Mobile có sáu ô chỉ số lớn | Một dòng tóm tắt; cảnh báo chỉ khi có | `02-mobile-dashboard-390.png` |
| Mobile mỗi hàng một thẻ lớn | Lưới hai cột, thẻ gọn hơn, icon 30 px | `02` |
| Cuộn quá nhiều | Trang desktop cao 999 px (V3 khoảng 1220 px); yêu thích nằm trên nếp gấp | `01`, `02` |
| Tường 3D cao che nội thất | Cắt tường ở 1,35 m; cửa sổ và cửa cắt cùng độ cao | `05-desktop-3d.png`, `07-room-focus.png` |
| Hotspot mobile chồng nhau, sát mép | Hiển thị 30 px, vùng chạm 44 px; cả 10 hotspot nằm trong khung nhìn 390 px | `06-mobile-3d.png` |
| Căn hộ bị cắt trên màn hình dọc | Khung dọc lùi ra 25%; căn hộ hiện đủ | `06` |
| Thiếu trạng thái đèn bật/tắt rõ | Đèn bật: nền hổ phách nhạt, icon hổ phách, công tắc xanh rừng. Đèn tắt: nền trắng | `09-light-state-before.png`, `10-light-state-after.png` |

Ghi chú UX phát hiện khi chụp: dòng "Đã gửi, chờ xác nhận" còn sót sau khi thiết bị đã đổi trạng thái. V4 xóa ghi chú khi trạng thái thiết bị thay đổi.

## Ảnh chụp

Thư mục: `docs/08_quality_assurance/assets/ui-v4/` (chụp trên bản build production, Chrome headless, dữ liệu demo qua API thật, phiên đăng nhập là route giả lập như các lần kiểm trước).

| Tệp | Nội dung |
|---|---|
| `01-desktop-dashboard-1440.png` | Dashboard desktop 1440 px |
| `02-mobile-dashboard-390.png` | Dashboard mobile 390 px |
| `03-desktop-drawer.png` | Ngăn chi tiết thiết bị, desktop |
| `04-mobile-bottom-sheet.png` | Bottom sheet, mobile |
| `05-desktop-3d.png` | Mô hình 3D, toàn cảnh, desktop |
| `06-mobile-3d.png` | Mô hình 3D, mobile |
| `07-room-focus.png` | Chọn phòng ngủ |
| `08-top-view.png` | Nhìn từ trên |
| `09-light-state-before.png`, `10-light-state-after.png` | Đèn tắt rồi bật |
| `11-quick-login.png` | Màn hình đăng nhập và đăng nhập nhanh |

Cần chủ sản phẩm xem trực tiếp ảnh và chấm lại. Không dùng kiểm tra chức năng thay cho duyệt thẩm mỹ.

## Hiệu năng (đo trên bản production `vite preview`)

| Chỉ số | Trước lazy loading (bản V4 tải 3D cùng bundle) | Sau lazy loading | Cách đo |
|---|---|---|---|
| JS khi tải trang | 1.304 KB (358 KB nén) | 271 KB (85 KB nén) | Kích thước file build |
| 3D (tải khi mở tab) | nằm trong bundle chính | 1.036 KB (278 KB nén), tải theo yêu cầu | Kích thước chunk |
| Dữ liệu tải dashboard | 2.450 KB | 298 KB | Tổng body phản hồi, Chrome headless |
| Dữ liệu tải khi mở 3D lần đầu | 0 (đã nằm trong bundle) | 2.156 KB | Tổng body phản hồi |
| Bộ nhớ JS heap (sau khi mở 3D) | 17 MB | 14–15 MB | `performance.memory` |
| Khung hình/giây | — | 6 fps | Chrome headless, GPU phần mềm (SwiftShader) |

**Về FPS:** con số 6 fps chỉ phản ánh môi trường GPU phần mềm của máy kiểm, không đại diện cho máy người dùng. Mục tiêu 30 fps **chưa được kiểm chứng** trên phần cứng thông thường. Cần đo trên máy thật trước khi nêu bất kỳ con số nào về FPS.

So sánh được thực hiện giữa hai bản cùng mã giao diện, khác nhau ở việc nạp 3D. Số liệu tải đo bằng tổng body phản hồi, có thể lệch vài phần trăm so với đo bằng công cụ mạng của trình duyệt.

## Kiểm đã làm

- `tsc --noEmit`, `vitest` 42/42, `vite build`: đạt.
- Kịch bản trình duyệt ba vai trò: 11/11 kiểm tra đạt (khách không thấy Lịch sử và không gọi API lịch sử; thành viên và chủ nhà thấy và gọi được).
- Kịch bản đăng nhập demo: 8/8 đạt.
- Đèn bật/tắt: đổi trạng thái đúng qua API thật (`succeeded`, đúng giá trị).
- Hotspot mobile: 10/10 nằm trong khung nhìn; kích thước hiển thị 30 px.
- Không có lỗi trang trong suốt các lần chụp.
- Backend không đổi trong V4.

## Giới hạn (quan trọng)

1. **Chưa làm phần 3D kiến trúc mà reviewer yêu cầu.** Không có Blender trên máy này, nên chưa xuất được GLB kiến trúc, chưa có vật liệu PBR thật (sàn gỗ, tường sơn, kính, rèm), chưa làm ánh sáng môi trường (HDRI) và bóng tiếp xúc. Tường, cửa và sàn vẫn là hình học dựng bằng mã. Chất lượng hình ảnh 3D **chưa đạt** mục tiêu của reviewer; đây là việc cần làm tiếp và cần được chủ sản phẩm chấp nhận hướng đi.
2. **Căn hộ trên màn hình dọc khá nhỏ.** Để thấy đủ nhà, khung hình bị lùi xa; hotspot dày đặc ở giữa. Chưa có giải pháp tối ưu cho điện thoại (ví dụ trang 3D toàn màn hình).
3. **Phòng được chọn vẫn có hotspot sát mép khung** (ảnh `07`). Chưa tinh chỉnh khung hình theo từng phòng.
4. **FPS và hiệu năng trên thiết bị thật chưa đo.**
5. **Không có tài sản mới** nên không phát sinh giấy phép mới; `ASSET_LICENSES.md` không đổi.
6. **Chưa phê duyệt.** Chủ sản phẩm phải xem ảnh và duyệt hướng thẩm mỹ trước khi triển khai công khai.

## Việc cần làm tiếp

1. Chủ sản phẩm xem `assets/ui-v4/` và so với V3; nêu rõ điểm nào vẫn chưa đạt.
2. Nếu hướng được chấp nhận: thực hiện phần 3D kiến trúc (Blender hoặc tài sản CC0 từ Poly Haven/ambientCG, vật liệu PBR, ánh sáng môi trường) trên nhánh riêng, ghi giấy phép từng tài sản.
3. Đo FPS và bộ nhớ trên máy thông thường và máy di động thật.
