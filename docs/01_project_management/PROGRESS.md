# Báo cáo tiến độ

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../03_architecture/SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Chỉ phê duyệt thiết kế, chưa triển khai hoặc nghiệm thu Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. Implementation readiness chờ phê duyệt PR quản trị repository sau PR #3; không tự merge hoặc bắt đầu code.

> **Tóm tắt (2026-11-24).** Sprint 1 xong: cấu hình nhà lưu trong PostgreSQL, đăng nhập thật (phiên, CSRF, Argon2id), RBAC động
> theo nhà, 456 test đạt với Postgres bắt buộc. **Chưa** có web UI, 3D, Home Assistant, thiết bị thật; Argon2id chưa đo trên
> máy đích. Docker build và runtime đã kiểm trong CI và trên máy dev. **Cập nhật 2026-12-04:** Sprint 2 (P0-08/P0-09) đã có
> [bộ thiết kế đã duyệt D1–D7](../03_architecture/SPRINT2_DESIGN_REVIEW.md), chưa triển khai/kiểm thử/nghiệm thu tính năng; P0 giữ **7/18**.

## 1. Tóm tắt điều hành

| Câu hỏi | Trả lời |
|---|---|
| ✅ **Đã xong** | P0-01 … P0-07 (mô hình thiết bị, policy, execution, simulator, REST API, lưu bền gồm cấu hình nhà, đăng nhập và RBAC); 2 vòng hardening; tiêu chuẩn Visual-first; Sprint 1 ([nghiệm thu](../08_quality_assurance/SPRINT1_ACCEPTANCE.md)) |
| 🔧 **Đang làm** | Review thiết kế Sprint 2; [hai LLD, kế hoạch và AC](../03_architecture/SPRINT2_DESIGN_REVIEW.md) đã lập, chờ chủ dự án duyệt |
| 📋 **Còn lại** | 11 task P0 chưa làm (P0-08 … P0-18) |
| ⚠️ **Blocker / rủi ro** | Không còn Critical. High: Argon2id chưa đo trên máy đích (PENDING TARGET HARDWARE); chưa có TLS và topology production (P0-17). Cần thông tin Home Assistant và thiết bị pilot cho P0-09 |
| ➡️ **Tiếp theo** | Quyết định D1…D5 và ADR 0007/0009, sau đó triển khai S2-01…12; chưa bắt đầu production code |

### Tiến độ P0

```
Đạt       ███████░░░░░░░░░░░  7 / 18  (39 %)
Một phần  ░░░░░░░░░░░░░░░░░░  0 / 18
```
*Hình 1. Phương pháp: số task P0 đạt **mọi** tiêu chí nghiệm thu có test, chia tổng 18 task trong [ROADMAP.md](ROADMAP.md).*

### Ma trận trạng thái task

| Khu vực | Task |
|---|---|
| Điều khiển | ✅ 01 Capability · ✅ 02 Policy · ✅ 03 Execution · ✅ 04 Simulator · ✅ 05 REST API · ⏳ 14 Scene |
| Dữ liệu | ✅ 06 Postgres (lệnh, audit, cấu hình nhà) · ⏳ 10 Import cấu hình nhà |
| Danh tính, realtime | ✅ 07 Đăng nhập, RBAC · ⏳ 08 WebSocket |
| IoT | ⏳ 09 Home Assistant |
| Giao diện | ⏳ 11 Web app · ⏳ 12 3D view · ⏳ 13 Sửa vị trí 3D |
| AI | ⏳ 15 AI Agent |
| Vận hành | ⏳ 16 Observability · ⏳ 17 Triển khai local · ⏳ 18 Pilot |

*Hình 2. ✅ đạt · 🟡 một phần · ⏳ chưa làm. Ký hiệu luôn đi kèm chữ ở chú thích này.*

### Mốc đã đạt

```mermaid
timeline
    title Mốc trên main, 2026-11-23
    d9b67ff : Repo public, baseline sạch : Đường điều khiển nền P0-01 … P0-05
    27d13f0 : Hardening vòng 1 : ISSUE-01 … ISSUE-04
    a0e09e4 : Hardening vòng 2 : GAP-A … GAP-E
```
*Hình 3. Chỉ ghi mốc đã có commit. Chưa có lịch cho các task tiếp theo nên không vẽ Gantt.*

### Kết quả test và CI

| Commit | Test đạt (có Postgres) | | CI GitHub |
|---|---|---|---|
| `d9b67ff` | 79 | `████████████` | ✅ success |
| `27d13f0` | 127 | `███████████████████` | ✅ success |
| `a0e09e4` | 136 | `████████████████████` | ✅ success |
| `72ee113` | 188 | `███████████████████████████` | ✅ success |

*Hình 4. 0 test lỗi, 0 bỏ qua trên CI ở mọi commit. Từ `72ee113` gồm cả 52–53 test tài liệu. Nguồn: `python -m pytest -q`
trên máy và log của `gh run view`. Số test hiện tại (456, gồm 83 test tài liệu) và kết quả render Mermaid: xem IMPLEMENTATION_LOG.*

### Rủi ro

| Mức | Rủi ro chính |
|---|---|
| ⛔ Critical | Không có |
| 🔴 High | Argon2id chưa đo trên máy đích; chưa có TLS; Compose dev chưa có Postgres (P0-17); chưa có Home Assistant và chưa kiểm thiết bị thật |
| 🟠 Medium | Audit có thể thiếu khi DB gián đoạn; xác minh `state_match` phụ thuộc đồng hồ; rate limit chỉ cho đăng nhập |
| 🟡 Low | Lệnh chờ hết hạn nằm trong bộ nhớ |

*Hình 5. Ma trận đầy đủ theo khu vực: [SECURITY_AND_SAFETY.md §7](../09_security_and_governance/SECURITY_AND_SAFETY.md#7-rủi-ro-còn-mở).*

## 2. Chi tiết kỹ thuật

| Cần tra | Ở đâu |
|---|---|
| Từng thay đổi, file, lệnh kiểm chứng | [IMPLEMENTATION_LOG.md](IMPLEMENTATION_LOG.md) |
| Phân tích lỗi, thiết kế sửa, rollback | [HARDENING_2026-11.md](../09_security_and_governance/HARDENING_2026-11.md) |
| Tiêu chí nghiệm thu từng task | [ROADMAP.md](ROADMAP.md) |
| Phân bố test, cách chạy test Postgres | [TESTING_STRATEGY.md](../08_quality_assurance/TESTING_STRATEGY.md) |
| Tiêu chuẩn tài liệu và giao diện | [VISUAL_DESIGN_STANDARD.md](../04_ui_ux_and_frontend/VISUAL_DESIGN_STANDARD.md) |
| Thiết kế Sprint 2 và quality gates thực tế | [SPRINT2_DESIGN_REVIEW.md](../03_architecture/SPRINT2_DESIGN_REVIEW.md) |
| Tiêu chí Sprint 2 chưa triển khai và hardware pending | [SPRINT2_ACCEPTANCE.md](../08_quality_assurance/SPRINT2_ACCEPTANCE.md) |

Lệnh tái tạo số liệu:

```powershell
python -m pytest -q
```

```powershell
gh run list --repo nguyenquangtiep/smart-home-future --branch main
```

## S2-01 — cập nhật thực thi

**Cập nhật S2-01 — 2026-12-04:** Đã triển khai hợp đồng sự kiện bất biến, evidence gate, candidate/epoch/generation, capture sink và preload command có giới hạn. Chưa có hub, WebSocket endpoint hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending. AGENTS.md là quy trình tự chủ hiện hành; các yêu cầu duyệt thủ công thường lệ trước đây chỉ còn giá trị lịch sử, không chặn công việc đã được giao.

[Hồ sơ source, luồng dữ liệu, test và bàn giao](../05_backend/S2-01_EVIDENCE_EVENTS.md). FR-02/03/08 và NFR-03/04/07 có bằng chứng thành phần qua AC-08-1/2/3/4/9 và AC-09-1/4/5/6/8; chưa đóng toàn bộ yêu cầu. Query PG không đổi schema; không có migration, auth hay endpoint mới.

## S2-02 — cập nhật thực thi

**Cập nhật S2-02 — 2026-12-04:** Đã triển khai projection theo nhà, Event Hub có giới hạn (attach nguyên tử, queue count/byte/in-flight, quota, reset stream khi mất capture, hydrate từ preload có giới hạn, stale timer, hết hạn xác nhận, vòng đời cảnh báo). Chưa có WebSocket route/auth (S2-03/04) hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

[Hồ sơ source, luồng dữ liệu, test và bàn giao](../05_backend/S2-02_REALTIME_EVENT_HUB.md). AC-08-2/3/4/6/9/10 có thêm bằng chứng thành phần (projection, attach, queue, cleanup); AC-08-1/5/7/8/11 còn chờ transport/auth. Không có migration, dependency, endpoint hay thay đổi REST. Finding F1 của review S2-01 đã xử lý; F2/F3 chuyển thành regression bắt buộc cho S2-07/S2-09.

## S2-03 — cập nhật thực thi

**Cập nhật S2-03 — 2026-12-06:** Đã triển khai cổng xác thực/cấp quyền WebSocket (`api/ws_security.py`): dispatch `HTTPConnection` default-deny, Origin/subprotocol, phiên và membership trước accept, lease 15/30 s đơn điệu, kiểm lại không touch, hook thu hồi sau commit, worker kiểm lại có trần. Đã sửa F4 (race xác nhận/hết hạn), F5 (trần projection), F6 (sức khỏe lưu trữ); F7 là hợp đồng cho S2-04. Chưa có route stream sản xuất/transport. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

[Hồ sơ source, sơ đồ, test và bàn giao](../05_backend/S2-03_WEBSOCKET_SECURITY.md). AC-08-7/8/11 có bằng chứng phần xác thực bằng fixture (TestClient, uvicorn thật, PostgreSQL thật); phần transport S2-04 và đo S2-11 còn thiếu. S2-02 đã tích hợp (PR #7, main `73d672a`, CI main thành công, 620 test PostgreSQL).

## S2-04 — cập nhật thực thi

**Cập nhật S2-04 — 2026-12-06:** Đã triển khai endpoint stream sản xuất `/api/v1/homes/{home_id}/stream` (`api/routes/stream.py`): snapshot trước rồi sự kiện FIFO dạng JSON text frame; một sender, một receiver và hai bộ chờ đóng (quyền, subscription); timeout gửi 2 s; hủy lần gửi đang dở khi mất quyền (F7); giới hạn bắt tay 16 cùng lúc/5 s và 20 lần/phút/IP (tối đa 1.024 IP, TTL 120 s); biến `SMARTHOME_REALTIME_*` có kiểm tra khi khởi động; server production `smarthome.api.server` (websockets-sansio, ping 20 s/pong 10 s, tắt nén, inbound 4 KiB); harness client `realtime/client.py`. Sửa nền F8–F11: thu hồi trong lúc bắt tay, sức chứa authorization khi bắt tay đồng thời, kết quả kiểm lại muộn, kiểm lại người duyệt sau claim. Mã đóng 1008/1009/1011/1012/1013/4401 đã kiểm trên uvicorn thật; regression PostgreSQL cục bộ 815 passed. M-08-1/2/3 chưa đo; P0 vẫn **7/18**. S2-03 đã merge qua PR #8 (`67dea62`, CI main 47610782417, 712 test PostgreSQL).

[Hồ sơ source, sơ đồ, test và bàn giao](../05_backend/S2-04_WEBSOCKET_DELIVERY.md). Bằng chứng uvicorn là xác minh transport trên một máy, không thay đo LAN/máy đích (S2-11).

## S2-05 — cập nhật thực thi

**Cập nhật S2-05 — 2026-12-06:** Đã triển khai vòng đời gateway có quản lý (`gateway/lifecycle.py`): `ManagedGateway` (`start`/`wait_ready`/`stop`) tách khỏi `DeviceGateway`, state machine theo LLD P0-09 §3 không cho báo `READY` khi chưa qua `SNAPSHOTTING`; `GatewaySupervisor` dựng gateway theo `gateway_connections.kind` trong DB (không theo `SMARTHOME_DEVICE_GATEWAY`), không dựng/đọc secret/mở mạng cho gateway tắt, start tối đa 4 cùng lúc trong một ngân sách đồng bộ chung 30 s, chỉ cho gửi lệnh tới gateway `READY`/`DEGRADED` (`GATEWAY_UNAVAILABLE`), dừng mỗi gateway đúng một lần có hạn; resolver secret chính xác (`gateway/secrets.py`, chỉ `SMARTHOME_HA_TOKEN`, một secret một gateway); chính sách URL/host/mạng/TLS và hợp đồng pin địa chỉ cho S2-06 (`gateway/endpoint.py`); gateway HA hợp lệ vẫn fail-closed `ADAPTER_NOT_IMPLEMENTED`, không fallback simulator; simulator có vòng đời thật. F12 (rò CommandStore khi mở ConfigStore lỗi) và F13 (đóng kết nối dưới câu lệnh worker đang chạy, callback muộn mở lại kết nối) đã tái hiện bằng test trên code cũ và sửa bằng `AsyncExitStack` cùng đóng-khi-rảnh trong store PostgreSQL. Chưa có client giao thức HA, chưa thử HA thật hay phần cứng; P0 vẫn **7/18**.

[Hồ sơ source, sơ đồ, test và bàn giao](../07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md). Bằng chứng là Level A (cấu hình, gateway giả, PostgreSQL thật); không thay Level B/C.

## S2-06 — cập nhật thực thi

**Cập nhật S2-06 — 2026-12-06:** Đã triển khai client giao thức WebSocket của Home Assistant (`gateway/ha/`): mỗi lần kết nối phân giải và kiểm lại địa chỉ, tự mở socket tới IP đã kiểm, TLS kiểm theo tên host cấu hình, không proxy, không redirect, một deadline kết nối 5 s; xác thực `auth_required → auth → auth_ok` (5 s mỗi bước); một vòng nhận duy nhất với `RequestRegistry` theo epoch (id từ 1, tối đa 64); `subscribe_events` trước `get_states`, buffer sự kiện trong lúc đồng bộ, snapshot đã kiểm (≤ 5 000 entity) bàn giao cho sổ ghi trạng thái thô chưa đáng tin; hàng đợi báo cáo riêng (1 024 sự kiện, 4 MiB chung); ping 20 s/pong 10 s; backoff full jitter tối đa 60 s, ≤ 6 lần/phút, reset sau 60 s READY. F14 (đích plaintext phải đều là loopback), F15 (mọi task có chủ) và F16 (trạng thái `FAILED` cho lỗi nghiêm trọng lúc khởi động và lúc chạy) đã sửa. Gateway HA vẫn **không gửi lệnh** (`commands_enabled=False`) cho tới mapping S2-07; bằng chứng là Level A (server giả loopback, chứng chỉ tổng hợp); Level B/C chưa chạy; P0 vẫn **7/18**.

[Hồ sơ source, sơ đồ, test và bàn giao](../07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md). Bằng chứng Level A không thay Level B/C.

## S2-07 — cập nhật thực thi

**Cập nhật S2-07 — 2026-12-06:** Đã triển khai ánh xạ trạng thái Home Assistant (`gateway/ha/mapping.py`, `profiles.py`, `sink.py`): tập con an toàn của 8 domain trong LLD P0-09 §6; capability hiệu lực = đã cấu hình ∩ entity hỗ trợ ∩ mapper đã cài; kiểm kiểu chặt, số hữu hạn, không kẹp, đổi đơn vị tường minh (°F→°C, kW→W, độ sáng 0–255→%). Snapshot chỉ khôi phục kết nối, không tạo quan sát; chỉ giá trị thay đổi mới được báo, có `observed_at` = revision HA. Hồ sơ tin cậy mặc định không tin, `assumed_state=true` luôn chặn tin cậy, hồ sơ test không nạp được ngoài môi trường test. Đã sửa F17–F20 và phần mapping của F2/F3. `commands_enabled` vẫn `False` (dispatch là S2-08). Bằng chứng Level A.

[Hồ sơ ánh xạ, ma trận 8 domain, sơ đồ, test và bàn giao](../07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md). Bằng chứng Level A không thay Level B/C.

## Cập nhật S2-09 — 2026-12-07

S2-09 PARTIAL. P0 vẫn 7/18. Chi tiết: [S2-09](../07_iot_engineering/S2-09_HA_RECONNECT_RECOVERY.md).

## S2-10 (2026-12-07): PARTIAL

Trạng thái: **PARTIAL** (ngày 2026-12-07). Nhánh `feat/s2-10-integration-ha-lab` từ `main` `56607f2`. Gói A (củng cố Level A, ca quyền người phê duyệt trong HA) đã thực hiện. Gói B (lab Level B tái lập được) có mã và script, chưa chạy. Gói C (Level B trên HA thật) **BLOCKED**: Docker daemon không chạy trên máy hiện tại và chưa có môi trường lab được ủy quyền. Level C chờ phần cứng. P0 giữ 7/18. Chi tiết: [S2-10](../08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md).
