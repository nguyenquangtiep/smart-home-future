# Trạng thái dự án

> **2026-12-04 — báo cáo thủ công, không phải monitoring trực tiếp.** Baseline main `83f1cc5c9995d6597d3e28297a369ed775225679`, PR #3/#4 đã merge; [CI main thành công](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47345908613).

| Mục | Hiện trạng |
|---|---|
| Mục tiêu | Nhà thông minh theo bằng chứng, local-first, tài nguyên học kỹ thuật |
| Giai đoạn SDLC | Triển khai Sprint 2A, task S2-01; thiết kế Sprint 2 đã duyệt |
| Hoàn tất trong code nhánh | Event contracts, quality/candidate, durable dispatch gate, absolute deadline, immutable capture, bounded preload |
| Đang làm | Kiểm thử, review, tài liệu và tích hợp nhánh `feat/s2-01-evidence-event-contracts` |
| Tiến độ | P0 **7/18**; không đánh dấu P0-08/09 hoàn tất |
| Tiếp theo | S2-02 Event Hub và projection; S2-03/04 còn trong 2A |
| Chưa làm | HA client, thử B/C, UI/3D, AI nâng cao, 2B–2D |
| Rủi ro | M-07-1 máy đích, M-08 realtime LAN, M-09 phần cứng đều pending |
| Giới hạn | Profile registry chưa loader vận hành; invalidation bảo thủ theo thiết bị; chưa Event Hub/WS |
| Quyết định | Không có gate duyệt thường lệ mới; safety/profile vật lý giữ quyền chủ dự án |
| Bằng chứng | [QA S2-01](sprint-02/QUALITY_REPORT.md), [thực thi](sprint-02/IMPLEMENTATION_REPORT.md) |

Commit đã được CI kiểm chứng: `002491b0ae3c41f41052a9649fc36bbe151dbbf4`; [CI thành công](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47357996362) với 566 test PostgreSQL, eval7/7, Mermaid61/61 và Docker. [PR #5](https://github.com/nguyenquangtiep/smart-home-future/pull/5) là hồ sơ review/checks và trạng thái tích hợp đúng HEAD cuối. Báo cáo này chốt trước tích hợp; task tiếp theo sau khi checks cuối đạt là S2-02, không cần phê duyệt thường lệ mới.

Giám đốc có thể đọc [hồ sơ code](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) và [Learning Guide](LEARNING_GUIDE.md). Trạng thái tích hợp và kết quả đúng SHA sẽ ghi ở PR; không dùng CI baseline để thay kiểm nhánh mới.

**Sau tích hợp PR #5:** main `d1171379997cb2d6361c7a524d818ff8f9109891`, nội dung khớp HEAD0e65d51 đã kiểm. Rà soát tiếp phát hiện hook capture chưa phủ mọi thiết bị khi epoch gateway đổi; đã bổ sung capture trong `_invalidate` và regression, nhóm kiểm liên quan đạt234 ca. Bản bổ sung vẫn thuộc S2-01, không triển khai hub; cần full PostgreSQL/CI trên bản sửa trước tích hợp. Tiến độ P0 và phép đo giữ nguyên.

**Chốt bản sửa capture:** commit `50c9606c7160c1cf47bfd916c72ac108dcafdbdf` đã đạt **567 test PostgreSQL**, eval7/7, Mermaid61/61 và Docker trên [CI](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47361336836). [PR #6](https://github.com/nguyenquangtiep/smart-home-future/pull/6) ghi checks và trạng thái tích hợp bản hoàn thiện S2-01. S2-01 hoàn tất về code và bằng chứng tự động; bước kế là S2-02 sau required checks của commit báo cáo cuối. HA B/C và mọi benchmark vẫn pending.
