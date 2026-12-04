# Kiến trúc

> **Tóm tắt.** Bộ phận sở hữu tài liệu chuyên môn trong thư mục này; Giám đốc là chủ sản phẩm và người quyết định các thay đổi mục tiêu hoặc rủi ro đáng kể. AI thực hiện công việc theo phạm vi đã giao, không tự tạo phê duyệt con người.

## Trách nhiệm và bàn giao

Nhận mục tiêu từ Quản lý dự án và yêu cầu từ Product/BA; đối chiếu kiến trúc, bảo mật và tiêu chí QA trước thay đổi có ảnh hưởng. Bàn giao contract/tài liệu và bằng chứng cho bộ phận triển khai, QA và DevOps tùy công việc. Review kỹ thuật là đánh giá bằng chứng, khác với phê duyệt của người.

## Tài liệu chính

- [0001-modular-monolith-single-instance.md](adr/0001-modular-monolith-single-instance.md)
- [0002-postgresql-versioned-sql-migrations.md](adr/0002-postgresql-versioned-sql-migrations.md)
- [0003-evidence-based-command-verification.md](adr/0003-evidence-based-command-verification.md)
- [0004-home-assistant-integration-layer.md](adr/0004-home-assistant-integration-layer.md)
- [0005-session-auth-csrf.md](adr/0005-session-auth-csrf.md)
- [0006-home-configuration-source-of-truth.md](adr/0006-home-configuration-source-of-truth.md)
- [0007-realtime-websocket-per-home.md](adr/0007-realtime-websocket-per-home.md)
- [0008-local-deployment-topology.md](adr/0008-local-deployment-topology.md)
- [0009-ha-transport-evidence-boundary.md](adr/0009-ha-transport-evidence-boundary.md)
- [README.md](adr/README.md)
- [ARCHITECTURE.md](ARCHITECTURE.md)
- [DESIGN_REVIEW_2026-11.md](DESIGN_REVIEW_2026-11.md)
- [P0-06_PERSISTENCE.md](lld/P0-06_PERSISTENCE.md)
- [P0-07_AUTH_RBAC.md](lld/P0-07_AUTH_RBAC.md)
- [P0-08_REALTIME_WEBSOCKET.md](lld/P0-08_REALTIME_WEBSOCKET.md)
- [P0-09_HOME_ASSISTANT.md](lld/P0-09_HOME_ASSISTANT.md)
- [SPRINT2_DESIGN_REVIEW.md](SPRINT2_DESIGN_REVIEW.md)

## Trạng thái và bước tiếp

Nguồn trạng thái duy nhất: [báo cáo dự án](../../reports/PROJECT_STATUS.md) và [roadmap](../01_project_management/ROADMAP.md). Sprint1 đã có nền backend; thiết kế Sprint2 đã được duyệt, chưa triển khai. Frontend, HA thật, realtime và AI planner thật vẫn là kế hoạch. Không tạo source frontend rỗng. Bộ phận chỉ hoạt động khi task cần chuyên môn tương ứng; không yêu cầu đủ mười báo cáo cho sửa lỗi nhỏ.

Đọc [quy trình](../../AGENTS.md) trước task mới; cập nhật báo cáo khi có kết quả đáng kể, giữ bằng chứng và giới hạn. Escalate cho Giám đốc khi thay scope/kiến trúc lớn, phát sinh chi phí, thiếu quyền/credential, thao tác phá hủy hoặc rủi ro an toàn chưa xử lý.
