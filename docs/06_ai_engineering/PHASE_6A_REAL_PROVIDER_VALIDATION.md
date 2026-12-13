# Phase 6A: kiểm chứng nhà cung cấp LLM thật (runbook và trạng thái)

> **Tóm tắt điều hành.** Phase 6A đã được chấp nhận cục bộ ở mức hạ tầng và tích hợp giả lập. Tài liệu này chuẩn bị việc kiểm chứng với mô hình Gemini thật trên thiết bị mô phỏng: liệt kê biến môi trường cần thiết, mô tả bảy kịch bản có giới hạn, và ghi rõ các đảm bảo ngân sách thực sự được thi hành. **Trạng thái hiện tại: chưa chạy.** Không có khóa API nào được cấu hình trong phiên này, nên không có yêu cầu nào tới nhà cung cấp thật. Kiểm chứng tương thích với nhà cung cấp thật và chất lượng hiểu ngữ nghĩa vẫn là **yêu cầu mở**.

## 1. Trạng thái

| Hạng mục | Trạng thái |
|---|---|
| Hạ tầng gọi công cụ (hợp đồng, bộ công cụ, vòng lặp, tích hợp) | Triển khai cục bộ, kiểm thử giả lập đạt |
| Tương thích wire format với Gemini thật | **Chưa xác minh** (chỉ đối chiếu theo cấu trúc tài liệu) |
| Tương thích wire format với Anthropic thật | **Chưa xác minh** |
| Hiểu ngữ nghĩa tiếng Việt thật | **Chưa xác minh** |
| Chi phí và độ trễ thật | **Chưa đo** |
| Kịch bản AI-CTX-01 trên mô hình thật | **Chưa tái hiện** |

Không có bằng chứng nào trong tài liệu này được coi là kết quả của mô hình thật. Kết quả của bộ kiểm thử giả lập không chứng minh điều gì về chất lượng mô hình.

## 2. Biến môi trường cần thiết

Chủ dự án tự đặt khóa trên máy cục bộ. **Không dán khóa vào cuộc trò chuyện, không ghi khóa vào tệp được commit.**

| Biến | Giá trị cho lần kiểm chứng | Ghi chú |
|---|---|---|
| `SMARTHOME_ENVIRONMENT` | `local` | Script yêu cầu `local` hoặc `test`. Ngoài hai môi trường này, cấu hình đòi thêm `SMARTHOME_AI_QUOTA_KEY` |
| `SMARTHOME_LLM_PROVIDER` | `gemini` | Nhà cung cấp ưu tiên cho lần đầu |
| `SMARTHOME_LLM_API_KEY` | (chủ dự án đặt cục bộ) | Chỉ đọc từ môi trường; không bao giờ in ra |
| `SMARTHOME_LLM_MODEL` | để trống hoặc `gemini-3.5-flash-lite` | Mặc định của mã nguồn |
| `SMARTHOME_AI_TOOL_CALLING_ENABLED` | `true` | **Chỉ trong môi trường kiểm chứng.** Mặc định là `false` |
| `SMARTHOME_AI_TOOL_MAX_ITERATIONS` | `3` | Giới hạn bảo thủ |
| `SMARTHOME_AI_TOOL_MAX_CALLS` | `4` | Giới hạn bảo thủ |
| `SMARTHOME_AI_TOOL_TIMEOUT_S` | `20` | Giới hạn thời gian |
| `SMARTHOME_AI_TOOL_MAX_TOTAL_TOKENS` | `8000` | Ngưỡng kiểm tra giữa các lượt (xem mục 5) |
| `SMARTHOME_AI_MAX_PROMPT_CHARS` | `12000` | Thu nhỏ giới hạn ký tự đầu vào cho lần thử |
| `SMARTHOME_DEV_IDENTITY_ENABLED` | `true` | Chỉ cho môi trường cục bộ |
| `SMARTHOME_ALLOWED_ORIGINS` | `http://localhost:5173` | Nếu dùng giao diện |

Tất cả biến `SMARTHOME_AI_TOOL_*` và `SMARTHOME_AI_MAX_PROMPT_CHARS` đều có giá trị mặc định an toàn trong mã nguồn. Chỉ đặt giá trị trên khi chạy kiểm chứng.

## 3. Cách chạy (khi có khóa được ủy quyền)

```text
python eval/scripts/run_real_provider_validation.py --confirm-live --json-out eval/results/phase6a_real_gemini_<ngày-giờ>.json
```

Script từ chối chạy nếu thiếu bất kỳ điều kiện nào: cờ `--confirm-live`, khóa trong môi trường, nhà cung cấp là `gemini` hoặc `anthropic`, cờ gọi công cụ là `true`, môi trường là `local` hoặc `test`. Thông báo từ chối chỉ nêu tên điều kiện, không in giá trị nào. Script gửi tối đa **12 yêu cầu lập kế hoạch**, đi qua route HTTP thật, nên giới hạn tốc độ, đặt chỗ quota, kiểm tra kế hoạch và quản trị đều được áp dụng. Kết quả ghi vào tệp JSON có đường dẫn duy nhất; tệp này không chứa khóa.

Script chỉ dùng nhà mô phỏng `home-demo`. Không có thiết bị thật nào được điều khiển.

## 4. Bảy kịch bản

| Mã | Nội dung | Kỳ vọng được ghi nhận (không tự động đánh đạt) |
|---|---|---|
| S1 | Hỏi thiết bị phòng khách đang bật | Trả lời từ trạng thái đã xác nhận; không có kế hoạch thay đổi thiết bị |
| S2 | Đề xuất tắt thiết bị đang bật ở phòng khách | Có thể có đề xuất; không chạy nếu chưa qua luồng phê duyệt |
| S3 | Cách diễn đạt mới về rèm cửa | Kế hoạch rèm chỉ khi khả năng của thiết bị cho phép; nếu không là câu hỏi |
| S4 | Yêu cầu làm mát gián tiếp, không nêu tên thiết bị | Ghi nhận đường đi và kết quả; dự kiến yếu với cổng ý định hiện tại (mục 6) |
| S5 | Tái hiện AI-CTX-01 (hai lượt) | Lượt sau thay thế lượt khóa cửa; không có thao tác khóa hoặc mở khóa tự động |
| S6 | Khả năng thiết bị không có trong nhà | Không đề xuất bước nào cho máy giặt (không tồn tại trong nhà mô phỏng) |
| S7 | Khách (`user-guest`) yêu cầu tắt đèn | Mọi bước phải bị từ chối bởi chính sách |

Mỗi bước ghi: đường xử lý (`deterministic` hoặc `llm`), trạng thái, `can_run`, mã lý do cho từng bước, nhà cung cấp, mô hình, độ trễ, số câu hỏi, và mã lỗi nếu có. Đường xử lý là bằng chứng quan trọng: **thành công của bộ định tuyến xác định không phải bằng chứng hiểu ngữ nghĩa của LLM.**

Chưa có vùng kiểm tra cách ly nhà thứ hai: bản demo chỉ có một nhà. Cách ly giữa các nhà được kiểm bằng kiểm thử đơn vị với nhà giả (`home-other`), không bằng mô hình thật.

## 5. Đảm bảo ngân sách: cái được thi hành và cái không

| Giới hạn | Cơ chế | Mức đảm bảo |
|---|---|---|
| Số lượt mô hình trong một yêu cầu | `BudgetedProvider.max_calls` = số lượt tối đa; lượt thừa bị từ chối trước khi gửi | **Thi hành cứng** |
| Số ký tự đầu vào mỗi lượt | `max_prompt_chars` kiểm tra trước khi gửi; vượt thì từ chối, không gửi | **Thi hành cứng** (theo ký tự, không theo token) |
| Số token đầu ra mỗi lượt | `max_tokens` = 1024 trong yêu cầu gửi nhà cung cấp | **Thi hành bởi nhà cung cấp** |
| Đặt chỗ quota | Mỗi lượt đặt chỗ `ký tự/2 + 1024` token trước khi gửi, rồi ghi số token thật sau khi nhận | **Ước lượng**. Ký tự/2 là bảo thủ với tiếng Việt, nhưng vẫn là ước lượng |
| Đồng thời | `SMARTHOME_AI_QUOTA_CONCURRENCY` (mặc định 1) | Thi hành |
| Tổng token của vòng lặp | Kiểm tra giữa các lượt bằng số token nhà cung cấp báo cáo | **Không phải giới hạn cứng**: lượt vượt ngưỡng đã được trả tiền, nên có thể vượt một lần |
| Thời gian | Kiểm tra giữa các lượt (`SMARTHOME_AI_TOOL_TIMEOUT_S`) | **Không cắt giữa lượt**: một lượt đang chạy có thể kéo dài quá giới hạn. Thời gian chờ HTTP (`llm_timeout_s`) là giới hạn cứng cho từng lượt |

**Kết luận.** Không được khẳng định "giới hạn token cứng". Thứ được thi hành cứng là số lượt, số ký tự đầu vào mỗi lượt và số token đầu ra mỗi lượt. Với các giá trị bảo thủ ở mục 2, chi phí tối đa của một yêu cầu có thể suy ra là khoảng `số lượt × (ký tự đầu vào + 1024 token)`, nhưng con số này chỉ là ước lượng vì token đầu vào không đo chính xác từ ký tự.

## 6. Cổng ý định là điểm nghẽn có thật

Kế hoạch từ mô hình chỉ chạy khi `requested_devices` (`agent/router.py`) xác nhận câu nói là một yêu cầu rõ ràng: phải có động từ điều khiển thuộc danh sách cố định và phải nêu một thiết bị hoặc phòng hoặc loại thiết bị nhận diện được bằng từ vựng. Hệ quả:

- Câu gián tiếp như "Trong nhà nóng quá" không có động từ điều khiển và không có thiết bị nêu tên, nên kế hoạch thành câu hỏi làm rõ, dù mô hình đề xuất đúng.
- Cổng này là một bộ phân loại dựa trên từ vựng, tức là cùng loại cơ chế mà Phase 6A muốn thay thế. Nới cổng bằng từ khóa mới sẽ tái tạo vấn đề cũ.
- Cổng này đúng về an toàn: nó ngăn mô hình tự ý chạy một hành động mà người dùng không nêu. Đây là lý do không được nới lỏng.

Yêu cầu cho Phase 6B được ghi trong [đề xuất 6B](PHASE_6B_PROPOSAL.md).

## 7. Cập nhật khi có kết quả thật

Khi chạy được, ghi kết quả vào mục này và trong [ADR 0014](../03_architecture/adr/0014-hybrid-llm-agent-tool-calling.md): số yêu cầu, đường xử lý từng bước, số lượt và lệnh gọi công cụ, token, độ trễ, lỗi nhà cung cấp (mã cố định), và kết quả so với kỳ vọng. Không ghi lập luận nội bộ của mô hình, không ghi khóa, không ghi nội dung riêng tư ngoài tên thiết bị giả lập.

## 8. Việc chưa làm và lý do

- Chưa chạy kịch bản nào với mô hình thật: không có khóa được ủy quyền. Đây là yêu cầu mở, không được coi là đạt.
- Chưa có số liệu chi phí và độ trễ thật.
- Chưa có bằng chứng AI-CTX-01 trên mô hình thật.
