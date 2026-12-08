# Cổng phát hành giao diện V2 (bản demo công khai)

> **Tóm tắt.** Commit `ui/redesign-v2` sau bản sửa này đã qua 3 nhóm kiểm tra: typecheck và unit test, build production, và
> 24 kiểm tra trình duyệt trên bản production cục bộ (desktop, mobile, không WebGL, ba vai trò). Đã sửa 5 vấn đề: WebGL không
> còn làm hỏng trang, nhãn phòng không che hotspot, trạng thái đèn bật/tắt dễ phân biệt hơn, khách không còn thấy nút điều khiển
> dùng được, và thiết bị được tải lại khi không có luồng realtime. Phạm vi kiểm còn hẹp: đăng nhập thật, PostgreSQL và Render
> chưa được kiểm trên môi trường này (xem mục 5).

## 1. Những gì đã thay đổi

| # | Vấn đề trước khi sửa | Cách sửa | Kiểm chứng |
|---|---|---|---|
| 1 | `HomePage` luôn mount `HouseScene` kể cả khi không có WebGL; lỗi WebGL lúc chạy có thể làm hỏng cả trang | Chỉ mount cảnh 3D khi trình duyệt có WebGL. Thêm `SceneBoundary` để lỗi lúc chạy chuyển trang về sơ đồ 2D và không mount lại trong phiên đó. Khi không có WebGL, hiển thị giải thích và nút chuyển bị vô hiệu hóa đúng nhãn | Kiểm trên Chrome tắt WebGL: không có canvas, sơ đồ 2D hoạt động, không có lỗi trang |
| 2 | Nhãn phòng (`room-label`) nằm ở độ cao 3,35 m, chồng lên hotspot đèn trần và dải z-index overlap với hotspot | Nhãn đặt ở sàn (y = 0,2 m), dải z-index `[10, 0]` nằm hoàn toàn dưới hotspot `[30, 20]` và hotspot được chọn `[40, 31]` | Kiểm hình học: không hộp nhãn nào chồng hotspot, ở cả toàn cảnh và focus phòng |
| 3 | Đèn bật và tắt chỉ khác nhau ở một chấm nhỏ trong mô hình 3D | Đèn bật: bóng ấm phát sáng, quầng sáng, hotspot nền vàng nhạt, chấm vàng trên sơ đồ 2D. Đèn tắt: chụp tối, không phát sáng, hotspot nền trắng. Viền trạng thái (xác nhận, giả lập, ...) được giữ nguyên | 3 test đơn vị cho `isLitLight`; kiểm DOM `hotspot--lit` khớp trạng thái máy chủ |
| 4a | Khách vẫn thấy nút điều khiển bấm được; máy chủ từ chối với `FORBIDDEN_ROLE` nhưng giao diện không rõ | Khách không có nút điều khiển (cả nút nhanh và panel chi tiết), có ghi chú "Vai trò khách chỉ xem trạng thái". Máy chủ vẫn là nơi quyết định | Kiểm trên trình duyệt: nút bị vô hiệu; API với `user-guest` trả `rejected / FORBIDDEN_ROLE` |
| 4b | Khi không có luồng realtime (WebSocket bị từ chối), danh sách thiết bị chỉ tải một lần khi mở trang, nên lệnh báo "Đã xong" nhưng nút vẫn hiện trạng thái cũ | Khi lệnh đạt trạng thái kết thúc và không có luồng realtime, `HomeProvider` tải lại nhà (`loadHome`) | Kiểm trên trình duyệt: nút đổi trạng thái đúng sau lệnh của chính chủ nhà và của thành viên |

Thay đổi nhỏ khác: nhãn nút chuyển khi không có WebGL đổi từ "Mô hình 3D" (bị vô hiệu) thành "Sơ đồ 2D" cho khớp trạng thái thực tế.

## 2. Luồng dữ liệu và hai đường cập nhật

Thiết bị và lệnh có hai nguồn. Đường realtime là chính; đường REST là dự phòng khi WebSocket không kết nối.

```mermaid
flowchart LR
  UI["Giao diện"] -->|POST lệnh| API["API máy chủ"]
  API -->|trạng thái lệnh| UI
  subgraph Cập nhật thiết bị
    WS["WebSocket /stream<br/>(đường chính)"] -->|snapshot + sự kiện| UI
    REST["GET /homes/{id}<br/>(dự phòng)"] -->|khi lệnh kết thúc| UI
  end
```

Khi WebSocket đang kết nối, trạng thái thiết bị đến từ luồng realtime. Khi không kết nối, giao diện tải lại nhà qua REST sau mỗi lệnh kết thúc. Giao diện không tự suy ra kết quả: mọi trạng thái đều do máy chủ báo về.

## 3. Kết quả kiểm tra

### 3.1. Kiểm tự động

| Lệnh | Kết quả |
|---|---|
| `npm run typecheck` (web) | Đạt |
| `npx vitest run` (web) | 34/34 test đạt (gồm 3 test mới cho `isLitLight`) |
| `npx vite build` (web) | Đạt; cảnh báo kích thước bundle đã có từ trước |

### 3.2. Kiểm trên trình duyệt (bản production cục bộ, Chrome headless)

Bộ kiểm nằm ngoài repository (thư mục tạm). Mỗi kiểm tra in PASS/FAIL, lần chạy cuối: **24/24 PASS**.

| Nhóm | Nội dung | Kết quả |
|---|---|---|
| Desktop 3D, chủ nhà | 10 hotspot hiển thị; không nhãn nào che hotspot; không hộp nhãn nào chồng hotspot (toàn cảnh và focus phòng); bấm nhãn mở panel đúng tên phòng | 6/6 |
| Đèn, lịch sử và sơ đồ 2D, chủ nhà | Bấm nút nhanh đổi trạng thái; lịch sử hiện lệnh với trạng thái máy chủ; hotspot `hotspot--lit` khớp trạng thái (bật rồi tắt); sơ đồ 2D khớp số đèn bật | 6/6 |
| Không lỗi trang | Không có `pageerror` trong phiên chủ nhà | 1/1 |
| Khách | Nút điều khiển vô hiệu hóa | 1/1 |
| Thành viên | Lệnh xuất hiện trong lịch sử với trạng thái máy chủ; trạng thái thiết bị đổi | 2/2 |
| Không WebGL | Trình duyệt thực sự không có WebGL; không mount canvas; sơ đồ 2D có danh sách; có giải thích; nút chuyển vô hiệu; không lỗi trang | 6/6 |
| Mobile 390 px | Không tràn ngang ở 3D và 2D | 2/2 |

Các kiểm tra bổ sung (không nằm trong 24):

- **Realtime (chủ nhà, WebSocket có identity):** badge "Trực tiếp" hiện; lệnh của thành viên gửi qua API làm nút của chủ nhà đổi trạng thái ngay, không tải lại trang.
- **Lịch sử trong cùng phiên:** hai lệnh gửi liên tiếp đều hiện trên trang "Lệnh & lịch sử" với trạng thái "Đã xong" và "Thiết bị báo cáo đúng lệnh này".
- **Quyền server:** `user-guest` gửi lệnh nhận `rejected` với `FORBIDDEN_ROLE`; `user-member` gửi lệnh được chấp nhận.

### 3.3. Ảnh chụp

**Desktop, bố cục 3D (chủ nhà):** nhà toàn cảnh với 10 thiết bị.

![Desktop 3D toàn cảnh](assets/ui-v2-release/01-desktop-3d-tong-quan.png)

**Focus phòng ngủ:** camera vào phòng, nhãn ở sàn không che hotspot, đèn đang bật có quầng sáng.

![Focus phòng ngủ](assets/ui-v2-release/02-desktop-3d-focus-phong.png)

**Đèn bật và tắt:** so sánh hotspot đèn phòng khách (tắt, nền trắng) và đèn phòng ngủ (bật, nền vàng).

![Đèn bật](assets/ui-v2-release/03-desktop-3d-den-bat.png)

![Đèn tắt](assets/ui-v2-release/04-desktop-3d-den-tat.png)

**Sơ đồ 2D:** cùng dữ liệu, chấm vàng cho đèn đang bật.

![Sơ đồ 2D](assets/ui-v2-release/05-desktop-2d-so-do.png)

**Khách:** nút điều khiển vô hiệu hóa, có ghi chú vai trò.

![Khách chỉ xem](assets/ui-v2-release/06-desktop-khach-chi-xem.png)

**Lịch sử lệnh:** hai lệnh trong cùng phiên, trạng thái do máy chủ báo.

![Lịch sử lệnh](assets/ui-v2-release/07-desktop-lich-su-lenh.png)

**Không WebGL:** trang vẫn dùng được với sơ đồ 2D.

![Không WebGL](assets/ui-v2-release/08-khong-webgl-so-do-2d.png)

**Mobile:** màn hình 390 px, 3D và 2D.

![Mobile 3D](assets/ui-v2-release/09-mobile-3d.png)

![Mobile 2D](assets/ui-v2-release/10-mobile-2d.png)

## 4. Cách kiểm và lý do

- **Không có thông tin đăng nhập cơ sở dữ liệu.** Máy có PostgreSQL nhưng không có thông tin truy cập được cung cấp, nên không chạy được luồng đăng nhập thật. Thay vào đó: API chạy ở chế độ `local` với identity phát triển (`X-Dev-User`), mỗi vai trò gửi header riêng; riêng phản hồi `/api/v1/auth/session` được stub phía trình duyệt để giao diện vào thẳng màn hình nhà. Mọi dữ liệu, lệnh và quyền đều đi qua máy chủ thật.
- **WebSocket chỉ kiểm cho chủ nhà.** Trình duyệt không gắn được header identity khi mở WebSocket, nên một cấu hình Vite kiểm thử (ngoài repository) chuyển tiếp identity chủ nhà. Vai trò thành viên và khách chỉ kiểm đường REST dự phòng.
- **Kiểm trên bản build production** (`vite preview`), không phải dev server. Cảnh báo "unmount a root" của React khi chạy dev có từ trước (HEAD cũng có 9 lần) và là hệ quả của StrictMode trong dev; bản production không có cảnh báo này.

## 5. Giới hạn đã biết

| Giới hạn | Mức độ | Hướng xử lý |
|---|---|---|
| Đăng nhập thật, PostgreSQL và Render không kiểm được trên máy này. Cần kiểm ở địa chỉ công khai: đăng nhập ba vai trò, WebSocket qua proxy Render | Cao cho bản phát hành | Reviewer kiểm trên Render theo [PUBLIC_DEMO_RENDER.md](../10_devops/PUBLIC_DEMO_RENDER.md) |
| Lịch sử lệnh chỉ gồm lệnh của phiên hiện tại. Tải lại trang hoặc lệnh do thiết bị khác gửi không hiện, kể cả khi có realtime | Trung bình | Cần endpoint liệt kê lệnh hoặc đọc audit. Là thay đổi backend, chưa làm trong đợt này |
| Dòng thông báo ngay sau bấm nút nhanh (ví dụ "Đã gửi, chờ xác nhận") không tự cập nhật; mục "Hoạt động gần đây" mới là nguồn đúng | Thấp | Cần đổi thông báo thành trạng thái thời điểm gửi hoặc làm mới theo lệnh |
| Nhãn "Toàn cảnh" chỉ đưa camera về toàn cảnh, không xóa thiết bị đang chọn; "Đặt lại" mới xóa lựa chọn | Thấp | Thiết kế hiện tại; cần quyết định sản phẩm nếu muốn đổi |
| Nhánh lỗi của `SceneBoundary` (WebGL lỗi khi đang vẽ) chưa được kích hoạt trong trình duyệt; chỉ kiểm bằng đọc mã và đường không WebGL | Thấp | Thêm kiểm thử khi có môi trường gây lỗi WebGL có kiểm soát |
| Trạng thái thiết bị do người khác đổi (không qua lệnh của phiên này) không tự làm mới nếu realtime không kết nối | Trung bình | Phụ thuộc đường realtime trên Render; xem mục giới hạn WebSocket trong runbook |
| Đèn bật có quầng sáng và đèn tắt đã khác rõ trên hotspot và sơ đồ 2D, nhưng trong ảnh toàn cảnh chỗ đèn trần còn nhỏ | Thấp | Có thể tăng kích thước đèn nếu reviewer thấy chưa đủ |

## 6. Việc tiếp theo

1. Reviewer kiểm trên Render sau khi deploy: đăng nhập ba vai trò, WebSocket hoạt động qua proxy, không có lỗi console khi mở trang.
2. Mở việc cho lịch sử lệnh toàn nhà (endpoint liệt kê lệnh hoặc audit), vì đây là khoảng trống lớn nhất của mục "lịch sử lệnh".
3. Cập nhật [PROJECT_STATUS.md](../../reports/PROJECT_STATUS.md) và [DIGITAL_TWIN_3D.md](../04_ui_ux_and_frontend/DIGITAL_TWIN_3D.md) khi reviewer xác nhận trên Render.
