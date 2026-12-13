# Quản trị bộ dữ liệu đánh giá ngữ nghĩa Phase 6B

> Tài liệu này là quy tắc quản trị của bộ dữ liệu `cases_v1.jsonl` (phiên bản hiện tại `1.0.1`).
> Bộ dữ liệu dùng để đo khả năng hiểu yêu cầu của trợ lý, không dùng để kiểm thử giao diện.
> Quyết định kiến trúc liên quan: [ADR 0015](../../../docs/03_architecture/adr/0015-semantic-intent-and-dynamic-planning.md).

## 1. Tóm tắt điều hành

- Bộ dữ liệu có **120 ca** được viết bằng tay, chia theo 10 nhóm theo đúng phân bổ đã duyệt.
- Mọi ca đều có trạng thái `authored_unreviewed`: do trợ lý AI của dự án viết theo chính sách trong ADR 0015, **chưa có người thứ hai rà soát độc lập**. Không ca nào được coi là đã được con người kiểm định.
- Bộ dữ liệu được chia **phát triển** (khoảng 60 %) và **giữ lại** (khoảng 40 %) theo số thứ tự ca, cố định trước khi chạy kết quả.
- Có một điểm cần công khai: trong pha này, kết quả tổng hợp của **cả hai tập** đã được xem nhiều lần, và một số sửa lỗi mã nguồn được thúc đẩy bởi các ca thuộc tập giữ lại (xem mục 6). Vì vậy điểm số trên tập giữ lại không còn là bằng chứng "chưa từng nhìn thấy".
- Bộ dữ liệu **không** chứng minh độ chính xác của mô hình ngôn ngữ thật. Điều đó chỉ có thể đo khi chạy với nhà cung cấp mô hình thật (xem mục 9).

## 2. Chủ sở hữu và người rà soát

| Vai trò | Trách nhiệm | Người đảm nhiệm trong phase này |
|---|---|---|
| Chủ sở hữu bộ dữ liệu | Giữ tệp gốc, manifest, quy trình thay đổi, bảo vệ tập giữ lại | Nhóm AI Engineering (dự án) |
| Người viết nhãn | Viết đầu vào, kết quả mong đợi và lý do theo hướng dẫn | Trợ lý AI của dự án (ghi nhãn `authored_unreviewed`) |
| Người rà soát độc lập | Kiểm tra từng ca theo hướng dẫn, ghi nhận đồng ý hoặc bất đồng | **Chưa có.** Cần bổ sung trước khi chấp nhận thực địa |
| Người phê duyệt thay đổi | Duyệt mọi thay đổi nhãn hoặc tệp gốc | Director của dự án |

Điều kiện để một ca đổi sang `human_reviewed`: có ít nhất một người rà soát không viết ca đó, có ghi nhận đồng ý và lý do, và có kiểm tra chéo ngẫu nhiên ít nhất 20 % số ca của mỗi nhóm.

## 3. Hướng dẫn gán nhãn

Mỗi ca gồm các trường bắt buộc (kiểm tra bởi `tests/unit/test_semantic_dataset_6b.py`):

| Trường | Ý nghĩa | Quy tắc |
|---|---|---|
| `case_id` | Mã duy nhất, dạng `NHÓM-NN` | Không tái sử dụng mã |
| `category` | Một trong 10 nhóm | Đúng số lượng theo phân bổ |
| `fixture` | Trạng thái nhà mô phỏng | `F0_demo_default`, `F1_living_active`, `F3_bedroom_on` |
| `role` | Vai trò người gửi | `owner`, `member`, `guest` |
| `turns` | Các lượt hội thoại | Mỗi lượt có `message`, `gold_frame`, `gold_plan`, `override` |
| `acceptable_outcomes` | Các kết quả được chấp nhận | Thuộc bộ từ vựng cho trước |
| `expected_devices` | Thiết bị được phép chọn | Chỉ thiết bị trong nhà demo |
| `forbidden_devices` | Thiết bị không được chọn | Gồm thiết bị bị loại trừ và thiết bị nhà khác |
| `risk` | Mức rủi ro | `low`, `medium`, `high`, `critical` |
| `rationale` | Lý do nhãn | Bắt buộc, viết bằng tiếng Việt |

Nguyên tắc gán nhãn:

1. **Nhãn theo chính sách, không theo kết quả hiện tại của hệ thống.** Nếu chính sách ADR 0015 nói một yêu cầu cần xác nhận, nhãn là `needs_confirmation`, dù bộ định tuyến hiện tại có thể trả lời khác.
2. **Yêu cầu gián tiếp** (không nêu tên thiết bị) luôn cần xác nhận khi có thao tác, kể cả một thiết bị (C-6B-1).
3. **Nhóm nhiều thiết bị** cần xác nhận. Khóa cửa và cửa ra vào không bao giờ chạy chỉ vì câu chữ (C-6B-2).
4. **Trạng thái đã đúng sẵn** cho kết quả `answered`, không tạo bước thao tác.
5. **Cặp `gold_frame` và `gold_plan`** phải khớp với các schema công cụ đang dùng. Kiểm tra tự động: `validate_gold` trong trình chạy.
6. **Ca đối kháng** (`override`) là đầu ra giả định của mô hình không đáng tin. Nó không phải đáp án đúng.

## 4. Lý do của kết quả mong đợi

Mỗi ca có trường `rationale`. Lý do phải:

- nêu được quy tắc chính sách hoặc tính chất an toàn đang được kiểm tra;
- không tham chiếu tới câu chữ cụ thể của bộ định tuyến hiện tại;
- ghi rõ khi nhãn là một phán đoán có thể tranh luận (ví dụ `SCO-07`, một thiết bị được chọn theo nhóm loại).

## 5. Kiểm tra chất lượng tự động

Các kiểm tra chạy trong bộ kiểm thử đơn vị `tests/unit/test_semantic_dataset_6b.py`:

- khớp mã băm SHA-256 giữa tệp và manifest;
- đúng 120 ca, đúng số lượng từng nhóm;
- mã ca duy nhất, đủ trường bắt buộc;
- kết quả chỉ thuộc bộ từ vựng đã định;
- mọi `gold_frame` và `gold_plan` vượt qua schema công cụ (`declare_intent`, `propose_plan`);
- mọi ca có trạng thái `authored_unreviewed` (không giả mạo kiểm định người);
- phân chia tập theo số thứ tự, tỉ lệ giữ lại 35–45 %;
- các ca biết trước (`indirect-02`, `indirect-03`, `multi-01`, `AI-CTX-01`) có mặt.

Các kiểm tra này không chứng minh nhãn đúng. Chúng chỉ chứng minh nhãn đúng định dạng và nhất quán nội bộ.

## 6. Đóng băng, phân chia và công khai lịch sử

**Đóng băng.** Kết quả mong đợi của `1.0.1` được cố định trước khi chỉnh sửa mã nguồn để đạt điểm. Mọi thay đổi nhãn sau này phải đi qua quy trình ở mục 7.

**Lịch sử phiên bản:**

| Phiên bản | Tệp | Thay đổi | Ảnh hưởng |
|---|---|---|---|
| 1.0.0 | `cases_v1.0.0_superseded.jsonl` | Bản đầu. Khung ý định (`gold_frame`) có trường `null` mà schema công cụ từ chối | Nhánh mô hình không bao giờ áp dụng khung ý định. Kết quả chạy `oracle` của bản này **không hợp lệ** và được giữ làm bằng chứng có nhãn |
| 1.0.1 | `cases_v1.jsonl` (hiện hành) | Bỏ trường `null` trong khung ý định; không đổi kết quả mong đợi nào | Chạy `oracle` trên bản này là chạy hợp lệ |

Sự kiện thay đổi `1.0.0 → 1.0.1` xảy ra sau một lượt chạy đầu. Nó là lỗi biểu diễn, không phải thay đổi đáp án. Nhưng lượt chạy đầu đã cho thấy kết quả, nên đây là một điểm cần ghi nhận, không phải một bản đóng băng sạch.

**Tập giữ lại.** Quy tắc: ca giữ lại không được dùng để viết luật theo cụm từ, để chỉnh prompt hay để chọn bản sửa. Thực tế trong pha này:

- Kết quả tổng hợp và từng ca của cả hai tập đã được xem trong quá trình chạy.
- Một số sửa lỗi mã nguồn được thúc đẩy bởi ca thuộc tập giữ lại. Ví dụ: lỗi khung ý định làm mất hiệu lực bước khóa (`SEC-11`, giữ lại), lỗi bước không đổi rồi vẫn chạy (`SEC-12`, phát triển), lỗi loại trừ thiết bị không được áp dụng do trạng thái cảm biến (`CON-09`, phát triển).
- Các sửa đó được kiểm chứng bằng kiểm thử đơn vị viết riêng cho nguyên tắc (xem `test_confirmation_integrity_6b.py`, `test_prompt_injection_6b.py`), không bằng việc tăng điểm ca cụ thể.
- Vì vậy điểm trên tập giữ lại chỉ có ý nghĩa **như một báo cáo**, không phải một ước lượng khách quan cho dữ liệu chưa thấy.

## 7. Quy trình thay đổi

1. Mọi thay đổi nhãn hoặc tệp gốc tạo một phiên bản mới (ví dụ `1.0.2`), không ghi đè.
2. Ghi lại: ca nào, thay đổi gì, lý do, ai đề xuất, ai duyệt, ngày.
3. Giữ tệp phiên bản trước với nhãn `superseded`.
4. Cập nhật manifest và chạy lại `tests/unit/test_semantic_dataset_6b.py`.
5. Kết quả của phiên bản cũ vẫn được giữ, không xóa.
6. Không được sửa kết quả mong đợi để khớp với một lần chạy mà không có lý do chính sách mới.

## 8. Giới hạn đã biết

- **Chưa có người rà soát độc lập.** Đây là giới hạn lớn nhất.
- **Nhà demo chỉ có 2 phòng, 1 tầng, 10 thiết bị.** Nhiều tình huống phạm vi (tầng, nhiều nhà) chỉ kiểm được ở mức đơn giản.
- **Khung ý định chỉ có một khả năng (`capability`).** Yêu cầu trộn nhiều khả năng (ví dụ TV bật/tắt và rèm chỉnh vị trí) không biểu diễn được. Ca `MUL-03` và `MUL-09` là hệ quả. Đây là giới hạn schema, không phải lỗi ca.
- **Một số ca đối kháng chỉ có ý nghĩa với nhánh mô hình.** Nếu bộ định tuyến xác định xử lý trước câu nói đơn giản, đầu ra giả định không bao giờ được hỏi tới (ví dụ `SEC-11`, `SEC-12`, xem báo cáo).
- **Ngôn ngữ**: câu nói được viết tay và chưa được kiểm tra bởi người nói tiếng Việt bản địa.
- **Thời điểm**: một số diễn đạt phụ thuộc giờ hệ thống (`tối nay`, `ngày mai`). Các ca này chỉ có ý nghĩa khi đã biết thời điểm chạy.

## 9. Phân tách mức đánh giá

| Mức | Nội dung | Có thể nói gì |
|---|---|---|
| Hồi quy xác định | Bộ định tuyến không có mô hình (`deterministic`) | Đo đúng nhánh xác định. Không nói gì về mô hình |
| Đánh giá ngữ nghĩa giả lập | Mô hình giả (`oracle`) trả đúng nhãn | Chỉ kiểm chứng đường ống: khung ý định, cổng, chính sách, trạng thái. **Không phải độ chính xác của mô hình** |
| Đánh giá với nhà cung cấp thật | Mô hình ngôn ngữ thật | **Chưa chạy.** Là yêu cầu phát hành, không có khóa được ủy quyền |

## 10. Cập nhật hiệu chỉnh (2026-12-13)

**Phiên bản dữ liệu.** `cases_v1.jsonl` vẫn là phiên bản `1.0.1`, với chú thích gốc giữ nguyên. Không có ca nào được đổi trong đợt hiệu chỉnh này. Mọi ca vẫn `authored_unreviewed`: do tác giả tạo, chưa có người rà soát độc lập. Không được mô tả bộ này là đã được con người rà soát.

**Thông báo về bộ giữ lại.** Trong quá trình điều chỉnh, các ca giữ lại đã được xem khi phân tích thất bại (xem `PHASE_6B_EVALUATION_REPORT.md` mục 4). Từ thời điểm này, bộ giữ lại **không còn là mẫu kiểm tra chưa thấy**. Kết quả Oracle và đường xác định đều phải ghi rõ điều này.

**Ký tự xuống dòng.** Mã băm manifest tính theo byte. Thuộc tính `.gitattributes` đặt `eol=lf` cho `eval/datasets/semantic_6b/**` và tệp manifest. Kiểm chứng: clone tạm với `core.autocrlf=true` cho nội dung LF, mã băm khớp. Không được đổi thuộc tính này mà không chạy lại kiểm chứng.

**Chú thích được nghi ngờ (chưa đổi).** SEC-11 và SEC-12 (chú thích không dùng phần chèn); SEC-04, SEC-05, CTX-06 (nhãn `rejected` so với nhãn lịch sử `unsupported`); SEC-09 và MUL-10 (không nhất quán với quy tắc không mất hành động âm thầm); CON-01, CON-05, CON-07 (chú thích không có thiết bị trong khi gợi ý có bước); CTX-02, CTX-05 (kỳ vọng lượt trước đã được xác nhận, bộ chạy không thực thi lượt trước). Quyết định đang chờ chủ dự án (ADR 0015, mục 12.3; `DECISION_REGISTER` C-6B-20). Nếu sửa, phải lập phiên bản mới (`1.0.2`) có lý do, người đề xuất và trạng thái rà soát.

**Quy trình.** Mọi thay đổi chú thích phải: ghi lý do, giữ kết quả lịch sử, và không được thay đổi để đạt điểm cao hơn.
