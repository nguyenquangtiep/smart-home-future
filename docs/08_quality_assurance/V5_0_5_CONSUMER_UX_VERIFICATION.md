# Kiểm chứng V5.0.5: tinh gọn giao diện tiêu dùng

> **Tóm tắt.** V5.0.5 làm giao diện bớt chữ và bớt nhiễu cho người dùng gia đình. Nhãn trạng thái lệnh được sửa để "Đang thực hiện…" không bị hiểu là "chờ xác nhận". Thẻ kế hoạch của trợ lý không còn hiển thị trạng thái cũ sau khi thiết bị đã xác nhận. Điều hướng được chia thành mục thường dùng và mục phụ. Trang Quản trị AI trở thành "Hoạt động AI" với tầng tổng quan và khối "Chi tiết nâng cao" đóng sẵn. Backend không đổi. Không gọi Gemini thật, không truy cập production.
>
> Môi trường kiểm chứng: nhà mô phỏng giả lập, PostgreSQL cục bộ cách ly (`smarthome_ux`), máy chủ chạy ở chế độ `staging` trên `http://localhost:8080`. Ngày: 2026-12-10, nhánh `feat/consumer-ux-refinement` tách từ `main` `a9ab0ea`.

## 1. Các thay đổi chính

| Vấn đề trước V5.0.5 | Cách sửa |
|---|---|
| `dispatched` hiển thị "Đã gửi, chờ xác nhận", gợi ý có người phải xác nhận | Nhãn "Đang thực hiện…"; chỉ `awaiting_confirmation` là "Chờ phê duyệt" |
| `succeeded` hiển thị "Đã xong" | "Thành công" (đã xác minh) |
| Thẻ kế hoạch có nhãn "Đề xuất theo nhu cầu", "Không dùng lượt AI" | Bỏ hai nhãn; chỉ giữ "Chỉ là gợi ý" cho tư vấn tương lai |
| Nút "Xác nhận và thực hiện" ở trạng thái chờ | Nút chính "Thực hiện"; hộp thoại xác nhận nhạy cảm vẫn còn |
| Bước kế hoạch kẹt ở "Chưa xác minh" dù thiết bị đã xác nhận sau đó | `stepDisplay` đọc trạng thái lệnh trực tiếp (đã xác minh) trước ảnh chụp kế hoạch |
| Trang trợ lý có tiêu đề lặp và đoạn giải thích thừa | Một câu mô tả; bỏ đoạn giải thích trong phần gợi ý trống |
| Lịch sử và Quản trị AI ngang hàng với mục hằng ngày | Mục phụ sau vạch phân cách (máy tính) hoặc sau nút "Thêm" (điện thoại) |
| "Quản trị AI" toàn bộ số liệu mở sẵn | "Hoạt động AI": hạn mức và chỉ số ở trên; chi tiết nâng cao đóng sẵn |
| Yêu cầu mở khóa: "Đã gửi yêu cầu tới chủ nhà. Lệnh chỉ được thực hiện…" | "Đã gửi yêu cầu. Chủ nhà sẽ phê duyệt trong mục Phê duyệt." |

## 2. Lỗi đồng bộ trạng thái đã xác định

**Nguyên nhân gốc (đọc mã).** Thẻ kế hoạch lấy trạng thái bước từ `stored.results`, là ảnh chụp ghi khi `execute` trả về. Backend chờ lệnh đạt trạng thái cuối trong một khoảng thời gian (`wait_until_terminal`). Nếu thiết bị xác nhận sau khoảng đó, bước vẫn ghi `stopped` với lý do chưa xác minh, và backend không ghi lại kết quả bước. Giao diện cũng không tải lại kế hoạch sau khi lệnh hoàn tất. Kết quả: thẻ kẹt ở "Chưa xác minh" dù lệnh đã thành công.

**Cách sửa.** Frontend đọc trạng thái lệnh từ nguồn realtime/polling đã được xác minh (`HomeProvider.commands`). Khi lệnh `succeeded` kèm bằng chứng xác minh, bước hiển thị "Đã xong, đã xác minh". Khi lệnh còn đang thực hiện, bước hiển thị "Đang thực hiện…". Backend không đổi và việc xác minh không bị yếu đi. Quy tắc này có test đơn vị trong `assistantPlan.test.ts`.

**Giới hạn đã biết.** Tiêu đề kế hoạch ("Đã chạy xong", "Chưa xác minh") vẫn lấy từ bản ghi kế hoạch, nên không tự cập nhật khi lệnh về sau. Cần sửa ở backend (ghi lại kết quả bước khi lệnh hoàn tất), là việc riêng.

**Realtime trên máy kiểm chứng.** Badge kết nối hiển thị "Mất kết nối trực tiếp" suốt phiên kiểm tra. Nguyên nhân: backend chỉ chấp nhận WebSocket với origin `https` và `wss` ngoài môi trường `local`/`test`, và máy kiểm chứng dùng `http://localhost`. Đây là hành vi thiết kế, không phải lỗi production. Vì vậy phần realtime chưa được kiểm chứng trực tiếp trong đợt này; đồng bộ chỉ được kiểm chứng qua polling REST và test đơn vị.

## 3. Kiểm thử đã chạy

| Kiểm thử | Kết quả |
|---|---|
| `vitest run` (toàn bộ frontend) | 21 tệp, **172 test đạt** |
| `tsc --noEmit` và `vite build` (`npm run build`) | Đạt |
| Test mới: hiển thị bước theo lệnh realtime (3 test) | Đạt |
| Test điều hướng: mục phụ, nút "Thêm" trên điện thoại, quyền chủ nhà (3 test) | Đạt |

Không chạy test backend vì không có thay đổi backend. Không chạy bộ kiểm thử hồi quy đầy đủ cục bộ; CI trên PR sẽ chạy.

## 4. Kiểm chứng trên trình duyệt (desktop 1440 × 900)

Ảnh lưu trong `docs/08_quality_assurance/assets/consumer-ux/`. Trước và sau chụp cùng dữ liệu tổng hợp.

### Tổng quan

| Trước | Sau |
|---|---|
| ![Tổng quan trước](assets/consumer-ux/before/01_tong_quan.jpg) | ![Tổng quan sau](assets/consumer-ux/after/01_tong_quan.jpg) |

Thanh điều hướng: mục hằng ngày ở trên, Lịch sử và Hoạt động AI nằm sau vạch phân cách. Nội dung tổng quan không đổi.

### Trợ lý

| Trước | Sau |
|---|---|
| ![Trợ lý trước](assets/consumer-ux/before/02_tro_ly.jpg) | ![Trợ lý sau](assets/consumer-ux/after/02_tro_ly.jpg) |

Tiêu đề không lặp; mô tả còn một câu; bỏ đoạn giải thích trong trạng thái trống.

### Quản trị AI → Hoạt động AI

| Trước | Sau |
|---|---|
| ![Quản trị AI trước](assets/consumer-ux/before/03_quan_tri_ai.jpg) | ![Hoạt động AI sau](assets/consumer-ux/after/03_hoat_dong_ai.jpg) |

Tầng tổng quan: hạn mức, cảnh báo nhà cung cấp, chỉ số. Phần còn lại (nhà cung cấp, định tuyến, đánh giá, rủi ro, bằng chứng, lịch sử) nằm trong "Chi tiết nâng cao" đóng sẵn. Không có số liệu hay bằng chứng nào bị xóa.

### Lịch sử

| Trước | Sau |
|---|---|
| ![Lịch sử trước](assets/consumer-ux/before/04_lich_su.jpg) | ![Lịch sử sau](assets/consumer-ux/after/04_lich_su.jpg) |

Cùng một lệnh đã xác minh: trước hiển thị "Đã xong", sau hiển thị "Thành công".

## 5. Chưa kiểm chứng và giới hạn còn lại

- **Điện thoại (390 × 844):** chưa có ảnh. Công cụ trình duyệt không đổi được khung nhìn thật. Nút "Thêm" và bảng mục phụ mới cần kiểm tra thủ công.
- **Realtime:** không kiểm chứng trực tiếp trên máy này (xem mục 2).
- **Tiêu đề kế hoạch** vẫn có thể cũ khi lệnh hoàn tất sau thời gian chờ (xem mục 2).
- **Số thẻ chỉ số trên "Hoạt động AI":** vẫn có sáu thẻ; mục tiêu "một số ít chỉ số" chưa đạt hoàn toàn.
- **Trang Phòng, Cảnh, Phê duyệt, 3D:** không đổi trong đợt này (không chụp lại). Phạm vi tinh gọn tập trung vào các màn hình đã nêu.
- **Chưa chạy Gemini thật** và không truy cập production (đúng yêu cầu).
