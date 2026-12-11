# V6.1 — Báo cáo khảo sát nền và tiến độ "Living Digital Twin"

> **Tóm tắt điều hành.** Tài liệu này ghi lại kết quả khảo sát hiện trạng (Checkpoint 0) trước khi
> sửa đổi, các phần đã có sẵn trong mã nguồn, các phần còn thiếu, kết quả chạy kiểm thử nền, và phần
> đã triển khai trong lần này. Mục tiêu V6.1 lớn hơn nhiều so với một lần thay đổi: nhà hai tầng, pipeline
> Blender, ánh sáng đổ bóng đầy đủ, tối ưu hiệu năng và kiểm thử trình duyệt trên thiết bị thật đều chưa
> hoàn tất. Mỗi mục được gắn nhãn rõ: **đã có**, **đã triển khai và kiểm thử**, **chưa triển khai**, hoặc
> **chưa xác minh**. Không mục nào được coi là đạt nếu chưa có bằng chứng.

## 1. Hiện trạng đã kiểm tra

| Hạng mục | Kết quả khảo sát | Nguồn |
|---|---|---|
| Nhánh | `feat/intelligent-home-agent`, đã được merge vào `main` (commit `fff189c`, PR #56). Nhánh triển khai V6.1 được tạo từ đây. | `git log` |
| Remote | `origin` = GitHub của dự án. Chưa push, chưa merge, chưa deploy. | `git remote -v` |
| Frontend | React 19 + Vite 8 + TypeScript, thư mục `web/` | `web/package.json` |
| 3D | React Three Fiber 9 + drei 10 + three 0.187 | `web/src/twin/HouseScene.tsx` |
| Backend | FastAPI, LangGraph, PostgreSQL (migration SQL có phiên bản) | `pyproject.toml`, `src/smarthome/` |
| Nhà mẫu | **Một tầng, hai phòng (phòng khách 6×5 m, phòng ngủ 4×5 m), 10 thiết bị.** Chưa phải nhà hai tầng. | `src/smarthome/demo_home.py` |
| Cảnh 3D | Nhà thủ tục (procedural) trong `Apartment.tsx`: tường, cửa, đồ nội thất, TV, rèm, đèn bằng `pointLight`, đổ bóng bằng shadow map | `web/src/twin/Apartment.tsx` |
| Blender | Có script `web/blender/build_living_room_door.py` và file `.blend` thử nghiệm. **Máy này không có Blender**, nên không thể xuất GLB mới. | `which blender` |
| Chat trên điện thoại | Đã có `useViewportFill` (dùng `visualViewport`), `chatScroll.ts` (theo dõi cuối hội thoại, nút "Tin nhắn mới nhất") | `web/src/home/` |
| Chế độ hiển thị 2D | `FloorPlan2D.tsx` (sơ đồ dự phòng khi không có WebGL) | `web/src/components/` |

## 2. Kết quả kiểm thử nền (trước khi sửa)

| Bộ kiểm thử | Lệnh | Kết quả |
|---|---|---|
| Kiểm tra kiểu web | `npx tsc --noEmit` | Đạt, không lỗi |
| Kiểm thử web | `npx vitest run` | 193/193 đạt |
| Kiểm thử Python | `python -m pytest` | 1818 đạt, 268 bỏ qua (chủ yếu vì không có PostgreSQL trên máy này), 20 lỗi |
| 20 lỗi Python | Kiểm tra lại | **Lỗi môi trường**: `PermissionError` ở thư mục tạm `pytest-of-Admin` trên Windows. Chạy lại các tệp lỗi với `--basetemp` ghi được: 104 đạt, 1 bỏ qua (kiểm tra chỉ dành cho POSIX). |

Các bài kiểm thử PostgreSQL và lint/format của CI chưa chạy trên máy này. Các lệnh CI đầy đủ vẫn là bằng chứng cần có trước khi merge.

## 3. Checkpoint và trạng thái

| Checkpoint | Mục tiêu | Trạng thái | Bằng chứng | Kết quả kiểm thử | Vấn đề còn lại |
|---|---|---|---|---|---|
| 0 | Khảo sát và nền | **Đã hoàn tất** | Mục 1–2 của tài liệu này | Nền ghi nhận như mục 2 | Lỗi môi trường Windows đã được ghi nhận |
| 1 | Sửa bàn phím và cuộn chat trên điện thoại | **Đã có sẵn, chưa xác minh lại** | `useViewportFill.ts`, `chatScroll.ts`, `AssistantPage.tsx` | Có kiểm thử đơn vị cho `fillHeight` và `isNearBottom` | Chưa mở bàn phím ảo trên thiết bị thật hoặc trình giả lập. Chưa đo ở 360/390/430 px. |
| 2 | Nhà hai tầng, 10–15 không gian | **Chưa triển khai** | Chưa có | — | Cần đổi `demo_home.py` (tầng, phòng, cầu thang), kéo theo kiểm thử backend và cảnh 3D. Phạm vi lớn, chưa làm. |
| 3 | Pipeline Blender → GLB | **Chưa triển khai** | Blender không có trên máy | — | Cần cài Blender để xuất GLB. Chưa có tài sản mới được thêm vào. |
| 4 | Ánh sáng và bóng đổ | **Một phần, đã có sẵn** | `Apartment.tsx` có `pointLight` cho đèn, shadow map cho ánh sáng mặt trời | — | Chưa có ánh sáng nền theo khu vực, chưa kiểm soát rò sáng qua tường, chưa đo. |
| 5 | Ngày/đêm và rèm | **Một phần: mô hình thời gian đã triển khai** | `web/src/twin/environment.ts`, `environment.test.ts` | 7 kiểm thử mới đạt | Chưa có bộ chọn giờ trên giao diện. Rèm chưa điều khiển ánh sáng vào phòng. Giờ mặc định là 12:00, nên giao diện không đổi. |
| 6 | Thiết bị có hành vi trực quan | **Một phần, đã có sẵn** | TV phát sáng, rèm co theo vị trí, đèn theo độ sáng | — | Quạt, điều hòa dạng luồng khí, cửa sổ/cửa ra vào chưa đầy đủ. |
| 7 | Sơ đồ 2D đồng bộ | **Đã có sẵn một phần** | `FloorPlan2D.tsx` | — | Chưa có mô hình chung 2D/3D riêng; đang dùng dữ liệu từ `HomeProvider`. |
| 8 | Camera và trải nghiệm | **Một phần, đã có sẵn** | `cameraViews.ts` (toàn nhà, tầng, phòng, từ trên xuống), `ADR 0011` | Có kiểm thử đơn vị | Chưa có chế độ đi bộ, chưa đo chạm trên điện thoại. |
| 9 | Đồng bộ trạng thái và quản trị | **Đã có sẵn** | Luồng lệnh → chính sách → xác nhận → thực thi → trạng thái đã xác minh (ADR 0003, 0013) | Các kiểm thử hiện có | Không thay đổi trong lần này. |
| 10 | Hiệu năng và triển khai | **Chưa đo** | — | — | Chưa đo FPS, kích thước tài sản, thời gian khởi động. Không công bố số liệu nào. |
| 11 | Kiểm thử và ảnh chụp | **Chưa đủ** | Chưa có ảnh chụp mới | — | Cần Playwright hoặc trình duyệt thật để chụp 13 ảnh theo yêu cầu. |

## 4. Phần đã triển khai trong lần này

- `web/src/twin/environment.ts`: mô hình đồng hồ mô phỏng. Giờ mặc định là 12:00, tại đó các giá trị ánh sáng
  bằng đúng các hằng số ban đầu của cảnh (ambient 1.5, mặt trời 1.0, fill 0.5, nền `#f3efe8`).
- `web/src/twin/HouseScene.tsx`: các đèn và màu nền đọc giá trị từ `environmentAt(...)`. Với giờ mặc định, cảnh giữ
  nguyên như trước.
- `web/src/twin/environment.test.ts`: 7 kiểm thử. Các kiểm thử đảm bảo giá trị giữa trưa đúng, ban đêm không đen hẳn, và độ
  sáng tăng đều từ đêm đến trưa.

**Giới hạn của phần này:** đây là đồng hồ mô phỏng để trình diễn. Không phải dữ liệu thời tiết hay ánh sáng
đo được. Kiểm thử chỉ xác nhận logic; chưa xác nhận trực quan trên trình duyệt.

## 5. Các việc còn lại và yêu cầu từ người phụ trách

1. **Nhà hai tầng (Checkpoint 2)**: cần quyết định có đổi nhà mẫu hiện tại hay thêm một cấu hình nhà mới cho
   demo. Nếu đổi, cần cập nhật các kiểm thử phụ thuộc số phòng và số thiết bị.
2. **Blender (Checkpoint 3)**: cần cài Blender trên máy làm việc để xuất GLB. Nếu không, hướng thay thế là dựng
   hình học bằng mã và ghi rõ giới hạn trong [ASSET_LICENSES.md](ASSET_LICENSES.md).
3. **Ảnh chụp và đo hiệu năng (Checkpoint 10–11)**: cần chạy ứng dụng và trình duyệt thật; số liệu chỉ được ghi
   sau khi đo.
4. **Bộ chọn giờ trên giao diện**: thêm điều khiển chọn buổi và ghi nhãn "Mô phỏng" rõ ràng.

## 6. Ghi chú về quy trình

- Không merge và không deploy. Thay đổi nằm trên nhánh làm việc, chưa commit.
- Không sửa hợp đồng API, không đổi schema cơ sở dữ liệu, không đổi luồng điều khiển thiết bị. Mọi
  thao tác điều khiển vẫn đi qua API lệnh và chính sách hiện có ([ARCHITECTURE](../03_architecture/ARCHITECTURE.md)).
- Thư mục 3D liên quan: [DIGITAL_TWIN_3D.md](DIGITAL_TWIN_3D.md).
