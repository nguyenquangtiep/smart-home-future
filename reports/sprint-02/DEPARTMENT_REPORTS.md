# Báo cáo bộ phận — Thiết kế và tổ chức tài liệu

> **Hiện hành S2-02 — 2026-12-04:** Projection và Event Hub có giới hạn đã có code và kiểm thử trên nhánh `feat/s2-02-realtime-event-hub`; xem phần S2-02 phía dưới. P0 vẫn 7/18.

> **Trước đó, S2-01 — 2026-12-04:** Nền evidence/events đã có code và kiểm thử; P0 vẫn 7/18. Xem phần S2-01 phía dưới và [QUALITY_REPORT](QUALITY_REPORT.md). Các đoạn thiết kế/migration cũ được giữ như lịch sử, không phải trạng thái hiện tại.

## Hồ sơ lịch sử trước S2-01

## Quản lý dự án — Project Manager

Mục tiêu: chuyển từ nhiều gate thủ công sang tự chủ có bằng chứng trong phạm vi được giao. Đã lập manifest51 records,49 moves và điểm đọc điều hành; không tăng P0 khỏi7/18. Đầu vào là chỉ đạo Giám đốc, PR3 và lịch sử repository; đầu ra giao các bộ phận theo README và handoff trong AGENTS. Rủi ro: báo cáo thủ công bị hiểu là dữ liệu trực tiếp; giải pháp là ghi ngày/baseline và liên kết evidence. Tiếp theo Sprint2A sau tích hợp; không cần routine approval mới.

## Product/BA — Business Analyst

Đã gom vision/PRD/scope/traceability về một bộ phận, giữ FR/NFR và đường truy vết AC. Chưa có customer interview hoặc market research xác minh; ba deliverable nghiên cứu nằm backlog, không tạo dữ liệu giả. Scope sản phẩm không đổi. Đầu ra giao Architecture/QA, đề xuất kiểm pain point bằng nghiên cứu thật khi có work package.

## Architecture — Principal Architect

Giữ một bản mỗi ADR/LLD, ID và lịch sử phê duyệt ổn định. ADR0007/0009 Accepted;0008 Proposed;0009 chỉ thay plaintext transport của0004. R1–R5 resolved ở thiết kế, runtime chưa chứng minh. Chỉ di chuyển và sửa links/navigation, không thay contract runtime. Handoff: đọc LLD evidence trước S2-01/08; scope/kiến trúc lớn vẫn escalation.

## Backend, IoT và Security

Backend kiểm source/API/DB/migration không đổi; tài liệu API/DB có bộ phận riêng. IoT nhận mapping và profile contracts nhưng chưa điều khiển HA/thiết bị; thiếu hardware/credential không được che bằng mock PASS. Security giữ session/RBAC/CSRF, policy, runtime safety và quyền chủ dự án duyệt profile vật lý. Secret không đưa vào report; GitHub human-review không được giả tạo. Bằng chứng mới là diff và regression, không physical verification. Tiếp theo backend triển khai evidence contracts bằng simulator; IoT lab chỉ khi đủ môi trường và điều kiện an toàn.

## QA và DevOps

QA mở rộng discovery sang reports/ và AGENTS, SVG tìm đệ quy dưới docs, thêm manifest/discovery regression không bỏ test cũ. DevOps giữ CI/Docker runtime, renderer khám phá cả reports tự động theo script; không đổi workflow deployment. Lỗi dự kiến là link/anchor hoặc tài sản mất sau relocation; kiểm toàn cây và manifest, CI Linux bổ sung kiểm môi trường khác. Kết quả cuối ở QUALITY_REPORT, không lấy số baseline làm số migration. PR chỉ tích hợp khi required checks đạt, không admin bypass.

## Frontend và AI nâng cao — OUT OF SCOPE

Không triển khai UI/3D/planner/automation/memory. Chỉ chuyển tài liệu và giữ nguồn học; không frontend source rỗng. Prototype agent và eval cũ giữ nguyên. Không có yêu cầu mua sắm hoặc thay mục tiêu sản phẩm cần Giám đốc quyết định ở lượt này.

> **Tóm tắt.** R1–R5 resolved ở thiết kế; D1–D7 approved; production chưa bắt đầu. 2A/2B/2C/2D đều NOT IMPLEMENTED. Baseline tham chiếu: `763aa558,085cdd5,31f23cb`. Đây là tổng hợp từ bằng chứng repository, không dựng hồ sơ phê duyệt còn thiếu.

Nguồn: [nhật ký](../../docs/01_project_management/IMPLEMENTATION_LOG.md), [nghiệm thu Sprint1](../../docs/08_quality_assurance/SPRINT1_ACCEPTANCE.md), [review Sprint2](../../docs/03_architecture/SPRINT2_DESIGN_REVIEW.md), [kế hoạch](../../docs/01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md). Hồ sơ riêng từng task không có trong nguồn được coi là chưa có thông tin, không suy diễn hoàn tất.

PM điều phối scope; Architecture sở hữu contract; Backend thực hiện nền; QA kiểm test; Security review quyền/evidence; DevOps kiểm CI/Docker; IoT thiết kế HA nhưng chưa physical validation. Frontend/AI nâng cao OUT OF SCOPE ở lượt tổ chức, không tạo báo cáo triển khai giả. Đầu ra là tài liệu và evidence liên kết; dữ liệu đi theo REST→control→gateway, còn lượt migration chỉ thay đường dẫn tài liệu. Lỗi link do relocation được sửa tương đối và kiểm toàn cây; không đổi production để vượt test.

Giới hạn: chưa đo máy đích, chưa kiểm HA/thiết bị thật; các đề xuất của AI không phải human approval. Bước tiếp theo theo [status](../PROJECT_STATUS.md). Báo cáo cuối migration/test/CI được bổ sung khi có kết quả thực, không lấy số baseline làm kết quả mới.

## Báo cáo bộ phận — S2-01

Backend/Architecture bổ sung capture tại `_invalidate` cho toàn bộ thiết bị cùng gateway; QA thêm regression tập view đầy đủ (234 ca liên quan đạt). PM theo dõi bản bổ sung sau PR #5; Security giữ nguyên scope/read allowlist. Không thay đổi quyết định kiến trúc hoặc mở rộng scope sang S2-02.

| Bộ phận / vai trò | Đã làm và bằng chứng | Rủi ro / chưa làm / đề xuất / bước kế |
|---|---|---|
| PM / Technical Lead | Giữ scope S2-01, liên kết plan/AC/report; không cộng P0 | 2A mới xong nền; bàn giao S2-02 sau CI |
| Architecture / Backend | Strict immutable DTO, synchronous capture, boundary và predicate chung, preload memory/PG | Không có hub; S2-02 phải resync khi capture lỗi, xem hồ sơ thực thi |
| IoT | Quality, capability freshness, epoch, profile registry fail-closed; simulator tương thích | Chưa loader/fingerprint HA/qualification vật lý; B/C pending; không duyệt profile thay chủ dự án |
| Security | Allowlist public, reasons code-only, scope gateway/home/device trước mutation, foreign correlation reject | Registry chỉ được nạp từ nguồn tin cậy; WS auth thuộc S2-03 |
| QA | Deterministic clock/barrier, regression PG và kiểm cũ; kết quả tại QUALITY_REPORT | Không dùng unit test để nhận vật lý hoặc benchmark |
| DevOps | Giữ workflow/Docker/dependency/schema; kiểm required CI đúng SHA | Docker local phụ thuộc daemon; CI smoke là bằng chứng riêng |
| Frontend / AI / Product mở rộng | OUT OF SCOPE | Không tạo feature hoặc bằng chứng nghiên cứu giả |

Đề nghị kỹ thuật của AI là tiếp tục S2-02 khi kiểm đạt, không phải chữ ký phê duyệt con người. Chi tiết việc gì/vì sao/luồng/source/lỗi/test/giới hạn tại [hồ sơ S2-01](../../docs/05_backend/S2-01_EVIDENCE_EVENTS.md); số chạy thật tại [QA](QUALITY_REPORT.md).

## Báo cáo bộ phận — S2-02

| Bộ phận / vai trò | Đã làm và bằng chứng | Rủi ro / chưa làm / bước kế |
|---|---|---|
| PM / Technical Lead | Giữ scope S2-02, cập nhật plan/roadmap/progress/traceability/acceptance, không cộng P0 | 2A còn S2-03/04; theo dõi F2/F3 |
| Architecture | Runtime chuẩn sau hydrate, attach nguyên tử, rebuild gộp, không vòng import | Reset cả nhà là bảo thủ; xem lại nếu đo thấy chi phí resnapshot cao |
| Backend | Sáu module `realtime/`, điểm đọc đồng bộ và expiry trong ControlService, wiring lifespan | Chưa biến môi trường realtime; S2-04 nối cấu hình |
| IoT | Stale theo cùng đồng hồ StateStore, không report giả; ghi F2/F3 thành regression S2-07/09 | `GATEWAY_OFFLINE` chờ vòng đời gateway |
| Security | Ownership trước publish, allowlist cảnh báo, không đệ quy cảnh báo, quota giữ đến release, log mã cố định | Xác thực/Origin/membership suốt kết nối thuộc S2-03 |
| QA | 51 ca xác định, CI 618 PostgreSQL, eval, Mermaid, Docker | Không dùng test queue làm benchmark M-08 |
| DevOps | Không đổi workflow/Docker/schema; scheduler dừng trước đóng store | Grace 5 s đã có ở scheduler; transport thuộc S2-04 |
| Frontend / AI / Product mở rộng | OUT OF SCOPE | Không tạo feature hoặc bằng chứng giả |

Chi tiết ở [hồ sơ S2-02](../../docs/05_backend/S2-02_REALTIME_EVENT_HUB.md); số chạy thật ở [QA](QUALITY_REPORT.md). Đề nghị tiếp tục S2-03 là đề xuất kỹ thuật, không phải chữ ký phê duyệt con người.

## Báo cáo bộ phận — F4–F6 và S2-03

| Bộ phận / vai trò | Đã làm và bằng chứng | Rủi ro / chưa làm / bước kế |
|---|---|---|
| PM / Technical Lead | Tách commit nền và S2-03, cập nhật plan/progress/acceptance/báo cáo, sửa trạng thái S2-02 theo PR #7 và CI main, không cộng P0 | 2A còn S2-04 |
| Architecture | Cổng dispatch theo loại kết nối, hub không biết auth, ranh giới `attach_authorized`; F4 sửa hẹp bằng guard + ghi có điều kiện | Registry trong tiến trình hợp ADR 0001, không dùng nhiều instance |
| Backend | `ws_security.py`, `revalidate_session`, `session_authorization`, hook route; `save(expected=)`, trần projection, đối soát chưa lưu | Biến môi trường realtime chờ S2-04 |
| Security | Origin tuyệt đối, không query token, `session_key` HMAC, log chỉ mã lý do, fail-closed 1011, thu hồi sau commit | CLI/SQL có cửa sổ ~17 s; giới hạn bắt tay theo IP ở S2-04 |
| IoT | F4 bảo đảm không gửi lệnh đã hết hạn tới thiết bị; F6 không gửi lại lệnh | F2/F3 mở cho S2-07/09 |
| QA | 90 ca mới, full PostgreSQL cục bộ, socket thật với hai triển khai uvicorn, tài liệu/Mermaid | Fixture không thay xác minh transport; M-08 pending |
| DevOps | Không đổi workflow/Docker/schema; dịch vụ WS dừng trước store khi tắt | Cần `SMARTHOME_ALLOWED_ORIGINS` khi bật stream |
| Frontend / AI / Product mở rộng | OUT OF SCOPE | Không tạo feature hoặc bằng chứng giả |

Chi tiết ở [hồ sơ S2-03](../../docs/05_backend/S2-03_WEBSOCKET_SECURITY.md); số chạy thật ở [QA](QUALITY_REPORT.md). Đề nghị tiếp tục S2-04 là đề xuất kỹ thuật, không phải chữ ký phê duyệt con người.

## Báo cáo bộ phận — F8–F11 và S2-04

| Bộ phận | Việc đã làm | Còn mở |
|---|---|---|
| Backend | Route stream, `StreamConnection` (sender/receiver/giám sát), `StreamRegistry`, `Subscription.ensure_open/wait_closed`, cấu hình `SMARTHOME_REALTIME_*`, F8–F10 trong `ws_security.py`, F11 trong `ControlService.confirm` | Đo M-08 (S2-11); S2-05 |
| Architecture | Giữ ranh giới: transport ở `api/`, chỉ đọc hub, REST là đường lệnh duy nhất; quyết định S204-T4/T6 | — |
| Security | Giới hạn bắt tay theo IP có trần, không tin `X-Forwarded-For`, inbound 1008/1009, nhà lạ và nhà người khác cùng 403, tắt nén, lý do đóng là mã cố định, F8/F11 | Kiểm WSS trên proxy thật |
| QA | 17 ca socket giả, 23 ca uvicorn thật, 6 ca PostgreSQL, 27 ca cấu hình/harness, 22 ca F8–F10, 6 ca F11; phân biệt mức bằng chứng | Load harness M-08-3, 10 chu kỳ connect/disconnect |
| DevOps | `smarthome.api.server`, Dockerfile CMD, `.env.example`, mục Realtime trong DEPLOYMENT | Proxy idle > 60 s, Compose production (P0-17) |
| PM / Technical Lead | Tách commit nền F8–F11 và transport, cập nhật plan/progress/acceptance/báo cáo, sửa trạng thái S2-03 theo PR #8 và CI main, không cộng P0 | Sprint 2B |

Chi tiết ở [hồ sơ S2-04](../../docs/05_backend/S2-04_WEBSOCKET_DELIVERY.md); số chạy thật ở [QA](QUALITY_REPORT.md).

## Báo cáo bộ phận — F12–F13 và S2-05

| Bộ phận | Việc đã làm | Còn mở |
|---|---|---|
| IoT | `ManagedGateway`, `GatewayLifecycle`, `GatewaySupervisor`, factory simulator/HA, simulator có vòng đời và trạng thái ban đầu theo gateway | Client giao thức HA (S2-06), mapping (S2-07) |
| Backend | `AsyncExitStack` trong lifespan (F12), đóng-khi-rảnh và `StoreClosedError` (F13), cổng `gateway_available`, `close_admission/shutdown`, `gateway_status_changed`, đối soát theo gateway đã đồng bộ | — |
| Architecture | Thứ tự khởi động/tắt LLD P0-09 §3.2; ranh giới `gateway/` không import control/api; quyết định S205-T1/T3/T7 | — |
| Security | Resolver secret chính xác, một secret một gateway, redaction bằng sentinel, chính sách URL/host/mạng/TLS, hợp đồng pin địa chỉ | TLS/DNS rebinding với HA thật, quyền non-admin (Level B) |
| QA | 27 + 55 ca unit, 16 ca ứng dụng, 4 ca PostgreSQL F13, 5 ca startup PostgreSQL; tái hiện F12/F13 trên code cũ; phân biệt Level A với B/C | Level B HA lab; S2-11 |
| DevOps | Biến `SMARTHOME_HA_*` trong `.env.example` và DEPLOYMENT §8, quy trình xoay vòng token, thời hạn dọn tài nguyên tách khỏi 5 s transport | Proxy/WSS thật (P0-17) |
| PM / Technical Lead | Tách commit F12–F13, vòng đời và tài liệu; ghi PR #9/#10 và baseline 819 test; không cộng P0 | S2-06 |

Chi tiết ở [hồ sơ S2-05](../../docs/07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md); số chạy thật ở [QA](QUALITY_REPORT.md).

## Báo cáo bộ phận — F14–F16 và S2-06

| Bộ phận | Đóng góp | Bằng chứng | Còn mở |
|---|---|---|---|
| IoT | Client giao thức HA, ledger thô, epoch, kết nối lại | `test_s2_ha_client.py` | Mapping S2-07, F2/F3 |
| Backend | Settings `SMARTHOME_HA_*_TIMEOUT_S` có kiểm tra, dependency `websockets` trực tiếp | `test_s2_ha_protocol.py` (settings) | — |
| Kiến trúc | `FAILED`, `commands_enabled`, ghi điều chỉnh vào LLD P0-09 | LLD, `test_s2_ha_findings.py` | — |
| Security | F14, pin địa chỉ, TLS theo tên cấu hình, không proxy/redirect, không lộ token | ca TLS/redirect/proxy/loopback/log | Level B với CA vận hành |
| QA | Server HA giả, chứng chỉ tổng hợp, kế hoạch lab Level B | `ha_mock.py`, `S2-06_HA_LEVEL_B_LAB_PLAN.md` | Chạy Level B |
| DevOps | `DEPLOYMENT.md` §9, `.env.example` | CI nhánh | Proxy HA thật |
| PM | Báo cáo tổng hợp, trạng thái S2-05 đã merge | Báo cáo này | — |

Chi tiết ở [hồ sơ S2-06](../../docs/07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md); số chạy thật ở [QA](QUALITY_REPORT.md).

## Báo cáo bộ phận — F17–F20 và S2-07

| Bộ phận | Đóng góp | Bằng chứng | Còn mở |
|---|---|---|---|
| IoT | Mapper 8 domain, sink, `DEGRADED` theo entity, đơn vị từ `get_config`, F17–F20 | `test_s2_ha_mapping.py`, `test_s2_ha_mapping_e2e.py`, `test_s2_ha_ledger_findings.py` | Level B với integration thật |
| Backend | `StateReport.unverified`, `quality_reasons`, `infer_connectivity`, `set_reliability_profiles`, `SMARTHOME_HA_PROFILES_FILE`; không migration | `test_s2_ha_sink.py` | Thay hồ sơ khi đang chạy (S2-09) |
| Quản trị dữ liệu | Chuẩn hóa đơn vị, kiểm chất lượng, dòng dõi (`observed_at`, `correlation_id`, `profile_revision`), độ tươi không bị làm mới giả | Hồ sơ S2-07 §5–§10, §16 | — |
| Kiến trúc | Mapping chỉ trong adapter; `ControlService` vẫn là nơi duy nhất đổi trạng thái; ghi điểm hiện thực vào LLD P0-09 | LLD, ARCHITECTURE | — |
| Security | Mặc định không tin, phạm vi hồ sơ theo môi trường, không rò metadata HA, khóa có mã không có descriptor | `test_profile_scopes_*`, `test_public_views_carry_no_raw_ha_metadata` | Duyệt hồ sơ pilot (chủ dự án, Level C) |
| QA | Fixture nhà HA tổng hợp, ma trận tương thích 5 mức, cập nhật nghiệm thu | `ha_home.py`, `SPRINT2_ACCEPTANCE.md` | Level B |
| DevOps | `DEPLOYMENT.md` §10, `.env.example` | CI nhánh | — |
| PM | Báo cáo tổng hợp, trạng thái S2-06 đã merge, tách commit sửa lỗi/mapping/tài liệu | Báo cáo này | — |

Chi tiết ở [hồ sơ S2-07](../../docs/07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md); số chạy thật ở [QA](QUALITY_REPORT.md).

## Báo cáo bộ phận — S2-08 và F21–F24 (2026-12-07)

- **Quản lý dự án.** Nhánh `feat/s2-08-ha-dispatch-verification`; commit code `e24320d`; trạng thái cập nhật trong [PROJECT_STATUS](../PROJECT_STATUS.md). P0 vẫn 7/18. Không gộp các finding vào một báo cáo thủ công; mỗi finding có test tái hiện riêng.
- **Product/BA.** Hành vi người dùng: lệnh HA chỉ hiển thị "thành công" khi có bằng chứng; ACK hiển thị "đã gửi". Yêu cầu AC-09-6/7/8 và AC-08-4/11 cập nhật sang PARTIAL với bằng chứng Level A.
- **Architecture.** Ranh giới gửi `mark_dispatched`, metadata nhận `IngressStamp` và admission theo capability được ghi trong [hồ sơ S2-08](../../docs/07_iot_engineering/S2-08_HA_DISPATCH_VERIFICATION.md) và [quyết định S208-T1…T8](../DECISION_REGISTER.md).
- **Backend.** `ControlService` là đường lệnh duy nhất; gửi được bảo vệ khi người gọi bị hủy; không có gửi lại.
- **IoT.** Allowlist 11 tổ hợp; hồ sơ tin cậy test phạm vi test; khóa yêu cầu PIN bị chặn; chưa có HA thật.
- **Security.** Lỗi ra ngoài chỉ có mã cố định; không có token, context hay văn bản lỗi HA trong sự kiện được kiểm thử.
- **QA.** 64 test S2-08 mới; một mutation (tắt correlation bắt buộc) làm test thất bại; lỗi `test_slow_client_is_cut_with_1013` có sẵn trên `main`.
- **DevOps.** CI [run 47739469195](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47739469195) trên PR #14: checks và Docker smoke đạt; PostgreSQL bắt buộc 1209 passed.

## Cập nhật S2-09 — 2026-12-07 (Level A hoàn tất)

Backend và Security: ACK độc lập, phân loại lỗi HA, nạp lại có giao dịch, lịch sử revision chặn hạ cấp, cách ly nhà. IoT: correlation `context.id` là bắt buộc với HA; không có state-match cho HA (đã đồng bộ ADR 0003, ARCHITECTURE, SECURITY_AND_SAFETY, SPRINT2_ACCEPTANCE, LLD P0-09). QA: Trạng thái: **Level A hoàn tất** trên HEAD `0ccc374` (PR #16, chờ merge), ngày 2026-12-07. CI bắt buộc run `47795008088`: thành công, 1283 passed, 0 skipped, Evaluation 7/7, Mermaid 103/103, Docker smoke đạt. Các commit chính trong phiên: `b43c982`, `9d028e3`, `de8d0ac`, `89b7768`, `1e03928`, `62654cb`, `4ed03b3`, `ea17e9b` (audit nạp lại và đa gateway), `0ccc374` (sửa fixture cách ly nhà). Hai run trước đó thất bại: lỗi xác thực payload (đã sửa) và fixture cách ly nhà (đã sửa); các run này không dùng làm bằng chứng cho HEAD. Giới hạn không chặn: không có trình duyệt thật (client WebSocket mạng là phạm vi Backend); không có trigger nạp lại trên Windows; lịch sử revision chỉ trong tiến trình; nguyên nhân slow-client 1013 trên Windows chưa xác định, chuyển S2-11; phân loại lỗi HA cần Mức B; Mức B, Mức C, M-07-1, M-08, M-09 chưa thực hiện; P0 giữ 7/18. Bước tiếp theo: merge PR #16 khi CI của HEAD cuối xanh; sau merge kiểm tra CI của main; S2-11 nhận điều tra tải slow-client và đo M-08; Mức B và C là bước sau, không thuộc S2-09.

## Cập nhật S2-10 — 2026-12-07 (PARTIAL)

Trạng thái: **PARTIAL** (ngày 2026-12-07). Nhánh `feat/s2-10-integration-ha-lab` từ `main` `56607f2`. Gói A (củng cố Level A, ca quyền người phê duyệt trong HA) đã thực hiện. Gói B (lab Level B tái lập được) có mã và script, chưa chạy. Gói C (Level B trên HA thật) **BLOCKED**: Docker daemon không chạy trên máy hiện tại và chưa có môi trường lab được ủy quyền. Level C chờ phần cứng. P0 giữ 7/18. Chi tiết: [S2-10](../../docs/08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md). Chạy cục bộ: `test_s2_10_approver_authority_ha.py` 2 ca (3/3 lần đạt). Gói lab: `lab/ha-level-b/` gồm compose, script cổng, CA lab, cấu hình demo, smoke test. Giới hạn: Level B, C, M-07-1, M-08, M-09 chưa thực hiện.
