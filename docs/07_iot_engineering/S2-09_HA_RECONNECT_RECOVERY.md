# S2-09: Kết nối lại, khôi phục và vô hiệu hóa bằng chứng khi chạy thực tế (Home Assistant)

> **Trạng thái: PARTIAL (một phần).** Tính đến commit `6e95061` trên nhánh `feat/s2-09-completion`:
> - Đã triển khai và kiểm thử ở mức Level A (giả lập cục bộ, không có thiết bị thật): F25, F26, F27, khôi phục lệnh bị gián đoạn, nạp lại hồ sơ tin cậy có giao dịch và có trigger cho POSIX, và kiểm thử đầu-cuối PostgreSQL + mock HA.
> - Chưa hoàn tất: kiểm thử đầu-cuối có trình duyệt WebSocket thật; trigger nạp lại trên Windows; điều tra nguyên nhân gốc của `test_slow_client_is_cut_with_1013` trên Windows; CI của commit `14e0e56` đã xanh (xem mục 11); các ca đầu-cuối có trình duyệt thật vẫn chưa có.
> - Mức B và C (phòng lab HA thật, hồ sơ pilot có xác nhận thật), M-07-1, M-08, M-09 và P0 (7/18) **vẫn chờ**.
>
> Tài liệu này thay thế bản PARTIAL trước đó (PR #15). Lịch sử của PR #15 vẫn được giữ trong git.

## 1. Tóm tắt điều hành

S2-09 làm cho đường kết nối Home Assistant (HA) an toàn khi mạng hoặc phiên làm việc lỗi, khi lệnh bị hủy giữa chừng, khi máy chủ khởi động lại, và khi hồ sơ tin cậy được nạp lại lúc đang chạy.

Bốn nguyên tắc được kiểm chứng:

1. **Gửi là một điểm có kiểm soát.** Frame chỉ được ghi vào socket sau khi cổng kiểm tra của phiên và của `ControlService` vẫn cho phép (F25).
2. **Hủy không bao giờ để lại trạng thái treo.** Mỗi lệnh được chấp nhận có một đường kết thúc có giới hạn, do một tác vụ sở hữu, không phụ thuộc người gọi HTTP còn kết nối (F26).
3. **Mất phiên có hiệu lực ngay.** Lỗi phiên chuyển vòng đời sang `BACKOFF` ngay tại thời điểm lỗi, và báo cáo cũ không được áp dụng (F27).
4. **Nạp lại không khôi phục niềm tin.** Hồ sơ mới được kiểm tra toàn bộ, kích hoạt trong một giao dịch đồng bộ, và không bao giờ biến một giá trị cũ thành bằng chứng mới (F28).

Kết quả đo được tại thời điểm viết: `ruff check` đạt, `ruff format --check` đạt (242 tệp), `pytest` cục bộ: **1078 passed, 176 skipped** (các ca skip là kiểm thử cần PostgreSQL, chỉ chạy trong CI). Có một kiểm thử thời gian (`test_gateway_correlation_arriving_before_send_returns_is_adopted`) lỗi 1 trên 12 lần chạy cả trên `main` lẫn trên nhánh này; đây là lỗi có sẵn, chưa sửa (mục 9).

## 2. Ma trận hoàn thành (checklist nội bộ)

Trạng thái: **Hoàn tất** = có mã, có kiểm thử đã chạy, có bằng chứng. **Một phần** = có mã và kiểm thử, nhưng còn thiếu một phần của yêu cầu. **Chờ** = chưa làm.

| Yêu cầu của brief | Trạng thái | File nguồn | Kiểm thử bắt buộc | Bằng chứng | Giới hạn còn lại |
|---|---|---|---|---|---|
| F25 điểm truyền thật | Hoàn tất (Level A) | `gateway/ha/client.py` (`HaSession._transmit`), `gateway/ha/gateway.py` (`send`, `boundary`), `control/execution.py` (`_may_transmit`, `_send_at_boundary`) | `tests/unit/test_s2_09_transmission.py`, `tests/unit/test_s2_09_settlement_lifecycle.py::test_abandoned_command_waiting_before_the_boundary_is_never_transmitted` | Đột biến: tắt `record.id not in self._abandoned` làm test thất bại | Gửi cục bộ không chứng minh HA nhận hay thực thi |
| F26 hủy và settlement | Hoàn tất (Level A) | `control/execution.py` (`_dispatch`, `_enter_dispatched`, `_settle_late`, `_before_boundary`) | `test_s2_09_settlement.py`, `test_s2_09_settlement_lifecycle.py` (8 ca) | Đột biến: bỏ timer, bỏ nhánh sự cố sau boundary, bỏ phân loại trước boundary: mỗi lần một test thất bại | Trạng thái cuối cùng vẫn phụ thuộc thứ tự lưu trữ và hạn chót |
| F27 vô hiệu hóa epoch tức thời | Hoàn tất (Level A) | `gateway/ha/client.py` (`fail`), `gateway/ha/gateway.py` (`_epoch_failed`, `_process_reports`) | `tests/integration/test_s2_09_ha_recovery.py` (7 ca) | Đột biến: tắt phát tín hiệu đồng bộ hoặc kiểm tra phiên trong worker: test thất bại | Không kiểm thử với HA thật |
| F28 nạp lại có giao dịch | Hoàn tất ở tầng thư viện; trigger POSIX | `gateway/ha/reload.py` (`ProfileReloader`, `RevisionHistory`, `install_signal_trigger`), `gateway/ha/sink.py` (`activate_profiles`, `publish`) | `tests/unit/test_s2_09_profile_reload.py` (13 ca, 1 ca chỉ chạy trên POSIX) | Đột biến: tắt kiểm tra rollback và kiểm tra nội dung đổi dưới cùng revision: test thất bại | Chưa có trigger trên Windows; SIGHUP chỉ được kiểm trên Linux CI |
| F28 generation của báo cáo đang chờ | Hoàn tất (Level A) | `gateway/ha/protocol.py` (`HaStateChange.registry_generation`), `gateway/ha/gateway.py` (`_registry_generation`, `_on_event`) | `test_reports_queued_before_a_profile_reload_are_dropped_not_judged` | Đột biến: tắt kiểm tra generation trong worker: test thất bại | Chưa kiểm thử bằng báo cáo HA thật |
| Khôi phục lệnh bị gián đoạn (D) | Hoàn tất (Level A) | `control/execution.py` (`reconcile_interrupted`, `_reconcile_pending`, `_schedule_reconcile_retry`) | `tests/unit/test_s2_09_recovery.py` (5 ca) | Đột biến: tắt cache quyết định, bỏ kiểm tra audit: test thất bại | Chưa có kiểm thử khởi động lại tiến trình thật |
| Kiểm thử đầu-cuối PostgreSQL + mock HA | Một phần | `tests/integration/test_s2_09_e2e_ha.py` | 2 ca (xác minh thành công; bằng chứng không đủ → `timed_out`) | Đạt trong CI PostgreSQL bắt buộc, run `47752411354` | Không có trình duyệt WebSocket trong chuỗi này |
| Trình duyệt WebSocket và cảnh báo realtime | Một phần | `tests/integration/test_s2_stream_uvicorn.py` (cảnh báo lưu trữ qua socket thật), `tests/unit/test_s2_gateway_lifecycle.py` (`GATEWAY_OFFLINE`), `tests/unit/test_s2_foundation_followups.py` (cảnh báo bền) | Các test trên | Có sẵn từ các sprint trước | `GATEWAY_OFFLINE` và `COMMAND_UNVERIFIED` chưa được kiểm qua socket thật |
| Ca S2-08 còn thiếu | Một phần | Xem mục 7 | Xem mục 7 | Xem mục 7 | Một số ca đã có test từ trước, một số chỉ kiểm gián tiếp |
| Điều tra `test_slow_client_is_cut_with_1013` | Chưa giải quyết | `tests/integration/test_s2_stream_uvicorn.py`, `tests/unit/test_s2_realtime_hub.py`, `tests/unit/test_s2_stream_connection.py` | Các unit test backpressure đã có | Lần chạy cục bộ gần nhất: đạt | Chưa tái hiện được lỗi; chưa xác định nguyên nhân gốc |
| Cập nhật LLD P0-09 (STATE_MATCH) | Hoàn tất | `docs/03_architecture/lld/P0-09_HOME_ASSISTANT.md` | `tests/unit/test_docs.py` | Commit `6e95061` | Các tài liệu khác vẫn ghi lịch sử và đã được đánh dấu |
| Mức B và C | Chờ | — | — | — | Cần phòng lab HA được ủy quyền và hồ sơ pilot có xác nhận thật |

## 3. Vì sao cần epoch kết nối

Một **epoch** là một lần kết nối WebSocket với HA, từ lúc xác thực đến lúc đóng. Mỗi lần kết nối lại tạo epoch mới. Mọi báo cáo, xác nhận (ACK) và lệnh đang chờ đều gắn với một epoch.

Lý do: sau khi kết nối đứt, báo cáo cũ có thể còn trong hàng đợi. Nếu được áp dụng sau khi kết nối mới đã đồng bộ, trạng thái cũ có thể ghi đè trạng thái mới.

| Tình huống | Không có epoch | Có epoch (S2-09) |
|---|---|---|
| Báo cáo cũ còn trong hàng đợi khi mất kết nối | Có thể khôi phục trạng thái "trực tuyến" sai | Bị loại và được đếm (`stale_reports_dropped`) |
| Lệnh đang chờ ACK khi epoch lỗi | Có thể xác nhận nhầm trên kết nối mới | Không được xác nhận, kết thúc theo hạn chót |
| Kết nối lại | Không rõ trạng thái nào còn hiệu lực | Mỗi epoch đồng bộ lại từ đầu |

## 4. Sơ đồ 1: Lỗi gateway và vô hiệu hóa epoch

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
    Note over S,L: Trước khi coroutine khác chạy
    W->>G: Báo cáo của epoch cũ
    G-->>W: Loại bỏ và đếm stale
```

F27 nằm ở chỗ `HaSession.fail()` gọi callback đồng bộ `on_fail`, nên trạng thái vòng đời đổi ngay tại thời điểm lỗi. Trước đây việc này được đẩy sang một coroutine khác, tạo ra khoảng thời gian gateway còn báo "trực tuyến".

## 5. Sơ đồ 2: Kết nối lại và đồng bộ snapshot

```mermaid
sequenceDiagram
    participant G as HomeAssistantGateway
    participant H as HA (WebSocket)
    participant K as HaMappingSink
    G->>H: Kết nối, xác thực
    G->>H: subscribe_events (state_changed)
    Note over G: Sự kiện nhận được trong lúc đồng bộ vào bộ đệm đồng bộ
    G->>H: get_states (snapshot)
    H-->>G: Snapshot
    G->>G: Bàn giao: lọc bộ đệm theo registry_generation
    G->>K: apply_snapshot(snapshot + bộ đệm)
    K-->>G: Trạng thái theo từng thực thể
    G->>G: READY hoặc DEGRADED (thiếu thực thể)
```

Quy tắc: một epoch chỉ được coi là sẵn sàng sau khi đồng bộ xong. Một socket đồng bộ không có nghĩa mọi thực thể đều khả dụng. Thực thể thiếu thì bị đánh dấu ngoại tuyến, không suy ra từ epoch.

## 6. Sơ đồ 3: Hủy trước và sau điểm truyền

```mermaid
flowchart TD
    A[Lệnh đã DISPATCHING và giữ chỗ] --> B{Người gọi bị hủy lúc nào?}
    B -- Trong ghi DISPATCHING --> R1[REJECTED: CANCELLED_BEFORE_TRANSMISSION, không gửi]
    B -- Khi send còn chờ khóa hoặc trước boundary --> AB[Đánh dấu abandoned]
    AB --> G{Cổng truyền còn cho phép?}
    G -- Không --> R2[REJECTED: TRANSMISSION_REFUSED, không frame]
    G -- Có, vì hủy không chạm socket --> X[Vẫn bị từ chối vì abandoned]
    B -- Sau boundary --> U[Kết quả không rõ: chờ bằng chứng hoặc hạn chót]
    U --> N[Không gửi lại]
```

Phân biệt: "đã vào thao tác gửi có kiểm soát" không chứng minh thiết bị đã nhận. Chỉ khi boundary đã mở thì một lỗi mới có thể là "không rõ", và kết quả không bao giờ là "thất bại đã chứng minh".

## 7. Sơ đồ 4: Khởi động lại và đối soát lệnh bị gián đoạn

```mermaid
stateDiagram-v2
    [*] --> INTERRUPTED: recover() khi khởi động
    INTERRUPTED --> Quyết_định: lần đối soát đầu tiên tính quyết định một lần
    Quyết_định --> Ghi: lý do đối soát được thêm một lần
    Ghi --> Đã_ghi: lưu bền thành công
    Ghi --> Hoãn: lỗi lưu trữ hoặc audit, giữ quyết định
    Hoãn --> Ghi: thử lại có giới hạn, backoff
    Đã_ghi --> [*]: audit thành công, bỏ khỏi backlog
```

Quy tắc: `INTERRUPTED` vẫn là lịch sử. Đối soát chỉ ghi thông tin, không gửi lại, không đổi thành `SUCCEEDED`. Quyết định được tính một lần và giữ qua các lần thử, nên một thiết bị đổi trạng thái giữa hai lần thử không tạo ra lý do thứ hai mâu thuẫn.

Ví dụ (dữ liệu tổng hợp): lần 1, lưu lỗi sau khi đã tính `STATE_MATCHES_AFTER_RESTART`. Lần 2, thiết bị khác giá trị và hàm đối soát sẽ trả `STATE_DIFFERS_AFTER_RESTART`. Kết quả đúng: bản ghi chỉ có `STATE_MATCHES_AFTER_RESTART`, được audit đúng một lần (`tests/unit/test_s2_09_recovery.py::test_reconciliation_decision_is_final_across_a_retry`).

## 8. Sơ đồ 5: Nạp lại hồ sơ như một giao dịch

```mermaid
flowchart TD
    F[Tệp hồ sơ được cấu hình] --> V{check_candidate: đọc, kiểm tra toàn bộ, lịch sử revision}
    V -- Lỗi --> X[Từ chối với mã cố định, không đổi gì]
    V -- Đạt --> S1[Đồng bộ: ControlService thu hồi tin cậy các identity đã đổi]
    S1 --> S2[Đồng bộ: mỗi sink đổi registry, tăng registry_generation]
    S2 --> A[Ghi audit đã thành công]
    A --> P[Bất đồng bộ: publish báo cáo downgrade]
    P --> Done[Kết thúc. Không khôi phục tin cậy]
```

Lịch sử revision được giữ trong tiến trình. Một `(profile_id, revision)` đã kích hoạt không được quay lại với nội dung khác, và không được hạ revision. Một hồ sơ bị gỡ rồi thêm lại với cùng nội dung được chấp nhận, nhưng vẫn phải chờ bằng chứng mới. Lịch sử không được lưu bền: khởi động lại tiến trình sẽ xóa lịch sử (giới hạn, mục 10).

Ví dụ đầu vào/đầu ra (dữ liệu tổng hợp):
- Tệp JSON hỏng → `CANDIDATE_INVALID`, audit `profile.reload_rejected` với `reason=CANDIDATE_INVALID`, không có nội dung tệp trong audit.
- `p-light#1` đã kích hoạt, tệp mới đổi `ha_version` mà giữ `revision=1` → `REVISION_CONTENT_CHANGED`.
- `p-light#2` đang hoạt động, tệp mới có `revision=1` → `REVISION_ROLLBACK`.

## 9. Sơ đồ 6: REST → PostgreSQL → mock HA → xác minh → Event Hub

```mermaid
sequenceDiagram
    participant C as Client REST
    participant A as API (xác thực, policy)
    participant K as ControlService
    participant DB as PostgreSQL
    participant M as Mock HA
    participant H as Event Hub
    C->>A: POST /commands (202)
    A->>K: submit (chính sách, idempotency)
    K->>DB: lưu DISPATCHING
    K->>M: call_service (một frame)
    M-->>K: ACK với context
    M-->>K: state_changed cùng context
    K->>K: xác minh bằng correlation khớp
    K->>DB: lưu SUCCEEDED (hoặc TIMED_OUT)
    K->>H: command.updated
```

Kiểm thử: `tests/integration/test_s2_09_e2e_ha.py`. Ca thành công kiểm tra: trạng thái `succeeded`, `verification=correlated`, đúng một `call_service`, dòng `commands` và audit `command.dispatched`/`command.succeeded` trong PostgreSQL, sự kiện `command.updated` đã đi qua hub, và token cùng context không xuất hiện trong sự kiện. Ca bằng chứng không đủ kiểm tra: ACK nhưng không báo cáo → `timed_out` với `NOT_VERIFIED`, đúng một lần gửi.

**Chưa chứng minh trong chuỗi này:** trình duyệt WebSocket nhận sự kiện qua socket. Đường stream được kiểm trong `test_s2_stream_pg.py` và `test_s2_stream_uvicorn.py`, không phải trong chuỗi này.

## 10. Trigger nạp lại: quyết định và giới hạn theo nền tảng

**Quyết định:** dùng tín hiệu `SIGHUP` trên POSIX, do tiến trình gửi tới bởi người dùng cùng hệ điều hành (hoặc root). Lý do: không mở cổng mạng, không có endpoint upload, không nhận đường dẫn từ client, và tận dụng quyền truy cập của hệ điều hành đã có sẵn trên máy vận hành.

| Nền tảng | Hành vi | Ghi chú |
|---|---|---|
| Linux | `SIGHUP` gọi `ProfileReloader.reload()` đọc đúng `SMARTHOME_HA_PROFILES_FILE` | Kiểm thử trên Linux CI (`test_posix_sighup_reloads_the_configured_file_only`) |
| Windows | Không có trigger sản xuất. `install_signal_trigger` trả `False` và ghi log | Đây là giới hạn đã biết. Hàm `reload()` vẫn gọi được từ mã kiểm thử |
| Luồng không phải luồng chính | Không cài đặt trigger, không làm lỗi khởi động | Ví dụ: `TestClient` chạy ứng dụng trên một luồng riêng |

Không có trigger nào tự phê duyệt hồ sơ. Hồ sơ `test` chỉ dùng trong môi trường test. Không có hồ sơ pilot nào được tạo trong S2-09.

Audit: `profile.reloaded` hoặc `profile.reload_rejected`, ghi một sự kiện mỗi nhà. Chi tiết chỉ gồm mã cố định và số đếm. Không ghi tên hồ sơ, fingerprint hay nội dung tệp. Lưu ý: audit ghi `actor_id=operator-process`, không xác định được cá nhân nào đã gửi tín hiệu.

## 11. Kết quả kiểm thử và CI

Kết quả cục bộ (Windows, sau commit `6e95061`):

| Kiểm tra | Kết quả |
|---|---|
| `ruff check .` | Đạt |
| `ruff format --check .` | Đạt (242 tệp) |
| `pytest` toàn bộ | 1078 passed, 176 skipped, 1 cảnh báo |
| Kiểm thử skip | Các ca cần PostgreSQL và một ca POSIX-only trên Windows |
| Đột biến (9 + 3 mục) | Mỗi lần tắt một cơ chế, test tương ứng thất bại |

Chuỗi kiểm chứng đột biến (tắt từng cơ chế rồi chạy lại test):

| Cơ chế bị tắt | Test bắt được |
|---|---|
| Kiểm tra lệnh bị hủy trước boundary | `test_abandoned_command_waiting_before_the_boundary_is_never_transmitted` |
| Timer đóng reservation | `test_cancellation_during_the_dispatched_write_still_expires_the_reservation` |
| Phân loại trước boundary | `test_failure_before_the_boundary_is_a_definite_non_transmission` |
| Nhánh sự cố sau boundary | `test_defect_after_the_boundary_is_an_unknown_outcome_not_a_failure` |
| Cache quyết định đối soát | `test_reconciliation_decision_is_final_across_a_retry` |
| Kiểm tra audit đối soát | `test_failed_audit_is_retried_and_never_reported_complete` |
| Kiểm tra rollback revision | `test_revision_rollback_is_refused` |
| Kiểm tra nội dung đổi dưới cùng revision | `test_removal_then_reintroduction_with_changed_content_is_refused` |
| Loại báo cáo của generation cũ | `test_reports_queued_before_a_profile_reload_are_dropped_not_judged` |

**CI đã xác minh (commit `14e0e56`, run `47752411354`, workflow CI):** job `checks` và `docker` đều thành công. Bước test: **1254 passed**, 1 cảnh báo, không có ca nào bị skip (chạy với `SMARTHOME_REQUIRE_POSTGRES=1`, nên các ca PostgreSQL đều chạy). Evaluation: **7/7**. Mermaid: **103/103** khối. Hai lần chạy thất bại trước đó (`47750738422`, `47751762286`, `47751766248`) đã được sửa và được ghi là lịch sử: row-shape của PostgreSQL, thời điểm ghi audit, và một assertion audit chưa đúng với đường báo cáo-trước-ACK.

## 12. Điều tra `test_slow_client_is_cut_with_1013` trên Windows

**Kết luận hiện tại: chưa giải quyết.**

- Test thực hiện 1500 báo cáo qua socket thật với hàng đợi nhận bằng 1. Mục đích là buộc áp lực ngược TCP tới máy chủ, kiểm tra đóng 1013.
- Trên Windows, bộ đệm TCP lớn hơn Linux nên áp lực ngược có thể đến chậm hơn, và thời gian đóng có thể vượt giới hạn 10 giây của test. Đây là **một giả thuyết**, chưa được kiểm chứng bằng đo đạc.
- Lần chạy cục bộ gần nhất trên Windows: đạt. Không tái hiện được lỗi trong phiên này.
- Đã có kiểm thử đơn vị xác định cho cùng hành vi: `test_count_overflow_closes_only_the_slow_subscriber` và `test_byte_overflow_happens_before_count_overflow` trong `tests/unit/test_s2_realtime_hub.py`, `test_overflow_during_snapshot_send_cancels_it_and_closes_1013` và `test_send_timeout_closes_1013_and_releases_after_the_sender_is_joined` trong `tests/unit/test_s2_stream_connection.py`.
- Không tăng thời gian chờ, không bỏ qua test trên Windows, không sửa khẳng định.

Cách tái hiện: chạy `python -m pytest tests/integration/test_s2_stream_uvicorn.py::test_slow_client_is_cut_with_1013 -q` nhiều lần trên Windows, ghi lại số lần thất bại và thông báo lỗi đầy đủ. Ghi kèm phiên bản Python, phiên bản `websockets` và cấu hình bộ đệm TCP nếu có.

## 13. Ca S2-08 còn thiếu: ánh xạ bằng chứng

| Ca yêu cầu | Bằng chứng hiện có |
|---|---|
| Idempotency đồng thời, tối đa một lần truyền | `tests/unit/test_s2_foundation_followups.py::test_concurrent_requests_with_same_key_create_one_command`, `tests/unit/test_s2_08_admission.py` |
| Cùng khóa, payload khác | `test_same_key_different_value_or_origin_conflicts`, `test_issue03_same_key_different_payload_is_not_treated_as_retry` |
| Người phê duyệt bị thu quyền khi chờ xác nhận | `test_f11_approver_demoted_while_the_durable_claim_is_pending`, `test_demoted_approver_cannot_approve`, `test_removed_approver_cannot_approve` |
| Người phê duyệt bị thu quyền quanh claim và chuẩn bị | `test_f11_approver_losing_owner_role_during_the_claim_fails_closed` |
| Hủy trước khi truyền | `test_cancellation_during_the_in_flight_write_sends_nothing_and_settles_the_row`, `test_abandoned_command_waiting_before_the_boundary_is_never_transmitted` |
| Lỗi DB trước dispatch | `test_database_failure_before_dispatch_sends_nothing`, `test_store_failure_before_dispatch_sends_nothing_and_does_not_wedge` |
| Lỗi DB sau khả năng có tác động | `test_database_failure_after_dispatch_keeps_the_in_memory_verification_window`, `test_defect_after_the_boundary_is_an_unknown_outcome_not_a_failure` |
| Nhiều gateway | Chưa có ca riêng cho HA. `test_s2_lifecycle_app.py` kiểm nhiều gateway ở tầng vòng đời |
| Nhiều nhà và cô lập | `test_projection_isolation_between_homes` (`tests/unit/test_s2_realtime_hub.py`), `test_two_homes_may_share_room_ids_and_external_refs` |
| Thu hồi hồ sơ khi đang thực thi | `test_profile_revoked_while_waiting_for_the_send_lock_sends_nothing` (`tests/integration/test_s2_08_ha_dispatch.py`), `test_profile_removed_while_awaiting_acknowledgement_blocks_verification` |
| Gateway lỗi trước và sau khi gửi | `test_connection_loss_after_transmission_is_outcome_unknown_not_failure`, `test_gateway_offline_marks_devices_offline_with_one_alert_and_recovery_resolves_it` |
| Báo cáo và ACK muộn sau khi epoch bị vô hiệu | `test_report_queue_overflow_ends_the_epoch_and_drops_its_reports` (`tests/integration/test_s2_ha_client.py`), `test_failure_publishes_backoff_before_any_other_coroutine_runs` |

Lưu ý: một số ca trên chỉ được kiểm gián tiếp (qua simulator hoặc qua test tầng thấp). Mục "Nhiều gateway" của HA chưa có ca trực tiếp. Không đếm các test simulator là bằng chứng HA.

## 14. Giới hạn còn lại

1. **Không có trình duyệt WebSocket thật** trong chuỗi đầu-cuối. Đây là giới hạn lớn nhất của bằng chứng Level A.
2. **Trigger nạp lại không có trên Windows.** Việc vận hành trên Windows cần một cơ chế khác, chưa được chọn.
3. **Lịch sử revision không bền.** Khởi động lại tiến trình xóa lịch sử. Một tệp cũ được đưa lại sau khi khởi động lại có thể được chấp nhận. Đây là giới hạn đã biết và cần quyết định lưu bền trong giai đoạn sau.
4. **Điều tra Windows chưa kết thúc** (mục 12).
5. **Kiểm thử thời gian có sẵn còn lỗi xác suất.** `test_gateway_correlation_arriving_before_send_returns_is_adopted` lỗi 1 trên 12 lần cả trên `main` lẫn nhánh này. Nguyên nhân khả dĩ: hạn chót xác minh được tính từ boundary, còn bước adopt correlation chạy sau khi `send` trả về. Dưới tải, bước này có thể vượt hạn chót. Chưa được xác nhận bằng đo đạc; chưa sửa để tránh làm yếu khẳng định.
6. **Mức B và C chưa thực hiện.** Không có kết luận nào về HA thật hoặc thiết bị thật.
7. **Phân loại lỗi dịch vụ HA là giả định có điều kiện.** Phản hồi lỗi có cấu trúc từ HA (`HA_SERVICE_REJECTED`) được coi là `FAILED`, vì HA đã trả lời rằng dịch vụ bị từ chối. Điều này chưa được chứng minh bằng HA thật: một dịch vụ có thể thực thi một phần rồi báo lỗi. Timeout ACK, đứt kết nối và lỗi giao thức sau điểm truyền luôn là `GATEWAY_OUTCOME_UNKNOWN`. Cần bằng chứng Level B để xác nhận giả định này.
8. **Audit không ghi ACK khi báo cáo đến trước ACK.** Nếu báo cáo xác minh lệnh khi lệnh đang gửi (`_dispatch` gọi `_enter_dispatched` chỉ khi lệnh còn `DISPATCHING`), bước chuyển `DISPATCHED` và audit `command.dispatched` bị bỏ qua. Audit terminal (`command.succeeded`) chỉ ghi `verification` và `reasons`, không ghi cờ `acknowledged`. Vì vậy trên đường này audit không phân biệt được ACK và xác minh. Kiểm thử đầu-cuối chỉ khẳng định bản ghi terminal. Cần bổ sung cờ ACK vào audit terminal ở phiên sau.
9. **Báo cáo tập trung chưa cập nhật đầy đủ** tại thời điểm viết tài liệu này (xem phần trạng thái ở đầu).

## 15. Câu hỏi và bài tập

1. Vì sao `mark_dispatched` không được gọi trước khi chờ khóa gửi? Nếu gọi sớm, một lệnh bị hủy có thể gây ra tác động gì?
2. Một lệnh bị hủy đúng lúc frame đã vào socket nhưng chưa có phản hồi. Vì sao không được kết luận "chưa gửi"?
3. Viết kiểm thử chứng minh nạp lại hồ sơ không khôi phục tin cậy, kể cả khi giá trị không đổi.
4. Tại sao quyết định đối soát phải được tính một lần? Hãy mô tả một tình huống mà tính lại sẽ tạo ra hai lý do mâu thuẫn.
5. Thiết kế một trigger nạp lại cho Windows. Liệt kê yêu cầu xác thực, cách giới hạn đường dẫn, và cách ghi audit mà không lộ nội dung.
6. Bài tập: thêm một ca vào `test_s2_09_e2e_ha.py` kiểm tra rằng sau khi hồ sơ bị thu hồi giữa chừng, lệnh tiếp theo bị từ chối trước khi có frame nào được gửi.

## 16. Nguồn mã và tài liệu liên quan

- Mã: `src/smarthome/gateway/ha/client.py`, `gateway.py`, `sink.py`, `reload.py`, `protocol.py`, `src/smarthome/gateway/dispatch.py`, `src/smarthome/control/execution.py`, `src/smarthome/bootstrap.py`, `src/smarthome/api/main.py`.
- Kiểm thử: `tests/unit/test_s2_09_transmission.py`, `test_s2_09_settlement.py`, `test_s2_09_settlement_lifecycle.py`, `test_s2_09_recovery.py`, `test_s2_09_profile_reload.py`; `tests/integration/test_s2_09_ha_recovery.py`, `test_s2_09_e2e_ha.py`.
- Liên quan: [S2-08 Dispatch](S2-08_HA_DISPATCH_VERIFICATION.md), [S2-05 Vòng đời gateway](S2-05_GATEWAY_LIFECYCLE.md), [S2-06 Client WebSocket](S2-06_HA_WEBSOCKET_CLIENT.md), [LLD P0-09](../03_architecture/lld/P0-09_HOME_ASSISTANT.md) (đã có hiệu chỉnh S2-09).
