# ADR 0004: Home Assistant WebSocket là lớp tích hợp IoT

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Chỉ phê duyệt thiết kế, chưa triển khai hoặc nghiệm thu Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. Implementation readiness chờ phê duyệt PR quản trị repository sau PR #3; không tự merge hoặc bắt đầu code.

- **Trạng thái:** 📐 Accepted (thiết kế, **chưa có code**) · **Ngày:** 2026-11-23 · **Chặn:** P0-09

## Bối cảnh

Cần điều khiển thiết bị nhiều hãng (Zigbee, Matter, Wi-Fi) mà không tự viết lại giao thức. Hợp đồng gateway đã có
(`gateway/base.py`: `send(..., correlation_id) -> str | None`, `StateReport`). Chỉ có simulator; `Settings.device_gateway`
chỉ nhận `"simulator"` (`core/config.py`).

**Mâu thuẫn tài liệu cần chốt:** IOT_INTEGRATION §6 lưu HA token ở biến môi trường `SMARTHOME_HA_TOKEN`, còn DATABASE_DESIGN §3
có bảng `gateway_connections.secret_ref`.

## Phương án

| Phương án | Ưu | Nhược |
|---|---|---|
| **A. HA WebSocket API** | Realtime `state_changed` + `call_service` trên một kết nối; có `context.id` làm correlation | Phụ thuộc HA của chủ nhà |
| B. HA REST | Đơn giản | Phải poll; không có luồng sự kiện |
| C. MQTT/Zigbee2MQTT trực tiếp | Không cần HA | Tự lo ánh xạ từng thiết bị |
| D. Cloud API từng hãng | — | Ngược local-first |

## Quyết định

**Partial supersession, 2026-12-04:** ADR 0009 đã Accepted theo D4 của Giám đốc, thay riêng điều khoản plaintext `ws://` trong LAN bên dưới bằng WSS/TLS có kiểm certificate/hostname (ngoại lệ local/test loopback theo ADR0009). Phần dùng HA như adapter có thể thay thế và secret ngoài DB không bị thay thế. Đoạn quyết định gốc giữ nguyên để bảo toàn lịch sử.

**A.** Kết nối LAN `ws://<ha>:8123/api/websocket`. Correlation = `context.id` trả về từ `call_service`. `unavailable` →
offline; `assumed_state: true` không được tính là xác minh.

**Secret (chốt mâu thuẫn):** P0 một nhà → token trong biến môi trường `SMARTHOME_HA_TOKEN` (`SecretStr`, không lưu DB, không log).
Bảng `gateway_connections` chỉ chứa `url`, `kind` và **tên** biến/secret (`secret_ref`), không chứa token. Multi-home dùng
secret store (P2).

## Hệ quả

- `device_gateway` mở rộng thành `Literal["simulator", "home_assistant"]` trong P0-09.
- Cần HA dev container cho integration test; kiểm thử thiết bị thật chỉ với thiết bị an toàn.
- Mất HA → mọi thiết bị của adapter offline, lệnh đang chờ `timed_out`.

## Khi nào xem lại

Chủ nhà không dùng HA, hoặc cần thiết bị HA không hỗ trợ.

## Ghi chú rà soát 2026-12-04 (không đổi quyết định Accepted)

[LLD P0-09](../lld/P0-09_HOME_ASSISTANT.md) làm rõ HA là DeviceGateway adapter có thể thay thế, `Device.gateway` hiện đã là ID
instance trong DB (Sprint 1), không phải tên adapter; context propagation phải kiểm theo integration, không chứng nhận vật lý.
[ADR 0009](0009-ha-transport-evidence-boundary.md) **Proposed** đề xuất thay riêng điều khoản WS trong LAN bằng WSS mặc định,
WS chỉ local/test loopback, và quality tổng quát fail-closed. Chưa có supersession được duyệt; giữ nguyên nội dung lịch sử phía trên.
HA adapter **chưa triển khai**; không Accepted ADR mới thay chủ dự án.
