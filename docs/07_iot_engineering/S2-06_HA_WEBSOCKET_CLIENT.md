# S2-06 — Client giao thức WebSocket của Home Assistant, cùng các sửa lỗi F14–F16

> **Tóm tắt — 2026-12-06.** S2-06 thay chốt chặn `ADAPTER_NOT_IMPLEMENTED` của S2-05 bằng một client giao thức thật: `HomeAssistantGateway` (`src/smarthome/gateway/ha/`).
>
> - **Kết nối an toàn.** Mỗi lần kết nối, client phân giải và kiểm lại địa chỉ, rồi tự mở socket tới đúng địa chỉ đã kiểm. TLS kiểm theo tên host đã cấu hình. Client không dùng proxy và không đi theo redirect.
> - **Đồng bộ.** Client xác thực theo giao thức HA, đăng ký `state_changed` **trước** khi lấy snapshot, giữ lại các sự kiện đến trong lúc đồng bộ và bàn giao snapshot đã kiểm cho một sổ ghi trạng thái thô (chưa đáng tin).
> - **Tách việc nhận và xử lý.** Có đúng một vòng nhận cho mỗi kết nối. Báo cáo được xử lý ở hàng đợi riêng, có trần, nên kết quả request không bao giờ phải chờ báo cáo.
> - **Giữ kết nối.** HA ping mỗi 20 s, chờ pong 10 s. Kết nối lại dùng backoff ngẫu nhiên (jitter), tối đa 6 lần mỗi phút; lỗi nghiêm trọng thì không tự thử lại.
> - **Ba lỗi review được sửa:**
>   - F14: kết nối không mã hóa phải đi tới loopback.
>   - F15: mỗi task đều có chủ sở hữu rõ ràng.
>   - F16: lỗi nghiêm trọng được nhận ra cả lúc khởi động lẫn lúc đang chạy.
>
> **Chưa có:** gateway vẫn **không gửi được lệnh** (`commands_enabled=False`), vì mapping thiết bị là S2-07 và dispatch an toàn là S2-08. Mọi bằng chứng là **Level A**: server HA giả trên loopback và chứng chỉ TLS tổng hợp. Level B (HA lab) và Level C (thiết bị vật lý) chưa chạy. P0 vẫn **7/18**.

## 1. Kiến trúc giao thức Home Assistant

Home Assistant (HA) là phần mềm nhà thông minh chạy tại nhà, đóng vai trò lớp tích hợp với Zigbee, Matter, Wi-Fi... (ADR 0004). Smart Home Future nói chuyện với HA qua **WebSocket API** của HA. Đây là kết nối lâu dài, hai chiều, gửi JSON.

**Nguồn và phiên bản.** Trang tài liệu chính thức là https://developers.home-assistant.io/docs/api/websocket/, nay chuyển hướng sang `contributors.home-assistant.io/core/internals/websocket-api/`. Trang được đọc ngày 2026-12-06 và không ghi ngày cập nhật. Chuỗi phiên bản `2026.10.0` trong ví dụ của trang **không phải** phiên bản đã chạy thử. Thư viện client là `websockets` **17.4**, đã cài và kiểm. Python là 3.12.6, uvicorn 0.54.0.

| Thông tin | Nguồn | Mức chắc chắn |
|---|---|---|
| `auth_required` → `auth` → `auth_ok`/`auth_invalid` (sau `auth_invalid` server ngắt) | Tài liệu HA | Được tài liệu mô tả, đã kiểm với server giả, **chưa kiểm với HA thật** |
| `id` tăng dần cho mỗi lệnh; `result` có `success` và `error.code`/`error.message` | Tài liệu HA | Như trên |
| Sự kiện `event` mang `id` của lệnh `subscribe_events` | Tài liệu HA | Như trên |
| `ping` được trả bằng `pong` cùng `id` | Tài liệu HA | Như trên |
| Không bật `coalesce_messages` thì mỗi frame là một JSON object | Tài liệu HA (bật mới gửi dạng danh sách) | Như trên; client từ chối danh sách |
| Thứ tự tương đối giữa snapshot và sự kiện | Giả định của thiết kế | **Chưa kiểm**: Level B |
| Mã lỗi (`unauthorized`, `not_found`, `id_reuse`...) | Danh sách trong tài liệu | Client chỉ giữ mã có trong danh sách cho phép |
| Timeout, giới hạn, backoff, ledger | **Quyết định của dự án** | Không phải bảo đảm của HA |

```mermaid
flowchart LR
    sup["GatewaySupervisor<br/>(S2-05)"] -->|"start / wait_ready / stop"| gw["HomeAssistantGateway<br/>gateway/ha/gateway.py"]
    gw -->|"open_connection, epoch mới"| cli["client.py<br/>HaSession"]
    cli -->|"parse, registry"| proto["protocol.py"]
    cli -->|"WSS tới IP đã kiểm"| ha["Home Assistant<br/>(Level A: server giả)"]
    gw -->|"snapshot + thay đổi thô"| ledger["HaStateLedger<br/>(chưa đáng tin)"]
    ledger -.->|"S2-07 mapping"| control["ControlService"]
```
*Hình 0. Vị trí các module. Mũi tên nét đứt là việc của S2-07: S2-06 không phát `StateReport` nào tới ControlService.*

## 2. WebSocket trình duyệt và WebSocket HA khác nhau thế nào

| | WebSocket tới trình duyệt (S2-04) | WebSocket tới HA (S2-06) |
|---|---|---|
| Vai trò của backend | **Server**: trình duyệt kết nối tới | **Client**: backend kết nối tới HA |
| Xác thực | Cookie phiên + Origin trước khi accept | Token dài hạn gửi trong frame `auth` sau khi kết nối |
| Hướng dữ liệu | Chỉ từ server ra (snapshot, sự kiện) | Hai chiều: request/result, sự kiện, ping |
| Heartbeat | Ping/pong ở tầng giao thức WebSocket (uvicorn) | `ping`/`pong` ở tầng ứng dụng HA |
| Khi mất kết nối | Trình duyệt tự kết nối lại và lấy snapshot mới | Backend tự kết nối lại với epoch mới |
| Ý nghĩa của "sống" | Trình duyệt còn nhận dữ liệu | HA còn trả lời, **không** nói gì về thiết bị |

## 3. Thiết lập kết nối an toàn

`open_connection` (`gateway/ha/client.py`) làm bốn bước dưới **một deadline chung** (mặc định 5 s, gồm cả DNS, TCP, TLS và nâng cấp WebSocket):

1. `EndpointPolicy.resolve_pinned` phân giải lại tên host **cho lần kết nối này** và kiểm từng địa chỉ (§10 F14).
2. `_tcp_connect` tự mở socket TCP tới một trong các địa chỉ đã kiểm. Thư viện không bao giờ tự phân giải tên, nên DNS không thể đổi giữa lúc kiểm và lúc kết nối.
3. Socket đã kết nối được đưa cho `websockets.connect(sock=...)` cùng các tùy chọn:
   - `server_hostname` là tên host đã cấu hình, nên TLS kiểm chứng chỉ và tên theo tên đó, và header `Host` cũng mang tên đó.
   - `proxy=None`: bỏ qua `HTTPS_PROXY`/`ALL_PROXY`.
   - `compression=None`; `ping_interval=None` để chỉ có một heartbeat là của HA.
   - `max_size=4 MiB`; `max_queue=16` frame.
   - `user_agent_header=None`.
4. Lỗi hay bị hủy thì socket được đóng. Token chỉ được gửi sau khi tất cả các bước trên thành công.

Hành vi của `websockets` 17.4 đã được đọc trong mã nguồn và kiểm bằng test:
- Khi nhận `sock=` có sẵn, `process_redirect` trả lỗi cho **mọi** redirect.
- `proxy=None` tắt proxy hệ thống.
- `server_hostname` được dùng trong TLS handshake.

Logger của thư viện bị khóa ở mức ERROR (`smarthome.gateway.ha.wire`). Nhờ vậy, kể cả khi ứng dụng bật DEBUG, frame xác thực không bao giờ vào log.

| Lỗi | Mã | Lớp |
|---|---|---|
| DNS không trả lời, từ chối kết nối, mất mạng | `NETWORK_UNAVAILABLE` | Tạm thời → `BACKOFF` |
| Quá deadline kết nối | `CONNECT_TIMEOUT` | Tạm thời |
| Địa chỉ ngoài chính sách, redirect | `ENDPOINT_REJECTED` | **Nghiêm trọng** → `FAILED` |
| Chứng chỉ không tin cậy hoặc sai tên | `TLS_CERT_INVALID` | **Nghiêm trọng** → `FAILED` |
| Handshake HTTP lạ (404...) | `PROTOCOL_ERROR` | Tạm thời; 3 lần liên tiếp → `PROTOCOL_INCOMPATIBLE` |

```mermaid
sequenceDiagram
    participant G as HomeAssistantGateway
    participant P as EndpointPolicy
    participant H as Home Assistant
    G->>P: resolve_pinned(ha.lan) cho epoch mới
    P-->>G: [10.0.0.9] đã kiểm (mạng cho phép)
    G->>H: TCP tới 10.0.0.9:8123 (socket riêng)
    G->>H: TLS, server_hostname=ha.lan, CA vận hành
    H-->>G: chứng chỉ hợp lệ cho ha.lan
    G->>H: HTTP Upgrade, Host=ha.lan:8123, không proxy
    H-->>G: 101 (redirect 3xx sẽ bị từ chối)
    H-->>G: auth_required (ha_version)
    G->>H: auth (token, chỉ sau khi mọi bước trên đạt)
    H-->>G: auth_ok hoặc auth_invalid
    Note over G: auth_invalid → AUTH_FAILED, không thử lại
```
*Hình 1. Kết nối an toàn và xác thực. Mỗi bước nhận của xác thực có hạn riêng 5 s.*

## 4. Bắt tay xác thực

`HaSession.authenticate` chờ `auth_required` trong 5 s, gửi `auth` với token đã bind cho gateway (`SettingsSecretResolver`), rồi chờ tiếp `auth_ok` trong 5 s.

| Tình huống | Kết quả |
|---|---|
| `auth_ok` | Ghi `ha_version` (chỉ khi là chuỗi ngắn hợp lệ), chuyển `SUBSCRIBING` |
| `auth_invalid` | `AUTH_FAILED/AUTH_INVALID`; không thử lại; lúc khởi động thì ứng dụng dừng |
| Frame không phải JSON, sai kiểu, thiếu trường | `PROTOCOL_ERROR` → `BACKOFF` |
| Không nhận được gì trong 5 s | `AUTH_TIMEOUT` → `BACKOFF` (lỗi mạng, không phải token sai) |
| Mất kết nối | `CONNECTION_LOST` → `BACKOFF` |

Nội dung `message` của `auth_invalid` bị bỏ qua có chủ đích: lỗi chỉ mang mã cố định, không mang chuỗi tự do từ server.

## 5. Định tuyến request và result

Mỗi kết nối có **đúng một vòng nhận** (`HaSession._receive_loop`), là nơi duy nhất gọi `recv()`. Người gọi request không bao giờ đọc socket. Request đăng ký một Future trong `RequestRegistry` của epoch:

- `id` bắt đầu từ 1 mỗi epoch, tăng dần, không tái dùng; tối đa 64 request đang chờ (`REGISTRY_FULL`).
- Kết quả phải đúng kiểu mong đợi: `result` cho lệnh, `pong` cho ping. Sai kiểu với một `id` đang chờ là lỗi giao thức, kết thúc epoch.
- Kết quả có `id` lạ, trùng hoặc đến muộn sau timeout/hủy thì **bị bỏ qua và được đếm** (`ignored`), không bao giờ giải nhầm một request khác.
- Khi epoch kết thúc, `fail_all` làm mọi Future đang chờ thất bại, và registry đóng hẳn: kết quả của epoch cũ không được nhận nữa.
- `id` của subscription chỉ dùng để nhận ra sự kiện, **không** phải correlation của lệnh.

```mermaid
sequenceDiagram
    participant C as Người gọi (ping, get_states)
    participant R as RequestRegistry (epoch 2)
    participant L as Vòng nhận duy nhất
    participant H as Home Assistant
    C->>R: open("pong") → id 7, Future
    C->>H: {"id":7,"type":"ping"}
    H-->>L: {"id":1,"type":"event"} (subscription)
    L->>L: on_event: buffer/hàng đợi, không await
    H-->>L: {"id":7,"type":"pong"}
    L->>R: route(id 7, pong) → Future xong
    R-->>C: pong
    H-->>L: {"id":99,"type":"result"}
    L->>R: route(id 99) → không có, bỏ qua và đếm
```
*Hình 2. Định tuyến request/result. Vòng nhận không chờ xử lý báo cáo, nên result vẫn đến khi listener chậm.*

## 6. Tách vòng nhận khỏi hàng đợi báo cáo

Sau khi đồng bộ, sự kiện `state_changed` được vòng nhận đẩy vào một `deque` có trần. Một **worker riêng** (`_process_reports`) lấy ra và gọi `sink.apply_change`. Nếu sink chậm (sau này là listener của ControlService và cơ sở dữ liệu), chỉ worker phải chờ; vòng nhận vẫn định tuyến result và pong. Test `test_results_are_routed_while_report_processing_is_blocked` chặn sink rồi vẫn ping và `call_service` được.

## 7. Đăng ký trước, snapshot sau

Trình tự trong `_epoch()`:

1. Xác thực.
2. Khởi động vòng nhận (`start_receiving`, đúng một lần mỗi epoch).
3. `subscribe_events` cho `state_changed`. `id` được đăng ký **trước khi gửi**, nên sự kiện đến sớm không bị coi là lạ.
4. Chờ result thành công. Có hai kiểu thất bại:
   - `unauthorized`/`not_allowed` → `AUTH_FAILED/SUBSCRIPTION_UNAUTHORIZED`, không thử lại.
   - Lỗi khác → `REQUEST_FAILED`, rồi `BACKOFF`.
5. `get_states`. Sự kiện đến trong lúc này được giữ trong buffer đồng bộ, theo đúng thứ tự nhận.
6. Kiểm **toàn bộ** snapshot (`parse_snapshot`): danh sách, tối đa 5 000 entity, `entity_id` hợp lệ, không trùng, `last_updated` có múi giờ. Một entity sai làm hỏng cả snapshot: không entity nào bị bỏ qua lặng lẽ.
7. Bàn giao trên cùng một vòng lặp:
   - Snapshot và buffer được chuyển cho `sink.apply_snapshot`.
   - Từ thời điểm đó, sự kiện mới đi vào hàng đợi trực tiếp.
   - Worker chỉ bắt đầu sau khi snapshot đã áp dụng, nên thứ tự được giữ.
8. `READY`.

Không bật `coalesce_messages`. Mỗi bản ghi giữ `epoch`, số thứ tự nhận (`received_seq`) và giờ backend nhận (`received_at`), để S2-07 dùng.

```mermaid
sequenceDiagram
    participant G as Gateway (_epoch)
    participant L as Vòng nhận
    participant H as Home Assistant
    participant S as HaStateLedger
    G->>H: subscribe_events state_changed (id 1)
    H-->>L: result id 1 thành công
    G->>H: get_states (id 2)
    H-->>L: event id 1 (light off, 08:00:05)
    L->>L: buffer đồng bộ, seq 1
    H-->>L: result id 2 (light on, 08:00:00)
    G->>G: parse_snapshot, kiểm trần byte
    G->>S: apply_snapshot(snapshot + buffer)
    S->>S: off (08:00:05) mới hơn on (08:00:00) → giữ off
    G->>G: bật worker, READY
    H-->>L: event mới → hàng đợi → worker → S
```
*Hình 3. Đăng ký và đồng bộ ban đầu. Sự kiện đến trong lúc lấy snapshot không bị mất.*

**Ranh giới với S2-07/S2-09.** `HaStateLedger` chỉ áp dụng thứ tự ở mức giao thức (LLD P0-09 §3.1):
- Bản ghi cũ hơn `last_updated` đã có thì bị bỏ qua.
- Cùng thời điểm mà khác nội dung thì đánh dấu xung đột, không chọn bừa.
- `new_state=null` là tombstone (entity bị xóa); sau đó không entity nào được hồi sinh bằng trạng thái cũ hơn.

Việc gắn entity vào thiết bị, độ mới theo capability, watermark và độ tin cậy là việc của S2-07/S2-09. Ledger **không** phát `StateReport` và không biến trạng thái thô của HA thành quan sát đáng tin.

## 8. Giới hạn buffer và khi tràn

| Giới hạn | Giá trị | Khi vượt |
|---|---|---|
| Một message | 4 MiB (`max_size`) | Thư viện đóng 1009 → `BUFFER_OVERFLOW` |
| Entity trong snapshot | 5 000 | `BUFFER_OVERFLOW` |
| Hàng đợi báo cáo / buffer đồng bộ | 1 024 sự kiện mỗi loại | `BUFFER_OVERFLOW` |
| Byte chung (buffer đồng bộ + snapshot + hàng đợi) | 4 MiB | `BUFFER_OVERFLOW` |
| Request đang chờ | 64 | `REGISTRY_FULL` cho request đó |
| Hàng đợi frame của thư viện | 16 frame | Áp lực ngược TCP (TCP back-pressure: server phải chờ, không mất dữ liệu) |

Byte của một sự kiện vẫn được tính tới khi sink xử lý xong. Khi tràn:
- Epoch bị bỏ, request đang chờ thất bại an toàn.
- Gateway sang `BACKOFF`: supervisor báo thiết bị offline kèm `GATEWAY_OFFLINE`.
- Socket đóng, rồi kết nối lại với snapshot mới.
- Báo cáo còn trong hàng đợi của epoch cũ bị bỏ và được đếm (`stale_reports_dropped`).

Không bao giờ bỏ một báo cáo mà vẫn ở `READY`. Các con số trên giới hạn **dữ liệu giao thức đang xếp hàng**, không phải tổng bộ nhớ tiến trình: object đã parse, buffer của thư viện và overhead của Python nằm ngoài.

## 9. Heartbeat

`_heartbeat` gửi `ping` mỗi 20 s và chờ `pong` có **đúng `id`** trong 10 s:
- `pong` sai `id` bị bỏ qua, nên vẫn hết hạn với `PONG_TIMEOUT`.
- Trả `result` thay cho `pong` là lỗi giao thức.

Keepalive của thư viện bị tắt để không có hai cơ chế chồng nhau. Pong chỉ chứng minh **đường truyền còn sống**. Nó không nói thiết bị còn hoạt động, capability còn mới hay lệnh đã chạy.

## 10. Kết nối lại, jitter và giới hạn tần suất

`ReconnectPolicy`:
- Chờ `uniform(0, min(60, 1·2^attempt))` giây. Đây là full jitter: thời gian chờ ngẫu nhiên từ 0 tới trần, để nhiều client không cùng kết nối lại một lúc. Trần lần lượt là 1, 2, 4, 8, 16, 32, rồi giữ ở 60.
- Tối đa 6 lần kết nối trong mọi cửa sổ 60 s trượt. Lần thứ bảy phải chờ lần cũ nhất ra khỏi cửa sổ.
- Chỉ reset về attempt 0 sau **60 s READY ổn định**.
- Lần chờ bị hủy ngay khi `stop()`.

Test dùng hàm sleep và đồng hồ giả, cùng bộ sinh ngẫu nhiên cố định (`random.Random(7)`, hoặc lớp trả biên trên).

**Epoch kết nối.** Mỗi lần kết nối là một epoch mới: socket mới, `RequestRegistry` mới (id lại từ 1), xác thực, subscribe và snapshot mới. Future, buffer và hàng đợi của epoch cũ không bao giờ được dùng lại; báo cáo epoch cũ bị bỏ. Không gửi lại lệnh nào.

```mermaid
sequenceDiagram
    participant G as Gateway
    participant H as Home Assistant
    participant SV as Supervisor/ControlService
    Note over G,H: epoch 1 READY
    H--xG: mất socket
    G->>G: fail_all (Future epoch 1), bỏ hàng đợi epoch 1
    G->>SV: BACKOFF/CONNECTION_LOST → thiết bị offline, GATEWAY_OFFLINE
    G->>G: chờ jitter (≤ trần, ≤ 6 lần/60 s)
    G->>H: resolve + kết nối lại, epoch 2
    G->>H: auth, subscribe (id 1), get_states (id 2)
    H-->>G: snapshot epoch 2
    G->>SV: READY → cảnh báo resolve
    Note over G: không gửi lại lệnh cũ
```
*Hình 4. Mất mạng và kết nối lại với epoch mới.*

## 11. Ba finding F14–F16: tái hiện, sửa và bằng chứng

### F14 — Đích kết nối không mã hóa và an toàn transport (HIGH)

**Tái hiện trên code S2-05.** `check_addresses` cho phép kết nối không mã hóa tới mọi địa chỉ nằm trong mạng được phép. Ví dụ: `http://localhost:8123` phân giải ra `10.0.0.5` (nằm trong `10.0.0.0/24`) vẫn được chấp nhận, nên token có thể đi plaintext qua mạng LAN.

**Sửa.**
- Với endpoint không TLS, **mọi** địa chỉ phải là loopback (sau khi chuyển IPv4-mapped về IPv4); nếu không thì trả `ADDRESS_PLAINTEXT_NOT_LOOPBACK`.
- `::1` không còn bị coi là "reserved".
- Kết nối chỉ tới địa chỉ đã kiểm; tên gốc dùng cho TLS và `Host`; không proxy; không redirect.

**Bằng chứng trên socket thật:**

| Hành vi | Test |
|---|---|
| Phân giải ra địa chỉ không phải loopback | `test_plaintext_localhost_must_resolve_to_loopback_only`: server giả nhận **0 kết nối** |
| Kết nối tới địa chỉ đã pin | `test_tls_connects_to_the_pinned_address_and_verifies_the_configured_name`: tên `ha.test` không có DNS, kết nối thành công qua 127.0.0.2, `Host: ha.test` |
| Redirect | `test_redirect_is_refused_and_the_target_never_sees_a_connection` |
| Biến môi trường proxy | `test_proxy_environment_variables_are_ignored`: proxy giả nhận 0 kết nối |
| Chứng chỉ sai tên hoặc không tin cậy | `test_certificate_mismatch_or_untrusted_is_fatal_and_no_token_is_sent`: server không nhận frame nào |

Các ca ở mức chính sách nằm trong `tests/unit/test_s2_ha_findings.py`.

### F15 — Quyền sở hữu task và tài nguyên của gateway (MEDIUM)

**Tái hiện trên code S2-05:**
- `build()` lỗi giữa chừng để lại các instance đã dựng trong supervisor.
- `_bounded()` để `start()` chạy tiếp mà không ai giữ, khi hết ngân sách hoặc khi bị hủy do gateway khác lỗi nghiêm trọng.

**Sửa:**
- `build()` lỗi thì chuyển các instance đã dựng sang `STOPPED` và xóa chúng.
- `start()` chậm hoặc bị hủy giữa chừng được giữ trong `_pending_starts`; `stop_all()` dừng gateway trước, chờ có hạn, rồi hủy và join.
- Factory HA chỉ dựng object `INACTIVE`, không mở gì.
- Mỗi gateway HA chỉ có ba task, cả ba đều có chủ:
  - task chủ `_run`, do gateway giữ;
  - vòng nhận, do session giữ;
  - worker báo cáo, do gateway giữ.
- `stop()` hủy task chủ. `finally` của nó đóng socket, làm request thất bại, hủy worker. Sau đó gateway không kết nối lại, không phát báo cáo và không gửi gì.

**Bằng chứng:**
- `test_f15_*` trong `test_s2_ha_findings.py`.
- `test_stop_during_each_phase_cleans_up_everything`: dừng ở 6 giai đoạn (DNS treo, xác thực, subscribe, snapshot, READY, backoff); không còn task nào của client và server giả không còn kết nối mở.

**Giới hạn.** `getaddrinfo` của hệ thống chạy trong thread; hủy coroutine không dừng được thread đó. Kết quả chỉ bị bỏ, không bao giờ được dùng.

### F16 — Lỗi xác thực và transport nghiêm trọng (HIGH)

**Tái hiện trên code S2-05.**
- Chỉ có `AUTH_FAILED`, và chỉ vào được từ `AUTHENTICATING`/`SUBSCRIBING`.
- Chứng chỉ sai, redirect hay DNS rebinding lúc đang chạy không có trạng thái nghiêm trọng tương ứng, nên sẽ rơi vào `BACKOFF` và thử lại mãi.

**Sửa:**
- Thêm trạng thái `FAILED`, vào được từ mọi trạng thái đang hoạt động (cả lúc khởi động lẫn lúc đang chạy) qua `_FAILABLE`.
- Thêm các mã lỗi cố định.
- `wait_settled` coi cả `AUTH_FAILED` và `FAILED` là nghiêm trọng, nên khởi động dừng với `StartupError`.
- Lúc đang chạy: chỉ gateway đó bị cô lập (thiết bị offline, cảnh báo); gateway khác vẫn nhận lệnh.

| Loại lỗi | Trạng thái | Thử lại tự động |
|---|---|---|
| Mạng tạm thời (từ chối, timeout, mất socket, pong) | `BACKOFF` | Có, theo §10 |
| `auth_invalid` | `AUTH_FAILED/AUTH_INVALID` | Không |
| Subscription bị từ chối quyền | `AUTH_FAILED/SUBSCRIPTION_UNAUTHORIZED` | Không |
| Địa chỉ/redirect ngoài chính sách | `FAILED/ENDPOINT_REJECTED` | Không |
| Chứng chỉ sai | `FAILED/TLS_CERT_INVALID` | Không |
| Giao thức sai 3 lần liên tiếp | `FAILED/PROTOCOL_INCOMPATIBLE` | Không |

**Bằng chứng:**
- `test_f16_*`.
- `test_auth_invalid_is_fatal_never_retried_and_fails_startup`: đúng 1 kết nối.
- `test_dns_is_checked_again_on_reconnect_and_rebinding_is_fatal_at_runtime`.
- `test_home_assistant_auth_invalid_at_startup_refuses_startup` (PostgreSQL).

## 12. Sẵn sàng giao thức khác với tin cậy thiết bị

`READY` nghĩa là **kết nối giao thức đã đồng bộ**. Nó không có nghĩa thiết bị nào khả dụng, đáng tin hay điều khiển được.

S2-06 thêm ranh giới `ManagedGateway.commands_enabled`:
- `HomeAssistantGateway.commands_enabled = False`, nên `GatewaySupervisor.available()` trả False ngay cả khi `READY`. ControlService từ chối trước khi dispatch.
- `send()` vẫn ném `GatewayError("HA_COMMAND_NOT_MAPPED")` như lớp chặn thứ hai.
- Simulator giữ `commands_enabled = True`; gateway hỗn hợp vẫn cô lập.

| S2-06 **không** làm | Lý do |
|---|---|
| Nâng trạng thái HA thô thành quan sát đáng tin | Chưa có mapping/profile (S2-07) |
| Xác minh lệnh chỉ bằng ACK của `call_service` | ACK không phải bằng chứng vật lý (S2-08) |
| Tự tạo độ mới capability | Watermark là S2-07/S2-09 |
| Dùng id subscription làm correlation lệnh | Không cùng ý nghĩa |
| Hồi sinh lệnh `INTERRUPTED` | Recovery giữ nguyên từ S2-05 |
| Gửi lệnh tùy ý tới thiết bị | `call_service` chỉ được kiểm với server giả, không nối vào `send` |

## 13. Tắt máy và dọn tài nguyên

```mermaid
sequenceDiagram
    participant A as Lifespan (AsyncExitStack)
    participant SV as GatewaySupervisor
    participant G as HomeAssistantGateway
    participant SE as HaSession (epoch hiện tại)
    A->>SV: close_admission (không nhận lệnh)
    A->>SV: stop_all
    SV->>G: stop() (một lần, có hạn 5 s)
    G->>G: _stopping=True, STOPPING
    G->>G: hủy task chủ _run (cả khi đang chờ DNS/backoff)
    G->>G: hủy worker báo cáo, bỏ hàng đợi
    G->>SE: close: hủy vòng nhận, fail_all, đóng socket (≤ 2,5 s rồi abort)
    G->>G: STOPPED, send() và báo cáo vô hiệu
    SV->>SV: chờ rồi hủy các start() còn treo (F15)
    A->>A: đóng store (S2-05 F13)
```
*Hình 5. Tắt máy và dọn tài nguyên. Không gửi lệnh "tắt hết" nào.*

Thời hạn 5 s cho transport trình duyệt (S2-04) khác với thời hạn dọn gateway: `stop_all` giới hạn mỗi gateway 5 s. Đóng WebSocket tới HA có `close_timeout` 2 s, sau đó `abort`.

## 14. Thiết lập

| Biến | Mặc định | Ràng buộc |
|---|---|---|
| `SMARTHOME_HA_CONNECT_TIMEOUT_S` | 5 | (0, 30], gồm DNS + TCP + TLS + nâng cấp |
| `SMARTHOME_HA_AUTH_TIMEOUT_S` | 5 | (0, 30], mỗi bước xác thực |
| `SMARTHOME_HA_SYNC_TIMEOUT_S` | 10 | (0, 60], subscribe + snapshot của một epoch |
| `SMARTHOME_HA_SERVICE_TIMEOUT_S` | 2,5 | (0, 10]; đặt rõ mà lớn hơn `SMARTHOME_DISPATCH_TIMEOUT_S` thì bị từ chối; mặc định thì lấy giá trị nhỏ hơn |
| `SMARTHOME_HA_RECONNECT_MAX_DELAY_S` | 60 | [1, 600] |

Thêm hai ràng buộc chung:
- Kết nối + 2 × xác thực + đồng bộ phải nằm trong ngân sách khởi động 30 s.
- Giá trị vô hạn, NaN hoặc âm đều bị từ chối.

Ping 20 s, pong 10 s và các trần ở §8 là hằng số trong mã (`gateway/ha/gateway.py`, `protocol.py`).

## 15. File, lớp và test

| File | Nội dung |
|---|---|
| `src/smarthome/gateway/ha/protocol.py` | `parse_message`, `auth_message`, `expect_auth_*`, `parse_snapshot`, `parse_state_changed`, `HaEntityState`, `HaStateChange`, `HaSnapshot`, `RequestRegistry`, `HA_ERROR_CODES` |
| `src/smarthome/gateway/ha/client.py` | `open_connection`, `_tcp_connect`, `classify_connect_error`, `EpochFailure`, `HaSession` (`authenticate`, `_receive_loop`, `request`, `subscribe_state_changed`, `get_states`, `ping`, `call_service`, `close`) |
| `src/smarthome/gateway/ha/gateway.py` | `HomeAssistantGateway` (`start`, `stop`, `_run`, `_epoch`, `_heartbeat`, `_on_event`, `_process_reports`, `_end_epoch`), `ReconnectPolicy`, `HaStateLedger`, `HaTimeouts`, `HaLimits` |
| `src/smarthome/gateway/factory.py` | `check_home_assistant` trả endpoint, TLS context, token; `home_assistant_factory` dựng gateway `INACTIVE` |
| `src/smarthome/gateway/lifecycle.py` | `FAILED`, `FATAL`, `_FAILABLE`, mã lỗi mới, `commands_enabled`, `_pending_starts` |
| `src/smarthome/gateway/endpoint.py` | F14 trong `check_addresses`, `_forbidden` |
| `src/smarthome/core/config.py` | `ha_*_timeout_s`, `_check_gateway_timeouts`, `effective_ha_service_timeout_s` |
| `tests/integration/ha_mock.py` | Server HA giả trên loopback, có thể viết kịch bản |
| `tests/fixtures/tls/` | CA và chứng chỉ tổng hợp (`ha.test`, `other.test`, tự ký) |

| Test | Phạm vi |
|---|---|
| `tests/unit/test_s2_ha_protocol.py` | Frame, handshake, mã lỗi, snapshot, sự kiện, registry, backoff, ledger, settings, phân loại lỗi |
| `tests/unit/test_s2_ha_findings.py` | F14 (chính sách), F15, F16, ranh giới `commands_enabled` |
| `tests/integration/test_s2_ha_client.py` | 33 ca trên socket thật: xác thực, đồng bộ, định tuyến, heartbeat, giới hạn, kết nối lại, dừng ở mọi giai đoạn, TLS, redirect, proxy, F14 loopback, DNS rebinding, không lộ token/frame trong log |
| `tests/integration/test_startup.py` | Với PostgreSQL: HA hợp lệ đồng bộ nhưng từ chối lệnh; HA không tới được thì ứng dụng vẫn mở với thiết bị offline; `auth_invalid` làm khởi động thất bại |
| `tests/unit/test_s2_gateway_security.py` | Factory HA dựng gateway `INACTIVE`, không lệnh |

Số chạy thật ghi ở [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md). Kế hoạch Level B ở [S2-06_HA_LEVEL_B_LAB_PLAN.md](../08_quality_assurance/S2-06_HA_LEVEL_B_LAB_PLAN.md).

## 16. Giới hạn còn lại trước khi có mapping nghiệp vụ

- **Không gửi lệnh:** `commands_enabled=False`; `call_service` chưa nối vào `send` (S2-07 mapping, S2-08 dispatch và xác minh).
- **Không phát báo cáo:** trạng thái HA chỉ nằm trong ledger thô; chưa có `StateReport` hay độ mới capability (S2-07/S2-09).
- **Không có DEGRADED theo entity:** gateway chỉ `READY` ở mức giao thức; `DEGRADED` theo entity cần mapping.
- **Chưa kiểm với HA thật (Level B):**
  - Thứ tự snapshot/sự kiện của HA thật.
  - Ping/pong qua proxy.
  - Hành vi `auth_invalid` khi token bị thu hồi lúc đang chạy.
  - Quyền của tài khoản không phải admin.
- **Thread DNS:** hủy coroutine không dừng được `getaddrinfo` đang chạy.
- **Bộ nhớ:** trần 4 MiB chỉ tính dữ liệu giao thức đang xếp hàng, không phải tổng bộ nhớ.
- **Chứng chỉ test:** chứng chỉ tổng hợp chỉ dùng cho test; vận hành thật cần CA của người vận hành (`SMARTHOME_HA_CA_FILE`).

## 17. Câu hỏi tự kiểm tra và bài tập

**Câu hỏi:**

1. Vì sao client phải tự mở socket tới IP đã kiểm thay vì để `websockets` tự phân giải tên? Kiểu tấn công nào bị chặn?
2. Tại sao `http://localhost` phân giải ra `10.0.0.5` phải bị từ chối, dù `10.0.0.0/24` nằm trong danh sách mạng cho phép (F14)?
3. Nếu `get_states` được gửi trước `subscribe_events`, sự kiện nào có thể bị mất?
4. Vì sao vòng nhận không được `await` listener báo cáo? Hãy mô tả deadlock có thể xảy ra.
5. Pong đến đúng hạn có chứng minh đèn phòng khách còn hoạt động không? Vì sao?
6. Vì sao `auth_invalid` không được thử lại, còn `AUTH_TIMEOUT` thì có?
7. Một `result` đến sau khi request đã timeout sẽ được xử lý thế nào, và vì sao không được giải cho request khác?

**Bài tập (chỉ dùng server giả và token tổng hợp):**

1. Chạy `python -m pytest tests/integration/test_s2_ha_client.py -k reconnect -v`, rồi đọc `mock.frames` để xác nhận `id` bắt đầu lại từ 1 ở epoch 2.
2. Trong `test_network_unavailable_backs_off_with_jitter_and_rate_cap`, đổi `random.Random(7)` thành seed khác và giải thích vì sao assertion vẫn đúng.
3. Viết thêm một ca cho `HaStateLedger`: hai sự kiện cùng `last_updated`, cùng nội dung. Kết quả phải là bản trùng, không phải xung đột.
4. Đặt `HaLimits(report_queue_events=1)` trong `test_report_queue_overflow_ends_the_epoch_and_drops_its_reports` và dự đoán `stale_reports_dropped` trước khi chạy.
5. Dùng `openssl x509 -in tests/fixtures/tls/other.pem -noout -ext subjectAltName` để xem vì sao chứng chỉ `other` gây `TLS_CERT_INVALID`.

## 18. Bàn giao cho S2-07

- **Người nhận:** IoT/Backend, có Security tham gia khi đụng tới quyền tài khoản HA.
- **Hợp đồng giữ nguyên:**
  - `HaStateSink` (`apply_snapshot`, `apply_change`).
  - `HaEntityState` với `epoch`, `received_seq`, `received_at`, `last_updated`, `context_id`.
  - `HaSession.call_service` (trả context id, không phải xác minh).
  - `commands_enabled`.
- **Việc của S2-07:**
  - Mapping `(gateway_id, external_ref) → device_id` từ cấu hình đã kiểm.
  - Chuyển trạng thái thô sang `StateReport` có `epoch`/`profile_revision`/`fresh` theo S2-01.
  - `DEGRADED` theo entity.
  - Bật `commands_enabled` chỉ cho capability có mapping và profile hợp lệ.
  - Đóng F2/F3 cùng S2-09.
- **Bằng chứng cần thêm:** Level B theo kế hoạch lab; Level C (thiết bị vật lý) ngoài phạm vi.
