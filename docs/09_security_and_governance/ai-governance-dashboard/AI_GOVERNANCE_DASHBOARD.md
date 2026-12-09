# Bảng điều khiển Quản trị AI (G3)

> **Tóm tắt điều hành.** Chủ nhà có một trang duy nhất để xem AI đã làm gì trong nhà: bao nhiêu yêu cầu, kết quả ra sao, lỗi bao nhiêu, mất bao lâu, dùng mô hình nào và bao nhiêu token. Trang cũng cho biết kết quả đánh giá G2, rủi ro và kiểm soát đang ở trạng thái nào. Mọi số liệu vận hành đều tính trên **toàn bộ** bản ghi trong khoảng đã chọn, không chỉ trang đang xem. Trang chỉ dành cho chủ nhà.

Trạng thái: **đã triển khai, đã kiểm thử tự động (giả lập), chưa kiểm chứng trên PostgreSQL và nhà cung cấp AI thật.** Ảnh chụp dùng dữ liệu tổng hợp.

> **Đính chính V5.0.1 (2026-12-09).** Bản V5 tính mọi bản ghi `llm_unavailable` là lỗi nhà cung cấp, kể cả khi AI chưa bật và không có nhà cung cấp nào được gọi. Trên bản demo công khai (AI tắt), thẻ "Lỗi hệ thống" vì vậy hiện 100%. Từ V5.0.1, mỗi bản ghi được phân loại theo bằng chứng (mục 3.1). Tỷ lệ lỗi nhà cung cấp chỉ chia cho các lần gọi nhà cung cấp có bằng chứng, và hiện "Không áp dụng" khi không có lần gọi nào. Thay đổi nằm trong nhánh `fix/v5-post-release-stabilization`, **chưa triển khai** lên demo.

## 1. Mục đích và phạm vi

| Câu hỏi của chủ nhà | Trả lời trên trang |
|---|---|
| AI có hoạt động ổn định không? | Lỗi nhà cung cấp (từ V5.0.1; trước đó là "Lỗi hệ thống"), độ trễ P50/P95, biểu đồ theo ngày |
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

> **Cập nhật V5.0.2 (2026-12-09), chưa triển khai.** Trang có thêm mục "Hạn mức AI hôm nay" (mục 3.2). Độ trễ khi gọi nhà cung cấp được tách khỏi độ trễ toàn ứng dụng. Phân loại kết quả chỉ còn một nguồn: trường `outcome` do máy chủ trả về. Thay đổi nằm trong nhánh `feat/ai-access-quota-governance`.

## 3. Định nghĩa chỉ số

| Chỉ số | Cách tính | Khi thiếu dữ liệu |
|---|---|---|
| Yêu cầu AI | Số bản ghi trong khoảng | 0 |
| Kế hoạch sẵn sàng | Bản ghi có kết quả `ready` | 0 |
| Lỗi nhà cung cấp (`provider_failure_rate`) | Bản ghi `provider_failure` chia cho số lần gọi nhà cung cấp có bằng chứng (`provider_attempts`, xem mục 3.1) | "Không áp dụng" khi `provider_attempts = 0` |
| Đầu ra không hợp lệ (`invalid_output_rate`) | Bản ghi `invalid_output` (có bằng chứng) chia cho `provider_attempts` | "Không áp dụng" khi `provider_attempts = 0` |
| AI chưa bật (`ai_disabled_count`) | Bản ghi `ai_disabled`. Không nằm trong mẫu số | 0 |
| Không đủ bằng chứng (`unknown_outcome_count`) | Bản ghi `unknown`. Vẫn đếm trong tổng, không nằm trong mẫu số | 0 |
| Độ trễ khi gọi nhà cung cấp P50 / P95 (`provider_p50_latency_ms`, `provider_p95_latency_ms`, V5.0.2) | Phân vị nearest-rank, chỉ trên bản ghi chứng minh có gọi nhà cung cấp; bỏ bản ghi AI tắt và bản ghi không đủ bằng chứng. Là thời gian của cả yêu cầu lập kế hoạch đối với các bản ghi đó | "Chưa có dữ liệu" khi không có lần gọi |
| Độ trễ toàn ứng dụng P50 / P95 | Phân vị nearest-rank trên mọi yêu cầu, kể cả khi AI tắt | "Chưa có dữ liệu" |
| Đã thực thi thành công | Kế hoạch đã lưu có trạng thái `succeeded`, tạo trong khoảng | 0 |
| Độ phủ token | Lần gọi có câu trả lời (`planned`, `policy_rejected`, `no_plan`, `invalid_output`) có đủ token vào và ra, chia cho số lần gọi có câu trả lời (V5.0.2; trước đó chia cho mọi bản ghi) | "Chưa có dữ liệu" |

Quy tắc quan trọng:

- `ready` nghĩa là mọi bước đủ điều kiện. Chưa chắc đã chạy. Chỉ trạng thái kế hoạch đã lưu `succeeded` cho biết đã thực thi.
- Yêu cầu bị từ chối, cần làm rõ hay ngoài khả năng thiết bị **không** tính là lỗi. Đó là kết quả hợp lệ, nhưng vẫn là một lần gọi nhà cung cấp nên nằm trong mẫu số.
- Chỉ số "Lỗi hệ thống" cũ (`error_count`, `error_rate`) đã bị bỏ khỏi API vì không phân biệt được AI tắt với lỗi nhà cung cấp. Cột "Lỗi" trong bảng mô hình được thay bằng "Lần gọi", "Lỗi nhà cung cấp" và "Đầu ra sai". Yêu cầu khi AI chưa bật không dùng nhà cung cấp hay mô hình nào, nên không có dòng trong bảng này.
- Token chỉ cộng các giá trị nhà cung cấp báo cáo. Trang hiển thị độ phủ để không đọc thiếu thành đầy đủ.
- Bản ghi cũ không có phiên bản chính sách được giữ là `unknown`. Không suy đoán.

### 3.1. Phân loại kết quả theo bằng chứng (V5.0.1)

**Vấn đề:** trạng thái `llm_unavailable` có hai nghĩa. Bộ lập kế hoạch (`agent/planner.py`) dùng nó cả khi chưa cấu hình nhà cung cấp lẫn khi gọi nhà cung cấp thất bại. Chỉ nhìn trạng thái thì không biết có lần gọi nào hay không.

**Cách giải quyết:** hàm `classify_interaction` (`agent/governance.py`) xét đồng thời `status`, `error_code` và `provider`, đúng theo các mẫu mà bộ lập kế hoạch ghi. Nhãn nhà cung cấp một mình **không** chứng minh đã có lần gọi. Bản ghi không khớp chính xác một mẫu thì là `unknown`, không bị đoán sang nhóm khác. Không cần migration: các trường cần thiết đã có từ migration 0006.

| Kết quả (`outcome`) | Điều kiện trên bản ghi | Có lần gọi nhà cung cấp? |
|---|---|---|
| `planned` | `ready` hoặc `needs_confirmation`, có `provider`, `error_code` rỗng | Có |
| `policy_rejected` | `rejected`, có `provider`, `error_code` rỗng | Có |
| `no_plan` | `clarify` hoặc `unsupported`, có `provider`, `error_code` rỗng | Có |
| `invalid_output` | `invalid_output`, có `provider`, `error_code = invalid_output` | Có |
| `provider_failure` | `llm_unavailable`, có `provider`, `error_code` là mã lỗi nhà cung cấp (ví dụ `rate_limited`, `unreachable`) | Có |
| `ai_disabled` | `llm_unavailable`, `provider` và `model` rỗng, `error_code = provider_disabled` | Không |
| `unknown` | Mọi trường hợp khác, ví dụ `llm_unavailable` không có `error_code` | Không rõ, nên không tính |

```mermaid
flowchart TD
  A[Bản ghi AI] --> B{status}
  B -- llm_unavailable --> C{error_code = provider_disabled, không có provider?}
  C -- Có --> D[ai_disabled: không tính vào mẫu số]
  C -- Không --> E{Có provider và mã lỗi nhà cung cấp?}
  E -- Có --> F[provider_failure: tử số và mẫu số]
  E -- Không --> U[unknown: không tính vào mẫu số]
  B -- invalid_output --> G{Có provider và error_code = invalid_output?}
  G -- Có --> H[invalid_output: mẫu số]
  G -- Không --> U
  B -- ready, needs_confirmation, rejected, clarify, unsupported --> I{Có provider, error_code rỗng?}
  I -- Có --> J[planned, policy_rejected hoặc no_plan: mẫu số]
  I -- Không --> U
```

**Công thức:**

- `provider_attempts` = số bản ghi `planned` + `policy_rejected` + `no_plan` + `invalid_output` + `provider_failure`.
- `provider_failure_rate` = `provider_failure` / `provider_attempts`; `null` khi `provider_attempts = 0`.
- `invalid_output_rate` = `invalid_output` / `provider_attempts`; `null` khi `provider_attempts = 0`.
- Tổng các `outcome_counts` luôn bằng `total`.

Ví dụ thực tế: bản demo công khai tắt AI, mỗi yêu cầu tạo một bản ghi `ai_disabled`. Thẻ hiện "Không áp dụng" kèm "AI chưa bật: n", thay vì "Lỗi hệ thống 100%".

**Bản ghi lịch sử:** không sửa hay xóa bản ghi nào. Bản ghi do bộ lập kế hoạch G1 trở về sau ghi (cùng commit tạo migration 0006) đã có `error_code = provider_disabled` hoặc mã lỗi nhà cung cấp, nên phân loại được. Bản ghi thiếu bằng chứng hiện là "Không đủ bằng chứng (bản ghi cũ)".

Từ V5.0.2, mỗi bản ghi trong API có trường `outcome` do máy chủ tính (`classify_interaction` trong `agent/interactions.py`). Giao diện dùng trường này để gắn nhãn "Lỗi" và mục "Phân loại" trong lịch sử. Hàm phân loại trùng lặp ở giao diện (`interactionOutcome`) đã bị xóa, nên quy tắc chỉ còn một nơi (kiểm thử `test_api_returns_the_backend_outcome_for_each_record`).

### 3.2. Hạn mức AI hôm nay (V5.0.2)

Mục này đọc `GET /api/v1/homes/{home_id}/ai-quota/summary` (chỉ chủ nhà). Nó hiện trạng thái AI bật/tắt, ngân sách và phần còn lại, lượt gọi trong 60 giây gần nhất, số yêu cầu bị từ chối theo từng giới hạn, token nhà cung cấp báo cáo (tách riêng với token ước tính đã giữ chỗ), độ phủ token và các giới hạn đang cấu hình. Chủ nhà demo chỉ thấy nhóm dùng thử, không thấy mức dùng của tài khoản riêng. Định nghĩa từng chỉ số ở [Quyền truy cập và hạn mức AI](../../06_ai_engineering/AI_ACCESS_AND_QUOTA.md#5-định-nghĩa-chỉ-số); ảnh ở [bằng chứng QA](../../08_quality_assurance/V5_0_2_AI_QUOTA_VERIFICATION.md).

## 4. Ảnh chụp (dữ liệu tổng hợp)

![Tổng quan trang Quản trị AI trên máy tính](assets/desktop-overview.png)

*Hình 1. Chỉ số tổng quan, biểu đồ theo ngày và kết quả kế hoạch. Số liệu lấy từ API trên 120 bản ghi tổng hợp.*

![Chi tiết một bản ghi](assets/desktop-detail.png)

*Hình 2. Danh sách có bộ lọc và chi tiết bản ghi. Chi tiết nói rõ phần nào chưa hiển thị (nhật ký kiểm toán) và không lưu nội dung gì.*

![Giao diện điện thoại, phần đầu](assets/mobile-top.png)

*Hình 3. Giao diện điện thoại 390 px. Bảng rộng cuộn ngang trong khung riêng, không làm trang cuộn ngang.*

Ảnh chụp dùng môi trường cục bộ và dữ liệu tổng hợp. Chúng sẽ được đưa vào báo cáo V1.0 khi cập nhật; báo cáo DOCX và PDF hiện tại **chưa** được tạo lại.

Các ảnh trên chụp trước V5.0.1 nên vẫn hiện thẻ "Lỗi hệ thống" và cột "Lỗi" cũ. Chưa chụp lại; báo cáo quản trị cũng chưa tạo lại.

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
| Phân loại kết quả theo bằng chứng, tỷ lệ lỗi nhà cung cấp (V5.0.1) | Đã triển khai, đã kiểm thử; **chưa triển khai lên demo** | `test_classification_follows_the_records_the_planner_writes`, `test_mixed_outcomes_use_only_evidenced_attempts_as_denominator`, `test_planner_records_flow_into_the_right_outcomes`; `test_owner_summary_matches_the_postgres_rows` |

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

**Đợt V5.0.1 (2026-12-09):**

| Nhóm | Kết quả |
|---|---|
| Python tập trung | `test_ai_governance`, `test_ai_interactions`, `test_llm_planning`, `test_governance_evidence`: 80 passed |
| PostgreSQL 18 cô lập (cụm tạm cục bộ, dữ liệu tổng hợp, đã xóa sau khi chạy) | `test_governance_release_pg`, `test_v5_integrated_flow_pg`, `test_ai_interactions_pg`: 14 passed |
| Web | `vitest` cho `src/governance`, `src/twin`, `src/components`: 63 passed; `tsc --noEmit`: đạt |
| Trình duyệt (bản cục bộ, AI tắt) | Thẻ hiện "Không áp dụng", biểu đồ kết quả hiện "AI chưa bật: 1", lịch sử không gắn nhãn "Lỗi" |

Các ca đã kiểm: chỉ AI tắt; lỗi nhà cung cấp bằng bản giả tất định (`LlmError`); đầu ra không hợp lệ; gọi thành công; kết quả trộn; dữ liệu rỗng; bản ghi lịch sử thiếu bằng chứng; cô lập hộ gia đình; chỉ chủ nhà. Không gọi API AI thật.

## 7. Giới hạn còn lại

1. **Đăng nhập trong ảnh chụp là giả lập.** Môi trường cục bộ không có tài khoản đăng nhập; ảnh chụp dùng phiên tổng hợp, còn dữ liệu đến từ API thật.
2. **Tổng hợp trong bộ nhớ ứng dụng.** Mọi bản ghi trong khoảng được tải lên bộ nhớ. Thời gian lưu 180 ngày giới hạn khối lượng; với nhà rất nhiều yêu cầu cần chuyển sang tổng hợp bằng SQL.
3. **Không có nhật ký kiểm toán trực tiếp.** Trang liên kết tới lịch sử lệnh, nhưng chưa hiển thị nhật ký sự kiện.
4. **Thời gian lưu chạy thủ công.** Dữ liệu hết hạn chỉ bị xóa khi người vận hành chạy lệnh purge.
5. **Bằng chứng là tự đánh giá.** Mức rủi ro còn lại và trạng thái kiểm soát là đánh giá trong tài liệu. Chưa có quyết định chấp nhận rủi ro chính thức.
6. **Chưa có chất lượng mô hình thật.** Kết quả G2 là kiểm thử tất định với nhà cung cấp giả lập. Không được đọc như độ chính xác của Gemini.
7. ~~Độ trễ P50/P95 tính trên mọi yêu cầu.~~ Đã xử lý trong V5.0.2: có thêm độ trễ khi gọi nhà cung cấp. Độ trễ này vẫn là thời gian của cả yêu cầu lập kế hoạch, chưa phải thời gian riêng của lần gọi mạng.
8. ~~Quy tắc phân loại có hai bản.~~ Đã xử lý trong V5.0.2: chỉ còn bản ở máy chủ (trường `outcome`).
9. **Chưa chạy trên dữ liệu production.** Phân loại bản ghi đang có trên demo chưa được kiểm tra trực tiếp; kết quả chỉ thấy sau khi triển khai.

## 8. Bước tiếp theo

- Kiểm thử PostgreSQL cho `list_in_range`, bộ lọc khoảng ngày và `count_by_status`.
- Đo chất lượng mô hình thật trên bộ đánh giá có chủ đích, tách khỏi số liệu vận hành.
- Cập nhật báo cáo Quản trị Dữ liệu và AI lên V1.0 với ảnh chụp này.
- Quyết định chính thức về chấp nhận rủi ro và bổ nhiệm vai trò dữ liệu (thuộc chủ sản phẩm).

## Tài liệu liên quan

- [Báo cáo Quản trị Dữ liệu và AI](../data-ai-governance/DATA_AI_GOVERNANCE_REPORT.md)
- [Sổ rủi ro AI](../AI_RISK_REGISTER.md) và [bằng chứng kiểm soát](../AI_CONTROL_EVIDENCE.md)
- [Đánh giá AI](../../06_ai_engineering/AI_EVALUATION.md)
