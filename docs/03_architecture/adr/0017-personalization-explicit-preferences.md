# ADR 0017: Cá nhân hóa lõi bằng sở thích rõ ràng (Phase 6D)

- **Trạng thái:** Được chấp nhận theo hướng đã duyệt (2026-12-13). Đã triển khai lõi cục bộ (Phase 6D-1 đến 6D-6), xem mục 8. Chưa có kiểm chứng PostgreSQL và chưa có đánh giá mô hình thật.
- **Căn cứ:** `docs/06_ai_engineering/PHASE_6D_PERSONALIZATION_INVENTORY.md`, `PHASE_6D_PROPOSAL.md`, ADR 0016 (ngữ cảnh), ADR 0015 (kế hoạch và xác nhận).
- **Phạm vi:** lõi chỉ gồm sở thích rõ ràng của từng người, áp dụng tất định. Không gồm học hành vi, sở thích suy luận, sở thích hộ, và không gửi dữ liệu sở thích tới nhà cung cấp mô hình.

## 1. Bối cảnh

Người dùng muốn hệ thống nhớ những gì họ thích: ví dụ nhiệt độ điều hòa ưa thích khi "nóng quá". Dữ liệu này là dữ liệu cá nhân và dài hạn, khác hẳn bộ nhớ ngắn hạn của Phase 6C (sống 30 phút, không lưu trữ). Hệ thống hiện chưa có kho sở thích nào; giá trị mặc định 26 °C nằm cứng trong `agent/recommend.py`.

## 2. Quyết định

**D1. Kho sở thích riêng, không phải ngữ cảnh.** Sở thích lưu trong bảng `preferences`, khóa theo `(home_id, subject_user_id, key)`. Ngữ cảnh đã ký của Phase 6C không được dùng để lưu sở thích.

**D2. Từ vựng đóng.** Mỗi khóa là một mục đã đăng ký trong mã: loại thiết bị, capability, miền giá trị và đơn vị. Lõi 6D có một khóa: `climate.comfort_temperature_c` (nhiệt độ mục tiêu điều hòa, 16–30 °C, bước 0,5 °C). Không có khóa tự do và không có văn bản tự do.

**D3. Khóa nhạy cảm bị loại trừ.** Không có khóa nào cho khóa cửa, mở khóa, hoặc bất kỳ capability thuộc chính sách xác nhận riêng. Đề xuất đi qua đường này bị từ chối khi đăng ký.

**D4. Áp dụng tất định, trước kiểm tra quản trị.** Sở thích chỉ điền tham số **còn thiếu** trong đề xuất của nhánh mục tiêu (`recommend`). Giá trị đã điền đi qua `check_proposal` như mọi đề xuất khác. Không có đường riêng để bỏ qua quản trị.

**D5. Thứ tự ưu tiên.** (1) Yêu cầu hiện tại trong lượt, ví dụ "nóng quá, 22 độ" → 22; (2) sở thích `active` còn hạn; (3) mặc định hệ thống 26 °C. Ngữ cảnh hội thoại hợp lệ (Phase 6C) được ưu tiên hơn sở thích khi nó cung cấp tham số; sở thích chỉ điền chỗ trống.

**D6. Sở thích không cấp quyền và không thiết lập trạng thái thiết bị.** Áp dụng chỉ với thiết bị mà actor hiện tại được phép điều khiển (`builder.allowed`). Giá trị hiện tại của thiết bị luôn đọc từ kho trạng thái.

**D7. Nguồn gốc và phiên bản được ghi trong kế hoạch.** `PlanResult` và `StoredPlan` có trường `applied_preferences`: danh sách `{preference_id, key, value, version}`. Trường này nằm trong digest, nên xác nhận ràng buộc nó. Dòng giải thích cho người dùng được thêm vào `notes` (cũng nằm trong digest).

**D8. Thay đổi sở thích không làm đổi kế hoạch đang chờ.** Kế hoạch giữ giá trị và version đã dùng. Trước khi duyệt và trước khi chạy, hệ thống đối chiếu từng `applied_preferences` với kho: nếu sở thích đã bị tắt, xóa, hết hạn, hoặc có version khác, thao tác bị từ chối với mã `PREFERENCE_CHANGED`. Người dùng phải lập kế hoạch mới và xác nhận lại. Không có tự động làm mới.

**D9. Ghi sở thích chỉ qua API rõ ràng.** Lệnh điều khiển thiết bị và tin nhắn trong trò chuyện không bao giờ ghi hoặc sửa sở thích. Việc đặt sở thích yêu cầu trường `confirmed: true` do giao diện gửi sau khi người dùng xác nhận thẻ. Lõi 6D không phân tích câu nói để tạo sở thích (tránh thêm quy tắc câu cụ thể).

**D10. Mô hình không nhìn thấy sở thích.** Nhánh mô hình (`plan_request` với nhà cung cấp) không nhận và không ghi sở thích; khung yêu cầu, ngữ cảnh gửi đi và phản hồi công cụ không chứa dữ liệu sở thích. Kiểm thử xác nhận điều này bằng nhà cung cấp kịch bản ghi lại đầu vào.

**D11. Lưu giữ 365 ngày không dùng.** `expires_at = last_renewed_at + ai_personalization_retention_days` (mặc định 365). Chỉ các hành động của người dùng làm mới: đặt, sửa, bật lại, và duyệt một kế hoạch có áp dụng sở thích. Đọc nền, tải lại danh sách, và tạo kế hoạch đề xuất (chưa duyệt) không làm mới. Sở thích hết hạn không được áp dụng; việc dọn dẹp xóa giá trị.

**D12. Xóa khi rời hộ.** Khi thành viên bị gỡ khỏi hộ, mọi sở thích của người đó trong hộ được đánh dấu `deleted` và xóa giá trị. Sở thích ở hộ khác không bị ảnh hưởng. Gia nhập lại không khôi phục sở thích đã xóa.

**D13. Bật tính năng mặc định tắt.** `ai_personalization_enabled` mặc định `False`. Khi tắt: API trả `PERSONALIZATION_DISABLED`, không áp dụng, không ghi.

## 3. Mô hình dữ liệu

```mermaid
stateDiagram-v2
    [*] --> active: đặt (confirmed)
    active --> active: sửa giá trị (version tăng)
    active --> disabled: người dùng tắt
    disabled --> active: người dùng bật lại
    active --> expired: quá 365 ngày không làm mới
    active --> deleted: người dùng xóa hoặc rời hộ
    disabled --> deleted: người dùng xóa hoặc rời hộ
    expired --> deleted: dọn dẹp
    deleted --> [*]
```

Bảng `preferences`: `id`, `home_id`, `subject_user_id`, `key`, `value` (số đã kiểm miền), `version`, `status`, `created_at`, `updated_at`, `last_renewed_at`, `expires_at`, `deleted_at`. Khi `deleted`, cột `value` được đặt NULL.

Cột mới `plans.applied_preferences jsonb NOT NULL DEFAULT '[]'`.

## 4. Kiểm soát rủi ro

| Rủi ro | Kiểm soát |
|---|---|
| Sở thích ghi đè yêu cầu hiện tại | D5; kiểm thử "nóng quá, 22 độ" → 22 |
| Sở thích cấp quyền | D6; kiểm thử thiết bị không được phép → không lệnh |
| Sở thích đổi kế hoạch đang chờ | D8; kiểm thử thay đổi sau tạo, duyệt bị từ chối |
| Rò rỉ giữa người dùng và hộ | Khóa kép; kiểm thử cô lập |
| Dữ liệu gửi tới nhà cung cấp | D10; kiểm thử đầu vào nhà cung cấp kịch bản |
| Ghi sở thích qua lệnh | D9; kiểm thử lệnh không đổi sở thích |
| Không xóa khi rời hộ | D12; kiểm thử gỡ thành viên và gia nhập lại |
| Sở thích tồn tại vô hạn | D11; dọn dẹp hết hạn |

## 5. Giới hạn đã biết (không được che giấu)

- **Không phải tuân thủ pháp lý.** Quyền của chủ dữ liệu (xem, sửa, xóa theo yêu cầu, và xóa tài khoản) chưa được triển khai đầy đủ. R-08 (thỏa thuận xử lý dữ liệu với nhà cung cấp AI) còn mở. Không tuyên bố tuân thủ.
- **Không atomic giữa hai kho.** Gỡ thành viên ở kho xác thực và xóa sở thích ở kho sở thích là hai thao tác. Thao tác xóa sở thích là idempotent và được gọi ngay sau khi gỡ thành công; nếu tiến trình dừng giữa chừng, sở thích không được dùng vì bước đọc kiểm tra thành viên hiện tại, và phải chạy lại thao tác dọn dẹp. Đây là giới hạn đã biết, không phải bảo đảm giao dịch.
- **PostgreSQL chưa được kiểm chứng.** Migration 0013 và kho PostgreSQL chỉ được kiểm thử ở mức mã và mô phỏng bộ nhớ. Kiểm chứng PostgreSQL là yêu cầu phát hành mở.
- **Kiểm tra trước duyệt không khóa đồng thời.** Đối chiếu `PREFERENCE_CHANGED` và việc duyệt là hai bước. Thay đổi giữa hai bước được bắt ở lần chạy sau; kế hoạch không bao giờ dùng giá trị mới mà không xác nhận lại.
- **Chỉ một khóa.** Mở rộng từ vựng cần ADR mới.
- **Nhánh mô hình không áp dụng sở thích** (D10). Đây là quyết định có chủ đích, không phải thiếu sót.

## 6. Kiểm thử và bằng chứng

Mục 9 của đề xuất liệt kê các bước. Bằng chứng nằm ở `docs/06_ai_engineering/PHASE_6D_EVALUATION_REPORT.md` khi hoàn thành. Mọi kết quả phải tách riêng: tất định, kịch bản (nhà cung cấp kịch bản), trình duyệt, và mô hình thật (không có).

## 7. Hệ quả

- Lõi nhỏ, có thể kiểm chứng đầy đủ bằng kiểm thử tất định.
- Sở thích không đi tới nhà cung cấp, nên không làm tăng rủi ro R-08 trong lõi.
- Mở rộng sau này (học hành vi, sở thích hộ, nhiều khóa, gửi cho mô hình) đều cần ADR riêng.

## 8. Bổ sung khi triển khai

Phần này ghi lại các quyết định phát sinh khi triển khai. Không thay đổi các quyết định D1 đến D13.

### 8.1 Công tắc tạm dừng lưu (saving switch)

- Người dùng có thể tạm dừng lưu sở thích mới bằng `PUT /api/v1/homes/{home_id}/preferences/settings`.
- Khi tạm dừng, mọi mục đang hoạt động bị tắt ngay. Tiếp tục lưu **không** bật lại các mục đã tắt. Người dùng phải bật lại từng mục.
- Tạm dừng hoạt động cả khi tính năng cá nhân hóa đang tắt. Tiếp tục lưu cần tính năng bật.
- **Lý do:** người dùng cần một cách dừng toàn bộ ảnh hưởng của sở thích mà không phải xóa dữ liệu.

### 8.2 Sự kiện đồng ý trong nhật ký

- Mỗi lần lưu, bật lại, tắt và xóa đều ghi một sự kiện nhật ký `preference.*`.
- Chi tiết sự kiện gồm khóa, phiên bản và `consent_text_version`. **Không** ghi giá trị.
- Bằng chứng: kiểm thử `test_audit_*` trong `tests/unit/test_personalization_6d.py` và ca `AUD-01` trong bộ đánh giá.

### 8.3 Giới hạn nhánh mô hình

- Sở thích chỉ được áp dụng trên nhánh tất định của bộ định tuyến, khi yêu cầu là mục tiêu làm mát và thiếu nhiệt độ.
- Yêu cầu đi qua nhánh mô hình **không bao giờ** nhận sở thích (D10). Ca `LEAK-01` kiểm chứng sở thích không xuất hiện trong prompt gửi tới nhà cung cấp.
- Đây là giới hạn có chủ đích. Mở rộng cần ADR riêng.

### 8.4 Xác thực giá trị ở biên API

- Thân yêu cầu nhận mọi giá trị JSON, để mọi lần từ chối đều có mã của dự án (`PREFERENCE_VALUE_INVALID`, `PREFERENCE_VALUE_OUT_OF_RANGE`, `PREFERENCE_VALUE_OFF_STEP`).
- Trước đó, Pydantic chỉ nhận số thực. Văn bản rơi vào lỗi xác thực chung, còn `true` bị ép thành `1.0` và báo sai là "ngoài miền". Đây là lỗi triển khai đã sửa, có kiểm thử hồi quy.

### 8.5 Kiểm thử bị bỏ qua và giới hạn còn lại

- Kiểm thử xóa sở thích khi gỡ thành viên (`test_member_removal_*`) bị bỏ qua trong chế độ bộ nhớ, vì route gỡ thành viên trả 501 ở chế độ này. Kiểm chứng trên PostgreSQL là **yêu cầu phát hành mở**.
- Việc xóa ở tầng store chạy trên bộ nhớ và PostgreSQL. Phần gọi từ route gỡ thành viên chưa được kiểm chứng trên PostgreSQL.
- Chưa kiểm chứng migration 0013 trên PostgreSQL. Tên ràng buộc (constraint) chưa được xác minh.

### 8.6 Bộ đánh giá

- Bộ dữ liệu `eval/datasets/personalization_6d/cases_v1.0.0.json` và `cases_v1.0.1.json`. Trạng thái `authored_unreviewed`.
- Phiên bản 1.0.1 sửa kỳ vọng của `KEY-LOCK-01`: khóa bị từ chối theo chính sách (`PREFERENCE_KEY_FORBIDDEN`, 422), không phải khóa không xác định (404). Bản 1.0.0 được giữ nguyên làm lịch sử.
- Báo cáo đầy đủ và kết quả: `docs/06_ai_engineering/PHASE_6D_EVALUATION_REPORT.md`.
