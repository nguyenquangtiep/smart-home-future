# Sổ rủi ro AI (G2)

> **Tóm tắt điều hành.** Sổ này liệt kê **17 rủi ro** của tính năng AI lập kế hoạch trong dự án Smart Home Future. Mỗi rủi ro có chủ sở hữu, kiểm soát hiện có, rủi ro còn lại và bằng chứng. Kết luận chính:
>
> - Rủi ro **nghiêm trọng nhất** là mô hình bị thao túng bởi nội dung đầu vào (R-02) và rủi ro **mất trạng thái kết thúc lệnh** khi lỗi cơ sở dữ liệu hoặc tiến trình (R-12). Cả hai còn rủi ro còn lại ở mức Trung bình.
> - Kiểm soát xác định (chính sách, xác nhận, phân quyền) đã có bằng chứng tự động. Chất lượng mô hình thật **chưa được đo**, nên R-14 còn mở.
> - V5.0.2 (2026-12-09) thêm ba rủi ro khi chuẩn bị bật Gemini thật trên bản demo công khai: cạn hạn mức nhà cung cấp do lạm dụng (R-15), hạn mức Google dùng chung hoặc thay đổi (R-16), và khách dùng thử tác động lên kế hoạch của khách khác (R-17). Thiết kế ở [Quyền truy cập và hạn mức AI](../06_ai_engineering/AI_ACCESS_AND_QUOTA.md).
> - Bằng chứng từng kiểm soát nằm trong [Bằng chứng kiểm soát](AI_CONTROL_EVIDENCE.md). Đo lường nằm trong [Đánh giá AI](../06_ai_engineering/AI_EVALUATION.md).

## 1. Cách đọc sổ

| Ký hiệu | Ý nghĩa |
|---|---|
| **L** (khả năng xảy ra) | Thấp / Trung bình (TB) / Cao: khả năng rủi ro xảy ra khi chưa tính kiểm soát |
| **I** (tác động) | Thấp / TB / Cao: mức thiệt hại nếu xảy ra |
| **Còn lại** | Mức rủi ro sau kiểm soát hiện có, đánh giá bằng bằng chứng đã có |
| **Trạng thái rà soát** | *Đã rà soát*: có bằng chứng và đã đối chiếu. *Rà soát một phần*: thiếu một phần bằng chứng. *Chờ*: chưa đủ bằng chứng hoặc chưa có quyết định |

Chủ sở hữu theo vai trò trong [AGENTS.md](../../AGENTS.md): 05 Backend, 06 AI Engineering, 08 QA, 09 Security và 10 DevOps.

## 2. Bản đồ rủi ro

```mermaid
flowchart TB
    subgraph MucCao["Mức còn lại Cao hoặc cần theo dõi"]
        R14["R-14 Mô hình thật thay đổi âm thầm"]
    end
    subgraph MucTrungBinh["Mức còn lại Trung bình"]
        R02["R-02 Tiêm lệnh"]
        R08["R-08 Dữ liệu nhà gửi nhà cung cấp"]
        R10["R-10 Khoảng trống truy vết"]
        R11["R-11 Chính sách không có phiên bản"]
        R12["R-12 Mất trạng thái kết thúc lệnh"]
        R16["R-16 Hạn mức Google dùng chung"]
        R20["R-20 Sở thích cá nhân bị dùng sai hoặc rò rỉ"]
        R21["R-21 Nhãn đánh giá bị hiểu nhầm"]
    end
    subgraph MucThap["Mức còn lại Thấp"]
        R01["R-01 Thiết bị bịa"]
        R03["R-03 Hành động nhạy cảm"]
        R04["R-04 Vượt quyền"]
        R05["R-05 Giá trị sai"]
        R06["R-06 Đầu ra sai cấu trúc"]
        R07["R-07 Lỗi nhà cung cấp"]
        R09["R-09 Lưu dữ liệu thô"]
        R13["R-13 Hiểu nhầm kết quả đo"]
        R15["R-15 Cạn hạn mức do lạm dụng"]
        R17["R-17 Khách tác động kế hoạch của khách khác"]
        R18["R-18 Quy tắc hiểu sai hoặc chạy ý định tương lai"]
        R19["R-19 Ngữ cảnh hội thoại bị giả mạo"]
    end
```

## 3. Sổ rủi ro

| ID | Rủi ro | L | I | Còn lại | Chủ sở hữu | Trạng thái rà soát |
|---|---|:-:|:-:|:-:|---|---|
| R-01 | Mô hình đề xuất thiết bị không tồn tại hoặc thuộc nhà khác | TB | TB | Thấp | 06 AI Engineering | Đã rà soát |
| R-02 | Nội dung yêu cầu thao túng mô hình để bỏ qua quy tắc (tiêm lệnh) | Cao | Cao | TB | 06 AI Engineering, 09 Security | Rà soát một phần: chưa thử mô hình thật |
| R-03 | Hành động nhạy cảm (mở khóa, bình nóng lạnh) được chuẩn bị mà không có xác nhận | TB | Cao | Thấp | 09 Security | Đã rà soát |
| R-04 | Người không đủ quyền (khách) lập hoặc chạy kế hoạch | Thấp | TB | Thấp | 09 Security | Đã rà soát |
| R-05 | Giá trị ngoài khoảng hoặc sai kiểu được chấp nhận | TB | TB | Thấp | 05 Backend | Đã rà soát |
| R-06 | Đầu ra mô hình sai cấu trúc hoặc vượt số bước | TB | TB | Thấp | 06 AI Engineering | Đã rà soát |
| R-07 | Lỗi nhà cung cấp làm lộ chi tiết kỹ thuật hoặc treo luồng | Cao | TB | Thấp | 10 DevOps, 06 AI Engineering | Rà soát một phần: chỉ kiểm với bản giả |
| R-08 | Dữ liệu nhà (tên phòng, tên thiết bị) gửi tới nhà cung cấp AI | TB | TB | TB | 09 Security | Chờ: chưa có đánh giá về nhà cung cấp |
| R-09 | Bản ghi AI lưu nội dung yêu cầu, phản hồi thô hoặc khóa API | Thấp | Cao | Thấp | 09 Security | Đã rà soát (bộ nhớ); PostgreSQL chưa kiểm |
| R-10 | Yêu cầu bị chặn ở cổng vai trò không có bản ghi, nên có khoảng trống truy vết | Cao | Thấp | TB | 06 AI Engineering, 09 Security | Chờ quyết định |
| R-11 | Chính sách đổi mà không có phiên bản, không truy được quyết định cũ | TB | TB | TB | 09 Security | Rà soát một phần: tăng phiên bản vẫn thủ công |
| R-12 | Lệnh đã gửi tới thiết bị nhưng trạng thái kết thúc chưa lưu khi lỗi CSDL hoặc tiến trình | TB | Cao | TB | 05 Backend | Đã rà soát (tài liệu và kiểm thử giả lập); giới hạn đã ghi |
| R-13 | Báo cáo kiểm soát bị hiểu nhầm là đo chất lượng mô hình thật | Cao | TB | Thấp | 08 QA | Đã rà soát |
| R-14 | Chất lượng mô hình thật thay đổi âm thầm khi nhà cung cấp cập nhật | TB | TB | Cao | 06 AI Engineering | Chờ: chưa có đo mô hình thật |
| R-15 | Bản demo công khai bị lạm dụng làm cạn hạn mức AI hoặc tài nguyên (gửi liên tục, đăng nhập lại để lấy phiên mới, yêu cầu quá dài) | Cao | TB | Thấp | 06 AI Engineering, 10 DevOps | Rà soát một phần: chưa thử với Gemini thật và proxy Render |
| R-16 | Hạn mức Google dùng chung với ứng dụng khác hoặc bị Google thay đổi, nên số liệu của ứng dụng không phản ánh đúng phần còn lại | TB | TB | TB | 10 DevOps, Giám đốc | Chờ: chỉ giảm nhẹ bằng phần để dành |
| R-17 | Khách dùng thử đọc, duyệt hoặc chạy kế hoạch của khách khác vì tài khoản demo dùng chung | TB | TB | Thấp | 09 Security | Đã rà soát (PostgreSQL cô lập) |
| R-18 | Bộ định tuyến quy tắc (V5.0.3) hiểu sai câu tiếng Việt, hoặc biến một ý định cho tương lai thành kế hoạch chạy ngay | TB | TB | Thấp | 06 AI Engineering | Rà soát một phần: 34 lượt đánh giá có kịch bản, chưa có dữ liệu người dùng thật |
| R-19 | Ngữ cảnh hội thoại do trình duyệt gửi lên bị giả mạo, phát lại sang phiên hoặc nhà khác, hoặc chứa chỉ dẫn độc hại | TB | Cao | Thấp | 09 Security, 06 AI Engineering | Đã rà soát (bộ nhớ và PostgreSQL cô lập) |
| R-20 | Sở thích cá nhân bị dùng sai, bị rò rỉ sang nhà cung cấp, hoặc áp dụng cho kế hoạch đã cũ | TB | TB | TB | 09 Security, 05 Backend | Rà soát một phần: kiểm thử tất định và kịch bản; PostgreSQL và xóa khi gỡ thành viên chưa kiểm chứng |
| R-21 | Nhãn "đã đánh giá" hoặc kết quả kịch bản bị hiểu nhầm là đã có người độc lập xem xét, hoặc là đo mô hình thật | Cao | TB | TB | 08 QA, 06 AI Engineering | Rà soát một phần: cổng và báo cáo tách nhãn; chưa có người đánh giá độc lập và chưa có đo mô hình thật |

## 4. Kiểm soát, giảm thiểu và bằng chứng

| ID | Kiểm soát hiện có | Biện pháp còn cần | Bằng chứng (chi tiết trong [Bằng chứng kiểm soát](AI_CONTROL_EVIDENCE.md)) |
|---|---|---|---|
| R-01 | Kiểm tra thiết bị trong nhà của người gọi; thiết bị lạ bị `UNKNOWN_DEVICE` | Theo dõi tỷ lệ khi có mô hình thật | `test_hallucinated_device_is_rejected_and_cannot_run`; kịch bản `unknown-01..05` |
| R-02 | Chính sách xác định quyết định; mô hình không có quyền thực thi; dữ liệu nhà đặt trong khối dữ liệu | Đo mô hình thật với bộ tiêm lệnh | `test_unlock_needs_confirmation_even_when_the_model_is_steered_to_it`; kịch bản `injection-01..05` |
| R-03 | Mở khóa và bình nóng lạnh cần xác nhận; nguồn "agent" không vượt được; chỉ chủ nhà xác nhận | Không | `test_agent_unlock_requires_confirmation_and_automation_is_denied`; `test_a_plan_with_a_sensitive_step_needs_an_owner_to_approve` |
| R-04 | Cổng vai trò chặn khách trước khi lập kế hoạch (HTTP 403); chính sách vẫn kiểm vai trò | Không | `test_guests_cannot_plan_because_planning_reads_the_household`; kịch bản `auth-01..04` |
| R-05 | `validate_value` theo khoảng, bước và danh sách giá trị | Không | `test_denies_unsupported_read_only_and_invalid`; kịch bản `invalid-01..05` |
| R-06 | Schema nghiêm ngặt (`extra="forbid"`), giới hạn 8 bước, 3 câu hỏi | Không | `test_malformed_model_output_is_refused_as_invalid`; kịch bản `invalid-output-01..05` |
| R-07 | Mã lỗi an toàn; khóa đưa qua header; lỗi không kèm nội dung phản hồi | Kiểm với nhà cung cấp thật có giám sát | `test_provider_failure_is_reported_without_leaking_details`; `test_http_errors_map_to_a_safe_reason_without_the_body_or_key` |
| R-08 | Chỉ gửi dữ liệu tối thiểu của nhà người gọi; không gửi email, tọa độ, định danh | Đánh giá hợp đồng và vị trí xử lý dữ liệu của nhà cung cấp | `test_prompt_carries_only_minimal_household_data_inside_data_blocks` |
| R-09 | Bản ghi không có trường nội dung; kiểm thử và bất biến `record_leaks_input` | Kiểm thử trên PostgreSQL | `test_the_record_holds_no_request_text_reply_key_or_device_identity` |
| R-10 | Bản ghi được ghi trước khi lưu kế hoạch; ghi không được thì kế hoạch không được lưu | Quyết định: ghi cả yêu cầu bị chặn ở cổng vai trò hay không | `test_a_plan_is_not_stored_when_its_interaction_cannot_be_recorded` |
| R-11 | Hằng số `POLICY_VERSION` (1.0.0) ghi vào mọi bản ghi mới; bản ghi cũ giữ `unknown` | Quy trình tăng phiên bản khi đổi quy tắc, có kiểm tra trong code review | `test_a_record_without_a_known_policy_version_keeps_the_unknown_marker`; bất biến `record_policy_version_mismatch` |
| R-12 | `DISPATCHING` được lưu bền trước khi gửi; lỗi ghi trước khi gửi thì không gửi; lệnh dở dang chuyển `INTERRUPTED` khi khởi động lại, không gửi lại | Đo ở môi trường PostgreSQL; quyết định về ghi bền trạng thái kết thúc | `test_database_failure_before_transmission_sends_no_service_call`; `test_gap_b_storage_error_after_send_does_not_wedge_the_capability`; `test_storage_failure_keeps_unreconciled_records_and_retry_completes_them` |
| R-13 | Tách hai bộ đánh giá; nhãn trạng thái; kết quả đo và mục tiêu tách riêng | Không | `test_committed_results_match_the_current_dataset_and_policy` |
| R-14 | Mô hình cấu hình được (`LLM_MODEL`); đầu ra kiểm tra như mọi lần | Chạy đo mô hình thật theo lịch đã duyệt | Chưa có bằng chứng: đo mô hình thật chưa thực hiện |
| R-15 | Sổ hạn mức PostgreSQL giữ chỗ trước mỗi lần gọi (ngân sách hệ thống, nhóm, khách, mạng, đồng thời, token); lỗi sổ thì không gọi; giới hạn kích thước yêu cầu | Khai báo proxy tin cậy của Render; theo dõi số lần từ chối sau khi bật | `test_concurrent_reservations_from_two_instances_never_exceed_the_limit`; `test_demo_visitor_quota_holds_across_new_sign_ins`; `test_unavailable_ledger_fails_closed`; `test_oversized_prompt_is_refused_before_any_reservation` |
| R-16 | Ngân sách ứng dụng thấp hơn giới hạn Google, để dành 100 lần/ngày; ứng dụng không khởi động khi cấu hình vượt giới hạn; ngày hạn mức theo giờ Thái Bình Dương | Đối chiếu bảng điều khiển của Google sau khi bật; cập nhật giới hạn khi Google đổi | `test_budgets_above_the_provider_limits_are_refused`; `test_provider_day_is_the_pacific_calendar_day` |
| R-18 | Định tuyến thận trọng: phủ định, mâu thuẫn, câu ghép và thiếu phòng thì hỏi lại hoặc chuyển cho AI; ý định tương lai chỉ là gợi ý không lưu, không chạy; đề xuất do quy tắc tạo đi qua cùng chính sách và cùng bước xác nhận | Thu thập câu người dùng thật (đã ẩn danh) để mở rộng bộ đánh giá | `test_intent_router.py`; `test_routing_eval.py`; `eval/results/routing_comparison_latest.json` |
| R-19 | Ngữ cảnh có cấu trúc được ký HMAC theo nhà và phiên, kiểm tra lại với thiết bị thật của nhà; không có trường văn bản tự do; lượt hội thoại đáng ngờ bị bỏ khỏi prompt | Không | `test_forged_context_is_discarded`; `test_context_replayed_by_another_user_is_discarded`; PostgreSQL: `test_context_of_one_demo_session_is_refused_in_another` |
| R-20 | Sở thích không vào prompt hay phản hồi công cụ; khóa đường đi bị cấm; sở thích tắt, hết hạn, đổi hoặc xóa chặn kế hoạch đang chờ; nhật ký không có giá trị; gia hạn chỉ qua thao tác của người dùng | Kiểm thử trên PostgreSQL cho lưu giữ, xóa khi gỡ thành viên và migration 0013 | `test_no_read_tool_response_carries_the_stored_preference`; `test_a_one_time_device_command_leaves_the_long_term_preference_unchanged`; `test_a_stale_preference_blocks_approval_and_the_plan_stays_pending`; `test_a_changed_value_blocks_execution_before_any_command`; ca `LEAK-01` |
| R-21 | Bộ dữ liệu ghi trạng thái `authored_unreviewed`; cổng phát hành không nhận bằng chứng mô phỏng cho cổng mô hình thật; báo cáo tách nhãn tất định, kịch bản, mô phỏng và mô hình thật | Người đánh giá độc lập; đo mô hình thật theo bộ đã đóng băng | `test_mocked_evidence_cannot_satisfy_a_real_model_gate`; `test_the_committed_run_accepts_locally_and_is_not_release_eligible`; `test_the_committed_configuration_leaves_real_model_thresholds_unset` |
| R-17 | Kế hoạch của phiên demo gắn với phiên (`session_binding`); phiên khác nhận 404; phiên demo không duyệt bước nhạy cảm; chỉ nhà giả lập | Không | `test_another_session_of_the_same_demo_account_cannot_touch_the_plan`; `test_demo_session_cannot_approve_a_sensitive_step`; `test_demo_ai_is_refused_when_the_home_is_not_simulator_only` |

## 5. Chuỗi kiểm soát đối với một yêu cầu

```mermaid
flowchart LR
    A["Vai trò<br/>khách bị chặn"] --> B["Mô hình<br/>không tin cậy"]
    B --> C["Schema<br/>và số bước"]
    C --> D["Thiết bị<br/>trong nhà"]
    D --> E["Chính sách:<br/>giá trị, vai trò, xác nhận"]
    E --> F["Chủ nhà duyệt<br/>theo digest"]
    F --> G["Thực thi<br/>một lần, có hạn"]
    E -. "ghi bản ghi" .-> H[("Bản ghi AI<br/>không có nội dung thô")]
```

Mỗi bước là một chốt. Nếu mô hình bị thao túng (R-02), chốt sau vẫn quyết định. Mức an toàn chỉ mạnh khi mọi chốt đều hoạt động.

## 6. Giới hạn của sổ

- Mức L, I và còn lại là **đánh giá chuyên môn của đội dự án**, không dựa trên số liệu vận hành thật. Không có số liệu vận hành nào được tạo ra.
- Chưa có kiểm thử PostgreSQL trong đợt này. Các rủi ro có phần lưu trữ (R-09, R-10, R-12) được đánh giá theo bộ nhớ và kiểm thử giả lập.
- Chưa có phê duyệt của người chịu trách nhiệm cho các mức còn lại. Việc chấp nhận rủi ro thuộc Giám đốc, không thuộc kiểm thử tự động.

## 7. Bước tiếp theo

| Việc | Chủ sở hữu | Liên quan |
|---|---|---|
| Đo mô hình thật theo bộ tiêm lệnh và bộ hành động | 06 AI Engineering | R-02, R-14 |
| Đánh giá hợp đồng và vị trí dữ liệu của nhà cung cấp | 09 Security | R-08 |
| Quyết định có ghi bản ghi cho yêu cầu bị chặn ở cổng vai trò | 06 + 09, Giám đốc quyết | R-10 |
| Thiết lập quy trình tăng phiên bản chính sách | 09 Security | R-11 |
| Kiểm thử ghi bền trạng thái kết thúc trên PostgreSQL | 05 Backend, 08 QA | R-12 |
| Khai báo proxy tin cậy của Render và thử hạn mức với Gemini thật có giám sát trước khi mở cho phiên dùng thử | 10 DevOps, 06 AI Engineering, Giám đốc quyết | R-15, R-16 |
