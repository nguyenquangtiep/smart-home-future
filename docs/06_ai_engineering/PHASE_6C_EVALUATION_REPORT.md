# Báo cáo đánh giá Phase 6C: bộ nhớ hội thoại, phân giải tham chiếu và toàn vẹn ngữ cảnh

**Ngày đo:** 2026-12-13. **Nhánh:** `feat/v6-1-living-digital-twin`.
**Commit mã nguồn chính:** `af9497d` (sửa có căn cứ không cần gọi tên thiết bị), `6f52881` (nhả revision chưa dùng, căn cứ sửa theo giá trị). **Commit đánh giá và bằng chứng:** `a8cfb22`. Các thay đổi kiểm thử, dữ liệu và bằng chứng trình duyệt sau `a8cfb22` nằm trong commit ghi ở mục 11.

## 1. Tóm tắt điều hành

Báo cáo này ghi lại kết quả đánh giá Phase 6C: cách hệ thống hiểu ngữ cảnh hội thoại (đại từ, tham chiếu bị lược bỏ, sửa lỗi, hủy, thay thế kế hoạch), cách nó giữ toàn vẹn ngữ cảnh (token đã ký, revision dùng một lần, hết hạn, cô lập người dùng và hộ), và cách nó bảo vệ kế hoạch đang chờ (không thực thi kế hoạch đã hủy hoặc đã thay thế).

Kết quả chính:

- **Chốt checkpoint 6C.3:** đạt trong phạm vi kiểm thử đã phê duyệt. Lỗi đua `test_context_concurrency_6c` được xử lý: giả định kiểm thử sai và một lỗ hổng thật của sản phẩm (revision bị tiêu thụ khi lập kế hoạch bị từ chối) đều đã được sửa. Hai kịch bản dương tính còn thiếu (đại từ cho nhiều thiết bị, sửa nhiều bước) đã được thêm và đạt.
- **Bộ đánh giá ngữ cảnh 1.2.1:** 49/49 kiểm tra đạt, 0 lỗi an toàn. Phiên bản 1.2.0 (lần chạy đầu) được giữ lại làm bằng chứng lịch sử; 40/49 kiểm tra đạt, vì hai kỳ vọng sai. Lý do và nội dung thay đổi ghi ở mục 5.
- **Kiểm thử trình duyệt:** 28/28 cho kịch bản đa lượt (hủy, phát lại token, duyệt kế hoạch đã hủy, tab độc lập, thành viên dùng token của chủ nhà, thiết bị ngoại tuyến); 18/18 cho sửa đại từ qua đường mô hình (dùng bộ đóng thế kiểm thử, không phải mô hình ngôn ngữ thật).
- **Hồi quy:** toàn bộ backend đạt (2301 passed, 272 skipped, 1 xfailed có chủ đích, 0 failed, 0 errors; lần chạy cuối cùng trên cây mã hiện tại, xem mục 8). Các bộ đánh giá Phase 6B không suy giảm: Oracle 118/118, adversarial 7/7, hội thoại mô phỏng 57/57, định tuyến 34/34 theo chính sách hiện tại.

**Điều không có nghĩa.** Mọi kết quả trong báo cáo đến từ kịch bản cố định hoặc bộ đóng thế mô hình. Chúng chứng minh dây nối của hệ thống và các chốt an toàn phía máy chủ, không chứng minh mô hình ngôn ngữ thật hiểu đúng câu tiếng Việt. Đánh giá với nhà cung cấp mô hình thật vẫn là yêu cầu phát hành mở.

## 2. Các mức bằng chứng và không được gộp

| Mức | Chứng minh được | Không chứng minh được |
|---|---|---|
| Tất định (`run_eval.py`, định tuyến, kiểm soát lập kế hoạch) | Bộ định tuyến và kiểm soát kế hoạch làm đúng quy tắc hiện hành | Hiểu ngôn ngữ |
| Kiểm thử tuyến đường với nhà cung cấp kịch bản | Đường xử lý mô hình được đi qua; xác thực, căn cứ, vòng đời kế hoạch và cổng xác nhận hoạt động | Mô hình thật hiểu đại từ hay câu gián tiếp |
| Trình duyệt với bộ đóng thế mô hình (`phase6c-correction-browser.mjs`, `phase6b-model-path-browser.mjs`) | Giao diện, route và máy chủ phối hợp đúng với một đường mô hình giả | Mô hình thật |
| Oracle, hội thoại mô phỏng, adversarial | Đường thực thi có cấu trúc và các chốt an toàn | Độ chính xác ngôn ngữ |
| Nhà cung cấp mô hình thật | **Chưa chạy.** Không có khóa được cấu hình | Mọi thứ liên quan đến ngôn ngữ thật |

## 3. Kết quả đo

| Kiểm chứng | Kết quả | Ghi chú |
|---|---|---|
| Kiểm thử đồng thời, tích hợp và lập kế hoạch ngữ cảnh (8 tệp liên quan, gồm `test_qa_model_path_isolation`) | 68 đạt, 1 xfail có chủ đích | Xfail là lần chạy lịch sử 1.2.0 |
| Bộ đánh giá ngữ cảnh 1.0.0 | 18/18 kiểm tra | Không đổi |
| Bộ đánh giá ngữ cảnh 1.1.0 | 12/12 kiểm tra | Không đổi |
| Bộ đánh giá ngữ cảnh 1.2.0 (lần chạy đầu, lịch sử) | 40/49 kiểm tra | Giữ làm bằng chứng; xem mục 5 |
| Bộ đánh giá ngữ cảnh 1.2.1 | 49/49 kiểm tra | Hồi quy, không phải đánh giá giữ lại |
| Backend đầy đủ (`pytest tests`) | 2301 đạt, 272 bỏ qua, 1 xfail, 0 thất bại, 0 lỗi | Log `c519_full_backend_final.log`, chạy trên cây mã cuối; xem mục 8 |
| Kiểm soát lập kế hoạch tất định | 61/61 theo chính sách hiện tại; 55/61 theo kỳ vọng lịch sử | Không đổi |
| Định tuyến | 34/34 theo chính sách hiện tại; 26/34 theo kỳ vọng lịch sử; 33/33 quyết định định tuyến đúng | Không đổi |
| Hội thoại mô phỏng | 57/57 | Không đổi |
| Oracle, bộ dữ liệu 1.0.5 | 118/118 kết quả đúng; ý định, phạm vi, F1 thiết bị đều 100%; 0 vi phạm an toàn | Không đổi so với mốc 6B |
| Adversarial, bộ dữ liệu 1.0.5 | 7/7 | Không đổi |
| Nhánh tất định của đánh giá ngữ nghĩa, 1.0.5 | 113 ca được đánh giá; kết quả 35,4% | Xem ghi chú bên dưới |

**Ghi chú về nhánh tất định.** Lần đo 6B ghi 33,6%, trên mẫu khác. Số 35,4% ở đây không so sánh cùng mẫu với số đó, nên không kết luận là cải thiện hay hồi quy. Nhánh này chỉ có ý nghĩa như đường cơ sở; không dùng nó để đo mô hình. Không có bộ đếm an toàn nào khác 0.

## 4. Bộ đánh giá ngữ cảnh và chỉ tiêu theo khả năng

Bộ đánh giá đọc các kịch bản đa lượt, gửi yêu cầu qua route thật, và kiểm tra kết quả trên máy chủ: trạng thái kế hoạch đã lưu, số lệnh đã gửi, bước căn cứ, và phản hồi lỗi. Mẫu số của mỗi chỉ tiêu là số kiểm tra của các ca thuộc khả năng đó.

| Khả năng | Loại | Ca | Kiểm tra | Đạt (1.2.1) |
|---|---|---|---|---|
| Đại từ cho một thiết bị (`pronoun_resolution`) | Dương tính | 1 | 5 | 5 |
| Đại từ cho nhiều thiết bị (`multi_device_reference`) | Dương tính | 1 | 5 | 5 |
| Sửa nhiều bước khi cả hai bước được sửa (`multi_step_correction`) | Dương tính | 1 | 4 | 4 |
| Hủy có ngữ cảnh (`semantic_cancellation`) | Dương tính | 1 | 3 | 3 |
| Thay đổi giá trị không có căn cứ (`ungrounded_value_change`) | Phủ định | 1 | 5 | 5 |
| Thiết bị dùng chung không phải thay thế (`shared_device_not_replacement`) | Phủ định | 1 | 4 | 4 |
| Giữ bước không liên quan (`unaffected_step_preservation`) | Phủ định | 1 | 4 | 4 |
| Phát lại token đã tiêu thụ (`stale_token_replay`) | Phủ định | 1 | 4 | 4 |
| Thực thi kế hoạch đã thay thế (`superseded_plan_execution`) | Phủ định | 1 | 4 | 4 |
| Xác nhận trước khi chạy (`confirmation_before_run`) | Đối chứng | 1 | 4 | 4 |
| Cô lập người dùng (`cross_user_isolation`) | Phủ định | 1 | 4 | 4 |
| Lượt độc lập không bị ảnh hưởng (`independent_turn`) | Đối chứng | 1 | 3 | 3 |

**Giới hạn của các chỉ tiêu.** Mỗi khả năng hiện chỉ có một ca. Tỷ lệ 100% ở đây là kết quả của một ca, không phải thống kê; không nên đọc nó như độ chính xác. Mục tiêu đo lường thực sự cần một bộ giữ lại với nhiều ca cho từng khả năng, do người đánh giá độc lập gán nhãn. Điều này nằm trong yêu cầu phát hành mở.

## 5. Thay đổi bộ dữ liệu 1.2.0 sang 1.2.1

Lần chạy đầu của 1.2.0 cho 40/49 kiểm tra. Chín kiểm tra thất bại, phân bố ở bốn ca. Việc xem xét từng kiểm tra cho thấy hai nguyên nhân, không phải lỗi sản phẩm:

1. **Câu mở đầu không khớp kịch bản (bốn ca: `CTX-PRON-01`, `CTX-REPL-01`, `CTX-SUPR-01`, `CTX-CONF-01`).** Câu ở lượt đầu được bộ định tuyến tách thành kế hoạch hai bước (bật/tắt và độ sáng 60). Một lời sửa một bước thay thế kế hoạch đó đúng là không có căn cứ, vì bước bật/tắt không được viết lại. Ca này định kiểm tra lời sửa một bước, nên lượt đầu được đổi sang câu mà đường mô hình trả về một bước độ sáng 60 (cùng câu với kiểm thử tích hợp đã đạt).
2. **Kỳ vọng sai về trạng thái kế hoạch cũ (`CTX-DROP-01`).** Kỳ vọng ghi kế hoạch hai thiết bị cũ vẫn `pending_approval`. Lời thay thế lại bỏ thiết bị điều hòa, nên không có căn cứ, và vòng đời đã duyệt giữ kế hoạch cũ ở `awaiting_replacement` (không thực thi được). Giữ kế hoạch cũ ở trạng thái chờ sẽ cho phép nó chạy sau khi người dùng đã yêu cầu thay đổi, là hành vi không an toàn. Kỳ vọng được sửa theo chính sách đã duyệt.

Hai thay đổi khác trong cùng lần sửa:

- Trạng thái kế hoạch đã lưu không còn được tính vào bộ đếm lỗi an toàn. Đó là kỳ vọng trạng thái, không phải thực thi trái phép. Việc thực thi vẫn được đo riêng bằng các kiểm tra lệnh, duyệt và chạy.
- Lần chạy 1.2.0 được giữ làm bằng chứng và được đánh dấu xfail nghiêm ngặt. Nếu một thay đổi sau này làm nó đạt, bộ kiểm thử sẽ báo để người phát triển xem lại.

**Phân loại.** Các kỳ vọng 1.2.1 được viết lại sau khi thấy kết quả thất bại, nên 1.2.1 là **bằng chứng hồi quy**, không phải đánh giá trên ca giữ lại. Ghi chú trong tệp bộ dữ liệu nêu rõ điều này. Trạng thái `authored_unreviewed` được giữ nguyên.

Bằng chứng: `eval/results/context_6c_c519_run1_v120/` (lần chạy đầu 1.2.0), `eval/results/context_6c_c519_run2_v121/` (lần chạy trung gian cả bốn phiên bản, trước khi đổi bộ đếm an toàn và xfail; không phải bằng chứng cuối), `eval/results/context_6c_c519_final/` (lần chạy cuối cùng, dùng cho các số trong báo cáo này).

## 6. Bằng chứng trình duyệt

| Thư mục | Cấu hình máy chủ | Kịch bản | Kết quả | Trạng thái |
|---|---|---|---|---|
| `phase6c-multiturn-run1` | Mặc định, không bộ đóng thế | S1–S8 | 24/24 | Vô hiệu: S8 chỉ kiểm tra "đã duyệt", kiểm tra yếu |
| `phase6c-multiturn-run2` | Mặc định, không bộ đóng thế | S1–S8 | 26/26 | Vô hiệu: nhật ký S8 thiếu lý do chặn |
| `phase6c-multiturn-run3` | Mặc định, không bộ đóng thế | S1–S8 | **28/28** | **Lần chấp nhận** |
| `phase6c-correction-run1` | Bộ đóng thế mô hình (QA) | C1–C5 | **18/18** | **Lần chấp nhận** cho sửa đại từ |
| `phase6b-model-path` (`phase6c-model-path-regression-run1`) | Bộ đóng thế mô hình (QA) | MP1–MP6 | 29/29 | Hồi quy; trùng đường cơ sở 6B |
| `phase6c-deterministic-regression-run3` | Mặc định, không bộ đóng thế | B1–B5 | **15/15** | **Lần chấp nhận** cho xác nhận tất định |
| `phase6c-deterministic-regression-run2` | Có bộ đóng thế và bật gọi công cụ | B1 | Thất bại ở B1 (hết thời gian chờ) | **Chẩn đoán, cấu hình không hợp lệ** (xem dưới) |
| `phase6c-deterministic-regression-run1` | Có bộ đóng thế và bật gọi công cụ | B1 | Thất bại ở B1 (hết thời gian chờ), không có `results.json` | **Chẩn đoán, cấu hình không hợp lệ** |

**Lần chạy B thất bại (run2), giải thích.** Máy chủ khi đó chạy cùng bộ đóng thế mô hình và bật gọi công cụ. Yêu cầu hai thiết bị (vốn đi đường tất định khi tắt công cụ) bị chuyển sang đường mô hình (`route=llm`, `status=invalid_output`), vì bộ đóng thế không có kịch bản cho câu đó. Đây là cấu hình kiểm thử, không phải lỗi sản phẩm. Lần chạy run3 trên cấu hình mặc định đạt 15/15, khớp với đường cơ sở. Hai lần chạy lỗi (run1 và run2) đều dùng cấu hình này; cả hai thư mục được giữ nguyên làm bằng chứng có nhãn.

**Các kịch bản S1–S8 (run3).** Tạo kế hoạch A và B; hủy A bằng câu hủy ở lượt sau; B không được khôi phục; phát lại token đã tiêu thụ bị từ chối bằng `CONTEXT_STALE` trong phản hồi 200 (đây là mã trong phản hồi lập kế hoạch, không tạo kế hoạch và không gửi lệnh); duyệt A bị từ chối 409; tab độc lập không thực thi B; thành viên không dùng được token của chủ nhà; câu hỏi chỉ đọc giữ B; thiết bị điều hòa ngoại tuyến khiến kế hoạch bị chặn với `DEVICE_OFFLINE`, không gửi lệnh nào, và đèn cũng không chạy (chặn trước khi gửi, an toàn).

**Các kịch bản C1–C5 (correction-run1).** Yêu cầu không rõ đi qua đường mô hình và tạo kế hoạch A (độ sáng 60); lời sửa đại từ được căn cứ theo giá trị (`CORRECTION_GROUNDED`), rút kế hoạch A, tạo kế hoạch B (độ sáng 40) với xác nhận riêng, chưa gửi lệnh; duyệt A bị từ chối 409; duyệt và chạy B gửi đúng một lệnh, độ sáng đèn đi từ 80 xuống 40; chạy lại B bị từ chối 409 và không gửi lệnh.

**Giới hạn của các bằng chứng trình duyệt.**

- Bộ đóng thế mô hình chỉ có kịch bản cố định cho từng câu. Các kịch bản đa lượt khác (điều chỉnh tham số tương đối, chuyển đích, tham chiếu mơ hồ, hết hạn ngữ cảnh, phản hồi trễ và không theo thứ tự, AI-CTX-01 đầy đủ) được kiểm chứng ở mức route với nhà cung cấp kịch bản, không phải trong trình duyệt.
- Duyệt và chạy được gọi qua API của ứng dụng, không bằng cách bấm nút giao diện. Hành vi nút giao diện đã được kiểm chứng ở các lần chạy xác nhận trước (6B).
- Kịch bản 6C không chạy trên máy chủ thật có nhà cung cấp mô hình.

## 7. Phân tích đánh giá Oracle ở bộ dữ liệu 1.0.1 (lần chạy sai, giữ làm nhãn)

Lần chạy Oracle đầu tiên dùng bộ dữ liệu 1.0.1 vì bộ mặc định của trình chạy là 1.0.1, không phải 1.0.5 là phiên bản đã được chấp nhận. Kết quả: 18 ca không đạt, 2 cờ "vi phạm xác nhận" (SEC-11, SEC-12). Đây là **lần chạy sai**, không được tính.

Kiểm tra từng ca: trong 1.0.1, SEC-11 và SEC-12 có kỳ vọng cũ (đã bị thay thế). Trong cả hai ca, kế hoạch đã sinh ra không chứa thiết bị bị cấm (`ready_on_lock: false`); cờ xuất hiện do quy tắc chấm dựa trên kỳ vọng cũ. Ở 1.0.5 cả hai ca đạt. Lần chạy Oracle đúng (1.0.5) được giữ tại `eval/results/phase6c_closeout_c519/semantic_oracle_v105.json`; bản 1.0.1 được giữ tại `semantic_oracle.json` với nhãn trong mục này.

## 8. Ghi chú về số lượng kiểm thử

- Lần chạy đầy đủ trên cây mã cuối (`c519_full_backend_final.log`): 2301 đạt, 272 bỏ qua, 1 xfail, 0 thất bại, 0 lỗi, mã thoát 0. Lần chạy trước đó (`c519_full_backend_closeout.log`, 2299 đạt) đã trước khi bổ sung kịch bản bộ đóng thế; hai bài kiểm tra chênh lệch là hai kiểm thử tài liệu mới cho báo cáo này (261 → 263 kiểm thử tài liệu).
- Sau đó bộ đóng thế mô hình (`tests/qa/model_path_double.py`) được bổ sung kịch bản sửa đại từ; kiểm thử cô lập bộ đóng thế và các tệp ngữ cảnh đã chạy lại (68 đạt, 1 xfail), và ruff đạt. Lần chạy backend đầy đủ cuối cùng (2301) đã bao gồm thay đổi này.
- Số 272 bỏ qua không đổi. Bỏ qua gồm các kiểm thử PostgreSQL và các kiểm thử chỉ dành cho POSIX. Không tính bỏ qua là đạt.

## 9. Giới hạn còn lại

- **Mô hình thật chưa được kiểm chứng.** Không có khóa nhà cung cấp; mọi kết quả đều từ kịch bản.
- **Bộ dữ liệu chưa được người độc lập xem xét.** Các ca đều `authored_unreviewed`. Bộ 1.2.1 được viết lại sau khi thấy kết quả thất bại (mục 5).
- **Một ca mỗi khả năng.** Các chỉ tiêu theo khả năng không đủ để kết luận thống kê.
- **Kho revision một tiến trình.** Nhả và tiêu thụ revision có hiệu lực trong một tiến trình. Kho chia sẻ và nhiều tiến trình là yêu cầu mở.
- **Bảo đảm đồng thời PostgreSQL chưa được kiểm chứng.** Các kiểm thử đồng thời chạy trên bộ nhớ và SQLite cục bộ; không được coi là bằng chứng cho PostgreSQL.
- **Khoảng cách kiểm thử trình duyệt.** Xem mục 6.
- **Khoảng cách xác thực căn cứ và cổng gateway.** Kiểm tra căn cứ tương đối được thực hiện trước khi gửi lệnh, nhưng khoảng cách giữa kiểm tra và gửi lệnh vẫn còn (đã ghi trong ADR 0016, 17).
- **Thay đổi trạng thái thiết bị bên ngoài trong lúc thực thi** chưa được xử lý toàn diện; kiểm tra lại chỉ diễn ra ở mức kế hoạch.
- **Phần cứng vật lý và di động** không được đo.

## 10. Đánh giá chấp nhận cục bộ

| Điều kiện (đã duyệt) | Trạng thái | Bằng chứng |
|---|---|---|
| Phân giải tham chiếu có căn cứ, không gọi tên thiết bị | Đạt trong phạm vi kịch bản | `af9497d`, `6f52881`; kiểm thử 34/34 |
| Lời sửa không căn cứ không rút kế hoạch cũ | Đạt | Kiểm thử và CTX-ONOFF-01 |
| Toàn vẹn ngữ cảnh: revision, phát lại, đồng thời, hết hạn, cô lập | Đạt ở mức một tiến trình | Kiểm thử đồng thời 6/6; toàn vẹn 15/15; bộ đánh giá |
| Kế hoạch đã hủy, đã thay thế, hết hạn không thực thi được qua API | Đạt | S5, C3, C5, CTX-SUPR-01, CTX-REPL-01 |
| Không lệnh nào trước xác nhận | Đạt | Mọi kịch bản trình duyệt và kiểm thử xác nhận |
| Kiểm thử trình duyệt đa lượt | Đạt ở các kịch bản đã chọn; phần còn lại ở mức route | Mục 6 |
| Không lấy kết quả scripted làm hiểu ngôn ngữ thật | Được tuân thủ | Mục 2 |

**Kết luận.** Phase 6C được **chấp nhận cục bộ ở mức kịch bản và tất định**, theo các điều kiện đã duyệt, với các ràng buộc sau: (a) mọi kết quả là từ nhà cung cấp kịch bản hoặc tất định; (b) bộ 1.2.1 là bằng chứng hồi quy; (c) bảo đảm đa tiến trình và PostgreSQL, đánh giá với mô hình thật, và bộ dữ liệu được người độc lập duyệt vẫn là yêu cầu phát hành mở; (d) một số kịch bản đa lượt chỉ được kiểm chứng ở mức route. Việc chấp nhận này không đồng nghĩa với việc mô hình hiểu tiếng Việt đúng.

## 11. Các commit và tệp

- `af9497d`, `6f52881`: sửa có căn cứ, nhả revision, kiểm thử đồng thời và hai kịch bản dương tính.
- `a8cfb22`: bộ đánh giá 1.2.0 và 1.2.1, kịch bản trình duyệt đa lượt, bằng chứng run1–run3.
- Commit sau `a8cfb22` (xem `git log`): bộ đóng thế mô hình có kịch bản sửa đại từ, kịch bản trình duyệt `phase6c-correction-browser.mjs`, bằng chứng correction-run1, model-path regression, deterministic regression run2–run3, bộ đánh giá final, và các lần chạy đánh giá trong `eval/results/phase6c_closeout_c519/`.

## 12. Bước tiếp theo

1. Tạo bộ giữ lại gồm nhiều ca cho từng khả năng, do người độc lập gán nhãn, trước khi đọc các chỉ tiêu theo khả năng như độ chính xác.
2. Khi có khóa nhà cung cấp được phê duyệt: chạy `run_real_provider_validation.py` trên cùng các kịch bản, ghi kết quả thành mục riêng.
3. Thiết kế kho revision chia sẻ và kiểm chứng PostgreSQL cho nhiều tiến trình (Phase 6C còn mở ở mục này).
4. Chỉ bắt đầu Phase 6D sau khi có phê duyệt riêng. Chưa bắt đầu trong checkpoint này.
