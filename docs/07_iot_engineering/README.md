# IoT Engineering

> **Tóm tắt.** Bộ phận sở hữu tài liệu chuyên môn trong thư mục này; Giám đốc là chủ sản phẩm và người quyết định các thay đổi mục tiêu hoặc rủi ro đáng kể. AI thực hiện công việc theo phạm vi đã giao, không tự tạo phê duyệt con người.

## Trách nhiệm và bàn giao

Nhận mục tiêu từ Quản lý dự án và yêu cầu từ Product/BA; đối chiếu kiến trúc, bảo mật và tiêu chí QA trước thay đổi có ảnh hưởng. Bàn giao contract/tài liệu và bằng chứng cho bộ phận triển khai, QA và DevOps tùy công việc. Review kỹ thuật là đánh giá bằng chứng, khác với phê duyệt của người.

## Tài liệu chính

- [IOT_INTEGRATION.md](IOT_INTEGRATION.md)
- [S2-05_GATEWAY_LIFECYCLE.md](S2-05_GATEWAY_LIFECYCLE.md) — vòng đời gateway, supervisor, secret, endpoint, F12/F13 (S2-05)
- [S2-06_HA_WEBSOCKET_CLIENT.md](S2-06_HA_WEBSOCKET_CLIENT.md) — client giao thức HA, kết nối an toàn, epoch, F14–F16 (S2-06)
- [S2-07_HA_DEVICE_MAPPING.md](S2-07_HA_DEVICE_MAPPING.md) — ánh xạ 8 domain HA, chất lượng dữ liệu, hồ sơ tin cậy, F17–F20, một phần F2/F3 (S2-07)
- [S2-08_HA_DISPATCH_VERIFICATION.md](S2-08_HA_DISPATCH_VERIFICATION.md) — gửi lệnh HA qua allowlist 11 tổ hợp, admission theo capability, xác minh bằng context và ingress, F21–F24 (S2-08, Level A)
- [S2-09_HA_RECONNECT_RECOVERY.md](S2-09_HA_RECONNECT_RECOVERY.md) — điểm truyền thật, hủy lệnh, vô hiệu hóa epoch tức thời (F25–F27), khôi phục lệnh bị gián đoạn, nạp lại hồ sơ tin cậy (S2-09, một phần)

## Trạng thái và bước tiếp

Nguồn trạng thái duy nhất: [báo cáo dự án](../../reports/PROJECT_STATUS.md) và [roadmap](../01_project_management/ROADMAP.md). Sprint1 đã có nền backend; thiết kế Sprint2 đã được duyệt, chưa triển khai. Frontend, HA thật, realtime và AI planner thật vẫn là kế hoạch. Không tạo source frontend rỗng. Bộ phận chỉ hoạt động khi task cần chuyên môn tương ứng; không yêu cầu đủ mười báo cáo cho sửa lỗi nhỏ.

Đọc [quy trình](../../AGENTS.md) trước task mới; cập nhật báo cáo khi có kết quả đáng kể, giữ bằng chứng và giới hạn. Escalate cho Giám đốc khi thay scope/kiến trúc lớn, phát sinh chi phí, thiếu quyền/credential, thao tác phá hủy hoặc rủi ro an toàn chưa xử lý.
