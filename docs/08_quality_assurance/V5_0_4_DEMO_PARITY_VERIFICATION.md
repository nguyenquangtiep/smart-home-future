# Kiểm chứng V5.0.4: chức năng ngang bằng cho tài khoản demo

> **Tóm tắt.** V5.0.4 cho phép tài khoản demo dùng đủ luồng xác nhận và phê duyệt như tài khoản thật, nhưng vẫn cách ly giữa các khách truy cập công khai. Chủ nhà demo tự xác nhận bước nhạy cảm; thành viên demo gửi yêu cầu chờ chủ nhà cùng nhóm khách duyệt; khách demo khác không thấy và không quyết định được yêu cầu đó. Thiết kế và lý do: [ADR 0012](../03_architecture/adr/0012-demo-visitor-group.md).
>
> Mọi kiểm thử dùng nhà mô phỏng, nhà cung cấp AI giả có tính tất định và PostgreSQL 18 cô lập (`127.0.0.1:55432`, thư mục dữ liệu tạm, dữ liệu tổng hợp). Không gọi Gemini thật, không truy cập cơ sở dữ liệu production, không thay đổi cấu hình Render. Ngày kiểm chứng: 2026-12-10, nhánh `feat/demo-functional-parity` tách từ `origin/main` `16780bd`.

## 1. Phạm vi và trạng thái

| Hạng mục | Trạng thái | Bằng chứng |
|---|---|---|
| Chủ nhà demo tự xác nhận bước nhạy cảm | Đã triển khai, đã kiểm thử | `test_demo_owner_confirms_its_own_sensitive_plan_step` |
| Ví dụ bắt buộc: bình nóng lạnh, đèn phòng ngủ, tivi (kế hoạch ba thiết bị) | Đã triển khai, đã kiểm thử bằng nhà cung cấp AI giả | `test_required_example_is_a_three_device_plan_with_owner_confirmation` |
| Kế hoạch hỗn hợp: bước thường chạy, bước nhạy cảm chờ | Đã triển khai, đã kiểm thử | `test_mixed_plan_runs_ordinary_steps_and_waits_for_the_sensitive_one` |
| Thành viên demo gửi, chủ nhà cùng nhóm duyệt hoặc từ chối | Đã triển khai, đã kiểm thử | `test_member_request_is_approved_by_the_owner_of_the_same_visitor`; `test_member_request_can_be_rejected_by_the_owner` |
| Khách demo khác không thấy và không quyết định | Đã triển khai, đã kiểm thử | `test_unrelated_visitor_cannot_see_or_decide_another_visitors_request` |
| Quyết định một lần; yêu cầu hết hạn | Đã triển khai, đã kiểm thử | `test_a_request_can_be_decided_only_once`; `test_an_expired_request_cannot_be_approved` |
| Không lộ `session_binding` và mã nhóm khách trong phản hồi | Đã triển khai, đã kiểm thử | `test_demo_owner_confirms_its_own_sensitive_plan_step`; `test_member_request_is_approved_by_the_owner_of_the_same_visitor` (lệnh); `test_demo_owner_manages_its_own_scenes_and_others_cannot_see_them` (cảnh) |
| Cách ly cảnh; cảnh chung không đổi được | Đã triển khai, đã kiểm thử | `test_demo_owner_manages_its_own_scenes_and_others_cannot_see_them`; `test_demo_owner_cannot_change_a_household_scene` |
| Khách không duyệt và không sửa cảnh | Đã triển khai, đã kiểm thử | `test_demo_guest_cannot_decide_or_change_scenes` |
| Từ chối nhà không mô phỏng (lệnh, xác nhận, cảnh, kế hoạch) | Đã triển khai, đã kiểm thử | `test_demo_visitor_is_refused_in_a_home_that_is_not_simulator_only`; `test_demo_ai_is_refused_when_the_home_is_not_simulator_only` |
| Migration 0009 nâng cấp và hạ cấp | Đã kiểm thử | `test_ai_quota_pg.py` (kiểm tra phiên bản 9, hạ về 6 rồi nâng lại); `test_migrations_frozen.py` |
| Hạn mức AI, guardrail, định tuyến | Không đổi, đã kiểm thử hồi quy tập trung | `test_ai_quota_pg.py`, `test_demo_login_api.py` |
| Giao diện: một hộp thoại xác nhận, một trung tâm Phê duyệt cho demo và tài khoản thật | Đã triển khai, đã kiểm thử đơn vị và kiểm tra trên trình duyệt | `web/src/home/assistantPlan.test.ts`; ảnh mục 5 |
| Gemini thật, production, Render | **Không thực hiện** (đúng yêu cầu) | — |

## 2. Kết quả kiểm thử

| Bộ kiểm thử | Kết quả | Ghi chú |
|---|---|---|
| `tests/integration/test_demo_parity_pg.py` (PostgreSQL cô lập, tuần tự) | **14 đạt / 14** | Gồm hai assert mới về `session_binding` |
| Tập trung: `test_ai_quota_pg`, `test_demo_login_api`, `test_scenes_pg`, `test_scenes_api`, `test_plans_pg`, `test_demo_login` (unit), `test_migrations_frozen` | **89 đạt / 89** | Chạy tuần tự, không song song |
| `ruff check .` | Đạt | |
| `ruff format --check .` | Đạt (343 tệp) | |
| `npm test` (vitest, web) | **166 đạt / 166** | Chạy trước khi bổ sung kiểm tra backend; mã web không đổi sau đó |
| `tsc --noEmit` (web) | Đạt | |
| Baseline `origin/main` (kiểm thử tích hợp đầy đủ, PostgreSQL cô lập) | 464 đạt | Dùng để so sánh hồi quy |
| Chạy đầy đủ unit + integration trên nhánh hiện tại | **Chưa hoàn tất** | Bị dừng ở khoảng 20% do thiếu bộ nhớ. Không có lỗi nào được ghi nhận trong phần đã chạy. Bộ kiểm thử hồi quy toàn diện được giao cho GitHub CI |

Lưu ý: bộ kiểm thử đầy đủ không được hoàn tất trên máy này. Hồi quy toàn diện cần được xác nhận bởi CI trên PR.

## 3. Ranh giới bảo mật (kiểm tra ở máy chủ)

Mọi quyết định dưới đây nằm trong backend. Giao diện chỉ hiển thị, không phải lớp bảo vệ.

1. **Nhà mô phỏng bắt buộc cho phiên demo.** `refuse_demo_physical` (`api/identity.py`) được gọi ở `POST /homes/{id}/commands`, `POST /commands/{id}/confirmation`, và `POST /scenes/{id}/runs`. Kế hoạch AI đi qua `_allow_demo_simulator_only` của V5.0.2. Nhà có cổng thật (ví dụ Home Assistant) bị từ chối với `DEMO_SESSION_LIMITED`.
2. **Khóa cách ly theo nhóm khách.** `binding_of(actor)` (`control/policy.py`) là điểm duy nhất đọc khóa. Khóa không bao giờ xuất hiện trong phản hồi (`exclude=True`, `repr=False`). Không có mã nhóm trong phản hồi.
3. **Lệnh và kế hoạch.** `ControlService.confirm` và approval list lọc theo khóa. Khóa không khớp trả `404`, không trả `403`, để không lộ sự tồn tại.
4. **Cảnh.** Khách chỉ sửa được cảnh của chính nhóm. Cảnh chung của nhà trả `403` khi sửa hoặc xóa. Lịch sử chạy được lọc theo cảnh nhìn thấy được.
5. **Không đổi vai trò, thành viên, mật khẩu.** Các route `members`, `simulator` và đổi mật khẩu vẫn từ chối phiên demo (`refuse_demo_session`).
6. **Chính sách và xác minh không đổi.** Digest, hết hạn, idempotency, xác minh thực thi, audit và hạn mức Gemini được giữ nguyên, có test hồi quy.

## 4. Giới hạn đã biết

- **Cookie nhóm khách là bearer token.** Ai có cookie `smarthome_demo_group` sẽ dùng được nhóm đó. Mức bảo vệ ngang với cookie phiên hiện có.
- **Nhóm theo trình duyệt.** Mở ở trình duyệt khác là nhóm khác.
- **Hạn mức AI vẫn theo phiên** (không đổi trong V5.0.4). Đổi vai trò tạo phiên mới như trước.
- **Lịch sử lệnh của nhà vẫn chung** ở một số màn hình tổng quan. Đây là hành vi có sẵn, không thuộc phạm vi cách ly của V5.0.4.
- **Chưa kiểm chứng với Gemini thật.** Luồng AI trong bản này được kiểm chứng bằng nhà cung cấp AI giả có tính tất định.

## 5. Ảnh kiểm tra trên trình duyệt

Kiểm tra trên máy chủ cục bộ với nhà mô phỏng, cơ sở dữ liệu cô lập. Không có email, token hay bí mật trong ảnh. Trình tự:

1. Thành viên demo yêu cầu mở khóa cửa chính, và hộp thoại xác nhận báo yêu cầu sẽ gửi chủ nhà.
2. Chủ nhà demo (cùng trình duyệt, đổi vai trò) thấy yêu cầu trong trung tâm Phê duyệt.
3. Chủ nhà bấm "Phê duyệt" và xác nhận trong hộp thoại.
4. Yêu cầu được xử lý; lệnh đang thực hiện.
5. Sau khi kiểm tra, khóa được khóa lại để trả về trạng thái ban đầu ("Đã khóa").

Ảnh (trong `docs/08_quality_assurance/assets/demo-parity/`):

- `01_owner_sees_member_request.jpg`: trung tâm Phê duyệt có yêu cầu của thành viên.
- `02_owner_approval_dialog.jpg`: hộp thoại xác nhận phê duyệt.
- `03_request_approved.jpg`: yêu cầu đã được phê duyệt.
- `04_lock_unlocking.jpg`: khóa đang mở.
- `05_lock_restored.jpg`: khóa đã khóa lại.

Ảnh bước gửi yêu cầu của thành viên không được lưu trên đĩa, nên không đưa vào bộ ảnh.

## 6. Migration 0009 và giới hạn khôi phục

- **Nội dung:** thêm cột tùy chọn `session_binding` (text, kiểm tra định dạng SHA-256 hex 64 ký tự) cho `commands` và `scenes`. Không xóa, không đổi dữ liệu có sẵn. Bản ghi cũ có `NULL`, nghĩa là dùng chung như trước.
- **Nâng cấp:** `0009_demo_visitor_binding.up.sql`. An toàn với dữ liệu hiện có.
- **Hạ cấp:** `0009_demo_visitor_binding.down.sql` xóa hai cột. Mất khóa cách ly của lệnh và cảnh tạo sau khi nâng cấp; bản ghi vẫn còn nhưng không còn được cách ly.
- **Yêu cầu trước khi đưa lên production:** sao lưu revision hiện tại theo [DATABASE_BACKUP_RECOVERY](../10_devops/DATABASE_BACKUP_RECOVERY.md) trước khi nâng cấp. Không hạ cấp tự động nếu triển khai lỗi. Đây là cùng rủi ro đã được ghi nhận khi triển khai V5.0.3 (sao lưu không được làm mới cho bản triển khai đó).

## 7. Việc tiếp theo

1. CI trên PR chạy bộ kiểm thử đầy đủ (hồi quy toàn diện).
2. Chủ dự án duyệt ADR 0012 (đang Proposed).
3. Trước khi triển khai lên Render: sao lưu, rồi mới đưa migration 0009 vào `deploy/render-demo`. Quyết định này cần xác nhận riêng.
