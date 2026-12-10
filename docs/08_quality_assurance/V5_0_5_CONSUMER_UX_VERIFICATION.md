# Kiểm chứng V5.0.5: tinh gọn giao diện tiêu dùng

> **Tóm tắt.** V5.0.5 làm giao diện bớt chữ và bớt nhiễu cho người dùng gia đình, sửa nhãn trạng thái gây hiểu nhầm, và sửa lỗi bước kế hoạch của trợ lý không cập nhật sau khi thiết bị đã xác nhận. Màn hình Hoạt động AI mặc định chỉ còn trạng thái trợ lý, hạn mức, hai chỉ số và cảnh báo có điều kiện. Chi tiết kỹ thuật mở ra một màn hình riêng có năm tab, mỗi lần chỉ hiện một tab. Backend không đổi.
>
> **Môi trường kiểm chứng.** Nhà mô phỏng giả lập, PostgreSQL cục bộ cách ly (`smarthome_ux`, `smarthome_before`), máy chủ chạy môi trường `staging` qua HTTPS tự ký trên `localhost` để WebSocket dùng `wss` đúng như production. Không gọi Gemini thật, không truy cập production. Ngày kiểm chứng: 2026-12-10.

## 1. Các thay đổi chính

| Vấn đề trước V5.0.5 | Cách sửa |
|---|---|
| `dispatched` hiển thị "Đã gửi, chờ xác nhận", gợi ý có người phải xác nhận | "Đang thực hiện…"; chỉ `awaiting_confirmation` là "Chờ phê duyệt" |
| `succeeded` hiển thị "Đã xong" | "Thành công" khi có bằng chứng xác minh; không có bằng chứng thì "Chưa xác minh" |
| Bước kế hoạch kẹt ở "Chưa xác minh" dù thiết bị đã xác nhận sau đó | Lệnh do kế hoạch tạo ra được đăng ký vào polling REST; trạng thái bước và tiêu đề kế hoạch đọc từ bản ghi lệnh (xem mục 2) |
| Thẻ kế hoạch có nhãn "Đề xuất theo nhu cầu", "Không dùng lượt AI", nhiều badge | Bỏ nhãn; chỉ giữ "Chỉ là gợi ý" cho tư vấn tương lai; một nút chính "Thực hiện" |
| Trả lời thông tin hoặc hỏi lại hiện như thẻ kế hoạch | Trả lời thường là văn bản; chỉ có thông báo khi là lỗi hoặc cảnh báo |
| Bằng chứng xác minh lặp ở mọi dòng lịch sử và hoạt động | Đưa vào "Chi tiết"; lý do từ chối vẫn hiện trực tiếp |
| Quản trị AI là một trang dài 5837 px | Hoạt động AI mặc định ngắn; "Chi tiết kỹ thuật" là màn hình riêng có năm tab (xem mục 4) |
| Thanh điều hướng điện thoại liệt kê tám mục, chữ bị bẻ dòng | Mục hằng ngày trên thanh dưới; Lịch sử và Hoạt động AI trong menu "Thêm" rộng theo màn hình |
| Tiêu đề điện thoại có chữ "Vai trò demo" và logo bị xuống dòng | Chỉ còn biểu tượng; nhãn vai trò vẫn đọc được với trình đọc màn hình |
| Phê duyệt có hai câu cùng nghĩa khi không có yêu cầu | Một thông báo; dòng đếm chỉ hiện khi có yêu cầu |

## 2. Đồng bộ trạng thái kế hoạch

**Nguyên nhân gốc (đã xác định bằng đọc mã và kiểm thử trình duyệt).**

- `POST …/plans/{id}/execute` chờ lệnh tới trạng thái cuối trong một khoảng thời gian. Nếu thiết bị xác nhận sau đó, bản ghi kế hoạch vẫn ghi bước là `stopped`.
- Lệnh do kế hoạch tạo ra không do trình duyệt này gửi, nên không nằm trong danh sách lệnh mà polling REST theo dõi. Khi realtime không hoạt động, không có gì cập nhật bước.

**Cách sửa (chỉ frontend).**

- `HomeProvider.trackCommands` nạp bản ghi các lệnh của kế hoạch qua `GET …/commands/{id}` một lần, rồi polling có giới hạn (2 giây, tối đa 60 lần, như trước) theo dõi tới trạng thái cuối.
- Thẻ kế hoạch đếm từng bước theo bản ghi lệnh (`planProgress`). Bước "Đã xong, đã xác minh" chỉ khi lệnh `succeeded` **và** có `verification` từ máy chủ. Lệnh `succeeded` không kèm bằng chứng hiện "Chưa xác minh".
- Tiêu đề và tổng kết ("2/3 bước đã xác minh; 1 bước chưa xác minh.") tính lại từ các bước đã đối chiếu.
- Không suy ra thành công từ trạng thái thiết bị hay từ việc HTTP trả 202. Backend không đổi, bằng chứng xác minh không bị yếu đi.

**Kiểm chứng trên trình duyệt (trễ hoàn tất, REST polling).** Kịch bản giả lập phản hồi REST của `execute` và `commands/{id}` (lệnh trả `dispatched` hai lần rồi `succeeded` kèm `correlated`). Thiết bị thật không bị thay đổi.

| Thời điểm | Tiêu đề thẻ | Bước | Tổng kết |
|---|---|---|---|
| Ngay sau khi bấm "Thực hiện" (+1 s) | Đang thực hiện… | Đang thực hiện… | 0/1 bước đã xác minh; 1 bước đang thực hiện. |
| Sau ba lần polling (+8 s) | Đã chạy xong | Đã xong, đã xác minh (có "Chi tiết") | 1/1 bước đã xác minh. |

Ảnh: `assets/consumer-ux/after/desktop/` (trạng thái cuối trong bộ trợ lý) và `after/mobile/05_tro_ly.jpg`.

**Realtime.** Trên `https://localhost:8443` (môi trường staging, WebSocket `wss`), badge kết nối hiển thị "Trực tiếp". Kịch bản trễ hoàn tất ở trên không chứng minh đường realtime, vì lệnh giả không được phát qua WebSocket. Đường realtime được kiểm chứng ở mức kết nối và qua test đơn vị của bộ rút gọn trạng thái.

## 3. Kiểm thử đã chạy

| Kiểm thử | Kết quả |
|---|---|
| `vitest run` (toàn bộ frontend) | 22 tệp, **181 test đạt** |
| `tsc --noEmit` | Đạt |
| `npm run build` | Đạt (lần cuối sau mọi thay đổi mã) |
| Test đơn vị mới: đồng bộ bước theo lệnh, xác minh bắt buộc, tiến độ và tiêu đề kế hoạch | Đạt (trong `assistantPlan.test.ts`) |
| Test đơn vị mới: hạn mức cá nhân, phân biệt AI tắt có chủ đích với lỗi nhà cung cấp, cảnh báo | Đạt (`AssistantOverview.test.ts`) |
| Test cập nhật: bảng kiểm soát phân trang, bằng chứng trong phần mở rộng | Đạt (`GovernanceSections.test.tsx`) |

Không chạy bộ kiểm thử backend vì không đổi backend. Không chạy hồi quy đầy đủ cục bộ; CI của PR sẽ chạy.

## 4. Hoạt động AI: hai chế độ

**Chế độ tổng quan (mặc định, dành cho mọi ngày).** Gồm trạng thái trợ lý (bật/tắt), hạn mức còn lại của tài khoản hoặc phiên dùng thử, hai chỉ số (yêu cầu đã ghi nhận; kế hoạch đã chạy xong trên số đã lưu), và tối đa ba cảnh báo có điều kiện:

- AI tắt có chủ đích: thông tin, không phải lỗi.
- Nhà cung cấp lỗi (số lần lỗi lấy từ `provider_failure_count`): cảnh báo, nói rõ điều khiển thiết bị không bị ảnh hưởng.
- Hết lượt trong ngày: cảnh báo kèm thời điểm đặt lại.

**Chế độ chi tiết kỹ thuật (mở bằng "Xem chi tiết kỹ thuật").** Là màn hình riêng, có nút "← Tổng quan". Chỉ hiện nội dung của tab đang chọn:

| Tab | Nội dung |
|---|---|
| Tổng quan | Bảng hạn mức đầy đủ, sáu chỉ số, hoạt động theo ngày, kết quả kế hoạch |
| Mô hình | Nhà cung cấp, mô hình và token; định tuyến và guardrail; đánh giá chất lượng (G2) |
| Rủi ro | Sổ rủi ro và ma trận rủi ro dư |
| Kiểm soát | Bảng kiểm soát và bằng chứng (8 dòng đầu, "Hiện tất cả" cho phần còn lại); chính sách và phiên bản |
| Lịch sử | Bộ lọc, phân trang và chi tiết tương tác (không hiện nội dung hội thoại thô) |

Khoảng ngày áp dụng cho số liệu và lịch sử trong chế độ chi tiết. Không xóa số liệu, bằng chứng hay ranh giới phân quyền nào; chủ nhà vẫn là người duy nhất xem được.

**Đo chiều cao trang** (trình duyệt, nội dung đầy đủ):

| Màn hình | Máy tính 1440 × 900 | Điện thoại 390 × 844 |
|---|---|---|
| Trước: Quản trị AI (một trang dài) | 5837 px | 8 mục, không tách |
| Sau: Hoạt động AI (tổng quan) | 900 px (vừa một màn hình) | 844 px |
| Sau: Chi tiết · Tổng quan | 1209 px | 2042 px |
| Sau: Chi tiết · Mô hình | 1526 px | 2346 px |
| Sau: Chi tiết · Rủi ro | 1698 px | 2088 px |
| Sau: Chi tiết · Kiểm soát | 1314 px | 1759 px |
| Sau: Chi tiết · Lịch sử | 900 px (danh sách có khung cuộn riêng) | 1326 px |

## 5. Ảnh trước và sau

Thư mục: `docs/08_quality_assurance/assets/consumer-ux/`. "Trước" là nhánh `main` tại `a9ab0ea` (trước V5.0.5), chạy trên cơ sở dữ liệu seed riêng. "Sau" là nhánh này sau các thay đổi trên.

### Máy tính (1440 × 900)

| Màn hình | Trước | Sau |
|---|---|---|
| Tổng quan | ![](assets/consumer-ux/before/desktop/01_tong_quan.jpg) | ![](assets/consumer-ux/after/desktop/01_tong_quan.jpg) |
| Trợ lý | ![](assets/consumer-ux/before/desktop/05_tro_ly.jpg) | ![](assets/consumer-ux/after/desktop/05_tro_ly.jpg) |
| Phê duyệt | ![](assets/consumer-ux/before/desktop/06_phe_duyet.jpg) | ![](assets/consumer-ux/after/desktop/06_phe_duyet.jpg) |
| Lịch sử | ![](assets/consumer-ux/before/desktop/07_lich_su.jpg) | ![](assets/consumer-ux/after/desktop/07_lich_su.jpg) |
| AI: tổng quan | ![](assets/consumer-ux/before/desktop/08_quan_tri_ai.jpg) | ![](assets/consumer-ux/after/desktop/08_hoat_dong_ai.jpg) |
| AI: chi tiết (trước là một trang dài) | ![](assets/consumer-ux/before/desktop/09_quan_tri_ai_nang_cao.jpg) | ![](assets/consumer-ux/after/desktop/10_tab_mo_hinh.jpg) |

Thêm ảnh sau: `after/desktop/02_chi_tiet_thiet_bi.jpg` (drawer thiết bị), `03_phong.jpg`, `04_canh.jpg`, `09_tab_tong_quan.jpg`, `11_tab_rui_ro.jpg`, `12_tab_kiem_soat.jpg`, `13_tab_lich_su.jpg`.

### Điện thoại (390 × 844)

| Màn hình | Trước | Sau |
|---|---|---|
| Tổng quan | ![](assets/consumer-ux/before/mobile/01_tong_quan.jpg) | ![](assets/consumer-ux/after/mobile/01_tong_quan.jpg) |
| Thanh điều hướng | ![](assets/consumer-ux/before/mobile/02_thanh_dieu_huong.jpg) | ![](assets/consumer-ux/after/mobile/02_menu_them.jpg) |
| Trợ lý | ![](assets/consumer-ux/before/mobile/05_tro_ly.jpg) | ![](assets/consumer-ux/after/mobile/05_tro_ly.jpg) |
| Lịch sử | ![](assets/consumer-ux/before/mobile/07_lich_su.jpg) | ![](assets/consumer-ux/after/mobile/07_lich_su.jpg) |
| AI: tổng quan | ![](assets/consumer-ux/before/mobile/08_quan_tri_ai.jpg) | ![](assets/consumer-ux/after/mobile/08_hoat_dong_ai.jpg) |
| AI: chi tiết · Mô hình | — | ![](assets/consumer-ux/after/mobile/10_tab_mo_hinh.jpg) |

Thêm ảnh sau: `after/mobile/03_phong.jpg`, `04_canh.jpg`, `06_phe_duyet.jpg`, `09_tab_tong_quan.jpg`, `11_tab_rui_ro.jpg`, `12_tab_kiem_soat.jpg`, `13_tab_lich_su.jpg`.

## 6. Giới hạn còn lại

1. **Bảng nhiều cột trên điện thoại** (ma trận đánh giá, bảng hạn mức, bảng nhà cung cấp) vẫn cuộn ngang trong khung riêng. Chưa chuyển sang dạng thẻ; cần làm trong bản sau nếu muốn đọc trọn trên điện thoại.
2. **Tiêu đề kế hoạch trong lịch sử** (`PLAN_STATUS_LABEL`, "Đã chạy xong" của bản ghi kế hoạch) vẫn lấy từ bản ghi lúc chạy xong ở một số màn hình khác. Thẻ trợ lý đã đối chiếu, nhưng sửa triệt để cần backend ghi lại kết quả bước khi lệnh hoàn tất. Đây là việc riêng.
3. **Trễ hoàn tất kiểm chứng bằng phản hồi REST giả** trong trình duyệt, không phải thiết bị trễ thật. Thời gian chờ thật của backend (`wait_until_terminal`) chưa được đo trong đợt này.
4. **Realtime** được kết nối trên HTTPS staging, nhưng kịch bản trễ không đi qua WebSocket.
5. **Bảng chỉ số trong chi tiết** vẫn dày. Đây là lớp dữ liệu đầy đủ theo yêu cầu giữ mọi số liệu; chưa rút gọn thêm.
6. **Ảnh "trước" điện thoại** chụp trên cơ sở dữ liệu seed riêng, nên số liệu có thể khác ảnh "sau" dù bố cục so sánh được.
7. Hạn mức AI của môi trường kiểm chứng ở trạng thái tắt có chủ đích, nên không có lần gọi nhà cung cấp nào trong đợt này. Không có số liệu token thật.

## 7. Dọn dẹp

Dừng máy chủ kiểm chứng (cổng 8443 và 8444) và cụm PostgreSQL thử nghiệm 55432 do phiên này khởi động. Không xóa cơ sở dữ liệu có dữ liệu thật. Worktree tạm của bản "trước" được gỡ sau khi tháo liên kết `node_modules`. Đèn phòng ngủ trong cơ sở dữ liệu cục bộ đã được tắt lại trước đó; kế hoạch "Đèn trần phòng khách" trong kịch bản trễ là phản hồi giả, không tạo lệnh thật trên thiết bị.

## 8. Sửa lần cuối (kiểm tra đúng hạn mức và trạng thái AI)

- **Hạn mức trợ lý** trong tổng quan lấy từ `GET …/ai-quota` (`today.remaining`, `today.limit`), là hạn mức của chính người đang xem. Số liệu nhóm dùng chung (`/ai-quota/summary`) chỉ còn trong chi tiết kỹ thuật.
- **AI nâng cao chưa bật** không còn được gọi là "trợ lý đang tắt". Trợ lý vẫn sẵn sàng; chỉ yêu cầu phức tạp chưa được gửi tới nhà cung cấp. Nhãn cũ trong ô nhập và trong chi tiết đã đổi cùng nghĩa.
- **Tải lệnh của kế hoạch** có thử lại có giới hạn: tối đa 4 lần, chờ 1 s, 2 s, 4 s. Chỉ thử lại khi lỗi mạng, 429 hoặc 5xx; lỗi 4xx (ví dụ không phải lệnh của người này) không thử lại. Hẹn giờ bị hủy khi rời trang.
- **Trả lời thông tin** giữ các dòng chi tiết (ví dụ trạng thái từng thiết bị), đã khử trùng lặp và bỏ dòng trống. Metadata định tuyến và nhà cung cấp vẫn ẩn.
- **Kiểm thử:** `vitest` 22 tệp, 184 test đạt; `tsc --noEmit` và `npm run build` đạt. Không chạy hồi quy đầy đủ.
- **Giới hạn:** các chức năng trên được kiểm chứng bằng test đơn vị. Chưa chụp lại ảnh trình duyệt sau sửa lần cuối; bộ ảnh ở mục 5 là trạng thái trước các sửa này.
