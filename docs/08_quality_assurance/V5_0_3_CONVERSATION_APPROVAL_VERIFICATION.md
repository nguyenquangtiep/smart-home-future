# Kiểm chứng V5.0.3: hội thoại nhiều lượt và trải nghiệm xác nhận

> **Tóm tắt.** V5.0.3 sửa bốn vấn đề lộ ra khi người dùng thật thử bản V5.0.2:
> - trợ lý quên ngữ cảnh giữa các lượt;
> - chủ nhà phải chờ "chủ nhà khác" duyệt chính lệnh của mình;
> - khung soạn tin bị đẩy khỏi màn hình;
> - phần phê duyệt nằm lẫn trong trang Lịch sử.
>
> Mọi kiểm thử dùng nhà mô phỏng, mô hình AI giả có tính tất định và PostgreSQL 18 cô lập (`127.0.0.1:55432`, dữ liệu tổng hợp). Không gọi Gemini thật, không truy cập cơ sở dữ liệu production, không thay đổi cấu hình Render. Ngày kiểm chứng: 2026-12-10, nhánh `feat/conversational-ai-approval-ux` tách từ `main` `3c86dfd`.

## 1. Nguyên nhân gốc

| Vấn đề | Nguyên nhân gốc | Cách sửa |
|---|---|---|
| Trợ lý quên ngữ cảnh ("Phòng khách nha." không được hiểu) | Frontend chỉ gửi `{message}` tới `POST /plans`; planner không nhận lượt hội thoại nào trước đó | Client gửi kèm `history` có giới hạn; server không lưu hội thoại ([thiết kế](../06_ai_engineering/AI_AGENT_DESIGN.md#9-ngữ-cảnh-hội-thoại-nhiều-lượt-v503)) |
| Chủ nhà bị báo "chờ chủ nhà xác nhận" | Policy đã cho phép chủ nhà tự xác nhận, nhưng giao diện gửi lệnh rồi để lệnh đó nằm chờ trong Lịch sử. Kế hoạch AI dừng ở bước nhạy cảm, không có đường tự xác nhận | Hộp thoại tự xác nhận cho chủ nhà; `confirm_sensitive` khi chạy kế hoạch ([phân biệt ba khái niệm](../09_security_and_governance/SECURITY_AND_SAFETY.md#v503--ủy-quyền-xác-nhận-của-người-và-duyệt-kế-hoạch-ai)) |
| Duyệt rồi mới thực hiện là hai bước rời | Thẻ kế hoạch có hai nút "Duyệt" và "Thực hiện" | Một nút "Xác nhận và thực hiện", bên trong vẫn duyệt theo digest rồi mới chạy |
| Khung soạn tin trôi khỏi màn hình | Trang trợ lý cao theo nội dung; cả trang cuộn | Khung trò chuyện cao vừa vùng nhìn thấy; chỉ danh sách tin nhắn cuộn ([UX](../04_ui_ux_and_frontend/product/ui-desktop.md#v503-trợ-lý-dạng-trò-chuyện-và-trung-tâm-phê-duyệt)) |
| Phê duyệt nằm trong Lịch sử | Không có điểm vào riêng cho chủ nhà | Mục điều hướng "Phê duyệt" và `GET /approvals` (chỉ chủ nhà) |

## 2. Kết quả kiểm thử

| Bộ kiểm thử | Lệnh | Kết quả |
|---|---|---|
| Hội thoại nhiều lượt (mới) | `pytest tests/unit/test_conversational_planning.py` | 16 đạt |
| Trung tâm phê duyệt, tự xác nhận (mới) | `pytest tests/unit/test_approval_center.py` | 12 đạt |
| Unit test liên quan tới xác nhận lệnh (13 file) | `pytest` các file có `/confirmation` hoặc `awaiting_confirmation` | 237 đạt |
| PostgreSQL: AI demo, kế hoạch, luồng V5 | `pytest tests/integration/test_ai_quota_pg.py test_plans_pg.py test_v5_integrated_flow_pg.py` | 27 đạt (3 test mới) |
| PostgreSQL: các file chạm luồng xác nhận | `test_ai_quota_pg`, `test_auth_api`, `test_homes_api`, `test_persistence`, `test_s2_10_approver_authority_ha`, `test_s2_foundation_pg` | 103 đạt |
| Frontend | `npx tsc --noEmit`, `npx vitest run`, `npm run build` | sạch; 21 file, 160 test đạt; build đạt |
| Trình duyệt (Playwright, Chrome headless) | `web/qa/v5-0-3-chat-approvals.mjs` | 25/25 kiểm tra đạt |
| Lint | `ruff check src tests`, `ruff format --check` | đạt |

Theo chỉ đạo, không chạy toàn bộ bộ hồi quy trên máy local. CI của PR là nguồn kết quả đầy đủ.

### Đối chiếu yêu cầu kiểm thử

| Yêu cầu | Bằng chứng |
|---|---|
| Hỏi lại rồi trả lời bằng tiếng Việt | `test_vietnamese_clarification_becomes_a_valid_plan_for_the_living_room_ac`; trình duyệt: ảnh 01 |
| Sửa thiết bị hoặc nhiệt độ đã nêu | `test_correction_produces_a_new_plan_and_never_runs_the_old_one`; ảnh 02 |
| Cuộc trò chuyện mới, hủy yêu cầu | `test_a_new_conversation_sends_no_earlier_turns`, `test_cancellation_plans_nothing_and_stores_no_plan`; trình duyệt "new conversation clears the thread" |
| Cô lập hội thoại | `test_server_keeps_no_conversation_between_requests_or_users`; PostgreSQL `test_demo_conversations_never_mix_between_visitors` (hai khách cùng tài khoản demo) |
| Prompt injection qua lịch sử | `test_forged_turns_cannot_escape_the_data_block_or_authorize_a_sensitive_step` |
| Chủ nhà ra lệnh thường | `test_owner_ordinary_command_runs_immediately_without_any_approval` |
| Chủ nhà tự xác nhận lệnh nhạy cảm | `test_owner_self_confirms_their_own_sensitive_command`, `test_owner_confirms_the_sensitive_steps_of_their_own_plan_explicitly`; ảnh 05 |
| Yêu cầu của thành viên vào luồng phê duyệt | `test_member_sensitive_request_enters_the_owner_approval_centre`, `test_member_cannot_self_confirm_or_approve_a_sensitive_plan`, `test_owner_cannot_act_on_a_member_plan`; PostgreSQL `test_demo_member_request_reaches_the_demo_owner_approval_centre`; ảnh 08, 09 |
| Từ chối khách và nhà khác | `test_approval_centre_is_owner_only_and_household_scoped`; PostgreSQL kiểm tra hai chiều nhà riêng ↔ nhà demo |
| Hạn chế nhạy cảm của demo | `test_demo_session_cannot_approve_a_sensitive_step` (có sẵn), `test_demo_owner_cannot_self_confirm_through_the_assistant` (mới) |
| Chống thực hiện trùng | `PLAN_ALREADY_EXECUTED` khi chạy lại (trong `test_owner_confirms_the_sensitive_steps_of_their_own_plan_explicitly`); `409 NOT_AWAITING` trong `test_already_processed_request_cannot_be_decided_again`; `test_failed_approval_never_executes` |
| Yêu cầu hết hạn hoặc đã xử lý | `test_expired_request_is_not_listed_and_never_executes`, `test_rejected_request_is_cancelled_and_never_sent` |
| Hạn mức AI | `test_one_planning_request_with_history_reserves_exactly_one_ai_call`, `test_history_counts_toward_the_prompt_size_limit`, `test_out_of_bound_history_is_refused_before_any_provider_call` |
| Hội thoại dài, khung soạn tin luôn hiện | trình duyệt: desktop, di động và khi vùng nhìn co lại (giả lập bàn phím ảo); ảnh 03, 06 |
| Trung tâm phê duyệt desktop và di động | ảnh 08, 09, 10 |
| Hồi quy điều hướng 3D | trình duyệt: chuyển 3D → Trợ lý → Phê duyệt → 3D, canvas vẫn hiện, không lỗi trang; ảnh 11 |

## 3. Ảnh chụp

| Ảnh | Nội dung |
|---|---|
| ![](assets/v5-0-3/01_desktop_multiturn_plan.png) | 01. Hỏi lại "phòng nào?", trả lời "Phòng khách nha." thành kế hoạch điều hòa phòng khách 27°C, một nút "Xác nhận và thực hiện" |
| ![](assets/v5-0-3/02_desktop_correction_supersedes.png) | 02. "À không, đổi thành 25 độ." Kế hoạch cũ ghi "Đã thay bằng yêu cầu mới" và không thể thực hiện |
| ![](assets/v5-0-3/03_desktop_long_thread_jump.png) | 03. Hội thoại dài: chỉ danh sách tin nhắn cuộn, khung soạn tin cố định, nút "Tin nhắn mới nhất" |
| ![](assets/v5-0-3/04_desktop_confirm_and_run_done.png) | 04. Một thao tác: duyệt theo digest rồi chạy, kết quả đã xác minh |
| ![](assets/v5-0-3/05_desktop_owner_self_confirm.png) | 05. Chủ nhà tự xác nhận bước mở khóa, không phải chờ ai khác |
| ![](assets/v5-0-3/06_mobile_long_thread.png) | 06. Di động 390×844: khung soạn tin nằm trên thanh điều hướng dưới |
| ![](assets/v5-0-3/07_mobile_member_sensitive_explained.png) | 07. Thành viên: kế hoạch có bước nhạy cảm được giải thích rõ, không bị chuyển sang người khác |
| ![](assets/v5-0-3/08_desktop_approval_centre.png) | 08. Trung tâm phê duyệt: người yêu cầu, thiết bị, phòng, rủi ro, thời điểm, hạn; huy hiệu số lượng |
| ![](assets/v5-0-3/09_mobile_approval_centre.png) | 09. Trung tâm phê duyệt trên di động |
| ![](assets/v5-0-3/10_mobile_approval_centre_empty.png) | 10. Trạng thái trống sau khi từ chối |
| ![](assets/v5-0-3/11_desktop_3d_after_navigation.png) | 11. Mô hình 3D vẫn hiển thị sau khi chuyển qua lại giữa các trang |

## 4. Giới hạn còn lại

- **Hội thoại không bền:** lịch sử chỉ nằm trong bộ nhớ trang và mất khi tải lại. Đây là chủ đích để không lưu hội thoại thô.
- **Hủy yêu cầu ghi là `unsupported`:** ràng buộc `CHECK` của bảng `ai_interactions` (migration 0006) không có giá trị "cancelled". Để tránh thêm migration không cần thiết, kết quả hủy được ghi là `unsupported`, còn API trả thêm cờ `cancelled`.
- **Chất lượng hiểu tiếng Việt của Gemini thật chưa được đo:** mọi kiểm thử dùng mô hình giả. Khả năng hiểu các câu sửa, câu tham chiếu của mô hình thật cần đánh giá riêng khi bật Gemini.
- **Kế hoạch AI của thành viên có bước nhạy cảm không được chuyển cho chủ nhà duyệt:** giao diện giải thích và chỉ dẫn thành viên gửi lệnh thủ công. Luồng chuyển giao không được hỗ trợ, theo đúng yêu cầu.
- **Bàn phím ảo mới được giả lập bằng cách thu nhỏ vùng nhìn:** chưa thử trên điện thoại thật.
- **Một kiểm thử eval có sẵn lỗi trên Windows:** `test_committed_results_match_the_current_dataset_and_policy` lỗi do `core.autocrlf` đổi ký tự xuống dòng. Lỗi này cũng xảy ra trên `main` sạch và không liên quan thay đổi này.
