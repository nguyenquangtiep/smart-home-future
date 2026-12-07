# Báo cáo thực hiện — Thiết kế và tổ chức tài liệu

> **Hiện hành S2-02 — 2026-12-04:** Projection và Event Hub có giới hạn đã có code và kiểm thử trên nhánh `feat/s2-02-realtime-event-hub`; xem phần S2-02 phía dưới. P0 vẫn 7/18.

> **Trước đó, S2-01 — 2026-12-04:** Nền evidence/events đã có code và kiểm thử; P0 vẫn 7/18. Xem phần S2-01 phía dưới và [QUALITY_REPORT](QUALITY_REPORT.md). Các đoạn thiết kế/migration cũ được giữ như lịch sử, không phải trạng thái hiện tại.

## Hồ sơ lịch sử trước S2-01

## Lượt tái tổ chức repository

Trước: tài liệu nằm phẳng trong docs/, ADR/LLD/API/assets chia theo loại, báo cáo chưa tập trung. Sau: mười thư mục bộ phận với README, docs/README và reports gồm tổng quan/status/walkthrough/decision register/learning guide cùng bốn báo cáo mỗi sprint. Manifest lưu owner/classification/dependencies cho từng file gốc; git mv giữ lịch sử. Relocator resolve link theo thư mục cũ, ánh xạ destination rồi tính relative path từ vị trí mới; URL commit-specific không đổi.

Không sửa production để đáp ứng tổ chức bộ phận. Tests và renderer mở rộng discovery thay vì bỏ tài liệu đã chuyển. Lỗi tham chiếu được kiểm toàn cây và regression manifest; SVG giữ bytes gốc. Hướng dẫn cài đặt gốc còn trong README. Policy AGENTS mới phân biệt review kỹ thuật, escalation cần người và routine work tự chủ. Bằng chứng test thực và limitation xem QUALITY_REPORT; bước sau khi merge là S2-01 của Sprint2A, không triển khai trong PR này.

> **Tóm tắt.** R1–R5 resolved ở thiết kế; D1–D7 approved; production chưa bắt đầu. 2A/2B/2C/2D đều NOT IMPLEMENTED. Baseline tham chiếu: `763aa558,085cdd5,31f23cb`. Đây là tổng hợp từ bằng chứng repository, không dựng hồ sơ phê duyệt còn thiếu.

Nguồn: [nhật ký](../../docs/01_project_management/IMPLEMENTATION_LOG.md), [nghiệm thu Sprint1](../../docs/08_quality_assurance/SPRINT1_ACCEPTANCE.md), [review Sprint2](../../docs/03_architecture/SPRINT2_DESIGN_REVIEW.md), [kế hoạch](../../docs/01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md). Hồ sơ riêng từng task không có trong nguồn được coi là chưa có thông tin, không suy diễn hoàn tất.

PM điều phối scope; Architecture sở hữu contract; Backend thực hiện nền; QA kiểm test; Security review quyền/evidence; DevOps kiểm CI/Docker; IoT thiết kế HA nhưng chưa physical validation. Frontend/AI nâng cao OUT OF SCOPE ở lượt tổ chức, không tạo báo cáo triển khai giả. Đầu ra là tài liệu và evidence liên kết; dữ liệu đi theo REST→control→gateway, còn lượt migration chỉ thay đường dẫn tài liệu. Lỗi link do relocation được sửa tương đối và kiểm toàn cây; không đổi production để vượt test.

Giới hạn: chưa đo máy đích, chưa kiểm HA/thiết bị thật; các đề xuất của AI không phải human approval. Bước tiếp theo theo [status](../PROJECT_STATUS.md). Báo cáo cuối migration/test/CI được bổ sung khi có kết quả thực, không lấy số baseline làm kết quả mới.

## S2-01 — hợp đồng evidence/events đã có code

Sau PR #5, hook `_invalidate` được hoàn thiện để capture mọi thiết bị bị thay đổi quality khi gateway epoch đổi, kể cả nhánh report trả sớm. Regression mới kiểm đủ tập device ID và quality untrusted trong payload bất biến. Đây là sửa tính đầy đủ của capture cho S2-01, chưa phải fan-out S2-02; kết quả ở QUALITY_REPORT.

Baseline `83f1cc5c9995d6597d3e28297a369ed775225679`, nhánh `feat/s2-01-evidence-event-contracts`. Pending trước save trước đây có thể nhận nhầm report bên ngoài; adopt từ retained observation có thể dùng lại bằng chứng đã hỏng. Nay gate chưa mở cho đến boundary sau commit; predicate chung kiểm receipt/revision/deadline/epoch/generation/profile/quality/value/context, consume trước await. Simulator giữ source simulated, real report thiếu bằng chứng bị chặn.

Các file chính: domain/evidence.py và state.py; gateway/base.py, dispatch.py, simulator.py; control/events.py và execution.py; realtime/contracts.py; persistence/base.py, memory.py, postgres.py. Không có migration hoặc dependency mới, REST/auth/RBAC/policy không đổi đường gọi. Preload query giới hạn theo home/status, overflow rõ ràng. Capture sao chép public allowlist, không giữ CommandRecord mutable.

[Hồ sơ chi tiết](../../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) chứa dữ liệu vào/ra, ba sequence diagram, race, failure và test theo tên thực. Lần regression đầu phát hiện timezone từ PG và fixture timeout cũ chưa tính dispatch+verify; đã chuẩn hóa UTC khi capture và đặt dispatch budget nhỏ trong fixture, giữ assertion. Không nới schema hoặc bỏ test. Bàn giao S2-02: projection/attach/queue/bytes/alerts/resync; chưa hub, WS, HA networking hoặc hardware.

## S2-02 — projection và Event Hub đã có code

**Vì sao:** S2-01 capture bản công khai nhưng chưa có nơi nhận; dashboard/3D cần snapshot rồi thay đổi theo thứ tự, và phải biết khi bị lệch. **Cách làm:** hub đồng bộ trên một event loop, projection chỉ giữ trạng thái hiện tại, mọi mất mát buộc resnapshot. **Luồng dữ liệu:** `ControlService` mutation → `CapturedEvent` → `EventHub.capture` (generation, ownership, projection, `seq`, tuần tự hóa một lần) → `Subscription` từng kết nối; khởi động: recover → resync → reconcile → hydrate (preload có giới hạn, so revision, `adopt_awaiting` + `rebuild`) → scheduler.

**File:** mới `realtime/limits.py`, `queue.py`, `projection.py`, `alerts.py`, `hub.py`, `service.py`; sửa có giới hạn `control/execution.py` (điểm đọc đồng bộ, `adopt_awaiting`, `expire_due_confirmations`, cảnh báo lưu trữ, ghi nhớ lưu thất bại), `bootstrap.py`, `api/main.py`. Không migration, dependency, endpoint hay thay đổi REST/auth/RBAC/policy.

**Test:** 51 ca mới (33 hub, 15 service, 3 startup gồm 2 PostgreSQL). **Kết quả:** xem [QUALITY_REPORT](QUALITY_REPORT.md). **Sửa trong quá trình làm:** fixture giữ đồng hồ UTC cố định làm báo cáo lệnh trùng thời điểm seed và bị quy tắc equal-time vô hiệu hóa — sửa fixture, không đổi production; rà soát phát hiện `check()` không thử lại `REBUILD_FAILED` — đã sửa kèm assertion; dựng cảnh báo lưu trữ được bọc để không thể ném lỗi trong đường lưu best effort.

**Giới hạn:** chưa transport/auth, chưa biến môi trường realtime, `GATEWAY_OFFLINE` chưa có nguồn, lệnh gián đoạn lúc khởi động chưa sinh `COMMAND_UNVERIFIED`, chưa đo M-08. **Bước kế:** S2-03. [Hồ sơ chi tiết](../../docs/05_backend/S2-02_REALTIME_EVENT_HUB.md).

## F4–F6 và S2-03 — xác thực WebSocket đã có code

**Vì sao:** review sau PR #7 tìm race xác nhận/hết hạn có thể gửi lệnh đã hết hạn tới thiết bị (F4), projection có thể vượt trần (F5) và cảnh báo lưu trữ có thể tắt sai (F6); đồng thời S2-04 không thể mở stream khi chưa có cổng xác thực. **Cách làm:** commit nền riêng `7312605` (guard quyết định theo lệnh, `save(expected=)` có điều kiện, trần projection lúc thay đổi, cảnh báo dẫn xuất từ tập chưa lưu, đối soát có back-off); commit S2-03 thêm cổng WebSocket default-deny dùng lại `AuthService`/`MembershipSource`.

**Luồng dữ liệu S2-03:** HTTP Upgrade → `authenticate_connection` (scope websocket) → `authenticate_websocket` (route allowlist) → `WsAuthService.authenticate` (query, subprotocol, Origin, sức chứa, cookie → `AuthService.authenticate_session`, membership) → `WsAuthorization` trong registry → route đọc `get_ws_authorization`. Bộ lập lịch 1 s: `enforce_deadlines` → `start_due_revalidations` → `RevalidationGate.run` → `AuthService.revalidate_session` → `PostgresAuthStore.session_authorization` → `WsAuthorization.apply`. Route auth/member → hook sau commit → `invalidate` → `Subscription.close(AUTH_REVOKED)`.

**File:** mới `api/ws_security.py`; sửa có giới hạn `api/security.py`, `api/main.py`, `api/routes/auth.py`, `api/routes/members.py`, `auth/service.py`, `auth/store.py`, `realtime/limits.py`. Commit nền: `control/execution.py`, `persistence/base.py`, `memory.py`, `postgres.py`, `realtime/limits.py`, `projection.py`, `hub.py`, `service.py`. Không migration, dependency, endpoint sản xuất hay đổi RBAC/cookie/CSRF.

**Test:** 23 ca F4–F6, 67 ca S2-03. **Kết quả:** [QUALITY_REPORT](QUALITY_REPORT.md). **Giới hạn:** chưa route stream/transport, F7 chỉ là hợp đồng, CLI/SQL phát hiện trong ~17 s, giới hạn bắt tay theo IP thuộc S2-04, kiểm lại dùng chung kết nối auth. **Bước kế:** S2-04. [Hồ sơ chi tiết](../../docs/05_backend/S2-03_WEBSOCKET_SECURITY.md).

## F8–F11 và S2-04 — phân phối WebSocket đã có code

**Vì sao:** S2-01…S2-03 đã có hợp đồng, hub và cổng quyền nhưng chưa có đường ra client. Review sau PR #8 tìm bốn lỗ hổng: thu hồi trong lúc bắt tay bị bỏ sót (F8), kiểm sức chứa trước `await` (F9), kết quả kiểm lại muộn gia hạn lease đã hết (F10), người duyệt chỉ được kiểm trước claim (F11).

**Cách làm:** commit `609c8dd` sửa F8–F11 kèm test tái hiện (17/22 test F8–F10 và 4/6 test F11 thất bại trên baseline). Commit `f4f009a` thêm transport: `api/routes/stream.py`, `api/server.py`, `realtime/client.py`, cấu hình, giới hạn IP, script client và đo cục bộ.

**Luồng dữ liệu S2-04:** HTTP Upgrade → `authenticate_connection` → `WsAuthService.authenticate` (IP, giữ chỗ, phiên + membership, F8) → `StreamConnection.run` → accept → `authorize` → `attach_authorized` (snapshot + queue) → `authorize` + `ensure_open` → gửi snapshot → vòng lặp `next_authorized_frame` / `send_text` (2 s) / `complete_delivery`; song song receiver và hai bộ chờ đóng → hủy + join → close → `finally` release.

**File:** `src/smarthome/api/routes/stream.py`, `api/server.py`, `api/ws_security.py`, `api/main.py`, `core/config.py`, `realtime/queue.py`, `realtime/client.py`, `control/execution.py`, `Dockerfile`, `.env.example`, `scripts/stream_client.py`, `scripts/measure_stream_latency.py`.

**Test:** 6 ca F11 và 22 ca F8–F10 (cộng 2 ca contract F11 memory + PostgreSQL), 73 ca S2-04. **Kết quả:** [QUALITY_REPORT](QUALITY_REPORT.md). **Giới hạn:** chưa đo M-08; proxy WSS chưa kiểm; frame đã gửi không thu hồi được. **Bước tiếp:** S2-05. [Hồ sơ](../../docs/05_backend/S2-04_WEBSOCKET_DELIVERY.md).

**Sau tích hợp:** [PR #9](https://github.com/nguyenquangtiep/smart-home-future/pull/9) đã merge (main `e907343`). Bản bổ sung chỉ thêm test (không đổi mã sản phẩm) để đóng khoảng trống bằng chứng của AC-08-1 (`safety.alert` qua socket thật) và AC-08-10 (chu kỳ kết nối, thời gian tắt máy).

## F12–F13 và S2-05 — vòng đời gateway đã có code

**Vì sao:** S2-06 cần một nơi sở hữu kết nối HA: khởi động có thứ tự, chờ đồng bộ có hạn, dừng sạch, secret và địa chỉ được kiểm. Review lifecycle trước đó tìm hai lỗi: tài nguyên mở trước `try` bị rò khi bước sau lỗi (F12), và store đóng kết nối dưới worker đang chạy, callback muộn mở lại kết nối (F13).

**Cách làm:** commit sửa F12–F13 (lifespan `AsyncExitStack`, đóng-khi-rảnh trong `postgres.py`/`pgconn.py`, `StoreClosedError`, `ControlService.close_admission/shutdown`) kèm test tái hiện (1/5 test bước lỗi và 3/4 test PostgreSQL thất bại trên code cũ). Commit vòng đời thêm `gateway/lifecycle.py`, `factory.py`, `secrets.py`, `endpoint.py`, sửa `simulator.py`, `bootstrap.py`, `core/config.py`, `realtime/alerts.py`, `realtime/service.py`, `.env.example`.

**Luồng dữ liệu:** lifespan → stores (+cleanup) → instance lock → `load_configs` → `EventHub` → `build_supervisor` (factory theo kind, secret bind, gateway INACTIVE) → `build_control` (listener, `gateway_available`) → `recover` → hydrate → `start_all` (≤ 4, 30 s chung) → báo cáo đồng bộ → `report_unsynchronized` → `connect_lifecycle` → `reconcile_interrupted(synced)` → scheduler, WS auth → phục vụ. Tắt máy theo LIFO của stack.

**Test:** 27 ca lifecycle/supervisor/simulator/control, 55 ca secret/endpoint, 16 ca ứng dụng (F12/F13, khởi động, đồng bộ muộn), 4 ca PostgreSQL F13, 5 ca startup PostgreSQL thay 1 ca cũ, 1 ca hub mới. **Kết quả:** [QUALITY_REPORT](QUALITY_REPORT.md). **Giới hạn:** chưa có client HA; Level B/C chưa chạy; câu lệnh PostgreSQL treo vẫn có thể kéo dài quá thời hạn dọn. **Bước tiếp:** S2-06. [Hồ sơ](../../docs/07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md).

## F14–F16 và S2-06 — client giao thức Home Assistant đã có code

**Vì sao:** S2-05 chỉ có chốt chặn; muốn đi tới mapping và lệnh thật thì cần một kết nối HA an toàn, có giới hạn và có vòng đời.

**Luồng dữ liệu:** supervisor → `HomeAssistantGateway._run` → `open_connection` (resolve + socket tới IP đã kiểm + TLS + WebSocket) → `HaSession.authenticate` → vòng nhận → `subscribe_state_changed` → `get_states` → `parse_snapshot` → `HaStateLedger.apply_snapshot` → READY → hàng đợi báo cáo → worker → `apply_change`. Heartbeat song song; lỗi → `_end_epoch` → BACKOFF/AUTH_FAILED/FAILED.

**File:** `gateway/ha/protocol.py`, `client.py`, `gateway.py` (mới); `factory.py`, `lifecycle.py`, `endpoint.py`, `simulator.py`, `core/config.py`, `pyproject.toml`, `.env.example`; test `tests/unit/test_s2_ha_protocol.py`, `test_s2_ha_findings.py`, `tests/integration/test_s2_ha_client.py`, `ha_mock.py`, `tests/fixtures/tls/`, cập nhật `test_startup.py` (thay 1 ca `ADAPTER_NOT_IMPLEMENTED` cũ bằng 3 ca) và `test_s2_gateway_security.py` (thay 1 ca cũ).

**Test:** 20 ca protocol unit, 19 ca F14–F16, 33 ca socket thật, 3 ca startup PostgreSQL. **Kết quả:** [QUALITY_REPORT](QUALITY_REPORT.md). **Giới hạn:** chưa gửi lệnh, chưa có Level B/C. **Tiếp theo:** S2-07. [Hồ sơ](../../docs/07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md).

## F17–F20 và S2-07 — ánh xạ trạng thái Home Assistant đã có code

**Vì sao:** S2-06 chỉ giữ trạng thái HA thô, chưa tin; muốn hiển thị và sau này xác minh lệnh thì cần biến nó thành quan sát có kiểm tra, có đơn vị chuẩn và có nguồn gốc, mà không bịa độ tươi hay độ tin.

**Luồng dữ liệu:** `HaSession` (receipt lúc nhận) → `parse_*` → `HaMappingSink.apply_snapshot`/`apply_change` → `HaStateLedger._apply` (thứ tự, tombstone, trần) → `map_entity` (thuần) + `ProfileRegistry.resolve` → `StateReport` trạng thái + giá trị đã đổi (hoặc `unverified`) → `HomeAssistantGateway._emit` → `ControlService.on_report` → `StateStore` → `EventHub` → trình duyệt.

**File:** mới `gateway/ha/mapping.py`, `profiles.py`, `sink.py`; sửa `gateway/ha/gateway.py`, `protocol.py`, `client.py` (F17–F20, commit `c9310c4`), `gateway/base.py`, `domain/state.py`, `control/execution.py`, `gateway/factory.py`, `gateway/lifecycle.py`, `bootstrap.py`, `core/config.py`, `.env.example`; test mới `tests/unit/test_s2_ha_mapping.py`, `test_s2_ha_sink.py`, `test_s2_ha_ledger_findings.py`, `tests/integration/test_s2_ha_mapping_e2e.py`, `ha_home.py`; cập nhật `test_s2_ha_client.py`, `test_s2_ha_protocol.py`, `ha_mock.py` (thêm `get_config`, kỳ vọng frame cũ đã lỗi thời).

**Test:** 87 ca mapping, 26 ca sink/ControlService, 5 ca socket loopback, 17 ca F17–F20. **Kết quả:** [QUALITY_REPORT](QUALITY_REPORT.md). **Giới hạn:** chưa gửi lệnh, chưa có Level B/C, giá trị `unknown` sau khởi động tới khi thiết bị báo thay đổi. **Tiếp theo:** S2-08. [Hồ sơ](../../docs/07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md).

## F21–F24 và S2-08 — gửi lệnh HA và xác minh bằng bằng chứng đã có code (2026-12-07)

**File chính đã đổi.**

- `src/smarthome/gateway/base.py`: `IngressStamp`, `StateReport.ingress`.
- `src/smarthome/gateway/dispatch.py`: `mark_dispatched(ingress_seq)` gọi callback ranh giới.
- `src/smarthome/gateway/ha/client.py`: `HaSession.ingress_seq`.
- `src/smarthome/gateway/ha/sink.py`: `_trust`, `_report_values`, `_conflict_mapping`, `admission_block`.
- `src/smarthome/gateway/ha/gateway.py`: `send`, `admission_block`, `_command_gate`, `_emit` bỏ báo cáo sau khi phiên lỗi.
- `src/smarthome/control/execution.py`: `_dispatch`, `_enter_dispatched`, `_settle_late`, `_verification`, `_admission`, `_bump_capability`, `_requires_correlation`.
- `src/smarthome/domain/state.py`: `PendingCommand.capability_generation`, `ingress_baseline`.

**Lỗi đã sửa trong quá trình làm.** Revision hồ sơ của lệnh đang chờ lấy từ báo cáo cuối cùng nên thiết bị chưa có giá trị tin cậy không bao giờ xác minh được; nay lấy từ registry tại ranh giới. Xung đột kiểm tra online trước nên báo sai `ENTITY_NOT_ONLINE`; nay kiểm tra xung đột trước. Hủy người gọi sau khi gửi làm lệnh kẹt ở `DISPATCHING`; nay `_settle_late` chuyển sang `DISPATCHED` và mở xác minh.

**Ghi chú về đồng hồ Windows.** Thời điểm wall-clock có độ phân giải khoảng 16 ms; fixture mô phỏng dịch revision 100 ms để tránh so sánh bằng nhau do độ phân giải. Đây là lựa chọn của test, không thay đổi quy tắc sản phẩm.

Chi tiết và sơ đồ: [hồ sơ S2-08](../../docs/07_iot_engineering/S2-08_HA_DISPATCH_VERIFICATION.md).

## Cập nhật S2-09 — 2026-12-07 (Level A hoàn tất)

Mã nguồn chính: `src/smarthome/control/execution.py` (ACK audit, settlement, reconcile), `src/smarthome/gateway/ha/gateway.py` (phân loại lỗi, epoch), `src/smarthome/gateway/ha/reload.py` (lịch sử revision, nạp lại, trigger), `src/smarthome/bootstrap.py` (callback audit của nạp lại), `src/smarthome/api/main.py` (đăng ký và đóng trigger). Trạng thái: **Level A hoàn tất** trên HEAD `0ccc374` (PR #16, chờ merge), ngày 2026-12-07. CI bắt buộc run `47795008088`: thành công, 1283 passed, 0 skipped, Evaluation 7/7, Mermaid 103/103, Docker smoke đạt. Các commit chính trong phiên: `b43c982`, `9d028e3`, `de8d0ac`, `89b7768`, `1e03928`, `62654cb`, `4ed03b3`, `ea17e9b` (audit nạp lại và đa gateway), `0ccc374` (sửa fixture cách ly nhà). Hai run trước đó thất bại: lỗi xác thực payload (đã sửa) và fixture cách ly nhà (đã sửa); các run này không dùng làm bằng chứng cho HEAD. Giới hạn không chặn: không có trình duyệt thật (client WebSocket mạng là phạm vi Backend); không có trigger nạp lại trên Windows; lịch sử revision chỉ trong tiến trình; nguyên nhân slow-client 1013 trên Windows chưa xác định, chuyển S2-11; phân loại lỗi HA cần Mức B; Mức B, Mức C, M-07-1, M-08, M-09 chưa thực hiện; P0 giữ 7/18. Bước tiếp theo: merge PR #16 khi CI của HEAD cuối xanh; sau merge kiểm tra CI của main; S2-11 nhận điều tra tải slow-client và đo M-08; Mức B và C là bước sau, không thuộc S2-09.

## Cập nhật S2-10 — 2026-12-07 (PARTIAL)

Trạng thái: **PARTIAL** (ngày 2026-12-07). Nhánh `feat/s2-10-integration-ha-lab` từ `main` `56607f2`. Gói A (củng cố Level A, ca quyền người phê duyệt trong HA) đã thực hiện. Gói B (lab Level B tái lập được) có mã và script, chưa chạy. Gói C (Level B trên HA thật) **BLOCKED**: Docker daemon không chạy trên máy hiện tại và chưa có môi trường lab được ủy quyền. Level C chờ phần cứng. P0 giữ 7/18. Chi tiết: [S2-10](../../docs/08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md). Chạy cục bộ: `test_s2_10_approver_authority_ha.py` 2 ca (3/3 lần đạt). Gói lab: `lab/ha-level-b/` gồm compose, script cổng, CA lab, cấu hình demo, smoke test. Giới hạn: Level B, C, M-07-1, M-08, M-09 chưa thực hiện.
