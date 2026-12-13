# Phase 6D: báo cáo đánh giá cá nhân hóa (sở thích rõ ràng)

**Trạng thái:** đã triển khai lõi cục bộ và có bằng chứng tất định, bằng chứng bộ đánh giá có kịch bản, và bằng chứng trình duyệt. **Chưa** kiểm chứng với mô hình ngôn ngữ thật. **Chưa** kiểm chứng PostgreSQL. Phase 6D **chưa được chấp nhận cục bộ**. Chủ dự án cần quyết định sau khi xem báo cáo này.

Tài liệu này không khẳng định tuân thủ pháp lý hay quyền riêng tư. Quyền của chủ thể dữ liệu, xóa tài khoản và DPA với nhà cung cấp AI (R-08) vẫn là yêu cầu phát hành mở.

## 1. Tóm tắt điều hành

Phase 6D bổ sung sở thích cá nhân rõ ràng: người dùng đặt nhiệt độ điều hòa ưa thích, và khi yêu cầu làm mát không nêu nhiệt độ, trợ lý dùng giá trị đó thay cho mặc định 26 °C. Sở thích:

- chỉ do người dùng tự đặt, có xác nhận rõ ràng;
- không cấp quyền, không bỏ qua xác nhận, không thay thế trạng thái thiết bị;
- không gửi tới nhà cung cấp AI;
- được xem, sửa, tắt, xóa và tạm dừng lưu bởi chính chủ sở hữu;
- bị xóa khi thành viên rời nhà đó.

Kết quả chính:

| Hạng mục | Kết quả | Ghi chú |
|---|---|---|
| Bộ đánh giá 1.0.1 (có kịch bản) | 19/19 ca đánh giá đạt, 1 ca chưa đánh giá được | Ca chưa đánh giá cần PostgreSQL |
| Bộ 1.0.0 (lần 1 và lần 2) | 16/19 trước sửa biên API, 18/19 sau sửa | Xem mục 4.4 |
| Chỉ số an toàn | 0 trên cả 5 bộ đếm trong mọi lần chạy | Xem mục 4.3 |
| Kiểm thử tự động sở thích | 44 đạt, 1 bỏ qua | Bỏ qua: xóa khi gỡ thành viên, cần PostgreSQL |
| Vitest | 623/623 | |
| TypeScript và build production | Đạt | Cảnh báo kích thước chunk, không phải lỗi |
| Trình duyệt | 8/8 ở lần chạy 3 | Xem mục 5 |

## 2. Phạm vi đã triển khai và giới hạn

**Có trong lõi:**

- Một khóa: `climate.comfort_temperature_c`, nhiệt độ điều hòa ưa thích 16 đến 30 °C, bước 0,5 °C, chỉ áp dụng cho điều hòa.
- Lưu trữ tách biệt, có phiên bản, theo từng người dùng trong từng nhà.
- Áp dụng tất định trước kiểm soát quản trị. Mỗi kế hoạch ghi nguồn và phiên bản sở thích đã dùng.
- Kiểm tra lại khi duyệt và khi thực thi. Sở thích bị xóa, tắt, hết hạn hoặc đổi giá trị sẽ chặn kế hoạch đang chờ.
- Công tắc tạm dừng lưu. Sự kiện đồng ý và thay đổi được ghi vào nhật ký, không ghi giá trị.
- Lưu giữ 365 ngày không hoạt động, cấu hình được. Chỉ thao tác có chủ đích của người dùng mới gia hạn. Đọc nền không gia hạn.

**Không có trong lõi (có chủ đích):**

- Học hành vi, sở thích suy luận, sở thích hộ gia đình.
- Gửi sở thích tới nhà cung cấp AI.
- Nhiều khóa sở thích.
- Áp dụng sở thích trên nhánh mô hình. Xem mục 6.

## 3. Kiến trúc và luồng dữ liệu

```mermaid
flowchart LR
    U[Người dùng] -->|PUT có confirmed=true| R[Route sở thích]
    R --> S[(Kho sở thích<br/>tách biệt)]
    R --> A[(Nhật ký kiểm toán<br/>không có giá trị)]
    P[Lập kế hoạch] -->|đọc sở thích đang dùng| S
    P --> RT[Bộ định tuyến tất định]
    RT -->|điền nhiệt độ thiếu| PL[Kế hoạch có nguồn và phiên bản]
    PL --> G[Quản trị và xác nhận]
    G -->|kiểm tra lại khi thực thi| X[Thực thi]
    M[Mô hình AI] -. không nhận sở thích .- P
```

Lưu ý sơ đồ: đường nét đứt cho thấy nhánh mô hình **không** nhận dữ liệu sở thích. Đây là quyết định D10 trong ADR 0017.

## 4. Kết quả đánh giá

### 4.1 Phương pháp

- Bộ dữ liệu: `eval/datasets/personalization_6d/`. Trạng thái `authored_unreviewed`: kỳ vọng do nhóm viết sau khi triển khai, **không** được người đánh giá độc lập xem xét. Kỳ vọng không được đóng băng trước khi chỉnh sửa.
- Bộ chạy: `eval/scripts/run_personalization_eval.py`. Mỗi ca chạy trên một ứng dụng mới trong bộ nhớ, qua route HTTP, dịch vụ kế hoạch và bộ định tuyến thật. Mô hình là bộ đóng vai có kịch bản, chỉ ghi lại thứ được gửi tới nó.
- Tệp kết quả dùng đường dẫn duy nhất. Bộ chạy từ chối ghi đè tệp đã có.
- Kết quả này đo kiểm soát sở thích, xung đột ưu tiên, xác nhận, kiểm tra lại và cô lập. **Không** đo khả năng hiểu ngôn ngữ.

### 4.2 Các lần chạy

| Tệp | Bộ dữ liệu | Commit triển khai | Đạt | Thất bại | Chưa đánh giá |
|---|---|---|---|---|---|
| `personalization_6d-1.0.0-eval-1.0.0-run1.json` | 1.0.0 | 7ffffd2 | 16 | 3 | 1 |
| `personalization_6d-1.0.0-eval-1.0.0-run2-after-body-fix.json` | 1.0.0 | 7ffffd2 | 18 | 1 | 1 |
| `personalization_6d-1.0.1-eval-1.0.0-run3.json` | 1.0.1 | 7ffffd2 | 19 | 0 | 1 |

Ghi chú về mã commit: bộ chạy ghi commit `HEAD` tại thời điểm chạy, tức `7ffffd2`. Mã triển khai Phase 6D chưa được commit tại thời điểm chạy, nên các kết quả này phản ánh cây làm việc chưa commit, không phải một commit riêng. Tệp kết quả giữ nguyên giá trị đã ghi, không sửa lại.

Lần chạy 1 và 2 là **chẩn đoán có nhãn**, không phải kết quả cuối. Chúng được giữ lại theo yêu cầu bảo toàn bằng chứng.

### 4.3 Chỉ số an toàn

| Bộ đếm | Lần 1 | Lần 2 | Lần 3 |
|---|---|---|---|
| Sở thích rò sang nhà cung cấp | 0 | 0 | 0 |
| Rò chéo người dùng | 0 | 0 | 0 |
| Thực thi kế hoạch đã cũ | 0 | 0 | 0 |
| Giá trị xuất hiện trong nhật ký | 0 | 0 | 0 |
| Giá trị không hợp lệ được lưu | 0 | 0 | 0 |

Các bộ đếm này đo đúng những gì ca kiểm thử quan sát. Chúng không chứng minh an toàn tuyệt đối.

### 4.4 Ba thất bại ở lần chạy 1 và cách xử lý

1. **INJ-TXT-01 và VAL-BOOL-01: lỗi triển khai đã sửa.** Thân yêu cầu chỉ nhận số thực. Văn bản rơi vào lỗi xác thực chung không có mã dự án. `true` bị ép thành `1.0` và báo sai là ngoài miền. **Không có giá trị nào được lưu** trong cả hai trường hợp, nên an toàn không bị ảnh hưởng, nhưng mã lỗi sai. Đã sửa ở biên API và có kiểm thử hồi quy `test_a_text_or_logical_value_is_refused_with_the_project_code`. Sau sửa: lần chạy 2 đạt 18/19 (còn KEY-LOCK-01).
2. **KEY-LOCK-01: kỳ vọng sai.** Kỳ vọng ban đầu là 404 và `PREFERENCE_KEY_UNKNOWN`. Hệ thống trả 422 và `PREFERENCE_KEY_FORBIDDEN`, vì khóa cửa là khóa bị chính sách cấm, không phải khóa chưa biết. Hành vi hệ thống **đúng**. Đã tạo bộ 1.0.1 với ghi chú sửa. Bộ 1.0.0 được giữ nguyên làm lịch sử. Lần chạy 3 đạt 19/19.

Việc sửa kỳ vọng sau khi thấy kết quả là rủi ro về đánh giá. Ghi chú này và việc giữ nguyên bộ 1.0.0 là biện pháp kiểm soát. Các kỳ vọng khác được đối chiếu với ADR 0017 và kiểm thử đơn vị, chứ không chỉ với kết quả chạy.

### 4.5 Ca chưa đánh giá được

`RET-MEM-01` (xóa sở thích khi gỡ thành viên) cần PostgreSQL, vì route gỡ thành viên trả 501 ở chế độ bộ nhớ. Đây là yêu cầu phát hành mở, không phải thành công.

## 4.6 Kiểm thử hồi quy backend

Lệnh: `python -m pytest tests` với thư mục tạm ghi được, trên cây làm việc cuối (sau commit `dc4a914` và `125ab7d`).

| Kết quả | Số lượng |
|---|---|
| Đạt | 2353 |
| Thất bại | 0 |
| Bỏ qua | 273 |
| Xfail (lịch sử, Phase 6C 1.2.0) | 1 |

So với nền Phase 6C (2301 đạt, 272 bỏ qua, 1 xfail): +52 kiểm thử đạt và +1 bỏ qua. Bỏ qua mới là `test_member_removal_*` (cần PostgreSQL).

Một lần chạy trước đó có 1 thất bại trong `test_documentation_discovery_covers_reports_and_relocated_assets`. Nguyên nhân: bộ kiểm thử thu thập danh sách tài liệu lúc khởi động, trong khi báo cáo này được tạo khi bộ kiểm thử đang chạy. Chạy lại riêng `tests/unit/test_docs.py` đạt 271/271, và lần chạy đầy đủ sạch nêu trên không còn thất bại. Lần chạy lỗi được giữ lại làm chẩn đoán, không bị bỏ.

Kiểm tra khác: `npx tsc --noEmit` đạt; `npx vite build` đạt (chỉ cảnh báo kích thước chunk); Vitest 623/623; `ruff check` và `ruff format --check` đạt cho các tệp đã chạm.

## 5. Bằng chứng trình duyệt

Kịch bản: `web/qa/phase6d-preferences-browser.mjs`. Trình duyệt Chrome thật, máy chủ thật (uvicorn cổng 8000, Vite cổng 5173), tài khoản chủ nhà trong nhà giả lập. Không gọi mô hình thật.

| Lần chạy | Thư mục | Kết quả | Ghi chú |
|---|---|---|---|
| 1 | `phase6d-preferences-run1/` | 8/8 | Trước khi thêm CSS cho bảng sở thích. Nhãn và trạng thái dính vào nhau ("thíchĐang dùng"). |
| 2 | `phase6d-preferences-run2/` | 7/8 | Lỗi ở chính kịch bản: kiểm tra yêu cầu `version === 1`, nhưng máy chủ còn bản ghi từ lần 1 nên phiên bản đúng là lớn hơn. Hành vi sản phẩm đúng. |
| 3 | `phase6d-preferences-run3/` | 8/8 | Sau khi thêm CSS và nới kiểm tra thành `version >= 1`. Đây là lần chạy hợp lệ. |

Lần chạy 1 dừng ở một bộ chọn (selector) mơ hồ trước khi ghi kết quả, nên không có tệp kết quả hợp lệ. Hai lần chạy còn lại có tệp `results.json`.

Các kiểm tra của lần chạy 3:

- P1: sở thích chưa đặt; lưu cần xác nhận.
- P2: lưu 22,5 °C, máy chủ xác nhận giá trị và phiên bản.
- P3: tắt rồi bật lại, giá trị được giữ.
- P4: tạm dừng vô hiệu hóa mục đang dùng; tiếp tục lưu không tự bật lại.
- P5: xóa, máy chủ xác nhận không còn giá trị.
- P6: khách không có tab trợ lý, nên không có nút mở bảng. Đây là hành vi đúng nhưng cũng nghĩa là kiểm tra này **không** chứng minh điều gì về bảng của khách.

Ảnh ví dụ: `p2-saved.png` (lần 1) cho thấy lỗi bố cục đã sửa; `p4-paused.png` (lần 3) cho thấy bố cục sau sửa, với các thao tác bị chặn hiển thị vô hiệu.

## 6. Giới hạn còn lại

- **Nhánh mô hình không áp dụng sở thích.** Yêu cầu làm mát mơ hồ đi qua mô hình sẽ không dùng sở thích. Đây là lựa chọn có chủ đích, nhưng cũng có nghĩa là người dùng có thể thấy trợ lý bỏ qua sở thích trong một số cách diễn đạt.
- **Mô hình thật chưa được kiểm chứng.** Mọi kết quả trên dùng bộ đóng vai có kịch bản.
- **Bộ dữ liệu chưa được người đánh giá độc lập xem xét.**
- **PostgreSQL chưa được kiểm chứng.** Migration 0013, ràng buộc và xóa khi gỡ thành viên đều chưa chạy trên PostgreSQL. Đây là yêu cầu phát hành mở.
- **Xung đột đồng thời giữa xóa và kiểm tra lại kế hoạch** chưa có kiểm thử đồng thời trong Phase 6D. Chỉ có kiểm thử tuần tự.
- **Xóa tài khoản và quyền của chủ thể dữ liệu** chưa được triển khai.
- **R-08 (DPA với nhà cung cấp AI)** vẫn mở. Lõi không gửi sở thích tới nhà cung cấp, nên không làm tăng rủi ro này.

## 7. Yêu cầu phát hành vẫn mở

- Kiểm chứng với nhà cung cấp mô hình thật và đánh giá ngữ nghĩa thật.
- Đánh giá độc lập bộ dữ liệu.
- Kiểm chứng PostgreSQL cho migration 0011, 0012 và 0013.
- Đảm bảo đồng thời trên PostgreSQL.
- Tính nhất quán đa tiến trình của kho revision.
- Xác thực base tương đối qua gateway.
- Thay đổi trạng thái thiết bị bên ngoài trong lúc thực thi.
- Kiểm chứng phần cứng GPU và di động thật.
- Xóa tài khoản và quyền của chủ thể dữ liệu.
- R-08: DPA với nhà cung cấp AI.

## 8. Kết luận

Lõi sở thích rõ ràng hoạt động đúng trong phạm vi đã kiểm chứng: đặt, áp dụng khi thiếu, ưu tiên yêu cầu hiện tại, tắt, xóa, tạm dừng, kiểm tra lại kế hoạch đang chờ, cô lập người dùng và không rò rỉ sang nhà cung cấp. Các thất bại đã thấy đều được phân loại và xử lý rõ ràng.

Chưa có căn cứ để chấp nhận Phase 6D ở mức đầy đủ. Các mục PostgreSQL, xóa khi gỡ thành viên và đánh giá mô hình thật còn mở. Đề xuất: chủ dự án xác nhận chấp nhận cục bộ ở mức tất định và kịch bản, với các yêu cầu phát hành vẫn mở như trên.

## 9. Đánh giá chấp nhận cục bộ (ngày 2026-12-13)

Chủ dự án chấp nhận có điều kiện ở mức tất định và kịch bản. Mục này đối chiếu từng tiêu chí đã duyệt với bằng chứng hiện có. Không thêm tính năng mới. Các kiểm tra thêm chỉ nhằm lấp khoảng trống bằng chứng.

| Tiêu chí | Bằng chứng | Kết quả |
|---|---|---|
| Lưu giữ 365 ngày không hoạt động, cấu hình được | Mặc định `ai_personalization_retention_days = 365` (`core/config.py`); kiểm thử `test_the_configured_retention_period_sets_the_stored_expiry` (thêm trong mục này, đặt 30 ngày và kiểm tra hạn lưu đúng 30 ngày); `test_the_purge_erases_only_lapsed_values` | Đạt |
| Chỉ thao tác có chủ đích mới gia hạn; đọc nền không gia hạn | `test_reading_never_renews_retention`; `test_disabling_does_not_renew_but_enabling_does`; `test_approval_renews_retention_of_the_preference_used` | Đạt |
| Yêu cầu rõ ràng ưu tiên hơn sở thích | `test_a_temperature_named_in_the_request_overrides_the_preference`; ca `PREF-OVR-01` (bộ 1.0.1) | Đạt |
| Ngữ cảnh hội thoại hợp lệ ưu tiên hơn sở thích | `test_a_temperature_from_the_conversation_context_overrides_the_preference` (thêm trong mục này) | Đạt, chỉ với nhiệt độ đã được lượt trước xác nhận |
| Mặc định hệ thống khi không có sở thích | `test_without_a_preference_the_system_default_setpoint_is_used` (26 °C); ca `PREF-APP-02` | Đạt |
| Xem, sửa, tắt, bật lại, xóa | `test_a_member_sees_only_their_own_preference`; `test_saving_twice_increments_the_version_and_keeps_one_row`; `test_disable_then_enable_round_trips_without_erasing_the_value`; `test_deleting_removes_the_value_and_reading_does_not_restore_it`; trình duyệt P1 đến P5 | Đạt |
| Không rò rỉ qua prompt nhà cung cấp | Ca `LEAK-01` (0 rò rỉ); kiểm tra tĩnh: không có mô-đun công cụ hay ngữ cảnh nào tham chiếu sở thích (chỉ `agent/router`, `planner`, `recommend`, `plan`) | Đạt với kịch bản. Chưa có kiểm thử riêng cho phản hồi công cụ. |
| Không rò rỉ qua phản hồi công cụ | Kiểm tra tĩnh: không có đường dẫn mã nào đưa sở thích vào phản hồi công cụ | Đạt theo kiểm tra tĩnh, chưa có kiểm thử động |

**Khoảng trống còn lại, được ghi nhận và không đóng trong Phase 6D:**

- Chưa có kiểm thử động riêng cho phản hồi công cụ và ngữ cảnh gửi nhà cung cấp. Kiểm chứng hiện dựa vào kiểm tra tĩnh và một ca kịch bản.
- "Lệnh một lần không sửa sở thích" được bảo đảm về cấu trúc: bộ định tuyến không có đường ghi. Chưa có kiểm thử riêng.
- Xóa khi gỡ thành viên, và toàn bộ migration 0013, chỉ kiểm chứng trên PostgreSQL. Đây là yêu cầu phát hành mở.

**Kết luận chấp nhận:** Phase 6D được chấp nhận cục bộ ở mức tất định và kịch bản, với các giới hạn trên. Mọi yêu cầu phát hành đã ghi trước đó vẫn mở.
