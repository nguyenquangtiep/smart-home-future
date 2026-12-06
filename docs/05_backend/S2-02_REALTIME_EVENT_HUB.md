# S2-02 — Projection theo nhà và Event Hub có giới hạn

> **Tóm tắt — 2026-12-04.** S2-02 xây phần hạ tầng realtime **không phụ thuộc transport**: nhận sự kiện bất biến từ `ControlService`, giữ một projection nhất quán cho từng nhà và phân phối sự kiện có thứ tự vào hàng đợi có trần của từng subscriber. Snapshot và đăng ký nhận sự kiện xảy ra trong một bước đồng bộ, nên không có khoảng hở làm mất sự kiện. Khi một lần capture bị mất, stream của nhà đó bị vô hiệu hóa và dựng lại từ trạng thái runtime với `stream_id` mới. Chưa có route WebSocket, xác thực WebSocket hay kết nối Home Assistant (HA). P0 vẫn **7/18**; M-07-1, M-08, M-09 vẫn pending. Baseline: `2e7da04d14b1560f3691706b351b9705772a86ba`, nhánh `feat/s2-02-realtime-event-hub`.

## 1. S2-02 giải quyết vấn đề gì

Sau S2-01, `ControlService` đã sao chép một bản công khai, bất biến của thiết bị/lệnh tại đúng thời điểm thay đổi (capture), nhưng chưa có ai nhận bản đó. Dashboard và Digital Twin tương lai cần hai thứ: một **ảnh chụp đầy đủ** khi mới kết nối, rồi **các thay đổi theo đúng thứ tự** sau đó. Nếu làm sai, giao diện có thể hiển thị đèn đang tắt trong khi thực tế đã bật mà không hề biết mình bị lệch.

Ví dụ thực tế: chủ nhà mở ứng dụng đúng lúc người khác bấm công tắc tay. Nếu server chụp ảnh trước rồi mới đăng ký nhận sự kiện, báo cáo "đèn bật" rơi vào khe giữa hai bước và bị mất vĩnh viễn trên màn hình đó. S2-02 loại bỏ khe này và bảo đảm mọi mất mát đều **phát hiện được**, không bao giờ âm thầm.

| Khái niệm | Là gì | Vì sao cần |
|---|---|---|
| Projection | Bản trạng thái công khai hiện tại của một nhà: thiết bị, lệnh đang hoạt động, cảnh báo, phiên bản cấu hình, `stream_id`, con trỏ `seq` | Snapshot cần đọc nhanh, đồng bộ, không truy vấn DB |
| Event Hub | Nơi nhận capture, cập nhật projection, cấp `seq`, tuần tự hóa một lần và đưa vào hàng đợi từng subscriber | Tách `ControlService` khỏi tốc độ của client |
| Subscriber | Một kết nối tương lai (S2-04) đã được nhận vào, có hàng đợi riêng | Client chậm không làm chậm client khác |
| `stream_id` | UUID của một "đời" projection; đổi mỗi lần dựng lại | Client biết phải lấy snapshot mới |
| `seq` | Số thứ tự tăng đúng 1 cho mỗi sự kiện công khai trong một stream | Client phát hiện khoảng trống |
| Capture generation | Bộ đếm `ControlService.event_capture_generation[home_id]`, tăng khi capture thất bại | Hub biết projection không còn đầy đủ |

## 2. Thành phần và vị trí code

| File | Lớp / hàm chính | Trách nhiệm |
|---|---|---|
| `src/smarthome/realtime/limits.py` | `RealtimeLimits`, `CloseReason`, `CLOSE_CODES`, `AdmissionError`, `SubscriptionClosedError`, `ProjectionIntegrityError`, `MAX_SEQ` | Giới hạn LLD, mã đóng trung lập với transport, lỗi có mã cố định |
| `src/smarthome/realtime/queue.py` | `Subscription.offer/begin_delivery/complete_delivery/wait/close/release` | Hàng đợi một subscriber, tính số lượng, byte và frame đang gửi |
| `src/smarthome/realtime/projection.py` | `HomeProjection.apply_device/apply_command/apply_alert/snapshot_data` | Trạng thái hiện tại của một nhà, kiểm quyền sở hữu, không giữ lịch sử |
| `src/smarthome/realtime/alerts.py` | `AlertBook`, `device_conditions`, `command_conditions`, `make_alert`, `alert_id` | Vòng đời cảnh báo có trần, chống trùng, `ALERT_LIMIT` |
| `src/smarthome/realtime/hub.py` | `EventHub.capture/attach/refresh/check/rebuild/mark_unavailable/close`, `ProjectionSource`, `Attachment`, `HomeState` | Điều phối projection, sequence, fan-out, vô hiệu hóa và dựng lại |
| `src/smarthome/realtime/service.py` | `ControlProjectionSource`, `RealtimeService.hydrate/tick/start/stop` | Nối hub với `ControlService`, preload có giới hạn, bộ lập lịch |
| `src/smarthome/control/execution.py` | `public_device_view`, `public_command`, `active_command_summaries`, `command_revision`, `adopt_awaiting`, `expire_due_confirmations`, `storage_alert`, `_capture_storage`, `_remember_unsaved` | Điểm đọc trạng thái runtime đồng bộ, nhận lệnh chờ xác nhận từ preload, hết hạn qua chuyển trạng thái chuẩn |
| `src/smarthome/bootstrap.py` | `build_control(..., event_sink)`, `build_realtime` | Tạo hub trước `ControlService`, hydrate sau recover/resync |
| `src/smarthome/api/main.py` | `lifespan` | Khởi động bộ lập lịch, dừng nó trước khi đóng store |

`realtime/` chỉ phụ thuộc `control.events`, `control.commands` và DTO công khai; `control/` không import `hub`. `RealtimeService` chỉ tham chiếu kiểu `ControlService` khi kiểm tra kiểu, nên không có vòng import. Không có Redis, Kafka, microservice hay hạ tầng lưu trữ mới.

## 3. Luồng dữ liệu: từ capture tới hàng đợi

```mermaid
flowchart LR
    C["ControlService<br/>mutation đồng bộ"] -->|"capture CapturedEvent"| H["EventHub.capture"]
    H --> G{"capture generation<br/>còn khớp?"}
    G -->|"không"| R["Vô hiệu hóa nhà<br/>đóng subscriber STREAM_RESET"]
    G -->|"có"| O{"device/command<br/>thuộc nhà?"}
    O -->|"không"| X["ProjectionIntegrityError<br/>vô hiệu hóa, ControlService tăng generation"]
    O -->|"có"| P["HomeProjection.apply_*<br/>bỏ qua bản trùng"]
    P --> A["AlertBook<br/>cảnh báo dẫn xuất"]
    P --> S["seq = seq + 1<br/>tuần tự hóa một lần"]
    A --> S
    S --> Q1["Queue subscriber 1"]
    S --> Q2["Queue subscriber 2"]
    S -->|"vượt trần"| Z["Đóng RESYNC_REQUIRED<br/>bỏ khỏi routing"]
```
*Hình 1. Capture tới projection và hàng đợi. Toàn bộ đường đi là đồng bộ: không `await`, không I/O mạng/DB, không tạo task cho mỗi sự kiện.*

Đầu vào là `CapturedEvent` (S2-01) với `home_id` do `ControlService` lấy từ đối tượng thật. Đầu ra là frame JSON UTF-8 dạng `bytes`, đúng schema `DeviceEvent`, `CommandEvent` hoặc `SafetyEvent`. Một sự kiện được tuần tự hóa đúng một lần và **cùng một đối tượng `bytes`** được đưa vào hàng đợi của mọi subscriber cùng nhà; test `test_strict_sequence_shared_immutable_bytes_and_schema` kiểm bằng phép so sánh `is`.

Quy tắc projection:

- Thiết bị: thay toàn bộ `DeviceView` theo ID; bản giống hệt không phát sự kiện và không tốn `seq`.
- Lệnh: `requested`, `awaiting_confirmation`, `dispatching`, `dispatched` nằm trong `active_commands`. Lệnh vào trạng thái cuối bị **bỏ khỏi projection**, nhưng sự kiện cuối vẫn được giao cho subscriber hiện có. Lệnh cuối chưa từng thấy (ví dụ cập nhật đối soát sau restart) được giao rồi bỏ, không lưu. Không có bộ nhớ lịch sử lệnh.
- Quyền sở hữu: `device_id` phải thuộc tập thiết bị của nhà; một `command.id` đang hoạt động ở nhà khác bị từ chối; cảnh báo chỉ được tham chiếu thiết bị/lệnh của chính nhà đó. Vi phạm làm stream của nhà đó bị đặt lại, nhà khác không bị ảnh hưởng.

## 4. Snapshot và attach nguyên tử

`EventHub.attach(home_id, session_key)` làm toàn bộ việc sau trong **một lời gọi đồng bộ**:

1. Kiểm quota (tổng 64, mỗi nhà 32, mỗi phiên 4).
2. Kiểm capture generation; dựng lại nếu nhà đang không hợp lệ.
3. `refresh`: đọc lại `DeviceView` hiện hành; nhãn nào đổi (ví dụ chuyển sang `stale`) được **phát qua đường xuất bản bình thường** cho subscriber hiện có trước.
4. Tạo `Snapshot` bất biến tại `seq` hiện tại, tuần tự hóa, kiểm trần 1 MiB và trần số lượng của DTO.
5. Đăng ký `Subscription` với `snapshot_seq` bằng `seq` đó.

```mermaid
sequenceDiagram
    participant T as Transport S2-04
    participant H as EventHub
    participant P as HomeProjection
    participant C as ControlService
    T->>H: attach(home_id, session_key)
    Note over H: Một bước đồng bộ, không await
    H->>C: đọc DeviceView hiện hành
    H->>P: refresh, phát thay đổi stale với seq N
    H->>P: chụp snapshot tại seq N
    H->>H: đăng ký Subscription, snapshot_seq = N
    H-->>T: Attachment(snapshot, frame, subscription)
    C->>H: capture sự kiện mới
    H->>H: seq N+1 vào queue subscriber
    T->>T: gửi snapshot N, rồi begin_delivery N+1
```
*Hình 2. Mọi sự kiện trước attach nằm trong snapshot; mọi sự kiện sau attach nằm trong queue với `seq` lớn hơn. Event loop không thể chen một capture vào giữa vì attach không nhường quyền điều khiển.*

Vì sao phải nguyên tử: nếu có một `await` (ví dụ đọc DB) giữa lúc chép projection và lúc đăng ký queue, một báo cáo có thể được capture trong khoảng đó, không nằm trong snapshot và cũng không vào queue. Client sẽ không bao giờ biết. Hub cũng từ chối gọi lồng: nếu nguồn dữ liệu hoặc sink gọi ngược vào hub trong lúc hub đang xử lý, `_enter` báo lỗi và hub fail-closed (`test_reentrant_calls_from_a_source_or_sink_are_refused`).

Refresh trước attach là bắt buộc. Nếu chỉ cập nhật projection rồi chụp snapshot, client mới thấy `stale` nhưng client cũ không nhận sự kiện nào, và bộ hẹn giờ lần sau thấy "không đổi" nên cũng không phát. `test_stale_view_is_published_to_existing_subscribers_before_new_snapshot` kiểm client cũ nhận `seq 1` với `stale` và snapshot mới mang `seq 1`.

## 5. Sequence ngăn mất đồng bộ âm thầm

`seq` bắt đầu từ 0 ở mỗi stream mới, tăng đúng 1 cho mỗi sự kiện công khai, kể cả khi chưa có subscriber. Snapshot mang `seq` hiện tại và không tăng nó. Client áp dụng `seq = last + 1`, bỏ bản trùng `seq <= last`, và coi `seq > last + 1` hoặc `stream_id` đổi là mất đồng bộ (thuật toán client thuộc S2-04 và P0-11/12). Hub không bao giờ bỏ một sự kiện rồi tiếp tục cùng stream: mọi trường hợp không giao được đều đóng subscriber hoặc đặt lại stream. Khi `seq` chạm `MAX_SEQ` (2^53 − 1), lần phát tiếp theo đặt lại stream (`test_sequence_exhaustion_resets_the_stream`).

## 6. Ngân sách số lượng và byte

| Giới hạn (`RealtimeLimits`) | Giá trị | Áp dụng ở đâu |
|---|---|---|
| `max_connections` / `_per_home` / `_per_session` | 64 / 32 / 4 | `attach`; vượt thì `AdmissionError` với `GLOBAL_LIMIT`, `HOME_LIMIT`, `SESSION_LIMIT`, không giữ quota |
| `queue_events` | 128 | `Subscription.offer`, **tính cả frame đang gửi** |
| `queue_bytes` | 262144 | `Subscription.offer`, tính cả frame đang gửi |
| `event_max_bytes` | 65536 | `_publish`; vượt thì `EventTooLargeError`, đặt lại stream |
| `snapshot_max_bytes` | 1048576 | `attach`; vượt (hoặc vượt 200 thiết bị/500 lệnh/128 cảnh báo) thì `SNAPSHOT_LIMIT` |

Cấu hình bị kiểm khi tạo: số nguyên dương (không nhận `bool`, không có "0 là vô hạn"), `per_session ≤ per_home ≤ total`, `queue_bytes ≥ event_max_bytes`, `snapshot_max_bytes ≥ event_max_bytes`.

Giao frame hai bước để frame đang ghi ra socket vẫn được tính:

```python
frame = sub.begin_delivery()  # frame đầu thành in-flight, vẫn chiếm count và bytes
await websocket.send_bytes(frame)
sub.complete_delivery()  # lúc này mới trả count và bytes
```

Ví dụ với `queue_events=2`: có hai frame, bắt đầu gửi frame thứ nhất (còn tính), thêm frame thứ ba thì tổng là 3 > 2 nên subscriber bị đóng (`test_in_flight_frame_stays_accounted_until_delivery_completes`). Chỉ một sender cho mỗi subscription: gọi `begin_delivery` khi frame trước chưa xong là lỗi lập trình.

## 7. Cô lập subscriber chậm

```mermaid
sequenceDiagram
    participant C as ControlService
    participant H as EventHub
    participant F as Subscriber khỏe
    participant S as Subscriber chậm
    C->>H: capture seq 128
    H->>F: offer seq 128, đã drain nên còn chỗ
    H->>S: offer seq 128, đạt 128 event
    C->>H: capture seq 129
    H->>F: offer seq 129 thành công
    H->>S: offer thất bại vì vượt count hoặc bytes
    H->>S: close RESYNC_REQUIRED, xóa queue
    H->>H: bỏ S khỏi routing ngay
    Note over S: begin_delivery báo SubscriptionClosedError, transport đóng 1013
    Note over C: capture trả về ngay, không chờ
```
*Hình 3. Tràn hàng đợi chỉ ảnh hưởng đúng subscriber chậm; `ControlService` và subscriber khỏe tiếp tục.*

Khi `offer` thất bại, hub không chờ và không bỏ một sự kiện rồi tiếp tục. Subscription bị đóng với `CloseReason.RESYNC_REQUIRED` (tương ứng mã 1013 trong `CLOSE_CODES`), hàng đợi bị xóa để frame cũ không bị gửi như thể không có gì mất, và subscriber bị loại khỏi routing ngay. **Quota vẫn được giữ** đến khi transport gọi `Subscription.release()` trong `finally`; nhờ vậy client không thể mở kết nối mới trong khi socket cũ chưa đóng xong. `release()` idempotent: gọi hai lần chỉ trả quota một lần.

## 8. Khi capture thất bại

`ControlService` không bao giờ để lỗi realtime làm hỏng điều khiển thiết bị: lỗi serialize hoặc lỗi của sink chỉ làm tăng `event_capture_generation[home_id]` và ghi mã `EVENT_CAPTURE_FAILED`. S2-02 biến tín hiệu này thành quy trình phục hồi:

```mermaid
flowchart TD
    F["Capture thất bại<br/>generation tăng"] --> D{"Hub phát hiện ở<br/>capture, attach, refresh,<br/>begin_delivery hoặc tick"}
    D --> I["Nhà chuyển INVALID<br/>đóng subscriber STREAM_RESET<br/>xóa queue chưa gửi"]
    I --> B["Một callback call_soon gộp<br/>hoặc attach/tick tiếp theo"]
    B --> H{"Nhà đã hydrate?"}
    H -->|"có"| R["Dựng lại từ runtime ControlService<br/>không đọc DB"]
    H -->|"không"| U["UNAVAILABLE<br/>chờ preload an toàn"]
    R --> OK{"Đọc runtime được?"}
    OK -->|"có"| N["stream_id mới, seq 0<br/>generation = hiện tại, READY"]
    OK -->|"không"| U2["UNAVAILABLE REBUILD_FAILED<br/>tick thử lại"]
    N --> S["Client phải lấy snapshot mới"]
```
*Hình 4. Phục hồi an toàn. Không có trạng thái nào tiếp tục giao một chuỗi trông như khỏe sau khi đã mất một capture.*

Chi tiết quan trọng:

- Phát hiện **trước** khi giao: `begin_delivery` gọi `_before_delivery`, so generation trước khi lấy frame; frame đang xếp hàng từ trước lỗi bị bỏ (`test_capture_generation_change_resets_stream_and_requires_fresh_snapshot`).
- Trong lúc nhà không hợp lệ, capture mới bị **cố ý bỏ qua**: lần dựng lại sẽ đọc trạng thái runtime, vốn đã chứa thay đổi đó (`test_event_arriving_during_rebuild_window_is_not_lost`).
- Dựng lại được gộp: nhiều lần vô hiệu hóa chỉ đặt một `loop.call_soon`, không tạo task (`test_coalesced_rebuild_runs_without_task_per_event`).
- Cảnh báo dẫn xuất từ runtime (`DEVICE_UNAVAILABLE`, `STATE_UNVERIFIABLE`, `STORAGE_DEGRADED`) được tính lại; cảnh báo không tái tạo được (`COMMAND_UNVERIFIED`, `GATEWAY_OFFLINE` từ nguồn ngoài) được mang sang stream mới.

## 9. Đối chiếu runtime và dữ liệu bền

Nguyên tắc: **sau khi hydrate, runtime là nguồn chuẩn** cho lệnh đang hoạt động của nhà đó, và mọi lần dựng lại chỉ đọc runtime. Vì vậy một bản ghi DB cũ do lưu best effort thất bại không thể ghi đè kết quả runtime mới hơn.

Hydrate là lần duy nhất đọc DB, chạy lúc khởi động (sau `recover`, resync simulator và `reconcile_interrupted`) và khi thử lại:

| Bước | Hàm | Đồng bộ? | Bảo vệ |
|---|---|---|---|
| Ghi lại revision lệnh của nhà | `ControlService.command_revision` | Có | Tăng ở mọi `_capture_command`, kể cả khi capture lỗi |
| Đọc preload có giới hạn | `store.preload_active(home_id, 500)` | **Await duy nhất** | Overflow → `PRELOAD_OVERFLOW`, không cắt bớt |
| So revision | `RealtimeService.hydrate` | Có | Khác → bỏ kết quả đọc, thử lại tối đa 3 lần, rồi `PRELOAD_RACE` fail-closed |
| Nhận lệnh chờ xác nhận | `ControlService.adopt_awaiting` | Có | Chỉ `awaiting_confirmation`, đúng nhà/thiết bị; bỏ ID runtime đang giữ hoặc có kết quả chưa lưu |
| Dựng projection | `EventHub.rebuild(home_id, hydrated=True)` | Có | Cùng bước đồng bộ với `adopt_awaiting` |

`ControlService._remember_unsaved` ghi nhớ (tối đa `UNSAVED_LIMIT = 1024`) các lệnh mà lần lưu best effort mới nhất thất bại; lần lưu thành công sau đó xóa dấu. Vượt trần thì `durable_state_uncertain(home_id)` thành đúng và hydrate từ chối với `DURABLE_STATE_UNCERTAIN` thay vì tin một bản đọc DB có thể cũ.

Ví dụ F1: preload lúc khởi động lỗi nên nhà chưa sẵn sàng; trong lúc đó REST đọc lệnh `stored-1` từ DB, lệnh hết hạn, nhưng lưu `expired` thất bại nên DB vẫn ghi `awaiting_confirmation`. Lần thử lại đọc được dòng cũ đó, nhưng `adopt_awaiting` bỏ qua vì `stored-1` nằm trong tập chưa lưu; snapshot không hồi sinh lệnh (`test_stale_durable_record_after_failed_save_is_never_revived`). Tương tự, dòng `dispatching` mà `recover()` không lưu được `interrupted` không bao giờ được nhận lại (`test_startup_order_recover_then_hydrate_adopts_only_awaiting`).

Giới hạn còn lại: qua một lần **restart tiến trình**, runtime cũ mất; DB là nguồn duy nhất. Lệnh chờ xác nhận mà lần trước đã hết hạn nhưng chưa lưu được sẽ xuất hiện lại như đang chờ, rồi bộ lập lịch cho hết hạn ngay vì `confirmation_expires_at` đã qua. Đây là hành vi đúng với dữ liệu bền hiện có, không phải đối soát thành công giả.

## 10. Bộ hẹn giờ stale, hết hạn xác nhận và khởi động

`RealtimeService.tick()` là một lượt có giới hạn; `start()` tạo **một** task chạy tick mỗi 250 ms:

1. Nhà chưa hydrate: thử lại hydrate sau thời gian chờ `retry_s` (mặc định 5 s, theo đồng hồ monotonic).
2. Nhà đã hydrate: `hub.check` so generation và dựng lại nếu cần, rồi `hub.refresh` phát những `DeviceView` thực sự đổi.
3. `ControlService.expire_due_confirmations(limit=64)` cho hết hạn lệnh chờ xác nhận quá hạn qua `_expire_if_due` → `_finish` → capture, lưu, audit như mọi chuyển trạng thái khác.

Refresh dùng cùng đồng hồ với `StateStore` (`ControlService.now()`), không tạo `StateReport` giả và không sửa `observed_at` (`test_stale_timer_publishes_once_without_synthetic_reports` kiểm đối tượng observation không đổi). `stop()` hủy task, chờ tối đa 5 s rồi `hub.close()` đóng mọi subscriber với `SHUTDOWN` (1001). Trong `lifespan`, bộ lập lịch dừng **trước** khi đóng store. Lỗi trong một tick chỉ ghi `REALTIME_TICK_FAILED type=<tên lớp>`, không ghi nội dung exception.

Thứ tự khởi động trong `api/main.py`: tạo `EventHub` → `build_control(..., event_sink=hub)` (recover, resync simulator, reconcile) → `build_realtime` (hydrate từng nhà) → `realtime.start()`. Capture trong lúc khởi động bị bỏ cố ý vì nhà chưa hydrate; hydrate đọc trạng thái đã chứa chúng. Preload quá giới hạn hoặc lỗi không chặn khởi động: REST vẫn chạy, realtime của nhà đó `UNAVAILABLE` và được thử lại.

## 11. Vòng đời cảnh báo an toàn

| Mã | Nguồn | Kích hoạt | Kết thúc | Mức |
|---|---|---|---|---|
| `DEVICE_UNAVAILABLE` | `device_conditions` | `connectivity = offline` | Không còn offline | warning |
| `STATE_UNVERIFIABLE` | `device_conditions` | Có capability với `quality_reason` | Hết `quality_reason` | warning |
| `COMMAND_UNVERIFIED` | `command_conditions` | Lệnh `timed_out` hoặc `interrupted` | Lệnh sau trên cùng thiết bị/capability `succeeded` | warning |
| `STORAGE_DEGRADED` | `ControlService._capture_storage` | Lưu best effort kết quả lệnh thất bại | Lần lưu best effort kế tiếp thành công | critical |
| `GATEWAY_OFFLINE` | `EventHub.publish_alert` | Dành cho vòng đời gateway S2-05/09; chưa có nguồn phát | Nguồn đó gửi `resolved` | warning |
| `ALERT_LIMIT` | `AlertBook` | Đã có 127 cảnh báo cụ thể | Chỉ khi projection được dựng lại | warning |

Cảnh báo đang hoạt động bị gửi lại thì bị chống trùng (không có sự kiện, không tốn `seq`). Resolved gửi đúng một lần với cùng ID rồi bỏ khỏi snapshot. Snapshot không bao giờ quá 128 cảnh báo. `ALERT_LIMIT` không tự resolved vì như vậy là tuyên bố sai rằng không có gì bị bỏ sót. Payload chỉ có `id, code, severity, state, occurred_at, device_id, command_id`; không có raw exception, credential, danh tính người dùng hay metadata gateway (`test_alert_payload_is_allowlisted`). Capture thất bại chỉ tăng generation, không sinh cảnh báo mới, nên không có vòng lặp (`test_capture_failures_never_generate_recursive_alerts`). Lệnh bị gián đoạn **trong lúc khởi động** chưa sinh `COMMAND_UNVERIFIED` vì nhà chưa hydrate; REST vẫn trả trạng thái `interrupted`. Đây là thông báo phần mềm, **không** phải hệ thống an toàn được chứng nhận và không chứng minh gì về kiểm định vật lý.

## 12. Kiểm thử

| Rủi ro / yêu cầu | Test |
|---|---|
| Cô lập nhà, quyền sở hữu thiết bị/lệnh/cảnh báo | `test_projection_isolation_between_homes`, `test_foreign_device_or_command_is_rejected_and_resets_only_that_home`, `test_alert_ownership_is_validated` |
| Attach nguyên tử, trước/trong/sau attach | `test_attach_is_atomic_events_before_in_snapshot_after_in_queue`, `test_reentrant_calls_from_a_source_or_sink_are_refused` |
| Thứ tự, bytes bất biến dùng chung | `test_strict_sequence_shared_immutable_bytes_and_schema`, `test_event_models_round_trip`, `test_identical_update_publishes_nothing` |
| Lệnh cuối rời active set | `test_terminal_command_leaves_projection_but_update_is_delivered`, `test_awaiting_confirmation_is_an_active_command`, `test_command_lifecycle_reaches_subscriber_in_order_and_leaves_active_set` |
| Tràn count/byte, in-flight, trần event/snapshot | `test_count_overflow_closes_only_the_slow_subscriber`, `test_byte_overflow_happens_before_count_overflow`, `test_in_flight_frame_stays_accounted_until_delivery_completes`, `test_event_and_snapshot_byte_limits`, `test_snapshot_count_limit_refuses_attach_without_truncation` |
| Quota, release idempotent, cấu hình | `test_global_home_and_session_quotas_and_idempotent_release`, `test_limits_are_validated`, `test_shutdown_closes_subscribers_and_refuses_new_ones` |
| Generation, reset stream, dựng lại | `test_capture_generation_change_resets_stream_and_requires_fresh_snapshot`, `test_generation_change_is_detected_on_capture_before_publishing`, `test_rebuild_failure_fails_closed_until_runtime_can_be_read`, `test_unhydrated_home_drops_captures_and_refuses_attach`, `test_capture_failure_invalidates_stream_and_rebuilds_from_runtime` |
| F1: bản ghi DB cũ, mutation trong preload, overflow | `test_stale_durable_record_after_failed_save_is_never_revived`, `test_mutation_during_preload_forces_a_fresh_read`, `test_preload_race_that_never_settles_fails_closed`, `test_preload_overflow_fails_closed_without_truncation_then_recovers`, `test_startup_order_recover_then_hydrate_adopts_only_awaiting` |
| Stale timer, hết hạn qua ControlService | `test_stale_view_is_published_to_existing_subscribers_before_new_snapshot`, `test_stale_timer_publishes_once_without_synthetic_reports`, `test_confirmation_expiry_goes_through_control_service` |
| Cảnh báo | `test_device_alerts_are_deduplicated_and_resolved`, `test_unverified_command_alert_lifecycle`, `test_alert_capacity_and_alert_limit`, `test_snapshot_never_exceeds_128_alerts`, `test_external_alerts_survive_stream_reset_but_device_alerts_are_rederived`, `test_storage_degraded_alert_is_deduplicated_and_resolved`, `test_capture_failures_never_generate_recursive_alerts` |
| Không task mỗi sự kiện, một luồng sở hữu, bộ lập lịch | `test_coalesced_rebuild_runs_without_task_per_event`, `test_hub_is_owned_by_one_thread`, `test_wait_returns_when_a_frame_is_queued`, `test_scheduler_start_stop_and_cleanup_are_bounded`, `test_scheduler_survives_a_failing_tick` |
| Khởi động thật, PostgreSQL | `test_memory_startup_hydrates_projection_and_shutdown_stops_scheduler`, `test_postgres_startup_adopts_awaiting_and_never_revives_unfinished`, `test_postgres_preload_overflow_keeps_rest_and_marks_realtime_unavailable` |

File: [test_s2_realtime_hub.py](../../tests/unit/test_s2_realtime_hub.py) (33 ca, nguồn runtime giả), [test_s2_realtime_service.py](../../tests/unit/test_s2_realtime_service.py) (15 ca, `ControlService` thật và simulator), [test_s2_realtime_startup.py](../../tests/integration/test_s2_realtime_startup.py) (3 ca, hai ca cần PostgreSQL). Race được điều khiển bằng `asyncio.Event`, đồng hồ UTC giả và gọi `tick()` trực tiếp; không dựa vào `sleep` để "chờ cho chắc". Toàn bộ test cũ của S2-01, xác thực, RBAC, persistence và policy vẫn chạy không đổi. Kết quả chạy thật ở [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md).

Các test này chứng minh **trần hàng đợi và tính đúng logic**, không chứng minh độ trễ LAN ≤ 500 ms, độ trễ event loop hay mức RAM: M-08-1/2/3 vẫn PENDING VERIFICATION.

## 13. Finding F1–F3 từ review S2-01

| Finding | Trạng thái | Bằng chứng / yêu cầu tiếp |
|---|---|---|
| F1 — generation và bản ghi bền cũ không được làm rebuild lệch âm thầm | **Đã xử lý trong S2-02** | Mục 8–9 và các test F1 ở mục 12 |
| F2 — `StateStore.apply` suy ra `online` từ giá trị được chấp nhận; mốc connectivity độc lập trong tương lai không được bị một báo cáo giá trị không phù hợp ghi đè | **Theo dõi, chưa sửa** — S2-02 không đổi `StateStore` vì projection chỉ đọc view, không cần thay đổi này để đúng | Regression bắt buộc cho S2-07/S2-09 ở [ma trận nghiệm thu](../08_quality_assurance/SPRINT2_ACCEPTANCE.md#theo-dõi-finding-f2f3-cho-s2-07s2-09) |
| F3 — thu hồi hoặc đổi revision profile phải vô hiệu hóa khả năng xác minh và trạng thái tin cậy đang hiển thị | **Theo dõi, chưa sửa** — predicate S2-01 đã chặn xác minh khi profile đổi, nhưng chưa có loader/thu hồi profile để làm mới view | Như trên; khi có loader, thu hồi phải đi qua `_invalidate` để capture view mới |

## 14. Ranh giới còn lại và bàn giao S2-03/S2-04

- Chưa có route `GET /api/v1/homes/{home_id}/stream`, chưa có xác thực/Origin/membership cho WebSocket, chưa có send timeout 2 s, ping/pong hay close frame thật. `session_key` chỉ là chuỗi mờ do transport cấp; hub không diễn giải và không đưa ra wire.
- Biến môi trường `SMARTHOME_REALTIME_*` chưa được thêm; `RealtimeLimits()` dùng giá trị mặc định LLD. S2-04 nối cấu hình khi có endpoint.
- `GATEWAY_OFFLINE` có điểm vào (`publish_alert`) nhưng chưa có nguồn phát cho đến S2-05/S2-09.
- Không replay bền; reconnect luôn lấy snapshot mới.

Hợp đồng cho S2-04: gọi `attach` sau khi S2-03 xác thực; gửi `Attachment.frame`; vòng gửi duy nhất `await sub.wait()` → `begin_delivery()` → gửi → `complete_delivery()`; bắt `SubscriptionClosedError` và đóng bằng `CLOSE_CODES[reason]`; ánh xạ `AdmissionError.reason` sang từ chối handshake; luôn `release()` trong `finally`; kiểm lại quyền trước khi gửi snapshot (S2-03). Mọi lời gọi hub phải ở luồng event loop đã tạo hub.

## 15. Theo dõi sau review: F4–F7 (cập nhật 2026-12-06)

Review độc lập sau khi PR #7 tích hợp (main `73d672a`, [CI 47377149827](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47377149827) thành công, 620 test PostgreSQL, eval 7/7, Mermaid 65/65) tìm thêm bốn điểm. Ba điểm đã sửa trong commit nền riêng trên nhánh S2-03; chi tiết, tái hiện và test ở [hồ sơ S2-03 §9](S2-03_WEBSOCKET_SECURITY.md#9-f4f7-phát-hiện-review-s2-02-và-cách-xử-lý).

| Finding | Mức | Trạng thái | Ảnh hưởng tới mô tả ở trên |
|---|---|---|---|
| F4 — xác nhận và hết hạn cùng quyết định một lệnh | HIGH | Đã sửa | `expire_due_confirmations` (mục 10) nay đi qua guard và ghi bền có điều kiện |
| F5 — trần projection chỉ kiểm khi dựng snapshot | MEDIUM | Đã sửa | Trần 200/500 kiểm lúc thay đổi; vượt trần → `PROJECTION_CAPACITY` thay vì `SNAPSHOT_LIMIT` |
| F6 — ghi thành công lệnh khác làm hết `STORAGE_DEGRADED` | MEDIUM | Đã sửa | Cảnh báo dẫn xuất từ tập chưa lưu; bộ lập lịch đối soát có back-off |
| F7 — lần gửi đang diễn ra khi quyền bị thu hồi | — | Hợp đồng cho S2-04 | Không đổi hub |
