# S2-05 — Vòng đời gateway có quản lý và khởi động an toàn, cùng các sửa lỗi F12–F13

> **Tóm tắt — 2026-12-06.** S2-05 tách phần *vòng đời* của gateway (`start`/`wait_ready`/`stop`) khỏi phần *điều khiển* (`send`/`subscribe`). Mọi instance gateway giờ có một chủ sở hữu duy nhất là `GatewaySupervisor`. Supervisor dựng gateway theo `gateway_connections.kind` trong cơ sở dữ liệu, không bao giờ theo `SMARTHOME_DEVICE_GATEWAY`. Nó khởi động tối đa 4 gateway cùng lúc trong **một** ngân sách đồng bộ chung 30 giây, và chỉ cho gửi lệnh tới gateway đang `READY`/`DEGRADED`. Gateway Home Assistant được kiểm cấu hình đầy đủ: URL, danh sách host/port và mạng cho phép, TLS, tham chiếu secret chính xác, token có mặt. Sau đó khởi động **từ chối có chủ đích** với `ADAPTER_NOT_IMPLEMENTED`, vì client giao thức thuộc S2-06. Không bao giờ quay về simulator. Simulator có vòng đời thật: đồng bộ trạng thái mô phỏng ban đầu, tự sở hữu các task báo cáo trễ, và không phát báo cáo nào sau khi dừng. Hai lỗi vòng đời đã được tái hiện bằng test trên code cũ rồi sửa. **F12**: mở ConfigStore thất bại thì CommandStore đã mở bị bỏ quên. **F13**: store PostgreSQL đóng kết nối ngay dưới câu lệnh của worker thread còn chạy, và một callback muộn sau khi đóng lại âm thầm mở kết nối mới. Chưa có kết nối Home Assistant thật, chưa có kiểm thử phần cứng. P0 vẫn **7/18**; AC-08-6/8 PARTIAL; M-07-1, M-08-1/2/3, M-09 và HA Level B/C vẫn chờ. Baseline: main `e7bfe458d93d888e93ea266935011e92bcb0d868` (PR #9 và PR #10 đã merge, [CI main 47628150002](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47628150002), 819 test PostgreSQL), nhánh `feat/s2-05-gateway-lifecycle`.

## 1. Gateway là gì và vì sao cần vòng đời

**Gateway** là lớp chuyển lệnh nội bộ ("bật đèn phòng khách") thành giao thức của thiết bị, rồi đổi báo cáo của thiết bị thành `StateReport`. Hiện có simulator; Home Assistant (HA) là gateway thật đầu tiên dự kiến cho S2-06.

Trước S2-05, `bootstrap.py` tự tạo `SimulatorGateway` trong một vòng lặp, gửi trạng thái ban đầu và không có khái niệm "gateway đã sẵn sàng chưa", "dừng gateway thế nào". Với simulator điều đó tạm chấp nhận được. Với HA thì không, vì HA có kết nối mạng, xác thực bằng token, đồng bộ snapshot, có thể mất mạng, sai token, hoặc treo khi tắt máy. Nếu không có chủ sở hữu rõ ràng, task kết nối có thể chạy tiếp sau khi store đã đóng, hoặc lệnh có thể được gửi tới gateway chưa đồng bộ.

| Câu hỏi | Trước S2-05 | Sau S2-05 |
|---|---|---|
| Ai tạo gateway? | Vòng lặp trong `build_control` | `GatewaySupervisor.build()` qua factory theo `kind` trong DB |
| Gateway bị tắt (`enabled=false`)? | Không xét | Không dựng instance, không đọc secret, không mở mạng; thiết bị offline |
| Khi nào được gửi lệnh? | Luôn luôn | Chỉ khi gateway `READY` hoặc `DEGRADED`; nếu không thì `GATEWAY_UNAVAILABLE`, chưa ghi gì, chưa gửi gì |
| HA bật | `StartupError` "not implemented" | Kiểm toàn bộ cấu hình, rồi `ADAPTER_NOT_IMPLEMENTED` (fail-closed, không fallback) |
| Dừng | Không có | `stop_all()` đúng một lần, join task, có thời hạn |

## 2. `DeviceGateway` và `ManagedGateway`

| Giao diện | File | Phương thức | Ai gọi |
|---|---|---|---|
| `DeviceGateway` (giữ nguyên) | `src/smarthome/gateway/base.py` | `send(device, kind, value, correlation_id)`, `subscribe(listener)` | Chỉ `ControlService` |
| `ManagedGateway` (mới) | `src/smarthome/gateway/lifecycle.py` | `start()`, `wait_ready(timeout)`, `stop()`, thuộc tính `gateway_id`, `lifecycle` | Chỉ `GatewaySupervisor` |

`ControlService` và mô hình domain không biết gì về HA hay về vòng đời: chúng vẫn chỉ thấy `send`/`subscribe`. Cổng duy nhất `ControlService` nhận thêm là một hàm `gateway_available(gateway_id) -> bool` do supervisor cung cấp.

## 3. Trạng thái vòng đời

`GatewayLifecycle.transition()` chỉ cho phép các bước chuyển trong bảng `ALLOWED_TRANSITIONS`. Một adapter **không thể** báo `READY` mà không qua `SNAPSHOTTING`: test `test_ready_cannot_be_reported_without_synchronization` chứng minh điều đó. Tên trạng thái theo LLD P0-09 §3. "Đang đồng bộ" là `SNAPSHOTTING`, "offline" là `BACKOFF`.

```mermaid
stateDiagram-v2
    [*] --> DISABLED: enabled=false (không dựng instance)
    [*] --> INACTIVE: build()
    INACTIVE --> STARTING: start()
    INACTIVE --> STOPPED: stop() trước khi start
    STARTING --> CONNECTING: gateway có mạng (HA, S2-06)
    STARTING --> SNAPSHOTTING: simulator (không có mạng)
    STARTING --> STOPPED: cấu hình không an toàn
    CONNECTING --> AUTHENTICATING
    CONNECTING --> BACKOFF: lỗi mạng hoặc timeout
    AUTHENTICATING --> SUBSCRIBING
    AUTHENTICATING --> AUTH_FAILED: token bị từ chối
    AUTHENTICATING --> BACKOFF
    SUBSCRIBING --> SNAPSHOTTING
    SUBSCRIBING --> AUTH_FAILED
    SUBSCRIBING --> BACKOFF
    SNAPSHOTTING --> READY: đồng bộ xong
    SNAPSHOTTING --> DEGRADED: một số thiết bị chưa dùng được
    SNAPSHOTTING --> BACKOFF
    READY --> DEGRADED
    DEGRADED --> READY
    READY --> BACKOFF: mất kết nối
    DEGRADED --> BACKOFF
    BACKOFF --> CONNECTING: thử lại
    READY --> STOPPING: stop()
    BACKOFF --> STOPPING: stop()
    AUTH_FAILED --> STOPPING: stop()
    STOPPING --> STOPPED
    STOPPED --> [*]
```
*Hình 1. Trạng thái gateway. Mọi trạng thái đang hoạt động (STARTING tới AUTH_FAILED) đều chuyển được sang STOPPING; sơ đồ lược bớt mũi tên cho dễ đọc. AUTH_FAILED không tự thử lại; STOPPED và DISABLED là trạng thái cuối.*

| Trạng thái | Nhận lệnh? | Ý nghĩa |
|---|---|---|
| `DISABLED` | Không | Vận hành tắt gateway trong DB; không secret, không mạng, thiết bị offline, không có cảnh báo lỗi |
| `INACTIVE` | Không | Đã dựng, chưa start (ControlService vừa đăng ký listener) |
| `STARTING`…`SNAPSHOTTING` | Không | Đang kết nối/xác thực/đồng bộ |
| `READY` / `DEGRADED` | Có | Đã đồng bộ; `DEGRADED` nghĩa là một phần thiết bị chưa dùng được |
| `BACKOFF` | Không | Offline, chờ thử lại; thiết bị offline, cảnh báo `GATEWAY_OFFLINE` |
| `AUTH_FAILED` | Không | Token bị từ chối; lúc khởi động thì dừng ứng dụng, lúc đang chạy thì không retry |
| `STOPPING` / `STOPPED` | Không | Đang dừng / đã dừng |

Mã lỗi cố định (`GatewayFailure`): `CONFIG_INVALID`, `GATEWAY_ID_REUSED`, `SECRET_REF_UNSUPPORTED`, `SECRET_MISSING`, `SECRET_SHARED`, `URL_REJECTED`, `TLS_CONFIG_INVALID`, `ADAPTER_NOT_IMPLEMENTED`, `AUTH_INVALID`, `NETWORK_UNAVAILABLE`, `SYNC_TIMEOUT`, `START_FAILED`, `STOP_TIMEOUT`. Thông báo lỗi chỉ chứa mã gateway và mã lỗi, không bao giờ chứa token hay mật khẩu trong URL.

## 4. Factory và supervisor

**Factory** (`src/smarthome/gateway/factory.py`) là hàm `(GatewayConnection, devices, GatewayContext) -> ManagedGateway`, chọn theo `kind`:

- `simulator_factory`: dựng `SimulatorGateway(gateway_id=conn.id, initial_state=...)`. Trạng thái ban đầu chỉ gồm thiết bị **của chính gateway đó**, nên hai gateway không trộn thiết bị.
- `home_assistant_factory`: gọi `check_home_assistant()` để kiểm URL, TLS và secret, rồi luôn ném `GatewayFatalError(ADAPTER_NOT_IMPLEMENTED)`. Test có thể tiêm factory giả qua `create_app(gateway_factories=...)`.

**Supervisor** (`GatewaySupervisor` trong `lifecycle.py`):

| Phương thức | Việc làm |
|---|---|
| `build()` | Từ chối id gateway trùng giữa hai nhà (`GATEWAY_ID_REUSED`), thiết bị gắn vào gateway của nhà khác (`CONFIG_INVALID`), `kind` không có adapter; bind secret cho gateway bật; dựng instance `INACTIVE` cho gateway bật, ghi `DISABLED` cho gateway tắt |
| `start_all()` | Tối đa `start_concurrency=4` gateway cùng lúc, ngân sách chung `sync_budget_s=30`; trả về tập gateway đã đồng bộ; lỗi nghiêm trọng thì ném `GatewayFatalError` |
| `available(id)` | `True` chỉ khi `READY`/`DEGRADED` và chưa bắt đầu tắt máy |
| `close_admission()` | Bước đầu của shutdown: không gateway nào nhận lệnh nữa |
| `stop_all()` | Dừng mọi instance song song, mỗi cái tối đa `stop_timeout_s=5`; gọi lại thì chờ lần đầu (idempotent) |
| `statuses()` / `status(id)` | `GatewayStatus(gateway_id, home_id, kind, state, failure, changed_at)` không chứa secret |

**Nguồn sự thật là cơ sở dữ liệu.** `HomeConfig` và `GatewayConnection.kind` trong PostgreSQL quyết định adapter. `Settings.device_gateway` chỉ còn để tương thích, và test `test_valid_home_assistant_configuration_fails_closed_without_simulator_fallback` chứng minh `SMARTHOME_DEVICE_GATEWAY=simulator` không ghi đè được một gateway HA trong DB.

## 5. Secret: tham chiếu và cách giải

| Quy tắc | Hiện thực (`src/smarthome/gateway/secrets.py`) |
|---|---|
| DB chỉ lưu **tên** secret | `gateway_connections.secret_ref`; không bao giờ lưu token |
| Chỉ nhận tên trong allowlist, so khớp tuyệt đối | `check_secret_ref()`: chỉ `SMARTHOME_HA_TOKEN`. Không trim, không đổi hoa thường, không hiểu đường dẫn hay URI. `SMARTHOME_DATABASE_URL`, `file:///…`, `../…` đều bị từ chối |
| Giá trị lấy từ môi trường triển khai qua `Settings` | `Settings.ha_token: SecretStr`; chuỗi rỗng hoặc toàn khoảng trắng coi là thiếu |
| Không đọc biến môi trường tùy ý | `SettingsSecretResolver` chỉ nhận đúng các khóa trong allowlist; không gọi `os.environ` theo tên do DB chỉ định |
| Một secret cho một gateway | `bind()` từ chối hai gateway bật cùng trỏ tới một secret (`SECRET_SHARED`), kể cả khác nhà |
| Secret gắn với gateway và nhà | `resolve()` kiểm cặp `(gateway_id, home_id)` đã bind (`SECRET_NOT_BOUND`) |
| Gateway tắt không cần secret | Không bind, không resolve (`GATEWAY_DISABLED` nếu cố gọi) |
| Không lộ token | `repr`, `model_dump_json`, log, thông báo lỗi đều không có token; test dùng chuỗi sentinel tổng hợp |

**Xoay vòng token (rotation):** chủ nhà tạo token mới trên HA, cập nhật `SMARTHOME_HA_TOKEN` trong môi trường triển khai qua kênh vận hành (không qua chat, GitHub hay tham số dòng lệnh), khởi động lại có kiểm soát, xác nhận gateway lên `READY` (sau S2-06), rồi thu hồi token cũ trên HA. `SecretStr` chỉ che `repr`, không mã hóa bộ nhớ; chỉ S2-06 được gọi `get_secret_value()` tại đúng chỗ gửi khung xác thực.

## 6. WSS, TLS và chính sách endpoint

`src/smarthome/gateway/endpoint.py` hiện thực ADR 0009. Module này chỉ kiểm cấu hình và định nghĩa hợp đồng kết nối, **không mở socket nào**.

| Kiểm | Hàm | Lỗi |
|---|---|---|
| Chỉ `http://`/`https://` gốc; adapter tự dựng `wss://host:port/api/websocket` | `EndpointPolicy.validate_url` | `URL_SCHEME`, `URL_PATH` |
| Không có user/password trong URL | như trên | `URL_CREDENTIALS` |
| Không query, không fragment | như trên | `URL_QUERY` |
| Host:port phải có trong `SMARTHOME_HA_ALLOWED_HOSTS` (cổng ngầm định 443 cũng phải được liệt kê) | như trên | `HOST_NOT_ALLOWED` |
| TLS bắt buộc; `http`/`ws` chỉ tới host loopback có trong allowlist, khi bật `SMARTHOME_HA_ALLOW_INSECURE_LOCAL=true` ở local/test | như trên; `Settings` từ chối cờ này ở staging/production | `TLS_REQUIRED`, `INSECURE_NOT_ALLOWED` |
| Mọi địa chỉ phân giải ra phải thuộc `SMARTHOME_HA_ALLOWED_NETWORKS`; cấm unspecified, multicast, link-local (gồm metadata 169.254.169.254), reserved; IPv4-mapped IPv6 được quy về IPv4 trước khi xét | `check_addresses` | `ADDRESS_NOT_ALLOWED`, `ADDRESS_FORBIDDEN` |
| Danh sách mạng không được quá rộng (`0.0.0.0/0`) hoặc chứa dải cấm | `parse_network` (khi đọc `Settings`) | `NETWORK_TOO_BROAD`, `NETWORK_FORBIDDEN` |
| TLS luôn kiểm certificate và hostname; CA của vận hành là tùy chọn và phải tồn tại | `tls_context` | `CA_FILE_MISSING`, `CA_FILE_INVALID` |

**Hợp đồng cho S2-06 (chống DNS rebinding):** mỗi lần kết nối phải gọi `resolve_pinned(endpoint)`, chỉ kết nối tới `PinnedEndpoint.addresses` và truyền `server_hostname=endpoint.host` để TLS vẫn kiểm certificate theo tên đã cấu hình. *DNS rebinding* là khi tên miền đổi sang địa chỉ khác (ví dụ địa chỉ công cộng hoặc metadata) giữa lần kiểm và lần kết nối. S2-05 kiểm lại ở mỗi lần phân giải (test `test_pinned_endpoint_rechecks_each_resolution_and_keeps_tls_name`), nhưng **chưa có đường kết nối thật**, nên chưa thể nói đã chống rebinding đầu-cuối. Không có tùy chọn nào tắt kiểm certificate.

## 7. Trình tự khởi động

`api/main.py` (lifespan) cùng các hàm trong `bootstrap.py` hiện thực đúng thứ tự LLD P0-09 §3.2:

```mermaid
sequenceDiagram
    autonumber
    participant L as lifespan (api/main.py)
    participant St as Stores (command, config, auth)
    participant Sup as GatewaySupervisor
    participant C as ControlService
    participant RT as RealtimeService/EventHub
    participant G as Gateway (simulator)
    L->>L: Settings đã kiểm (HA URL/mạng/cờ insecure)
    L->>St: mở CommandStore, ConfigStore, AuthStore (mỗi cái đăng ký cleanup ngay)
    L->>St: acquire_instance_lock()
    L->>St: load_configs() và validate
    L->>RT: tạo EventHub
    L->>Sup: build_supervisor(): factory theo kind, gateway INACTIVE
    L->>C: build_control(): đăng ký listener có scope trên từng gateway
    L->>C: recover(): lệnh dở thành INTERRUPTED, không gửi lại
    L->>RT: hydrate_realtime(): projection đọc trạng thái runtime
    L->>Sup: start_all() (≤ 4 cùng lúc, ngân sách chung 30 s)
    Sup->>G: start()
    G->>C: StateReport ban đầu (SIMULATED) qua listener đã có
    C->>RT: capture device.view vào projection đã hydrate
    G-->>Sup: READY
    Sup-->>L: tập gateway đã đồng bộ
    L->>C: gateway chưa đồng bộ: OFFLINE + GATEWAY_OFFLINE
    L->>C: reconcile_interrupted(synced)
    L->>RT: start scheduler
    L->>L: ws_auth.bind/start, phục vụ API
```
*Hình 2. Khởi động. Listener được đăng ký ở bước tạo ControlService, trước mọi `start()`, nên không báo cáo nào bị mất (test `test_report_listener_is_registered_before_any_gateway_starts`). Projection đã hydrate trước khi gateway chạy, nên báo cáo đồng bộ ban đầu đi vào projection như sự kiện bình thường (test `test_initial_synchronization_reaches_the_hydrated_projection`).*

**Ngân sách chung.** `start_all()` tính một hạn chót đơn điệu `deadline = monotonic() + 30`. Mỗi gateway nhận `wait_ready(deadline - now)`, chứ không phải 30 giây riêng. Test `test_startup_budget_is_shared_not_per_gateway` dùng đồng hồ giả: 5 gateway, 1 slot, mỗi lần start tốn 10 giây, thời gian chờ nhận được lần lượt là 20, 10, 0, 0, 0.

**Lỗi nghiêm trọng và lỗi thường.** Cấu hình sai, thiếu secret và token bị từ chối lúc khởi động (`AUTH_FAILED`) đều dừng ứng dụng với `StartupError` mang mã cố định. Mạng không tới được thì gateway ở lại `BACKOFF` (hoặc vẫn đang kết nối khi hết ngân sách): ứng dụng vẫn mở, REST và đăng nhập vẫn chạy, thiết bị của gateway đó offline và có cảnh báo `GATEWAY_OFFLINE`. Timeout mạng không bao giờ bị coi là sai token.

## 8. Khởi động thất bại giữa chừng (F12)

**Phát hiện.** Lifespan cũ mở `CommandStore` và `ConfigStore` *trước* khối `try/finally`. Nếu mở ConfigStore lỗi, CommandStore đã mở không bao giờ được đóng (kết nối PostgreSQL bị rò). **Tái hiện:** chạy `test_failed_resource_step_releases_exactly_what_was_acquired[config-...]` trên `main.py`/`bootstrap.py` của main cũ thì test thất bại; trên code mới thì đạt.

**Sửa.** Lifespan dùng `contextlib.AsyncExitStack`. Mỗi tài nguyên đăng ký hàm dọn dẹp **ngay khi** được tạo, nên lỗi ở bước nào cũng chỉ dọn đúng những gì đã có, đúng một lần, theo thứ tự ngược.

```mermaid
sequenceDiagram
    autonumber
    participant L as lifespan
    participant X as AsyncExitStack
    participant CS as CommandStore
    participant CF as ConfigStore
    participant AU as AuthStore
    participant Sup as GatewaySupervisor
    L->>CS: open
    L->>X: push(CommandStore.close)
    L->>CF: open
    L->>X: push(ConfigStore.close)
    L->>AU: open (có DB)
    L->>X: push(AuthStore.close)
    L->>Sup: build + push(stop_all)
    L->>Sup: start_all()
    Sup--xL: GatewayFatalError (ví dụ AUTH_INVALID)
    X->>Sup: stop_all(): dừng gateway đã start
    X->>AU: close (1 lần)
    X->>CF: close (1 lần)
    X->>CS: close (1 lần, nhả instance lock)
    L--xL: StartupError có mã cố định
```
*Hình 3. Lỗi khi khởi động: dọn theo thứ tự ngược, mỗi tài nguyên đúng một lần.*

| Bước lỗi | Đã dọn (đếm bằng test) | Test |
|---|---|---|
| Mở CommandStore | Không có gì | `…[store-OSError-…]` |
| Mở ConfigStore | CommandStore | `…[config-OSError-…]` (lỗi F12 cũ) |
| Mở AuthStore | ConfigStore, CommandStore | `…[auth-OSError-…]` |
| Lấy instance lock | Cả ba store | `…[lock-InstanceLockError-…]` |
| Cấu hình không hợp lệ | Cả ba store | `…[invalid-StartupError-…]` |
| Tạo ControlService, hydrate, start scheduler, start WS auth | Gateway dừng (`STOPPED`), store đóng 1 lần | `test_failure_after_gateways_exist_stops_them_and_closes_every_store` |
| Start gateway (lỗi nghiêm trọng) | Gateway đã start dừng, store đóng | `test_gateway_start_failure_stops_started_gateways_and_closes_stores` |
| Hủy khi đang start | `CancelledError` lan ra, `stop_all` dừng gateway | `test_startup_cancellation_leaves_gateways_for_stop_all` |

Instance lock vẫn giữ nghĩa cũ: lấy sau khi mở store, trước khi recovery, và chỉ nhả khi CommandStore đóng (đóng session PostgreSQL là nhả advisory lock). Test PG `test_instance_lock_is_released_by_close_and_not_before` kiểm điều này.

## 9. Tắt máy và quyền sở hữu tài nguyên (F13)

**Phát hiện.** Store PostgreSQL chạy câu lệnh bằng psycopg đồng bộ trong `asyncio.to_thread`. Hủy coroutine đang chờ **không** dừng worker thread. `close()` cũ gọi `conn.close()` mà không lấy khóa kết nối, nên có thể đóng ngay dưới câu lệnh đang chạy. Tệ hơn, `_ensure_connection()` thấy kết nối đã đóng thì **tự mở kết nối mới**: một callback muộn sau shutdown (task xác minh, worker kiểm lại quyền WebSocket) âm thầm mở lại PostgreSQL, rò kết nối và có thể lấy lại instance lock. **Tái hiện:** ba test trong `tests/integration/test_s2_lifecycle_pg.py` thất bại trên `postgres.py`/`pgconn.py` cũ ("DID NOT RAISE StoreClosedError", "close không chờ câu lệnh").

**Sửa.**

1. `PostgresCommandStore.close()` và `PgConnection.close()` (dùng cho auth và config store) đặt cờ `_closed` trước, rồi chỉ đóng kết nối khi **lấy được khóa kết nối**, tức khi không còn câu lệnh nào chạy. Lệnh mới sau đó nhận `StoreClosedError`, không bao giờ mở lại kết nối.
2. Chờ có giới hạn `CLOSE_WAIT_S=5`. Nếu worker bị treo lâu hơn, `close()` trả về (log `STORE_CLOSE_DEFERRED`), và chính worker sẽ đóng kết nối khi câu lệnh kết thúc (thấy cờ `_closed`). Không có chỗ nào "giết" thread: Python không làm được điều đó an toàn, và S2-05 không giả vờ làm được.
3. `ControlService.shutdown()` đặt `_closed` (bỏ qua báo cáo muộn), hủy và join các task xác minh và task chốt kết quả duyệt. Lệnh đang bay vẫn ở `DISPATCHING`/`DISPATCHED` trong store, nên lần khởi động sau sẽ thành `INTERRUPTED`. Không gửi lại, không gửi lệnh "tắt hết".
4. `SimulatorGateway.stop()` hủy và join task báo cáo trễ, sau đó `send` bị từ chối và `_emit` không phát gì.

```mermaid
sequenceDiagram
    autonumber
    participant U as uvicorn
    participant X as AsyncExitStack (LIFO)
    participant C as ControlService
    participant Sup as GatewaySupervisor
    participant WS as WsAuthService/StreamRegistry
    participant RT as RealtimeService
    participant G as Gateway
    participant St as Stores
    U->>X: lifespan shutdown
    X->>C: close_admission() — lệnh mới: 503 SERVICE_STOPPING
    X->>Sup: close_admission() — available() = False
    X->>WS: ws_auth.stop() — authorization bị vô hiệu (1001)
    X->>WS: streams.drain(5 s) — join task kết nối
    X->>RT: realtime.stop() — dừng scheduler, đóng hub
    X->>C: shutdown() — bỏ qua report, hủy và join task xác minh
    X->>Sup: stop_all() — mỗi gateway stop() ≤ 5 s
    Sup->>G: stop(): hủy báo cáo trễ, không phát gì thêm
    X->>St: AuthStore.close() — chờ worker kiểm lại quyền xong
    X->>St: ConfigStore.close()
    X->>St: CommandStore.close() — nhả instance lock cuối cùng
```
*Hình 4. Tắt máy theo thứ tự. Test `test_shutdown_runs_in_the_documented_order_and_each_step_once` ghi lại đúng chuỗi mười bước này.*

**Hai loại thời hạn khác nhau.** Mục tiêu 5 giây của transport trình duyệt (S2-04: `StreamRegistry.drain(5.0)`, `timeout_graceful_shutdown=5` của uvicorn) chỉ nói về việc đóng socket trình duyệt. Thời hạn dọn tài nguyên là riêng: control tasks ≤ 5 s, mỗi gateway ≤ 5 s, mỗi store chờ worker ≤ 5 s. Một câu lệnh PostgreSQL bị treo vẫn có thể kéo dài quá các con số đó; khi đó cơ chế đóng-khi-xong ở trên giữ an toàn (không lệnh mới, không kết nối mới) chứ không hứa dừng tức thì.

| Tác nhân có task | Ai dừng | Bằng chứng |
|---|---|---|
| Task báo cáo trễ của simulator | `SimulatorGateway.stop()` | `test_simulator_stop_cancels_delayed_report_and_refuses_new_commands` |
| Task xác minh / chốt kết quả duyệt của ControlService | `ControlService.shutdown()` | `test_shutdown_cancels_verification_keeps_the_in_flight_row_and_ignores_late_reports` |
| Scheduler realtime, reconcile storage | `RealtimeService.stop()` (đã có từ S2-02) | thứ tự trong test shutdown |
| Bắt tay WebSocket, worker kiểm lại quyền | `WsAuthService.stop()` (S2-03/S2-04); worker giữ chỗ tới khi xong | thứ tự; `AuthStore.close` chờ worker |
| Task kết nối trình duyệt | `StreamRegistry.drain(5)` (S2-04) | test uvicorn S2-04 |
| Worker thread PostgreSQL | Khóa kết nối + cờ đóng | `test_s2_lifecycle_pg.py` |

## 10. Đối soát lệnh bị gián đoạn khi khởi động lại

```mermaid
sequenceDiagram
    autonumber
    participant DB as CommandStore
    participant C as ControlService
    participant Sup as GatewaySupervisor
    participant A as Gateway A (READY)
    participant B as Gateway B (BACKOFF)
    C->>DB: list_unfinished()
    C->>DB: lưu INTERRUPTED (SERVER_RESTARTED), không gửi lại
    Sup->>A: start, đồng bộ
    A->>C: báo cáo trạng thái hiện tại
    Sup->>B: start, mạng lỗi
    Sup-->>C: synced = {A}
    C->>C: lệnh trên A: so sánh giá trị đáng tin, hiện tại
    C->>DB: STATE_MATCHES/DIFFERS_AFTER_RESTART (1 lần, có audit)
    C->>C: lệnh trên B: không có trạng thái đáng tin
    C->>DB: STATE_UNKNOWN_AFTER_RESTART (1 lần)
    B->>C: đồng bộ muộn
    C->>C: cảnh báo GATEWAY_OFFLINE được resolve, thiết bị online lại
    Note over C,DB: Lệnh vẫn INTERRUPTED, kết quả đối soát không đổi
```
*Hình 5. Đối soát chỉ mang tính thông tin. Trạng thái khớp sau khi khởi động lại không chứng minh lệnh cũ đã gây ra nó.*

`ControlService.reconcile_interrupted(synced_gateways)`:

- Chỉ so sánh thiết bị thuộc gateway đã đồng bộ trong ngân sách. Gateway khác cho kết quả `STATE_UNKNOWN_AFTER_RESTART`.
- Giá trị phải **đáng tin và hiện tại**: trạng thái hiển thị `SIMULATED` hoặc `CONFIRMED`. Không chấp nhận `UNKNOWN`, `UNTRUSTED`/`ASSUMED`, `STALE`, `OFFLINE` hay `PENDING`; kết nối thiết bị phải `ONLINE`.
- Mỗi bản ghi chỉ được đối soát một lần (danh sách được lấy ra rồi xóa trước vòng lặp); gọi lại không tạo thêm audit.
- Không bao giờ đổi `INTERRUPTED` thành `SUCCEEDED`, không gửi lại lệnh.

Bằng chứng: `test_reconcile_uses_only_synchronized_trusted_state_once_and_never_resends`, `test_reconcile_treats_untrusted_or_offline_state_as_unknown`, `test_mixed_ready_and_offline_gateways_restart_reconciliation_and_late_sync` (app thật với hai gateway mô phỏng, một gateway đồng bộ muộn), cùng các test PG cũ `test_restart_interrupts_unfinished_commands_and_never_resends_them` và `test_unfinished_command_of_a_removed_device_is_reconciled_as_unknown`.

## 11. Simulator tương thích

- Mọi báo cáo vẫn `Source.SIMULATED`, `EvidenceQuality.SIMULATED`. Simulator thành công **không bao giờ** được hiểu là thiết bị vật lý đã xác nhận.
- `start()`: `INACTIVE → STARTING → SNAPSHOTTING`, phát trạng thái ban đầu của thiết bị thuộc gateway này, rồi `READY`. Gọi lại thì không làm gì.
- `stop()`: idempotent (gọi đồng thời cũng an toàn), hủy và join task báo cáo trễ, sau đó `send` ném `GatewayError` và không phát báo cáo nào.
- Start và stop không gửi lệnh nào tới thiết bị (`sim.sent == []`).
- Instance chưa từng start (dùng trực tiếp trong unit test cũ) giữ hành vi lịch sử; khi chạy dưới supervisor, `ControlService` chỉ gửi tới gateway `READY`/`DEGRADED`. Toàn bộ test simulator và execution cũ vẫn đạt không sửa.

## 12. Realtime và kết nối thiết bị

- `ControlService` vẫn là nơi duy nhất thay đổi trạng thái thiết bị. Supervisor báo trạng thái gateway qua `ControlService.gateway_status_changed(gateway_id, home_id, available)` (đồng bộ, không await), chỉ sau khi đồng bộ ban đầu kết thúc.
- Khi gateway mất khả dụng: thiết bị của nó được đặt `OFFLINE` theo giờ backend (giá trị cũ chỉ còn là "giá trị cuối", hiển thị `OFFLINE`, không phải xác nhận hiện tại) và một cảnh báo `GATEWAY_OFFLINE` (id `gateway-offline-<gateway>`). Các bước trung gian như `BACKOFF → CONNECTING` không phát lại.
- Khi khả dụng lại: chỉ cảnh báo được resolve; thiết bị online lại nhờ báo cáo đồng bộ của chính gateway, không giả định.
- `GATEWAY_OFFLINE` chuyển sang nhóm cảnh báo **dẫn xuất từ runtime** (`RUNTIME_DERIVED`), nên khi projection rebuild thì đọc lại từ `ControlService.gateway_alerts()` thay vì giữ cảnh báo cũ. Test hub cũ dùng `GATEWAY_OFFLINE` làm ví dụ "cảnh báo ngoài" được đổi sang `COMMAND_UNVERIFIED`, và có thêm test mới `test_gateway_offline_alert_is_rederived_from_runtime_on_reset`.
- `EventHub.mark_unavailable` **không** được dùng cho gateway offline: gateway offline là trạng thái thật có thể hiển thị nhất quán, không phải lỗi nhất quán projection.
- Gateway tắt (`DISABLED`): thiết bị offline, không có cảnh báo lỗi (đó là lựa chọn của vận hành).
- REST của nhà và gateway khác vẫn chạy bình thường.
- F2 và F3 vẫn là việc của S2-07/S2-09; S2-05 không đóng hai phát hiện này.

## 13. Kiểm thử và bằng chứng

| File test | Số test | Nội dung |
|---|---|---|
| `tests/unit/test_s2_gateway_lifecycle.py` | 27 | State machine, `wait_settled`, supervisor (factory theo kind, gateway tắt, kind lạ, id trùng, thiết bị khác nhà, ≤4 start, ngân sách chung, mạng lỗi, lỗi nghiêm trọng, hủy, stop idempotent và có hạn, listener), simulator lifecycle, cổng ControlService, gateway offline/alert, đối soát |
| `tests/unit/test_s2_gateway_security.py` | 55 | Allowlist secret_ref, resolver, secret trống, bind/sharing, gateway tắt, redaction Settings, URL policy, loopback insecure, kiểm Settings, địa chỉ cấm, pinning, TLS context, cổng factory HA |
| `tests/integration/test_s2_lifecycle_app.py` | 16 | F12 từng bước lỗi, lỗi sau khi có gateway, lỗi start gateway, thứ tự shutdown F13, lệnh đang bay lúc tắt máy, 503 `SERVICE_STOPPING`, đồng bộ ban đầu vào projection, hai gateway ready/offline, đồng bộ muộn, listener trước start |
| `tests/integration/test_s2_lifecycle_pg.py` | 4 | F13 trên PostgreSQL thật: gọi sau close, close chờ câu lệnh của caller đã hủy, worker treo tự đóng kết nối, instance lock |
| `tests/integration/test_startup.py` | +4 (thay 1) | Test "kind not implemented" cũ được thay bằng 5 test: secret_ref không cho phép, thiếu token, URL có credentials, cấu hình HA hợp lệ vẫn fail-closed không fallback, gateway HA tắt vẫn khởi động |
| `tests/unit/test_s2_realtime_hub.py` | +1 (sửa 1) | `GATEWAY_OFFLINE` dẫn xuất lại từ runtime |

Kết quả cục bộ và CI xem [báo cáo chất lượng Sprint 2](../../reports/sprint-02/QUALITY_REPORT.md). Mọi test dùng simulator hoặc gateway giả; không test nào kết nối Home Assistant hay thiết bị thật.

## 14. Giới hạn còn lại trước khi tích hợp HA thật

- Chưa có client giao thức HA (S2-06): không có kết nối, xác thực, subscribe, snapshot, backoff hay heartbeat thật. Mọi trạng thái `CONNECTING…AUTH_FAILED` mới chỉ được thử bằng gateway giả.
- Chưa có đường kết nối dùng `PinnedEndpoint`, nên chống DNS rebinding đầu-cuối và TLS với HA thật chưa được kiểm (Level B).
- Quyền tài khoản HA tối thiểu (non-admin) chưa kiểm.
- `AUTH_FAILED` lúc đang chạy (sau khởi động) mới có hợp đồng trạng thái; hành vi đóng adapter và giữ API thuộc S2-06.
- Một câu lệnh PostgreSQL treo có thể giữ worker thread quá thời hạn dọn; khi đó an toàn được giữ bằng cờ đóng, không bằng việc dừng thread.
- Chỉ hỗ trợ một token HA cho một gateway (pilot một nhà); kho secret nhiều nhà nằm ngoài phạm vi.
- `MemoryCommandStore`/`MemoryHomeConfigStore` không có worker thread nên không cần cờ đóng; chúng chỉ dùng cho local/test.
- AC-09-1/2/9/10/11 chỉ có bằng chứng Level A (cấu hình, gateway giả, PostgreSQL). Không tiêu chí tổng hợp nào được đánh dấu đạt hoàn toàn.

## 15. Câu hỏi tự kiểm tra và bài tập

1. Vì sao `ManagedGateway` tách khỏi `DeviceGateway` thay vì thêm `start/stop` vào `DeviceGateway`?
2. Năm gateway, `start_concurrency=1`, mỗi lần start tốn 10 giây. Mỗi gateway được chờ bao lâu? Vì sao không phải 30 giây mỗi cái?
3. Vì sao timeout mạng cho `BACKOFF` (ứng dụng vẫn mở) còn `AUTH_FAILED` lúc khởi động lại dừng ứng dụng?
4. `secret_ref = "SMARTHOME_DATABASE_URL"` bị từ chối ở đâu và với mã nào? Điều gì sẽ xảy ra nếu resolver đọc `os.environ[secret_ref]`?
5. Vì sao hủy coroutine đang `await asyncio.to_thread(...)` không đủ để đóng kết nối PostgreSQL an toàn?
6. Một lệnh đang `DISPATCHED` khi tắt máy sẽ có trạng thái gì ở lần khởi động sau? Có bị gửi lại không?
7. Sau khởi động lại, đèn đang bật đúng giá trị của lệnh cũ. Vì sao vẫn chỉ ghi `STATE_MATCHES_AFTER_RESTART` mà không đổi thành `SUCCEEDED`?

**Bài tập thực hành:**

- Chạy `python -m pytest tests/unit/test_s2_gateway_lifecycle.py -k budget -v`, rồi đổi `start_cost_s` thành 5 và dự đoán danh sách thời gian chờ trước khi chạy lại.
- Viết một `FakeGateway` chế độ `"degraded"` (`SNAPSHOTTING → DEGRADED`) và kiểm rằng `available()` trả `True`, còn thiết bị lỗi vẫn hiển thị đúng.
- Trong `test_s2_lifecycle_app.py`, thêm một bước lỗi mới (ví dụ ném lỗi ở `connect_lifecycle`) và chứng minh mỗi store vẫn đóng đúng một lần.
- Với PostgreSQL cục bộ, chạy `tests/integration/test_s2_lifecycle_pg.py`, rồi tạm bỏ việc lấy khóa trong `_close_when_idle` để thấy test nào thất bại và vì sao.

## 16. Bàn giao cho S2-06

- **Người nhận:** Backend/IoT, có Security tham gia.
- **Hợp đồng:** hiện thực một `ManagedGateway` cho `kind="home_assistant"` và thay `home_assistant_factory` để trả về adapter thay vì `ADAPTER_NOT_IMPLEMENTED`. Giữ nguyên `check_home_assistant()` làm cổng đầu.
- **Kết nối:** chỉ qua `EndpointPolicy.resolve_pinned()` mỗi lần thử, với `tls_context()` và `server_hostname`. Token lấy bằng `context.secrets.resolve(conn)` ngay trước khung `auth`, không log.
- **Trạng thái:** đi đúng chuỗi `STARTING → CONNECTING → AUTHENTICATING → SUBSCRIBING → SNAPSHOTTING → READY/DEGRADED`, lỗi mạng sang `BACKOFF`, `auth_invalid` sang `AUTH_FAILED`. `stop()` phải hủy và join mọi task reader/heartbeat trong 5 giây và không gửi service call nào.
- **Báo cáo:** chỉ qua listener đã đăng ký; không chạm `StateStore` trực tiếp.
- **Test cần thêm:** client giả cho từng bước giao thức, frame lỗi, timeout, hủy, epoch; Level B với HA lab có phiên bản cố định (opt-in, không chạy mặc định trong CI).
