# Bảng điều khiển Quản trị AI (G3)

> **Tóm tắt điều hành.** Chủ nhà có một trang duy nhất để xem AI đã làm gì trong nhà: bao nhiêu yêu cầu, kết quả ra sao, lỗi bao nhiêu, mất bao lâu, dùng mô hình nào và bao nhiêu token. Trang cũng cho biết kết quả đánh giá G2, rủi ro và kiểm soát đang ở trạng thái nào. Mọi số liệu vận hành đều tính trên **toàn bộ** bản ghi trong khoảng đã chọn, không chỉ trang đang xem. Trang chỉ dành cho chủ nhà.

Trạng thái: **đã triển khai, đã kiểm thử tự động (giả lập), chưa kiểm chứng trên PostgreSQL và nhà cung cấp AI thật.** Ảnh chụp dùng dữ liệu tổng hợp.

## 1. Mục đích và phạm vi

| Câu hỏi của chủ nhà | Trả lời trên trang |
|---|---|
| AI có hoạt động ổn định không? | Lỗi hệ thống, độ trễ P50/P95, biểu đồ theo ngày |
| AI đề xuất gì và kế hoạch đã chạy chưa? | Kết quả đề xuất và trạng thái kế hoạch đã lưu, tách hai nhóm |
| Mô hình nào đã trả lời, tốn bao nhiêu token? | Bảng nhà cung cấp và mô hình, độ phủ báo cáo token |
| Kiểm soát an toàn có được kiểm thử không? | Kết quả đánh giá G2, bảng kiểm soát và trạng thái xác minh |
| Rủi ro còn lại ở mức nào? | Lưới rủi ro theo tác động và mức còn lại |
| Chính sách và thời gian lưu là gì? | Phiên bản chính sách, số bản ghi theo phiên bản, thời gian lưu |

**Ngoài phạm vi:** không phải bảng đo độ chính xác của mô hình AI; không ghi nội dung yêu cầu, phản hồi thô, tên thiết bị hay khóa API; không cho thành viên và khách xem.

## 2. Luồng dữ liệu

```mermaid
flowchart LR
  A[Bản ghi AI đã lưu G1] --> C[Tổng hợp trên toàn bộ khoảng ngày]
  B[Kế hoạch đã lưu P0-15] --> C
  C --> D[API summary, chỉ chủ nhà]
  D --> E[Trang Quản trị AI]
  F[Sổ rủi ro và kết quả G2] --> G[Ảnh chụp snapshot trong web]
  G --> E
```

- **Số liệu vận hành** đến từ bản ghi AI và kế hoạch đã lưu, tổng hợp ở máy chủ.
- **Bằng chứng** (rủi ro, kiểm soát, đánh giá) đến từ tài liệu trong repository, được sao chép thành `web/src/governance/evidence.snapshot.json` bằng `scripts/export_governance_evidence.py`. Một kiểm thử sẽ thất bại nếu bản sao lệch khỏi nguồn.

## 3. Định nghĩa chỉ số

| Chỉ số | Cách tính | Khi thiếu dữ liệu |
|---|---|---|
| Yêu cầu AI | Số bản ghi trong khoảng | 0 |
| Kế hoạch sẵn sàng | Bản ghi có kết quả `ready` | 0 |
| Lỗi hệ thống | Bản ghi `llm_unavailable` hoặc `invalid_output` chia cho tổng | "Chưa có dữ liệu" |
| Độ trễ P50 / P95 | Phân vị theo cách nearest-rank trên mọi yêu cầu | "Chưa có dữ liệu" |
| Đã thực thi thành công | Kế hoạch đã lưu có trạng thái `succeeded`, tạo trong khoảng | 0 |
| Độ phủ token | Bản ghi có đủ token vào và ra / tổng | "Chưa có dữ liệu" |

Quy tắc quan trọng:

- `ready` nghĩa là mọi bước đủ điều kiện. Chưa chắc đã chạy. Chỉ trạng thái kế hoạch đã lưu `succeeded` cho biết đã thực thi.
- Yêu cầu bị từ chối, cần làm rõ hay ngoài khả năng thiết bị **không** tính là lỗi. Đó là kết quả hợp lệ.
- Token chỉ cộng các giá trị nhà cung cấp báo cáo. Trang hiển thị độ phủ để không đọc thiếu thành đầy đủ.
- Bản ghi cũ không có phiên bản chính sách được giữ là `unknown`. Không suy đoán.

## 4. Ảnh chụp (dữ liệu tổng hợp)

![Tổng quan trang Quản trị AI trên máy tính](assets/desktop-overview.png)

*Hình 1. Chỉ số tổng quan, biểu đồ theo ngày và kết quả kế hoạch. Số liệu lấy từ API trên 120 bản ghi tổng hợp.*

![Chi tiết một bản ghi](assets/desktop-detail.png)

*Hình 2. Danh sách có bộ lọc và chi tiết bản ghi. Chi tiết nói rõ phần nào chưa hiển thị (nhật ký kiểm toán) và không lưu nội dung gì.*

![Giao diện điện thoại, phần đầu](assets/mobile-top.png)

*Hình 3. Giao diện điện thoại 390 px. Bảng rộng cuộn ngang trong khung riêng, không làm trang cuộn ngang.*

Ảnh chụp dùng môi trường cục bộ và dữ liệu tổng hợp. Chúng sẽ được đưa vào báo cáo V1.0 khi cập nhật; báo cáo DOCX và PDF hiện tại **chưa** được tạo lại.

## 5. Trạng thái triển khai

| Hạng mục | Trạng thái | Bằng chứng |
|---|---|---|
| API tổng hợp `GET .../ai-interactions/summary` (chủ nhà, khoảng ngày) | Đã triển khai, đã kiểm thử | `tests/unit/test_ai_governance.py` |
| Lọc khoảng ngày cho danh sách lịch sử | Đã triển khai, đã kiểm thử | cùng file trên |
| Phân trang khóa theo con trỏ không đổi | Đã kiểm thử | `test_list_endpoint_applies_the_same_date_filter_and_keeps_paging` |
| Phân quyền: chỉ chủ nhà; thành viên và khách bị 403 | Đã kiểm thử | `test_summary_is_owner_only_for_members_and_guests` |
| Cô lập hộ gia đình | Đã kiểm thử | `test_summary_excludes_records_of_other_households` |
| Trang, biểu đồ, bảng, chi tiết (giao diện) | Đã triển khai, kiểm thử hiển thị | `web/src/governance/*.test.tsx` |
| Ẩn tab Quản trị AI với người không phải chủ nhà | Đã kiểm thử | `web/src/components/AppNav.test.tsx` |
| Bản sao bằng chứng khớp nguồn | Đã kiểm thử | `tests/unit/test_governance_evidence.py` |
| Lưu PostgreSQL cho đếm kế hoạch theo trạng thái | **Chưa kiểm chứng** (chỉ có bản bộ nhớ) | cần kiểm thử PostgreSQL |
| Chạy trên nhà cung cấp AI thật | **Không áp dụng**, không gọi API AI thật | — |
| Tự động xóa dữ liệu hết hạn | **Chưa triển khai**, chạy thủ công | `persistence purge` |

## 6. Kiểm thử đã chạy

| Nhóm | Kết quả |
|---|---|
| Python (lint, định dạng) | `ruff check` và `ruff format --check`: đạt |
| Python (kiểm thử tập trung) | 281 passed: `test_ai_governance`, `test_governance_evidence`, `test_ai_interactions`, `test_plan_execution`, `test_docs`, `test_migrations_frozen` |
| Web (kiểm thử đơn vị và hiển thị) | 123 passed, 16 file |
| Web (kiểu) | `tsc --noEmit`: đạt |
| Web (build) | `vite build`: đạt |
| Ảnh chụp | Edge không lỗi console; trang không tràn ngang trên 390 px |

**Không chạy:** kiểm thử PostgreSQL, kiểm thử đầu cuối với đăng nhập thật, kiểm thử bằng nhà cung cấp AI thật. Lệnh kiểm thử Mermaid toàn repository không chạy cục bộ; CI sẽ kiểm tra.

## 7. Giới hạn còn lại

1. **Đăng nhập trong ảnh chụp là giả lập.** Môi trường cục bộ không có tài khoản đăng nhập; ảnh chụp dùng phiên tổng hợp, còn dữ liệu đến từ API thật.
2. **Tổng hợp trong bộ nhớ ứng dụng.** Mọi bản ghi trong khoảng được tải lên bộ nhớ. Thời gian lưu 180 ngày giới hạn khối lượng; với nhà rất nhiều yêu cầu cần chuyển sang tổng hợp bằng SQL.
3. **Không có nhật ký kiểm toán trực tiếp.** Trang liên kết tới lịch sử lệnh, nhưng chưa hiển thị nhật ký sự kiện.
4. **Thời gian lưu chạy thủ công.** Dữ liệu hết hạn chỉ bị xóa khi người vận hành chạy lệnh purge.
5. **Bằng chứng là tự đánh giá.** Mức rủi ro còn lại và trạng thái kiểm soát là đánh giá trong tài liệu. Chưa có quyết định chấp nhận rủi ro chính thức.
6. **Chưa có chất lượng mô hình thật.** Kết quả G2 là kiểm thử tất định với nhà cung cấp giả lập. Không được đọc như độ chính xác của Gemini.

## 8. Bước tiếp theo

- Kiểm thử PostgreSQL cho `list_in_range`, bộ lọc khoảng ngày và `count_by_status`.
- Đo chất lượng mô hình thật trên bộ đánh giá có chủ đích, tách khỏi số liệu vận hành.
- Cập nhật báo cáo Quản trị Dữ liệu và AI lên V1.0 với ảnh chụp này.
- Quyết định chính thức về chấp nhận rủi ro và bổ nhiệm vai trò dữ liệu (thuộc chủ sản phẩm).

## Tài liệu liên quan

- [Báo cáo Quản trị Dữ liệu và AI](../data-ai-governance/DATA_AI_GOVERNANCE_REPORT.md)
- [Sổ rủi ro AI](../AI_RISK_REGISTER.md) và [bằng chứng kiểm soát](../AI_CONTROL_EVIDENCE.md)
- [Đánh giá AI](../../06_ai_engineering/AI_EVALUATION.md)
