# Tổng quan Smart Home Future

> **Tóm tắt.** Dự án cá nhân xây nền điều khiển thiết bị thật có policy, phân quyền và xác minh theo báo cáo, ưu tiên chạy trong nhà. Chưa có khảo sát khách hàng hoặc nghiên cứu đối thủ được xác minh; nhu cầu giảm phân mảnh thiết bị và tránh báo thành công sai là giả thuyết sản phẩm cho chủ nhà pilot.

Người dùng mục tiêu: chủ nhà, thành viên và khách với quyền khác nhau. Hệ thống giải quyết việc điều khiển nhiều hãng nhưng không để UI/AI bỏ qua policy. Kiến trúc modular monolith là một backend chia module rõ; local-first không bảo đảm thiết bị cloud hoạt động khi Internet mất.

Stack: Python3.12, FastAPI, Pydantic, LangGraph prototype, PostgreSQL, pytest/Ruff, Docker/CI. REST là đường gửi lệnh; DeviceGateway giữ HA có thể thay thế. Đã có simulator, state/capability, policy/execution, persistence, auth/RBAC. WebSocket/HA có thiết kế Accepted, chưa code; frontend/3D/AI thật/automation/memory là tương lai.

Mười bộ phận trong [mục lục](../docs/README.md) chia quyền sở hữu tài liệu, không là mười microservice. Mốc: nền Sprint00 → persistence/auth Sprint01 → thiết kế Sprint02 → tổ chức repository → Sprint2A–2D. Kết quả và hạn chế cập nhật ở [status](PROJECT_STATUS.md).

Backlog BA: MARKET_RESEARCH.md, PROBLEM_VALIDATION.md, PRODUCT_POSITIONING.md chỉ tạo khi có nghiên cứu thật, không dựng phỏng vấn hoặc số liệu thị trường. Cải tiến sau P0: automation/conflict, AI memory, diagnostics; không mở scope thương mại hoặc native adapters trong lượt này.

## Kết quả mới S2-01

Nền Sprint 2A đã có hợp đồng sự kiện bất biến và xác minh chống report sớm/cũ/mất hiệu lực; hệ thống vẫn modular monolith, REST là đường điều khiển duy nhất. [Giải thích code](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md), [kết quả QA](sprint-02/QUALITY_REPORT.md). Đây là tiến độ thành phần, P0 vẫn 7/18; realtime transport, HA và xác minh vật lý chưa hoàn tất. Không phát sinh bằng chứng khách hàng/thị trường mới.
