# Sprint 2 — Kế hoạch triển khai sau phê duyệt

> **Cập nhật S2-06 — 2026-12-06:** Đã triển khai client giao thức WebSocket của Home Assistant (`gateway/ha/`): mỗi lần kết nối phân giải và kiểm lại địa chỉ, tự mở socket tới IP đã kiểm, TLS kiểm theo tên host cấu hình, không proxy, không redirect, một deadline kết nối 5 s; xác thực `auth_required → auth → auth_ok` (5 s mỗi bước); một vòng nhận duy nhất với `RequestRegistry` theo epoch (id từ 1, tối đa 64); `subscribe_events` trước `get_states`, buffer sự kiện trong lúc đồng bộ, snapshot đã kiểm (≤ 5 000 entity) bàn giao cho sổ ghi trạng thái thô chưa đáng tin; hàng đợi báo cáo riêng (1 024 sự kiện, 4 MiB chung); ping 20 s/pong 10 s; backoff full jitter tối đa 60 s, ≤ 6 lần/phút, reset sau 60 s READY. F14 (đích plaintext phải đều là loopback), F15 (mọi task có chủ) và F16 (trạng thái `FAILED` cho lỗi nghiêm trọng lúc khởi động và lúc chạy) đã sửa. Gateway HA vẫn **không gửi lệnh** (`commands_enabled=False`) cho tới mapping S2-07; bằng chứng là Level A (server giả loopback, chứng chỉ tổng hợp); Level B/C chưa chạy; P0 vẫn **7/18**. [Hồ sơ source, sơ đồ, test và bàn giao](../07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md).

> **Cập nhật S2-07 — 2026-12-06:** S2-07 đã triển khai (mapping 8 domain, hồ sơ tin cậy, sink, F17–F20, một phần F2/F3; Level A). S2-06 đã merge (PR #12, CI main 47658846898, 1006 test). Xem [hồ sơ S2-07](../07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md).
>
> **Cập nhật S2-05 — 2026-12-06:** Đã triển khai vòng đời gateway có quản lý (`gateway/lifecycle.py`): `ManagedGateway` (`start`/`wait_ready`/`stop`) tách khỏi `DeviceGateway`, state machine theo LLD P0-09 §3 không cho báo `READY` khi chưa qua `SNAPSHOTTING`; `GatewaySupervisor` dựng gateway theo `gateway_connections.kind` trong DB (không theo `SMARTHOME_DEVICE_GATEWAY`), không dựng/đọc secret/mở mạng cho gateway tắt, start tối đa 4 cùng lúc trong một ngân sách đồng bộ chung 30 s, chỉ cho gửi lệnh tới gateway `READY`/`DEGRADED` (`GATEWAY_UNAVAILABLE`), dừng mỗi gateway đúng một lần có hạn; resolver secret chính xác (`gateway/secrets.py`, chỉ `SMARTHOME_HA_TOKEN`, một secret một gateway); chính sách URL/host/mạng/TLS và hợp đồng pin địa chỉ cho S2-06 (`gateway/endpoint.py`); gateway HA hợp lệ vẫn fail-closed `ADAPTER_NOT_IMPLEMENTED`, không fallback simulator; simulator có vòng đời thật. F12 (rò CommandStore khi mở ConfigStore lỗi) và F13 (đóng kết nối dưới câu lệnh worker đang chạy, callback muộn mở lại kết nối) đã tái hiện bằng test trên code cũ và sửa bằng `AsyncExitStack` cùng đóng-khi-rảnh trong store PostgreSQL. Chưa có client giao thức HA, chưa thử HA thật hay phần cứng; P0 vẫn **7/18**. [Hồ sơ source, sơ đồ, test và bàn giao](../07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md).

> **Cập nhật S2-04 — 2026-12-06:** Đã triển khai endpoint stream sản xuất `/api/v1/homes/{home_id}/stream` (`api/routes/stream.py`): snapshot trước rồi sự kiện FIFO dạng JSON text frame; một sender, một receiver và hai bộ chờ đóng (quyền, subscription); timeout gửi 2 s; hủy lần gửi đang dở khi mất quyền (F7); giới hạn bắt tay 16 cùng lúc/5 s và 20 lần/phút/IP (tối đa 1.024 IP, TTL 120 s); biến `SMARTHOME_REALTIME_*` có kiểm tra khi khởi động; server production `smarthome.api.server` (websockets-sansio, ping 20 s/pong 10 s, tắt nén, inbound 4 KiB); harness client `realtime/client.py`. Sửa nền F8–F11: thu hồi trong lúc bắt tay, sức chứa authorization khi bắt tay đồng thời, kết quả kiểm lại muộn, kiểm lại người duyệt sau claim. Mã đóng 1008/1009/1011/1012/1013/4401 đã kiểm trên uvicorn thật; regression PostgreSQL cục bộ 815 passed. M-08-1/2/3 chưa đo; P0 vẫn **7/18**. S2-03 đã merge qua PR #8 (`67dea62`, CI main 47610782417, 712 test PostgreSQL). [Hồ sơ S2-04](../05_backend/S2-04_WEBSOCKET_DELIVERY.md).

> **Cập nhật S2-03 — 2026-12-06:** Đã triển khai cổng xác thực/cấp quyền WebSocket (`api/ws_security.py`): dispatch `HTTPConnection` default-deny, Origin/subprotocol, phiên và membership trước accept, lease 15/30 s đơn điệu, kiểm lại không touch, hook thu hồi sau commit, worker kiểm lại có trần. Đã sửa F4 (race xác nhận/hết hạn), F5 (trần projection), F6 (sức khỏe lưu trữ); F7 là hợp đồng cho S2-04. Chưa có route stream sản xuất/transport. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

> **Cập nhật S2-02 — 2026-12-04:** Đã triển khai projection theo nhà, Event Hub có giới hạn (attach nguyên tử, queue count/byte/in-flight, quota, reset stream khi mất capture, hydrate từ preload có giới hạn, stale timer, hết hạn xác nhận, vòng đời cảnh báo). Chưa có WebSocket route/auth (S2-03/04) hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

> **Cập nhật S2-01 — 2026-12-04:** Đã triển khai hợp đồng sự kiện bất biến, evidence gate, candidate/epoch/generation, capture sink và preload command có giới hạn. Chưa có hub, WebSocket endpoint hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending. AGENTS.md là quy trình tự chủ hiện hành; các yêu cầu duyệt thủ công thường lệ trước đây chỉ còn giá trị lịch sử, không chặn công việc đã được giao.

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../03_architecture/SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Phê duyệt thiết kế không thay cho nghiệm thu triển khai Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. PR #4 đã tích hợp; triển khai trong phạm vi được giao theo AGENTS.md, không thêm gate duyệt thường lệ.

> **Tóm tắt.** Mười hai task nhỏ nối hai nhánh realtime và HA, hội tụ ở kiểm thử liên tầng. Phần mô tả ban đầu dưới đây là kế hoạch; S2-01 đã có code theo cập nhật hiện hành. Hồ sơ lịch sử thiết kế: [review](../03_architecture/SPRINT2_DESIGN_REVIEW.md), ADR 0007 và các điều khoản ADR 0009. P0 vẫn 7/18.

Ngày 2026-12-04. Nguồn chuẩn: [LLD P0-08](../03_architecture/lld/P0-08_REALTIME_WEBSOCKET.md), [LLD P0-09](../03_architecture/lld/P0-09_HOME_ASSISTANT.md). AC là tiêu chí nghiệm thu; DoD — Definition of Done — là điều kiện hoàn tất task. Mã và bằng chứng chính xác của AC tại [ma trận nghiệm thu](../08_quality_assurance/SPRINT2_ACCEPTANCE.md). Mọi đường dẫn file **mới** dưới đây chỉ là vị trí dự kiến, chưa tồn tại.

## 1. Phụ thuộc và thứ tự

```mermaid
flowchart LR
    G["Thiết kế D1–D7 đã duyệt<br/>Triển khai tự chủ theo AGENTS"] --> T1["S2-01 Contract"]
    T1 --> T2["S2-02 Hub"]
    T1 --> T3["S2-03 WS auth"]
    T2 --> T4["S2-04 Delivery"]
    T3 --> T4
    T1 --> T5["S2-05 Lifecycle"]
    T5 --> T6["S2-06 HA client"]
    T1 --> T7["S2-07 Mapping"]
    T6 --> T8["S2-08 Evidence dispatch"]
    T7 --> T8
    T8 --> T9["S2-09 Recovery"]
    T4 --> T10["S2-10 Integration"]
    T9 --> T10
    T10 --> T11["S2-11 Security, load"]
    T11 --> T12["S2-12 Acceptance"]
```
*Hình 1. Mọi nút S2 đều là kế hoạch. Không có ngày giả; cung cấp HA lab là dependency của Level B, không chặn S2-01 hay thiết kế.*

Contract trước hub/mapping để hai nhánh không tự tạo schema khác nhau. Lifecycle phải có trước HA client để socket/task có chủ sở hữu; dispatch cần mapping và reader giao thức thật để tránh xác minh nhầm khi event tới sớm. Delivery cần cả hub lẫn auth để không có route realtime tạm thời không bảo vệ. Chỉ tích hợp sau khi hai nhánh có lỗi/recovery xác định; hardening dựa trên hệ chạy được, nhưng unit test bảo mật đi cùng từng task, không dồn hết cuối sprint.

Có thể làm độc lập sau S2-01: S2-02, S2-03, S2-05, S2-07 (phải chia ranh giới file control/domain đã chốt). A fixtures và hướng dẫn chuẩn bị HA lab có thể viết song song khi code từng nhánh. Đây là phân tích khả năng song song cho người triển khai, không phải yêu cầu dùng nhiều agent hay giao thêm phạm vi trong PR này.

## 2. Task chi tiết

### S2-01 — Hợp đồng sự kiện và chất lượng bằng chứng

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Chốt DTO — đối tượng dữ liệu truyền — bất biến cho bốn event và report quality tổng quát; cung cấp điểm tích hợp không phụ thuộc transport |
| Phạm vi | Schema/validation/version, snapshot active commands, query preload có home_id/limit; interface sink đồng bộ; EvidenceQuality và connectivity_at; capture hook tại mutation không await |
| Ngoài phạm vi | Socket, hub fan-out, HA I/O, migration mới |
| File dự kiến | Mới `realtime/contracts.py`, `control/events.py`; sửa `domain/state.py`, `gateway/base.py`, `control/execution.py`, `persistence/base.py`, `memory.py`, `postgres.py`; test contract/state/execution |
| Phụ thuộc | Thiết kế được duyệt; D3 cho phần quality |
| Cách làm | Phân biệt projection với durable store; cùng predicate verify/adopt; profile report thật thiếu quality fail-closed. Query preload chờ xác nhận/đang chạy, limit+1 phát hiện quá tải. Adapter sink null giữ đường simulator |
| Nghiệm thu | AC-08-1/3/4, AC-09-4/5/6; simulator giữ source simulated, REST chỉ thêm trường optional, statuses/Idempotency-Key không đổi |
| Kiểm thử | Unit strict schema/immutable payload; fixture report thật thiếu evidence không xác minh; query isolation memory/PG; regression adopt report-before-result và test migrations frozen |
| Rủi ro | Thiếu hook hoặc mutation sau await làm snapshot lệch; test thật source reported cần nêu evidence tường minh, không đổi kỳ vọng để che lỗi |
| DoD | Diff nhỏ có review contract, các regression liên quan đạt, tài liệu field/serializer đồng bộ, không socket mới |

### S2-02 — Projection và Event Hub có trần

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Phát event theo nhà mà không chặn execution |
| Phạm vi | Registry/seq/stream_id, attach nguyên tử, immutable serialization, queue count+bytes, overflow invalidation, stale timer, alert cap |
| Ngoài phạm vi | Phiên cookie, HTTP/WS transport, replay bền, broker |
| File dự kiến | Mới `realtime/hub.py`, `realtime/projection.py`; unit hub/snapshot/concurrency |
| Phụ thuộc | S2-01 |
| Cách làm | Cập nhật projection và put_nowait cùng loop, không await trong capture/attach; không tạo task mỗi publish; reset stream khi consistency lỗi |
| Nghiệm thu | AC-08-2…6/9/10, M-08-3 phần queue |
| Kiểm thử | Deterministic barriers cho update trước/trong/sau attach, record bị mutate sau enqueue, client queue đầy, hai nhà cùng external_ref, bytes trần, timer stale |
| Rủi ro | Copy/encode CPU làm trễ loop; giữ snapshot/event hữu hạn rồi đo |
| DoD | Không đường enqueue blocking, trần chứng minh bằng test, seq không gap trong stream khỏe, task cleanup hoàn tất |

### S2-03 — Xác thực và cấp quyền WebSocket

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Socket có cùng danh tính Sprint 1 và mất quyền thì bị đóng |
| Phạm vi | Dependency WebSocket riêng, session revalidation không touch, Origin/subprotocol, membership, auth leases/deadlines, invalidation sau commit và quota admission |
| Ngoài phạm vi | Đổi mật khẩu/RBAC policy, OAuth HA, JWT, UI đăng nhập |
| File dự kiến | Mới `api/ws_security.py`; sửa có giới hạn `auth/service.py`, `auth/store.py`, auth/member routes để notification sau commit; test WS auth/CLI invalidation |
| Phụ thuộc | S2-01; D2 |
| Cách làm | Entry dependency toàn cục chuyển sang HTTPConnection và dispatch theo scope để Request dependency hiện có không làm hỏng WS; giữ default-deny HTTP. Store đọc session bằng ID nội bộ; scheduler 15 s/lease 30 s, worker/query có trần; thiếu DB đóng stream, không lưu raw cookie trên registry |
| Nghiệm thu | AC-08-7/8/11, AC-09-10 phần redaction |
| Kiểm thử | Secure cookie thực, Origin thiếu/null/lạ, disabled/revoked/removed/demoted, expiry lúc idle, logout và CLI update PG; không touch theo heartbeat; test deadline với clock giả và Uvicorn thật |
| Rủi ro | Invalidation trước commit hoặc kéo dài idle vô hạn; thông báo chỉ sau commit và lease có trần |
| DoD | Không socket unauthenticated, quyền mất đóng ≤30 s dưới loop khỏe, ADR0005 trần60 s không bị nới, log không token |

### S2-04 — Snapshot và truyền stream

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Cung cấp endpoint P0-08 đủ contract và fallback |
| Phạm vi | Route accept/send/receive, snapshot đầu, drain FIFO, close codes, ping/pong server config, client harness reconnect/resync và REST đối soát command ID |
| Ngoài phạm vi | Dashboard/3D, lệnh qua WS |
| File dự kiến | Mới `api/routes/stream.py`, integration WS tests/client harness; sửa wiring `api/main.py`, bootstrap và hướng dẫn server |
| Phụ thuộc | S2-02, S2-03 |
| Cách làm | Một sender và receiver/connection, auth lease trước send, snapshot size cap, finally unregister; không dựa OpenAPI test để liệt kê WS route |
| Nghiệm thu | AC-08-1…11; M-08-1/2 được instrument nhưng chưa coi đạt máy đích |
| Kiểm thử | TestClient và Uvicorn subprocess loopback, close/heartbeat, snapshot đang serialize có event, queue overflow, reconnect seq đổi, REST idempotency/CSRF không đổi |
| Rủi ro | Khác biệt ASGI denial/close code; xác định trên server thật |
| DoD | Contract test tự động đạt, REST hồi quy đạt, docs ghi rõ chưa UI và chưa đo LAN thật |

### S2-05 — Gateway lifecycle và bootstrap an toàn

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Mỗi gateway/task có chủ sở hữu và đóng đúng thứ tự |
| Phạm vi | ManagedGateway protocol riêng, supervisor, factory theo kind trong DB, enabled flag, settings/secret/URL gate, simulator lifecycle, startup/reconcile/shutdown |
| Ngoài phạm vi | Generic importer P0-10, hot reload cấu hình, HA protocol reader |
| File dự kiến | Mới `gateway/lifecycle.py`, `gateway/secrets.py`; sửa `bootstrap.py`, `api/main.py`, `gateway/simulator.py`, `core/config.py`, `.env.example`; test startup/cleanup |
| Phụ thuộc | S2-01; D3/D4 |
| Cách làm | Giữ instance lock, recover trước gateway, scoped listener trước start, timeout tổng30 s, partial startup cleanup. DB HomeConfig.kind là nguồn chọn adapter; `Settings.device_gateway` legacy chỉ còn phục vụ tương thích demo, không override DB |
| Nghiệm thu | AC-09-1/2/9/10/11; không fallback simulator |
| Kiểm thử | Factory simulator/HA stub, missing token, disabled gateway, fail partial resources, HA timeout degraded, secret sentinel, shutdown listener không chạy sau store.close |
| Rủi ro | Test hiện `test_unimplemented_gateway_kind_refuses_startup` sẽ thay bằng test missing/invalid HA configuration sau khi adapter có code, không xóa gate thiếu secret |
| DoD | Simulator regression đạt, startup fail-closed, mọi task được join và store đóng cuối |

### S2-06 — HA WebSocket client

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Client giao thức có auth, subscription, snapshot và heartbeat đúng |
| Phạm vi | Receive loop, ID/Future registry, auth, subscribe/get_states/result/error/ping, epoch, TLS client, bounded buffers |
| Ngoài phạm vi | Mapping nghiệp vụ, tự resend, đăng nhập HA cho người dùng |
| File dự kiến | Mới `gateway/ha/client.py`, `gateway/ha/protocol.py`, fixtures/test protocol; dependency `websockets` khai báo trực tiếp trong pyproject khi triển khai (hiện chỉ transitively có từ uvicorn[standard]) |
| Phụ thuộc | S2-05 |
| Cách làm | Một reader tách report processing khỏi result routing; timeout từng bước, không negotiate coalescing, không raw frame logs; pin phiên bản library trong môi trường kiểm thử và ghi evidence |
| Nghiệm thu | AC-09-2/3/8/10; A trước B |
| Kiểm thử | Mock đủ auth/id/result/error/frame malformed/overflow/pong timeout, unknown ID, epoch cũ, partial write outcome |
| Rủi ro | Thư viện client/API HA thay đổi; xác minh theo version lab, không nâng version âm thầm |
| DoD | A deterministic đạt, registry/task capacity không rò, không network nhà trong test mặc định |

### S2-07 — Mapping capability và trạng thái

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Tập con an toàn cho đủ tám domain, không phỏng đoán feature |
| Phạm vi | Mapper thuần, conversions, timestamp/watermark/tombstone, runtime capability intersection, quality/reliability profile mặc định untrusted |
| Ngoài phạm vi | Color/volume/PIN/tilt, multi-entity một Device, auto-import và native adapters |
| File dự kiến | Mới `gateway/ha/mapping.py`, `gateway/ha/profiles.py`, fixture tám loại; docs bảng thiết bị với provenance |
| Phụ thuộc | S2-01; protocol DTO đã chốt, không cần mạng client hoàn chỉnh |
| Cách làm | Table allowlist service/feature/unit theo LLD, report khác quality tách riêng; malformed/unknown không false/0; profile thử nghiệm không dùng cho pilot |
| Nghiệm thu | AC-09-1/4/5/6, M-09 profile pending |
| Kiểm thử | Mỗi loại ≥1 fixture hỗ trợ và ≥1 thiếu feature, conversion boundaries, NaN/Inf, equal timestamp conflict, assumed missing/false/true |
| Rủi ro | Climate setpoint bị hiểu là nhiệt độ vật lý; mô tả đúng ngữ nghĩa, không mở rộng cap thiếu căn cứ |
| DoD | A mapping đạt, designed/mock-tested tách rõ; không ghi capability mới tự động vào DB |

### S2-08 — Dispatch và xác minh theo bằng chứng

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Điều khiển qua adapter mà không có success giả |
| Phạm vi | HA adapter send/subscribe, result context, readiness gate, GatewayOutcomeUnknown, predicate verify/adopt dùng chung, event hook các outcome |
| Ngoài phạm vi | Thêm status lệnh, retry tự động, bỏ owner confirmation |
| File dự kiến | Mới `gateway/home_assistant.py`; sửa có giới hạn `gateway/base.py`, `control/execution.py`, unit execution/adopt và HA dispatch |
| Phụ thuộc | S2-06, S2-07 |
| Cách làm | Duy nhất ControlService gọi send, một entity/command, service allowlist; service success chỉ ack; receipt/time/quality/context/accepted-value đều cần để verify |
| Nghiệm thu | AC-09-6/7/8, AC-08-4/11 |
| Kiểm thử | Report-before-result, stale context, foreign context, no context, optimistic, ACK loss, partial service error, terminal không bị ack trễ ghi đè, idempotency đồng thời |
| Rủi ro | Outcome unknown bị biến failed rồi caller retry; dùng typed exception và thông điệp chưa xác minh, giữ audit |
| DoD | Regression verification Sprint 1 đạt, không service result nào tự succeeded, không resend khi unknown |

### S2-09 — Reconnect, offline và phục hồi

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Phục hồi kết nối mà không hồi sinh state cũ/lệnh cũ |
| Phạm vi | State machine/backoff jitter/rate cap, epoch invalidation, snapshot merge, connectivity timestamp riêng, auth failure, recover/reconcile gateway scope |
| Ngoài phạm vi | HA cluster, broker bền, tự sửa credentials/certificate |
| File dự kiến | `gateway/ha/client.py`, `gateway/home_assistant.py`, `bootstrap.py`, `domain/state.py`; failure/restart tests |
| Phụ thuộc | S2-08 |
| Cách làm | Reconnect luôn subscribe+snapshot; mất HA offline toàn instance; stop ở mọi lifecycle state; no resend; giữ value/observed_at cũ đúng nghĩa |
| Nghiệm thu | AC-09-2/3/8/9/11, AC-08-5/10 |
| Kiểm thử | Socket fail trước/sau send, jitter clock giả, bão reconnect, auth_invalid dừng, server restart interrupted, snapshot old-time sau reconnect, cancellation từng state |
| Rủi ro | `reconcile_interrupted` xóa backlog chưa sync; sửa theo tập device có trạng thái xác định, không đổi terminal |
| DoD | Failure injection deterministic đạt, startup/shutdown integration sạch, không task/Future epoch cũ |

### S2-10 — Tích hợp end-to-end và HA lab

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Chứng minh A/B riêng và liên kết report→control→WS trên Postgres |
| Phạm vi | Lab opt-in với HA stable patch/digest, demo entities, CA/non-admin, backend thật/WS thật, schema config fixture qua HomeConfigStore; không cần importer P0-10 |
| Ngoài phạm vi | Tự động kết nối nhà thật hoặc coi demo là hardware |
| File dự kiến | Mới tests integration HA/realtime, lab config khử bí mật và hướng dẫn; workflow opt-in nếu phù hợp, không token repository |
| Phụ thuộc | S2-04, S2-09; HA dev instance để chạy B |
| Cách làm | Seed lab qua interface store khi app dừng, token qua env runtime; ghi version/protocol trace đã lọc, nghiệm thu các domain demo thực có |
| Nghiệm thu | AC-09-12, AC-08-2/7/8/11 và toàn bộ A/B liên quan |
| Kiểm thử | Non-admin auth/service, restart HA/backend, event sớm, DB trước/sau send, hai nhà, Internet egress off ở lab |
| Rủi ro | Demo không có đủ loại hoặc context khác vật lý; ghi pending riêng, không bù bằng mock rồi gọi là B |
| DoD | A và B có báo cáo riêng, CI regression PG không skip, C vẫn ghi PENDING HARDWARE nếu thiếu |

### S2-11 — Rà soát bảo mật và đo tải

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Đóng finding triển khai bảo mật/độ tin cậy bằng bằng chứng |
| Phạm vi | Origin/session revocation, field isolation, URL/DNS/TLS/secret, bounded load/slow clients, fault injection và M-08 dev benchmark |
| Ngoài phạm vi | Pentest chứng nhận, benchmark giả làm máy đích, topology production P0-17 |
| File dự kiến | Tests bảo mật/load harness; cập nhật LLD limits có số đo và báo cáo kiểm thử |
| Phụ thuộc | S2-10; các test unit bảo mật đã chạy từ task tương ứng |
| Cách làm | Reproduce threat cases theo review, redaction sentinel, event-loop probe/RSS/CPU, 10 chu kỳ cleanup; không đổi production chỉ để làm test xanh |
| Nghiệm thu | AC-08-6…11, AC-09-10/11; M-08-1…3 ở đúng môi trường |
| Kiểm thử | Cả valid/negative/edge matrix, tải chuẩn và vượt tải, version và sai số clock được ghi |
| Rủi ro | Máy CI nhanh không đại diện mini-PC; giữ pending máy đích nếu chưa có |
| DoD | Critical/High triển khai có bằng chứng xử lý hoặc không cho nghiệm thu task, không mất dấu residual vật lý |

### S2-12 — Nghiệm thu và cập nhật tài liệu

| Nội dung | Đặc tả |
|---|---|
| Mục tiêu | Ra quyết định hoàn thành trên evidence thật |
| Phạm vi | Chạy toàn bộ quality gates, đối chiếu AC, kế hoạch/biên bản C khi có phần cứng, update progress/traceability/implementation log và setup guide |
| Ngoài phạm vi | Tự duyệt ADR, tự merge, cộng P0 task chưa đạt mọi điều kiện, bắt đầu P1 |
| File dự kiến | Các tài liệu Sprint 2, ROADMAP/PROGRESS/TRACEABILITY/IMPLEMENTATION_LOG; không mã nếu chỉ nghiệm thu |
| Phụ thuộc | S2-11; M-09 cần hardware và quy trình an toàn; M-07-1 máy đích vẫn trước P0-17 |
| Cách làm | Từng AC ghi commit/test/env/evidence, tách designed/implemented/tested/accepted/unverified; Level C còn thiếu thì không tuyên bố physical compatible |
| Nghiệm thu | Mọi AC/M được quyết định bằng chứng hoặc pending có owner/gate rõ ràng |
| Kiểm thử | Ruff, format, pytest -rs PG bắt buộc, eval, Mermaid renderer, link/anchor, diff/secret review, CI |
| Rủi ro | Kết thúc code bị đánh đồng hoàn tất P0-09 trước C; báo cáo rõ trạng thái, chủ dự án duyệt phần còn mở |
| DoD | Báo cáo nghiệm thu tiếng Việt có bằng chứng, không PASS cho thiếu test/hardware, chủ dự án có bước tiếp rõ ràng |

## 3. Cổng nghiệm thu và công việc của chủ dự án

Trước code: duyệt D1…D5 hoặc yêu cầu sửa thiết kế. Trước B: có HA lab/version/certificate và tài khoản cấu hình tại máy, không gửi token qua PR/chat. Trước C: danh sách model/firmware và thiết bị an toàn, máy đích; với thiết bị nguy hiểm phải có quy trình được duyệt riêng. Trước P0-17/18: đo M-07-1 còn mở từ Sprint 1, hoàn thiện deployment/TLS và các gate liên quan; Sprint 2 không âm thầm nhận toàn bộ P0-17.

## 4. Hiệu chỉnh review R1–R5 và chia mốc giao hàng

Các bổ sung này ràng buộc S2-01/S2-08: triển khai gate durable→send-entry, receipt monotonic/baseline revision, deadline tuyệt đối và candidate invalidation/predicate chung theo LLD09 §10. DoD phải có regression DB đang pending, report trong send, trước ACK, sau deadline dù timer chưa chạy, retained report bị unavailable/untrusted/epoch mới; simulator vẫn chạy. S2-07 phải tách ordering entity/freshness capability và hồ sơ tin cậy từng capability. S2-10 phải kiểm Level B same-value/external fields trên HA pinned version; S2-12 không thay physical observation bằng command success.

| Mốc | Phần việc từ 12 task hiện hữu | Điều kiện thoát / phụ thuộc |
|---|---|---|
| Sprint 2A | S2-01 đầy đủ evidence contracts, simulator; S2-02/03/04 realtime | Contract và gate regression đạt, WS simulator/auth/isolation đạt; chưa cần HA thật |
| Sprint 2B | S2-05/06; phần light/switch/sensor của S2-07/08/09 | Phụ thuộc 2A contract, HA client và unknown-outcome/reconnect hoạt động cho tập đầu; qualification profile vẫn fail-closed |
| Sprint 2C | Phần còn lại S2-07/08/09: cover/climate/media_player/binary_sensor/lock; phần lab S2-10 | Phụ thuộc HA lifecycle B; fixture và lab theo domain, thiết bị nguy hiểm chưa được phép thử chỉ vì mapper có code |
| Sprint 2D | Hoàn tất S2-10, S2-11/12 và mọi regression liên mốc | Security/performance/integration, acceptance có evidence theo tầng; M pending không bị ghi PASS |

Không tạo task ID trùng hoặc đóng toàn S2-07/08/09 ở B khi phần C chưa xong; từng sub-scope review độc lập, task chỉ đóng khi đủ phạm vi gốc. Không giảm tám domain/P0 scope, không cộng tiến độ chỉ vì đạt mốc trung gian. Designed, mock-tested, laboratory-tested, physically verified có cột riêng cho từng capability/model.

Climate không có on_off: UI tương lai không hiện nút bật/tắt chung và AI không tạo on_off/tự chọn mode bật. Nếu hvac_mode hỗ trợ off thì có thao tác tắt rõ ràng; bật cần người chọn mode được hỗ trợ, hoặc hỏi làm rõ. Có thể đặt target_temperature nếu capability cho phép nhưng không hứa việc đó bật máy hay phòng đã đạt nhiệt độ. Đây là ràng buộc P0-11/P0-15 tương lai, không code UI/AI trong Sprint 2.

## 5. Hướng tổ chức repository đã thống nhất cho PR sau

Sau PR #3 được chủ dự án duyệt và merge, một PR riêng tổ chức tài liệu kỹ thuật theo bộ phận và reports/ tập trung: báo cáo điều hành, báo cáo bộ phận, decision register, review findings và approval records. Phải có phê duyệt của người trước triển khai và nghiệm thu. Giữ nguyên cấu trúc source kỹ thuật. Hướng tổ chức này đã được chủ dự án đồng ý; kế hoạch di chuyển cụ thể chưa thực hiện ở PR này, không di chuyển file hiện hữu.

## Bàn giao thực thi S2-01

S2-01 đã có code và bộ regression riêng, xem [hồ sơ thực thi](../05_backend/S2-01_EVIDENCE_EVENTS.md). S2-08 tiếp tục HA dispatch/mapping/correlation thực; không làm lại predicate chung. S2-02 nhận immutable capture và preload, chịu projection/stream consistency, bytes/count và resync khi capture lỗi. Mốc 2A mới hoàn tất phần nền S2-01; S2-02/03/04 chưa triển khai. 2B–2D giữ nguyên scope đã thiết kế. Không coi hoàn tất task nền là nghiệm thu P0-08/09.

## Bàn giao thực thi S2-02

S2-02 đã có code và regression riêng, xem [hồ sơ thực thi](../05_backend/S2-02_REALTIME_EVENT_HUB.md). DoD kỹ thuật: không đường enqueue chặn, trần chứng minh bằng test, seq không gap trong stream khỏe, task cleanup bounded. S2-03 nhận `session_key` mờ và quota trong `attach`; S2-04 nhận `Attachment`, vòng gửi `wait/begin_delivery/complete_delivery`, `CLOSE_CODES` và `release()` trong `finally`. S2-07/S2-09 nhận yêu cầu regression F2/F3 tại [ma trận nghiệm thu](../08_quality_assurance/SPRINT2_ACCEPTANCE.md#theo-dõi-finding-f2f3-cho-s2-07s2-09). Mốc 2A còn S2-03/S2-04; không coi S2-02 là nghiệm thu P0-08.

S2-03 đã có code và regression riêng, xem [hồ sơ thực thi](../05_backend/S2-03_WEBSOCKET_SECURITY.md). DoD kỹ thuật đã có bằng chứng tự động: không socket nào qua cổng khi thiếu phiên/Origin/membership (fixture + socket thật), hook sau commit, lease ≤ 30 s với đồng hồ giả, log không token. Phần "đóng ≤ 30 s trên socket thật dưới loop khỏe" cần transport S2-04 và đo S2-11. S2-02 đã tích hợp qua [PR #7](https://github.com/nguyenquangtiep/smart-home-future/pull/7) (main `73d672a`, CI main thành công). Bước kế: S2-04.

## Cập nhật S2-09 — 2026-12-07

Trạng thái S2-09: PARTIAL. Xem [S2-09](../07_iot_engineering/S2-09_HA_RECONNECT_RECOVERY.md) và [nghiệm thu](../08_quality_assurance/SPRINT2_ACCEPTANCE.md#cập-nhật-s2-09--2026-12-07).

## Cập nhật S2-10 — 2026-12-07 (PARTIAL)

Trạng thái: **PARTIAL** (ngày 2026-12-07). Nhánh `feat/s2-10-integration-ha-lab` từ `main` `56607f2`. Gói A (củng cố Level A, ca quyền người phê duyệt trong HA) đã thực hiện. Gói B (lab Level B tái lập được) có mã và script, chưa chạy. Gói C (Level B trên HA thật) **BLOCKED**: Docker daemon không chạy trên máy hiện tại và chưa có môi trường lab được ủy quyền. Level C chờ phần cứng. P0 giữ 7/18. Chi tiết: [S2-10](../08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md).
