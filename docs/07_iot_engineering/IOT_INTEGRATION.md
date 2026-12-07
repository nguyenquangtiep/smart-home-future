# IoT Integration

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../03_architecture/SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Chỉ phê duyệt thiết kế, chưa triển khai hoặc nghiệm thu Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. Implementation readiness chờ phê duyệt PR quản trị repository sau PR #3; không tự merge hoặc bắt đầu code.

> **Tóm tắt.** Mọi thiết bị đi qua một hợp đồng gateway chung; chỉ báo cáo của thiết bị mới là bằng chứng. Hiện có simulator; Home
> Assistant là adapter thật tiếp theo (P0-09).

**Trạng thái:** lớp trừu tượng và simulator **Đã có**. Adapter Home Assistant là **Kế hoạch P0-09**.

## 1. Quyết định: Home Assistant là lớp tích hợp tại nhà

Không tự viết lại Zigbee, Matter, giao thức Wi-Fi của từng hãng. Home Assistant (HA) đã hỗ trợ hàng nghìn integration,
chạy cục bộ, có WebSocket API ổn định. Hệ thống này nói chuyện với HA, HA nói chuyện với thiết bị.

| Phương án | Dùng khi |
|---|---|
| **HA WebSocket API** | Mặc định: nhận `state_changed` realtime và gọi service trên cùng một kết nối |
| HA REST API | Chỉ để kiểm tra sức khỏe hoặc đọc snapshot khi cần |
| MQTT trực tiếp | Khi thiết bị chỉ có MQTT và không muốn đi qua HA (sau P0) |
| Connector hãng | Khi HA không hỗ trợ; viết thành một adapter `DeviceGateway` riêng |

Matter, Zigbee (qua ZHA hoặc Zigbee2MQTT) và thiết bị LAN đều đi vào HA, nên phần còn lại của hệ thống không cần biết.

## 2. Device Abstraction (Đã có)

```
Device ── capabilities: tuple[Capability] ── gateway: GatewayConnection.id ── external_ref
```

- `Device.id` là ID ổn định của hệ thống; `external_ref` là ID trong gateway (ví dụ `light.phong_khach`). Đổi entity HA
  không làm đổi ID, lịch sử hay placement.
- `Capability` mô tả thứ thiết bị **thật sự** hỗ trợ: kiểu giá trị, khoảng, bước, lựa chọn, vai trò tối thiểu, lớp an
  toàn, giá trị cần xác nhận, tuổi tối đa của báo cáo. Hai điều hòa có thể khác nhau.
- Danh sách capability hiện có: `on_off`, `brightness`, `position`, `target_temperature`, `hvac_mode`, `lock`,
  `temperature`, `humidity`, `occupancy`, `power` (`src/smarthome/domain/capabilities.py`).

## 3. Hợp đồng gateway (Đã có)

`src/smarthome/gateway/base.py`:

- `send(device, capability, value, correlation_id)`: trả về nghĩa là **gateway đã nhận**, không phải thiết bị đã đổi.
  `correlation_id` là `command_id`, adapter nào echo được thì gắn vào báo cáo; adapter có ID riêng (Home Assistant
  `context.id`) thì trả ID đó. Ném `GatewayError`
  nếu từ chối.
- `subscribe(listener)`: nhận `StateReport{device_id, values, connectivity, source, observed_at}`. Đây là **nguồn bằng
  chứng duy nhất** cho trạng thái thiết bị.

```mermaid
sequenceDiagram
    participant CS as ControlService
    participant GW as Gateway adapter
    participant D as Thiết bị
    CS->>GW: send(device, capability, value, correlation_id = command_id)
    GW->>D: lệnh theo giao thức
    GW-->>CS: ID của gateway, hoặc None
    D-->>GW: trạng thái mới
    GW-->>CS: StateReport(values, observed_at, correlation_id?)
    CS->>CS: state store chấp nhận? rồi chính sách xác minh
```
*Hình 1. Hợp đồng gateway. Simulator làm đúng luồng này (đã có); Home Assistant sẽ trả `context.id` làm ID gateway (P0-09).*

## 4. Trạng thái và bằng chứng

| Khái niệm | Ở đâu | Ý nghĩa |
|---|---|---|
| `Observation` | `StateStore` | Giá trị đã báo + nguồn + thời điểm. Báo cáo cũ hơn bị bỏ qua (chống đảo thứ tự) |
| `Connectivity` | `StateStore` | online/offline/unknown theo báo cáo của gateway |
| `pending` | `ControlService` | Lệnh đã gửi, chưa có báo cáo khớp |
| `DisplayStatus` | `DeviceView` | Kết hợp các thứ trên thành một nhãn cho UI |

Khớp lệnh: số so theo dung sai `step/2`; bool/enum so bằng nhau và cùng kiểu. Báo cáo không khớp (ví dụ rèm đang chạy)
không kết thúc lệnh; nếu tới hết thời gian chờ vẫn không khớp → `TIMED_OUT`.

## 5. Simulator (Đã có)

`SimulatorGateway`: độ trễ cấu hình được, bốn hành vi `normal`, `silent`, `error`, `offline`. Mọi báo cáo mang
`source=simulated`, nên UI luôn hiện "Giả lập". Bootstrap hiện chỉ dựng simulator từ cấu hình DB hoặc demo;
`SMARTHOME_DEVICE_GATEWAY` là cấu hình legacy, không phải ID instance.

## 6. Adapter Home Assistant (đã thiết kế, chưa triển khai P0-09)

| Việc | Thiết kế |
|---|---|
| Kết nối | Đề xuất WSS kiểm certificate/hostname, token env `SMARTHOME_HA_TOKEN`, `secret_ref` chỉ là tên; [ADR 0009](../03_architecture/adr/0009-ha-transport-evidence-boundary.md) Proposed thay riêng transport `ws://` của ADR 0004 khi được duyệt. WS chỉ local/test loopback có cờ; token plaintext không được coi an toàn trong LAN |
| Nhận trạng thái | Chọn `subscribe_events` riêng `state_changed`, lọc mapping đúng gateway/nhà; không dùng `subscribe_entities` trong Sprint 2 để giữ parser đơn giản |
| Snapshot khi kết nối | Subscribe trước `get_states`, buffer có trần, merge theo watermark/epoch trước READY; xem LLD để không mất khoảng cập nhật |
| Gửi lệnh | `call_service`, ví dụ `light.turn_on {brightness_pct}`, `cover.set_cover_position`, `climate.set_temperature`, `climate.set_hvac_mode`, `lock.lock`/`lock.unlock`, `switch.turn_on` |
| Offline | State `unavailable` → `Connectivity.OFFLINE`; `unknown` → không có giá trị |
| Trạng thái lạc quan | `assumed_state: true` luôn chặn; false/vắng vẫn cần profile nguồn đã kiểm. Đề xuất EvidenceQuality tổng quát, cùng predicate verify/adopt; không overwrite confirmed bằng desired hoặc state suy đoán |
| Mất kết nối HA | Mọi thiết bị của adapter → offline; tự kết nối lại với backoff có giới hạn; lệnh đang chờ → `TIMED_OUT` |
| Ánh xạ capability | Giao của capability DB, feature/attribute HA và mapper hỗ trợ; không tự ghi cấu hình khi startup. Tám loại có bảng mapping/units/unsupported/fixture riêng ở LLD |

Nguồn chuẩn: [LLD P0-09](../03_architecture/lld/P0-09_HOME_ASSISTANT.md), [review](../03_architecture/SPRINT2_DESIGN_REVIEW.md),
[AC và kiểm A/B/C](../08_quality_assurance/SPRINT2_ACCEPTANCE.md). Service success chỉ là xử lý yêu cầu, không physical confirmation.
**Câu hỏi mở cho pilot:** HA đã cài chưa/phiên bản, topology/CA, model/firmware và entity đã khử bí mật.
Cần HA lab trước kiểm B, phần cứng trước C; không chặn thiết kế/A và không yêu cầu token qua chat/GitHub.

## 7. Local-first

- Backend và HA dự kiến cùng LAN; đoạn backend↔HA có thể chạy không cần Internet.
- Integration của thiết bị có thể dùng cloud hãng; cache/state HA không bảo đảm thiết bị còn hoạt động khi Internet mất. LLM bên ngoài là dependency riêng và không nằm trên đường REST điều khiển.
- Automation backend là P1, chưa có; rule/điều khiển riêng ở HA nằm ngoài policy dự án và phải được chủ nhà quản lý rõ.

## 8. Compatibility Matrix (bắt đầu từ pilot)

| Loại | Domain HA | Capability | Đã kiểm với thiết bị thật |
|---|---|---|---|
| Đèn | `light` | on_off, brightness | Chưa |
| Rèm | `cover` | position | Chưa |
| Điều hòa | `climate` | target_temperature, hvac_mode, temperature; chưa cung cấp on_off khi không có mapping bật an toàn | Chưa |
| TV | `media_player` | on_off | Chưa |
| Ổ cắm | `switch` + `sensor` (power) | on_off, power | Chưa |
| Cảm biến nhiệt ẩm | `sensor` | temperature, humidity | Chưa |
| Hiện diện | `binary_sensor` | occupancy | Chưa |
| Khóa | `lock` | lock | Chưa |

Bảng trên chỉ là **designed compatibility**. Hiện mock-tested: NOT IMPLEMENTED; HA integration-tested: PENDING VERIFICATION;
physical: PENDING HARDWARE. Mỗi model/firmware cần evidence riêng, không tuyên bố tương thích mọi thiết bị cùng loại.

## S2-01 — cập nhật thực thi

**Cập nhật S2-01 — 2026-12-04:** Đã triển khai hợp đồng sự kiện bất biến, evidence gate, candidate/epoch/generation, capture sink và preload command có giới hạn. Chưa có hub, WebSocket endpoint hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending. AGENTS.md là quy trình tự chủ hiện hành; các yêu cầu duyệt thủ công thường lệ trước đây chỉ còn giá trị lịch sử, không chặn công việc đã được giao.

[Hồ sơ source, luồng dữ liệu, test và bàn giao](../05_backend/S2-01_EVIDENCE_EVENTS.md). FR-02/03/08 và NFR-03/04/07 có bằng chứng thành phần qua AC-08-1/2/3/4/9 và AC-09-1/4/5/6/8; chưa đóng toàn bộ yêu cầu. Query PG không đổi schema; không có migration, auth hay endpoint mới.

## S2-05 — cập nhật thực thi

**Cập nhật S2-05 — 2026-12-06:** Đã triển khai vòng đời gateway có quản lý (`gateway/lifecycle.py`): `ManagedGateway` (`start`/`wait_ready`/`stop`) tách khỏi `DeviceGateway`, state machine theo LLD P0-09 §3 không cho báo `READY` khi chưa qua `SNAPSHOTTING`; `GatewaySupervisor` dựng gateway theo `gateway_connections.kind` trong DB (không theo `SMARTHOME_DEVICE_GATEWAY`), không dựng/đọc secret/mở mạng cho gateway tắt, start tối đa 4 cùng lúc trong một ngân sách đồng bộ chung 30 s, chỉ cho gửi lệnh tới gateway `READY`/`DEGRADED` (`GATEWAY_UNAVAILABLE`), dừng mỗi gateway đúng một lần có hạn; resolver secret chính xác (`gateway/secrets.py`, chỉ `SMARTHOME_HA_TOKEN`, một secret một gateway); chính sách URL/host/mạng/TLS và hợp đồng pin địa chỉ cho S2-06 (`gateway/endpoint.py`); gateway HA hợp lệ vẫn fail-closed `ADAPTER_NOT_IMPLEMENTED`, không fallback simulator; simulator có vòng đời thật. F12 (rò CommandStore khi mở ConfigStore lỗi) và F13 (đóng kết nối dưới câu lệnh worker đang chạy, callback muộn mở lại kết nối) đã tái hiện bằng test trên code cũ và sửa bằng `AsyncExitStack` cùng đóng-khi-rảnh trong store PostgreSQL. Chưa có client giao thức HA, chưa thử HA thật hay phần cứng; P0 vẫn **7/18**.

Với người làm IoT: gateway mới phải hiện thực `ManagedGateway`, chỉ đi qua các bước chuyển hợp lệ của `GatewayLifecycle`, chỉ phát báo cáo qua listener đã đăng ký và dừng sạch trong 5 s. Simulator vẫn gắn nhãn `SIMULATED`; thành công của simulator không phải xác nhận vật lý. [Hồ sơ S2-05](./S2-05_GATEWAY_LIFECYCLE.md).

## S2-06 — cập nhật thực thi

**Cập nhật S2-06 — 2026-12-06:** Đã triển khai client giao thức WebSocket của Home Assistant (`gateway/ha/`): mỗi lần kết nối phân giải và kiểm lại địa chỉ, tự mở socket tới IP đã kiểm, TLS kiểm theo tên host cấu hình, không proxy, không redirect, một deadline kết nối 5 s; xác thực `auth_required → auth → auth_ok` (5 s mỗi bước); một vòng nhận duy nhất với `RequestRegistry` theo epoch (id từ 1, tối đa 64); `subscribe_events` trước `get_states`, buffer sự kiện trong lúc đồng bộ, snapshot đã kiểm (≤ 5 000 entity) bàn giao cho sổ ghi trạng thái thô chưa đáng tin; hàng đợi báo cáo riêng (1 024 sự kiện, 4 MiB chung); ping 20 s/pong 10 s; backoff full jitter tối đa 60 s, ≤ 6 lần/phút, reset sau 60 s READY. F14 (đích plaintext phải đều là loopback), F15 (mọi task có chủ) và F16 (trạng thái `FAILED` cho lỗi nghiêm trọng lúc khởi động và lúc chạy) đã sửa. Gateway HA vẫn **không gửi lệnh** (`commands_enabled=False`) cho tới mapping S2-07; bằng chứng là Level A (server giả loopback, chứng chỉ tổng hợp); Level B/C chưa chạy; P0 vẫn **7/18**.

Với người làm IoT: `READY` của gateway HA chỉ là sẵn sàng giao thức. Trạng thái HA thô nằm trong `HaStateLedger`; chưa có `StateReport` hay độ tin cậy cho tới S2-07. [Hồ sơ S2-06](./S2-06_HA_WEBSOCKET_CLIENT.md), [kế hoạch Level B](../08_quality_assurance/S2-06_HA_LEVEL_B_LAB_PLAN.md).

## S2-07 — cập nhật thực thi

**Cập nhật S2-07 — 2026-12-06:** Đã triển khai ánh xạ trạng thái Home Assistant (`gateway/ha/mapping.py`, `profiles.py`, `sink.py`): tập con an toàn của 8 domain trong LLD P0-09 §6; capability hiệu lực = đã cấu hình ∩ entity hỗ trợ ∩ mapper đã cài; kiểm kiểu chặt, số hữu hạn, không kẹp, đổi đơn vị tường minh (°F→°C, kW→W, độ sáng 0–255→%). Snapshot chỉ khôi phục kết nối, không tạo quan sát; chỉ giá trị thay đổi mới được báo, có `observed_at` = revision HA. Hồ sơ tin cậy mặc định không tin, `assumed_state=true` luôn chặn tin cậy, hồ sơ test không nạp được ngoài môi trường test. Đã sửa F17–F20 và phần mapping của F2/F3. `commands_enabled` vẫn `False` (dispatch là S2-08). Bằng chứng Level A.

Với người làm IoT: `READY`/`DEGRADED` của gateway HA giờ phản ánh cả entity đã cấu hình (thiếu/unavailable → `DEGRADED`). Có mapper không có nghĩa là model cụ thể tương thích; tương thích của một model chỉ có qua hồ sơ tin cậy đã duyệt và Level B/C.

[Hồ sơ ánh xạ, ma trận 8 domain, sơ đồ, test và bàn giao](S2-07_HA_DEVICE_MAPPING.md). Bằng chứng Level A không thay Level B/C.

## Cập nhật S2-10: ma trận tương thích 8 domain

Ma trận tám domain (mapping đã cài, mock, HA lab, vật lý) nằm trong [S2-10](../08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md) mục 12. HA lab chưa có bằng chứng cho domain nào; lệnh khóa/mở không chạy trong lab.
