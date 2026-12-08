# ADR 0010: Căn hộ 3D giữ hình học thủ tục làm mặc định; Blender chỉ là thí nghiệm

- **Trạng thái:** ✅ **Accepted** — chủ sản phẩm chấp nhận ngày 2026-12-08: giữ hình học thủ tục làm mặc định, giữ nhánh Blender làm thí nghiệm có cờ build
- **Ngày:** 2026-12-08 · **Liên quan:** [UI_V4_DESIGN_REVIEW](../../08_quality_assurance/UI_V4_DESIGN_REVIEW.md), [BLENDER_ASSET_WORKFLOW](../../04_ui_ux_and_frontend/BLENDER_ASSET_WORKFLOW.md)

## 1. Bối cảnh (có dẫn chứng)

- Cảnh 3D của `ui/redesign-v4` dựng tường, sàn, cửa, cửa sổ bằng hình học thủ tục (`web/src/twin/Apartment.tsx`).
- Thí nghiệm Blender thay cửa phòng khách bằng một GLB 16 KB. Đo trên trình duyệt, khác biệt thị giác rất nhỏ. Tải 3D lần đầu tăng từ 2.661 KB lên 2.678 KB.
- Nhiều vòng trước đã tốn công vào tài sản riêng lẻ (cây, cửa, cửa sổ) trong khi cảnh tổng thể chưa đổi đáng kể.
- Không tìm được cửa hoặc cửa sổ nhà ở CC0 trong danh mục Poly Haven (522 mô hình đã kiểm).

## 2. Phương án

| Phương án | Ưu | Nhược |
|---|---|---|
| A. Thủ tục làm mặc định, Blender là thí nghiệm có cờ build | Ít phụ thuộc, không tải tài sản thí nghiệm, giữ được bằng chứng | Chất lượng hình ảnh giới hạn bởi hình học đơn giản |
| B. GLB Blender làm mặc định cho phòng khách | Chi tiết cửa nhiều hơn | Khác biệt nhỏ, thêm quy trình xuất, script và tệp nguồn phải bảo trì |
| C. Mở rộng Blender sang mọi phòng | Nhất quán hơn về hình khối | Vượt phạm vi PoC, cần duyệt riêng, chi phí tăng |

## 3. Quyết định

Chọn **A**:

- Hình học thủ tục là mặc định. Cửa Blender chỉ hiện khi build với `VITE_EXPERIMENT_BLENDER_DOOR=true`.
- Bản mặc định không tải `models/experiments/door_living_room.glb`. Tệp vẫn nằm trong bản build vì Vite chép thư mục `public`, nhưng trình duyệt không yêu cầu tệp này.
- Giữ lại: script `web/blender/build_living_room_door.py`, tệp nguồn `web/blender/source/door_living_room.blend`, GLB thí nghiệm, ảnh so sánh, tài liệu quy trình.
- Không mở rộng Blender sang phòng khác trong vòng này.

## 4. Hệ quả

- Mặc định không tăng tải do thí nghiệm. Đo lặp 3 lần: tải 3D 2.666 KB ở cả ba lần.
- Thí nghiệm vẫn kiểm chứng được bằng cách build với cờ. Muốn bật cho bản triển khai cần quyết định riêng và cập nhật ADR này.
- Thêm một cờ build phải được quản lý trong quy trình triển khai (không đặt trên Render khi chưa duyệt).

## 5. Khi nào xem lại

- Khi chủ sản phẩm duyệt thẩm mỹ V4 hoặc yêu cầu thay đổi hướng kiến trúc.
- Khi có tài sản cửa, cửa sổ nhà ở đã kiểm giấy phép CC0 hoặc có ngân sách hợp lệ.
- Khi đo được trên phần cứng thật rằng hình học thủ tục là điểm nghẽn hiệu năng hoặc thị giác.
