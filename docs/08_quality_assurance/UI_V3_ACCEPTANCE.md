# Bằng chứng kiểm thử giao diện V3

## Tóm tắt

Tài liệu ghi lại kết quả kiểm V3 trên nhánh `ui/redesign-v3`: phần tương tác thiết bị, giảm nhiễu kỹ thuật, dashboard hằng ngày, phân quyền bật/tắt và sơ đồ 3D có đồ nội thất thật.

**Trạng thái: chưa được chấp nhận.** Kiểm chức năng và kiểm trình duyệt đạt, nhưng chủ sản phẩm chưa duyệt thẩm mỹ và khả năng sử dụng. V3 không được đưa lên `deploy/render-demo` cho đến khi chủ sản phẩm duyệt. `main` không bị thay đổi.

Ngày kiểm: 2026-12-08. Môi trường: API cục bộ (identity phát triển, origin kiểm thử), Vite dev server, Chrome thật qua Playwright. Đăng nhập được stub phía trình duyệt, như ở V2.

## Kết quả kiểm P0 (tương tác và nhiễu kỹ thuật)

| # | Kiểm tra | Kết quả |
|---|---|---|
| 1 | Dashboard không hiện định danh mô hình (`sim-*`) | Đạt |
| 2 | Không hiện nhà sản xuất "Simulator" | Đạt |
| 3 | Không có nhãn "Giả lập" lặp trên thẻ thiết bị | Đạt (0 nhãn) |
| 4 | Thông báo demo toàn cục xuất hiện đúng 1 lần | Đạt |
| 5 | Mở chi tiết thiết bị ở cuối trang: vị trí cuộn không đổi | Đạt (320 → 320) |
| 6 | Ngăn chi tiết trên desktop nằm trong khung nhìn, không cần cuộn | Đạt (x=1060, cao 900) |
| 7 | Phím Escape đóng ngăn chi tiết | Đạt |
| 8 | Chủ nhà bật/tắt đèn trực tiếp trên thẻ | Đạt |
| 9 | Thành viên có công tắc cho thiết bị rủi ro thấp | Đạt (10 công tắc) |
| 10 | Khóa cửa không có công tắc trực tiếp | Đạt |
| 11 | Khách không có công tắc nào | Đạt |
| 12 | Mobile: không tràn ngang trên dashboard và trang 3D | Đạt (0 px) |
| 13 | Mobile: bottom sheet neo đáy, cao tối đa 85% màn hình | Đạt |
| 14 | Mobile: nội dung sheet cuộn nội bộ | Đạt |
| 15 | Mobile: nút đóng đủ vùng chạm 44 px | Đạt sau khi sửa (trước đó 36 px) |
| 16 | Mobile: mở thiết bị giữ nguyên vị trí cuộn trang | Đạt (500 → 500) |
| 17 | Không lỗi trang (page error) | Đạt |

Ghi chú về mục 15: lần kiểm đầu cho thấy nút đóng 36 px, dưới vùng chạm 44 px của dự án. Đã nâng lên 44 px. Bảng kiểm đầy đủ là một script tạm trong scratchpad, không nằm trong repo; lần chạy sau khi sửa đạt 19/19 mục.

## Kiểm mã

| Lệnh | Kết quả |
|---|---|
| `npx tsc --noEmit` (web) | Đạt |
| `npx vitest run` (web) | 42/42 đạt |
| `npx vite build` (web) | Đạt |
| `python -m pytest tests/unit/test_docs.py` | 185/185 đạt |

## Ảnh chụp

Lưu tại `docs/08_quality_assurance/assets/ui-v3/`:

1. `01-desktop-dashboard.png`: tổng quan desktop 1440 px.
2. `02-desktop-drawer.png`: ngăn chi tiết thiết bị bên phải.
3. `03-desktop-3d-page.png`: trang Mô hình 3D.
4. `04-3d-top-view.png`: căn hộ nhìn từ trên, cho thấy bố cục đồ nội thất.
5. `05-mobile-dashboard.png`: tổng quan mobile 390 px.
6. `06-mobile-bottom-sheet.png`: bottom sheet trên mobile.
7. `07-mobile-3d-page.png`: trang 3D trên mobile.

## Giới hạn đã biết

- **Thẩm mỹ 3D còn yếu.** Tường, sàn và cửa vẫn là hình học dựng bằng mã. Chỉ đồ nội thất dùng GLB. Chủ sản phẩm có thể đánh giá là chưa đạt mục tiêu "3D chất lượng cao".
- **Chưa kiểm đăng nhập thật, PostgreSQL và Render.**
- **Chưa kiểm WebSocket trong bộ V3.** Realtime đã kiểm ở V2 cho chủ nhà; V3 chưa kiểm lại.
- **Chưa kiểm trên thiết bị di động thật**, chỉ mô phỏng chiều rộng 390 px.
- **Giấy phép tài sản** xác nhận theo chính sách CC0 của Poly Haven, chưa đối chiếu từng trang. Xem [ASSET_LICENSES](../04_ui_ux_and_frontend/ASSET_LICENSES.md).
- **Lịch sử lệnh chỉ gồm lệnh của phiên hiện tại**, như ở V2. Chưa có endpoint liệt kê lệnh toàn nhà.

## Việc cần làm tiếp

1. Chủ sản phẩm xem ảnh chụp và chấm lại bốn điểm: thẩm mỹ, mô hình 3D, khả năng sử dụng, điều khiển thiết bị.
2. Nếu chủ sản phẩm yêu cầu 3D tốt hơn: thay tường và sàn bằng vật liệu thật, đồng thời xem lại tài sản đã chọn.
3. Chỉ khi có duyệt của chủ sản phẩm mới promote V3 lên `deploy/render-demo`.
