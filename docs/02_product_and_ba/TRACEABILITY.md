# Requirement Traceability Matrix

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../03_architecture/SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Chỉ phê duyệt thiết kế, chưa triển khai hoặc nghiệm thu Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. Implementation readiness chờ phê duyệt PR quản trị repository sau PR #3; không tự merge hoặc bắt đầu code.

> **Tóm tắt (2026-11-24, sau Sprint 1).** 23 yêu cầu (16 chức năng, 7 phi chức năng): **10 IMPLEMENTED**,
> **0 PARTIAL**, **10 DESIGNED**, **3 MISSING** (chưa có thiết kế đủ để code). Mọi trạng thái đều có dẫn chứng file hoặc test.
> Cập nhật mỗi khi một task đổi trạng thái.

```mermaid
flowchart LR
    PRD["PRD<br/>FR, NFR"] --> ARCH["Kiến trúc<br/>ARCHITECTURE, ADR"]
    ARCH --> MOD["Module<br/>src/smarthome/..."]
    MOD --> TEST["Test / AC<br/>tests/..., ROADMAP, LLD"]
```
*Hình 1. Mỗi dòng dưới đây đi đủ bốn bước; ô trống nghĩa là chưa có.*

| Trạng thái | Nghĩa |
|---|---|
| ✅ IMPLEMENTED | Có code và test tự động chứng minh |
| ⚠️ PARTIAL | Có code một phần hoặc test chưa phủ hết |
| 📐 DESIGNED | Có thiết kế đủ để code (LLD, ADR hoặc AC trong ROADMAP), chưa có code |
| ❌ MISSING | Chưa có thiết kế đủ chi tiết |

## 1. Yêu cầu chức năng

| ID | Yêu cầu | Kiến trúc | Module | Test / AC | Trạng thái |
|---|---|---|---|---|---|
| FR-01 | Capability theo thiết bị, validate giá trị | ARCH §3, IOT §2 | `domain/capabilities.py`, `domain/models.py` | `test_validate_value`, `test_same_type_devices_may_differ_in_capabilities` | ✅ |
| FR-02 | Trạng thái theo bằng chứng (6 nhãn) | ARCH §4, ADR 0003 | `domain/state.py` | `test_view_*`, `test_pending_keeps_last_confirmed_value`, `test_offline_overrides_everything`, `test_sensor_report_goes_stale` | ✅ |
| FR-03 | Vòng đời lệnh: xác minh, timeout, idempotency | ARCH Hình 4, ADR 0003, HARDENING §2 | `control/execution.py`, `control/commands.py` | `test_success_only_after_matching_report`, `test_report_with_foreign_correlation_does_not_verify`, `test_gap_a_*`, `test_same_key_*`, `test_concurrent_requests_with_same_key_create_one_command` | ✅ |
| FR-04 | Xác nhận phía server, chỉ owner, có hạn, một lần | SECURITY §3 | `control/policy.py`, `ControlService.confirm`, `store.claim` | `test_unlock_waits_for_owner_confirmation`, `test_confirmation_expires`, `test_approval_cannot_be_replayed`, `test_two_processes_confirming_same_command_dispatch_once`, `test_demoted_owner_cannot_approve_a_pending_command` | ✅ MembershipSource động đã có từ Sprint 1; giữ hồi quy Sprint 2 |
| FR-05 | Audit mọi lệnh, chỉ ghi thêm | SECURITY §5, ADR 0002 | `persistence/*`, migration `0001` | `test_audit_records_full_lifecycle`, `test_audit_is_append_only_except_explicit_purge` | ✅ |
| FR-06 | Lưu bền dữ liệu | ADR 0002, ADR 0006 | `persistence/*`, `domain/config.py` | 06a: `test_restart_keeps_history_interrupts_in_flight_and_never_resends`, `test_command_history_survives_app_restart`. 06b: `test_config_store.py`, `test_startup.py`, `test_home_config_validation.py` ([AC-06-1…13](../08_quality_assurance/SPRINT1_ACCEPTANCE.md#ac-06-persistence)) | ✅ |
| FR-07 | Đăng nhập, RBAC theo nhà | ADR 0005 | `auth/*`, `api/security.py`, `api/routes/auth.py`, `api/routes/members.py` | `test_auth_service.py`, `test_auth_api.py`, `test_membership_source.py` ([AC-07-1…20](../08_quality_assurance/SPRINT1_ACCEPTANCE.md#ac-07-authentication-and-rbac)) | ✅ (giới hạn: M-07-1 chưa đo trên máy đích; WebSocket thuộc P0-08) |
| FR-08 | Realtime | ADR 0007 Proposed, [LLD P0-08](../03_architecture/lld/P0-08_REALTIME_WEBSOCKET.md) | `realtime`, WS API dự kiến, chưa có code | [AC-08-1…11, M-08-1…3](../08_quality_assurance/SPRINT2_ACCEPTANCE.md) | 📐 DESIGNED, chưa triển khai/kiểm thử |
| FR-09 | Home Assistant adapter | ADR 0004 Accepted thiết kế, ADR 0009 Proposed, [LLD P0-09](../03_architecture/lld/P0-09_HOME_ASSISTANT.md) | hợp đồng `gateway/base.py` đã có; HA adapter chưa có | [AC-09-1…12, M-09-1…4](../08_quality_assurance/SPRINT2_ACCEPTANCE.md) | 📐 DESIGNED; B chưa kiểm, C PENDING HARDWARE |
| FR-10 | Web dashboard | VISUAL_DESIGN_STANDARD §3 | — | ROADMAP P0-11 | 📐 |
| FR-11 | 3D view + liên kết thiết bị | DIGITAL_TWIN_3D, VISUAL §4 | dữ liệu: `Placement`, `Room.footprint` | ROADMAP P0-12, P0-13 | 📐 |
| FR-12 | Scene | AUTOMATION_ENGINE §1 | — | ROADMAP P0-14; **chưa có** API `plans/scenes`, bảng `scenes` | ❌ |
| FR-13 | AI Agent lập kế hoạch | AI_AGENT_DESIGN | hiện: `agent/` (mẫu, không nối control) | ROADMAP P0-15; **chưa có** hợp đồng tool/plan API | ❌ |
| FR-14 | Automation + conflict engine | AUTOMATION_ENGINE §2–4 | — | ROADMAP P1-01, P1-02 | 📐 |
| FR-15 | AI Memory | AI_AGENT_DESIGN §7 | — | ROADMAP P1-04 | 📐 |
| FR-16 | Energy, diagnostics | — | `CapabilityKind.POWER` có sẵn | ROADMAP P1-05, P1-06 | ❌ |

## 2. Yêu cầu phi chức năng

| ID | Yêu cầu | Kiến trúc | Module | Test / AC | Trạng thái |
|---|---|---|---|---|---|
| NFR-01 | p95 bấm → xác nhận < 2 s (LAN) | ADR 0001 | timestamp trên `CommandRecord` | ROADMAP P0-16; **chưa có** phép đo | 📐 |
| NFR-02 | LLM không chặn điều khiển | ADR 0001, AI_AGENT §8 | — | Chưa có test tải | 📐 |
| NFR-03 | Không báo thành công khi chưa có bằng chứng | ADR 0003 | `control/execution.py` | `test_issue01_*`, `test_gap_a_*`, `test_non_matching_report_keeps_waiting_then_times_out` | ✅ (simulator; **chưa** với thiết bị thật) |
| NFR-04 | Tách dữ liệu giữa các nhà | SECURITY §1 | `api/identity.py`, `device_in_home`, `get_command` | AC-07-10 tham số hóa mọi route HTTP theo nhà, AC-06-3 khóa ngoại; WS tương lai AC-08-2/7/8 | ✅ trong phạm vi Sprint 1; WS chưa triển khai |
| NFR-05 | Mất Internet vẫn điều khiển LAN | ADR 0008 | — | ROADMAP P0-18 | 📐 |
| NFR-06 | 3D ≥ 50 fps | DIGITAL_TWIN §7 | — | ROADMAP P0-12 | 📐 |
| NFR-07 | Không log nội dung tin nhắn, token, mật khẩu | SECURITY §5, LLD P0-07 §8 | `core/logging.py`, access log chỉ path | `test_invoke_does_not_log_message`; mật khẩu/token: LLD AC-07-2 | ✅ |

## 3. Đếm

```mermaid
pie showData title 23 yêu cầu theo trạng thái
    "IMPLEMENTED" : 10
    "PARTIAL" : 0
    "DESIGNED" : 10
    "MISSING" : 3
```
*Hình 2. Nguồn: hai bảng trên. IMPLEMENTED = FR-01…07, NFR-03 (giới hạn: chỉ với simulator), NFR-04, NFR-07. PARTIAL = không có. DESIGNED = FR-08, 09, 10, 11, 14, 15, NFR-01, 02, 05, 06. MISSING = FR-12, 13, 16.*

## 4. Từ yêu cầu tới task Sprint 1 (đã triển khai)

| Yêu cầu | Task | Tiêu chí nghiệm thu | ADR |
|---|---|---|---|
| FR-06 (06b) | S1-02, S1-03, S1-04 | AC-06-1…13 | ADR 0006 ✅ Accepted, đã triển khai |
| FR-07 | S1-01, S1-05…S1-09 | AC-07-1…20 | ADR 0005 ✅ Accepted, đã triển khai |
| NFR-04 | S1-07, S1-08 | AC-07-10, AC-07-11, AC-06-3 | ADR 0005, 0006 ✅ Accepted, đã triển khai |
| NFR-07 | S1-06, S1-07, S1-08 | AC-07-3, AC-07-16 | ADR 0005 ✅ Accepted, đã triển khai |
| FR-04 (hồi quy) | S1-05, S1-08 | AC-07-11, AC-07-20 | ADR 0005 ✅ Accepted, đã triển khai |

Dependency và tiêu chí thoát: [ROADMAP, Sprint 1](../01_project_management/ROADMAP.md#sprint-1-p0-06b-và-p0-07-chốt-thiết-kế-2026-11-23).

## 5. Sprint 2 (thiết kế 2026-12-04)

[SPRINT2_ACCEPTANCE.md](../08_quality_assurance/SPRINT2_ACCEPTANCE.md) là ma trận chi tiết: từng AC/M có yêu cầu nguồn, task, dương/âm/biên,
phương pháp và evidence cần thu. [Review](../03_architecture/SPRINT2_DESIGN_REVIEW.md) có compatibility/risk; [kế hoạch](../01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md)
có phụ thuộc và DoD. FR-08/09 vẫn DESIGNED, không thay số yêu cầu IMPLEMENTED hoặc P0 **7/18**. NFR-03 đã chứng minh với
simulator chưa đồng nghĩa kiểm thiết bị thật; NFR-05 local-first cần phân loại integration local/cloud từng model.


## 6. Truy vết hiệu chỉnh R1–R5

R1 → FR-03/NFR-03 → LLD09 §10 → S2-01/08 → AC-09-6/8.
R2 → FR-02/03/NFR-03 → cùng predicate report/adopt, epoch/generation → AC-09-5/6/8, AC-08-4.
R3 → FR-01/02/09 → ordering/freshness riêng → S2-07/10 → AC-09-3/4/5/12.
R4 → FR-09/NFR-03 → profile từng capability có owner approval → AC-09-10/12 và M-09.
R5 → toàn scope P0-08/09 → kế hoạch §4, mốc2A…2D → toàn AC giữ nguyên, không giảm scope hoặc tăng P0 khỏi7/18.
Tất cả là hiệu chỉnh thiết kế, chưa được review độc lập/triển khai/kiểm chứng HA hoặc vật lý.

## S2-01 — cập nhật thực thi

**Cập nhật S2-01 — 2026-12-04:** Đã triển khai hợp đồng sự kiện bất biến, evidence gate, candidate/epoch/generation, capture sink và preload command có giới hạn. Chưa có hub, WebSocket endpoint hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending. AGENTS.md là quy trình tự chủ hiện hành; các yêu cầu duyệt thủ công thường lệ trước đây chỉ còn giá trị lịch sử, không chặn công việc đã được giao.

[Hồ sơ source, luồng dữ liệu, test và bàn giao](../05_backend/S2-01_EVIDENCE_EVENTS.md). FR-02/03/08 và NFR-03/04/07 có bằng chứng thành phần qua AC-08-1/2/3/4/9 và AC-09-1/4/5/6/8; chưa đóng toàn bộ yêu cầu. Query PG không đổi schema; không có migration, auth hay endpoint mới.

## S2-02 — cập nhật thực thi

**Cập nhật S2-02 — 2026-12-04:** Đã triển khai projection theo nhà, Event Hub có giới hạn (attach nguyên tử, queue count/byte/in-flight, quota, reset stream khi mất capture, hydrate từ preload có giới hạn, stale timer, hết hạn xác nhận, vòng đời cảnh báo). Chưa có WebSocket route/auth (S2-03/04) hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

[Hồ sơ source, luồng dữ liệu, test và bàn giao](../05_backend/S2-02_REALTIME_EVENT_HUB.md). AC-08-2/3/4/6/9/10 có thêm bằng chứng thành phần (projection, attach, queue, cleanup); AC-08-1/5/7/8/11 còn chờ transport/auth. Không có migration, dependency, endpoint hay thay đổi REST. Finding F1 của review S2-01 đã xử lý; F2/F3 chuyển thành regression bắt buộc cho S2-07/S2-09.

## S2-04 — cập nhật thực thi

**Cập nhật S2-04 — 2026-12-06:** Đã triển khai endpoint stream sản xuất `/api/v1/homes/{home_id}/stream` (`api/routes/stream.py`): snapshot trước rồi sự kiện FIFO dạng JSON text frame; một sender, một receiver và hai bộ chờ đóng (quyền, subscription); timeout gửi 2 s; hủy lần gửi đang dở khi mất quyền (F7); giới hạn bắt tay 16 cùng lúc/5 s và 20 lần/phút/IP (tối đa 1.024 IP, TTL 120 s); biến `SMARTHOME_REALTIME_*` có kiểm tra khi khởi động; server production `smarthome.api.server` (websockets-sansio, ping 20 s/pong 10 s, tắt nén, inbound 4 KiB); harness client `realtime/client.py`. Sửa nền F8–F11: thu hồi trong lúc bắt tay, sức chứa authorization khi bắt tay đồng thời, kết quả kiểm lại muộn, kiểm lại người duyệt sau claim. Mã đóng 1008/1009/1011/1012/1013/4401 đã kiểm trên uvicorn thật; regression PostgreSQL cục bộ 815 passed. M-08-1/2/3 chưa đo; P0 vẫn **7/18**. S2-03 đã merge qua PR #8 (`67dea62`, CI main 47610782417, 712 test PostgreSQL).

[Hồ sơ source, sơ đồ, test và bàn giao](../05_backend/S2-04_WEBSOCKET_DELIVERY.md). Bằng chứng uvicorn là xác minh transport trên một máy, không thay đo LAN/máy đích (S2-11).

## S2-05 — cập nhật thực thi

**Cập nhật S2-05 — 2026-12-06:** Đã triển khai vòng đời gateway có quản lý (`gateway/lifecycle.py`): `ManagedGateway` (`start`/`wait_ready`/`stop`) tách khỏi `DeviceGateway`, state machine theo LLD P0-09 §3 không cho báo `READY` khi chưa qua `SNAPSHOTTING`; `GatewaySupervisor` dựng gateway theo `gateway_connections.kind` trong DB (không theo `SMARTHOME_DEVICE_GATEWAY`), không dựng/đọc secret/mở mạng cho gateway tắt, start tối đa 4 cùng lúc trong một ngân sách đồng bộ chung 30 s, chỉ cho gửi lệnh tới gateway `READY`/`DEGRADED` (`GATEWAY_UNAVAILABLE`), dừng mỗi gateway đúng một lần có hạn; resolver secret chính xác (`gateway/secrets.py`, chỉ `SMARTHOME_HA_TOKEN`, một secret một gateway); chính sách URL/host/mạng/TLS và hợp đồng pin địa chỉ cho S2-06 (`gateway/endpoint.py`); gateway HA hợp lệ vẫn fail-closed `ADAPTER_NOT_IMPLEMENTED`, không fallback simulator; simulator có vòng đời thật. F12 (rò CommandStore khi mở ConfigStore lỗi) và F13 (đóng kết nối dưới câu lệnh worker đang chạy, callback muộn mở lại kết nối) đã tái hiện bằng test trên code cũ và sửa bằng `AsyncExitStack` cùng đóng-khi-rảnh trong store PostgreSQL. Chưa có client giao thức HA, chưa thử HA thật hay phần cứng; P0 vẫn **7/18**.

[Hồ sơ source, sơ đồ, test và bàn giao](../07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md). Bằng chứng là Level A (cấu hình, gateway giả, PostgreSQL thật); không thay Level B/C.

## S2-06 — cập nhật thực thi

**Cập nhật S2-06 — 2026-12-06:** Đã triển khai client giao thức WebSocket của Home Assistant (`gateway/ha/`): mỗi lần kết nối phân giải và kiểm lại địa chỉ, tự mở socket tới IP đã kiểm, TLS kiểm theo tên host cấu hình, không proxy, không redirect, một deadline kết nối 5 s; xác thực `auth_required → auth → auth_ok` (5 s mỗi bước); một vòng nhận duy nhất với `RequestRegistry` theo epoch (id từ 1, tối đa 64); `subscribe_events` trước `get_states`, buffer sự kiện trong lúc đồng bộ, snapshot đã kiểm (≤ 5 000 entity) bàn giao cho sổ ghi trạng thái thô chưa đáng tin; hàng đợi báo cáo riêng (1 024 sự kiện, 4 MiB chung); ping 20 s/pong 10 s; backoff full jitter tối đa 60 s, ≤ 6 lần/phút, reset sau 60 s READY. F14 (đích plaintext phải đều là loopback), F15 (mọi task có chủ) và F16 (trạng thái `FAILED` cho lỗi nghiêm trọng lúc khởi động và lúc chạy) đã sửa. Gateway HA vẫn **không gửi lệnh** (`commands_enabled=False`) cho tới mapping S2-07; bằng chứng là Level A (server giả loopback, chứng chỉ tổng hợp); Level B/C chưa chạy; P0 vẫn **7/18**.

[Hồ sơ source, sơ đồ, test và bàn giao](../07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md). Bằng chứng Level A không thay Level B/C.

## S2-07 — cập nhật thực thi

**Cập nhật S2-07 — 2026-12-06:** Đã triển khai ánh xạ trạng thái Home Assistant (`gateway/ha/mapping.py`, `profiles.py`, `sink.py`): tập con an toàn của 8 domain trong LLD P0-09 §6; capability hiệu lực = đã cấu hình ∩ entity hỗ trợ ∩ mapper đã cài; kiểm kiểu chặt, số hữu hạn, không kẹp, đổi đơn vị tường minh (°F→°C, kW→W, độ sáng 0–255→%). Snapshot chỉ khôi phục kết nối, không tạo quan sát; chỉ giá trị thay đổi mới được báo, có `observed_at` = revision HA. Hồ sơ tin cậy mặc định không tin, `assumed_state=true` luôn chặn tin cậy, hồ sơ test không nạp được ngoài môi trường test. Đã sửa F17–F20 và phần mapping của F2/F3. `commands_enabled` vẫn `False` (dispatch là S2-08). Bằng chứng Level A.

[Hồ sơ ánh xạ, ma trận 8 domain, sơ đồ, test và bàn giao](../07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md). Bằng chứng Level A không thay Level B/C.

## Cập nhật S2-09 — 2026-12-07

FR-03/FR-09 (HA): bằng chứng S2-09 là Level A. AC-09-2/3/8/9/11 và AC-08-5/10 là PARTIAL. Chi tiết: [S2-09](../07_iot_engineering/S2-09_HA_RECONNECT_RECOVERY.md).

## Cập nhật S2-10 — 2026-12-07 (PARTIAL)

| Yêu cầu | Tiêu chí | File | Kiểm thử | Trạng thái |
|---|---|---|---|---|
| FR-03/09 | AC-09-7 | `control/execution.py`, `gateway/ha/gateway.py` | `tests/integration/test_s2_10_approver_authority_ha.py` | PARTIAL — A |
| FR-09 | AC-09-12 | `lab/ha-level-b/` | `lab/ha-level-b/test_ha_level_b_smoke.py` (bỏ qua nếu không opt-in) | PARTIAL — A; B BLOCKED; C PENDING HARDWARE |
