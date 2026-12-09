# Báo cáo sẵn sàng phát hành V5 (kiểm thử tích hợp)

**Ngày:** 2026-12-09 · **Nhánh:** `test/v5-release-readiness` (đợt 1), `test/v5-final-verification` (đợt 2, E2E trình duyệt) · **Cơ sở:** `origin/main` sau PR #46, rồi sau PR #47 (`c4a08bc`)

## Tóm tắt điều hành

Kiểm thử tích hợp V5 trên PostgreSQL thật, xác thực thật (đăng nhập qua API), lập kế hoạch bằng bộ lập kế hoạch có kịch bản (không gọi LLM thật), thiết bị mô phỏng và bảng điều khiển G3.

- **Đã kiểm chứng:** nâng cấp V4 → 0004/0005/0006, khôi phục dữ liệu, hoàn tác về V4 và nâng cấp lại; số liệu G3 khớp bản ghi PostgreSQL; phân quyền chủ nhà/thành viên/khách; cô lập hộ; luồng đơn thiết bị và đa thiết bị có phê duyệt; ghi nhận lịch sử, nhật ký và bản ghi AI không chứa nội dung thô.
- **Đợt 2 (E2E trình duyệt) đã kiểm chứng:** đăng nhập qua giao diện, Gemini thật (4 lần gọi), duyệt, thực thi, giá trị số trong mô phỏng, WebSocket và 3D không tải lại, lịch sử lệnh, bảng điều khiển quản trị, phân quyền ba vai trò, bố cục di động. Ảnh chụp thật trong báo cáo quản trị.
- **Chưa kiểm chứng:** chất lượng Gemini có hệ thống (4 lần gọi chỉ là kiểm tra khói); thiết bị vật lý; production.
- **Không có lỗi chặn phát hành** được phát hiện trong phạm vi đã kiểm. Đây **không** phải tuyên bố sẵn sàng cho môi trường production.

## Môi trường kiểm thử

| Hạng mục | Giá trị |
|---|---|
| PostgreSQL | 18, cụm cô lập do nhóm kiểm thử tạo, `127.0.0.1:55432` |
| Chủ sở hữu | `smarthome_admin` (tạo cho phiên kiểm thử) |
| Cơ sở dữ liệu | `smarthome_v5_release` (kiểm thử chung), `smarthome_v5_upgrade_check` (nâng cấp, dùng một lần) |
| Dữ liệu | Tổng hợp; không dùng cơ sở dữ liệu cá nhân hay production |
| Nhà cung cấp AI | Bộ lập kế hoạch có kịch bản (không gọi mạng) |

## Kết quả kiểm thử

| # | Kịch bản | Kết quả | Bằng chứng |
|---|---|---|---|
| 1 | Nâng cấp V4 (0003) → 0006 giữ nguyên tài khoản, nhà, lệnh, nhật ký | **Đạt** | Băm dữ liệu trước và sau bằng nhau |
| 2 | Hoàn tác 0006 → 0003, rồi nâng cấp lại | **Đạt** | Bảng mới bị gỡ rồi tạo lại; dữ liệu giữ nguyên |
| 3 | Số liệu tổng hợp G3 khớp bản ghi PostgreSQL (tổng, lỗi, P50/P95, kế hoạch) | **Đạt** | `test_governance_release_pg.py` |
| 4 | Lọc khoảng ngày theo ngày, phân trang trên toàn bộ khoảng | **Đạt** | Cùng file |
| 5 | Thành viên và khách bị 403 với API quản trị | **Đạt** | Cùng file |
| 6 | Cô lập hộ (chủ hộ B không đọc hộ A) | **Đạt** | Cùng file |
| 7 | Số liệu còn nguyên sau khi khởi động lại ứng dụng | **Đạt** | Cùng file |
| 8 | Luồng đơn thiết bị: lập kế hoạch → phê duyệt → thực thi → trạng thái mô phỏng | **Đạt** | `test_v5_integrated_flow_pg.py` |
| 9 | Luồng đa thiết bị, chỉ thực thi sau khi phê duyệt | **Đạt** | Cùng file |
| 10 | Sai digest không phê duyệt được | **Đạt** | Cùng file |
| 11 | Hành động nhạy cảm (khóa cửa) không chạy khi chưa xác nhận | **Đạt** (kiểm tra trạng thái, không kiểm tra giao diện) | Cùng file |
| 12 | Lịch sử lệnh, nhật ký, bản ghi AI liên kết kế hoạch và `policy_version` | **Đạt** | Cùng file |
| 13 | Bản ghi AI và tổng hợp không chứa nội dung yêu cầu hay phản hồi thô | **Đạt** | Cùng file |
| 14 | Thực thi lặp bị từ chối (`PLAN_ALREADY_EXECUTED`) | **Đạt** | `test_v5_integrated_flow_pg.py`, `test_plans_pg.py` |
| 15 | Toàn bộ bộ kiểm thử PostgreSQL | **1.735 đạt, 1 bỏ qua, 0 lỗi** | Xem ghi chú bên dưới |
| 16 | Tập trung: AI, kế hoạch, cảnh, lịch sử lệnh, xác thực, hộ, cảnh API, G3 | **100 đạt** | Lần chạy tập trung |
| 17 | `ruff check` và `ruff format --check` toàn repository | **Đạt** | |

**Ghi chú về bộ kiểm thử đầy đủ:** lần chạy đầu có 27 lỗi, đều do `PermissionError` trên thư mục tạm của pytest trên máy Windows này, xảy ra trước khi mã kiểm thử chạy. Chạy lại 110 kiểm thử của các tệp đó với thư mục tạm có thể ghi thì đều đạt (1 bỏ qua vì chỉ chạy trên POSIX).

## Xác thực và phân quyền

- Đăng nhập qua `POST /api/v1/auth/login` với mật khẩu tổng hợp, cookie và CSRF thật.
- Chủ nhà: đọc được tổng hợp và lịch sử. Thành viên và khách: 403 trên API quản trị.
- Người dùng hộ khác: không đọc được dữ liệu hộ A.
- Thành viên bị hạ quyền sau khi phê duyệt không chạy được kế hoạch (đã có kiểm thử từ trước, vẫn đạt).

## Bằng chứng migration

Kịch bản nằm ngoài repository (`scratchpad/verify_migrations.py`) vì chứa đường dẫn máy cục bộ. Kết quả trên cơ sở dữ liệu dùng một lần:

```
upgrade 3 -> [1,2,3]     version 3
upgrade -> [4,5,6]       version 6, bảng scenes/plans/ai_interactions có mặt
rollback -> [6,5,4]      version 3, bảng mới đã gỡ
upgrade -> [4,5,6]       version 6
```

Dữ liệu V4 tổng hợp: 3 tài khoản, 3 thành viên, 1 lệnh, 1 nhật ký, 1 nhà. Băm dữ liệu không đổi ở mọi bước.

## Chưa kiểm chứng (không khẳng định sẵn sàng)

| Hạng mục | Trạng thái | Lý do |
|---|---|---|
| Gemini thật | **Đã kiểm (đợt 2), mức kiểm tra khói** | 4 lần gọi đều tạo kế hoạch đúng; chưa đo chất lượng có hệ thống |
| Anthropic thật | **Chưa kiểm** | Không có khóa trong phiên |
| Ảnh chụp tích hợp thật | **Đã có (đợt 2)** | 13 ảnh, đăng nhập thật, dữ liệu tổng hợp |
| WebSocket cập nhật trong luồng tích hợp mới | **Đã kiểm (đợt 2)** | Tab thứ hai tự cập nhật, không tải lại |
| Đồng bộ 3D | **Đã kiểm thủ công (đợt 2)** | Đèn trần đổi trạng thái trong 3D; chưa có kiểm thử tự động |
| Thiết bị vật lý | **Chưa kiểm** | Mọi kiểm thử dùng thiết bị mô phỏng |
| Triển khai Render, production | **Không thực hiện** | Theo yêu cầu |

## Giới hạn đã biết

1. Bộ lập kế hoạch thật mới qua kiểm tra khói (4 yêu cầu); chất lượng mô hình chưa đo có hệ thống.
2. Khách bị chặn ở cổng vai trò không có bản ghi AI (quyết định R-10 còn mở).
3. Thời gian lưu trữ dữ liệu vẫn thủ công.
4. Số liệu tổng hợp chạy trong bộ nhớ ứng dụng; nhiều bản ghi cần chuyển sang SQL.
5. ~~Ảnh chụp G3 dùng phiên giả lập~~: đã thay bằng ảnh tích hợp thật (đợt 2).
6. Tài khoản miền `@demo.invalid` là phiên dùng thử chỉ đọc; không dùng được để kiểm luồng duyệt (đúng thiết kế).
7. Cảnh báo WebSocket đóng trước khi kết nối lúc tải trang (kết nối lại ngay); chưa điều tra.

## Lỗi chặn phát hành

Không có lỗi chặn nào được phát hiện trong phạm vi đã kiểm. Các mục "chưa kiểm chứng" ở trên cần được xử lý trước khi nói đến sẵn sàng đầy đủ.

## Đề xuất quy trình production (chưa thực hiện)

| Bước | Nội dung |
|---|---|
| Sao lưu | `pg_dump` đầy đủ trước khi nâng cấp; kiểm tra khôi phục trên bản sao |
| Nâng cấp | `python -m smarthome.persistence upgrade` (3 → 6) trong cửa sổ bảo trì |
| Kiểm tra sau nâng cấp | So sánh số dòng `users`, `memberships`, `commands`, `audit_events` với bản sao lưu |
| Triển khai | Đưa phiên bản ứng dụng mới lên sau khi migration thành công |
| Hoàn tác | Rollback ứng dụng về bản cũ; migration hạ về 3 chỉ với `--confirm-data-loss` và chỉ khi chấp nhận mất dữ liệu G1–G3 |

## Bước tiếp theo

1. ~~Xác nhận khóa Gemini và gói miễn phí~~; ~~ảnh tích hợp và WebSocket~~: xong ở đợt 2.
2. Đo chất lượng Gemini có giám sát theo bộ kịch bản (C-16).
3. Quyết định về R-10 và việc chấp nhận rủi ro (thuộc Giám đốc).

## Kiểm thử trình duyệt đầu cuối (bổ sung 2026-12-09)

| Hạng mục | Giá trị |
|---|---|
| Nhánh | `test/v5-final-verification` từ `origin/main` `c4a08bc` |
| PostgreSQL | 18, cụm cô lập mới cho phiên này, `127.0.0.1:55433`, migration 0001–0006, `seed-demo` |
| Tài khoản | Chủ nhà, thành viên, khách tổng hợp; email đổi sang miền kiểm thử vì miền `@demo.invalid` là phiên dùng thử chỉ đọc |
| Trình duyệt | Playwright (Chromium), 1440×900 và 390×844 |
| AI | Gemini thật `gemini-3.5-flash-lite`, gói miễn phí do người dùng xác nhận; 4 lần gọi |

| # | Bước | Kết quả |
|---|---|---|
| 1 | Đăng nhập qua form (3 vai trò) | **Đạt** |
| 2 | Đơn thiết bị: "Đặt điều hòa phòng ngủ ở 24 độ" | **Đạt**: 1 bước, 988 ms |
| 3 | Đa thiết bị: đèn trần, rèm 50%, điều hòa 25 độ | **Đạt**: 3 bước, 1.076 ms |
| 4 | Duyệt, rồi chạy | **Đạt**: không chạy trước khi bấm "Chạy" |
| 5 | Trạng thái mô phỏng | **Đạt**: `target_temperature` 24 và 25, `position` 50, `on_off=true` |
| 6 | WebSocket, tổng quan và 3D ở tab khác, không tải lại | **Đạt** |
| 7 | Lịch sử lệnh | **Đạt**: 4 lệnh "Đã xong" |
| 8 | Bảng điều khiển: bản ghi, `policy_version` 1.0.0, token, độ trễ | **Đạt**: khớp bảng `ai_interactions` |
| 9 | Audit | **Đạt**: chuỗi `plan.created` → `plan.approved` → `command.*` → `plan.execution.finished` |
| 10 | Thành viên: lập kế hoạch được, API quản trị 403 | **Đạt** |
| 11 | Khách: lập kế hoạch 403 `FORBIDDEN_ROLE`, lịch sử 403, API quản trị 403 | **Đạt** |
| 12 | Quản trị trên di động 390 px, không tràn ngang | **Đạt** |

Kiểm thử tập trung cho phần tài liệu và bằng chứng đã đổi: PostgreSQL 41 đạt, 0 bỏ qua; vitest quản trị 20 đạt.

Ảnh và phân tích: [báo cáo quản trị, mục 9.3](../09_security_and_governance/data-ai-governance/DATA_AI_GOVERNANCE_REPORT.md#93-kiểm-thử-trình-duyệt-đầu-cuối-v5). Không có khóa API, mật khẩu hay dữ liệu cá nhân trong ảnh, log hoặc file commit.

**Lỗi chặn phát hành (đợt 2):** không có. Vẫn **không** phải tuyên bố sẵn sàng production: chưa có thiết bị thật, chưa triển khai, chưa đo chất lượng mô hình, chưa có quyết định chấp nhận rủi ro.
