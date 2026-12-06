# Backend

> **Tóm tắt.** Bộ phận sở hữu tài liệu chuyên môn trong thư mục này; Giám đốc là chủ sản phẩm và người quyết định các thay đổi mục tiêu hoặc rủi ro đáng kể. AI thực hiện công việc theo phạm vi đã giao, không tự tạo phê duyệt con người.

## Trách nhiệm và bàn giao

Nhận mục tiêu từ Quản lý dự án và yêu cầu từ Product/BA; đối chiếu kiến trúc, bảo mật và tiêu chí QA trước thay đổi có ảnh hưởng. Bàn giao contract/tài liệu và bằng chứng cho bộ phận triển khai, QA và DevOps tùy công việc. Review kỹ thuật là đánh giá bằng chứng, khác với phê duyệt của người.

## Tài liệu chính

- [control-api.md](api/control-api.md)
- [DATABASE_DESIGN.md](DATABASE_DESIGN.md)

## Trạng thái và bước tiếp

Nguồn trạng thái duy nhất: [báo cáo dự án](../../reports/PROJECT_STATUS.md) và [roadmap](../01_project_management/ROADMAP.md). Sprint1 đã có nền backend; thiết kế Sprint2 đã được duyệt, chưa triển khai. Frontend, HA thật, realtime và AI planner thật vẫn là kế hoạch. Không tạo source frontend rỗng. Bộ phận chỉ hoạt động khi task cần chuyên môn tương ứng; không yêu cầu đủ mười báo cáo cho sửa lỗi nhỏ.

Đọc [quy trình](../../AGENTS.md) trước task mới; cập nhật báo cáo khi có kết quả đáng kể, giữ bằng chứng và giới hạn. Escalate cho Giám đốc khi thay scope/kiến trúc lớn, phát sinh chi phí, thiếu quyền/credential, thao tác phá hủy hoặc rủi ro an toàn chưa xử lý.

## S2-01 — cập nhật thực thi

**Cập nhật S2-01 — 2026-12-04:** Đã triển khai hợp đồng sự kiện bất biến, evidence gate, candidate/epoch/generation, capture sink và preload command có giới hạn. Chưa có hub, WebSocket endpoint hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending. AGENTS.md là quy trình tự chủ hiện hành; các yêu cầu duyệt thủ công thường lệ trước đây chỉ còn giá trị lịch sử, không chặn công việc đã được giao.

[Hồ sơ source, luồng dữ liệu, test và bàn giao](S2-01_EVIDENCE_EVENTS.md). FR-02/03/08 và NFR-03/04/07 có bằng chứng thành phần qua AC-08-1/2/3/4/9 và AC-09-1/4/5/6/8; chưa đóng toàn bộ yêu cầu. Query PG không đổi schema; không có migration, auth hay endpoint mới.

## S2-02 — cập nhật thực thi

**Cập nhật S2-02 — 2026-12-04:** Đã triển khai projection theo nhà, Event Hub có giới hạn (attach nguyên tử, queue count/byte/in-flight, quota, reset stream khi mất capture, hydrate từ preload có giới hạn, stale timer, hết hạn xác nhận, vòng đời cảnh báo). Chưa có WebSocket route/auth (S2-03/04) hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

[Hồ sơ Event Hub và projection](S2-02_REALTIME_EVENT_HUB.md) giải thích snapshot nguyên tử, sequence, ngân sách hàng đợi, xử lý mất capture, đối chiếu runtime/DB, stale timer và cảnh báo, kèm tên lớp/hàm/test. API REST và schema DB không đổi; `ControlService` có thêm điểm đọc đồng bộ cho projection và `expire_due_confirmations`.

## S2-03 — cập nhật thực thi

**Cập nhật S2-03 — 2026-12-06:** [Hồ sơ xác thực WebSocket và F4–F7](S2-03_WEBSOCKET_SECURITY.md) giải thích cổng trước accept, Origin/CSWSH, lease đơn điệu, kiểm lại không touch, hook sau commit, worker có trần, ranh giới hub, bốn sơ đồ Mermaid, test và bàn giao S2-04. Thay đổi store: `CommandStore.save(record, expected=None)` ghi có điều kiện và không hồi sinh trạng thái cuối (`StaleRecordError`); `PostgresAuthStore.session_authorization` đọc phiên theo ID với `statement_timeout`.

## S2-04 — cập nhật thực thi

**Cập nhật S2-04 — 2026-12-06:** Đã triển khai endpoint stream sản xuất `/api/v1/homes/{home_id}/stream` (`api/routes/stream.py`): snapshot trước rồi sự kiện FIFO dạng JSON text frame; một sender, một receiver và hai bộ chờ đóng (quyền, subscription); timeout gửi 2 s; hủy lần gửi đang dở khi mất quyền (F7); giới hạn bắt tay 16 cùng lúc/5 s và 20 lần/phút/IP (tối đa 1.024 IP, TTL 120 s); biến `SMARTHOME_REALTIME_*` có kiểm tra khi khởi động; server production `smarthome.api.server` (websockets-sansio, ping 20 s/pong 10 s, tắt nén, inbound 4 KiB); harness client `realtime/client.py`. Sửa nền F8–F11: thu hồi trong lúc bắt tay, sức chứa authorization khi bắt tay đồng thời, kết quả kiểm lại muộn, kiểm lại người duyệt sau claim. Mã đóng 1008/1009/1011/1012/1013/4401 đã kiểm trên uvicorn thật; regression PostgreSQL cục bộ 815 passed. M-08-1/2/3 chưa đo; P0 vẫn **7/18**. S2-03 đã merge qua PR #8 (`67dea62`, CI main 47610782417, 712 test PostgreSQL).

[Hồ sơ phân phối WebSocket và F7–F11](S2-04_WEBSOCKET_DELIVERY.md) giải thích bắt tay, snapshot và thứ tự, sender/receiver, backpressure, mã đóng, heartbeat, reconnect và bài tập với harness.

## S2-05 — cập nhật thực thi

**Cập nhật S2-05 — 2026-12-06:** Đã triển khai vòng đời gateway có quản lý (`gateway/lifecycle.py`): `ManagedGateway` (`start`/`wait_ready`/`stop`) tách khỏi `DeviceGateway`, state machine theo LLD P0-09 §3 không cho báo `READY` khi chưa qua `SNAPSHOTTING`; `GatewaySupervisor` dựng gateway theo `gateway_connections.kind` trong DB (không theo `SMARTHOME_DEVICE_GATEWAY`), không dựng/đọc secret/mở mạng cho gateway tắt, start tối đa 4 cùng lúc trong một ngân sách đồng bộ chung 30 s, chỉ cho gửi lệnh tới gateway `READY`/`DEGRADED` (`GATEWAY_UNAVAILABLE`), dừng mỗi gateway đúng một lần có hạn; resolver secret chính xác (`gateway/secrets.py`, chỉ `SMARTHOME_HA_TOKEN`, một secret một gateway); chính sách URL/host/mạng/TLS và hợp đồng pin địa chỉ cho S2-06 (`gateway/endpoint.py`); gateway HA hợp lệ vẫn fail-closed `ADAPTER_NOT_IMPLEMENTED`, không fallback simulator; simulator có vòng đời thật. F12 (rò CommandStore khi mở ConfigStore lỗi) và F13 (đóng kết nối dưới câu lệnh worker đang chạy, callback muộn mở lại kết nối) đã tái hiện bằng test trên code cũ và sửa bằng `AsyncExitStack` cùng đóng-khi-rảnh trong store PostgreSQL. Chưa có client giao thức HA, chưa thử HA thật hay phần cứng; P0 vẫn **7/18**.

Phần backend: lifespan `api/main.py` dùng `AsyncExitStack` (F12); `PostgresCommandStore.close()` và `PgConnection.close()` đặt cờ đóng rồi chỉ đóng khi lấy được khóa kết nối, chờ tối đa `CLOSE_WAIT_S=5`; gọi sau khi đóng nhận `StoreClosedError` và không bao giờ mở lại kết nối (F13). `ControlService.close_admission/shutdown` trả 503 `SERVICE_STOPPING` cho lệnh mới và giữ lệnh đang bay cho recovery. Không có migration mới. [Hồ sơ S2-05](../07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md).

## S2-06 — cập nhật thực thi

**Cập nhật S2-06 — 2026-12-06:** Đã triển khai client giao thức WebSocket của Home Assistant (`gateway/ha/`): mỗi lần kết nối phân giải và kiểm lại địa chỉ, tự mở socket tới IP đã kiểm, TLS kiểm theo tên host cấu hình, không proxy, không redirect, một deadline kết nối 5 s; xác thực `auth_required → auth → auth_ok` (5 s mỗi bước); một vòng nhận duy nhất với `RequestRegistry` theo epoch (id từ 1, tối đa 64); `subscribe_events` trước `get_states`, buffer sự kiện trong lúc đồng bộ, snapshot đã kiểm (≤ 5 000 entity) bàn giao cho sổ ghi trạng thái thô chưa đáng tin; hàng đợi báo cáo riêng (1 024 sự kiện, 4 MiB chung); ping 20 s/pong 10 s; backoff full jitter tối đa 60 s, ≤ 6 lần/phút, reset sau 60 s READY. F14 (đích plaintext phải đều là loopback), F15 (mọi task có chủ) và F16 (trạng thái `FAILED` cho lỗi nghiêm trọng lúc khởi động và lúc chạy) đã sửa. Gateway HA vẫn **không gửi lệnh** (`commands_enabled=False`) cho tới mapping S2-07; bằng chứng là Level A (server giả loopback, chứng chỉ tổng hợp); Level B/C chưa chạy; P0 vẫn **7/18**.

Phần backend: `websockets>=17,<18` thành dependency trực tiếp (đã kiểm 17.4); thêm `SMARTHOME_HA_CONNECT/AUTH/SYNC/SERVICE_TIMEOUT_S` và `SMARTHOME_HA_RECONNECT_MAX_DELAY_S` có kiểm tra (service ≤ dispatch, kết nối + 2 × xác thực + đồng bộ ≤ 30 s). Không có migration, không đổi API REST. [Hồ sơ S2-06](../07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md).

## S2-07 — cập nhật thực thi

**Cập nhật S2-07 — 2026-12-06:** Đã triển khai ánh xạ trạng thái Home Assistant (`gateway/ha/mapping.py`, `profiles.py`, `sink.py`): tập con an toàn của 8 domain trong LLD P0-09 §6; capability hiệu lực = đã cấu hình ∩ entity hỗ trợ ∩ mapper đã cài; kiểm kiểu chặt, số hữu hạn, không kẹp, đổi đơn vị tường minh (°F→°C, kW→W, độ sáng 0–255→%). Snapshot chỉ khôi phục kết nối, không tạo quan sát; chỉ giá trị thay đổi mới được báo, có `observed_at` = revision HA. Hồ sơ tin cậy mặc định không tin, `assumed_state=true` luôn chặn tin cậy, hồ sơ test không nạp được ngoài môi trường test. Đã sửa F17–F20 và phần mapping của F2/F3. `commands_enabled` vẫn `False` (dispatch là S2-08). Bằng chứng Level A.

Phần backend: thêm `StateReport.unverified`, `StateStore.quality_reasons` và cờ `infer_connectivity`, `ControlService.set_reliability_profiles`; thêm `SMARTHOME_HA_PROFILES_FILE`; không có migration mới.

[Hồ sơ ánh xạ, ma trận 8 domain, sơ đồ, test và bàn giao](../07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md). Bằng chứng Level A không thay Level B/C.
