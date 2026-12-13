# Kiểm kê kiến trúc Phase 6D: cá nhân hóa

**Ngày:** 2026-12-13. **Commit gốc đã kiểm tra:** `5a44d7c` trên `feat/v6-1-living-digital-twin`.
**Trạng thái:** tài liệu kiểm kê, không thay đổi mã nguồn. Đề xuất nằm ở `PHASE_6D_PROPOSAL.md`.

## Tóm tắt điều hành

Cá nhân hóa nghĩa là hệ thống nhớ sở thích của từng người (ví dụ nhiệt độ điều hòa họ thích, độ sáng đèn họ thường chọn) và dùng chúng khi lập kế hoạch. Đây là dữ liệu cá nhân, nên mọi thay đổi phải đi qua kiểm soát đồng ý, quyền xem và xóa, và phân quyền hiện có.

Kết luận kiểm kê:

- **Chưa có kho sở thích dài hạn.** Mã nguồn không có bảng hay mô hình nào lưu sở thích của người dùng qua các phiên. Bộ nhớ hiện tại (Phase 6C) chỉ là ngữ cảnh đã ký, sống 30 phút, và được cố ý không lưu trữ.
- **Có sẵn nền tảng để xây kho đó:** định danh người dùng và vai trò theo hộ (`owner`, `member`, `guest`), mô hình actor và kiểm tra quyền, lịch sử lệnh có chủ thể, nhật ký kiểm toán, và cơ chế lưu giữ và dọn dữ liệu cho một số bảng.
- **Có một điểm móc sẵn cho ưu tiên:** `agent/recommend.py` đang dùng giá trị cứng `DEFAULT_COMFORT_C = 26.0` và `HOT_ROOM_C = 28.0`. Đây là nơi tự nhiên để sở thích cá nhân thay thế mặc định hệ thống.
- **Có các khoảng trống về quản trị dữ liệu quan trọng hơn kỹ thuật:** chưa có chính sách lưu giữ cho `plans` và `auth_events`; quyền của chủ dữ liệu (xem, sửa, xóa) chưa được triển khai; chưa có thỏa thuận xử lý dữ liệu với nhà cung cấp AI (rủi ro R-08). Ba mục này quyết định phạm vi an toàn của Phase 6D.

## 1. Nguyên tắc kiểm kê

Kiểm kê này chỉ mô tả những gì đã có trong mã và tài liệu tại commit `5a44d7c`. Không khẳng định điều gì chưa được kiểm chứng. Các số tham chiếu (ví dụ 90 ngày, 180 ngày) lấy từ `src/smarthome/core/config.py` và `docs/09_security_and_governance/data-ai-governance/DATA_AI_GOVERNANCE_REPORT.md`.

## 2. Thành phần hiện có và vai trò với Phase 6D

| Thành phần | Vị trí | Hiện có | Vai trò với 6D | Khoảng trống |
|---|---|---|---|---|
| Ngữ cảnh đã ký | `agent/context.py` (`ContextSigner`) | Token ký, thời hạn trượt 30 phút, revision dùng một lần | Chỉ dành cho ngữ cảnh phiên; **không** dùng để lưu sở thích | Không được mở rộng thành kho dài hạn; tách bạch vòng đời |
| Kho revision | `agent/context.py` (`ContextRevisionStore`) | Bộ nhớ, một tiến trình | Không liên quan trực tiếp | Không phải kho bền |
| Tương tác AI | `agent/interactions.py` (`InteractionStore`, `AiInteraction`) | Khóa theo `home_id` và `actor_user_id`; lưu giữ 180 ngày (`ai_interaction_retention_days`); có `purge` | Nguồn chứng cứ (provenance) cho sở thích suy luận: "lấy từ yêu cầu nào" | Chưa có liên kết tới một sở thích; chưa có xóa theo người dùng |
| Lịch sử lệnh | `control/history.py`, `control/commands.py` | Lệnh có `actor_id`, `device_id`, thời điểm; lưu giữ 90 ngày (`command_retention_days`), chỉ lệnh đã kết thúc | Nguồn dữ liệu hành vi cho học tập tùy chọn (phần tương lai) | Chưa có đồng ý; chứa dữ liệu hành vi cá nhân |
| Nhật ký kiểm toán | `control/audit.py`, `auth/store.py` (`auth_events`) | Sự kiện có lưu giữ 365 ngày; `auth_events` **không có chính sách** | Ghi nhận việc tạo, sửa, xóa sở thích | Cần chính sách lưu giữ cho `auth_events` trước khi thêm dữ liệu cá nhân |
| Định danh và phiên | `api/identity.py`, `auth/service.py`, `auth/store.py` | Đăng nhập, phiên (`session_idle_days` 7, `session_max_days` 30) | Xác định chủ thể sở hữu sở thích | Chưa có luồng tự xóa tài khoản |
| Vai trò theo hộ | `auth/store.py` (`HomeRole`), `domain/capabilities.py` (`Role`, `ROLE_RANK`) | `guest` 0, `member` 1, `owner` 2, theo từng hộ | Phạm vi sở thích: cá nhân, hoặc mặc định hộ do `owner` đặt | Chưa có khái niệm sở thích hộ |
| Actor và kiểm tra quyền | `control/policy.py` (`Actor`), `control/membership.py` | Mọi lệnh đi qua actor và policy | Sở thích không được cấp thêm quyền; áp dụng chỉ cho thiết bị actor được điều khiển | Không có |
| Gợi ý theo mục tiêu | `agent/recommend.py` | Quy tắc cố định, không gọi mô hình; `DEFAULT_COMFORT_C = 26.0`, `HOT_ROOM_C = 28.0` | Điểm móc để thay mặc định bằng sở thích đã xác nhận | Giá trị cứng; không có nguồn gốc giá trị |
| Lập kế hoạch và kiểm tra | `agent/plan.py` (`check_proposal`), `agent/planner.py` | Mọi đề xuất qua `check_proposal` trước khi thành kế hoạch | Sở thích phải được áp dụng **trước** `check_proposal`, không sau | Chưa có nguồn gốc giá trị trong kế hoạch |
| Vòng đời kế hoạch | `control/plans.py` | Trạng thái chờ, duyệt, chạy, bị chặn, bị thay thế; xác nhận gắn với digest | Kế hoạch lưu giá trị sở thích đã dùng, để có thể giải thích | Kế hoạch không có chính sách lưu giữ |
| Nhà cung cấp mô hình | `agent/llm.py`, `agent/quota.py` | Gọi nhà cung cấp có khóa; hạn mức theo ngày, phút, token | Nếu sở thích đi cùng khung yêu cầu, dữ liệu cá nhân sang nhà cung cấp | **R-08: chưa có thỏa thuận xử lý dữ liệu** |
| Lưu giữ và dọn dữ liệu | `persistence/__main__.py` (`_purge`) | Dọn lệnh, nhật ký, tương tác AI theo ngày | Mẫu có sẵn để thêm chính sách cho sở thích | Không có job cho `plans`, `auth_events`, phiên |
| Giám sát dữ liệu và AI | `docs/09_security_and_governance/data-ai-governance/DATA_AI_GOVERNANCE_REPORT.md` | Phân loại dữ liệu, rủi ro R-08 | Đầu vào cho ràng buộc đồng ý và xóa | Quyền của chủ dữ liệu **chưa triển khai** |

## 3. Kết quả kiểm tra cụ thể

- **Không có kho sở thích dài hạn.** Tìm kiếm mã cho các thuật ngữ về lưu sở thích, đồng ý và xóa dữ liệu người dùng không cho ra bảng hay API nào tương ứng. Các kết quả khớp chỉ nằm trong bộ phân tích ý định và chính sách, không phải kho dữ liệu.
- **Mặc định nhiệt độ được mã hóa cứng.** Giá trị 26 °C xuất hiện ở `recommend.py` dòng 250 (dùng khi người dùng không nêu nhiệt độ) và dòng 364 (so sánh điểm đặt). Đây là hai chỗ phải đọc sở thích, và phải giữ giá trị mặc định khi không có sở thích.
- **Ngữ cảnh không phải là bộ nhớ dài hạn.** Token ngữ cảnh mang `issued_at` và bị từ chối khi hết hạn. Nếu dùng nó để lưu sở thích, người dùng sẽ mất sở thích sau 30 phút không tương tác. Điều đó không đúng với mục đích sở thích.
- **Lịch sử lệnh có chủ thể.** Từ đó có thể biết ai bật đèn lúc mấy giờ. Đây là dữ liệu hành vi cá nhân, và hiện không có đồng ý nào kiểm soát việc dùng nó.
- **Chính sách lưu giữ chưa đầy đủ.** `plans`, `scenes`, `scene_runs`, `auth_events` và phiên không có chính sách hay job (theo báo cáo quản trị dữ liệu). Thêm sở thích cá nhân mà không sửa điều này sẽ tạo thêm dữ liệu không có kỳ hạn.

## 4. Khoảng trống so với yêu cầu Phase 6D

| Yêu cầu | Trạng thái hiện tại |
|---|---|
| Sở thích dài hạn có nguồn gốc | Chưa có |
| Thu thập sở thích rõ ràng | Chưa có (chỉ có ý định trong một lượt) |
| Học hành vi có đồng ý (opt-in) | Chưa có; có dữ liệu nguồn (lịch sử lệnh) |
| Lập kế hoạch cá nhân hóa | Chưa có; có điểm móc (`recommend.py`) |
| Độ tin cậy và nguồn gốc | Chưa có |
| Xung đột và thứ tự ưu tiên | Chưa có |
| Đồng ý, lưu giữ, xóa | Chưa có; chính sách lưu giữ một phần |
| Quản lý bộ nhớ hiển thị cho người dùng | Chưa có |
| Gợi ý có giải thích | Gợi ý theo mục tiêu có tồn tại (không có giải thích nguồn gốc giá trị) |
| Đánh giá cá nhân hóa | Chưa có bộ dữ liệu |

## 5. Các giới hạn đã biết của kiểm kê

- Kiểm kê dựa trên mã tại `5a44d7c` và các tài liệu đã đọc; chưa chạy thử quy trình xóa tài khoản vì chưa có.
- Chưa kiểm tra các bảng PostgreSQL thực tế; các mô tả lưu giữ lấy từ cấu hình và báo cáo. Kiểm chứng PostgreSQL vẫn là yêu cầu phát hành mở.
- Chưa có mô hình thật; mọi đánh giá về hiểu ngữ cảnh là từ kịch bản.

## 6. Kết luận

Phase 6D có thể xây trên định danh, vai trò, kiểm tra quyền, lịch sử lệnh và chính sách lưu giữ hiện có. Hai việc phải làm trước khi có dữ liệu cá nhân dài hạn: (1) chính sách lưu giữ và quyền xóa cho dữ liệu mới, và (2) quyết định về việc dữ liệu sở thích có được gửi tới nhà cung cấp AI hay không. Đề xuất tiếp theo nằm ở `PHASE_6D_PROPOSAL.md`.
