# Báo cáo bộ phận — Thiết kế và tổ chức tài liệu

## Quản lý dự án — Project Manager

Mục tiêu: chuyển từ nhiều gate thủ công sang tự chủ có bằng chứng trong phạm vi được giao. Đã lập manifest51 records,49 moves và điểm đọc điều hành; không tăng P0 khỏi7/18. Đầu vào là chỉ đạo Giám đốc, PR3 và lịch sử repository; đầu ra giao các bộ phận theo README và handoff trong AGENTS. Rủi ro: báo cáo thủ công bị hiểu là dữ liệu trực tiếp; giải pháp là ghi ngày/baseline và liên kết evidence. Tiếp theo Sprint2A sau tích hợp; không cần routine approval mới.

## Product/BA — Business Analyst

Đã gom vision/PRD/scope/traceability về một bộ phận, giữ FR/NFR và đường truy vết AC. Chưa có customer interview hoặc market research xác minh; ba deliverable nghiên cứu nằm backlog, không tạo dữ liệu giả. Scope sản phẩm không đổi. Đầu ra giao Architecture/QA, đề xuất kiểm pain point bằng nghiên cứu thật khi có work package.

## Architecture — Principal Architect

Giữ một bản mỗi ADR/LLD, ID và lịch sử phê duyệt ổn định. ADR0007/0009 Accepted;0008 Proposed;0009 chỉ thay plaintext transport của0004. R1–R5 resolved ở thiết kế, runtime chưa chứng minh. Chỉ di chuyển và sửa links/navigation, không thay contract runtime. Handoff: đọc LLD evidence trước S2-01/08; scope/kiến trúc lớn vẫn escalation.

## Backend, IoT và Security

Backend kiểm source/API/DB/migration không đổi; tài liệu API/DB có bộ phận riêng. IoT nhận mapping và profile contracts nhưng chưa điều khiển HA/thiết bị; thiếu hardware/credential không được che bằng mock PASS. Security giữ session/RBAC/CSRF, policy, runtime safety và quyền chủ dự án duyệt profile vật lý. Secret không đưa vào report; GitHub human-review không được giả tạo. Bằng chứng mới là diff và regression, không physical verification. Tiếp theo backend triển khai evidence contracts bằng simulator; IoT lab chỉ khi đủ môi trường và điều kiện an toàn.

## QA và DevOps

QA mở rộng discovery sang reports/ và AGENTS, SVG tìm đệ quy dưới docs, thêm manifest/discovery regression không bỏ test cũ. DevOps giữ CI/Docker runtime, renderer khám phá cả reports tự động theo script; không đổi workflow deployment. Lỗi dự kiến là link/anchor hoặc tài sản mất sau relocation; kiểm toàn cây và manifest, CI Linux bổ sung kiểm môi trường khác. Kết quả cuối ở QUALITY_REPORT, không lấy số baseline làm số migration. PR chỉ tích hợp khi required checks đạt, không admin bypass.

## Frontend và AI nâng cao — OUT OF SCOPE

Không triển khai UI/3D/planner/automation/memory. Chỉ chuyển tài liệu và giữ nguồn học; không frontend source rỗng. Prototype agent và eval cũ giữ nguyên. Không có yêu cầu mua sắm hoặc thay mục tiêu sản phẩm cần Giám đốc quyết định ở lượt này.

> **Tóm tắt.** R1–R5 resolved ở thiết kế; D1–D7 approved; production chưa bắt đầu. 2A/2B/2C/2D đều NOT IMPLEMENTED. Baseline tham chiếu: `763aa558,085cdd5,31f23cb`. Đây là tổng hợp từ bằng chứng repository, không dựng hồ sơ phê duyệt còn thiếu.

Nguồn: [nhật ký](../../docs/01_project_management/IMPLEMENTATION_LOG.md), [nghiệm thu Sprint1](../../docs/08_quality_assurance/SPRINT1_ACCEPTANCE.md), [review Sprint2](../../docs/03_architecture/SPRINT2_DESIGN_REVIEW.md), [kế hoạch](../../docs/01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md). Hồ sơ riêng từng task không có trong nguồn được coi là chưa có thông tin, không suy diễn hoàn tất.

PM điều phối scope; Architecture sở hữu contract; Backend thực hiện nền; QA kiểm test; Security review quyền/evidence; DevOps kiểm CI/Docker; IoT thiết kế HA nhưng chưa physical validation. Frontend/AI nâng cao OUT OF SCOPE ở lượt tổ chức, không tạo báo cáo triển khai giả. Đầu ra là tài liệu và evidence liên kết; dữ liệu đi theo REST→control→gateway, còn lượt migration chỉ thay đường dẫn tài liệu. Lỗi link do relocation được sửa tương đối và kiểm toàn cây; không đổi production để vượt test.

Giới hạn: chưa đo máy đích, chưa kiểm HA/thiết bị thật; các đề xuất của AI không phải human approval. Bước tiếp theo theo [status](../PROJECT_STATUS.md). Báo cáo cuối migration/test/CI được bổ sung khi có kết quả thực, không lấy số baseline làm kết quả mới.
