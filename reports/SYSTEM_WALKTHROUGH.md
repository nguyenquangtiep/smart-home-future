# Đi theo một yêu cầu xuyên hệ thống

> **Tóm tắt.** Hướng dẫn này mô tả code hiện có, tách rõ tương lai. Không có web UI thật; người dùng hiện gọi REST hoặc CLI. Dữ liệu simulator không phải physical evidence.

```mermaid
sequenceDiagram
    actor U as Người dùng REST
    participant A as API và session
    participant C as ControlService
    participant P as PostgreSQL
    participant G as Simulator
    U->>A: cookie + POST command + Origin/CSRF
    A->>C: Actor đúng nhà, CommandRequest
    C->>C: policy, approval nếu nhạy cảm
    C->>P: giữ idempotency và DISPATCHING trước tác động
    C->>G: send capability/value
    G-->>C: StateReport simulated
    C->>C: state.apply và verification
    C->>P: status/audit, best effort sau tác động
    A-->>U: REST record, poll kết quả
```

## Luồng đã triển khai

| Mục tiêu / hành động / entry | File và hàm chính | Dữ liệu, DB, rule và lỗi | Kiểm thử / giới hạn |
|---|---|---|---|
| Cấp tài khoản: operator tạo owner qua CLI | auth/__main__.py, auth/store.py; create-owner, create_session | users/memberships, mật khẩu qua stdin/getpass, không đăng ký công khai; thiếu nhà/credential lỗi rõ | test_auth_service/test_auth_api; không UI đăng ký |
| Login: POST auth/login | api/routes/auth.py, api/security.py authenticate_request; AuthService.login/authenticate | email/password→cookie HttpOnly Secure Strict+CSRF; hash token trong sessions; throttle và Argon2 worker có trần; 401/429/503 | test_auth_api, test_login_rate_limit_concurrency, test_login_cancellation |
| Nạp cấu hình: startup/CLI | bootstrap.py load_configs/build_control, persistence/config_store.py load_all/replace_home | homes/floors/rooms/gateway/devices/placement, FK/version; DB là chuẩn, app dừng khi CLI ghi; invalid/empty từ chối | test_config_store/test_startup; discovery/import HA chưa có |
| Điều khiển: POST homes/{id}/commands | api/identity.py current_actor, control/policy.py evaluate, execution.py submit_command/_dispatch | Actor/CommandRequest/CommandRecord; membership đúng nhà, capability/min_role/online, idempotency fingerprint; 403/404/409/422/503 | test_homes_api/test_policy/test_execution |
| Xác nhận an toàn: owner POST confirmation | ControlService.confirm, policy.may_confirm, store.claim | claim một lần/có hạn, recheck requester+approver; approval không nâng quyền; nguy hiểm không tự chạy | test_hardening và test_auth_api; giữ runtime confirmation dù quy trình phát triển tự chủ |
| Lưu và dispatch | persistence/postgres.py create/save; ControlService._dispatch; SimulatorGateway.send | durable write trước tác động, gateway ack không success; source simulated; DB lỗi trước gửi không tác động | test_persistence/test_hardening_round2; gate R1 mới chỉ thiết kế, không mô tả là code hiện hành |
| Xác minh và hiển thị | on_report/_verification/_adopt_gateway_correlation; domain/state.py StateStore.apply/view | report accepted, giá trị/correlation/timestamp, pending không thay confirmed; timeout chưa xác minh; out-of-order bị lọc | test_hardening/test_issue_repro; quality/epoch/deadline R1–R3 là thiết kế Sprint2 chưa triển khai |
| Audit và khôi phục | control/audit.py, postgres.append_audit; recover/reconcile_interrupted | append-only audit, retention, lỗi sau tác động best effort; restart in-flight interrupted không resend | test_persistence/test_startup; không hứa audit không mất khi DB lỗi |
| Startup/shutdown | api/main.py lifespan, bootstrap.py build_control | mở stores, instance lock, recover, simulator seed/reconcile, đóng stores; config invalid fail-closed | test_startup; managed HA lifecycle/cleanup mở rộng chưa có |
| Agent mẫu | api/routes/agent.py, agent/graph.py/nodes.py/tools.py | câu hỏi→intent theo luật→reply, không gateway/tool execution/LLM thật | tests/eval, test_graph/test_tools; 7 ca eval không là AI planning benchmark |

Các file code trên nằm dưới src/smarthome/, test dưới tests/unit hoặc tests/integration. API input/output đầy đủ ở [Control API](../docs/05_backend/api/control-api.md), domain/DB ở [Database](../docs/05_backend/DATABASE_DESIGN.md). Mỗi lỗi phải đối chiếu code/status thực, không dùng luồng mục tiêu để khẳng định tính năng đã chạy.

## Luồng độ sáng và nguồn đèn — đã triển khai (V6.1, 2026-12-12)

Câu lệnh "đặt độ sáng" chỉ tạo bước độ sáng; "bật đèn ở mức N%" tạo hai bước nguồn rồi độ sáng; mỗi bước được xác minh riêng. Đèn tắt không bị bật ngầm. Chi tiết: [V6.1, mục 18.16.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## Luồng cổng trạng thái khi chuyển nhà — đã triển khai (V6.1, 2026-12-12)

Phản hồi REST, lệnh và thông điệp realtime đều phải khớp nhà đang mở trước khi vào trạng thái. Chi tiết: [V6.1, mục 18.16.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## Luồng tương lai — PLANNED

Realtime WS, HA discovery/report/reconnect, UI và Digital Twin, AI structured planning/plan execution, automation/conflict detection, memory/personalization đều chưa triển khai. Luồng dự kiến UI→REST→policy/control→DeviceGateway→evidence→WS→view không cho UI/AI gọi gateway. Xem [LLD](../docs/03_architecture/README.md), [AI](../docs/06_ai_engineering/README.md), [IoT](../docs/07_iot_engineering/README.md). Khi code xuất hiện phải bổ sung input/output, DB, lớp/hàm, business rule, security, lỗi, test và limitations cho từng luồng; không dựng walkthrough runtime giả.

## Luồng evidence và event đã triển khai — S2-01

Phần gate R1–R3 trước đây ghi planned nay đã có ở `ControlService._send_at_boundary/_verification/_adopt_gateway_correlation/_succeed`; các mô tả planned ở bảng nền phía trên chỉ là lịch sử trước S2-01. Đọc [hồ sơ thực thi](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) theo ba sequence diagram: durable commit → boundary → report; report trước ACK; quality/connectivity làm mất hiệu lực candidate. Tài liệu đó ghi input/output, lớp/hàm, DB, concurrency, lỗi và test cụ thể.

Ví dụ bật đèn: REST giữ nguyên Actor/CommandRequest → policy → create/save DISPATCHING → gate mở ở mark_dispatched → báo cáo simulated hợp lệ → consume candidate và succeeded → lưu kết quả/audit. External report trong lúc save chỉ đổi view, không xác minh. Nếu ACK trả context muộn, adopt phải đọc candidate hiện hành, không dùng giá trị giữ để hiển thị. Offline sau succeeded chỉ đổi trạng thái hiện tại, không sửa lịch sử. Public frozen payload được capture đồng bộ tại mutation; không gửi ra socket. Bước kế là S2-02, chưa có realtime frontend/HA thật.

## Luồng projection và Event Hub đã triển khai — S2-02

Ví dụ bật đèn, nối tiếp luồng S2-01: `ControlService._capture_command` tạo `CapturedEvent` → `EventHub.capture` so `event_capture_generation`, kiểm đèn thuộc nhà, cập nhật `HomeProjection`, cấp `seq`, tuần tự hóa một lần → cùng `bytes` vào `Subscription` của mọi kết nối nhà đó. Sự kiện `requested`, `dispatching`, `dispatched`, `succeeded` có `seq` liên tiếp; khi `succeeded`, lệnh rời `active_commands` nhưng sự kiện cuối vẫn được giao.

| Bước | File và hàm | Dữ liệu / lỗi | Test |
|---|---|---|---|
| Khởi động | `api/main.py` lifespan, `bootstrap.build_control(event_sink)`, `build_realtime` | Hub trước ControlService; recover → resync → reconcile → hydrate; preload overflow → realtime UNAVAILABLE, REST vẫn chạy | `test_memory_startup_hydrates_projection_and_shutdown_stops_scheduler`, `test_postgres_startup_adopts_awaiting_and_never_revives_unfinished` |
| Kết nối (S2-04 tương lai) | `EventHub.attach` | Quota, refresh stale, snapshot ≤ 1 MiB, đăng ký trong một bước | `test_attach_is_atomic_events_before_in_snapshot_after_in_queue` |
| Giao frame | `Subscription.begin_delivery/complete_delivery` | Tràn → `RESYNC_REQUIRED`; generation đổi → `STREAM_RESET` | `test_count_overflow_closes_only_the_slow_subscriber`, `test_capture_generation_change_resets_stream_and_requires_fresh_snapshot` |
| Bộ lập lịch | `RealtimeService.tick` | Rebuild khi cần, refresh stale, `expire_due_confirmations` | `test_stale_timer_publishes_once_without_synthetic_reports`, `test_confirmation_expiry_goes_through_control_service` |

Chưa có socket: luồng dừng ở hàng đợi trong bộ nhớ. Chi tiết bốn sơ đồ, đối chiếu runtime/DB và giới hạn ở [hồ sơ S2-02](../docs/05_backend/S2-02_REALTIME_EVENT_HUB.md).

## Luồng xác thực WebSocket đã triển khai — S2-03

Ví dụ: thành viên mở dashboard, trình duyệt gửi Upgrade với cookie, `Origin: https://home.example` và subprotocol `smarthome.realtime.v1`. Chưa có route stream sản xuất; luồng dưới đây được chứng minh qua route fixture trong test.

| Bước | File và hàm | Dữ liệu / lỗi | Test |
|---|---|---|---|
| Dispatch | `api/security.authenticate_connection` | HTTP giữ nguyên; WS ngoài `ws_routes` → đóng 1008 trước accept; scope lạ → 401 | `test_websocket_route_outside_the_allowlist_is_refused_before_accept` |
| Bắt tay | `WsAuthService.authenticate`, `origin_denial` | Query, subprotocol, Origin, cookie, membership → `WsAuthorization`; lỗi → 403, log chỉ mã | `test_handshake_refusals`, `tests/integration/test_s2_ws_protocol.py` |
| Kiểm lại | `start_due_revalidations`, `RevalidationGate.run`, `AuthService.revalidate_session` | 15 s, lease 30 s, không touch; DB lỗi/timeout → 1011 | `test_revalidation_never_touches_last_seen_but_observes_http_activity` |
| Thu hồi | `routes/members.remove_member` → `membership_changed` | Chỉ sau commit; rollback không thu hồi | `test_rolled_back_change_does_not_invalidate` (PostgreSQL) |
| Nhận vào hub (S2-04) | `attach_authorized`, `next_authorized_frame` | Kiểm quyền trước/sau attach và trước mỗi frame | `test_event_hub_session_quota_uses_the_opaque_session_key` |

Lệnh chờ xác nhận nay có một người quyết định duy nhất: `ControlService._claim` hoặc `_expire_if_due` giữ guard và ghi bền có điều kiện (F4). Chi tiết bốn sơ đồ ở [hồ sơ S2-03](../docs/05_backend/S2-03_WEBSOCKET_SECURITY.md).

## Luồng realtime đầu-cuối đã triển khai — S2-04

1. Trình duyệt mở `wss://…/api/v1/homes/home-demo/stream` với cookie phiên, `Origin` và subprotocol `smarthome.realtime.v1`.
2. Dependency toàn ứng dụng gọi `WsAuthService.authenticate`: giới hạn IP, giữ chỗ, tra phiên + membership trong worker có trần; thu hồi xảy ra trong lúc chờ làm bắt tay thất bại (F8). Bị từ chối → HTTP 403, không có close frame.
3. `StreamConnection` accept, kiểm lại quyền, `attach_authorized` chụp snapshot và đăng ký queue trong một bước, kiểm quyền + generation rồi gửi snapshot.
4. Khi simulator báo đèn bật, `ControlService` publish đồng bộ vào `EventHub`; sender lấy frame, kiểm quyền, gửi trong 2 s, rồi mới trả bytes của queue.
5. Bất cứ lúc nào: thu hồi (4401), DB lỗi/lease hết (1011), reset stream (1012), tràn hoặc gửi chậm (1013), client gửi dữ liệu (1008/1009). Bộ giám sát hủy và join mọi task trước khi đóng; `finally` trả quota và authorization.
6. Client (`StreamCache`) áp dụng `seq` kế tiếp, bỏ qua bản trùng, gặp khoảng trống thì reconnect lấy snapshot mới và hỏi REST về các lệnh không còn trong snapshot.

Lệnh vẫn chỉ đi qua REST + CSRF. [Hồ sơ S2-04 và năm sơ đồ](../docs/05_backend/S2-04_WEBSOCKET_DELIVERY.md).

## Luồng khởi động, vòng đời gateway và tắt máy — S2-05

1. `Settings` kiểm `SMARTHOME_HA_*` (host:port bắt buộc có cổng, mạng không quá rộng, cờ `ws://` chỉ ở local/test).
2. Lifespan mở CommandStore, ConfigStore, AuthStore; mỗi cái đăng ký `close` vào `AsyncExitStack` ngay khi có (F12). Lấy instance lock, đọc và kiểm `HomeConfig`.
3. `build_supervisor` dựng gateway `INACTIVE` theo `gateway_connections.kind`; gateway tắt chỉ ghi `DISABLED`. Gateway HA bật: kiểm URL, TLS, `secret_ref` và token, rồi `ADAPTER_NOT_IMPLEMENTED` (chưa có S2-06).
4. `build_control` tạo `ControlService` với listener có scope trên từng gateway và `gateway_available=supervisor.available`; `recover()` đổi lệnh dở thành `INTERRUPTED`, không gửi lại; projection được hydrate.
5. `start_gateways`: ≤ 4 gateway start cùng lúc trong ngân sách chung 30 s; simulator phát trạng thái ban đầu `SIMULATED` qua listener vào projection. Gateway chưa đồng bộ: thiết bị `OFFLINE` + `GATEWAY_OFFLINE`. `reconcile_interrupted(synced)` ghi kết quả đối soát một lần.
6. Khi chạy: lệnh tới gateway không `READY`/`DEGRADED` bị `REJECTED/GATEWAY_UNAVAILABLE` trước khi ghi hay gửi; gateway mất kết nối làm thiết bị offline, đồng bộ lại thì cảnh báo resolve.
7. Tắt máy (LIFO): từ chối lệnh mới (503 `SERVICE_STOPPING`) → khóa gateway → dừng WS auth và stream → dừng scheduler → `ControlService.shutdown()` (bỏ qua báo cáo muộn, hủy và join task, lệnh đang bay giữ cho recovery) → `stop_all()` gateway → đóng auth, config, command store (chờ worker, không mở lại kết nối; instance lock nhả cuối).

Không gửi lệnh nào trong lúc khởi động hay tắt máy. [Hồ sơ S2-05 và năm sơ đồ](../docs/07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md).

## Luồng kết nối Home Assistant — S2-06

Khi một gateway HA được bật trong cấu hình nhà, supervisor gọi `HomeAssistantGateway.start()`. Task chủ `_run` mở một epoch: phân giải và kiểm địa chỉ (`EndpointPolicy.resolve_pinned`), mở socket tới IP đã kiểm, TLS theo tên cấu hình, nâng cấp WebSocket không proxy/redirect; nhận `auth_required`, gửi token, nhận `auth_ok`; khởi động vòng nhận duy nhất; `subscribe_events` rồi `get_states`; sự kiện trong lúc đồng bộ vào buffer; snapshot đã kiểm và buffer chuyển cho `HaStateLedger`; gateway `READY` và bắt đầu ping 20 s. Sự kiện sau đó đi qua hàng đợi có trần tới worker riêng. Mất mạng → `BACKOFF` (thiết bị offline, `GATEWAY_OFFLINE`), chờ jitter, epoch mới. Token sai → `AUTH_FAILED`; chứng chỉ/địa chỉ/giao thức sai → `FAILED`; cả hai không thử lại. ControlService vẫn từ chối mọi lệnh tới gateway HA vì `commands_enabled=False`.

```mermaid
sequenceDiagram
    participant SV as GatewaySupervisor
    participant G as HomeAssistantGateway
    participant H as Home Assistant
    participant L as HaStateLedger
    SV->>G: start()
    G->>H: kết nối IP đã kiểm, TLS, auth
    G->>H: subscribe_events, get_states
    H-->>G: snapshot + sự kiện đã buffer
    G->>L: apply_snapshot (thô, chưa tin)
    G-->>SV: READY (lệnh vẫn bị từ chối)
```

[Hồ sơ S2-06 và năm sơ đồ](../docs/07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md).

## Luồng ánh xạ trạng thái Home Assistant — S2-07

1. `HaSession` nhận frame, đóng `Receipt(seq, at, mono)` ngay sau `recv()` (F19), parse chặt: `new_state: null` là tombstone, thiếu `new_state` là lỗi giao thức, `NaN`/`Infinity` bị từ chối (F20).
2. Khi đồng bộ: subscribe, `get_states`, `get_config` (đơn vị nhiệt độ) chung một deadline tuyệt đối (F18); sự kiện đến trong lúc đó được giữ trong buffer.
3. `HaMappingSink.apply_snapshot` reset sổ ghi của epoch mới, merge buffer theo `last_updated`, rồi báo **trạng thái** cho mỗi device đã cấu hình: online, offline (`unavailable`, gỡ, thiếu) hoặc unknown. Không có giá trị. Có entity thiếu → gateway `DEGRADED`.
4. Mỗi `state_changed` qua `HaStateLedger._apply` (F17): cũ hơn, trùng, xung đột, tombstone hay áp dụng. Sink gọi `map_entity` (thuần) và `ProfileRegistry.resolve`.
5. Sink phát báo cáo trạng thái, rồi báo cáo giá trị cho từng capability **đã đổi**: có hồ sơ → `evidence=reported`, `observed_at=last_updated`, `correlation_id=context.id`, `profile_revision`; không hồ sơ hoặc `assumed_state` → `unverified` với `UNTRUSTED_REPORT`/`ASSUMED_REPORT`.
6. `HomeAssistantGateway._emit` đưa báo cáo tới listener có phạm vi; `ControlService.on_report` hạ chất lượng từng capability (`_apply_unverified`), nhận giá trị tin cậy bằng `StateStore.apply(..., infer_connectivity=False)` (F2) và phát `device.view` qua `EventHub`.
7. Người vận hành đổi hồ sơ → `set_reliability_profiles` vô hiệu hóa thiết bị liên quan (F3): view mới hiện `unknown`, quyền xác minh lệnh mất.

[Hồ sơ S2-07, ma trận 8 domain và năm sơ đồ](../docs/07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md).

## Luồng gửi lệnh và xác minh Home Assistant — S2-08

Đường lệnh vẫn đi qua `ControlService` duy nhất: admission theo capability, lưu `DISPATCHING` bền, admission lần hai, rồi `HomeAssistantGateway.send()`. Gateway kiểm tra admission lần ba, chọn descriptor trong allowlist, gọi `mark_dispatched` ngay trước frame và gửi `call_service` một lần. ACK chỉ đưa lệnh sang `DISPATCHED`. Chỉ báo cáo khớp context của lệnh, đến sau ranh giới gửi và trong deadline, mới đưa lệnh sang `SUCCEEDED`. Chi tiết và sơ đồ tuần tự nằm trong [hồ sơ S2-08](../docs/07_iot_engineering/S2-08_HA_DISPATCH_VERIFICATION.md) (§2, §6, §8, §10).

## Luồng S2-09: hủy, nạp lại và khôi phục (2026-12-07, Level A)

Luồng chính: REST (cookie phiên và CSRF) → `ControlService` → bản ghi DISPATCHING trong PostgreSQL → frame dịch vụ tới HA đúng một lần → ACK và báo cáo trạng thái → xác minh bằng correlation → bản ghi terminal → Event Hub → client WebSocket. Chi tiết và sơ đồ: [S2-09](../docs/07_iot_engineering/S2-09_HA_RECONNECT_RECOVERY.md). Giới hạn không chặn: không có trình duyệt thật (client WebSocket mạng là phạm vi Backend); không có trigger nạp lại trên Windows; lịch sử revision chỉ trong tiến trình; nguyên nhân slow-client 1013 trên Windows chưa xác định, chuyển S2-11; phân loại lỗi HA cần Mức B; Mức B, Mức C, M-07-1, M-08, M-09 chưa thực hiện; P0 giữ 7/18.

## Luồng S2-10: kiểm chứng tích hợp và lab Level B (2026-12-07, PARTIAL)

Mức A dùng `MockHA` và PostgreSQL; mức B dùng HA thật qua WSS với CA lab và tài khoản không admin; mức C chờ phần cứng. Sơ đồ lab: mục 4 của [S2-10](../docs/08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md).

## Đánh giá AI và kiểm soát (G2)

Khi người dùng nhập yêu cầu, mô hình chỉ đề xuất. Các chốt kiểm soát quyết định: thiết bị phải thuộc nhà người gọi, giá trị phải hợp lệ, vai trò và xác nhận được áp dụng, chủ nhà phải duyệt đúng digest. Mỗi yêu cầu được trả lời ghi một bản ghi AI có `POLICY_VERSION`, không có nội dung yêu cầu.

Bộ đánh giá `planning_vi.jsonl` mô phỏng đầu ra của mô hình để kiểm tra các chốt này (61 kịch bản, 61/61 đạt). Chi tiết: [Đánh giá AI](../docs/06_ai_engineering/AI_EVALUATION.md), [Bằng chứng kiểm soát](../docs/09_security_and_governance/AI_CONTROL_EVIDENCE.md). Chất lượng mô hình thật chưa được đo.

## Hạn mức AI (V5.0.2)

Trước khi gửi yêu cầu tới nhà cung cấp AI, máy chủ giữ chỗ một lượt trong bảng `ai_quota_attempts`. Giao dịch này lấy khóa và kiểm mọi giới hạn: hệ thống, nhóm (riêng hoặc dùng thử), khách, mạng, số lần gọi cùng lúc, token. Hết lượt thì trả 429 kèm thời gian chờ và không gọi. Gọi xong (kể cả khi lỗi), lượt được đánh dấu hoàn tất cùng số token nhà cung cấp báo. Kế hoạch của phiên dùng thử mang bản băm của phiên, nên phiên khác không duyệt được. Chi tiết: [Quyền truy cập và hạn mức AI](../docs/06_ai_engineering/AI_ACCESS_AND_QUOTA.md).

## Hội thoại và phê duyệt (V5.0.3)

Trang Trợ lý giữ tối đa 10 lượt gần nhất và gửi kèm mỗi `POST /plans`. Máy chủ đặt chúng vào khối `<conversation>` không tin cậy, giữa dữ liệu nhà hiện tại và yêu cầu mới, rồi kiểm tra kế hoạch như mọi yêu cầu khác. Khi chủ nhà bấm "Xác nhận và thực hiện", trang gọi `approve` theo digest, rồi mới gọi `execute`. Với bước nhạy cảm, chủ nhà xác nhận trong hộp thoại và trang gửi `confirm_sensitive`. Lệnh nhạy cảm của thành viên nằm ở `awaiting_confirmation` và hiện trong `GET /approvals` của chủ nhà cho tới khi được quyết định hoặc hết hạn. Chi tiết: [thiết kế hội thoại](../docs/06_ai_engineering/AI_AGENT_DESIGN.md#9-ngữ-cảnh-hội-thoại-nhiều-lượt-v503), [ba khái niệm xác nhận](../docs/09_security_and_governance/SECURITY_AND_SAFETY.md#v503--ủy-quyền-xác-nhận-của-người-và-duyệt-kế-hoạch-ai).

**Phần hai: một yêu cầu đi qua định tuyến lai.** Ví dụ người dùng nhắn "Phòng khách nha." sau câu hỏi lại. Trang gửi `message`, `history`, cùng `context` và `context_token` của lượt trước. Server xử lý theo thứ tự:
1. Kiểm tra giới hạn số yêu cầu.
2. Kiểm tra chữ ký ngữ cảnh theo nhà và phiên.
3. Lọc ngữ cảnh theo thiết bị có thật (`api/routes/plans.py`).
4. Chạy bộ định tuyến (`agent/router.py`) với ảnh chụp trạng thái mới (`planner.snapshot`). Ngữ cảnh đang chờ phòng, nên quy tắc ghép thành "bật điều hòa phòng khách, 27°C".
5. `check_proposal` kiểm tra với policy.
6. Ghi bản ghi `route = deterministic`, rồi lưu kế hoạch có digest.

Câu không khớp quy tắc mới tới hạn mức AI và mô hình, với prompt gọn hơn. Chi tiết: [AI_AGENT_DESIGN.md §10](../docs/06_ai_engineering/AI_AGENT_DESIGN.md#10-định-tuyến-lai-quy-tắc-trước-ai-sau-v503-phần-hai).

## Luồng nội thất Legacy khi file GLB lỗi — đã triển khai (V6.1, 2026-12-12)

Mỗi món nội thất Legacy yêu cầu file GLB qua bộ đệm chung (`livingAssetLoader.ts`). Khi file đang tải, không vẽ gì; khi tải xong, vẽ bản sao của file; khi lỗi (404 hoặc nội dung không hợp lệ), vẽ hình thay thế bằng hộp (`Models.tsx`, `Apartment.tsx`) tại đúng vị trí cũ, và trang Legacy hiện thông báo đếm số file lỗi. Bộ tải dùng bộ giải mã meshopt cho file nén. Tải lại trang là cách duy nhất để thử lại. Chi tiết: [V6.1, mục 18.18.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

Đo độ trễ từ trạng thái xác nhận đến khung hình: lệnh được gửi qua REST (cùng đường đi của ứng dụng); thông điệp realtime được ghi lại kèm thời điểm nhận bằng lớp bọc `WebSocket` trong trình duyệt; khung hình đầu tiên có số đèn khác trước lệnh được ghi lại bằng bộ lấy mẫu của `LivingStats3D`. Ba mốc dùng chung một đồng hồ `performance.now`. Chi tiết: [V6.1, mục 18.18.6](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

Realtime chỉ hoạt động khi máy chủ có `SMARTHOME_ALLOWED_ORIGINS` khớp với origin của trình duyệt. Thiếu cấu hình, WebSocket bị từ chối với HTTP 403 và giao diện hiển thị "Mất kết nối trực tiếp".

## Luồng rèm và ánh sáng cửa sổ — Phase 5C (lượt đầu, 2026-12-12)

Vị trí rèm đi theo đường: lệnh REST → backend xác nhận → trạng thái thiết bị → `confirmedCurtainClosures` (đích) → `CurtainMesh` (vị trí đang vẽ, chuyển động từng khung) → `CurtainPresentationContext` → đèn cửa sổ phòng khách (`daylightOpenness`). Vị trí đang vẽ chỉ tồn tại trong renderer; không gửi lên backend. Hình học mỗi cánh được ghi tại chỗ (`shapeCurtainGeometry`), không tạo lại. Chi tiết: [V6.1, mục 18.19.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## Luồng rèm: từ trợ lý đến ánh sáng ban ngày (Phase 5C, lượt hoàn tất, 2026-12-12)

1. Người dùng gửi yêu cầu tại trang trợ lý; bộ định tuyến xác định tạo kế hoạch.
2. Kế hoạch đi qua phân quyền, chính sách, phê duyệt (nếu cần), thực thi và xác minh.
3. Trạng thái xác nhận được ghi và phát qua WebSocket (`device.view`); REST là đường dự phòng.
4. Trình duyệt cập nhật bộ nhớ đệm. Chuyển động rèm là trạng thái trình bày; đích chỉ lấy từ vị trí xác nhận.
5. Ánh sáng ban ngày theo độ mở của rèm đang vẽ, cộng khuếch tán theo phòng; đêm bằng 0.

Lưu ý vận hành: máy chủ giới hạn 20 lần bắt tay WebSocket mỗi IP trong 60 giây. Kiểm thử mở nhiều trang sẽ chạm giới hạn này ([mục 18.21.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).

## Đọc hình học rèm khi kiểm thử (Phase 5C, 2026-12-12)

Lớp trình bày ghi độ đóng đã vẽ vào một bản đồ chỉ-đọc. Bản đồ này có khi cảnh Living 3D được gắn (không cần `?stats=1`) và được kiểm thử trình duyệt dùng để so với giá trị xác nhận. Không có đường ghi ngược về trạng thái thiết bị ([mục 18.22.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).

## Điểm đánh dấu tầng lầu và màn hình tivi (Phase 5E, 2026-12-13)

Điểm đánh dấu: hợp đồng thiết bị lưu độ cao theo tầng → `sceneMarkers` giữ độ cao đó → `markerScenePosition` cộng độ cao sàn của phòng từ `LIVING_HOME.floors` → `DeviceMarkers3D` đặt điểm đánh dấu trong cảnh. Bản đồ 2D chỉ dùng toạ độ ngang. Không có độ cao nào được viết cứng cho từng thiết bị ([mục 18.26.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).

Màn hình tivi: trạng thái đã xác nhận → `LivingAppliances3D` → khi bật, dùng khung cảnh từ `livingScreenContent.ts` (vẽ một lần, lưu lại); khi tắt, màu tối; khi không rõ, màu xám. Không gửi lệnh, không đổi trạng thái ([mục 18.25.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).

## Thiết bị hiển thị trong cảnh Living (Phase 5D, 2026-12-13)

Luồng: trạng thái đã xác nhận của thiết bị → `applianceStates` (thuần, không ghi) → `LivingAppliances3D` (màn hình, cánh quạt, đèn trạng thái). Trạng thái không xác định không bao giờ được vẽ như tắt. Điểm gắn của tầng lầu được cộng độ cao tầng ở cảnh mới ([mục 18.24.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).

## Góc nhìn thiết bị và chế độ điểm đánh dấu (Phase 5E, 2026-12-13)

Chọn thiết bị trong khung "Kiểm tra chi tiết" → `inspectDevice` đặt phòng, tầng và mục tiêu → `deviceFocusPose` (`livingRoomCamera.ts`) tìm tường gần nhất có thiết bị, lùi camera vào trong phòng, bỏ qua vị trí vướng nội thất, rồi đặt camera ở độ cao mắt hướng về thiết bị. Cắt tường (`livingCutaway.ts`) giữ tường mang điểm nhìn, nên khóa cửa hay thân điều hòa gắn trên tường vẫn hiện.

Điểm đánh dấu: `markerIsVisible` (`livingMarkers.ts`) quyết định điểm nào hiện theo chế độ Tất cả, Thông minh hoặc Ẩn. Cảnh 3D và bản đồ 2D dùng cùng hàm. Số thiết bị cần chú ý được hiện bằng chữ ở mọi chế độ. Đổi chế độ hoặc góc nhìn không gửi lệnh ([mục 18.27.2 và 18.27.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).

Quạt, rèm và đồng hồ nhà: `useReducedMotion` theo dõi cài đặt giảm chuyển động trong lúc đang mở trang ([mục 18.27.7](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).

Hạn chế: góc nhìn tổng quan vẫn để điểm đánh dấu tivi che giữa màn hình (P5E-1). Hành lang chưa đạt (P5E-6).

## Hành lang, ánh sáng ban đêm và điều hướng tầng (Phase 5E, chấp nhận cục bộ, 2026-12-13)

Camera phòng hẹp: `roomInspectionPose` (`livingRoomCamera.ts`) tìm cạnh không có tường của chính phòng bằng `openSides`, đo khoảng nhìn qua cạnh đó bằng `distanceToFirstWall` (dừng ở tường hoặc phần cầu thang ở tầng thấp hơn) và nhắm tới đó nếu đủ 2 m. Không đủ thì giữ tâm phòng ([mục 18.28.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).

Chọn tầng: `chooseFloor` (`ModelPage.tsx`) thoát khỏi xem phòng hoặc thiết bị ở tầm mắt và đưa camera về tầng đã chọn ([mục 18.28.5](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).

Ánh sáng: không đổi mã chiếu sáng. Bằng chứng và phương pháp đo nằm ở [mục 18.28.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

Trạng thái đối tượng: `applianceStates` chỉ cho nguồn bật hoặc tắt từ `confirmed` và `simulated`. Kiểm thử bao phủ cả sáu giá trị của backend.


## Luồng trợ lý có công cụ (Phase 6A, 2026-12-13)

**Đọc phần này trước.** Có hai đường xử lý một yêu cầu. Đường xác định xử lý lệnh rõ ràng và không gọi mô hình. Đường mô hình chỉ được dùng khi bộ định tuyến không hiểu trọn vẹn yêu cầu. Khi bật cờ công cụ, đường mô hình là một vòng lặp đọc-rồi-đề-xuất có giới hạn.

```mermaid
sequenceDiagram
    autonumber
    participant U as Người dùng
    participant R as Route /plans
    participant P as Planner
    participant D as Bộ định tuyến xác định
    participant L as Vòng lặp công cụ
    participant M as Mô hình (nhà cung cấp)
    participant T as Công cụ chỉ đọc
    participant G as Kiểm tra và cổng xác nhận

    U->>R: Yêu cầu (đã xác thực, có vai trò và nhà)
    R->>P: plan_request(actor, tool_limits)
    P->>D: route(yêu cầu)
    alt Lệnh rõ ràng
        D-->>P: kế hoạch xác định
        P->>G: check_proposal
    else Cần mô hình và cờ bật
        loop Tối đa N lượt, M lần gọi
            P->>L: run_tool_loop
            L->>M: complete_turn (đặt chỗ quota)
            M-->>L: văn bản hoặc lệnh gọi
            alt Lệnh gọi đọc
                L->>T: công cụ đọc (nhà của actor)
                T-->>L: kết quả hoặc mã lỗi
            else propose_plan
                L-->>P: đề xuất (chưa chạy)
            end
        end
        P->>G: check_proposal (nếu có đề xuất)
    end
    G-->>R: kết quả: đã kiểm tra, cần xác nhận hoặc từ chối
    R-->>U: kế hoạch, không phải kết quả thực thi
```

**Luồng dữ liệu.** Danh tính, vai trò và nhà đi từ phiên của máy chủ vào `Actor`. Mô hình không gửi giá trị nào trong số đó. Công cụ đọc dùng `ControlService` và `device_entry` (cùng hàm với lời nhắc cũ). Không có kho trạng thái mới.

**Tệp chính.**
| Tệp | Vai trò |
|---|---|
| `agent/tool_contract.py` | Kiểu trung lập và giao thức nhà cung cấp |
| `agent/tool_registry.py` | Bộ công cụ, kiểm tra đối số, giới hạn kết quả |
| `agent/tool_loop.py` | Vòng lặp có giới hạn và mã kết thúc |
| `agent/llm.py` | Chuyển đổi Anthropic và Gemini, lỗi có mã cố định |
| `agent/quota.py` | Đặt chỗ quota theo lượt |
| `agent/planner.py` | Nhánh công cụ dùng chung đường kiểm tra |
| `api/routes/plans.py` | Đọc cờ, đặt ngân sách lượt |

**Bẫy thường gặp.**
- Nhà cung cấp không khai báo `supports_tools` không bao giờ vào vòng lặp, dù có `complete_turn`.
- Tên nhà cung cấp trong bản ghi phải thuộc `anthropic` hoặc `gemini`; nếu không, bản ghi tương tác không được tạo.
- Một lỗi quota không được bắt trong vòng lặp; nếu bắt, người dùng sẽ thấy kế hoạch rỗng thay vì thông báo quota.

**Giới hạn.** Giới hạn token kiểm tra trước mỗi lượt, nên một lượt có thể vượt một lần. Hạn mức cứng nằm ở quota.

## Ý định, phân giải và xác nhận (Phase 6B, 2026-12-13)

**Đọc phần này trước.** Trước Phase 6B, một kế hoạch do mô hình đề xuất chỉ chạy khi câu nói có động từ điều khiển trong danh sách cố định và nêu tên thiết bị. Từ Phase 6B, mô hình trước tiên khai một **khung ý định** qua công cụ chỉ đọc `declare_intent`. Máy chủ phân giải khung đó thành thiết bị cụ thể từ dữ liệu tươi của nhà, rồi cổng theo rủi ro quyết định bước nào chạy ngay, bước nào phải xác nhận. Sơ đồ đầy đủ nằm trong [ADR 0015](../docs/03_architecture/adr/0015-semantic-intent-and-dynamic-planning.md), mục 5.

**Ví dụ thực tế trong nhà demo.** Người dùng nói "Trong nhà nóng quá, làm cho mát bớt đi":

1. Mô hình gọi `declare_intent` với `basis=inferred`, phạm vi là các thiết bị có điều khiển bật tắt.
2. Công cụ trả về các ứng viên và các thiết bị bị loại kèm lý do. Nếu đèn phòng khách đang tắt và trạng thái đáng tin, nó được ghi là "đã ở trạng thái yêu cầu", không bị coi là lỗi.
3. Mô hình đề xuất kế hoạch. Mọi bước phải nằm trong tập ứng viên; bước ngoài tập bị từ chối.
4. Vì yêu cầu là suy ra, kế hoạch **không chạy** mà được đề nghị xác nhận kèm thiết bị, giá trị và các thiết bị bị loại.

**Các trường hợp phân biệt được.**

| Tình huống | Câu trả lời của hệ thống |
|---|---|
| Nhà không có thiết bị điều khiển được việc đó | Nêu rõ là nhà chưa có thiết bị phù hợp (không nói "trợ lý AI đang tắt") |
| Thiết bị chưa có trạng thái tươi | Không đoán; hỏi lại khi có trạng thái |
| Mọi thiết bị đã ở trạng thái yêu cầu | Cho biết không cần thay đổi gì |
| Yêu cầu có điều kiện ("khi trời tối…") | Chỉ là gợi ý; không chạy gì |
| Yêu cầu gọi tên một thiết bị, đúng một thiết bị | Chạy qua chính sách hiện có |
| Yêu cầu gọi tên hai thiết bị trở lên | Đề nghị xác nhận |
| Yêu cầu liên quan đến khóa cửa | Không bao giờ chạy theo lời nói |

**Điều không thay đổi.** Chính sách, phân quyền, kiểm tra trạng thái khi thực thi, nhật ký và luồng xác minh của `control/` đều giữ nguyên. Công cụ `declare_intent` không thay đổi thiết bị. Mô hình không có công cụ thực thi.

**Giới hạn cần biết.** Phân giải và cổng là xác định, nên kiểm thử đáng tin ở mức này. Việc mô hình hiểu đúng câu nói tiếng Việt chưa được kiểm chứng với mô hình thật. Bộ định tuyến xác định vẫn trả lời trước với một số câu (điều kiện, loại trừ, một số truy vấn), nên các câu đó không tới mô hình.

## Đánh giá ngữ nghĩa và kết quả định tuyến (Phase 6B, chưa chấp nhận, 2026-12-13)

Luồng của một yêu cầu đi qua các bước sau, và mỗi bước có một kiểm tra riêng:

```mermaid
flowchart TD
    A[Câu nói của người dùng] --> B{Bộ định tuyến xác định}
    B -->|Mọi từ được giải thích| C[Kết quả đầy đủ: ready, answered, advisory, cancelled]
    B -->|Còn từ chưa giải thích| D[Chuyển sang mô hình: PARTIAL_UNDERSTANDING]
    B -->|Không hiểu| D
    D --> E[Khung ý định do mô hình khai]
    E --> F[Phân giải xác định trên dữ liệu thật]
    F --> G{Cổng xác nhận}
    G -->|Gọi tên, một thiết bị, không nhạy cảm| H[ready]
    G -->|Suy ra, nhiều thiết bị, khóa, cửa| I[needs_confirmation]
    C --> G
```

- **Điểm đo:** trình chạy `eval/scripts/run_semantic_eval.py` đưa 120 ca qua đường này. Điểm mất chính nằm ở bước phân giải và ở nhánh xác định, không ở bước mô hình giả lập.
- **Lỗi vừa tìm ra và sửa:** một mệnh đề không được hiểu bị bỏ qua khi câu trả lời là "đã xong" (lượt hai AI-CTX-01); một kế hoạch từ chối bị cứu bởi kế hoạch tạo lại; bước thiết bị không có bật/tắt làm mọi phòng có cảm biến thành "chưa đủ dữ liệu".
- **Lỗi còn lại:** `MUL-09` vẫn bỏ im lặng mệnh đề đèn; `SCO-07` nhóm không gọi tên vẫn `ready`; `satisfied-02` và kiểm thử định tuyến `kéo` hồi quy. Xem [ADR 0015, mục 11.6](../docs/03_architecture/adr/0015-semantic-intent-and-dynamic-planning.md).
- **Từ vựng hàm:** danh sách từ không mang hành động được chuẩn hóa khi nạp mô-đun, vì bộ chuẩn hóa tiếng Việt dời dấu thanh (ví dụ "hoàn" thành "hòan"). Nếu không, các từ như "hoàn toàn" không bao giờ khớp.

## Luồng 6B sau hiệu chỉnh: đường xác định và xác nhận

1. Câu đi qua bộ định tuyến xác định. Nếu một mệnh đề điều khiển không có thiết bị được lập kế hoạch, câu bị coi là chưa hiểu đầy đủ và không chạy (C-6B-18).
2. Kế hoạch đã phân giải được kiểm tra: chỉ một bước trên một thiết bị được gọi tên mới chạy ngay; còn lại thành `needs_confirmation` (C-6B-17).
3. Từ chối được phân loại: theo vai trò hoặc nhà (`authorization_denied`), theo luật chỉ đọc (`policy_denied`), hoặc lỗi kiểm tra (`rejected`) (C-6B-11).
4. Mô hình thật, khi có, chỉ đề xuất. Đề xuất đi qua cùng cổng và cùng chính sách; không chạy trước khi người dùng xác nhận kế hoạch được lưu trên máy chủ.

```mermaid
flowchart LR
  A[Câu người dùng] --> B[Định tuyến xác định]
  B -->|đủ mệnh đề| C[Kế hoạch đã phân giải]
  B -->|thiếu mệnh đề| M[Mô hình: chỉ đề xuất]
  M --> C
  C --> D{Một bước, một thiết bị được gọi tên?}
  D -->|có| R[ready]
  D -->|không| N[needs_confirmation]
  C --> X{Bị từ chối?}
  X --> T[authorization_denied / policy_denied / rejected]
```

Giới hạn còn lại: kế hoạch bị cổng chặn chỉ hỏi bằng chữ, chưa hiện bước (xem báo cáo đánh giá, cụm A). Loại trừ viết trong câu chưa được phân tích.

## Luồng kế hoạch chờ xác nhận và khung đa mệnh đề (Phase 6B, 2026-12-13)

```mermaid
flowchart TD
    A[Tin nhắn người dùng] --> B[Khung ý định: nhiều mệnh đề, loại trừ]
    B --> C{Từ loại trừ mà không khai báo?}
    C -- Có --> H[Hỏi lại, không chạy]
    C -- Không --> D[Giải quyết từng mệnh đề trên dữ liệu thật]
    D --> E{Mỗi mệnh đề có bước?}
    E -- Không --> H
    E -- Có --> F{Lời chấp nhận không có đề nghị trước?}
    F -- Có --> H
    F -- Không --> G[Kế hoạch chờ xác nhận: lưu, băm gồm ghi chú]
    G --> I[Người dùng duyệt đúng bản băm]
    I --> J[Kiểm tra lại quyền, chính sách, trạng thái trước khi chạy]
```

Mỗi bước chờ xác nhận không bao giờ chạy trước khi duyệt. Bước đã đúng sẵn không được đưa vào kế hoạch. Xem ADR 0015 mục 13 và 14.

## Xác nhận kế hoạch có loại trừ (Phase 6B, chấp nhận cục bộ, 2026-12-13)

Luồng dưới đây áp dụng cho yêu cầu có loại trừ như "bật đèn trần phòng khách, ngoài điều hòa ra". Mọi bước đều đi qua cùng một vòng đời kế hoạch và cùng một bộ quản trị.

```mermaid
flowchart TD
    A[Yêu cầu của chủ nhà] --> B{Bộ định tuyến xác định<br/>hiểu đầy đủ?}
    B -- Có, không có loại trừ --> C[Kế hoạch chạy trực tiếp<br/>nếu đúng một bước]
    B -- Không --> D[Mô hình đề xuất khung ý định<br/>qua công cụ chỉ đọc]
    D --> E[Phân giải theo phạm vi thật<br/>loại trừ có cấu trúc]
    E -- Không chắc --> F[Hỏi lại: fail closed]
    E -- Chắc --> G[Kế hoạch chờ xác nhận<br/>hiện thiết bị, giá trị, loại trừ]
    G --> H{Chủ nhà xác nhận?}
    H -- Không --> I[Hủy: không gửi lệnh]
    H -- Có --> J[Kiểm tra lại quyền, chính sách, trạng thái]
    J -- Đổi trạng thái hoặc quyền --> K[Yêu cầu xác nhận lại]
    J -- Hợp lệ --> L[Gửi lệnh đúng kế hoạch đã hiển thị]
```

- **Bước dừng quan trọng nhất:** giữa G và L không có lệnh nào được gửi. Lần bấm thứ hai hoặc xác nhận lặp lại bị từ chối (409) và không tạo thêm lệnh.
- **Thiết bị bị loại:** dòng "Đã loại trừ, sẽ không thay đổi" hiện trong thẻ. Nếu mô hình đề xuất thiết bị bị loại, toàn bộ kế hoạch bị từ chối và không ai có thể xác nhận. Đây là lựa chọn đóng kín, còn chờ quyết định của chủ sở hữu.
- **Hai lần xác nhận:** kế hoạch đường mô hình có hộp thoại xác nhận lần hai vì bước có `require_confirmation`. Kế hoạch đường xác định trong kiểm thử c47 chỉ cần một lần bấm. Quy tắc này còn chờ duyệt.
- **Giới hạn:** kịch bản trình duyệt dùng mô hình thử nghiệm cố định. Không có kết quả nào trong mục này là xác thực LLM thật.

## Cập nhật 2026-12-13: luồng xác nhận và đề xuất lại

Luồng xác nhận sau khi tách hai cổng:

```mermaid
flowchart TD
    P[Kế hoạch được kiểm tra] --> Q{Có bước cần<br/>xác nhận chính sách?}
    Q -->|không| O[needs_confirmation:<br/>chủ sở hữu duyệt một lần]
    Q -->|có: khóa, cửa| O2[needs_confirmation +<br/>policy_confirmation: hai lần xác nhận]
    O --> X[Thực thi chạy lại chính sách]
    O2 --> X
```

Luồng đề xuất lại khi bị loại trừ:

```mermaid
flowchart TD
    A[Mô hình đề xuất] --> V{Có thiết bị bị loại trừ?}
    V -->|không| K[Kiểm tra bình thường]
    V -->|có| R[Từ chối toàn bộ, không lệnh nào]
    R --> F{Đã sửa lần nào chưa?}
    F -->|chưa| S[Gửi phản hồi có cấu trúc, đề xuất lại]
    S --> A
    F -->|rồi| C[Câu hỏi làm rõ, mã REPLAN_EXHAUSTED]
```

Lưu ý: luồng đề xuất lại chỉ áp dụng cho lỗi loại trừ. Lỗi phạm vi, chính sách, quyền và thiết bị không tồn tại không được đề xuất lại.

## Cập nhật 2026-12-13: luồng ngữ cảnh hội thoại (Phase 6C)

```mermaid
flowchart TD
    T[Lượt người dùng] --> V{Xác minh ngữ cảnh đã ký}
    V -->|sai chữ ký, sai hộ, sai phiên, thiếu thời gian| R[CONTEXT_REJECTED: bỏ ngữ cảnh]
    V -->|quá 30 phút| E[CONTEXT_EXPIRED: bỏ ngữ cảnh, kể cả lời đề nghị]
    V -->|hợp lệ| G[Kiểm tra lại với dữ liệu hiện tại]
    G --> P[Lập kế hoạch: yêu cầu mới thắng ngữ cảnh]
    R --> P
    E --> P
    P --> A{Lượt được chấp nhận?}
    A -->|có| S[Gia hạn: issued_at = bây giờ, ký lại]
    A -->|không: giới hạn tốc độ, hạn mức| N[Không gia hạn]
```

Tải lại danh sách kế hoạch chờ không đi qua luồng này. Token khôi phục mang thời điểm tạo kế hoạch, nên không gia hạn bộ nhớ.

Chi tiết và giới hạn: `docs/03_architecture/adr/0016-conversation-context-working-memory.md`.

## Cập nhật 2026-12-13: luồng sửa một kế hoạch đang chờ (Phase 6C)

Ví dụ: người dùng yêu cầu "Đèn phòng khách hơi chói, chỉnh giúp tôi với." Hệ thống đề xuất độ sáng 60 và giữ kế hoạch A. Sau đó người dùng nói "Cái đèn đó chỉnh lại 40 phần trăm giúp tôi nhé."

```mermaid
sequenceDiagram
    participant U as Người dùng
    participant R as Tuyến lập kế hoạch
    participant M as Mô hình (hoặc bộ đóng thế QA)
    participant P as Bộ lập kế hoạch
    participant S as Kho kế hoạch
    U->>R: Yêu cầu sửa, kèm token ngữ cảnh
    R->>R: Nhận revision (một lần dùng)
    R->>M: Gửi yêu cầu có kế hoạch A làm ngữ cảnh
    M-->>P: Đề xuất bước độ sáng 40, khai báo sửa bước đó
    P->>P: Kiểm tra căn cứ theo giá trị với bước của A
    alt Có căn cứ
        P-->>R: CORRECTION_GROUNDED
        R->>S: Lưu kế hoạch B (chờ xác nhận)
        R->>S: Rút kế hoạch A
        R-->>U: Trả kế hoạch B để xác nhận, chưa gửi lệnh
    else Không có căn cứ
        P-->>R: CORRECTION_UNGROUNDED
        R-->>U: Hỏi lại, giữ kế hoạch A ở trạng thái không thực thi được
    end
```

**Điều kiện quan trọng.** Kế hoạch B không được thực thi cho đến khi người dùng xác nhận riêng nó. Kế hoạch A không thể duyệt hay chạy sau khi bị rút. Phát lại token cũ bị từ chối bằng `CONTEXT_STALE`, không tạo kế hoạch và không gửi lệnh.

Chi tiết và giới hạn: `docs/06_ai_engineering/PHASE_6C_EVALUATION_REPORT.md`; ADR 0016, mục 21 đến 23.

## Cập nhật 2026-12-13: luồng sở thích cá nhân (Phase 6D)

Sở thích được áp dụng trước khi kế hoạch qua kiểm soát quản trị. Đường nét đứt là nhánh không bao giờ nhận sở thích.

```mermaid
sequenceDiagram
    participant U as Người dùng
    participant API as API sở thích
    participant ST as Kho sở thích
    participant PL as Lập kế hoạch
    participant G as Quản trị và xác nhận
    U->>API: Đặt 22,5 °C với confirmed=true
    API->>ST: Lưu theo phiên bản, ghi nhật ký không có giá trị
    U->>PL: Thêm điều hòa phòng ngủ
    PL->>ST: Đọc sở thích đang dùng
    PL->>G: Kế hoạch có nguồn và phiên bản
    G-->>U: Chờ xác nhận
    U->>G: Duyệt
    G->>ST: Kiểm tra lại sở thích trước khi lệnh chạy
    G-->>U: Chặn nếu sở thích đã đổi, không gửi lệnh nào
```

**Điểm kiểm tra quan trọng:**

- Khi tắt, xóa, hết hạn hoặc đổi giá trị, kế hoạch đang chờ không được duyệt. Kết quả là `PREFERENCE_CHANGED`.
- Khi gỡ thành viên, dữ liệu sở thích của người đó trong nhà đó bị xóa. Kiểm chứng trên PostgreSQL vẫn mở.
- Yêu cầu đi qua nhánh mô hình không nhận sở thích. Đây là quyết định có chủ đích.

Bằng chứng: `docs/06_ai_engineering/PHASE_6D_EVALUATION_REPORT.md`.

## Cập nhật 2026-12-13: luồng cổng phát hành và truy vết prompt (Phase 6E)

Mỗi yêu cầu đi qua nhánh mô hình được ghi một dấu vân tay băm của mẫu prompt. Dấu vân tay không chứa nội dung yêu cầu.

```mermaid
flowchart LR
    Req[Yêu cầu nhánh mô hình] --> Fp[Băm mẫu prompt và schema công cụ]
    Fp --> Rec[Bản ghi tương tác với prompt_fingerprint]
    Rec --> Gate[Cổng phát hành đọc bằng chứng]
    Gate --> Out[PASS FAIL UNVERIFIED hoặc NOT_APPLICABLE]
```

Cổng phát hành không chạy lại đánh giá. Nó đọc các tệp kết quả đã ghi và so với ngưỡng trong `eval/release_gates.json`. Thiếu bằng chứng, thiếu ngưỡng hoặc bằng chứng mô phỏng cho cổng mô hình thật đều cho UNVERIFIED, không bao giờ PASS.

Hai khoảng trống của Phase 6D đã được kiểm thử động: sở thích không xuất hiện trong phản hồi công cụ đọc, và lệnh một lần không thay đổi sở thích dài hạn.

## Luồng tải Mô hình 3D sau Phase 6F (2026-12-13)

Trang Mô hình tải riêng từng cảnh khi cảnh đó được hiển thị. Chuyển sang Living gỡ canvas nhà mẫu cũ, và nhãn nhà mẫu cũ biến mất cùng canvas.

```mermaid
sequenceDiagram
  participant U as Người dùng
  participant P as Trang Mô hình
  participant L as Gói Living
  participant H as Gói nhà mẫu cũ
  U->>P: Chọn nhà Living
  P->>L: Tải LivingHouse3D khi cần
  L-->>P: Cảnh Living sẵn sàng
  U->>P: Chọn nhà mẫu cũ
  P->>H: Tải HouseScene khi cần
  H-->>P: Khôi phục tư thế camera đã ghi nhớ
```

- **Trạng thái thiết bị:** không đổi. Cảnh chỉ đọc trạng thái đã có từ máy chủ, không tạo nguồn trạng thái mới.
- **Giới hạn:** trên máy chủ, tài khoản chủ nhà không có quyền đọc nhà Living, nên giao diện Living là bản xem trước kiến trúc. Kiểm tra chuyển nhà không xác nhận trạng thái thiết bị Living.
- **Bằng chứng:** `PHASE_6F_ACCEPTANCE_ASSESSMENT.md`, mục 5.

## Luồng cổng phát hành (Phase 6E và đề xuất Phase 7, 2026-12-14)

Cổng phát hành tách hai câu hỏi: "có chấp nhận cục bộ được không" và "có đủ điều kiện sản xuất không". Máy đọc cấu hình và bằng chứng, không chạy mô hình và không sửa ngưỡng.

```mermaid
flowchart LR
  C["eval/release_gates.json<br/>36 cổng, ngưỡng cố định"] --> R["release_gate.py"]
  E["Tệp bằng chứng<br/>(JSON trong eval/results)"] --> R
  R --> O{"Kết quả từng cổng"}
  O -->|Đạt ngưỡng| P["PASS"]
  O -->|Không đạt hoặc bất biến an toàn khác 0| F["FAIL"]
  O -->|Thiếu bằng chứng hoặc cần người, hạ tầng| U["UNVERIFIED"]
  P --> L{"Mọi cổng cục bộ PASS?"}
  L -->|Có| LA["Chấp nhận cục bộ"]
  U --> PR{"Mọi cổng phát hành PASS?"}
  PR -->|Không| NE["NOT_ELIGIBLE<br/>sản xuất"]
```

- **Hiện trạng (2026-12-14):** 23 PASS cục bộ; 13 UNVERIFIED phát hành; sản xuất `NOT_ELIGIBLE`.
- **Vì sao không đổi thành đạt:** bằng chứng mô hình thật hiện có nằm sai đường dẫn so với cổng và không có tập held-out, nên máy ghi UNVERIFIED là đúng.
- **Bằng chứng:** `eval/release_gates.json`, `eval/scripts/release_gate.py`, `docs/06_ai_engineering/PHASE_6E_RELEASE_GATE_REPORT.md`, `PHASE_7_VALIDATION_RELEASE_PROPOSAL.md` mục 3.

## Luồng kiểm tra trước khi trình diễn (Phase 7A, 2026-12-14)

Mỗi bước phải đạt trước bước sau. Mục "Chưa xong" ghi rõ những gì còn mở.

```mermaid
flowchart TD
  A["Lint và định dạng<br/>ruff"] --> B["Backend<br/>pytest"]
  B --> C["Web<br/>kiểm kiểu, vitest, build"]
  C --> D["Đánh giá tất định<br/>run_eval"]
  D --> E["Container<br/>hadolint, smoke, cleanup"]
  E --> F["Trình duyệt thật<br/>trợ lý, quản trị"]
  F --> G["Cổng phát hành<br/>release_gate"]
  B -.->|Chưa xong: 254 ca PostgreSQL| H["Bị chặn: thiếu DSN"]
  F -.->|Chưa xong: khách và chuyển thời gian| I["Điều tra tiếp"]
```

- **Bằng chứng:** `PHASE_7A_ACCEPTANCE_ASSESSMENT.md` mục 2 và 4; `eval/results/phase7a/`.
- **Chưa xong:** M-1, M-2, M-3 (cùng tài liệu, mục 1.2).
