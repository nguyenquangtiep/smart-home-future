# P0-09 — Thiết kế chi tiết Home Assistant Adapter

> **Cập nhật S2-01 — 2026-12-04:** Đã triển khai hợp đồng sự kiện bất biến, evidence gate, candidate/epoch/generation, capture sink và preload command có giới hạn. Chưa có hub, WebSocket endpoint hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending. AGENTS.md là quy trình tự chủ hiện hành; các yêu cầu duyệt thủ công thường lệ trước đây chỉ còn giá trị lịch sử, không chặn công việc đã được giao.

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Phê duyệt thiết kế không thay cho nghiệm thu triển khai Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. PR #4 đã tích hợp; triển khai trong phạm vi được giao theo AGENTS.md, không thêm gate duyệt thường lệ.

> **Hiệu chỉnh S2-09 — có hiệu lực từ 2026-12-07 (ưu tiên hơn các mô tả cũ):** Với gateway Home Assistant (`requires_correlation`), lệnh chỉ được xác minh thành công khi có báo cáo **mang context HA khớp** với context mà ACK trả về, nhận sau điểm truyền thật và trong hạn chót tuyệt đối. Nhánh `state_match` (giá trị khớp không có correlation) **không** áp dụng cho HA; các câu mô tả fallback cho HA trong tài liệu này là lịch sử và được đánh dấu bên dưới. Simulator giữ ngữ nghĩa `state_match`. Bằng chứng: `tests/unit/test_s2_08_evidence.py` (`test_matching_value_without_correlation_is_never_success_on_home_assistant`) và `tests/unit/test_hardening.py` (`test_without_correlation_fresh_report_verifies_as_state_match`, chỉ simulator). Trạng thái mức B/C vẫn chưa thực hiện.

> **Tóm tắt.** Home Assistant (HA) là cầu nối giao thức thiết bị, được thay thế qua `DeviceGateway`; hệ thống vẫn sở hữu danh tính, cấu hình, phân quyền, policy và AI. Adapter đổi lệnh nội bộ thành service call và đổi báo cáo HA thành StateReport; phản hồi dịch vụ thành công không đủ để kết luận thiết bị đã đổi. Trạng thái: **DESIGNED**, chưa có adapter, chưa chạy HA thật, chưa xác minh phần cứng. [ADR 0004](../adr/0004-home-assistant-integration-layer.md) giữ quyết định dùng adapter; [ADR 0009](../adr/0009-ha-transport-evidence-boundary.md) đề xuất siết truyền bí mật và bằng chứng, chưa Accepted.

Ngày nghiên cứu: 2026-12-04. Baseline `5cdb65af61f30a02c4a8866e6973bb06a8fa55d8`. Liên quan FR-01/02/03/09, NFR-03/04/05/07, ROADMAP P0-09. [Review](../SPRINT2_DESIGN_REVIEW.md), [kế hoạch](../../01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md), [nghiệm thu](../../08_quality_assurance/SPRINT2_ACCEPTANCE.md).

## 1. Vai trò và ranh giới

Ví dụ: người dùng gửi `on_off=true` cho `dev-a`. ControlService xác thực policy rồi gọi gateway instance `gw-a`; adapter tra `Device.external_ref=light.living`, gửi dịch vụ HA. HA báo `on`, adapter kiểm kiểu, chất lượng, thời gian và đổi sang StateReport. Không có `entity_id`, `supported_features` hay raw HA attributes đi tới policy, agent, dashboard hoặc Digital Twin.

```mermaid
flowchart LR
    UI["REST / agent<br/>đã có đường API"] --> C["RBAC → Policy → ControlService<br/>đã có"]
    C --> G["DeviceGateway<br/>đã có"]
    G --> HA["HA Adapter · S2-06…09"]
    G --> SIM["Simulator · đã có"]
    G -.-> FUT["Adapter MQTT / LAN / Matter<br/>tương lai, ngoài Sprint 2"]
    HA --> H["Home Assistant cục bộ<br/>chưa kiểm"]
    H --> D["Thiết bị local hoặc cloud<br/>chưa kiểm"]
    HA -->|"StateReport"| C
```
*Hình 1. Kiến trúc đề xuất. RBAC là phân quyền theo vai trò; HA không trở thành hệ thống nghiệp vụ trung tâm.*

`devices.id` giữ nguyên khi entity HA đổi; `Device.gateway` là `GatewayConnection.id` toàn cục thuộc đúng nhà, **đã có từ Sprint 1**, không phải tên adapter. Map chỉ từ cấu hình đã kiểm: `(gateway_id, external_ref) → device_id`. Entity không ánh xạ bị bỏ qua; entity của gateway/nhà khác không thể tạo report cho device khác. Không tự phát hiện rồi ghi cấu hình DB; nhập YAML và chỉnh cấu hình là P0-10/P0-13. Adapter tương lai cài cùng hợp đồng, không sửa policy/AI. Không cài adapter mới khác HA trong Sprint 2.

## 2. Nghiên cứu chính thức và mức độ chắc chắn

Các URL bắt buộc đã truy cập; tại ngày đọc chúng chuyển hướng sang trang Home Assistant Contributors. Đây là tài liệu cập nhật liên tục, **không phải giao kèo rằng mọi phiên bản HA đều giống nhau**. Chưa biết phiên bản HA nhà pilot. Level B sẽ chọn một stable patch cụ thể, pin image bằng digest và ghi `ha_version` từ handshake; không dùng `latest` làm bằng chứng tái lập. Chuỗi phiên bản trong ví dụ của website không phải phiên bản đã chạy thử.

| Nguồn chính thức | Phạm vi dùng | Kết luận có căn cứ |
|---|---|---|
| [WebSocket API](https://developers.home-assistant.io/docs/api/websocket/) → [trang đích](https://contributors.home-assistant.io/core/internals/websocket-api/) | Auth, command/result/event/ping | Handshake `auth_required → auth → auth_ok` hoặc `auth_invalid` rồi đóng. Command có ID tăng; result/event tham chiếu ID. `get_states` trả state; `subscribe_events` nhận `state_changed`; `call_service` trả context; ping trả pong. `success=false` có error code/message. Không phải xác nhận vật lý |
| [REST API](https://developers.home-assistant.io/docs/api/rest/) → [trang đích](https://contributors.home-assistant.io/core/internals/rest-api/) | Phân biệt state và tác động | Bearer token cho request; đọc state không điều khiển. Ghi `/api/states` chỉ sửa biểu diễn HA, không phải thao tác thiết bị. Adapter không dùng đường này để giả xác minh |
| [Cổng tài liệu developer](https://developers.home-assistant.io/docs/) → [trang đích](https://contributors.home-assistant.io/) | Điều hướng và phạm vi | Nguồn tìm tài liệu entity, auth và protocol; không dùng làm chứng nhận thiết bị |
| [Entity class](https://contributors.home-assistant.io/core/entities/entity-class/) | Chất lượng state | `assumed_state=true` mô tả trạng thái suy đoán vì thiết bị không báo lại; không được tính xác minh |
| [State object và sự kiện](https://contributors.home-assistant.io/core/internals/states/) | Timestamp/unknown/removed | `last_updated` đổi theo state hoặc attribute, khác `last_changed`; `new_state=null` khi xóa. State không đổi có thể chỉ sinh `state_reported`, nên subscribe state_changed không hứa nhận mỗi lần thiết bị báo cùng giá trị |
| [Cập nhật và assumed state](https://contributors.home-assistant.io/core/entities/state-updates/) | Giới hạn integration | Entity có thể polling, push hoặc đoán/restore state; cần kiểm riêng nguồn báo cáo và availability |
| [Permissions](https://contributors.home-assistant.io/core/internals/permissions/) | Quyền tài khoản | User và admin mặc định đều có quyền entity rộng; read-only không điều khiển được. Không hứa token có scope entity hẹp có thể cấu hình dễ qua UI |
| [Authentication API](https://contributors.home-assistant.io/core/internals/auth-api/) | Token | Long-lived token gắn tài khoản, cần bảo vệ và thu hồi; không dùng đăng nhập HA làm danh tính Smart Home Future |

Thông tin riêng từng loại thiết bị được dẫn nguồn tại §6. Nội dung từ WebSocket API trong bảng và các tên wire minh họa là tóm tắt giao thức; những timeout, giới hạn, thuật toán merge, reliability profile và chính sách retry dưới đây là **quyết định thiết kế của dự án**, không gán là bảo đảm của HA.

| Phân loại bằng chứng | Đã có gì | Chưa có gì / cách đóng |
|---|---|---|
| Được tài liệu mô tả | Handshake, message ID, result/error, context, ping, API state | Kiểm parser bằng fixture A, kiểm giao thức thực tế B |
| Đã xác minh bằng thực nghiệm Sprint 2 | **Chưa có** | Không lấy việc đọc website hay simulator làm thực nghiệm HA |
| Giả định cần kiểm | Thứ tự snapshot/event, propagation context từng integration, độ mới state, optimistic state không tự khai `assumed_state` | Ghi trace đã khử bí mật ở B/C; chưa đủ → chất lượng `untrusted`, không xác minh |
| Giới hạn đã biết | HA state có thể là cache/setpoint/ước lượng; cùng context không chứng minh vật lý | Chứng cứ vật lý riêng M-09, không gỡ cảnh báo chỉ bằng service result |

### 2.1 Wire contract tối thiểu

Không bật `coalesce_messages` ở Sprint 2; mỗi frame là một JSON object. Client duy nhất đọc socket, router theo ID, không để mỗi `send()` tự `recv()`. Request ID integer tăng, bắt đầu 1 mỗi connection epoch, không tái dùng trong cùng connection; không đồng nhất request ID với command ID hay subscription ID bền. Một registry `(epoch,id) → Future` có trần 64, deadline 10 s cho sync và 2,5 s cho service. `subscribe_events` có ID riêng, chỉ nhận `state_changed`, đợi result thành công trước `get_states`. Event trả về mang ID subscription; không xem ID đó là correlation của lệnh. Mất mạng phải xác thực, subscribe và tải snapshot mới, không có resume cursor HA được giả định.

Ví dụ **synthetic** (tự tạo theo cấu trúc tài liệu, chưa phải bản ghi từ HA); không đưa frame auth/token vào fixture:

```json
{"id":1,"type":"subscribe_events","event_type":"state_changed"}
```

```json
{"id":2,"type":"get_states"}
```

```json
{"id":3,"type":"call_service","domain":"light","service":"turn_on","target":{"entity_id":"light.living"},"service_data":{}}
```

```json
{"id":3,"type":"result","success":true,"result":{"context":{"id":"ctx-example","parent_id":null,"user_id":null}}}
```

```json
{"id":1,"type":"event","event":{"event_type":"state_changed","data":{"entity_id":"light.living","old_state":null,"new_state":{"entity_id":"light.living","state":"on","attributes":{"assumed_state":false},"last_changed":"2026-12-04T08:00:01Z","last_updated":"2026-12-04T08:00:01Z","context":{"id":"ctx-example","parent_id":null,"user_id":null}}},"time_fired":"2026-12-04T08:00:01Z","context":{"id":"ctx-example","parent_id":null,"user_id":null}}}
```

```json
{"id":4,"type":"result","success":false,"error":{"code":"service_validation_error","message":"Synthetic invalid request"}}
```

Adapter chỉ dùng `new_state.context.id` cho causation khi có; không dùng `event.context`, `parent_id` hay `user_id` để suy ra tùy tiện lệnh gây thay đổi. `parent_id` được giữ tối đa trong chẩn đoán khử danh tính nếu cần, không tự nối cây context để xác minh. Không gửi internal command ID như field context tự chế vào HA. [Lịch sử, thay bởi S2-09 cho HA] Trước đây report không có context có thể dùng `state_match` khi profile cho phép. Với HA hiện tại, report không có context không xác minh lệnh; `state_match` chỉ còn cho simulator. Context lạ phải giữ là lạ, không xóa để lọt fallback.

## 3. Vòng đời kết nối

Đề xuất `ManagedGateway` là protocol vòng đời riêng `start()/wait_ready(timeout)/stop()`; không bắt mọi caller của `DeviceGateway.send/subscribe` thay đổi. Supervisor trong bootstrap sở hữu task và tài nguyên; adapter không import control/api. Simulator cài vòng đời no-op có cleanup task, giữ `send/subscribe` và source simulated. `GatewayConnection.enabled=false` không mở mạng; thiết bị của nó offline và không gửi được. Hiện bootstrap chưa dùng lifecycle này.

```mermaid
stateDiagram-v2
    [*] --> STARTING
    STARTING --> CONNECTING: cấu hình và secret hợp lệ
    STARTING --> STOPPED: cấu hình không an toàn
    CONNECTING --> AUTHENTICATING: TCP và TLS xong
    AUTHENTICATING --> SUBSCRIBING: auth_ok
    AUTHENTICATING --> AUTH_FAILED: auth_invalid
    SUBSCRIBING --> SNAPSHOTTING: result thành công
    SNAPSHOTTING --> READY: merge xong, các entity đã phân loại
    READY --> DEGRADED: entity lỗi hoặc thiếu khả năng
    DEGRADED --> READY: entity phục hồi và đồng bộ lại
    CONNECTING --> BACKOFF: lỗi hoặc timeout
    AUTHENTICATING --> BACKOFF: mạng lỗi
    SUBSCRIBING --> BACKOFF: lỗi hoặc timeout
    SNAPSHOTTING --> BACKOFF: timeout hoặc buffer tràn
    READY --> BACKOFF: mất socket hoặc pong
    DEGRADED --> BACKOFF: mất socket hoặc pong
    BACKOFF --> CONNECTING: chờ backoff
    AUTH_FAILED --> CONNECTING: vận hành xoay token rồi restart
    STARTING --> STOPPING: yêu cầu dừng
    BACKOFF --> STOPPING: yêu cầu dừng
    READY --> STOPPING: yêu cầu dừng
    DEGRADED --> STOPPING: yêu cầu dừng
    AUTH_FAILED --> STOPPING: yêu cầu dừng
    STOPPING --> STOPPED: đóng socket, join task
    STOPPED --> [*]
```
*Hình 2. State machine đề xuất. Mọi trạng thái đang kết nối/xác thực/đồng bộ cũng xử lý stop và cancellation, dù lược bớt mũi tên để dễ đọc.*

| Trạng thái | Ý nghĩa / điều kiện ra |
|---|---|
| `STARTING` | Validate cấu hình, URL, secret_ref và mapping; lỗi cấu hình/secret thiếu → fail startup, không fallback simulator |
| `CONNECTING` | Kết nối TCP/TLS/WS tối đa 5 s; chỉ tới host cho phép |
| `AUTHENTICATING` | Đợi auth_required rồi auth_ok, mỗi bước tối đa 5 s; không log body |
| `SUBSCRIBING` | Đăng ký state_changed, deadline 10 s; unauthorized cấu hình → dừng retry tự động, báo vận hành |
| `SNAPSHOTTING` | get_states, buffer sự kiện; deadline 10 s; chưa cho gửi lệnh |
| `READY` | Transport sống, sync xong; chỉ entity có mapping/capability hợp lệ được điều khiển |
| `DEGRADED` | Gateway sống nhưng một số entity unavailable/missing/profile chưa đủ; entity tốt vẫn dùng được |
| `BACKOFF` | Gắn offline toàn adapter, hủy pending protocol Future theo outcome, giữ trạng thái cuối kèm offline; không resend |
| `AUTH_FAILED` | Token bị từ chối hoặc quyền thiếu; không lặp auth gây bão; owner sửa secret qua kênh vận hành và restart |
| `STOPPING/STOPPED` | Ngừng nhận send, unsubscribe best effort nếu còn socket, đóng và join mọi task, tối đa 5 s |

Chờ reconnect theo full jitter `uniform(0,min(60,1*2^attempt))` giây, attempt bão hòa khi đạt trần, reset sau 60 s READY ổn định. Rate cap thêm tối đa 6 lần kết nối/phút để nhiều giá trị jitter thấp không tạo vòng lặp nhanh. Không retry vô hạn với auth_invalid, URL/certificate sai hoặc lỗi schema phiên bản lặp lại. Lỗi TLS certificate cần vận hành sửa, không tự tắt kiểm chứng certificate.

Heartbeat ứng dụng HA `ping` mỗi 20 s, đợi đúng ID `pong` trong 10 s; thiết kế không coi heartbeat là report của thiết bị. Tắt duplicate heartbeat transport phía client hoặc cấu hình rõ một cơ chế chính; B kiểm proxy idle. WebSocket tới browser có heartbeat riêng trong LLD P0-08.

### 3.1 Snapshot và event không mất cập nhật

```mermaid
sequenceDiagram
    participant S as Supervisor S2-05
    participant A as Adapter S2-06
    participant H as HA dev hoặc pilot
    participant C as ControlService đã đăng ký listener
    S->>A: start, device scope và listener đã sẵn sàng
    A->>H: kết nối và auth trong TLS
    H-->>A: auth_ok
    A->>H: subscribe_events state_changed (id 1)
    H-->>A: result id 1 thành công
    A->>H: get_states (id 2)
    H-->>A: event id 1 trong lúc lấy snapshot
    A->>A: buffer theo epoch và thứ tự nhận
    H-->>A: result id 2, danh sách state
    A->>A: merge snapshot + buffer, kiểm watermark
    A->>C: StateReport hợp lệ, đúng device scope
    A->>S: READY hoặc DEGRADED
```
*Hình 3. Subscribe trước get_states; không cho send tới thiết bị trước khi hoàn tất sync. Thứ tự tương đối vẫn cần kiểm Level B.*

Một receive loop đọc và demultiplex result ngay, report processing có queue riêng 1.024 event/4 MiB; snapshot buffer dùng cùng tổng byte-budget, không cộng hai hàng đợi vô hạn. Frame tối đa 4 MiB, get_states tối đa 5.000 entity; giới hạn pilot, lớn hơn phải nâng có số đo. Control listener có thể chờ store; receive loop không chờ listener nên service result không bị deadlock. Overflow → close, invalidate epoch, offline, reconnect/resnapshot; không drop rồi tiếp tục READY.

Merge trong vùng adapter chưa gửi live report: seed snapshot theo entity `last_updated` (không dùng `last_changed` vì attribute có thể đổi); replay buffer đã nhận theo thứ tự, chỉ nhận mới hơn watermark từng entity. Timestamp bằng nhau + cùng normalized values/context → duplicate; timestamp bằng nhau nhưng khác nội dung → không chọn ngẫu nhiên, đánh dấu chất lượng unknown, yêu cầu resync. `new_state=null` là tombstone — entity bị xóa — dùng `time_fired` làm mốc và sequence nhận để không hồi sinh state cũ. Sau khi drain buffer atomically chuyển sang live queue trên cùng loop. Không có snapshot transaction HA bao trùm mọi entity được giả định: thiết kế bảo đảm không bỏ khoảng nhận sự kiện, không bảo đảm các cảm biến đo cùng một thời điểm.

Reconnect sinh epoch mới, reject frame/Future epoch cũ, không dùng context cache cũ xác minh lệnh mới. Khi mất gateway, kết nối offline dùng giờ backend, giữ watermark state độc lập để snapshot cũ không ghi đè dữ liệu mới. Sau sync có thể đánh online lại theo thời điểm **nhận/sync backend**; không sửa `observed_at` giá trị để làm báo cáo cũ thành mới. Cần mở rộng nội bộ timestamp connectivity riêng (StateReport `connectivity_at: datetime|None`, mặc định observed_at cho simulator), tránh offline tại giờ backend làm snapshot mang last_updated cũ không bao giờ online được. Đây là thay đổi tương thích có mặc định, không thêm schema HA vào domain.

### 3.2 Startup và shutdown toàn ứng dụng

Thứ tự: settings → mở store/config/auth → instance lock → load/validate configs → tạo Hub/projection và gateway chưa chạy → tạo ControlService/listeners có scope → recover lệnh → preload projection → start gateway → chờ sync ban đầu tối đa 30 s tổng (các gateway start đồng thời với concurrency ≤ 4) → reconcile theo gateway đã sync hoặc kết luận unknown → phục vụ API. HA mất mạng không cấm đăng nhập/backend health: app mở với gateway offline sau timeout; sai cấu hình, thiếu secret, auth_invalid ở startup thì fail startup. Nếu auth_invalid xảy ra sau khi đã chạy, đóng adapter, giữ API để vận hành, không retry và không gửi lệnh.

Không gọi `reconcile_interrupted()` trước khi có snapshot mà khẳng định đã đối soát thành công. Hiện hàm này xóa toàn bộ `_interrupted`; đề xuất thêm tập gateway/device đã đồng bộ và chỉ reconcile mỗi record một lần, record chưa sync khi hết startup budget ghi unknown; báo cáo về sau cập nhật view nhưng không đổi `interrupted` thành `succeeded`. Không thay recovery semantics.

Shutdown: chặn lệnh mới → dừng gateway admission và nhận report → đóng browser stream → chờ/hủy các task verification có trần, giữ durable in-flight để recover lần sau → stop gateways và join → đóng auth/config/command stores cuối cùng, nhả instance lock cuối. Cleanup theo context stack cả khi startup lỗi một phần; không để listener chạy sau store.close. Không gửi lệnh "tắt hết" khi shutdown.

## 4. Hợp đồng bằng chứng tối thiểu

Hiện `StateReport` chỉ có source/time/correlation, `StateStore` xem mọi `source=reported` đủ tươi là confirmed, `_adopt_gateway_correlation` còn tái xét Observation trực tiếp. Chỉ chặn `assumed_state` trong một nhánh adapter sẽ thiếu phòng thủ và có thể làm nhánh adopt xác minh sai. Đề xuất dưới đây cần duyệt D3; **không sửa code trong PR này**.

| Thay đổi đề xuất | Quy tắc tương thích / lý do |
|---|---|
| `EvidenceQuality` trong domain | Enum tổng quát `reported`, `assumed`, `untrusted`, `simulated`; không có tên HA. Report của một nhóm capability cùng chất lượng; mapper tách report nếu chất lượng khác nhau |
| `StateReport.evidence` nullable có mặc định | Thiếu trường + source simulated → simulated; thiếu trường + source reported → untrusted (fail-closed). Simulator tiếp tục test cũ, nên emit simulated tường minh khi cập nhật |
| `Observation.evidence` và metadata nhận | Chỉ observation đủ tin mới thay giá trị đã xác nhận. `received_at`/monotonic receipt do backend gắn, không tin adapter tự khai để chứng minh mới |
| Dấu chất lượng của capability | Thêm trường tùy chọn `evidence` và `quality_reason` trong CapabilityView; chỉ mã tổng quát `UNTRUSTED_REPORT`, `ASSUMED_REPORT`, `INVALID_REPORT`, `UNSUPPORTED_MAPPING`. Last-known value còn nguyên; nhãn `unknown` hoặc `stale`, không confirmed khi có thông tin mới không đáng tin. Offline/pending giữ ưu tiên hiện tại |
| `StateReport.connectivity_at` | Tách thời gian connectivity khỏi giá trị như §3.1; mặc định như Sprint 1 |
| Scoped listener | Bootstrap bọc listener theo gateway instance; trước `state.apply`, kiểm device có thật, thuộc gateway và home được cấp, capability/kiểu hữu hạn hợp lệ. Không tin mỗi device_id trong report |
| `_verification` và `_adopt_gateway_correlation` | Cùng một predicate chất lượng/thời gian/giá trị/correlation; adopt không bỏ qua evidence hoặc dùng observation trước dispatch |

Báo cáo assumed/untrusted không ghi đè confirmed observation, không tăng last_seen của bằng chứng confirmed; chỉ cập nhật dấu chất lượng và connectivity nếu có căn cứ. Khi có report reported hợp lệ mới, clear quality_reason và cập nhật observation. Sau restart cache trống → unknown tới khi sync. Không thêm cột token hoặc lưu state cache vào Postgres. CommandRecord/status/verification hiện tại giữ nguyên, `correlated|state_match` nói về liên hệ báo cáo–lệnh, không phải chứng nhận vật lý.

Reliability profile là hồ sơ tin cậy theo mapping/integration: mặc định `untrusted`; chỉ nâng `reported` khi đã kiểm nguồn state không optimistic, dữ liệu đúng đơn vị và integration có cơ chế báo lại. `assumed_state=true` luôn chặn, dù profile được cho phép. `assumed_state` vắng hoặc false **không tự chứng minh** non-optimistic. Level B demo có profile thử nghiệm riêng chỉ cho dev; không chuyển approval đó sang thiết bị thật. Pilot profile cần bằng chứng C của chính model/integration/firmware; thay phiên bản cần kiểm lại. Đề xuất hồ sơ ngoài bảng domain trong `gateway/ha/profiles.py` và tài liệu kiểm thiết bị, chưa tạo bảng/migration hay UI profile. Không để người gửi REST tự chọn độ tin cậy.

## 5. Dispatch và xác minh lệnh

Idempotency là cơ chế gửi lại cùng yêu cầu không làm thực hiện trùng; đã có tại REST/store, không mở thêm đường điều khiển WebSocket. Adapter không nhận domain/service tùy ý từ UI hay AI. Chỉ nhận `Device,CapabilityKind,CommandValue` đã qua ControlService; kiểm phòng thủ lại mapping, readiness, runtime feature và giá trị.

1. ControlService đăng ký pending trước `send`, ghi DISPATCHING bền trước tác động như hiện tại. Adapter giữ `(epoch, request_id, internal_command_id, device_id, capability, send_started_at)` với trần 64, không log raw secret.
2. Adapter gửi đúng **một** service call với target entity duy nhất từ config. Không dùng `toggle`, target `all`, area/device group hoặc script tùy ý. Runtime không còn feature thì từ chối trước gửi, không làm rộng quyền config.
3. Result success có context → `send()` trả context ID. Result không context → trả None; không gán command ID giả làm echo HA. HA context gắn state được giữ nguyên; mapping correlation không mở rộng qua parent một cách suy đoán.
4. Report đến sớm được đưa StateStore qua listener. Trước result, context chưa được pending biết nên chưa verify correlated; `_adopt_gateway_correlation` sau result tái xét Observation bằng **cùng predicate đầy đủ**. Không giữ report trong receive loop để chờ result. Nếu report sau đó đã bị state khác mới hơn thay thế thì không dùng report cũ để thắng bằng chứng hiện tại.
5. [Lịch sử, thay bởi S2-09 cho HA: báo cáo không correlation không xác minh lệnh HA] Báo cáo không correlation chỉ xác minh `state_match` nếu profile reported cho phép, accepted/current, đúng capability và giá trị, receipt sau dispatch, `observed_at≥dispatch_started−clock_skew`; foreign context không được hạ xuống None. Kiểm thêm tương lai > backend+1 s → quarantine/resync, không làm watermark nhảy xa. NTP — đồng bộ đồng hồ mạng — cần cho HA/backend; lệch không đo được → chưa đủ bằng chứng fallback.
6. Không có report đạt trước timeout → timed_out. Report sau terminal cập nhật view nếu hợp lệ nhưng không hồi sinh command. No-op command tới giá trị đang có không tự succeeded; chờ report mới có căn cứ hoặc timed_out. Không dùng snapshot cache cũ vừa tải lại để chứng minh lệnh mới.

| Tình huống | Kết quả và hành động |
|---|---|
| Service success, không report | Dispatched rồi timed_out; giá trị cũ giữ nguyên |
| Report đúng trước result | Có thể succeeded khi adopt sau result, không hạ trạng thái khi ack trễ |
| Report delayed | Trong deadline: xét policy; quá deadline: chỉ cập nhật state |
| Report stale / duplicate / sai thứ tự | Watermark adapter + StateStore chặn cũ; equal conflict quarantine; duplicate không phát success/audit lần hai |
| Optimistic / assumed | Không xác minh, không overwrite confirmed; nhãn unknown/stale, cảnh báo STATE_UNVERIFIABLE |
| Thay đổi từ người khác/automation HA | Cập nhật view; context khác không xác minh lệnh nội bộ. Thiếu context vẫn có rủi ro cùng giá trị ngẫu nhiên, ghi nhãn state_match yếu hơn |
| Socket mất sau khi có thể đã gửi | Outcome unknown; không GatewayError "chưa gửi", không tự resend; chờ bằng chứng hợp lệ tới hạn, thường timed_out |
| Lỗi connect/readiness/validation **trước gửi byte** | GatewayError an toàn với mã cố định, failed do từ chối, không tác động |
| HA error response | `invalid_format`, `unknown_command`, `unauthorized`, `service_validation_error` chỉ coi từ chối khi biết chắc chưa tác động; `timeout`, `unknown_error`, `home_assistant_error` hoặc lỗi integration có thể đã tác động → unknown |
| Timeout hoặc cancellation lúc send | Dọn Future registry; cấm auto retry. Giữ outcome unknown, không làm rò task/slot |

Đề xuất `GatewayOutcomeUnknown(TimeoutError)` để ControlService xử lý cùng ACK timeout hiện có: đợi bằng chứng, sau đó timed_out, không đổi REST mã/status. Transport lỗi sau gửi được chuyển thành exception này, không lộ raw lỗi socket; cancellation caller được propagate sau cleanup, recovery giữ DISPATCHING nếu process dừng. Deadline adapter service 2,5 s nằm trong dispatch_timeout hiện có 3 s; tổng chờ mặc định tối đa khoảng 3+5 s trước timed_out. Rèm/điều hòa có thể cần lớn hơn: chưa tăng timeout toàn hệ thống khi chưa đo, test báo chưa xác minh là kết quả đúng; per-device timeout là quyết định sau số đo nếu pilot cần.

Giới hạn vật lý: target_temperature báo 24 °C chứng minh setpoint được báo 24 °C, không chứng minh phòng đã đạt 24 °C. Switch báo on không chứng minh tải tiêu thụ điện. Khóa báo locked không chứng minh cửa khép. Correlation chứng minh liên hệ phần mềm khi integration thực hiện đúng, không bảo đảm relay/motor/cảm biến vật lý không hỏng. Đối với chức năng nguy hiểm phải có cảm biến liên động và quy trình riêng; Sprint 2 không tuyên bố an toàn chức năng.

## 6. Capability và state mapping

Cấu hình DB vẫn là nguồn chuẩn, không sinh capability rồi ghi tự động ở startup. Tập runtime cho phép = giao của capability cấu hình, đặc tính HA đã kiểm và mapper hỗ trợ. Thiếu feature/attribute hoặc unit mơ hồ → chặn capability bị ảnh hưởng, không suy ra từ DeviceType. Feature mask được ánh xạ hằng số theo phiên bản fixture và kiểm B, không import toàn bộ HA Core vào backend. Các enum hiện có trong `domain/capabilities.py` đủ cho tập giới hạn dưới đây, không thêm volume/color/fan speed để mở rộng P1.

| Loại / nguồn chính thức | Thuộc tính, điều kiện tính năng | Capability / kiểu, đơn vị | Service và state kỳ vọng | Xác minh, không hỗ trợ, fixture bắt buộc |
|---|---|---|---|---|
| Light — [`light`](https://contributors.home-assistant.io/core/entities/light/) | `state`, `brightness`, `supported_color_modes`, `color_mode`; không dùng một bit dimmer chung cho mọi đèn | `on_off`: bool; `brightness`: number 1–100 % nếu mode có dimming | `light.turn_on/turn_off`; brightness gửi `brightness_pct`; nhận on/off và attribute 0..255 → % theo `100*b/255` | Profile + report; off không tự tạo brightness=0 vì capability nội bộ min=1. Bỏ màu/effect/transition. Fixture chỉ on/off, dimmer, thiếu brightness, biên 1/255, assumed |
| Switch — [`switch`](https://contributors.home-assistant.io/core/entities/switch/) | state on/off; không có supported_features bắt buộc; phân biệt ổ cắm và setting ảo qua config | `on_off`: bool; power là **entity sensor khác**, không nhét thêm external_ref vào cùng Device hiện chỉ có một ref | `switch.turn_on/turn_off`; report on/off | Không suy ra độ an toàn từ domain switch: ổ tải lớn phải capability HIGH_POWER theo config. Fixture relay thường, unknown, setting ảo, unloaded plug |
| Cover — [`cover`](https://contributors.home-assistant.io/core/entities/cover/) | `current_position`, `supported_features` có SET_POSITION; state `opening/closing/open/closed` | `position`: number 0–100 %, 0 đóng, 100 mở | `cover.set_cover_position {position}`; chỉ `current_position` khớp mới xét | Không suy ra 100 từ open hoặc 0 từ closed khi không có position; không hỗ trợ tilt/speed/stop qua API capability hiện tại. Fixture có/không SET_POSITION, chuyển động, vị trí thiếu/ngoài biên |
| Climate — [`climate`](https://contributors.home-assistant.io/core/entities/climate/) | `hvac_modes`, `min_temp/max_temp`, `target_temp_step`, `temperature_unit`, `temperature`, `current_temperature`, supported_features TARGET_TEMPERATURE | `hvac_mode`: enum giao với config; `target_temperature`, `temperature`: number °C. °F → `(F−32)*5/9`, chiều gửi ngược. Bước/làm tròn phải nằm trong giao capability | `climate.set_hvac_mode {hvac_mode}`, `climate.set_temperature {temperature}`; state mode và attribute setpoint. Không lấy hvac_action=heating làm mode | Không cung cấp `on_off` nếu chưa có mapping bật an toàn rõ ràng; off dùng hvac_mode nếu hỗ trợ. Bỏ range target, preset, fan, swing. Fixture °C/°F, thiếu unit, mode lạ, TARGET_TEMPERATURE_RANGE-only, lệch step |
| Media player — [`media_player`](https://contributors.home-assistant.io/core/entities/media-player/) | cần TURN_ON/TURN_OFF cho capability ghi; state off/on/idle/playing/paused/buffering | `on_off`: bool; off=false, các state hoạt động đã allowlist=true | `media_player.turn_on/turn_off`; report state đã chọn | standby/unknown không tự true; không volume/playback/source. Fixture read-only, thiếu một chiều on/off, idle/playing/off, unavailable |
| Sensor — [`sensor`](https://contributors.home-assistant.io/core/entities/sensor/) | `device_class`, `unit_of_measurement`, string numeric hữu hạn | Chỉ `temperature` °C, `humidity` %, `power` W; °F đổi °C, kW×1000 thành W; read-only | Không service; observed state parse số strict, validate biên config | Không ép bool/string bất kỳ sang số, NaN/Inf bị chặn; không hỗ trợ tổng năng lượng kWh qua POWER. Fixture °F, kW, âm nếu config cho phép, unit thiếu/lạ, unknown |
| Binary sensor — [`binary_sensor`](https://contributors.home-assistant.io/core/entities/binary-sensor/) | device_class occupancy/motion/presence theo profile; state on/off | `occupancy`: bool, read-only, on=true | Không service; state on/off | Không map door/lock/smoke sang occupancy chỉ vì cùng bool; ngoài scope cần capability riêng. Fixture motion/on/off, door bị từ chối, unknown/unavailable |
| Lock — [`lock`](https://contributors.home-assistant.io/core/entities/lock/) | state locked/unlocked, locking/unlocking/jammed, code_format nếu cần mã | `lock`: enum locked/unlocked, safety SECURITY, safe_values locked | `lock.lock/unlock`, state cuối khớp; unlock luôn qua xác nhận owner theo policy | Không `open`/latch, không PIN qua REST/fixture; khóa cần mã không cung cấp capability ghi trong Sprint 2. Fixture jammed, chuyển tiếp, code-required, assumed; C khóa chờ quy trình an toàn |

Mỗi dòng phải có fixture cùng loại nhưng capability khác, và case schema hỏng. Số đầu vào phải hữu hạn, bool không được coi là number. Dung sai khớp theo `Capability.matches` (`step/2`) **sau** đổi đơn vị; nếu lượng tử hóa HA lớn hơn dung sai cấu hình thì chặn mapping, không nới dung sai âm thầm. Sai một attribute chỉ bỏ capability đó, đánh chất lượng unknown; không gửi giá trị desired để lấp chỗ trống. Không bóp số ngoài range về min/max làm báo cáo sai.

`unavailable` hoặc entity bị xóa → connectivity offline, giữ last-known value. `unknown` → không có bằng chứng giá trị mới; nếu còn socket thì connectivity unknown và capability unknown/stale, không gán false/0. Vì StateStore cũ chỉ biết có/không observation, dấu chất lượng §4 là cần thiết để unknown mới không vẫn hiện confirmed cũ. Unavailable một entity không làm offline entity khác; mất gateway làm offline tất cả entity thuộc instance đó. Không coi TCP READY là mọi thiết bị online.

| Loại | Đã thiết kế | Mock-tested | HA integration-tested | Physically verified |
|---|---|---|---|---|
| Light, switch, cover, climate, media_player, sensor, binary_sensor, lock | DESIGNED với tập con nêu trên | NOT IMPLEMENTED | PENDING VERIFICATION | PENDING HARDWARE |

Một loại được thiết kế không có nghĩa mọi model của loại đó tương thích. Ổ cắm nhiều entity power/relay được biểu diễn bằng các Device riêng ở Sprint 2; gom thành một thiết bị nhiều external_ref là quyết định sau P0, không sửa model vội.

## 7. Secret, mạng và bảo mật

Long-lived access token là quyền truy cập kéo dài của tài khoản HA; kẻ có token có thể dùng quyền tài khoản đó ngoài Smart Home Future. Quyền thực tế cần kiểm trên bản HA chạy B. Khuyến nghị tài khoản HA chuyên dụng **không admin**, có quyền đọc và điều khiển entity cần thiết, subscribe riêng state_changed; không cấp quyền config/restart/admin chỉ để adapter hoạt động. Read-only không đủ gọi service. Không hứa least privilege theo từng entity khi HA cài đặt chỉ có các nhóm mặc định rộng; ghi residual High và cô lập mạng. `unauthorized` tại B phải điều tra command/quyền, không tự nâng thành admin.

| Mục | Quyết định đề xuất |
|---|---|
| `SMARTHOME_HA_TOKEN` | Trường Settings kiểu `SecretStr`, trim chuỗi trống thành thiếu, required khi enabled HA gateway dùng secret_ref này |
| `gateway_connections.secret_ref` | Chỉ chuỗi tên `SMARTHOME_HA_TOKEN` ở pilot một nhà; resolver allowlist exact, không đọc tên env bất kỳ hoặc URI/path do DB chỉ định |
| DB | Chỉ URL không credential và tên secret; **không lưu raw token**, kể cả mã hóa tạm vào cột metadata |
| Resolver | Interface tổng quát nhận ref → SecretStr; mỗi gateway phải được bind đúng secret ref/home. Nhiều home không dùng chung token pilot vô tình; cấu hình đó từ chối, multi-home secret store ngoài scope |
| Rotation | Owner tạo token mới trực tiếp trên HA, cập nhật môi trường deployment qua kênh vận hành, restart có kiểm soát, kiểm B/READY, thu hồi token cũ trên HA. Không token qua chat/GitHub, không token trong CLI args |
| Redaction | Không log auth frame, headers, raw protocol frame/error text, Settings dump hay exception chứa URL credentials. Log chỉ gateway_id, epoch, request ID, code đã allowlist, counts; không ghi HA user_id. Test dùng sentinel synthetic, chứng minh không có trong log/trace/PR |
| URL | Lưu base URL `https://ha.example.internal:8123`; adapter dựng `/api/websocket` và đổi https→wss. Chỉ http/https, không userinfo/query/fragment/path khác root, port 1..65535; không follow redirect |
| SSRF | SSRF là ép server truy cập địa chỉ nội bộ ngoài ý định. Host/port allowlist tường minh, DNS resolve kiểm mọi IP với allowlist LAN đã cấu hình; chặn metadata/link-local/multicast/unspecified/public ngoài allowlist. DNS đổi thì kiểm lại; kết nối tới IP đã kiểm, giữ TLS server_name để chống DNS rebinding |
| TLS/WSS | Bắt buộc mặc định cả LAN, kiểm certificate và hostname bằng CA tin cậy; local CA được cấu hình qua deployment, không `verify=false`. HTTPS browser và WSS browser theo ADR 0005/0008 |
| HTTP/WS thuần | Chỉ cho local/test với cờ dự kiến `SMARTHOME_HA_ALLOW_INSECURE_LOCAL=true` và loopback endpoint allowlist. Token đi **plaintext**: có thể bị nghe lén, MITM và lấy quyền HA nếu mở ra LAN. Cấm ở staging/production; cần duyệt ADR 0009 vì 0004 từng ghi ws LAN |

SecretStr chỉ che `repr`, không mã hóa RAM và không cứu được khi gọi `get_secret_value()` rồi log. Chỉ unwrap tại chỗ gửi auth, tắt debug wire logging. Không yêu cầu chủ dự án cung cấp token trong báo cáo; chỉ cần xác nhận họ đã cấu hình secret ở máy vận hành. Thiếu token/URL sai ở startup → fail-closed; HA mạng lỗi thì degraded offline, không fallback simulator.

Trust boundary — ranh giới tin cậy — gồm browser↔backend, backend↔Postgres/env, backend↔HA, HA↔integration/device/cloud. HA không được coi là dữ liệu đáng tin tuyệt đối: validate input, giới hạn frame/buffer, lọc mapping, không render HTML từ entity name; HA bị chiếm có thể giả report nên không thể chứng nhận vật lý từ phần mềm này. HA UI/automation riêng có thể điều khiển ngoài policy Smart Home Future; đó là nguồn thay đổi bên ngoài, phải ghi rõ cho chủ nhà. Token không được trao cho frontend/agent; không public endpoint proxy tùy ý service HA.

### Cấu hình dự kiến (chưa triển khai)

| Key env | Giá trị / quy tắc |
|---|---|
| `SMARTHOME_HA_TOKEN` | SecretStr, không mặc định, chỉ resolver exact theo secret_ref |
| `SMARTHOME_HA_ALLOWED_HOSTS` / `SMARTHOME_HA_ALLOWED_NETWORKS` | Danh sách host:port và CIDR tường minh, mặc định rỗng nghĩa là không cho mở gateway; CIDR là dải IP của LAN/lab |
| `SMARTHOME_HA_CA_FILE` | Đường dẫn certificate CA tin cậy do operator quản lý, không DB arbitrary path; không cho tắt verify |
| `SMARTHOME_HA_ALLOW_INSECURE_LOCAL` | false; true chỉ local/test và loopback |
| `SMARTHOME_HA_CONNECT_TIMEOUT_S` / `_AUTH_TIMEOUT_S` / `_SYNC_TIMEOUT_S` | 5 /5 /10 s, số dương; auth deadline mỗi bước |
| `SMARTHOME_HA_RECONNECT_MAX_S` | 60 s; rate cap 6/phút và frame/queue caps là hằng số bảo vệ ban đầu |

URL đến từ GatewayConnection.url của DB, không có env URL thứ hai override cấu hình. Cấu hình hiện hữu `SMARTHOME_DISPATCH_TIMEOUT_S=3`, `SMARTHOME_VERIFY_TIMEOUT_S=5`, clock-skew1 s giữ nguyên; service deadline2,5 s phải nhỏ hơn dispatch timeout, validate khi startup. Nếu operator cấu hình dispatch thấp hơn thì giảm service deadline có biên an toàn hoặc reject cấu hình, không để timeout lồng mâu thuẫn. Dependency `websockets` sẽ được khai báo trực tiếp khi code S2-06; PR này không sửa pyproject.

## 8. Local-first và suy giảm dịch vụ

Local-first nghĩa là ưu tiên vận hành trong mạng nhà; không đồng nghĩa mọi thiết bị đều offline Internet. Backend có thể chạy local, HA chạy local, nhưng integration của ổ cắm vẫn có thể cần cloud hãng. LLM bên ngoài là dependency khác, không nằm trên đường REST điều khiển; prototype hiện chưa gọi LLM thật.

| Lỗi | Hành vi / giới hạn | Kiểm thử |
|---|---|---|
| Internet mất, backend/HA LAN sống | Local integrations vẫn có thể chạy; cloud-only entity có thể unavailable hoặc cache, không giả xác minh; agent LLM ngoài không dùng được | B chặn egress theo lab, C thực tế các model đã chọn |
| HA mất | Offline toàn gateway, từ chối send mới, lệnh có outcome unknown không retry; backend auth/REST đọc vẫn hoạt động nếu DB sống | A đóng socket trước/sau send; B dừng HA |
| Một thiết bị mất | Chỉ entity liên quan offline/unknown; entity khác giữ hoạt động | A unavailable; C ngắt nguồn thiết bị an toàn |
| Backend restart | Không gửi lại lệnh, recover INTERRUPTED, sync lại state; seq/stream_id reset; session và config vẫn DB | Postgres integration + B restart backend |
| DB tạm lỗi | Không có ghi durable trước tác động → không send. Sau send giữ bằng chứng RAM theo Sprint 1, log storage degraded; stream ngừng khi không revalidate được auth | Postgres lỗi trước/sau dispatch; không dùng quyền cache vô hạn |
| Clock lệch hoặc HA restore state | Quarantine báo cáo tương lai, state cũ không verify; profile restore/optimistic không đủ thì unknown | A fixture và B restore với thiết bị demo |

## 9. Ba mức kiểm thử và bằng chứng

| Mức | Môi trường / thiết bị | Kịch bản bắt buộc | Bằng chứng và giới hạn |
|---|---|---|---|
| A — unit/protocol | Mock WebSocket deterministic, fixtures synthetic hoặc recording đã khử bí mật, clock giả, simulator hồi quy | Auth timeout/invalid, ID lạ/trùng, JSON sai/frame lớn, get_states/event race, unknown/unavailable/assumed, feature/unit, report trước result, duplicate/out-of-order, context thiếu/lạ, send unknown, stop/cancel/backoff | pytest/JUnit và fixture provenance/version; chứng minh logic parser, không chứng minh HA hay thiết bị thật |
| B — HA thật trong lab | Linux host/container hoặc HA dev instance, mạng lab riêng, PostgreSQL test riêng, CA test, tài khoản non-admin, demo entities; image stable patch+digest và port chỉ loopback/lab | Auth thật, read/subscribe/call_service/ping, event trước/sau snapshot, non-admin permissions, restart HA, revoke token, mapping đủ 8 loại demo nếu integration có, missing demo type dùng entity lab có ghi rõ, TLS, Internet egress off | Ghi ha_version, image digest, OS/Python/client lib, config khử bí mật, protocol trace khử token/user, log kết quả; demo state không thay C. Thiếu loại demo phải ghi PENDING, không gộp A vào B |
| C — vật lý | Backend máy đích, HA local, router/AP, 1 đèn, 1 ổ cắm **không tải**, cảm biến nhiệt/hiện diện không quan trọng; người quan sát, đồng hồ và thiết bị đo thích hợp | Điều khiển qua policy, đối chiếu mắt/đo vật lý, công tắc tay, mất nguồn thiết bị, mất HA/Internet, trễ state/không state, restart; mỗi chiều on/off ≥ 20 lần/model | M-09-1…4: timestamp, model/firmware/integration/version, kết quả phần mềm và kết quả vật lý riêng, zero false success trong tập quan sát; không suy rộng toàn bộ thiết bị |

Không chạy test tự động mặc định vào mạng nhà hay thiết bị thật. B cần opt-in cấu hình lab, test A/CI mặc định không đòi token HA. Không commit HA `/config`, backup hoặc trace raw. Fixture recording chỉ có allowlist trường protocol đã nêu; raw recording không lưu vào repo. C khóa/cửa cuốn/điều hòa tải lớn chờ quy trình an toàn được duyệt, không thử hazardous chỉ vì mapping đã có. Kế hoạch C bắt đầu với đèn/ổ không tải và cảm biến; có người ngắt nguồn, không bỏ thiết bị chạy không giám sát.

Thiếu phần cứng không chặn thiết kế hay A/B. Hiện **A chưa triển khai, B chưa chạy, C PENDING HARDWARE**. Bước tiếp: chủ dự án duyệt D3/D4, cung cấp phiên bản HA, mô hình mạng/CA và danh sách model/entity đã khử bí mật; sau đó S2-05…09, S2-10…12, đo M-09 khi có lab và phần cứng.

## 10. Hiệu chỉnh R1–R4: hợp đồng bằng chứng có hiệu lực ưu tiên

Phần này thay các diễn giải chưa đủ chặt ở §3–6 khi có khác biệt; chưa có code triển khai.

### R1 — Cổng dispatch và thời hạn tuyệt đối

Tách năm mốc: request_created (UTC để audit); durable_committed (ghi DISPATCHING thành công); dispatch_started (monotonic backend); gateway_ack_received; verification_deadline. Pending trước DB chỉ giữ chỗ chống lệnh đồng thời, với eligible=false, dispatch_started=null. Báo cáo bên ngoài trong lúc await persistence vẫn cập nhật view nhưng không tạo candidate xác minh. DB lỗi: nhả chỗ, không gọi gateway, không mở gate.

Sau commit, coroutine thực sự chạy gateway.send mở gate và chụp dispatch_started ngay tại entry được kiểm soát, trước await/I/O đầu tiên; không mở gate chỉ vì đã tạo task wait_for mà task chưa chạy. Lưu baseline receipt revision từng capability, epoch và invalidation generation tại đây. Simulator dùng cùng entry gate, không cần I/O thật; report ngay trong send vẫn hợp lệ.

Backend gắn receipt_mono và revision ở ingress trước queue/await; không dùng lúc worker xử lý làm thời điểm nhận. Candidate phải có receipt revision sau baseline và dispatch_started <= receipt_mono < verification_deadline. Observation time là UTC riêng, không so trực tiếp với monotonic; kiểm độ mới capability, clock skew và causation độc lập. Không correlation không được bỏ kiểm freshness.

Đề xuất deadline cố định tại dispatch_started + dispatch_timeout_s + verify_timeout_s (mặc định 8 s), ACK timeout tại dispatch_started + dispatch_timeout_s. ACK sớm không rút ngắn và ACK muộn không gia hạn deadline. Timer chỉ đánh thức cleanup: report handler, adopt và terminal transition đều kiểm monotonic hiện tại < deadline, kể cả timer chưa được chạy. Candidate tới trước deadline nhưng ACK chỉ được xử lý sau deadline không được adopt thành success. Báo cáo đúng hạn nhưng xử lý quá hạn cũng không verify (bảo thủ); ghi lý do trễ xử lý. ACK/report sau hạn chỉ cập nhật thông tin/state thích hợp, không hồi sinh terminal. Legitimate success trước hạn không bị ACK trễ hạ trạng thái. Khi DB chậm trước dispatch, thời gian đó không tiêu ngân sách xác minh và cũng không đủ điều kiện verify.

### R2 — Giá trị giữ để hiển thị khác candidate đang hợp lệ

Mỗi capability giữ last_trusted_observation cho hiển thị; latest_quality và quality_revision; current_connectivity; gateway_epoch; invalidation_generation; candidate receipt/time/context/profile_revision. Unavailable, assumed, untrusted, malformed ảnh hưởng capability hoặc disconnect tăng generation và xóa candidate tương ứng, kể cả không có values; disconnect vô hiệu toàn gateway. Reconnect sinh epoch mới, không mang candidate/pending eligibility qua epoch; lệnh đang chờ kết thúc chưa xác minh, không resend. Observation tin cậy cũ vẫn có thể hiện dưới nhãn offline/stale/unknown.

Predicate duy nhất dùng ở on_report và adopt yêu cầu: gate mở sau durable commit; command còn in-flight; chưa quá deadline tại receipt và lúc xét; đúng device/capability/scope; candidate mới sau baseline; latest quality reported (hoặc simulated đúng nguồn), capability freshness có căn cứ; connectivity online; candidate epoch bằng epoch dispatch và epoch hiện tại; generation/profile revision chưa đổi; giá trị accepted khớp; context thuộc lệnh nếu có, foreign context luôn reject, không xóa context để fallback. Với HA (`requires_correlation`) bắt buộc có context khớp; không có context khớp thì không verified (S2-09). Adopt phải đọc candidate hiện hành, không chỉ observation retained. Khi thành công, consume candidate/terminal transition nguyên tử trước await.

Report → unavailable → ACK, report → untrusted → ACK, report → disconnect/reconnect → ACK đều không verify. Duplicate không tái mở candidate hoặc tăng freshness; out-of-order không hồi phục invalidation. Chỉ event mới có ordering hợp lệ và bằng chứng mới mới clear quality; equal-time conflict phải invalidate/resync. Một command đã succeeded hợp lệ là kết quả lịch sử: device offline sau đó chỉ đổi current view, không sửa terminal lịch sử.

### R3 — Ordering entity không phải freshness capability

Nguồn chính thức: [State object](https://contributors.home-assistant.io/core/internals/states/), [last_reported từ 2024](https://developers.home-assistant.io/blog/2024/03/20/state_reported_timestamp/), [WebSocket API](https://developers.home-assistant.io/docs/api/websocket/), truy cập 2026-12-04. last_changed là lúc state string đổi; last_updated là lúc state hoặc attributes đổi; last_reported là lần integration ghi entity state kể cả cùng giá trị. Không mốc nào tự chứng minh đo vật lý. Receipt backend chỉ chứng minh backend nhận dữ liệu.

Dùng last_updated làm ordering watermark entity khi merge, không gán nó làm observed_at mới cho mọi capability. Theo dõi capability-specific observation time riêng: chỉ cập nhật khi profile xác nhận field/sự kiện tương ứng là báo cáo mới của capability đó. Không đủ căn cứ: freshness unknown, giữ thời gian/giá trị tin cậy cũ để hiển thị stale/unknown, không eligible verify. State_changed chỉ chứa những thay đổi được phát; không bảo đảm mọi phép đo vật lý hoặc mọi lần lặp cùng giá trị ra external WS. last_reported có trên State nội bộ không chứng minh external payload/version đã cung cấp nó. Không tự subscribe state_reported bằng API external nếu chưa kiểm hỗ trợ/quyền/filter.

Ví dụ: cảm biến 24 °C lặp 24 °C có thể không sinh state_changed, nên không tự gia hạn max_age. Attribute battery đổi không làm nhiệt độ tươi. Brightness đổi 30→50 % không làm on_off=true thành một quan sát vật lý mới nếu profile không chứng minh cả hai field được đọc lại. Snapshot sau reconnect chỉ khôi phục cache, không biến thời điểm nhận thành thời điểm đo và không xác minh lệnh epoch trước.

Level B bắt buộc pin stable patch/digest thực chọn, ghi ha_version và field thực có; thử same-value sensor, attribute-only update, brightness-only, force_update nếu hỗ trợ, reconnect snapshot và quyền external state_reported. Ghi riêng không hỗ trợ/không quan sát được; không gọi mock là kết quả B. Phiên bản pilot vẫn chưa biết; không tuyên bố hành vi external đã kiểm.

### R4 — Hồ sơ tin cậy nhẹ, quyền duyệt của chủ dự án

Vòng đời: UNTRUSTED → CONTROLLED_VALIDATION → EVIDENCE_REVIEW → APPROVED → RUNTIME_USE → REVALIDATION hoặc INVALIDATED. Mỗi hồ sơ Markdown/config adapter hiện có ghi profile ID/revision, device ID/model/manufacturer/hardware revision, firmware, integration/version, HA patch/digest, đường local/cloud, từng capability và nguồn/độ mới/context/giới hạn của nó. Không blanket approval cả device vì một capability đạt.

Qualification không cần hệ thống báo succeeded: chủ dự án cho phép thử có giám sát qua REST/policy/owner confirmation hiện tại với profile vẫn untrusted; command có thể timed_out, người quan sát ghi riêng đèn thật bật/tắt và số đo độc lập. Không sửa quality để làm test đạt, không bypass policy. Đèn/ổ không tải/sensor không quan trọng trước; hazardous phải có quy trình duyệt riêng. Thu ít nhất evidence M-09 tương ứng, raw protocol đã lọc secret, quan sát vật lý độc lập với state HA, cả trường hợp mất mạng/assumed/same-value. Mock/demo chỉ tạo hồ sơ thử nghiệm lab, không cấp quyền tin cậy thiết bị nhà thật.

Người review so bằng chứng và limitations; chỉ chủ dự án duyệt capability/profile revision, ngày và phạm vi. Runtime fail-closed nếu fingerprint không khớp, profile thiếu/invalidated; không tự nâng trust theo số lần service success. Firmware/integration/HA/profile/mapping đổi, observed optimism, clock/freshness không còn chứng minh, false success hoặc mất tính toàn vẹn evidence → invalidate và kiểm lại capability ảnh hưởng; disconnect ít nhất invalidate candidates/epoch, profile chỉ giữ nếu identity và điều kiện sau sync còn khớp. Không migration, platform chứng nhận hoặc UI quản trị mới.

## Hiện thực nền S2-01 của mục 10

Chi tiết code, dữ liệu và ba sequence diagram ở [hợp đồng thực thi](../../05_backend/S2-01_EVIDENCE_EVENTS.md). `mark_dispatched()` phải đặt sau await chuẩn bị trước truyền; real report không dùng entry provisional của simulator. `fresh=True` chỉ cho capability được report; adapter tách report khi thời điểm khác nhau. Registry profile mặc định rỗng, chỉ revision cấu hình khớp mới được tin; chưa có profile vật lý hay loader HA. Invalidation hiện theo toàn thiết bị, bảo thủ hơn từng capability. Deadline 3+5 giây tính từ boundary, predicate/adopt/terminal kiểm lại monotonic. Chưa xác minh `last_reported` hoặc ngoại lệ integration HA ở Level B/C.

## Ghi chú S2-02 cho các task HA

Projection S2-02 đọc `DeviceView` qua `ControlService.public_device_view`; mọi thay đổi trust/connectivity phải đi qua `_invalidate` hoặc capture để stream không lệch. `GATEWAY_OFFLINE` có điểm vào `EventHub.publish_alert` nhưng chờ vòng đời gateway S2-05/S2-09. Hai finding F2 (connectivity suy ra từ giá trị) và F3 (thu hồi profile phải hạ trust đang hiển thị) được theo dõi tại [ma trận nghiệm thu](../../08_quality_assurance/SPRINT2_ACCEPTANCE.md#theo-dõi-finding-f2f3-cho-s2-07s2-09).

## Hiện thực S2-05 của mục 3, 3.2 và 7

**2026-12-06.** Đã có `ManagedGateway`, `GatewayLifecycle` (bảng chuyển trạng thái theo Hình 2, thêm `DISABLED` và `INACTIVE`; `SNAPSHOTTING` là bước đồng bộ, `BACKOFF` là offline), `GatewaySupervisor` (factory theo kind, ≤ 4 start, ngân sách chung 30 s, `available()`, `stop_all()` một lần), resolver secret chính xác, `EndpointPolicy` (URL, host:port, mạng, TLS, `resolve_pinned`) và thứ tự khởi động/tắt §3.2 bằng `AsyncExitStack`. `reconcile_interrupted` nhận tập gateway đã đồng bộ, chỉ so giá trị `SIMULATED`/`CONFIRMED` và đối soát mỗi bản ghi một lần. Cấu hình dự kiến §7 nay có trong `Settings`, trừ các timeout kết nối/xác thực/đồng bộ và reconnect thuộc S2-06. `GATEWAY_OFFLINE` có nguồn phát: `ControlService.gateway_status_changed`, và thành cảnh báo dẫn xuất từ runtime. Chưa có client giao thức; A cho lifecycle/cấu hình có test, B/C chưa chạy. [Hồ sơ S2-05](../../07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md).

## Hiện thực S2-06 của mục 2.1, 3 và 3.1

**2026-12-06.** Đã có client giao thức (`gateway/ha/`) theo §2.1 và §3: một vòng nhận, registry `(epoch,id)` trần 64, subscribe trước `get_states`, buffer đồng bộ, frame 4 MiB, snapshot 5 000 entity, hàng đợi 1 024 sự kiện và ngân sách byte chung 4 MiB, ping 20 s/pong 10 s, full jitter ≤ 60 s, 6 lần/phút, reset sau 60 s READY, epoch mới mỗi lần kết nối. Điều chỉnh so với thiết kế: (1) một deadline đồng bộ 10 s cho cả subscribe và snapshot của một epoch thay vì 10 s mỗi bước (chặt hơn); (2) thêm trạng thái `FAILED` cho lỗi endpoint, chứng chỉ và giao thức nghiêm trọng (F16), `AUTH_FAILED` giữ cho token và quyền subscribe; (3) `commands_enabled` tách sẵn sàng giao thức khỏi khả năng điều khiển. Merge capability và watermark §3.1 mới ở mức giao thức trong `HaStateLedger`; phần theo capability, `DEGRADED` theo entity và `StateReport` thuộc S2-07/S2-09. Level A đã kiểm; B/C chưa chạy. [Hồ sơ S2-06](../../07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md).

## Hiện thực S2-07 của mục 4 và 6

**2026-12-06.** Đã có mapping theo §6 (`gateway/ha/mapping.py`) cho đủ 8 domain, đúng tập con an toàn; registry hồ sơ theo §4 (`gateway/ha/profiles.py`, `MAPPING_VERSION = "s2-07.1"`) và sink (`gateway/ha/sink.py`). Các điểm hiện thực chọn và cần biết:

- Snapshot (ban đầu và sau kết nối lại) **không mang giá trị**, chỉ kết nối và dấu chất lượng: giá trị chỉ nhận từ thay đổi trực tiếp có hồ sơ tin cậy (thực thi R3 theo hướng bảo thủ).
- Chỉ capability có giá trị **thay đổi** mới được báo lại, với `observed_at = last_updated`; `last_reported` chưa dùng, chờ Level B xác nhận ngữ nghĩa.
- Đơn vị nhiệt độ climate lấy từ `get_config` trong cùng deadline đồng bộ; không biết đơn vị thì không ánh xạ nhiệt độ.
- Fingerprint gồm firmware/integration là tùy chọn; yêu cầu mà không quan sát được thì không khớp.
- Xung đột cùng `last_updated` đánh capability `INVALID_REPORT` tới revision mới hơn hoặc epoch sau, không ép kết nối lại.

[Hồ sơ S2-07](../../07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md).
