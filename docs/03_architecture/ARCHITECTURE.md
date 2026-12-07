# Kiến trúc tổng thể

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Chỉ phê duyệt thiết kế, chưa triển khai hoặc nghiệm thu Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. Implementation readiness chờ phê duyệt PR quản trị repository sau PR #3; không tự merge hoặc bắt đầu code.

> **Tóm tắt.** Một backend Python chạy trong mạng nhà. Mọi nguồn lệnh (nút, 3D, AI, automation) đi qua cùng `ControlService` →
> Policy → Gateway, và chỉ thành công khi thiết bị báo lại. **Đã có:** domain, policy, execution, simulator, Postgres
> store, REST API, đăng nhập thật và RBAC. **Đã thiết kế, chưa triển khai:** WebSocket và Home Assistant (Sprint 2).
> **Kế hoạch tiếp theo:** web, 3D, agent thật. [Review Sprint 2](SPRINT2_DESIGN_REVIEW.md) ghi các quyết định chờ duyệt.

**Trạng thái:** kiến trúc mục tiêu. Mỗi thành phần ghi rõ **Đã có** (có code và test) hoặc **Kế hoạch** (mã task trong
[ROADMAP.md](../01_project_management/ROADMAP.md)). Cập nhật 2026-11-23.

## 1. Nguyên tắc

1. **Một đường điều khiển duy nhất.** Nút bấm trên dashboard, điểm bấm trên mô hình 3D, AI Agent và automation đều tạo
   `CommandRequest` và đi qua cùng `ControlService` → Policy → Gateway. Không có đường tắt.
2. **Chỉ báo thành công khi có bằng chứng.** `202 Accepted` nghĩa là đã nhận lệnh. `SUCCEEDED` chỉ có khi thiết bị báo lại
   giá trị khớp lệnh. Hết thời gian chờ là `TIMED_OUT` (chưa xác minh), không phải thành công.
3. **AI đề xuất, policy quyết định.** LLM không bao giờ gọi gateway. Policy là hàm thuần, xác định, có test.
4. **Local-first.** Backend chạy trong mạng nhà, nói chuyện trực tiếp với Home Assistant trong LAN. LLM cloud là tùy chọn;
   mất Internet thì đường backend/HA trong LAN còn có thể hoạt động, nhưng thiết bị dùng cloud hãng vẫn có thể mất dịch vụ.
   Automation backend chưa triển khai (P1); không tuyên bố mọi thiết bị chạy được khi mất Internet.
5. **3D là một view.** Digital Twin đọc trạng thái và gửi lệnh qua API như mọi client khác. Nó không biết gateway là gì.
6. **Monolith có module rõ ràng.** Một tiến trình Python (API và agent chung tiến trình), tách module theo trách nhiệm. Chỉ tách service khi có
   số đo cho thấy cần.

## 1b. Tổng quan một hình

```mermaid
flowchart LR
    user["Người dùng<br/>web · Kế hoạch P0-11"] -->|HTTPS| be["Backend Python<br/>· Đã có"]
    be -->|LAN| gw["Gateway<br/>simulator · Đã có<br/>Home Assistant · P0-09"]
    gw --> dev["Thiết bị trong nhà"]
    be --> db[("Postgres<br/>· Đã có")]
    be -.->|tùy chọn| llm["LLM<br/>· Kế hoạch P0-15"]
```
*Hình 1. Ngữ cảnh hệ thống. Chi tiết từng module ở §2.*

## 2. Thành phần

```mermaid
flowchart LR
    subgraph client["Trình duyệt"]
        dash["Dashboard · Kế hoạch P0-11"]
        twin["Digital Twin 3D · Kế hoạch P0-12"]
        chat["Chat Trợ lý · Kế hoạch P0-15"]
    end
    subgraph backend["Backend Python · một tiến trình, chạy trong mạng nhà"]
        api["HTTP API · Đã có<br/>WebSocket · Kế hoạch P0-08"]
        identity["Danh tính và RBAC theo nhà<br/>auth thật · Đã có Sprint 1"]
        agent["AI Agent LangGraph<br/>mẫu · Đã có / planner · P0-15"]
        scenes["Scene · P0-14<br/>Automation · P1"]
        control["ControlService · Đã có"]
        policy["Policy Engine · Đã có"]
        exec["Execution và xác minh · Đã có"]
        state["State store · Đã có, cache không lưu"]
        audit["Command store và audit · Đã có<br/>bộ nhớ hoặc Postgres"]
        layout["Home layout và placement 3D<br/>seed · Đã có / lưu và sửa · P0-13"]
    end
    subgraph gw["Gateway adapters"]
        sim["Simulator · Đã có"]
        ha["Home Assistant WebSocket · P0-09"]
    end
    db[("Postgres · lệnh, audit,<br/>cấu hình nhà và auth · Đã có")]
    llm["LLM cloud hoặc local · tùy chọn"]
    hass["Home Assistant trong LAN"]
    devices["Thiết bị thật<br/>Zigbee · Matter · Wi-Fi"]

    dash & twin & chat <-->|HTTPS / WSS| api
    api --> identity
    identity --> control
    identity --> agent
    identity --> layout
    agent -.->|ngữ cảnh tối thiểu| llm
    agent -->|CommandRequest origin=agent| control
    scenes -->|CommandRequest| control
    control --> policy
    control --> exec
    exec --> sim
    exec --> ha
    ha <--> hass <--> devices
    sim -->|StateReport| control
    ha -->|StateReport| control
    control --> state
    control --> audit
    state & audit & layout -.-> db
```
*Hình 2. Thành phần chi tiết và trạng thái triển khai.*

## 3. Ranh giới module (mã nguồn)

| Module | Trách nhiệm | Được import | Không được import |
|---|---|---|---|
| `smarthome.domain` | Home, Floor, Room, Device, Capability, Placement, trạng thái quan sát, `DeviceView` | pydantic | mọi module khác |
| `smarthome.gateway` | Hợp đồng `DeviceGateway`, `StateReport`; adapter simulator, HA | `domain` | `control`, `api`, `agent` |
| `smarthome.control` | Policy, vòng đời lệnh, xác minh, xác nhận; định nghĩa `CommandRecord`, `AuditEvent` | `domain`, `gateway.base`, `persistence.base/memory`, `core.logging` | `api`, `agent`, FastAPI |
| `smarthome.persistence` | `CommandStore` (bộ nhớ, Postgres), migration, CLI | `control.commands`, `control.audit`, `domain`, `core` | `api`, `agent`, `gateway`, FastAPI |
| `smarthome.agent` | Hiện: mẫu chào hỏi. Mục tiêu: hiểu câu nói, lập kế hoạch, tool đọc trạng thái | hiện: chỉ `agent`; mục tiêu: `domain`, `control` (qua facade) | `gateway`, FastAPI |
| `smarthome.api` | HTTP/WS, danh tính, ánh xạ lỗi sang mã HTTP | tất cả ở trên | — |
| `web/` (P0-11) | Dashboard, 3D, chat | chỉ HTTP/WS API | — |

```mermaid
flowchart LR
    api["api"] --> agent["agent"]
    api --> control["control"]
    api --> persistence["persistence"]
    api --> gateway["gateway"]
    api --> demo["demo_home"]
    api --> domain["domain"]
    control --> persistence
    persistence --> control
    control --> gateway
    control --> domain
    persistence --> domain
    gateway --> domain
    demo --> domain
    control --> core["core"]
    persistence --> core
    api --> core
    api -.-> auth["auth · P0-07"]
    auth -.-> persistence
    auth -.-> control
    auth -.-> domain
```
*Hình 2b. Phụ thuộc giữa các package. Nét liền: đã kiểm bằng cách đọc import của mã nguồn (commit `0461606`). Nét đứt:
**kế hoạch**, chưa có code. `domain` và `core` không import package nào khác của `smarthome`; `agent` chỉ import chính nó.*

`control` và `persistence` phụ thuộc hai chiều ở mức package: `persistence` lưu các model do `control` định nghĩa
(`control.commands`, `control.audit`), `control` dùng giao diện `CommandStore`. **Không tạo vòng import ở mức file** (đã kiểm
bằng đồ thị import 39 module); chấp nhận cho P0, xem DR-L06 trong [Design Review](DESIGN_REVIEW_2026-11.md). Vòng duy nhất
tìm thấy là `agent/__init__` ↔ `agent/graph` (DR-L09): chạy được vì `nodes` là submodule, mã scaffold có sẵn, ghi nhận không sửa.

Sprint 1 thêm: `MembershipSource` (giao diện do `control` định nghĩa, `persistence`/`auth` cài đặt) thay dict thành viên tĩnh
trong `ControlService`; `persistence.home_config` và model `GatewayConnection` + `validate_home_config` trong `domain`
(P0-06b). Chi tiết: [LLD P0-06](lld/P0-06_PERSISTENCE.md), [LLD P0-07](lld/P0-07_AUTH_RBAC.md).

## 4. Luồng điều khiển thiết bị (Đã có)

```mermaid
sequenceDiagram
    participant UI as Client (nút, 3D, agent)
    participant API as API
    participant CS as ControlService
    participant P as Policy
    participant GW as Gateway
    participant D as Thiết bị
    UI->>API: POST /homes/{id}/commands (Idempotency-Key)
    API->>CS: submit(actor, request)
    CS->>P: evaluate(actor, device, request, view)
    alt DENY
        CS-->>API: REJECTED + lý do → 403/404/409/422
    else REQUIRE_CONFIRMATION
        CS-->>API: AWAITING_CONFIRMATION → 202
        Note over UI,CS: Chủ nhà gọi /confirmation, policy chạy lại
    else ALLOW
        CS->>CS: ghi DISPATCHING vào store (trước khi gửi)
        CS->>GW: send(..., correlation_id) (đăng ký pending trước)
        GW-->>CS: đã nhận → DISPATCHED
        CS-->>API: 202
        D-->>GW: trạng thái mới
        GW-->>CS: StateReport
        CS->>CS: khớp giá trị → SUCCEEDED, hoặc hết giờ → TIMED_OUT
    end
    UI->>API: GET /commands/{id} (WS ở P0-08)
```

*Hình 3. Luồng một lệnh qua API, policy, gateway.*

```mermaid
stateDiagram-v2
    [*] --> requested
    requested --> rejected: policy từ chối
    requested --> awaiting_confirmation: cần xác nhận
    awaiting_confirmation --> requested: chủ nhà duyệt (claim)
    awaiting_confirmation --> cancelled: chủ nhà từ chối
    awaiting_confirmation --> expired: quá hạn
    requested --> dispatching: policy cho phép, ghi DB trước
    dispatching --> rejected: thiết bị bận
    dispatching --> failed: gateway từ chối hoặc không ghi được DB
    dispatching --> dispatched: gateway nhận hoặc ack trễ
    dispatching --> succeeded: báo cáo xác minh tới sớm
    dispatched --> succeeded: đạt chính sách xác minh
    dispatched --> timed_out: hết giờ chờ
    requested --> interrupted: restart
    dispatching --> interrupted: restart
    dispatched --> interrupted: restart
    rejected --> [*]
    cancelled --> [*]
    expired --> [*]
    failed --> [*]
    succeeded --> [*]
    timed_out --> [*]
    interrupted --> [*]
```
*Hình 4. Vòng đời `CommandStatus` (khớp `src/smarthome/control/commands.py` và `execution.py`). `timed_out` và
`interrupted` nghĩa là **chưa xác minh**, không phải thất bại.*

Ba mốc được phân biệt rõ: **API đã nhận** (`REQUESTED`/202), **gateway đã nhận** (`DISPATCHED`), **thiết bị đã xác nhận**
(`SUCCEEDED`). Trong lúc chờ, `DeviceView` giữ giá trị đã báo gần nhất và hiện `pending_value` bên cạnh.

## 5. Luồng AI Agent (Kế hoạch P0-15)

```mermaid
flowchart LR
    msg["Câu tiếng Việt"] --> intent["Hiểu ý định<br/>LLM hoặc luật"]
    intent --> ctx["Xác định phòng, ngữ cảnh"]
    ctx --> read["Tool đọc trạng thái<br/>chỉ đọc"]
    read --> plan["Kế hoạch có cấu trúc<br/>danh sách CommandRequest"]
    plan --> validate["Validate theo capability"]
    validate --> preview["Policy xem trước từng bước"]
    preview --> show["Hiện kế hoạch · người dùng bấm Chạy"]
    show --> run["Scene executor → ControlService<br/>origin=agent"]
    run --> report["Báo kết quả theo bằng chứng"]
```

LLM chỉ có tool đọc và tool `propose_plan`. Không có tool nào thực thi. Thực thi bắt đầu từ một request riêng của người dùng
("Chạy"), đi qua policy với `origin=agent`. Chi tiết: [AI_AGENT_DESIGN.md](../06_ai_engineering/AI_AGENT_DESIGN.md).

## 6. Luồng cập nhật 3D (Kế hoạch P0-08, P0-12)

```mermaid
flowchart LR
    gw["Gateway StateReport"] --> cs["ControlService<br/>cập nhật state store"]
    cs --> ws["WebSocket theo nhà<br/>device.view, command.updated"]
    ws --> store["Store phía client"]
    store --> twin["Scene 3D: vẽ lại overlay của thiết bị đó"]
    store --> dash["Dashboard"]
```

Mô hình 3D không suy ra trạng thái từ lệnh đã gửi. Nó chỉ vẽ `DeviceView.capabilities[].status/value/pending_value`.

## 7. Luồng kiểm soát an toàn

| Lớp | Cơ chế | Trạng thái |
|---|---|---|
| Danh tính | Thành viên của đúng nhà; người ngoài nhận 404 | ✅ Đăng nhập thật (phiên phía server, CSRF) và danh tính dev chỉ ở `local`/`test` ([LLD P0-07](lld/P0-07_AUTH_RBAC.md)) |
| Thành viên động | Vai trò tra DB mỗi request và mỗi lần duyệt lệnh (`MembershipSource`); người duyệt được đọc lại lúc bấm (DR-H08 đã đóng) | ✅ `control/membership.py`, `auth/store.py`, `test_membership_source.py`, `test_auth_api.py` |
| Cổng môi trường | Chỉ `local`/`test` được dễ dãi (bộ nhớ, danh tính dev, seed-demo, `/docs`, route simulator); `Literal` từ chối giá trị lạ (DR-H03 đã đóng) | ✅ `core/config.py`, `test_environment_gate.py` |
| Default-deny | Mọi route trừ `/health`, `login`, `logout` cần phiên, gồm `/api/v1/agent/invoke` | ✅ `api/security.py`, `test_every_route_is_denied_without_a_session` |
| Capability | Thiết bị có hỗ trợ không, có ghi được không, giá trị có hợp lệ không | Đã có |
| Vai trò | `min_role` theo capability (khách không điều khiển được) | Đã có |
| Kết nối | Thiết bị offline → từ chối, không gửi mù | Đã có |
| Xác nhận | Fail-closed: capability `HIGH_POWER`/`SECURITY` cần xác nhận cho mọi giá trị trừ `safe_values`; chủ nhà xác nhận phía server, có hạn, dùng một lần (claim nguyên tử), chạy lại policy | Đã có |
| Automation | Không được thực hiện thao tác cần xác nhận | Đã có |
| Chống trùng | `Idempotency-Key` + fingerprint (khác nội dung → 409); một lệnh đang gửi mỗi thiết bị + capability (bộ nhớ và unique index DB) | Đã có |
| Xác minh | Báo cáo phải được state store chấp nhận (không sai thứ tự), khớp giá trị, và có correlation đúng hoặc (chỉ với gateway không yêu cầu correlation) không cũ hơn lúc gửi. Gateway Home Assistant luôn yêu cầu correlation khớp (S2-09). | Đã có |
| Khôi phục | Lệnh dở dang khi restart → `interrupted`, không gửi lại; đối soát sau snapshot. Chỉ một backend được dùng một DB (advisory lock), để recovery không đóng nhầm lệnh của tiến trình khác | Đã có |
| Lỗi lưu trữ | Ghi trước khi gửi phải thành công, nếu không thì không gửi (`503 STORE_UNAVAILABLE`); ghi sau khi gửi là best effort, có log, không làm kẹt thiết bị; store tự kết nối lại ở lần gọi sau | Đã có |
| Chống bật/tắt liên tục | Cooldown, hysteresis, giới hạn tần suất | P1 (AUTOMATION_ENGINE.md) |
| Audit | Mọi chuyển trạng thái của lệnh; Postgres chặn UPDATE/DELETE bằng trigger | Đã có |

## 8. Triển khai mục tiêu (local-first)

Chi tiết, sơ đồ và hiện trạng đã kiểm: [DEPLOYMENT.md](../10_devops/DEPLOYMENT.md), [ADR 0008](adr/0008-local-deployment-topology.md).

| Thành phần | Chạy ở đâu |
|---|---|
| Home Assistant | Thiết bị riêng trong nhà (HA OS/mini PC), do chủ nhà quản lý |
| Backend + Postgres + web tĩnh | Docker Compose trên cùng mini PC hoặc máy khác trong LAN |
| Truy cập từ xa | Tùy chọn qua VPN/tunnel; không mở cổng trực tiếp |
| LLM | Cloud qua API key (tùy chọn) hoặc model local; khi không có, agent dùng bộ lập kế hoạch theo luật |

## 9. API contracts

Hợp đồng HTTP hiện có: [api/control-api.md](../05_backend/api/control-api.md). Thiết kế API đăng nhập: [LLD P0-07](lld/P0-07_AUTH_RBAC.md#6-api).
Realtime: [ADR 0007](adr/0007-realtime-websocket-per-home.md) (Proposed), [LLD P0-08](lld/P0-08_REALTIME_WEBSOCKET.md).
Adapter HA: [LLD P0-09](lld/P0-09_HOME_ASSISTANT.md), [ADR 0009](adr/0009-ha-transport-evidence-boundary.md) (Proposed).
Schema dữ liệu: [DATABASE_DESIGN.md](../05_backend/DATABASE_DESIGN.md). Sprint 2 không thêm migration dự kiến; quality/timestamps là mở rộng
runtime tổng quát, gateway lifecycle do bootstrap sở hữu. Compatibility matrix đầy đủ ở [review](SPRINT2_DESIGN_REVIEW.md).

## 10. Tài liệu liên quan

[DIGITAL_TWIN_3D.md](../04_ui_ux_and_frontend/DIGITAL_TWIN_3D.md) · [IOT_INTEGRATION.md](../07_iot_engineering/IOT_INTEGRATION.md) ·
[AI_AGENT_DESIGN.md](../06_ai_engineering/AI_AGENT_DESIGN.md) · [AUTOMATION_ENGINE.md](../06_ai_engineering/AUTOMATION_ENGINE.md) ·
[SECURITY_AND_SAFETY.md](../09_security_and_governance/SECURITY_AND_SAFETY.md) · [ADR](adr/README.md) · [Design Review](DESIGN_REVIEW_2026-11.md) ·
[Traceability](../02_product_and_ba/TRACEABILITY.md)

## S2-01 — cập nhật thực thi

**Cập nhật S2-01 — 2026-12-04:** Đã triển khai hợp đồng sự kiện bất biến, evidence gate, candidate/epoch/generation, capture sink và preload command có giới hạn. Chưa có hub, WebSocket endpoint hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending. AGENTS.md là quy trình tự chủ hiện hành; các yêu cầu duyệt thủ công thường lệ trước đây chỉ còn giá trị lịch sử, không chặn công việc đã được giao.

[Hồ sơ source, luồng dữ liệu, test và bàn giao](../05_backend/S2-01_EVIDENCE_EVENTS.md). FR-02/03/08 và NFR-03/04/07 có bằng chứng thành phần qua AC-08-1/2/3/4/9 và AC-09-1/4/5/6/8; chưa đóng toàn bộ yêu cầu. Query PG không đổi schema; không có migration, auth hay endpoint mới.

## S2-02 — cập nhật thực thi

**Cập nhật S2-02 — 2026-12-04:** Package `realtime/` có projection theo nhà, Event Hub đồng bộ trên một event loop, hàng đợi có trần theo count/byte, quota kết nối, reset stream khi mất capture và bộ lập lịch stale/expiry. `control/` không phụ thuộc hub; hub nhận capture qua `EventSink` và đọc runtime qua `ProjectionSource`. Không thêm broker hay lưu trữ; P0 vẫn **7/18**.

[Hồ sơ source, luồng dữ liệu, bốn sơ đồ và test](../05_backend/S2-02_REALTIME_EVENT_HUB.md). Ranh giới không đổi: chỉ ControlService thay đổi thiết bị; realtime chỉ đọc và phân phối. Transport và xác thực thuộc S2-03/S2-04.

## S2-03 — cập nhật thực thi

**Cập nhật S2-03 — 2026-12-06:** Package `api/` có thêm `ws_security.py`: cổng WebSocket chạy trong dependency toàn ứng dụng `authenticate_connection` (dispatch theo loại kết nối, default-deny), dùng lại `AuthService` và `MembershipSource`, giữ registry quyền trong tiến trình và bộ lập lịch kiểm lại có trần. Hub (`realtime/`) vẫn không biết gì về xác thực; ranh giới là `attach_authorized` và `session_key` mờ. `control/` có thêm guard quyết định và ghi bền có điều kiện cho xác nhận/hết hạn (F4). Không thêm broker, JWT hay dịch vụ mới. [Hồ sơ S2-03](../05_backend/S2-03_WEBSOCKET_SECURITY.md).

## S2-04 — cập nhật thực thi

**Cập nhật S2-04 — 2026-12-06:** Đã triển khai endpoint stream sản xuất `/api/v1/homes/{home_id}/stream` (`api/routes/stream.py`): snapshot trước rồi sự kiện FIFO dạng JSON text frame; một sender, một receiver và hai bộ chờ đóng (quyền, subscription); timeout gửi 2 s; hủy lần gửi đang dở khi mất quyền (F7); giới hạn bắt tay 16 cùng lúc/5 s và 20 lần/phút/IP (tối đa 1.024 IP, TTL 120 s); biến `SMARTHOME_REALTIME_*` có kiểm tra khi khởi động; server production `smarthome.api.server` (websockets-sansio, ping 20 s/pong 10 s, tắt nén, inbound 4 KiB); harness client `realtime/client.py`. Sửa nền F8–F11: thu hồi trong lúc bắt tay, sức chứa authorization khi bắt tay đồng thời, kết quả kiểm lại muộn, kiểm lại người duyệt sau claim. Mã đóng 1008/1009/1011/1012/1013/4401 đã kiểm trên uvicorn thật; regression PostgreSQL cục bộ 815 passed. M-08-1/2/3 chưa đo; P0 vẫn **7/18**. S2-03 đã merge qua PR #8 (`67dea62`, CI main 47610782417, 712 test PostgreSQL).

Vị trí trong kiến trúc: `api/routes/stream.py` là transport (thuộc `api/`), chỉ đọc từ `realtime.EventHub` và chỉ dùng cổng `api/ws_security.py`; không import `control` để gửi lệnh. `api/server.py` là điểm khởi động production. Ranh giới không đổi: chỉ `ControlService` thay đổi thiết bị, REST là đường lệnh duy nhất.

```mermaid
flowchart LR
    client["Client<br/>(StreamCache)"] -->|"WSS, cookie, Origin,<br/>smarthome.realtime.v1"| stream["api/routes/stream.py<br/>StreamConnection"]
    stream -->|"authenticate / authorize"| wsauth["api/ws_security.py<br/>WsAuthService"]
    stream -->|"attach_authorized, frames"| hub["realtime/hub.py<br/>EventHub"]
    control["control/execution.py<br/>ControlService"] -->|"publish (đồng bộ)"| hub
    client -->|"REST + CSRF: lệnh"| rest["api/routes/commands"] --> control
```

[Hồ sơ S2-04](../05_backend/S2-04_WEBSOCKET_DELIVERY.md).

## S2-05 — cập nhật thực thi

**Cập nhật S2-05 — 2026-12-06:** Đã triển khai vòng đời gateway có quản lý (`gateway/lifecycle.py`): `ManagedGateway` (`start`/`wait_ready`/`stop`) tách khỏi `DeviceGateway`, state machine theo LLD P0-09 §3 không cho báo `READY` khi chưa qua `SNAPSHOTTING`; `GatewaySupervisor` dựng gateway theo `gateway_connections.kind` trong DB (không theo `SMARTHOME_DEVICE_GATEWAY`), không dựng/đọc secret/mở mạng cho gateway tắt, start tối đa 4 cùng lúc trong một ngân sách đồng bộ chung 30 s, chỉ cho gửi lệnh tới gateway `READY`/`DEGRADED` (`GATEWAY_UNAVAILABLE`), dừng mỗi gateway đúng một lần có hạn; resolver secret chính xác (`gateway/secrets.py`, chỉ `SMARTHOME_HA_TOKEN`, một secret một gateway); chính sách URL/host/mạng/TLS và hợp đồng pin địa chỉ cho S2-06 (`gateway/endpoint.py`); gateway HA hợp lệ vẫn fail-closed `ADAPTER_NOT_IMPLEMENTED`, không fallback simulator; simulator có vòng đời thật. F12 (rò CommandStore khi mở ConfigStore lỗi) và F13 (đóng kết nối dưới câu lệnh worker đang chạy, callback muộn mở lại kết nối) đã tái hiện bằng test trên code cũ và sửa bằng `AsyncExitStack` cùng đóng-khi-rảnh trong store PostgreSQL. Chưa có client giao thức HA, chưa thử HA thật hay phần cứng; P0 vẫn **7/18**.

Vị trí trong kiến trúc: `gateway/lifecycle.py`, `gateway/factory.py`, `gateway/secrets.py`, `gateway/endpoint.py` thuộc package `gateway/` và không import `control` hay `api`. `ControlService` chỉ nhận thêm một hàm `gateway_available` và một điểm vào đồng bộ `gateway_status_changed`; nó vẫn là nơi duy nhất thay đổi trạng thái thiết bị. `api/main.py` sở hữu thứ tự khởi động/tắt bằng một `AsyncExitStack`.

```mermaid
flowchart LR
    db[("PostgreSQL<br/>gateway_connections.kind")] --> sup["gateway/lifecycle.py<br/>GatewaySupervisor"]
    sup -->|"factory theo kind"| fac["gateway/factory.py"]
    fac --> sim["SimulatorGateway<br/>(ManagedGateway)"]
    fac -.->|"S2-06"| ha["HA adapter<br/>(chưa có: ADAPTER_NOT_IMPLEMENTED)"]
    sec["gateway/secrets.py"] --> fac
    ep["gateway/endpoint.py"] --> fac
    sup -->|"available(), status"| control["control/execution.py<br/>ControlService"]
    sim -->|"send/subscribe"| control
    control -->|"capture"| hub["realtime/hub.py<br/>EventHub"]
```

[Hồ sơ S2-05](../07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md).

## S2-06 — cập nhật thực thi

**Cập nhật S2-06 — 2026-12-06:** Đã triển khai client giao thức WebSocket của Home Assistant (`gateway/ha/`): mỗi lần kết nối phân giải và kiểm lại địa chỉ, tự mở socket tới IP đã kiểm, TLS kiểm theo tên host cấu hình, không proxy, không redirect, một deadline kết nối 5 s; xác thực `auth_required → auth → auth_ok` (5 s mỗi bước); một vòng nhận duy nhất với `RequestRegistry` theo epoch (id từ 1, tối đa 64); `subscribe_events` trước `get_states`, buffer sự kiện trong lúc đồng bộ, snapshot đã kiểm (≤ 5 000 entity) bàn giao cho sổ ghi trạng thái thô chưa đáng tin; hàng đợi báo cáo riêng (1 024 sự kiện, 4 MiB chung); ping 20 s/pong 10 s; backoff full jitter tối đa 60 s, ≤ 6 lần/phút, reset sau 60 s READY. F14 (đích plaintext phải đều là loopback), F15 (mọi task có chủ) và F16 (trạng thái `FAILED` cho lỗi nghiêm trọng lúc khởi động và lúc chạy) đã sửa. Gateway HA vẫn **không gửi lệnh** (`commands_enabled=False`) cho tới mapping S2-07; bằng chứng là Level A (server giả loopback, chứng chỉ tổng hợp); Level B/C chưa chạy; P0 vẫn **7/18**.

Vị trí trong kiến trúc: `gateway/ha/` (`protocol.py`, `client.py`, `gateway.py`) thuộc package `gateway/`, không import `control`, `api` hay agent. ControlService không đổi: supervisor từ chối lệnh tới gateway có `commands_enabled=False`. Mỗi gateway HA có ba task có chủ: task chủ `_run`, vòng nhận của `HaSession`, worker báo cáo.

```mermaid
flowchart LR
    sup["GatewaySupervisor"] -->|"start/stop"| gw["HomeAssistantGateway<br/>task chủ _run"]
    gw -->|"epoch mới"| sess["HaSession<br/>vòng nhận duy nhất"]
    sess -->|"result/pong"| reg["RequestRegistry<br/>(epoch)"]
    sess -->|"state_changed"| q["Hàng đợi báo cáo<br/>1 024 / 4 MiB"]
    q --> worker["Worker báo cáo"] --> ledger["HaStateLedger<br/>(thô, chưa tin)"]
    ledger -.->|"S2-07"| control["ControlService"]
```

[Hồ sơ S2-06](../07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md).

## S2-07 — cập nhật thực thi

**Cập nhật S2-07 — 2026-12-06:** Đã triển khai ánh xạ trạng thái Home Assistant (`gateway/ha/mapping.py`, `profiles.py`, `sink.py`): tập con an toàn của 8 domain trong LLD P0-09 §6; capability hiệu lực = đã cấu hình ∩ entity hỗ trợ ∩ mapper đã cài; kiểm kiểu chặt, số hữu hạn, không kẹp, đổi đơn vị tường minh (°F→°C, kW→W, độ sáng 0–255→%). Snapshot chỉ khôi phục kết nối, không tạo quan sát; chỉ giá trị thay đổi mới được báo, có `observed_at` = revision HA. Hồ sơ tin cậy mặc định không tin, `assumed_state=true` luôn chặn tin cậy, hồ sơ test không nạp được ngoài môi trường test. Đã sửa F17–F20 và phần mapping của F2/F3. `commands_enabled` vẫn `False` (dispatch là S2-08). Bằng chứng Level A.

Vị trí trong kiến trúc: mapping thuần nằm trong adapter (`gateway/ha/`), schema HA không đi ra ngoài adapter. `HaMappingSink` báo cáo qua listener có phạm vi của gateway; `ControlService` vẫn là nơi duy nhất thay đổi trạng thái thiết bị. `StateReport.unverified` hạ chất lượng từng capability thay vì vô hiệu hóa cả thiết bị.

```mermaid
flowchart LR
    ha["HA socket"] --> led["HaStateLedger<br/>(F17)"]
    led --> sink["HaMappingSink"]
    sink --> map["mapping.py<br/>(thuần)"]
    sink --> prof["ProfileRegistry"]
    sink -->|"StateReport scoped"| cs["ControlService"]
    cs --> st["StateStore"]
    cs --> hub["EventHub"]
```

[Hồ sơ ánh xạ, ma trận 8 domain, sơ đồ, test và bàn giao](../07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md). Bằng chứng Level A không thay Level B/C.

## Cập nhật S2-10: kiến trúc lab Level B

Lab Home Assistant thật nằm trong mạng cô lập, không publish cổng ra host; backend kết nối qua WSS với CA lab và kiểm tên máy chủ. Sơ đồ và giới hạn: [S2-10](../08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md) mục 4. Giả định kết quả `call_service` chưa xác minh với HA thật.
