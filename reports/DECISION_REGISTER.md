# Sổ chỉ mục quyết định

> **Tóm tắt.** ADR vẫn là nguồn chuẩn kiến trúc. Bảng này chỉ dẫn đến quyết định, không sao chép một ADR thứ hai hoặc giả phê duyệt.

| ID | Chủ thể / phạm vi | Người quyết định, ngày, trạng thái | Nguồn và khi xem lại |
|---|---|---|---|
| D1–D7 | WS/hub, quyền15/30s, evidenceR1–R3, WSS/secrets, limits/workload, mốc2A–2D, profile theo capability | Giám đốc,2026-12-04, APPROVED thiết kế tại763aa558; không nghiệm thu implementation | [Hồ sơ chính thức](../docs/03_architecture/SPRINT2_DESIGN_REVIEW.md); đổi scope/trust/kiến trúc lớn phải xem lại |
| ADR0007 | Realtime trong tiến trình, snapshot thay replay bền | Accepted theo D1/D2/D5 | [ADR0007](../docs/03_architecture/adr/0007-realtime-websocket-per-home.md); xem lại khi multi-instance hoặc durable event cần thiết |
| ADR0009 | WSS và chất lượng bằng chứng | Accepted; thay riêng plaintext transport của0004 | [ADR0009](../docs/03_architecture/adr/0009-ha-transport-evidence-boundary.md); giữ HA adapter, xem lại khi nguồn bằng chứng đổi |
| ADR0008 | Deployment topology | Proposed, chưa tự duyệt | [ADR0008](../docs/03_architecture/adr/0008-local-deployment-topology.md) |
| GOV-01 | Tài liệu theo bộ phận, reports tập trung, giữ source | Giám đốc giao phạm vi qua hội thoại hiện tại; migration phải qua quality gates | Manifest và PR migration; không dựng form phê duyệt lịch sử |
| GOV-02 | Tự chủ trong work package, ghi rationale/evidence, escalation có lý do | Giám đốc thay quy trình qua chỉ đạo mới,2026-12-04 | AGENTS là chính sách hiện hành; không xóa runtime safety confirmation hoặc quyền duyệt profile vật lý |

Các lựa chọn kỹ thuật thường lệ do vai trò phụ trách ghi lý do, trade-off, test và trạng thái. Thiếu form không phải blocker kỹ thuật. Mọi phê duyệt con người trong lịch sử chỉ được dẫn đúng nguồn; CI không là chữ ký của Giám đốc.

## Quyết định thực thi S2-01 — 2026-12-04

| ID | Vai trò chịu trách nhiệm | Lựa chọn và lý do | Đánh đổi / bằng chứng / xem lại |
|---|---|---|---|
| S201-T1 | Architecture/Backend | ContextVar callback tại send boundary; simulator có entry tương thích | Không coi pre-send await là gửi thật; test real adapter barrier. Xem lại khi adapter lifecycle xuất hiện |
| S201-T2 | IoT/Security | Registry profile theo device/capability, mặc định rỗng | Fail-closed; chưa loader vận hành và qualification. Chủ dự án vẫn duyệt profile vật lý |
| S201-T3 | Backend/QA | Invalidation theo thiết bị, deadline tuyệt đối 3+5 s, predicate chung | Bảo thủ có thể không xác minh dù thiết bị đã đổi; không tự resend; test clock/barrier |
| S201-T4 | Architecture | Frozen DTO và synchronous sink, preload limit+1 | Chưa fan-out/resync; S2-02 sở hữu consistency và giới hạn bytes |

Đây là quyết định kỹ thuật thực thi trong scope D1–D7, không phải phê duyệt con người mới hoặc thay ADR. [Hồ sơ triển khai](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) giải thích nguồn và giới hạn.

## Quyết định thực thi S2-02 — 2026-12-04

| ID | Vai trò chịu trách nhiệm | Lựa chọn và lý do | Đánh đổi / bằng chứng / xem lại |
|---|---|---|---|
| S202-T1 | Architecture/Backend | Sau hydrate, runtime ControlService là nguồn chuẩn; rebuild không đọc DB | Loại race async/sync và bản ghi DB cũ; qua restart thì DB là nguồn duy nhất. Test F1 trong hồ sơ |
| S202-T2 | Backend/Security | Quota giữ đến `release()` kể cả sau overflow; queue bị xóa ngay | Client không mở socket mới khi socket cũ chưa đóng; transport phải luôn `release()` trong `finally` |
| S202-T3 | Architecture/QA | Mất capture → vô hiệu hóa cả nhà, rebuild gộp qua một `call_soon`, không task mỗi event | Mọi subscriber nhà đó phải resnapshot; đổi lại không bao giờ giao chuỗi thiếu |
| S202-T4 | Backend | Lệnh chờ xác nhận sau restart được `adopt_awaiting` vào runtime; ghi nhớ có trần 1024 lệnh lưu thất bại | Vượt trần → `DURABLE_STATE_UNCERTAIN` fail-closed thay vì tin DB |
| S202-T5 | Product/Security | `ALERT_LIMIT` không tự hết; `STORAGE_DEGRADED` mức critical, dẫn xuất lại từ runtime | Tránh tuyên bố sai "không bỏ sót"; xem lại khi có metric/alert vận hành |

Đây là quyết định kỹ thuật trong scope D1–D7 và ADR 0007, không phải phê duyệt con người mới. [Hồ sơ triển khai](../docs/05_backend/S2-02_REALTIME_EVENT_HUB.md).
