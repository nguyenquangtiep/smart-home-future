# Giấy phép và nguồn gốc tài sản 3D

## Tóm tắt

Tài liệu này ghi lại mọi tệp mô hình 3D (GLB, glTF) và ảnh texture PBR mà giao diện căn hộ đang tải: nguồn, tác giả, giấy phép, cách xử lý và chỗ dùng trong mã. Mục tiêu là mỗi tệp trong `web/public/models/` và `web/public/textures/` truy được về một nguồn mở, có giấy phép cho phép dùng thương mại và không yêu cầu ghi công bắt buộc.

Trạng thái hiện tại: **đã tích hợp và kiểm trên trình duyệt cục bộ (chụp ảnh). Chưa được chủ sản phẩm duyệt thẩm mỹ.** Chưa mua tài sản nào; toàn bộ tệp lấy từ kho công khai miễn phí.

## Nguồn và giấy phép

Có hai nguồn, đều theo **CC0 1.0 Universal** (miền công cộng): được sao chép, sửa đổi và dùng thương mại mà không cần xin phép và không cần ghi công.

| Nguồn | Nội dung | Căn cứ kiểm |
|---|---|---|
| [Poly Haven](https://polyhaven.com) | Mô hình nội thất, cây | Trang giấy phép `polyhaven.com/license` ghi CC0. Tệp thông tin không có trường giấy phép riêng cho từng tài sản. |
| [ambientCG](https://ambientcg.com) | Vật liệu PBR (màu, pháp tuyến, độ nhám) | Trang từng tài sản (`view?id=...`) ghi "Public Domain license" (tương đương CC0). Kiểm ngày 2026-12-08. |

Lưu ý kiểm chứng: giấy phép CC0 của từng tài sản được xác nhận theo trang chính sách và trang tài sản tại thời điểm kiểm. Trước khi phát hành công khai, cần mở lại từng trang để ghi ngày kiểm lần cuối.

### Mô hình (Poly Haven)

| Tệp trong repo | Tên trên Poly Haven | Slug | Tác giả (theo Poly Haven) | Dùng cho |
|---|---|---|---|---|
| `models/apartment/sofa_02.glb` | Sofa 02 | `sofa_02` | Kirill Sannikov | Sofa phòng khách |
| `models/apartment/modern_coffee_table_01.glb` | Modern Coffee Table 01 | `modern_coffee_table_01` | Amin | Bàn trà phòng khách |
| `models/apartment/side_table_01.glb` | Side Table 01 | `side_table_01` | James Ray Cock | Bàn phụ phòng khách và phòng ngủ |
| `models/apartment/potted_plant_02/potted_plant_02_1k.gltf` (+ `.bin`, `textures/`) | Potted Plant 02 | `potted_plant_02` | Theo trang Poly Haven | Cây trong chậu, phòng khách và phòng ngủ |

Phiên bản: độ phân giải 1k, lấy qua API công khai của Poly Haven (`api.polyhaven.com`) ngày 2026-12-08.

### Vật liệu PBR (ambientCG)

| Tệp trong repo | Tài sản | Slug | Dùng cho |
|---|---|---|---|
| `textures/wood-floor-001/` (`color.jpg`, `normalgl.jpg`, `roughness.jpg`) | Wood Floor 001 | `WoodFloor001` | Sàn gỗ sồi sáng, cả hai phòng |
| `textures/plaster-001/` (`color.jpg`, `normalgl.jpg`, `roughness.jpg`) | Plaster 001 | `Plaster001` | Tường thạch cao |

Phiên bản: 1K JPG, tải ngày 2026-12-08. Cách xử lý ở mục dưới.

## Cách xử lý tệp

**Vật liệu PBR**
1. Lấy gói 1K-JPG, chỉ giữ ba bản: màu (`Color`), pháp tuyến OpenGL (`NormalGL`), độ nhám (`Roughness`). Bỏ bản chuyển vị (`Displacement`) và bản DirectX vì không dùng.
2. Nén JPEG chất lượng 82, progressive. Kết quả: sàn gỗ khoảng 0,24 MB, thạch cao khoảng 0,42 MB (trước nén khoảng 5,8 MB cho cả hai).
3. Thạch cao: bản màu được chỉnh độ sáng và sắc độ, đưa trung bình từ xám (215, 211, 208) về (240, 236, 229), để nhân với màu kem ấm `#f3eee6` không ra màu xám. Cấu trúc và chi tiết của texture giữ nguyên. Đây là chỉnh sửa ảnh, không phải thay đổi tài sản.

**Mô hình**
1. Tải tệp 1k từ API công khai của Poly Haven.
2. Đặt vào `web/public/models/apartment/`. Với cây, giữ nguyên định dạng glTF cùng tệp `.bin` và `textures/` vì glTF tham chiếu tệp bên cạnh.
3. Sofa được gán màu xanh xám phẳng (`#8a9a8c`) và bỏ texture gốc, vì texture gốc quá tối. Đây là chỉnh sửa hiển thị trong mã.

Giới hạn về nén mô hình: tệp `potted_plant_02.bin` còn **1,85 MB**. Việc tối ưu hình học bằng công cụ `gltf-transform` chưa thực hiện, vì quyền cài công cụ bên ngoài bị từ chối trong phiên làm việc này. Đây là việc cần làm tiếp, đã nêu trong mục Việc cần làm.

## Chỉnh sửa trong ứng dụng

- Mỗi lần đặt mô hình đều clone vật liệu, nên đổi màu một bản không ảnh hưởng bản khác.
- Sàn gỗ được lặp theo mét: mỗi ô texture phủ 2 m. Mỗi phòng có bản sao riêng để kích thước lặp đúng, nhưng các bản sao dùng chung dữ liệu ảnh nên không tải thêm.
- Texture tải khi người dùng mở trang Mô hình 3D, cùng lúc với mô hình. Trước khi tải xong, sàn và tường hiện màu phẳng dự phòng.

## Đã bỏ

| Tệp / slug | Lý do |
|---|---|
| `models/apartment/old_bed_frame.glb` (`old_bed_frame`) | Khung giường gỉ sét, không hợp căn hộ hiện đại. Giường nay dựng bằng hình hộp (khung, nệm, chăn, gối) trong mã. Tệp đã xóa khỏi repo. |
| `electric_stove` | Căn hộ demo không có khu bếp. |
| `dining_table`, `dining_chair_02` | Không có khu vực ăn trong dữ liệu demo. |
| `modern_ceiling_lamp_01` | Đèn trần vẫn dựng trong mã (`CeilingLight`) vì trạng thái bật/tắt gắn với vật liệu phát sáng của đèn. |

Không có mô hình giường có gối và chăn phù hợp trong kho Poly Haven đã kiểm, nên giường là hình hộp dựng trong mã.

## Giới hạn

- Giấy phép CC0 được xác nhận theo trang chính sách và trang tài sản, không kiểm từng trang tại mọi thời điểm.
- Giường, tủ TV, rèm và cửa vẫn là hình học dựng bằng mã, chưa dùng mô hình kiến trúc (cửa, cửa sổ, rèm) từ kho tài sản.
- Tệp cây chưa tối ưu hình học (1,85 MB).
- Tài sản chưa được kiểm trên thiết bị di động thật; chỉ kiểm bằng Chrome headless.
- Chất lượng thẩm mỹ cần chủ sản phẩm duyệt. Kiểm chức năng không thay thế việc duyệt này.

## Việc cần làm tiếp

1. Mở lại trang từng tài sản trên Poly Haven và ambientCG, ghi ngày kiểm giấy phép.
2. Tối ưu `potted_plant_02.bin` (giảm số đỉnh hoặc nén hình học) bằng công cụ được phép cài đặt; đo lại kích thước tải.
3. Chủ sản phẩm xem ảnh chụp trong `docs/08_quality_assurance/assets/ui-v4/` và quyết định có giữ hay thay tài sản.
