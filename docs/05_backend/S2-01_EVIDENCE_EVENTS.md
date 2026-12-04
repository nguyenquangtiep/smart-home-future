# S2-01 — Hợp đồng sự kiện và chất lượng bằng chứng

> **Tóm tắt — 2026-12-04.** S2-01 bổ sung nền dữ liệu bất biến và hàng rào xác minh vào ControlService. Ghi bền phải thành công trước tác động thiết bị; ACK — phản hồi tiếp nhận của gateway — không chứng minh trạng thái vật lý. Chưa có Event Hub, endpoint WebSocket hay kết nối Home Assistant (HA). P0 vẫn **7/18**. Baseline triển khai: `83f1cc5c9995d6597d3e28297a369ed775225679`.

## 1. Vấn đề và thay đổi

Trước đây pending vừa giữ chỗ vừa tham gia xác minh trong lúc `store.save()` còn chờ. Một thay đổi bên ngoài của bóng đèn có thể bị nhận nhầm là kết quả lệnh chưa gửi. Khi nhận context trong ACK muộn, đọc lại observation giữ để hiển thị cũng có thể phục hồi bằng chứng đã mất hiệu lực. S2-01 tách những trách nhiệm này.

| Khái niệm | Nơi lưu / xử lý | Ý nghĩa |
|---|---|---|
| Quan sát tin cậy cuối | `StateStore.observation` | Giá trị giữ cho người xem; không tự là bằng chứng lệnh mới |
| Chất lượng mới nhất | `StateStore.quality` | `reported`, `simulated`, `assumed`, `untrusted`; hai loại cuối không thay giá trị tin cậy |
| Độ mới capability | `StateReport.observed_at`, `fresh`, `_watermarks` | Thời điểm riêng cho các capability trong report; adapter phải tách report khi thời điểm khác nhau |
| Connectivity | `connectivity`, `connectivity_at` | Báo online không làm mới nhiệt độ hoặc brightness cũ |
| Epoch | `_epochs` theo gateway | Thế hệ kết nối; report thế hệ cũ bị bỏ |
| Invalidation generation | `_generations` theo thiết bị | Tăng khi mất kết nối/chất lượng hoặc xung đột; xóa candidate |
| Candidate | `_candidates` | Bản sao report, receipt monotonic, revision, epoch, generation dùng cho predicate |
| Reliability profile | `reliability_profiles[(device_id, capability)]` | Registry cấu hình revision đã được chủ dự án duyệt; mặc định rỗng, không tự nâng trust |

Registry trên chỉ là điểm tích hợp bộ nhớ, chưa có trình nạp profile từ cấu hình vận hành. Không có migration hay UI quản lý mới. Nguồn thật thiếu quality, `fresh=True` hoặc revision khớp registry đều fail-closed — từ chối xác minh khi thiếu căn cứ. Không đưa schema HA vào domain. R4 về fingerprint model/integration/firmware và phê duyệt vật lý vẫn cần thực hiện ở các task HA; chuỗi revision tự khai không phải bằng chứng phê duyệt.

## 2. Lưu bền trước gửi và xác minh

```mermaid
sequenceDiagram
    participant R as REST
    participant C as ControlService
    participant D as CommandStore
    participant G as Gateway
    R->>C: submit_command Actor và CommandRequest
    C->>D: create và save DISPATCHING
    Note over C: Pending giữ chỗ, gate chưa mở
    D-->>C: ghi bền thành công
    C->>G: _send_at_boundary gọi send
    G->>C: mark_dispatched sau chuẩn bị
    Note over C: Chụp UTC, monotonic, deadline, baseline, epoch, generation
    G-->>C: StateReport
    C->>C: scope, quality, freshness, predicate
    C->>C: consume candidate và terminal trước await
    C->>D: save kết quả và audit best effort
```

`gateway/dispatch.py:mark_dispatched()` là callback đồng bộ theo ContextVar, chỉ mở ranh giới một lần cho đúng command. Adapter thật phải gọi sát trước thao tác truyền ra ngoài, sau mọi await chuẩn bị; entry coroutine đơn thuần chưa chứng minh đã gửi. Simulator cũ dùng entry tương thích để giữ fixture, chỉ evidence simulated được dùng với entry này. Simulator chuẩn gọi callback tường minh.

Deadline cố định bằng thời điểm gửi monotonic + `dispatch_timeout_s + verify_timeout_s` (mặc định 3+5 giây). ACK sớm không rút ngắn; ACK muộn không kéo dài. `_verification` kiểm tra cả receipt và đồng hồ hiện tại; `_succeed` kiểm tra lại trước terminal. Timer chỉ dọn pending; timer chưa chạy cũng không cho report quá hạn thành success. Thời gian UTC dùng audit/độ cũ và dung sai clock skew, không đem so với monotonic. `CommandRecord.dispatched_at` hiện ghi lúc ACK hoàn tất; thời điểm ranh giới chính xác ở PendingCommand, không nhầm hai mốc này.

Lỗi lưu trước gửi trả `StoreUnavailableError`, không gọi gateway. `GatewayError` dành cho từ chối chắc chắn; `GatewayOutcomeUnknown(TimeoutError)` dành cho kết quả không xác định sau gửi, tiếp tục chờ bằng chứng, không tự resend. Trạng thái `timed_out`/`interrupted` không chứng minh thiết bị chưa hoạt động.

## 3. Report trước ACK

```mermaid
sequenceDiagram
    participant G as Gateway
    participant C as ControlService
    participant S as Candidate cache
    G->>C: mark_dispatched
    G-->>C: report context X trước ACK
    C->>S: clone report và metadata nhận
    Note over C: X chưa thuộc correlation của lệnh, chưa success
    G-->>C: ACK trả context X
    C->>C: _adopt_gateway_correlation
    C->>S: đọc candidate hiện hành
    C->>C: cùng _verification với on_report
    C->>C: consume và SUCCEEDED nếu còn hợp lệ
```

Predicate chung yêu cầu command in-flight, gate mở, receipt revision sau baseline, chưa quá deadline, đúng device/capability, giá trị khớp, online, epoch/generation/profile còn khớp và độ mới hợp lệ. Context lạ bị từ chối; không xóa context để fallback. Không context chỉ cho nhãn yếu hơn `state_match`, không gọi đó là quan hệ nhân quả. Profile thay đổi hoặc bị rút khỏi registry chặn cả đường adopt.

## 4. Bằng chứng mất hiệu lực

```mermaid
sequenceDiagram
    participant G as Gateway
    participant C as ControlService
    participant S as StateStore
    G-->>C: report tốt context X
    C->>S: giữ giá trị tin cậy và candidate
    G-->>C: unavailable hoặc untrusted hoặc epoch mới
    C->>C: tăng generation, xóa candidate
    C->>S: giữ giá trị cũ, đổi chất lượng hoặc connectivity
    G-->>C: ACK X muộn
    C->>C: không candidate hợp lệ, không success
```

Duplicate không đổi thời điểm capability; report cũ không phục hồi quality. Equal-time xung đột vô hiệu hóa thay vì chọn tùy thứ tự; offline hoặc `fresh=False` cùng timestamp cũng xóa candidate, không đợi timestamp tăng mới mất hiệu lực. Invalidation hiện bảo thủ theo toàn thiết bị: lỗi một capability có thể làm capability khác chưa đủ tin. Giá trị cũ vẫn hiển thị với nhãn unknown/offline/pending phù hợp. Command đã succeeded hợp lệ giữ nguyên lịch sử khi thiết bị offline sau đó.

## 5. Dữ liệu sự kiện công khai

`realtime/contracts.py` định nghĩa `Snapshot`, `DeviceEvent`, `CommandEvent`, `SafetyEvent`; schema_version integer 1, UTC offset 0, seq trong 0..2^53−1, numeric hữu hạn, extra fields bị cấm. Model frozen và tuple lồng nhau ngăn đổi payload sau capture. Snapshot tối đa 200 thiết bị, 500 command, 128 alert; capability tối đa 32. Trần byte/frame và vai trò người nhận sẽ do S2-02/03/04 áp dụng, chưa được đo tại đây.

`control/events.py:EventSink.capture(CapturedEvent)` không await, không phụ thuộc socket. `NullEventSink` giữ tương thích. `ControlService._capture_command/_capture_device` sao chép allowlist tại các mutation; reasons chỉ chứa mã, không actor/session/idempotency/context/raw exception. Timestamp từ PostgreSQL có offset địa phương được chuẩn hóa UTC trước strict DTO. Sink phải nhanh và không I/O; lỗi serialize hoặc sink tăng `event_capture_generation[home_id]`, ghi mã cố định, không làm hỏng control. S2-02 phải so generation trước attach/delivery và quản lý invalidation/resync, không coi stream có thể tiếp tục nguyên vẹn. Capture DISPATCHING phản ánh reservation trước await lưu bền, không phải xác nhận đã gửi; gate vẫn đóng đến boundary sau commit.

Ví dụ metadata nhận nội bộ: `evidence="reported", fresh=true, profile_revision="approved-v1", epoch=2`. Đây không phải JSON event công khai; context/profile không được serialize vào CommandSummary. Public command chỉ chứa id/device/capability/value/status/time/reason codes/verification/value đã xác minh/confirmation expiry. Alert có schema riêng nhưng cơ chế phát sinh và quản lý vòng đời cảnh báo thuộc projection S2-02.

## 6. Nạp command cho snapshot và database

`CommandStore.preload_active(home_id, limit=500)` có ở MemoryCommandStore và PostgresCommandStore, lấy REQUESTED/DISPATCHING/DISPATCHED/AWAITING_CONFIRMATION. Query PostgreSQL lọc home/status và lấy `limit+1`; vượt ngưỡng phát `PreloadOverflowError`, không snapshot thiếu dữ liệu ngầm. Limit hợp lệ 1..500. Không đổi schema SQL, idempotency hoặc RBAC. Preload chưa phải snapshot nguyên tử: projection và attach cursor thuộc S2-02.

## 7. Kiểm chứng và giới hạn

| Rủi ro / hành vi | Test thực thi |
|---|---|
| Strict schema, UTC, finite, immutable, redaction | `test_strict_event_rejects_invalid_envelope`, `test_snapshot_is_deeply_immutable`, `test_public_numeric_values_are_finite`, `test_capture_is_immutable_and_redacted` |
| DB đang chờ / thất bại | `test_persistence_pending_report_never_verifies_and_failed_write_never_sends` |
| Report trước ACK, offline/untrusted/epoch/ACK quá hạn | `test_report_before_ack_uses_current_candidate_and_absolute_deadline` |
| Timer chưa chạy, deadline tuyệt đối | `test_late_report_does_not_verify_when_timeout_task_has_not_run` |
| Real adapter chờ trước gửi và profile thiếu | `test_real_adapter_pre_send_wait_is_not_dispatch_and_profile_is_required` |
| Duplicate, out-of-order, foreign, assumed | `test_duplicate_out_of_order_foreign_and_assumed_reports_cannot_revive_evidence` |
| Scope / lịch sử / connectivity | `test_unknown_foreign_invalid_and_old_epoch_reports_cannot_contaminate_state`, `test_connectivity_does_not_refresh_capability_and_terminal_success_is_historical` |
| Preload memory và PostgreSQL | `test_preload_is_bounded_scoped_and_copies_records`, `test_postgres_preload_isolated_bounded_and_includes_confirmation` |

Test unit ở [test_s2_contracts_evidence.py](../../tests/unit/test_s2_contracts_evidence.py), PG ở [test_s2_preload.py](../../tests/integration/test_s2_preload.py). Các race dùng Event/barrier và clock giả; không suy ra xác nhận phần cứng. Báo cáo số chạy thật ở [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md).

## 8. Bàn giao S2-02

Regression bổ sung sau PR #5: `test_gateway_epoch_invalidation_captures_every_affected_device` kiểm epoch mới capture view của mọi thiết bị cùng gateway ngay trong `_invalidate`. Nhánh trả sớm do quality/timestamp không hợp lệ cũng đi qua hook này. Projection không được chỉ cập nhật thiết bị phát report trong khi các thiết bị khác đã mất trust.

Backend/Architecture bàn giao frozen DTO, synchronous capture, null sink và preload có phát hiện overflow. S2-02 cần bounded queue theo count/bytes, per-home registry/cursor, atomic projection/attach, stale timer, alert lifecycle và reset stream khi lỗi capture; không await hoặc tạo task mỗi event. QA cần thêm race giữa snapshot/attach và sự kiện; Security kiểm tra projection theo home. S2-03 chịu auth và S2-04 chịu endpoint; chưa thể tuyên bố realtime ≤500 ms. M-07-1/M-08/M-09 và thử HA B/C vẫn pending.
