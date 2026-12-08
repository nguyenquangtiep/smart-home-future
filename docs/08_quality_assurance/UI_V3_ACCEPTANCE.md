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

## Checklist đăng nhập demo nhanh

Yêu cầu bổ sung của chủ sản phẩm: ba nút đăng nhập nhanh (Chủ nhà, Thành viên, Khách), đăng nhập thật phía máy chủ, bật bằng cờ demo tường minh, đổi vai trò từ giao diện, và kiểm bảo mật. Trạng thái dưới đây ghi những gì đã chạy; cột "Chưa chạy" nêu rõ phần còn thiếu.

| # | Yêu cầu | Bằng chứng đã chạy | Chưa chạy / giới hạn | Trạng thái |
|---|---|---|---|---|
| 1 | Đăng nhập demo do máy chủ thực hiện, mật khẩu không rời máy chủ | Bundle web không chứa mật khẩu hoặc tên biến bí mật; trình duyệt xác nhận đăng nhập nhanh không gửi mật khẩu và không gửi CSRF khi chưa có phiên | Chưa chạy đăng nhập thật với PostgreSQL | Một phần |
| 2 | Chỉ bật khi có cờ tường minh, mặc định tắt | Test đơn vị: mặc định tắt; `demo-options` rỗng khi tắt; API trả 404 khi tắt (test tích hợp) | Test tích hợp cần PostgreSQL | Một phần |
| 3 | Từ chối ở production | Test đơn vị: cấu hình `production` + cờ bật gây `ConfigError` khi khởi động | — | Đạt |
| 4 | Không bỏ qua xác thực, RBAC, CSRF, Origin | Middleware: đăng nhập demo cần Origin; đổi vai trò khi có phiên cần CSRF (test tích hợp `test_switching_role_revokes_the_previous_session_and_needs_csrf`) | Test tích hợp chưa chạy | Một phần |
| 5 | Chỉ ba tài khoản synthetic trên nhà giả lập | Mã chỉ ánh xạ ba `user-*@demo.invalid`; tài khoản có quyền ở nhà khác bị từ chối (test tích hợp) | Test tích hợp chưa chạy | Một phần |
| 6 | Giới hạn tần suất | Test đơn vị: giới hạn theo địa chỉ, hồi phục sau cửa sổ; test tích hợp trả 429 kèm `Retry-After` | Giới hạn chỉ trong một tiến trình | Một phần |
| 7 | Giữ đăng nhập email/mật khẩu | Test `test_auth_api.py` có cập nhật danh sách route công khai; không đổi luồng đăng nhập | Chưa chạy (cần PostgreSQL) | Một phần |
| 8 | Đổi vai trò: thu hồi phiên cũ, xóa dữ liệu theo phiên, nối lại WebSocket bằng phiên mới | Giao diện: `HomeProvider` remount theo CSRF token của phiên (đóng socket cũ); ghim theo tài khoản; trình duyệt xác nhận gửi CSRF của phiên cũ và đổi vai trò | Máy chủ thu hồi phiên và WebSocket chưa kiểm; kết nối WebSocket mới không kiểm trong trình duyệt (cần cookie thật) | Một phần |
| 9 | Kiểm cả ba vai trò | Trình duyệt: đăng nhập Khách, chuyển sang Chủ nhà, 8/8 kiểm tra đạt; test tích hợp có Thành viên điều khiển được đèn và Khách bị `FORBIDDEN_ROLE` | Thành viên chưa kiểm trong trình duyệt; test tích hợp chưa chạy | Một phần |
| 10 | Khách không điều khiển được thiết bị | Trình duyệt: không có công tắc trên thẻ; test tích hợp: lệnh của Khách trả 403 `FORBIDDEN_ROLE` | Test tích hợp chưa chạy | Một phần |

Kết quả kiểm đã chạy trong phiên này:

- Test đơn vị: 937 đạt, 1 bỏ qua (chỉ chạy trên POSIX). Gồm test mới `tests/unit/test_demo_login.py` và cập nhật danh sách route công khai trong `test_s2_ws_security.py`.
- Test tích hợp PostgreSQL: 13 test mới trong `tests/integration/test_demo_login_api.py` và một test cập nhật trong `test_auth_api.py`. Chúng được thu thập (collect) được nhưng **chưa chạy**, vì môi trường này không có `SMARTHOME_TEST_DATABASE_URL`. Không tìm hoặc dùng thông tin đăng nhập cơ sở dữ liệu để chạy chúng.
- Lint (`ruff check`, `ruff format --check`): đạt.
- Trình duyệt, với route xác thực được chặn và giả lập: 8/8 kiểm tra đạt (ảnh `login-quick-demo.png`, `guest-demo-session.png`). Đây chỉ là kiểm tra giao diện và hợp đồng HTTP, không chứng minh máy chủ thật.

Ghi chú về thu hồi WebSocket: máy chủ gọi `ws_auth.session_revoked` cho phiên cũ ngay khi đổi vai trò. Đường này nằm trong mã và chưa có test riêng.

Việc còn lại trước khi coi mục này là đạt: chạy các test PostgreSQL trên máy có cơ sở dữ liệu thử; kiểm trình duyệt với đăng nhập thật và WebSocket; kiểm thành viên trong trình duyệt. Cờ `SMARTHOME_DEMO_LOGIN_ENABLED` **chưa bật** trên Render; việc bật cần chủ sản phẩm xác nhận.

## Việc cần làm tiếp

1. Chủ sản phẩm xem ảnh chụp và chấm lại bốn điểm: thẩm mỹ, mô hình 3D, khả năng sử dụng, điều khiển thiết bị.
2. Nếu chủ sản phẩm yêu cầu 3D tốt hơn: thay tường và sàn bằng vật liệu thật, đồng thời xem lại tài sản đã chọn.
3. Chạy các test PostgreSQL của đăng nhập demo trên môi trường có cơ sở dữ liệu thử.
4. Chỉ khi có duyệt của chủ sản phẩm mới promote V3 lên `deploy/render-demo`.
