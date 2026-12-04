# Báo cáo thực hiện — Thiết kế và tổ chức tài liệu

> **Hiện hành S2-02 — 2026-12-04:** Projection và Event Hub có giới hạn đã có code và kiểm thử trên nhánh `feat/s2-02-realtime-event-hub`; xem phần S2-02 phía dưới. P0 vẫn 7/18.

> **Trước đó, S2-01 — 2026-12-04:** Nền evidence/events đã có code và kiểm thử; P0 vẫn 7/18. Xem phần S2-01 phía dưới và [QUALITY_REPORT](QUALITY_REPORT.md). Các đoạn thiết kế/migration cũ được giữ như lịch sử, không phải trạng thái hiện tại.

## Hồ sơ lịch sử trước S2-01

## Lượt tái tổ chức repository

Trước: tài liệu nằm phẳng trong docs/, ADR/LLD/API/assets chia theo loại, báo cáo chưa tập trung. Sau: mười thư mục bộ phận với README, docs/README và reports gồm tổng quan/status/walkthrough/decision register/learning guide cùng bốn báo cáo mỗi sprint. Manifest lưu owner/classification/dependencies cho từng file gốc; git mv giữ lịch sử. Relocator resolve link theo thư mục cũ, ánh xạ destination rồi tính relative path từ vị trí mới; URL commit-specific không đổi.

Không sửa production để đáp ứng tổ chức bộ phận. Tests và renderer mở rộng discovery thay vì bỏ tài liệu đã chuyển. Lỗi tham chiếu được kiểm toàn cây và regression manifest; SVG giữ bytes gốc. Hướng dẫn cài đặt gốc còn trong README. Policy AGENTS mới phân biệt review kỹ thuật, escalation cần người và routine work tự chủ. Bằng chứng test thực và limitation xem QUALITY_REPORT; bước sau khi merge là S2-01 của Sprint2A, không triển khai trong PR này.

> **Tóm tắt.** R1–R5 resolved ở thiết kế; D1–D7 approved; production chưa bắt đầu. 2A/2B/2C/2D đều NOT IMPLEMENTED. Baseline tham chiếu: `763aa558,085cdd5,31f23cb`. Đây là tổng hợp từ bằng chứng repository, không dựng hồ sơ phê duyệt còn thiếu.

Nguồn: [nhật ký](../../docs/01_project_management/IMPLEMENTATION_LOG.md), [nghiệm thu Sprint1](../../docs/08_quality_assurance/SPRINT1_ACCEPTANCE.md), [review Sprint2](../../docs/03_architecture/SPRINT2_DESIGN_REVIEW.md), [kế hoạch](../../docs/01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md). Hồ sơ riêng từng task không có trong nguồn được coi là chưa có thông tin, không suy diễn hoàn tất.

PM điều phối scope; Architecture sở hữu contract; Backend thực hiện nền; QA kiểm test; Security review quyền/evidence; DevOps kiểm CI/Docker; IoT thiết kế HA nhưng chưa physical validation. Frontend/AI nâng cao OUT OF SCOPE ở lượt tổ chức, không tạo báo cáo triển khai giả. Đầu ra là tài liệu và evidence liên kết; dữ liệu đi theo REST→control→gateway, còn lượt migration chỉ thay đường dẫn tài liệu. Lỗi link do relocation được sửa tương đối và kiểm toàn cây; không đổi production để vượt test.

Giới hạn: chưa đo máy đích, chưa kiểm HA/thiết bị thật; các đề xuất của AI không phải human approval. Bước tiếp theo theo [status](../PROJECT_STATUS.md). Báo cáo cuối migration/test/CI được bổ sung khi có kết quả thực, không lấy số baseline làm kết quả mới.

## S2-01 — hợp đồng evidence/events đã có code

Sau PR #5, hook `_invalidate` được hoàn thiện để capture mọi thiết bị bị thay đổi quality khi gateway epoch đổi, kể cả nhánh report trả sớm. Regression mới kiểm đủ tập device ID và quality untrusted trong payload bất biến. Đây là sửa tính đầy đủ của capture cho S2-01, chưa phải fan-out S2-02; kết quả ở QUALITY_REPORT.

Baseline `83f1cc5c9995d6597d3e28297a369ed775225679`, nhánh `feat/s2-01-evidence-event-contracts`. Pending trước save trước đây có thể nhận nhầm report bên ngoài; adopt từ retained observation có thể dùng lại bằng chứng đã hỏng. Nay gate chưa mở cho đến boundary sau commit; predicate chung kiểm receipt/revision/deadline/epoch/generation/profile/quality/value/context, consume trước await. Simulator giữ source simulated, real report thiếu bằng chứng bị chặn.

Các file chính: domain/evidence.py và state.py; gateway/base.py, dispatch.py, simulator.py; control/events.py và execution.py; realtime/contracts.py; persistence/base.py, memory.py, postgres.py. Không có migration hoặc dependency mới, REST/auth/RBAC/policy không đổi đường gọi. Preload query giới hạn theo home/status, overflow rõ ràng. Capture sao chép public allowlist, không giữ CommandRecord mutable.

[Hồ sơ chi tiết](../../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) chứa dữ liệu vào/ra, ba sequence diagram, race, failure và test theo tên thực. Lần regression đầu phát hiện timezone từ PG và fixture timeout cũ chưa tính dispatch+verify; đã chuẩn hóa UTC khi capture và đặt dispatch budget nhỏ trong fixture, giữ assertion. Không nới schema hoặc bỏ test. Bàn giao S2-02: projection/attach/queue/bytes/alerts/resync; chưa hub, WS, HA networking hoặc hardware.

## S2-02 — projection và Event Hub đã có code

**Vì sao:** S2-01 capture bản công khai nhưng chưa có nơi nhận; dashboard/3D cần snapshot rồi thay đổi theo thứ tự, và phải biết khi bị lệch. **Cách làm:** hub đồng bộ trên một event loop, projection chỉ giữ trạng thái hiện tại, mọi mất mát buộc resnapshot. **Luồng dữ liệu:** `ControlService` mutation → `CapturedEvent` → `EventHub.capture` (generation, ownership, projection, `seq`, tuần tự hóa một lần) → `Subscription` từng kết nối; khởi động: recover → resync → reconcile → hydrate (preload có giới hạn, so revision, `adopt_awaiting` + `rebuild`) → scheduler.

**File:** mới `realtime/limits.py`, `queue.py`, `projection.py`, `alerts.py`, `hub.py`, `service.py`; sửa có giới hạn `control/execution.py` (điểm đọc đồng bộ, `adopt_awaiting`, `expire_due_confirmations`, cảnh báo lưu trữ, ghi nhớ lưu thất bại), `bootstrap.py`, `api/main.py`. Không migration, dependency, endpoint hay thay đổi REST/auth/RBAC/policy.

**Test:** 51 ca mới (33 hub, 15 service, 3 startup gồm 2 PostgreSQL). **Kết quả:** xem [QUALITY_REPORT](QUALITY_REPORT.md). **Sửa trong quá trình làm:** fixture giữ đồng hồ UTC cố định làm báo cáo lệnh trùng thời điểm seed và bị quy tắc equal-time vô hiệu hóa — sửa fixture, không đổi production; rà soát phát hiện `check()` không thử lại `REBUILD_FAILED` — đã sửa kèm assertion; dựng cảnh báo lưu trữ được bọc để không thể ném lỗi trong đường lưu best effort.

**Giới hạn:** chưa transport/auth, chưa biến môi trường realtime, `GATEWAY_OFFLINE` chưa có nguồn, lệnh gián đoạn lúc khởi động chưa sinh `COMMAND_UNVERIFIED`, chưa đo M-08. **Bước kế:** S2-03. [Hồ sơ chi tiết](../../docs/05_backend/S2-02_REALTIME_EVENT_HUB.md).
