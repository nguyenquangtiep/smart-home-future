# Phase 6F: kiểm kê hiệu năng, giao diện và trải nghiệm

**Ngày:** 2026-12-13. **Căn cứ mã:** commit `7bf66f8`. **Trạng thái:** kiểm kê và đo nền. Chưa thay đổi mã ứng dụng.

## 1. Tóm tắt điều hành

Phase 6F xem xét hiệu năng và trải nghiệm của giao diện trước khi tối ưu. Kết luận chính:

- **Chưa có số đo nào trên GPU thật hoặc thiết bị di động thật.** Mọi số fps trong dự án đều đo bằng SwiftShader (kết xuất bằng CPU). Chúng chỉ dùng để so sánh tương đối, không dùng làm mục tiêu 30 fps.
- **Mô hình 3D là phần nặng nhất của giao diện.** Gói JavaScript của trang mô hình là 1.265 kB (350 kB nén), trong khi gói chính là 429 kB. Build cảnh báo vượt 500 kB.
- **Chế độ nhà Living vẫn giữ một khung vẽ WebGL của nhà mẫu cũ, bị ẩn.** Trang có hai thẻ `canvas`. Đây là khoảng trống đã đo được, không phải suy đoán.
- **Tài sản Living chưa nén.** Hai tệp GLB của phòng khách (sofa 555 kB, cây 58 kB) không dùng meshopt, trong khi các tài sản căn hộ đã nén. Bộ nạp đã hỗ trợ meshopt.
- **Chế độ Tự động chọn Trung bình cho hầu hết máy để bàn.** Đo cũ cho thấy Tự động nặng hơn Thấp gần ba lần về số lệnh vẽ. Chưa biết mức này có ổn trên phần cứng thật hay không.

Phase 6F không giảm chất lượng hình ảnh mặc định để đạt mục tiêu hiệu năng. Đề xuất ở tài liệu riêng.

## 2. Bối cảnh: giao diện gồm những gì

```mermaid
flowchart TB
    App[Ứng dụng web] --> Dash[Bảng điều khiển thiết bị]
    App --> Plan[Mặt bằng 2D]
    App --> Model[Trang Mô hình 3D tải lười]
    Model --> Legacy[Nhà mẫu cũ HouseScene]
    Model --> Living[Nhà Living LivingHouse3D]
    Model --> Assist[Trợ lý AI và xác nhận]
    App --> Gov[Trang quản trị AI]
```

| Thành phần | Tệp chính | Vai trò |
|---|---|---|
| Bảng điều khiển | `web/src/pages/` và các thành phần thiết bị | Danh sách thiết bị, trạng thái, lệnh |
| Trang Mô hình 3D | `web/src/pages/ModelPage.tsx` (tải lười trong `App.tsx`) | Chọn nhà, chế độ 2D hoặc 3D, bảng điều khiển |
| Nhà mẫu cũ | `web/src/twin/HouseScene.tsx`, `Apartment.tsx` | Cảnh cũ, tài sản căn hộ |
| Nhà Living | `web/src/twin/LivingHouse3D.tsx` và các tệp `living*.ts` | Cảnh chính của bản sinh đôi số 6.1 |
| Chất lượng | `web/src/twin/livingQuality.ts` | Ba mức và Tự động |
| Nạp tài sản | `web/src/twin/livingAssetLoader.ts` | GLTF, meshopt |

## 3. Kích thước tải xuống và gói mã (đo ngày 2026-12-13)

Đo trên bản build sản xuất (`npm run build`, sau đó `vite preview`).

| Mục | Giá trị | Ghi chú |
|---|---|---|
| Gói chính `index` | 429,20 kB (nén 128,37 kB) | Tải khi mở ứng dụng |
| Gói trang mô hình `ModelPage` | 1.265,48 kB (nén 349,93 kB) | Tải khi mở tab Mô hình 3D |
| CSS | 53,37 kB (nén 9,52 kB) | |
| Cảnh báo build | Gói lớn hơn 500 kB | Đề nghị tách nhỏ |
| Thời gian build | 1,41 s (`vite build`) | Chưa phải chỉ số cần tối ưu |

Tải xuống đo bằng trình duyệt (trung bình của các lần chạy):

| Kịch bản | Tổng tải xuống | Tệp chính |
|---|---|---|
| Bảng điều khiển | 479 kB | Gói chính, CSS, dữ liệu |
| Tab Mô hình, nhà mẫu cũ | 2.878 kB | Gói trang, bốn GLB căn hộ, texture |
| Tab Mô hình, nhà Living | 3.013 kB | Gói trang, sofa và cây Living, texture WebP |

Nhận xét: gói `ModelPage` chiếm phần lớn. Tài sản chiếm phần còn lại. Số trên không gồm nén mạng (gzip) cho GLB.

## 4. Thời gian phản hồi

| Điểm đo | Trung vị | Tối đa | Điều kiện |
|---|---|---|---|
| `GET /api/v1/homes/{home}` | 4,5 ms | 6,3 ms | 10 lần, cục bộ, kho trong bộ nhớ |
| `GET .../devices` | 4,1 ms | 5,6 ms | Như trên |
| `GET .../audit` | 3,7 ms | 4,4 ms | Như trên |
| `GET .../command-history?limit=20` | 3,9 ms | 7,1 ms | Như trên |

**Giới hạn:** kho trong bộ nhớ không đại diện cho PostgreSQL và không có độ trễ mạng. Đây không phải bằng chứng về API trong môi trường thật.

**Chưa đo:** độ trễ từ lúc xác nhận đến khung hình đầu tiên. Phase 5E ghi nhận là chưa đo, và từng thấy chờ 35 giây trên SwiftShader. Con số này không cho biết máy có GPU sẽ ra sao.

## 5. Khung hình: số liệu và cách đọc

| Cảnh | Số đo (SwiftShader, Chrome headless) | Cách đọc |
|---|---|---|
| Nhà mẫu cũ, tab Mô hình | 4, 5, 5 fps (ba lần) | Vòng lặp liên tục. Chỉ là chỉ số tương đối |
| Nhà Living, tab Mô hình | 1, 1, 1 fps | Vòng lặp theo yêu cầu. Chỉ số là nhịp `requestAnimationFrame` của trang, không phải tốc độ vẽ |
| Phòng khách Living (Phase 3E, đo cũ) | ~1,0 fps; 501 lệnh vẽ; 163.662 tam giác | Đo trong lịch sử |
| Toàn nhà Living (Phase 3E, đo cũ) | ~1,3 fps; 900 lệnh vẽ; 332.808 tam giác | Đo trong lịch sử |
| Chế độ Tự động so với Thấp (Phase 5E) | Tự động: 427 lệnh vẽ, 404.682 tam giác. Thấp: 153 lệnh vẽ, 136.502 tam giác | Cùng cảnh đêm |

**Giới hạn của phương pháp đo fps:** `requestAnimationFrame` đo nhịp khung của trang, không đo thời gian vẽ. Khi vòng lặp theo yêu cầu, số này phản ánh cả thời gian CPU phần mềm chặn luồng chính. Vì vậy Phase 6F không dùng fps proxy để so sánh hai kiến trúc vòng lặp khác nhau. Cần đo thời gian vẽ từ bộ đếm `gl.info` hoặc `performance` trong R3F (xem đề xuất).

## 6. Bộ nhớ và số khung vẽ

| Mục | Nhà mẫu cũ | Nhà Living | Ghi chú |
|---|---|---|---|
| Số thẻ `canvas` | Thường 1 | **2** (một thẻ 300×150 ẩn, một thẻ 1140×631 hiển thị) | Thẻ ẩn là khung vẽ nhà mẫu cũ |
| Bộ nhớ JS (heap) | 22, 17, 22 MB | 30, 31, 31 MB | Đo sau khi tải xong |
| Vòng lặp | `frameloop="always"` khi hoạt động | `frameloop="demand"` khi hoạt động, `never` khi ẩn | Mã trong `HouseScene.tsx` và `LivingHouse3D.tsx` |

**Khoảng trống đã xác nhận:** trong chế độ Living, `HouseScene` vẫn được giữ trong cây giao diện, bị ẩn bằng thuộc tính `hidden`, và giữ một ngữ cảnh WebGL. Mã ghi chú lý do: gỡ bỏ thành phần này làm hỏng nhãn được đưa vào `canvas` bằng portal của React. Vòng lặp của nó đã tắt (`never`), nên không vẽ thêm khung nào. Chi phí còn lại là bộ nhớ GPU và một ngữ cảnh WebGL. Chưa đo được mức bộ nhớ GPU riêng.

**Không được kết luận:** chưa đo bộ nhớ GPU thật, chưa đo số lần tải lại ngữ cảnh khi chuyển nhà. Cần đo trước khi quyết định.

## 7. Chất lượng: các mức hiện có

| Mức | Pixel tỉ lệ thiết bị | Bóng đổ | Chi tiết xa | Tài sản GLB | Texture nội thất | Khử răng cưa |
|---|---|---|---|---|---|---|
| Thấp | 1 | 1024 | Không đổ bóng tiếp xúc | Thủ tục | Không | Không |
| Trung bình | 1 đến 1,5 | 2048 | Có | Phòng đang xem | Có | Có |
| Cao | 1 đến 2 | 2048 | Chi tiết | Luôn | Có | Có |

**Tự động** (`resolveQuality`): chọn Thấp nếu máy có từ 4 nhân trở xuống, bộ nhớ từ 4 GB trở xuống, hoặc màn hình cảm ứng. Các trường hợp còn lại chọn Trung bình. Không bao giờ chọn Cao. Chế độ không thay đổi trong lúc chạy.

**Nhận xét:**
- Tự động dựa vào tín hiệu tĩnh, không dựa vào thời gian khung hình thực tế. Một máy để bàn có 8 nhân nhưng GPU yếu sẽ nhận Trung bình.
- Mức Cao không được chọn tự động, và hiện chưa có dữ liệu cho thấy Cao có chạy được trên máy yếu không.
- Các giá trị trong bảng là quyết định thiết kế đã có. Không được hạ chúng chỉ để đạt số đo.

## 8. Tài sản và nén

| Tài sản | Kích thước (byte) | Nén | Ghi chú |
|---|---|---|---|
| `sofa_02.glb` (căn hộ) | 169.024 | Meshopt | Nhà mẫu cũ |
| `modern_coffee_table_01.glb` | 168.436 | Meshopt | Nhà mẫu cũ |
| `side_table_01.glb` | 188.956 | Meshopt | Nhà mẫu cũ |
| `potted_plant_02.glb` | 498.168 | Không dùng meshopt | Nhà mẫu cũ, 2 mesh |
| `sofa-l-silver.glb` (Living) | 555.444 | **Không** | 22 mesh |
| `plant-indoor.glb` (Living) | 57.856 | **Không** | 11 mesh |
| `door_living_room.glb` | 16.200 | Không | Thử nghiệm |
| Texture gỗ, thạch cao (Living) | Vài chục đến hơn 240 kB mỗi tệp | JPG và WebP | Danh sách tải có cả `normalgl.jpg` và các tệp WebP; chưa xác định tệp nào dùng cho cảnh nào |

**Nhận xét:** `livingAssetLoader.ts` đã gắn `MeshoptDecoder`, vì vậy nén meshopt chạy được ngay. Tài sản Living chưa được nén. Đây là khoảng trống dễ sửa nhất về dung lượng, nhưng cần xác nhận lại hình học sau nén.

## 9. Trải nghiệm trợ lý AI, xác nhận và trạng thái

| Hạng mục | Hiện trạng | Bằng chứng |
|---|---|---|
| Kế hoạch có cấu trúc, xác nhận đúng kế hoạch | Đã triển khai | Phase 6B, 6C, 6D (mục xác nhận và sở thích) |
| Thông báo trạng thái đa dạng | Theo tài liệu Phase 6B và 6C: đang chờ, đã xác nhận, thất bại, chưa xác minh. Phase 6F chưa kiểm lại trên giao diện | Phase 6B, 6C |
| Xác nhận bằng trình duyệt | Đã kiểm thử (15/15 tất định, 29/29 mô hình thử nghiệm) | Phase 6B và 6C |
| Độ trễ từ xác nhận đến khung hình | **Chưa đo** | Phase 5E |
| Phản hồi trên thiết bị cảm ứng | Chưa kiểm thử riêng | Không có bằng chứng |

Đây là khu vực an toàn: Phase 6F không thay đổi cơ chế xác nhận, phân quyền hay thực thi.

## 10. Bố cục đáp ứng và tiếp cận

| Hạng mục | Hiện trạng | Bằng chứng |
|---|---|---|
| Bố cục di động | Có ảnh chụp di động ở nhiều giai đoạn (Phase 3B, 3C, 3E, 3F, 4B) | `docs/04_ui_ux_and_frontend/assets/v6-1-living/` và các thư mục QA |
| Bố cục máy tính bảng | Chưa có bằng chứng riêng | Không có |
| Nhãn ARIA cho vùng 3D | Có: `aria-label` mô tả thao tác xoay và phóng to | `ModelPage.tsx` |
| Điều khiển bằng bàn phím cho cảnh 3D | Chưa kiểm chứng đầy đủ | Không có bằng chứng |
| Kiểm tra độ tương phản | Chưa chạy trong Phase 6F | Không có |
| Vùng chạm tối thiểu | Chưa đo | Không có |

## 11. Trình duyệt và phần cứng

| Hạng mục | Đã kiểm | Chưa kiểm |
|---|---|---|
| Chrome trên Windows, SwiftShader | Có | |
| Chrome với GPU thật | | **Có, chưa có** |
| Chrome trên Android hoặc iOS thật | | **Có, chưa có** |
| Firefox, Safari | | **Chưa kiểm** |
| Máy có 4 GB RAM thật | | **Chưa kiểm** |

Mục tiêu 30 fps trong `HARDWARE_BENCHMARK_V4.md` **chưa được xác nhận**. Tài liệu đó vẫn đúng: chưa có số đo phần cứng thật.

## 12. Ghi chú về công cụ đo

- `web/qa/perf2.mjs` đo tải xuống, fps proxy, heap và tên renderer cho tab Mô hình. Ghi chú: nó đo nhà mẫu cũ, vì nhà mặc định là `legacy`.
- `web/qa/phase6f-house-baseline.mjs` (thêm trong Phase 6F) đặt nhà `living` trước khi đo, và đếm thẻ `canvas`.
- Kết quả thô: `eval/results/performance_6f/`. Bản tóm tắt: `phase6f-baseline-summary.json`.
- Máy chủ được bật thủ công trong phiên đo và đã được dừng sau khi xác minh PID, tiến trình cha, thời điểm tạo và dòng lệnh.

## 13. Khoảng trống và rủi ro

| Mức | Khoảng trống | Tác động |
|---|---|---|
| Cao | Chưa có số đo trên GPU thật hoặc thiết bị di động | Không biết trải nghiệm thật |
| Cao | Chế độ Tự động không dựa vào hiệu năng đo được | Máy yếu có thể nhận mức nặng |
| Trung bình | Thẻ WebGL nhà mẫu cũ còn tồn tại khi ở chế độ Living | Bộ nhớ GPU, số ngữ cảnh |
| Trung bình | Gói trang mô hình 1.265 kB | Thời gian mở tab lần đầu |
| Trung bình | Tài sản Living chưa nén | Dung lượng tải |
| Thấp | fps proxy không đo thời gian vẽ | Số liệu dễ hiểu sai |
| Chưa đánh giá | Tiếp cận bàn phím, độ tương phản, vùng chạm | Chưa có bằng chứng |

## 14. Điều không được kết luận

- Không kết luận rằng 4 hay 5 fps là hiệu năng của máy thật.
- Không kết luận rằng chế độ Tự động đủ nhanh trên máy có GPU.
- Không kết luận rằng API đạt yêu cầu với PostgreSQL.
- Không kết luận rằng giao diện tương thích với Firefox hoặc Safari.

## 15. Liên kết

- Đề xuất Phase 6F: `PHASE_6F_PROPOSAL.md`.
- Hướng dẫn đo phần cứng thật: `docs/08_quality_assurance/HARDWARE_BENCHMARK_V4.md`.
- Tài liệu Digital Twin: `docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md`.

## Đính chính 2026-12-13: giả thuyết về ngữ cảnh WebGL ẩn (P1)

Kiểm kê ban đầu ghi rằng khung vẽ nhà mẫu cũ vẫn giữ một ngữ cảnh WebGL sống khi ở chế độ Living. **Đo bằng công cụ P0 không xác nhận điều này.** Số liệu đầy đủ nằm trong `PHASE_6F_ACCEPTANCE_ASSESSMENT.md`, mục 4.1.

- Chế độ Living có **một** ngữ cảnh WebGL sống, cả trước và sau thay đổi.
- Ngữ cảnh nhà mẫu cũ đã bị mất (`lost: true`) và tách khỏi DOM. Thẻ `canvas` ẩn 300×150 không có ngữ cảnh đang hoạt động.
- Hai ngữ cảnh được tạo nhưng chỉ một sống ở cả hai chế độ. Nguyên nhân của việc tạo hai ngữ cảnh chưa được xác minh.

**Hệ quả:** P1 không được triển khai. Tiêu chí "ngữ cảnh WebGL về 1" đã đạt trước khi thay đổi. Tiêu chí "thẻ `canvas` về 1" đạt qua P2, vì P2 gỡ thẻ canvas ẩn. Cách này không thay đổi số ngữ cảnh GPU.

**Nguyên tắc còn giữ:** chỉ gỡ thành phần nhà mẫu cũ khi có bằng chứng về lợi ích. Nhãn nhà mẫu cũ là portal vào canvas, nên mọi thay đổi về vòng đời canvas phải được kiểm tra nhãn trước.
