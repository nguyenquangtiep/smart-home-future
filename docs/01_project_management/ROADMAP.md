# Roadmap

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../03_architecture/SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Chỉ phê duyệt thiết kế, chưa triển khai hoặc nghiệm thu Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. Implementation readiness chờ phê duyệt PR quản trị repository sau PR #3; không tự merge hoặc bắt đầu code.

> **Tóm tắt.** P0: **7/18 task đạt** (39 %), 11 chưa làm. **Sprint 1 (P0-06b, P0-07) đã có code và test** trên PostgreSQL thật
> ([kết quả nghiệm thu](../08_quality_assurance/SPRINT1_ACCEPTANCE.md)). Còn mở: đo Argon2id trên máy đích (trước triển khai). Việc tiếp theo: Sprint 2 (P0-08, P0-09).

Cập nhật 2026-12-04: Sprint 2 **đã phê duyệt thiết kế D1–D7**, chưa triển khai; [review và hồ sơ duyệt](../03_architecture/SPRINT2_DESIGN_REVIEW.md),
[kế hoạch 12 task](SPRINT2_IMPLEMENTATION_PLAN.md), [AC và phép đo](../08_quality_assurance/SPRINT2_ACCEPTANCE.md). P0 vẫn **7/18**, M-07-1 còn mở.
Task xếp theo dependency: không làm frontend trước khi có API, không làm tool AI trước khi có hợp đồng
điều khiển ổn định.

**Cách đo tiến độ:** đếm task có **mọi** tiêu chí nghiệm thu đạt và có test/bằng chứng. Không dùng phần trăm ước lượng.
**P0 hiện tại: 7/18 task đạt** (P0-01 … P0-07; Sprint 1 xong 2026-11-24). Độ phức tạp: S (≤1 ngày), M (2–4 ngày), L (1–2 tuần) cho một người.

## P0 — MVP dùng được trong nhà thật

```mermaid
pie showData title Task P0 (18)
    "Đạt" : 7
    "Chưa làm" : 11
```
*Hình 1. Trạng thái P0. Nguồn: cột Trạng thái trong bảng dưới; "Đạt" = mọi tiêu chí nghiệm thu có test.*

Mục tiêu pilot: một nhà, khoảng hai phòng, 8–12 thiết bị thật được chọn, chạy qua Home Assistant trong LAN.

```mermaid
flowchart LR
    T01["01 Capability ✅"] --> T02["02 Policy ✅"] --> T03["03 Execution ✅"]
    T01 --> T04["04 Simulator ✅"]
    T03 --> T05["05 Control API ✅"]
    T05 --> T06a["06a Lệnh, audit ✅"] --> T06b["06b Cấu hình nhà ✅"]
    T06b --> T07["07 Auth/RBAC ✅"] --> T08["08 WebSocket"]
    T03 --> T09["09 HA adapter"]
    T06b & T09 --> T10["10 Import cấu hình"]
    T07 & T08 --> T11["11 Web app"] --> T12["12 3D view"] --> T13["13 Sửa vị trí 3D"]
    T06b --> T13
    T03 --> T14["14 Scene"] --> T15["15 AI Agent"]
    T05 --> T15
    T09 --> T16["16 Observability"]
    T06b & T07 & T16 --> T17["17 Triển khai local"]
    T10 & T13 & T15 & T17 --> T18["18 Pilot"]
```
*Hình 2. Dependency sau Design Review 2026-11: P0-06 tách 06a/06b; P0-07 cần 06b (khóa ngoại `memberships → homes`);
P0-17 cần 07 và 16. ✅ đạt · 📐 có LLD.*

| ID | Task | Module | Phụ thuộc | Ưu tiên | Độ phức tạp | Trạng thái |
|---|---|---|---|---|---|---|
| P0-01 | Device Capability Model, trạng thái có nguồn gốc | `domain` | — | Cao nhất | M | **Đạt** |
| P0-02 | Policy Engine v1 | `control/policy.py` | 01 | Cao nhất | S | **Đạt** |
| P0-03 | Execution Engine v1: vòng đời, xác minh, xác nhận, chống trùng, audit | `control/execution.py` | 01, 02 | Cao nhất | M | **Đạt** (hardening 2026-11) |
| P0-04 | Simulator gateway với hành vi lỗi | `gateway/simulator.py` | 01 | Cao | S | **Đạt** |
| P0-05 | Control API v1 (REST, dev identity) | `api/routes/homes.py` | 03 | Cao | S | **Đạt** |
| P0-06 | Lưu bền. **06a**: lệnh, idempotency, audit. **06b**: cấu hình nhà ([LLD v2](../03_architecture/lld/P0-06_PERSISTENCE.md)) | `persistence`, `domain` | 05; 06b: ADR 0006 | Cao nhất | L | **Đạt** (06a, 06b; AC-06-1…13 có test, [bằng chứng](../08_quality_assurance/SPRINT1_ACCEPTANCE.md#ac-06-persistence)) |
| P0-07 | Auth thật và RBAC theo nhà ([LLD v2](../03_architecture/lld/P0-07_AUTH_RBAC.md)) | `api/identity`, `persistence`, `auth`, `control` (MembershipSource) | 06b; ADR 0005 | Cao nhất | L | **Đạt** (AC-07-1…20 có test, [bằng chứng](../08_quality_assurance/SPRINT1_ACCEPTANCE.md#ac-07-authentication-and-rbac)); còn mở: M-07-1 trên máy đích |
| P0-08 | WebSocket realtime theo nhà ([LLD](../03_architecture/lld/P0-08_REALTIME_WEBSOCKET.md)) | `api`, `realtime` | 07; ADR 0007 Accepted | Cao | M | **Đã triển khai** (có test đơn vị, tích hợp và PostgreSQL trên CI); chưa nghiệm thu với người dùng thật, chưa đo độ trễ LAN (M-08) |
| P0-09 | Home Assistant gateway adapter ([LLD](../03_architecture/lld/P0-09_HOME_ASSISTANT.md)) | `gateway/ha` | 01, 03, 06b, 07; ADR 0009 Accepted | Cao nhất | L | **Đã triển khai, Level A và Level B đã chạy cục bộ** trên Home Assistant 2026.12.0 thật (8/8, lab cục bộ, [S2-10](../08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md)). Chưa có: workflow trên runner GitHub, thiết bị vật lý |
| P0-10 | Nhập/xuất cấu hình YAML + ánh xạ entity HA | `domain`, `persistence` | 06b, 09 | Cao | M | Chưa làm |
| P0-11 | Web app: đăng nhập, dashboard, điều khiển, xác nhận | `web/` | 07, 08 | Cao | L | **Đã triển khai** (V4, đăng nhập demo một chạm bật trên Render từ `167138d`); chưa nghiệm thu chủ sản phẩm; đăng nhập thật trên Render chưa kiểm |
| P0-12 | Digital Twin 3D cơ bản (VIEW) | `web/src/twin` | 11 | Cao | L | **Đã triển khai** (V4, kiến trúc thủ tục, GLB đồ nội thất CC0); FPS trên GPU thật chưa đo, chưa nghiệm thu thẩm mỹ |
| P0-13 | Liên kết, kéo thả vị trí thiết bị (EDIT cơ bản) | `web/twin`, API layout | 12, 06b | Trung bình | M | Chưa làm |
| P0-14 | Scene nhiều thiết bị (chạy tuần tự, dừng khi chưa xác minh) | `control/scenes.py` | 03; LLD: [SCENES.md](../05_backend/SCENES.md) | Cao | M | Đã triển khai và kiểm (nhánh `feat/scene-management`); chờ PR và duyệt |
| P0-15 | AI Agent v1: kế hoạch có cấu trúc, fallback theo luật | `agent` | 14, 05 | Cao | L | Chưa làm |
| P0-16 | Observability: log có cấu trúc, đo độ trễ p95, health gateway | `core`, `api` | 03, 09 | Trung bình | S | Chưa làm |
| P0-17 | Triển khai local-first theo [DEPLOYMENT](../10_devops/DEPLOYMENT.md): Compose + Postgres + migrate + proxy, backup | deploy | 06b, 07, 16; ADR 0008 | Cao | M | Chưa làm |
| P0-18 | Nghiệm thu pilot với thiết bị thật | toàn hệ | tất cả | — | M | Chưa làm |

### Tiêu chí nghiệm thu và cách kiểm thử

**P0-01 (Đạt).** Thiết bị khai báo capability riêng; hai thiết bị cùng loại có thể khác capability; giá trị được validate
theo kiểu và khoảng; `DeviceView` phân biệt `confirmed/simulated/pending/stale/unknown/offline`; giá trị hiển thị luôn là
giá trị đã báo. *Test:* `tests/unit/test_capabilities_and_state.py`.

**P0-02 (Đạt).** Từ chối sai nhà, capability không hỗ trợ/chỉ đọc, giá trị sai, vai trò thiếu, thiết bị offline; yêu cầu
xác nhận cho mở khóa và bật bình nóng lạnh; automation không được làm thao tác cần xác nhận. *Test:* `tests/unit/test_policy.py`.

**P0-03 (Đạt, bộ nhớ).** `SUCCEEDED` chỉ khi có báo cáo khớp; im lặng → `TIMED_OUT`, giữ giá trị cũ; lỗi gateway →
`FAILED`; idempotency key trả cùng lệnh; lệnh thứ hai khi đang chờ → `DEVICE_BUSY`; xác nhận chỉ chủ nhà, có hạn, chạy lại
policy; audit đủ vòng đời. Hardening 2026-11: chính sách xác minh (correlation, báo cáo cũ/sai thứ tự), fingerprint
idempotency, claim approval nguyên tử. *Test:* `tests/unit/test_execution.py`, `test_hardening.py`, `test_issue_repro.py`.

**P0-04 (Đạt).** Mọi báo cáo mang `source=simulated`; bốn hành vi `normal/silent/error/offline`. *Test:* gián tiếp qua
test execution và API.

**P0-05 (Đạt).** REST theo nhà, người ngoài 404, mặc định 401 khi chưa bật dev identity, cấm dev identity ở production,
mã HTTP theo lý do từ chối. *Test:* `tests/integration/test_homes_api.py`.

**P0-06.** Chi tiết phần 06b và AC-06-1…13: [LLD P0-06](../03_architecture/lld/P0-06_PERSISTENCE.md#9-tiêu-chí-nghiệm-thu). Khởi động lại server không mất lệnh, audit, cấu hình nhà; lệnh đang `DISPATCHED` khi khởi động lại chuyển
`TIMED_OUT` có lý do; mọi truy vấn lọc theo `home_id`; audit chỉ ghi thêm (quyền DB). *Test:* integration với Postgres
thật trong CI (service container), test khởi động lại.

**P0-07.** Chi tiết và AC-07-1…20: [LLD P0-07](../03_architecture/lld/P0-07_AUTH_RBAC.md#9-tiêu-chí-nghiệm-thu). Đăng nhập bằng mật khẩu băm Argon2id, cookie phiên `HttpOnly; Secure; SameSite=Strict`, CSRF cho request ghi, giới hạn
thử sai; vai trò owner/member/guest theo membership; xóa `X-Dev-User` khỏi đường production. *Test:* integration auth, test
sai nhà, test vai trò.

**P0-08.** Client nhận `device.view` và `command.updated` trong ≤ 500 ms sau khi server nhận StateReport (LAN); chỉ nhận
sự kiện của nhà mình; tự kết nối lại và tải lại snapshot. *Test:* integration WebSocket, test cô lập nhà.

**P0-09.** Kết nối HA WebSocket bằng long-lived token từ biến môi trường; ánh xạ `state_changed` → `StateReport(source=reported)`;
`unavailable` → offline; entity có `assumed_state` không được tính là xác minh; tự kết nối lại có backoff; mất HA → mọi
thiết bị của adapter hiện `offline`. *Test:* unit với tin nhắn HA ghi sẵn; integration với HA dev container (demo
integration); kiểm tra thủ công với **thiết bị an toàn** (đèn, ổ cắm không tải).

**P0-10.** Nhà, tầng, phòng, thiết bị, placement khai báo trong một file YAML có schema; validate khi nạp; báo lỗi rõ nếu
entity HA không tồn tại. *Test:* unit validate, integration nạp vào DB.

**P0-11.** React + TypeScript + Vite; trang tổng quan, danh sách phòng/thiết bị, điều khiển nhanh, hộp xác nhận cho chủ nhà,
lịch sử; nhãn trạng thái có chữ và ký hiệu; responsive. Tuân theo [VISUAL_DESIGN_STANDARD.md](../04_ui_ux_and_frontend/VISUAL_DESIGN_STANDARD.md)
§3 (tokens, ngôn ngữ trạng thái, component; gồm VD-06, VD-07). *Test:* unit component (Vitest), E2E Playwright với
simulator ở 3 kích thước màn hình, kiểm tra a11y (axe).

**P0-12.** React Three Fiber; dựng tường/sàn từ footprint phòng; chọn tầng; ẩn/hiện mái và tường; bấm phòng → camera bay
tới; bấm thiết bị → panel điều khiển; overlay theo `DeviceView.status`; ≥ 50 fps trên laptop mục tiêu với nhà pilot.
Bố cục theo wireframe v2 và [VISUAL_DESIGN_STANDARD.md §4](../04_ui_ux_and_frontend/VISUAL_DESIGN_STANDARD.md#4-digital-twin-3d).
*Test:* unit mapping trạng thái → hiệu ứng; E2E bấm thiết bị gửi lệnh; đo fps thủ công.

**P0-13.** Chế độ EDIT tách khỏi VIEW (phải bật rõ ràng, chỉ owner); kéo thả marker, lưu placement qua API; hoàn tác trước
khi lưu. *Test:* API placement, E2E kéo thả.

**P0-14.** Scene là danh sách bước; chạy tuần tự qua `ControlService`; bước chưa xác minh → dừng, các bước sau `not_run`; chi tiết và kiểm chứng: [SCENES.md](../05_backend/SCENES.md);
kết quả từng bước. *Test:* unit với simulator silent ở bước giữa.

**P0-15.** Hiểu các câu mẫu trong PRD; ra kế hoạch dạng JSON đúng schema; validate theo capability trước khi hiện; không có
tool thực thi; người dùng bấm Chạy; không có LLM → bộ luật vẫn xử lý lệnh đơn giản; prompt injection từ tên thiết bị không
làm đổi kế hoạch. *Test:* eval dataset tiếng Việt mở rộng, test không có API key, test injection.

**P0-16.** Log JSON có `command_id`; đo `accepted→dispatched→succeeded` theo phân vị; `/health` báo trạng thái từng gateway.
*Test:* unit, kiểm tra thủ công. Mục tiêu p95 < 2 s cho đường điều khiển cục bộ được đo ở đây.

**P0-17.** `docker compose up` trong LAN dựng backend, Postgres, web; backup/restore Postgres có script và đã thử khôi phục.
*Test:* thủ công theo checklist, ghi vào IMPLEMENTATION_LOG.

**P0-18.** Chạy 7 ngày với thiết bị thật; không có báo thành công sai; mất Internet vẫn điều khiển được qua LAN.
*Test:* acceptance theo TESTING_STRATEGY §6.

## P1 — Nâng cao tính thông minh

| ID | Task | Phụ thuộc |
|---|---|---|
| P1-01 | Automation engine: trigger thời gian, cảm biến, hiện diện; điều kiện; ưu tiên; cooldown | P0-06, P0-09 |
| P1-02 | Conflict Engine: phát hiện tĩnh khi lưu rule, phân xử khi chạy, giải thích | P1-01 |
| P1-03 | Automation Builder UI | P1-01, P0-11 |
| P1-04 | AI Memory: sở thích cá nhân/hộ, xem/sửa/xóa, chỉ lưu khi đồng ý | P0-15, P0-07 |
| P1-05 | Energy monitoring từ ổ cắm/đồng hồ đo | P0-09 |
| P1-06 | Diagnostics: thiết bị hay mất kết nối, lệnh hay timeout | P0-16 |
| P1-07 | Kịch bản theo ngữ cảnh (tạo rule từ câu nói, luôn qua xác nhận) | P1-01, P0-15 |
| P1-08 | Trình chỉnh sửa mô hình nhà: thêm/xóa tầng, phòng, vẽ footprint, nhập GLB | P0-13 |
| P1-09 | Mở rộng loại thiết bị: quạt, camera (chỉ trạng thái), đồng hồ năng lượng | P0-09 |

## P2 — Sản phẩm thương mại

AI dự đoán thói quen có kiểm soát; nhiều hộ và quản trị B2B; giọng nói; dựng mô hình từ bản vẽ; giám sát vận hành ở quy mô
lớn; tối ưu năng lượng nâng cao; quy trình triển khai, cập nhật phần mềm và hỗ trợ khách hàng. Chi tiết hóa sau khi pilot
P0-18 có số liệu.

## Sprint 1: P0-06b và P0-07 (chốt thiết kế 2026-11-23)

**Trạng thái: S1-01…S1-09 đã triển khai**, chi tiết từng tiêu chí ở [SPRINT1_ACCEPTANCE](../08_quality_assurance/SPRINT1_ACCEPTANCE.md). Thiết kế: [LLD P0-06](../03_architecture/lld/P0-06_PERSISTENCE.md), [LLD P0-07](../03_architecture/lld/P0-07_AUTH_RBAC.md). Điều kiện bắt đầu code đã đạt (và đã dùng): chủ dự án đã duyệt
[ADR 0006](../03_architecture/adr/0006-home-configuration-source-of-truth.md) và [ADR 0005](../03_architecture/adr/0005-session-auth-csrf.md) (**Accepted** 2026-11-23).

```mermaid
flowchart LR
    G["Cổng: ADR 0005, 0006<br/>✅ đã duyệt"] --> S01["S1-01<br/>Cổng môi trường"]
    G --> S02["S1-02<br/>GatewayConnection,<br/>validate_home_config"]
    G --> S05["S1-05<br/>MembershipSource<br/>(không DB)"]
    S02 --> S03["S1-03<br/>Migration 0002,<br/>HomeConfigStore"]
    S03 --> S04["S1-04<br/>Khởi động theo DB,<br/>seed-demo"]
    S01 --> S04
    S04 --> S06["S1-06<br/>Migration 0003, Argon2,<br/>CLI auth"]
    S06 --> S07["S1-07<br/>Auth API, CSRF,<br/>throttle, default-deny"]
    S01 --> S07
    S07 --> S08["S1-08<br/>Members API, last-owner,<br/>MembershipSource Postgres"]
    S05 --> S08
    S07 --> S09["S1-09<br/>Test cũ sang đăng nhập,<br/>hồi quy"]
    S08 --> X["Thoát Sprint 1"]
    S09 --> X
    S04 --> X
```
*Hình 3. Dependency của Sprint 1. S1-01, S1-02, S1-05 độc lập nhau và làm được song song ngay sau cổng duyệt.*

| ID | Task | Phụ thuộc | Cỡ | AC | Đóng finding |
|---|---|---|---|---|---|
| S1-01 | `environment` thành `Literal`, allowlist `{local, test}`: ngoài đó bắt buộc DB, cấm danh tính dev và seed-demo, tắt `/docs`, route simulator; `Dockerfile` đặt `production`; sửa env của Compose | ADR 0005 | S | AC-07-14 | DR-H03 |
| S1-02 | Model `GatewayConnection` và hàm thuần `validate_home_config` + unit test | ADR 0006 | S | AC-06-7, AC-06-13 | |
| S1-03 | Migration `0002`, `HomeConfigStore` (Postgres, bộ nhớ), `ConfigVersionConflict` | S1-02 | M | AC-06-1…6, 8, 12 | DR-H01 |
| S1-04 | Khởi động theo `load_all` (từ chối DB trống/cấu hình sai), CLI `seed-demo` (cần instance lock) | S1-03, S1-01 | S | AC-06-9…11 | DR-H01 |
| S1-05 | `MembershipSource` (protocol async + `StaticMembershipSource`), `ControlService.member` thành async | ADR 0005 | S | AC-07-20 (phần tĩnh) | DR-H08 |
| S1-06 | Migration `0003`, store người dùng/phiên, Argon2id trong thread pool, CLI `create-owner`, `set-password`, `unlock`, `disable-user` | S1-04, ADR 0005 (D2) | M | AC-07-3, 15, 19 | |
| S1-07 | API đăng nhập/đăng xuất/phiên/đổi mật khẩu, cookie, CSRF + Origin, throttle, IP qua proxy tin cậy, default-deny (gồm `/agent/invoke`) | S1-06, S1-01 | M | AC-07-1, 2, 4…10, 17, 18 | DR-H02, DR-M09 |
| S1-08 | API thành viên, last-owner, `PostgresMembershipSource`, sự kiện bảo mật | S1-07, S1-05 | M | AC-07-11…13, 16, 20 | DR-H08, DR-M01 |
| S1-09 | Chuyển test hiện có sang fixture đăng nhập qua `https://`; hồi quy | S1-07 | S | AC-07-18 | |

**Tiêu chí thoát Sprint 1** (mọi mục phải đạt, kèm bằng chứng):

| # | Tiêu chí |
|---|---|
| 1 | ✅ Toàn bộ AC-06-1…13 và AC-07-1…20 có test đạt với Postgres bắt buộc (không skip) trên máy phát triển; CI chạy cùng cấu hình (xem Pull Request) |
| 2 | 🟡 M-07-1 **PENDING TARGET HARDWARE**: benchmark `scripts/bench_argon2.py` sẵn sàng, đo tham khảo trên máy dev (xác minh p50 84,5 ms); phải đo trên máy đích trước P0-17/P0-18 |
| 3 | ✅ DR-H03 và DR-H08 đóng bằng test. ✅ `docker build` và `docker compose up` (Compose dev) chạy trong CI ([CI run 45352819175](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/45352819175)) và trên máy dev |
| 4 | ✅ Tài liệu đồng bộ với code: DATABASE_DESIGN, ARCHITECTURE, TRACEABILITY chuyển DESIGNED → IMPLEMENTED có dẫn chứng |
| 5 | ✅ Mọi AC của P0-06 và P0-07 đều có test; hai mục còn mở ở trên ghi rõ, không che |

## Thứ tự sprint (theo dependency, chưa có ngày)

```mermaid
flowchart LR
    G0["Cổng: ADR 0005, 0006<br/>✅ đã duyệt"] --> S1["Sprint 1<br/>P0-06b, P0-07<br/>✅ đã triển khai"]
    S1 --> D2["Cổng: duyệt LLD/ADR Sprint 2<br/>Lab HA trước kiểm B"] --> S2["Sprint 2<br/>P0-08, P0-09 · chưa triển khai"]
    S2 --> S3["Sprint 3<br/>P0-10, P0-16, P0-17"]
    S3 --> D4["Cổng: LLD P0-14, P0-15"] --> S4["Sprint 4<br/>P0-11 … P0-15"]
    S4 --> P["P0-18 Pilot"]
```
*Hình 4. Mỗi "Cổng" là điều kiện từ [Design Review 2026-11](../03_architecture/DESIGN_REVIEW_2026-11.md#9-sign-off). Không ghi ngày vì chưa
có lịch thật.*

## Việc tiếp theo chính xác

1. ✅ Chủ dự án đã duyệt D1–D6 của [ADR 0005](../03_architecture/adr/0005-session-auth-csrf.md#6-quyết-định-cần-chủ-dự-án) và
   [ADR 0006](../03_architecture/adr/0006-home-configuration-source-of-truth.md#5-quyết-định-cần-chủ-dự-án) theo khuyến nghị (2026-11-23).
2. ✅ Sprint 1 đã triển khai ([nghiệm thu](../08_quality_assurance/SPRINT1_ACCEPTANCE.md)).
3. Còn mở từ Sprint 1: đo Argon2id trên máy đích (M-07-1, trước P0-17). Docker đã kiểm trong CI và trên máy dev.
4. Chủ dự án review [thiết kế Sprint 2](../03_architecture/SPRINT2_DESIGN_REVIEW.md), quyết định D1…D5, ADR 0007 và ADR 0009 trước code. Hai LLD đã có; chưa có tính năng Sprint 2 chạy thật.
5. Cung cấp thông tin không bí mật: HA đã cài chưa/phiên bản, topology/CA, máy đích và model/firmware thiết bị pilot. HA lab cần trước Level B; phần cứng trước Level C, không chặn thiết kế hay unit tests. Không gửi token qua chat/GitHub.

## S2-01 — cập nhật thực thi

**Cập nhật S2-01 — 2026-12-04:** Đã triển khai hợp đồng sự kiện bất biến, evidence gate, candidate/epoch/generation, capture sink và preload command có giới hạn. Chưa có hub, WebSocket endpoint hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending. AGENTS.md là quy trình tự chủ hiện hành; các yêu cầu duyệt thủ công thường lệ trước đây chỉ còn giá trị lịch sử, không chặn công việc đã được giao.

[Hồ sơ source, luồng dữ liệu, test và bàn giao](../05_backend/S2-01_EVIDENCE_EVENTS.md). FR-02/03/08 và NFR-03/04/07 có bằng chứng thành phần qua AC-08-1/2/3/4/9 và AC-09-1/4/5/6/8; chưa đóng toàn bộ yêu cầu. Query PG không đổi schema; không có migration, auth hay endpoint mới.

## S2-02 — cập nhật thực thi

**Cập nhật S2-02 — 2026-12-04:** Đã triển khai projection theo nhà, Event Hub có giới hạn (attach nguyên tử, queue count/byte/in-flight, quota, reset stream khi mất capture, hydrate từ preload có giới hạn, stale timer, hết hạn xác nhận, vòng đời cảnh báo). Chưa có WebSocket route/auth (S2-03/04) hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

[Hồ sơ source, luồng dữ liệu, test và bàn giao](../05_backend/S2-02_REALTIME_EVENT_HUB.md). AC-08-2/3/4/6/9/10 có thêm bằng chứng thành phần (projection, attach, queue, cleanup); AC-08-1/5/7/8/11 còn chờ transport/auth. Không có migration, dependency, endpoint hay thay đổi REST. Finding F1 của review S2-01 đã xử lý; F2/F3 chuyển thành regression bắt buộc cho S2-07/S2-09.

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

S2-09 PARTIAL. Còn lại: trình duyệt WebSocket thật, trigger Windows, điều tra Windows. Level B/C và P0 không đổi. Chi tiết: [S2-09](../07_iot_engineering/S2-09_HA_RECONNECT_RECOVERY.md).

## Phase 6 — Hướng kiến trúc AI đã duyệt (ghi nhận 2026-12-12)

Hướng này được ghi nhận làm định hướng; **chưa triển khai** trong Phase 5C. Phase 5C không mở rộng kiến trúc AI.

**Trụ AI đề xuất: Hybrid LLM Agent**

- **Hiểu ngữ nghĩa:** mô hình ngôn ngữ hiểu ý định tiếng Việt, kể cả cách diễn đạt chưa thấy trước.
- **Gọi công cụ và đọc trạng thái nhà trực tiếp:** agent lấy trạng thái thiết bị từ nguồn thật, không đoán.
- **Khả năng thiết bị theo dữ liệu:** biết thiết bị làm được gì từ cấu hình, không từ danh sách cụm từ cứng.
- **Lập kế hoạch nhiều thiết bị động:** một yêu cầu có thể sinh nhiều bước.
- **Yêu cầu có điều kiện và loại trừ:** ví dụ "mở rèm trừ phòng khách", "chỉ khi trời tối".
- **Ngữ cảnh và bộ nhớ:** quản lý hội thoại nhiều lượt.
- **Cá nhân hóa có ủy quyền:** chỉ lưu sở thích khi người dùng cho phép.
- **Quản trị xác định dùng chung:** quyền, xác nhận, xác minh và trạng thái thiết bị vẫn do bộ quản trị xác định quyết định, không do mô hình.
- **Thực thi được xác minh:** lệnh chỉ được coi là xong khi trạng thái xác nhận khớp.
- **Đánh giá:** dùng câu tiếng Việt diễn đạt khác chưa dùng khi phát triển, và hội thoại nhiều lượt.

**Vai trò bộ định tuyến xác định:** giữ làm đường nhanh cho các lệnh đơn giản đã được hỗ trợ đầy đủ. Không xây thêm danh sách cụm từ cứng để đuổi theo ca đánh giá.

**Ca hồi quy đã ghi nhận:**

- **AI-CTX-01 (ca đầy đủ, quan sát trên bản demo công khai, không phải bản nhánh hiện tại):**
  - Lượt 1: người dùng gõ "KHÓA CỬA". Kết quả: khóa cửa chính được khóa thành công.
  - Lượt 2: người dùng gõ "TÔI VÀO PHÒNG NGỦ, GIÚP TÔI TẮT CÁC THIẾT BỊ ĐANG BẬT Ở PHÒNG KHÁCH". Trợ lý trả lời: "Với Khóa cửa chính, hãy nói rõ 'mở khóa' hoặc 'khóa cửa'."
  - Hành vi mong đợi: nhận ra yêu cầu mới thay thế lệnh khóa cửa trước; hiểu "phòng ngủ" là bối cảnh; phạm vi hành động là phòng khách; đọc trạng thái xác nhận hiện tại; chỉ chọn thiết bị đang bật và hỗ trợ tắt (loại trừ khóa, phòng khác, thiết bị đã tắt, thao tác không hỗ trợ); mỗi hành động đi qua phân quyền, chính sách, phê duyệt và xác minh; không thực hiện thao tác khóa nào không liên quan; báo kết quả đã xác minh.
  - Trạng thái: **lỗi quan sát cần tái hiện, chưa xác nhận là lỗi của nhánh hiện tại.** Nếu tái hiện mà có hành động khóa/mở khóa không mong muốn, đó là lỗi nghiêm trọng về an ninh.
  - Không sửa bằng khớp đúng câu. Triển khai đầy đủ thuộc Phase 6.
- **Giới hạn đã quan sát (Phase 5C):** "Kéo rèm phòng ngủ chính xuống" (tên phòng đứng giữa động từ và "xuống") không được bộ định tuyến hiểu. Ca này nằm trong bộ đánh giá Phase 6.

Tham chiếu: [mục 18.20.8](../04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md), [DECISION_REGISTER C-5C-6](../../reports/DECISION_REGISTER.md).

