# Testing Strategy

> **Tóm tắt.** 456 test (266 unit, 182 integration, 8 eval); 134 test cần Postgres và **bắt buộc** chạy trong CI. Image
> Docker được build và chạy thử với PostgreSQL trong CI. Mọi
> sơ đồ Mermaid được render bằng renderer thật trong CI. Chỉ dùng simulator, không thử trên
> thiết bị thật.

Cập nhật nền 2026-11-24 (sau Sprint 1); bổ sung thiết kế kiểm thử Sprint 2 ngày 2026-12-04.
Số456 ở trên là baseline trước thêm tài liệu, không là kết quả tính năng Sprint 2.

## 1. Hiện có

| Tầng | Framework | Vị trí | Số test |
|---|---|---|---|
| Unit | pytest | `tests/unit/` | capability/state, policy, execution, agent mẫu |
| Integration (API) | pytest + FastAPI `TestClient` | `tests/integration/` | agent API, control API |
| Eval | pytest + runner | `tests/eval/`, `eval/` | 7 ca agent mẫu |
| Persistence | pytest + Postgres thật | `tests/integration/test_persistence.py`, `tests/conftest.py` | contract chạy trên store bộ nhớ và Postgres; migration; restart; đồng thời hai tiến trình |
| Tài liệu (tĩnh) | pytest | `tests/unit/test_docs.py` | 83 ca (tự sinh theo số tài liệu): file và anchor của link nội bộ, Mermaid hợp lệ và không có `;`, SVG là XML hợp lệ, có `viewBox`, `title`, `desc`, `lang` |
| Tài liệu (render thật) | mermaid-cli 11.17.1 | `scripts/render_mermaid.py` | Render từng khối Mermaid ra SVG; lỗi cú pháp làm CI đỏ; SVG lưu thành artifact `mermaid-svg` |
| Cấu hình nhà, môi trường | pytest + Postgres thật | `test_config_store.py`, `test_startup.py`, `tests/unit/test_environment_gate.py`, `test_home_config_validation.py`, `test_migrations_frozen.py` | Hợp đồng `HomeConfigStore` trên bộ nhớ và Postgres, khóa ngoại tổng hợp, đồng thời, khởi động, seed-demo, cổng môi trường |
| Đăng nhập, RBAC | pytest + Postgres thật, đồng hồ giả | `test_auth_service.py`, `test_auth_api.py`, `test_passwords.py`, `test_membership_source.py` | Phiên, throttle, CSRF, default-deny, cách ly nhà, ma trận quyền, RBAC động, last-owner, CLI |
| Đồng thời (Postgres thật) | pytest, mỗi request một kết nối | `test_login_rate_limit_concurrency.py`, `test_argon2_concurrency.py`, `test_login_cancellation.py`, `tests/unit/test_hasher_cancellation.py` | 20–40 lần đăng nhập cùng lúc: giới hạn email/IP đúng, người dùng đúng mật khẩu không bị khóa oan, `Retry-After`; số phép Argon2id chạy cùng lúc không vượt giới hạn, quá tải trả `503` không tính là sai; hủy task ở mọi bước không nhả capacity sớm, không xóa lần thử đã kiểm mật khẩu, không tạo phiên. Đồng bộ bằng `threading.Event`, `asyncio.Event` và trạng thái quan sát được, không dựa vào `sleep` |
| Docker | hadolint + `scripts/docker_smoke.sh` + `scripts/docker_smoke_cleanup_check.sh` (job `docker` trong CI) | `Dockerfile`, `docker-compose.yml`, `tests/unit/test_dockerfile.py` | Build, biến môi trường, non-root, fail-closed, migration, đăng nhập, CSRF, restart, healthcheck, Compose dev; dọn sạch container, volume, thư mục tạm khi thành công và khi lỗi giữa chừng |
| Hiệu năng (thủ công) | `scripts/bench_argon2.py` | — | Argon2id p50/p95 và độ trễ event loop; không phải test, không có ngưỡng |
| Tổng (2026-11-24) | | | **456 đạt, 0 lỗi, 0 bỏ qua** khi có Postgres; không có thì **322 đạt, 134 bỏ qua**. CI đặt `SMARTHOME_REQUIRE_POSTGRES=1` nên thiếu DB là **lỗi**, không bỏ qua |

Test async chạy bằng `asyncio.run` trong test đồng bộ, không cần plugin thêm. Test dùng simulator với độ trễ 20 ms và
timeout xác minh 0,2–0,3 s để nhanh.

Test Postgres cần `SMARTHOME_TEST_DATABASE_URL` trỏ tới server cho phép tạo database (mỗi test tạo và xóa một DB riêng).
CI chạy chúng với service container `postgres:16`.

Lệnh:

```powershell
python -m pytest
```

```powershell
ruff check .; ruff format --check .; python eval/scripts/run_eval.py
```

Render Mermaid giống CI (cần Node; `npm install -g @mermaid-js/mermaid-cli@11.17.1`):

```powershell
python scripts/render_mermaid.py --out mermaid-out
```

```mermaid
pie showData title Test theo khu vực (456)
    "Đường điều khiển và an toàn" : 81
    "Tài liệu" : 83
    "API" : 27
    "Agent mẫu và eval" : 18
    "Persistence (Postgres)" : 71
    "Đăng nhập và RBAC" : 102
    "Cấu hình và môi trường" : 74
```
*Hình 1. Phân bố test. Nguồn: `python -m pytest --collect-only -q`, 2026-11-24 (sau Sprint 1). Đường điều khiển và an
toàn = `test_capabilities_and_state`, `test_policy`, `test_execution`, `test_hardening`, `test_hardening_round2`,
`test_issue_repro`, `test_membership_source`; persistence = `test_persistence`, `test_config_store`, `test_startup`; đăng nhập = `test_auth_api`, `test_auth_service`, `test_passwords`, `test_login_rate_limit_concurrency`, `test_argon2_concurrency`, `test_login_cancellation`, `test_hasher_cancellation`; cấu hình và môi trường = `test_environment_gate`, `test_home_config_validation`, `test_migrations_frozen`, `test_dockerfile`; tài liệu = `test_docs`; API = `test_api`, `test_homes_api`; agent = `test_graph`, `test_tools`,
`tests/eval`.*

## 2. Kim tự tháp mục tiêu

| Tầng | Kiểm cái gì | Ghi chú |
|---|---|---|
| Unit | Policy, capability, máy trạng thái lệnh, ánh xạ HA → capability, conflict detection, mapping trạng thái → hiệu ứng 3D | Hàm thuần, không DB, không mạng |
| Integration | API + Postgres thật (**đã có**), WebSocket, auth, cô lập nhà | Postgres service container trong CI (**đã có**) |
| Simulation | Kịch bản lỗi bằng simulator: silent, error, offline, báo cáo đảo thứ tự, báo cáo trùng, lệnh đồng thời | Đã có một phần |
| Contract (HA) | Tin nhắn HA WebSocket ghi sẵn → `StateReport`; `call_service` đúng định dạng | P0-09 |
| HA dev instance | HA container với demo integration, chạy adapter thật | P0-09, chạy thủ công hoặc job CI riêng |
| E2E web | Playwright: dashboard, 3D bấm thiết bị, xác nhận | P0-11/12 |
| Eval agent | Dataset câu tiếng Việt → kế hoạch mong đợi; ca mơ hồ; ca injection; ca không có LLM | P0-15 |
| Hardware | Thiết bị thật **an toàn** (đèn, ổ cắm không tải), người thực hiện, theo checklist | P0-18 |
| Acceptance | Kịch bản pilot | §6 |

## 3. Bất biến bắt buộc có test

1. Không có `succeeded` khi chưa có báo cáo khớp. (**Đã có**)
2. Thiết bị im lặng → `timed_out`, giá trị hiển thị không đổi. (**Đã có**)
3. Người ngoài nhà không đọc/điều khiển được. (**Đã có**)
4. Hành động nhạy cảm không tới gateway khi chưa có owner xác nhận. (**Đã có**)
5. Automation không thực hiện hành động cần xác nhận. (**Đã có**)
6. Idempotency key không tạo lệnh thứ hai; khóa dùng lại với nội dung khác bị từ chối. (**Đã có**)
7. Khởi động lại không làm mất lệnh, lệnh đang chờ thành `interrupted`, không gửi lại. (**Đã có**)
8. Báo cáo cũ, sai thứ tự, hoặc mang correlation của lệnh khác không xác minh được lệnh. (**Đã có**)
9. Capability nguy hiểm thiếu cấu hình vẫn cần xác nhận (fail-closed). (**Đã có**)
10. Approval dùng một lần, có hạn, không dùng cho lệnh khác, kể cả giữa hai tiến trình. (**Đã có**)

## 4. Hiệu năng

Đo `created_at → dispatched_at → completed_at` của lệnh trong log (P0-16). Báo cáo p50/p95 theo loại thiết bị, điều kiện ghi
rõ (LAN, HA cục bộ, giao thức). Thêm phép đo "lệnh trực tiếp trong lúc agent đang gọi LLM" để kiểm NFR-02.

## 5. Không làm

- Không chạy test tự động trên thiết bị thật có rủi ro (khóa, bình nóng lạnh).
- Không mock để test "đạt" một chức năng chưa có.

### Kiểm thử Sprint 2 sau phê duyệt thiết kế

[LLD P0-08](../03_architecture/lld/P0-08_REALTIME_WEBSOCKET.md) và [LLD P0-09](../03_architecture/lld/P0-09_HOME_ASSISTANT.md) quy định contract/race/auth/load.
[Ma trận AC](SPRINT2_ACCEPTANCE.md) là nguồn chuẩn cho từng ca dương/âm/biên và evidence:

| Mức | Chứng minh | Không thay thế được |
|---|---|---|
| A | Mock protocol, fixture deterministic, simulator/PG regression, quality/correlation/queue tests | HA thật và trạng thái vật lý |
| B | HA WebSocket thật trong lab opt-in, non-admin, TLS, pinned stable patch/digest, demo entities và fault injection | Thiết bị vật lý, mạng nhà và cloud dependence từng model |
| C | Thiết bị thật an toàn, người quan sát, model/firmware/integration và phép đo vật lý riêng | Không suy rộng mọi thiết bị cùng loại; hazardous cần quy trình duyệt |

M-08 đo backend-receipt→client-parse, workload/clock error/percentiles/loss/loop/RSS rõ ở LLD08; M-09 ghi hardware pending.
Chưa code A/B/C, không PASS từ regression baseline. Kết quả quality gates **PR thiết kế** đặt tại [review](../03_architecture/SPRINT2_DESIGN_REVIEW.md).

## 6. Acceptance pilot (P0-18)

1. Đăng nhập owner và member trên hai máy.
2. Bấm đèn trên mô hình 3D: đèn thật bật, mô hình chuyển "đang chờ" → sáng sau xác nhận.
3. Rút điện một thiết bị: mô hình hiện mất kết nối trong ≤ 60 s, lệnh tới nó bị từ chối rõ ràng.
4. Member yêu cầu mở khóa qua agent: owner nhận yêu cầu xác nhận; không xác nhận thì không mở.
5. Ngắt Internet của router: điều khiển qua LAN vẫn chạy; agent báo AI không khả dụng, lệnh đơn giản vẫn chạy bằng luật.
6. Chạy scene "Đón khách" khi một thiết bị im lặng: kết quả từng bước đúng, các bước sau "chưa chạy".
7. Audit hiện đủ người, nguồn, kết quả cho mọi bước trên.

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

Test mới: `tests/unit/test_s2_ha_mapping.py` (87), `tests/unit/test_s2_ha_sink.py` (26), `tests/integration/test_s2_ha_mapping_e2e.py` (5, socket loopback), `tests/unit/test_s2_ha_ledger_findings.py` (17); fixture `tests/integration/ha_home.py`. Không test nào chạm HA thật hay thiết bị.

[Hồ sơ ánh xạ, ma trận 8 domain, sơ đồ, test và bàn giao](../07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md). Bằng chứng Level A không thay Level B/C.
