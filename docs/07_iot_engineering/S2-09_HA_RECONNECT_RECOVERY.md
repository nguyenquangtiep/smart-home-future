# S2-09: Kết nối lại, khôi phục và vô hiệu hóa bằng chứng khi chạy thực tế (Home Assistant)

> Trạng thái: **một phần** (partial). Đã triển khai và kiểm thử: F25, F26, F27, khôi phục lệnh bị gián đoạn (mục D), và cơ chế nạp lại hồ sơ tin cậy có kiểm soát ở tầng thư viện (mục E). Chưa hoàn thành: kích hoạt nạp lại từ phía vận hành, kiểm thử tích hợp đầu-cuối có trình duyệt thật, và phần còn lại của các khoảng trống tích hợp S2-08.

## 1. Tóm tắt điều hành

S2-09 làm cho đường kết nối với Home Assistant (HA) an toàn khi mạng hoặc phiên làm việc lỗi giữa chừng. Ba lỗi nghiêm trọng được xử lý:

- **F25 (điểm truyền thật):** trước đây đánh dấu "đã gửi" trước khi frame thật sự được ghi vào socket. Nay điểm đánh dấu nằm trong khóa gửi của phiên, và được kiểm tra lại ngay trước khi ghi.
- **F26 (hủy giữa chừng):** lệnh bị hủy khi đang ghi `DISPATCHING` không còn để lại trạng thái treo hay giữ chỗ vĩnh viễn.
- **F27 (vô hiệu hóa epoch tức thời):** khi phiên HA lỗi, vòng đời gateway chuyển sang `BACKOFF` ngay trong lúc lỗi xảy ra, trước khi bất kỳ coroutine nào khác chạy. Báo cáo còn trong hàng đợi của epoch lỗi bị loại bỏ.

Kết quả đo được (xem mục 10): toàn bộ bộ kiểm thử cục bộ đạt **1057 passed, 173 skipped**, lint sạch, và đã kiểm chứng bằng đột biến (mutation) rằng các kiểm thử bắt được từng lỗi khi bỏ sửa.

## 2. Vì sao cần epoch kết nối

Một **epoch** là một lần kết nối WebSocket với HA, từ lúc xác thực đến lúc đóng. Mỗi lần kết nối lại tạo epoch mới. Mọi báo cáo, xác nhận (ACK) và lệnh đang chờ đều gắn với một epoch cụ thể.

Lý do: sau khi kết nối đứt, các báo cáo cũ có thể vẫn nằm trong hàng đợi. Nếu chúng được áp dụng sau khi kết nối mới đã đồng bộ, trạng thái cũ có thể ghi đè trạng thái mới. Epoch giúp loại bỏ chúng một cách xác định.

| Tình huống | Không có epoch | Có epoch (S2-09) |
|---|---|---|
| Báo cáo cũ còn trong hàng đợi khi mất kết nối | Có thể khôi phục trạng thái "trực tuyến" sai | Bị loại và được đếm (`stale_reports_dropped`) |
| Lệnh chờ ACK khi epoch lỗi | Có thể xác nhận nhầm trên kết nối mới | Không được xác nhận, kết thúc theo hạn chót |
| Kết nối lại | Không rõ trạng thái nào còn hiệu lực | Mỗi epoch đồng bộ lại từ đầu |

## 3. Sơ đồ 1: Lỗi gateway và vô hiệu hóa epoch

```mermaid
sequenceDiagram
    participant WS as WebSocket HA
    participant S as HaSession
    participant G as HomeAssistantGateway
    participant L as GatewayLifecycle
    participant W as Báo cáo đang chờ
    WS-->>S: Đứt kết nối
    S->>S: fail() đánh dấu failure
    S->>G: _epoch_failed(epoch) (đồng bộ)
    G->>L: chuyển sang BACKOFF
    Note over S,L: Trước khi bất kỳ coroutine nào khác chạy
    W->>G: Báo cáo của epoch cũ
    G-->>W: Loại bỏ và đếm stale
```

Điểm then chốt của F27: `HaSession.fail()` gọi callback đồng bộ `on_fail`, nên trạng thái lifecycle đổi ngay tại thời điểm lỗi. Trước đây việc này được đẩy sang một coroutine khác, tạo ra khoảng thời gian mà gateway còn báo "trực tuyến".

## 4. F25: điểm truyền thật (actual transmission boundary)

### 4.1. Phân biệt hai khái niệm

- **Đi vào thao tác gửi có kiểm soát** (entering the controlled send operation): code của chúng ta quyết định ghi frame vào socket.
- **Chứng minh HA nhận và thực thi lệnh** (proving delivery): chỉ có khi HA phản hồi kết quả và báo cáo trạng thái thiết bị đúng.

Lớp đầu chúng ta kiểm soát được. Lớp sau thì không. Vì vậy điểm đánh dấu `mark_dispatched` chỉ mở cửa xác minh; nó **không** chứng minh thiết bị đã làm gì.

### 4.2. Cơ chế

`HaSession._transmit` lấy `_send_lock` của epoch, rồi gọi `prepare()` (cổng kiểm tra), rồi mới ghi frame. Cổng này gọi `_transmission_allowed` (phiên còn hiệu lực, thiết bị còn được ánh xạ, hồ sơ còn tin cậy) và `ControlService` gate (`transmission_gate`, kiểm tra lại giữ chỗ và thế hệ năng lực). Nếu cổng từ chối, không có frame nào được ghi và lệnh được đánh dấu `REJECTED` với `TRANSMISSION_REFUSED`.

| Bối cảnh | Xử lý | Kết quả |
|---|---|---|
| Hồ sơ bị thu hồi sau khi chuẩn bị | Cổng từ chối trong khóa | Không gửi, `REJECTED` |
| Phiên lỗi trước khi coroutine gửi chạy | `session.failure` có giá trị | Không gửi, không phải `UNKNOWN` |
| Gateway dừng khi đang chờ khóa | Cổng kiểm tra trạng thái dừng | Không gửi |
| Đã ghi frame nhưng không nhận được phản hồi | Sau điểm truyền | `GATEWAY_OUTCOME_UNKNOWN`, không tự gửi lại |

### 4.3. Ví dụ đầu vào/đầu ra (dữ liệu tổng hợp)

Đầu vào: lệnh `light.living` tắt, hồ sơ thử nghiệm `p-light` bị thu hồi trong lúc chờ khóa gửi.

Đầu ra mong đợi: `status = REJECTED`, `reasons = [TRANSMISSION_REFUSED]`, số frame `call_service` ghi ra = `0`.

## 5. F26: hủy và kết thúc lệnh không đầy đủ

Trước đây, nếu người gọi HTTP bị hủy đúng lúc ghi `DISPATCHING`, lệnh có thể nằm lại ở `DISPATCHING`, giữ chỗ năng lực vĩnh viễn.

Sửa đổi:

- Hủy trong lúc ghi `DISPATCHING` → `REJECTED` với `CANCELLED_BEFORE_TRANSMISSION`, không truyền.
- Kết quả không rõ sau khi người gọi bị hủy → chuyển sang `DISPATCHED` với `GATEWAY_OUTCOME_UNKNOWN`. Hạn chót xác minh sẽ đóng lệnh; đây **không** được coi là lỗi xác định.
- `_finish` luôn giải phóng giữ chỗ và đánh thức người chờ.
- ACK đến muộn không mở lại lệnh đã hết hạn.

Kiểm thử: `tests/unit/test_s2_09_settlement.py` (3 ca). Đột biến đã kiểm chứng: vô hiệu hóa nhánh `GATEWAY_OUTCOME_UNKNOWN` khiến `test_unknown_outcome_after_caller_cancellation_still_ends_by_evidence_or_deadline` thất bại.

## 6. F27: thứ tự vô hiệu hóa

| Bước | Nơi thực hiện | Điều kiện đúng |
|---|---|---|
| 1. Đánh dấu lỗi phiên | `HaSession.fail()` | Đồng bộ, không await |
| 2. Chuyển lifecycle | `HomeAssistantGateway._epoch_failed` | Trước mọi coroutine khác |
| 3. Loại báo cáo cũ | `_process_reports` | Đếm `stale_reports_dropped` |
| 4. Từ chối ACK muộn | `ControlService` | Epoch không còn hiệu lực |

Kiểm thử tích hợp: `tests/integration/test_s2_09_ha_recovery.py`:

- `test_failure_publishes_backoff_before_any_other_coroutine_runs`: kiểm tra `lifecycle.state == BACKOFF` ngay sau `session.fail(...)`, không có `await` ở giữa.
- `test_worker_resuming_into_a_failed_epoch_does_not_apply_queued_reports`: báo cáo còn trong hàng đợi không đến được sink.
- `test_reports_queued_before_an_epoch_failure_never_reach_the_sink`: cùng ý tưởng, có đường đi thật qua MockHA.

Đột biến đã kiểm chứng: tắt phát tín hiệu đồng bộ làm test thứ nhất thất bại; tắt kiểm tra phiên trong worker làm test thứ hai thất bại.

## 7. Kết nối lại, khôi phục lệnh bị gián đoạn (mục D)

### 7.1. Vấn đề đã sửa

`reconcile_interrupted` trước đây lấy toàn bộ danh sách ra khỏi backlog trước khi ghi. Nếu một lần ghi lỗi giữa chừng, các bản ghi chưa xử lý bị mất.

### 7.2. Cơ chế mới

- Mỗi bản ghi chỉ rời backlog sau khi `store.save` thành công.
- Nếu ghi lỗi, phần còn lại được giữ lại để thử lại; sự kiện được ghi log `RECONCILE_DEFERRED`.
- Lần thử lại không thêm lý do trùng và không ghi lại audit đã có.
- Đối soát không bao giờ gửi lại lệnh và không đổi `INTERRUPTED` thành `SUCCEEDED`.

Ví dụ (dữ liệu tổng hợp): ba lệnh `INTERRUPTED`. Lần ghi thứ hai lỗi. Sau lần thử đầu: một bản ghi được đối soát và kiểm toán, hai bản ghi còn trong backlog. Sau lần thử lại: cả ba được đối soát đúng một lần.

Kiểm thử: `tests/unit/test_s2_09_recovery.py::test_storage_failure_keeps_unreconciled_records_and_retry_completes_them`.

## 8. Nạp lại hồ sơ tin cậy (mục E)

### 8.1. Hai bước

1. `check_candidate`: tải và kiểm tra toàn bộ tệp ứng viên bằng cùng bộ tải lúc khởi động (`load_profiles`). Từ chối tệp quá lớn, không phải JSON, sai trường, sai phạm vi môi trường, và **nội dung thay đổi nhưng số revision không đổi**.
2. `apply_reload`: chỉ chạy khi bước 1 thành công. Thu hồi tin cậy ở `ControlService` trước (đồng bộ), rồi mỗi `HaMappingSink` đổi registry không có `await` ở giữa.

Nguyên tắc: nạp lại **không bao giờ khôi phục tin cậy**. Chỉ một giá trị thay đổi được chấp nhận theo registry mới mới trở thành bằng chứng.

### 8.2. Kiểm thử

`tests/unit/test_s2_09_profile_reload.py` (6 ca): tệp hỏng, trường sai (thông báo không lộ nội dung tệp), nội dung đổi dưới cùng revision bị từ chối, revision mới được chấp nhận, hồ sơ phạm vi test bị từ chối ở môi trường production, nạp lại xóa hồ sơ làm mất tin cậy và không khôi phục.

### 8.3. Giới hạn còn lại

- **Chưa có cơ chế kích hoạt từ phía vận hành** trong tiến trình đang chạy. Chưa có endpoint, tín hiệu hay lệnh CLI. Hiện chỉ có API thư viện đã kiểm thử. Đây là việc còn mở.
- Chưa có kiểm thử riêng cho `replace_profiles` trên sink với báo cáo thật (chỉ có kiểm thử gián tiếp qua control).
- Chưa kiểm thử nạp lại trong lúc đang gửi, đang chờ ACK, đang xử lý báo cáo và đang kết nối lại như yêu cầu của brief. Các ca này chưa được viết.

## 9. Các khoảng trống chưa hoàn thành

| Hạng mục brief | Trạng thái | Ghi chú |
|---|---|---|
| F25, F26, F27 | Đã sửa, đã kiểm thử, đã kiểm chứng đột biến | Commit `e92c524` |
| Khôi phục lệnh bị gián đoạn | Đã sửa, đã kiểm thử | Commit `ef0434f` |
| Nạp lại hồ sơ (thư viện) | Đã triển khai, đã kiểm thử một phần | Commit `3a2890c` |
| Kích hoạt nạp lại từ vận hành | **Chưa làm** | Mở |
| Chuỗi đầy đủ REST → PostgreSQL → MockHA → trình duyệt WebSocket | **Chưa làm** | Mở |
| Ca đồng thời idempotency, thu hồi người phê duyệt, cảnh báo realtime | **Chưa làm** | Mở |
| Điều tra `test_slow_client_is_cut_with_1013` | Xem mục 11 | Mở |
| Cập nhật AC và báo cáo tập trung | **Chưa làm đầy đủ** | Mở |

## 10. Kết quả kiểm thử

| Kiểm tra | Kết quả |
|---|---|
| `python -m ruff check .` | Đạt |
| `python -m ruff format --check .` | Đạt (239 tệp) |
| `python -m pytest` (cục bộ, Windows) | 1057 passed, 173 skipped, 1 cảnh báo |
| Đột biến F25 (cổng nhận quyền truyền) | Được bắt bởi `test_profile_revoked_while_waiting_for_the_send_lock_sends_nothing` |
| Đột biến F26 (nhánh UNKNOWN) | Được bắt bởi `test_unknown_outcome_after_caller_cancellation_...` |
| Đột biến F27 (phát tín hiệu đồng bộ) | Được bắt bởi `test_failure_publishes_backoff_...` |
| Đột biến F27 (kiểm tra phiên trong worker) | Được bắt bởi `test_worker_resuming_into_a_failed_epoch_...` |

Các con số trên là kết quả cục bộ của phiên này. Kết quả CI của pull request #15 (run `47743788651`, job `checks`, trước khi ghi nhận bằng chứng này):

| Kiểm tra CI | Kết quả |
|---|---|
| `pytest` có PostgreSQL bắt buộc | 1232 passed, 0 skipped, 1 cảnh báo (113,73 s) |
| Đánh giá (eval) | 7/7 |
| Mermaid (renderer thật) | 101/101 |
| Docker build và smoke test | Đạt |

Số 0 skipped trong CI cho thấy các kiểm thử cần PostgreSQL đã chạy thật. Môi trường cục bộ có 173 ca bị bỏ qua vì không có PostgreSQL; con số này không dùng làm bằng chứng.

## 11. Điều tra test chậm trên Windows

Trong lần chạy đầy đủ của phiên này, `test_slow_client_is_cut_with_1013` **đã đạt**. Chưa tái hiện được lỗi trước đây trên Windows. Chưa xác định được nguyên nhân gốc (đệm hệ điều hành, lịch trình event loop, hay lỗi sản phẩm). Chưa thêm kiểm thử backpressure xác định. Vì vậy đây vẫn là **chưa giải quyết**, không phải đã sửa.

## 12. Ranh giới và việc không làm

- Không kết nối thiết bị thật, không chạy thao tác vật lý, không tạo phê duyệt hồ sơ pilot.
- Không bắt đầu S2-10 (phòng lab HA cấp B).
- Mức B và C, M-07-1, M-08, M-09 và P0 (7/18) giữ nguyên.

## 13. Câu hỏi và bài tập

1. Vì sao `mark_dispatched` không được gọi trước khi chờ khóa gửi? Hậu quả nếu gọi sớm là gì?
2. Một lệnh bị hủy đúng lúc socket đã nhận frame nhưng chưa nhận phản hồi. Vì sao không được kết luận "chưa gửi"?
3. Viết kiểm thử xác nhận nạp lại hồ sơ không khôi phục tin cậy của một thuộc tính đã bị mất, kể cả khi giá trị không đổi.
4. Thiết kế một cơ chế kích hoạt nạp lại tối thiểu. Cần xác thực gì, và cần ghi audit những gì mà không lộ nội dung tệp?

## 14. Nguồn mã và kiểm thử

- Mã: `src/smarthome/gateway/ha/client.py`, `src/smarthome/gateway/ha/gateway.py`, `src/smarthome/gateway/ha/sink.py`, `src/smarthome/gateway/ha/reload.py`, `src/smarthome/gateway/dispatch.py`, `src/smarthome/control/execution.py`.
- Kiểm thử: `tests/unit/test_s2_09_transmission.py`, `tests/unit/test_s2_09_settlement.py`, `tests/unit/test_s2_09_recovery.py`, `tests/unit/test_s2_09_profile_reload.py`, `tests/integration/test_s2_09_ha_recovery.py`.
- Liên quan: [S2-08 Dispatch](S2-08_HA_DISPATCH_VERIFICATION.md), [S2-05 Vòng đời gateway](S2-05_GATEWAY_LIFECYCLE.md), [S2-06 Client WebSocket](S2-06_HA_WEBSOCKET_CLIENT.md).

## 15. Sơ đồ bổ sung

### Cổng gửi và hủy

```mermaid
flowchart TD
    A[Lệnh đã DISPATCHING] --> B{Hủy trước khi chạm socket?}
    B -- Có --> R[REJECTED: CANCELLED_BEFORE_TRANSMISSION]
    B -- Không --> C[Lấy khóa gửi của epoch]
    C --> D{Cổng kiểm tra còn hợp lệ?}
    D -- Không --> F[REJECTED: TRANSMISSION_REFUSED]
    D -- Có --> E[Ghi frame, mở cửa xác minh]
    E --> G{Có phản hồi?}
    G -- Không --> U[UNKNOWN: chờ đến hạn, không gửi lại]
```

### Đối soát khôi phục

```mermaid
stateDiagram-v2
    [*] --> Queued
    Queued --> Reconciled: ghi thành công
    Queued --> Queued: ghi lỗi, giữ lại
    Reconciled --> [*]
```

### Nạp lại hồ sơ

```mermaid
flowchart LR
    F[Tệp ứng viên] --> V{check_candidate}
    V -- Lỗi --> X[Từ chối, không đổi gì]
    V -- Đạt --> T[Thu hồi tin cậy ở ControlService]
    T --> S[Đổi registry ở từng sink]
    S --> N[Không khôi phục tin cậy]
```

Các sơ đồ tuần tự đầy đủ (kết nối lại, khôi phục khi khởi động, chuỗi REST → PostgreSQL → MockHA → trình duyệt) chưa được vẽ vì các luồng tương ứng chưa được kiểm thử đầu-cuối.
