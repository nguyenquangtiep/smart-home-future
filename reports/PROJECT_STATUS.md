# Trạng thái dự án

> **2026-12-06 — báo cáo thủ công, không phải monitoring trực tiếp.** Baseline main `67dea622823d0735d154ecc82565123ff7135269` ([PR #8](https://github.com/nguyenquangtiep/smart-home-future/pull/8) đã merge; [CI main 47610782417](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47610782417) thành công với 712 test PostgreSQL, eval 7/7, Mermaid 69/69). S2-01, S2-02, S2-03 đã tích hợp. Task hiện hành: sửa F8–F11 và S2-04 trên nhánh `feat/s2-04-websocket-delivery`.

| Mục | Hiện trạng |
|---|---|
| Mục tiêu | Nhà thông minh theo bằng chứng, local-first, tài nguyên học kỹ thuật |
| Giai đoạn SDLC | Triển khai Sprint 2A, task S2-04 (task cuối của 2A); S2-01…S2-03 đã tích hợp |
| Hoàn tất trong code nhánh | F8 (thu hồi trong lúc bắt tay), F9 (sức chứa authorization nguyên tử), F10 (kết quả kiểm lại muộn không hồi sinh), F11 (kiểm lại người duyệt sau claim); endpoint `/api/v1/homes/{home_id}/stream`: snapshot trước, FIFO text frame, sender/receiver có giám sát, timeout gửi 2 s, F7, giới hạn bắt tay 16/5 s và 20/phút/IP, `SMARTHOME_REALTIME_*`, server production websockets-sansio (ping 20/10 s, tắt nén, inbound 4 KiB), harness client |
| Đang làm | Bổ sung bằng chứng nghiệm thu AC-08-1/10 sau tích hợp |
| Tiến độ | P0 **7/18**; không đánh dấu P0-08/09 hoàn tất |
| Mốc Sprint 2A | Mã đủ S2-01…S2-04; AC-08 chức năng có bằng chứng cục bộ; AC-08-6/8 PARTIAL chờ đo dưới tải (S2-11) — chưa nghiệm thu đầy đủ |
| Tiếp theo | Sprint 2B: S2-05 vòng đời gateway; S2-07/S2-09 với F2/F3; S2-11 đo M-08 |
| Chưa làm | HA client, thử B/C, UI/3D, AI nâng cao, 2B–2D |
| Rủi ro | M-07-1 máy đích, M-08 realtime LAN, M-09 phần cứng đều pending; F2/F3 mở cho S2-07/09 |
| Giới hạn | Bằng chứng transport là uvicorn loopback một máy; proxy WSS chưa kiểm; frame đã gửi không thu hồi được; giới hạn IP trong một tiến trình; `GATEWAY_OFFLINE` chưa có nguồn phát |
| Quyết định | Không có gate duyệt thường lệ mới; safety/profile vật lý giữ quyền chủ dự án |
| Bằng chứng | [Hồ sơ S2-04 và F7–F11](../docs/05_backend/S2-04_WEBSOCKET_DELIVERY.md), [QA](sprint-02/QUALITY_REPORT.md), [thực thi](sprint-02/IMPLEMENTATION_REPORT.md), [nghiệm thu](../docs/08_quality_assurance/SPRINT2_ACCEPTANCE.md) |

Kết quả chạy thật của nhánh ghi ở [QUALITY_REPORT](sprint-02/QUALITY_REPORT.md); CI và trạng thái tích hợp cuối ghi ở PR, không dùng CI baseline thay check mới.

## Lịch sử S2-04

Nhánh `feat/s2-04-websocket-delivery` (commit `609c8dd` sửa F8–F11, `f4f009a` transport, `e5f3a8f` tài liệu, `bdd6592` sửa test F11 chập chờn) **đã tích hợp**: [PR #9](https://github.com/nguyenquangtiep/smart-home-future/pull/9) merge thành main `e907343`; [CI main 47625211403](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47625211403) thành công với 817 test PostgreSQL bắt buộc, eval 7/7, Mermaid 75/75, Docker. CI đầu của PR lỗi 1/817 do test chờ theo số vòng lặp, đã sửa trước khi merge.

## Lịch sử S2-03

Nhánh `feat/s2-03-websocket-security` (commit `7312605` sửa F4–F6, `3d41ba6` code S2-03, `d206782` tài liệu) **đã tích hợp**: [PR #8](https://github.com/nguyenquangtiep/smart-home-future/pull/8) merge thành main `67dea62`; [CI main 47610782417](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47610782417) thành công với 712 test PostgreSQL bắt buộc, eval 7/7, Mermaid 69/69, Docker. Review sau tích hợp ghi F8–F11, xử lý trong task S2-04.

## Lịch sử S2-02

Commit code S2-02 `6ecfd24` đã đạt [CI](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47375112194): 618 test với PostgreSQL bắt buộc, eval 7/7, Mermaid 61/61, Docker. **Đã tích hợp:** [PR #7](https://github.com/nguyenquangtiep/smart-home-future/pull/7) merge ngày 2026-12-04 thành main `73d672a`; [CI main 47377149827](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47377149827) thành công với 620 test PostgreSQL, eval 7/7, Mermaid 65/65. Review sau tích hợp ghi F4–F7, xử lý trong task S2-03.

## Lịch sử S2-01

Commit đã được CI kiểm chứng: `002491b0ae3c41f41052a9649fc36bbe151dbbf4`; [CI thành công](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47357996362) với 566 test PostgreSQL, eval7/7, Mermaid61/61 và Docker. [PR #5](https://github.com/nguyenquangtiep/smart-home-future/pull/5) là hồ sơ review/checks và trạng thái tích hợp đúng HEAD cuối. Báo cáo này chốt trước tích hợp; task tiếp theo sau khi checks cuối đạt là S2-02, không cần phê duyệt thường lệ mới.

Giám đốc có thể đọc [hồ sơ code](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) và [Learning Guide](LEARNING_GUIDE.md). Trạng thái tích hợp và kết quả đúng SHA sẽ ghi ở PR; không dùng CI baseline để thay kiểm nhánh mới.

**Sau tích hợp PR #5:** main `d1171379997cb2d6361c7a524d818ff8f9109891`, nội dung khớp HEAD0e65d51 đã kiểm. Rà soát tiếp phát hiện hook capture chưa phủ mọi thiết bị khi epoch gateway đổi; đã bổ sung capture trong `_invalidate` và regression, nhóm kiểm liên quan đạt234 ca. Bản bổ sung vẫn thuộc S2-01, không triển khai hub; cần full PostgreSQL/CI trên bản sửa trước tích hợp. Tiến độ P0 và phép đo giữ nguyên.

**Chốt bản sửa capture:** commit `50c9606c7160c1cf47bfd916c72ac108dcafdbdf` đã đạt **567 test PostgreSQL**, eval7/7, Mermaid61/61 và Docker trên [CI](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47361336836). [PR #6](https://github.com/nguyenquangtiep/smart-home-future/pull/6) ghi checks và trạng thái tích hợp bản hoàn thiện S2-01. S2-01 hoàn tất về code và bằng chứng tự động; bước kế là S2-02 sau required checks của commit báo cáo cuối. HA B/C và mọi benchmark vẫn pending.
