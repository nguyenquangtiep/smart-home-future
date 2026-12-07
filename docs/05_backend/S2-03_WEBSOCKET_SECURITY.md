# S2-03 — Xác thực và cấp quyền WebSocket, cùng các sửa lỗi nền F4–F7

> **Tóm tắt — 2026-12-06.** S2-03 xây lớp bảo vệ cho kết nối WebSocket (kết nối hai chiều giữ mở lâu dài) **trước khi** có endpoint stream thật. Mọi kết nối WebSocket phải qua một cổng duy nhất trước khi được chấp nhận: đúng subprotocol `smarthome.realtime.v1`, đúng một header `Origin` khớp tuyệt đối danh sách cho phép, phiên cookie hợp lệ qua `AuthService` sẵn có và membership hiện tại của đúng nhà qua `MembershipSource` sẵn có. Sau khi vào, quyền được giữ bằng một **auth lease** (hợp đồng quyền có hạn) đo bằng đồng hồ đơn điệu: kiểm lại mỗi 15 giây, hết hạn sau tối đa 30 giây nếu không kiểm lại thành công, không bao giờ kéo dài phiên nhàn rỗi. Đăng xuất, đổi mật khẩu, xóa thành viên và đổi vai trò vô hiệu hóa quyền **sau khi** giao dịch đã commit; thay đổi qua CLI/SQL được phát hiện ở lần kiểm định kỳ. Trước đó, nhóm đã sửa ba lỗi nền từ review S2-02: race giữa xác nhận và hết hạn (F4), trần projection (F5), sức khỏe lưu trữ (F6), và ghi hợp đồng gửi cho S2-04 (F7). **Chưa có** route stream sản xuất, sender/receiver, ping/pong hay frontend: đó là S2-04 trở đi. P0 vẫn **7/18**; M-07-1, M-08, M-09 vẫn pending. Baseline: main `73d672a0f59b23e7bcb19decee64c6db82db97c0` (PR #7 đã merge, [CI main 47377149827](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47377149827) thành công, 620 test PostgreSQL), nhánh `feat/s2-03-websocket-security`.

## 1. Bài toán thực tế

Chủ nhà mở dashboard trên điện thoại; trang giữ một WebSocket để thấy đèn, khóa cửa, bình nóng lạnh đổi trạng thái ngay. Ba tình huống phải được xử lý đúng:

- Một trang web lạ (ví dụ quảng cáo độc hại) mở WebSocket tới máy chủ nhà bằng cookie của chủ nhà đang lưu trong trình duyệt. Nếu máy chủ chấp nhận, kẻ lạ biết ai đang ở nhà, cửa đang khóa hay mở. Đây là **CSWSH** — Cross-Site WebSocket Hijacking, chiếm WebSocket liên trang.
- Chủ nhà xóa tài khoản người giúp việc. Socket người đó đang mở không được tiếp tục nhận trạng thái nhà.
- Cơ sở dữ liệu chậm hoặc treo. Máy chủ không được "tạm tin" quyền cũ vô thời hạn, cũng không được tích hàng nghìn truy vấn chờ.

| Khái niệm | Giải thích ngắn | Vai trò trong S2-03 |
|---|---|---|
| Authentication (xác thực) | Trả lời "bạn là ai" | Cookie phiên `smarthome_session` qua `AuthService.authenticate_session` |
| Authorization (cấp quyền) | Trả lời "bạn được làm gì, ở nhà nào" | Membership và vai trò hiện tại qua `MembershipSource` |
| Session cookie | Cookie `HttpOnly`, `Secure`, `SameSite=Strict` chứa token ngẫu nhiên; DB chỉ lưu SHA-256 của token | Trình duyệt tự gửi khi mở WebSocket; không bao giờ đặt token trong URL |
| Origin | Header trình duyệt tự gắn, cho biết trang nào mở kết nối | Chặn CSWSH; CORS không áp dụng cho WebSocket |
| Auth lease | Quyền chỉ có hiệu lực tới một mốc trên đồng hồ đơn điệu | Lỗi DB không thành quyền vô hạn |
| Monotonic clock (đồng hồ đơn điệu) | Đồng hồ chỉ tăng, không bị chỉnh giờ hệ thống làm lùi | Deadline không bị "hồi sinh" khi giờ máy đổi |
| Revalidation (kiểm lại) | Đọc lại phiên và membership, **không** cập nhật `last_seen_at` | Phát hiện thu hồi quyền, kể cả từ CLI |
| Invalidation (vô hiệu hóa) | Đánh dấu quyền đã hết, dừng phân phối ngay | Hook sau commit và kết quả kiểm lại |

## 2. Thành phần và vị trí code

| File | Lớp / hàm chính | Trách nhiệm |
|---|---|---|
| `src/smarthome/api/security.py` | `authenticate_connection` | Dependency toàn ứng dụng nhận `HTTPConnection`; HTTP → `authenticate_request` cũ không đổi; WebSocket → cổng S2-03; loại khác → 401 `UNSUPPORTED_CONNECTION` |
| `src/smarthome/api/ws_security.py` | `authenticate_websocket`, `WsAuthService.authenticate` | Cổng trước accept: route allowlist, query, subprotocol, Origin, phiên, membership |
| `src/smarthome/api/ws_security.py` | `origin_denial`, `_well_formed_origin` | Quy tắc Origin và HTTPS/WSS trên danh sách header thô |
| `src/smarthome/api/ws_security.py` | `WsAuthorization.decision/authorize/apply/invalidate/bind/wait_closed/release` | Lease, deadline phiên, quyết định đóng, gắn với `Subscription` của hub |
| `src/smarthome/api/ws_security.py` | `RevalidationGate.run` | Tối đa 4 chạy, 64 được nhận, 1 mỗi phiên, deadline ngoài 2 s; giữ chỗ tới khi worker thật sự xong |
| `src/smarthome/api/ws_security.py` | `WsAuthService.start_due_revalidations/enforce_deadlines/session_revoked/user_sessions_revoked/user_disabled/membership_changed/stop` | Bộ lập lịch 1 s, kiểm lại 15 s, hook vô hiệu hóa, dừng khi tắt máy |
| `src/smarthome/api/ws_security.py` | `attach_authorized`, `next_authorized_frame`, `CloseDecision`, `WsAuthLimits` | Hợp đồng cho S2-04 |
| `src/smarthome/auth/service.py` | `_usable`, `authenticate_session`, `revalidate_session`, `AuthenticatedSession`, `SessionAuthorization` | Một quy tắc hiệu lực phiên dùng chung HTTP/WebSocket; kiểm lại không touch |
| `src/smarthome/auth/store.py` | `session_authorization`, `_SESSION_SELECT` | Một giao dịch: phiên theo ID nội bộ + vai trò trong các nhà; `statement_timeout` cục bộ giao dịch |
| `src/smarthome/api/routes/auth.py`, `members.py` | `logout`, `change_password`, `change_role`, `remove_member` | Gọi hook **sau** khi store trả về (đã commit) |
| `src/smarthome/api/main.py` | `create_app`, `lifespan` | `app.state.ws_auth`, `app.state.ws_routes` (rỗng), bind/start/stop |
| `src/smarthome/realtime/limits.py` | `CloseReason.AUTH_REVOKED` (4401), `AUTH_UNAVAILABLE` (1011) | Lý do đóng trung lập transport cho subscription bị thu hồi quyền |

`AUTHENTICATED_WS_ROUTES` hiện **rỗng**: không có route WebSocket sản xuất nào. Test dùng route cô lập `/api/v1/homes/{home_id}/ws-auth-fixture`, thêm vào `app.state.ws_routes` chỉ trong test. Không thêm JWT, OAuth, token trong query hay danh tính sản xuất mới.

## 3. Luồng xác thực và nhận vào hub

```mermaid
sequenceDiagram
    autonumber
    participant B as Trình duyệt
    participant D as authenticate_connection
    participant W as WsAuthService
    participant A as AuthService
    participant M as MembershipSource
    participant H as EventHub (S2-04 gọi)
    B->>D: HTTP Upgrade, Cookie, Origin, Sec-WebSocket-Protocol
    D->>D: scope websocket, route nằm trong ws_routes?
    D->>W: authenticate(websocket, home_id)
    W->>W: không query, có smarthome.realtime.v1, đúng một Origin khớp tuyệt đối, WSS ngoài local/test
    W->>A: authenticate_session(cookie)
    A-->>W: Principal, hạn tuyệt đối, hạn nhàn rỗi
    W->>M: get(home_id, user_id)
    M-->>W: vai trò hiện tại hoặc không có
    alt bất kỳ bước nào thất bại
        W-->>B: đóng trước accept (client thấy HTTP 403), log chỉ mã lý do
    else hợp lệ
        W-->>D: WsAuthorization (lease 30 s, session_key mờ)
        D-->>B: route accept với subprotocol
        Note over H: S2-04: authorize, attach, authorize lại, gửi snapshot
    end
```
*Hình 1. Xác thực và nhận vào trước accept. Route chỉ đọc `get_ws_authorization`, không xác thực lần hai.*

Vì sao không dùng lại dependency HTTP: `authenticate_request` nhận `Request`, đọc `request.method` và kiểm CSRF cho phương thức ghi; với WebSocket không có method hay body, dùng nguyên sẽ hoặc lỗi kiểu, hoặc vô tình bỏ qua kiểm tra. Cổng mới dispatch theo `scope["type"]`, nên một route WebSocket thêm sau này vẫn bị chặn nếu chưa nằm trong `ws_routes` (default-deny), còn danh sách route HTTP công khai `PUBLIC_ROUTES` giữ nguyên ba mục.

`session_key` gửi cho `EventHub.attach` là HMAC-SHA-256 của ID phiên với một khóa ngẫu nhiên sinh mỗi tiến trình. Nó đủ để tính quota 4 kết nối/phiên nhưng không suy ngược được ID phiên, không trùng giữa hai lần khởi động. ID phiên chỉ nằm trong `WsSubject.session_id` (ẩn khỏi `repr`), không lên wire, không vào log.

## 4. Origin và chống CSWSH

| Đầu vào | Kết quả | Mã lý do |
|---|---|---|
| Thiếu `Origin` | Từ chối | `ORIGIN_MISSING` |
| `Origin: null` (iframe sandbox, file://) | Từ chối | `ORIGIN_NULL` |
| Hai header `Origin`, kể cả giống nhau | Từ chối | `ORIGIN_DUPLICATE` |
| Giá trị có dấu phẩy, khoảng trắng, path, user info, cổng sai định dạng, `*` | Từ chối | `ORIGIN_INVALID` |
| Danh sách cho phép rỗng (kể cả local/test) | Từ chối | `ORIGIN_NOT_CONFIGURED` |
| Khác scheme, host, port hoặc khác chữ hoa/thường so với danh sách | Từ chối | `ORIGIN_FORBIDDEN` |
| Ngoài local/test mà origin không phải `https://` hoặc kết nối không phải `wss` | Từ chối | `INSECURE_TRANSPORT` |
| Đúng một origin, khớp tuyệt đối | Cho qua bước tiếp theo | — |

Khác với HTTP, cổng WebSocket **không** lấy origin từ `Host` khi danh sách rỗng: header `Host` do client gửi và dễ giả, nên local/test cũng phải đặt `SMARTHOME_ALLOWED_ORIGINS` (xem `.env.example`). Scheme kết nối lấy từ ASGI scope; header forwarded chỉ được tin khi `ProxyHeadersMiddleware` bật cho proxy trong `SMARTHOME_TRUSTED_PROXY_IPS`. Test socket thật cho thấy triển khai `websockets-sansio` của uvicorn đã tự trả 400 khi có hai `Origin`, còn triển khai `websockets` cũ chuyển cả hai vào ứng dụng — cổng S2-03 vẫn chặn (403), nên an toàn không phụ thuộc lựa chọn thư viện.

## 5. Lease, deadline và kiểm lại định kỳ

```mermaid
sequenceDiagram
    autonumber
    participant S as Bộ lập lịch (mỗi 1 s)
    participant L as WsAuthorization
    participant G as RevalidationGate
    participant DB as PostgreSQL
    S->>L: enforce_deadlines (hạn phiên, lease)
    S->>S: gom các kết nối đến hạn 15 s theo session_key
    S->>G: run(session_key, đọc phiên + vai trò)
    alt phiên đó đã có truy vấn đang chạy
        G-->>S: RevalidationInFlightError, không tạo truy vấn mới, lease không được gia hạn
    else được nhận
        G->>DB: session_authorization, statement_timeout 1000 ms, không touch last_seen_at
        DB-->>G: phiên, hạn, vai trò từng nhà
        G-->>L: apply(kết quả, mốc bắt đầu kiểm)
        L->>L: hợp lệ và cùng vai trò: lease = bắt đầu + 30 s, lần kiểm sau = bắt đầu + 15 s
        L->>L: phiên hết, mất membership, đổi vai trò: đóng 4401
    end
```
*Hình 2. Kiểm lại định kỳ. Lease tính từ lúc **bắt đầu** kiểm, nên thời gian chờ DB không bao giờ cộng thêm vào quyền.*

Các quy tắc thời gian:

- Lease ban đầu 30 s từ lúc bắt tay; lần kiểm đầu sau 15 s. Kiểm thành công đặt lease mới tại `started + 30 s`, không lùi lease đã có.
- Hạn tuyệt đối (`expires_at`) và hạn nhàn rỗi (`last_seen_at + 7 ngày`) được đổi sang mốc đơn điệu tại thời điểm biết chúng. `decision()` so mốc hiện tại mỗi lần gọi, nên khi tới hạn là từ chối **ngay**, không chờ chu kỳ 15 s. Lùi giờ hệ thống không làm quyền sống lại (`test_absolute_and_idle_deadlines_close_immediately_with_4401`).
- Sự kiện server và heartbeat không phải hoạt động người dùng: `revalidate_session` chỉ đọc. Hoạt động HTTP hợp lệ vẫn touch như Sprint 1 (tối đa mỗi 5 phút), và lần kiểm sau thấy hạn nhàn rỗi mới (`test_revalidation_never_touches_last_seen_but_observes_http_activity`).
- Đổi vai trò, kể cả nâng quyền, đều đóng 4401 `ROLE_CHANGED`: client kết nối lại để nhận ngữ cảnh theo vai trò hiện tại. Không đổi quy tắc RBAC sản phẩm.

| Tình huống | Quyết định | Mã đóng dự kiến cho S2-04 |
|---|---|---|
| Phiên bị thu hồi/không còn, user bị vô hiệu hóa | `SESSION_INVALID` / `SESSION_REVOKED` / `USER_DISABLED` | 4401 |
| Mất membership / đổi vai trò / hook membership | `MEMBERSHIP_REVOKED` / `ROLE_CHANGED` / `MEMBERSHIP_CHANGED` | 4401 |
| Hạn tuyệt đối hoặc nhàn rỗi | `SESSION_EXPIRED` | 4401 |
| Lease hết vì không kiểm lại được | `AUTH_LEASE_EXPIRED` | 1011 |
| DB lỗi / quá deadline ngoài / quá tải | `AUTH_REVALIDATION_FAILED` / `_TIMEOUT` / `_OVERLOADED` | 1011 |
| Tắt máy | `SHUTDOWN` | 1001 |

4401 nghĩa là "quyền không còn hợp lệ, hãy kiểm phiên qua REST"; 1011 nghĩa là "máy chủ không xác nhận được quyền lúc này". Phân biệt hai loại giúp client không bắt người dùng đăng nhập lại chỉ vì DB chậm. Thời điểm đóng socket thật chưa được đo: chưa có transport.

## 6. Thu hồi quyền sau commit

```mermaid
sequenceDiagram
    autonumber
    participant O as Chủ nhà (REST)
    participant R as members.remove_member
    participant DB as PostgreSQL
    participant W as WsAuthService
    participant L as WsAuthorization (người bị xóa)
    participant Q as Subscription (hub)
    O->>R: DELETE /homes/{home}/members/{user}
    R->>DB: một giao dịch, khóa nhà, xóa membership, ghi audit
    alt giao dịch lỗi (ví dụ LAST_OWNER) hoặc rollback
        DB-->>R: lỗi, không có thay đổi
        R-->>O: 409, không gọi hook, socket vẫn mở
    else commit thành công
        DB-->>R: OK
        R->>W: membership_changed(home, user)
        W->>L: invalidate 4401 MEMBERSHIP_CHANGED
        L->>Q: close(AUTH_REVOKED), bỏ queue, không frame mới
        R-->>O: 204
    end
    Note over W,DB: Thay đổi qua CLI hoặc SQL không đi qua hook, được phát hiện ở lần kiểm lại trong tối đa 15 s + 2 s
```
*Hình 3. Hook chỉ chạy khi store đã trả về, tức giao dịch đã commit. Thay đổi bị rollback không bao giờ thu hồi nhầm.*

| Thay đổi | Đường đi | Hook |
|---|---|---|
| Đăng xuất | `POST /api/v1/auth/logout` | `session_revoked(session_id)` |
| Đổi mật khẩu | `POST /api/v1/auth/password` (thu hồi phiên khác) | `user_sessions_revoked(user_id, keep_session_id=hiện tại)` |
| Đổi vai trò | `PATCH /homes/{home}/members/{user}` | `membership_changed(home, user)` |
| Xóa thành viên | `DELETE /homes/{home}/members/{user}` | `membership_changed(home, user)` |
| Vô hiệu hóa user, đặt mật khẩu qua CLI, sửa SQL | `python -m smarthome.auth ...` ngoài tiến trình | Không có hook; kiểm lại định kỳ phát hiện. `user_disabled(user_id)` có sẵn cho đường đi trong tiến trình sau này |

Registry là bộ nhớ trong tiến trình, đúng với ADR 0001 (một instance). Nhiều instance cần cơ chế bền hoặc broker — ngoài phạm vi.

## 7. Timeout DB, hủy coroutine và worker có trần

```mermaid
flowchart TD
    A["Kiểm lại đến hạn"] --> B{"Phiên đã có truy vấn đang chạy?"}
    B -->|"có"| C["Không tạo truy vấn mới, lease giữ nguyên mốc cũ"]
    B -->|"không"| D{"Đã nhận 64 việc?"}
    D -->|"có"| E["AUTH_REVALIDATION_OVERLOADED, đóng 1011"]
    D -->|"không"| F["Nhận việc, chờ slot (tối đa 4 chạy)"]
    F --> G["Worker thread chạy truy vấn, statement_timeout 1000 ms"]
    G --> H{"Xong trong 2 s?"}
    H -->|"có, hợp lệ"| I["Gia hạn lease từ mốc bắt đầu"]
    H -->|"có, lỗi DB hoặc QueryCanceled"| J["AUTH_REVALIDATION_FAILED, đóng 1011"]
    H -->|"không"| K["AUTH_REVALIDATION_TIMEOUT, đóng 1011"]
    K --> L["Worker vẫn giữ slot tới khi thread thật sự xong"]
    C --> M{"Lease hết?"}
    M -->|"có"| N["AUTH_LEASE_EXPIRED, đóng 1011"]
```
*Hình 4. Timeout và fail-closed. Không có nhánh nào cho quyền tiếp tục khi chưa chứng minh được.*

`PgConnection` chạy psycopg đồng bộ trong `asyncio.to_thread` với một khóa luồng. Hủy coroutine đang `await` **không** dừng thread: truy vấn vẫn chạy hoặc vẫn chờ khóa. Vì vậy `RevalidationGate`:

- tính một việc là "đã nhận" từ lúc nhận tới khi task bên trong **kết thúc thật** (`add_done_callback`), không phải khi người gọi bỏ cuộc;
- khi quá deadline 2 s, chỉ hủy task nếu nó còn chờ slot (chưa có thread nào); task đã chạy thì để chạy tiếp và giữ slot;
- từ chối ngay việc thứ 65 thay vì xếp hàng vô hạn, và không bao giờ có hai truy vấn cho cùng một phiên.

`statement_timeout` (đặt bằng `set_config(..., true)`, chỉ trong giao dịch) cho PostgreSQL tự hủy câu lệnh bị khóa hoặc chậm. Nó không giúp khi thread còn đang chờ khóa `PgConnection` (chưa có câu lệnh nào chạy); trường hợp đó do deadline ngoài và lease xử lý (`test_stuck_worker_fails_closed_and_keeps_capacity_until_it_finishes`). Đây là cùng bài học R4 của Sprint 1 về hủy Argon2.

## 8. Ranh giới với Event Hub (bàn giao S2-04)

`attach_authorized(hub, authorization)` gọi `authorize()`, rồi `hub.attach(home_id, session_key)` (đồng bộ: snapshot và đăng ký cùng một bước), rồi `authorize()` lần nữa; thất bại thì `release()` ngay, không để quota treo. Sau đó `bind` gắn subscription vào authorization: khi quyền bị vô hiệu hóa, subscription đóng với `CloseReason.AUTH_REVOKED` hoặc `AUTH_UNAVAILABLE`, queue bị bỏ, `begin_delivery` ném `SubscriptionClosedError`. Quota hub giữ nguyên 64 toàn cục / 32 mỗi nhà / 4 mỗi phiên (`test_event_hub_session_quota_uses_the_opaque_session_key`).

Trình tự S2-04 phải theo:

1. Cổng S2-03 chạy trước route (đã có). Route `accept(subprotocol=SUBPROTOCOL)`.
2. Sau mỗi `await` (accept, gửi), gọi `authorization.authorize()` trước khi làm tiếp.
3. `attach_authorized` → gọi `authorize()` **ngay trước** gửi `Attachment.frame` (snapshot).
4. Vòng gửi duy nhất: `await sub.wait()` → `next_authorized_frame(authorization, sub)` → gửi có timeout → `sub.complete_delivery()`.
5. Song song chờ `authorization.wait_closed()` để đóng đúng mã (`CloseDecision.code`), kể cả khi tới deadline mà không có sự kiện.
6. `finally`: `sub.release()` và `authorization.release()` (cả hai idempotent).

## 9. F4–F7: phát hiện review S2-02 và cách xử lý

### F4 — Race giữa xác nhận và hết hạn (HIGH, đã sửa)

**Tái hiện có kiểm soát.** Lệnh bình nóng lạnh của thành viên chờ chủ nhà duyệt. Chủ nhà bấm duyệt; `store.claim` commit `requested` nhưng coroutine `confirm()` còn treo ở `await` (với PostgreSQL là thread). Đúng lúc đó TTL 120 s trôi qua, bộ lập lịch S2-02 gọi `expire_due_confirmations`; bản ghi runtime vẫn là `awaiting_confirmation` nên `_finish(EXPIRED)` chạy và `save` **ghi đè vô điều kiện** lên claim. Khi `confirm()` chạy tiếp, nó đặt lại `requested`, đưa bản ghi trở lại `_active` và gửi lệnh tới thiết bị. Chạy kịch bản này trên main `73d672a` cho kết quả: runtime `expired` rồi bị hồi sinh, audit có **cả** `command.expired` và `confirmation.approved`, thiết bị vẫn nhận lệnh. Trên nhánh này: một bên thắng, audit không có `command.expired`, thiết bị nhận đúng một lệnh.

**Cách sửa (hẹp, không viết lại kiến trúc).**

| Cơ chế | Ở đâu | Tác dụng |
|---|---|---|
| Guard theo lệnh `_deciding` | `ControlService._claim`, `_expire_if_due` | Ai giữ guard người đó quyết định; bên kia lùi. `confirm()` kiểm lại trạng thái và guard sau mọi `await` |
| Ghi bền có điều kiện | `CommandStore.save(record, expected=...)` (memory + PostgreSQL) | Hết hạn chỉ ghi khi DB còn `awaiting_confirmation`; một câu `UPDATE ... WHERE`, không đọc-rồi-ghi |
| Không hồi sinh trạng thái cuối | `save` từ chối ghi đè trạng thái cuối bằng trạng thái khác (`StaleRecordError`) | Bản ghi runtime cũ không thể sống lại; ghi lại cùng trạng thái cuối vẫn được (đối soát) |
| Hủy không bỏ rơi việc ghi | `asyncio.shield` + `add_done_callback` | Người gọi bị hủy thì guard giữ tới khi ghi xong; claim đã thắng mà người gọi bị hủy → `CANCELLED` lý do `CONFIRMATION_INTERRUPTED`, không gửi lệnh |
| Lỗi DB khi claim | `StoreUnavailableError`, không gửi | Kết quả không rõ thì fail-closed; lần hết hạn sau thấy DB đã khác thì nhường cho DB (`_defer_to_durable`: bỏ khỏi runtime, reset stream) |
| Lỗi DB khi hết hạn | Runtime vẫn `EXPIRED`, ghi nhớ chưa lưu, `STORAGE_DEGRADED` | Claim vốn có điều kiện theo mốc hết hạn nên không thể thắng sau đó |

Quyền người yêu cầu và người duyệt giữ nguyên: claim chỉ là bước tranh chấp, policy vẫn chạy lại với vai trò hiện tại của người yêu cầu (`test_f4_requester_reauthorization_still_applies_after_a_won_claim`). **Đính chính (S2-04, F11):** ở commit S2-03, người duyệt chỉ được kiểm **trước** claim; việc kiểm lại người duyệt sau claim được bổ sung ở commit `609c8dd` (`tests/unit/test_s2_foundation_f11.py`).

### F5 — Trần projection cứng (MEDIUM, đã sửa)

`HomeProjection` trước đây chỉ kiểm số lượng khi dựng `SnapshotData`, nên lệnh thứ 501 vẫn được thêm vào bộ nhớ. Nay `apply_device`/`apply_command` và constructor kiểm trần tại lúc thay đổi: 200 thiết bị, 500 lệnh đang hoạt động; cảnh báo vốn đã có trần 127 + `ALERT_LIMIT` = 128; trần mỗi capability (32 capability/thiết bị) và trần byte (64 KiB/sự kiện, 1 MiB/snapshot) giữ nguyên ở DTO và hub. Vượt trần → `ProjectionCapacityError`, nhà vào `UNAVAILABLE` lý do `PROJECTION_CAPACITY`, subscriber đóng `STREAM_RESET`, attach bị từ chối; **không cắt bớt** dữ liệu. Mỗi lần thử dựng lại trước hết chỉ đếm (`active_command_count`) nên không lặp dựng lại tốn kém; khi số lệnh về ≤ 500, `check()` dựng lại và nhận kết nối bình thường. Trần projection khác với giữ lệnh trong DB (90 ngày) và quy tắc nghiệp vụ (một lệnh đang chạy mỗi capability).

### F6 — Sức khỏe lưu trữ và kết quả chưa lưu (MEDIUM, đã sửa)

Trước đây ghi thành công lệnh B làm `STORAGE_DEGRADED` biến mất dù kết quả lệnh A vẫn chưa lưu. Nay cảnh báo được **dẫn xuất** từ tập kết quả chưa lưu của nhà (`_refresh_storage_health`): còn một kết quả chưa lưu là còn cảnh báo. `RealtimeService.tick` thử ghi lại theo back-off 5 s (`ControlService.reconcile_unsaved`, mỗi lượt tối đa 16, dừng ở lỗi đầu tiên). Việc này chỉ ghi lại kết quả runtime đã có, **không gửi lại lệnh thiết bị** (`test_f6_reconcile_never_resends_device_commands`). Khi theo dõi vượt 1024 mục, cảnh báo giữ tới khi khởi động lại vì không còn biết kết quả nào bị thiếu; `durable_state_uncertain` vẫn chặn hydrate như S2-02.

### F7 — Hủy lần gửi đang diễn ra (theo dõi cho S2-04, chưa triển khai)

Khi quyền bị vô hiệu hóa, hub đã bỏ queue và chặn `begin_delivery` mới, nhưng một `send` đã bắt đầu có thể vẫn đang ghi ra socket. Hợp đồng transport S2-04 phải bảo đảm:

| Yêu cầu | Cách đáp ứng dự kiến |
|---|---|
| Không frame mới sau invalidation | `next_authorized_frame` trước mỗi frame; subscription đã đóng thì ném lỗi |
| Timeout gửi có trần | 2 s theo LLD; quá hạn đóng 1013 |
| Hủy và dọn sender | Chờ `wait_closed()` song song; khi có quyết định thì hủy sender, đóng socket với `CloseDecision.code` |
| Kiểm quyền và generation trước giao | `authorize()` rồi `begin_delivery()` (kiểm capture generation) |
| Giải phóng idempotent | `sub.release()` và `authorization.release()` trong `finally` |
| Không hứa thu hồi dữ liệu | Frame đã ghi ra mạng trước invalidation không thu hồi được; LLD §5 đã ghi giới hạn này |

F2 và F3 (connectivity độc lập, thu hồi profile) vẫn là việc của IoT ở S2-07/S2-09, không đổi trong lượt này.

## 10. Kiểm thử và bằng chứng

| Nhóm | Test tiêu biểu (file) | Chứng minh |
|---|---|---|
| HTTP không đổi, default-deny | `test_http_behaviour_and_public_allowlist_are_unchanged`, `test_unsupported_connection_scope_is_denied`, `test_websocket_route_outside_the_allowlist_is_refused_before_accept` (`tests/unit/test_s2_ws_security.py`) | `PUBLIC_ROUTES` ba mục; scope lạ bị từ chối; WS ngoài allowlist bị đóng 1008 trước accept |
| Origin, subprotocol, query | `test_origin_rules_table`, `test_https_and_wss_are_required_outside_local_test`, `test_handshake_refusals`, `test_query_string_and_cross_home_are_refused` | Thiếu/null/trùng/lạ/sai định dạng, không dùng Host, HTTPS/WSS ngoài local/test |
| Socket thật | `tests/integration/test_s2_ws_protocol.py` (uvicorn `websockets` và `websockets-sansio`) | Bắt tay thật, subprotocol được chọn, hai `Origin` bị từ chối trước accept |
| Phiên thật PostgreSQL | `tests/integration/test_s2_ws_auth_pg.py` | owner/member/guest, khác nhà, không cookie, token giả, phiên đã thu hồi, đổi mật khẩu, xóa thành viên, đổi vai trò, rollback `LAST_OWNER`, CLI disable, SQL đổi vai trò, lease hết |
| Không touch, hết hạn | `test_revalidation_never_touches_last_seen_but_observes_http_activity`, `test_revalidation_enforces_idle_absolute_revocation_and_disable` | `last_seen_at` không đổi sau nhiều lần kiểm; hoạt động HTTP được thấy; idle/absolute/revoke |
| Lease, deadline | `test_lease_expires_after_30_s_without_a_successful_check`, `test_successful_revalidation_extends_from_when_the_check_started`, `test_scheduler_pass_revalidates_once_per_session_and_never_while_pending` | Lease tính từ mốc bắt đầu; truy vấn đang chờ không gia hạn; kết quả muộn không hồi sinh |
| Worker có trần | `test_gate_bounds_concurrency_pending_and_per_session_work`, `test_timed_out_worker_thread_keeps_capacity_until_it_really_finishes`, `test_cancelled_caller_does_not_release_a_running_worker`, `test_statement_timeout_cancels_a_blocked_lookup`, `test_stuck_worker_fails_closed_and_keeps_capacity_until_it_finishes` | 4/64/1 mỗi phiên, thread thật giữ slot, `LOCK TABLE` thật bị hủy bởi `statement_timeout` |
| Bí mật | `test_database_failure_and_timeout_close_with_1011_without_secrets`, `test_no_raw_secrets_in_logs_or_context` | Log chỉ có mã và tên lớp lỗi; không token, ID phiên, CSRF |
| Hub | `test_event_hub_session_quota_uses_the_opaque_session_key`, `test_invalidation_stops_hub_delivery_and_maps_to_close_codes` | Quota phiên, đóng `AUTH_REVOKED`, không frame sau thu hồi |
| F4 | `tests/unit/test_s2_foundation_followups.py::test_f4_*`, `tests/integration/test_s2_foundation_pg.py` (memory + PostgreSQL) | Mọi thứ tự chen claim/hết hạn/ghi bền, hủy, lỗi DB |
| F5, F6 | `test_f5_*`, `test_f6_*` | Biên 200/500/128, phục hồi, không dựng lại tốn kém; A lỗi rồi B thành công, nhiều kết quả chưa lưu, đối soát, tràn theo dõi |

Kết quả chạy thật được ghi ở [báo cáo QA Sprint 2](../../reports/sprint-02/QUALITY_REPORT.md). Hai test S2-02 cũ đã được cập nhật vì chúng mã hóa đúng hành vi sai mà F5/F6 sửa (snapshot vượt trần nay bị chặn sớm hơn; cảnh báo lưu trữ không còn tự hết khi lệnh khác ghi thành công) — đây là siết chặt, không nới test.

**Phân biệt mức độ bằng chứng.** Test fixture chứng minh cổng, lease, hook và giới hạn. Chúng **không** chứng minh thời điểm đóng socket thật, ping/pong, proxy, hay trễ ≤ 30 s dưới tải: đó là S2-04 (transport) và S2-11 (đo). AC-08-7/8 vì vậy ở trạng thái "đã triển khai phần auth, xác minh bằng fixture", chưa nghiệm thu.

## 11. Giới hạn còn lại

- Chưa có route stream sản xuất; `AUTHENTICATED_WS_ROUTES` rỗng.
- Thay đổi qua CLI/SQL có cửa sổ tối đa khoảng 15 s + 2 s (chu kỳ + deadline DB) trước khi bị phát hiện, trong trần 30 s của LLD; frame đã gửi không thu hồi được.
- Giới hạn bắt tay đồng thời (16, 5 s) và tần suất bắt tay theo IP trong LLD §6 chưa triển khai: thuộc transport S2-04. Registry đã có trần 64 authorization.
- Kiểm lại dùng chung `PgConnection` của auth (một kết nối, một khóa): khi đăng nhập dồn dập, kiểm lại có thể chờ khóa và đóng 1011 theo lease. Chấp nhận cho pilot một nhà; đo ở S2-11.
- Registry trong tiến trình: hợp với một instance (ADR 0001), không dùng cho nhiều instance.
- Hằng số `WsAuthLimits` chưa có biến môi trường `SMARTHOME_REALTIME_*`; S2-04 quyết định khi thêm transport.
- F7 chỉ là hợp đồng; F2/F3 mở cho S2-07/S2-09.

## 12. Câu hỏi tự kiểm tra và bài tập

1. Vì sao CORS không chặn được CSWSH, còn kiểm `Origin` thì chặn được? Nếu trình duyệt gửi `Origin: null`, trang nào có thể đang mở kết nối?
2. Tại sao cổng WebSocket không lấy origin từ `Host` như HTTP local làm? Viết một yêu cầu giả `Host` để thấy rủi ro.
3. Lease được gia hạn từ `started` chứ không phải lúc truy vấn trả về. Vẽ dòng thời gian khi truy vấn mất 1,9 s và giải thích quyền "thừa" sẽ là bao nhiêu nếu dùng mốc trả về.
4. Hủy một coroutine đang `await asyncio.to_thread(...)` có dừng câu lệnh SQL không? `statement_timeout` giúp được ở trường hợp nào và không giúp ở trường hợp nào?
5. Trong F4, vì sao chỉ thêm `WHERE status = ...` cho lần hết hạn là chưa đủ, mà cần thêm guard runtime?
6. Bài tập: trong `tests/unit/test_s2_ws_security.py`, viết test cho hai kết nối cùng phiên ở hai nhà, xóa membership ở một nhà và chứng minh kết nối nhà còn lại vẫn mở.
7. Bài tập: chạy `test_f4_claim_committed_then_scheduler_expiry_cannot_overwrite_or_revive` trên commit `73d672a` (bỏ phần import mới) để thấy audit có cả `command.expired` lẫn `confirmation.approved`.
8. Bài tập: đặt `UNSAVED_LIMIT = 2`, tạo ba kết quả lưu lỗi và giải thích vì sao `STORAGE_DEGRADED` không được phép tự hết sau khi đối soát hai mục.

## 13. Bước tiếp theo

S2-04 thêm `api/routes/stream.py` vào `AUTHENTICATED_WS_ROUTES`, cài sender/receiver theo §8 và F7, send timeout 2 s, ping/pong, giới hạn bắt tay, và kiểm mã đóng 4401/1011/1012/1013 trên uvicorn thật. Sau đó S2-11 đo M-08. Liên kết: [LLD P0-08 §5](../03_architecture/lld/P0-08_REALTIME_WEBSOCKET.md#5-xác-thực-và-phân-quyền-suốt-kết-nối), [ADR 0005](../03_architecture/adr/0005-session-auth-csrf.md), [ADR 0007](../03_architecture/adr/0007-realtime-websocket-per-home.md), [hồ sơ S2-02](S2-02_REALTIME_EVENT_HUB.md), [nghiệm thu Sprint 2](../08_quality_assurance/SPRINT2_ACCEPTANCE.md).

## Cập nhật S2-10: kiểm thử cách ly và phân quyền

Kiểm thử cách ly nhà qua WebSocket thật: `tests/integration/test_s2_09_cross_home_ws.py`. Thu hồi quyền người phê duyệt trong HA: `tests/integration/test_s2_10_approver_authority_ha.py`. Chi tiết: [S2-10](../08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md) mục 10–11.
