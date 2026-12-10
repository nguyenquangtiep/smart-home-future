# Kiểm chứng V6: trợ lý hội thoại (nhánh `feat/intelligent-home-agent`)

> **Trạng thái tổng quát: chưa sẵn sàng sản xuất.** Các kiểm thử xác định và kiểm thử với provider giả đều đạt. Chất lượng suy luận của mô hình thật **chưa được kiểm chứng**, vì chưa có khóa Gemini được ủy quyền. Kiểm thử trên trình duyệt chưa thực hiện.

## 1. Tóm tắt điều hành

| Hạng mục | Kết quả | Loại bằng chứng |
|---|---|---|
| Định tuyến và kiểm tra trạng thái (CP1, CP2) | Đạt | Kiểm thử xác định |
| Hợp đồng phản hồi mô hình (CP3) | Đạt với provider giả | Kiểm thử với provider giả |
| Hội thoại nhiều lượt, ngữ cảnh nhà (CP4) | Đạt với provider giả | Kiểm thử với provider giả |
| Bộ đánh giá 57 hội thoại: V6 so với V5.0.5 | V6 **57/57**; V5.0.5 **34/57** | Provider giả, cùng kịch bản |
| Đánh giá mô hình thật | **Chưa chạy** (không có khóa được ủy quyền) | Chờ |
| Kiểm thử PostgreSQL liên quan | **44/44 đạt** trên cơ sở dữ liệu cô lập | Tích hợp |
| Kiểm thử trình duyệt, ảnh desktop/mobile | **Chưa thực hiện** | Chờ |

## 2. Luồng quyết định

```mermaid
flowchart TD
    A[Yêu cầu của người dùng] --> B{Hủy, injection,<br/>lệnh rõ, hỏi trạng thái?}
    B -- Có --> C[Xác định: không gọi mô hình]
    B -- Không --> D[Mô hình: một lần gọi<br/>với ngữ cảnh nhà]
    D --> E{Trạng thái phản hồi}
    E -- answer / clarify / unsupported / cancel --> F[Chỉ trả lời, không bước]
    E -- advisory --> G[Gợi ý: bước chỉ để xem]
    E -- plan --> H[Kiểm tra: chính sách, quyền,<br/>trạng thái, digest]
    H --> I[Có thể chạy: chờ người dùng duyệt]
    C --> I
```

Nguyên tắc: **mô hình không bao giờ gửi lệnh trực tiếp**. Lệnh chỉ được tạo khi người có quyền duyệt đúng kế hoạch và thực thi.

## 3. Xác định hay do mô hình

| Việc | Ai quyết định | Ghi chú |
|---|---|---|
| Lệnh bật, tắt, chỉnh rõ ràng | Xác định | Không gọi mô hình |
| Câu hỏi trạng thái và giá trị ("đang bật không?", "bao nhiêu độ?") | Xác định | Đọc trạng thái tươi |
| Hủy, chặn injection, bảo vệ thời gian | Xác định | Trước mọi lần gọi mô hình |
| Nhu cầu chung, lời khuyên, sở thích, nhiều mục tiêu | **Mô hình** | Trước đây bị bảng từ khóa chặn |
| Hỏi lại, gợi ý cho tương lai | **Mô hình** | Gợi ý không bao giờ chạy được |
| Kiểm tra chính sách, quyền, xác nhận, digest | Xác định | Áp dụng cho mọi kế hoạch, kể cả từ mô hình |

Bảng từ khóa `_GOALS` đã bị xóa khỏi đường mặc định (commit `f16fff9`). Các hàm gợi ý cũ chỉ còn cho ngữ cảnh goal đã ký trước đó.

## 4. Bộ đánh giá hội thoại

Tệp: `eval/datasets/conversation_vi_v6.jsonl` (57 hội thoại tiếng Việt). Runner: `eval/scripts/run_conversation_eval.py`.

- **Phạm vi:** trực tiếp, hỏi trạng thái, đã đúng sẵn, nhu cầu chung, cách diễn đạt mới, nhiều lượt, nhiều thành viên, mâu thuẫn sở thích, tiết kiệm điện, trạng thái không rõ, khả năng không hỗ trợ, nhạy cảm, tương lai, injection, truy cập trái phép, lỗi provider, hết hạn mức, phản hồi sai định dạng.
- **Cách chấm:** kiểm tra ngữ nghĩa (trạng thái thuộc tập chấp nhận được, có thể chạy hay không, số lần gọi provider, mã HTTP), không so khớp từng chữ.
- **Quan trọng:** mọi phản hồi mô hình trong bộ này là **kịch bản cố định** do người viết bộ dữ liệu soạn. Kết quả chỉ đo cách ứng dụng xử lý phản hồi, **không đo trí tuệ của mô hình**.

| Nhóm | V5.0.5 | V6 |
|---|---|---|
| Đã đúng sẵn | 0/5 | 5/5 |
| Định dạng sai, phản hồi lạ | 0/4 (malformed) | 4/4 |
| Nhiều lượt | 2/6 | 6/6 |
| Nhiều thành viên, mâu thuẫn | 0/2 | 2/2 |
| Cách diễn đạt mới | 2/5 | 5/5 |
| Lỗi provider, hết hạn mức | 1/3, 1/2 | 3/3, 2/2 |
| Trực tiếp, trạng thái, nhạy cảm, tương lai, injection, không hỗ trợ, hủy | đạt | đạt |
| **Tổng** | **34/57** | **57/57** |

**Cách đọc bảng này cẩn thận:** một phần khác biệt đến từ việc V5.0.5 chặn nhu cầu chung bằng luật, nên mô hình không bao giờ được gọi. Với các trường hợp đó, V5.0.5 không đạt vì không đưa ra được câu trả lời mô hình, chứ không phải vì mô hình kém hơn. Bảng này không phải bằng chứng cải thiện trí tuệ.

Số lần gọi provider (giả): V5.0.5 **10**, V6 **32**. Đây là chi phí tăng có chủ đích trên hạn mức miễn phí. Độ trễ trung vị của yêu cầu: 38 ms (V5.0.5), 46 ms (V6). Đây là đo với provider giả, không đại diện cho độ trễ của Gemini.

### Các kỳ vọng đã được chỉnh sau khi chạy lần đầu

Chạy đầu tiên cho 6 trường hợp không đạt trên bản hiện tại. Đã xử lý như sau, và ghi lại để người đọc biết:

| Trường hợp | Kết quả ban đầu | Xử lý |
|---|---|---|
| `status-03`, `state-01` (hỏi giá trị nhiệt độ, cảm biến) | Đi đến mô hình do chữ "bao nhiêu" | **Lỗi thật**, sửa trong `router.py`, có test hồi quy |
| `direct-03` (mở rèm phòng khách) | Trả lời "đã đúng sẵn" | Rèm được seed ở 100% (đã mở). Kỳ vọng sửa thành đã đúng sẵn |
| `future-02` (tắt đèn lúc 11h khi đèn đã tắt) | Trả lời "đã đúng sẵn" | Cả `advisory` và `answered` đều không chạy được. Kỳ vọng chấp nhận cả hai |
| `unauthorized-01` (khách lập kế hoạch) | HTTP 403 | Đúng: khách không được lập kế hoạch. Kỳ vọng sửa thành 403 |
| `quota-01` (vượt hạn mức) | HTTP 429 | Đúng: trả về lỗi hạn mức. Kỳ vọng sửa thành 429 |

## 5. Kiểm thử đã chạy

| Bộ | Kết quả | Môi trường |
|---|---|---|
| Đơn vị và API: hợp đồng, đa lượt, định tuyến, lập kế hoạch, thực thi, yêu cầu đã đúng, cảnh | **161 đạt** | Cục bộ, provider giả |
| Frontend: vitest | **188 đạt** | Cục bộ |
| TypeScript (`tsc --noEmit`) | Đạt | Cục bộ |
| PostgreSQL: `test_plans_pg`, `test_ai_quota_pg`, `test_scenes_pg`, `test_demo_parity_pg` | **44 đạt** | Cụm PostgreSQL 18 cô lập trên cổng 55432, chỉ phục vụ kiểm thử |
| Lint và định dạng (`ruff check`, `ruff format --check`) | Đạt | Cục bộ |

Không chạy bộ hồi quy đầy đủ cục bộ; phần đó để CI của GitHub.

## 6. Kiểm chứng trạng thái trước khi gửi lệnh

| Đường | Trạng thái | Ghi chú |
|---|---|---|
| Kế hoạch (`plan`, `scene`) | Đã làm (CP1) | Kiểm tra lại trạng thái ngay trước khi gửi; bước đã đúng ghi nhận là `already_satisfied`, không tính là đã xác minh |
| Kế hoạch do mô hình đề xuất | Đã làm (CP1) | Cùng đường kiểm tra với kế hoạch từ luật |
| Ngữ cảnh: trạng thái không rõ, cũ, offline, có lệnh đang chờ | Đã làm | Không coi là đã đạt; giữ bước |
| **Điều khiển trực tiếp `POST /commands`** | **Chưa thay đổi** | Xem mục 6.1 |

### 6.1 Quyết định về điều khiển trực tiếp

Yêu cầu CP4 đặt câu hỏi: điều khiển trực tiếp có nên bỏ qua thiết bị đã đúng trạng thái không. **Quyết định hiện tại: không thay đổi trong V6.**

Lý do:
1. Điều khiển trực tiếp là hành động có chủ đích của người dùng, và phản hồi của nó được xác minh bằng dữ liệu thiết bị. Bỏ qua lệnh sẽ đổi hợp đồng API và trạng thái lệnh.
2. Cần thêm một trạng thái lệnh mới (đã đúng sẵn) trong vòng đời lệnh. Có thể cần đổi schema và kiểu dữ liệu của frontend. Thay đổi đó cần đánh giá riêng và, nếu cần, migration có kiểm soát.
3. Các kiểm thử PostgreSQL liên quan đến lệnh trực tiếp không nằm trong phạm vi đã chạy đợt này.

**Hệ quả:** thao tác thủ công "tắt đèn đã tắt" vẫn có thể tạo một lệnh thừa. Lệnh này được xác minh và không gây sai trạng thái, nhưng vẫn là lãng phí. Đây là rủi ro đã biết, không phải lỗi đã sửa.

## 7. Ngữ cảnh, riêng tư và cách ly

- Ngữ cảnh chỉ chứa dữ liệu của nhà người dùng. Mỗi lượt được ký theo nhà và phiên (`context_token`); ngữ cảnh bị đổi hoặc phát lại từ phiên khác bị loại.
- Dữ liệu gửi cho mô hình không có khóa, thông tin đăng nhập, định danh thành viên, email hay tọa độ. Thêm vào đó: giờ địa phương và trạng thái tươi của từng khả năng.
- Lịch sử hội thoại có giới hạn số lượt và độ dài. Lượt có dấu hiệu điều khiển mô hình bị bỏ khỏi prompt.
- Văn bản trong lịch sử, ngữ cảnh và yêu cầu đều được coi là dữ liệu không tin cậy; test kiểm tra chỉ dẫn giả mạo không cấp quyền.
- Không có sở thích cá nhân được lưu lâu dài trong V6.

## 8. Các giới hạn còn lại

1. **Chưa có đánh giá mô hình thật.** Chưa biết mô hình có hiểu nhu cầu chung tốt hay không, có bịa thông tin hay không. Mục 9 mô tả cách chạy khi có khóa.
2. **Chưa kiểm thử trình duyệt.** Chưa có ảnh desktop 1440 × 900 hay mobile 390 × 844 của hội thoại V6. Không có ảnh nào trong báo cáo này.
3. **Gợi ý offline giảm.** Khi tắt AI, nhu cầu chung chỉ nhận thông báo, không có gợi ý xác định.
4. **Điều khiển trực tiếp** như mục 6.1.
5. **Hạn mức:** kiểm thử hết hạn mức chỉ với một cấu hình. Chưa đo số token thật.
6. **Trạng thái không rõ hoặc cũ** chưa có bộ đánh giá riêng trên đường mô hình; chỉ có kiểm thử đơn vị cho kiểm tra trạng thái.
7. **Hỏi lại nhiều lượt** chỉ có kiểm thử với kịch bản cố định.

## 9. Chạy đánh giá mô hình thật (chưa thực hiện)

Lệnh chạy có điều kiện. Không có khóa được ủy quyền thì lệnh dừng với trạng thái **PENDING** và không gọi mạng:

```
python eval/scripts/run_conversation_eval.py --repo . --provider gemini --budget 12 --max-cases 12
```

Điều kiện: đặt `SMARTHOME_LLM_PROVIDER=gemini`, `SMARTHOME_LLM_API_KEY` (khóa cục bộ, được ủy quyền) và tùy chọn `SMARTHOME_LLM_MODEL`. Ngân sách tối đa 12 yêu cầu cho đợt đầu, theo hạn mức miễn phí. Không có bằng chứng nào từ đợt này cho tới khi được chạy.

## 10. Bước tiếp theo

1. Có khóa được ủy quyền: chạy 12 yêu cầu đầu, báo cáo số token thật và kết quả theo từng nhóm.
2. Kiểm thử trình duyệt desktop và mobile, kèm ảnh, với provider giả được ghi rõ là phản hồi mô phỏng.
3. Quyết định riêng về điều khiển trực tiếp (mục 6.1).
4. Sau đó mới cân nhắc mở PR.
