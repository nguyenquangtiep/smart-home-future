# Phase 6A: kiểm kê kiến trúc AI và đề xuất triển khai

> **Tóm tắt điều hành.** Tài liệu này kiểm kê các thành phần AI hiện có trong `src/smarthome/agent/`, xác định phần tái sử dụng được và khoảng trống cần lấp để đạt **Hybrid LLM Agent**: hiểu ngữ nghĩa, gọi công cụ và lập kế hoạch động. Kết luận: phần **kiểm soát** (kiểm tra kế hoạch, chính sách, xác nhận, thực thi, kiểm toán, hạn ngạch, đánh giá) đã đủ tốt để tái sử dụng nguyên vẹn. Khoảng trống nằm ở **lớp hiểu câu nói**: bộ định tuyến xác định phụ thuộc khoảng 226 chuỗi tiếng Việt viết tay, và nhà cung cấp LLM hiện chỉ trả về văn bản, chưa có vòng gọi công cụ.
>
> **Trạng thái:** đây là **đề xuất**, chưa triển khai. Theo yêu cầu, không thay đổi kiến trúc AI lõi trước khi đề xuất được chấp nhận. Phase 6B đến 6F chưa bắt đầu.

## 1. Phạm vi và nguồn

- Mã nguồn: `src/smarthome/agent/` (khoảng 12.000 dòng cùng `control/`, `api/`), đối chiếu với `docs/06_ai_engineering/AI_AGENT_DESIGN.md` (mục 10: định tuyến lai) và `AI_EVALUATION.md`.
- Bằng chứng đánh giá hiện có: `eval/scripts/run_eval.py` (lập kế hoạch, 61 ca), `eval/scripts/run_conversation_eval.py` (hội thoại, chế độ `mocked`, 57 ca; chế độ LLM thật chưa chạy).
- Không gọi nhà cung cấp LLM bên ngoài khi kiểm kê. Mọi nhận định về hành vi đều dựa trên mã và các kết quả đã ghi.

## 2. Kiểm kê thành phần

| Thành phần | Vị trí | Vai trò hiện nay | Đánh giá tái sử dụng |
|---|---|---|---|
| Trừu tượng nhà cung cấp LLM | `agent/llm.py`: `LlmProvider` (Protocol), `AnthropicProvider`, `GeminiProvider`, `build_provider` | Gửi `system` và `user`, nhận văn bản (`complete`, `complete_detailed` kèm số liệu sử dụng) | **Tái sử dụng** cho đường văn bản. **Thiếu** vòng gọi công cụ (tool calling). |
| Bộ định tuyến xác định | `agent/router.py` (1370 dòng), `route()` trả về `Decision` có `kind` thuộc `plan`, `advisory`, `answer`, `clarify`, `cancel`, `refuse`, `fallback` | Xử lý trước mọi yêu cầu. Chỉ khi `fallback` mới hỏi mô hình | **Giữ lại** làm đường nhanh và lớp an toàn. **Vấn đề:** khoảng 226 chuỗi tiếng Việt cố định để nhận diện mục tiêu, hành động, số lượng, chế độ điều hòa |
| Lập kế hoạch | `agent/planner.py` `plan_request()`, `agent/plan.py` (`Proposal`, `ProposedStep`, `check_proposal`) | Mô hình trả JSON theo schema; `check_proposal` kiểm từng bước với trạng thái nhà hiện tại | **Tái sử dụng**. Đây là điểm kiểm soát quan trọng nhất |
| Thiết bị và năng lực | `domain/capabilities.py`, `domain/models.py`, `domain/state.py` (`DisplayStatus`), `agent/grounding.py` (`household_context`) | Tạo ngữ cảnh nhà cho mô hình, chỉ gồm thiết bị và năng lực đã biết | **Tái sử dụng** làm công cụ chỉ đọc. Cần thêm thông tin "vì sao không hỗ trợ" (P5E-3) |
| Ngữ cảnh hội thoại | `agent/context.py` (`ConversationContext`, `ContextSigner`, `ground`), `agent/conversation.py` (`Turn`, `check_history`, `neutralize`) | Lưu ngữ cảnh có ký, giới hạn lịch sử, làm sạch văn bản | **Tái sử dụng**. Đã có cơ chế chống tiêm lệnh qua lịch sử |
| Đường thực thi | `control/execution.py` (`ControlService`), `control/plans.py`, `control/commands.py`, `control/audit.py` | Chỉ đường này thay đổi thiết bị. Kế hoạch chờ duyệt theo digest | **Tái sử dụng nguyên vẹn**. Agent không được gọi gateway |
| Chính sách và xác nhận | `control/policy.py`, `agent/eligibility.py` (`decide`, `offer_from`, `is_acceptance`) | Quyết định cho phép, xác nhận lại khi kế hoạch thay đổi | **Tái sử dụng nguyên vẹn** |
| Hạn ngạch và quản trị | `agent/quota.py`, `agent/quota_report.py`, `agent/governance.py`, `api/routes/ai_quota.py` | Đếm lượt, token, tỉ lệ định tuyến, tỉ lệ lỗi | **Tái sử dụng**. Cần thêm số đếm cho công cụ |
| Đồ thị LangGraph | `agent/graph.py` (23 dòng), `agent/nodes.py` (22 dòng), `agent/state.py` | Mẫu: phân loại bằng từ khóa rồi trả lời. Đường chính **không** đi qua đồ thị này | **Không dùng trực tiếp**. Có thể dựng lại thành đồ thị hiểu ngữ nghĩa ở 6B |
| Chuẩn hóa tiếng Việt | `agent/vi_text.py`, `agent/tools.py` (`tokenize`, `detect_intent`) | Bỏ dấu, tách từ, nhận intent sơ bộ | **Tái sử dụng** cho khử trùng và so khớp. Không nên mở rộng thành luật câu |
| Đánh giá | `eval/scripts/run_eval.py`, `run_conversation_eval.py`, `eval/datasets/conversation_vi_v6.jsonl` (băm cố định) | Kiểm lập kế hoạch và hội thoại có kịch bản | **Tái sử dụng** khung. Thiếu tập paraphrase và tập gọi công cụ |
| Phản hồi và giải thích | `agent/response_schema.py`, `agent/interactions.py`, `api/quota_messages.py` | Chuẩn hóa câu trả lời và mã lý do | **Tái sử dụng**. Chỗ thêm thông điệp theo năng lực |

## 3. Luồng hiện tại

```mermaid
flowchart TD
  U[Câu người dùng] --> C[Ngữ cảnh: ground, ContextSigner]
  C --> R{route: định tuyến xác định}
  R -- plan / advisory / answer / clarify / cancel / refuse --> K[check_proposal và policy]
  R -- fallback --> P[LlmProvider.complete_detailed<br/>JSON theo schema]
  P --> V[Phân tích JSON, check_proposal]
  V --> K
  K --> E{eligibility: xác nhận?}
  E -- có --> X[ControlService: thực thi, xác minh, kiểm toán]
  E -- không --> Q[Hỏi lại hoặc trả lời]
```

Điểm mạnh: mọi đường đều hội tụ về `check_proposal` và `ControlService`. Mô hình chỉ đề xuất; quyết định thuộc chính sách.

## 4. Khoảng trống

| Mã | Khoảng trống | Hệ quả | Bằng chứng |
|---|---|---|---|
| G-1 | Nhà cung cấp LLM chỉ trả về văn bản, chưa có vòng gọi công cụ | Mô hình không thể yêu cầu đọc trạng thái trước khi đề xuất | `llm.py`: `complete`, `complete_detailed` |
| G-2 | Bộ định tuyến xác định phụ thuộc chuỗi cố định, khoảng 226 chỗ | Cách nói mới thường rơi vào `fallback` hoặc bị hiểu sai. Thêm chuỗi là đi ngược mục tiêu Phase 6 | `router.py`; mục 18.25 và 18.26 của tài liệu V6.1 |
| G-3 | Thông báo chung khi lệnh không hỗ trợ, không nêu lý do | Người dùng không biết vì sao không làm được | P5E-3, `ap2` |
| G-4 | Đồ thị LangGraph chỉ là mẫu, không phải đường chính | Không có nơi tự nhiên để đặt vòng công cụ | `graph.py`, `nodes.py` |
| G-5 | Đánh giá chưa có tập paraphrase lớn và chưa có ca gọi công cụ | Không đo được khả năng hiểu ngữ nghĩa | `run_conversation_eval.py`: 57 ca, phần lớn cụm từ cố định |
| G-6 | Ba ca hội thoại đã biết còn lỗi (`indirect-02`, `indirect-03`, `multi-01`) | Chỉ đo lại được khi có tập ca mới, không sửa cụm từ | Tài liệu V6 và kết quả mocked 54/57 |
| G-7 | Chưa có đánh giá LLM thật | Chưa biết chất lượng thật | Cần phê duyệt riêng |

## 5. Đề xuất Phase 6A

### 5.1 Nguyên tắc

1. **Mô hình hiểu, máy kiểm.** Mô hình được phép đọc và đề xuất; không được thực thi. Mọi đề xuất đi qua `check_proposal`, `eligibility` và `ControlService`.
2. **Không thêm luật cụm từ.** Mọi cải thiện hiểu câu nói đi qua schema và công cụ, không qua chuỗi mới trong `router.py`.
3. **Giữ đường xác định làm lớp an toàn.** Các ca rõ ràng vẫn đi qua `route()` trước. Đường này có thể tắt bằng cấu hình để so sánh.
4. **Mọi công cụ chỉ đọc trừ `propose_actions`.** Công cụ không nhận danh tính thiết bị thô; nhận mã đã kiểm trong ngữ cảnh đã ký.

### 5.2 Tập công cụ (đề xuất)

| Công cụ | Loại | Đầu vào | Đầu ra | Ghi chú |
|---|---|---|---|---|
| `list_rooms` | Chỉ đọc | Không | Phòng và tầng, mã ổn định | Lấy từ mô hình nhà |
| `list_devices` | Chỉ đọc | Mã phòng tùy chọn | Thiết bị, năng lực, trạng thái đã xác nhận, cũ, không rõ | Dùng `household_context` hiện có |
| `get_device_state` | Chỉ đọc | Mã thiết bị | Trạng thái và lý do | Không bao giờ trả giá trị chờ như đã xác nhận |
| `explain_capability` | Chỉ đọc | Mã thiết bị, năng lực | Có hỗ trợ không, vì sao không | Giải quyết G-3 |
| `propose_actions` | Đề xuất | Danh sách bước theo schema | `Proposal` | Chỉ tạo đề xuất; đi qua `check_proposal` |

### 5.3 Các giai đoạn

```mermaid
flowchart LR
  A6[6A: kiểm kê và đề xuất] --> B6[6B: vòng gọi công cụ chỉ đọc]
  B6 --> C6[6C: hiểu ngữ nghĩa và đề xuất hành động]
  C6 --> D6[6D: lập kế hoạch động nhiều bước]
  D6 --> E6[6E: đánh giá paraphrase và gọi công cụ]
  E6 --> F6[6F: LLM thật, phần cứng, PostgreSQL, phát hành]
```

Phần này chỉ mô tả trình tự. Chỉ 6A được đề xuất trong tài liệu này. Các giai đoạn 6B đến 6F chưa được chấp nhận và chưa được lên kế hoạch chi tiết.

### 5.4 Tiêu chí chấp nhận cho 6A (triển khai sau khi đề xuất được chấp nhận)

- Tài liệu kiểm kê được duyệt; các khoảng trống G-1 đến G-7 có chủ sở hữu.
- Quyết định kiến trúc được ghi vào sổ quyết định trước khi sửa mã lõi.
- Đề xuất có thiết kế cho tính năng bật tắt (cờ cấu hình) để có thể quay về đường xác định.

## 6. Rủi ro

| Rủi ro | Biện pháp |
|---|---|
| Mô hình đề xuất hành động sai thiết bị | `check_proposal` và chính sách giữ quyền quyết định; kiểm thử với thiết bị mô phỏng |
| Lệnh tiêm qua câu nói hoặc lịch sử | Giữ `neutralize` và `ContextSigner`; công cụ không nhận văn bản thô |
| Trạng thái cũ hoặc không rõ bị hiểu là đã xác nhận | Công cụ trả nhãn trạng thái; kiểm thử cho từng nhãn (đã có một phần trong `livingAppliances.test.ts`) |
| Chi phí và độ trễ tăng | Hạn ngạch hiện có; đo số vòng công cụ; giới hạn số vòng |
| Đánh giá tốt trên mô phỏng nhưng kém với LLM thật | Tách đánh giá xác định, mô phỏng và LLM thật; không gọi LLM thật khi chưa được phê duyệt |

## 7. Kiểm thử và bằng chứng hiện có

- Backend đầy đủ (lần chạy lịch sử của phiên này, mã backend không đổi trong Phase 5E): 1929 đạt, 271 bỏ qua, 0 thất bại, 0 lỗi. Bỏ qua gồm 270 ca cần PostgreSQL và 1 ca chỉ có trên POSIX. Đây là kết quả lịch sử, không phải kết quả mới của Phase 6A.
- `run_eval.py`: 61/61 theo chính sách hiện tại; 60/61 theo kỳ vọng lịch sử.
- `run_conversation_eval.py --provider mocked`: 54/57, ba ca đã biết.
- LLM thật: chưa chạy.

## 8. Việc tiếp theo

1. Duyệt tài liệu kiểm kê và đề xuất 6A.
2. Nếu được chấp nhận: ghi quyết định kiến trúc (ADR) cho vòng công cụ và cờ cấu hình, rồi mới triển khai 6A.
3. Không thêm cụm từ tiếng Việt mới vào `router.py` trong lúc chờ.
