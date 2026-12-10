# Đảm bảo chất lượng

> **Tóm tắt.** Bộ phận sở hữu tài liệu chuyên môn trong thư mục này; Giám đốc là chủ sản phẩm và người quyết định các thay đổi mục tiêu hoặc rủi ro đáng kể. AI thực hiện công việc theo phạm vi đã giao, không tự tạo phê duyệt con người.

## Trách nhiệm và bàn giao

Nhận mục tiêu từ Quản lý dự án và yêu cầu từ Product/BA; đối chiếu kiến trúc, bảo mật và tiêu chí QA trước thay đổi có ảnh hưởng. Bàn giao contract/tài liệu và bằng chứng cho bộ phận triển khai, QA và DevOps tùy công việc. Review kỹ thuật là đánh giá bằng chứng, khác với phê duyệt của người.

## Tài liệu chính

- [SPRINT1_ACCEPTANCE.md](SPRINT1_ACCEPTANCE.md)
- [SPRINT2_ACCEPTANCE.md](SPRINT2_ACCEPTANCE.md)
- [TESTING_STRATEGY.md](TESTING_STRATEGY.md)
- [V5_0_2_AI_QUOTA_VERIFICATION.md](V5_0_2_AI_QUOTA_VERIFICATION.md) — kiểm chứng quyền truy cập và hạn mức AI (V5.0.2), kèm ảnh chụp
- [V5_0_3_CONVERSATION_APPROVAL_VERIFICATION.md](V5_0_3_CONVERSATION_APPROVAL_VERIFICATION.md) — kiểm chứng hội thoại nhiều lượt, tự xác nhận của chủ nhà và trung tâm phê duyệt (V5.0.3), kèm ảnh chụp
- [V5_0_4_DEMO_PARITY_VERIFICATION.md](V5_0_4_DEMO_PARITY_VERIFICATION.md) — kiểm chứng chức năng ngang bằng cho tài khoản demo, cách ly khách và migration 0009; ảnh trong `assets/demo-parity/`.
- [V6_CONVERSATIONAL_VERIFICATION.md](V6_CONVERSATIONAL_VERIFICATION.md) — V6 trợ lý hội thoại: bộ 57 hội thoại, so với V5.0.5 (provider giả), kiểm thử PostgreSQL, giới hạn và chưa có đánh giá mô hình thật.
- [V5_0_5_CONSUMER_UX_VERIFICATION.md](V5_0_5_CONSUMER_UX_VERIFICATION.md) — tinh gọn giao diện tiêu dùng, nhãn trạng thái lệnh, đồng bộ bước kế hoạch; ảnh trước/sau trong `assets/consumer-ux/`.
- [S2-06_HA_LEVEL_B_LAB_PLAN.md](S2-06_HA_LEVEL_B_LAB_PLAN.md) — kế hoạch lab Home Assistant Level B (opt-in, chưa chạy)

## Trạng thái và bước tiếp

Nguồn trạng thái duy nhất: [báo cáo dự án](../../reports/PROJECT_STATUS.md) và [roadmap](../01_project_management/ROADMAP.md). Sprint1 đã có nền backend; thiết kế Sprint2 đã được duyệt, chưa triển khai. Frontend, HA thật, realtime và AI planner thật vẫn là kế hoạch. Không tạo source frontend rỗng. Bộ phận chỉ hoạt động khi task cần chuyên môn tương ứng; không yêu cầu đủ mười báo cáo cho sửa lỗi nhỏ.

Đọc [quy trình](../../AGENTS.md) trước task mới; cập nhật báo cáo khi có kết quả đáng kể, giữ bằng chứng và giới hạn. Escalate cho Giám đốc khi thay scope/kiến trúc lớn, phát sinh chi phí, thiếu quyền/credential, thao tác phá hủy hoặc rủi ro an toàn chưa xử lý.
