# Độ tin cậy đường lệnh mô phỏng

Ngày ghi nhận: 2026-12-08. Nhánh: `ui/redesign-v3`.

## Tóm tắt điều hành

Trong lần kiểm tra trước, 9 trên 60 lệnh bật/tắt đèn bị `timed_out` (hết hạn xác minh) dù simulator đã đổi trạng thái đúng. Nguyên nhân gốc: simulator gắn dấu thời gian `observed_at` cho báo cáo bằng đồng hồ treo tường, và trên máy Windows này độ phân giải của đồng hồ là **15,6 ms**. Hai báo cáo của cùng một thiết bị rơi vào cùng một tick nhận cùng `observed_at`. Bộ điều khiển (`ControlService.on_report`) coi báo cáo thứ hai là bản trùng, bỏ nó và đánh dấu thiết bị không đáng tin. Lệnh mất báo cáo xác minh và hết hạn thành `timed_out`.

Sửa ở nguồn: simulator bảo đảm `observed_at` của mỗi thiết bị **tăng nghiêm ngặt** (mỗi báo cáo sau luôn muộn hơn báo cáo trước ít nhất 1 µs). Không tăng thời gian chờ, không thử lại tự động, không nới lỏng xác minh, không coi lệnh chưa xác minh là thành công.

## Vòng đời lệnh và điểm lỗi

```mermaid
sequenceDiagram
    participant C as Client (REST)
    participant X as ControlService
    participant S as SimulatorGateway
    C->>X: POST /commands
    X->>X: policy, persist DISPATCHING
    X->>S: send(device, value, correlation)
    S-->>X: accepted (DISPATCHED, pending value)
    Note over S: sleep(latency), then _observed_now(device)
    S->>X: on_report(observed_at, value, correlation)
    alt observed_at tăng nghiêm ngặt (sau sửa)
        X->>X: apply, candidate, _verification
        X-->>C: SUCCEEDED (verified)
    else observed_at trùng báo cáo trước (lỗi cũ)
        X->>X: drop as duplicate, invalidate device
        Note over X: no candidate, nothing verifies
        X-->>C: TIMED_OUT at deadline
    end
```

## Nguyên nhân gốc (đã chứng minh)

| Bằng chứng | Kết quả |
|---|---|
| Đo `time.get_clock_info('time').resolution` | 0,0156 s |
| Trace một lệnh hết hạn: báo cáo `on_report` có `obs` bằng đúng `watermark` của báo cáo trước | Nhánh "duplicate" (`observed_at == previous`) chạy, gọi `_invalidate`, không có dòng `VERIFY` nào |
| Đếm cặp báo cáo cùng thiết bị có `observed_at` trùng hoặc lùi, mỗi lần 200 lệnh, độ trễ simulator 1 ms, bản **cũ** (8 lần, 1600 lệnh) | 5 lệnh `timed_out` tổng cộng, nằm trong 2 lần; trong mỗi lần, số cặp trùng bằng đúng số lệnh `timed_out` (4 và 1); 6 lần còn lại 0 và 0 |
| Bản **sửa**, cùng điều kiện (3 lần, 600 lệnh) | 0 cặp trùng, 0 lệnh `timed_out`, 0 thành công giả |

Điều kiện tái lập: hai lệnh liên tiếp của cùng một thiết bị có khoảng cách nhỏ hơn một tick đồng hồ (15,6 ms trên máy này). Với độ trễ simulator mặc định 0,01 s và polling, khoảng cách thường lớn hơn tick nên lỗi hiếm; với lệnh dồn dập thì xuất hiện. Môi trường Linux của Render có độ phân giải cao hơn, nên rủi ro thực tế ở đó thấp hơn, nhưng lỗi vẫn tồn tại về mặt thiết kế.

## Vì sao sửa ở simulator, không ở bộ điều khiển

`on_report` coi báo cáo cùng `observed_at` là bản trùng. Quy tắc đó đúng khi hai báo cáo là cùng một sự kiện. Bộ điều khiển không thể phân biệt thứ tự của hai báo cáo khác giá trị có cùng dấu thời gian, nên nó **đóng cửa an toàn** (không áp dụng, invalidate). Điều sai là nguồn phát dấu thời gian không đơn điệu. Sửa ở nguồn giữ nguyên toàn bộ quy tắc xác minh.

## Thay đổi

- `src/smarthome/gateway/simulator.py`: `_observed_now(device_id)` trả về `max(now, last + 1 µs)` theo từng thiết bị.
- `tests/unit/test_execution.py`: `test_commands_in_one_clock_tick_still_verify` (đồng hồ đứng yên, hai lệnh bật rồi tắt; **thất bại trước sửa**), `test_simulator_reports_of_one_device_never_share_an_observed_time`.
- `tests/unit/test_reliability_simulator.py` (mới, 10 test, đồng hồ thật):
  - 200 lệnh xen kẽ bật/tắt trên ba thiết bị chiếu sáng và TV rủi ro thấp, không timeout, mọi thành công có giá trị đúng và thiết bị hiển thị đúng;
  - 200 lệnh bật/tắt liên tiếp trên một thiết bị;
  - 30 lệnh cùng giá trị lặp lại;
  - lệnh song song trên ba thiết bị độc lập (20 vòng);
  - lệnh từ phiên chủ nhà và thành viên xen kẽ;
  - báo cáo trễ trong hạn vẫn xác minh;
  - báo cáo đến sau hạn không biến `timed_out` thành thành công;
  - báo cáo cũ đến muộn không ghi đè trạng thái mới;
  - simulator im lặng: `timed_out`, giữ trạng thái cũ;
  - simulator từ chối: `failed`, không bao giờ là thành công.
- `tests/integration/test_demo_login_api.py`: `test_guest_stream_carries_device_states_but_never_command_activity` (WebSocket PostgreSQL thật: khách nhận thay đổi thiết bị, không nhận `command.updated`).

## Giới hạn

- Các đo lường trước/sau dùng simulator trong bộ nhớ, không phải gateway thật. Gateway Home Assistant chưa có; cùng nguyên tắc (báo cáo của một thiết bị phải có thứ tự) cần kiểm khi thêm adapter.
- Tỷ lệ lỗi phụ thuộc pha của tick đồng hồ: 5 timeout trong 1600 lệnh ở bản cũ, 2 trên 8 lần có timeout. Đây là số đo, không phải hằng số.
- Test PostgreSQL chỉ chạy trên CI.

## Bước tiếp theo

1. Khi thêm adapter Home Assistant, bổ sung kiểm thứ tự báo cáo theo cùng nguyên tắc.
2. Theo dõi số lệnh `timed_out` trên bản triển khai; mọi `timed_out` không khớp lệnh đã gửi cần điều tra như sự cố.
