# ADR 0007: Realtime bằng WebSocket theo nhà (snapshot + sự kiện)

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Chỉ phê duyệt thiết kế, chưa triển khai hoặc nghiệm thu Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. Implementation readiness chờ phê duyệt PR quản trị repository sau PR #3; không tự merge hoặc bắt đầu code.

> **Tóm tắt.** Thiết kế WebSocket chỉ nhận dữ liệu, Event Hub trong tiến trình, snapshot nhất quán và queue có trần đã được Giám đốc duyệt ngày 2026-12-04. Phiên và quyền nhà được kiểm suốt kết nối; lệnh vẫn qua REST. Accepted ở mức thiết kế, chưa triển khai.

- **Trạng thái:** **Accepted** ngày 2026-12-04 theo phê duyệt D1/D2/D5 của Giám đốc; thiết kế chưa triển khai.
- **Ngày:** 2026-11-23; làm rõ 2026-12-04.
- **Chặn:** P0-08, P0-11, P0-12.
- **LLD chuẩn:** [P0-08](../lld/P0-08_REALTIME_WEBSOCKET.md); [review và quyết định D1/D2/D5](../SPRINT2_DESIGN_REVIEW.md).

## 1. Bối cảnh

Sprint 1 có REST và cookie session phía server; client vẫn poll lệnh. Người bật đèn bằng công tắc tay phải thấy cập nhật trên dashboard/3D trong ≤ 500 ms kể từ backend nhận report dưới workload LAN đã định nghĩa. Một worker/instance (ADR 0001), trạng thái theo bằng chứng (ADR 0003), bảo mật phiên/Origin và đóng khi mất quyền ≤ 60 s (ADR 0005) là ràng buộc giữ nguyên.

## 2. Các phương án

| Phương án | Ưu điểm | Nhược điểm / rủi ro | Đánh giá |
|---|---|---|---|
| Polling REST | Dùng hạ tầng sẵn có, dễ debug | Tăng tải để giảm độ trễ, dễ bỏ thay đổi trung gian | Giữ để fallback/tra lịch sử, không chọn làm realtime chính |
| SSE — server gửi sự kiện qua HTTP | Hợp nhu cầu một chiều, cookie dùng được, proxy quen thuộc | Vẫn phải thiết kế snapshot/seq/quyền; giới hạn kết nối tùy HTTP version/proxy | Thay thế hợp lý nếu vận hành WS khó; SSE không gửi lệnh không phải bất lợi vì lệnh luôn REST |
| **WebSocket theo nhà, hub trong tiến trình** | Phù hợp dashboard/3D, kiểm close và heartbeat rõ, cùng cookie | Cần chống chiếm socket chéo site, kiểm quyền lâu dài và client chậm | **Khuyến nghị** cho pilot với queue có trần |
| WebSocket + broker/replay bền | Phục hồi event qua restart | Thêm hạ tầng, transaction/outbox và retention; chưa có nhu cầu bắt buộc | Xem lại khi ADR 0001 thay đổi hoặc cần durable delivery |

## 3. Quyết định đề xuất

1. Endpoint `GET /api/v1/homes/{home_id}/stream`, subprotocol `smarthome.realtime.v1`; JSON v1 gồm `snapshot`, `device.view`, `command.updated`, `safety.alert`.
2. Cookie session cùng Sprint 1, exact Origin allowlist, membership đúng nhà trước accept; không token/query. Dependency riêng cho WebSocket, không dựa vào HTTP middleware.
3. Revalidation không touch phiên mỗi 15 s, auth lease tối đa 30 s, lỗi DB thì ngừng stream; expiry có deadline riêng. Invalidation trong tiến trình sau commit giúp đóng sớm; CLI ngoài tiến trình được phát hiện định kỳ. Đóng 4401 khi mất quyền/đổi vai trò. Trần ≤ 60 s đã Accepted được giữ và đề xuất siết còn ≤ 30 s khi event loop khỏe.
4. Projection bất biến và attach/subscription nguyên tử trên một event loop, không await trong vùng copy/cấp cursor. Seq theo nhà và stream epoch; mọi vai trò nhận cùng DTO tối thiểu, không audit hay secret. Không có lỗ hổng giữa snapshot và subscribe.
5. Không replay bền. Reconnect luôn snapshot mới; duplicate bỏ qua, seq gap dừng áp dụng và resync. REST lấy lịch sử/kết quả lệnh bỏ lỡ khi ngắt mạng.
6. Giới hạn đầu: 64 connection tổng, 32/nhà, 4/phiên; queue 128 event và 256 KiB/connection, event 64 KiB, snapshot 1 MiB, send timeout 2 s. Client chậm bị đóng 1013, không chặn ControlService. Admission, heartbeat, cleanup và đo tải ở LLD.
7. Không thực thi lệnh qua socket; REST giữ Idempotency-Key, CSRF và mã lỗi. Safety alert chỉ là thông báo phần mềm, không thay liên động an toàn.

## 4. Hệ quả và kiểm chứng

Thêm package realtime và hook capture DTO vào control; không import FastAPI từ control/domain. Không thêm broker, không lưu stream trong Postgres. Client phải hiểu cursor và resnapshot; trong khoảng mất kết nối có thể mất cảnh báo đã resolved, nhưng trạng thái hiện tại được khôi phục. AC-08 và M-08 tại [ma trận nghiệm thu](../../08_quality_assurance/SPRINT2_ACCEPTANCE.md) kiểm snapshot race, quyền, queue, latency và cleanup. Hiệu năng chưa đo, Accepted không đồng nghĩa PASS.

## 5. Quyết định chờ chủ dự án và khi xem lại

| ID review | Nội dung cần duyệt | Khuyến nghị | Trạng thái |
|---|---|---|---|
| D1 | WS + snapshot, không replay bền; so với SSE/polling | Chọn WS trong tiến trình | Chờ phê duyệt |
| D2 | DTO tối thiểu cả ba vai trò; chu kỳ 15 s/lease 30 s; server traffic không touch session | Chấp nhận, giữ giới hạn ADR 0005 | Chờ phê duyệt |
| D5 | Giới hạn pilot và workload đo ≤ 500 ms | Chấp nhận làm giá trị đầu, chỉnh sau đo | Chờ phê duyệt |

Đổi sang SSE cần sửa LLD transport và test, không đổi control. Cần mọi event lịch sử bền thì thiết kế event log/outbox bằng ADR riêng, không mở queue vô hạn. Nhiều worker/instance cần xem lại ADR 0001 trước khi thêm pub/sub ngoài.
