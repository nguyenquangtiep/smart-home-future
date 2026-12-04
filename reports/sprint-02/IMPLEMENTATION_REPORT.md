# Báo cáo thực hiện — Thiết kế và tổ chức tài liệu

## Lượt tái tổ chức repository

Trước: tài liệu nằm phẳng trong docs/, ADR/LLD/API/assets chia theo loại, báo cáo chưa tập trung. Sau: mười thư mục bộ phận với README, docs/README và reports gồm tổng quan/status/walkthrough/decision register/learning guide cùng bốn báo cáo mỗi sprint. Manifest lưu owner/classification/dependencies cho từng file gốc; git mv giữ lịch sử. Relocator resolve link theo thư mục cũ, ánh xạ destination rồi tính relative path từ vị trí mới; URL commit-specific không đổi.

Không sửa production để đáp ứng tổ chức bộ phận. Tests và renderer mở rộng discovery thay vì bỏ tài liệu đã chuyển. Lỗi tham chiếu được kiểm toàn cây và regression manifest; SVG giữ bytes gốc. Hướng dẫn cài đặt gốc còn trong README. Policy AGENTS mới phân biệt review kỹ thuật, escalation cần người và routine work tự chủ. Bằng chứng test thực và limitation xem QUALITY_REPORT; bước sau khi merge là S2-01 của Sprint2A, không triển khai trong PR này.

> **Tóm tắt.** R1–R5 resolved ở thiết kế; D1–D7 approved; production chưa bắt đầu. 2A/2B/2C/2D đều NOT IMPLEMENTED. Baseline tham chiếu: `763aa558,085cdd5,31f23cb`. Đây là tổng hợp từ bằng chứng repository, không dựng hồ sơ phê duyệt còn thiếu.

Nguồn: [nhật ký](../../docs/01_project_management/IMPLEMENTATION_LOG.md), [nghiệm thu Sprint1](../../docs/08_quality_assurance/SPRINT1_ACCEPTANCE.md), [review Sprint2](../../docs/03_architecture/SPRINT2_DESIGN_REVIEW.md), [kế hoạch](../../docs/01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md). Hồ sơ riêng từng task không có trong nguồn được coi là chưa có thông tin, không suy diễn hoàn tất.

PM điều phối scope; Architecture sở hữu contract; Backend thực hiện nền; QA kiểm test; Security review quyền/evidence; DevOps kiểm CI/Docker; IoT thiết kế HA nhưng chưa physical validation. Frontend/AI nâng cao OUT OF SCOPE ở lượt tổ chức, không tạo báo cáo triển khai giả. Đầu ra là tài liệu và evidence liên kết; dữ liệu đi theo REST→control→gateway, còn lượt migration chỉ thay đường dẫn tài liệu. Lỗi link do relocation được sửa tương đối và kiểm toàn cây; không đổi production để vượt test.

Giới hạn: chưa đo máy đích, chưa kiểm HA/thiết bị thật; các đề xuất của AI không phải human approval. Bước tiếp theo theo [status](../PROJECT_STATUS.md). Báo cáo cuối migration/test/CI được bổ sung khi có kết quả thực, không lấy số baseline làm kết quả mới.
