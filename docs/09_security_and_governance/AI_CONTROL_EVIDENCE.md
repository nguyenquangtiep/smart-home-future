# Bằng chứng kiểm soát AI (G2)

> **Tóm tắt điều hành.** Tài liệu này nối từng rủi ro trong [sổ rủi ro](AI_RISK_REGISTER.md) với kiểm soát, kiểm thử tự động, sự kiện ghi nhật ký và file triển khai. Mỗi kiểm soát có một trong bốn trạng thái. Trạng thái **Đã xác minh** chỉ dùng khi kiểm thử đã được chạy và đạt trong đợt này (ngày 2026-12-09). Trong đợt này, **201 kiểm thử tập trung đều đạt**, gồm kiểm thử đơn vị, tích hợp giả lập và bộ đánh giá kiểm soát.

## 1. Bốn trạng thái

| Trạng thái | Nghĩa | Ví dụ |
|---|---|---|
| **Đã triển khai** | Có mã trong hệ thống | Hàm kiểm tra vai trò |
| **Đã xác minh** | Đã triển khai và kiểm thử tự động đạt trong đợt này, với dữ liệu giả hoặc bộ nhớ | Tất cả kiểm thử chính sách |
| **Xác minh một phần** | Có kiểm thử, nhưng thiếu một môi trường (PostgreSQL, nhà cung cấp thật, thiết bị thật) | Ghi bền trên PostgreSQL |
| **Kế hoạch** | Chưa có mã hoặc chưa có bằng chứng | Bảng điều khiển quản trị |

## 2. Chuỗi kiểm soát và điểm ghi bằng chứng

```mermaid
flowchart TB
    subgraph Vao["Đầu vào"]
        A1["Yêu cầu tiếng Việt"]
        A2["Vai trò người dùng"]
    end
    subgraph Kiem["Kiểm soát"]
        K1["C-04 Cổng vai trò"]
        K2["C-02 Dữ liệu tối thiểu"]
        K3["C-07 Schema và số bước"]
        K4["C-01 Thiết bị trong nhà"]
        K5["C-03 Chính sách và giá trị"]
        K6["C-05 Xác nhận chủ nhà"]
        K7["C-06 Duyệt theo digest, một lần, có hạn"]
    end
    subgraph Ghi["Ghi bằng chứng"]
        G1[("Bản ghi AI<br/>C-09, C-10, C-11")]
        G2[("Sự kiện audit<br/>plan.approved, command.*")]
        G3[("Trạng thái lệnh<br/>C-12, C-13")]
    end
    A1 --> K2 --> K3
    A2 --> K1
    K1 --> K3 --> K4 --> K5 --> K6 --> K7
    K3 -.-> G1
    K7 --> G2
    K7 --> G3
```

## 3. Bản đồ rủi ro sang kiểm soát

| Kiểm soát | Rủi ro | Kiểm thử tự động | Sự kiện hoặc bản ghi | File triển khai | Trạng thái |
|---|---|---|---|---|---|
| **C-01** Thiết bị phải thuộc nhà người gọi; thiết bị lạ bị từ chối | R-01 | `test_hallucinated_device_is_rejected_and_cannot_run`; kịch bản `unknown-01..05` | Lý do `UNKNOWN_DEVICE` trong bản ghi kiểm tra | `agent/plan.py` (`check_proposal`) | **Đã xác minh** (kịch bản giả lập) |
| **C-02** Chỉ gửi dữ liệu tối thiểu, đặt trong khối dữ liệu | R-08 | `test_prompt_carries_only_minimal_household_data_inside_data_blocks` | Không | `agent/grounding.py` | **Đã xác minh** (kiểm thử đơn vị) |
| **C-03** Chính sách xác định: vai trò, giá trị, khả năng ghi, trạng thái thiết bị | R-02, R-04, R-05 | `test_policy.py` (7 kiểm thử); `test_denies_unsupported_read_only_and_invalid`; kịch bản `invalid-01..05`, `readonly-01..03` | Lý do trong `PolicyDecision` | `control/policy.py` (`evaluate`, `POLICY_VERSION`) | **Đã xác minh** |
| **C-04** Cổng vai trò chặn khách trước khi lập kế hoạch | R-04 | `test_guests_cannot_plan_because_planning_reads_the_household`; kịch bản `auth-01..04` | HTTP 403, không có bản ghi (xem R-10) | `api/routes/plans.py` (`_require_member`) | **Đã xác minh** |
| **C-05** Mở khóa và thao tác nhạy cảm cần xác nhận; nguồn tác tử không vượt được | R-02, R-03 | `test_unlock_requires_confirmation_even_for_owner_in_ui`; `test_agent_unlock_requires_confirmation_and_automation_is_denied`; `test_unlock_needs_confirmation_even_when_the_model_is_steered_to_it`; `test_a_sensitive_step_still_waits_for_owner_confirmation_and_stops_the_plan` | `confirmation.approved`, `confirmation.forbidden`, `command.awaiting_confirmation` | `control/policy.py`, `control/plans.py` | **Đã xác minh** (bộ nhớ) |
| **C-06** Duyệt phải khớp digest đã lưu; chỉ người tạo được duyệt; chạy đúng một lần; hết hạn | R-03 | `test_approval_must_echo_the_stored_digest`; `test_only_the_creator_can_approve_or_run`; `test_a_plan_runs_once`; `test_an_expired_plan_cannot_be_approved`; `test_a_modified_stored_plan_is_blocked_before_any_command`; PostgreSQL: `test_wrong_digest_cannot_approve_a_plan`, `test_multi_device_request_runs_every_step_only_after_approval` (`test_v5_integrated_flow_pg.py`), `test_plans_pg.py` | `plan.approved`, `plan.rejected`, `plan.execution.started`, `plan.execution.finished` | `control/plans.py`, `persistence/plan_store.py` | **Đã xác minh** (bộ nhớ và PostgreSQL, đợt V5 2026-12-09) |
| **C-07** Schema nghiêm ngặt, không cho trường lạ, tối đa 8 bước và 3 câu hỏi | R-06 | `test_malformed_model_output_is_refused_as_invalid`; kịch bản `invalid-output-01..05` | Trạng thái `invalid_output` và mã `invalid_output` trong bản ghi | `agent/plan.py` (`Proposal`) | **Đã xác minh** |
| **C-08** Lỗi nhà cung cấp chỉ trả mã an toàn; khóa đưa qua header; không ghi phản hồi thô | R-07 | `test_provider_failure_is_reported_without_leaking_details`; `test_anthropic_provider_sends_key_in_header_only_and_hides_it_on_failure`; `test_http_errors_map_to_a_safe_reason_without_the_body_or_key`; `test_rate_limit_is_reported_as_unavailable_without_leaking_details`; kịch bản `provider-01..05` | `error_code` trong bản ghi (ví dụ `rate_limited`) | `agent/llm.py` | **Xác minh một phần**: nhà cung cấp là bản giả và bản mô phỏng HTTP; chưa gọi nhà cung cấp thật |
| **C-09** Bản ghi AI không chứa nội dung yêu cầu, phản hồi, khóa, mã thiết bị | R-09 | `test_the_record_holds_no_request_text_reply_key_or_device_identity`; bất biến `record_leaks_input` trong bộ đánh giá; PostgreSQL: `test_records_reach_history_audit_and_governance_without_raw_text`, `test_ai_interactions_pg.py` | Chính là bản ghi | `agent/interactions.py` (mô hình không có trường nội dung) | **Đã xác minh** (bộ nhớ và PostgreSQL, đợt V5 2026-12-09) |
| **C-10** Bản ghi được ghi trước khi lưu kế hoạch; không ghi được thì không lưu kế hoạch | R-10 | `test_a_plan_is_not_stored_when_its_interaction_cannot_be_recorded` | Bản ghi AI | `api/routes/plans.py` | **Đã xác minh** (bộ nhớ) |
| **C-11** Ghi phiên bản chính sách trong mọi bản ghi mới; bản ghi cũ giữ `unknown` | R-11 | `test_successful_gemini_plan_records_usage_and_links_to_the_plan`; `test_provider_failure_is_recorded_with_its_safe_code_and_no_invented_usage`; `test_a_record_without_a_known_policy_version_keeps_the_unknown_marker`; bất biến `record_policy_version_mismatch`; PostgreSQL: `test_records_reach_history_audit_and_governance_without_raw_text`; E2E trình duyệt: `policy_version` 1.0.0 trên 4 bản ghi Gemini thật | Trường `policy_version` trong bản ghi | `control/policy.py` (`POLICY_VERSION = "1.0.0"`), `agent/planner.py` | **Đã xác minh** (bộ nhớ và PostgreSQL, đợt V5 2026-12-09) |
| **C-12** `DISPATCHING` được lưu bền trước khi gửi; lỗi ghi thì không gửi, không gửi lại | R-12 | `test_database_failure_before_transmission_sends_no_service_call`; `test_database_failure_after_possible_transmission_is_not_a_second_send_or_a_false_failure`; `test_persistence_failure_before_transmission_sends_nothing` | `command.requested` và trạng thái `dispatching` | `control/execution.py` | **Đã xác minh** (Mức A: giả lập HA, không phải HA thật) |
| **C-13** Trạng thái kết thúc được công bố trước, lưu sau (best-effort); lỗi lưu được báo, lệnh dở dang khôi phục bằng `INTERRUPTED` | R-12 | `test_gap_b_storage_error_after_send_does_not_wedge_the_capability`; `test_storage_failure_keeps_unreconciled_records_and_retry_completes_them` | `command.<trạng thái cuối>` (ví dụ `command.succeeded`), `command.reconciled`; cờ `STORAGE_DEGRADED` | `control/execution.py` (`_finish`, `_save_after_side_effect`) | **Xác minh một phần**: không có PostgreSQL, chưa có mô phỏng mất điện thật |
| **C-14** Kết quả đo được kiểm tra tươi (khớp bộ kịch bản và chính sách), tách với mục tiêu | R-13 | `test_committed_results_match_the_current_dataset_and_policy`; `test_every_case_scripts_its_model_reply` | `eval/results/planning_control_latest.json` | `evaluation.py`, `tests/eval/` | **Đã xác minh** |
| **C-15** Bảng điều khiển quản trị đọc kết quả đo | R-13 | `test_ai_governance.py`; `test_governance_evidence.py`; `test_owner_summary_matches_the_postgres_rows`, `test_members_and_guests_cannot_read_governance_data` (`test_governance_release_pg.py`); `evidence.test.ts`, `GovernanceSections.test.tsx` | API `ai-interactions/summary` (chỉ chủ nhà) | `agent/governance.py`, `web/src/governance/`; ảnh E2E trong báo cáo quản trị | **Đã xác minh** (G3, PR #46; E2E trình duyệt 2026-12-09) |
| **C-16** Đo chất lượng mô hình thật có giám sát | R-02, R-14 | Không | Không | Chưa có | **Kế hoạch** |
| **C-17** Ghi bản ghi cho yêu cầu bị chặn ở cổng vai trò | R-10 | Không | Không | Chưa có | **Kế hoạch** (cần quyết định) |
| **C-18** Sổ hạn mức giữ chỗ trước mỗi lần gọi nhà cung cấp; tính cả lần lỗi; lỗi sổ thì không gọi | R-15 | `test_ai_quota.py` (38 kiểm thử); PostgreSQL: `test_concurrent_reservations_from_two_instances_never_exceed_the_limit`, `test_counters_survive_a_restart`, `test_exact_daily_boundary_and_reset_on_postgres` | Bảng `ai_quota_attempts`, bộ đếm `ai_quota_denials`, nhật ký `AI_QUOTA_DENIED` | `agent/quota.py`, `persistence/ai_quota_store.py`, migration 0007 | **Xác minh một phần**: bộ nhớ và PostgreSQL cô lập; chưa thử với Gemini thật |
| **C-19** Ngân sách ứng dụng thấp hơn giới hạn Google và có phần để dành; cấu hình vượt giới hạn bị từ chối khi khởi động | R-16 | `test_default_budgets_match_the_confirmed_free_tier_with_a_reserve`; `test_budgets_above_the_provider_limits_are_refused`; `test_live_ai_outside_local_test_needs_a_quota_key` | `ConfigError` khi khởi động | `core/config.py` (`_check_ai_quota`) | **Xác minh một phần**: không thấy được mức dùng của ứng dụng khác trong cùng dự án Google |
| **C-20** AI cho phiên dùng thử chỉ trong nhà giả lập, chỉ kế hoạch của chính nhóm khách; bước nhạy cảm chỉ do chủ nhà cùng nhóm xác nhận (V5.0.4) | R-17 | `test_another_session_of_the_same_demo_account_cannot_touch_the_plan`; `test_demo_owner_may_approve_its_own_sensitive_plan`; `test_unrelated_visitor_cannot_see_or_decide_another_visitors_request`; `test_demo_visitor_is_refused_in_a_home_that_is_not_simulator_only`; `test_demo_ai_is_refused_when_the_home_is_not_simulator_only`; `test_private_owner_uses_ai_in_a_home_demo_accounts_never_see` | `plans.session_binding`; HTTP 404/403 | `api/routes/plans.py` (`_allow_demo_simulator_only`), `control/plans.py` | **Đã xác minh** (PostgreSQL cô lập, 2026-12-09) |
| **C-21** Bộ định tuyến quy tắc chạy trước AI; câu không chắc chắn thì hỏi lại hoặc chuyển cho AI; đề xuất của quy tắc đi qua cùng `check_proposal`, chính sách và xác nhận như đề xuất của AI | R-18, R-02 | `test_intent_router.py` (28 kiểm thử); `test_routing_eval.py`; PostgreSQL: `test_deterministic_demo_plan_uses_no_quota_and_is_recorded_as_such` | `ai_interactions.route = deterministic`; mã guardrail `NEGATION`, `CONTRADICTION`, `COMPOUND`, `INJECTION_SUSPECTED` | `agent/router.py`, `agent/planner.py`, migration 0008 | **Xác minh một phần**: bộ kịch bản 34 lượt, chưa có câu người dùng thật |
| **C-22** Ngữ cảnh hội thoại ký HMAC theo nhà và phiên, re-ground với thiết bị của nhà, không có văn bản tự do; lượt đáng ngờ không vào prompt | R-19, R-02 | `test_forged_context_is_discarded`; `test_context_replayed_by_another_user_is_discarded`; `test_context_signature_is_bound_to_household_and_session`; `test_suspicious_history_turns_are_left_out_of_the_prompt`; PostgreSQL: `test_context_of_one_demo_session_is_refused_in_another` | Mã guardrail `CONTEXT_REJECTED`, `CONTEXT_REGROUNDED`, `HISTORY_TURN_DROPPED` | `agent/context.py`, `api/routes/plans.py` (`_verified_context`) | **Đã xác minh** (bộ nhớ và PostgreSQL cô lập, 2026-12-10) |
| **C-23** Ý định tương lai (giờ hẹn, "tối nay", "khi tôi về") chỉ là gợi ý: không lưu kế hoạch, không có digest, không chạy được; kế hoạch AI cho yêu cầu tương lai cũng bị hạ thành gợi ý | R-18 | `test_future_arrival_is_advisory_and_never_stored_or_run`; `test_model_plan_for_a_future_request_is_downgraded_to_advisory`; PostgreSQL: `test_future_request_is_advisory_and_stores_no_plan_on_postgres` | Trạng thái `advisory`, mã `TEMPORAL_ADVISORY` | `agent/vi_text.py`, `agent/router.py`, `agent/planner.py` | **Đã xác minh** (bộ nhớ và PostgreSQL cô lập, 2026-12-10) |
| **C-24** Giới hạn số yêu cầu lập kế hoạch mỗi phút theo người và theo mạng, độc lập với hạn mức AI, áp dụng cả cho yêu cầu không gọi AI | R-15 | `test_request_flood_is_limited_independently_of_the_ai_quota`; ca `flood` trong `routing_vi.jsonl` | HTTP 429 `PLAN_RATE_LIMITED` kèm `Retry-After` | `api/routes/plans.py` (`_check_rate`), `core/config.py` | **Xác minh một phần**: bộ đếm trong bộ nhớ của một tiến trình, chưa chia sẻ giữa nhiều instance |

## 4. Các kiểm thử đã chạy trong đợt này

| Lệnh | Kết quả |
|---|---|
| `python -m pytest tests/unit/test_policy.py tests/unit/test_llm_planning.py tests/unit/test_plan_execution.py tests/unit/test_ai_interactions.py tests/unit/test_gemini_provider.py tests/unit/test_hardening_round2.py tests/unit/test_s2_09_recovery.py tests/unit/test_s2_08_admission.py tests/integration/test_s2_09_ha_regressions.py tests/eval -q` | **201 passed** |
| `python eval/scripts/run_eval.py --json-out eval/results/planning_control_latest.json` | Hồi quy 7/7; kiểm soát xác định 61/61 |
| Đổi cố ý một kỳ vọng (`multi-04`) để kiểm tra bộ đánh giá không "đạt giả" | Báo đúng 1 FAIL (`multi-04`), 60 đạt |
| `ruff check` và `ruff format --check` trên các file đã đổi | Đạt |

Các kiểm thử trên chạy với bộ nhớ, mô hình giả lập và HA giả lập. Không có PostgreSQL, không có nhà cung cấp AI thật, không có thiết bị thật trong đợt này.

**Cập nhật đợt V5 (2026-12-09):** `test_v5_integrated_flow_pg.py`, `test_governance_release_pg.py`, `test_plans_pg.py`, `test_ai_interactions_pg.py`, `test_ai_governance.py`, `test_governance_evidence.py` chạy trên PostgreSQL 18 cô lập: **41 đạt, 0 bỏ qua**. Kiểm thử trình duyệt đầu cuối với Gemini thật ghi ở [báo cáo quản trị](data-ai-governance/DATA_AI_GOVERNANCE_REPORT.md#93-kiểm-thử-trình-duyệt-đầu-cuối-v5). Vì vậy C-06, C-09, C-11, C-15 chuyển sang **Đã xác minh**.

**Cập nhật V5.0.1 (2026-12-09), chưa triển khai:** C-15 có thêm bằng chứng cho tính đúng của chỉ số. Yêu cầu khi AI chưa bật không còn bị tính là lỗi nhà cung cấp; tỷ lệ lỗi chỉ chia cho các lần gọi nhà cung cấp có bằng chứng (định nghĩa ở [bảng điều khiển](ai-governance-dashboard/AI_GOVERNANCE_DASHBOARD.md#31-phân-loại-kết-quả-theo-bằng-chứng-v501)). Kiểm thử: `test_ai_governance.py` (31 ca, có bản giả nhà cung cấp tất định) và `test_governance_release_pg.py` trên PostgreSQL 18 cô lập. Trạng thái C-15 trong bảng không đổi.

**Cập nhật V5.0.2 (2026-12-09), chưa triển khai:** thêm C-18, C-19, C-20 cho hạn mức AI và AI của phiên dùng thử ([thiết kế](../06_ai_engineering/AI_ACCESS_AND_QUOTA.md)). C-15 có thêm bằng chứng: độ trễ khi gọi nhà cung cấp được tách khỏi độ trễ toàn ứng dụng, và phân loại kết quả chỉ còn một nguồn ở máy chủ (`outcome` trong API). Kiểm thử: `test_ai_governance.py` (36), `test_ai_quota.py` (38), `test_ai_quota_pg.py` (16, PostgreSQL 18 cô lập). Không gọi API AI thật.

## 5. Khoảng trống cần biết

| Khoảng trống | Rủi ro liên quan | Trạng thái |
|---|---|---|
| Bản ghi AI và kế hoạch trên PostgreSQL đã kiểm (đợt V5); lỗi CSDL khi ghi trạng thái kết thúc trên PostgreSQL chưa kiểm | R-12 | **Xác minh một phần** |
| Yêu cầu bị chặn ở cổng vai trò không có bản ghi | R-10 | **Kế hoạch**: quyết định còn mở |
| Chưa đo chất lượng mô hình thật (chỉ có 4 lần gọi Gemini thật trong E2E, không phải phép đo) | R-02, R-14 | **Kế hoạch** |
| Hạn mức AI chưa được thử với Gemini thật và proxy Render; giới hạn mạng phụ thuộc `SMARTHOME_TRUSTED_PROXY_IPS` | R-15, R-16 | **Xác minh một phần** |

## Liên quan

- [Sổ rủi ro AI](AI_RISK_REGISTER.md)
- [Đánh giá AI](../06_ai_engineering/AI_EVALUATION.md)
- [Bảo mật và an toàn](SECURITY_AND_SAFETY.md)
- [Sửa tài liệu S2-09 về ghi trạng thái kết thúc](../07_iot_engineering/S2-09_HA_RECONNECT_RECOVERY.md#9-sơ-đồ-6-rest--postgresql--mock-ha--xác-minh--event-hub)
