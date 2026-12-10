# Smart Home Future: giao diện web desktop

> **Wireframe v1 (phạm vi 2D cũ).** Hướng hiện tại là 3D-first: xem wireframe v2 và tiêu chuẩn giao diện ở
> [VISUAL_DESIGN_STANDARD.md](../VISUAL_DESIGN_STANDARD.md). Hành vi Trợ lý (kế hoạch, Chạy, nhãn trạng thái) vẫn áp dụng.

**Trả lời câu hỏi:** người dùng thấy gì và bấm gì ở bốn màn của bản web đầu tiên. Hành vi phía sau mỗi màn ở
[Phạm vi và hành vi](../../02_product_and_ba/product/scope.md).

Bốn wireframe khổ 1280 × 800, cùng thanh trên, kiểu chữ và nhãn trạng thái. Đây là **thiết kế mục tiêu**, chưa phải giao
diện đã triển khai. Mặt bằng và hình phòng do dự án tự vẽ.

```mermaid
flowchart LR
    A["Cả nhà"] --> B["Chọn phòng"] --> C["Gửi yêu cầu"] --> D["Xem kế hoạch"] --> E["Xem kết quả"] --> F["Lưu sở thích"]
```

## Nhãn trạng thái dùng chung

| Nhãn | Nghĩa | Hình trên ảnh phòng |
|---|---|---|
| **✓ Đã xác minh** | Thiết bị đã báo lại đúng lệnh | Viền xanh lá, hình đã đổi |
| **… Đang chờ** | Đã gửi lệnh, chưa có phản hồi | Viền cam nét đứt, hình chưa đổi |
| **! Không xác minh được** | Hết thời gian chờ | Viền đỏ, hình giữ giá trị xác minh gần nhất |
| **Chưa chạy** | Bước sau một bước lỗi | Chỉ có trong danh sách kết quả |

Nhãn luôn có chữ và ký hiệu, không chỉ dựa vào màu.

## 1. Cả căn nhà

![Sơ đồ 2D nhìn từ trên xuống: Phòng khách đang trỏ chuột ghi Đèn bật, Rèm mở, 28 độ; Phòng ngủ ghi Đèn tắt, chỉ xem. Trợ lý ở ngữ cảnh Cả nhà hỏi lại phòng nào khi người dùng gõ Tắt đèn](../assets/ui/01-ca-nha.svg)

[Mở SVG](../assets/ui/01-ca-nha.svg)

- Hai phòng bấm được; viền xanh khi trỏ chuột. Thẻ mỗi phòng chỉ có tên, tóm tắt trạng thái và một chấm tín hiệu, đủ để biết
  có cần mở xem không.
- Bảng Trợ lý luôn có ở bên phải, ngữ cảnh "Cả nhà". Câu "Tắt đèn" khớp cả hai phòng nên Trợ lý hỏi lại bằng nút; chưa thiết
  bị nào đổi.
- Micro hiện mờ, nhãn "Giọng nói: mốc sau".

## 2. Phòng khách

![Hình phòng khách có đèn trần, rèm cửa sổ, điều hòa với điểm bấm đánh số; đèn Đã xác minh, rèm Đang chờ, điều hòa Không xác minh được; bảng thiết bị bên phải có nút điều khiển](../assets/ui/02-phong-khach.svg)

[Mở SVG](../assets/ui/02-phong-khach.svg)

- Mỗi thiết bị có **điểm bấm đánh số trên hình** và **thẻ cùng số ở bảng bên phải**; hai cách điều khiển cho cùng kết quả.
- Hình minh họa đủ ba trạng thái: đèn đã xác minh, rèm đang chờ lệnh Đóng (hình vẫn vẽ rèm mở), điều hòa không xác minh được
  (hình vẫn hiện 28°, thẻ ghi "Lệnh 26°C chưa có phản hồi" và nút Thử lại).
- "← Cả nhà" quay lại sơ đồ.

## 3. Trợ lý theo phòng

![Người dùng ở Phòng khách gõ Chuẩn bị xem phim; kế hoạch ba bước có nút Chạy và Sửa; ba thiết bị được viền xanh trên hình; kết quả 2/3 bước đã xác minh, điều hòa không xác minh được](../assets/ui/03-tro-ly-theo-phong.svg)

[Mở SVG](../assets/ui/03-tro-ly-theo-phong.svg)

- Ngữ cảnh "Phòng khách" lấy từ phòng đang mở và hiện trên đầu khung chat.
- Kế hoạch hiện trước, chưa thiết bị nào đổi cho tới khi bấm **Chạy**. Ba thiết bị bị tác động được viền xanh và đánh số trên
  hình, trùng số với các bước.
- Kết quả từng bước: đèn và rèm đã xác minh, hình đổi theo; điều hòa không phản hồi nên giữ 28°. Trợ lý nói rõ đây là bước
  cuối, không còn bước nào chưa chạy, và đưa **Thử lại điều hòa** hoặc **Để vậy**.
- Khi đang ở trang Cả nhà và câu khớp nhiều phòng, Trợ lý hỏi lại trước (màn 1).

## 4. Sở thích

![Người dùng gõ Lần sau để 27 độ; hai lựa chọn Chỉ lần này và Lưu cho chế độ xem phim, lựa chọn lưu được chọn; bảng Sở thích đã lưu ghi Bạn, Phòng khách, Xem phim, điều hòa 27 độ, có Sửa và Xóa; xem trước lần sau đề xuất 27 độ](../assets/ui/04-so-thich.svg)

[Mở SVG](../assets/ui/04-so-thich.svg)

- "Lần sau để 27 độ" mở câu hỏi với hai lựa chọn: **Chỉ lần này** (đặt 27°C ngay, không lưu) và **Lưu cho chế độ xem phim**.
- Sau khi lưu, lần này điều hòa vẫn 26°C; nút "Đổi luôn 27°C" để người dùng tự quyết.
- Thẻ sở thích ghi rõ **người dùng, phòng, sinh hoạt**, giá trị và nguồn. Có **Sửa** (tăng/giảm, Lưu/Hủy) và **Xóa** (hỏi lại).
- Ô "Lần sau, ở Phòng khách" cho thấy giá trị lưu được dùng ở đâu: kế hoạch xem phim đề xuất 27°C với nhãn "Theo sở thích",
  người dùng vẫn bấm Chạy.

## Kiểm tra đã làm

- Render cả bốn SVG bằng Chrome headless ở 1280 × 800: chữ tiếng Việt hiển thị đủ dấu, không chữ nào bị cắt hay đè lên nhau.
- Mỗi SVG có `title`, `desc` và `lang="vi"` cho trình đọc màn hình.

## V5.0.3: trợ lý dạng trò chuyện và trung tâm phê duyệt

**Trang Trợ lý** hoạt động như một ứng dụng trò chuyện:
- Khung trò chuyện cao vừa vùng nhìn thấy (`useViewportFill`, theo `visualViewport` để tránh bàn phím ảo và vùng an toàn). Chỉ danh sách tin nhắn cuộn; khung soạn tin luôn ở đáy, trên thanh điều hướng dưới của di động.
- Có tin mới thì tự cuộn xuống nếu người dùng đang ở gần cuối (trong 96 px). Nếu đang đọc tin cũ thì giữ nguyên vị trí và hiện nút "Tin nhắn mới" / "Tin nhắn mới nhất".
- Gợi ý chỉ hiện khi cuộc trò chuyện còn trống. Ô nhập tự giãn tới 160 px, cỡ chữ 16 px để iOS không phóng to.
- Enter để gửi, Shift+Enter để xuống dòng. Khi đang chờ trả lời, nút gửi bị khóa để tránh gửi trùng.
- Hạn mức AI là một dòng nhỏ dưới khung soạn tin. Nút "Cuộc trò chuyện mới" ở đầu trang.
- Thẻ kế hoạch có một nút chính "Xác nhận và thực hiện" và nút phụ "Hủy kế hoạch". Kế hoạch bị thay thế ghi "Đã thay bằng yêu cầu mới".

**Trung tâm "Phê duyệt"** là mục điều hướng riêng, chỉ hiện với chủ nhà, có huy hiệu số yêu cầu đang chờ. Mỗi thẻ ghi:
- người yêu cầu;
- thiết bị và phòng;
- thao tác và giá trị;
- lý do cần xác nhận và mức rủi ro;
- thời điểm yêu cầu, hạn và thời gian còn lại.

Phê duyệt hay từ chối đều qua hộp thoại xác nhận. Trang có trạng thái đang tải, trống, lỗi và thông báo khi yêu cầu vừa hết hạn hoặc đã được xử lý ở nơi khác (`409`). Danh sách làm mới theo sự kiện realtime của lệnh, khi nạp lại và mỗi 30 giây. Trang Lịch sử không còn nút duyệt, chỉ có liên kết "Mở Phê duyệt".

**Kiểm tra:** `web/qa/v5-0-3-chat-approvals.mjs` (25 kiểm tra, desktop 1440×900 và di động 390×844). Ảnh: [V5_0_3_CONVERSATION_APPROVAL_VERIFICATION.md](../../08_quality_assurance/V5_0_3_CONVERSATION_APPROVAL_VERIFICATION.md#3-ảnh-chụp).

### V5.0.3 phần hai: thẻ gợi ý, câu trả lời trạng thái và nhãn định tuyến

| Loại trả lời | Cách hiển thị | Nút thực hiện |
|---|---|---|
| Kế hoạch do quy tắc tạo | Thẻ kế hoạch như cũ, thêm nhãn "Không dùng lượt AI" | Có ("Xác nhận và thực hiện") |
| Đề xuất theo mục tiêu ("Tôi thấy nóng quá") | Nhãn "Đề xuất theo nhu cầu", dòng giải thích lý do chọn phòng | Có, nếu policy cho phép |
| Gợi ý cho sau ("Tối nay 7h tôi về") | Tiêu đề "Gợi ý cho sau, chưa thực hiện"; nhãn thời điểm kèm "Chưa hẹn giờ, không tự thực hiện"; từng bước ghi "Sẽ kiểm tra lại khi thực hiện" | Không |
| Trả lời trạng thái | Tiêu đề "Trạng thái hiện tại", mỗi thiết bị một dòng | Không |
| Gửi quá nhanh | Tiêu đề "Gửi quá nhanh"; khung soạn tin tạm khóa tới hết thời gian chờ | Không |

Trang gửi lại `context` và `context_token` của câu trả lời gần nhất; "Cuộc trò chuyện mới" xóa cả hai. Ảnh 12–16 trong [hồ sơ kiểm chứng](../../08_quality_assurance/V5_0_3_CONVERSATION_APPROVAL_VERIFICATION.md#5-phần-hai-định-tuyến-lai-ngữ-cảnh-có-cấu-trúc-và-guardrail-2026-12-10).

