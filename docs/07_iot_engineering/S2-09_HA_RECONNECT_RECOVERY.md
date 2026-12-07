# S2-09: Kết nối lại, khôi phục và vô hiệu hóa bằng chứng khi chạy thực tế (Home Assistant)

> **Trạng thái: PARTIAL (một phần).** Tài liệu này là hồ sơ hoàn thành duy nhất của S2-09: checklist ở mục 2 và bằng chứng ở mục 11–13. Cập nhật ngày 2026-12-07 hoàn thành các gói P1–P4 trên nhánh `feat/s2-09-completion` (PR #16).
> - Đã triển khai và kiểm thử ở mức Level A (giả lập cục bộ, không có thiết bị thật): F25–F28, khôi phục lệnh bị gián đoạn, kiểm thử đầu-cuối PostgreSQL + Mock HA + client WebSocket mạng thật, ghi nhận xác nhận (ACK) của gateway, phân loại lỗi dịch vụ HA và cảnh báo realtime qua socket.
> - Chưa hoàn tất (lý do S2-09 chưa đóng): (a) chưa có ca trực tiếp cho nhiều gateway Home Assistant; (b) nguyên nhân gốc của `test_slow_client_is_cut_with_1013` trên Windows chưa xác định; (c) chưa dùng trình duyệt thật, chỉ có client WebSocket mạng; (d) không có trigger nạp lại hồ sơ trên Windows (đã ghi nhận là giới hạn).
> - Mức B và C (phòng lab HA thật, hồ sơ pilot có xác nhận thật), M-07-1, M-08, M-09 và P0 (7/18) **vẫn chờ**. Không có phê duyệt tin cậy nào được tạo.
>
> Tài liệu này thay thế bản PARTIAL trước đó. Lịch sử của PR #15 và các commit cũ vẫn được giữ trong git.

## 1. Tóm tắt điều hành
S2-09 làm cho đường kết nối Home Assistant (HA) an toàn khi mạng hoặc phiên làm việc lỗi, khi lệnh bị hủy giữa chừng, khi máy chủ khởi động lại, và khi hồ sơ tin cậy được nạp lại lúc đang chạy.

Bốn nguyên tắc được kiểm chứng:

1. **Gửi là một điểm có kiểm soát.** Frame chỉ được ghi vào socket sau khi cổng kiểm tra của phiên và của `ControlService` vẫn cho phép (F25).
2. **Hủy không bao giờ để lại trạng thái treo.** Mỗi lệnh được chấp nhận có một đường kết thúc có giới hạn, do một tác vụ sở hữu, không phụ thuộc người gọi HTTP còn kết nối (F26).
3. **Mất phiên có hiệu lực ngay.** Lỗi phiên chuyển vòng đời sang `BACKOFF` ngay tại thời điểm lỗi, và báo cáo cũ không được áp dụng (F27).
4. **Nạp lại không khôi phục niềm tin.** Hồ sơ mới được kiểm tra toàn bộ, lịch sử revision được dự trữ và kiểm tra sức chứa trước khi kích hoạt, rồi kích hoạt trong một giao dịch đồng bộ. Không bao giờ biến một giá trị cũ thành bằng chứng mới (F28).

Kết quả đo được (ngày 2026-12-07): CI PostgreSQL bắt buộc của commit `b43c982` (gói P1) đạt 1257 test, không skip, Evaluation 7/7 (run `47785889653`). Commit `de8d0ac` (gói P2–P3) có hai ca socket cảnh báo thất bại vì lỗi xác thực payload trong chính test; lỗi đã sửa ở `62654cb`. Kết quả CI của HEAD cuối nằm ở mục 11. Cục bộ không có PostgreSQL, nên các ca PostgreSQL chỉ được xác minh trong CI.

## 2. Ma trận hoàn thành (checklist nội bộ)
Trạng thái: **Hoàn tất** = có mã, có kiểm thử đã chạy, có bằng chứng. **Một phần** = có mã và kiểm thử, nhưng còn thiếu một phần của yêu cầu. **Chờ** = chưa làm. Mục này là checklist để phiên sau tiếp tục mà không làm lại việc đã xong.

| Yêu cầu của brief | Trạng thái | File nguồn | Kiểm thử bắt buộc | Bằng chứng | Giới hạn còn lại |
|---|---|---|---|---|---|
| F25 điểm truyền thật | Hoàn tất (Level A) | `gateway/ha/client.py` (`HaSession._transmit`), `gateway/ha/gateway.py` (`send`, `boundary`), `control/execution.py` (`_may_transmit`, `_send_at_boundary`) | `tests/unit/test_s2_09_transmission.py`, `tests/unit/test_s2_09_settlement_lifecycle.py::test_abandoned_command_waiting_before_the_boundary_is_never_transmitted` | Kiểm thử hủy trước điểm truyền (mục 13) | Gửi cục bộ không chứng minh HA nhận hay thực thi |
| F26 hủy và settlement | Hoàn tất (Level A) | `control/execution.py` (`_dispatch`, `_enter_dispatched`, `_settle_late`, `_before_boundary`) | `test_s2_09_settlement.py`, `test_s2_09_settlement_lifecycle.py` | Kiểm thử settlement, deadline và phân loại sau điểm truyền (mục 13) | Trạng thái cuối cùng vẫn phụ thuộc thứ tự lưu trữ và hạn chót |
| F27 vô hiệu hóa epoch tức thời | Hoàn tất (Level A) | `gateway/ha/client.py` (`fail`), `gateway/ha/gateway.py` (`_epoch_failed`, `_process_reports`) | `tests/integration/test_s2_09_ha_recovery.py` | Kiểm thử lỗi phiên và backoff ngay lập tức (mục 13) | Không kiểm thử với HA thật |
| F28 nạp lại có giao dịch (P4) | Hoàn tất ở tầng thư viện; trigger POSIX | `gateway/ha/reload.py` (`RevisionHistory.check`, `stage`, `commit`; `ProfileReloader.reload`; `ReloadTrigger`), `gateway/ha/sink.py`, `api/main.py` (đăng ký và drain trigger) | `tests/unit/test_s2_09_profile_reload.py` | Ca mới: rollback bản đã biết, digest không phụ thuộc thứ tự, sức chứa lịch sử trước khi kích hoạt, audit lỗi sau kích hoạt và khi từ chối, coalescing tín hiệu, drain rồi hủy khi đóng | Lịch sử không bền qua khởi động lại; Windows không có trigger; SIGHUP chỉ kiểm trên Linux CI |
| F28 generation của báo cáo đang chờ | Hoàn tất (Level A) | `gateway/ha/protocol.py` (`HaStateChange.registry_generation`), `gateway/ha/gateway.py` (`_registry_generation`, `_on_event`) | `test_reports_queued_before_a_profile_reload_are_dropped_not_judged` | Kiểm thử báo cáo đang chờ bị bỏ sau nạp lại (mục 13) | Chưa kiểm thử bằng báo cáo HA thật |
| Khôi phục lệnh bị gián đoạn (D) | Hoàn tất (Level A) | `control/execution.py` (`reconcile_interrupted`, `_reconcile_pending`, `_schedule_reconcile_retry`) | `tests/unit/test_s2_09_recovery.py` | Kiểm thử quyết định khôi phục và audit (mục 13) | Chưa có kiểm thử khởi động lại tiến trình thật |
| ACK audit: ghi xác nhận độc lập với trạng thái (P2) | Hoàn tất (Level A) | `control/execution.py` (`_audit_acknowledged`, `_dispatch`, `_settle_late`) | `tests/unit/test_s2_08_evidence.py` (4 ca ACK: trước báo cáo, báo cáo trước ACK, ACK trễ sau hủy người gọi, ACK trễ sau timeout); `test_s2_09_e2e_ha.py` (ca ACK không kèm báo cáo: đúng một dòng ACK) | CI PostgreSQL bắt buộc | Không có ACK thật từ HA (Level B) |
| Phân loại lỗi dịch vụ HA (P2) | Hoàn tất (Level A), giả định có điều kiện | `gateway/ha/gateway.py` (`SERVICE_REFUSAL_BEFORE_EXECUTION`, `send`) | `tests/integration/test_s2_08_ha_dispatch.py`: `test_service_rejection_is_a_definite_failure_with_a_fixed_code` (`not_found`), `test_error_result_after_possible_partial_execution_is_an_unknown_outcome` (`home_assistant_error`) | Pass cục bộ, 44 ca HA và client | Allowlist `invalid_format`, `not_found` dựa trên quy ước HA đã biết; cần xác nhận Level B |
| Kiểm thử đầu-cuối PostgreSQL + Mock HA + WebSocket mạng (P1) | Hoàn tất (Level A) cho 3 ca bắt buộc | `tests/integration/test_s2_09_e2e_ha.py`, `tests/integration/test_s2_stream_uvicorn.py` (`LiveServer` nhận app dựng sẵn) | 3 ca socket (thành công; ACK không đủ bằng chứng; báo cáo trước ACK) và 2 ca TestClient | CI PostgreSQL bắt buộc, run `47785889653` (`b43c982`): 1257 passed, 0 skipped | Client mạng, không phải trình duyệt; Mock HA không phải HA thật |
| Cảnh báo realtime qua socket (P2) | Hoàn tất (Level A) cho COMMAND_UNVERIFIED và GATEWAY_OFFLINE; STORAGE_DEGRADED có sẵn | `realtime/alerts.py`, `control/execution.py`; kiểm thử trong `test_s2_09_e2e_ha.py` (kích hoạt, giải quyết, khử trùng lặp, payload công khai hợp lệ theo contract v1) | `test_unverified_command_alert_is_raised_and_resolved_over_the_socket`, `test_gateway_offline_alert_is_raised_on_disconnect_and_resolved_after_reconnect`, `test_storage_alert_reaches_the_client_as_a_valid_safety_alert` (có sẵn) | CI PostgreSQL bắt buộc (run xác nhận ở mục 11) | Cô lập giữa hai nhà qua socket chỉ có ở tầng unit; chưa có ca đa-gateway |
| Hủy sau điểm truyền của HA (P3) | Hoàn tất (Level A) | `control/execution.py` (`_dispatch` nhánh hủy, `_settle_late`) | `tests/integration/test_s2_08_ha_dispatch.py::test_caller_cancelled_after_transmission_never_resends_and_settles_by_its_deadline` | Pass cục bộ | Chưa có ca hủy trước điểm truyền riêng cho adapter HA (đã có ở tầng unit) |
| Thiếu sót S2-08 còn lại (P3) | Một phần | Xem mục 13 | Xem mục 13 | Xem mục 13 | Đa-gateway HA chưa có ca trực tiếp; ACK trễ từ epoch đã vô hiệu chỉ kiểm ở tầng gateway/unit |
| Test thời gian `test_gateway_correlation_arriving_before_send_returns_is_adopted` (P3) | Hoàn tất (nguyên nhân ở test clock) | `tests/unit/test_hardening.py` (`StrictlyIncreasingClock`) | Chính test này | Trước khi sửa: 7/12 lần thất bại trên máy này với mã gốc. Sau khi sửa: 20/20 lần đạt | Quy tắc production (hai báo cáo cùng `observed_at` với giá trị khác → vô hiệu hóa thiết bị) được giữ nguyên, có chủ đích |
| Điều tra `test_slow_client_is_cut_with_1013` (P3) | Chưa giải quyết | `tests/integration/test_s2_stream_uvicorn.py` (assertion có mã đóng thực tế), `tests/unit/test_s2_realtime_hub.py`, `tests/unit/test_s2_stream_connection.py` | Các unit test backpressure đã có | Mục 12 | Chưa tái hiện được trong module; nguyên nhân gốc chưa xác định |
| Cập nhật tài liệu chính sách và báo cáo (P5) | Hoàn tất (đang cập nhật) | ADR 0003, ARCHITECTURE, SECURITY_AND_SAFETY, SPRINT2_ACCEPTANCE, LLD P0-09, báo cáo trung tâm và Sprint 2 | `tests/unit/test_docs.py` (liên kết, neo, khối Mermaid) | Mục 11 | Xem từng tài liệu |
| Ca đa-gateway và đa-nhà của HA | Chờ | — | — | — | Chưa có ca trực tiếp cho nhiều gateway HA; đây là lý do S2-09 chưa đóng |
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
    participant C as Client REST / WebSocket
    participant A as API (xác thực, policy)
    participant K as ControlService
    participant DB as PostgreSQL
    participant M as Mock HA
    participant H as Event Hub
    C->>A: POST /commands (202, cookie phiên + CSRF)
    A->>K: submit (chính sách, idempotency)
    K->>DB: lưu DISPATCHING (trước frame)
    K->>M: call_service (một frame)
    M-->>K: ACK với context
    M-->>K: state_changed cùng context
    K->>K: xác minh bằng correlation khớp
    K->>DB: lưu SUCCEEDED (hoặc TIMED_OUT)
    K->>DB: ghi nhận ACK đúng một lần (command.dispatched hoặc command.acknowledged)
    K->>H: command.updated và device.view
    H-->>C: sự kiện qua stream sản xuất (WebSocket)
```
Kiểm thử: `tests/integration/test_s2_09_e2e_ha.py`. Chuỗi đầy đủ chạy qua socket thật (P1): client REST đăng nhập bằng cookie phiên và tiêu đề CSRF (không dùng xác thực phát triển), gửi `POST /commands`, sau đó client WebSocket mạng đọc kết quả từ endpoint stream sản xuất với subprotocol `SUBPROTOCOL`.

Ba ca bắt buộc:

| Ca | Báo cáo và ACK | Kết quả mong đợi |
|---|---|---|
| Thành công đã xác minh | ACK, rồi báo cáo mang context khớp | `succeeded`, `verification=correlated`, đúng một lần gửi |
| ACK không đủ bằng chứng | Chỉ ACK, thiết bị không báo cáo | `timed_out` với `NOT_VERIFIED`, không gửi lại |
| Báo cáo trước ACK | Báo cáo mang context, rồi ACK có cùng context | `succeeded`, `correlation_id` được chấp nhận muộn |

Mỗi ca kiểm tra: snapshot đầu tiên; `home_id`, `stream_id`, `schema_version` nhất quán; `seq` tăng dần; sự kiện `device.view` và `command.updated`; trạng thái cuối trên stream; dòng `commands` trong PostgreSQL; ở ca ACK không kèm báo cáo, đúng một dòng ghi nhận ACK (`command.dispatched` hoặc `command.acknowledged`); lúc mock HA nhận frame, bản ghi DISPATCHING đã có trong PostgreSQL; token và context HA không xuất hiện trong thông điệp công khai.

Hai ca cảnh báo chạy trên cùng harness: `COMMAND_UNVERIFIED` được kích hoạt bởi lệnh timeout và được giải quyết bởi lệnh xác minh sau đó; `GATEWAY_OFFLINE` được kích hoạt khi mất kết nối giữa lúc có lệnh đang bay, rồi được giải quyết sau khi gateway kết nối lại và đồng bộ. Lệnh bị mất không bao giờ được gửi lại.

Hai ca TestClient cũ (`ha_stack`) vẫn được giữ, vì chúng kiểm chuỗi trong tiến trình với cùng mock HA.

**Chưa chứng minh trong chuỗi này:** trình duyệt thật; Home Assistant thật (Level B); nhiều gateway HA.

## 10. Trigger nạp lại: quyết định và giới hạn theo nền tảng
**Quyết định:** dùng tín hiệu `SIGHUP` trên POSIX, do tiến trình gửi tới bởi người dùng cùng hệ điều hành (hoặc root). Lý do: không mở cổng mạng, không có endpoint upload, không nhận đường dẫn từ client, và tận dụng quyền truy cập của hệ điều hành đã có sẵn trên máy vận hành.

Điều khiển tín hiệu (P4): `ReloadTrigger` gộp các tín hiệu. Tại một thời điểm chỉ có một lần nạp lại đang chạy, và các tín hiệu đến trong lúc đó chỉ tạo tối đa một lần nạp lại tiếp theo. Khi tắt tiến trình, trigger gỡ bộ xử lý tín hiệu, ngừng nhận tín hiệu mới, chờ lần nạp lại đang chạy tối đa 5 giây rồi mới hủy. Trigger được đăng ký trước khi control service đóng, nên không có lần nạp lại nào còn chạy khi cơ sở dữ liệu đóng.

| Nền tảng | Hành vi | Ghi chú |
|---|---|---|
| Linux | `SIGHUP` gọi `ProfileReloader.reload()` đọc đúng `SMARTHOME_HA_PROFILES_FILE` | Kiểm thử trên Linux CI (`test_posix_sighup_reloads_the_configured_file_only`) |
| Windows | Không có trigger sản xuất. `install_signal_trigger` trả `None` và ghi log | Giới hạn đã biết. Hàm `reload()` vẫn gọi được từ mã kiểm thử và công cụ phát triển |
| Luồng không phải luồng chính | Không cài đặt trigger, không làm lỗi khởi động | Ví dụ: `TestClient` chạy ứng dụng trên một luồng riêng |

**Lịch sử revision (P4):** một `(profile_id, revision)` đã kích hoạt không được quay lại với nội dung khác. Mọi revision thấp hơn revision cao nhất đã kích hoạt của cùng hồ sơ đều bị từ chối, kể cả khi nội dung giống hệt bản đã biết. Lịch sử và sức chứa được kiểm tra trước khi kích hoạt; khi bị từ chối, registry và lịch sử đều không đổi. Lịch sử chỉ tồn tại trong tiến trình: **khởi động lại tiến trình sẽ xóa lịch sử**. Đây là giới hạn vận hành đã ghi nhận, không phải bảo vệ rollback bền vững.

Không có trigger nào tự phê duyệt hồ sơ. Hồ sơ `test` chỉ dùng trong môi trường test. Không có hồ sơ pilot nào được tạo trong S2-09.

Audit: `profile.reloaded`, `profile.reload_rejected`. Nếu ghi audit thành công thì kết quả là `RELOADED`; nếu audit lỗi sau khi kích hoạt, kích hoạt vẫn có hiệu lực, lỗi được ghi log và kết quả là `RELOADED_UNAUDITED`. Chi tiết chỉ gồm mã cố định và số đếm. Không ghi tên hồ sơ, fingerprint hay nội dung tệp. Sự kiện audit của nạp lại không ghi danh tính người gửi tín hiệu; hệ thống chỉ biết tiến trình đã nạp lại. Đây là giới hạn đã ghi nhận.

## 11. Kết quả kiểm thử và CI
Kết quả cục bộ (Windows, sau P4, trước commit tài liệu): `ruff check .` đạt; `ruff format --check .` đạt (242 tệp); `pytest` đầy đủ: **1091 passed, 181 skipped, 0 failed**. 181 ca skip là ca cần PostgreSQL (không có DSN cục bộ trong phiên này; PostgreSQL cục bộ yêu cầu mật khẩu không có sẵn, nên không dùng). Các ca đó chỉ được chạy trong CI bắt buộc.

Lịch sử CI của nhánh (PR #16):

| Commit | Run | Kết quả | Ghi chú |
|---|---|---|---|
| `14e0e56` | `47752411354` | Thành công | Nền của S2-09 trước phiên này: 1254 passed, Evaluation 7/7 |
| `b43c982` (P1) | `47785889653` | Thành công | 1257 passed, 0 skipped; 3 ca socket mới chạy trên PostgreSQL thật |
| `de8d0ac` (P2–P3) | `47787725998` | Thất bại | 2 ca cảnh báo socket: lỗi xác thực payload trong chính test (đã sửa) |
| `1e03928` (P4) | `47788280835` | Thất bại | Cùng lỗi xác thực payload (2 ca cảnh báo); đã sửa ở `62654cb` |
| `89b7768` (P3) | `47788417688` | Thất bại | Cùng lỗi; đã sửa ở `62654cb` |
| `62654cb` (sửa, HEAD tại thời điểm ghi) | `47788577313` | **Thành công** | 1273 passed, 1 warning, 0 skipped; Evaluation 7/7 |

Ghi chú: hai run thất bại `1e03928` và `89b7768` có cùng nguyên nhân với `de8d0ac` (lỗi xác thực payload trong test). Chúng không được coi là bằng chứng cho HEAD; bằng chứng là run `47788577313` trên `62654cb`.

Kiểm chứng cuối trên HEAD tài liệu (sau commit tài liệu): `tests/unit/test_docs.py` (177 passed: liên kết, neo, khối Mermaid). Các kiểm tra còn lại (ruff, `git diff --check`, Docker) và CI của commit tài liệu được ghi trong báo cáo cuối; không dùng kết quả của commit cũ làm bằng chứng cho HEAD cuối.

## 12. Điều tra `test_slow_client_is_cut_with_1013` trên Windows
**Kết luận hiện tại: chưa giải quyết nguyên nhân gốc.**

Những gì đã làm trong phiên này:

- Chạy riêng `test_slow_client_is_cut_with_1013`: **6/6 đạt** (1,4–2,9 giây mỗi lần).
- Chạy toàn bộ `tests/integration/test_s2_stream_uvicorn.py`: **4/4 lần đạt** (25 ca mỗi lần).
- Chạy toàn bộ bộ kiểm thử cục bộ: **1 lần thất bại** của cùng test trong bối cảnh tải cao. Thông báo lỗi đầy đủ **không được lưu**, nên chưa biết đây là đóng sớm, hết thời gian 10 giây khi đóng, hay timeout của `live.call` (10 giây). Đây là khoảng trống bằng chứng.
- Không tăng thời gian chờ, không bỏ qua test trên Windows, không sửa khẳng định.
- Đổi khẳng định để in mã đóng và lý do thực tế: `assert (code, reason) in {(1013, "RESYNC_REQUIRED"), (1013, "SEND_TIMEOUT")}, (code, reason)`. Lần thất bại sau sẽ có đủ thông tin.

Giả thuyết còn lại (chưa đo): trên Windows, bộ đệm TCP lớn có thể làm áp lực ngược đến chậm hơn; khi máy tải cao, thời gian đóng có thể vượt giới hạn test. Giả thuyết này chưa được kiểm chứng.

Bằng chứng deterministic đã có cho cùng hành vi backpressure: `test_count_overflow_closes_only_the_slow_subscriber` và `test_byte_overflow_happens_before_count_overflow` (`tests/unit/test_s2_realtime_hub.py`), `test_overflow_during_snapshot_send_cancels_it_and_closes_1013` và `test_send_timeout_closes_1013_and_releases_after_the_sender_is_joined` (`tests/unit/test_s2_stream_connection.py`). Các ca này bao phủ: tràn hàng đợi, kế toán in-flight, vô hiệu hóa người đăng ký, mã 1013 và cô lập người đăng ký khỏe mạnh.

Cách tái hiện tiếp theo: chạy `python -m pytest tests/integration/test_s2_stream_uvicorn.py -q` nhiều lần trong bộ đầy đủ trên Windows, lưu toàn bộ thông báo lỗi và thời gian từng ca. Ghi kèm phiên bản Python, phiên bản `websockets` và cấu hình bộ đệm TCP.

## 13. Ca S2-08 còn thiếu: ánh xạ bằng chứng
| Ca yêu cầu | Bằng chứng hiện có | Trạng thái |
|---|---|---|
| Idempotency đồng thời, tối đa một lần truyền | `tests/unit/test_s2_foundation_followups.py::test_concurrent_requests_with_same_key_create_one_command`, `tests/unit/test_s2_08_admission.py` | Có (tầng ứng dụng) |
| Cùng khóa, payload khác | `test_same_key_different_value_or_origin_conflicts`, `test_issue03_same_key_different_payload_is_not_treated_as_retry` | Có |
| Người phê duyệt bị thu quyền khi chờ xác nhận | `test_f11_approver_demoted_while_the_durable_claim_is_pending`, `test_demoted_approver_cannot_approve`, `test_removed_approver_cannot_approve` | Có |
| Người phê duyệt bị thu quyền quanh claim và chuẩn bị | `test_f11_approver_losing_owner_role_during_the_claim_fails_closed` | Có |
| Hủy trước khi truyền | `test_cancellation_during_the_in_flight_write_sends_nothing_and_settles_the_row`, `test_abandoned_command_waiting_before_the_boundary_is_never_transmitted` | Có |
| Hủy sau khi truyền (adapter HA) | `tests/integration/test_s2_08_ha_dispatch.py::test_caller_cancelled_after_transmission_never_resends_and_settles_by_its_deadline` | Có (P3) |
| Lỗi DB trước dispatch | `test_database_failure_before_dispatch_sends_nothing`, `test_store_failure_before_dispatch_sends_nothing_and_does_not_wedge` | Có |
| Lỗi DB sau khả năng có tác động | `test_database_failure_after_dispatch_keeps_the_in_memory_verification_window`, `test_defect_after_the_boundary_is_an_unknown_outcome_not_a_failure` | Có |
| Nhiều gateway (HA) | Chưa có ca trực tiếp cho adapter HA. `test_s2_lifecycle_app.py` kiểm nhiều gateway ở tầng vòng đời | **Chưa hoàn tất** |
| Nhiều nhà và cô lập | `test_projection_isolation_between_homes` (`tests/unit/test_s2_realtime_hub.py`), `test_two_homes_may_share_room_ids_and_external_refs` | Có ở tầng unit |
| Thu hồi hồ sơ khi đang thực thi | `test_profile_revoked_while_waiting_for_the_send_lock_sends_nothing` (`tests/integration/test_s2_08_ha_dispatch.py`), `test_profile_removed_while_awaiting_acknowledgement_blocks_verification` | Có |
| Gateway lỗi trước và sau khi gửi | `test_connection_loss_after_transmission_is_outcome_unknown_not_failure`, `test_gateway_offline_marks_devices_offline_with_one_alert_and_recovery_resolves_it` (unit), `test_gateway_offline_alert_is_raised_on_disconnect_and_resolved_after_reconnect` (socket, P2) | Có |
| Báo cáo và ACK trễ sau khi epoch bị vô hiệu | `test_report_queue_overflow_ends_the_epoch_and_drops_its_reports` (`tests/integration/test_s2_ha_client.py`), `test_failure_publishes_backoff_before_any_other_coroutine_runs`. ACK trễ sau timeout và sau báo cáo: `test_s2_08_evidence.py` (P2) | Một phần: ACK từ một epoch đã đóng không thể đến qua socket mới; chỉ kiểm ở tầng gateway/unit |

Lưu ý: một số ca trên chỉ được kiểm gián tiếp (qua simulator hoặc tầng thấp). Không đếm các test simulator là bằng chứng HA. Mục đa-gateway của HA vẫn là khoảng trống trực tiếp.

## 14. Giới hạn còn lại
1. **Không có trình duyệt thật** trong chuỗi đầu-cuối. Client WebSocket mạng đã được dùng, nhưng đó không phải trình duyệt. Đây là giới hạn lớn nhất của bằng chứng Level A.
2. **Trigger nạp lại không có trên Windows.** Việc vận hành trên Windows cần một cơ chế khác, chưa được chọn.
3. **Lịch sử revision không bền.** Khởi động lại tiến trình xóa lịch sử, nên một tệp cũ được đưa lại sau khi khởi động lại có thể được chấp nhận. Đây là giới hạn đã biết; lưu bền cần quyết định ở giai đoạn sau và không được coi là đã có.
4. **Điều tra Windows chưa kết thúc** (mục 12): chưa có nguyên nhân gốc, chưa có thông báo lỗi đầy đủ của lần thất bại trong bộ đầy đủ.
5. **Kiểm thử thời gian đã xử lý nguyên nhân.** `test_gateway_correlation_arriving_before_send_returns_is_adopted` từng thất bại 7/12 lần trên máy này với mã gốc, do hai báo cáo cùng `observed_at` trong test clock bị coi là trùng lặp. Test nay dùng clock tăng nghiêm ngặt; quy tắc production được giữ nguyên.
6. **Mức B và C chưa thực hiện.** Không có kết luận nào về HA thật hoặc thiết bị thật.
7. **Phân loại lỗi dịch vụ HA là giả định có điều kiện (P2).** Chỉ `invalid_format` và `not_found` được coi là từ chối xác định, vì chúng là lỗi HA trả về trước khi handler dịch vụ chạy. Mọi mã lỗi khác (ví dụ `home_assistant_error`, `service_validation_error`, `unknown_error`) là kết quả không chắc chắn, vì dịch vụ có thể đã thực thi một phần. Timeout ACK, đứt kết nối và lỗi giao thức sau điểm truyền luôn là `GATEWAY_OUTCOME_UNKNOWN`. Cần bằng chứng Level B để xác nhận danh sách này.
8. **ACK đã được ghi nhận độc lập (P2).** Khi báo cáo xác minh lệnh trước khi ACK được xử lý, audit `command.acknowledged` ghi nhận ACK, không đổi trạng thái terminal và không ngụ ý xác minh. Mỗi lần truyền chỉ có một dòng ghi nhận ACK. Dòng `command.dispatched` vẫn mang cờ `acknowledged` khi lệnh còn đang bay.
9. **Ca đa-gateway của HA chưa có** (mục 13). Đây là lý do S2-09 chưa đóng.
10. **Báo cáo tập trung** được cập nhật ở các tài liệu liệt kê ở mục 11; các chỗ mô tả trạng thái cũ đã được sửa hoặc đánh dấu là lịch sử.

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
