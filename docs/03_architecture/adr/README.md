# Architecture Decision Records

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Chỉ phê duyệt thiết kế, chưa triển khai hoặc nghiệm thu Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. Implementation readiness chờ phê duyệt PR quản trị repository sau PR #3; không tự merge hoặc bắt đầu code.

> **Tóm tắt (2026-12-04).** 9 ADR: 8 **Accepted** (0001…0007 và 0009), 1 **Proposed** (0008). ADR0007/0009 được chuyển trạng thái theo phê duyệt chính thức D1–D7 của Giám đốc tại commit review763aa558. ADR0009 thay riêng transport của0004; HA adapter chưa triển khai. ADR0005/0006 đã triển khai Sprint1.
> Lập trong [Design Review 2026-11](../DESIGN_REVIEW_2026-11.md).

| ADR | Quyết định | Trạng thái | Bằng chứng / chặn task |
|---|---|---|---|
| [0001](0001-modular-monolith-single-instance.md) | Monolith có module, một tiến trình, một instance mỗi DB | ✅ Accepted | `persistence/postgres.py` (advisory lock), `api/main.py` |
| [0002](0002-postgresql-versioned-sql-migrations.md) | PostgreSQL + migration SQL có phiên bản, không Alembic | ✅ Accepted | `persistence/migrate.py`, `migrations/0001_*` |
| [0003](0003-evidence-based-command-verification.md) | Thành công chỉ khi có bằng chứng từ thiết bị | ✅ Accepted | `control/execution.py` (`_verification`) |
| [0004](0004-home-assistant-integration-layer.md) | Home Assistant WebSocket là lớp tích hợp IoT | 📐 Accepted (thiết kế) | Chặn P0-09 |
| [0005](0005-session-auth-csrf.md) | Đăng nhập: session phía server, cookie HttpOnly, CSRF token, Argon2id | ✅ Accepted (2026-11-23, đã triển khai Sprint 1) | P0-07 (S1-01, S1-05…S1-09) |
| [0006](0006-home-configuration-source-of-truth.md) | Cấu hình nhà lưu trong Postgres; YAML chỉ để nhập/xuất | ✅ Accepted (2026-11-23, đã triển khai Sprint 1) | P0-06b, P0-07, P0-10 (S1-02…S1-04) |
| [0007](0007-realtime-websocket-per-home.md) | Realtime: WebSocket theo nhà, snapshot + sự kiện | **Accepted 2026-12-04** | D1/D2/D5 đã duyệt; chưa triển khai P0-08 |
| [0008](0008-local-deployment-topology.md) | Triển khai: một máy trong LAN, Compose, reverse proxy TLS, NTP | 📝 Proposed | Chặn P0-17 |
| [0009](0009-ha-transport-evidence-boundary.md) | WSS cho HA và chất lượng bằng chứng tổng quát; thay riêng transport của 0004 | **Accepted 2026-12-04** | D3/D4/D7 đã duyệt; partial supersession transport 0004, chưa triển khai |
| [0010](0010-procedural-apartment-default-blender-experiment.md) | Căn hộ 3D: hình học thủ tục là mặc định, Blender là thí nghiệm có cờ build | ✅ Accepted | 2026-12-08 |
| [0011](0011-wide-viewport-camera-orbit.md) | Khung camera 3D: góc phẳng hơn trên màn hình rộng | ✅ Accepted | 2026-12-08 |
| [0012](0012-demo-visitor-group.md) | Nhóm khách demo: chức năng ngang bằng tài khoản thật, cách ly giữa khách | 🟡 Proposed | `auth/demo_login.py`, `control/policy.py` (`binding_of`), `migrations/0009_*`, `tests/integration/test_demo_parity_pg.py` |
| [0013](0013-conversational-contract.md) | Hợp đồng phản hồi hội thoại; bỏ luật mục tiêu cố định; mô hình được hỏi cho nhu cầu chung | 🟡 Proposed | `agent/router.py`, `agent/plan.py`, `agent/planner.py`, `agent/grounding.py`, `eval/datasets/conversation_vi_v6.jsonl` |
| [0014](0014-hybrid-llm-agent-tool-calling.md) | Nền tảng Hybrid LLM Agent: hợp đồng gọi công cụ không phụ thuộc nhà cung cấp, công cụ chỉ đọc, công cụ đề xuất và vòng lặp có giới hạn | 🟡 Proposed (triển khai cục bộ) | `agent/tool_contract.py`, `agent/tool_registry.py`, `agent/tool_loop.py`, `agent/planner.py`, `tests/unit/test_agent_tool_calling.py` |
| [0015](0015-semantic-intent-and-dynamic-planning.md) | Ý định ngữ nghĩa có cấu trúc (khung ý định qua công cụ chỉ đọc), phân giải xác định theo dữ liệu tươi, cổng xác nhận theo rủi ro thay cho cổng từ vựng | 🟢 Accepted locally (mô hình giả lập; hiểu ngữ nghĩa thật chưa kiểm chứng) | `agent/intent.py`, `agent/resolver.py`, `agent/gate.py`, `agent/tool_registry.py`, `agent/planner.py`, `tests/unit/test_intent_resolution_6b.py` |
| [0016](0016-conversation-context-working-memory.md) | Bộ nhớ ngắn hạn của hội thoại: thời hạn trượt 30 phút trong ngữ cảnh đã ký, không tạo kho trạng thái phía máy chủ, ưu tiên yêu cầu hiện tại, tách trạng thái đề xuất/thực thi/xác minh, cô lập theo người dùng và hộ |
| [0018](0018-ai-governance-release-gates.md) | Quản trị AI: dấu vân tay prompt (không lưu nội dung), phiên bản bộ dữ liệu không giả tạo, cổng phát hành có máy kiểm với bốn trạng thái PASS, FAIL, UNVERIFIED, NOT_APPLICABLE, tách chấp nhận cục bộ khỏi đủ điều kiện phát hành (Phase 6E) | Đã triển khai cục bộ; PostgreSQL 0014 chưa kiểm chứng | `agent/planner.py`, `persistence/migrations/0014*`, `eval/scripts/release_gate.py`, `eval/release_gates.json`, `PHASE_6E_RELEASE_GATE_REPORT.md` |

Mẫu: Bối cảnh (có dẫn chứng) → Phương án → Quyết định → Hệ quả → Khi nào xem lại. Đổi quyết định đã Accepted bằng ADR
mới thay thế, không sửa ADR cũ.
