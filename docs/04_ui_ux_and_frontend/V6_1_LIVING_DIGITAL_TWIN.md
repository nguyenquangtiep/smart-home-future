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

## 7. Cập nhật lần 2: mô hình nhà chung và nhà Living

> **Tóm tắt.** Đã có một mô hình kiến trúc chung (`web/src/twin/houseModel.ts`) mô tả nhà bằng dữ liệu: tầng, phòng,
> cầu thang, và bộ kiểm tra tính hợp lệ. Đã định nghĩa **Nhà Living** hai tầng với 13 không gian chức năng (11 trong nhà,
> 2 ngoài trời). Mô hình này **chưa được nối vào cảnh 3D hay sơ đồ 2D**, nên giao diện hiện tại chưa thay đổi.

### 7.1 Vị trí trong hệ thống

```mermaid
flowchart LR
  H[houseModel.ts<br/>LIVING_HOME + validateHouse] -->|chưa nối| S3[HouseScene 3D]
  H -->|chưa nối| S2[FloorPlan2D]
  D[demo_home.py<br/>nhà một tầng hiện tại] --> S3
  D --> S2
  E[environment.ts<br/>đồng hồ mô phỏng] --> S3
```

Nhà cũ (`demo_home.py`) vẫn là nguồn duy nhất cho thiết bị và trạng thái. Mô hình mới chỉ mô tả hình học.

### 7.2 Kiểm tra hợp lệ

| Quy tắc | Mã lỗi |
|---|---|
| Mã định danh không trùng (tầng, phòng, cầu thang) | `duplicate_id` |
| Kích thước phòng dương và hữu hạn | `invalid_footprint` |
| Phòng và cầu thang tham chiếu tầng có tồn tại | `unknown_floor` |
| Hai phòng trong nhà trên cùng tầng không chồng lấn; không gian ngoài trời được phép chạm | `room_overlap` |
| Cầu thang nối hai tầng liền kề | `floor_mismatch` |

Kiểm thử: 9 kiểm thử trong `houseModel.test.ts` (kèm 1 kiểm thử của nhà Living đạt hợp lệ, có đủ không gian bắt buộc,
có cầu thang). Kết quả: đạt.

### 7.3 Bố cục nhà Living

| Tầng | Không gian (kích thước m, x×z) |
|---|---|
| Tầng trệt | Sảnh vào 3×3, Phòng khách 5×5, Bếp 4×4, Phòng ăn 3×4, Phòng khách ngủ 4×4, WC 2×3, Sân vườn 12×3 (ngoài trời) |
| Tầng lầu | Phòng ngủ chính 6×5, Phòng ngủ 2 4×5, WC 3×3, Hành lang 5×3, Phòng làm việc 4×4, Ban công 8×2 (ngoài trời) |

Cầu thang 3×3 m, đặt ở (5, 5) trên tầng trệt, nối hai tầng.

### 7.4 Trạng thái các checkpoint (cập nhật)

| Hạng mục | Trạng thái | Bằng chứng |
|---|---|---|
| Mô hình kiến trúc chung và kiểm tra hợp lệ | **Đã triển khai và kiểm thử đơn vị** | `houseModel.ts`, `houseModel.test.ts` |
| Nhà Living hai tầng (13 không gian) | **Đã định nghĩa, chưa hiển thị** | Kiểm thử hợp lệ đạt |
| Nối nhà Living vào 3D và 2D | **Chưa triển khai** | — |
| Thiết bị mô phỏng 30–40 thiết bị | **Chưa triển khai**: cần thêm vào backend (`demo_home.py` hoặc cấu hình nhà riêng) và chọn nhà qua cơ chế tường minh | — |
| Bộ chọn giờ và điều khiển môi trường trên giao diện | **Chưa triển khai** | — |
| Rèm ảnh hưởng ánh sáng theo phòng | **Chưa triển khai** | — |
| Ảnh chụp thực tế, đo hiệu năng, kiểm thử chat trên điện thoại | **Chưa thực hiện** | — |

### 7.5 Việc tiếp theo

1. Thêm cơ chế chọn cấu hình nhà (`LIVING_HOME` hoặc nhà cũ) qua tham số rõ ràng, mặc định vẫn là nhà cũ.
2. Thêm thiết bị mô phỏng cho nhà Living vào backend, dùng cấu hình nhà riêng, kèm kiểm thử xác nhận thiết bị nhà này
   không điều khiển được thiết bị nhà khác.
3. Dựng phòng và cầu thang từ `LIVING_HOME` trong `Apartment.tsx`, rồi chụp ảnh thật để đánh giá.

## 8. Giai đoạn 2: hiển thị nhà Living trong 3D và 2D

> **Tóm tắt.** Nhà Living hai tầng đã hiển thị được trong ứng dụng: người dùng chọn "Nhà Living (xem trước)" ở
> trang Mô hình, rồi xem tầng trệt, tầng lầu, toàn nhà trong cả 3D lẫn sơ đồ 2D. Cả hai chế độ đọc cùng một
> nguồn hình học (`livingGeometry.ts`). Nhà Living là **bản xem trước kiến trúc**: không có thiết bị, không có
> trạng thái, không có điều khiển. Nhà mẫu hiện tại vẫn là mặc định và không thay đổi.

### 8.1 Kiến trúc

```mermaid
flowchart LR
  M[houseModel.ts<br/>LIVING_HOME] --> G[livingGeometry.ts<br/>tường, cửa, kính, nền, bậc thang]
  G --> R3[LivingHouse3D.tsx<br/>R3F]
  G --> R2[LivingPlan2D.tsx<br/>SVG]
  P[housePreview.ts<br/>chọn nhà, tầng] --> R3
  P --> R2
  P --> PAGE[ModelPage.tsx]
  L[Nhà mẫu hiện tại<br/>HouseScene + FloorPlan2D] -. không đổi .- PAGE
```

| Thành phần | Vai trò | Thiết bị |
|---|---|---|
| `houseModel.ts` | Dữ liệu nhà: tầng, phòng (kèm loại sàn), cầu thang, lối vào | Không |
| `livingGeometry.ts` | Tường có lỗ cửa và cửa sổ, nền tầng trừ lỗ cầu thang, bậc thang | Không |
| `LivingHouse3D.tsx` | Dựng 3D từ hình học dùng chung; chọn phòng bằng cách bấm nền | Không |
| `LivingPlan2D.tsx` | Sơ đồ 2D từ cùng hình học; danh sách phòng để chọn bằng bàn phím | Không |
| `housePreview.ts` | Lựa chọn nhà và tầng, kiểm tra giá trị lưu; nhãn phòng có thuộc tầng đang xem không | Không |
| `ModelPage.tsx` | Thanh chọn nhà, chọn tầng, và nối các thành phần trên | Giữ nguyên cho nhà mẫu |

### 8.2 Chọn nhà và tầng

- **Mặc định** là Nhà mẫu hiện tại. Lựa chọn Nhà Living được lưu trong trình duyệt (khóa `smarthome.twin.house`).
  Giá trị lưu không hợp lệ được đưa về Nhà mẫu.
- **Đổi nhà** đặt lại tầng về "Toàn nhà", bỏ chọn phòng và ngăn kéo thiết bị. Không có lựa chọn nào của nhà này
  rò sang nhà kia.
- **Tầng** có ba chế độ: Toàn nhà (tầng lầu cắt thấp để thấy tầng trệt), Tầng trệt, Tầng lầu.
- **Chọn phòng** trên 2D hoặc 3D đồng bộ với nhau. Chọn phòng ở tầng đang ẩn sẽ tự chuyển sang tầng đó.
- Chuyển giữa 2D và 3D giữ nguyên nhà, tầng và phòng đã chọn.

### 8.3 Ranh giới với thiết bị

Nhà Living không gọi API thiết bị, không nhận danh sách thiết bị và không mở ngăn kéo thiết bị. Kiểm thử
`housePreview.test.ts` đọc mã nguồn của hai thành phần Living và xác nhận chúng không import kiểu thiết bị hay
client API. Nhà mẫu hiện tại vẫn là nơi duy nhất có thiết bị và lệnh điều khiển.

### 8.4 Bằng chứng trên trình duyệt thật

Chụp bằng Chrome thật (Playwright) trên máy phát triển, API chạy bộ nhớ tạm với identity phát triển, Vite ở cổng
5173. Không có lỗi console hay lỗi trang nào trong lần chụp cuối.

| Ảnh | Nội dung | Kiểm tra |
|---|---|---|
| [01](assets/v6-1-living/01-nha-mau-3d.png) | Nhà mẫu hiện tại, 3D, còn đủ thiết bị | Nhà mẫu không hỏng |
| [02](assets/v6-1-living/02-living-3d-toan-nha.png) | Nhà Living toàn nhà, 3D | Hai tầng, cầu thang, ban công, sân |
| [03](assets/v6-1-living/03-living-3d-tang-tret.png) | Tầng trệt, 3D | Tầng lầu bị ẩn; bậc thang nối đúng |
| [04](assets/v6-1-living/04-living-3d-tang-lau.png) | Tầng lầu, 3D | Lỗ cầu thang trên sàn; cửa và cửa sổ |
| [05](assets/v6-1-living/05-living-2d-tang-tret.png) | Sơ đồ 2D tầng trệt | Tên phòng, cửa, cửa sổ, bậc thang |
| [06](assets/v6-1-living/06-living-2d-tang-lau.png) | Sơ đồ 2D tầng lầu | Phòng ngủ chính, phòng ngủ 2, hành lang |
| [08](assets/v6-1-living/08-quay-lai-nha-mau.png) | Quay lại Nhà mẫu hiện tại | Nhà mẫu hoạt động lại |
| [09](assets/v6-1-living/09-mobile-living-3d.png) | Điện thoại 390 px, Nhà Living 3D | Thanh chọn xuống dòng gọn; nhà vẫn thấy |

**Đã thấy trên ảnh:** hai tầng đúng vị trí, cầu thang nối đúng, tường cắt thấp ở tầng lầu trong toàn nhà, cửa và cửa
sổ hiện rõ, nhãn phòng không chồng lên nhau.

**Chưa đạt trên ảnh:** phòng nhỏ (WC, Phòng khách ngủ, Phòng làm việc) không hiện tên trên sơ đồ 2D vì quy tắc tránh
chồng nhãn; tên của các phòng này vẫn có trong danh sách phòng bên dưới sơ đồ.

### 8.5 Kiểm thử và build

| Lệnh | Kết quả |
|---|---|
| `npx tsc --noEmit` | Đạt, không lỗi |
| `npx vitest run` (toàn bộ web) | 234/234 đạt (27 tệp) |
| `npm run build` | Đạt. `ModelPage` khoảng 1.065 kB (gzip 287 kB). Cảnh báo kích thước khối đã có từ trước. |
| `pytest tests/unit/test_docs.py` | 243 đạt |
| Trình duyệt thật | Không có lỗi console hay lỗi trang trong các lần chụp |

Kiểm thử mới trong giai đoạn này: `livingGeometry.test.ts` (tường, cửa, cửa sổ, lối vào, nền có lỗ cầu thang, bậc
thang), `housePreview.test.ts` (chọn nhà và tầng, giá trị không hợp lệ, cô lập thiết bị), và các kiểm thử của
`houseModel.test.ts` được cập nhật thêm trường loại sàn.

### 8.6 Giới hạn

| Hạng mục | Trạng thái |
|---|---|
| Thiết bị mô phỏng cho nhà Living | **Chưa có.** Cần thêm vào backend ở giai đoạn sau. Trước đó, nhà Living không điều khiển được gì. |
| Điều khiển ánh sáng, rèm, TV theo trạng thái | **Chưa có** trong nhà Living. |
| Đồ đạc chi tiết, vật liệu thật | **Chưa có.** Chỉ có màu sàn theo loại (gỗ, gạch, đá) và tường trắng. |
| Cầu thang | Bậc dốc (16 bậc trên 3,2 m, mỗi bậc cao 0,2 m). Chưa có tay vịn. |
| Cửa | Cửa mở đóng (cửa đóng trong lỗ). Chưa có cửa mở. Cửa sổ là kính trong lỗ tường, không có khung. |
| Bóng đổ | Dùng chung ánh sáng với cảnh nhà mẫu; chưa tối ưu. |
| Điện thoại thật | **Chưa kiểm.** Chỉ có ảnh trình giả lập 390 px; chưa kiểm bàn phím ảo và xoay màn hình. |
| Hiệu năng | **Chưa đo** FPS, thời gian tải cảnh. Kích thước khối `ModelPage` ở trên là số đo build, không phải số đo trình duyệt. |
| Chế độ toàn màn hình, nút Từ trên trong nhà Living | Dùng cùng điều khiển camera của nhà mẫu. Chưa kiểm riêng trên điện thoại. |

### 8.7 Chạy và xem cục bộ

```bash
# 1. Backend (bộ nhớ tạm, chỉ để phát triển)
SMARTHOME_ENVIRONMENT=local SMARTHOME_DEV_IDENTITY_ENABLED=true \
SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173 PYTHONPATH=src \
python -m smarthome.api.server --port 8000

# 2. Giao diện
cd web && npx vite --port 5173
```

Mở `http://localhost:5173`, đăng nhập, chọn **Mô hình 3D**, rồi bấm **Nhà Living (xem trước)**. Nhà mẫu hiện tại
trở lại bằng nút **Nhà mẫu hiện tại**.

### 8.8 Trạng thái yêu cầu giai đoạn 2

| Tiêu chí | Trạng thái |
|---|---|
| Chọn được Nhà Living trong ứng dụng | **Đạt** (đã chụp) |
| Nhà hai tầng hiển thị đủ trong 3D | **Đạt, mức kiến trúc** (đã chụp tầng trệt, tầng lầu, toàn nhà) |
| Hai sơ đồ 2D | **Đạt** (đã chụp tầng trệt và tầng lầu) |
| Chọn tầng và chọn phòng | **Đạt** (kiểm thử đơn vị và thao tác trên trình duyệt) |
| 2D và 3D dùng chung hình học | **Đạt** (cùng `livingGeometry.ts`) |
| Nhà mẫu không đổi | **Đạt** (ảnh 01, 08; toàn bộ kiểm thử cũ đạt) |
| Thiết bị nhà Living không điều khiển được gì | **Đạt** (không có thiết bị; kiểm thử cô lập) |
| Kiểm thử điện thoại thật, hiệu năng | **Chưa thực hiện** |

## 9. Tiêu chuẩn thiết kế nội thất: phong cách tối giản đương đại, đơn sắc

> **Tóm tắt.** Toàn bộ nhà Living dùng một bảng màu trung tính đơn sắc, lấy từ tiêu chuẩn thiết kế V6.1. Mọi màu nằm
> trong một mô-đun duy nhất (`web/src/twin/livingPalette.ts`), có kiểm thử chặn các màu ấm hoặc bão hòa. Đây là bước
> đầu: đồ nội thất chi tiết (sofa, bàn, TV, rèm) **chưa được dựng**. Hai ảnh tham chiếu phòng khách được nêu trong
> yêu cầu **không có trong phiên làm việc này**, nên chưa so sánh được hình dựng với ảnh tham chiếu.

### 9.1 Bảng màu chuẩn

| Tên | Mã màu | Dùng cho |
|---|---|---|
| Trần và bề mặt trắng chính | `#EBEBEA` | Tường, trần, gạch |
| Xám nhạt tường và tủ | `#D7DBDC` | Màu nền sân và phần tường phụ |
| Xám đá nhạt | `#C5C3C0` | Sàn đá (sân vườn, ban công) |
| Xám bạc vải và rèm | `#B1B4B4` | Bậc thang, vật liệu vải |
| Xám vừa (bọc nệm) | `#959797` | Lan can, phòng được chọn |
| Xám đậm và chi tiết | `#525351` | Cánh cửa, lớp phủ phòng được chọn |
| Đen than kim loại | `#202020` | Viền khung 2D, chữ nhãn |

Các mã này là giá trị tham chiếu, không phải giá trị pixel cuối cùng. Kiểm thử `livingPalette.test.ts` xác nhận:
mọi màu là mã hex hợp lệ, chênh lệch giữa các kênh không quá 24 (không có màu ấm hay bão hòa), và mọi màu sàn đều sáng.

### 9.2 Áp dụng trong giai đoạn này

- Sàn gỗ, gạch và đá đều chuyển sang tông trung tính (xem bảng 9.1). Sàn gỗ không còn màu nâu cam.
- Tường trắng ngà đổi thành `#EBEBEA`; ánh sáng môi trường của cảnh dùng xám nhạt thay vì xanh nhạt.
- Phòng được chọn không dùng màu cam nữa mà nâng lên thành xám vừa; viền 2D là đen than.
- Lan can dùng xám vừa, không dùng đen than (đen than làm các khối nặng và chói).
- Kính có tông lạnh rất nhẹ; cửa là xám đậm.

### 9.3 Ảnh chụp sau khi áp dụng bảng màu

| Ảnh | Nội dung |
|---|---|
| [10](assets/v6-1-living/10-palette-02-living-3d-toan-nha.png) | Nhà Living toàn nhà, 3D |
| [11](assets/v6-1-living/11-palette-03-living-3d-tang-tret.png) | Tầng trệt, 3D |
| [12](assets/v6-1-living/12-palette-04-living-3d-tang-lau.png) | Tầng lầu, 3D |
| [13](assets/v6-1-living/13-palette-05-living-2d-tang-tret.png) | Sơ đồ 2D tầng trệt |

Ảnh 02–06 (chụp trước khi áp dụng bảng màu) vẫn được giữ làm mốc so sánh.

**Đã thấy:** toàn nhà đơn sắc, không còn màu cam hay vàng; cầu thang, sàn và tường đọc được.
**Chưa đạt:** cửa vẫn gần đen; bóng đổ mềm, chưa có phản xạ môi trường.

### 9.4 Chưa làm và cần làm tiếp

| Hạng mục theo tiêu chuẩn | Trạng thái | Bước tiếp theo |
|---|---|---|
| Sofa chữ L, bàn cà phê, thảm, kệ TV, tranh, cây xanh | **Chưa dựng** | Dựng hình học chi tiết hoặc nạp GLB có giấy phép CC0 (xem `ASSET_LICENSES.md`); không dùng hộp chữ nhật thô |
| Rèm sàn đến trần, cửa kính toàn phần, rãnh trần đen | **Chưa dựng** | Thêm vào mô-đun hình học; rèm gắn với trạng thái thiết bị khi có thiết bị |
| Vật liệu PBR (roughness, normal, texture vải và đá) | **Chưa làm** | Chưa có texture hợp lệ trong repo cho nhà Living; cần chọn nguồn có giấy phép |
| Chế độ nhìn ngang mắt trong phòng | **Chưa làm** | Thêm camera "trong phòng" vào hệ camera hiện có |
| So sánh với hai ảnh tham chiếu | **Chưa thực hiện** | Cần ảnh tham chiếu được cung cấp lại trong phiên làm việc |

### 9.5 Ranh giới

Bảng màu không thay đổi hành vi thiết bị, quyền điều khiển hay dữ liệu. Nhà Living vẫn chỉ là bản xem trước kiến
trúc. Không có màu nào được gắn với trạng thái thiết bị: trạng thái chỉ được thể hiện khi thiết bị được tích hợp,
và khi đó phải tuân theo nguyên tắc "trạng thái xác nhận, không phải trạng thái yêu cầu".

## 10. Giai đoạn 3: phong cách tối giản mềm và phòng khách

> **Tóm tắt.** Ảnh tham chiếu phòng khách (bên dưới) là **chuẩn thiết kế nội thất cuối cùng** của V6.1, thay cho
> hai ảnh trước. Giai đoạn này đã đưa bảng màu về tông xám bạc mềm, dựng nội thất phòng khách bằng hình học
> procedural (sofa chữ L có đệm bo tròn, bàn oval khung kim loại, thảm, đèn sàn, cây, rèm, tranh, TV), thêm
> mặt kính toàn phần cho phòng khách, và thêm góc nhìn ngang mắt. Kết quả **chưa đạt mức tham chiếu**: thiếu texture
> vải và gỗ, ánh sáng còn phẳng, cây nằm ngoài khung hình. Các điểm này được ghi ở mục 10.5.

### 10.1 Ảnh tham chiếu được duyệt

Nguồn: `smart-home-picture/` trong thư mục dự án. Bản sao trong repo:
[reference-phong-khach-phase-3.jpg](assets/v6-1-living/reference-phong-khach-phase-3.jpg).

Ảnh có sofa chữ L xám bạc với gối tựa tách rời, bàn oval khung kim loại mỏng, thảm xám sáng, sàn gỗ xám tro nhạt,
tường xám lạnh nhạt, trần trắng, tranh tối giản treo trên sofa, đèn sàn kim loại mảnh, cây cao, cửa kính lớn, rèm
xám bạc sàn đến trần. Các đồ vật xa hơn (kệ, gương tròn) không thuộc phạm vi giai đoạn này.

### 10.2 Bảng màu phase 3

| Tên | Mã màu | Dùng cho |
|---|---|---|
| Trần trắng ngọc | `#ECEDEB` | Trần, bề mặt sáng |
| Tường xám lạnh nhạt | `#C3C7C7` | Tường, khung cửa |
| Vải xám sương | `#C9CBCA` | Thảm, đệm, bàn |
| Nỉ xám bạc | `#A9AEB0` | Sofa, đèn sàn |
| Rèm xám khói | `#989D9F` | Rèm, chi tiết trung tính |
| Gỗ sàn xám tro nhạt | `#D6D4CF` | Sàn gỗ |
| Kim loại than chì | `#343638` | Chân, khung, khung tranh, TV |
| Xanh ô liu nhạt | `#717C64` | Chỉ cho cây (không dùng cho kiến trúc) |

Kiểm thử `livingPalette.test.ts` xác nhận: mọi màu đơn sắc có chênh lệch kênh không quá 24; màu cây tách riêng và
không lẫn vào nhóm đơn sắc; sàn đều sáng.

### 10.3 Đã làm

| Hạng mục | Cách làm | Kiểm chứng |
|---|---|---|
| Kính toàn phần | Phòng khách có `glazedSides: ["north"]` trong mô hình; hình học tạo mặt kính cao đến trần, chừa 0,25 m ở hai đầu | Kiểm thử hình học (`livingGeometry.test.ts`) |
| Sofa chữ L | Nền, lưng, tay vịn, đệm ngồi và đệm tựa tách rời, chân kim loại mảnh; có chaise về phía nam | `livingFurniture.test.ts`: L-shape, nằm trong phòng |
| Bàn oval | Mặt bàn oval, bốn chân kim loại mảnh, không chạm sofa | Kiểm thử khoảng cách |
| Thảm, đèn sàn, cây | Thảm phẳng; đèn sàn trụ mảnh và chụp cầu; cây có chậu, thân, lá cầu | Kiểm thử vị trí và màu |
| Rèm | Hai tấm rèm sàn đến trần, mỗi tấm bốn nếp bo tròn; thanh treo đen | Kiểm thử 8 nếp, chiều cao |
| Tranh, TV | Tranh khung than chì trên tường tây; TV treo tường đông, tủ thấp bên dưới | Nằm ngoài khung góc nhìn tham chiếu |
| Góc nhìn ngang mắt | Nút "Phòng khách · ngang mắt"; vị trí camera (7,55; 1,25; 4,55), nhìn về sofa, FOV 60° | Ảnh chụp trình duyệt |
| Cửa | Lá cửa đổi sang xám sáng, không còn mảng tối lớn | Ảnh chụp trình duyệt |

Hình học đồ nội thất nằm trong `web/src/twin/livingFurniture.ts`, một danh sách dữ liệu dùng chung. Renderer
`LivingFurniture3D.tsx` chỉ vẽ lại danh sách này; không có hình học nội thất nào được viết tay trong renderer.

### 10.4 Ảnh chụp và so sánh

| Ảnh | Nội dung |
|---|---|
| [14](assets/v6-1-living/14-phase3-phong-khach-ngang-mat.png) | Phòng khách, góc nhìn ngang mắt (chụp từ trình duyệt thật) |
| [15](assets/v6-1-living/15-phase3-3d-toan-nha.png) | Nhà Living toàn nhà |
| [16](assets/v6-1-living/16-phase3-2d-tang-tret.png) | Sơ đồ 2D tầng trệt |

| Tiêu chí | Tham chiếu | Đạt được | Đánh giá |
|---|---|---|---|
| Bảng màu | Xám bạc, trắng, than chì | Đơn sắc, không có màu cam hay vàng | **Gần đạt** |
| Hình dạng sofa | L, đệm bo tròn, chân kim loại | L, đệm bo tròn, chân kim loại | **Một phần**: hình khối còn đơn giản, nếp vải không có |
| Tỷ lệ nội thất | Sofa thấp, bàn thấp | Sofa và bàn cùng tỷ lệ tương tự | **Gần đạt** |
| Vật liệu vải | Dệt, có độ hạt | Màu phẳng, chưa có texture | **Chưa đạt** |
| Gỗ sàn | Ván dài, có vân | Màu phẳng, không có vân ván | **Chưa đạt** |
| Kính và rèm | Kính sáng, rèm có nếp | Kính còn xám, rèm có nếp đơn giản | **Một phần** |
| Bố cục | Sofa trước tường, tranh trên sofa | Sofa hướng về TV, tranh trên tường xa hơn | **Một phần** |
| Ánh sáng và bóng | Ánh sáng ban ngày mềm, bóng tiếp xúc | Ánh sáng phẳng, có bóng đổ cơ bản | **Chưa đạt** |
| Cây | Cây cao trong khung | Cây không nằm trong khung góc nhìn | **Chưa đạt** |
| Tổng thể | Giống ảnh thật | Đúng hướng, chưa giống ảnh | **Chưa đạt mức tham chiếu** |

### 10.5 Giới hạn và bước tiếp theo

1. **Texture vải và gỗ**: cần ảnh texture có giấy phép (CC0) cho vải nỉ, vải rèm và ván sàn; hiện không có asset
   nào trong repo cho việc này. Nguồn đề xuất: các thư viện CC0 có ảnh vật liệu, ghi vào `ASSET_LICENSES.md`.
2. **Ánh sáng**: đưa ánh sáng ngày từ cửa kính toàn phần vào phòng, và thêm đèn LED ẩn trần; hiện mặt kính chưa cho
   ánh sáng xuyên vào phòng.
3. **Cây**: đặt cây cao vào khung góc nhìn ngang mắt, hoặc đổi góc nhìn sang lệch phải.
4. **Nếp rèm**: tăng số nếp và làm nếp cong theo hình sin thay vì các khối bo tròn đều nhau.
5. **Hình học sofa**: thay các khối bo tròn bằng mô hình có đường cong thực (GLB CC0 hoặc hình học dựng theo đường
   cong), đặc biệt ở đệm và tay vịn.
6. **Kiểm chứng**: so sánh lại cùng góc nhìn với ảnh tham chiếu sau mỗi bước; ghi kết quả vào mục này.

Các phòng khác (bếp, phòng ngủ, WC, cầu thang, ban công, sân vườn) **chưa** được áp dụng bộ nội thất phase 3. Theo
chỉ thị, phòng khách được hoàn thiện trước.

### 10.6 Ranh giới

Không có thay đổi nào về thiết bị, quyền điều khiển, chính sách, phê duyệt hay nhật ký. Nội thất và rèm là hình học
trang trí. Rèm và đèn chưa gắn với trạng thái thiết bị; khi tích hợp, trạng thái phải là trạng thái đã xác nhận.
