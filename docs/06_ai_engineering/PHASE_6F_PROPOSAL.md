# Phase 6F: đề xuất triển khai hiệu năng, giao diện và trải nghiệm

**Ngày:** 2026-12-13. **Trạng thái:** **chờ duyệt.** Chưa triển khai mã lõi. **Căn cứ:** `PHASE_6F_PERFORMANCE_INVENTORY.md` (số đo nền, cùng commit `7bf66f8`).

## 1. Tóm tắt điều hành

Đề xuất gồm bốn cải tiến có phạm vi cố định, sắp theo mức ưu tiên, cộng một việc đo lường bắt buộc trước khi thay đổi chất lượng mặc định.

Nguyên tắc:

- Không giảm chất lượng hình ảnh mặc định để đạt mục tiêu hiệu năng.
- Không sửa cơ chế xác nhận, phân quyền, thực thi hay kiểm toán.
- Không đưa ra số fps phần cứng khi chưa đo phần cứng.
- Mọi thay đổi có số đo trước và sau, cùng bằng chứng hình ảnh.

Kết quả mong đợi của đề xuất: giảm tải của tab Mô hình, bỏ tài nguyên WebGL thừa khi ở chế độ Living, nén tài sản Living, và có công cụ đo đúng hơn cho các bước sau. Đề xuất **không** cam kết đạt 30 fps trên thiết bị thật.

## 2. Vấn đề cần giải quyết

| Mức | Vấn đề | Bằng chứng trong kiểm kê |
|---|---|---|
| 1 | Chế độ Living giữ khung vẽ nhà mẫu cũ bị ẩn, tạo hai ngữ cảnh WebGL | Hai thẻ `canvas`; `hidden` trong `ModelPage.tsx` |
| 2 | Gói trang mô hình 1.265 kB, build cảnh báo, cả hai cảnh đều nằm trong một gói | Build sản xuất; `ModelPage` import trực tiếp `HouseScene` và `LivingHouse3D` |
| 3 | Tài sản Living chưa nén, trong khi bộ nạp đã hỗ trợ meshopt | `extensionsUsed` của GLB |
| 4 | Chọn Tự động dựa trên tín hiệu tĩnh, không dựa trên đo lường | `resolveQuality` trong `livingQuality.ts` |
| 5 | Công cụ fps proxy không đo thời gian vẽ nên không so sánh được kiến trúc vòng lặp | Mục 5 của kiểm kê |
| 6 | Chưa có số đo độ trễ xác nhận đến khung hình, tiếp cận, vùng chạm | Mục 4, 10 của kiểm kê |

## 3. Sơ đồ quyết định

```mermaid
flowchart TB
    Start[Bắt đầu Phase 6F] --> Measure[Đo nền có công cụ đúng]
    Measure --> P1[P1 Giải phóng cảnh cũ khi ở chế độ Living]
    Measure --> P2[P2 Tách gói trang mô hình theo cảnh]
    Measure --> P3[P3 Nén tài sản Living bằng meshopt]
    P1 --> Verify[Đo lại và so ảnh chụp]
    P2 --> Verify
    P3 --> Verify
    Verify --> Gate{Đạt tiêu chí cục bộ}
    Gate -->|Có| Accept[Chấp nhận cục bộ]
    Gate -->|Không| Fix[Sửa hoặc hoãn]
    Accept --> Hardware[Phần cứng thật vẫn là blocker]
```

## 4. Các cải tiến theo thứ tự ưu tiên

### P0. Công cụ đo đúng (bắt buộc, trước mọi thay đổi)

**Vấn đề:** fps proxy không phản ánh thời gian vẽ, nhất là với vòng lặp theo yêu cầu.

**Đề xuất:** thêm vào thử nghiệm đo: số lệnh vẽ, số tam giác, số chương trình shader, số ngữ cảnh WebGL và thời gian vẽ trung bình mỗi khung, lấy từ `renderer.info` của three.js khi có thể. Đặt trong `web/qa/`, không đưa vào mã sản phẩm.

**Tiêu chí:** cùng một kịch bản chạy được ba lần, sai số giữa các lần được ghi lại. Mọi số liệu ghi kèm loại renderer.

**Rủi ro:** thêm đo lường vào mã sản phẩm sẽ làm đổi hiệu năng. Vì vậy công cụ đo nằm ngoài mã sản phẩm.

### P1. Giải phóng khung vẽ nhà mẫu cũ khi ở chế độ Living (lõi)

**Vấn đề:** khung vẽ nhà mẫu cũ vẫn giữ ngữ cảnh WebGL trong chế độ Living.

**Ràng buộc:** mã ghi chú rằng gỡ bỏ thành phần làm hỏng nhãn được đưa vào `canvas` bằng portal của React. Không gỡ bỏ thành phần khi chưa sửa cách quản lý portal.

**Hướng xử lý (chọn sau khi đo):**

- **A.** Giữ thành phần, nhưng giải phóng tài nguyên GPU (gọi `dispose` và giải phóng ngữ cảnh) khi chuyển sang Living, và dựng lại khi quay lại nhà mẫu cũ. Đây là đề xuất chính.
- **B.** Đưa nhãn ra khỏi `canvas`. Không khuyến nghị trong Phase 6F, vì thay đổi cấu trúc giao diện 3D.

**Tiêu chí chấp nhận (cục bộ):**

- Ở chế độ Living, số thẻ `canvas` và số ngữ cảnh WebGL giảm về 1 (đo bằng công cụ P0).
- Chuyển nhà hai chiều vẫn hiển thị đúng, không mất nhãn, không mất lựa chọn thiết bị.
- Kiểm thử hiện có vẫn đạt. Thêm kiểm thử cho chuyển nhà.
- Ảnh chụp trước và sau cùng cảnh không khác biệt ngoài dự kiến.

### P2. Tách gói trang mô hình theo cảnh (lõi)

**Vấn đề:** gói `ModelPage` 1.265 kB gồm cả mã của nhà mẫu cũ và nhà Living.

**Đề xuất:** tải lười cảnh nhà mẫu cũ và cảnh Living theo lựa chọn nhà, để chế độ Living không tải mã của nhà mẫu cũ. Nếu cần, tách thư viện three.js thành gói riêng để trình duyệt cache.

**Tiêu chí chấp nhận (cục bộ):**

- Ở chế độ Living, số byte tải của tab Mô hình giảm so với 3.013 kB nền. Mục tiêu đề xuất: giảm ít nhất 20%, **chưa xác nhận**.
- Build không còn cảnh báo gói trên 500 kB, hoặc có giải thích và ngưỡng được ghi nhận.
- Không đổi hành vi chuyển nhà và trạng thái hiển thị.

**Rủi ro:** tách gói có thể làm chậm lần chuyển đầu tiên. Đo thời gian tới khung hình đầu tiên trước và sau.

### P3. Nén tài sản Living bằng meshopt (lõi, nhỏ)

**Vấn đề:** `sofa-l-silver.glb` 555 kB và `plant-indoor.glb` 58 kB chưa nén.

**Đề xuất:** nén meshopt bằng công cụ có sẵn trong pipeline Blender hoặc `gltf-transform`. Giữ nguyên tệp gốc. Ghi rõ công cụ và phiên bản trong tài liệu tài sản.

**Tiêu chí chấp nhận (cục bộ):**

- Kích thước tệp giảm ít nhất 50%, **mục tiêu đề xuất, chưa xác nhận**.
- Số đỉnh, số mesh và tên nút không đổi. Kiểm tra bằng chỉ số trong GLB.
- Ảnh chụp cùng góc máy không khác biệt ngoài dự kiến.
- Giấy phép tài sản được cập nhật trong `ASSET_LICENSES.md` nếu cần.

### P4. Chế độ Tự động (quyết định của chủ sở hữu)

**Vấn đề:** Tự động dựa trên tín hiệu tĩnh và có thể chọn Trung bình trên máy yếu.

**Phương án:**

- **A (đề xuất):** giữ hành vi hiện tại. Thu thập số đo phần cứng thật (blocker R-HARDWARE) trước khi đổi.
- **B:** thêm điều chỉnh động theo thời gian vẽ, có độ trễ và không tự nâng lên Cao. Đây là thay đổi hành vi cần duyệt riêng.

**Quyết định cần:** chọn A hoặc B. Phase 6F chỉ làm A nếu chủ sở hữu không chọn B.

### Ngoài phạm vi lõi

| Mục | Lý do để ngoài |
|---|---|
| Đổi mức chất lượng mặc định | Không được làm chỉ để đạt số đo |
| Chuyển sang nhãn ngoài canvas (P1-B) | Thay đổi kiến trúc giao diện 3D |
| Đo độ trễ xác nhận đến khung hình trên GPU | Cần phần cứng thật |
| Tối ưu bảng điều khiển 479 kB | Chưa có bằng chứng là vấn đề |
| Thêm tiếp cận bàn phím đầy đủ cho cảnh 3D | Mở rộng thành một phase giao diện riêng |

## 5. Trải nghiệm và tiếp cận (đánh giá, không sửa mã trong Phase 6F)

Phase 6F đánh giá các mục sau bằng công cụ có sẵn, ghi kết quả, và chỉ sửa lỗi nghiêm trọng:

| Mục | Phương pháp | Đầu ra |
|---|---|---|
| Bố cục máy tính bảng | Chụp ảnh ở 768 px và 1024 px | Ảnh chụp và danh sách lỗi |
| Tiếp cận | Chạy kiểm tra ARIA và độ tương phản trên các trang chính | Danh sách với mức độ |
| Vùng chạm | Đo kích thước nút điều khiển trên màn hình nhỏ | Số đo và danh sách nút dưới mức tối thiểu |
| Độ trễ xác nhận | Đo từ nhấp xác nhận đến thay đổi trạng thái hiển thị (không đo khung 3D) | Số đo trên SwiftShader, ghi rõ giới hạn |

## 6. Tiêu chí chấp nhận cục bộ (đo được)

Phase 6F được chấp nhận cục bộ khi:

1. Công cụ đo P0 chạy ba lần cho kịch bản Living và nhà mẫu cũ, có số liệu và sai số.
2. Ở chế độ Living, số thẻ `canvas` bằng 1, nếu P1 được triển khai.
3. Số byte tải của tab Mô hình ở chế độ Living giảm, nếu P2 được triển khai. Mức giảm được ghi, không so với mục tiêu chưa xác nhận.
4. Tài sản Living nén đúng và giảm dung lượng, nếu P3 được triển khai. Ảnh chụp trước và sau không khác biệt ngoài dự kiến.
5. Không có thay đổi hành vi xác nhận, phân quyền hay thực thi. Chạy lại kiểm thử xác nhận và bộ kiểm thử liên quan.
6. Kiểm thử đầy đủ: Vitest, TypeScript, build, kiểm thử tài liệu, kiểm thử backend đầy đủ khi mã backend không đổi thì ghi là lịch sử.
7. Mọi số liệu ghi rõ là SwiftShader, không phải GPU thật.
8. Tài liệu tiếng Việt cập nhật: kiểm kê, đề xuất, báo cáo đánh giá, sổ quyết định và các báo cáo trung tâm.

## 7. Phân loại

| Loại | Mục |
|---|---|
| Lõi (triển khai sau khi duyệt) | P0, P1 (hướng A), P2, P3 |
| Cần quyết định của chủ sở hữu | P4 (A hoặc B), P1 (A hoặc B) |
| Tùy chọn | Đánh giá tiếp cận, vùng chạm, máy tính bảng (mục 5) |
| Blocker phát hành (không đóng trong Phase 6F) | Đo GPU thật; đo di động thật; Firefox và Safari; PostgreSQL cho API; độ trễ xác nhận trên GPU thật |

## 8. Rủi ro và kiểm soát

| Rủi ro | Kiểm soát |
|---|---|
| Giải phóng ngữ cảnh làm hỏng chuyển nhà | Kiểm thử chuyển nhà hai chiều và ảnh chụp trước sau |
| Tách gói làm chậm lần chuyển đầu | Đo thời gian tới khung hình đầu tiên |
| Nén meshopt làm lệch hình học | So chỉ số GLB và ảnh chụp |
| Đo SwiftShader bị hiểu là GPU | Ghi loại renderer trong mọi kết quả |
| Thay đổi chất lượng mặc định để đạt số đo | Cấm trong đề xuất; mọi thay đổi mặc định cần duyệt riêng |
| Công cụ đo làm đổi hiệu năng | Công cụ nằm ngoài mã sản phẩm |

## 9. Thứ tự triển khai sau khi duyệt

1. P0: công cụ đo, ghi số nền lại bằng công cụ mới.
2. P3: nén tài sản (ít rủi ro, không đổi mã).
3. P1: giải phóng khung vẽ cũ, theo hướng A nếu được duyệt.
4. P2: tách gói.
5. Đo lại, so ảnh chụp, cập nhật tài liệu, chấp nhận cục bộ.

Mỗi bước có commit riêng. Không đẩy, không hợp nhất, không triển khai.

## 10. Quyết định cần từ chủ sở hữu

1. Duyệt đề xuất lõi gồm P0, P1 (hướng A), P2 và P3.
2. Chọn hướng cho chế độ Tự động: giữ hiện tại (A, đề xuất) hay điều chỉnh động (B). B sẽ là phạm vi riêng.
3. Xác nhận rằng mục tiêu giảm byte và kích thước (20% và 50%) chỉ là mục tiêu đề xuất, chưa xác nhận, và chỉ dùng để đánh giá.

Sau khi chủ sở hữu duyệt các mục trên, Phase 6F sẽ triển khai theo thứ tự ở mục 9.
