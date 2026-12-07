# Tóm tắt — Thiết kế và tổ chức tài liệu

> **Hiện hành S2-02 — 2026-12-04:** Projection và Event Hub có giới hạn đã có code và kiểm thử trên nhánh `feat/s2-02-realtime-event-hub`; xem phần S2-02 phía dưới. P0 vẫn 7/18.

> **Trước đó, S2-01 — 2026-12-04:** Nền evidence/events đã có code và kiểm thử; P0 vẫn 7/18. Xem phần S2-01 phía dưới và [QUALITY_REPORT](QUALITY_REPORT.md). Các đoạn thiết kế/migration cũ được giữ như lịch sử, không phải trạng thái hiện tại.

## Hồ sơ lịch sử trước S2-01

> **Tóm tắt.** R1–R5 resolved ở thiết kế; D1–D7 approved; production chưa bắt đầu. 2A/2B/2C/2D đều NOT IMPLEMENTED. Baseline tham chiếu: `763aa558,085cdd5,31f23cb`. Đây là tổng hợp từ bằng chứng repository, không dựng hồ sơ phê duyệt còn thiếu.

Nguồn: [nhật ký](../../docs/01_project_management/IMPLEMENTATION_LOG.md), [nghiệm thu Sprint1](../../docs/08_quality_assurance/SPRINT1_ACCEPTANCE.md), [review Sprint2](../../docs/03_architecture/SPRINT2_DESIGN_REVIEW.md), [kế hoạch](../../docs/01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md). Hồ sơ riêng từng task không có trong nguồn được coi là chưa có thông tin, không suy diễn hoàn tất.

PM điều phối scope; Architecture sở hữu contract; Backend thực hiện nền; QA kiểm test; Security review quyền/evidence; DevOps kiểm CI/Docker; IoT thiết kế HA nhưng chưa physical validation. Frontend/AI nâng cao OUT OF SCOPE ở lượt tổ chức, không tạo báo cáo triển khai giả. Đầu ra là tài liệu và evidence liên kết; dữ liệu đi theo REST→control→gateway, còn lượt migration chỉ thay đường dẫn tài liệu. Lỗi link do relocation được sửa tương đối và kiểm toàn cây; không đổi production để vượt test.

Giới hạn: chưa đo máy đích, chưa kiểm HA/thiết bị thật; các đề xuất của AI không phải human approval. Bước tiếp theo theo [status](../PROJECT_STATUS.md). Báo cáo cuối migration/test/CI được bổ sung khi có kết quả thực, không lấy số baseline làm kết quả mới.

## Kết quả S2-01 — 2026-12-04

PR #5 đã merge tại d117137. Rà soát tiếp bổ sung hook capture cho mọi device chịu epoch invalidation; QA/implementation report ghi bằng chứng riêng, không suy diễn CI cũ bao phủ sửa mới.

Bản hoàn thiện tại50c9606 đã có CI567 test PG, eval7/7, Mermaid61/61 và Docker đạt; [PR #6](https://github.com/nguyenquangtiep/smart-home-future/pull/6) ghi trạng thái tích hợp cuối. S2-01 đã hoàn thành nền, S2-02 là task tiếp theo; P0 vẫn7/18.

S2-01 bổ sung nền evidence/events cho 2A. P0 giữ 7/18; 2A còn hub/auth/delivery, 2B–2D chưa triển khai. [Báo cáo thực thi](IMPLEMENTATION_REPORT.md) và [QA](QUALITY_REPORT.md) phân biệt kết quả code với đo đạc chưa làm. Không cần phê duyệt thường lệ mới; profile vật lý và runtime safety vẫn giữ.

[PR #5](https://github.com/nguyenquangtiep/smart-home-future/pull/5) ghi việc tích hợp. CI tại002491b đã đạt566 test PG, eval7/7, Mermaid61/61 và Docker; phải kiểm lại đúng HEAD chốt trước merge. S2-02 nhận hợp đồng theo [bàn giao](../../docs/05_backend/S2-01_EVIDENCE_EVENTS.md).

## Kết quả S2-02 — 2026-12-04

S2-02 giải quyết việc phát trạng thái theo nhà mà không chặn điều khiển và không mất đồng bộ âm thầm. Đã có projection, Event Hub, attach nguyên tử, queue có trần, quota, reset stream khi mất capture, hydrate an toàn với dữ liệu bền cũ, stale timer, hết hạn xác nhận và cảnh báo. Commit code `6ecfd24` đạt [CI](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47375112194) với 618 test PostgreSQL, eval 7/7, Mermaid 61/61 và Docker. F1 đã xử lý; F2/F3 mở cho S2-07/09. Mốc 2A còn S2-03/S2-04; P0 vẫn 7/18. [Hồ sơ](../../docs/05_backend/S2-02_REALTIME_EVENT_HUB.md), [thực thi](IMPLEMENTATION_REPORT.md), [QA](QUALITY_REPORT.md).

## Kết quả F4–F6 và S2-03 — 2026-12-06

S2-02 đã tích hợp: [PR #7](https://github.com/nguyenquangtiep/smart-home-future/pull/7) merge thành main `73d672a`, [CI main](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47377149827) đạt 620 test PostgreSQL, eval 7/7, Mermaid 65/65. Trên nhánh S2-03, ba lỗi nền từ review đã sửa: xác nhận và hết hạn không còn cùng thắng một lệnh (F4), projection có trần cứng (F5), cảnh báo lưu trữ phản ánh đúng kết quả chưa lưu (F6). S2-03 thêm cổng xác thực WebSocket trước accept, lease 15/30 s, kiểm lại không touch, thu hồi sau commit và worker có trần. Chưa có stream sản xuất; F7 là hợp đồng cho S2-04; F2/F3 mở cho S2-07/09. P0 vẫn 7/18; M-07-1/M-08/M-09 pending. [Hồ sơ](../../docs/05_backend/S2-03_WEBSOCKET_SECURITY.md), [thực thi](IMPLEMENTATION_REPORT.md), [QA](QUALITY_REPORT.md).

## Kết quả F8–F11 và S2-04 — 2026-12-06

S2-03 đã tích hợp: [PR #8](https://github.com/nguyenquangtiep/smart-home-future/pull/8) merge thành main `67dea62`, [CI main 47610782417](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47610782417) thành công với 712 test PostgreSQL, eval 7/7, Mermaid 69/69.

S2-04 hoàn thành phần mã của Sprint 2A: endpoint `/api/v1/homes/{home_id}/stream` gửi snapshot trước rồi sự kiện theo thứ tự, cắt client chậm có kiểm soát, dừng ngay khi mất quyền, giới hạn bắt tay theo IP, và chạy trên cấu hình uvicorn production đã kiểm (websockets-sansio, ping 20/10 s, tắt nén). Bốn lỗi nền F8–F11 được sửa trước trong commit riêng. Mã đóng 1008/1009/1011/1012/1013/4401 đã kiểm trên socket thật; regression PostgreSQL cục bộ 815 passed.

**Đánh giá mốc 2A:** đủ mã S2-01…S2-04 và bằng chứng chức năng cục bộ; **chưa** nghiệm thu đầy đủ vì AC-08-6/8/10 cần đo dưới tải (S2-11) và M-08-1/2/3 chưa đo. P0 vẫn 7/18. Tiếp theo: Sprint 2B (S2-05). [Hồ sơ](../../docs/05_backend/S2-04_WEBSOCKET_DELIVERY.md).

**Tích hợp S2-04:** [PR #9](https://github.com/nguyenquangtiep/smart-home-future/pull/9) merge thành main `e907343`, [CI main 47625211403](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47625211403) thành công (817 test PostgreSQL, eval 7/7, Mermaid 75/75, Docker). Bản bổ sung sau đó thêm bằng chứng `safety.alert` qua socket thật và 10 chu kỳ connect/disconnect; AC-08-10 chuyển sang IMPLEMENTED — VERIFIED LOCALLY, còn AC-08-6/8 PARTIAL.

## Kết quả F12–F13 và S2-05 — 2026-12-06

Sprint 2A đã tích hợp: [PR #9](https://github.com/nguyenquangtiep/smart-home-future/pull/9) (S2-04) và [PR #10](https://github.com/nguyenquangtiep/smart-home-future/pull/10) (bổ sung AC-08-1/10) merge, main `e7bfe45`, [CI main 47628150002](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47628150002) thành công với 819 test PostgreSQL, eval 7/7, Mermaid 75/75, Docker.

S2-05 mở Sprint 2B: vòng đời gateway có quản lý (`ManagedGateway`, `GatewaySupervisor`), factory theo kind trong DB, gateway tắt không mở mạng, ≤ 4 start trong ngân sách chung 30 s, chỉ gửi lệnh tới gateway sẵn sàng, resolver secret chính xác, chính sách URL/mạng/TLS, simulator có vòng đời, đối soát lệnh gián đoạn theo gateway đã đồng bộ. F12 và F13 được tái hiện bằng test trên code cũ rồi sửa trong commit riêng. Gateway HA hợp lệ vẫn fail-closed cho tới S2-06.

**Đánh giá:** AC-09-1/2/9/10/11 có bằng chứng Level A (PARTIAL — A); không tiêu chí tổng hợp nào đạt hoàn toàn. AC-08-6/8 PARTIAL; M-07-1, M-08-1/2/3, M-09, HA Level B/C pending. P0 vẫn 7/18. Tiếp theo: S2-06. [Hồ sơ](../../docs/07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md); số chạy thật ở [QA](QUALITY_REPORT.md).

## Kết quả F14–F16 và S2-06 — 2026-12-06

S2-05 đã merge qua [PR #11](https://github.com/nguyenquangtiep/smart-home-future/pull/11) (main `066dfce`, [CI main 47639089993](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47639089993), 928 test PostgreSQL).

S2-06 thêm client giao thức Home Assistant (`gateway/ha/`) thay chốt chặn `ADAPTER_NOT_IMPLEMENTED`: kết nối an toàn, xác thực, registry theo epoch, đăng ký trước snapshot, buffer có trần, heartbeat HA, kết nối lại có jitter và giới hạn tần suất. F14 (plaintext chỉ loopback), F15 (task/tài nguyên có chủ), F16 (`FAILED` lúc khởi động và lúc chạy) đã sửa với bằng chứng Level A.

**Đánh giá:** AC-09-2/3/8/10 PARTIAL — A; gateway HA chưa gửi lệnh, chưa phát `StateReport`. AC-08-6/8 PARTIAL; M-07-1, M-08-1/2/3, M-09, HA Level B/C pending. P0 7/18. Tiếp theo: S2-07.

## Kết quả F17–F20 và S2-07 — 2026-12-06

S2-06 đã merge qua [PR #12](https://github.com/nguyenquangtiep/smart-home-future/pull/12) (main `3b210b3`, [CI main 47658846898](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47658846898), 1006 test PostgreSQL).

S2-07 thêm ánh xạ trạng thái Home Assistant: mapper thuần cho tập con an toàn của 8 domain, hồ sơ tin cậy có phiên bản (mặc định không tin), và `HaMappingSink` báo cáo qua listener có phạm vi tới `ControlService`. Snapshot chỉ khôi phục kết nối; chỉ giá trị thay đổi mới được báo, với `observed_at` là revision HA. F17 (watermark xóa, sổ ghi có trần), F18 (deadline tuyệt đối), F19 (receipt lúc nhận), F20 (null khác thiếu) đã sửa; F2 và F3 sửa xong phần mapping, phần kết nối lại đầu-cuối còn cho S2-09.

**Đánh giá:** AC-09-1/3/4/5 và phần tiền đề của AC-09-6 có bằng chứng Level A (PARTIAL — A); gateway HA vẫn không gửi lệnh. AC-08-6/8 PARTIAL; M-07-1, M-08-1/2/3, M-09, HA Level B/C pending. P0 7/18. Tiếp theo: S2-08.

## Kết quả S2-08 và F21–F24 — 2026-12-07

- **Mục tiêu.** Nối gateway HA với đường lệnh duy nhất, sửa F21–F24 trước khi bật dispatch, và chứng minh vòng đời lệnh bằng server HA giả trên loopback.
- **Đã làm (commit `e24320d`).** F21 (tin cậy theo từng revision), F22 (metadata nhận đầu cuối và ranh giới gửi), F23 (xung đột và vô hiệu hóa epoch), F24 (admission theo capability và correlation bắt buộc), `send()` với 11 tổ hợp service đã duyệt, báo cáo trước ACK, ACK trễ, không gửi lại.
- **Kiểm chứng.** CI PR #14: 1209 passed, 0 failed trên PostgreSQL bắt buộc; eval 7/7; Mermaid 97/97. Cục bộ: 1035 passed; `test_slow_client_is_cut_with_1013` lỗi trên máy Windows nhưng đạt trên CI.
- **Chưa đạt.** Level B, Level C, M-07-1, M-08, M-09 và P0 7/18 vẫn chờ. Kiểm thử PostgreSQL bắt buộc và REST→PostgreSQL→HA phải chờ CI.
- **Hồ sơ chi tiết:** [S2-08](../../docs/07_iot_engineering/S2-08_HA_DISPATCH_VERIFICATION.md).

## Cập nhật S2-09 — 2026-12-07 (Level A hoàn tất)

Tóm tắt: S2-09 bảo đảm đường Home Assistant chịu được lỗi mạng, hủy giữa chừng, khởi động lại và nạp lại hồ sơ khi đang chạy. Trạng thái: **Level A hoàn tất** trên HEAD `0ccc374` (PR #16, chờ merge), ngày 2026-12-07. CI bắt buộc run `47795008088`: thành công, 1283 passed, 0 skipped, Evaluation 7/7, Mermaid 103/103, Docker smoke đạt. Các commit chính trong phiên: `b43c982`, `9d028e3`, `de8d0ac`, `89b7768`, `1e03928`, `62654cb`, `4ed03b3`, `ea17e9b` (audit nạp lại và đa gateway), `0ccc374` (sửa fixture cách ly nhà). Hai run trước đó thất bại: lỗi xác thực payload (đã sửa) và fixture cách ly nhà (đã sửa); các run này không dùng làm bằng chứng cho HEAD. Giới hạn không chặn: không có trình duyệt thật (client WebSocket mạng là phạm vi Backend); không có trigger nạp lại trên Windows; lịch sử revision chỉ trong tiến trình; nguyên nhân slow-client 1013 trên Windows chưa xác định, chuyển S2-11; phân loại lỗi HA cần Mức B; Mức B, Mức C, M-07-1, M-08, M-09 chưa thực hiện; P0 giữ 7/18. Bước tiếp theo: merge PR #16 khi CI của HEAD cuối xanh; sau merge kiểm tra CI của main; S2-11 nhận điều tra tải slow-client và đo M-08; Mức B và C là bước sau, không thuộc S2-09.

## Cập nhật S2-10 — 2026-12-07 (PARTIAL)

Trạng thái: **PARTIAL** (ngày 2026-12-07). Nhánh `feat/s2-10-integration-ha-lab` từ `main` `56607f2`. Gói A (củng cố Level A, ca quyền người phê duyệt trong HA) đã thực hiện. Gói B (lab Level B tái lập được) có mã và script, chưa chạy. Gói C (Level B trên HA thật) **BLOCKED**: Docker daemon không chạy trên máy hiện tại và chưa có môi trường lab được ủy quyền. Level C chờ phần cứng. P0 giữ 7/18. Chi tiết: [S2-10](../../docs/08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md). Chạy cục bộ: `test_s2_10_approver_authority_ha.py` 2 ca (3/3 lần đạt). Gói lab: `lab/ha-level-b/` gồm compose, script cổng, CA lab, cấu hình demo, smoke test. Giới hạn: Level B, C, M-07-1, M-08, M-09 chưa thực hiện.
