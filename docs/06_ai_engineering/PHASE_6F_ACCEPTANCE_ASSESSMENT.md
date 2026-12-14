# Phase 6F: đánh giá chấp nhận cục bộ (hiệu năng, giao diện và Mô hình 3D)

**Ngày:** 2026-12-13
**Nhánh:** `feat/v6-1-living-digital-twin`
**Căn cứ:** `PHASE_6F_PROPOSAL.md` (mục 6, tiêu chí chấp nhận cục bộ), `PHASE_6F_PERFORMANCE_INVENTORY.md` (đã đính chính về P1)
**Kết luận:** **Chấp nhận cục bộ có ngoại lệ** (mục 7.1) cho phạm vi P0, P2, P3 và quyết định chế độ Tự động (Phương án A). Hai mục tiêu giảm tải và giảm dung lượng **không được tính là đạt**; chủ sở hữu chấp nhận chúng như ngoại lệ đã ghi nhận. **P1 không được triển khai** vì tiền đề không được đo xác nhận. Mọi số liệu là **SwiftShader** (render bằng CPU), không phải GPU thật. Trạng thái sản xuất vẫn là **NOT_ELIGIBLE**, không thay đổi so với Phase 6E.

---

## 1. Tóm tắt điều hành

Phase 6F tập trung vào ba việc: đo đúng hiệu năng, giảm tải tài nguyên không cần thiết khi mở chế độ Living, và nén tài sản Living mà không làm đổi hình học. Kết quả:

- **Công cụ đo (P0)** đếm lệnh vẽ, số tam giác, số khung hình thực sự được vẽ và số ngữ cảnh WebGL. Trước đây, chỉ số `requestAnimationFrame` bị dùng làm "FPS", và chỉ số đó không phản ánh việc vẽ.
- **Giả thuyết P1 bị bác bỏ.** Đo cho thấy chế độ Living chỉ có **một** ngữ cảnh WebGL sống, cả trước và sau thay đổi. Khung vẽ nhà mẫu cũ bị ẩn chỉ tồn tại như một thẻ `canvas` không có ngữ cảnh đang hoạt động. Vì vậy không có tài nguyên GPU nào để giải phóng ở P1.
- **Tách gói theo cảnh (P2)** làm nhà mẫu cũ và cảnh Living tải riêng. Thẻ `canvas` ở chế độ Living giảm từ 2 xuống 1, tải của tab Mô hình giảm từ 3.013 kB xuống 2.721 kB (−9,7%). Mục tiêu đề xuất giảm ít nhất 20% **không đạt**.
- **Nén meshopt không mất dữ liệu (P3)** giảm `sofa-l-silver.glb` từ 555.444 byte xuống 364.084 byte (−34,4%) và `plant-indoor.glb` từ 57.856 byte xuống 44.884 byte (−22,4%). Mục tiêu đề xuất giảm ít nhất 50% **không đạt**. Đỉnh, mesh, nút, vật liệu và thuộc tính đỉnh được xác minh giống hệt bản gốc.
- **Sửa lỗi phát sinh từ P2:** khi quay lại nhà mẫu cũ, khung nhìn bị đổi. Đã khắc phục bằng cách ghi nhớ tư thế camera trong phiên trang và khôi phục khi thành phần được gắn lại. Khung nhìn sau khi quay lại khớp với khung nhìn ban đầu.

---

## 2. Phạm vi đã thực hiện

| Mục | Trạng thái | Ghi chú |
|---|---|---|
| P0: công cụ đo | Đã triển khai, đã chạy | `web/qa/phase6f-measure.mjs`; thêm `web/qa/phase6f-switch-check.mjs` cho kiểm tra chuyển nhà |
| P1: giải phóng ngữ cảnh nhà mẫu cũ | **Không triển khai** | Tiền đề không đúng (mục 4.1). Không thay đổi mã vì không có lợi ích đo được |
| P2: tách gói theo cảnh | Đã triển khai, đã kiểm tra | `web/src/pages/ModelPage.tsx`, `web/src/twin/HouseScene.tsx` |
| P3: nén tài sản Living | Đã triển khai, đã kiểm tra | `web/public/models/living/sofa-l-silver.glb`, `plant-indoor.glb` |
| P4: chế độ Tự động | Giữ nguyên hành vi tĩnh (Phương án A) | Không thêm điều chỉnh lúc chạy. Chờ dữ liệu phần cứng thật |

Không có thay đổi backend, xác nhận, phân quyền hay thực thi.

---

## 3. Kiến trúc và sơ đồ tách gói (P2)

Trước P2, `ModelPage` nhập tĩnh cả cảnh nhà mẫu cũ và cảnh Living. Sau P2, mỗi cảnh là một gói riêng và được tải khi cảnh đó được hiển thị.

```mermaid
flowchart TD
  A[Trang Mô hình] --> B{Nhà đang chọn}
  B -->|Nhà mẫu hiện tại| C[Tải HouseScene]
  B -->|Nhà Living| D[Tải LivingHouse3D]
  C --> E[Canvas nhà mẫu cũ và nhãn]
  D --> F[Canvas Living]
  E -. chuyển sang Living .-> G[Gỡ canvas nhà mẫu cũ]
  G --> F
```

| Thành phần | Vai trò | Ghi chú kiểm soát |
|---|---|---|
| `React.lazy` cho từng cảnh | Tải gói khi cảnh được hiển thị | Bọc bằng `Suspense` và `SceneBoundary`, giữ nguyên xử lý lỗi cũ |
| Gỡ canvas nhà mẫu cũ ở Living | Giảm một thẻ `canvas` | Nhãn nhà mẫu cũ là portal vào canvas, nên được kiểm tra riêng (mục 5.3) |
| Ghi nhớ tư thế camera | Khôi phục khung nhìn khi quay lại | Chỉ lưu trong phiên trang, không lưu bền vững và không ảnh hưởng trạng thái thiết bị |

**Đánh đổi:** cảnh được hiển thị phải chờ thêm một vòng tải gói. Thời gian đến khung hình đầu tiên tăng khoảng 100 đến 200 ms (mục 4.3).

---

## 4. Số liệu đo (SwiftShader, mức trung bình, cùng điều kiện)

Mỗi dòng là trung vị hoặc khoảng min đến max của n lần chạy. Mỗi lần chạy có thư mục bằng chứng riêng trong `eval/results/performance_6f/`.

### 4.1 Đính chính P1

Số liệu ngữ cảnh WebGL trước thay đổi: nhà mẫu cũ có 2 ngữ cảnh được tạo và 1 ngữ cảnh sống. Chế độ Living cũng có 2 ngữ cảnh được tạo và **1 ngữ cảnh sống**. Ngữ cảnh nhà mẫu cũ bị mất ngữ cảnh (`lost: true`) và đã tách khỏi DOM. Thẻ `canvas` ẩn 300×150 không có ngữ cảnh đang hoạt động. Vì vậy tiêu chí "số ngữ cảnh WebGL về 1" đã được đáp ứng trước khi thay đổi. Tiêu chí "số thẻ `canvas` về 1" đạt được qua P2 (gỡ canvas ẩn), chứ không qua P1.

### 4.2 Tải và kích thước tài sản

| Chỉ số | Trước | Sau P3 | Sau P2 và P3 | Thay đổi |
|---|---|---|---|---|
| Tải tab Mô hình, Living (kB) | 3.013 (n=3) | 2.813 (n=3) | **2.721** (n=3) | −292 kB (−9,7%) |
| Tải tab Mô hình, nhà mẫu cũ (kB) | 2.878 (n=3) | — | 2.797 (n=3) | −81 kB (−2,8%) |
| `sofa-l-silver.glb` (byte) | 555.444 | 364.084 | 364.084 | −34,4% |
| `plant-indoor.glb` (byte) | 57.856 | 44.884 | 44.884 | −22,4% |
| Tổng hai tài sản (byte) | 613.300 | 408.968 | 408.968 | −33,3% |
| Gói `ModelPage` (kB, minify) | 1.265 | — | 518 | cảnh còn lại tách sang gói riêng |

**Mục tiêu đề xuất không đạt:** giảm ít nhất 20% tải Living (đạt 9,7%) và giảm ít nhất 50% dung lượng tài sản (đạt 33,3%). Hai mục tiêu này là đề xuất chưa xác nhận, và báo cáo ghi nhận kết quả thực tế, không điều chỉnh mục tiêu.

### 4.3 Thời gian đến khung hình đầu tiên

| Nhà | Trước | Sau P2 và P3 | Nhận xét |
|---|---|---|---|
| Living | 868 ms (842 đến 894, n=3) | 974 ms (888 đến 1.051, n=3) | Tăng do tải gói theo cảnh. Khoảng giá trị chồng lấp một phần |
| Nhà mẫu cũ | 798 ms (737 đến 848, n=3) | 999 ms (826 đến 1.117, n=3) | Tăng do tải gói theo cảnh. Đây là đánh đổi đã ghi nhận |

### 4.4 Lượt vẽ và khung hình được vẽ

| Chỉ số | Living trước | Living sau | Nhà mẫu cũ trước | Nhà mẫu cũ sau |
|---|---|---|---|---|
| Thẻ `canvas` | 2 | **1** | 1 | 1 |
| Ngữ cảnh WebGL sống | 1 | 1 | 1 | 1 |
| Nhãn DOM (portal) | 0 | 0 | 90 | 90 |
| Lượt vẽ khi kéo (trung vị) | 24.507 | 25.668 | 8.223 | 8.224 |
| Tam giác khi kéo (trung vị) | 26,0 triệu | 27,2 triệu | 4,87 triệu | 4,87 triệu |
| Khung hình được vẽ mỗi giây khi kéo | 0,8 | 0,8 | 4,9 (4,81 đến 5,12) | 4,6 (4,43 đến 4,81) |
| Lỗi console | 0 | 0 | 0 | 0 |

**Diễn giải:**

- Số lượt vẽ và số tam giác mỗi khung hình **không đổi** trong khoảng dao động. P2 và P3 không thay đổi hình học được vẽ.
- Ở nhà mẫu cũ, tốc độ khung hình giảm nhẹ (4,9 xuống 4,6). Khoảng giá trị chồng lấp một phần và số lượt vẽ không đổi, nên đây **không được xác nhận** là hồi quy. Ghi nhận để theo dõi trên phần cứng thật.
- Nền SwiftShader không phản ánh GPU thật. Chỉ số `drawCpuMsPerRenderedFrame` đo thời gian CPU gửi lệnh vẽ, không đo thời gian GPU.

---

## 5. Kiểm tra giao diện và chuyển cảnh

### 5.1 Kiểm tra chuyển nhà (mới)

Kịch bản `web/qa/phase6f-switch-check.mjs` thực hiện tám bước: nhà mẫu cũ 3D, chuyển sang Living 3D, Living 2D, Living 3D, chuyển về nhà mẫu cũ 3D, nhà mẫu cũ 2D, nhà mẫu cũ 3D, rồi chuyển lại Living 3D. Ở mỗi bước ghi số thẻ `canvas`, số nhãn và số lỗi trang.

| Lần chạy | Kết quả | Lỗi trang | Ghi chú |
|---|---|---|---|
| `switch-check-before-run2` (bản trước P2) | Đạt | 0 | API cho phép cả hai nguồn gốc |
| `switch-check-after-p2-run2` (sau P2, trước sửa camera) | Đạt | 0 | Khung nhìn sau khi quay lại bị đổi (mục 5.2) |
| `switch-check-after-p2-fixed-run1` (sau sửa camera) | Đạt | 0 | Bản cuối |

Lần chạy đầu tiên `switch-check-before-run1` không đạt: có 9 lỗi, toàn bộ là kết nối WebSocket tới nguồn gốc 4174 bị từ chối, vì nguồn gốc này chưa nằm trong danh sách cho phép của API. Đây là lỗi môi trường, không phải lỗi giao diện. Đã khắc phục bằng cách khởi động lại API với cả hai nguồn gốc, rồi chạy lại (`before-run2`). Bằng chứng của `before-run1` được giữ nguyên, có nhãn.

### 5.2 Khung nhìn sau khi quay lại nhà mẫu cũ (sửa lỗi phát sinh từ P2)

- **Hiện tượng:** trước P2, canvas nhà mẫu cũ được giữ lại khi chuyển sang Living, nên camera không đổi. Sau P2, canvas được tạo lại và camera về tư thế mặc định. Ảnh chụp sau 5 giây và 15 giây giống hệt nhau và khác ảnh ban đầu ở 4.506 pixel.
- **Sửa:** `CameraRig` ghi nhớ tư thế camera ở mỗi khung hình và khôi phục khi thành phần được gắn lại. Ngược với đường vào lần đầu, lần khôi phục không chạy hiệu ứng di chuyển.
- **Sau sửa:** khung nhìn ban đầu và khung nhìn sau khi quay lại khớp nhau về vị trí nhà, vị trí các marker và nhãn "Phòng khách". Còn lại 4.470 pixel (0,32%), chênh lệch tối đa 64 mức, nằm quanh vùng marker và ánh sáng đèn. **Phần chênh lệch còn lại chưa được chẩn đoán.** Không ghi là bằng không.

### 5.3 So sánh ảnh trước và sau P2

Cùng điều kiện API, ba bước đầu của kịch bản chuyển nhà (nhà mẫu cũ 3D, Living 3D, Living 2D) **giống hệt từng pixel** giữa bản trước và sau P2 (0 pixel khác biệt).

### 5.4 So sánh ảnh P3

Ảnh chụp trước và sau P3 khác nhau ở 3.124 pixel, toàn bộ nằm trong dải trạng thái phía trên (chip "Trực tiếp" hoặc "Mất kết nối trực tiếp"). Nguyên nhân là bản trước được phục vụ từ nguồn gốc không được API cho phép, nên trạng thái kết nối khác nhau. Vùng 3D và các bảng điều khiển (y lớn hơn 60) có **0 pixel khác biệt** trên 1.296.000 pixel.

---

## 6. Kiểm thử và xác minh

| Kiểm tra | Kết quả | Ghi chú |
|---|---|---|
| Vitest (toàn bộ) | **623/623 đạt** (64 tệp) | Chạy sau sửa camera |
| TypeScript (`tsc --noEmit`) | Đạt | |
| Build production (`npm run build`) | Đạt | Cảnh báo kích thước gói vẫn còn (xem 7.4) |
| Kiểm thử tài liệu (`tests/unit/test_docs.py`) | **285/285 đạt** (sau khi thêm tài liệu này) | |
| Kiểm thử xác nhận, kế hoạch chờ và toàn vẹn (chọn theo tên) | **101 đạt, 8 bỏ qua** | 8 bỏ qua là kiểm thử chỉ chạy trên PostgreSQL, không được tính là đạt |
| Kiểm tra chuyển nhà (trình duyệt thật) | Đạt, 0 lỗi trang | Mục 5.1 |
| Kiểm thử backend đầy đủ | **Không chạy lại trong Phase 6F** | Không có mã backend thay đổi. Lấy mốc lịch sử: 2394 đạt, 273 bỏ qua, 1 xfailed, 0 lỗi (Phase 6E) |
| Ruff | Không áp dụng | Không có tệp Python thay đổi |

**Lưu ý về xác nhận:** kịch bản trình duyệt dùng nhà demo và tài khoản chủ nhà. Tài khoản này không có quyền đọc trạng thái nhà Living trên máy chủ, nên giao diện Living là bản xem trước kiến trúc, không hiển thị thiết bị hay trạng thái. Đây là hành vi phân quyền đúng, không phải lỗi, và không được diễn giải là kiểm tra trạng thái thiết bị Living.

---

## 7. Đánh giá theo tiêu chí chấp nhận cục bộ

| # | Tiêu chí (PHASE_6F_PROPOSAL mục 6) | Kết quả | Trạng thái |
|---|---|---|---|
| 1 | P0 chạy ba lần cho Living và nhà mẫu cũ | Living: 3 lần mỗi bản. Nhà mẫu cũ: 3 lần mỗi bản | **Đạt** |
| 2 | Living có một thẻ `canvas`, nếu P1 được triển khai | P1 không triển khai. Thẻ `canvas` về 1 nhờ P2 | **Đạt có giới hạn** (mục 4.1) |
| 3 | Tải Living giảm, nếu P2 được triển khai | 3.013 xuống 2.721 kB (−9,7%) | **Đạt**. Mục tiêu 20% không đạt (đề xuất, chưa xác nhận) |
| 4 | Tài sản nén đúng và giảm dung lượng, ảnh không khác ngoài dự kiến | −33,3% tổng. Đỉnh, mesh, nút, vật liệu và thuộc tính xác minh bằng số | **Đạt**. Mục tiêu 50% không đạt (đề xuất, chưa xác nhận) |
| 5 | Không đổi hành vi xác nhận, phân quyền, thực thi | Không có mã backend thay đổi. Kiểm thử xác nhận đạt | **Đạt** |
| 6 | Kiểm thử đầy đủ | Vitest, TypeScript, build, tài liệu đạt. Backend không chạy lại (không đổi mã) | **Đạt** |
| 7 | Ghi rõ SwiftShader | Mọi số liệu được ghi nhãn SwiftShader | **Đạt** |
| 8 | Tài liệu tiếng Việt cập nhật | Tài liệu này, kiểm kê đã đính chính, sổ quyết định, bốn báo cáo trung tâm | **Đạt** khi hoàn tất các mục trong 8 |

Ngoài các tiêu chí trên, sửa khung nhìn sau khi quay lại (mục 5.2) và kiểm tra chuyển nhà (mục 5.1) là bổ sung có kiểm chứng.

---

### 7.1 Ngoại lệ chấp nhận cục bộ (quyết định của chủ sở hữu, 2026-12-14)

Chủ sở hữu chấp nhận Phase 6F cục bộ với các ngoại lệ dưới đây. Mỗi ngoại lệ là **ghi nhận có chủ đích một kết quả chưa đạt hoặc một đánh đổi**, không phải thành công hiệu năng. Không mở lại Phase 6F để tối ưu thêm.

| Mã | Nội dung | Mục tiêu đề xuất | Kết quả đo (SwiftShader) | Phân loại |
|---|---|---|---|---|
| E-6F-1 | Tải tab Mô hình ở chế độ Living | Giảm ít nhất 20% | Giảm 9,7% (3.013 xuống 2.721 kB) | **Ngoại lệ đã chấp nhận**, không tính là đạt |
| E-6F-2 | Dung lượng tài sản Living (P3) | Giảm ít nhất 50% | Giảm 33,3% tổng (sofa −34,4%, cây −22,4%) | **Ngoại lệ đã chấp nhận**, không tính là đạt. Nén không mất dữ liệu đã xác minh từng đỉnh |
| E-6F-3 | Thời gian đến khung hình đầu tiên | Không có mục tiêu; là hồi quy đo được | Living 868 → 974 ms; nhà mẫu cũ 798 → 999 ms (mục 4.3) | **Hồi quy được chấp nhận** làm đánh đổi của tải theo cảnh |
| E-6F-4 | Chênh lệch ảnh còn lại | Không khác ngoài dự kiến | Sau P3: 3.124 pixel, toàn bộ trong dải trạng thái kết nối. Sau quay lại nhà mẫu cũ: 4.470 pixel (0,32%) chưa chẩn đoán | **Chấp nhận có mở**. Không ghi là bằng không |
| E-6F-5 | Tốc độ khung hình nhà mẫu cũ | Không giảm có ý nghĩa | Giảm nhẹ trong dải đo (mục 4.4) | **Chưa xác nhận là hồi quy**; chờ đo lại |

**Không thuộc ngoại lệ:** P1 không triển khai do tiền đề bị bác bỏ bằng đo đạc (quyết định C-6F-2, không phải ngoại lệ). Các yêu cầu phần cứng dưới đây vẫn **chưa được xác minh** và không được coi là đạt: GPU thật, thiết bị di động, Firefox, Safari, mục tiêu 30 fps, và toàn bộ mục phát hành chưa xác minh của Phase 6E.

---

## 8. Giới hạn và rủi ro còn lại

1. **Không có GPU thật.** Mọi số liệu là SwiftShader. Tốc độ khung hình trên GPU thật, và mục tiêu 30 fps, **chưa được xác nhận**.
2. **Không có phần cứng di động.** Hiệu năng trên thiết bị di động và trình duyệt ngoài Chrome (Firefox, Safari) **chưa được đo**.
3. **Chế độ Tự động vẫn tĩnh.** Đã chọn Phương án A. Điều chỉnh chất lượng lúc chạy chờ dữ liệu phần cứng.
4. **Cảnh báo kích thước gói còn lại.** Gói dùng chung three.js (`materials`) khoảng 560 kB (khoảng 150 kB nén gzip) vẫn được tải cho cả hai cảnh. Phase 6F không tách thêm. Cảnh báo 500 kB được giữ nguyên và được giải thích ở đây.
5. **Thời gian đến khung hình đầu tiên tăng** khoảng 100 đến 200 ms do tải gói theo cảnh. Đây là đánh đổi có chủ đích để giảm tải ban đầu.
6. **Phần chênh lệch 0,32% sau quay lại** (mục 5.2) chưa được chẩn đoán.
7. **Tốc độ khung hình nhà mẫu cũ** giảm nhẹ trong dải đo (mục 4.4). Chưa xác nhận là hồi quy.
8. **P1 chưa được triển khai.** Nếu sau này có bằng chứng về nhiều ngữ cảnh WebGL sống, cần đo lại trước khi thay đổi.
9. **Các yêu cầu phát hành vẫn mở:** GPU thật, phần cứng di động, Firefox và Safari, PostgreSQL, tương tác thực tế với nhà Living có quyền truy cập, và các mục phát hành của Phase 6E (13 mục chưa xác minh).

---

## 9. Bằng chứng

| Loại | Đường dẫn |
|---|---|
| Kiểm kê và đề xuất | `docs/06_ai_engineering/PHASE_6F_PERFORMANCE_INVENTORY.md`, `PHASE_6F_PROPOSAL.md` |
| Công cụ đo | `web/qa/phase6f-measure.mjs` |
| Kiểm tra chuyển nhà | `web/qa/phase6f-switch-check.mjs` |
| Đo trước và sau | `eval/results/performance_6f/before-*`, `after-p2-*`, `after-p3-*` |
| Kiểm tra chuyển nhà | `eval/results/performance_6f/switch-check-*` |
| Ảnh P3 | `eval/results/performance_6f/visual-p3-before/`, `visual-p3-after/` |
| Kiểm tra tất định cho P3 | `eval/results/performance_6f/determinism-probe-after-p3/` |
| Bản đo lỗi công cụ (v2) | `eval/results/performance_6f/instrument-v2-before-living-run1/` |

Các thư mục đo lỗi và chạy không hợp lệ được giữ nguyên, không xóa. Lần chạy `switch-check-before-run1` có 9 lỗi môi trường (mục 5.1) được giữ như bằng chứng có nhãn.

### 9.1 Nguồn gốc thay đổi `ModelPage.tsx` và `HouseScene.tsx`

Hai tệp này có thay đổi chưa commit trước khi các commit 6F được tạo. Lịch sử git chỉ cho thấy chúng đã được commit trong `da1ae56`, cùng đợt với các commit 6F khác. Bảng dưới đây phân biệt những gì đã kiểm chứng với những gì không kiểm chứng được.

| Mục | Bằng chứng | Kết luận |
|---|---|---|
| Diff ban đầu | `eval/results/performance_6f/provenance/da1ae56_scene_files.patch` (195 dòng, commit `da1ae56`) | Đã bảo toàn. Nội dung khớp mô tả P2 (tải lười, gỡ canvas nhà mẫu cũ, ghi nhớ camera) |
| Thống kê commit | `eval/results/performance_6f/provenance/da1ae56_commit_stat.txt` | `ModelPage.tsx` +74/−48 dòng tổng hợp với `HouseScene.tsx` (2 tệp) |
| Thời gian chỉnh sửa | `ModelPage.tsx` 22:39:02, `HouseScene.tsx` 22:31:56 (2026-12-13, giờ Việt Nam) | Trùng khoảng thời gian tạo các commit 6F (22:39:29–22:39:30) |
| Nhật ký tham chiếu | `eval/results/performance_6f/provenance/reflog_excerpt.txt` | Commit `da1ae56` là commit có nội dung hai tệp này. Không có `stash` nào |
| Ảnh snapshot trước phiên | Không tìm thấy trong repository, reflog hay thư mục tạm | **Không có** |
| Trạng thái khi phiên bắt đầu | Danh sách thay đổi lúc đầu phiên chỉ có tệp chưa theo dõi; hai tệp này sạch | Hai tệp đã được commit trước khi phiên này bắt đầu |
| Mã băm hiện tại | `eval/results/performance_6f/provenance/current_file_sha256.txt` | Ghi để đối chiếu về sau |

**Kết luận về quyền sở hữu:** không thể xác lập độc lập ai là người viết các thay đổi trong `da1ae56`. Commit mang tên tác giả của chủ repository và có dòng đồng tác giả AI. Không có snapshot trước phiên để so sánh. **Không hoàn nguyên, không ghi đè** các thay đổi này. Nội dung được giữ nguyên trong lịch sử git và được kiểm thử như một phần của Phase 6F.

Chưa chẩn đoán: nguồn gốc của chênh lệch 0,32% (mục 5.2) không liên quan đến câu hỏi quyền sở hữu này.

---

## 10. Hành động tiếp theo

1. Commit có thể duyệt riêng cho công cụ đo, P3, P2 và sửa camera, và tài liệu (mục 11).
2. Phase 7 đã có đề xuất chờ duyệt: `docs/08_quality_assurance/PHASE_7_VALIDATION_RELEASE_PROPOSAL.md`. Chưa triển khai.
3. Khi có GPU thật hoặc thiết bị di động, chạy lại `phase6f-measure.mjs` với cùng quy ước và so sánh với bảng ở mục 4.

---

## 11. Commit

Các commit được tạo cục bộ, không push, không merge, không triển khai. Danh sách commit thực tế được ghi trong `reports/PROJECT_STATUS.md` sau khi commit.
