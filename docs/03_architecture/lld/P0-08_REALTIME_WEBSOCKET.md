# P0-08 — Thiết kế chi tiết WebSocket Realtime

> **Cập nhật S2-03 — 2026-12-06:** Đã triển khai cổng xác thực/cấp quyền WebSocket (`api/ws_security.py`): dispatch `HTTPConnection` default-deny, Origin/subprotocol, phiên và membership trước accept, lease 15/30 s đơn điệu, kiểm lại không touch, hook thu hồi sau commit, worker kiểm lại có trần. Đã sửa F4 (race xác nhận/hết hạn), F5 (trần projection), F6 (sức khỏe lưu trữ); F7 là hợp đồng cho S2-04. Chưa có route stream sản xuất/transport. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

> **Cập nhật S2-02 — 2026-12-04:** Đã triển khai projection theo nhà, Event Hub có giới hạn (attach nguyên tử, queue count/byte/in-flight, quota, reset stream khi mất capture, hydrate từ preload có giới hạn, stale timer, hết hạn xác nhận, vòng đời cảnh báo). Chưa có WebSocket route/auth (S2-03/04) hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

> **Cập nhật S2-01 — 2026-12-04:** Đã triển khai hợp đồng sự kiện bất biến, evidence gate, candidate/epoch/generation, capture sink và preload command có giới hạn. Chưa có hub, WebSocket endpoint hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending. AGENTS.md là quy trình tự chủ hiện hành; các yêu cầu duyệt thủ công thường lệ trước đây chỉ còn giá trị lịch sử, không chặn công việc đã được giao.

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Phê duyệt thiết kế không thay cho nghiệm thu triển khai Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. PR #4 đã tích hợp; triển khai trong phạm vi được giao theo AGENTS.md, không thêm gate duyệt thường lệ.

> **Tóm tắt.** WebSocket là kết nối hai chiều cho phép cập nhật dữ liệu theo thời gian thực; Sprint 2 chỉ dùng chiều server → client. Dashboard và Digital Twin nhận ảnh chụp ban đầu rồi các thay đổi theo nhà; lệnh vẫn qua REST. Thiết kế dùng Event Hub trong cùng tiến trình, hàng đợi có trần, kiểm quyền suốt kết nối. Trạng thái: **DESIGNED**, chưa triển khai, chưa đo hiệu năng; [ADR 0007](../adr/0007-realtime-websocket-per-home.md) vẫn **Proposed**.

Ngày: 2026-12-04. Baseline: `5cdb65af61f30a02c4a8866e6973bb06a8fa55d8`. Yêu cầu: FR-08, NFR-03/04/07, ROADMAP P0-08; ràng buộc ADR 0001/0003/0005/0006. [Kế hoạch](../../01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md), [tiêu chí và truy vết](../../08_quality_assurance/SPRINT2_ACCEPTANCE.md), [review](../SPRINT2_DESIGN_REVIEW.md) là tài liệu đồng hành.

## 1. Mục tiêu và ranh giới

Khi người nhà bật đèn bằng công tắc vật lý, dashboard và mô hình 3D phải cập nhật mà không đợi lần hỏi REST tiếp theo. Khi lệnh đang chờ báo cáo, hai giao diện cùng hiện `pending_value`; chỉ khi có bằng chứng mới hiện kết quả. Cảnh báo mất HA phải đến tất cả màn hình của đúng nhà. Realtime giảm polling — việc client liên tục hỏi server dù dữ liệu chưa đổi.

Đây là lớp phân phối **trạng thái quan sát**, không phải kênh điều khiển, nhật ký bền hay hệ báo cháy. Không có Redis/Kafka/RabbitMQ, replay bền, đa worker, dashboard hoặc 3D trong task này. Mất sự kiện lúc ngắt kết nối được sửa bằng snapshot mới; lịch sử lệnh dùng REST/Postgres. Không dùng stream làm cơ chế an toàn vật lý duy nhất.

```mermaid
flowchart LR
    GW["Gateway · đã có"] --> C["ControlService · đã có<br/>hook cập nhật · S2-01"]
    C --> P["Projection + Event Hub<br/>S2-02"]
    P --> S["Stream theo nhà<br/>S2-03, S2-04"]
    A["Auth + MembershipSource<br/>đã có, mở rộng S2-03"] --> S
    S --> UI["Dashboard / 3D<br/>P0-11, P0-12"]
    UI -->|"REST + CSRF"| C
```
*Hình 1. Kiến trúc đề xuất. Projection là bản dữ liệu đã chọn trường, dùng riêng để phân phối; ControlService vẫn là chủ sở hữu trạng thái.*

## 2. Endpoint và giao thức chung

`GET /api/v1/homes/{home_id}/stream` với HTTP Upgrade → WebSocket, JSON UTF-8, subprotocol bắt buộc `smarthome.realtime.v1`. Không nhận query; không nhận token hay thông tin xác thực trong URL/subprotocol. Thiếu phiên → từ chối trước accept; `Origin` không hợp lệ → từ chối; nhà lạ và nhà không có membership có phản hồi như nhau. ASGI — giao diện giữa ứng dụng Python và server — có thể chỉ trả HTTP 403 khi đóng trước accept; không hứa mã HTTP 401/404 trên mọi server. Kiểm thử cả Uvicorn thật và `TestClient`; không gửi snapshot để giải thích lỗi.

Sau accept chỉ có bốn loại bản tin ứng dụng dưới đây. Client không gửi bản tin ứng dụng, kể cả lệnh hay subscribe khác nhà. Frame text/binary từ client → đóng 1008; frame lớn hơn 4 KiB → 1009. Ping/pong ở tầng WebSocket do server ASGI xử lý, không phải JSON và không cấp thêm quyền. Client đổi nhà bằng đóng kết nối cũ rồi mở endpoint mới, qua kiểm quyền mới.

### 2.1 Envelope bắt buộc cho cả bốn loại

| Trường | Kiểu / quy tắc | Ý nghĩa |
|---|---|---|
| `schema_version` | số nguyên, đúng `1` | Phiên bản schema, độc lập phiên bản API |
| `type` | enum `snapshot`, `device.view`, `command.updated`, `safety.alert` | Chọn schema của `data` |
| `home_id` | chuỗi 1–128 ký tự | Do server tra từ đối tượng thật, phải bằng nhà đã xác thực |
| `stream_id` | chuỗi UUID | Sinh mới cho mỗi nhà mỗi lần tiến trình khởi động hoặc projection bị reset |
| `seq` | số nguyên an toàn JavaScript, `0..9007199254740991` | Revision của projection theo `(home_id, stream_id)` |
| `emitted_at` | chuỗi RFC 3339 UTC, hậu tố `Z` | Giờ backend tạo event, không phải giờ thiết bị thay đổi |
| `data` | object đúng schema loại | Không có trường chứa secret |

Không có trường envelope tùy chọn v1. Model producer dùng strict types, cấm trường lạ, từ chối NaN/Infinity và datetime thiếu timezone. Client bỏ qua trường bổ sung chưa biết trong cùng major; gặp `schema_version` khác thì dừng áp dụng, báo không tương thích, không lặp reconnect vô hạn. ID không phải quyền truy cập. Không dùng timestamp để sắp xếp event; `seq` mới là thứ tự chính xác trong một stream.

`seq` tăng đúng 1 với **mỗi sự kiện công khai được phát**, kể cả không có subscriber. Snapshot mang revision hiện tại, không tăng `seq`. Mọi vai trò trong cùng nhà nhận cùng projection và cùng tập loại sự kiện; vì vậy không có khoảng trống do lọc quyền. Nếu tương lai có trường chỉ owner hoặc quyền đọc từng thiết bị, phải tách scope/phiên bản stream và thiết kế cursor mới trước khi dùng, không lặng lẽ bỏ event rồi để client hiểu là mất dữ liệu. Gần tràn số thì đổi `stream_id`, đóng 1012 và resnapshot.

### 2.2 `snapshot`

Mục đích: thay thế nguyên tử cache client bằng một ảnh chụp cùng revision. Tất cả trường sau bắt buộc:

| Trường trong `data` | Kiểu / giới hạn | Nội dung |
|---|---|---|
| `config_version` | integer ≥ 1 | Phiên bản HomeConfig đã nạp từ DB, không phải seq |
| `generated_at` | RFC 3339 UTC | Một mốc giờ duy nhất dùng tính stale cho toàn bộ snapshot |
| `devices` | array `DeviceView`, tối đa 200 | Toàn bộ thiết bị hoạt động trong nhà, không phân trang ngầm |
| `active_commands` | array `CommandSummary`, tối đa 500 | Lệnh chưa cuối và `awaiting_confirmation`; không phải toàn bộ lịch sử |
| `alerts` | array `AlertSummary`, tối đa 128 | Cảnh báo đang hoạt động trong bộ nhớ |

`DeviceView` giữ đủ trường REST hiện tại: `id,name,type,room_id,manufacturer,model,gateway,placement,connectivity,last_seen,capabilities`. `placement` là null hoặc `{room_id,position:[number,number,number],rotation_y_deg:number}`. `connectivity=online|offline|unknown`. Mỗi capability gồm `kind,status,value,source,observed_at,pending_value,pending_command_id`; null theo model hiện tại, `value` là bool/số hữu hạn/chuỗi enum/null. `status=confirmed|simulated|pending|stale|unknown|offline`, `source=reported|simulated|null`. Tối đa 32 capability/thiết bị. Phần chất lượng bằng chứng được đề xuất ở [LLD P0-09](P0-09_HOME_ASSISTANT.md), dùng cùng schema bổ sung cho REST và stream; không tạo bản dịch HA trong payload.

```json
{"schema_version":1,"type":"snapshot","home_id":"home-a","stream_id":"06e8ee94-27c3-4e35-8fd8-b528522089df","seq":0,"emitted_at":"2026-12-04T08:00:00Z","data":{"config_version":1,"generated_at":"2026-12-04T08:00:00Z","devices":[{"id":"dev-a","name":"Đèn phòng khách","type":"light","room_id":"living","manufacturer":"Demo","model":"A","gateway":"gw-a","placement":null,"connectivity":"unknown","last_seen":null,"capabilities":[{"kind":"on_off","status":"unknown","value":null,"source":null,"observed_at":null,"pending_value":null,"pending_command_id":null}]}],"active_commands":[],"alerts":[]}}
```

Ảnh chụp vượt 1 MiB hoặc một giới hạn số lượng → đóng 1013 với reason cố định `SNAPSHOT_LIMIT`, không gửi phần thiếu. REST vẫn dùng được. Khi khởi động, cần preload lệnh chờ xác nhận từ store; hiện `list_unfinished()` không gồm `awaiting_confirmation`. S2-01 thêm truy vấn có `home_id` và giới hạn phát hiện quá tải (đọc limit+1), triển khai cho memory/Postgres; không nạp vô hạn hay im lặng cắt bỏ. Quá giới hạn thì stream không sẵn sàng, có metric; CLI/vận hành xử lý backlog trước khi mở lại.

### 2.3 `device.view`

`data.device` bắt buộc, kiểu `DeviceView` đầy đủ như §2.2, không gửi patch từng trường. Client thay thế thiết bị theo ID; không dùng `pending_value` thay `value`. Phát khi nhận báo cáo hợp lệ, connectivity thay đổi, pending được đặt/gỡ hoặc trạng thái chuyển stale. `observed_at` nằm trên capability, là giờ quan sát từ gateway đã kiểm tra; `last_seen` không được cập nhật chỉ vì browser còn sống.

```json
{"schema_version":1,"type":"device.view","home_id":"home-a","stream_id":"06e8ee94-27c3-4e35-8fd8-b528522089df","seq":1,"emitted_at":"2026-12-04T08:00:01.030Z","data":{"device":{"id":"dev-a","name":"Đèn phòng khách","type":"light","room_id":"living","manufacturer":"Demo","model":"A","gateway":"gw-a","placement":null,"connectivity":"online","last_seen":"2026-12-04T08:00:01Z","capabilities":[{"kind":"on_off","status":"confirmed","value":true,"source":"reported","observed_at":"2026-12-04T08:00:01Z","pending_value":null,"pending_command_id":null}]}}}
```

### 2.4 `command.updated`

`data.command` bắt buộc, kiểu `CommandSummary`. Các trường bắt buộc: `id,device_id,capability,value,status,created_at,updated_at,reasons,verification,verified_value,confirmation_expires_at`. ID/enum/giá trị theo domain; thời gian RFC 3339 UTC; ba trường cuối cho phép null. `reasons` chỉ là array mã lỗi tiếng Anh (tối đa 16), không raw exception hoặc message HA. `status` dùng chính các giá trị lower-case của `CommandStatus`, không tạo enum thứ hai. Không phát `idempotency_key`, `actor_id`, `confirmed_by`, `correlation_id`, email, CSRF hay session ID. Đây là dữ liệu vòng đời tối thiểu mọi thành viên vốn đã được đọc qua REST; audit và danh sách thành viên vẫn chỉ owner qua REST.

```json
{"schema_version":1,"type":"command.updated","home_id":"home-a","stream_id":"06e8ee94-27c3-4e35-8fd8-b528522089df","seq":2,"emitted_at":"2026-12-04T08:00:01.031Z","data":{"command":{"id":"cmd-a","device_id":"dev-a","capability":"on_off","value":true,"status":"succeeded","created_at":"2026-12-04T08:00:00Z","updated_at":"2026-12-04T08:00:01Z","reasons":[],"verification":"state_match","verified_value":true,"confirmation_expires_at":null}}}
```

Payload phản ánh trạng thái runtime, không cam kết transaction Postgres đã commit. Giữ nguyên quy tắc Sprint 1: ghi trước tác động phải thành công; ghi sau tác động là best effort — cố gắng ghi nhưng lỗi lưu trữ không phủ nhận bằng chứng. Sau restart luôn đọc REST để xem trạng thái đã khôi phục. Client lưu các command ID do mình gửi; khi reconnect, hỏi REST cho các ID không còn trong snapshot, vì lệnh có thể đã kết thúc trong lúc mất mạng.

### 2.5 `safety.alert`

`data.alert` bắt buộc, kiểu `AlertSummary`: `id` chuỗi ổn định trong vòng đời cảnh báo, `code` enum `GATEWAY_OFFLINE|DEVICE_UNAVAILABLE|STATE_UNVERIFIABLE|COMMAND_UNVERIFIED|STORAGE_DEGRADED|ALERT_LIMIT`, `severity=warning|critical`, `state=active|resolved`, `occurred_at` RFC 3339 UTC; `device_id` và `command_id` tùy chọn nullable (cùng nhà). Không chứa raw HA data; client ánh xạ mã sang giải thích tiếng Việt. `critical` là mức cần người kiểm tra sớm, không chứng nhận một hệ an toàn chuyên dụng.

```json
{"schema_version":1,"type":"safety.alert","home_id":"home-a","stream_id":"06e8ee94-27c3-4e35-8fd8-b528522089df","seq":3,"emitted_at":"2026-12-04T08:00:05Z","data":{"alert":{"id":"gateway-offline-gw-a","code":"GATEWAY_OFFLINE","severity":"warning","state":"active","occurred_at":"2026-12-04T08:00:05Z"}}}
```

Cảnh báo resolved gửi cùng ID rồi bỏ khỏi snapshot. Tối đa 127 cảnh báo cụ thể + một `ALERT_LIMIT` tổng hợp; vượt trần thì cập nhật cảnh báo tổng hợp và metric, không giữ map vô hạn. Cảnh báo đã resolved khi browser offline có thể không được thấy; owner tra audit. Không hứa giao đủ mọi cảnh báo lịch sử.

## 3. Snapshot nhất quán và thứ tự sự kiện

Race condition là lỗi do kết quả phụ thuộc thứ tự chạy của tác vụ đồng thời. Nếu lấy snapshot trước rồi mới subscribe, báo cáo chen giữa sẽ mất. Thiết kế dùng **projection và subscribe chung một bước đồng bộ không `await`** trên event loop (vòng lặp xử lý tác vụ bất đồng bộ):

1. Hook của ControlService sao chép DTO bất biến ngay tại mỗi thay đổi quan sát được, cập nhật projection và cấp seq, enqueue `put_nowait`. Không đưa `CommandRecord` mutable vào queue.
2. `hub.attach(home_id)` đăng ký queue và sao chép projection + cursor trong cùng đoạn không nhường điều khiển. Mọi event trước attach nằm trong snapshot; mọi event sau attach nằm trong queue, có seq lớn hơn cursor.
3. Sau attach, serialize/send snapshot ngoài đoạn nguyên tử, rồi drain queue theo FIFO — vào trước, ra trước. Không `await` DB hoặc mạng giữa copy projection và đăng ký. Nếu queue tràn khi snapshot đang gửi thì hủy connection, không gửi tiếp ảnh chụp đã thiếu sự kiện.
4. Revalidate quyền sau các thao tác chờ và ngay trước gửi snapshot. Không đọc DB để ghép thêm lệnh vào snapshot sau attach. Preload ở startup; mọi mutation sau đó phải đi qua hook.

```mermaid
sequenceDiagram
    participant W as Stream S2-04
    participant H as Hub S2-02
    participant C as ControlService
    W->>W: kiểm Origin, phiên, membership
    W->>H: attach(home_id), không await trong bước này
    H-->>W: snapshot tại seq N và queue đã đăng ký
    C->>H: cập nhật projection, enqueue seq N+1
    W-->>W: serialize snapshot, kiểm lại quyền
    W-->>W: gửi snapshot N rồi event N+1
```
*Hình 2. Không có khoảng trống giữa snapshot và đăng ký nhận sự kiện. Đây là thuật toán đề xuất, chưa có code.*

Các điểm phát bắt buộc: requested đã được tạo thành công; awaiting_confirmation sau khi ghi trước tác động thành công; approval claim; dispatching/pending; dispatched; mọi trạng thái cuối; recovery/reconcile; báo cáo được chấp nhận; connectivity; stale timer. Tại chuyển đổi có nhiều dữ liệu, cập nhật projection đồng bộ thành một batch trước mọi await lưu/audit; cấp nhiều seq liên tục nhưng attach không chen giữa batch. Không xây event lại từ record sau một await vì record có thể đã đổi. `device.view` có thể tới trước `command.updated` vài frame; client áp dụng theo seq, không tự kết luận trạng thái lệnh từ view.

Khởi tạo Hub trước gateway; hydrate projection sau recover và preload, sau đó hook mọi mutation. Stale timer mỗi 250 ms chỉ phát khi nhãn đổi, tính trên cùng clock với StateStore. Nếu attach tới đúng lúc nhãn cần đổi mà timer chưa chạy, refresh phải qua cùng commit/publish cấp seq cho subscriber hiện hữu **trước** đăng ký/copy snapshot; không cập nhật riêng projection rồi khiến timer bỏ mất event stale cho client cũ. Không làm stale bằng cách tự tạo StateReport. Một scheduler có trần xử lý expiry lệnh awaiting qua ControlService và hook hiện có, không tự sửa CommandRecord chỉ trong projection. Nếu lỗi serialize/hook không thể khôi phục: invalidate stream, đóng toàn bộ subscriber nhà đó 1012; rebuild projection từ ControlService rồi đổi `stream_id`, không nuốt lỗi và tiếp tục stream thiếu event. Lỗi delivery không làm lỗi lệnh.

## 4. Client, reconnect và đồng bộ lại

| Tình huống | Hành vi xác định |
|---|---|
| Kết nối mới | Bản tin đầu phải là snapshot; thay toàn bộ cache một lần |
| Cùng stream, `seq=last+1` | Áp dụng, tăng cursor |
| Cùng stream, `seq<=last` | Bỏ duplicate; không áp lại side effect hoặc hạ trạng thái |
| `seq>last+1`, sai home, stream đổi giữa kết nối | Đánh dấu mất đồng bộ, ngừng áp dụng, đóng và reconnect lấy snapshot |
| Event khác schema/type không hiểu | Ngừng áp dụng và báo không tương thích; không coi là lệnh thành công |
| Snapshot trên kết nối mới | Cursor được reset theo snapshot, dù seq nhỏ hơn trước |
| Mất kết nối | Hiển thị dữ liệu cuối kèm nhãn mất realtime; không suy ra thiết bị offline |
| Reconnect | Full jitter — chọn ngẫu nhiên khoảng chờ `0..min(30, 1*2^attempt)` giây; reset attempt sau 60 s ổn định |
| 4401 / handshake bị từ chối | Kiểm phiên qua REST, yêu cầu đăng nhập nếu cần, không reconnect liên tục |
| 1013 | Backoff tối thiểu 5 s rồi jitter, giữ REST khả dụng |

Không hỗ trợ `since`, resume token hoặc replay v1. Thiếu event khi vẫn kết nối được phát hiện bằng seq; mất toàn bộ kết nối không thể bù mọi thay đổi trung gian, chỉ bảo đảm trạng thái hiện tại sau snapshot. Kết quả command ID biết trước có REST để đối soát. UI/3D thực hiện thuật toán này ở P0-11/12; Sprint 2 dùng client kiểm thử nhỏ để chứng minh contract.

## 5. Xác thực và phân quyền suốt kết nối

HTTP dependency hiện dùng `Request`, `request.method` và `request.state`; middleware access log chỉ áp dụng HTTP. **Không dùng nguyên dependency này cho WebSocket**. S2-03 tạo dịch vụ kiểm tra nhận connection WebSocket, tái sử dụng quy tắc phiên của AuthService và MembershipSource, không copy logic hết hạn vào route.

Điểm wiring bắt buộc: app hiện đăng ký `Depends(authenticate_request)` ở cấp FastAPI toàn cục; chỉ thêm một dependency riêng ở WS route sẽ chưa đủ vì dependency toàn cục vẫn có thể được áp vào route WS và đòi `Request`. Đề xuất đổi entry dependency toàn cục sang nhận `HTTPConnection` (giao diện kết nối chung của Starlette), dispatch theo `scope.type`: HTTP giữ pipeline default-deny hiện tại, websocket gọi WS authenticator riêng trước accept và gắn principal nội bộ. Route WS chỉ đọc principal đã kiểm, không auth lại hai lần. Mọi scope/path không được hỗ trợ bị từ chối, không thêm stream vào public allowlist. Test dùng socket thật để chứng minh không có đường WS lọt ngoài gate; regression HTTP kiểm allowlist cũ không đổi.

| Thời điểm | Kiểm tra / hành vi |
|---|---|
| Trước accept | Exact Origin allowlist của `SMARTHOME_ALLOWED_ORIGINS`, phiên cookie `smarthome_session`, user enabled, phiên không revoked và còn idle/absolute TTL, membership đúng nhà, subprotocol và quota |
| Origin | Thiếu, `null`, nhiều giá trị, wildcard, origin không khớp scheme/host/port đều từ chối. Ngoài local/test chỉ HTTPS/WSS. Local fallback cấu hình tường minh; không tin Host hay forwarded header tùy ý để cho phép Origin |
| Sau attach trước snapshot | Kiểm tra quyền còn hợp lệ; hủy queue nếu thất bại |
| Định kỳ | Một scheduler kiểm mỗi 15 s, timeout DB 2 s. Deadline quyền không quá 30 s từ lần kiểm thành công; quá deadline hoặc DB lỗi thì dừng gửi và đóng 1011, không dùng cache quyền vô hạn |
| Trước mỗi lần gửi | Kiểm auth lease còn hạn, invalidation generation không đổi, không vượt expires_at/idle deadline đã biết; batch revalidation đang chạy không gia hạn lease |
| Logout, đổi mật khẩu, revoke, disable, membership mất | Sau commit, hook thông báo registry để đóng ngay nếu thay đổi qua tiến trình này. CLI thay đổi trực tiếp DB được phát hiện định kỳ; đóng 4401 trong ≤ 30 s khi event loop khỏe, chặt hơn trần 60 s của ADR 0005 |
| Thay role | Đóng 4401, reconnect để lấy projection theo quyền hiện tại; owner xuống member không được giữ ngữ cảnh owner |
| Phiên hết hạn | Timer theo deadline đóng 4401, không chờ thêm 15 s |

Đề xuất thêm `AuthService.revalidate_session(session_id)` và store đọc bằng session ID, kiểm đầy đủ revoked/user/idle/absolute, **không touch** `last_seen_at`. Handshake có thể gọi `authenticate()` một lần rồi bỏ raw cookie khỏi context giữ lâu; sau đó chỉ lưu session ID nội bộ và deadlines. Heartbeat hay sự kiện server không phải hoạt động người dùng, không kéo dài phiên nhàn rỗi. HTTP hợp lệ khác vẫn touch như Sprint 1; lần revalidation tiếp cập nhật idle deadline. Không gửi session ID/token/CSRF trong event hay log. Danh tính dev qua header chỉ cho fixture local/test đã bật cờ, vẫn cần Origin/membership; browser thật dùng phiên cookie, không tạo query dev-user.

CSWSH — Cross-Site WebSocket Hijacking, tức trang độc mở socket bằng cookie của nạn nhân — được chặn bằng Origin và cookie Strict/Secure. CORS không bảo vệ WebSocket; không bỏ Origin vì kết nối chỉ đọc, vì trạng thái hiện diện vẫn nhạy cảm. Quyền event v1: cả owner/member/guest đọc `DeviceView`, `CommandSummary`, `AlertSummary` tối thiểu; không event chứa audit hay membership. Validate device/command belongs-to-home trước publish và một lần nữa ở serializer, không dùng `home_id` do client hoặc raw HA cung cấp.

Giới hạn còn lại: thay đổi quyền trực tiếp DB có cửa sổ tối đa 30 s trước khi bị phát hiện; frame đã gửi không thu hồi được. Test xác minh không có event mới sau invalidation đã được xử lý. Nếu cần không có cửa sổ nào thì phải kiểm DB trước từng send hoặc dùng cơ chế invalidation bền; chưa có yêu cầu đó cho pilot, cần chủ dự án duyệt D2.

DB timeout không đồng nghĩa worker thread đã dừng: PgConnection hiện chạy trong thread và có lock. Revalidation cần một truy vấn đang chạy tối đa mỗi session, một batch scheduler có concurrency≤4 và pending≤64; query timeout phía PostgreSQL≤1 s, deadline ngoài2 s. Không tạo lần kiểm mới khi worker cũ còn chạy, không nhả capacity theo cancellation coroutine (giữ bài học R4 Sprint 1). Nếu worker bị kẹt, đóng stream theo lease và ngừng admission thay vì tích hàng đợi thread vô hạn. AC-08-8/10 kiểm hủy/timeout/worker completion.

## 6. Event Hub, sức chứa và lỗi

Hub dùng publisher/subscriber — nơi phát và nơi đăng ký nhận sự kiện — trong một event loop. Registry khóa theo `home_id`, connection ID nội bộ, session ID; không lộ ra wire. Injection một giao diện sink đồng bộ vào control, không import FastAPI từ control/domain. Transport và auth nằm ở API; hub/projection tại package đề xuất `realtime/`. Fan-out tối đa 64 lần enqueue/event, không tạo task cho từng lần publish.

| Tham số đề xuất | Giá trị ban đầu | Khi vượt / cách kiểm |
|---|---|---|
| Kết nối toàn tiến trình / mỗi nhà / mỗi phiên | 64 / 32 / 4 | Giữ chỗ quota nguyên tử sau auth; từ chối thêm, trả capacity trong finally |
| Handshake đang xử lý | 16, deadline 5 s | Không nhận vô hạn task chờ DB |
| Tần suất handshake | 20/phút/peer IP tin cậy | Map tối đa 1.024 peer, TTL 120 s, quá trần từ chối admission; không dựa IP client tự khai |
| Queue mỗi connection | 128 event **và** 256 KiB serialized bytes | Cả hai đều là hard limit, tính cả frame đang gửi |
| Event / snapshot | 64 KiB / 1 MiB UTF-8 | Trước enqueue/send kiểm bytes; serializer lỗi → invalidate stream |
| Send timeout | 2 s | Đóng 1013, bỏ queue, không chờ ở ControlService |
| Ping interval / pong timeout | 20 s / 10 s | Uvicorn transport ping/pong, đóng peer chết; kiểm proxy idle > 60 s |
| Compression | Tắt per-message deflate | Giảm CPU và rủi ro nén dữ liệu nhạy cảm |
| Shutdown grace | 5 s | Dừng admission, đóng 1001, cancel/join sender, receiver và auth task, bỏ registry |

Backpressure là cách kiểm soát khi bên nhận chậm hơn tốc độ gửi. Khi queue đầy **không** chờ, không drop một event rồi tiếp tục: đánh dấu connection không còn đồng bộ, loại khỏi routing ngay và đóng 1013 bằng tác vụ cleanup có trần. Client reconnect lấy snapshot. Một sender task duy nhất/connection giữ thứ tự; receiver chỉ phát hiện disconnect hoặc frame cấm. Bất kỳ nhánh lỗi nào cũng unregister trong finally. Auth scheduler chia batch nhỏ, có timeout; encode snapshot bị giới hạn kích thước, đo trước khi cân nhắc offload CPU. Không giữ lock qua DB/network await.

Trần queue serialized khoảng 16 MiB cho 64 connection, cộng snapshot đang serialize, object overhead, transport buffers và registry. Đây không phải cam kết tổng RSS — bộ nhớ tiến trình thực tế phải đo M-08-3. Dùng payload bytes bất biến chia sẻ giữa client cùng nhà, vẫn tính byte-budget từng queue. Không dùng queue vô hạn để "không mất dữ liệu". Lỗi ghi audit giữ cách xử lý Sprint 1, metric/cảnh báo không được tạo vòng lặp tự phát vô hạn.

### Cấu hình dự kiến

Các key mới chỉ là thiết kế, chưa thêm Settings/.env.example. Validate số dương, quan hệ per-session≤per-home≤total, byte-budget≥event limit; không cho0 nghĩa là vô hạn.

| Key env dự kiến | Mặc định / đơn vị |
|---|---|
| `SMARTHOME_REALTIME_MAX_CONNECTIONS` / `_MAX_CONNECTIONS_PER_HOME` / `_MAX_CONNECTIONS_PER_SESSION` | 64 /32 /4 |
| `SMARTHOME_REALTIME_QUEUE_EVENTS` / `_QUEUE_BYTES` | 128 /262144 bytes |
| `SMARTHOME_REALTIME_EVENT_MAX_BYTES` / `_SNAPSHOT_MAX_BYTES` | 65536 /1048576 bytes |
| `SMARTHOME_REALTIME_SEND_TIMEOUT_S` | 2 s |
| `SMARTHOME_REALTIME_REVALIDATE_S` / `_AUTH_LEASE_S` | 15 /30 s, lease≤60 s và lớn hơn chu kỳ+DB deadline |

Trần handshake/message/heartbeat tại bảng trên là hằng số bảo vệ ban đầu, thay đổi phải cập nhật test/config docs. Không dựa vào việc env chưa triển khai để tuyên bố có rate limit hiện tại.

## 7. Đo độ trễ và kiểm thử

Yêu cầu ROADMAP giữ nguyên: client LAN nhận cập nhật trong **≤ 500 ms** sau backend nhận StateReport. Không đổi thành trung bình 500 ms.

| Phép đo | Điểm đầu / cuối | Mục tiêu đề xuất và bằng chứng |
|---|---|---|
| M-08-1 | `t0` ở đầu listener ControlService khi StateReport được giao, trước validate/apply; `t1` khi client parse xong frame tương ứng | Workload chuẩn 10 thiết bị, 8 kết nối/2 nhà (4 mỗi nhà), 10 report/s trong 10 phút sau warmup 30 s. Mọi mẫu hợp lệ `t1-t0≤500 ms`, báo p50/p95/p99/max, số mất/loại và tỷ lệ đạt, không loại outlier để pass |
| M-08-2 | Sonde event loop mỗi 10 ms, trễ thực so với lịch | Cùng tải chuẩn: p99 ≤ 20 ms, max < 50 ms; kiểm song song đăng nhập, REST command và snapshot |
| M-08-3 | Tải 64 connection/2 nhà, 100 report/s trong 15 phút và burst 500/s trong 10 s, một client không đọc | Không chặn control, queue không vượt hard limit, client chậm bị cắt ≤ 2 s sau overflow/send timeout. RSS tăng < 128 MiB so warm baseline, không tăng dần sau 10 chu kỳ connect/disconnect; báo CPU/RSS/file descriptors/task count. 500 ms chỉ là báo cáo ở tải vượt workload chuẩn, không tự coi đạt pilot |

Đo cùng máy bằng monotonic clock trong harness tự động để tách lỗi giao thức. Đo LAN thật dùng backend/client riêng, đồng bộ NTP và ghi sai số ≤ 5 ms; nếu sai số lớn hơn thì dùng cận trên có sai số hoặc ghi chưa đủ bằng chứng, không lấy RTT/2 làm latency thật. Payload đo có trace mapping trong harness, không bổ sung secret hay timestamp monotonic vô nghĩa giữa máy vào production schema. Report bị reject stale/invalid được đếm riêng; cập nhật command từ report được đo tới cả `device.view` và `command.updated` nếu có.

Unit: schema/bytes, seq, attach race, duplicate, gap, immutable DTO, overflow và cleanup. Integration: cookie Secure trên HTTPS, Origin, hai nhà có external_ref giống nhau, idle/absolute expiry, logout, revoke qua CLI, role change, DB lỗi, shutdown và REST idempotency không đổi. Uvicorn thật xác nhận subprotocol, close code, ping/pong và proxy. Mỗi AC có ca dương/âm ở [ma trận nghiệm thu](../../08_quality_assurance/SPRINT2_ACCEPTANCE.md).

**Chưa đo M-08-1…3.** Test hiện tại chỉ chứng minh Sprint 1; CI/máy dev không thay benchmark máy đích. Bước tiếp: chủ dự án duyệt ADR 0007 và D1/D2/D5 ở review; sau đó thực hiện S2-01…04, S2-10…12.

## 8. Đồng bộ review R1–R2 và mốc 2A

Hook event phải phản ánh gate/candidate/deadline theo LLD09 §10; pending để giữ chỗ trước durable commit không phải bằng chứng đã gửi thiết bị. Snapshot/view giữ last-known value cùng latest quality/connectivity; command.updated thể hiện outcome lịch sử, không đổi succeeded cũ thành lỗi khi thiết bị offline sau đó. Realtime 2A dùng simulator qua cùng gate, test report trong send và timeout task bị trì hoãn. Không mở thêm command path hoặc thay auth/queue/transport đã đề xuất.

## Nền hợp đồng đã triển khai ở S2-01

Bốn DTO strict/frozen, UTC, finite numeric, sequence an toàn và tuple bất biến nằm trong `realtime/contracts.py`; sink đồng bộ và allowlist capture ở `control/events.py`, `ControlService`. [Hồ sơ code và giới hạn](../../05_backend/S2-01_EVIDENCE_EVENTS.md) là nguồn giải thích thực thi. `preload_active` phát lỗi overflow thay vì cắt ngầm. Chưa có stream_id/seq allocator, fan-out, attach, auth hay endpoint; trần byte và hiệu năng phải kiểm ở S2-02/04/11. ADR 0007 hiện Accepted; các từ Proposed trong phần thiết kế ban đầu là lịch sử trước duyệt.

## Hiện thực S2-02 của mục 3 và 6

[Hồ sơ thực thi](../../05_backend/S2-02_REALTIME_EVENT_HUB.md) là nguồn giải thích code; mục này chỉ ghi các lựa chọn cụ thể hóa thiết kế:

| Thiết kế LLD | Hiện thực | Ghi chú |
|---|---|---|
| Attach nguyên tử, refresh stale trước snapshot | `EventHub.attach` gồm quota → generation → refresh → snapshot → đăng ký trong một lời gọi đồng bộ | Gọi lồng vào hub bị từ chối (`_enter`) |
| Queue 128 event và 256 KiB, tính cả frame đang gửi | `Subscription.begin_delivery/complete_delivery` | Tràn → `RESYNC_REQUIRED` (1013), bỏ khỏi routing, quota giữ đến `release()` |
| Mất capture → invalidate, rebuild, `stream_id` mới | `_ready` so `event_capture_generation`; rebuild chỉ đọc runtime sau hydrate | Reset → `STREAM_RESET` (1012); rebuild gộp qua một `call_soon` |
| Preload rồi hook mọi mutation | `RealtimeService.hydrate`: revision lệnh trước/sau preload, `adopt_awaiting` + `rebuild` cùng bước | Overflow/lỗi → `UNAVAILABLE`, REST vẫn chạy, thử lại có back-off |
| Stale timer 250 ms, expiry qua ControlService | `RealtimeService.tick`, `ControlService.expire_due_confirmations` | Không tạo StateReport giả, không sửa `observed_at` |
| 127 cảnh báo + `ALERT_LIMIT` | `AlertBook` | `ALERT_LIMIT` chỉ hết khi projection dựng lại |

Chưa có route, auth, send timeout, ping/pong hay biến môi trường `SMARTHOME_REALTIME_*`; S2-03/S2-04 đảm nhận. Trần hàng đợi đã có test xác định; M-08-1/2/3 vẫn chưa đo.

## Hiện thực S2-03 của mục 5

[Hồ sơ thực thi S2-03](../../05_backend/S2-03_WEBSOCKET_SECURITY.md) là nguồn giải thích code và test; bảng dưới chỉ ghi lựa chọn cụ thể hóa thiết kế:

| Thiết kế LLD §5 | Hiện thực | Ghi chú |
|---|---|---|
| Entry dependency nhận `HTTPConnection`, dispatch theo scope | `security.authenticate_connection`: HTTP → `authenticate_request` không đổi; WebSocket → `ws_security.authenticate_websocket`; loại khác 401 | WS route phải nằm trong `app.state.ws_routes` (hiện rỗng); route chỉ đọc `get_ws_authorization` |
| Origin chính xác, không Host fallback, HTTPS/WSS ngoài local/test | `origin_denial` trên danh sách header thô | Danh sách rỗng bị từ chối cả ở local/test |
| `revalidate_session` không touch | `AuthService.revalidate_session` + `PostgresAuthStore.session_authorization` (một giao dịch, `statement_timeout` cục bộ) | Dùng chung `AuthService._usable` với HTTP |
| Kiểm 15 s, lease 30 s, deadline phiên, không gia hạn khi đang chờ | `WsAuthorization` (đồng hồ đơn điệu), `WsAuthService.start_due_revalidations` | Lease tính từ mốc **bắt đầu** kiểm |
| Concurrency 4, pending 64, một truy vấn/phiên, DB ≤ 1 s, deadline ngoài 2 s | `RevalidationGate` | Slot chỉ trả khi worker thật sự xong |
| Hook sau commit | `session_revoked`, `user_sessions_revoked`, `user_disabled`, `membership_changed` gọi từ route sau khi store trả về | CLI/SQL phát hiện bằng kiểm lại |
| 4401 / 1011 | `CloseDecision`, `CloseReason.AUTH_REVOKED/AUTH_UNAVAILABLE` | Transport S2-04 gửi close frame |

Chưa có: route stream, sender/receiver, send timeout, ping/pong, giới hạn bắt tay 16/5 s và 20/phút/IP (thuộc S2-04), biến môi trường `SMARTHOME_REALTIME_*`. Thời điểm đóng socket thật chưa được đo.

## Hiện thực S2-04 của mục 2, 4, 6 và 7

[Hồ sơ thực thi S2-04](../../05_backend/S2-04_WEBSOCKET_DELIVERY.md) là nguồn giải thích code và test; bảng dưới chỉ ghi lựa chọn cụ thể hóa thiết kế:

| Thiết kế LLD | Hiện thực | Ghi chú |
|---|---|---|
| §2 Endpoint, subprotocol, JSON text | `api/routes/stream.py`, `STREAM_ROUTE` là mục duy nhất của `AUTHENTICATED_WS_ROUTES` | Hub giữ bytes chung; transport gửi text frame |
| §3 Snapshot trước, không khoảng hở | `attach_authorized` + `authorize()`/`ensure_open()` ngay trước snapshot | Generation đổi trước khi gửi → 1012, snapshot không được gửi |
| §4 Client, reconnect | `realtime/client.py` (`StreamCache`, `ReconnectPolicy`) | Harness tham chiếu, chưa phải frontend |
| §6 Sender/receiver, backpressure | `StreamConnection`: 4 task, hủy + join rồi mới đóng; trả quota trong `finally` | Timeout gửi 2 s → 1013 |
| §6 Bắt tay 16/5 s, 20/phút/IP, 1.024 IP, TTL 120 s | `WsAuthLimits`, `PeerRateLimiter` | Kiểm trước truy vấn DB |
| §6 Ping/pong, nén, shutdown | `api/server.py`: websockets-sansio, 20/10 s, tắt nén, inbound 4096 byte, grace 5 s | Uvicorn tự đóng WS bằng **1012** khi tắt, trước lifespan; 1001 chỉ cho stream còn mở lúc lifespan dừng |
| §6 Cấu hình | Biến `SMARTHOME_REALTIME_*` đã thêm vào `Settings` và `.env.example` | Bảng "Cấu hình dự kiến" giờ là cấu hình thật |
| §7 Đo | `scripts/measure_stream_latency.py` dùng mốc t0/t1 của M-08-1 | Chỉ thăm dò cục bộ; M-08-1/2/3 **chưa đo** |
