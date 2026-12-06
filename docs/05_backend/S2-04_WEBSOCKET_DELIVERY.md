# S2-04 — Phân phối snapshot và sự kiện realtime qua WebSocket, cùng các sửa lỗi nền F7–F11

> **Tóm tắt — 2026-12-06.** S2-04 nối ba phần đã có thành một endpoint sản xuất `GET /api/v1/homes/{home_id}/stream`, gồm hợp đồng sự kiện S2-01, Event Hub S2-02 và cổng xác thực/cấp quyền S2-03. Client hợp lệ nhận **snapshot trước**, sau đó là các sự kiện `device.view`, `command.updated`, `safety.alert` theo đúng thứ tự `seq`, mỗi sự kiện là một JSON text frame. WebSocket chỉ để đọc; lệnh vẫn chỉ đi qua REST. Mỗi kết nối có một sender, một receiver và hai bộ chờ đóng (quyền, subscription). Gửi quá 2 giây thì đóng 1013. Lần gửi đang dở bị hủy khi quyền mất (F7). Bắt tay giới hạn 16 cùng lúc, 5 giây, 20 lần mỗi phút trên mỗi IP. Server production chạy qua `smarthome.api.server` với websockets-sansio, ping 20 s / pong 10 s, tắt nén, inbound tối đa 4 KiB. Trước transport, nhóm sửa bốn lỗi nền: thu hồi trong lúc bắt tay (F8), sức chứa authorization khi bắt tay đồng thời (F9), kết quả kiểm lại muộn (F10) và kiểm lại người duyệt sau claim (F11). Mã đóng 1008, 1009, 1011, 1012, 1013, 4401 đã kiểm trên uvicorn thật. **Chưa đo** M-08-1/2/3; P0 vẫn **7/18**. Baseline: main `67dea622823d0735d154ecc82565123ff7135269` (PR #8 đã merge, [CI main 47610782417](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47610782417), 712 test PostgreSQL), nhánh `feat/s2-04-websocket-delivery`.

## 1. Vì sao cần endpoint stream

Không có stream, dashboard phải hỏi REST liên tục (polling) mới biết đèn đã bật hay chưa. Polling 1 giây cho 8 màn hình là 8 request mỗi giây mà phần lớn trả về "không đổi", và vẫn trễ tới 1 giây. Với stream, máy chủ đẩy thay đổi ngay khi `ControlService` ghi nhận.

| Tiêu chí | REST | WebSocket stream |
|---|---|---|
| Chiều | Client hỏi, máy chủ trả | Máy chủ đẩy sau một lần bắt tay |
| Dùng cho | Gửi lệnh, duyệt lệnh, đăng nhập, đọc lịch sử lệnh | Trạng thái hiện tại và vòng đời lệnh đang chạy |
| Bảo vệ ghi | Cookie, CSRF, idempotency key, policy | Không nhận ghi: mọi frame ứng dụng từ client bị đóng 1008/1009 |
| Khi mất kết nối | Request lỗi rõ ràng | Client giữ dữ liệu cũ với nhãn "mất kết nối", reconnect lấy snapshot mới |
| Bằng chứng | Bản ghi lệnh bền vững trong DB | Không replay; lệnh đã kết thúc khi offline được đối soát qua REST |

## 2. Thành phần và vị trí code

| File | Lớp / hàm | Trách nhiệm |
|---|---|---|
| `src/smarthome/api/routes/stream.py` | `stream` (route), `StreamConnection.run/_serve/_sender/_receiver/_send/_close` | Vòng đời một kết nối: accept, attach, snapshot, gửi tuần tự, nhận frame cấm, quyết định mã đóng, giải phóng |
| `src/smarthome/api/routes/stream.py` | `StreamRegistry.add/discard/drain` | Theo dõi task kết nối; khi tắt máy chờ tối đa 5 s rồi hủy và join |
| `src/smarthome/api/ws_security.py` | `STREAM_ROUTE`, `AUTHENTICATED_WS_ROUTES`, `PeerRateLimiter`, `peer_of`, `WsAuthLimits.from_settings` | Allowlist đúng một route; giới hạn bắt tay theo IP; giới hạn đọc từ cấu hình |
| `src/smarthome/api/ws_security.py` | `_PendingHandshake`, `WsAuthService.authenticate/_run_lookup` | F8/F9: ghi nhận thu hồi trong lúc bắt tay, giữ chỗ sức chứa |
| `src/smarthome/realtime/queue.py` | `Subscription.ensure_open/wait_closed/begin_delivery/complete_delivery` | Kiểm generation trước snapshot; đánh thức khi subscription đóng |
| `src/smarthome/core/config.py` | `realtime_*`, `realtime_limits()`, `_check_realtime()` | Biến `SMARTHOME_REALTIME_*` và kiểm quan hệ giới hạn khi khởi động |
| `src/smarthome/api/server.py` | `server_config`, `main` | Cấu hình uvicorn production; Dockerfile chạy `python -m smarthome.api.server` |
| `src/smarthome/api/main.py` | `create_app`, `lifespan` | `app.state.streams`, hub theo cấu hình, thứ tự tắt máy |
| `src/smarthome/realtime/client.py` | `StreamCache`, `Applied`, `ReconnectPolicy` | Harness tham chiếu cho client (không phải frontend) |
| `scripts/stream_client.py`, `scripts/measure_stream_latency.py` | CLI | Xem stream bằng tay; thăm dò trễ cục bộ (không phải M-08) |
| `src/smarthome/control/execution.py` | `ControlService.confirm` | F11: đọc lại vai trò người duyệt sau claim |

## 3. Bắt tay và cấp quyền

Bắt tay đi qua đúng một đường, là dependency toàn ứng dụng của S2-03; route stream không tự xác thực. Thứ tự kiểm, rẻ trước đắt sau:

1. Route nằm trong `AUTHENTICATED_WS_ROUTES` (chỉ `STREAM_ROUTE`), không có query string.
2. Subprotocol `smarthome.realtime.v1`, đúng một `Origin` khớp tuyệt đối danh sách cho phép.
3. **Giới hạn IP** `PeerRateLimiter.admit`: 20 lần/60 s mỗi IP, tối đa 1.024 IP được theo dõi, mục nhàn rỗi bị xóa sau 120 s; đầy mà không xóa được thì từ chối (`PEER_TRACKING_FULL`). IP lấy từ `scope["client"]`, chỉ là IP thật khi đứng sau proxy tin cậy theo cấu hình hiện có; header `X-Forwarded-For` do client tự gửi không được tin (`proxy_headers=False` ở uvicorn).
4. **Giữ chỗ** trong `WsAuthService.authenticate`: số authorization đang có cộng số bắt tay đang chờ không vượt 64; tối đa 16 bắt tay cùng lúc (F9).
5. Tra phiên và membership trong worker có trần, hạn 5 s (`HANDSHAKE_TIMEOUT` → 1011). Job DB không bị hủy giữa chừng; slot chỉ trả khi job thật sự xong.
6. Nếu trong lúc chờ có thu hồi khớp phiên/người dùng/nhà, kết quả cũ bị bỏ (F8, 4401).

Mọi từ chối ở bước này xảy ra **trước accept**: client thấy HTTP 403 (hoặc 400 với hai `Origin`, do uvicorn), **không** có close frame. Nhà không tồn tại và nhà của người khác cho cùng một phản hồi 403 (`test_unknown_home_and_foreign_home_look_the_same`).

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (trình duyệt)
    participant U as Uvicorn (websockets-sansio)
    participant A as WsAuthService
    participant DB as PostgreSQL
    participant S as StreamConnection
    participant H as EventHub
    C->>U: GET /api/v1/homes/{home_id}/stream<br/>Origin, cookie, Sec-WebSocket-Protocol
    U->>A: authenticate (dependency toàn ứng dụng)
    A->>A: route, query, subprotocol, Origin, giới hạn IP, giữ chỗ
    A->>DB: phiên + membership (worker có trần, hạn 5 s)
    DB-->>A: user, role
    A->>A: kiểm thu hồi ghi nhận trong lúc chờ (F8), đăng ký authorization
    A-->>S: WsAuthorization (adopted)
    S->>U: accept(subprotocol)
    U-->>C: 101 Switching Protocols
    S->>A: authorize() sau await accept
    S->>H: attach_authorized → snapshot bytes + Subscription
    S->>A: authorize() + ensure_open() ngay trước snapshot
    S->>C: text frame snapshot (seq = n)
    Note over S,H: Sự kiện sau attach đã nằm trong queue với seq > n
```

## 4. Snapshot và thứ tự sự kiện

`attach_authorized` gọi `EventHub.attach` trong một bước đồng bộ: chụp projection ở cursor `seq = n` và đăng ký subscription. Không có `await` giữa hai việc nên không có khoảng hở. Sự kiện phát ra trong lúc snapshot đang được ghi ra socket đi thẳng vào queue với `seq = n+1, n+2…` (`test_events_during_snapshot_transmission_follow_it_without_a_gap`).

Snapshot là bytes bất biến được tạo lúc attach và không bị sửa sau đó. Trước khi gửi, sender kiểm lại quyền và `ensure_open()`. Nếu capture generation đổi sau attach (ví dụ nguồn lưu trữ mất đồng bộ), subscription đóng `STREAM_RESET` và snapshot **không** được gửi (`test_snapshot_invalidated_before_transmission_is_never_sent`, mã 1012).

Hub lưu payload dạng bytes để chia sẻ giữa các subscriber. Transport giải mã UTF-8 và gửi **text frame** theo hợp đồng LLD; không đổi sang binary frame.

```mermaid
sequenceDiagram
    autonumber
    participant G as Simulator / Gateway
    participant CS as ControlService
    participant H as EventHub
    participant Q as Subscription (queue)
    participant S as Sender
    participant C as Client (StreamCache)
    G->>CS: StateReport đèn phòng khách
    CS->>H: publish device.view (đồng bộ, không await)
    H->>Q: enqueue bytes chung, seq = n+1
    Q-->>S: wait() được đánh thức
    S->>S: next_authorized_frame: authorize() + begin_delivery()
    S->>C: send_text (hạn 2 s)
    S->>Q: complete_delivery() — chỉ lúc này trả count/bytes
    C->>C: apply: seq = n+1 → APPLIED
```

## 5. Sender, receiver và giám sát

`StreamConnection._serve` chạy bốn task và chờ task **đầu tiên** kết thúc:

| Task | Việc | Kết thúc khi |
|---|---|---|
| `_sender` | Snapshot rồi vòng lặp: chờ dữ liệu → kiểm quyền → `begin_delivery` → gửi có hạn 2 s → `complete_delivery` | Lỗi gửi, timeout, quyền/subscription đóng |
| `_receiver` | Đọc mọi message từ client | Client ngắt (không gửi close frame), frame ứng dụng (1008) hoặc frame > 4096 byte (1009) |
| `authorization.wait_closed()` | Chờ quyết định quyền | Thu hồi (4401), lease hết hoặc DB lỗi (1011), tắt máy (1001) |
| `subscription.wait_closed()` | Chờ hub đóng subscription | Tràn queue (1013), reset stream (1012), tắt hub (1001) |

Khi một task xong, **tất cả** bị hủy rồi được join bằng `gather`; sau đó mới đóng socket. Vì chỉ `_close` gọi `websocket.close` và chỉ gọi sau khi sender đã dừng, gửi và đóng không bao giờ chạy chồng lên nhau (test giả lập socket kiểm `close raced a send`). Nếu nhiều task xong cùng lượt, thứ tự ưu tiên cố định là receiver > quyền > sender > subscription, để mã đóng ổn định. `finally` của `run()` luôn gọi `subscription.release()` và `authorization.release()`; hai hàm này idempotent.

## 6. Backpressure, timeout và hủy (F7)

Backpressure (áp lực ngược) xảy ra khi client đọc chậm hơn tốc độ sự kiện. Thiết kế **không** chờ và **không** bỏ một sự kiện rồi đi tiếp: thiếu một sự kiện là cache client sai mà không biết.

- Queue mỗi kết nối có hai trần cứng: 128 sự kiện **và** 262.144 byte, tính cả frame đang gửi. Vượt trần thì hub loại subscription khỏi routing ngay, đóng `RESYNC_REQUIRED` (1013).
- Mỗi lần gửi có hạn 2 s (`SMARTHOME_REALTIME_SEND_TIMEOUT_S`). Quá hạn thì đóng `SEND_TIMEOUT` (1013).
- Quota kết nối (64/32/4) và bytes của frame đang gửi chỉ được trả **sau** khi sender đã dừng, trong `finally` (`test_revocation_during_an_in_flight_send_cancels_it_and_sends_nothing_more` kiểm `connection_count == 1` trong lúc gửi).

Hợp đồng F7 và bằng chứng:

| Yêu cầu F7 | Hiện thực | Test |
|---|---|---|
| Không bắt đầu frame mới sau invalidation | `next_authorized_frame` kiểm quyền và generation trước mỗi frame | `test_revocation_during_an_in_flight_send_cancels_it_and_sends_nothing_more` |
| Hủy lần gửi đang dở | Bộ giám sát hủy sender khi `wait_closed` trả về | Như trên: frame đang dở không hoàn tất, chỉ snapshot được ghi |
| Timeout 2 s | `asyncio.wait_for(send_text, 2 s)` | `test_send_timeout_closes_1013_and_releases_after_the_sender_is_joined` |
| Không trả quota sớm | `release` chỉ trong `finally` sau `gather` | `test_drain_cancels_a_connection_that_does_not_finish_and_still_releases` |
| Gửi/đóng không chồng nhau | Chỉ đóng sau khi join sender | Socket giả khẳng định `not in_send` khi close |

**Giới hạn còn lại:** frame đã ghi xong ra mạng trước khi có invalidation thì không thu hồi được. Với uvicorn sansio, hủy `send` trong lúc chờ socket ghi được nghĩa là frame đó không được ghi. Còn dữ liệu đã nằm trong bộ đệm TCP của hệ điều hành thì vẫn có thể tới client.

```mermaid
sequenceDiagram
    autonumber
    participant CS as ControlService
    participant H as EventHub
    participant Q as Subscription
    participant S as StreamConnection
    participant C as Client chậm
    C->>C: ngừng đọc (tab nền, mạng yếu)
    S->>C: send_text bị chặn vì bộ đệm TCP đầy
    loop sự kiện liên tục
        CS->>H: publish
        H->>Q: enqueue
    end
    H->>Q: vượt 128 sự kiện hoặc 256 KiB → đóng RESYNC_REQUIRED
    Q-->>S: wait_closed()
    S->>S: hủy sender, join mọi task
    S->>C: close 1013 RESYNC_REQUIRED (hoặc 1013 SEND_TIMEOUT sau 2 s)
    S->>S: finally: release subscription + authorization
    Note over CS: ControlService không bao giờ chờ client chậm
    C->>C: ReconnectPolicy: chờ ≥ 5 s (1013), full jitter
    C->>S: bắt tay lại
    S->>C: snapshot mới → StreamCache thay toàn bộ cache
```

## 7. Thu hồi quyền và reset stream

Quyền có thể mất ở bất cứ lúc nào: hook sau commit (đăng xuất, đổi mật khẩu, xóa thành viên, đổi vai trò), kiểm lại định kỳ 15 s (CLI/SQL), deadline idle hoặc absolute của phiên, hay lease 30 s hết vì DB không trả lời. `authorization.wait_closed()` trả về ngay cả khi không có sự kiện nào để gửi (`test_idle_session_deadline_closes_4401_without_events`, `test_lease_expiry_closes_1011_even_without_events`).

Reset stream (1012) xảy ra khi hub đặt nhà vào trạng thái `UNAVAILABLE`, ví dụ projection vượt trần hoặc mất capture generation. Client phải reconnect. Bộ lập lịch dựng lại projection, kết nối mới nhận `stream_id` mới.

```mermaid
sequenceDiagram
    autonumber
    participant O as Chủ nhà (REST)
    participant API as members route
    participant DB as PostgreSQL
    participant A as WsAuthService
    participant W as WsAuthorization (người giúp việc)
    participant S as StreamConnection
    participant C as Client người giúp việc
    O->>API: DELETE /api/v1/homes/{id}/members/{user}
    API->>DB: xóa membership (commit)
    DB-->>API: OK
    API->>A: membership_changed(home, user) — chỉ sau commit
    A->>W: invalidate(MEMBERSHIP_CHANGED)
    W-->>S: wait_closed() trả quyết định 4401
    S->>S: hủy sender (frame đang dở bị bỏ), join task
    S->>C: close 4401 MEMBERSHIP_CHANGED
    S->>S: finally: release
    Note over C: 4401 → không reconnect tự động, kiểm phiên qua REST
```

## 8. Mã đóng

Lý do đóng là mã máy cố định, không chứa token, ID phiên, ID người dùng, lỗi thô hay cấu hình.

| Mã | Khi nào | Lý do (reason) | Kiểm trên socket thật |
|---|---|---|---|
| 1000 | Không dùng chủ động; client tự đóng thì server không gửi close frame | — | `test_clean_client_disconnect_releases_everything` |
| 1001 | Ứng dụng tắt khi stream còn mở (lifespan) | `SHUTDOWN` | Chỉ test giả lập (xem §9) |
| 1008 | Client gửi text/binary ứng dụng | `INBOUND_NOT_ALLOWED` | ✅ |
| 1009 | Message > 4096 byte (lớp giao thức uvicorn) | (rỗng) | ✅ |
| 1011 | Lease hết, DB lỗi/timeout khi kiểm lại, hub không sẵn sàng, ping không có pong | `AUTH_LEASE_EXPIRED`, `AUTH_REVALIDATION_FAILED`, `STREAM_UNAVAILABLE`, (keepalive) | ✅ DB lỗi, ✅ ping timeout |
| 1012 | Reset stream; uvicorn tắt máy | `STREAM_RESET` | ✅ |
| 1013 | Tràn queue, timeout gửi, vượt quota kết nối | `RESYNC_REQUIRED`, `SEND_TIMEOUT`, `CAPACITY` | ✅ client chậm |
| 4401 | Phiên/quyền không còn hợp lệ hoặc đã đổi | `SESSION_REVOKED`, `MEMBERSHIP_CHANGED`, `SESSION_EXPIRED`, `ROLE_CHANGED`… | ✅ |
| HTTP 403/400 | Từ chối trước accept | Không có close frame | ✅ |

## 9. Heartbeat, cấu hình uvicorn và tắt máy

Đã kiểm uvicorn 0.54.0 với websockets 17.4. Bản cài đặt `websockets` cũ của uvicorn báo deprecated; `server_config` chọn rõ **`websockets-sansio`**:

| Thiết lập | Giá trị | Bằng chứng |
|---|---|---|
| Ping / pong timeout | 20 s / 10 s | Peer không trả pong bị đóng 1011 (`test_ping_without_pong_closes_the_dead_peer_with_1011`, khoảng rút ngắn); peer trả pong giữ kết nối nhàn rỗi |
| Nén | `ws_per_message_deflate=False` | Client đề nghị `permessage-deflate`, phản hồi không có `Sec-WebSocket-Extensions` |
| Inbound tối đa | `ws_max_size=4096` | Message 4097 byte → 1009 |
| Tắt máy | `timeout_graceful_shutdown=5` | Xem dưới |
| Header proxy | `proxy_headers=False`, `server_header=False` | IP chỉ qua cấu hình proxy tin cậy của ứng dụng |

Heartbeat là ping/pong ở tầng giao thức; nó **không** được tính là hoạt động người dùng và không kéo dài phiên idle. Reverse proxy phải đặt idle timeout **trên 60 s** (lớn hơn chu kỳ ping 20 s cộng biên) và chuyển tiếp WSS; triển khai ngoài local/test bắt buộc HTTPS/WSS (xem [DEPLOYMENT](../10_devops/DEPLOYMENT.md)).

**Tắt máy thực tế:** khi nhận tín hiệu dừng, uvicorn sansio tự đóng mọi WebSocket với **1012** trước khi chạy lifespan shutdown. Client vì vậy thấy 1012, không phải 1001 (`test_graceful_shutdown_closes_streams_and_cleans_up`). Sau đó lifespan gọi `ws_auth.stop()` (stream nào còn mở nhận 1001) và `streams.drain(5.0)`: chờ tối đa 5 s, hủy phần còn lại, join tối đa 1 s. Registry, quota hub và authorization về 0.

```mermaid
sequenceDiagram
    autonumber
    participant OS as Tín hiệu dừng
    participant U as Uvicorn
    participant C as Client
    participant L as Lifespan (main.py)
    participant A as WsAuthService
    participant R as StreamRegistry
    participant S as StreamConnection
    OS->>U: SIGTERM / should_exit
    U->>U: ngừng nhận kết nối mới
    U->>C: close 1012 cho mọi WebSocket đang mở
    C-->>S: disconnect → receiver kết thúc
    S->>S: hủy + join task, finally release
    U->>L: lifespan shutdown
    L->>A: stop() — từ chối bắt tay, đóng authorization còn lại (1001)
    L->>R: drain(5 s)
    R->>S: hủy kết nối chưa kết thúc, join ≤ 1 s
    L->>L: dừng hub, scheduler, gateway, DB
    Note over R: active = 0, hub.connection_count = 0, ws_auth.active = 0
```

## 10. Reconnect và đồng bộ lại (harness client)

`smarthome.realtime.client.StreamCache` là cài đặt tham chiếu các quy tắc LLD §4 mà frontend sau này phải làm theo:

| Tình huống | Kết quả `apply` | Hành động client |
|---|---|---|
| Snapshot đầu tiên của kết nối | `SNAPSHOT` | Thay toàn bộ cache, đặt `stream_id`, `seq` |
| `seq = last + 1`, cùng nhà, cùng stream | `APPLIED` | Áp dụng |
| `seq ≤ last` | `DUPLICATE` | Bỏ qua, không hạ trạng thái |
| `seq > last + 1` | `DESYNC` (`SEQ_GAP`) | Ngừng áp dụng, reconnect |
| Sai `home_id` / khác `stream_id` / snapshot thứ hai | `DESYNC` | Như trên |
| `schema_version` lạ / type lạ | `INCOMPATIBLE` | Không coi là thành công; báo cần cập nhật client |
| Mất kết nối | `connection_lost()` → `offline` | Giữ dữ liệu cũ với nhãn "mất kết nối realtime", **không** đánh dấu thiết bị offline |
| Reconnect | Snapshot mới, `stream_id` mới | `commands_to_reconcile(sent)` trả các lệnh đã gửi nhưng không còn trong snapshot → `GET /commands/{id}` |

`ReconnectPolicy` dùng full jitter `uniform(0, min(30, 2^attempt))`, tối thiểu 5 s sau 1013, dừng hẳn ở 4401, reset khi kết nối giữ được 60 s. Không có replay, resume token hay `since`.

Chạy thử với máy chủ local (cần `SMARTHOME_DEV_IDENTITY_ENABLED=true` và `SMARTHOME_ALLOWED_ORIGINS`):

```bash
python -m smarthome.api.server --port 8000
python scripts/stream_client.py --url ws://127.0.0.1:8000 --home home-demo \
  --origin http://127.0.0.1:8000 --dev-user user-owner
```

## 11. F8–F11: phát hiện review và cách xử lý

| Finding | Tái hiện trên baseline `67dea62` | Sửa | Test |
|---|---|---|---|
| **F8** (HIGH) thu hồi trong lúc bắt tay | Thu hồi phiên/khóa người dùng/xóa membership/đổi vai trò trong lúc `authenticate` đang chờ DB không tìm thấy authorization (chưa đăng ký) → bắt tay vẫn thành công | Mỗi bắt tay đang chờ có `_PendingHandshake` ghi tối đa 32 invalidation khớp; vượt thì fail-closed `AUTH_CHANGED`. Đối chiếu và đăng ký trong cùng một bước đồng bộ. Khóa là session key mờ, không lưu token | `test_f8_*` |
| **F9** (MEDIUM) sức chứa authorization | Kiểm sức chứa trước `await` → nhiều bắt tay đồng thời vượt 64 | Giữ chỗ `len(_all) + len(_pending)`; trả trong `finally` khi bị từ chối, timeout, hủy, tắt máy. Authorization không được route nhận trong 5 s bị dọn (`NOT_ADOPTED`). Job DB bị treo vẫn giữ slot bắt tay tới khi xong | `test_f9_*` |
| **F10** (MEDIUM) kết quả muộn | Kết quả kiểm lại tới sau khi lease/deadline đã qua nhưng trước khi timer chạy → lease được gia hạn, quyền "sống lại" | `apply()` kiểm `decision()` trước; đã hết thì không gia hạn. `_wake()` đánh thức `wait_closed` để tính lại deadline (ngắn hơn thì đóng đúng hạn, dài hơn thì không đóng sớm) | `test_f10_*` |
| **F11** (HIGH) người duyệt sau claim | Người duyệt bị hạ khỏi owner trong lúc claim bền vững đang chờ → lệnh vẫn DISPATCHED | Sau claim đọc lại cả người duyệt và người yêu cầu. Hủy → `CANCELLED/CONFIRMATION_INTERRUPTED`; lỗi tra cứu → `REJECTED/AUTHORIZATION_UNAVAILABLE` + `StoreUnavailableError`; không còn quyền → audit `confirmation.forbidden`, `REJECTED/APPROVER_NOT_AUTHORIZED`. Không gửi lệnh. Giữ nguyên ghi có điều kiện và guard của F4 | `test_f11_*` (5 unit), `test_f11_approver_demoted_while_the_durable_claim_is_pending` (memory + PostgreSQL) |

**Đính chính tài liệu:** hồ sơ S2-03 trước đây ngụ ý cả người yêu cầu và người duyệt được kiểm lại sau claim; thực tế code S2-03 chỉ kiểm lại người yêu cầu. Đã ghi đính chính tại [hồ sơ S2-03 §9](S2-03_WEBSOCKET_SECURITY.md#f4--race-giữa-xác-nhận-và-hết-hạn-high-đã-sửa).

F7 được đóng dựa trên test transport ở §6. F2/F3 vẫn mở cho S2-07/S2-09.

## 12. Kiểm thử và bằng chứng

| File | Loại | Nội dung |
|---|---|---|
| `tests/unit/test_s2_stream_connection.py` (17 ca) | Socket giả + hub/ControlService thật | Snapshot trước, FIFO, sự kiện trong lúc gửi snapshot, tràn khi đang gửi snapshot, generation đổi, F7, timeout gửi, lease/idle không có sự kiện, frame cấm, reset, tắt máy, drain, quota phiên, mất quyền sau accept |
| `tests/integration/test_s2_stream_uvicorn.py` (25 ca) | **Uvicorn thật** với `server_config` + client `websockets` | Cấu hình, subprotocol, không nén, owner/member/guest cùng DTO, từ chối trước accept (Origin thiếu/lạ/null/trùng, khác nhà, nhà lạ, query), 1008/1009/4401/1011/1012/1013, reconnect, REST đối soát, giới hạn IP, ping/pong, tắt máy < 5 s, `safety.alert` `STORAGE_DEGRADED` đúng schema, 10 chu kỳ connect/disconnect không rò task |
| `tests/integration/test_s2_stream_pg.py` (6 ca) | Phiên thật PostgreSQL qua TestClient | Vai trò, khác nhà/Origin, đổi vai trò/xóa qua REST, CLI disable, DB lỗi, lệnh REST + CSRF trong lúc stream |
| `tests/unit/test_s2_stream_support.py` (27 ca) | Thuần | Cấu hình và từ chối giá trị sai, giới hạn IP có trần, harness, reconnect |
| `tests/unit/test_s2_foundation_f8_f10.py`, `test_s2_foundation_f11.py` | Clock giả, cổng điều khiển | F8–F11 |

Kết quả chạy thật được ghi ở [báo cáo QA Sprint 2](../../reports/sprint-02/QUALITY_REPORT.md).

**Mức độ bằng chứng.** Test uvicorn là xác minh transport trên một máy (loopback), không phải đo LAN, máy đích hay tải M-08. `scripts/measure_stream_latency.py` cho số trễ cục bộ chỉ để kiểm đường đi. Mã 1001 do ứng dụng gửi chỉ được kiểm bằng socket giả, vì uvicorn đóng 1012 trước.

## 13. Giới hạn còn lại

- Chưa đo M-08-1/2/3 (LAN, event loop, RSS dưới tải chuẩn); chưa kiểm proxy thật với idle timeout > 60 s và WSS.
- Frame đã ghi ra mạng không thu hồi được.
- Giới hạn IP nằm trong bộ nhớ một tiến trình; đứng sau proxy mà không cấu hình proxy tin cậy thì mọi client chung một IP proxy.
- Kiểm lại dùng chung kết nối PostgreSQL của auth; DB bận có thể đóng 1011 theo lease.
- Không có replay: client offline lâu phải đối soát lệnh qua REST.
- Chưa build được image Docker trên máy dev (không có Docker daemon); CI chịu trách nhiệm build.

## 14. Câu hỏi tự kiểm tra và bài tập

1. Vì sao `attach` phải chụp snapshot và đăng ký subscription trong cùng một bước không có `await`? Vẽ dòng thời gian nếu có `await` ở giữa.
2. Vì sao khi queue đầy hệ thống đóng kết nối thay vì bỏ sự kiện cũ nhất? Tình huống nào làm cache client sai mà không ai biết?
3. Tại sao `complete_delivery()` phải chạy **sau** `send_text` chứ không phải trước? Nếu đảo thứ tự, trần 256 KiB còn đúng không?
4. Client nhận 4401: vì sao `ReconnectPolicy` không reconnect tự động, còn 1012 thì có?
5. Vì sao uvicorn gửi 1012 khi tắt máy lại hợp lý hơn với client so với 1001?
6. Bài tập: chạy `python scripts/stream_client.py` như §10, bật đèn qua REST và ghi lại chuỗi `seq` của `command.updated` (requested → dispatching → dispatched → succeeded).
7. Bài tập: với `StreamCache`, viết một test đưa snapshot `seq=10`, rồi sự kiện `seq=12`, rồi `seq=11`; giải thích vì sao sau `seq=12` client không được áp dụng `seq=11`.
8. Bài tập: trong `test_s2_stream_connection.py`, đặt `send_timeout_s=0.05` và `send_gate` cho sự kiện thứ hai (không phải snapshot); chứng minh đóng 1013 và snapshot đã nhận vẫn còn.
9. Bài tập: chạy `python scripts/measure_stream_latency.py --connections 4` hai lần, so sánh p99 và max, rồi giải thích vì sao đây không phải M-08-1.

## 15. Bước tiếp theo

Sprint 2B: S2-05 vòng đời gateway (Backend/IoT), rồi S2-07/S2-09 với F2/F3. S2-11 đo M-08-1/2/3 bằng harness này trên máy đích và LAN. Liên kết: [LLD P0-08](../03_architecture/lld/P0-08_REALTIME_WEBSOCKET.md), [ADR 0007](../03_architecture/adr/0007-realtime-websocket-per-home.md), [hồ sơ S2-03](S2-03_WEBSOCKET_SECURITY.md), [nghiệm thu Sprint 2](../08_quality_assurance/SPRINT2_ACCEPTANCE.md).

**Cập nhật sau tích hợp — 2026-12-06.** [PR #9](https://github.com/nguyenquangtiep/smart-home-future/pull/9) đã merge thành main `e907343`; [CI main 47625211403](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47625211403) thành công với 817 test PostgreSQL, eval 7/7, Mermaid 75/75, Docker. Bản bổ sung thêm ba bằng chứng uvicorn thật: `test_storage_alert_reaches_the_client_as_a_valid_safety_alert` (AC-08-1), `test_ten_connect_disconnect_cycles_return_to_the_baseline_task_count` và thời gian tắt máy < 5 s trong `test_graceful_shutdown_closes_streams_and_cleans_up` (AC-08-10).
