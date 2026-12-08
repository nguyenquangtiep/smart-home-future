# ADR 0011: Khung camera 3D theo tỉ lệ khung hình, góc nhìn phẳng hơn trên màn hình rộng

- **Trạng thái:** ✅ **Accepted** — chủ sản phẩm chấp nhận ngày 2026-12-08, kèm 56% chiều rộng là đủ cho bản phát hành (mục tiêu 80–90% không còn bắt buộc)
- **Ngày:** 2026-12-08 · **Liên quan:** [ADR 0010](0010-procedural-apartment-default-blender-experiment.md), [UI_V4_DESIGN_REVIEW](../../08_quality_assurance/UI_V4_DESIGN_REVIEW.md)

## 1. Bối cảnh (có dẫn chứng)

- Camera khớp khung bằng cách chiếu các góc nhà, mép sàn và hotspot, rồi tìm khoảng cách nhỏ nhất vừa khung (`cameraViews.ts`, `fitDistance`).
- Mô phỏng khung 1140 × 630 px (tỉ lệ 1,81), góc nhìn cũ (độ cao 46°, phương vị 43°):
  - Chiều cao nhà chạm giới hạn 80% (do lề 10%).
  - Chiều rộng chỉ **46%** (đo trên 8 góc nhà, không tính mép sàn).
- Nguyên nhân: khung rộng nhưng căn nhà cao hơn tương đối, nên chiều cao là giới hạn.

## 2. Phương án

| Phương án | Chiều rộng nhà | Chiều cao nhà | Đánh đổi |
|---|---|---|---|
| A. Giữ góc cũ | 46% | 70% | Tường cắt che ít hơn, nhưng nhà nhỏ trên màn hình rộng |
| B. Góc phẳng hơn (34°, phương vị 32°) chỉ khi tỉ lệ khung ≥ 1,5 | **56%** | 67% | Tường cắt phía trước che nhiều hơn một chút; màn hình hẹp giữ góc cũ |
| C. Giảm lề từ 10% xuống 5% | ~52% | ~85% | Hotspot ở mép dễ bị cắt |
| D. Hệ số zoom cố định | tùy ý | tùy ý | Bị cấm bởi brief: không dùng hệ số cố định thay cho khớp khung |

Mục tiêu 80–90% chiều rộng **không đạt được** bằng cách khớp khung ở tỉ lệ 1,81 mà vẫn giữ toàn bộ chiều cao và hotspot.

## 3. Quyết định

Chọn **B**:

- `orbitDirection(aspect)` trả về góc phẳng hơn khi `aspect ≥ WIDE_ASPECT (1.5)`. Màn hình hẹp (điện thoại) giữ góc cũ.
- Lề và phép khớp khung không đổi, nên vẫn không cắt hình.
- Test hồi quy đo chiều rộng nhà trên các góc nhà (không tính sàn): phải lớn hơn 0,52.

## 4. Hệ quả

- Desktop: nhà rộng hơn khoảng 20% (46% → 56%).
- Tường cắt phía trước che các đồ đạc nhiều hơn một chút. Cần chủ sản phẩm đánh giá trên ảnh.
- Điện thoại: không đổi.
- Khi thay đổi lề hoặc góc nhìn, cần chạy lại test camera.

## 5. Khi nào xem lại

- Khi chủ sản phẩm yêu cầu nhà chiếm 80–90% chiều rộng. Khi đó cần đổi tỉ lệ khung (ví dụ tăng chiều cao canvas) hoặc chấp nhận góc nhìn gần như chính diện.
- Khi có thêm phòng, làm nhà có tỉ lệ khác.
