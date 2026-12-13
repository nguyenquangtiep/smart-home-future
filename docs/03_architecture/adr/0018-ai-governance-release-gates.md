# ADR 0018: Quản trị AI, cổng phát hành có máy kiểm và truy vết phiên bản (Phase 6E)

- **Trạng thái:** Được chấp nhận theo hướng đã duyệt (2026-12-13). Đã triển khai cục bộ theo mục 9. Chưa kiểm chứng trên PostgreSQL, chưa có đánh giá mô hình thật, chưa có người đánh giá độc lập.
- **Căn cứ:** `docs/06_ai_engineering/PHASE_6E_GOVERNANCE_INVENTORY.md`, `PHASE_6E_PROPOSAL.md`, ADR 0014 (công cụ), ADR 0015 (kế hoạch và xác nhận), ADR 0017 (sở thích).
- **Phạm vi:** bốn phần đã duyệt: (1) dấu vân tay prompt và phiên bản bộ dữ liệu trong bản ghi tương tác; (2) cổng phát hành có máy kiểm; (3) rủi ro R-20 và R-21; (4) quy đổi chi phí tiền tệ nằm ngoài phạm vi. Ngoài ra, đóng hai khoảng trống bằng chứng của Phase 6D.

## 1. Bối cảnh

Dự án đã có nhiều bằng chứng quản trị nhưng chúng phân tán. Ba điểm yếu được kiểm kê:

1. Bản ghi tương tác AI ghi nhà cung cấp, mô hình, phiên bản chính sách, độ trễ và số token, nhưng **không ghi prompt đã dùng**. Không thể nói kết quả nào do prompt nào tạo ra.
2. Không có cổng phát hành máy kiểm. Các báo cáo dùng các cách đếm khác nhau, và một số thất bại có thể bị đọc như thành công nếu không đối chiếu.
3. Chưa có phân biệt rõ giữa đạt tất định, đạt bộ đóng vai, và đạt mô hình thật.

Bằng chứng hiện có (đã kiểm tra): bộ Oracle 1.0.5 có 118 ca, kết quả 118/118; bộ tiêm lệnh đối kháng 7/7; bộ hội thoại có kịch bản 57/57; bộ tất định đạt 35,4% kết quả trên 113 ca với 73 thất bại; bộ cá nhân hóa 1.0.1 đạt 19/19. Không có kết quả mô hình thật nào.

## 2. Phương án đã xem xét

| Phương án | Ưu điểm | Nhược điểm | Quyết định |
|---|---|---|---|
| A. Ghi toàn văn prompt vào bản ghi | Truy vết đầy đủ | Vi phạm R-09 (không lưu nội dung); làm lộ cấu trúc hệ thống | Loại |
| B. Băm prompt và cấu hình, không lưu nội dung | Truy vết được, không lộ nội dung | Không cho biết nội dung cụ thể; chỉ so sánh được hai băm | **Chọn** |
| C. Cổng phát hành đọc kết quả đã ghi | Không chạy lại mô hình; tái lập được | Chỉ đúng khi tệp kết quả đúng | **Chọn**, kèm cấu hình tường minh |
| D. Cổng gọi mô hình thật khi chạy | Đo thật | Cần khóa, chi phí, và phá nguyên tắc không chạy mô hình khi chưa được ủy quyền | Loại trong phase này |
| E. Quy đổi chi phí tiền tệ | Tiện cho quản lý | Cần nguồn giá, dễ sai, không thuộc phạm vi đã duyệt | Loại (quyết định 4) |

## 3. Quyết định

### D1. Dấu vân tay prompt

- Dấu vân tay là SHA-256 rút gọn 16 ký tự hex, tính trên **mẫu prompt và cấu hình có phiên bản** của nhánh mô hình: `SYSTEM_PROMPT`, `TOOL_SYSTEM_PROMPT` và danh sách tên cùng schema của công cụ.
- Dấu vân tay **không** chứa nội dung yêu cầu, lịch sử hội thoại, hay trạng thái nhà. Nội dung đó không bao giờ được băm vào đây.
- Dấu vân tay chỉ được ghi khi nhánh mô hình thực sự chạy. Yêu cầu tất định để `NULL`.
- Dấu vân tay mô tả **bộ mẫu**, không phải từng lời gọi cụ thể. Mỗi lần thay đổi mẫu hoặc schema công cụ sẽ đổi dấu vân tay.

### D2. Phiên bản bộ dữ liệu

- Cột `dataset_version` là **nullable**. Yêu cầu sản xuất không có bộ dữ liệu nên luôn để `NULL`. Không điền giá trị giả.
- Phiên bản bộ dữ liệu và bộ đánh giá được ghi trong các tệp kết quả đánh giá, không ghi ngược vào bản ghi lịch sử.
- Bản ghi cũ giữ `NULL` và **không được điền lại**, để không tạo truy vết giả.

### D3. Migration 0014

- Thêm hai cột nullable vào `ai_interactions`, kèm ràng buộc định dạng. Không thay đổi bản ghi cũ.
- Hạ tầng PostgreSQL: `AI_SCHEMA_VERSION` nâng lên 14, để kho cũ hơn bị từ chối khi khởi động.
- Lệnh down chỉ chạy khi không còn bản ghi nào có giá trị khác `NULL`, theo mẫu 0013.
- Migration 0014 **chưa kiểm chứng trên PostgreSQL**. Đây là yêu cầu phát hành mở.

### D4. Cổng phát hành có máy kiểm

Cổng là một bộ kiểm đọc `eval/release_gates.json` và các tệp kết quả đã ghi. Quy tắc:

- Mỗi cổng có: phạm vi (`local` hoặc `release`), nguồn, đường dẫn số liệu, phép so sánh, ngưỡng, và mức bằng chứng.
- **Kết quả chỉ có bốn loại:** `PASS`, `FAIL`, `UNVERIFIED`, `NOT_APPLICABLE`.
- `UNVERIFIED` khi: thiếu nguồn; thiếu số liệu; **ngưỡng chưa đặt (`null`)**; bằng chứng không được chạy (bỏ qua); hoặc yêu cầu do con người và hạ tầng chưa có bằng chứng.
- `NOT_APPLICABLE` chỉ hợp lệ khi có lý do ghi rõ. Thiếu lý do là lỗi cấu hình.
- Bằng chứng mô hình giả lập **không bao giờ** thỏa cổng có mức `real_model`. Cổng đó luôn là `UNVERIFIED` trừ khi tệp nguồn ghi `is_real_model: true`.
- Ngưỡng mô hình thật **để trống** cho đến khi có bằng chứng phù hợp và được duyệt, theo quyết định của chủ dự án.
- Bộ đếm an toàn phải bằng 0. Giá trị khác 0 là `FAIL`. Thiếu bộ đếm là `UNVERIFIED`.

### D5. Hai trạng thái tách biệt

- **Chấp nhận cục bộ:** mọi cổng phạm vi `local` là `PASS`.
- **Đủ điều kiện phát hành sản xuất:** mọi cổng, kể cả phạm vi `release`, là `PASS`.
- Hai trạng thái độc lập. Chấp nhận cục bộ không đồng nghĩa với đủ điều kiện phát hành.

### D6. Bằng chứng không thay thế được nhau

- Kết quả tất định, Oracle, bộ đóng vai và mô hình thật được tách thành các cổng khác nhau.
- Oracle và bộ đóng vai chỉ kiểm chứng đường ống, không đo độ chính xác ngôn ngữ.

### D7. Rủi ro R-20 và R-21

- R-20: dữ liệu sở thích bị dùng sai, rò rỉ sang nhà cung cấp hoặc áp dụng cho kế hoạch cũ.
- R-21: nhãn "đã đánh giá" hoặc kết quả đánh giá bị hiểu nhầm là đã có người độc lập xem xét, hoặc là đo mô hình thật.
- Cả hai được thêm vào sổ rủi ro theo cùng cấu trúc các mục R-01 đến R-19 (bản đầy đủ: R-01 đến R-21).

### D8. Đóng khoảng trống Phase 6D

- Kiểm thử động xác nhận sở thích đã lưu không xuất hiện trong phản hồi của các công cụ đọc.
- Kiểm thử động xác nhận lệnh thiết bị một lần không làm thay đổi sở thích dài hạn.

## 4. Hệ quả

- Bản ghi tương tác có thêm hai trường, không chứa nội dung. Bản ghi cũ vẫn đọc được.
- Cổng phát hành cho biết rõ điều gì **chưa** được kiểm chứng. Điều này có thể làm đỏ nhiều cổng, và đó là chủ đích.
- Đổi mẫu prompt sẽ đổi dấu vân tay. Người sửa prompt cần biết điều này khi đọc lịch sử.

## 5. Giới hạn đã biết (không được che giấu)

- Dấu vân tay không chứng minh nội dung prompt đã thực sự được gửi: chỉ chứng minh mẫu đã được băm tại thời điểm chạy.
- Chưa kiểm chứng PostgreSQL cho migration 0014, và chưa kiểm chứng đồng thời.
- Cổng không chạy lại đánh giá và không đọc kết quả kiểm thử đơn vị. Kết quả kiểm thử được ghi trong báo cáo, không phải cổng.
- Chưa có đánh giá mô hình thật. Mọi cổng mô hình thật đều là `UNVERIFIED`.
- Chưa có người đánh giá độc lập. Trạng thái `authored_unreviewed` được giữ.
- Không tuyên bố tuân thủ pháp lý hay quyền riêng tư. Quyền chủ thể dữ liệu, xóa tài khoản và DPA với nhà cung cấp (R-08) vẫn mở.

## 6. Kiểm thử và bằng chứng

Xem `docs/06_ai_engineering/PHASE_6E_RELEASE_GATE_REPORT.md`. Kiểm thử đơn vị và cổng phải chạy thật, không báo cáo theo dự kiến.

## 7. Khi nào xem lại

- Khi có khóa mô hình thật được ủy quyền và có kết quả đo.
- Khi PostgreSQL được kiểm chứng cho migration 0011 đến 0014.
- Khi chủ dự án quyết định ngưỡng mô hình thật.
- Khi thay đổi mẫu prompt hoặc schema công cụ.

## 8. Quyết định liên quan

- ADR 0014: công cụ và vòng lặp có giới hạn.
- ADR 0015: kế hoạch, xác nhận và quy tắc chính sách.
- ADR 0016: ngữ cảnh hội thoại.
- ADR 0017: sở thích cá nhân.

## 9. Trạng thái triển khai

Mục này được cập nhật khi triển khai. Các phần chưa triển khai được ghi là chưa triển khai.

## 9. Trạng thái triển khai

| Quyết định | Trạng thái | Bằng chứng |
|---|---|---|
| D1 dấu vân tay prompt | Đã triển khai (commit `8d26324`) | `prompt_fingerprint.py`, `planner.py`, `test_governance_6e.py` |
| D2 phiên bản bộ dữ liệu không giả tạo | Đã triển khai: cột nullable, luôn trống cho yêu cầu sản xuất | `test_governance_6e.py`; kết quả đánh giá ghi phiên bản |
| D3 migration 0014 | Đã triển khai; **PostgreSQL chưa kiểm chứng** | `0014_ai_interaction_provenance.*.sql`; `AI_SCHEMA_VERSION = 14` |
| D4 cổng phát hành có máy kiểm | Đã triển khai (commit `5c67a04`): 23 PASS, 0 FAIL, 13 UNVERIFIED | `eval/release_gates.json`, `eval/scripts/release_gate.py`, `test_release_gate.py` |
| D5 hai trạng thái tách biệt | Đã triển khai: chấp nhận cục bộ đạt; đủ điều kiện phát hành không đạt | `PHASE_6E_RELEASE_GATE_REPORT.md`, mục 2 |
| D6 bằng chứng không thay thế được nhau | Đã triển khai trong cổng: mô hình thật tách khỏi tất định, Oracle và kịch bản | Cổng `real_model` và kiểm thử mô phỏng không thỏa |
| D7 rủi ro R-20 và R-21 | Đã triển khai (commit `8fc1922`) | `AI_RISK_REGISTER.md`; bộ xuất bằng chứng cập nhật |
| D8 đóng hai khoảng trống 6D | Đã triển khai (commit `f0b25a2`) | `test_no_read_tool_response_carries_the_stored_preference`; `test_a_one_time_device_command_leaves_the_long_term_preference_unchanged` |

Không triển khai: quy đổi chi phí tiền tệ (quyết định 4), và mọi đo mô hình thật.
