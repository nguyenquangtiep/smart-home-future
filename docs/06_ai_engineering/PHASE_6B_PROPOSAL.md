# Đề xuất Phase 6B: hiểu ý định ngữ nghĩa và lập kế hoạch đa thiết bị

> **Tóm tắt điều hành.** Phase 6A cho mô hình quyền đọc nhà và đề xuất kế hoạch, nhưng cổng ý định vẫn đòi hỏi câu nói phải nêu tên thiết bị bằng từ vựng cố định. Vì vậy các yêu cầu gián tiếp và đa thiết bị bị mất ngay tại cổng, dù mô hình đề xuất đúng. Phase 6B đề xuất thay cơ chế này bằng ba bước: mô hình diễn giải yêu cầu thành **khung ý định có cấu trúc** (không phải kế hoạch thiết bị); máy chủ **phân giải** khung đó thành tập thiết bị cụ thể dựa trên trạng thái và khả năng thật; người dùng **xác nhận tập đã phân giải** trước khi chạy. Quyền quyết định vẫn nằm ở luồng phê duyệt và kiểm tra hiện có. Không thêm cụm từ tiếng Việt nào.

> **Trạng thái:** đã triển khai cục bộ và đo bằng bộ dữ liệu 120 ca, **chưa chấp nhận**. Đợt hiệu chỉnh (2026-12-13) đã sửa xác nhận theo phạm vi và phủ mệnh đề; 47 ca Oracle thất bại đã phân loại trong [báo cáo đánh giá](PHASE_6B_EVALUATION_REPORT.md). Hai quyết định kiến trúc (ADR 0015 mục 12.3) còn chờ chủ dự án. Bốn điểm chặn và kết quả nằm trong [ADR 0015, mục 11](../03_architecture/adr/0015-semantic-intent-and-dynamic-planning.md#11-cập-nhật-phase-6b-đánh-giá-định-tuyến-và-trạng-thái-chấp-nhận). Trước đó: đã triển khai cục bộ ở mức hạ tầng và kiểm thử với mô hình giả lập, theo [ADR 0015](../03_architecture/adr/0015-semantic-intent-and-dynamic-planning.md). Hiểu ngữ nghĩa với mô hình thật **chưa kiểm chứng**. Tài liệu này giữ nguyên là bản đề xuất; phần triển khai thực tế nằm trong ADR và [trạng thái dự án](../../reports/PROJECT_STATUS.md).

> **Đã thay đổi so với đề xuất:** (1) xác nhận theo rủi ro, không theo ngưỡng số thiết bị, theo quyết định của chủ dự án; (2) khung ý định được khai qua công cụ chỉ đọc `declare_intent`; (3) tool mode không chạy kế hoạch thiếu khung hợp lệ.

## 1. Vấn đề cần giải quyết (có bằng chứng)

| Hiện tượng | Nguyên nhân trong mã | Hệ quả |
|---|---|---|
| "Trong nhà nóng quá" không chạy được | `requested_devices` (`agent/router.py`) yêu cầu động từ điều khiển và thiết bị nêu tên | Câu hỏi làm rõ, dù mô hình đề xuất đúng |
| "Tắt hết các thiết bị đang bật ở phòng khách" phụ thuộc từ vựng | Chỉ nhận diện loại và phòng bằng bảng từ cố định | Cách nói khác (ví dụ "tắt giúp mấy cái đang sáng") có thể bị bỏ sót |
| Nhiều thiết bị khác phòng trong một câu | Cổng chỉ chấp nhận thiết bị nằm trong tập nêu ra | Kế hoạch đa thiết bị đúng bị từ chối |
| Chưa hỗ trợ được không rõ lý do | Thông báo chung ("không hỗ trợ") | Người dùng không biết nên diễn đạt lại thế nào |

Nguồn: `agent/router.py` (hàm `requested_devices`, `_actions`, `_targets`), `agent/eligibility.py` (`decide`), và kết quả S4 trong [runbook kiểm chứng](PHASE_6A_REAL_PROVIDER_VALIDATION.md) khi chạy được.

## 2. Nguyên tắc

1. **Mô hình hiểu, máy kiểm tra.** Mô hình tạo khung ý định; máy chủ quyết định thiết bị nào thỏa mãn khung và kiểm tra mọi ràng buộc.
2. **Không tin mô hình về thiết bị.** Mọi id phải tồn tại trong nhà của người dùng, được phân giải từ dữ liệu sống.
3. **Không nới cổng bằng từ khóa.** Cổng xác nhận được thay bằng xác nhận của người dùng trên tập đã phân giải, không phải bằng danh sách động từ mới.
4. **Giữ nguyên đường an toàn.** Kiểm tra kế hoạch, chính sách, phân quyền, phê duyệt bằng digest và xác minh sau thực thi không thay đổi.
5. **Trung thực về khả năng.** Mọi từ chối ghi rõ lý do bằng mã cố định (ví dụ `no_device_of_type`, `capability_not_supported`, `value_out_of_range`, `ambiguous_target`).

## 3. Kiến trúc đề xuất

```mermaid
flowchart LR
    Q[Yêu cầu tự nhiên] --> M[Mô hình: khung ý định]
    M -->|JSON có cấu trúc| V1[Kiểm tra lược đồ]
    V1 --> R[Bộ phân giải]
    S[(Trạng thái đã xác nhận và khả năng thật)] --> R
    R -->|tập thiết bị và lý do loại| C{Cần xác nhận?}
    C -->|Có, luôn với khóa, cửa, nhiều thiết bị| U[Người dùng xác nhận tập cụ thể]
    C -->|Không, thao tác đơn, rõ ràng, an toàn| P[Kế hoạch đã kiểm tra]
    U --> P
    P --> G[Kiểm tra, chính sách, phê duyệt, ControlService]
```

### 3.1 Khung ý định (đầu ra của mô hình)

Khung là dữ liệu, không phải lệnh. Các trường:

| Trường | Ý nghĩa | Ví dụ (mô tả, không phải luật từ khóa) |
|---|---|---|
| `action` | Loại thao tác: `query`, `set`, `adjust`, `answer`, `unsupported` | `set` |
| `target_spec` | Mô tả tập thiết bị: vai trò, phòng, tầng, loại, trạng thái hiện tại, loại trừ | "các thiết bị đang bật, ở tầng trệt, trừ khóa cửa" |
| `capability` | Khả năng cần thay đổi (phải là khóa trong lược đồ) | `on_off` |
| `value` | Giá trị đề xuất, phải nằm trong giới hạn khả năng | `false` |
| `condition` | Điều kiện thời gian hoặc trạng thái (có thể rỗng) | "sau 22 giờ" |
| `intent_confidence` | Mức chắc chắn tự khai báo; không được tin làm bằng chứng | `medium` |

Lược đồ được kiểm tra trước khi phân giải. Trường thừa, giá trị ngoài enum, hay tham chiếu thiết bị không tồn tại đều bị từ chối bằng mã cố định.

### 3.2 Bộ phân giải (không dùng mô hình)

Bộ phân giải là hàm thuần, nhận khung và trạng thái nhà, trả về:

- tập thiết bị thỏa mãn khung, kèm lý do cho mỗi thiết bị bị loại;
- trạng thái đầu vào của từng thiết bị (chỉ `confirmed` và `simulated` mới được dùng để lọc "đang bật"; `stale`, `unknown`, `offline` và `pending` không được coi là đang tắt hay đang bật);
- lý do từ chối nếu tập rỗng hoặc khả năng không được hỗ trợ.

Các thao tác lọc theo trạng thái ("đang bật", "đang mở") chỉ dùng giá trị đã xác nhận. Khi không đủ dữ liệu, bộ phân giải báo `state_unknown` thay vì coi thiết bị là đã tắt.

### 3.3 Xác nhận thay cho cổng từ vựng

Hiện tại, kế hoạch chạy khi câu nói nêu tên thiết bị. Đề xuất thay bằng:

- **Thao tác đơn, rõ ràng, an toàn** (ví dụ bật một đèn đã nêu tên): chạy như hiện nay qua kiểm tra kế hoạch.
- **Mọi trường hợp còn lại** (phân giải gián tiếp, nhiều thiết bị, điều kiện, khóa hoặc cửa): trả về **câu hỏi xác nhận** liệt kê đúng tập thiết bị đã phân giải, bằng văn bản do máy chủ tạo từ dữ liệu đã kiểm tra. Người dùng chấp nhận bằng một lần xác nhận. Cơ chế "chấp nhận đề nghị" hiện có (`ACCEPTED_OFFER`) là nền để mở rộng.

Điều này giữ nguyên nguyên tắc của cổng hiện tại: không chạy gì mà người dùng chưa thấy và chưa xác nhận. Khác biệt là danh sách được tạo từ phân giải ngữ nghĩa thay vì từ vựng.

### 3.4 Kiểm tra an toàn gắn với ý định

- Thiết bị khóa, cửa, và khả năng bảo mật luôn cần xác nhận rõ ràng, không bao giờ chạy theo đề xuất gián tiếp.
- Số thiết bị tối đa trong một tập tự động (ví dụ 8); vượt thì yêu cầu người dùng thu hẹp.
- Kiểm tra khoảng giá trị và khả năng ghi (`writable`) vẫn do `check_proposal` thực hiện.
- Một tập rỗng không bao giờ được thay bằng "tất cả thiết bị".

## 4. Các yêu cầu cụ thể

| Yêu cầu | Cách xử lý đề xuất |
|---|---|
| Hiểu ý định ngữ nghĩa | Mô hình tạo khung có cấu trúc qua công cụ `interpret_request` (hoặc `propose_plan` mở rộng); không có bảng cụm từ mới |
| Yêu cầu gián tiếp | Mô hình ánh xạ nhu cầu (ví dụ "nóng") thành `capability` và `target_spec`; bộ phân giải chọn thiết bị có khả năng và trạng thái phù hợp; xác nhận bắt buộc |
| Chọn thiết bị động | `list_devices`, `get_device_state` và `explain_capability` đã có; bộ phân giải chạy trên dữ liệu sống |
| Lọc theo trạng thái | Chỉ dùng trạng thái đã xác nhận; `pending`, `stale`, `unknown`, `offline` không được suy ra |
| Nhiều thiết bị khác phòng | Một `target_spec` có thể nêu nhiều phòng hoặc loại; kết quả là một tập, xác nhận một lần |
| Điều kiện | `condition` không bao giờ chạy ngay; chỉ là kế hoạch gợi ý hoặc lịch sau này (cần Phase riêng) |
| Loại trừ | `exclude` trong `target_spec`; bộ phân giải loại thiết bị trước khi tạo tập |
| Kiểm tra an toàn gắn ý định | Mục 3.4 |
| Từ chối khả năng không hỗ trợ | Mã lý do cố định và thông báo cụ thể (ví dụ: nhà không có máy giặt; thiết bị không có khả năng vắt) |

## 5. Ranh giới với Phase khác

- **Không** làm trong 6B: bộ nhớ hội thoại dài hạn (6C), cá nhân hóa (6D), bộ đánh giá paraphrase mở rộng (6E), tối ưu giao diện và phần cứng (6F).
- 6B cần tệp đánh giá mới. Các ca AI-CTX-01, `indirect-02`, `indirect-03`, `multi-01` nằm trong backlog ngữ nghĩa của 6B và 6E. **Không sửa lại ca để đạt điểm.**

## 6. Kế hoạch triển khai đề xuất

| Bước | Nội dung | Kiểm thử |
|---|---|---|
| 6B.1 | Lược đồ khung ý định và kiểm tra lược đồ | Trường thừa, enum sai, tham chiếu thiết bị giả bị từ chối |
| 6B.2 | Bộ phân giải thuần (không gọi mô hình) | Lọc theo trạng thái, loại trừ, nhiều phòng, tập rỗng, khả năng không hỗ trợ |
| 6B.3 | Luồng xác nhận tập đã phân giải, mở rộng `ACCEPTED_OFFER` | Xác nhận đúng tập; từ chối; tập thay đổi giữa hai lượt bị chặn |
| 6B.4 | Tích hợp công cụ và kiểm tra an toàn | Khóa và cửa luôn cần xác nhận; giới hạn số thiết bị |
| 6B.5 | Đánh giá mô hình (giả lập trước, thật sau khi có khóa) | Tách rõ đường xác định, mô hình giả, mô hình thật |

## 7. Quyết định cần chủ dự án

1. **Trải nghiệm xác nhận.** Với yêu cầu gián tiếp, trợ lý luôn hỏi lại trước khi chạy (đề xuất của tài liệu này), hay chỉ hỏi khi tập có từ hai thiết bị trở lên? Đây là quyết định về sản phẩm, không thể suy ra từ mã.
2. **Ngưỡng số thiết bị tự động.** Đề xuất 8. Cần xác nhận.
3. **Khóa và cửa.** Đề xuất: không bao giờ chạy theo gián tiếp. Cần xác nhận.

## 8. Rủi ro

- Mô hình có thể tạo khung ý định sai nhưng hợp lệ về lược đồ. Giảm rủi ro bằng xác nhận tập cụ thể và kiểm tra khả năng.
- Trải nghiệm có thể chậm hơn vì thêm một bước xác nhận. Đây là đánh đổi có chủ đích cho an toàn.
- Chất lượng phụ thuộc mô hình thật, chưa đo.
