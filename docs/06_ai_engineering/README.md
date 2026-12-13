# AI Engineering

> **Tóm tắt.** Bộ phận sở hữu tài liệu chuyên môn trong thư mục này; Giám đốc là chủ sản phẩm và người quyết định các thay đổi mục tiêu hoặc rủi ro đáng kể. AI thực hiện công việc theo phạm vi đã giao, không tự tạo phê duyệt con người.

## Trách nhiệm và bàn giao

Nhận mục tiêu từ Quản lý dự án và yêu cầu từ Product/BA; đối chiếu kiến trúc, bảo mật và tiêu chí QA trước thay đổi có ảnh hưởng. Bàn giao contract/tài liệu và bằng chứng cho bộ phận triển khai, QA và DevOps tùy công việc. Review kỹ thuật là đánh giá bằng chứng, khác với phê duyệt của người.

## Tài liệu chính

- [AI_AGENT_DESIGN.md](AI_AGENT_DESIGN.md)
- [agent-api.md](api/agent-api.md)
- [AUTOMATION_ENGINE.md](AUTOMATION_ENGINE.md)
- [AI_EVALUATION.md](AI_EVALUATION.md)
- [AI_ACCESS_AND_QUOTA.md](AI_ACCESS_AND_QUOTA.md) — quyền truy cập và hạn mức AI (V5.0.2): sổ hạn mức PostgreSQL, AI cho phiên dùng thử chỉ trên bộ giả lập, cấp tài khoản riêng, công tắc tắt khẩn cấp

## Trạng thái và bước tiếp

Nguồn trạng thái duy nhất: [báo cáo dự án](../../reports/PROJECT_STATUS.md) và [roadmap](../01_project_management/ROADMAP.md). Sprint1 đã có nền backend; thiết kế Sprint2 đã được duyệt, chưa triển khai. Frontend, HA thật, realtime và AI planner thật vẫn là kế hoạch. Không tạo source frontend rỗng. Bộ phận chỉ hoạt động khi task cần chuyên môn tương ứng; không yêu cầu đủ mười báo cáo cho sửa lỗi nhỏ.

Đọc [quy trình](../../AGENTS.md) trước task mới; cập nhật báo cáo khi có kết quả đáng kể, giữ bằng chứng và giới hạn. Escalate cho Giám đốc khi thay scope/kiến trúc lớn, phát sinh chi phí, thiếu quyền/credential, thao tác phá hủy hoặc rủi ro an toàn chưa xử lý.

- [Phase 6A: kiểm kê kiến trúc AI và đề xuất triển khai](PHASE_6A_AI_ARCHITECTURE_INVENTORY.md): đã triển khai cục bộ (mục 9).
- [Phase 6A: kiểm chứng nhà cung cấp LLM thật (runbook)](PHASE_6A_REAL_PROVIDER_VALIDATION.md): chưa chạy, cần khóa được ủy quyền.
- [Phase 6B: đề xuất hiểu ý định ngữ nghĩa và đa thiết bị](PHASE_6B_PROPOSAL.md): đề xuất, chưa triển khai.
