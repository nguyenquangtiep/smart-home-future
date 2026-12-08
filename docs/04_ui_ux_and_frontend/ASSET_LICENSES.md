# Giấy phép và nguồn gốc tài sản 3D

## Tóm tắt

Tài liệu này ghi lại mọi tệp mô hình 3D (GLB) mà giao diện sơ đồ căn hộ đang tải, gồm nguồn, tác giả, giấy phép, cách nén và chỗ dùng trong mã. Mục tiêu là mỗi tệp trong `web/public/models/` truy được về một nguồn mở, có giấy phép cho phép dùng thương mại và không yêu cầu ghi công bắt buộc.

Trạng thái hiện tại: **đã tích hợp và kiểm trên trình duyệt cục bộ (chụp ảnh). Chưa được chủ sản phẩm duyệt thẩm mỹ.** Chưa mua tài sản nào; toàn bộ tệp lấy từ kho công khai miễn phí.

## Nguồn và giấy phép

Nguồn duy nhất là [Poly Haven](https://polyhaven.com), kho tài sản 3D, HDRI và vật liệu. Theo chính sách công khai của Poly Haven, tài sản được phát hành theo **CC0 1.0 Universal** (miền công cộng): được sao chép, sửa đổi và dùng thương mại mà không cần xin phép và không cần ghi công.

Lưu ý kiểm chứng: tệp thông tin đã tải về (`info.json`) không ghi trường giấy phép riêng cho từng tài sản. Giấy phép CC0 được suy ra từ chính sách chung của Poly Haven. Trước khi phát hành công khai, cần mở từng trang tài sản trên polyhaven.com để xác nhận lại.

| Tệp trong repo | Tên trên Poly Haven | Slug | Tác giả (theo Poly Haven) | Giấy phép | Dùng cho |
|---|---|---|---|---|---|
| `models/apartment/sofa_02.glb` | Sofa 02 | `sofa_02` | Kirill Sannikov | CC0 (theo chính sách) | Sofa phòng khách |
| `models/apartment/modern_coffee_table_01.glb` | Modern Coffee Table 01 | `modern_coffee_table_01` | Amin | CC0 (theo chính sách) | Bàn trà phòng khách |
| `models/apartment/side_table_01.glb` | Side Table 01 | `side_table_01` | James Ray Cock | CC0 (theo chính sách) | Bàn phụ phòng khách và phòng ngủ |
| `models/apartment/old_bed_frame.glb` | Old Bed Frame | `old_bed_frame` | Luca B | CC0 (theo chính sách) | Khung giường phòng ngủ |

Phiên bản: độ phân giải 1k, lấy qua API công khai của Poly Haven (`api.polyhaven.com`) ngày 2026-12-08.

## Cách xử lý tệp

1. Tải tệp 1k (GLB) từ API công khai của Poly Haven.
2. Nén bằng công cụ `gltf-transform` với bộ nén hình học meshopt và chuyển texture sang WebP. Mục đích là giảm dung lượng để tải nhanh trên điện thoại. Việc nén không đổi tên tác giả hay nội dung giấy phép.
3. Đặt vào `web/public/models/apartment/`.

Kết quả: bốn tệp tổng cộng khoảng 1,2 MB.

## Chỉnh sửa trong ứng dụng

- Sofa được gán màu xanh xám phẳng (`#8a9a8c`) và bỏ texture gốc. Lý do: texture gốc quá tối, khi hiển thị gần như đen và làm căn hộ trông nặng nề. Đây là chỉnh sửa hiển thị trong mã, không sửa tệp gốc.
- Mỗi lần đặt mô hình đều clone vật liệu, nên đổi màu một bản không ảnh hưởng bản khác.

## Mô hình đã tải nhưng không dùng

| Slug | Lý do không đưa vào repo |
|---|---|
| `electric_stove` | Căn hộ hai phòng trong dữ liệu demo không có khu bếp. |
| `dining_table`, `dining_chair_02` | Không có khu vực ăn trong dữ liệu demo. Đã xóa khỏi repo. |
| `modern_ceiling_lamp_01` | Đèn trần hiện vẫn dựng bằng hình học trong mã (`CeilingLight`), vì trạng thái bật/tắt cần gắn với vật liệu phát sáng của chính đèn đó. Chưa thử thay bằng mô hình này. |

## Giới hạn

- Nội dung giấy phép chỉ được xác nhận theo chính sách công khai của Poly Haven, chưa đối chiếu từng trang tài sản trong tài liệu này.
- Tường, sàn và cửa sổ vẫn là hình học dựng bằng mã, chưa dùng mô hình kiến trúc. Chỉ đồ nội thất dùng GLB.
- Tài sản chưa được kiểm trên thiết bị di động thật; chỉ kiểm bằng Chrome headless ở chiều rộng 390 px.
- Chất lượng thẩm mỹ cần chủ sản phẩm duyệt. Kiểm chức năng không thay thế việc duyệt này.

## Việc cần làm tiếp

1. Đối chiếu giấy phép CC0 của bốn tài sản trên trang Poly Haven và ghi ngày kiểm tra.
2. Chủ sản phẩm xem ảnh chụp trong `docs/08_quality_assurance/` và quyết định có giữ hay thay tài sản.
3. Nếu cần thêm khu bếp hoặc đèn trang trí, tải thêm và cập nhật bảng trên.
