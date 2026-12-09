# S2-09: Kết nối lại, khôi phục và vô hiệu hóa bằng chứng khi chạy thực tế (Home Assistant)


> **Trạng thái: Level A hoàn tất trên HEAD `0ccc374` (PR #16, chờ merge).** Cập nhật ngày 2026-12-07.
> - Cập nhật G2 (2026-12-09): đồng bộ tài liệu với hợp đồng P0-08 về thứ tự ghi trạng thái kết thúc (sơ đồ 6 và mục 9.1, giới hạn 6). Mã sản xuất không đổi.
> - Đã kiểm chứng ở Level A (giả lập cục bộ, không có thiết bị thật): F25–F28; khôi phục lệnh gián đoạn; ghi nhận ACK độc lập; phân loại lỗi dịch vụ HA; cảnh báo realtime qua socket; kiểm thử đầu-cuối PostgreSQL + mock HA + WebSocket mạng; hai gateway HA độc lập với hai mock HA; cách ly giữa nhà HA và nhà mô phỏng qua WebSocket xác thực.
> - Giới hạn đã ghi nhận, không chặn S2-09: không có trình duyệt thật; không có trigger nạp lại trên Windows; lịch sử revision chỉ tồn tại trong tiến trình; nguyên nhân `test_slow_client_is_cut_with_1013` trên Windows chưa xác định (chuyển sang S2-11); Mức B (Home Assistant thật), Mức C (thiết bị vật lý), M-07-1, M-08, M-09.
> - P0 giữ 7/18. Không có phê duyệt tin cậy nào được tạo.

## 1. Tóm tắt điều hành
S2-09 làm cho đường kết nối Home Assistant (HA) an toàn khi mạng hoặc phiên làm việc lỗi, khi lệnh bị hủy giữa chừng, khi máy chủ khởi động lại, và khi hồ sơ tin cậy được nạp lại lúc đang chạy.

Bốn nguyên tắc được kiểm chứng:

1. **Gửi là một điểm có kiểm soát.** Frame chỉ được ghi vào socket sau khi cổng kiểm tra của phiên và của `ControlService` vẫn cho phép (F25).
2. **Hủy không bao giờ để lại trạng thái treo.** Mỗi lệnh được chấp nhận có một đường kết thúc có giới hạn, do một tác vụ sở hữu, không phụ thuộc người gọi HTTP còn kết nối (F26).
3. **Mất phiên có hiệu lực ngay.** Lỗi phiên chuyển vòng đời sang `BACKOFF` ngay tại thời điểm lỗi, và báo cáo cũ không được áp dụng (F27).
4. **Nạp lại không khôi phục niềm tin.** Hồ sơ mới được kiểm tra toàn bộ, lịch sử revision được dự trữ và kiểm tra sức chứa trước khi kích hoạt, rồi kích hoạt trong một giao dịch đồng bộ. Không bao giờ biến một giá trị cũ thành bằng chứng mới (F28).

Kết quả đo được (ngày 2026-12-07): CI PostgreSQL bắt buộc của commit `b43c982` (gói P1) đạt 1257 test, không skip, Evaluation 7/7 (run `47785889653`). Commit `de8d0ac` (gói P2–P3) có hai ca socket cảnh báo thất bại vì lỗi xác thực payload trong chính test; lỗi đã sửa ở `62654cb`. Kết quả CI của HEAD cuối nằm ở mục 11. Cục bộ không có PostgreSQL, nên các ca PostgreSQL chỉ được xác minh trong CI.

## 2. Ma trận hoàn thành (checklist nội bộ)
Trạng thái: **Hoàn tất** = có mã, có kiểm thử đã chạy, có bằng chứng CI hoặc kiểm thử cục bộ. **Giới hạn** = đã làm nhưng có phạm vi ghi rõ. Mục này là checklist để phiên sau tiếp tục mà không làm lại việc đã xong.

| Yêu cầu | Trạng thái | File nguồn | Kiểm thử | Bằng chứng | Giới hạn |
|---|---|---|---|---|---|
| F25 điểm truyền thật | Hoàn tất (Level A) | `gateway/ha/client.py` (`HaSession._transmit`), `gateway/ha/gateway.py` (`send`), `control/execution.py` (`_may_transmit`, `_send_at_boundary`) | `tests/unit/test_s2_09_transmission.py`, `tests/unit/test_s2_09_settlement_lifecycle.py::test_abandoned_command_waiting_before_the_boundary_is_never_transmitted` | CI `47795008088` | Gửi cục bộ không chứng minh HA nhận hay thực thi |
| F26 hủy và settlement | Hoàn tất (Level A) | `control/execution.py` (`_dispatch`, `_enter_dispatched`, `_settle_late`) | `tests/unit/test_s2_09_settlement.py`, `tests/unit/test_s2_09_settlement_lifecycle.py` | CI `47795008088` | Trạng thái cuối phụ thuộc thứ tự lưu trữ và hạn chót |
| F27 vô hiệu hóa epoch tức thời | Hoàn tất (Level A) | `gateway/ha/client.py` (`fail`), `gateway/ha/gateway.py` (`_epoch_failed`) | `tests/integration/test_s2_09_ha_recovery.py` | CI `47795008088` | Không kiểm thử với HA thật |
| F28 nạp lại có giao dịch | Hoàn tất (Level A) | `gateway/ha/reload.py`, `gateway/ha/sink.py`, `bootstrap.py` (`build_profile_reloader`), `api/main.py` | `tests/unit/test_s2_09_profile_reload.py` | CI `47795008088` | Lịch sử không bền qua khởi động lại; Windows không có trigger |
| Audit nạp lại trả kết quả đúng (P3) | Hoàn tất (Level A) | `bootstrap.py` (callback `audit` ném lỗi khi ghi thất bại) | `test_failed_operator_audit_write_is_reported_as_unaudited` | Đã thấy `RELOADED` khi bỏ bản sửa, `RELOADED_UNAUDITED` khi có bản sửa | Ghi audit chỉ là ghi nhận, không bảo đảm bền |
| Reconnect epoch: báo cáo cũ không đến sink | Hoàn tất (Level A) | `gateway/ha/gateway.py` | `test_reports_queued_before_an_epoch_failure_never_reach_the_sink`, `test_worker_resuming_into_a_failed_epoch_does_not_apply_queued_reports` (`test_s2_09_ha_recovery.py`) | CI `47795008088` | ACK của epoch đã đóng không thể đến qua socket đã đóng (giới hạn của transport) |
| Khôi phục lệnh gián đoạn | Hoàn tất (Level A) | `control/execution.py` (`reconcile_interrupted`) | `tests/unit/test_s2_09_recovery.py` | CI `47795008088` | Chưa có khởi động lại tiến trình thật |
| ACK audit độc lập (P2) | Hoàn tất (Level A) | `control/execution.py` (`_audit_acknowledged`) | `tests/unit/test_s2_08_evidence.py` (4 ca ACK); `test_s2_09_e2e_ha.py` | CI `47795008088` | Không có ACK thật từ HA |
| Phân loại lỗi dịch vụ HA (P2) | Hoàn tất (Level A), giả định có điều kiện | `gateway/ha/gateway.py` (`SERVICE_REFUSAL_BEFORE_EXECUTION`) | `test_service_rejection_is_a_definite_failure_with_a_fixed_code`, `test_error_result_after_possible_partial_execution_is_an_unknown_outcome` | CI `47795008088` | Danh sách `invalid_format`, `not_found` cần xác nhận ở Mức B |
| Đầu-cuối PostgreSQL + mock HA + WebSocket mạng (P1) | Hoàn tất (Level A) | `tests/integration/test_s2_09_e2e_ha.py`, `tests/integration/test_s2_stream_uvicorn.py` | 3 ca luồng + 2 ca cảnh báo qua socket; 2 ca TestClient | CI `47795008088` | Client mạng, không phải trình duyệt |
| Cảnh báo realtime qua socket (P2) | Hoàn tất (Level A) cho COMMAND_UNVERIFIED và GATEWAY_OFFLINE | `control/execution.py`, `realtime/alerts.py` | `test_unverified_command_alert_is_raised_and_resolved_over_the_socket`, `test_gateway_offline_alert_is_raised_on_disconnect_and_resolved_after_reconnect` | CI `47795008088` | Không có ca cảnh báo cô lập giữa hai nhà qua socket |
| Nhiều gateway HA độc lập (P5) | Hoàn tất (Level A) | `gateway/ha/gateway.py`, `gateway/ha/sink.py` | `tests/integration/test_s2_09_multi_gateway_ha.py` (4 ca) | CI `47795008088`; chạy cục bộ 4/4 đạt, 4 lần liên tiếp | Token kiểm thử được tiêm riêng; sản phẩm vẫn chỉ có một tham chiếu token HA |
| Cách ly nhà HA và nhà mô phỏng qua WebSocket xác thực (P5) | Hoàn tất (Level A) | `tests/integration/test_s2_09_cross_home_ws.py` | `test_ha_home_and_simulated_home_streams_never_cross` | CI `47795008088` | Không có cảnh báo an toàn trong luồng này |
| Hồi quy HA: đồng thời và trùng khóa idempotency (P3) | Hoàn tất (Level A) | — | `test_concurrent_same_key_requests_create_one_command_and_one_transmission`, `test_same_key_with_a_different_payload_is_refused_and_never_transmitted_again` | CI `47795008088` | — |
| Hồi quy HA: lỗi ghi trước và sau khi có thể đã gửi (P3) | Hoàn tất (Level A) | — | `test_database_failure_before_transmission_sends_no_service_call`, `test_database_failure_after_possible_transmission_is_not_a_second_send_or_a_false_failure` | CI `47795008088` | — |
| Hủy sau điểm truyền của HA (P3) | Hoàn tất (Level A) | `control/execution.py` | `test_caller_cancelled_after_transmission_never_resends_and_settles_by_its_deadline` | CI `47795008088` | — |
| Thu quyền người phê duyệt | Hoàn tất ở tầng điều khiển; không lặp lại ở HA | `control/execution.py` | `test_f11_approver_demoted_while_the_durable_claim_is_pending` (PostgreSQL), `test_demoted_approver_cannot_approve` | CI `47795008088` | Chưa có ca HA riêng; đường phê duyệt không đặc thù cho HA |
| Điều tra `test_gateway_correlation_arriving_before_send_returns_is_adopted` (P3) | Hoàn tất (nguyên nhân ở test clock) | `tests/unit/test_hardening.py` | Chính test này | Trước khi sửa 7/12 lần thất bại; sau khi sửa 20/20 đạt | Quy tắc production được giữ nguyên |
| Slow-client `test_slow_client_is_cut_with_1013` (P3, P4) | Bằng chứng xác định đầy đủ; nguyên nhân Windows chưa xác định | Xem mục 12 | Xem mục 12 | 3/3 lần, 76 ca đạt | Chuyển S2-11 |
| Ca đa-gateway tại mức ứng dụng | Không làm (ngoài phạm vi, xem mục 14) | — | — | — | — |
| Mức B và C | Chờ | — | — | — | Không chặn S2-09 theo brief |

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
    K->>H: command.updated và device.view (công bố trước)
    H-->>C: sự kiện qua stream sản xuất (WebSocket)
    K->>DB: lưu SUCCEEDED hoặc TIMED_OUT (ghi nỗ lực tốt nhất, sau công bố)
    K->>DB: ghi nhận ACK đúng một lần (command.dispatched hoặc command.acknowledged)
```

### 9.1 Thứ tự ghi trạng thái kết thúc (đồng bộ với P0-08)

Sơ đồ trên đã được sửa ngày 2026-12-09. Phiên bản trước vẽ việc lưu `SUCCEEDED` xảy ra trước khi công bố, không đúng với mã. Hợp đồng đúng là [P0-08, phần điểm phát](../03_architecture/lld/P0-08_REALTIME_WEBSOCKET.md): **ghi bền trước tác động, ghi sau tác động là nỗ lực tốt nhất**.

| Bước | Ghi bền trước tác động? | Nếu ghi lỗi |
|---|---|---|
| Lưu `DISPATCHING` | **Có, bắt buộc** | Không gửi frame nào (đã kiểm thử) |
| Gửi frame tới HA đúng một lần | Không áp dụng | Không gửi lại |
| Công bố `DISPATCHED`, trạng thái kết thúc (projection và Event Hub) | Không cần cơ sở dữ liệu | Kết quả lệnh không đổi |
| Lưu `DISPATCHED` và trạng thái kết thúc | Không: nỗ lực tốt nhất | Giữ trong bộ nhớ, báo `STORAGE_DEGRADED`, thử lại sau |
| Ghi audit `command.dispatched` hoặc `command.<trạng thái cuối>` | Sau khi lưu | Theo cơ chế audit hiện hành |

**Rủi ro còn lại (R-12, xem [sổ rủi ro](../09_security_and_governance/AI_RISK_REGISTER.md)).** Nếu cơ sở dữ liệu lỗi hoặc tiến trình dừng sau khi công bố nhưng trước khi lưu xong, hàng `commands` trong PostgreSQL có thể vẫn ở `DISPATCHED`. Khi khởi động lại, lệnh dở dang được đánh dấu `INTERRUPTED` và **không bao giờ được gửi lại**. Hệ quả: client có thể đã thấy trạng thái kết thúc, còn lịch sử bền không ghi nhận đủ. Đây là hành vi thiết kế hiện tại, không phải lỗi, và đợt G2 không đổi thứ tự sự kiện.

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
Kiểm chứng trên từng commit (PR #16):

| Commit | Run CI | Kết quả | Ghi chú |
|---|---|---|---|
| `14e0e56` | `47752411354` | Thành công | Nền trước phiên: 1254 passed |
| `b43c982` (P1) | `47785889653` | Thành công | 1257 passed, 0 skipped |
| `de8d0ac` (P2–P3) | `47787725998` | Thất bại | Lỗi xác thực payload trong test cảnh báo socket |
| `1e03928` (P4) | `47788280835` | Thất bại | Cùng lỗi; đã sửa ở `62654cb` |
| `89b7768` (P3) | `47788417688` | Thất bại | Cùng lỗi; đã sửa ở `62654cb` |
| `62654cb` (sửa) | `47788577313` | Thành công | 1273 passed, 0 skipped; Evaluation 7/7 |
| `4ed03b3` | `47789838084` | Thành công | 1273 passed; Evaluation 7/7 |
| `ea17e9b` (đa gateway) | `47794138025` | Thất bại | Fixture của cách ly nhà: chuyển đổi mọi gateway sang HA trước khi thêm nhà mô phỏng, khiến hai gateway cùng tham chiếu `SMARTHOME_HA_TOKEN`; ứng dụng đúng khi từ chối khởi động. Đã sửa thứ tự fixture |
| `0ccc374` (sửa fixture) | `47795008088` | **Thành công** | 1283 passed, 0 skipped; Evaluation 7/7; Mermaid 103/103 render; Docker smoke đạt |

Kiểm tra cục bộ trước CI cho bản sửa audit và đa gateway: `ruff check .` đạt; `ruff format --check .` đạt (245 file); pytest cục bộ 1101 passed, 182 skipped (các ca cần PostgreSQL chỉ chạy trong CI), 0 failed. Hai bộ `test_s2_realtime_hub.py`, `test_s2_stream_connection.py`, `test_s2_stream_uvicorn.py` chạy 3 lần: mỗi lần 76 passed.

Ghi chú: run `47795023247` (pull request, cùng commit `0ccc374`) đang chạy tại thời điểm ghi tài liệu; kết quả phải được kiểm tra trước khi merge.

## 12. Điều tra `test_slow_client_is_cut_with_1013` trên Windows
**Trạng thái: bằng chứng xác định đầy đủ; nguyên nhân gốc trên Windows chưa xác định; chuyển sang S2-11.**

Yêu cầu của brief là các hành vi sau có kiểm thử xác định (không phụ thuộc thời gian thực):

| Hành vi | Kiểm thử | Kết quả |
|---|---|---|
| Tràn hàng đợi chỉ đóng người đăng ký chậm | `test_count_overflow_closes_only_the_slow_subscriber` | Đạt |
| Tràn theo byte xảy ra trước tràn theo số lượng | `test_byte_overflow_happens_before_count_overflow` | Đạt |
| Khung đang gửi vẫn được tính cho tới khi giao xong | `test_in_flight_frame_stays_accounted_until_delivery_completes` | Đạt |
| Vô hiệu hóa snapshot trước khi gửi, không gửi gì | `test_snapshot_invalidated_before_transmission_is_never_sent` | Đạt |
| Thu quyền khi đang gửi: hủy và không gửi thêm | `test_revocation_during_an_in_flight_send_cancels_it_and_sends_nothing_more` | Đạt |
| Tràn trong lúc gửi snapshot: hủy và đóng 1013 | `test_overflow_during_snapshot_send_cancels_it_and_closes_1013` | Đạt |
| Hết thời gian gửi: đóng 1013 và giải phóng sau khi người gửi đã dừng | `test_send_timeout_closes_1013_and_releases_after_the_sender_is_joined` | Đạt |
| Socket thật: client chậm bị cắt với 1013 | `test_slow_client_is_cut_with_1013` (`test_s2_stream_uvicorn.py`) | Đạt trong các lần chạy dưới đây |

Chạy lặp: `test_s2_realtime_hub.py` + `test_s2_stream_connection.py` + `test_s2_stream_uvicorn.py` chạy 3 lần cục bộ, mỗi lần **76 passed**.

Đã thử và không tái hiện được lỗi Windows từ báo cáo gốc trong phiên này. Khẳng định đã được sửa để in mã đóng và lý do thực tế, nên lần thất bại tiếp theo sẽ có đủ thông tin. Không tăng thời gian chờ, không bỏ qua test trên Windows, không đổi khẳng định.

**Chưa biết:** lỗi chỉ xuất hiện trong bộ đầy đủ dưới tải cao trên Windows, có thể do thời gian đóng socket hoặc timeout của client. Không có thông báo lỗi đầy đủ của lần thất bại đã ghi nhận. Điều tra này được chuyển sang S2-11 cùng với việc đo tải. Đây không phải lỗi an toàn hay lỗi đúng đắn đã biết: hành vi backpressure đã được kiểm chứng xác định ở trên.

## 13. Ca S2-08 còn thiếu: ánh xạ bằng chứng
| Ca yêu cầu | Bằng chứng | Trạng thái |
|---|---|---|
| Idempotency đồng thời, tối đa một lần truyền (HA) | `test_concurrent_same_key_requests_create_one_command_and_one_transmission` | Hoàn tất (Level A) |
| Cùng khóa, payload khác (HA) | `test_same_key_with_a_different_payload_is_refused_and_never_transmitted_again` | Hoàn tất (Level A) |
| Lỗi ghi trước điểm truyền (HA) | `test_database_failure_before_transmission_sends_no_service_call` | Hoàn tất (Level A) |
| Lỗi ghi sau khả năng đã gửi (HA) | `test_database_failure_after_possible_transmission_is_not_a_second_send_or_a_false_failure` | Hoàn tất (Level A) |
| Hủy trước và sau điểm truyền (HA) | `test_caller_cancelled_after_transmission_never_resends_and_settles_by_its_deadline`; trước điểm truyền ở `test_s2_09_settlement_lifecycle.py` | Hoàn tất (Level A) |
| Nhiều gateway HA và định danh | `test_each_command_is_routed_once_to_its_own_gateway_and_home`, `test_foreign_gateway_report_with_a_matching_context_never_verifies_a_command` | Hoàn tất (Level A) |
| Gateway A ngắt không làm mất gateway B | `test_disconnecting_gateway_a_leaves_gateway_b_serving_commands` | Hoàn tất (Level A) |
| Lệnh đang chờ của gateway A không được gửi lại sau khi kết nối lại | `test_pending_command_is_not_resent_after_gateway_a_reconnects` | Hoàn tất (Level A) |
| Cách ly nhà qua WebSocket xác thực (HA và mô phỏng) | `test_ha_home_and_simulated_home_streams_never_cross` | Hoàn tất (Level A); giới hạn: không có cảnh báo trong luồng này |
| Thu quyền người phê duyệt | Kiểm tra ở tầng điều khiển (PostgreSQL, CI) | Hoàn tất ở tầng điều khiển; không có ca HA riêng |
| Báo cáo và ACK trễ từ epoch đã vô hiệu | Báo cáo đã xếp hàng không đến sink (`test_s2_09_ha_recovery.py`). ACK không thể đến qua socket đã đóng | Giới hạn của transport: ACK từ socket đã đóng không thể đến; phần còn lại đã kiểm chứng |

Lưu ý: các ca trên dùng MockHA cục bộ và token kiểm thử. Simulator không được tính là bằng chứng HA.

## 14. Giới hạn còn lại
Giới hạn không chặn S2-09 (ghi nhận để tiếp tục ở các mức sau):

1. **Không có trình duyệt thật.** Bằng chứng là client WebSocket mạng; đây là phạm vi Backend theo brief.
2. **Không có trigger nạp lại trên Windows.** Vận hành trên Windows dùng công cụ phát triển; cơ chế sản xuất chưa được chọn.
3. **Lịch sử revision chỉ tồn tại trong tiến trình.** Khởi động lại xóa lịch sử; không có bảo vệ rollback bền vững.
4. **Slow-client trên Windows chưa có nguyên nhân gốc.** Đã có bằng chứng xác định đầy đủ (mục 12); điều tra tải chuyển sang S2-11.
5. **Phân loại lỗi dịch vụ HA là giả định có điều kiện.** Chỉ `invalid_format` và `not_found` là từ chối xác định; các lỗi khác sau điểm truyền là kết quả không chắc chắn. Cần Mức B xác nhận.
6. **Mất trạng thái kết thúc khi lỗi cơ sở dữ liệu hoặc tiến trình (R-12).** Trạng thái kết thúc được công bố trước và lưu sau theo P0-08 (mục 9.1). Nếu lỗi xảy ra giữa hai bước, lịch sử bền có thể thiếu kết quả cuối; lệnh không được gửi lại. Chưa có kiểm thử trên PostgreSQL thật cho tình huống này trong bộ S2-09.
6. **Một tham chiếu token HA trong sản phẩm.** Ca đa gateway dùng token kiểm thử được tiêm riêng; sản phẩm không đổi quy tắc secret. Hỗ trợ nhiều tham chiếu token là việc riêng.
7. **Cảnh báo an toàn chưa được kiểm thử qua socket giữa hai nhà.** Các ca cảnh báo chạy trên một nhà.
8. **Mức B, Mức C, M-07-1, M-08, M-09** chưa thực hiện; không có kết luận về HA thật, thiết bị thật hay hiệu năng.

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
