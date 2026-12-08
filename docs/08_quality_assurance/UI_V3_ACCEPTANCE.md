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

Yêu cầu: ba nút đăng nhập nhanh (Chủ nhà, Thành viên, Khách), đăng nhập thật phía máy chủ, bật bằng cờ demo tường minh, đổi vai trò từ giao diện, và kiểm bảo mật. Bằng chứng PostgreSQL lấy từ CI của GitHub Actions (dịch vụ PostgreSQL 16, `SMARTHOME_REQUIRE_POSTGRES=1`, không bỏ qua test nào).

| # | Yêu cầu | Bằng chứng | Trạng thái |
|---|---|---|---|
| 1 | Đăng nhập demo do máy chủ thực hiện, mật khẩu không rời máy chủ | Test tích hợp `test_each_demo_role_gets_a_real_session_on_the_demo_home` (3 vai trò); bundle web không chứa mật khẩu hay tên biến bí mật; trình duyệt xác nhận không gửi mật khẩu | Đạt (CI) |
| 2 | Xác minh danh tính, vai trò thành viên và phạm vi nhà trước khi cấp phiên | Hàm `scope_violation` kiểm trước khi xác minh mật khẩu và lại trên phiên vừa tạo (thu hồi nếu lệch); test đơn vị 4 trường hợp (danh tính, nhà, vai trò, trường hợp hợp lệ); test tích hợp `test_a_demo_account_with_a_membership_elsewhere_is_refused` | Đạt (CI) |
| 3 | Chạy test PostgreSQL của đăng nhập demo qua CI | Run [48020875795](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/48020875795) trên `d201f0d`: 1339 passed, 0 skipped | Đạt (CI) |
| 4 | Đổi vai trò thu hồi WebSocket của phiên cũ | Test tích hợp `test_role_switch_revokes_the_previous_stream_authorization`: luồng cũ đóng 4401 `SESSION_REVOKED`, phiên mới mở được luồng | Đạt (CI) |
| 5a | Ba vai trò | Đăng nhập cả ba; Khách bị từ chối lệnh `FORBIDDEN_ROLE` và lệnh ở trạng thái `rejected`; Thành viên điều khiển được đèn | Đạt (CI) |
| 5b | CSRF | Đổi vai trò không có `X-CSRF-Token` trả 403 `CSRF_FAILED`; trình duyệt xác nhận gửi đúng CSRF của phiên cũ | Đạt (CI, trình duyệt) |
| 5c | Origin | Đăng nhập demo không có Origin trả 403 `ORIGIN_FORBIDDEN` | Đạt (CI) |
| 5d | Giới hạn tần suất | Test đơn vị: sức chứa bảng bị chặn (hồi quy), hồi phục sau cửa sổ; test tích hợp trả 429 `DEMO_RATE_LIMITED` kèm `Retry-After` | Đạt (CI) |
| 5e | Tắt trên production | Test đơn vị: cấu hình `production` kèm cờ gây lỗi khởi động; cờ tắt thì API trả 404 | Đạt (CI) |
| 6 | Giữ đăng nhập email/mật khẩu | Toàn bộ `test_auth_api.py` trong CI; danh sách route công khai cập nhật có chủ đích | Đạt (CI) |
| 7 | Đổi vai trò xóa dữ liệu theo phiên | `HomeProvider` remount theo CSRF của phiên; ghim tách theo tài khoản | Đạt (trình duyệt, một phần) |
| 8 | Lịch sử lệnh bền vững, chỉ cho chủ nhà và thành viên | `GET /api/v1/homes/{id}/commands` và `GET .../commands/{id}` trả 403 cho khách; test PostgreSQL: lệnh còn sau khi khởi động lại app, khách bị 403, không lộ sang nhà khác; test đơn vị: thứ tự, giới hạn, khách bị 403 | Đạt (CI); giao diện ẩn mục Lịch sử, khối Hoạt động gần đây và không gọi API với khách (trình duyệt, ba vai trò) |
| 8b | Khách không nhận lịch sử lệnh qua realtime | Luồng khách không có `command.updated`, snapshot không có `active_commands` và cảnh báo gắn lệnh; `seq` của luồng khách liền mạch; test đơn vị hub và test truyền vai trò vào hub | Đạt (CI) |
| 2b | Đăng nhập demo chỉ trên nhà mô phỏng thật | `home_is_simulator_only`: nhà có cờ `simulated`, có thiết bị, và mọi thiết bị được phục vụ bởi adapter mô phỏng đang chạy; nhà không đạt trả 403 `DEMO_HOME_NOT_SIMULATED`; test đơn vị 4 trường hợp | Đạt (CI) |
| 3b | Phiên demo không đổi trạng thái dùng chung | Phiên demo bị 403 `DEMO_SESSION_LIMITED` khi mời, sửa, xóa thành viên, đổi hành vi mô phỏng hoặc đổi mật khẩu; vẫn đọc được danh sách thành viên; test tích hợp `test_a_demo_owner_can_read_but_not_change_shared_members_simulator_or_password`; test đơn vị `is_demo_identity` (identity phát triển không phải phiên demo) | Đạt (CI) |
| 9 | Cải thiện 3D | Tường kem ấm, gờ chân tường, khung hình vừa khít mà không cắt hotspot (ảnh `docs/08_quality_assurance/assets/ui-v3/`) | Một phần: vẫn là hình học dựng bằng mã |

Giới hạn còn lại:

- Thành viên đã kiểm trong trình duyệt với route xác thực giả lập; kiểm thực với đăng nhập demo thật chưa làm.
- Kênh realtime của khách được kiểm bằng test đơn vị hub, chưa có test WebSocket đầu cuối trên PostgreSQL cho khách.
- Trình duyệt dùng route xác thực giả lập: không chứng minh luồng đăng nhập thật qua proxy Render.
- Lịch sử lệnh: chủ nhà và thành viên thấy lệnh của cả nhà; khách không thấy. Chủ sản phẩm cần xác nhận thành viên được thấy lệnh của người khác trong nhà.
- Phát hiện ngoài phạm vi: khi chạy thử 60 lệnh liên tiếp trên simulator trong bộ nhớ (không dùng PostgreSQL), 9 lệnh kết thúc `timed_out` sau khoảng 8 giây. Một lệnh được kiểm chi tiết: gateway đã nhận `True`, nhưng trạng thái thiết bị vẫn `False` sau báo cáo của simulator. Nguyên nhân gốc chưa xác định; cần điều tra riêng trước khi xem đường xác minh lệnh là đáng tin cậy.
- Bộ giới hạn tần suất lưu trong bộ nhớ một tiến trình; cần bộ dùng chung nếu chạy nhiều instance.
- Cờ `SMARTHOME_DEMO_LOGIN_ENABLED` **chưa bật** trên Render.

## Việc cần làm tiếp

1. Chủ sản phẩm xem ảnh chụp và chấm lại bốn điểm: thẩm mỹ, mô hình 3D, khả năng sử dụng, điều khiển thiết bị.
2. Nếu chủ sản phẩm yêu cầu 3D tốt hơn: thay tường và sàn bằng vật liệu thật, đồng thời xem lại tài sản đã chọn.
3. Chạy các test PostgreSQL của đăng nhập demo trên môi trường có cơ sở dữ liệu thử.
4. Chỉ khi có duyệt của chủ sản phẩm mới promote V3 lên `deploy/render-demo`.
