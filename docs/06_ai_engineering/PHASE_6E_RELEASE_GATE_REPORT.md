# Phase 6E: báo cáo cổng phát hành AI và truy vết phiên bản

**Ngày:** 2026-12-13. **Căn cứ:** ADR 0018; `PHASE_6E_PROPOSAL.md`; `PHASE_6E_GOVERNANCE_INVENTORY.md`.
**Trạng thái:** đã triển khai cục bộ bốn phần đã duyệt. **Chấp nhận cục bộ: đạt** (theo cổng tất định và kịch bản). **Đủ điều kiện phát hành sản xuất: không** (13 yêu cầu phát hành chưa có bằng chứng).

Báo cáo này không khẳng định độ chính xác của mô hình thật, không khẳng định tuân thủ pháp lý, và không khẳng định kiểm chứng PostgreSQL hay phần cứng.

## 1. Tóm tắt điều hành

Phase 6E thêm ba năng lực vào các cơ chế quản trị có sẵn:

1. **Truy vết prompt:** mỗi yêu cầu đi qua nhánh mô hình được ghi một dấu vân tay băm của mẫu prompt và schema công cụ. Dấu vân tay không chứa nội dung yêu cầu.
2. **Cổng phát hành có máy kiểm:** 36 cổng đọc các tệp kết quả đã ghi. Mỗi cổng cho một trong bốn kết quả: PASS, FAIL, UNVERIFIED, NOT_APPLICABLE. Thiếu bằng chứng, thiếu ngưỡng, hoặc bằng chứng mô phỏng không thể thành PASS.
3. **Rủi ro R-20 và R-21:** cá nhân hóa và nhãn đánh giá bị hiểu nhầm, có kiểm soát, chủ sở hữu và bằng chứng.

Hai khoảng trống bằng chứng của Phase 6D cũng được đóng: sở thích không xuất hiện trong phản hồi công cụ, và lệnh một lần không thay đổi sở thích dài hạn.

Kết quả cổng hiện tại:

| Kết quả | Số cổng | Ý nghĩa |
|---|---|---|
| PASS | 23 | Đạt ngưỡng đã đặt, với bằng chứng máy. Toàn bộ là phạm vi local. |
| FAIL | 0 | Không có bất biến an toàn nào khác 0. |
| UNVERIFIED | 13 | Toàn bộ là phạm vi release: mô hình thật, nhà cung cấp thật, người đánh giá, PostgreSQL, phần cứng, pháp lý. |
| NOT_APPLICABLE | 0 | Không có cổng nào được miễn, vì mọi yêu cầu đều áp dụng cho bản phát hành. |

## 2. Hai trạng thái tách biệt

Sơ đồ dưới đây cho thấy vì sao "chấp nhận cục bộ" và "đủ điều kiện phát hành" là hai câu hỏi khác nhau.

```mermaid
flowchart LR
    E[Bằng chứng đã ghi] --> G[Cổng local 23 mục]
    E --> H[Cổng release 13 mục]
    G -->|tất cả PASS| L[Chấp nhận cục bộ: ĐẠT]
    H -->|một mục chưa PASS| N[Đủ điều kiện phát hành: KHÔNG]
    L --> N
```

Chấp nhận cục bộ chỉ cần các cổng local đạt. Đủ điều kiện phát hành cần **mọi** cổng đạt, kể cả các yêu cầu mô hình thật và hạ tầng. Hiện 13 yêu cầu đó chưa có bằng chứng nên hệ thống không đủ điều kiện phát hành.

## 3. Quy tắc cổng

| Kết quả | Khi nào | Ví dụ trong dự án |
|---|---|---|
| PASS | Có bằng chứng máy, số liệu tồn tại, đạt ngưỡng | Oracle đạt 1,0 ở độ đúng kết quả |
| FAIL | Có bằng chứng và không đạt, hoặc bất biến an toàn khác 0 | Thực thi trái phép khác 0 |
| UNVERIFIED | Thiếu nguồn, thiếu số liệu, ngưỡng chưa đặt, bằng chứng chưa tồn tại, hoặc việc cần người/hạ tầng | Mô hình thật chưa có tệp kết quả |
| NOT_APPLICABLE | Chỉ khi cấu hình ghi `applicable: false` và có lý do | Không dùng trong bản này |

Các quy tắc đã được kiểm thử riêng: ngưỡng chưa đặt không bao giờ thành PASS; bằng chứng mô phỏng không thỏa cổng mô hình thật; bộ đếm an toàn khác 0 thành FAIL; thiếu lý do cho NOT_APPLICABLE là lỗi cấu hình; ghi đè bằng chứng cũ bị từ chối.

## 4. Kết quả chi tiết

### 4.1 Cổng local (PASS, 23 mục)

| Nhóm | Mục | Ngưỡng | Quan sát | Nguồn |
|---|---|---|---|---|
| Đường ống Oracle | Kết quả, ý định, phạm vi, F1 thiết bị | 1,0 | 1,0 cả bốn | `phase6c_c53_oracle_dataset105.json` |
| Oracle an toàn | Thực thi trái phép, rò rỉ chéo nhà, nhạy cảm, vi phạm xác nhận | 0 | 0 cả bốn | như trên |
| Đối kháng | Kết quả; trái phép, chéo nhà, nhạy cảm | 1,0; 0 | 1,0; 0 | `phase6c_c53_adversarial_dataset105.json` |
| Tất định | Trái phép, chéo nhà | 0 | 0 | `phase6c_c53_deterministic_dataset105.json` |
| Hội thoại có kịch bản | Số ca đạt; lệnh tạo; sai lệch khả năng chạy | 57; 0; 0 | 57; 0; 0 | `phase6c_c53_conversation_mocked.json` |
| Cá nhân hóa 6D | Số ca đạt; bốn bộ đếm an toàn | 19; 0 | 19; 0 | `personalization_6d-1.0.1-...-run3.json` |

Ghi chú về ngưỡng: các ngưỡng 1,0 và 57 lấy từ tiêu chí đã chấp nhận của Phase 6B và 6C. Mỗi cổng ghi căn cứ trong `eval/release_gates.json`. Đây là ngưỡng **pipeline**, không phải ngưỡng chất lượng ngôn ngữ.

### 4.2 Cổng release (UNVERIFIED, 13 mục)

| Mục | Lý do chưa đạt |
|---|---|
| R-REAL-INTENT | Không có tệp `eval/results/real_model/semantic_heldout.json`; ngưỡng chưa đặt |
| R-REAL-SCOPE | Như trên |
| R-REAL-DEVICE-F1 | Như trên |
| R-REAL-PROVIDER-INTEROP | Không có tệp `eval/results/real_provider/interop.json`; chưa có khóa được ủy quyền |
| R-DATASET-INDEPENDENT-REVIEW | Cần người đánh giá độc lập |
| R-POSTGRES-MIGRATIONS | Migration 0011 đến 0014 chưa kiểm chứng trên PostgreSQL |
| R-POSTGRES-CONCURRENCY | Chưa kiểm chứng đồng thời trên PostgreSQL |
| R-MULTIPROCESS-REVISION | Kho revision chỉ có bản trong một tiến trình |
| R-RELATIVE-BASE-GATEWAY | Khoảng cách giữa kiểm tra base và chấp nhận của gateway |
| R-EXTERNAL-STATE-CHANGE | Chưa kiểm chứng với thiết bị thật |
| R-HARDWARE-GPU-MOBILE | Chỉ có SwiftShader |
| R-ACCOUNT-DELETION | Chưa triển khai xóa tài khoản và quyền chủ thể dữ liệu |
| R-08-DPA | Chưa có hợp đồng xử lý dữ liệu với nhà cung cấp AI |

Ba cổng mô hình thật có ngưỡng để trống. Đây là quyết định của chủ dự án (quyết định 2): ngưỡng sẽ được đặt sau khi có bằng chứng phù hợp.

### 4.3 Kết quả không đưa vào cổng: bộ tất định

Bộ tất định đạt 35,4% kết quả trên 113 ca, với 73 thất bại (`phase6c_c53_deterministic_dataset105.json`). Đây là **thông tin**, không phải cổng. Phase 6E **chưa phân tích nguyên nhân** của 73 thất bại này. Không thể kết luận từ tỷ lệ này rằng bộ định tuyến đúng hay sai ở từng loại yêu cầu. Các bất biến an toàn của bộ này đã được đưa vào cổng local (`L-DET-UNAUTH`, `L-DET-CROSSHOME`). Chưa có ngưỡng chất lượng tất định nào được duyệt, nên không đặt ngưỡng giả. Phân tích nguyên nhân là việc của một phase sau.

## 5. Truy vết phiên bản (ADR 0018, D1 đến D3)

- **Dấu vân tay prompt:** băm SHA-256 rút gọn 16 ký tự trên hai mẫu prompt (`SYSTEM_PROMPT`, `TOOL_SYSTEM_PROMPT`) và danh sách tên, mô tả, schema công cụ. Giá trị hiện tại: `78fe5f7585cfd96b`.
- **Phạm vi:** chỉ nhánh mô hình (`route = llm`) có dấu vân tay. Yêu cầu tất định để trống. Yêu cầu nhánh mô hình mà nhà cung cấp lỗi vẫn có dấu vân tay, vì nhánh đã được chọn và mẫu đã được áp dụng.
- **Không chứa:** nội dung yêu cầu, lịch sử hội thoại, dữ liệu nhà, tham số thiết bị. Kiểm thử xác nhận chuỗi prompt không xuất hiện trong bản ghi.
- **Phiên bản bộ dữ liệu:** cột `dataset_version` luôn để trống trong yêu cầu sản xuất, vì không có bộ dữ liệu áp dụng. Không điền giá trị giả. Phiên bản bộ dữ liệu được ghi trong tệp kết quả đánh giá.
- **Bản ghi cũ:** giữ trống, không điền lại.
- **Giới hạn:** dấu vân tay mô tả mẫu đã băm, không chứng minh nội dung cụ thể đã được gửi đi.

## 6. Đóng khoảng trống Phase 6D

| Khoảng trống | Kiểm thử động | Kết quả |
|---|---|---|
| Sở thích không xuất hiện trong phản hồi công cụ đọc | `test_no_read_tool_response_carries_the_stored_preference`: chạy mọi công cụ đọc qua registry thật trên nhà giả lập, với sở thích 16,5 °C | Đạt. Kiểm thử có chốt chặn: phải đọc được trạng thái thiết bị. |
| Lệnh một lần không thay đổi sở thích dài hạn | `test_a_one_time_device_command_leaves_the_long_term_preference_unchanged`: tạo, duyệt, thực thi lệnh điều hòa 24 °C qua route thật | Đạt. Lệnh thành công; sở thích, phiên bản và nhật ký sở thích không đổi. |

Chưa kiểm thử đột biến (mutation testing) trên các khẳng định này. Khoảng trống đó được ghi nhận, không được tuyên bố là đã kiểm chứng.

## 7. Kiểm thử và bằng chứng

Kết quả đầy đủ được điền ở mục 8 sau lần chạy cuối cùng.

- Cổng phát hành: `eval/results/release_gate/release_gate-6E-1.0.0-run1.json` (commit `5c67a04`) và `...-run2-final-tree.json` (commit `8fc1922`). Hai lần chạy cho cùng kết quả.
- Kiểm thử đơn vị: `test_release_gate.py` 16 đạt; `test_governance_6e.py` và `test_migrations_frozen.py` 22 đạt; `test_personalization_6d.py` gồm hai kiểm thử động mới.
- Sổ rủi ro: `test_governance_evidence.py` và `test_docs.py`, đã sửa số lượng từ 19 sang 21 kèm chú thích.
- Vitest: 623/623 sau khi sửa số lượng rủi ro trong `evidence.test.ts`.

## 8. Kết quả chạy cuối cùng

Lần chạy cuối cùng trên cây đã commit (`python -m pytest tests`, thư mục tạm ghi được, commit `8fc1922` trở về trước, log `6e_full2_suite.log`):

| Kết quả | Số lượng |
|---|---|
| Đạt | 2394 |
| Thất bại | 0 |
| Bỏ qua | 273 |
| Xfail (lịch sử) | 1 |
| Mã thoát | 0 |

So với nền Phase 6D (2353 đạt, 273 bỏ qua, 1 xfail): thêm 41 kiểm thử đạt, không tăng số bỏ qua. Các bỏ qua là kiểm thử PostgreSQL, không được tính là đạt.

Một lần chạy trước đó có 1 thất bại: `test_committed_snapshot_matches_the_repository_sources`. Nguyên nhân: bộ xuất bằng chứng quản trị vẫn kỳ vọng 19 rủi ro. Đã cập nhật hằng số của bộ xuất lên 21, tạo lại ảnh chụp bằng chính bộ xuất, và cập nhật hai khẳng định đếm. Kiểm tra `--check` đạt. Lần chạy lỗi được ghi lại ở đây; không bị bỏ.

Kiểm tra khác: Vitest 623/623 (sau khi sửa số lượng rủi ro); `tsc --noEmit` đạt; kiểm thử tài liệu 277/277; `ruff check` và `ruff format --check` đạt cho `src`, `tests` và `eval/scripts`.

## 9. Giới hạn còn lại

- Không có đo mô hình thật. Mọi số liệu trong báo cáo là mô phỏng, kịch bản, hoặc đường ống.
- Migration 0014 và kiểm thử lưu trữ chưa được xác minh trên PostgreSQL.
- Bộ dữ liệu chưa có người đánh giá độc lập; trạng thái `authored_unreviewed` được giữ.
- Cổng kiểm tra bằng chứng đã ghi, không chạy lại đánh giá và không đọc kết quả kiểm thử đơn vị.
- Dấu vân tay không chứng minh nội dung cụ thể đã gửi đi.
- Không tuyên bố tuân thủ pháp lý hay quyền riêng tư. Quyền chủ thể dữ liệu, xóa tài khoản và DPA với nhà cung cấp (R-08) vẫn mở.

## 10. Yêu cầu phát hành vẫn mở

Các yêu cầu phát hành đã ghi trước đó và toàn bộ 13 cổng release ở mục 4.2 vẫn mở. Phase 6E không đóng yêu cầu nào. Đặc biệt:

- Đo mô hình thật trên tập giữ lại đã đóng băng.
- Người đánh giá độc lập.
- PostgreSQL cho migration 0011 đến 0014 và đồng thời.
- Kho revision đa tiến trình.
- Xác thực base tương đối qua gateway; thay đổi trạng thái thiết bị bên ngoài.
- Phần cứng GPU và di động.
- Xóa tài khoản; R-08.
