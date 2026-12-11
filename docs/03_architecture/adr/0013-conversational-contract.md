# ADR 0013: Hợp đồng phản hồi hội thoại và định tuyến cho mô hình

- **Trạng thái:** 🟡 **Proposed**. Đã triển khai và kiểm thử cục bộ trên nhánh `feat/intelligent-home-agent` (commit `a463604` → `3a9b65d`). Chưa có đánh giá mô hình thật, chưa có kiểm thử trình duyệt, chưa merge.
- **Ngày:** 2026-12-10 · **Phiên bản:** V6 (đang phát triển) · **Liên quan:** [ADR 0012](0012-demo-visitor-group.md), [AI_ACCESS_AND_QUOTA](../../06_ai_engineering/AI_ACCESS_AND_QUOTA.md), [SECURITY_AND_SAFETY](../../09_security_and_governance/SECURITY_AND_SAFETY.md), [V6 verification](../../08_quality_assurance/V6_CONVERSATIONAL_VERIFICATION.md)

## 1. Tóm tắt

Trợ lý trước V6 chỉ trả về kế hoạch thiết bị. Mọi nhu cầu chung (ngủ, về nhà, nóng, tiết kiệm điện) bị chặn bởi một bảng từ khóa cố định, nên mô hình không bao giờ được hỏi. ADR này quyết định: (a) bỏ bảng từ khóa khỏi đường mặc định; (b) mở rộng hợp đồng phản hồi của mô hình để trả lời, tư vấn, hỏi lại, gợi ý tương lai, hủy hoặc từ chối, ngoài kế hoạch; (c) giữ nguyên toàn bộ kiểm tra an toàn cho mọi hành động có thể chạy.

## 2. Bối cảnh (có dẫn chứng)

- `agent/router.py` có bảng `_GOALS` (bốn nhóm: tiết kiệm điện, ngủ, về nhà, nóng). Khi không có động từ hành động, yêu cầu bị chặn và trả về một gợi ý cố định. Bằng chứng: trên V5.0.5, "Tôi thấy nóng quá." không gọi mô hình (xem báo cáo V6, mục 4).
- `SYSTEM_PROMPT` cũ chỉ cho phép trạng thái `plan`, `clarify`, `unsupported`, `cancel`. Mô hình không thể trả lời tự nhiên hay tư vấn.
- Bản đánh giá 57 hội thoại (mục 4 của báo cáo V6) đo trực tiếp hai điểm này.

## 3. Phương án đã cân nhắc

| Phương án | Ưu điểm | Nhược điểm | Kết luận |
|---|---|---|---|
| A. Thêm từ khóa cho từng nhu cầu | Nhanh, dễ kiểm | Mỗi cách diễn đạt mới cần luật mới; trái yêu cầu V6 | Loại |
| B. Giữ luật cố định, thêm lớp phân loại bằng mô hình | Ít thay đổi | Thêm một lần gọi mô hình cho mỗi yêu cầu, tốn hạn mức miễn phí | Loại |
| C. Định tuyến xác định cho lệnh rõ ràng; mọi nhu cầu còn lại đi đến mô hình trong **một** lần gọi, với hợp đồng phản hồi có kiểm tra | Mô hình suy luận được; số lần gọi không tăng thêm | Mất gợi ý offline cho nhu cầu chung; chất lượng phụ thuộc mô hình | **Chọn** |

## 4. Quyết định

1. **Đường định tuyến.** Lệnh bật/tắt/chỉnh rõ ràng, câu hỏi trạng thái, hủy và chặn injection vẫn xác định, không gọi mô hình. Câu hỏi xin lời khuyên hoặc xin phép (`nên`, `có được không`, `thế nào`, `làm sao`, `có cần`, `ổn không`) và nhu cầu chung đi đến mô hình. Câu hỏi giá trị ("bao nhiêu") vẫn là câu hỏi trạng thái.
2. **Hợp đồng phản hồi.** Trạng thái: `plan` (kế hoạch có thể chạy, qua kiểm tra đầy đủ), `answer` (trả lời, giải thích trạng thái, tư vấn; không có bước), `advisory` (gợi ý cho lúc sau; bước chỉ để xem, không chạy được), `clarify` (hỏi lại), `unsupported`, `cancel`. Bất biến: câu trả lời và gợi ý phải có nội dung; `answer` luôn bị bỏ các bước; phản hồi sai định dạng là `invalid_output` và không chạy gì.
3. **Không tin phản hồi của mô hình như bằng chứng thiết bị.** Kế hoạch từ mô hình đi qua cùng chính sách, phân quyền, xác nhận và duyệt bằng digest như kế hoạch từ luật. Chỉ kế hoạch có thể chạy mới được lưu.
4. **Ngữ cảnh nhà.** Gửi kèm đồng hồ địa phương (`Asia/Ho_Chi_Minh`) và trạng thái tươi, cũ hoặc chưa rõ cho từng khả năng. Nhu cầu chung không lọc theo loại thiết bị hay ngữ cảnh cũ; thiết bị được một phòng hoặc một loại nêu ra được giữ (phép HOẶC).
5. **Gợi ý offline bị giảm.** Khi tắt AI, nhu cầu chung trả về thông báo "AI nâng cao chưa bật" thay vì gợi ý xác định. Đây là đánh đổi có chủ đích.

## 5. Hệ quả

- Số lần gọi mô hình tăng trên bộ đánh giá (mocked): 10 → 32 lần cho 57 hội thoại. Chi phí thật trên hạn mức miễn phí chưa đo được.
- Hàm `_goal` và `_refine_goal` vẫn còn để tiếp tục ngữ cảnh goal đã ký trước đó; đường mới không tạo ngữ cảnh goal.
- Không có thay đổi schema hay migration trong V6 tính đến commit `3a9b65d`.
- Điều khiển trực tiếp (`POST /commands`) chưa bỏ qua thiết bị đã đúng trạng thái (xem báo cáo V6, mục 6).

## 6. Khi nào xem lại

- Sau khi có đánh giá mô hình thật (cần khóa được ủy quyền, ngân sách tối đa 12 yêu cầu cho đợt đầu).
- Nếu chất lượng trả lời thật cho thấy mô hình bỏ sót an toàn hoặc bịa dữ liệu.
- Nếu quyết định điều khiển trực tiếp đổi (mục 6 của báo cáo V6).
