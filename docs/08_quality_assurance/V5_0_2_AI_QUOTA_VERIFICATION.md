# Kiểm chứng V5.0.2: quyền truy cập và hạn mức AI

> **Tóm tắt.** Ngày 2026-12-09, nhánh `feat/ai-access-quota-governance` đạt mọi bộ kiểm thử tập trung: kiểm thử đơn vị Python, PostgreSQL 18 cô lập (cụm tạm, dữ liệu tổng hợp, đã xóa sau khi chạy), bộ đánh giá kiểm soát, kiểm thử web và kiểm thử hồi quy 3D trên trình duyệt. Không gọi API AI thật, không đổi cấu hình Render. Bổ sung cùng ngày: CSDL production chỉ được đọc trong phiên chỉ đọc để chụp bản sao lưu; migration chỉ chạy trên bản khôi phục cô lập. Đây là bằng chứng kỹ thuật, không phải nghiệm thu của con người. Thiết kế ở [Quyền truy cập và hạn mức AI](../06_ai_engineering/AI_ACCESS_AND_QUOTA.md).

## 1. Kết quả

| Nhóm | Lệnh hoặc tệp | Kết quả |
|---|---|---|
| Đơn vị Python (hạn mức, quản trị AI, lập kế hoạch, thực thi, migration, demo, bằng chứng) | 12 tệp trong `tests/unit` | 227 passed |
| PostgreSQL 18 cô lập | `test_ai_quota_pg.py` (16), `test_plans_pg.py`, `test_demo_login_api.py`, `test_persistence.py`, `test_governance_release_pg.py`, `test_v5_integrated_flow_pg.py`, `test_ai_interactions_pg.py`, `test_auth_service.py` | 94 passed |
| Bộ đánh giá kiểm soát | `python eval/scripts/run_eval.py`; `tests/eval` | 61/61; 74 passed |
| Tài liệu và bằng chứng | `test_docs.py`, `test_governance_evidence.py` | Đạt (không chạy kiểm tra Mermaid toàn kho) |
| Web | `vitest` (home, governance, components, twin); `tsc`; `npm run build` | 129 passed; đạt; đạt |
| Kiểu mã | `ruff check .`, `ruff format --check .` | Đạt |
| Sao lưu và migration trên bản sao dữ liệu thật | Bản sao lưu revision 6 chụp từ CSDL demo trong phiên chỉ đọc, khôi phục vào PostgreSQL 18 cô lập; chu trình 6→7→6→7 bằng mã `main` `c1f2d37` | **Đạt**: 19/19 bảng khớp nguồn; xem [lần 3](../10_devops/DATABASE_BACKUP_RECOVERY.md#lần-3-cổng-phát-hành-v502) |
| Hồi quy 3D khi đổi phiên | `web/qa/session-switch-3d.mjs` trên backend cục bộ (CSDL cô lập, `LLM_PROVIDER=none`) | **PASS** |

Script 3D chạy bằng `playwright-core` đã có sẵn trong bộ nhớ đệm npx của plugin Playwright trên máy, liên kết tạm rồi gỡ sau khi chạy; không tải gói mới.

## 2. Ca kiểm thử theo yêu cầu

| Yêu cầu | Kiểm thử tiêu biểu |
|---|---|
| Biên chính xác | `test_private_pool_admits_exactly_its_daily_budget`, `test_rolling_minute_admits_again_exactly_sixty_seconds_later`, `test_exact_daily_boundary_and_reset_on_postgres`, `test_day_budget_resets_at_pacific_midnight` |
| Giữ chỗ đồng thời | `test_concurrent_reservations_never_exceed_the_limit`; PostgreSQL: `test_concurrent_reservations_from_two_instances_never_exceed_the_limit` (12 yêu cầu, giới hạn 4: nhận đúng 4) |
| Ngân sách hệ thống, riêng, demo | `test_global_day_caps_both_pools_together`, `test_demo_pool_is_separate_from_the_private_pool`, `test_demo_visitor_minute_and_day_limits` |
| Còn sau khởi động lại | `test_counters_survive_a_restart` |
| Đổi phiên, chống lạm dụng | `test_new_session_on_the_same_network_does_not_get_a_new_allowance`, `test_demo_visitor_quota_holds_across_new_sign_ins`, `test_one_call_in_flight_per_visitor_and_per_network` |
| Duyệt chéo phiên | `test_another_session_of_the_same_demo_account_cannot_touch_the_plan` |
| Cô lập hộ gia đình | `test_private_owner_uses_ai_in_a_home_demo_accounts_never_see`, `test_demo_plans_stay_inside_the_demo_home`, `test_summary_excludes_records_of_other_households` |
| Chủ nhà, thành viên, khách | `test_demo_member_can_plan_and_run_its_own_plan`, `test_demo_guest_is_blocked_from_ai_planning`, `test_guest_cannot_plan_or_read_the_assistant_quota`, `test_quota_summary_is_owner_only_and_shows_the_system_to_private_owners` |
| Chỉ bộ giả lập | `test_demo_owner_plans_approves_and_runs_on_the_simulator`, `test_demo_ai_is_refused_when_the_home_is_not_simulator_only`, `test_other_demo_writes_stay_refused` |
| Từ chối hành động nhạy cảm | `test_demo_session_cannot_approve_a_sensitive_step` |
| Lỗi nhà cung cấp, hết hạn mức | `test_failed_provider_call_still_counts`, `test_a_retry_is_never_an_unbudgeted_call`, `test_exhausted_quota_answers_429_with_retry_and_never_calls`, `test_unavailable_quota_answers_503_and_never_calls`, `test_unavailable_ledger_fails_closed` |
| Token thiếu hoặc một phần | `test_partial_token_report_keeps_the_estimate`, `test_successful_call_records_reported_tokens_separately_from_the_estimate`, `test_token_coverage_counts_only_answered_provider_attempts` |
| Chỉ số quản trị | `test_provider_latency_excludes_disabled_and_unknown_records`, `test_api_returns_the_backend_outcome_for_each_record`, `test_mixed_outcomes_use_only_evidenced_attempts_as_denominator` |
| Dữ liệu rỗng, AI tắt | `test_empty_range_reports_no_values_instead_of_zeros`, `test_provider_latency_is_null_when_ai_was_only_disabled`, `test_disabled_ai_reserves_nothing` |
| Không lưu khóa thô | `test_subjects_are_keyed_digests_not_raw_identifiers`, `test_quota_endpoints_hide_raw_keys`, `test_released_attempts_do_not_count_and_stores_reject_raw_keys` |
| Migration 7 → 6 → 7 | `test_migration_0007_downgrades_and_upgrades_cleanly` |
| Tài khoản riêng không dùng đuôi demo | `test_cli_create_owner_refuses_the_public_demo_email_domain` |

Tên trên là tên hàm kiểm thử trong mã.

## 3. Ảnh chụp (dữ liệu tổng hợp, AI tắt)

| Ảnh | Nội dung |
|---|---|
| ![Trợ lý AI trên máy tính, AI tắt](assets/ai-quota/01_desktop_assistant_ai_off.png) | Trợ lý AI trên máy tính khi AI tắt: dòng hạn mức ghi "AI đang tắt" |
| ![Mục hạn mức, góc nhìn chủ nhà demo](assets/ai-quota/02_governance_quota_demo_view.png) | Mục "Hạn mức AI hôm nay" của chủ nhà demo: chỉ có nhóm dùng thử |
| ![Trợ lý AI trên điện thoại](assets/ai-quota/03_mobile_assistant_ai_off.png) | Trợ lý AI trên màn hình điện thoại |
| ![Trạng thái hết hạn mức, phản hồi giả lập](assets/ai-quota/04_desktop_quota_exceeded_mocked.png) | **Phản hồi API được giả lập trong trình duyệt** để hiện trạng thái 429: thông báo tiếng Việt, thời gian chờ, nút gửi bị khóa. Không phải phản hồi từ máy chủ thật |

## 4. Giới hạn của bằng chứng

- Không có lần gọi Gemini thật; số token thật và độ trễ thật chưa đo.
- Chưa kiểm sau proxy Render; giới hạn mạng phụ thuộc `SMARTHOME_TRUSTED_PROXY_IPS`.
- Ảnh 04 dùng phản hồi giả lập.
- Kiểm tra Mermaid toàn kho để CI chạy.
