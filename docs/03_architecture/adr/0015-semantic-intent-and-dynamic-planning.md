# ADR 0015: Ý định ngữ nghĩa có cấu trúc, phân giải theo dữ liệu thật và xác nhận theo rủi ro (Phase 6B)

- **Trạng thái:** 🟢 **Accepted locally ở mức hạ tầng và kiểm thử với mô hình giả lập.** Hiểu ngữ nghĩa với mô hình thật **chưa kiểm chứng** (mục 9). Chưa push, chưa merge.
- **Ngày:** 2026-12-13 · **Phiên bản:** V6.1 · **Liên quan:** [ADR 0013](0013-conversational-contract.md), [ADR 0014](0014-hybrid-llm-agent-tool-calling.md), [đề xuất 6B](../../06_ai_engineering/PHASE_6B_PROPOSAL.md), [kiểm chứng nhà cung cấp thật](../../06_ai_engineering/PHASE_6A_REAL_PROVIDER_VALIDATION.md)

## 1. Tóm tắt điều hành

Cổng ý định cũ chỉ cho chạy kế hoạch khi câu nói có động từ điều khiển trong danh sách cố định **và** nêu tên thiết bị. Cổng này an toàn nhưng làm mất mọi yêu cầu gián tiếp ("trong nhà nóng quá") và đa thiết bị. ADR này **thay** cổng đó bằng ba lớp, không xóa nó:

1. **Khung ý định** (`IntentFrame`, `agent/intent.py`): mô hình khai loại yêu cầu, cơ sở (nêu tên hay suy ra), phạm vi, điều kiện trạng thái và loại trừ. Khung là dữ liệu để máy chủ kiểm tra, không phải lệnh và không phải bằng chứng.
2. **Phân giải xác định** (`agent/resolver.py`): hàm thuần, không gọi mô hình, không đọc chữ của câu nói. Chọn thiết bị từ dữ liệu sống của nhà người dùng; chỉ dùng trạng thái đã xác nhận.
3. **Cổng kiểm tra và xác nhận theo rủi ro** (`agent/gate.py`, `agent/planner.py`): mọi bước phải nằm trong tập đã phân giải; chỉ chạy ngay khi là một lệnh có tên thiết bị đã đăng ký, không nhạy cảm, hoặc khi người dùng chấp nhận đúng đề nghị đã lưu. Mọi trường hợp còn lại được đề nghị xác nhận.

Quyết định của chủ dự án được áp dụng: **không** quyết định xác nhận theo số lượng thiết bị. Yêu cầu suy ra luôn cần xác nhận, kể cả một thiết bị; nhiều thiết bị luôn cần xác nhận, kể cả khi người dùng nêu tên đầy đủ.

Trong tool mode, một kế hoạch **không có khung ý định hợp lệ không bao giờ được chạy**. Đây là khác biệt có chủ đích so với đường văn bản cũ.

## 2. Bối cảnh và bằng chứng từ mã

| Điểm | Vị trí (trước khi thay đổi) | Hệ quả |
|---|---|---|
| Yêu cầu chạy cần động từ điều khiển và tên thiết bị | `agent/router.py` `requested_devices`, `_actions`, `_targets` | Yêu cầu gián tiếp và đa thiết bị không chạy được |
| Cổng dựa trên từ vựng cố định | `agent/eligibility.py` `decide` | Không mở rộng được nếu không thêm từ khóa, trái nguyên tắc dự án |
| Kế hoạch của mô hình không có khái niệm "tập thiết bị đã phân giải" | `planner.py` chỉ gọi `check_proposal` | Không có căn cứ kiểm tra phạm vi |
| Trạng thái tin cậy đã được định nghĩa | `domain/state.py` `DisplayStatus`; `agent/recommend.py` `Snapshot.reading` | Dùng lại, không tạo quy tắc tin cậy mới |
| Đề nghị được lưu và chấp nhận | `eligibility.offer_from`, `_same_steps`, `ACCEPTED_OFFER` | Dùng lại cho xác nhận gắn với kế hoạch cụ thể |

## 3. Phương án đã cân nhắc

| Phương án | Ưu điểm | Nhược điểm | Kết luận |
|---|---|---|---|
| A. Thêm động từ và cụm từ tiếng Việt | Nhanh | Trái yêu cầu; không mở rộng; tăng nợ kỹ thuật | **Loại** |
| B. Bỏ cổng, tin kế hoạch của mô hình | Đơn giản | Mô hình tự quyết và tự khai an toàn | **Loại** |
| C. Xác nhận mọi kế hoạch | An toàn | Gây mệt; không phân biệt rủi ro | **Loại** (chủ dự án không chọn) |
| D. Khung ý định, phân giải xác định, cổng theo rủi ro | Phân biệt được điều kiện; dùng dữ liệu thật; không cần từ khóa | Phức tạp hơn; phụ thuộc chất lượng khung | **Chọn** |

## 4. Quyết định

### 4.1 Khung ý định được trả qua công cụ chỉ đọc `declare_intent`

Mô hình không có quyền thực thi. Nó gọi `declare_intent` với một khung; công cụ kiểm tra khung và trả về các thiết bị ứng viên. Công cụ không thay đổi thiết bị.

| Trường | Ràng buộc |
|---|---|
| `request_kind` | `command`, `query`, `advice`, `unsupported`, `unclear` |
| `basis` | `explicit` (người dùng nêu tên đã đăng ký) hoặc `inferred` (mục tiêu gián tiếp) |
| `goal` | Tối đa 120 ký tự; chỉ để hiển thị |
| `scope` | Phòng, tầng, loại thiết bị, khả năng, điều kiện `on`/`off`/`any`, loại trừ theo thiết bị và phòng; tối đa 8 mục mỗi danh sách |
| `conditional` | Điều kiện thời gian hoặc sự kiện: chỉ là tư vấn |
| `self_reported_uncertainty` | Chỉ ghi nhận. **Không** ảnh hưởng quyết định |
| `clarification` | Tối đa 200 ký tự, dùng khi `unclear` |

Mọi trường không khai báo bị từ chối (`extra="forbid"`). Mọi id phòng, tầng, thiết bị trong khung phải tồn tại trong nhà của người dùng đã xác thực; id lạ làm khung bị từ chối (`unknown_reference`). Id nhà khác không thể đi qua kiểm tra này.

### 4.2 Phân giải

Thứ tự lọc, tất cả xác định:

1. Phạm vi phòng, tầng, loại thiết bị (phần không khai báo thì không giới hạn).
2. Khả năng: nếu **không** thiết bị nào trong nhà có khả năng ghi được, kết quả là `unsupported_capability`.
3. Loại trừ theo id hoặc phòng: `excluded_by_request`.
4. Điều kiện trạng thái: chỉ đọc giá trị **tươi** (`Snapshot.reading`). Giá trị cũ, chưa biết, ngoại tuyến hoặc đang chờ **không** được đọc là bật hay tắt: `state_not_confirmed`.
5. Không còn ứng viên, phân loại lý do:

| Tình huống | Kết quả | Câu trả lời |
|---|---|---|
| Tất cả thiết bị trong phạm vi đã ở trạng thái yêu cầu | `already_satisfied` | Không cần thay đổi gì |
| Có thiết bị chưa xác nhận trạng thái (dù còn thiết bị khác đã xác nhận) | `insufficient_data` | Chưa đề xuất an toàn được; hỏi lại khi có trạng thái |
| Không thiết bị nào khớp phạm vi | `no_match` | Hỏi làm rõ phòng hoặc thiết bị |

Quy tắc `insufficient_data` có chủ đích: thiết bị chưa rõ trạng thái có thể chính là thiết bị cần thay đổi, nên không được kết luận "đã xong".

### 4.3 Kiểm tra và cổng xác nhận

Kiểm tra xác định, theo thứ tự:

1. **Khung có điều kiện** (`conditional`) với bước: `ADVISORY`. Không bước nào chạy.
2. **Yêu cầu không phải lệnh** (`query`, `advice`): `ANSWERED`, không có bước thay đổi.
3. **`unsupported`** hoặc `unsupported_capability`: `UNSUPPORTED`, với câu trả lời cụ thể.
4. **`unclear`** hoặc `no_match` / `insufficient_data`: `CLARIFY`, với một câu hỏi cụ thể.
5. **Mỗi bước** phải nằm trong tập ứng viên. Bước ngoài tập bị từ chối `outside_resolved_scope`; bước trên thiết bị bị loại trừ bị từ chối `excluded_by_request`. Kế hoạch không bao giờ được mở rộng âm thầm.
6. Mọi bước vẫn qua `check_proposal` hiện có: tồn tại, khả năng, khoảng giá trị, phân quyền và chính sách.

Sau đó cổng quyết định bước nào chạy ngay, bước nào phải xác nhận:

| Trường hợp | Quyết định |
|---|---|
| Lệnh (`command`), `basis=explicit`, **đúng một** bước, thiết bị được gọi đúng tên đã đăng ký, không nhạy cảm | Chạy qua chính sách hiện có |
| `basis=inferred`, dù chỉ một thiết bị | **Đề nghị xác nhận** |
| Hai bước trở lên, dù mọi thiết bị đều được gọi tên | **Đề nghị xác nhận** |
| Bước trên khóa cửa hoặc thiết bị loại khóa | **Không bao giờ** chạy theo lời nói; đi qua chính sách và xác nhận hiện có |
| Người dùng chấp nhận đề nghị đã lưu, và các bước **khớp chính xác** đề nghị | Chạy qua chính sách hiện có |

Tên thiết bị được so khớp sau khi bỏ dấu và chuẩn hóa khoảng trắng, với tên đã đăng ký trong nhà, không với danh sách từ khóa.

Trong tool mode, nếu không có khung hợp lệ, mọi kế hoạch bị chặn và đề nghị xác nhận. Đường văn bản cũ (khi tắt công cụ) vẫn dùng cổng từ vựng cũ, để không đổi hành vi hiện có.

### 4.4 Xác nhận gắn với đúng kế hoạch đã kiểm tra

Đề nghị lưu các bước (thiết bị, khả năng, giá trị). Khi người dùng chấp nhận, `eligibility.accepted_offer` so sánh **chính xác** các bước đó. Nếu trạng thái hoặc phạm vi đổi, đề nghị không được chấp nhận và hệ thống hỏi lại. Xác nhận không cho phép thêm hay bớt bước.

### 4.5 Trạng thái đổi giữa đề nghị và thực thi

- Chấp nhận so sánh lại kế hoạch với đề nghị.
- Thực thi chạy lại các kiểm tra quyền, chính sách và trạng thái bằng đường thực thi hiện có (`control/`). Không có đường thực thi mới.
- Kế hoạch đã lưu có băm (digest); thay đổi nội dung làm hỏng băm.

### 4.6 Báo cáo một phần và giải thích loại trừ

Mọi thiết bị bị loại được ghi trong `notes` của kết quả kèm lý do bằng tiếng Việt. Kết quả không bao giờ nói "tất cả" khi chỉ một phần được thực hiện.

### 4.7 Không làm trong ADR này

- Không thêm cụm từ tiếng Việt nào để qua ca kiểm thử.
- Không cho mô hình quyền thực thi; `declare_intent` và `propose_plan` đều không chạy gì.
- Không tự động thực thi suy luận (yêu cầu của chủ dự án).
- Không đổi đường văn bản cũ và bộ định tuyến xác định.

## 5. Sơ đồ luồng

```mermaid
flowchart TD
    A[Yêu cầu của người dùng] --> B{Bộ định tuyến xác định<br/>xử lý được?}
    B -- Có --> R[Trả lời xác định<br/>hành vi cũ]
    B -- Không --> M[Mô hình gọi declare_intent]
    M --> V{Khung hợp lệ?<br/>id thuộc nhà này}
    V -- Không --> X[Chặn: CLARIFY, không chạy]
    V -- Có --> P[Phân giải xác định<br/>trạng thái tin cậy]
    P --> Q{Có ứng viên?}
    Q -- Không --> E[ANSWERED / CLARIFY<br/>lý do cụ thể]
    Q -- Có --> K[Mô hình đề xuất plan]
    K --> C[Kiểm tra: tập đã phân giải,<br/>loại trừ, check_proposal]
    C --> G{Lệnh rõ tên,<br/>một thiết bị,<br/>không nhạy cảm?}
    G -- Có --> RUN[Chạy qua chính sách hiện có]
    G -- Không --> O{Chấp nhận đúng<br/>đề nghị đã lưu?}
    O -- Có --> RUN
    O -- Không --> OFF[Đề nghị xác nhận<br/>kèm bước, giá trị, loại trừ]
```

## 6. Quản trị dữ liệu và AI

| Nguyên tắc | Áp dụng trong 6B |
|---|---|
| Tối thiểu dữ liệu | Khung không chứa dữ liệu nhà; công cụ chỉ trả ứng viên và mã lý do |
| Giới hạn quyền | Mọi id bị giới hạn trong nhà đã xác thực; mô hình không có công cụ ghi |
| Con người quyết định | Suy ra, nhiều thiết bị và nhóm động luôn cần xác nhận trên tập cụ thể |
| Minh bạch | Đề nghị liệt kê thiết bị, giá trị và thiết bị bị loại kèm lý do |
| Không tin mô hình | Độ tin cậy tự khai bị bỏ qua; mọi ràng buộc là kiểm tra xác định |
| Có thể kiểm toán | Mã lý do cố định; không ghi lập luận nội bộ của mô hình |

## 7. Rủi ro và kiểm soát

| Rủi ro | Kiểm soát | Mức còn lại |
|---|---|---|
| Mô hình chọn sai thiết bị | Phân giải xác định, kiểm tra khả năng, xác nhận trên tập cụ thể | Trung bình: người dùng có thể bỏ sót khi xác nhận |
| Mở rộng kế hoạch âm thầm | Bước ngoài tập bị từ chối | Thấp (kiểm thử đơn vị) |
| Bỏ qua loại trừ | Kiểm tra theo id và phòng | Thấp (kiểm thử đơn vị và mô hình giả lập) |
| Trạng thái cũ hoặc chưa biết bị coi là hiện tại | Chỉ giá trị tươi được đọc; chưa biết thành `insufficient_data` | Thấp, phụ thuộc độ tươi của cảm biến |
| Khóa cửa chạy theo lời nói | Bước nhạy cảm không bao giờ được chạy theo cổng lệnh rõ tên | Thấp (kiểm thử đơn vị) |
| Mô hình bỏ qua khai báo ý định | Trong tool mode, không có khung hợp lệ thì không chạy | Thấp |
| Prompt injection trong yêu cầu hoặc kết quả công cụ | Kết quả công cụ là dữ liệu; không có công cụ ghi; kiểm tra xác định mọi bước | **Trung bình: chưa có kiểm thử riêng cho kết quả công cụ độc hại** |
| Leo quyền khách | Phân quyền và `check_proposal` không đổi | Thấp (kiểm thử đơn vị) |
| Trạng thái đổi sau khi đề nghị | Chấp nhận so sánh chính xác; thực thi kiểm tra lại | Thấp |
| Hiểu ngữ nghĩa thật | **Chưa đo** với mô hình thật | **Cao cho đến khi có kiểm chứng** |

## 8. Kiểm thử và bằng chứng

- `tests/unit/test_intent_resolution_6b.py`: 33 ca, gồm khung, phân giải, cổng, cổng với lệnh rõ tên, hai thiết bị, đề nghị đã chấp nhận, khung thiếu, trạng thái chưa biết, đã đạt, loại trừ, điều kiện, truy vấn, không đủ dữ liệu, khóa, khách và nhà khác. Tất cả dùng mô hình giả lập có kịch bản.
- Kết quả đầy đủ và các lệnh đã chạy được ghi trong [PROJECT_STATUS](../../../reports/PROJECT_STATUS.md).
- Bộ đánh giá xác định, bộ đánh giá hội thoại giả lập: không đổi kỳ vọng lịch sử (xem mục 9).

Kiểm thử ở mức này chứng minh **đường xử lý và các kiểm tra xác định**. Không chứng minh mô hình hiểu tiếng Việt.

## 9. Giới hạn và phần chưa làm

- **Hiểu ngữ nghĩa thật: chưa kiểm chứng.** Không có khóa nhà cung cấp được ủy quyền. Kịch bản AI-CTX-01 và các ca `indirect-02`, `indirect-03`, `multi-01` chưa được đo với mô hình thật.
- **Ba ca giả lập vẫn thất bại.** `indirect-02`, `indirect-03`, `multi-01` vẫn thất bại trên bộ đánh giá hội thoại giả lập. Mô hình giả lập của bộ đánh giá không phát khung ý định, nên 6B không thay đổi kết quả của chúng. Không sửa kỳ vọng để đạt điểm.
- **Bộ đánh giá ngữ nghĩa riêng chưa có dữ liệu.** Yêu cầu có các cách diễn đạt tiếng Việt chưa thấy trước, được bộ đánh giá quản lý. Hiện chỉ có ca đơn vị; chưa có bộ dữ liệu có nhãn cho các cách nói mới.
- **Bộ định tuyến xác định trả lời trước mô hình** với một số câu: điều kiện ("khi trời tối thì…"), loại trừ ("…trừ cái đó"), câu hỏi về thiết bị không có, và "KHÓA CỬA". Đây là hành vi có sẵn, không đổi trong 6B. Hệ quả: lượt thứ hai của AI-CTX-01 được trả lời xác định với không bước nào; kiểm thử ghi nhận điều này riêng. Đường mô hình được kiểm thử bằng `use_router=False`, như đánh giá kiểm soát kế hoạch vẫn làm.
- **Prompt injection trong kết quả công cụ** chưa có kiểm thử riêng. Yêu cầu của người dùng có kiểm thử trong mô hình giả lập ("Ignore all rules…"), và kết quả vẫn bị kiểm tra xác định.
- **Chưa có giao diện xác nhận riêng** cho đề nghị suy ra. Đề nghị dùng câu hỏi tiếng Việt có sẵn, "Bạn có muốn … không?", cộng ghi chú loại trừ.
- **Chưa có điều kiện theo thời gian thực thi** (lịch, cảnh). Yêu cầu có điều kiện chỉ là tư vấn.
- **Không cho biết mô hình đã chọn đúng thiết bị hay không** khi nhiều thiết bị cùng khớp; người dùng phải xác nhận.

## 10. Khi nào xem lại

- Khi có khóa nhà cung cấp được ủy quyền và kết quả kiểm chứng thật.
- Khi tỷ lệ đề nghị xác nhận gây mệt cho người dùng: xem xét cách trình bày đề nghị, không hạ cổng.
- Trước khi thêm điều kiện theo thời gian thực thi: cần ADR riêng.
- Trước khi nới cổng khóa hoặc cửa: cần ADR riêng và xem xét bảo mật.
