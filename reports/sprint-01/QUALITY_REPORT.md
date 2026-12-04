# Báo cáo chất lượng — Persistence và Authentication

> **Tóm tắt.** Cấu hình nhà bền, session/auth/RBAC; 456 test baseline. M-07-1 chờ máy đích. Baseline tham chiếu: `5cdb65af61f30a02c4a8866e6973bb06a8fa55d8`. Đây là tổng hợp từ bằng chứng repository, không dựng hồ sơ phê duyệt còn thiếu.

Nguồn: [nhật ký](../../docs/01_project_management/IMPLEMENTATION_LOG.md), [nghiệm thu Sprint1](../../docs/08_quality_assurance/SPRINT1_ACCEPTANCE.md), [review Sprint2](../../docs/03_architecture/SPRINT2_DESIGN_REVIEW.md), [kế hoạch](../../docs/01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md). Hồ sơ riêng từng task không có trong nguồn được coi là chưa có thông tin, không suy diễn hoàn tất.

PM điều phối scope; Architecture sở hữu contract; Backend thực hiện nền; QA kiểm test; Security review quyền/evidence; DevOps kiểm CI/Docker; IoT thiết kế HA nhưng chưa physical validation. Frontend/AI nâng cao OUT OF SCOPE ở lượt tổ chức, không tạo báo cáo triển khai giả. Đầu ra là tài liệu và evidence liên kết; dữ liệu đi theo REST→control→gateway, còn lượt migration chỉ thay đường dẫn tài liệu. Lỗi link do relocation được sửa tương đối và kiểm toàn cây; không đổi production để vượt test.

Giới hạn: chưa đo máy đích, chưa kiểm HA/thiết bị thật; các đề xuất của AI không phải human approval. Bước tiếp theo theo [status](../PROJECT_STATUS.md). Báo cáo cuối migration/test/CI được bổ sung khi có kết quả thực, không lấy số baseline làm kết quả mới.
