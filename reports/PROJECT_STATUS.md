# Trạng thái dự án

> **Ngày báo cáo: 2026-12-04.** Ảnh chụp thủ công, không phải monitoring trực tiếp. Baseline main: `31f23cb774cf626441d31af472b87854608a6793`, tích hợp PR3; thiết kế D1–D7 được duyệt cho reviewed commit763aa558, ghi nhận tại085cdd5.

| Mục | Hiện trạng |
|---|---|
| Mục tiêu | Điều khiển nhà thông minh theo bằng chứng, local-first, đồng thời là tài nguyên học kỹ thuật |
| Giai đoạn SDLC | Thiết kế Sprint2 đã tích hợp; tổ chức tài liệu và kiểm tra đã hoàn tất, chưa production Sprint2 |
| Tiến độ | P0 **7/18**, Sprint1 đã hoàn tất trong phạm vi nghiệm thu |
| Đang làm | Hoàn tất tích hợp PR4 sau khi kiểm đạt; không triển khai Sprint2 trong work package này |
| Tiếp theo | Sau tích hợp PR tổ chức: Sprint2A, contract bằng chứng/simulator/realtime |
| Chưa làm | Sprint2A–2D, UI/3D, HA thật, AI planner/automation/memory |
| Rủi ro | M-07-1 chờ máy đích; M-08/M-09 chưa đo; HA/version/model và profile vật lý chưa xác minh |
| Blocker | Không có gate duyệt thủ công thường lệ; credential/hardware cần khi kiểm B/C, không chặn tài liệu |
| Quyết định | Không cần duyệt lại D1–D7; architecture lớn/chi phí/unsafe vẫn escalation |
| Bằng chứng nền | PR3 CI checks/docker success ở085cdd5; 468 test, eval7/7, Mermaid56/56 của baseline, không phải kết quả migration |

Kết quả migration đặt tại [báo cáo chất lượng](sprint-02/QUALITY_REPORT.md):530 test PG bắt buộc,157 test tài liệu,58 Mermaid và eval7/7 đạt; P0 vẫn7/18. Commit migration đã kiểm: `2a4398cba805ebff21d08aaba5eb41aee13bce56`, [CI PR thành công](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47342099551), gồm checks và Docker. [PR4](https://github.com/nguyenquangtiep/smart-home-future/pull/4) lưu trạng thái tích hợp cuối và CI đúng HEAD của bản cập nhật báo cáo này. Bước kế: Sprint2A sau tích hợp, không thêm gate duyệt thường lệ. [Roadmap](../docs/01_project_management/ROADMAP.md) là nguồn task. Báo cáo là ảnh chụp lúc đóng công việc, không monitoring trực tiếp.
