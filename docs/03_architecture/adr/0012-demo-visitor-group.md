# ADR 0012: Nhóm khách demo — chức năng ngang bằng tài khoản thật, cách ly giữa khách

- **Trạng thái:** 🟡 **Proposed** — đã triển khai và kiểm thử trên nhánh `feat/demo-functional-parity`; chờ đánh giá của chủ dự án trước khi coi là Accepted
- **Ngày:** 2026-12-10 · **Phiên bản:** V5.0.4 · **Liên quan:** [ADR 0005](0005-session-auth-csrf.md), [AI_ACCESS_AND_QUOTA](../../06_ai_engineering/AI_ACCESS_AND_QUOTA.md), [SCENES](../../05_backend/SCENES.md), [SECURITY_AND_SAFETY](../../09_security_and_governance/SECURITY_AND_SAFETY.md)

## 1. Tóm tắt

Tài khoản demo (`user-owner`, `user-member`, `user-guest`) là ba tài khoản dùng chung cho mọi khách trên bản demo công khai. Trước V5.0.4, mọi thao tác nhạy cảm bị chặn cho cả chủ nhà demo, nên khách không trải nghiệm được luồng xác nhận và phê duyệt như người dùng thật. ADR này cho phép khách demo dùng đủ chức năng của vai trò mình, và dùng **nhóm khách** (một mã ngẫu nhiên trong cookie trình duyệt) để cách ly các yêu cầu giữa các khách.

## 2. Bối cảnh (có dẫn chứng)

- Mọi khách đăng nhập demo cùng một `user_id`. Quyền theo vai trò đúng, nhưng quyết định "ai được duyệt yêu cầu nào" không thể dựa vào tài khoản.
- Trước V5.0.4, `control/plans.py` và `api/routes/plans.py` chặn `DEMO_SENSITIVE_ACTION` khi duyệt và chạy bước nhạy cảm, kể cả cho chủ nhà demo. `web/src/home/assistantPlan.ts` cũng ẩn hành động đó ở giao diện.
- Trung tâm Phê duyệt (`GET /approvals`) liệt kê **mọi** lệnh chờ của nhà. Nếu bỏ chặn mà không lọc, một khách có thể duyệt lệnh của khách khác.
- Cảnh (`scenes`) là định nghĩa dùng chung của nhà. Cho khách tạo hay sửa cảnh mà không gắn chủ thì khách này có thể xóa cảnh của khách khác.
- Phiên (`session`) đổi mỗi lần đăng nhập, kể cả khi đổi vai trò trong cùng trình duyệt. Gắn yêu cầu với phiên làm chủ nhà và thành viên của cùng một khách không thấy yêu cầu của nhau.

## 3. Phương án đã cân nhắc

| Phương án | Ưu điểm | Nhược điểm | Kết luận |
|---|---|---|---|
| A. Giữ chặn, chỉ hiện thông báo | Không đổi mã | Không đạt yêu cầu ngang bằng chức năng | Loại |
| B. Gắn yêu cầu với **phiên** | Dùng cơ chế có sẵn của V5.0.2 | Đổi vai trò tạo phiên mới, nên không thể duyệt yêu cầu của thành viên cùng khách | Loại |
| C. Gắn với **nhóm khách** (cookie `smarthome_demo_group`) | Giữ qua đăng xuất và đổi vai trò; khách khác không có mã nên không thấy | Cookie là bearer token như cookie phiên; mất cookie là mất nhóm | **Chọn** |
| D. Tài khoản demo riêng cho từng khách | Cách ly tuyệt đối | Cần tạo tài khoản động, vi phạm giới hạn "không cấp tài khoản riêng" của phạm vi | Loại |

## 4. Quyết định

1. **Nhóm khách.** Đăng nhập demo cấp (hoặc giữ) cookie `smarthome_demo_group`: mã ngẫu nhiên 32 byte (43 ký tự base64url), `HttpOnly`, `SameSite=Strict`, `Secure` theo cấu hình `SMARTHOME_COOKIE_SECURE`, sống 30 ngày. Máy chủ chỉ chấp nhận mã đúng định dạng; mã sai định dạng được thay bằng mã mới.
2. **Khóa cách ly.** Mỗi yêu cầu demo tính `demo_binding` = SHA-256 của mã nhóm (hoặc của mã phiên nếu thiếu nhóm). Giá trị này không bao giờ là `None` cho phiên demo, và không xuất hiện trong phản hồi API. Hàm `binding_of(actor)` là điểm duy nhất đọc giá trị này.
3. **Gắn bản ghi.** Kế hoạch (`plans.session_binding`, đã có từ 0007), lệnh (`commands.session_binding`) và cảnh (`scenes.session_binding`) do phiên demo tạo sẽ mang khóa này. Bản ghi của nhà (không phải demo) mang `NULL`. Migration `0009` chỉ thêm hai cột tùy chọn.
4. **Quy tắc đọc và quyết định.**
   - Kế hoạch, lệnh chờ xác nhận và trung tâm Phê duyệt: chỉ thấy và quyết định khi khóa khớp. Khóa không khớp trả `404`, không trả `403`, để không lộ sự tồn tại.
   - Cảnh: khách thấy cảnh chung của nhà và cảnh của chính nhóm mình; chỉ sửa, xóa được cảnh của chính nhóm mình (cảnh chung trả `403`). Chạy cảnh nhìn thấy được vẫn qua chính sách từng bước.
5. **Chức năng ngang bằng.** Bỏ chặn `DEMO_SENSITIVE_ACTION` và `refuse_demo_session` ở tạo/sửa/xóa cảnh. Chủ nhà demo tự xác nhận bước nhạy cảm kế hoạch của mình (`confirm_sensitive`), giống chủ nhà riêng. Thành viên demo gửi lệnh nhạy cảm, chủ nhà cùng nhóm duyệt hoặc từ chối.
6. **Giữ nguyên những gì không đổi.** Chính sách, kiểm tra năng lực, digest, hết hạn, idempotency, xác minh thực thi và audit không đổi. Hạn mức Gemini không đổi. `refuse_demo_session` vẫn áp dụng cho thêm/xóa thành viên, hành vi bộ giả lập và đổi mật khẩu.
7. **Ranh giới nhà mô phỏng.** Mọi lệnh, xác nhận, kế hoạch và lần chạy cảnh của phiên demo đều kiểm `home_is_simulator_only` ở phía máy chủ (`refuse_demo_physical`). Nhà có cổng thật không bao giờ nhận lệnh từ phiên demo.

## 5. Hệ quả

- **Được:** khách demo trải nghiệm đầy đủ luồng xác nhận và phê duyệt; khách không thấy và không quyết định được yêu cầu của nhau; cảnh chung không bị khách sửa hay xóa.
- **Đánh đổi:** cookie nhóm là bearer token. Ai có cookie sẽ dùng được nhóm đó. Đây là mức bảo vệ ngang với cookie phiên hiện tại; không dùng cookie này cho bất kỳ quyền nào ngoài nhóm demo.
- **Hạn chế đã biết:** nhóm chỉ là một trình duyệt; mở ở trình duyệt khác là nhóm khác. Quyết định theo nhóm không thay thế xác thực người dùng thật. Hạn mức Gemini vẫn theo phiên (không đổi trong V5.0.4), nên đổi vai trò vẫn tạo phiên mới như trước; đây là điểm cần xem lại trước khi mở rộng demo.

## 6. Kiểm chứng

| Nội dung | Kiểm thử | Trạng thái |
|---|---|---|
| Chủ nhà demo tự xác nhận bước nhạy cảm | `test_demo_owner_confirms_its_own_sensitive_plan_step` | Đã chạy trên PostgreSQL cô lập |
| Kế hoạch hỗn hợp: bước thường chạy, bước nhạy cảm chờ | `test_mixed_plan_runs_ordinary_steps_and_waits_for_the_sensitive_one` | Đã chạy |
| Ví dụ bắt buộc: bình nóng lạnh, đèn phòng ngủ, tivi | `test_required_example_is_a_three_device_plan_with_owner_confirmation` | Đã chạy |
| Thành viên gửi, chủ nhà cùng nhóm duyệt | `test_member_request_is_approved_by_the_owner_of_the_same_visitor` | Đã chạy |
| Chủ nhà cùng nhóm từ chối | `test_member_request_can_be_rejected_by_the_owner` | Đã chạy |
| Khách khác không thấy và không quyết định | `test_unrelated_visitor_cannot_see_or_decide_another_visitors_request` | Đã chạy |
| Quyết định một lần; yêu cầu hết hạn | `test_a_request_can_be_decided_only_once`; `test_an_expired_request_cannot_be_approved` | Đã chạy |
| Cảnh cách ly; cảnh chung không đổi được | `test_demo_owner_manages_its_own_scenes_and_others_cannot_see_them`; `test_demo_owner_cannot_change_a_household_scene` | Đã chạy |
| Khách không duyệt, không sửa cảnh | `test_demo_guest_cannot_decide_or_change_scenes` | Đã chạy |
| Cookie nhóm giữ qua đổi vai trò; cookie sai định dạng không được tin | `test_demo_login_issues_a_group_that_survives_role_switches`; `test_a_malformed_group_cookie_is_not_trusted` | Đã chạy |
| Nhà không mô phỏng: từ chối lệnh, xác nhận, cảnh và kế hoạch | `test_demo_visitor_is_refused_in_a_home_that_is_not_simulator_only`; `test_demo_ai_is_refused_when_the_home_is_not_simulator_only` | Đã chạy |
| Hạn mức, guardrail, định tuyến, 3D | `test_ai_quota_pg.py`, `test_demo_login_api.py`, web `vitest` | Đã chạy (xem báo cáo) |

Mọi kiểm thử dùng nhà mô phỏng và nhà cung cấp AI giả lập (`PlanProvider`). Không gọi Gemini thật, không truy cập production.

## 7. Giới hạn và việc tiếp theo

- Chưa kiểm tra trên Render sau khi triển khai; cần chủ dự án duyệt trước khi đưa lên `deploy/render-demo`.
- Migration `0009` thêm cột tùy chọn; nâng cấp không mất dữ liệu. Hạ cấp (`down`) xóa cột, nên làm sau khi sao lưu theo [DATABASE_BACKUP_RECOVERY](../../10_devops/DATABASE_BACKUP_RECOVERY.md).
- Hạn mức AI theo nhóm khách (thay vì theo phiên) là việc riêng, cần thiết kế lại với [AI_ACCESS_AND_QUOTA](../../06_ai_engineering/AI_ACCESS_AND_QUOTA.md).
