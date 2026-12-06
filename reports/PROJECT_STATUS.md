# Trạng thái dự án

> **2026-12-06 — báo cáo thủ công, không phải monitoring trực tiếp.** Baseline main `73d672a0f59b23e7bcb19decee64c6db82db97c0` (PR #7 đã merge; S2-01 và S2-02 hoàn tất về code và bằng chứng tự động). Task hiện hành: sửa F4–F6 và S2-03 trên nhánh `feat/s2-03-websocket-security`.

| Mục | Hiện trạng |
|---|---|
| Mục tiêu | Nhà thông minh theo bằng chứng, local-first, tài nguyên học kỹ thuật |
| Giai đoạn SDLC | Triển khai Sprint 2A, task S2-03; S2-01 và S2-02 đã tích hợp |
| Hoàn tất trong code nhánh | F4 (một người quyết định giữa xác nhận và hết hạn, ghi bền có điều kiện), F5 (trần projection 200/500/128 lúc thay đổi), F6 (cảnh báo lưu trữ dẫn xuất từ kết quả chưa lưu); cổng WebSocket default-deny, Origin/subprotocol, phiên và membership trước accept, lease 15/30 s đơn điệu, kiểm lại không touch, thu hồi sau commit, worker kiểm lại có trần |
| Đang làm | Review, tài liệu và tích hợp PR S2-03 |
| Tiến độ | P0 **7/18**; không đánh dấu P0-08/09 hoàn tất |
| Tiếp theo | S2-04 endpoint stream và transport (sender/receiver, send timeout, ping/pong, F7) |
| Chưa làm | Route stream sản xuất, HA client, thử B/C, UI/3D, AI nâng cao, 2B–2D |
| Rủi ro | M-07-1 máy đích, M-08 realtime LAN, M-09 phần cứng đều pending; F2/F3 mở cho S2-07/09; F7 mở cho S2-04 |
| Giới hạn | Bằng chứng WebSocket là fixture; CLI/SQL phát hiện trong ~17 s; chưa biến môi trường realtime; `GATEWAY_OFFLINE` chưa có nguồn phát |
| Quyết định | Không có gate duyệt thường lệ mới; safety/profile vật lý giữ quyền chủ dự án |
| Bằng chứng | [Hồ sơ S2-03 và F4–F7](../docs/05_backend/S2-03_WEBSOCKET_SECURITY.md), [QA](sprint-02/QUALITY_REPORT.md), [thực thi](sprint-02/IMPLEMENTATION_REPORT.md) |

Kết quả chạy thật của nhánh ghi ở [QUALITY_REPORT](sprint-02/QUALITY_REPORT.md); CI và trạng thái tích hợp cuối ghi ở PR, không dùng CI baseline thay check mới.

## Lịch sử S2-02

Commit code S2-02 `6ecfd24` đã đạt [CI](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47375112194): 618 test với PostgreSQL bắt buộc, eval 7/7, Mermaid 61/61, Docker. **Đã tích hợp:** [PR #7](https://github.com/nguyenquangtiep/smart-home-future/pull/7) merge ngày 2026-12-04 thành main `73d672a`; [CI main 47377149827](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47377149827) thành công với 620 test PostgreSQL, eval 7/7, Mermaid 65/65. Review sau tích hợp ghi F4–F7, xử lý trong task S2-03.

## Lịch sử S2-01

Commit đã được CI kiểm chứng: `002491b0ae3c41f41052a9649fc36bbe151dbbf4`; [CI thành công](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47357996362) với 566 test PostgreSQL, eval7/7, Mermaid61/61 và Docker. [PR #5](https://github.com/nguyenquangtiep/smart-home-future/pull/5) là hồ sơ review/checks và trạng thái tích hợp đúng HEAD cuối. Báo cáo này chốt trước tích hợp; task tiếp theo sau khi checks cuối đạt là S2-02, không cần phê duyệt thường lệ mới.

Giám đốc có thể đọc [hồ sơ code](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) và [Learning Guide](LEARNING_GUIDE.md). Trạng thái tích hợp và kết quả đúng SHA sẽ ghi ở PR; không dùng CI baseline để thay kiểm nhánh mới.

**Sau tích hợp PR #5:** main `d1171379997cb2d6361c7a524d818ff8f9109891`, nội dung khớp HEAD0e65d51 đã kiểm. Rà soát tiếp phát hiện hook capture chưa phủ mọi thiết bị khi epoch gateway đổi; đã bổ sung capture trong `_invalidate` và regression, nhóm kiểm liên quan đạt234 ca. Bản bổ sung vẫn thuộc S2-01, không triển khai hub; cần full PostgreSQL/CI trên bản sửa trước tích hợp. Tiến độ P0 và phép đo giữ nguyên.

**Chốt bản sửa capture:** commit `50c9606c7160c1cf47bfd916c72ac108dcafdbdf` đã đạt **567 test PostgreSQL**, eval7/7, Mermaid61/61 và Docker trên [CI](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47361336836). [PR #6](https://github.com/nguyenquangtiep/smart-home-future/pull/6) ghi checks và trạng thái tích hợp bản hoàn thiện S2-01. S2-01 hoàn tất về code và bằng chứng tự động; bước kế là S2-02 sau required checks của commit báo cáo cuối. HA B/C và mọi benchmark vẫn pending.
