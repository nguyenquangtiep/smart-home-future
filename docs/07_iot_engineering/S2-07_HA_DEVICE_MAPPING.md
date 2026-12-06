# S2-07 — Ánh xạ capability và trạng thái Home Assistant, cùng các sửa lỗi F17–F20

> **Tóm tắt — 2026-12-06.** S2-07 biến trạng thái thô của entity Home Assistant (HA) thành quan sát thiết bị đã kiểm tra, đã chuẩn hóa và có nguồn gốc rõ ràng, rồi đưa vào `ControlService` qua đúng đường báo cáo có phạm vi (scoped listener) của gateway.
>
> - **Ánh xạ thuần.** `gateway/ha/mapping.py` ánh xạ tập con an toàn của cả **8 domain** trong LLD P0-09 §6: light, switch, cover, climate, media_player, sensor, binary_sensor, lock. Capability hiệu lực = *đã cấu hình* ∩ *entity thực sự hỗ trợ* ∩ *mapper đã cài đặt*. Không kẹp giá trị (clamp), không lẫn bool với số, mọi đổi đơn vị đều tường minh.
> - **Hồ sơ tin cậy (reliability profile).** `gateway/ha/profiles.py` là registry có phiên bản. Mặc định **không tin**; `assumed_state=true` luôn chặn tin cậy; hồ sơ test không bao giờ nạp được ngoài môi trường test.
> - **Sink ánh xạ.** `gateway/ha/sink.py` (`HaMappingSink`) sắp thứ tự revision qua `HaStateLedger`, rồi báo cáo kết nối và chất lượng theo từng capability. Snapshot **không bịa** quan sát mới; chỉ giá trị *thay đổi* mới được báo lại.
> - **F2 (một phần).** Kết nối có mốc thời gian riêng; báo cáo giá trị không còn ngầm suy ra "online"; một entity offline không kéo theo entity khác.
> - **F3 (một phần).** `ControlService.set_reliability_profiles` vô hiệu hóa thiết bị khi hồ sơ bị đổi hoặc gỡ, ảnh hưởng cả quyền xác minh lệnh lẫn mức tin cậy hiển thị.
> - **F17–F20 đã sửa** (commit `c9310c4`): sổ ghi có trần và watermark xóa đơn điệu; một deadline tuyệt đối cho mỗi thao tác; dấu thời gian nhận được đóng ngay khi nhận; phân biệt `new_state: null` với trường bị thiếu.
>
> **Chưa có:** gateway HA vẫn **không gửi lệnh** (`commands_enabled=False`). Dispatch, đối chiếu kết quả và xác minh bằng chứng là S2-08. Mọi bằng chứng là **Level A** (fixture tổng hợp và server HA giả trên loopback). Level B, Level C, M-07-1, M-08, M-09 vẫn chờ. P0 vẫn **7/18**.

## Mục lục

1. [Entity HA và Device nội bộ](#1-entity-ha-và-device-nội-bộ)
2. [Kiến trúc ánh xạ](#2-kiến-trúc-ánh-xạ)
3. [Capability hiệu lực](#3-capability-hiệu-lực)
4. [Ma trận 8 domain](#4-ma-trận-8-domain)
5. [Chuẩn hóa dữ liệu và đổi đơn vị](#5-chuẩn-hóa-dữ-liệu-và-đổi-đơn-vị)
6. [Chất lượng dữ liệu và kiểm tra](#6-chất-lượng-dữ-liệu-và-kiểm-tra)
7. [Ví dụ đầu vào và đầu ra](#7-ví-dụ-đầu-vào-và-đầu-ra)
8. [Revision, tombstone và snapshot](#8-revision-tombstone-và-snapshot)
9. [Kết nối khác với độ tươi](#9-kết-nối-khác-với-độ-tươi)
10. [Metadata và dòng dõi dữ liệu](#10-metadata-và-dòng-dõi-dữ-liệu)
11. [Hồ sơ tin cậy và chất lượng bằng chứng](#11-hồ-sơ-tin-cậy-và-chất-lượng-bằng-chứng)
12. [Đường đi tới trình duyệt](#12-đường-đi-tới-trình-duyệt)
13. [Ánh xạ khác với gửi lệnh thật](#13-ánh-xạ-khác-với-gửi-lệnh-thật)
14. [F17–F20: tái hiện, sửa và bằng chứng](#14-f17f20-tái-hiện-sửa-và-bằng-chứng)
15. [F2 và F3: phần đã làm, phần còn lại](#15-f2-và-f3-phần-đã-làm-phần-còn-lại)
16. [Khái niệm quản trị dữ liệu được minh họa](#16-khái-niệm-quản-trị-dữ-liệu-được-minh-họa)
17. [File, lớp và test](#17-file-lớp-và-test)
18. [Giới hạn và rủi ro còn lại](#18-giới-hạn-và-rủi-ro-còn-lại)
19. [Câu hỏi tự kiểm tra và bài tập](#19-câu-hỏi-tự-kiểm-tra-và-bài-tập)
20. [Bàn giao cho S2-08](#20-bàn-giao-cho-s2-08)

## 1. Entity HA và Device nội bộ

**Entity** là đơn vị trạng thái của HA, ví dụ `light.living` hay `sensor.temp`. Mỗi entity có một chuỗi `state`, một từ điển `attributes`, các mốc `last_changed`, `last_updated` và một `context`.

**Device** là thiết bị trong cấu hình Smart Home Future (lưu ở PostgreSQL, ADR 0006). Device có danh sách capability đã duyệt, phân loại an toàn, giá trị an toàn và vai trò tối thiểu.

| | Entity HA | Device nội bộ |
|---|---|---|
| Ai quyết định | HA và integration của nhà sản xuất | Chủ nhà qua cấu hình đã kiểm tra |
| Dạng giá trị | Chuỗi và attribute tùy ý | Capability có kiểu, khoảng, bước |
| Mức tin | Chưa tin (raw) | Chỉ tin khi có bằng chứng và hồ sơ |
| Liên kết | `entity_id` | `Device.gateway` + `Device.external_ref` |

Liên kết là **một-một**: `(gateway_id, external_ref) → device_id`. Hai device không được trỏ cùng một entity (sink từ chối khi khởi tạo). Entity không có trong cấu hình chỉ được đếm (`ignored_unknown`), **không bao giờ** tự tạo device. Gộp nhiều entity vào một device (ví dụ ổ cắm + cảm biến điện năng riêng) nằm ngoài phạm vi.

## 2. Kiến trúc ánh xạ

```mermaid
flowchart LR
    WS["Socket HA<br/>(S2-06 HaSession)"] -->|"state_changed / get_states<br/>+ Receipt(seq, at, mono)"| P["protocol.py<br/>parse_* (F19, F20)"]
    P --> L["HaStateLedger<br/>thứ tự, tombstone, trần (F17)"]
    L -->|"LedgerResult"| S["HaMappingSink"]
    S -->|"map_entity()"| M["mapping.py<br/>8 domain, thuần"]
    S -->|"resolve()"| R["ProfileRegistry<br/>profiles.py"]
    S -->|"StateReport (scoped)"| G["HomeAssistantGateway._emit"]
    G --> C["ControlService.on_report"]
    C --> ST["StateStore"]
    C --> HUB["EventHub → WebSocket trình duyệt"]
```

Phân chia trách nhiệm:

- `mapping.py` **thuần** và tất định: một revision entity + một device đã cấu hình → `EntityMapping` (kết nối, giá trị, vấn đề từng capability, descriptor dịch vụ, lý do không ghi được, cờ `assumed`). Không mạng, không database, không state store.
- `profiles.py` quyết định một capability có **đủ điều kiện tin** hay không.
- `sink.py` quyết định **báo cáo gì** cho `ControlService`: chỉ entity của device thuộc đúng gateway và đúng nhà này.
- `ControlService` vẫn là nơi **duy nhất** thay đổi trạng thái thiết bị có thẩm quyền. Adapter không ghi thẳng vào `StateStore`.

## 3. Capability hiệu lực

```mermaid
flowchart TD
    A["Capability đã cấu hình<br/>(PostgreSQL)"] --> I{"Mapper có cài<br/>kind này cho domain?"}
    I -- không --> U1["UNSUPPORTED_MAPPING<br/>MAPPER_NOT_IMPLEMENTED"]
    I -- có --> F{"Entity có hỗ trợ?<br/>(feature, color mode,<br/>device_class, unit)"}
    F -- không --> U2["UNSUPPORTED_MAPPING<br/>vd NOT_DIMMABLE"]
    F -- có --> V{"Giá trị hợp lệ?<br/>kiểu, hữu hạn, khoảng, bước"}
    V -- không --> X["INVALID_REPORT<br/>vd BRIGHTNESS_MALFORMED"]
    V -- có --> OK["Giá trị đọc được"]
    OK --> W{"Ghi được?<br/>(SET_POSITION, TURN_ON+OFF,<br/>không code_format...)"}
    W -- có --> D["ServiceDescriptor<br/>(chưa cho phép gửi)"]
    W -- không --> B["write_blocks[kind]<br/>vd NO_SET_POSITION"]
```

Năm khái niệm được tách riêng:

| Khái niệm | Ở đâu | Ví dụ |
|---|---|---|
| Đọc được | `EntityMapping.values` | `{brightness: 50}` |
| Mô tả cách ghi | `EntityMapping.descriptors` | `light.turn_on` + `brightness_pct` |
| Đang có mặt | `EntityMapping.connectivity` | `offline` khi `unavailable` |
| Mức tin | `ProfileRegistry.resolve` + `assumed` | không hồ sơ → `UNTRUSTED_REPORT` |
| Được phép gửi lệnh | `commands_enabled` (S2-08) | luôn `False` trong S2-07 |

Một feature bị thiếu chỉ tắt **capability đó**. Ví dụ đèn không có `supported_color_modes` vẫn giữ `on_off`, chỉ `brightness` bị đánh `UNSUPPORTED_MAPPING / NO_COLOR_MODES`. Không có gì được suy ra chỉ từ `DeviceType` hay tên domain.

## 4. Ma trận 8 domain

### 4.1 Quy tắc ánh xạ

| Domain | Capability | Đọc từ | Điều kiện ghi | Service cho S2-08 | Không làm |
|---|---|---|---|---|---|
| light | `on_off` | `state` = `on`/`off` | luôn | `light.turn_on` / `light.turn_off` | màu, hiệu ứng, transition |
| light | `brightness` | `brightness` 0–255 → % khi `supported_color_modes` có chế độ dimmable và `color_mode` khớp | như trên | `light.turn_on` + `brightness_pct` | bịa `brightness=0` khi đèn tắt |
| switch | `on_off` | `state` = `on`/`off` | luôn | `switch.turn_on` / `switch.turn_off` | suy công suất cao từ domain; gộp cảm biến điện |
| cover | `position` | `current_position` nguyên 0–100 | feature SET_POSITION (bit 4) | `cover.set_cover_position` | suy vị trí từ `open`/`closed`; tilt, stop |
| climate | `hvac_mode` | `state`, phải có trong `hvac_modes` và trong options đã cấu hình | luôn | `climate.set_hvac_mode` | coi `hvac_action` là mode |
| climate | `target_temperature` | `temperature`, cần TARGET_TEMPERATURE (bit 1); đơn vị từ `get_config` | `min_temp`/`max_temp` hợp lệ và `target_temp_step` không thô hơn bước cấu hình | `climate.set_temperature` | range target, preset, fan, swing |
| climate | `temperature` | `current_temperature` (đo được, tách khỏi điểm đặt) | chỉ đọc | — | bịa `on_off` |
| media_player | `on_off` | `off` → false; `on`/`idle`/`playing`/`paused`/`buffering` → true | TURN_ON (128) **và** TURN_OFF (256) | `media_player.turn_on` / `turn_off` | coi `standby` là bật; âm lượng, nguồn |
| sensor | `temperature` | `device_class=temperature`, °C/°F → °C | chỉ đọc | — | đơn vị lạ |
| sensor | `humidity` | `device_class=humidity`, `%` | chỉ đọc | — | — |
| sensor | `power` | `device_class=power`, W/kW → W | chỉ đọc | — | coi `kWh` là công suất |
| binary_sensor | `occupancy` | `device_class` ∈ occupancy/motion/presence | chỉ đọc | — | cửa, khói, khóa |
| lock | `lock` | `locked`/`unlocked` | không có `code_format` | `lock.lock` / `lock.unlock` | gửi PIN; mở chốt (`open`) |

Bảng `ALLOWED_SERVICES` trong `mapping.py` liệt kê đúng 11 cặp `(domain, service)` trên. `ServiceDescriptor.call()` từ chối mọi giá trị sai kiểu, ngoài khoảng, mode không được entity hỗ trợ, hoặc dịch vụ ngoài danh sách.

### 4.2 Ma trận tương thích (mức bằng chứng)

| Domain | Đã thiết kế | Đã cài đặt | Test với mock | Test tích hợp HA thật (Level B) | Kiểm vật lý (Level C) |
|---|---|---|---|---|---|
| light | Có | Có | Có (unit + socket giả) | Chưa | Chưa |
| switch | Có | Có | Có | Chưa | Chưa |
| cover | Có | Có | Có | Chưa | Chưa |
| climate | Có | Có | Có (gồm °F qua `get_config` giả) | Chưa | Chưa |
| media_player | Có | Có | Có | Chưa | Chưa |
| sensor | Có | Có | Có | Chưa | Chưa |
| binary_sensor | Có | Có | Có | Chưa | Chưa |
| lock | Có | Có (chỉ đọc + descriptor) | Có | Chưa | Chưa |

"Có mapper" **không** có nghĩa mọi thiết bị trong domain đều tương thích. Attribute thật của từng integration có thể khác fixture tổng hợp; điều đó chỉ được xác nhận ở Level B, và độ tin của một model cụ thể chỉ có qua hồ sơ tin cậy đã duyệt.

## 5. Chuẩn hóa dữ liệu và đổi đơn vị

| Phép đổi | Công thức | Biên đã test |
|---|---|---|
| Độ sáng | `round(b × 100 / 255)` | 255→100, 128→50, 3→1, 1→0 (0 thấp hơn min 1 → `INVALID_REPORT`, không kẹp lên 1) |
| °F → °C | `(f − 32) × 5 / 9`, làm tròn 2 chữ số | 71.6 °F → 22.0 °C; 75.2 °F → 24.0 °C |
| °C → °F (descriptor) | `c × 9 / 5 + 32` | 24 °C → 75.2 °F; vòng đi-về giữ nguyên 21.5 |
| kW → W | `kw × 1000` | 1.25 kW → 1250 W |

Sau khi đổi, giá trị phải qua `Capability.matches()` (kiểu, khoảng, bước). Vì thế nhiệt độ 40 °C trên điều hòa cấu hình 16–30 bị đánh **không hợp lệ**, không bị kẹp về 30.

Đơn vị nhiệt độ của climate lấy từ hệ đơn vị HA qua `get_config` (thêm vào chuỗi đồng bộ ở S2-07, nằm trong cùng deadline đồng bộ). Nếu không biết đơn vị, climate không ánh xạ nhiệt độ nào (`UNIT_UNKNOWN`), thay vì đoán là °C.

## 6. Chất lượng dữ liệu và kiểm tra

Các quy tắc chung, áp dụng cho mọi domain:

- **Bool và số tách biệt.** `True` không phải 1; `brightness: true` là `INVALID_REPORT`. `same_value` so sánh có kiểm kiểu.
- **Số phải hữu hạn.** `nan`, `inf`, `1e999` bị từ chối ở hai tầng: parser JSON (F20, `MALFORMED_JSON`) và mapper (chuỗi trạng thái của sensor).
- **Không kẹp.** Ngoài khoảng là không hợp lệ.
- **Không thay giá trị thiếu.** Không bao giờ dùng giá trị lệnh mong muốn để lấp chỗ thiếu.
- **`unknown` không phải false hay 0.** Kết nối `unknown`, không có giá trị.
- **Một attribute hỏng chỉ ảnh hưởng capability của nó.** Đèn có `brightness: 999` vẫn giữ `on_off` hợp lệ.

Mỗi vấn đề có hai tầng mã:

| Tầng | Ví dụ | Ra ngoài? |
|---|---|---|
| Lý do công khai (`QualityReason`) | `UNTRUSTED_REPORT`, `ASSUMED_REPORT`, `INVALID_REPORT`, `UNSUPPORTED_MAPPING` | Có, trong `quality_reason` của view |
| Chi tiết nội bộ cố định | `NOT_DIMMABLE`, `LOCK_JAMMED`, `UNIT_NOT_SUPPORTED`, `REVISION_CONFLICT` | Không; chỉ trong `EntityMapping` để chẩn đoán |

Không có chuỗi thô nào của HA (tên attribute, lỗi, context) đi vào DTO công khai.

## 7. Ví dụ đầu vào và đầu ra

**Đèn dimmable, có hồ sơ tin cậy đã duyệt, thay đổi trực tiếp:**

```json
{"entity_id": "light.living", "state": "on",
 "attributes": {"brightness": 128, "supported_color_modes": ["brightness"], "color_mode": "brightness"},
 "last_updated": "2026-12-06T08:00:20+00:00", "context": {"id": "ctx-light.living-20"}}
```

Kết quả gửi cho `ControlService`:

| Báo cáo | Nội dung chính |
|---|---|
| Trạng thái | `connectivity=online`, `connectivity_at`= thời điểm backend nhận, `evidence=untrusted`, không có giá trị |
| Giá trị `on_off` | `values={on_off: true}`, `observed_at=08:00:20` (revision HA), `correlation_id=ctx-light.living-20`, `evidence=reported`, `profile_revision=p-dev-light#1`, `fresh=true` |
| Giá trị `brightness` | `values={brightness: 50}`, cùng metadata |

Trình duyệt thấy `on_off` = `true`, trạng thái `confirmed`, bằng chứng `reported`.

**Cùng đèn, không có hồ sơ:** báo cáo giá trị không được gửi; thay vào đó `unverified={on_off: UNTRUSTED_REPORT, brightness: UNTRUSTED_REPORT}`. Trình duyệt thấy giá trị trống (hoặc giá trị tin cậy cũ), trạng thái `unknown`, `quality_reason=UNTRUSTED_REPORT`.

**Cảm biến năng lượng:** `{"state": "12", "attributes": {"device_class": "energy", "unit_of_measurement": "kWh"}}` trên capability `power` → không có giá trị, `UNSUPPORTED_MAPPING / UNIT_NOT_SUPPORTED`.

**Khóa đang kẹt:** `{"state": "jammed"}` → không có giá trị, `INVALID_REPORT / LOCK_JAMMED`. Giá trị an toàn và phân loại `SECURITY` của capability giữ nguyên.

## 8. Revision, tombstone và snapshot

`HaStateLedger` (sửa ở F17) giữ revision mới nhất của từng entity trong epoch hiện tại:

| Trường hợp | Kết quả (`LedgerOutcome`) | Sink làm gì |
|---|---|---|
| `last_updated` mới hơn | `APPLIED` | báo trạng thái + giá trị **đã đổi** |
| Cũ hơn | `OLDER` | không gì |
| Bằng nhau, cùng nội dung | `DUPLICATE` | không gì |
| Bằng nhau, khác nội dung | `CONFLICT` | đánh mọi capability `INVALID_REPORT / REVISION_CONFLICT`, không chọn bên nào |
| `new_state: null` | `REMOVED` | thiết bị `offline / ENTITY_REMOVED`; watermark xóa tăng đơn điệu |
| State không mới hơn watermark xóa | `OLDER` | không hồi sinh entity |
| Epoch khác | bỏ qua | không ghi |

Entity, tombstone và xung đột đều có trần. Vượt trần thì **kết thúc epoch** (`BUFFER_OVERFLOW`) và đồng bộ lại từ snapshot mới, chứ không xóa watermark (xóa watermark sẽ cho phép trạng thái cũ hồi sinh entity đã gỡ).

```mermaid
sequenceDiagram
    participant HA as HA (socket)
    participant C as HaSession
    participant L as HaMappingSink / Ledger
    participant CS as ControlService
    C->>HA: subscribe_events(state_changed)
    HA-->>C: result ok (đăng ký trước)
    C->>HA: get_states
    HA-->>C: event light.living @08:00:30 (seq 3)
    Note over C: giữ trong buffer đồng bộ
    HA-->>C: result get_states (seq 2, receipt đóng ngay khi nhận)
    C->>HA: get_config (đơn vị nhiệt độ)
    HA-->>C: result
    C->>L: apply_snapshot(snapshot + buffered)
    L->>L: reset epoch, merge buffer theo last_updated
    L->>CS: báo trạng thái mỗi device (online/offline/unknown), KHÔNG có giá trị
    Note over L,CS: entity thiếu → offline ENTITY_MISSING, gateway DEGRADED
    HA-->>C: event sensor.temp new_state=null @08:01
    C->>L: apply_change
    L->>CS: offline ENTITY_REMOVED (watermark 08:01)
    HA-->>C: event sensor.temp @08:00:50 (cũ hơn watermark)
    C->>L: apply_change
    Note over L: OLDER — không hồi sinh
```

**Vì sao snapshot không mang giá trị.** Snapshot sau khi khởi động hoặc kết nối lại cho biết trạng thái *hiện có* của HA, nhưng `last_updated` của nó có thể đã cách đây hàng giờ. Đưa nó vào như quan sát mới sẽ biến thời điểm lịch sử thành hiện tại (vi phạm R3). Vì vậy snapshot chỉ khôi phục kết nối và đánh dấu chất lượng. Giá trị chỉ được nhận từ một thay đổi trực tiếp sau đó, có hồ sơ tin cậy. Hệ quả có chủ đích: sau khi khởi động lại, capability hiển thị `unknown` cho tới khi thiết bị báo lại.

## 9. Kết nối khác với độ tươi

Sáu khái niệm khác nhau:

| Khái niệm | Nguồn | Ví dụ |
|---|---|---|
| Kết nối gateway (transport) | `GatewayLifecycle` | `READY`, `BACKOFF` |
| Kết nối entity | `state` = `unavailable`/`unknown`, tombstone, thiếu trong snapshot | `offline` |
| Capability có dùng được | issue của mapper | `UNSUPPORTED_MAPPING` |
| Chất lượng quan sát | hồ sơ + `assumed_state` | `reported`, `untrusted`, `assumed` |
| Độ tươi quan sát | `observed_at` (revision HA) + `max_age_s` | nhiệt độ cũ quá 900 s → `stale` |
| Mốc kết nối của backend | `connectivity_at` (thời điểm backend nhận) | dùng để so mới/cũ của trạng thái kết nối |

**`DEGRADED`** nghĩa là transport đã đồng bộ nhưng có entity hoặc capability đã cấu hình đang không dùng được. Gateway tính lại trạng thái sau mỗi thay đổi; khi entity bị thiếu xuất hiện trở lại, gateway về `READY` (đã test qua socket giả).

**Thời gian tham chiếu:**

- `last_changed`: lúc `state` đổi (không dùng cho thứ tự).
- `last_updated`: lúc state hoặc attribute đổi; là **watermark thứ tự** của entity và là `observed_at` của giá trị thay đổi.
- `last_reported`: **chưa dùng**. Ngữ nghĩa của nó trong phiên bản HA được chọn chưa được xác nhận; để dành cho Level B.
- Thời điểm nhận của backend (`received_at`, `received_mono`, `received_seq`): đóng ngay sau `recv()` (F19); dùng cho `connectivity_at`, **không** phải thời điểm quan sát vật lý.

Hệ quả cụ thể (đều có test):

- Pin thay đổi không làm mới nhiệt độ.
- Độ sáng thay đổi không làm mới `on_off`.
- Giá trị lặp lại không tạo quan sát mới (không kéo dài `max_age_s`).
- Kết nối lại giữ `observed_at` cũ, không đổi thành "bây giờ".

## 10. Metadata và dòng dõi dữ liệu

Mỗi giá trị tin cậy mang theo dòng dõi (lineage) từ entity thô tới quan sát nội bộ:

| Trường | Từ đâu | Dùng để |
|---|---|---|
| `device_id` | cấu hình (`external_ref` → device) | phạm vi |
| `observed_at` | `last_updated` của revision | độ tươi, thứ tự |
| `connectivity_at` | thời điểm backend nhận | so sánh trạng thái kết nối |
| `correlation_id` | `context.id` của HA | S2-08 đối chiếu kết quả lệnh |
| `epoch` | epoch kết nối | loại báo cáo của kết nối cũ |
| `evidence` | `reported` / `untrusted` / `assumed` | hiển thị và quyền xác minh |
| `profile_revision` | `profile_id#revision` | biết hồ sơ nào đã cho phép tin |

`context.id` chỉ đi tới `Observation.correlation_id` bên trong backend, không vào DTO công khai (đã test).

## 11. Hồ sơ tin cậy và chất lượng bằng chứng

Một hồ sơ (`ReliabilityProfile`) gắn với danh tính chính xác qua `ProfileFingerprint`:

| Trường | Ý nghĩa |
|---|---|
| `gateway_id`, `entity_id` | phạm vi gateway và entity |
| `manufacturer`, `model` | phải khớp cấu hình device |
| `firmware`, `integration`, `integration_version` | tùy chọn; nếu yêu cầu mà không quan sát được thì **không khớp** |
| `ha_version` | phải khớp phiên bản HA thật nhận được lúc xác thực |
| `mapping_version` | phải khớp `MAPPING_VERSION = "s2-07.1"` |
| `capabilities`, `evidence` (`state_change`) | capability nào, ngữ nghĩa bằng chứng nào |
| `revision`, `status`, `scope` | phiên bản, trạng thái duyệt, phạm vi |

Trạng thái: `untrusted` → `controlled_validation` → `evidence_review` → `approved`, hoặc `invalidated`. Chỉ `approved` cho phép tin. Hồ sơ `approved` cần `approved_by` và `approved_on`; hồ sơ `pilot` đã duyệt cần thêm `qualification_ref` (tham chiếu kiểm định vật lý).

Phạm vi theo môi trường:

| Môi trường | Phạm vi được nạp |
|---|---|
| `test` | test, lab, pilot |
| `local`, `staging` | lab, pilot |
| `production` | chỉ pilot |

Hồ sơ không được phép trong môi trường hiện tại làm ứng dụng **từ chối khởi động** (`StartupError`), không bị bỏ qua lặng lẽ. Hồ sơ được người vận hành quản lý trong file JSON (`SMARTHOME_HA_PROFILES_FILE`, tối đa 1 MiB, 1000 hồ sơ); không có giao diện, không có bảng database mới. Không có cơ chế tự duyệt dựa trên request thành công hay kết quả lệnh lặp lại.

```mermaid
flowchart TD
    E["Revision entity mới"] --> AS{"assumed_state<br/>khác False?"}
    AS -- có --> A["unverified: ASSUMED_REPORT<br/>evidence=assumed"]
    AS -- không --> P{"Hồ sơ approved khớp<br/>gateway, entity, model,<br/>HA version, mapping version?"}
    P -- không --> U["unverified: UNTRUSTED_REPORT"]
    P -- có --> T["values + evidence=reported<br/>profile_revision=pid#rev"]
    T --> CS["ControlService:<br/>so profile_revision với registry"]
    CS -->|khớp| OK["confirmed, đủ điều kiện xác minh lệnh"]
    INV["Người vận hành đổi/gỡ hồ sơ<br/>set_reliability_profiles()"] --> I["_invalidate(device):<br/>tăng generation, bỏ candidate,<br/>phát device.view mới"]
    I --> D["Hiển thị unknown, giữ giá trị cuối,<br/>báo cáo mang revision cũ không còn được tin"]
```

`assumed_state=true` luôn chặn tin cậy. `assumed_state=false` hoặc vắng mặt **không** tự nó tạo ra tin cậy; vẫn cần hồ sơ (đều có test).

## 12. Đường đi tới trình duyệt

```mermaid
sequenceDiagram
    participant HA as Mock HA (loopback)
    participant GW as HomeAssistantGateway
    participant S as HaMappingSink
    participant CS as ControlService
    participant SS as StateStore
    participant HUB as EventHub
    participant B as Trình duyệt (WebSocket)
    HA-->>GW: state_changed light.living on, brightness 255
    GW->>S: apply_change (hàng đợi báo cáo riêng)
    S->>S: ledger APPLIED, map_entity, resolve profile
    S->>GW: _emit(StateReport trạng thái)
    GW->>CS: on_report(gateway_id=ha-main)
    S->>GW: _emit(StateReport giá trị, evidence=reported)
    GW->>CS: on_report
    CS->>SS: apply(..., infer_connectivity=False)
    CS->>HUB: capture device.view
    HUB-->>B: sự kiện device.view (DTO công khai tối thiểu)
```

Test `test_live_change_reaches_control_service_as_a_trusted_observation` chạy đúng chuỗi này qua socket loopback thật và kiểm DTO phát ra không chứa attribute thô hay context id.

## 13. Ánh xạ khác với gửi lệnh thật

| | S2-07 (đã làm) | S2-08 (chưa làm) |
|---|---|---|
| Biết service nào ứng với capability | Có (`ServiceDescriptor`) | Dùng lại |
| Kiểm giá trị trước khi gửi | Có (`descriptor.call`) | Dùng lại |
| Gửi `call_service` thật | **Không** | Có, qua `ControlService` |
| Đối chiếu kết quả, outcome-unknown | Không | Có |
| `commands_enabled` | `False` | Bật theo từng capability có mapping + hồ sơ hợp lệ |

`HomeAssistantGateway.send` vẫn trả `HA_COMMAND_NOT_MAPPED` (đã test). REST vẫn là đường lệnh duy nhất; lưu bền trước tác động thiết bị, xác thực, RBAC, xác nhận của chủ nhà cho lệnh nhạy cảm, không tự gửi lại, không coi ACK là thành công: đều giữ nguyên.

## 14. F17–F20: tái hiện, sửa và bằng chứng

Mỗi finding được tái hiện trên mã nguồn main cũ (`3b210b3`) trước khi sửa.

| Finding | Mức | Tái hiện trên main cũ | Sửa | Test |
|---|---|---|---|---|
| F17 — tombstone và sổ ghi có trần | MEDIUM | Tombstone cũ hạ watermark từ 08:00:30 xuống 08:00:10; từ điển tombstone không có trần | Watermark xóa đơn điệu; từ chối tombstone cũ và hồi sinh cũ; trần cho entity, tombstone, xung đột; vượt trần → kết thúc epoch | 6 test `test_f17_*` |
| F18 — deadline tuyệt đối | MEDIUM | Request timeout 0,5 s vẫn thành công sau 0,62 s (gửi chậm + chờ trả lời mỗi bên một timeout) | Một deadline monotonic chung cho gửi, chờ trả lời và xử lý đồng bộ; hết thời gian thì không gửi; không gửi lại | 4 test `test_f18_*` |
| F19 — metadata nhận | HIGH | Thời điểm nhận của kết quả bị lấy lúc xử lý, sau khi đã có sự kiện đến sau | `Receipt(seq, at, mono)` đóng ngay sau `recv()`, đi cùng result, snapshot và sự kiện | 2 test unit + 1 test socket (`test_snapshot_receipt_orders_before_events_received_after_it`) |
| F20 — thiếu khác null | MEDIUM | Thiếu `new_state` bị coi là tombstone; `NaN` được chấp nhận | Thiếu/sai dạng → `INVALID_EVENT`; `NaN`, `Infinity`, `1e999` → `MALFORMED_JSON`; mapper kiểm số hữu hạn | 1 test + 1 test 4 tham số `test_f20_*`, cộng các test sensor |

File test: `tests/unit/test_s2_ha_ledger_findings.py` (17 test).

## 15. F2 và F3: phần đã làm, phần còn lại

**F2 — kết nối:**

| Đã làm trong S2-07 | Còn cho S2-09 |
|---|---|
| `StateStore.apply(..., infer_connectivity=False)` khi báo cáo có `connectivity_at` riêng: giá trị không suy ra online | Kiểm đầu-cuối mất kết nối và kết nối lại nhiều lần với HA thật |
| Báo cáo giá trị cũ không ghi đè trạng thái offline mới hơn (test `test_f2_stale_value_report_never_sets_online_over_newer_offline`) | Đối chiếu lệnh bị gián đoạn với trạng thái sau khi kết nối lại |
| Entity `unavailable`/gỡ/thiếu → offline, không ảnh hưởng entity khác | Đo thời gian phát hiện offline |
| Snapshot kết nối lại khôi phục kết nối, giữ `observed_at` cũ | |
| `EventHub.mark_unavailable` không bị dùng cho thiết bị offline thường | |

**F3 — hồ sơ:**

| Đã làm trong S2-07 | Còn cho S2-09 |
|---|---|
| Registry có phiên bản, mặc định không tin, cô lập phạm vi test/lab/pilot | Thay hồ sơ khi đang chạy mà không khởi động lại (hiện nạp lúc khởi động) |
| `set_reliability_profiles` vô hiệu hóa thiết bị có hồ sơ đổi/gỡ: tăng generation, bỏ candidate xác minh, phát `device.view` mới | Kiểm vòng đời hồ sơ qua kết nối lại với HA thật |
| Báo cáo mang revision hồ sơ cũ không còn được tin | Quy trình duyệt hồ sơ pilot với kiểm định vật lý (Level C) |

## 16. Khái niệm quản trị dữ liệu được minh họa

| Khái niệm | Trong mã nguồn |
|---|---|
| Nguồn sự thật duy nhất | Cấu hình device ở PostgreSQL; mapper không tạo hay sửa capability |
| Chất lượng dữ liệu | Kiểm kiểu, số hữu hạn, khoảng, bước; mã `INVALID_REPORT` |
| Chuẩn hóa | Đơn vị nội bộ cố định (°C, W, %) |
| Dòng dõi | `observed_at`, `correlation_id`, `profile_revision`, `epoch` |
| Độ tươi | `observed_at` + `max_age_s`; không làm mới giả |
| Phân loại mức tin | `reported` / `untrusted` / `assumed`, có lý do công khai |
| Tối thiểu hóa dữ liệu | DTO công khai không mang attribute thô, context, tên entity |
| Kiểm soát thay đổi | Hồ sơ có `revision`, người duyệt, ngày duyệt; đổi hồ sơ làm mất tin cậy ngay |

## 17. File, lớp và test

| File | Nội dung chính |
|---|---|
| `src/smarthome/gateway/ha/mapping.py` | `map_entity`, 8 hàm domain, `EntityMapping`, `ServiceDescriptor`, `ALLOWED_SERVICES`, các hàm đổi đơn vị |
| `src/smarthome/gateway/ha/profiles.py` | `ReliabilityProfile`, `ProfileFingerprint`, `ProfileRegistry`, `load_profiles`, `MAPPING_VERSION` |
| `src/smarthome/gateway/ha/sink.py` | `HaMappingSink` (snapshot, thay đổi, tin cậy, cô lập) |
| `src/smarthome/gateway/ha/gateway.py` | `HaStateLedger` (F17), `_emit`, tính lại READY/DEGRADED, deadline đồng bộ (F18) |
| `src/smarthome/gateway/ha/protocol.py`, `client.py` | `Receipt` (F19), parse chặt (F20), `get_temperature_unit` |
| `src/smarthome/gateway/base.py` | `StateReport.unverified` |
| `src/smarthome/domain/state.py` | `quality_reasons`, `infer_connectivity` |
| `src/smarthome/control/execution.py` | `_apply_unverified`, `set_reliability_profiles`, `QUALITY_REASONS` |
| `src/smarthome/bootstrap.py`, `gateway/factory.py`, `core/config.py` | nạp hồ sơ, `SMARTHOME_HA_PROFILES_FILE`, gắn sink vào gateway |

| Test | Số test | Phủ |
|---|---|---|
| `tests/unit/test_s2_ha_mapping.py` | 87 (kể cả tham số) | 8 domain: hỗ trợ, không hỗ trợ, thiếu, sai dạng, unknown/unavailable, biên đổi đơn vị, lệch cấu hình, descriptor |
| `tests/unit/test_s2_ha_sink.py` | 26 | snapshot, độ tươi, tin cậy, `assumed_state`, fingerprint, phạm vi, F2, F3, xung đột, tombstone, epoch cũ, cô lập, rò rỉ dữ liệu, từ chối lệnh, file hồ sơ |
| `tests/integration/test_s2_ha_mapping_e2e.py` | 5 | socket loopback → client → sink → `ControlService`; DEGRADED→READY; thứ tự receipt; °F qua `get_config`; 8 domain trong một snapshot |
| `tests/unit/test_s2_ha_ledger_findings.py` | 17 | F17–F20 |
| `tests/integration/ha_home.py` | fixture | nhà HA tổng hợp, builder entity và hồ sơ |

## 18. Giới hạn và rủi ro còn lại

- **Chưa có HA thật.** Attribute, `supported_features` và thứ tự sự kiện của integration thật có thể khác fixture. Cần Level B.
- **Sau khởi động lại, giá trị hiển thị `unknown`** cho tới khi thiết bị báo thay đổi. Cảm biến ít thay đổi có thể ở `unknown` lâu. Đây là lựa chọn bảo thủ có chủ đích theo R3.
- **Lệch đồng hồ HA và backend.** `observed_at` là giờ HA; `ControlService` bỏ giá trị cũ hơn mốc vô hiệu hóa (giờ backend). Lệch đồng hồ lớn có thể làm mất vài thay đổi đầu tiên sau khi kết nối lại.
- **Xung đột cùng `last_updated`** giữ capability ở `INVALID_REPORT` tới revision mới hơn hoặc epoch sau; không ép kết nối lại.
- **Firmware và integration chưa quan sát được**, nên hồ sơ yêu cầu chúng không bao giờ khớp.
- **Hồ sơ nạp lúc khởi động.** Thay file cần khởi động lại; `set_reliability_profiles` đã có nhưng chưa có đường gọi khi đang chạy.
- **`last_reported`** chưa dùng.
- **Vấn đề kết nối vẫn vô hiệu hóa cả thiết bị** (hành vi cũ của `_invalidate`), không theo từng capability.

## 19. Câu hỏi tự kiểm tra và bài tập

**Câu hỏi:**

1. Vì sao đèn có `brightness: 1` (thang 0–255) bị đánh `INVALID_REPORT` thay vì hiển thị 1 %?
2. Vì sao snapshot sau khi kết nối lại không được gửi kèm giá trị, dù HA đang báo `on`?
3. `assumed_state: false` có đủ để tin một báo cáo không? Cần thêm gì?
4. Tombstone `new_state: null` lúc 08:01 đến sau state lúc 08:00:50. Ledger xử lý thế nào, và vì sao không được xóa watermark khi đầy?
5. Pin của cảm biến nhiệt độ đổi từ 80 xuống 79. `observed_at` của nhiệt độ có đổi không? Vì sao điều này quan trọng với `max_age_s`?
6. Khác nhau giữa `connectivity_at` và `observed_at` là gì? Một báo cáo giá trị cũ có thể làm thiết bị "online" lại không?
7. Vì sao `kWh` không bao giờ được ánh xạ thành `power`?
8. Người vận hành nâng hồ sơ từ revision 1 lên 2. Điều gì xảy ra với giá trị đang hiển thị và với lệnh đang chờ xác minh?

**Bài tập:**

1. *Chuẩn hóa.* Trong `test_s2_ha_mapping.py`, thêm ca sensor `power` với `"0.0005"` kW. Giá trị W là bao nhiêu? Nó có qua `Capability.matches()` với bước của capability không?
2. *Đổi đơn vị.* Viết test climate °F với `target_temp_step: 1` (°F). Vì sao descriptor bị chặn `SETPOINT_STEP_TOO_COARSE` khi capability cấu hình bước 0,5 °C?
3. *Độ tươi.* Trong `test_s2_ha_sink.py`, gửi ba revision độ sáng liên tiếp rồi kiểm `observed_at` của `on_off` không đổi. Sau đó đổi state sang `off` và kiểm lại.
4. *Dòng dõi.* Từ một `StateReport` giá trị, lần ngược về revision HA: `observed_at` lấy từ đâu, `correlation_id` lấy từ đâu, `profile_revision` cho biết gì?
5. *Chất lượng dữ liệu.* Tạo entity lock có `state: "locked"` và `code_format`. Liệt kê giá trị, descriptor và `write_blocks`; giải thích vì sao không gửi PIN.
6. *Quản trị hồ sơ.* Viết file JSON một hồ sơ `lab` đã duyệt, nạp bằng `load_profiles(..., environment="production")`. Thông báo lỗi là gì, và vì sao lỗi này phải chặn khởi động?

## 20. Bàn giao cho S2-08

- **Người nhận:** IoT/Backend; Security tham gia khi bật lệnh cho capability `SECURITY` hoặc `HIGH_POWER`.
- **Hợp đồng giữ nguyên:** `HaMappingSink.descriptor(device_id, kind)`, `ServiceDescriptor.call()`, `ALLOWED_SERVICES`, `StateReport.unverified`, `ProfileRegistry.approved()`, `Observation.correlation_id` (= HA `context.id`).
- **Việc cần làm:**
  - Bật `commands_enabled` theo từng capability chỉ khi có descriptor và hồ sơ đã duyệt.
  - `send()` dùng descriptor qua `HaSession.call_service` với deadline dispatch hiện có; ACK chỉ là context id, không phải thành công.
  - Xác minh bằng báo cáo giá trị tin cậy có `correlation_id` khớp hoặc thay đổi trạng thái sau lệnh; outcome-unknown khi hết hạn.
  - Không bao giờ gửi lại tự động.
- **Sau đó:** S2-09 hoàn tất F2/F3 đầu-cuối; Level B theo `docs/08_quality_assurance/S2-06_HA_LEVEL_B_LAB_PLAN.md` khi có lab được giao.
