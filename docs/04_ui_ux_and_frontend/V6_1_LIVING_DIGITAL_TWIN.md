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

## 11. Giai đoạn 3B: tái hiện thực tế phòng khách

> **Tóm tắt.** Giai đoạn này đưa phòng khách gần hơn với ảnh tham chiếu đã duyệt (mục 10.1). Đã có hệ thống vật liệu
> PBR (vải dệt, ván gỗ, kim loại, kính), rèm có nếp gấp thật, cây có nhiều lá mỏng, đèn LED trần, tường xám lạnh,
> trần trắng, nền ngoài sau kính, và góc nhìn ngang mắt được đặt lại theo bố cục tham chiếu. **Kết quả vẫn chưa đạt
> mức ảnh tham chiếu.** Đây là cảnh thời gian thực trên WebGL, không phải ảnh chụp thật; ánh sáng là xấp xỉ, không phải
> mô phỏng truyền sáng vật lý.

### 11.1 Ảnh trước và sau

| Trước (phase 3) | Sau (phase 3B) | Ghi chú |
|---|---|---|
| [14](assets/v6-1-living/14-phase3-phong-khach-ngang-mat.png) | [phase3b-01](assets/v6-1-living/phase3b-01-living-room-daylight.png) | Cùng góc nhìn ngang mắt, chụp bằng Chrome thật |
| [15](assets/v6-1-living/15-phase3-3d-toan-nha.png) | [phase3b-06](assets/v6-1-living/phase3b-06-living-room-dollhouse.png) | Toàn nhà, cắt tường tầng trên |
| [16](assets/v6-1-living/16-phase3-2d-tang-tret.png) | [phase3b-07](assets/v6-1-living/phase3b-07-furnished-floor-plan.png) | Sơ đồ 2D tầng trệt |
| (chưa có) | [phase3b-08](assets/v6-1-living/phase3b-08-mobile-view.png) | Điện thoại 390 px |

Ảnh tham chiếu: [reference-phong-khach-phase-3.jpg](assets/v6-1-living/reference-phong-khach-phase-3.jpg).

### 11.2 Hệ thống vật liệu

```mermaid
flowchart LR
  P[livingPalette.ts<br/>bảng màu] --> F[livingFurniture.ts<br/>danh sách nội thất]
  P --> H[LivingHouse3D.tsx<br/>sàn, trần, tường, nền ngoài]
  M[livingMaterials.ts<br/>vai trò vật liệu, nếp rèm, lá cây] --> F
  M --> R[LivingFurniture3D.tsx<br/>vẽ nội thất]
  F --> R
  T[materials.ts<br/>tải texture, khử màu, lát gạch] --> R
  T --> H
  C[livingCamera.ts<br/>góc nhìn ngang mắt] --> H
```

| Vai trò | Thông số PBR | Dùng cho | Ghi chú |
|---|---|---|---|
| `fabric` | độ nhám 0,92; kim loại 0 | Sofa, đệm, thảm, rèm | Có texture vải dệt (Poly Haven Rough Linen) |
| `wood` | độ nhám 0,6; kim loại 0 | Sàn | Dùng texture ván gỗ sáng (ambientCG WoodFloor001) |
| `metal` | độ nhám 0,34; kim loại 0,45 | Chân ghế, khung bàn, đèn, khung tranh | Kim loại vừa phải để không thành màu đen khi không có ảnh phản chiếu |
| `plain` | độ nhám 0,85; kim loại 0 | Sơn tường, lá cây, chậu | |
| `glass` | độ nhám 0,06; độ mờ 0,32 | Kính | Trong suốt nhưng vẫn nhìn thấy |

Kiểm tra vai trò bằng `livingMaterials.test.ts`: vật liệu vải phải mờ, kim loại không đạt độ kim loại tối đa, kính
phải vừa trong suốt vừa nhẵn.

**Khử màu texture trong mã.** Texture vải gốc có sắc xanh dương mạnh (mô tả của chính Poly Haven ghi là "blue linen").
Thay vì sửa tệp gốc, mã vẽ texture qua bộ lọc `grayscale(1) brightness(1.18)` lên canvas khi tải
(`neutralizedMaps` trong `materials.ts`). Sàn dùng bộ lọc nhạt hơn (`PALE_FLOOR_FILTER`) để ra màu xám tro.
Hai bộ lọc chỉ áp dụng cho ảnh màu; ảnh pháp tuyến và độ nhám không đổi.

### 11.3 Nội thất đã cải tiến

| Hạng mục | Phase 3 | Phase 3B | Kiểm chứng |
|---|---|---|---|
| Sofa | Khối bo tròn, màu phẳng | Vải dệt có texture, thêm ba gối trang trí | `livingFurniture.test.ts` (gối nằm trong sofa) |
| Rèm | Bốn hộp bo tròn | Hai tấm rèm, mỗi tấm bốn nếp gấp hình sin, biên dạng từ `curtainFoldProfile` | `livingMaterials.test.ts`: đúng số nếp, biên độ đúng |
| Cây | Mười tám quả cầu lớn | Sáu mươi bốn lá dẹt xoắn theo góc vàng, chậu sáng | `plantLeafLayout`: không hai lá trùng hướng, trong tầm với |
| Sàn | Màu phẳng | Ván gỗ có texture, lát theo kích thước thật (2,4 m mỗi ô) | Ảnh chụp |
| Tường, trần | Tường trắng ngà | Tường xám lạnh `#C3C7C7`, trần trắng ngọc `#ECEDEB` | `livingPalette.test.ts` |
| Đèn | Đèn sàn | Thêm dải đèn LED âm trần phát sáng | `glow: true`, không nối thiết bị |
| Tranh | Khung và nền trắng | Khung được đưa ra khỏi bức tường (trước đây nằm trong tường nên bị ẩn) | Ảnh chụp |
| Nền ngoài | Không có | Hàng cây xám xanh sau kính, chỉ hiện ở góc ngang mắt | Ảnh chụp |

### 11.4 Ánh sáng

- **Mặt trời** đặt ở phía bắc, tức phía cửa kính, chiếu xuống phòng với bóng đổ. Mục tiêu là vị trí ánh sáng khớp với
  vị trí cửa sổ, thay cho hướng cũ từ đông nam. Đích chiếu là tâm phòng khách, không phải gốc tọa độ.
- **Ánh sáng cửa sổ** là một nguồn sáng hướng không đổ bóng, rọi vào phòng để không có vùng tối tuyệt đối.
- **Ánh sáng môi trường** là một khối phản chiếu dựng bằng vài mặt phẳng (`Environment` với `children`), không tải
  HDR ngoài. Đây là xấp xỉ để kính và kim loại có thứ để phản chiếu, không phải đo đạc ánh sáng.
- **Bóng tiếp xúc, ambient occlusion**: chưa làm. Bóng đổ từ mặt trời đã có; bóng tiếp xúc dưới chân ghế thì chưa.
- **Tone mapping**: dùng mặc định của three.js (ACES Filmic); chưa hiệu chỉnh riêng.

Kiểm chứng bằng ảnh: bóng của sofa, chân bàn và rèm hiện trên tường và sàn. Vùng gần cửa sổ sáng hơn vùng sâu trong
phòng, nhưng chênh lệch còn nhỏ.

### 11.5 Góc nhìn ngang mắt

Tọa độ camera nằm trong `livingCamera.ts` (`EYE_POSE`, `EYE_FOV`). Vị trí (7,5; 1,3; 2,3), nhìn về sofa (3,7; 0,95; 1,9),
FOV 60°. Camera đặt ở phía đông để sofa nằm giữa khung hình, cửa kính phía bắc bên phải, tranh phía trên sofa, cây bên
phải gần cửa kính. TV ở phía sau camera, đúng theo yêu cầu "nằm ngoài khung tham chiếu". Kiểm thử
`livingCamera.test.ts` xác nhận camera ở độ cao mắt (1,1–1,5 m), nằm trong phòng và FOV trong khoảng 45°–65°.

Ở phase 3 cây nằm ngoài khung hình (ảnh 14). Ở phase 3B cây nằm trong khung, bên phải cửa kính (ảnh 01).

### 11.6 Đánh giá theo tiêu chí

Đây là **đánh giá kỹ thuật chủ quan** của người thực hiện, dựa trên ảnh chụp và tham chiếu. Không có điểm số phần trăm.

| Tiêu chí (trọng số trong chỉ thị) | Đã cải thiện | Còn khác biệt rõ | Bằng chứng |
|---|---|---|---|
| Màu sắc (20%) | Đã đơn sắc, xám lạnh, không có màu ấm | Trần và vùng tường sáng trông trắng hơn tham chiếu | 01 so với tham chiếu |
| Hình dáng và tỷ lệ nội thất (25%) | Sofa có đệm, gối và chân kim loại; bàn oval | Sofa vẫn là khối bo tròn, chưa có đường cong thật; bàn quá gần camera | 01 |
| Chất liệu (20%) | Vải dệt, vân gỗ, kính có phản chiếu | Vải nhìn từ xa còn phẳng; vân gỗ mờ, ván không có khe nối rõ | 01, 07 |
| Ánh sáng và bóng (20%) | Có bóng đổ từ cửa sổ; rèm có nếp | Chưa có bóng tiếp xúc; ánh sáng xấp xỉ, thiếu cảm giác nắng qua cửa | 01 |
| Bố cục không gian (10%) | Sofa giữa, tranh trên sofa, cây bên cửa kính | Bàn chiếm phần dưới khung; tranh nhỏ hơn tham chiếu | 01 |
| Chi tiết trang trí (5%) | Gối, đèn, cây, tranh, dải đèn trần | Tranh trắng trơn, chưa có hình vẽ như tham chiếu | 01 |

**Không gọi đây là ảnh thực tế.** Ảnh chụp cho thấy cảnh có cấu trúc nhất quán và bố cục gần tham chiếu, nhưng vật liệu
và ánh sáng còn rõ là hình ảnh máy tính thời gian thực.

### 11.7 Hiệu năng và kích thước

| Chỉ số | Giá trị | Nguồn đo |
|---|---|---|
| Kích thước bundle `ModelPage` | 1.129,98 kB (gzip 309,07 kB) | `npm run build` ngày 2026-12-11 |
| Kích thước bundle trước đó | khoảng 1.065 kB | Ghi nhận ở phase 3 (không đo lại trong phiên này) |
| Texture linen mới | khoảng 2,7 MB (ba tệp 1K JPG) | Kích thước tệp trên đĩa; đã nêu ở mục manifest |
| Số nhóm nguyên thủy nội thất | 103 (trong đó 64 lá cây) | Đếm từ `LIVING_ROOM_FURNITURE` |
| FPS, thời gian dựng cảnh, draw call | **Chưa đo** | Chưa có công cụ đo trong phiên này |

Môi trường kiểm: Chrome trên Windows 11 qua Playwright, không đại diện cho thiết bị di động. Vì vậy FPS và
thời gian dựng cảnh không được công bố. Bước tiếp theo là đo bằng Performance API trên thiết bị thật.

### 11.8 Kiểm thử

| Lệnh | Kết quả |
|---|---|
| `npx tsc --noEmit` | Đạt, không lỗi |
| `npx vitest run` (toàn bộ `web/`) | 263/263 đạt, 30 tệp |
| `npx vitest run src/twin` | 105/105 đạt, 12 tệp |
| `npm run build` | Đạt |
| `tests/unit/test_docs.py` | Xem kết quả ở mục commit |

Kiểm thử mới trong phase này: `livingMaterials.test.ts` (vai trò vật liệu, nếp rèm, lá cây, tệp texture có trên đĩa,
manifest có ghi nguồn, không có liên kết thiết bị), `livingCamera.test.ts` (góc nhìn hợp lệ), và cập nhật
`livingFurniture.test.ts` (rèm, gối, cây, đèn trần, vai trò).

Ảnh chụp trình duyệt được tạo bằng script Playwright với Chrome thật; không có lỗi console ở cả hai chế độ desktop và
mobile.

### 11.9 Tài sản và giấy phép

Chi tiết nằm trong [ASSET_LICENSES.md](ASSET_LICENSES.md), mục "Vật liệu bổ sung cho nhà Living".

- Rough Linen (Poly Haven, `rough_linen`): CC0, đã xác nhận trên `polyhaven.com/license` ngày 2026-12-11.
  Tác giả theo tệp thông tin: colormass (chụp ảnh), Rico Cilliers (xử lý). Tệp gốc không sửa; màu được khử trong mã.
- Sàn ván gỗ: dùng lại WoodFloor001 của ambientCG (CC0), đã có trong repo.
- Wood Planks Grey của Poly Haven được tải thử rồi loại bỏ: ván tối và có vết đinh, không khớp tham chiếu. Tệp đã xóa.
- Không tải hay dùng mô hình 3D bên ngoài nào trong phase này. Sofa, bàn, cây, đèn đều là hình học procedural.

### 11.10 Tệp đã thay đổi

| Tệp | Thay đổi |
|---|---|
| `web/src/twin/livingMaterials.ts` (mới) | Vai trò vật liệu, biên dạng nếp rèm, bố trí lá cây |
| `web/src/twin/livingMaterials.test.ts` (mới) | Kiểm thử vật liệu, nếp rèm, lá cây, tệp texture, manifest, cô lập thiết bị |
| `web/src/twin/livingCamera.ts` (mới) | Góc nhìn ngang mắt, tách khỏi renderer |
| `web/src/twin/livingCamera.test.ts` (mới) | Kiểm tra góc nhìn |
| `web/src/twin/livingFurniture.ts` | Thêm vai trò, nếp rèm, gối, lá cây, đèn trần |
| `web/src/twin/livingFurniture.test.ts` | Cập nhật theo danh sách mới |
| `web/src/twin/LivingFurniture3D.tsx` | Vẽ theo vai trò, texture vải, lưới rèm, dự phòng khi texture lỗi |
| `web/src/twin/LivingHouse3D.tsx` | Sàn gỗ, trần phòng khách, ánh sáng cửa sổ, môi trường phản chiếu, nền ngoài |
| `web/src/twin/materials.ts` | Bộ texture vải, `neutralizedMaps`, bộ lọc sàn |
| `web/src/twin/livingPalette.ts` | Tường xám lạnh, màu nền ngoài |
| `web/public/textures/living/rough-linen/*.jpg` (mới) | Ba texture vải CC0 |
| `docs/04_ui_ux_and_frontend/ASSET_LICENSES.md` | Mục nguồn và giấy phép texture Living |
| `docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md` | Mục này |
| `docs/04_ui_ux_and_frontend/assets/v6-1-living/phase3b-*.png` (mới) | Ảnh bằng chứng |

### 11.11 Giới hạn còn lại

| Hạng mục | Trạng thái |
|---|---|
| Ảnh chi tiết sofa, sàn–thảm, cửa sổ–rèm (phase3b-02, 03, 04) | **Chưa chụp.** Chưa có góc nhìn cận cảnh; cần thêm preset |
| Bóng tiếp xúc, ambient occlusion | Chưa làm |
| Ánh sáng môi trường đúng nghĩa (HDR) | Chưa có; dùng cảnh phản chiếu dựng bằng vài mặt phẳng |
| Tranh có hình vẽ | Chưa có; hiện là khung và nền trắng |
| Vải có nếp và chi tiết đường may thật | Chưa; rèm có nếp, sofa vẫn là hình khối |
| Kích thước texture | 2,7 MB cho vải; cần nén |
| Hiệu năng trên thiết bị thật | Chưa đo |
| Các phòng khác | Chưa áp dụng bộ nội thất, theo thứ tự ưu tiên của chỉ thị |
| Điều khiển thiết bị | Không thay đổi; đèn, rèm, TV trong cảnh chỉ là hình trang trí, chưa nối trạng thái thật |

### 11.12 Ranh giới

Không có thay đổi nào về thiết bị, quyền điều khiển, chính sách, phê duyệt hay nhật ký. Các nội thất, ánh sáng và rèm
trong phase này đều là hình ảnh kiến trúc, không phải trạng thái thiết bị đã xác nhận. Khi tích hợp về sau, đèn và rèm
chỉ được hiển thị theo trạng thái đã xác nhận của backend.

## 12. Giai đoạn 3C: kết xuất nội thất chất lượng cao (phòng khách)

### 12.1 Tóm tắt điều hành

Giai đoạn 3C làm lại hình dạng sofa, bổ sung đường may, bóng tiếp xúc, khung cửa kính, tranh in, cây và bình hoa, cùng bốn góc nhìn kiểm tra chi tiết. Hai vòng kiểm tra bằng ảnh chụp thật đã được thực hiện. Phòng khách **gần hơn tham chiếu về bố cục và hình khối**, nhưng **chưa đạt mức ảnh tham chiếu**: sofa còn sáng hơn, ánh sáng chưa có độ tối tự nhiên ở góc phòng, và cây vẫn là các đĩa lá phẳng. Chưa có pipeline tài sản GLB có giấy phép cho sofa và cây; đây là việc cần làm tiếp.

Đã triển khai: sofa dạng khối cong (`soft`) và đường viền (piping), lampshade hình nón, chậu thuôn, sách và bình trên bàn, tranh in tạo bằng mã, bóng tiếp xúc dạng decal, khung kính và thanh chia, đèn điểm cửa sổ có suy giảm, nền trời bên ngoài, và năm góc nhìn kiểm tra trong `livingCamera.ts`.

Chưa triển khai: **registry tài sản** (chưa có GLB nào được tải; toàn bộ nội thất vẫn là hình học thủ tục). Phần kiểm thử registry và fallback tài sản vì vậy **chưa có**; fallback vật liệu hiện chỉ là `TextureBoundary` cho texture.

### 12.2 Ảnh trước và sau

| Tiêu chí | Trước (phase 3B) | Sau (phase 3C) | Ảnh |
|---|---|---|---|
| Góc nhìn ngang mắt | Sofa là khối bo tròn, tường gần trắng | Sofa có đệm cong, đường may, tường xám lạnh | `phase3b-01-living-room-daylight.png` → `phase3c-07-living-room-final.png` |
| Cửa kính | Dải xám xanh | Khung than chì, thanh chia, nền trời sáng | `phase3c-04-window-curtain-closeup.png` |
| Sàn và thảm | Màu phẳng | Vân gỗ, mép thảm, bóng tiếp xúc chân bàn và sofa | `phase3c-03-floor-rug-closeup.png` |
| Sofa gần | Chưa có | Đệm cong, gối, chân kim loại | `phase3c-02-sofa-closeup.png` |
| Bàn cà phê | Mặt bàn trống | Hai cuốn sách và bình hoa | `phase3c-06-coffee-table-detail.png` |
| Toàn nhà | Phòng khách là phòng có nội thất duy nhất | Không đổi bố cục | `phase3c-08-dollhouse.png` |
| Sơ đồ 2D tầng trệt | Cùng bố cục | Không đổi bố cục | `phase3c-09-floor-plan.png` |
| Điện thoại 390 px | Chưa có | Có | `phase3c-10-mobile.png` |

Ảnh tham chiếu được duyệt: `reference-phong-khach-phase-3.jpg`. Ảnh so sánh: `phase3c-01-reference-comparison.png`.

### 12.3 Hình học nội thất

```mermaid
flowchart LR
  A[livingFurniture.ts<br/>danh sách primitive] --> B{shape}
  B -->|soft| C[livingShapes.ts<br/>superellipsoid + crown + lean]
  C --> D[đường may: equatorLoop + TubeGeometry]
  B -->|box/cylinder/sphere| E[hình học Three.js sẵn có]
  B -->|curtain| F[PlaneGeometry + nếp gấp]
  A --> G[livingContact.ts<br/>decal bóng tiếp xúc]
  A --> H[livingArtwork.ts<br/>tranh vẽ bằng canvas]
```

| Thay đổi | Cách làm | Giới hạn |
|---|---|---|
| Sofa, đệm, gối | Khối superellipsoid, đỉnh phồng (`crown`), tựa nghiêng (`lean`), đường viền tròn quanh đệm có `piped` | Chưa có nếp nhăn vải và đường may thật; hình dạng vẫn là khối lập phương được làm tròn |
| Lampshade | Hình nón (`topRadius` nhỏ hơn đáy) | Không có ánh sáng xuyên qua vải |
| Chậu cây | Thuôn (đáy hẹp, miệng rộng) | Chưa có vân đất |
| Lá cây | 64 đĩa dẹt xoắn ốc, cùng cách bố trí cũ | Hình dạng vẫn là đĩa; cây tham chiếu có cành mảnh |
| Sách và bình | Hộp mỏng và trụ thuôn trên mặt bàn | Chỉ là khối đơn giản |

Vị trí và kích thước không đổi. Mặt bằng 2D đọc cùng danh sách `LIVING_ROOM_FURNITURE`, nên không có bố cục thứ hai.

### 12.4 Ánh sáng và bóng

| Hiệu ứng | Cách làm | Loại | Ghi chú |
|---|---|---|---|
| Bóng tiếp xúc | Decal mờ dưới chân bàn, chân sofa, chậu cây; dải chân tường | Xấp xỉ | Không dùng `ContactShadows` để tránh bóng đôi; không phải ambient occlusion thật |
| Đèn điểm cửa sổ | `pointLight` ngoài kính, suy giảm `decay=2`, `distance=12`, không đổ bóng | Xấp xỉ | Chỉ là ánh sáng bổ sung gần cửa, không phải ánh sáng bầu trời thật |
| Ánh sáng môi trường | Hệ số nhân hemisphere giảm từ 0,6 xuống 0,38 | Xấp xỉ | Giúp góc phòng tối dần |
| Phơi sáng | `toneMappingExposure` 0,95 | Điều chỉnh | Giữ tường xám, không trắng |
| Nền trời ngoài cửa | Gradient canvas + vài hình bụi cây | Đồ họa | Không phải ảnh chụp, không có nguồn ngoài |

Ánh sáng này là **xem trước kiến trúc**, không phải dữ liệu thời tiết hay telemetry thiết bị. Rèm chưa ảnh hưởng ánh sáng vào phòng; việc đó thuộc giai đoạn sau.

### 12.5 Camera

`livingCamera.ts` có sáu góc: `reference` (ngang mắt, như tham chiếu), `sofa`, `floor`, `window`, `table` và `overview`. Mỗi góc có vị trí, điểm nhìn, góc nhìn (FOV) và mặt phẳng cắt gần/xa. Kiểm thử đảm bảo góc nằm trong phòng, FOV trong khoảng 35–70°, và camera cách điểm nhìn ít nhất 0,5 m.

Điều khiển "Kiểm tra chi tiết" là `<details>` đóng mặc định trong trang Mô hình 3D, chỉ hiện khi đang xem Nhà Living. Người dùng thông thường không thấy điều khiển này khi không mở.

### 12.6 Tài sản và texture

| Mục | Trước | Sau | Ghi chú |
|---|---|---|---|
| Linen (màu, pháp tuyến, độ nhám) | 2.836.369 B (JPG) | 1.016.590 B (WebP) | Giảm khoảng 64% |
| Sàn gỗ phòng khách (màu) | 90.747 B (JPG) | 43.026 B (WebP) | Pháp tuyến và độ nhám WoodFloor001 giữ nguyên |
| Tải thực tế qua mạng | Chưa đo | Chưa đo | Đo trong môi trường phát triển không phản ánh truyền tải production |
| Định dạng GPU (KTX2/Basis) | Không dùng | Không dùng | Không cần cho quy mô hiện tại; chưa thử |
| Bộ nhớ GPU texture | Chưa đo | Chưa đo | Chưa có công cụ đo trong môi trường này |

Chưa kiểm tra mipmap của từng texture WebP; việc này cần đo trên trình duyệt. Tệp chi tiết nằm trong `ASSET_LICENSES.md`.

### 12.7 Hiệu năng (đo trong môi trường phần mềm)

Môi trường: Chrome headless trên Windows 11, WebGL2 qua ANGLE/SwiftShader Vulkan (**kết xuất bằng phần mềm, không có GPU**). Số liệu chỉ so sánh được giữa các lần chạy trên cùng máy này. Không suy ra cho điện thoại hay máy tính có GPU.

| Chỉ số | Trước (`10607d7`) | Sau (phase 3C) | Ghi chú |
|---|---|---|---|
| Vỏ ứng dụng (ms) | 489 | 571 | Một lần chạy, không đủ để kết luận |
| Từ nhấp đến lệnh vẽ đầu tiên (ms) | 551 | 368 | Một lần chạy |
| Số khung hình lấy mẫu | 9 | 7 | Quá ít để có phân phối đáng tin |
| Trung bình thời gian khung (ms) | 737,6 | 896,8 | Chênh lệch nằm trong nhiễu của mẫu nhỏ |
| FPS xấp xỉ | 1,4 | 1,1 | Không kết luận được |
| Lệnh vẽ mỗi khung (trung vị) | 409 | 433 | Tăng khoảng 6% |
| Tam giác mỗi khung (trung vị) | 137.754 | 160.240 | Tăng khoảng 16% |
| Bundle `ModelPage` | 1.129,98 kB (gzip 309,07 kB) | 1.139,14 kB (gzip 312,21 kB) | Build production |
| Bundle chính `index` | — | 396,65 kB (gzip 118,69 kB) | Build production |

Kết luận có căn cứ: phase 3C tăng số lệnh vẽ và tam giác vừa phải, và tăng bundle khoảng 9 kB chưa nén. Chưa có bằng chứng FPS tốt hơn hay kém đi trên phần cứng thật. Mục tiêu 30 FPS trên điện thoại và 60 FPS trên máy tính **chưa được xác minh**.

Có thể bật `?stats=1` trên URL để ghi `window.__livingStats` (số lệnh vẽ, tam giác, texture, khung hình). Tính năng này chỉ dùng để đo, không hiện cho người dùng.

### 12.8 Kiểm thử

| Kiểm thử | Kết quả |
|---|---|
| TypeScript (`npx tsc --noEmit`, trong `web/`) | Đạt, không lỗi |
| Vitest toàn bộ (`npx vitest run`) | 289/289 đạt, 35 tệp |
| Twin, gồm kiểm thử mới `livingShapes`, `livingContact`, `livingWindow`, `livingArtwork`, camera | Đạt trong toàn bộ 289 |
| Build production (`npm run build`) | Đạt, build trong 1,34 s |
| Tài liệu (`tests/unit/test_docs.py`) | 243 đạt |
| Trình duyệt: 10 ảnh `phase3c-*` | Chụp thành công, không có lỗi console hay lỗi trang |
| Chặn thiết bị trong mã nội thất (`livingMaterials.test.ts`) | Đã mở rộng sang 7 tệp twin mới |

Kiểm thử chưa có: registry tài sản và fallback tài sản (chưa có registry); kiểm thử đơn vị cho `TextureBoundary` (chỉ kiểm tra bằng mã đọc). Kiểm thử trên điện thoại thật chưa thực hiện.

### 12.9 Hai vòng kiểm tra bằng ảnh

- **Vòng 1**: sofa đã có đệm và đường viền, cửa kính có khung và nền trời. Nhận xét: sofa còn giống khối, kính sáng hơn trước nhưng phòng bị trắng phẳng.
- **Vòng 2**: giảm hệ số nhân hemisphere (0,6 → 0,38), phơi sáng 0,95, và sửa script chụp ảnh để cắt đúng nửa dưới khung hình. Nhận xét: tường xám hơn, góc phòng có độ tối, sofa có bóng đổ. Vẫn còn: sofa sáng hơn tham chiếu, cây là đĩa lá.

### 12.10 Đánh giá theo tiêu chí (chủ quan, không phải điểm đo được)

Các con số dưới đây là **đánh giá kỹ thuật chủ quan** của người thực hiện, dựa trên ảnh thật so với ảnh tham chiếu. Không phải chỉ số khách quan, không phải độ tương đồng đo bằng thuật toán.

| Tiêu chí | Trọng số | Cải thiện | Còn khác biệt | Bằng chứng |
|---|---|---|---|---|
| Màu sắc | 20% | Tường xám lạnh, sàn gỗ xám nhạt, không có màu cam | Phòng sáng hơn tham chiếu; sofa nhạt hơn | `phase3c-07`, `phase3c-01` |
| Hình dạng và tỷ lệ nội thất | 25% | Sofa có đệm cong, đường viền, tựa nghiêng; bàn oval khung mảnh | Gối và đệm còn tròn kiểu khối; không có nếp vải | `phase3c-02`, `phase3c-06` |
| Chất liệu | 20% | Vải linen thật, vân gỗ, kính có khung | Không có nếp vải; cây là đĩa phẳng | `phase3c-03`, `phase3c-04` |
| Ánh sáng và bóng | 20% | Bóng tiếp xúc dưới chân, góc phòng tối dần | Không có AO thật; ánh sáng cửa sổ xấp xỉ | `phase3c-05`, `phase3c-03` |
| Bố cục không gian | 10% | Góc ngang mắt giữ sofa ở giữa, bàn ở tiền cảnh, cây trong khung | Phòng vẫn thiếu chiều sâu so với ảnh | `phase3c-07` |
| Chi tiết trang trí | 5% | Tranh có nội dung, đèn nón, sách và bình | Chưa có đồ trang trí thứ cấp như trong tham chiếu | `phase3c-06` |

Chưa có bằng chứng đủ để nói "gần như ảnh chụp" hay "photorealistic". Kết quả hiện nay là một phòng khách thủ tục đã gọn hơn và sạch hơn, không phải ảnh thật.

### 12.11 Khuyến nghị về tài sản Blender

Cần tài sản 3D tùy chỉnh (Blender hoặc tương đương) cho:

1. **Sofa L có đệm tách riêng**: đường may, nếp vải, đệm lưng mềm. Đây là hạng mục có tác động lớn nhất.
2. **Cây cao có cành mảnh**: nên là GLB CC0 hoặc tự dựng, thay cho 64 đĩa lá.
3. Tùy chọn: đèn đứng kim loại mảnh và tranh có tranh thật (chỉ khi có bản quyền rõ ràng).

Blender **không bắt buộc** để tiếp tục. Quy trình đề xuất nằm trong `BLENDER_ASSET_WORKFLOW.md`. Không dùng sofa Poly Haven hiện có: các mẫu đã kiểm tra đều cổ điển, khắc hoa hoặc da, không khớp tham chiếu.

### 12.12 Tệp đã thay đổi (phase 3C)

| Tệp | Thay đổi |
|---|---|
| `web/src/twin/livingShapes.ts` (+ test) | Mới: khối superellipsoid và đường viền |
| `web/src/twin/livingContact.ts` (+ test) | Mới: decal bóng tiếp xúc |
| `web/src/twin/livingWindow.ts` (+ test) | Mới: khung kính và thanh chia |
| `web/src/twin/livingArtwork.ts` (+ test) | Mới: tranh in đơn sắc, tạo bằng mã |
| `web/src/twin/livingExterior.ts` | Mới: nền trời ngoài cửa |
| `web/src/twin/LivingDecals3D.tsx` | Mới: render decal |
| `web/src/twin/LivingStats3D.tsx` | Mới: đo khung hình khi `?stats=1` |
| `web/src/twin/livingCamera.ts` (+ test) | Năm góc kiểm tra và kiểm tra hợp lệ |
| `web/src/twin/livingFurniture.ts` (+ test) | Sofa `soft`, lampshade nón, chậu thuôn, sách, bình, tranh có texture |
| `web/src/twin/LivingFurniture3D.tsx` | Render hình `soft`, đường viền, tranh |
| `web/src/twin/LivingHouse3D.tsx` | Camera preset, khung kính, đèn cửa sổ, phơi sáng |
| `web/src/pages/ModelPage.tsx` | Điều khiển "Kiểm tra chi tiết" |
| `web/src/twin/livingMaterials.test.ts` | Mở rộng chặn thiết bị sang tệp mới |
| `web/public/textures/living/rough-linen/*.webp` | Thay cho `.jpg` (đã gỡ) |
| `web/public/textures/living/oak-pale/color.webp` | Mới |
| `docs/04_ui_ux_and_frontend/ASSET_LICENSES.md` | Cập nhật mục linen và sàn |
| `docs/04_ui_ux_and_frontend/assets/v6-1-living/phase3c-*.png` | Ảnh bằng chứng mới |

### 12.13 Ranh giới

- Các hiệu ứng ánh sáng và bóng là **xấp xỉ**, không phải tính toán ánh sáng toàn cục.
- Nền trời và cây là **đồ họa tự tạo**, không phải dữ liệu thời tiết hay telemetry.
- Chưa có thiết bị nào được nối vào nhà Living; đèn trần và đèn sàn chỉ là hình ảnh.
- Các phòng khác chưa được trang trí theo tiêu chuẩn này.

### 12.14 Còn lại

- Chưa có registry tài sản và fallback tài sản có kiểm thử.
- Sofa và cây cần tài sản tùy chỉnh (mục 12.11).
- Chưa đo trên điện thoại thật hoặc máy có GPU.
- Chưa đo lưu lượng mạng khi tải và bộ nhớ GPU.
- Chưa có bóng từ rèm và ánh sáng ban ngày theo giờ (thuộc giai đoạn sau).

## 13. Giai đoạn 3D: pipeline tài sản Blender, sofa và cây

### 13.1 Tóm tắt điều hành

Giai đoạn 3D dựng **sofa chữ L** và **cây trong nhà** bằng Blender 5.3.1 chạy ở chế độ nền, xuất thành GLB, và đưa vào renderer thay cho hình học thủ tục. Hình học thủ tục vẫn được giữ làm dự phòng và cho mặt bằng 2D. Bốn vòng render và kiểm tra bằng ảnh chụp thật đã được thực hiện (bảng 13.5), gồm bo đệm, giảm độ phồng, tăng mật độ cây và pháp tuyến mượt.

Kết quả: sofa có dáng mềm, đệm cong, đường viền và vải linen thật; cây có thân cong, cành và lá hẹp. Phòng khách **gần tham chiếu hơn ở hình khối**, nhưng chưa đạt mức ảnh tham chiếu: lá cây còn thưa, sofa hơi xám hơn ảnh, và các thiết bị khác của phòng vẫn là hình học thủ tục.

Chưa làm: **registry tài sản đầy đủ** (cấu hình và kiểm thử đã có, nhưng chỉ hai tài sản), đo hiệu năng trên phần cứng thật, và đo truyền tải mạng (chưa đo gzip của GLB).

### 13.2 Pipeline

```mermaid
flowchart LR
  A[build_living_assets.py<br/>Blender 5.3.1, nền] --> B[Hình học + vật liệu + UV]
  B --> C[Bake transform vào đỉnh]
  C --> D[GLB nhị phân<br/>public/models/living/]
  B --> E[.blend nguồn<br/>blender/source/]
  D --> F[livingAssets.ts<br/>registry]
  F --> G[LivingFurniture3D.tsx<br/>GlbAsset + AssetSlot]
  H[livingFurniture.ts<br/>vị trí thủ tục] --> G
  H --> I[Mặt bằng 2D]
  G -->|lỗi tải| H
```

Quy ước tọa độ: mặt bằng (x, z) và chiều cao y được ánh xạ sang Blender (x, −z, y). Bộ xuất glTF đổi lại thành (x, y, z) trong trình duyệt, nên GLB không cần biến đổi khi đặt. Biến đổi được áp dụng vào đỉnh trước khi xuất, để `accessor.min/max` là tọa độ thế giới và kiểm thử đọc được kích thước thật.

### 13.3 Registry tài sản

| Thành phần | Nội dung |
|---|---|
| Mã định danh | `living-sofa-l`, `living-plant-indoor` |
| Đường dẫn | `models/living/*.glb` dưới `web/public` |
| Thay thế | Các primitive có tiền tố `sofa-` và `plant-` |
| Bounds, tam giác | Ghi trong registry; kiểm thử đối chiếu với tệp |
| Giấy phép | Tự tạo; ghi trong `ASSET_LICENSES.md` |
| Trình tạo | `web/blender/build_living_assets.py` |
| Chế độ | `?assets=procedural` tắt GLB để đo |

Các hàm thuần trong `livingAssets.ts` quyết định primitive nào được vẽ bằng GLB và primitive nào vẫn thủ tục. Đèn, rèm, bàn, thảm, tranh và TV không thuộc tài sản nào và luôn là thủ tục.

### 13.4 Ảnh trước và sau

| Ảnh | Nội dung |
|---|---|
| `phase3d-05-procedural-before.png` | Trước: góc ngang mắt với hình học thủ tục (cùng build, `?assets=procedural`) |
| `phase3d-01-reference-glb.png` | Sau: góc ngang mắt với GLB |
| `phase3d-06-procedural-sofa-closeup.png` | Trước: sofa gần, thủ tục |
| `phase3d-02-sofa-glb-closeup.png` | Sau: sofa gần, GLB |
| `phase3d-03-table-glb.png` | Sau: góc bàn cà phê |
| `phase3d-04-reference-final-glb.png` | Sau: góc ngang mắt cuối |
| `phase3d-07-fallback-404.png` | GLB trả về 404: hình học thủ tục vẫn hiển thị |
| `reference-phong-khach-phase-3.jpg` | Tham chiếu được duyệt |

Trước đó, cây là các đĩa lá phẳng xếp xoắn ốc, và sofa là khối bo tròn đều. Sau khi có GLB: cây có cành và lá hẹp; sofa có đệm cong, đường viền và vân vải.

### 13.5 Các vòng tinh chỉnh

| Vòng | Thay đổi | Nhận xét từ ảnh chụp |
|---|---|---|
| 1 | GLB đầu tiên: sofa và cây, độ đệm mạnh | Đệm đầu nhọn như bó vỏ; cây thưa, lá quá nhỏ |
| 2 | Giảm độ phồng (`crown`); cây 14 lá/cành, lá dài 0,13 m | Đệm hết nhọn; cây đọc được là cây có cành |
| 3 | Thêm đoạn bevel (6) cho gối và đệm lưng | Vẫn thấy mặt phẳng khi nhìn gần |
| 4 | Pháp tuyến mượt (`use_smooth`) cho mọi polygon | Gối và đệm tròn đều; hết kiểu low-poly |

Lỗi đã tìm ra trong quá trình: Blender tạo primitive ở chế độ bóng phẳng, nên bộ xuất ghi pháp tuyến theo mặt. Đây là nguyên nhân làm đệm trông như khối đa giác, không phải do hình học.

### 13.6 Hiệu năng (đo cùng môi trường, phần mềm, không đại diện cho điện thoại)

Môi trường: Chrome headless trên Windows 11, WebGL2 qua ANGLE/SwiftShader (**không có GPU**). Mỗi cấu hình đo 8 khung hình; số liệu chỉ so sánh được trong cùng môi trường này.

| Chỉ số | Thủ tục (`?assets=procedural`) | GLB (mặc định) | Ghi chú |
|---|---|---|---|
| Lệnh vẽ mỗi khung (trung vị) | 433 | 323 | Giảm khoảng 25% |
| Tam giác mỗi khung (trung vị) | 160.240 | 50.564 | Giảm khoảng 68%; phần lớn do 64 quả cầu lá bị thay bằng cây GLB |
| Thời gian khung trung bình | 1.002,6 ms | 995,6 ms | Khác biệt nằm trong nhiễu |
| FPS xấp xỉ | 1,0 | 1,0 | Không kết luận được; SwiftShader |
| Thời gian từ nhấp đến lệnh vẽ đầu tiên | Không đáng tin | Không đáng tin | Giá trị 2 ms là lỗi đo, không phải hiệu năng |
| Heap JavaScript | 94 MB | 82 MB | Một lần đo |
| Kích thước GLB | — | Sofa 555.444 B; cây 57.856 B | Chưa đo truyền tải gzip |
| Bundle `ModelPage` | 1.139,14 kB (gzip 309,07 kB) trước phase 3D | 1.141,00 kB (gzip 312,83 kB) | Build production; GLB không nằm trong bundle |

Kết luận có căn cứ: GLB giảm đáng kể số tam giác và lệnh vẽ trong cùng môi trường, nhờ thay 64 quả cầu bằng một cây có cấu trúc. Chưa có bằng chứng về FPS trên phần cứng thật. Mục tiêu 30 FPS trên điện thoại và 60 FPS trên máy tính **chưa được xác minh**.

Lưu ý: sofa có 19.320 tam giác, cao hơn ngân sách ban đầu. Sau khi thêm đoạn bevel cho gối và đệm lưng, số tam giác tăng từ 11.400 lên 19.320 để khắc phục đường gấp; đây là đánh đổi có chủ đích và cần đo trên điện thoại.

### 13.7 Kiểm thử

| Kiểm thử | Kết quả |
|---|---|
| TypeScript (`npx tsc --noEmit`, trong `web/`) | Đạt |
| Vitest toàn bộ | 307/307 đạt, 36 tệp |
| `livingAssets.test.ts` (đọc GLB thật) | 18/18 đạt: tiêu đề nhị phân, độ dài, số tam giác, bounds, tên vật liệu, nằm trong phòng, khớp với sofa thủ tục, dự phòng, công tắc `?assets` |
| Build production | Đạt, 1,93 s |
| Kiểm thử tài liệu (`tests/unit/test_docs.py`) | 243 đạt |
| Trình duyệt: ảnh GLB và thủ tục | Đã chụp; không có lỗi trang trong lần chạy bình thường |
| Trình duyệt: GLB trả về 404 | Hình học thủ tục hiển thị; **có ghi nhận lỗi trang** (xem 13.9) |
| Xuất lại GLB | Tái lập được: cùng kích thước byte sau khi chạy lại |

Chưa có kiểm thử đơn vị cho `AssetSlot` và `TextureBoundary` (thành phần React). Dự phòng đã được kiểm tra bằng trình duyệt và bằng các hàm thuần.

### 13.8 Đánh giá theo tiêu chí (chủ quan, không phải điểm đo được)

| Tiêu chí | Trọng số | Cải thiện | Còn khác | Bằng chứng |
|---|---|---|---|---|
| Màu sắc | 20% | Sofa có vải linen thật; tường và sàn vẫn đúng bảng màu | Sofa tối và xám hơn tham chiếu bạc | `phase3d-01`, `phase3d-04` |
| Hình dạng và tỷ lệ nội thất | 25% | Sofa chữ L có đệm cong, tựa, gối, đường viền; cây có cành | Lưng sofa còn hơi vuông; cây thưa hơn tham chiếu | `phase3d-02`, `phase3d-06` |
| Chất liệu | 20% | Vân vải nhìn thấy khi gần; đường viền đọc được | Vân vải quá đều ở cự ly gần; chưa có nếp nhăn | `phase3d-02` |
| Ánh sáng và bóng | 20% | Bóng đổ từ sofa lên thảm và chân bàn; tường có độ đậm | Không thay đổi so với phase 3C | `phase3d-01` |
| Bố cục không gian | 10% | Cây nằm trong khung ngang mắt, sofa ở giữa, bàn ở tiền cảnh | Giữ nguyên bố cục đã duyệt | `phase3d-01` |
| Chi tiết trang trí | 5% | Cây có cành và lá hẹp | Lá vẫn thưa; chưa có thêm đồ trang trí | `phase3d-04` |

Chưa có bằng chứng đủ để nói "gần như ảnh chụp" hay "photorealistic".

### 13.9 Giới hạn và lỗi còn lại

- **Lỗi trang khi GLB 404:** trình duyệt ghi nhận hai lỗi `pageerror` từ `useGLTF`. Cảnh vẫn dựng bằng hình học thủ tục, nhưng lỗi này chưa được chặn ở gốc. Cần thêm xử lý cho promise tải GLB.
- **Lá cây thưa:** cây có 1.234 tam giác và lá hẹp; tham chiếu có tán dày hơn nhiều. Cần tăng mật độ lá hoặc dùng cành có lá đã được tạo sẵn.
- **Sofa xám và tối hơn tham chiếu** do texture linen nhân với màu; cần điều chỉnh màu cơ sở hoặc độ sáng vải.
- **Lưng sofa hơi vuông:** chưa tạo đường gấp mềm ở đỉnh lưng.
- **Chưa nén GLB:** chưa dùng Draco/meshopt, và chưa đo kích thước truyền tải khi máy chủ nén gzip hay brotli.
- **Đo trên thiết bị thật:** chưa thực hiện.
- **Các phòng khác:** vẫn là hình học thủ tục; chưa mở rộng.

### 13.10 Khuyến nghị về Blender

Blender đã **đủ để tạo tài sản** trong môi trường này và quy trình đã chạy được. Các bước tiếp theo nên làm trong Blender:

1. Sculpt lưng sofa với đường gấp mềm, và thêm đường may thật thay vì đường viền đơn.
2. Tạo cây với lá có độ cong và mật độ cao hơn, dùng ít vật liệu để giữ ngân sách.
3. Nếu cần nén, thêm Draco hoặc meshopt và bộ giải mã tương ứng trong `web/public`.

Không cần tài sản bên thứ ba cho các bước này. Nếu dùng tài sản ngoài, phải kiểm tra giấy phép trước.

### 13.11 Tệp đã thay đổi (phase 3D)

| Tệp | Thay đổi |
|---|---|
| `web/blender/build_living_assets.py` | Mới: trình tạo sofa và cây, xuất GLB |
| `web/public/models/living/sofa-l-silver.glb` | Mới: 555.444 B, 19.320 tam giác |
| `web/public/models/living/plant-indoor.glb` | Mới: 57.856 B, 1.234 tam giác |
| `web/blender/source/living_sofa_l.blend` | Mới: nguồn chỉnh sửa |
| `web/blender/source/living_plant_indoor.blend` | Mới: nguồn chỉnh sửa |
| `web/src/twin/livingAssets.ts` (+ test) | Mới: registry và hàm thuần cho dự phòng |
| `web/src/twin/LivingFurniture3D.tsx` | `GlbAsset`, `AssetSlot`, vật liệu vải cho GLB, công tắc `?assets` |
| `docs/04_ui_ux_and_frontend/ASSET_LICENSES.md` | Thêm mục tài sản tự tạo |
| `docs/04_ui_ux_and_frontend/BLENDER_ASSET_WORKFLOW.md` | Thêm mục quy trình cho sofa và cây |
| `docs/04_ui_ux_and_frontend/assets/v6-1-living/phase3d-*.png` | Ảnh bằng chứng |

Commit cục bộ của giai đoạn này: `db96017` (tài sản và renderer), `3cb9b3f` (tài liệu và bằng chứng). Chưa push, chưa merge, chưa deploy.

### 13.12 Ranh giới

- Tài sản GLB là **hình học tự tạo**, không phải dữ liệu thực tế hay telemetry.
- Chưa có thiết bị nào được nối vào nhà Living; sofa và cây không điều khiển được gì.
- Hiệu năng đo trên SwiftShader, không đại diện cho điện thoại.

## 14. Giai đoạn 3D (xác minh) và 3E: nhà Living đầy đủ nội thất

### 14.1 Tóm tắt điều hành

Giai đoạn này làm hai việc. Thứ nhất, **xác minh lại phase 3D** trong ứng dụng thật: GLB tải được, dự phòng hoạt động khi thiếu tài sản, và quá trình dựng tài sản cho cùng kết quả byte-by-byte khi chạy lại. Thứ hai, **đặt nội thất cho cả 13 không gian** của nhà Living (hai tầng, gồm 11 không gian trong nhà và 2 không gian ngoài trời), dùng chung một danh sách vị trí cho cả 3D lẫn mặt bằng 2D.

Kết quả thực tế:

- **75 mục nội thất**, gồm **318 khối hình học** (primitive), đặt trong đúng 13 không gian. Không gian cầu thang có tay vịn riêng.
- **47 điểm gắn thiết bị tương lai** (đèn, rèm, máy lạnh, cửa, cửa sổ, bếp). Chúng chỉ là vị trí ngữ nghĩa; **không đăng ký thiết bị nào** và không có điều khiển nào.
- **11 phòng trong nhà có góc nhìn ngang mắt** được tính từ góc còn trống, xa cửa nhất có thể.
- **20 ảnh chụp thật** từ ứng dụng (`phase3e-01` đến `phase3e-20`), không có lỗi trang trong lần chụp cuối.
- Hai lỗi đã sửa: camera từng đứng sát cửa (quy tắc chọn góc đã đổi) và nhãn phòng trên mặt bằng bị nội thất đè lên (nhãn đã chuyển về góc trên trái, có viền trắng). **Phòng tắm tầng lầu vẫn còn hạn chế**: phòng 3 × 3 m, tường che một phần khung.

Chưa đạt: **năm mục trong yêu cầu nội thất còn thiếu** (ghế dài ở sảnh, rèm ở ba phòng: phòng khách ngủ, phòng ngủ chính và phòng ngủ 2, kệ ở phòng ngủ 2). Nội thất ngoài phòng khách vẫn là hình học thủ tục, chưa có tài sản Blender cho giường và ghế. Số tam giác của cảnh tăng mạnh so với phase 3D, và cần giảm trước khi làm tiếp.

### 14.2 Xác minh lại phase 3D

| Hạng mục yêu cầu | Kết quả | Bằng chứng |
|---|---|---|
| GLB tải được trong ứng dụng | **Đạt.** Phòng khách hiển thị sofa và cây từ GLB; không có lỗi trang trong lần chụp phase 3E. | `phase3e-04-living-room.png`; `PAGE_ERRORS []` |
| So sánh GLB và thủ tục với cùng camera | Đã làm trong phase 3D, **không lặp lại** trong phase này. | `phase3d-01`, `phase3d-05` |
| Dự phòng khi thiếu hoặc lỗi tài sản | Cảnh vẫn hiển thị bằng hình học thủ tục. Lỗi trang do `useGLTF` khi GLB trả về 404 **vẫn còn** (ghi nhận từ phase 3D, chưa sửa). | `phase3d-07-fallback-404.png`; `livingAssets.test.ts` |
| Kích thước và gốc (pivot) | Sofa GLB sau khi dịch 0,9 m: giới hạn đọc từ accessor là x 4,549 đến 5,662; y 0 đến 1,37; z 1,041 đến 4,549. Registry đã cập nhật. Kiểm thử đối chiếu với vùng hình học thủ tục. | `livingAssets.test.ts` (placement consistency) |
| UV và vật liệu | Vải linen dùng UV từ Blender. **Chưa có kiểm tra UV bằng công cụ riêng**; chỉ kiểm bằng mắt trên ảnh. | `phase3d-02` |
| Tái tạo xác định | Dựng lại hai lần, băm SHA-256 **trùng khớp**: sofa `7cbf4fcb…0929367`, cây `82233c41…a02bbc7be`. Kích thước tệp không được dùng làm bằng chứng. | Lệnh băm (mục 14.12) |
| Đo tải và hiệu năng | Có số đo trong phần 14.8, chỉ trên phần mềm SwiftShader. | — |

Kết luận phase 3D: **đạt về tải tài sản, dự phòng và tái tạo**; còn lại là kiểm tra UV bằng công cụ và lỗi 404 chưa xử lý.

### 14.3 Kiến trúc nội thất dùng chung

```mermaid
flowchart LR
  A[livingFurniture.ts<br/>phòng khách] --> C[livingFurnishing.ts<br/>HOUSE_FURNITURE]
  B[livingInterior.ts<br/>12 không gian khác] --> C
  C --> D[LivingFurniture3D.tsx<br/>3D theo tầng hiển thị]
  C --> E[LivingPlan2D.tsx<br/>mặt bằng 2D]
  C --> F[livingRoomCamera.ts<br/>góc ngang mắt]
  G[livingLayout.ts<br/>kiểm tra bố cục] --> C
  H[livingAssets.ts<br/>registry GLB] --> D
  I[livingAttachments.ts<br/>điểm gắn thiết bị] -. chỉ là vị trí .-> J[Phase 4: ánh xạ thiết bị]
```

Nguyên tắc: **vị trí chỉ được khai báo một lần**. Renderer 3D và mặt bằng 2D đọc cùng `HOUSE_FURNITURE`; mỗi tầng được nâng lên độ cao sàn của nó (tầng lầu cao 3,2 m). Không có bảng tọa độ riêng cho từng renderer, và kiểm thử ngăn việc đưa màu xanh lá cây của cây vào vật thể không phải cây.

Bộ kiểm tra bố cục (`livingLayout.ts`) báo cáo các lỗi sau. Hiện tại **không còn lỗi nào** trên toàn nhà:

| Mã lỗi | Ý nghĩa |
|---|---|
| `unknown_room` | Mục nội thất trỏ tới phòng không tồn tại |
| `duplicate_id` | Hai mục hoặc hai khối có cùng mã |
| `outside_room` | Vật thể nằm ngoài ranh giới phòng |
| `overlap` | Hai vật thể chồng nhau |
| `blocks_door` | Vật thể chắn vùng đi qua cửa (rộng 0,8 m) |
| `in_stair_well` | Vật thể nằm trong lỗ cầu thang |
| `door_into_void` | Cửa mở vào lỗ cầu thang |

Trong quá trình chạy bộ kiểm tra, có hai lỗi thật đã được sửa: sofa chắn cửa sảnh và cửa phòng ăn (sofa đã dời 0,9 m về phía đông), và hành lang tầng lầu chồng lên lỗ cầu thang nên hai cửa mở ra khoảng trống (hành lang được thu hẹp còn 2 m, lan can được thêm quanh lỗ cầu thang, trừ cạnh đến).

### 14.4 Kiểm kê nội thất theo không gian

| Không gian | Tầng | Mục | Khối | Nội thất chính | Còn thiếu so với yêu cầu |
|---|---|---|---|---|---|
| Sảnh vào | Trệt | 5 | 17 | Tủ giày, giá treo áo, chậu cây, gương, đèn trần | **Ghế dài (slim bench)** |
| Phòng khách | Trệt | 10 | 107 | Sofa chữ L, bàn oval, thảm, đèn sàn, cây, rèm, tranh, TV, máy lạnh, đèn trần | — |
| Bếp | Trệt | 5 | 11 | Quầy có bồn rửa và vòi, bếp từ, lò nướng, tủ lạnh, máy hút mùi, tủ treo có dải đèn dưới tủ | — (vòi và đèn ở mức hình khối đơn giản) |
| Phòng ăn | Trệt | 8 | 37 | Bàn oval, 4 ghế, đèn thả, tủ buffet, chậu cây | — |
| Phòng khách ngủ | Trệt | 4 | 10 | Giường, tủ đầu giường có đèn, tủ quần áo, đèn trần | **Rèm** |
| WC tầng trệt | Trệt | 5 | 8 | Bồn cầu, chậu rửa, gương, vách tắm kính, đèn trần | Tường chắn một phần khung (xem mục 14.6) |
| Sân vườn | Trệt (ngoài trời) | 8 | 34 | Bàn và 2 ghế, chậu lớn, đá lát, 3 cột đèn sân | — |
| Phòng ngủ chính | Lầu | 6 | 13 | Giường có đầu giường, 2 tủ đầu giường có đèn, tủ quần áo, thảm, đèn trần | **Rèm** |
| Phòng ngủ 2 | Lầu | 6 | 13 | Giường, tủ đầu giường, tủ quần áo, bàn làm việc, thảm, đèn trần | **Rèm**, **kệ** |
| WC tầng lầu | Lầu | 5 | 8 | Bồn cầu, bàn rửa, gương, vách tắm kính, đèn trần | Tường chắn một phần khung (xem mục 14.6) |
| Hành lang và cầu thang | Lầu | 2 | 2 | Bàn console, dải đèn âm trần; tay vịn cầu thang là mục riêng (`lh-stair-handrail`) | — |
| Phòng làm việc | Lầu | 4 | 15 | Bàn có màn hình, bàn phím, đèn bàn, ghế, tủ sách, đèn trần | — |
| Ban công | Lầu (ngoài trời) | 6 | 30 | 2 ghế, bàn, 2 chậu cây, cột đèn | — |

Ghi chú về ánh sáng: đèn đầu giường hiện chỉ là khối hình trụ, **không phát sáng**. Cột đèn sân và đèn trần dải được đánh dấu phát sáng trong hình học. Đây là hình minh họa kiến trúc, không phải dữ liệu thiết bị.

### 14.5 Điểm gắn thiết bị tương lai

| Loại | Số điểm | Ghi chú |
|---|---|---|
| Đèn trần | 4 | Phòng khách, bếp, phòng ăn (đèn thả), phòng ngủ chính |
| Đèn đầu giường | 4 | Hai ở phòng ngủ chính, một ở phòng khách ngủ, một ở phòng ngủ 2 |
| Đèn sàn | 1 | Phòng khách |
| Tivi | 1 | Phòng khách |
| Rèm | 2 | Phòng khách (hai bên cửa sổ) |
| Máy lạnh | 1 | Phòng khách |
| Thiết bị bếp | 3 | Bếp từ, tủ lạnh, lò nướng |
| Cửa | 13 | Lấy từ các đoạn tường có cửa trong mô hình |
| Cửa sổ và cửa kính | 18 | Lấy từ các đoạn tường có kính |

Mỗi điểm có mã duy nhất, phòng, vị trí, bộ phận hình học tương ứng (`visualRef`) và danh sách khả năng dự kiến. Kiểm thử bảo đảm: mọi `visualRef` trỏ tới một khối thật, mọi điểm nằm trong phòng của nó, và khả năng của mỗi điểm phù hợp với loại thiết bị.

**Chưa có** điểm cho cảm biến, ổ cắm thông minh, quạt trần: trong cảnh chưa có bộ phận hình học tương ứng, nên chưa đưa vào (xem nguyên tắc ở mục 14.14).

### 14.6 Camera ngang mắt cho từng phòng

Hàm `roomInspectionPose` đặt camera ở **độ cao mắt 1,5 m** tính từ mặt sàn của tầng, tại một trong bốn góc phòng đã lùi vào 0,59 m so với tường. Quy tắc chọn góc:

1. Loại các góc bị đồ đạc chiếm (cách vật thể ít hơn 0,2 m).
2. Trong các góc còn lại, chọn góc **xa cửa nhất** (cửa là điểm đi qua, không nên đứng cạnh).
3. Hòa thì chọn góc xa tâm phòng nhất để thấy được nhiều phòng hơn.

Nhìn vào tâm phòng, góc nhìn 62°. Kiểm thử bảo đảm camera nằm trong phòng, không nằm trong vật thể nào, và luôn chọn góc tốt nhất trong các góc còn trống.

| Phòng | Đánh giá từ ảnh | Giới hạn |
|---|---|---|
| Phòng ngủ chính | **Tốt**: thấy đủ giường, tủ đầu giường, thảm và cửa sổ | Mép dưới khung cắt bớt chân giường |
| Phòng khách | Tốt (như phase 3D) | — |
| Bếp | Đủ quầy, tủ lạnh và hai cửa sổ | Cửa sổ là mảng sáng trắng |
| Phòng làm việc | Tốt: bàn, màn hình, ghế và cửa sổ | — |
| WC tầng trệt | Thấy bồn cầu, bồn rửa và vách tắm; bồn cầu ở tiền cảnh | Tường chắn một phần khung bên trái |
| **WC tầng lầu** | **Kém**: phòng 3 × 3 m, camera cách tường đông khoảng 0,5 m nên bức tường che một phần khung | Cần góc nhìn riêng cho phòng nhỏ (mục 14.10) |
| Sảnh vào | Thấy tủ giày, cây và đèn sàn ở tiền cảnh | Tường trái bề mặt phẳng, ít chi tiết |
| Phòng ăn | Đủ bàn oval, 4 ghế, đèn thả và chậu cây | — |
| Phòng khách ngủ | Giường, tủ đầu giường có đèn, cửa sổ | Thiếu rèm |
| Phòng ngủ 2 | Giường, bàn làm việc, TV treo tường, thảm | Thiếu rèm và kệ |
| Hành lang | Nhìn qua cửa kính thấy ban công; cột tường nằm giữa khung | Cột tường che khung |

### 14.7 Ảnh chụp và đánh giá

Ảnh được chụp từ ứng dụng chạy thật (Vite và API cục bộ, trình duyệt Chrome với SwiftShader) bằng kịch bản Playwright. Tất cả nằm trong `docs/04_ui_ux_and_frontend/assets/v6-1-living/`.

| Ảnh | Nội dung |
|---|---|
| [phase3e-01-whole-house.png](assets/v6-1-living/phase3e-01-whole-house.png) | Toàn nhà, hai tầng có nội thất |
| [phase3e-02-ground-floor.png](assets/v6-1-living/phase3e-02-ground-floor.png) | Tầng trệt, 3D |
| [phase3e-03-upper-floor.png](assets/v6-1-living/phase3e-03-upper-floor.png) | Tầng lầu, 3D |
| [phase3e-04-living-room.png](assets/v6-1-living/phase3e-04-living-room.png) | Phòng khách, ngang mắt |
| [phase3e-05-kitchen.png](assets/v6-1-living/phase3e-05-kitchen.png) | Bếp |
| [phase3e-06-dining.png](assets/v6-1-living/phase3e-06-dining.png) | Phòng ăn |
| [phase3e-07-guest-bedroom.png](assets/v6-1-living/phase3e-07-guest-bedroom.png) | Phòng khách ngủ |
| [phase3e-08-master-bedroom.png](assets/v6-1-living/phase3e-08-master-bedroom.png) | Phòng ngủ chính |
| [phase3e-09-secondary-bedroom.png](assets/v6-1-living/phase3e-09-secondary-bedroom.png) | Phòng ngủ 2 |
| [phase3e-10-study.png](assets/v6-1-living/phase3e-10-study.png) | Phòng làm việc |
| [phase3e-11-bathroom-ground.png](assets/v6-1-living/phase3e-11-bathroom-ground.png) | WC tầng trệt |
| [phase3e-12-bathroom-upper.png](assets/v6-1-living/phase3e-12-bathroom-upper.png) | WC tầng lầu (còn hạn chế) |
| [phase3e-13-hallway-stairs.png](assets/v6-1-living/phase3e-13-hallway-stairs.png) | Hành lang và cầu thang |
| [phase3e-14-entrance.png](assets/v6-1-living/phase3e-14-entrance.png) | Sảnh vào |
| [phase3e-15-balcony-top-down.png](assets/v6-1-living/phase3e-15-balcony-top-down.png) | Tầng lầu nhìn từ trên, có ban công |
| [phase3e-16-garden-top-down.png](assets/v6-1-living/phase3e-16-garden-top-down.png) | Tầng trệt nhìn từ trên, có sân vườn |
| [phase3e-17-plan-2d-both-floors.png](assets/v6-1-living/phase3e-17-plan-2d-both-floors.png) | Mặt bằng 2D, tầng đang chọn |
| [phase3e-18-plan-2d-ground.png](assets/v6-1-living/phase3e-18-plan-2d-ground.png) | Mặt bằng 2D tầng trệt (nhãn đã sửa) |
| [phase3e-19-plan-2d-upper.png](assets/v6-1-living/phase3e-19-plan-2d-upper.png) | Mặt bằng 2D tầng lầu |
| [phase3e-20-mobile-living-3d.png](assets/v6-1-living/phase3e-20-mobile-living-3d.png) | Di động 390 px, 3D |

**Đánh giá bằng mắt (chủ quan):**

- Toàn nhà và hai tầng đã đọc được như một ngôi nhà có nội thất; các phòng dùng cùng bảng màu trắng-xám, nhất quán với phòng khách.
- Phòng ngủ chính và phòng làm việc là hai phòng rõ nhất. Phòng khách vẫn là phòng có chi tiết cao nhất.
- Bếp đọc được rõ (quầy, bếp từ, máy hút mùi, tủ lạnh) nhưng nhiều mặt phẳng. Hành lang còn thưa.
- Mặt bằng 2D đã nhận ra được giường, bàn ăn, ghế, bồn rửa, bồn cầu, thảm và cây. Nhãn phòng nằm ở góc trên trái, có viền trắng, không còn bị đè lên nội thất.
- Ảnh 390 px cho thấy phần 3D và các nút điều khiển xếp dọc được; khung 3D chỉ hiện một phần chiều cao màn hình.

Ảnh trước và sau của phòng khách đã có ở phase 3C và 3D (`phase3b-01`, `phase3c-01`, `phase3d-01`); phase này không thay đổi phòng khách ngoài việc dịch sofa 0,9 m.

### 14.8 Hiệu năng (chỉ phần mềm, không đại diện cho điện thoại)

Đo bằng cùng một kịch bản (`perf-living.mjs`, và bản `perf-house.mjs` đo chế độ "Toàn nhà"). Môi trường: Chrome headless, SwiftShader (kết xuất bằng CPU, không có GPU), 8 đến 10 khung hình mỗi lần đo.

| Cảnh | Lệnh vẽ (trung vị / tối đa) | Tam giác (trung vị) | FPS xấp xỉ | Bộ nhớ JS |
|---|---|---|---|---|
| Phòng khách, ngang mắt (tầng trệt đầy đủ nội thất) | 501 / 909 | 163.662 | ~1,0 | 105 MB |
| Toàn nhà | 900 / 942 | 332.808 | ~1,3 | 82 MB |

Tham chiếu từ phase 3D (chỉ phòng khách, chế độ GLB): 323 lệnh vẽ, 50.564 tam giác. **Hai con số không so sánh trực tiếp được**: phase 3E thêm toàn bộ nội thất tầng trệt vào cảnh. Dù vậy, số tam giác đã tăng khoảng 3,2 lần, và đây là điểm cần xử lý trước khi thêm tầng lầu vào chế độ mặc định.

| Kích thước | Giá trị | Ghi chú |
|---|---|---|
| GLB sofa và cây | 613.300 byte (555.444 + 57.856) | Chưa nén Draco hay meshopt |
| Texture vật liệu sống (đĩa) | 1.059.616 byte (oak 43.026 + rough-linen 1.016.590) | Con số 2,7 MB ở phase 3C là tổng trước khi tối ưu; con số hiện tại là đo trên đĩa |
| Gói JS `ModelPage` | 1.159,79 kB (gzip 318,32 kB) | Phase 3C: 1.139,14 kB |
| Gói JS chính | 396,65 kB (gzip 118,69 kB) | — |

**Chưa đo được tin cậy:** thời gian dựng cảnh, thời gian chuyển phòng, thời gian đến khung đầu tiên (kịch bản báo 1 đến 2 ms, không đáng tin, nên không công bố), và thời gian tải GLB qua mạng. Không có số đo trên điện thoại hay máy có GPU.

### 14.9 Kiểm thử

| Kiểm tra | Lệnh | Kết quả |
|---|---|---|
| Biên dịch TypeScript | `npx tsc --noEmit` (trong `web/`) | **Đạt**, không lỗi |
| Bộ kiểm thử frontend | `npx vitest run` (trong `web/`) | **343/343 đạt**, 40 tệp |
| Gói production | `npm run build` | **Đạt**, `ModelPage` 1.159,79 kB |
| Kiểm thử tài liệu | `pytest tests/unit/test_docs.py` | **243 đạt** (trước khi cập nhật tài liệu này) |
| Kiểm thử backend | — | **Không chạy** trong phase này: không có thay đổi backend |
| Trình duyệt | Kịch bản chụp 20 ảnh | **Đạt**, `PAGE_ERRORS []` |

Kiểm thử mới trong phase này:

- `livingLayout.test.ts`: không có lỗi bố cục trên toàn nhà; mỗi phòng có ít nhất một mục; khoảng cách cửa sảnh; phát hiện chồng lấn, vật thể ngoài phòng, mã trùng, mã không tồn tại.
- `livingFurnishing.test.ts`: mọi mục gắn được vào tầng; nâng độ cao đúng tầng và không sửa dữ liệu gốc; màu chỉ thuộc bảng màu, màu xanh lá chỉ dùng cho cây; hình vẽ mặt bằng đúng dạng.
- `livingAttachments.test.ts`: mã duy nhất; khả năng đúng loại; điểm nằm trong phòng; mọi cửa và cửa sổ có điểm gắn.
- `livingRoomCamera.test.ts`: có góc cho mọi phòng trong nhà; không có góc cho phòng ngoài trời hay phòng không tồn tại; camera nằm trong phòng, cao 1,5 m trên sàn, không nằm trong vật thể; chọn góc tốt nhất theo quy tắc cửa.
- `livingMaterials.test.ts`: bảo vệ tách khỏi thiết bị được mở rộng sang các mô-đun mới; bình luận được bỏ qua khi kiểm tra.
- `livingGeometry.test.ts`: lan can quanh lỗ cầu thang tầng lầu; sảnh để mở nơi cầu thang đến.

Lỗi trong quá trình kiểm thử đã được sửa: hai kiểm thử cũ ghi cứng tọa độ bàn và sofa cũ (đã cập nhật); kiểm thử bảo vệ tách thiết bị bắt cả chữ "devices" trong phần bình luận (đã chỉ kiểm tra mã).

### 14.10 Lỗi và giới hạn còn lại

| Mục | Mức độ | Mô tả | Đường khắc phục |
|---|---|---|---|
| Thiếu ghế dài ở sảnh | Trung bình | Yêu cầu có ghế dài, chưa có | Thêm mục vào `INTERIOR_ITEMS` và kiểm tra lối đi (đường đi từ cửa chính) |
| Thiếu rèm ở phòng khách ngủ, phòng ngủ chính, phòng ngủ 2 | Trung bình | Chỉ phòng khách có rèm | Dùng lại họ hình rèm của phòng khách (`curtains`) |
| Thiếu kệ ở phòng ngủ 2 | Thấp | Yêu cầu có kệ | Thêm một tủ sách nông |
| WC tầng trệt và WC tầng lầu: tường che khung | Trung bình đến cao | Hai phòng 2 × 3 m và 3 × 3 m; camera ở góc cách tường khoảng 0,5 m nên một tường lớn che một phần khung | Cần góc nhìn riêng cho phòng nhỏ, ví dụ đặt camera ở ngưỡng cửa nhìn vào, hoặc giảm khoảng lùi vào tường cho phòng dưới 4 m² |
| Số tam giác tăng | Cao | Toàn nhà khoảng 333k tam giác mỗi khung (phần mềm) | Gộp hình học nhỏ, dùng lại mesh cho ghế và giường, hạ số đoạn của mặt cong |
| Nội thất ngoài phòng khách là hình khối | Cao | Giường, ghế, tủ là khối bo tròn, chưa có chi tiết đường may hay đệm | Tài sản Blender (mục 14.11) |
| Lỗi 404 của GLB | Thấp | Khi GLB trả về 404, `useGLTF` vẫn ghi lỗi trang (đã ghi nhận ở phase 3D) | Bắt lỗi ở tầng tải, không để lan ra `pageerror` |
| Kiểm tra UV | Thấp | Chưa kiểm tra UV bằng công cụ | Thêm kiểm tra vùng UV trong script Blender |
| Đèn đầu giường không phát sáng | Thấp | Chỉ là hình trụ | Chờ giai đoạn ánh sáng và trạng thái thiết bị |
| Bóng tiếp xúc chỉ có ở phòng khách | Trung bình | `ContactDecals3D` chỉ nhận chân đế của phòng khách | Mở rộng nhận chân đế theo từng phòng |
| Hiệu năng chưa đo trên thiết bị thật | Cao | Mọi số liệu là SwiftShader | Đo trên điện thoại và máy có GPU trước khi công bố |

### 14.11 Khuyến nghị về Blender

Blender 5.3.1 đã đủ cho giai đoạn này, và không cần cài thêm. Nên dựng bằng Blender các tài sản sau, vì hình học procedural không đạt độ chi tiết mong muốn:

| Họ tài sản | Lý do | Ưu tiên |
|---|---|---|
| Giường (đầu giường, nệm, gối, chăn) | Ba phòng ngủ đều cần; khối bo tròn trông thô | Cao |
| Ghế ăn và ghế làm việc có lưng cong | Được nhìn gần; ghế hiện là hình khối | Cao |
| Rèm có nếp gấp | Yêu cầu rèm ở ba phòng; rèm procedural là tấm phẳng | Cao |
| Tủ quần áo và tủ bếp có cánh | Lặp lại nhiều lần; nên dùng chung một mesh | Trung bình |
| Ghế dài sảnh và chậu cây thứ hai | Thiếu trong yêu cầu | Trung bình |

Không cần tài sản bên thứ ba: mọi tài sản nên tự dựng để giữ giấy phép rõ ràng.

### 14.12 Lệnh tái tạo

Dựng lại tài sản (trong thư mục gốc của repo):

```bash
"C:/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup --python web/blender/build_living_assets.py
```

Băm nội dung để kiểm tra tái tạo xác định (Windows, PowerShell hoặc cmd):

```bash
certutil -hashfile web/public/models/living/sofa-l-silver.glb SHA256
certutil -hashfile web/public/models/living/plant-indoor.glb SHA256
```

Kiểm tra frontend (trong `web/`):

```bash
npx tsc --noEmit
npx vitest run
npm run build
```

Chạy ứng dụng cục bộ để xem nhà Living: chọn "Nhà Living (xem trước)" trong trang Mô hình 3D, rồi mở "Kiểm tra chi tiết" và chọn phòng trong ô "Phòng". Xem thêm mục 8.7 (Chạy và xem cục bộ).

### 14.13 Tệp và commit

| Commit | Nội dung |
|---|---|
| `5464a35` | Dịch sofa GLB 0,9 m, dựng lại tài sản, cập nhật registry |
| `9399122` | Mô hình nội thất chung, kiểm tra bố cục, điểm gắn thiết bị, sửa hành lang tầng lầu |
| `a3ce47c` | Render nội thất theo tầng, mặt bằng 2D, camera ngang mắt, nhãn mặt bằng |
| (commit tài liệu) | Mục 14, `ASSET_LICENSES.md`, `BLENDER_ASSET_WORKFLOW.md`, 20 ảnh `phase3e-*` |

Tệp chính đã thay đổi:

| Tệp | Thay đổi |
|---|---|
| `web/blender/build_living_assets.py` | Dịch sofa 0,9 m, khai báo lại vị trí |
| `web/public/models/living/sofa-l-silver.glb` | Dựng lại, 19.320 tam giác, 555.444 byte |
| `web/src/twin/livingPrimitives.ts` | Mới: khối hình học và các hàm tạo |
| `web/src/twin/livingFurniture.ts` | Viết lại dưới dạng mục nội thất có tầng và vị trí |
| `web/src/twin/livingInterior.ts` | Mới: nội thất 12 không gian còn lại |
| `web/src/twin/livingFurnishing.ts` | Mới: danh sách chung, nâng tầng, hình vẽ mặt bằng |
| `web/src/twin/livingLayout.ts` | Mới: kiểm tra bố cục |
| `web/src/twin/livingAttachments.ts` | Mới: điểm gắn thiết bị (không đăng ký thiết bị) |
| `web/src/twin/livingRoomCamera.ts` | Mới: camera ngang mắt theo phòng |
| `web/src/twin/livingGeometry.ts`, `houseModel.ts` | Lan can cầu thang tầng lầu; hành lang thu hẹp |
| `web/src/twin/LivingFurniture3D.tsx`, `LivingHouse3D.tsx`, `LivingPlan2D.tsx` | Render theo tầng hiển thị; nhãn mặt bằng |
| `web/src/pages/ModelPage.tsx`, `web/src/styles.css` | Ô chọn phòng trong "Kiểm tra chi tiết" |
| `web/src/twin/livingAssets.ts` | Cập nhật vùng giới hạn của sofa |

Không đụng tới: nhà mẫu cũ (`demo_home.py`), backend, cơ sở dữ liệu, API, quyền hạn, phê duyệt, nhật ký kiểm toán. Không thêm thiết bị backend, không có migration.

### 14.14 Sẵn sàng cho Phase 4

| Điều kiện | Trạng thái |
|---|---|
| Mỗi phòng có nội thất để gắn trạng thái | **Đạt** (13/13 không gian, 2 không gian ngoài trời) |
| Điểm gắn thiết bị có phòng, vị trí, khả năng và bộ phận hình học | **Đạt** (47 điểm, kiểm thử bảo đảm) |
| Điểm gắn không tạo thiết bị giả | **Đạt** (không có đăng ký hay điều khiển) |
| Thiết bị cảm biến, ổ cắm, quạt trần có bộ phận hình học | **Chưa** (không đưa vào khi chưa có hình học) |
| Ngân sách tam giác chấp nhận được | **Chưa** (333k tam giác toàn nhà, cần giảm) |
| Đo hiệu năng trên thiết bị thật | **Chưa** |
| Nội thất đầy đủ theo yêu cầu | **Chưa** (thiếu 5 mục, xem mục 14.4 và 14.10) |

Kết luận: **có thể bắt đầu Phase 4 về mặt kiến trúc và ngữ nghĩa**, vì các điểm gắn thiết bị và cấu trúc dùng chung đã có. Nên làm xong mục thiếu và giảm số tam giác trước khi nối thiết bị thật vào cảnh, để tránh ánh xạ trạng thái lên một cảnh quá nặng.

### 14.15 Ranh giới

- Mọi thứ trong nhà Living là **kiến trúc xem trước**. Không có thiết bị nào được nối, không có trạng thái nào được hiển thị như dữ liệu thật.
- Đèn, rèm, máy lạnh và TV chỉ là hình minh họa; không điều khiển được gì.
- Số đo hiệu năng chỉ là phần mềm và chỉ so sánh tương đối trong cùng môi trường.
- Chưa push, chưa merge, chưa deploy.
