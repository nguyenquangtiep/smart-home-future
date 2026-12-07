# S2-08 — Gửi lệnh Home Assistant và xác minh bằng bằng chứng, cùng sửa F21–F24

> **Tóm tắt — 2026-12-07.** S2-08 nối gateway Home Assistant (HA) vào đường lệnh duy nhất của hệ thống, `ControlService`, để một lệnh có thể được gửi tới đúng một entity HA đã cấu hình. Gửi được chấp nhận **không** đồng nghĩa với thiết bị đã đổi trạng thái: chỉ một báo cáo trạng thái có bằng chứng, đến sau thời điểm gửi và mang đúng context id của HA mới xác minh được lệnh.
>
> - **Gửi lệnh.** `HomeAssistantGateway.send()` chỉ phát một trong **11** tổ hợp service đã duyệt (`ALLOWED_SERVICES` trong `gateway/ha/mapping.py`), không có `service_data` tùy ý, không wildcard, group, area, script, toggle; không tự gửi lại.
> - **Phê duyệt theo capability.** `ControlService._admission` và `HaMappingSink.admission_block` quyết định từng capability một. Sẵn sàng của gateway không đủ để cho phép lệnh.
> - **Bằng chứng.** Báo cáo chỉ được tính khi có ingress stamp (epoch, seq, thời điểm monotonic) mới hơn mốc gửi, nằm trong deadline tuyệt đối, và có context khớp.
> - **F21–F24 đã tái hiện bằng test tất định và đã sửa** (xem §11). Commit code: `e24320d`.
> - **Chưa có:** bằng chứng Level B (HA thật), Level C (pilot), M-07-1, M-08-1/2/3, M-09 vẫn chờ. P0 vẫn **7/18**. Mọi bằng chứng S2-08 là **Level A**: fixture tổng hợp và server HA giả trên loopback.
> - **CI PR #14 ([run 47739469195](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47739469195)):** 1209 passed, 0 failed, PostgreSQL bắt buộc; eval 7/7; ruff đạt; Mermaid 97/97 render; Docker smoke đạt (xem §14).

## Mục lục

1. [Vì sao ACK khác với xác minh](#1-vì-sao-ack-khác-với-xác-minh)
2. [Luồng từ REST đến HA](#2-luồng-từ-rest-đến-ha)
3. [Phê duyệt theo capability](#3-phê-duyệt-theo-capability)
4. [Ghi bền trước khi có tác dụng phụ và ranh giới gửi](#4-ghi-bền-trước-khi-có-tác-dụng-phụ-và-ranh-giới-gửi)
5. [Metadata nhận báo cáo và thứ tự](#5-metadata-nhận-báo-cáo-và-thứ-tự)
6. [Đối chiếu context và adoption khi báo cáo đến trước ACK](#6-đối-chiếu-context-và-adoption-khi-báo-cáo-đến-trước-ack)
7. [Deadline tuyệt đối](#7-deadline-tuyệt-đối)
8. [Từ chối chắc chắn và kết quả chưa rõ](#8-từ-chối-chắc-chắn-và-kết-quả-chưa-rõ)
9. [Idempotency và quy tắc không gửi lại](#9-idempotency-và-quy-tắc-không-gửi-lại)
10. [Hồ sơ an toàn và giới hạn Level](#10-hồ-sơ-an-toàn-và-giới-hạn-level)
11. [F21–F24: tái hiện, sửa và bằng chứng](#11-f21f24-tái-hiện-sửa-và-bằng-chứng)
12. [Realtime và audit](#12-realtime-và-audit)
13. [Ví dụ đầu vào và đầu ra](#13-ví-dụ-đầu-vào-và-đầu-ra)
14. [Kiểm thử và kết quả](#14-kiểm-thử-và-kết-quả)
15. [File, lớp và hàm chính](#15-file-lớp-và-hàm-chính)
16. [Giới hạn trước Level B/C](#16-giới-hạn-trước-level-bc)
17. [Câu hỏi tự kiểm tra và bài tập](#17-câu-hỏi-tự-kiểm-tra-và-bài-tập)
18. [Bàn giao cho S2-09](#18-bàn-giao-cho-s2-09)

## 1. Vì sao ACK khác với xác minh

**ACK** (acknowledgement, xác nhận) là thông điệp `result` mà HA trả lời sau khi nhận `call_service`. Nó chỉ nói rằng HA đã *chấp nhận yêu cầu gọi service*. Nó không nói bóng đèn đã sáng, khóa đã đóng hay động cơ đã chạy.

**Xác minh** (verification) là bằng chứng từ thiết bị: một báo cáo trạng thái (`StateReport`) mang giá trị đã yêu cầu, đến sau thời điểm gửi, và (với HA) mang đúng context id mà HA gắn vào lệnh.

| Thông điệp | Nói được gì | Không nói được gì | Trạng thái lệnh |
|---|---|---|---|
| ACK thành công | HA đã nhận yêu cầu gọi service | Thiết bị đã đổi | `DISPATCHED` |
| Báo cáo khớp, có context khớp | Thiết bị đã đạt giá trị, có quan hệ nhân quả với lệnh | Không có | `SUCCEEDED` |
| Báo cáo khớp, không context | Trạng thái đã đạt giá trị, nhưng có thể do nguyên nhân khác | Không chứng minh lệnh này gây ra | Không `SUCCEEDED` (chỉ cập nhật quan sát) |
| ACK lỗi dịch vụ | HA từ chối rõ ràng | Thiết bị chưa bị tác động | `FAILED` (`GATEWAY_ERROR`) |

Ví dụ trong môi trường tổng hợp: người dùng gửi `turn_off` cho `light.living`. HA trả ACK với `context.id = "ctx-dispatch-1"`. Đèn chỉ được coi là đã tắt khi một `state_changed` của `light.living` mang `state = "off"` và `context.id = "ctx-dispatch-1"` đến sau mốc gửi.

## 2. Luồng từ REST đến HA

Đường lệnh duy nhất vẫn là `ControlService`. REST chỉ là lớp vào; gateway không bao giờ được gọi trực tiếp từ agent hoặc route.

```mermaid
sequenceDiagram
    autonumber
    participant U as Người dùng (REST)
    participant C as ControlService
    participant S as HaMappingSink
    participant DB as Kho lệnh (bền)
    participant G as HomeAssistantGateway
    participant HA as Home Assistant (giả lập)

    U->>C: POST /commands (light.living, on_off=false)
    C->>C: policy, RBAC, idempotency key
    C->>S: admission_block(device, ON_OFF)
    S-->>C: None (đã tin cậy, có hồ sơ đã duyệt)
    C->>DB: lưu DISPATCHING (trước mọi tác dụng phụ)
    C->>S: admission lần 2 (sau khi lưu bền)
    C->>G: send(device, ON_OFF, false, correlation)
    G->>G: admission lần 3, chọn descriptor (turn_off)
    G->>G: mark_dispatched(ingress_seq) TRƯỚC khi ghi frame
    G->>HA: call_service light.turn_off, target entity_id
    HA-->>G: result success, context.id = ctx-dispatch-1
    G-->>C: ACK (chưa phải thành công)
    C->>DB: DISPATCHED
    C-->>U: 202 (trạng thái dispatched)
```

Điểm quan trọng: `mark_dispatched` được gọi ngay trước khi frame được ghi lên socket, sau mọi bước chờ kết nối và khóa gửi. Nếu lưu bền `DISPATCHING` thất bại, không có frame nào được ghi (xem `test_persistence_failure_before_transmission_sends_nothing`).

## 3. Phê duyệt theo capability

Gateway sẵn sàng (`READY`) không cho phép lệnh. Mỗi lệnh phải qua một quyết định cho đúng một capability của đúng một thiết bị. Các điều kiện, theo thứ tự kiểm tra trong `HaMappingSink.admission_block`:

1. thiết bị thuộc đúng home, gateway và entity đã cấu hình (`DEVICE_NOT_CONFIGURED`);
2. entity đã đồng bộ (`ENTITY_NOT_SYNCHRONIZED`) và đang online (`ENTITY_NOT_ONLINE`);
3. không có xung đột revision (`STATE_CONFLICTED`) — kiểm tra trước điều kiện online vì xung đột cũng làm entity không online;
4. không ở trạng thái giả định `assumed_state` (`ASSUMED_STATE`);
5. capability ghi được và có hồ sơ đã duyệt cho đúng capability đó (`CAPABILITY_UNQUALIFIED`, `PROFILE_NOT_APPROVED`);
6. có descriptor dịch vụ hợp lệ trong allowlist (`NO_SERVICE_MAPPING`);
7. không có `write_blocks` từ bước ánh xạ (ví dụ khóa yêu cầu PIN, mã `CODE_REQUIRED`).

Ví dụ: một đèn có `on_off` đã duyệt không tự động được phép `brightness` nếu hồ sơ chỉ liệt kê `on_off`. Test `test_profile_for_one_capability_does_not_qualify_another` kiểm tra điều này.

Các lớp kiểm tra khác nằm trong `ControlService`: quyền người gửi, người phê duyệt, hạn xác nhận, idempotency và chính sách an toàn. S2-08 không nới lỏng chúng; các ca F4 và F11 vẫn chạy trong suite hồi quy.

## 4. Ghi bền trước khi có tác dụng phụ và ranh giới gửi

Có hai mốc khác nhau:

| Mốc | Ý nghĩa | Mở xác minh? |
|---|---|---|
| Đặt chỗ (reservation) / `DISPATCHING` được lưu bền | Hệ thống cam kết sẽ thử gửi | Không |
| Ranh giới gửi (`mark_dispatched`) | Frame đã được đưa vào socket | Có |

Quy tắc R1 trong thiết kế: đặt chỗ không cho phép xác minh; `DISPATCHING` phải được lưu trước mọi tác dụng phụ; lưu lỗi nghĩa là không gửi. `mark_dispatched` được đặt trong đúng coroutine gửi, không ở đầu phương thức `send`, vì nếu đặt sớm, thời gian chờ kết nối sẽ bị tính là thời gian có thể đã gửi.

Tại ranh giới, hệ thống ghi lại: thời điểm monotonic gửi, epoch hiện tại, mốc ingress (`ingress_baseline`), generation của capability và revision hồ sơ đã duyệt. Hồi quy đã sửa: revision hồ sơ trước đây lấy từ báo cáo cuối cùng, nên một thiết bị chưa từng có giá trị tin cậy không bao giờ xác minh được. Nay revision được lấy từ registry tại ranh giới.

## 5. Metadata nhận báo cáo và thứ tự

Mỗi frame HA được gắn `IngressStamp(epoch, seq, mono)` ngay khi socket nhận, trước mọi xử lý. Trong `StateReport`, trường `ingress` mang stamp này sang `ControlService`.

Quy tắc:

- thời điểm nhận dùng `mono` của socket, không dùng thời điểm bộ ánh xạ xử lý;
- `seq` chỉ có nghĩa trong một epoch;
- thời điểm cập nhật của entity (`last_updated`) là một thông tin riêng, không thay cho thời điểm nhận;
- báo cáo xác minh bắt buộc có `ingress` cùng epoch và `seq > ingress_baseline`, và thời điểm nhận nằm trong `[started, deadline)`.

Lý do: một báo cáo nhận trước ranh giới gửi nhưng được xử lý sau ACK vẫn không được coi là bằng chứng của lệnh. Ca `test_f22_pre_dispatch_ingress_processed_after_ack_never_verifies` kiểm tra đúng tình huống này.

## 6. Đối chiếu context và adoption khi báo cáo đến trước ACK

Context id của HA chỉ đến từ kết quả ACK (`result.context.id`). Hệ thống không tự tạo context, không dùng ID nội bộ hay subscription id làm context HA, và không mở rộng khớp theo quan hệ cha/con.

Hai thứ tự có thể xảy ra:

- **ACK trước báo cáo**: ACK ghi context vào lệnh; báo cáo sau đó khớp context và xác minh.
- **Báo cáo trước ACK**: báo cáo đúng giá trị, đúng sau mốc gửi, nhưng chưa có context. Hệ thống giữ *ứng viên hợp lệ hiện tại* (tối đa một). Khi ACK đến với context khớp, ứng viên được adopt bằng cùng vị từ kiểm tra như khi báo cáo đến bình thường.

```mermaid
sequenceDiagram
    autonumber
    participant C as ControlService
    participant G as HomeAssistantGateway
    participant HA as Home Assistant (giả lập)

    C->>G: send(...)
    G->>G: mark_dispatched(ingress_seq=4)
    G->>HA: call_service
    HA-->>G: state_changed (off, ctx-early), ingress seq=5
    G->>C: StateReport (off, ingress seq=5, correlation: chưa có)
    C->>C: giữ ứng viên hợp lệ, chưa SUCCEEDED
    HA-->>G: result success, context ctx-early
    G-->>C: ACK với correlation ctx-early
    C->>C: adopt ứng viên bằng cùng vị từ
    C->>C: SUCCEEDED (CORRELATED)
```

Nếu ACK không bao giờ đến, ứng viên không được dùng và lệnh kết thúc `TIMED_OUT`. Xem §8.

## 7. Deadline tuyệt đối

Hai thời hạn được tách bạch:

- **Deadline gửi** (`service_s`, `dispatch_timeout_s`): giới hạn thời gian chờ ACK. Một ACK đến muộn không gia hạn deadline.
- **Deadline xác minh** (`verify_timeout_s`): mốc tuyệt đối tính từ lúc mở ranh giới gửi. Báo cáo nhận hoặc xử lý sau mốc này bị từ chối, kể cả khi tác vụ timeout chưa chạy.

Với gửi lệnh, lớp `HomeAssistantGateway.send` đặt `deadline = monotonic + service_s` trước khi gọi `call_service`, và từ chối nếu không còn thời gian hoặc registry đầy (`HA_NOT_READY`).

## 8. Từ chối chắc chắn và kết quả chưa rõ

Phân loại:

| Tình huống | Loại | Mã an toàn | Trạng thái |
|---|---|---|---|
| Admission thất bại trước khi gửi | Từ chối trước truyền | `NOT_MAPPED`, `PROFILE_NOT_APPROVED`, v.v. | `REJECTED` |
| Lưu bền `DISPATCHING` lỗi | Từ chối trước truyền | Lỗi lưu trữ | Không gửi |
| HA trả `success=false` | Từ chối dịch vụ | `GATEWAY_ERROR` (`HA_SERVICE_REJECTED`) | `FAILED` |
| Socket đứt sau khi frame đã ghi | Không chắc chắn | `GATEWAY_OUTCOME_UNKNOWN` | `TIMED_OUT` (chờ bằng chứng trong giới hạn) |
| Hết thời gian chờ ACK | Không chắc chắn | `GATEWAY_ACK_TIMEOUT` | Chờ bằng chứng, rồi `TIMED_OUT` |

Quy tắc: timeout, đứt socket hoặc lỗi mơ hồ **sau khi có thể đã gửi** không bị coi là chứng minh thiết bị không đổi. Chúng dùng `GatewayOutcomeUnknown` (lớp con của `TimeoutError`). Chỉ từ chối rõ ràng của HA mới là `FAILED`.

Thông báo lỗi ra ngoài chỉ dùng mã cố định. Văn bản lỗi thô của HA không bao giờ đi ra API hay realtime (ca `test_service_rejection_is_a_definite_failure_with_a_fixed_code` kiểm tra chuỗi nhạy cảm không xuất hiện trong sự kiện).

## 9. Idempotency và quy tắc không gửi lại

- Mỗi lệnh có đúng một lần gửi. Ca `test_command_is_sent_once_acknowledged_and_verified_by_matching_context` đếm số frame `call_service` và kiểm tra bằng 1.
- Mất ACK, đứt socket, hay hết thời gian đều không kích hoạt gửi lại. Ca `test_missing_acknowledgement_times_out_unverified_and_is_never_resent` kiểm tra sau khi vượt deadline vẫn chỉ có một frame.
- Khi người gọi bị hủy sau khi frame đã đi, gửi được bảo vệ (`shield`) và xử lý nền (`_settle_late`). ACK đến muộn được adopt; nếu HA từ chối rõ ràng muộn, lệnh kết thúc `FAILED`. Không có gửi lại. Ca `test_caller_cancelled_after_transmission_still_settles_without_resend` kiểm tra điều này.
- Lệnh đã ở trạng thái cuối không được hồi sinh. Lệnh `INTERRUPTED` sau khởi động lại vẫn là lịch sử, không tự thành `SUCCEEDED`.

## 10. Hồ sơ an toàn và giới hạn Level

Hồ sơ tin cậy (reliability profile) là dữ liệu có phiên bản, mô tả một tổ hợp fingerprint, phiên bản HA, phiên bản mapping, và các capability được phép. Trong S2-08:

- hồ sơ *test* chỉ nạp trong môi trường test, không bao giờ là hồ sơ pilot;
- hồ sơ phải ở trạng thái `APPROVED` và khớp fingerprint hiện tại; nếu không, `PROFILE_NOT_APPROVED`;
- lock phải có xác nhận chủ sở hữu theo chính sách; khóa yêu cầu PIN bị chặn vĩnh viễn (`CODE_REQUIRED`) vì hệ thống không gửi mã;
- không có hồ sơ pilot, không có xác nhận chủ sở hữu thật và không có danh tính thiết bị đã kiểm chứng trong repository. Vì vậy **không có lệnh vật lý nào được bật**.

| Level | Nội dung | Trạng thái |
|---|---|---|
| A | Fixture tổng hợp, server HA giả trên loopback | Đã có cho S2-08 (test local) |
| B | HA thật trong phòng lab, thiết bị thử được phê duyệt | Chờ (cần môi trường được ủy quyền) |
| C | Thiết bị pilot có hồ sơ và xác nhận thật | Chờ (cần xác minh danh tính và an toàn) |

Test mock không phải bằng chứng vật lý. Mọi test mặc định chạy với simulator hoặc server giả; không có test nào kết nối thiết bị thật.

## 11. F21–F24: tái hiện, sửa và bằng chứng

Mỗi finding được tái hiện bằng test tất định trước khi sửa, theo nguyên tắc từ AGENTS.md. Các file test: `tests/unit/test_s2_08_trust_downgrade.py` (F21), `tests/unit/test_s2_08_evidence.py` (F22), `tests/unit/test_s2_08_conflicts.py` (F23), `tests/unit/test_s2_08_admission.py` (F24).

### F21 — Giá trị không đổi nhưng độ tin cậy đổi (HIGH)

**Hiện tượng gốc.** `HaMappingSink._report_values()` bỏ qua giá trị không đổi trước khi kiểm tra `assumed_state` và hồ sơ. Một entity có giá trị giữ nguyên nhưng chuyển sang `assumed_state=true` vẫn được hiển thị là tin cậy.

**Sửa.** Mỗi revision được đánh giá lại độ tin cậy độc lập với việc giá trị có đổi hay không (`_trust(device, kind, mapping, observed)`). Khi mất tin cậy, báo cáo giảm cấp không mang giá trị, không mang kết nối, không mang correlation. Thời điểm quan sát không được làm mới chỉ vì metadata tin cậy đổi. Tin cậy chỉ được khôi phục khi có bằng chứng mới đạt chuẩn. Ca `assumed_state` chuyển `false→true` với giá trị không đổi, ca `assumed→reported` không khôi phục tin cậy, ca hồ sơ bị gỡ đều được bao phủ.

**Thế hệ theo capability.** `_bump_capability` tăng thế hệ của capability khi tin cậy mất; ứng viên đang chờ mang thế hệ cũ bị hủy, nên không tái sử dụng bằng chứng qua ranh giới vô hiệu hóa.

### F22 — Metadata nhận đầu cuối (HIGH)

**Hiện tượng gốc.** `Receipt` đã có seq, thời gian wall-clock và monotonic, nhưng `StateReport` và đường `ControlService` không giữ đủ. Xác minh dùng thời điểm xử lý làm thời điểm nhận.

**Sửa.** `IngressStamp(epoch, seq, mono)` được gắn ngay khi nhận và đi xuyên qua `HaEntityState`, `StateReport.ingress`, `Candidate` tới xác minh. `_receipt_of(report)` dùng `ingress.mono`; không có ingress thì báo cáo `REPORTED` không thể xác minh. Mốc gửi lấy `ingress_baseline` tại ranh giới. Ca `test_f22_pre_dispatch_ingress_processed_after_ack_never_verifies`: báo cáo nhận lúc 9.9 (trước gửi), xử lý lúc 10.05 (sau ACK), không bao giờ `SUCCEEDED`. Ca đối chứng: báo cáo sau mốc gửi vẫn xác minh được.

*Phát hiện khi viết test:* lần đầu, bản sửa đúng nhưng test xử lý báo cáo tại 11.0, ngoài cửa sổ 0.1 s, nên bị loại bởi deadline và không cô lập được guard thứ tự. Đã đổi mốc xử lý về 10.05 để kiểm tra đúng guard. Khi đưa lại đường thời gian xử lý làm receipt và bỏ guard seq, test thất bại, nên test có tác dụng.

### F23 — Xung đột và vô hiệu hóa epoch (HIGH)

**Hiện tượng gốc.** Hai revision cùng thời điểm nhưng khác giá trị trong bộ đệm snapshot có thể tạo mapping tin cậy và ghi được. Xung đột trực tiếp để lại descriptor ghi cũ dùng được. Gateway offline cập nhật kết nối nhưng chưa vô hiệu hóa ứng viên và thế hệ liên quan.

**Sửa.** `_conflict_mapping` đặt entity vào trạng thái `REVISION_CONFLICT`, xóa descriptor và write_blocks, kết nối `UNKNOWN`. Áp dụng cho cả snapshot và live. Entity xung đột đóng cửa (fail closed) cho đến khi có revision mới hơn. Khi gateway chuyển sang offline, `gateway_status_changed` gọi `_invalidate` cho từng thiết bị. Thứ tự dọn epoch: chuyển trạng thái lifecycle trước, dọn sau; `_emit` bỏ báo cáo khi phiên đã lỗi. Ca `test_f23_gateway_loss_invalidates_candidates_and_generations_at_once` và `test_f23_reports_of_the_failed_epoch_cannot_restore_connectivity_or_trust`.

**Ngoài phạm vi (S2-09).** Kết nối lại toàn diện, khởi động lại và reload hồ sơ thuộc S2-09.

### F24 — Điều kiện gửi và an toàn correlation (HIGH)

**Hiện tượng gốc.** Sẵn sàng gateway có thể đủ để cho phép lệnh; vị từ xác minh chung cho phép `STATE_MATCH` khi không có correlation.

**Sửa.**
- `ControlService._admission` (capability, read-only) và `gateway.admission_block` (sink) được gọi trước đặt chỗ, sau ghi bền, và tại ranh giới gửi.
- `requires_correlation = True` trên HA: báo cáo khớp giá trị mà không có context khớp không xác minh được. Simulator giữ nguyên ngữ nghĩa cũ.
- Command id nội bộ không được dùng làm context HA. Ca `test_matching_value_without_correlation_is_never_success_on_home_assistant` (giá trị khớp, không correlation) và `test_foreign_context_with_the_right_value_does_not_verify_the_command` (context lạ) trong `test_s2_08_evidence.py`. Ca đầu đã được kiểm chứng bằng mutation: tắt `requires_correlation` làm test thất bại.
- Khi HA gửi context lạ, báo cáo không bị sửa để khớp.

**Tài liệu cần cập nhật.** Mô tả trong `control/execution.py` và `gateway/ha/gateway.py` đã được sửa để nêu rõ quy tắc nghiêm hơn của HA. Các đặc tả khác vẫn cần rà soát khi có bằng chứng Level B.

## 12. Realtime và audit

- Sự kiện `command.dispatched` có trường `acknowledged` (đã có ACK) và `correlation` (có context). Hai thông tin này không đồng nghĩa với thành công.
- `CommandSummary` không có trường correlation, nên context HA không đi ra API công khai.
- Lỗi ra ngoài chỉ dùng mã cố định; token, văn bản lỗi thô và metadata riêng không được đưa vào sự kiện. Kiểm tra: `test_service_rejection_is_a_definite_failure_with_a_fixed_code` và các test sự kiện trong `test_s2_08_ha_dispatch.py`.
- Kiểm thử browser WebSocket chưa được thực hiện trong S2-08; xem §16.

## 13. Ví dụ đầu vào và đầu ra

**Ví dụ A — gửi và xác minh thành công (dữ liệu tổng hợp).**

Đầu vào: `POST` lệnh `on_off = false` cho `dev-light` (entity `light.living`).

Frame gửi tới HA:

```json
{"type": "call_service", "domain": "light", "service": "turn_off",
 "target": {"entity_id": "light.living"}, "service_data": {}}
```

ACK từ HA: `{"success": true, "result": {"context": {"id": "ctx-dispatch-1"}}}`

Báo cáo sau đó: `state = "off"`, `context.id = "ctx-dispatch-1"`, ingress `seq = 5 > 3`.

Đầu ra: `status = SUCCEEDED`, `verification = CORRELATED`, `correlation_id = ctx-dispatch-1`. Số frame `call_service` = 1.

**Ví dụ B — ACK không có báo cáo (dữ liệu tổng hợp).** Cùng đầu vào, HA ACK nhưng không có báo cáo trong `verify_timeout_s`. Đầu ra: `status = TIMED_OUT`, lý do `NOT_VERIFIED`, số frame = 1, không gửi lại.

**Ví dụ C — từ chối cấu hình.** Hồ sơ rỗng (`ProfileRegistry.empty`) cho `on_off`. Đầu ra: `status = REJECTED`, lý do `PROFILE_NOT_APPROVED`, số frame = 0.

**Ví dụ D — dịch vụ bị từ chối.** HA trả `success=false` với văn bản `raw HA detail`. Đầu ra: `status = FAILED`, lý do `GATEWAY_ERROR`. Văn bản thô không xuất hiện trong bất kỳ sự kiện nào.

## 14. Kiểm thử và kết quả

**CI của PR #14 ([run 47739469195](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47739469195), 2026-12-07):**

- `pytest` với `SMARTHOME_REQUIRE_POSTGRES=1` trên PostgreSQL 16: **1209 passed, 1 warning, 0 failed, 0 skipped**.
- `ruff check` và `ruff format --check`: đạt.
- `run_eval.py`: 7/7.
- Kiểm tra tài liệu và Mermaid: **97/97 khối render thành SVG**; link và neo đạt.
- Docker smoke: đạt.

**Kiểm tra cục bộ trước khi đẩy (Windows, Python 3.12):**

- Suite đầy đủ: 1035 passed, 173 skipped (không có PostgreSQL cục bộ), 1 failed. Lỗi `test_slow_client_is_cut_with_1013` cũng thất bại trên `main` không đổi trên máy này (3/3 lần, đã kiểm bằng worktree của `main`), nhưng **đạt trên CI**; đây là lỗi phụ thuộc môi trường cục bộ, không do S2-08.
- `tests/unit/test_docs.py`: 175 passed.
- Mutation: tắt yêu cầu correlation của HA (`_requires_correlation` trả `False`) làm `test_matching_value_without_correlation_is_never_success_on_home_assistant` thất bại; mã nguồn được khôi phục sau đó.

**Chưa có kiểm thử cho:**

- Đường REST → `ControlService` → PostgreSQL → HA giả cho lệnh HA: bộ PostgreSQL trong CI chạy các test hiện có, chưa có ca riêng cho lệnh HA.
- Kiểm thử browser WebSocket thật với lệnh HA.

**Test mới trong S2-08 (tổng 64):**

| File | Phạm vi | Số ca |
|---|---|---|
| `tests/unit/test_s2_08_trust_downgrade.py` | F21 | 6 |
| `tests/unit/test_s2_08_evidence.py` | F22, adoption, hủy, deadline, correlation | 10 |
| `tests/unit/test_s2_08_conflicts.py` | F23 | 5 |
| `tests/unit/test_s2_08_admission.py` | F24, phê duyệt, ghi bền | 18 |
| `tests/unit/test_s2_08_payloads.py` | Payload đúng từng mapping, allowlist 11 tổ hợp, đổi đơn vị | 16 |
| `tests/integration/test_s2_08_ha_dispatch.py` | Vòng đời với server HA giả | 9 |

## 15. File, lớp và hàm chính

| Thành phần | File | Vai trò |
|---|---|---|
| Ingress stamp | `src/smarthome/gateway/base.py` (`IngressStamp`, `StateReport.ingress`) | Metadata nhận |
| Ranh giới gửi | `src/smarthome/gateway/dispatch.py` (`mark_dispatched`) | Mở xác minh đúng chỗ |
| Session HA | `src/smarthome/gateway/ha/client.py` (`HaSession.ingress_seq`) | Seq theo epoch |
| Trạng thái lệnh | `src/smarthome/domain/state.py` (`PendingCommand.capability_generation`, `ingress_baseline`) | Mốc gửi |
| Sink ánh xạ | `src/smarthome/gateway/ha/sink.py` (`_trust`, `_report_values`, `_conflict_mapping`, `admission_block`) | F21, F23, F24 |
| Gateway HA | `src/smarthome/gateway/ha/gateway.py` (`send`, `admission_block`, `_command_gate`, `_emit`) | Gửi và phê duyệt |
| Điều phối lệnh | `src/smarthome/control/execution.py` (`_dispatch`, `_enter_dispatched`, `_settle_late`, `_verification`, `_admission`, `_bump_capability`) | Đường lệnh duy nhất |

Chuỗi ví dụ trong `execution.py`: `_dispatch` → `_admission` → đặt chỗ → `_save` → `_admission` lần 2 → `gateway.send` → `ACK` → `_enter_dispatched` → `_await_verification` → `_verification`.

## 16. Giới hạn trước Level B/C

- Chưa có HA thật. Các mapping và allowlist chỉ được chứng minh với server giả trên loopback và fixture tổng hợp.
- Chưa có kiểm thử browser WebSocket thật; realtime mới được kiểm tra ở mức payload và sự kiện.
- Chưa có kiểm thử đường REST → PostgreSQL → HA riêng cho lệnh HA.
- Chưa kiểm tra kết nối lại toàn diện, khởi động lại và reload hồ sơ (S2-09).
- Chưa có hồ sơ pilot và xác nhận chủ sở hữu thật. Không có lệnh vật lý nào được bật.
- Test `test_slow_client_is_cut_with_1013` thất bại trên máy Windows cục bộ nhưng đạt trên CI; chưa điều tra nguyên nhân môi trường.
- Commit code gộp F21–F24 và dispatch vào một commit (`e24320d`) vì `sink.py`, `execution.py` và `gateway.py` đan xen các thay đổi; không tách được an toàn bằng cách chỉnh sửa từng hunk. Lịch sử vẫn có các mô tả F21–F24 trong thông điệp commit.

## 17. Câu hỏi tự kiểm tra và bài tập

1. Vì sao một ACK thành công không đủ để đánh dấu `SUCCEEDED`? Hãy nêu ba điều kiện bắt buộc trong trường hợp HA.
2. Tại sao `mark_dispatched` phải nằm trong coroutine gửi thay vì đầu `send`? Hãy mô tả một trường hợp đặt sớm dẫn tới xác minh sai.
3. Một báo cáo nhận lúc 9.9 và xử lý lúc 10.05, sau ACK lúc 10. Vì sao nó không được xác minh lệnh gửi lúc 10?
4. Giải thích sự khác nhau giữa `REJECTED`, `FAILED`, `TIMED_OUT` và `GATEWAY_OUTCOME_UNKNOWN`.
5. Bài tập: thêm một capability `fan` với một service mới. Bạn phải thay đổi những file nào? Vì sao việc mở rộng `ALLOWED_SERVICES` phải đi kèm test payload?
6. Bài tập: viết một ca kiểm thử cho trường hợp `assumed_state` chuyển từ `true` sang `false` với giá trị không đổi. Tin cậy có được khôi phục không? Hãy giải thích theo quy tắc F21.

## 18. Bàn giao cho S2-09

S2-09 nhận các việc sau:

- kết nối lại toàn diện, khởi động lại và reload hồ sơ theo thời gian chạy;
- bổ sung kiểm thử đường REST → PostgreSQL → HA riêng cho lệnh HA, và chạy trên HA Level B;
- kiểm thử browser WebSocket thật;
- điều tra vì sao `test_slow_client_is_cut_with_1013` thất bại trên máy Windows cục bộ nhưng đạt trên CI;
- rà soát các đặc tả khác còn mô tả fallback yếu hơn cho HA.

Trạng thái cần giữ: Level B và C chờ; M-07-1, M-08-1/2/3, M-09 chờ; P0 **7/18**.
