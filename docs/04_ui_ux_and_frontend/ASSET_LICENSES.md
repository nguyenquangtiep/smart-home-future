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
| `models/apartment/potted_plant_02.glb` | Potted Plant 02 | `potted_plant_02` | Theo trang Poly Haven | Cây trong chậu, phòng khách và phòng ngủ. Bản đã tối ưu, xem mục Mô hình |

Phiên bản: độ phân giải 1k, lấy qua API công khai của Poly Haven (`api.polyhaven.com`) ngày 2026-12-08.

### Vật liệu PBR (ambientCG)

| Tệp trong repo | Tài sản | Slug | Dùng cho |
|---|---|---|---|
| `textures/wood-floor-001/` (`color.jpg`, `normalgl.jpg`, `roughness.jpg`) | Wood Floor 001 | `WoodFloor001` | Sàn gỗ sồi sáng, cả hai phòng |
| `textures/plaster-001/` (`color.jpg`, `normalgl.jpg`, `roughness.jpg`) | Plaster 001 | `Plaster001` | Tường thạch cao |

Phiên bản: 1K JPG, tải ngày 2026-12-08. Cách xử lý ở mục dưới.

### Đã đánh giá nhưng không dùng (cửa, cửa sổ)

Ngày khảo sát: 2026-12-08. Nguồn: danh sách công khai `https://api.polyhaven.com/assets?t=models` (522 mô hình), lọc theo tên, danh mục và thẻ chứa `door`, `window`, `curtain`.

| Mô hình Poly Haven | Lý do không dùng |
|---|---|
| Large Castle Door | Cửa lâu đài, không phù hợp nhà ở hiện đại |
| Rollershutter Door, Rollershutter Window 01–03 | Cửa cuốn công nghiệp, không phải cửa sổ nhà ở |
| Gate Latch 01 | Chốt cổng, không phải cửa |

Không có cửa hoặc cửa sổ nhà ở nào trong danh mục Poly Haven. Tìm kiếm web cho cửa và cửa sổ CC0 chỉ ra các tài sản CGTrader và TurboSquid có giấy phép trả phí hoặc tùy chỉnh, hoặc không ghi giấy phép. Các nguồn này không được dùng vì không kiểm được giấy phép CC0 cho từng tài sản.

### Tài sản tự tạo (Blender)

| Tệp trong repo | Tài sản | Nguồn | Giấy phép | Ghi chú |
|---|---|---|---|---|
| `models/experiments/door_living_room.glb` (16 KB) | Cửa phòng khách: cánh, khung, tay nắm | Tác phẩm gốc của dự án, dựng bằng Blender 5.3.0 từ `web/blender/build_living_room_door.py` | Thuộc dự án, không có bên thứ ba | Thí nghiệm, không tải mặc định (cờ `VITE_EXPERIMENT_BLENDER_DOOR`). Không có texture. Tệp nguồn: `web/blender/source/door_living_room.blend` |

Blender là phần mềm GPL. Mô hình xuất ra không mang giấy phép GPL của Blender, vì không chứa mã hay tài sản của Blender. Chi tiết quy trình nằm trong `BLENDER_ASSET_WORKFLOW.md`.

### Vật liệu bổ sung cho nhà Living (V6.1 phase 3B, cập nhật phase 3C)

Nguồn: [Poly Haven](https://polyhaven.com), giấy phép CC0 (xác nhận ngày 2026-12-11 tại `polyhaven.com/license`). Tệp thông tin tài sản (`api.polyhaven.com/info/rough_linen`) ghi tác giả là colormass (chụp ảnh) và Rico Cilliers (xử lý).

| Tệp trong repo | Nguồn gốc | Slug | Dùng cho | Kích thước gốc | Kích thước đã tối ưu |
|---|---|---|---|---|---|
| `textures/living/rough-linen/color-neutral.webp` | `color.jpg` của Rough Linen | `rough_linen` | Sofa, đệm, thảm, rèm (màu, đã khử màu xanh) | 835.801 B | 248.842 B |
| `textures/living/rough-linen/normal.webp` | `normalgl.jpg` của Rough Linen | `rough_linen` | Sofa, đệm, thảm, rèm (pháp tuyến OpenGL) | 916.843 B | 364.500 B |
| `textures/living/rough-linen/roughness.webp` | `roughness.jpg` của Rough Linen | `rough_linen` | Sofa, đệm, thảm, rèm (độ nhám) | 1.083.725 B | 403.248 B |

Phiên bản gốc: 1K JPG, tải từ `dl.polyhaven.org` ngày 2026-12-11. Ba tệp `.jpg` gốc đã được gỡ khỏi repo sau khi có bản WebP; cả bộ gốc nặng 2.836.369 B, bộ WebP nặng 1.016.590 B (giảm khoảng 64%). Màu xanh dương của tệp gốc được xử lý **một lần, ngoại tuyến** bằng bộ lọc canvas `grayscale(1) brightness(1.18) contrast(0.92)` rồi mã hóa WebP (màu, chất lượng 0,9 cho pháp tuyến, 0,8 cho độ nhám). Mã trình duyệt không còn khử màu khi chạy.

Sàn gỗ phòng khách: `textures/living/oak-pale/color.webp` (43.026 B) là bản ngoại tuyến của `textures/wood-floor-001/color.jpg` (ambientCG WoodFloor001, CC0, 90.747 B) với bộ lọc `grayscale(1) brightness(1.4) contrast(0.85)` để có sàn gỗ xám tro nhạt. Hai tệp pháp tuyến và độ nhám của WoodFloor001 được dùng nguyên bản.

Các tệp `.webp` được tạo bằng một bước canvas tạm trong môi trường kiểm thử, không nằm trong repo. Mục đích: ghi lại đúng bộ lọc để có thể tái tạo. Nếu cần tái tạo, dùng cùng bộ lọc và cùng chất lượng nén ở trên.

Đã loại bỏ: `wood_planks_grey` của Poly Haven, vì ván tối và có vết đinh, không khớp tham chiếu. Tệp đã được xóa khỏi repo.

### Cập nhật phase 3D (xác minh) và 3E

- Không có tài sản bên thứ ba mới trong phase 3E. Nội thất các phòng khác là hình học tự tạo viết trong mã TypeScript (`livingInterior.ts`, `livingFurniture.ts`, `livingPrimitives.ts`); không có tệp nguồn bên ngoài nào được thêm vào.
- `sofa-l-silver.glb` được dựng lại sau khi dịch 0,9 m về phía đông. Giấy phép không đổi: tài sản tự tạo của dự án. Băm SHA-256 hai lần dựng trùng khớp: `7cbf4fcb16e286b587a7bfb978947ad7bd810605a71b82284704b36600929367`.
- `plant-indoor.glb` không đổi nội dung; băm SHA-256: `82233c41afeb5f70f039b96b33d67c26a496fb7946156f76c179804a02bbc7be`.
- Texture `rough-linen` và `oak-pale` giữ nguyên nguồn và giấy phép đã ghi ở trên.

### Tài sản tự tạo cho nhà Living (V6.1 phase 3D)

Nguồn: tự tạo bằng script `web/blender/build_living_assets.py` chạy Blender 5.3.1 ở chế độ nền. Không dùng mô hình, texture hay mã của bên thứ ba. Giấy phép: thuộc dự án, không có điều kiện bổ sung. Blender là công cụ (GPL), tệp xuất không chứa mã hay tài sản GPL của Blender.

| Tệp trong repo | Nội dung | Tam giác | Kích thước | Nguồn gốc |
|---|---|---|---|---|
| `models/living/sofa-l-silver.glb` | Sofa chữ L bạc, đệm có đường viền, chân kim loại | 19.320 | 364.084 B (gốc 555.444 B) | `build_living_assets.py`, nguồn `living_sofa_l.blend`; nén meshopt không mất dữ liệu, xem mục Nén meshopt Living |
| `models/living/plant-indoor.glb` | Cây trong chậu thuôn, thân cong, cành và lá hẹp | 1.234 | 44.884 B (gốc 57.856 B) | `build_living_assets.py`, nguồn `living_plant_indoor.blend`; nén meshopt không mất dữ liệu, xem mục Nén meshopt Living |

Tệp xuất được dựng lại xác định: hai lần chạy cho cùng băm SHA-256 (mục "Kiểm tra tái tạo xác định (phase 3E)" trong `BLENDER_ASSET_WORKFLOW.md`). Kích thước byte không được dùng làm bằng chứng. Các tệp `.blend` nguồn nằm trong `web/blender/source/`. Vật liệu trong GLB dùng tên `Upholstery`, `Cushion`, `Piping`, `Metal`, `Stem`, `Leaf`, `Pot`, `Soil`; renderer đọc các tên này.

Sofa của Poly Haven (`sofa_02`, `Sofa_01`, `sofa_03`, `ArmChair_01`, `chinese_sofa`, `painted_wooden_sofa`) đã được xem xét nhưng **không dùng**: đều là kiểu cổ điển, khắc hoa hoặc da, không khớp tham chiếu phòng khách.

## Cách xử lý tệp

**Vật liệu PBR**
1. Lấy gói 1K-JPG, chỉ giữ ba bản: màu (`Color`), pháp tuyến OpenGL (`NormalGL`), độ nhám (`Roughness`). Bỏ bản chuyển vị (`Displacement`) và bản DirectX vì không dùng.
2. Nén JPEG chất lượng 82, progressive. Kết quả: sàn gỗ khoảng 0,24 MB, thạch cao khoảng 0,42 MB (trước nén khoảng 5,8 MB cho cả hai).
3. Thạch cao: bản màu được chỉnh độ sáng và sắc độ, đưa trung bình từ xám (215, 211, 208) về (240, 236, 229), để nhân với màu kem ấm `#f3eee6` không ra màu xám. Cấu trúc và chi tiết của texture giữ nguyên. Đây là chỉnh sửa ảnh, không phải thay đổi tài sản.

**Mô hình**
1. Tải tệp 1k từ API công khai của Poly Haven.
2. Đặt vào `web/public/models/apartment/`. Sofa, bàn trà và bàn phụ giữ nguyên tệp GLB gốc.
3. Sofa được gán màu xanh xám phẳng (`#8a9a8c`) và bỏ texture gốc, vì texture gốc quá tối. Đây là chỉnh sửa hiển thị trong mã.

**Nén meshopt không mất dữ liệu (tài sản Living, Phase 6F)**

Mục tiêu: giảm dung lượng tải của hai tài sản Living mà không đổi hình học hay vật liệu. Công cụ: `@gltf-transform/core` và `@gltf-transform/functions` phiên bản 4.5.1 (npm, MIT), cùng `meshoptimizer` và `@gltf-transform/extensions`, cài trong thư mục tạm bên ngoài repo. Không thêm vào `package.json`.

Quy trình đã chạy (SDK, không dùng lệnh `meshopt` của CLI):
1. Sắp xếp lại đỉnh và chỉ số (`reorder`) để tăng hiệu quả nén. Không đổi giá trị đỉnh.
2. Bật `EXT_meshopt_compression` ở chế độ bắt buộc, không chọn phương pháp lượng tử hóa và không đặt tham số mã hóa.

Không dùng cách khác vì làm mất dữ liệu: lệnh `meshopt` của CLI lượng tử hóa vị trí và pháp tuyến, sắp xếp lại chỉ số và đổi dịch chuyển nút. Phương pháp `FILTER` của SDK lượng tử hóa pháp tuyến xuống 8 bit.

Kiểm chứng (so sánh số, không so sánh bằng mắt): số tam giác bằng nhau (19.320 và 1.234); số nút, vật liệu, tên mesh và chuyển đổi nút bằng nhau; POSITION, NORMAL và TEXCOORD_0 trùng khớp từng đỉnh; phần mở rộng sử dụng duy nhất là `EXT_meshopt_compression`. Ảnh chụp cùng góc camera trước và sau không khác nhau ngoài vùng trạng thái phía trên. Chi tiết: `docs/06_ai_engineering/PHASE_6F_ACCEPTANCE_ASSESSMENT.md`.

Giới hạn: trình duyệt cần bộ giải mã meshopt (đã có trong `livingAssetLoader.ts`). Tệp gốc được giữ ngoài repo để so sánh lại khi cần.

**Tối ưu cây (Potted Plant 02)**

Công cụ: `@gltf-transform/cli` **4.5.1** (npm, mã nguồn mở, MIT), cài cục bộ trong thư mục tạm, không cài toàn cục và không thêm vào `package.json` của dự án. Tệp gốc (glTF 2.0 từ Blender, 1k) được giữ ngoài repo để so sánh.

Các bước đã chạy, theo thứ tự:
1. `simplify --ratio 0.25 --error 0.02`: giảm số đỉnh còn 25%. Lưới gốc có khoảng 209 nghìn đỉnh khi render; cây cao khoảng 0,8 m nên mất chi tiết ít nhìn thấy.
2. `optimize --compress quantize --texture-compress webp`: lượng tử hóa đỉnh (`KHR_mesh_quantization`) và đổi texture sang WebP. Không dùng nén meshopt hay Draco vì cần bộ giải mã phía trình duyệt.
3. `resize --width 512 --height 512`: giảm texture từ 1k xuống 512 px.

Kết quả đo (kích thước tệp trên đĩa, chưa nén gzip):

| Thành phần | Trước | Sau |
|---|---|---|
| Hình học | `potted_plant_02.bin` 1.852 KB | gộp trong GLB |
| Mô tả | `potted_plant_02_1k.gltf` 7 KB | gộp trong GLB |
| Texture | 6 tệp JPG, 776 KB | gộp trong GLB, WebP 512 px |
| **Tổng** | **2.635 KB (6 tệp + 1 bin + 1 gltf)** | **498 KB (1 tệp GLB)** |

Các cấp trung gian để đối chiếu: sau bước 1 và 2 (texture 1k WebP): 760 KB; sau bước 1 (chỉ đơn giản hóa, chưa nén): 1.336 KB.

Giới hạn: giảm đỉnh và texture 512 px làm lá cây ít chi tiết hơn khi phóng to. Phép so sánh cận cảnh chưa được chụp để đánh giá riêng; trong ảnh toàn cảnh, cây vẫn nhận ra được. Nếu chủ sản phẩm cần chi tiết cao hơn, có thể dùng bản 1k đã nén (760 KB) thay cho bản 512 px.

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
- Cây đã tối ưu còn 498 KB (từ 2.635 KB). Chưa chụp cận cảnh để đánh giá chi tiết lá sau khi giảm.
- Tài sản chưa được kiểm trên thiết bị di động thật; chỉ kiểm bằng Chrome headless.
- Chất lượng thẩm mỹ cần chủ sản phẩm duyệt. Kiểm chức năng không thay thế việc duyệt này.

## Việc cần làm tiếp

1. Mở lại trang từng tài sản trên Poly Haven và ambientCG, ghi ngày kiểm giấy phép.
2. Tối ưu `potted_plant_02.bin` (giảm số đỉnh hoặc nén hình học) bằng công cụ được phép cài đặt; đo lại kích thước tải.
3. Chủ sản phẩm xem ảnh chụp trong `docs/08_quality_assurance/assets/ui-v4/` và quyết định có giữ hay thay tài sản.
