# ADR 0009: Bảo vệ đường truyền HA và ranh giới bằng chứng

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Chỉ phê duyệt thiết kế, chưa triển khai hoặc nghiệm thu Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. Implementation readiness chờ phê duyệt PR quản trị repository sau PR #3; không tự merge hoặc bắt đầu code.

> **Tóm tắt.** Giữ HA là adapter có thể thay thế của ADR 0004. WSS có kiểm certificate và chất lượng bằng chứng tổng quát đã được Giám đốc duyệt ngày 2026-12-04. ADR này Accepted, thay riêng plaintext transport của ADR0004; không phải nghiệm thu runtime hoặc phần cứng.

- **Trạng thái:** 📝 **Accepted** (2026-12-04).
- **Quan hệ hiện hành:** **thay thế riêng điều khoản `ws://` trong LAN của ADR 0004** bằng chính sách transport dưới đây từ 2026-12-04; giữ quyết định dùng HA adapter và secret ngoài DB. Làm rõ ràng buộc bằng chứng ADR 0003, không thay nguyên tắc đó.
- **Chặn triển khai:** S2-05…09 cần quyết định D3/D4 của [Sprint 2 review](../SPRINT2_DESIGN_REVIEW.md).
- **LLD:** [P0-09](../lld/P0-09_HOME_ASSISTANT.md).

## 1. Vấn đề

ADR 0004 ghi kết nối `ws://<ha>:8123/api/websocket`. Trên mạng bị nghe lén, auth frame mang token nguyên văn; tài khoản HA bị lộ có thể điều khiển ngoài policy ứng dụng. StateReport hiện chỉ biết reported/simulated; domain chưa phân biệt reported với assumed/untrusted, và nhánh adopt correlation có thể bỏ qua chất lượng nếu chỉ vá adapter.

Nguồn và mức xác minh: [WebSocket API chính thức](https://developers.home-assistant.io/docs/api/websocket/), [entity class về assumed_state](https://contributors.home-assistant.io/core/entities/entity-class/), [permissions HA](https://contributors.home-assistant.io/core/internals/permissions/), truy cập 2026-12-04. Chưa có thử nghiệm HA thật; protocol/mapping phải kiểm A/B/C như LLD.

## 2. Phương án và đánh đổi

| Chủ đề | Phương án | Ưu | Nhược / ảnh hưởng |
|---|---|---|---|
| Transport | WS trong trusted LAN như 0004 | Thiết lập đơn giản | Token plaintext, giả định LAN an toàn không đủ |
| Transport | **WSS mặc định, CA/hostname được kiểm; WS chỉ local/test loopback có cờ** | Bảo vệ token cả trong LAN, có đường test đơn giản | Cần certificate/CA hoặc reverse proxy HA trước thử thiết bị thật |
| Transport | WS qua tunnel riêng đã xác thực | Có thể giữ HA endpoint cũ | Tăng cấu hình trust boundary, cần thiết kế riêng nếu chọn |
| Evidence | Chỉ filter assumed trong adapter | Ít đổi core | Không biểu diễn unknown mới, dễ bỏ sót đường adopt hoặc adapter sau này |
| Evidence | **Chất lượng tổng quát trong report/observation/view, profile fail-closed** | Một quy tắc cho mọi đường xác minh, không rò schema HA | Cần regression simulator/REST và test quality |
| Evidence | Chỉ chấp nhận cảm biến vật lý độc lập | Bằng chứng mạnh hơn cho hành động cụ thể | Chưa có phần cứng, không bao quát mọi capability; không phù hợp làm điều kiện code A/B |

## 3. Quyết định đề xuất

WSS + certificate validation; URL allowlist và secret resolver exact. Thiếu secret/sai cấu hình → startup fail; lỗi mạng → offline, không fallback simulator. Không token trong DB, logs, fixtures hoặc frontend. Tài khoản HA non-admin chuyên dụng; quyền entity mặc định có thể rộng, residual risk được ghi và kiểm B.

`EvidenceQuality=reported|assumed|untrusted|simulated` là khái niệm tổng quát của domain; report thật thiếu quality mặc định untrusted. Profile cho phép reported cần nguồn state đã kiểm; false/vắng assumed_state không tự đủ. Cùng predicate cho verification và adopt; state không đáng tin không ghi đè confirmed. Thêm connectivity timestamp độc lập để reconnect không làm giá trị cũ thành tươi. Contract send giữ chữ ký, outcome unknown tiếp tục đợi evidence, không tự retry.

Không đổi Accepted ADR trực tiếp; khi chủ dự án duyệt, ghi người/ngày/quyết định và đánh dấu supersession cụ thể tại mục lục. Trước đó mọi phương án vẫn là đề xuất, không mở kết nối HA trong PR thiết kế.

## 4. Kiểm chứng và khi xem lại

AC-09-1…12 kiểm A/B; M-09 kiểm vật lý riêng. So sánh regression source simulated, REST fields/status, persistence migrations không đổi. Kiểm token sentinel không ra log và certificate sai bị từ chối. Nếu profile chưa đủ bằng chứng thì giữ unknown/timed_out, không hạ chuẩn để demo. Khi có native adapter/cảm biến liên động, bổ sung profile bằng bằng chứng mới và ADR nếu đổi mức bảo đảm.

## 5. Phê duyệt

| Người quyết định | D3 chất lượng bằng chứng | D4 transport/secret | Ngày |
|---|---|---|---|
| Chủ dự án | Chưa quyết định | Chưa quyết định | — |

## 6. Làm rõ sau review R1–R4 — vẫn Proposed

LLD09 §10 là đặc tả chi tiết bổ sung: eligibility chỉ mở tại send entry sau durable commit; deadline monotonic tuyệt đối; một predicate cho report/adopt xét current quality, connectivity, capability freshness, epoch, generation và profile revision. Giá trị tin cậy giữ để hiển thị không tự là candidate xác minh. Ordering entity không chứng minh freshness mọi capability. Profile qualification có quan sát vật lý độc lập, chủ dự án duyệt từng phạm vi và version; không schema/management UI mới. Không thay yêu cầu WSS/TLS và không tự Accepted ADR.
