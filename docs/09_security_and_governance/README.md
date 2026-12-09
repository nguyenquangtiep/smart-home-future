# Bảo mật và quản trị

> **Tóm tắt.** Bộ phận sở hữu tài liệu chuyên môn trong thư mục này; Giám đốc là chủ sản phẩm và người quyết định các thay đổi mục tiêu hoặc rủi ro đáng kể. AI thực hiện công việc theo phạm vi đã giao, không tự tạo phê duyệt con người.

## Trách nhiệm và bàn giao

Nhận mục tiêu từ Quản lý dự án và yêu cầu từ Product/BA; đối chiếu kiến trúc, bảo mật và tiêu chí QA trước thay đổi có ảnh hưởng. Bàn giao contract/tài liệu và bằng chứng cho bộ phận triển khai, QA và DevOps tùy công việc. Review kỹ thuật là đánh giá bằng chứng, khác với phê duyệt của người.

## Tài liệu chính

- [AI_RISK_REGISTER.md](AI_RISK_REGISTER.md)
- [AI_CONTROL_EVIDENCE.md](AI_CONTROL_EVIDENCE.md)
- [Báo cáo Quản trị Dữ liệu và AI](data-ai-governance/DATA_AI_GOVERNANCE_REPORT.md) (bản Markdown; bản DOCX và PDF cùng thư mục)
- [Bảng điều khiển Quản trị AI (G3)](ai-governance-dashboard/AI_GOVERNANCE_DASHBOARD.md): số liệu vận hành và bằng chứng, chỉ chủ nhà xem
- [AUDIT_REPORT.md](AUDIT_REPORT.md)
- [HARDENING_2026-11.md](HARDENING_2026-11.md)
- [SECURITY_AND_SAFETY.md](SECURITY_AND_SAFETY.md)

## Trạng thái và bước tiếp

Nguồn trạng thái duy nhất: [báo cáo dự án](../../reports/PROJECT_STATUS.md) và [roadmap](../01_project_management/ROADMAP.md). Sprint1 đã có nền backend; thiết kế Sprint2 đã được duyệt, chưa triển khai. Frontend, HA thật, realtime và AI planner thật vẫn là kế hoạch. Không tạo source frontend rỗng. Bộ phận chỉ hoạt động khi task cần chuyên môn tương ứng; không yêu cầu đủ mười báo cáo cho sửa lỗi nhỏ.

Đọc [quy trình](../../AGENTS.md) trước task mới; cập nhật báo cáo khi có kết quả đáng kể, giữ bằng chứng và giới hạn. Escalate cho Giám đốc khi thay scope/kiến trúc lớn, phát sinh chi phí, thiếu quyền/credential, thao tác phá hủy hoặc rủi ro an toàn chưa xử lý.
