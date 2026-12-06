# Trạng thái dự án

> **2026-12-06 — báo cáo thủ công, không phải monitoring trực tiếp.** Baseline main `066dfce4845cc2af0214267fc27bce9302c46d29` ([PR #11](https://github.com/nguyenquangtiep/smart-home-future/pull/11) đã merge S2-05 và F12–F13; [CI main 47639089993](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47639089993) thành công với 928 test PostgreSQL, eval 7/7, Mermaid 81/81, Docker). S2-01…S2-05 đã tích hợp. Task hiện hành: S2-06 và F14–F16 trên nhánh `feat/s2-06-ha-websocket-client` (Sprint 2B).

| Mục | Hiện trạng |
|---|---|
| Mục tiêu | Nhà thông minh theo bằng chứng, local-first, tài nguyên học kỹ thuật |
| Giai đoạn SDLC | Triển khai Sprint 2B, task S2-06; S2-05 đã merge ([PR #11](https://github.com/nguyenquangtiep/smart-home-future/pull/11)) |
| Hoàn tất trong code nhánh | Client giao thức Home Assistant `gateway/ha/` (kết nối tới IP đã kiểm, TLS theo tên cấu hình, không proxy/redirect; `auth_required → auth → auth_ok`; một vòng nhận, registry theo epoch ≤ 64; subscribe trước snapshot, buffer đồng bộ; hàng đợi báo cáo 1 024 / 4 MiB; ping 20 s/pong 10 s; full jitter ≤ 60 s, ≤ 6 lần/phút); F14 (plaintext chỉ tới loopback), F15 (task/tài nguyên gateway có chủ), F16 (`FAILED` cho lỗi nghiêm trọng lúc khởi động và lúc chạy); `commands_enabled=False` cho HA; `websockets>=17,<18` trực tiếp |
| Đang làm | Tích hợp S2-06 sau khi CI đạt |
| Tiến độ | P0 **7/18**; không đánh dấu P0-08/09 hoàn tất |
| Mốc Sprint 2A | Mã đủ S2-01…S2-04; AC-08-6/8 PARTIAL chờ đo dưới tải (S2-11) — chưa nghiệm thu đầy đủ |
| Tiếp theo | S2-07 mapping capability (bật lệnh theo mapping, `StateReport` từ ledger); S2-08 dispatch; S2-09 với F2/F3; S2-11 đo M-08 |
| Chưa làm | Mapping/dispatch HA, thử B/C, UI/3D, AI nâng cao, phần còn lại 2B–2D |
| Rủi ro | M-07-1 máy đích, M-08 realtime LAN, M-09 phần cứng, HA Level B/C đều pending; F2/F3 mở cho S2-07/09 |
| Giới hạn | AC-09-2/3/8/10 chỉ có bằng chứng Level A (server HA giả loopback, chứng chỉ tổng hợp); gateway HA chưa gửi lệnh và chưa phát `StateReport`; thread `getaddrinfo` không dừng được khi hủy; trần 4 MiB không phải tổng bộ nhớ; bằng chứng transport realtime vẫn là uvicorn loopback một máy |
| Quyết định | Không có gate duyệt thường lệ mới; safety/profile vật lý giữ quyền chủ dự án |
| Bằng chứng | [Hồ sơ S2-06 và F14–F16](../docs/07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md), [kế hoạch Level B](../docs/08_quality_assurance/S2-06_HA_LEVEL_B_LAB_PLAN.md), [QA](sprint-02/QUALITY_REPORT.md), [thực thi](sprint-02/IMPLEMENTATION_REPORT.md), [nghiệm thu](../docs/08_quality_assurance/SPRINT2_ACCEPTANCE.md) |

Kết quả chạy thật của nhánh ghi ở [QUALITY_REPORT](sprint-02/QUALITY_REPORT.md); CI và trạng thái tích hợp cuối ghi ở PR, không dùng CI baseline thay check mới.

## Lịch sử S2-06

Nhánh `feat/s2-06-ha-websocket-client` tách commit sửa F14–F16 (`endpoint.py`, `lifecycle.py`, ranh giới `commands_enabled`) khỏi commit client giao thức và commit tài liệu; trạng thái tích hợp ghi ở PR.

## Lịch sử S2-05

Nhánh `feat/s2-05-gateway-lifecycle` tách commit sửa F12–F13 khỏi commit vòng đời gateway và commit tài liệu. Đã merge qua [PR #11](https://github.com/nguyenquangtiep/smart-home-future/pull/11) thành main `066dfce`; [CI main 47639089993](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47639089993) thành công với 928 test PostgreSQL.

## Lịch sử S2-04

Nhánh `feat/s2-04-websocket-delivery` (commit `609c8dd` sửa F8–F11, `f4f009a` transport, `e5f3a8f` tài liệu, `bdd6592` sửa test F11 chập chờn) **đã tích hợp**: [PR #9](https://github.com/nguyenquangtiep/smart-home-future/pull/9) merge thành main `e907343`; [CI main 47625211403](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47625211403) thành công với 817 test PostgreSQL bắt buộc, eval 7/7, Mermaid 75/75, Docker. CI đầu của PR lỗi 1/817 do test chờ theo số vòng lặp, đã sửa trước khi merge. Bản bổ sung nghiệm thu [PR #10](https://github.com/nguyenquangtiep/smart-home-future/pull/10) (test `safety.alert` qua socket thật, 10 chu kỳ connect/disconnect, tắt máy < 5 s) merge thành main `e7bfe45`; [CI main 47628150002](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47628150002) thành công với 819 test PostgreSQL.

## Lịch sử S2-03

Nhánh `feat/s2-03-websocket-security` (commit `7312605` sửa F4–F6, `3d41ba6` code S2-03, `d206782` tài liệu) **đã tích hợp**: [PR #8](https://github.com/nguyenquangtiep/smart-home-future/pull/8) merge thành main `67dea62`; [CI main 47610782417](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47610782417) thành công với 712 test PostgreSQL bắt buộc, eval 7/7, Mermaid 69/69, Docker. Review sau tích hợp ghi F8–F11, xử lý trong task S2-04.

## Lịch sử S2-02

Commit code S2-02 `6ecfd24` đã đạt [CI](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47375112194): 618 test với PostgreSQL bắt buộc, eval 7/7, Mermaid 61/61, Docker. **Đã tích hợp:** [PR #7](https://github.com/nguyenquangtiep/smart-home-future/pull/7) merge ngày 2026-12-04 thành main `73d672a`; [CI main 47377149827](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47377149827) thành công với 620 test PostgreSQL, eval 7/7, Mermaid 65/65. Review sau tích hợp ghi F4–F7, xử lý trong task S2-03.

## Lịch sử S2-01

Commit đã được CI kiểm chứng: `002491b0ae3c41f41052a9649fc36bbe151dbbf4`; [CI thành công](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47357996362) với 566 test PostgreSQL, eval7/7, Mermaid61/61 và Docker. [PR #5](https://github.com/nguyenquangtiep/smart-home-future/pull/5) là hồ sơ review/checks và trạng thái tích hợp đúng HEAD cuối. Báo cáo này chốt trước tích hợp; task tiếp theo sau khi checks cuối đạt là S2-02, không cần phê duyệt thường lệ mới.

Giám đốc có thể đọc [hồ sơ code](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) và [Learning Guide](LEARNING_GUIDE.md). Trạng thái tích hợp và kết quả đúng SHA sẽ ghi ở PR; không dùng CI baseline để thay kiểm nhánh mới.

**Sau tích hợp PR #5:** main `d1171379997cb2d6361c7a524d818ff8f9109891`, nội dung khớp HEAD0e65d51 đã kiểm. Rà soát tiếp phát hiện hook capture chưa phủ mọi thiết bị khi epoch gateway đổi; đã bổ sung capture trong `_invalidate` và regression, nhóm kiểm liên quan đạt234 ca. Bản bổ sung vẫn thuộc S2-01, không triển khai hub; cần full PostgreSQL/CI trên bản sửa trước tích hợp. Tiến độ P0 và phép đo giữ nguyên.

**Chốt bản sửa capture:** commit `50c9606c7160c1cf47bfd916c72ac108dcafdbdf` đã đạt **567 test PostgreSQL**, eval7/7, Mermaid61/61 và Docker trên [CI](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47361336836). [PR #6](https://github.com/nguyenquangtiep/smart-home-future/pull/6) ghi checks và trạng thái tích hợp bản hoàn thiện S2-01. S2-01 hoàn tất về code và bằng chứng tự động; bước kế là S2-02 sau required checks của commit báo cáo cuối. HA B/C và mọi benchmark vẫn pending.
