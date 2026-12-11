# Quy trình tạo tài sản kiến trúc bằng Blender

Ngày cập nhật: 2026-12-08. Phạm vi: thí nghiệm (proof of concept) cho phòng khách trong nhánh `ui/redesign-v4`. Trạng thái: **đã làm và đã kiểm tra trên trình duyệt cục bộ; chưa được chủ sản phẩm duyệt**.

## Tóm tắt điều hành

Blender là phần mềm dựng mô hình 3D mã nguồn mở. Quy trình này dùng Blender để tạo cửa phòng khách dưới dạng mã Python. Mã đó chạy được lại và xuất ra một tệp GLB (định dạng 3D chuẩn để web tải). Trình duyệt không cần Blender.

Nguyên tắc:

- **Tệp nguồn** (`.blend`) và **script** (`.py`) là nguồn chính thức. Tệp GLB là sản phẩm xuất ra và có thể tạo lại bất cứ lúc nào.
- **Blender không phải phụ thuộc runtime** của web và không có trong bản build production.
- **Chỉ tài sản được xuất** mới vào repo web, và mỗi tài sản được ghi trong `ASSET_LICENSES.md`.

## Công cụ

| Mục | Giá trị |
|---|---|
| Phần mềm | Blender 5.3.0 (bản chính thức từ `download.blender.org`, cài bằng winget) |
| Ngày kiểm tra | 2026-12-08 |
| Ngôn ngữ script | Python 3.11+ trong Blender (`bpy`) |
| Định dạng xuất | glTF 2.0 nhị phân (`.glb`), Y-up |

## Quy ước tọa độ và kích thước

| Quy ước | Giá trị | Lý do |
|---|---|---|
| Đơn vị | mét, tỉ lệ scene 1.0 | Khớp `layout.ts` (tường 0,14 m, cửa 0,9 m) |
| Trục trong Blender | X dọc tường, Y bề dày tường, Z chiều cao | Blender dùng Z-up |
| Chuyển đổi khi xuất | Blender (X, Y, Z) → glTF (X, Z, −Y) | Exporter tự chuyển sang Y-up |
| Gốc tọa độ | Đáy giữa lỗ cửa, trên mặt phẳng tâm tường | Web đặt gốc tại tâm lỗ cửa |
| Xoay khi đặt | Tường theo x: không xoay. Tường theo z: xoay −90° quanh Y | Trục X của tài sản luôn chạy dọc tường |

```mermaid
flowchart LR
  A[build_living_room_door.py] -->|bpy: dựng hình, gán vật liệu| B[Scene Blender]
  B -->|save_as_mainfile| C[web/blender/source/door_living_room.blend]
  B -->|export_scene.gltf GLB, Y-up| D[web/public/models/experiments/door_living_room.glb]
  D -->|useGLTF, clone, đổi màu| E[Apartment.tsx: LivingRoomDoor]
  E -->|lỗi tải hoặc đang tải| F[Door: hình học thủ tục]
```

## Cách chạy lại

Từ thư mục gốc repo:

```
"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --python web/blender/build_living_room_door.py
```

Kết quả mong đợi: dòng `exported ...door_living_room.glb`. Chạy hai lần liên tiếp cho cùng một tệp GLB (đã kiểm: không đổi nội dung).

## Quy ước đặt tên node và vật liệu

| Tên | Loại | Vai trò |
|---|---|---|
| `Leaf` | Vật liệu | Cánh cửa. Web đổi màu theo loại cửa |
| `Trim` | Vật liệu | Khung cửa (casing). Web dùng màu `#f1ece4` |
| `Hardware` | Vật liệu | Tay nắm và đế. Web dùng đồng ánh kim loại |
| `Casing_Head` | Node | Khung đỉnh. Web ẩn trên tường cắt, giống cửa thủ tục |
| `Casing_Left`, `Casing_Right` | Node | Khung hai bên |
| `Handle_Rosette`, `Handle_Lever` | Node | Đế tay nắm (đĩa tròn) và tay gạt |

Lý do web đổi màu: màu trong `.blend` chỉ là bản xem trước. Bảng màu của dự án nằm trong mã web, nên một tệp GLB dùng được cho cả cửa khóa và cửa thông thường.

## Kiểm tra sau khi xuất

| Kiểm tra | Cách làm | Kết quả |
|---|---|---|
| Kích thước | `gltf-transform inspect` | Bbox X −0,52…0,52 m, Y 0…2,17 m, Z ±0,07 m |
| Số đỉnh | `gltf-transform inspect` | 552 đỉnh khi render; 5 khối hộp và 1 đĩa tròn |
| Vật liệu | Đọc JSON trong GLB | `Leaf`, `Trim`, `Hardware` đều có mặt |
| Tái lập | Chạy script hai lần | Nội dung GLB không đổi |
| Trên web | Chụp trình duyệt | Xem `docs/08_quality_assurance/assets/ui-v4/poc/` |

## Phạm vi và giới hạn

- **Chỉ có một tài sản:** cửa phòng khách. Không có cửa sổ trong phòng khách. Cửa sổ duy nhất trong căn hộ nằm ở phòng ngủ, nên không thuộc phạm vi thí nghiệm này.
- **Không có texture:** cửa dùng màu phẳng. Gỗ vân thật cần UV và texture riêng, sẽ làm nếu được duyệt.
- **Chưa dùng mô hình đặc biệt:** cửa chỉ có khung và cánh phẳng, không có chi tiết panel hay gờ bo cạnh.
- **Chưa mở rộng sang phòng khác:** theo brief, không tự mở rộng quy trình cho các phòng còn lại.

## Đưa tệp mới vào repo

1. Chỉnh script trong `web/blender/`, chạy lại Blender để xuất GLB.
2. Lưu `.blend` vào `web/blender/source/`.
3. Cập nhật `ASSET_LICENSES.md`: tên tài sản, công cụ, phiên bản, kích thước.
4. Chạy `npx tsc --noEmit`, `npx vitest run`, `npx vite build`, và `python -m pytest tests/unit/test_docs.py`.
5. Chụp lại ảnh so sánh.

## Tài sản phòng khách: sofa và cây (V6.1 phase 3D)

Trạng thái: **đã dựng, xuất GLB, tích hợp vào renderer và kiểm tra bằng ảnh chụp trình duyệt**. Chưa được chủ sản phẩm duyệt. Mục này bổ sung cho phần cửa ở trên; quy trình chung không đổi.

### Chạy lại

Từ thư mục gốc repo:

```
"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" -b --factory-startup --python web/blender/build_living_assets.py
```

Script xuất hai tệp: `web/public/models/living/sofa-l-silver.glb` và `web/public/models/living/plant-indoor.glb`, cùng hai tệp nguồn `.blend` trong `web/blender/source/`.

### Kiểm tra tái tạo xác định (phase 3E)

Kích thước tệp không được dùng làm bằng chứng. Quy trình kiểm tra bằng băm SHA-256:

1. Băm hai tệp GLB hiện có, lưu kết quả.
2. Chạy lại lệnh Blender ở trên.
3. Băm lại và so sánh.

```
certutil -hashfile web/public/models/living/sofa-l-silver.glb SHA256
certutil -hashfile web/public/models/living/plant-indoor.glb SHA256
```

Kết quả đo ngày 11/12/2026: sofa `7cbf4fcb16e286b587a7bfb978947ad7bd810605a71b82284704b36600929367` và cây `82233c41afeb5f70f039b96b33d67c26a496fb7946156f76c179804a02bbc7be` trùng khớp giữa hai lần dựng. Chưa băm và so sánh hai tệp `.blend` nguồn; kết luận xác định chỉ áp dụng cho hai GLB.

### Quy ước tọa độ

| Quy ước | Giá trị |
|---|---|
| Vị trí trong nhà | Lấy từ `web/src/twin/livingFurniture.ts`. Sofa được dịch 0,9 m về phía đông trong `build_sofa()` (số toạ độ viết trực tiếp, có chú thích đồng bộ với `livingFurniture.ts`). GLB không cần biến đổi khi đặt |
| Ánh xạ | Mặt bằng (x, z) và chiều cao y → Blender (x, −z, y); bộ xuất glTF đổi lại thành (x, y, z) |
| Biến đổi | Được áp dụng vào đỉnh trước khi xuất, nên `accessor.min/max` là tọa độ thế giới |
| Đơn vị | Mét, tỉ lệ 1,0 |

### Công cụ và kiểm tra

- Blender 5.3.1 (Python 3.13), chạy ở chế độ nền, không cài thêm phần mềm.
- Bộ xuất glTF của Blender, GLB nhị phân, không nhúng texture (`export_image_format=NONE`). Texture vải lấy từ `textures/living/rough-linen/` của repo.
- Đường viền (piping) là đường cong đa giác 32 điểm có độ dày; nút đệm dùng bevel 3–6 đoạn và subdivision mức 1.
- Không dùng Draco hay meshopt: cần thêm bộ giải mã phía trình duyệt. Có thể bổ sung sau.
- Kiểm tra tự động: `web/src/twin/livingAssets.test.ts` đọc trực tiếp tệp GLB, kiểm tra tiêu đề nhị phân, số tam giác, bounds, tên vật liệu và độ khớp với vị trí nội thất thủ tục.

### Dự phòng

Nếu GLB không tải được (lỗi mạng, 404, lỗi giải mã), renderer hiển thị lại hình học thủ tục cùng vị trí. Chế độ `?assets=procedural` tắt GLB để đo và so sánh. Từ phase 3F, lỗi tải được xử lý trong `livingAssetLoader.ts`: cảnh báo `console.warn` nêu tài sản và lý do, và không còn lỗi trang chưa bắt (xem mục 15.4 của tài liệu V6.1).


### Kiểm tra tài sản bằng Blender (phase 3F)

Script `web/blender/verify_living_assets.py` chạy nền, nhập từng GLB và báo cáo số mesh, số tam giác, lớp UV, khoảng UV, kích thước hộp và vật liệu. Chạy từ thư mục gốc repo:

```
"C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup --python web/blender/verify_living_assets.py
```

Kết quả đã chạy trên Blender 5.3.1:

| Tài sản | Số mesh | Tam giác | Lớp UV | Tọa độ UV |
|---|---|---|---|---|
| `sofa-l-silver.glb` | 22 | 19.320 | 1 mỗi mesh | nằm trong 0 đến 1 |
| `plant-indoor.glb` | 11 | 1.234 | 1 mỗi mesh | nằm trong 0 đến 1 |

Script trả về `RESULT PASS` khi mọi mesh có tam giác và tổng số mesh lớn hơn 0.
