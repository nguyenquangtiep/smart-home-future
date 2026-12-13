# ADR 0016 — Bộ nhớ ngắn hạn của hội thoại (Phase 6C)

- **Trạng thái:** Triển khai một phần, **chưa chấp nhận cục bộ**. Phần thời hạn, cô lập, tách trạng thái và AI-CTX-01 đã có kiểm thử. Phần phân giải tham chiếu rộng (đại từ, sửa lỗi, hủy, tham chiếu mơ hồ, trạng thái thiết bị đổi, lượt đồng thời) chưa được triển khai và chưa được kiểm thử.
- **Ngày:** 2026-12-13
- **Phạm vi:** ngữ cảnh hội thoại nhiều lượt cho lập kế hoạch: thời hạn, ưu tiên ý định, tách trạng thái, liên kết kế hoạch chờ, cô lập và kiểm thử.
- **Căn cứ:** `docs/06_ai_engineering/PHASE_6C_CONTEXT_MEMORY_INVENTORY.md`, `docs/06_ai_engineering/PHASE_6C_PROPOSAL.md`, ADR 0013 (hội thoại có hợp đồng), ADR 0014 (vòng công cụ), ADR 0015 (ý định và kế hoạch động).

## 1. Tóm tắt điều hành

Hệ thống đã có ngữ cảnh có cấu trúc, được ký HMAC và ràng buộc với hộ gia đình và phiên. Điều còn thiếu là **thời hạn**: một ngữ cảnh cũ có thể được dùng lại vô hạn, và một lời đề nghị từ lâu vẫn có thể bị chấp nhận. ADR này quyết định bổ sung thời hạn trượt, giữ kiến trúc không trạng thái ở máy chủ, và làm rõ thứ tự ưu tiên giữa yêu cầu mới và ngữ cảnh cũ.

Quyết định chính:

1. **Không tạo kho bộ nhớ phía máy chủ.** Bộ nhớ ngắn hạn vẫn là ngữ cảnh đã ký do trình duyệt giữ. Thêm trường `issued_at` vào phần được ký, nên không thể sửa thời điểm mà không làm mất chữ ký.
2. **Thời hạn trượt 30 phút** tính từ lượt tương tác được chấp nhận gần nhất. Chỉ phản hồi lập kế hoạch do người dùng tạo mới làm mới thời hạn. Truy vấn lịch sử, tải lại kế hoạch chờ và việc tự động thăm dò không làm mới.
3. **Đồng hồ có thể tiêm vào** để kiểm thử hết hạn lặp lại được.
4. **Yêu cầu hiện tại luôn thắng.** Ngữ cảnh chỉ bổ sung giá trị còn thiếu; không ghi đè phạm vi, loại trừ hay ràng buộc mới.
5. **Ngữ cảnh không cấp quyền.** Mọi bước vẫn đi qua kiểm tra đề xuất, chính sách và xác nhận.

## 2. Bối cảnh và vấn đề

Theo kiểm kê (`PHASE_6C_CONTEXT_MEMORY_INVENTORY.md`), trước ADR này:

| Vấn đề | Bằng chứng |
|---|---|
| Ngữ cảnh không có thời hạn | `ConversationContext` không có trường thời gian; `ContextSigner.verify` chỉ kiểm tra chữ ký và ràng buộc |
| Tải lại kế hoạch chờ tạo token mới | `plans.py`, `outstanding` ký một ngữ cảnh chỉ có `plan_id` |
| Lịch sử gửi lên không có nhãn độ mới | `conversation.py`, `render()` chỉ có vai trò |
| Không có kiểm thử hết hạn, cô lập theo phiên ở mức lượt | Chưa có kiểm thử trong kiểm kê |

## 3. Kiến trúc

### 3.1 Hợp đồng ngữ cảnh

`ConversationContext` thêm trường `issued_at: int | None` (giây Unix, UTC). Trường này nằm trong phần được ký vì `_canonical` bao gồm toàn bộ mô hình.

- Ngữ cảnh do phản hồi lập kế hoạch tạo ra có `issued_at` là thời điểm của phản hồi đó.
- Ngữ cảnh không có `issued_at` (token cũ, trước ADR này) bị **từ chối**, không được coi là hợp lệ vô thời hạn. Đây là thay đổi tương thích có chủ đích: token cũ có thời hạn ngắn và chỉ làm mất ngữ cảnh, không làm mất kế hoạch đã lưu.

### 3.2 Thời hạn trượt

- Cấu hình: `ai_context_ttl_s`, mặc định 1800 giây, giới hạn 60 đến 86400 (thiết lập `SMARTHOME_AI_CONTEXT_TTL_S`).
- Khi xác minh: nếu `now - issued_at > ttl`, ngữ cảnh bị bỏ hoàn toàn (kể cả `offer`, `plan_id`, `refinements`) và phản hồi mang mã `CONTEXT_EXPIRED`.
- Khi `issued_at` nằm ở tương lai quá 60 giây (đồng hồ lệch hoặc giả mạo, dù chữ ký đã đúng), ngữ cảnh bị từ chối. Đây là kiểm tra phòng thủ.
- Đồng hồ: `ContextClock` là một callable trả về thời gian Unix, lấy từ `app.state.context_clock` (mặc định `time.time`). Kiểm thử đặt đồng hồ giả.

### 3.3 Điều gì làm mới thời hạn

| Sự kiện | Làm mới? | Lý do |
|---|---|---|
| Phản hồi lập kế hoạch do người dùng gửi, được chấp nhận và trả lời | Có | Đây là tương tác người dùng được chấp nhận |
| Phản hồi bị từ chối vì giới hạn tốc độ hoặc hạn ngạch | Không | Không có lượt được chấp nhận |
| Tải lại danh sách kế hoạch chờ (`outstanding`) | Không | Đây là khôi phục tham chiếu, không phải hội thoại. `issued_at` lấy từ thời điểm kế hoạch được tạo, nên không kéo dài bộ nhớ |
| Lịch sử, tự động thăm dò, sự kiện nền, công cụ | Không | Yêu cầu của Phase 6C |

### 3.4 Thứ tự ưu tiên

Thứ tự từ cao xuống thấp khi các nguồn mâu thuẫn:

1. Yêu cầu hiện tại đã được phân tích (ý định, phạm vi, loại trừ, ràng buộc).
2. Lời đề nghị đang chờ (`offer`), chỉ khi yêu cầu hiện tại là câu chấp nhận ngắn và không có ý định mới.
3. Tham chiếu kế hoạch (`plan_id`), chỉ cho hỏi thăm hoặc hủy có chủ đích.
4. Lịch sử và ngữ cảnh cũ, chỉ để bổ sung giá trị còn thiếu.

Quy tắc: lịch sử không được ghi đè phạm vi, loại trừ hoặc ràng buộc của yêu cầu mới. Một thiết bị được nhắc gần đây không tự động trở thành tham chiếu đã giải quyết; nếu tham chiếu còn mơ hồ, hệ thống hỏi lại.

### 3.5 Tách trạng thái

| Lớp | Nguồn sự thật | Có được dùng để hành động không? |
|---|---|---|
| Yêu cầu của người dùng | Lượt hiện tại | Chỉ là ý định, cần kiểm tra |
| Đề xuất của AI | Kế hoạch lưu trên máy chủ | Không; chưa phải hành động đã thực hiện |
| Xác nhận | Bản ghi xác nhận của chủ sở hữu | Chỉ cho đúng digest |
| Đã thực thi | Bản ghi lệnh | Chỉ khi có bản ghi thành công |
| Đã xác minh | Đọc lại trạng thái thiết bị | Đây là trạng thái thật |
| Trạng thái thiết bị | Backend, đọc tại thời điểm lập kế hoạch | Luôn đọc lại; ngữ cảnh không mang trạng thái |

Lời trả lời trước của trợ lý không phải bằng chứng trạng thái hiện tại.

### 3.6 Kế hoạch chờ và hết hạn

- Chấp nhận theo lời đề nghị chỉ chạy đúng các bước đã được duyệt trong `offer`, và `offer` chỉ tồn tại trong ngữ cảnh còn hạn.
- Thời hạn kế hoạch chờ (`expires_at` của kế hoạch) là độc lập và vẫn được kiểm tra khi duyệt và thực thi.
- Yêu cầu mới có ý định khác không xác nhận ngầm kế hoạch cũ (kiểm tra trong `planner.py` và kiểm thử sẵn có).

### 3.7 Cô lập và quyền riêng tư

- Ràng buộc: `home_id` và `session:<id>` hoặc `user:<id>` đã có trong `ContextSigner`. Ngữ cảnh của hộ hoặc phiên khác bị từ chối.
- Thời hạn nằm trong phần được ký, nên trình duyệt không thể kéo dài nó.
- Không lưu nội dung tin nhắn trên máy chủ; bản ghi kiểm toán không đổi.
- Mô hình không được tin danh tính hay phạm vi do nó cung cấp; phạm vi lấy từ ngữ cảnh đã xác minh và kiểm tra lại với dữ liệu hiện tại.

### 3.8 Đóng khung dữ liệu không đáng tin

Lịch sử và ngữ cảnh được đưa vào mô hình dưới dạng khối dữ liệu có nhãn (`<conversation>`, `<turn>`), với thẻ phân tách bị vô hiệu hóa. Kiểm thử hiện có xác nhận điều này. ADR này không thêm kiểm soát mới cho lịch sử; mọi đầu ra của mô hình vẫn đi qua kiểm tra đề xuất.

## 4. Tương tác với các phần khác

| Thành phần | Thay đổi |
|---|---|
| `agent/context.py` | Thêm `issued_at`; `ContextSigner` nhận đồng hồ; hàm kiểm tra thời hạn |
| `api/routes/plans.py` | Ký ngữ cảnh với `issued_at` của phản hồi; `_verified_context` kiểm tra thời hạn; `outstanding` lấy `issued_at` từ kế hoạch |
| `core/config.py` | `ai_context_ttl_s` |
| `agent/planner.py` | Mã `CONTEXT_EXPIRED`; phản hồi không bổ sung ngữ cảnh cũ khi đã hết hạn |
| Frontend | Không đổi hợp đồng hiển thị; token được gửi lại như hiện nay |

## 5. Kiểm thử và đánh giá

- Kiểm thử đơn vị: hết hạn đúng ngưỡng, làm mới sau tương tác được chấp nhận, không làm mới khi tải lại kế hoạch chờ, từ chối `issued_at` tương lai và token thiếu thời gian, đồng hồ được tiêm.
- Kiểm thử cô lập qua route: người dùng khác, hộ khác, phiên khác, quyền thay đổi.
- Kiểm thử ưu tiên và phạm vi: AI-CTX-01 qua route có định tuyến bật, với nhà cung cấp mô phỏng.
- Bộ đánh giá đa lượt có phiên bản (`eval/datasets/context_6c/`), đóng băng kỳ vọng trước khi tinh chỉnh.

Kết quả sẽ được ghi trong báo cáo đánh giá và sổ quyết định; không dùng để mô tả năng lực của mô hình thật.

## 6. Rủi ro và kiểm soát

| Rủi ro | Kiểm soát |
|---|---|
| Kéo dài bộ nhớ bằng truy vấn nền | Chỉ phản hồi lập kế hoạch do người dùng tạo mới làm mới |
| Sửa thời gian trong token | Thời gian nằm trong phần được ký |
| Token cũ không có thời gian | Bị từ chối |
| Lịch sử cũ ghi đè yêu cầu mới | Thứ tự ưu tiên; kiểm thử AI-CTX-01 |
| Đề xuất bị coi là đã thực hiện | Tách trạng thái; chỉ bản ghi thực thi thành công mới tính |
| Kế hoạch cũ được chấp nhận ngầm | Yêu cầu mới có ý định khác không xác nhận kế hoạch cũ |
| Mô hình bịa trạng thái | Trạng thái luôn đọc lại từ backend |

## 7. Chưa làm (giới hạn đã biết)

- Không có tóm tắt hội thoại. Phase 6C không thêm bước tóm tắt; nếu thêm sau này, bản tóm tắt phải được coi là dữ liệu suy diễn và không được tạo quyền hay trạng thái.
- Không có số liệu thời gian sống đã được chủ sở hữu duyệt ngoài giá trị 30 phút mặc định.
- Tương tranh và tin nhắn đến trễ được kiểm chứng ở mức ngữ cảnh đã ký, không ở mức cơ sở dữ liệu. Không có kho trạng thái hội thoại trên máy chủ để khóa.
- Không có kiểm chứng với mô hình thật.
- Không có cá nhân hóa dài hạn (Phase 6D).

## 8. Trạng thái triển khai

| Thành phần | Trạng thái | Bằng chứng |
|---|---|---|
| Trường `issued_at` trong ngữ cảnh đã ký | Đã triển khai | `agent/context.py`; kiểm thử trong `test_context_working_memory_6c.py` |
| Thời hạn trượt, đồng hồ tiêm được, `CONTEXT_EXPIRED` | Đã triển khai | 15 kiểm thử đạt, gồm hết hạn đúng ngưỡng và làm mới sau lượt được chấp nhận |
| Tải lại kế hoạch chờ không làm mới | Đã triển khai | `test_reloading_pending_plans_does_not_renew_the_lifetime` |
| Từ chối token không có thời gian, thời gian tương lai, thời gian bị sửa | Đã triển khai | Các kiểm thử đơn vị trong cùng tệp |
| Cô lập người dùng, hộ | Đã kiểm thử qua route | `test_a_context_signed_for_another_user_is_rejected`, `..._another_home_...` |
| Offer đã hết hạn không được chấp nhận | Đã kiểm thử qua route | `test_a_lapsed_offer_is_never_accepted`; không lệnh nào được gửi |
| AI-CTX-01 qua route với định tuyến bật | Đã kiểm thử, nhà cung cấp mô phỏng | `test_ai_ctx_01_*` |
| Bộ đánh giá đa lượt phiên bản 1.0.0 | Đã chạy, 18/18 kiểm tra | `eval/datasets/context_6c/cases_v1.0.0.json`, `tests/unit/test_context_eval_6c.py` |
| Phân giải đại từ, sửa lỗi, hủy có ngữ cảnh, tham chiếu mơ hồ | **Chưa triển khai** | Không có kiểm thử |
| Lượt đồng thời và lượt đến trễ | **Chưa kiểm thử** | Không có kiểm thử |
| Tóm tắt hội thoại | Không đưa vào phạm vi | — |

**Lưu ý về mã ngữ cảnh hội thoại:** chưa thêm mã định danh hội thoại riêng. Phạm vi hội thoại hiện được xác định bởi ràng buộc với phiên hoặc người dùng và hộ. Đây là hạn chế, không phải quyết định đã chốt.

**Lưu ý về thay đổi tương thích:** token ký trước thay đổi này không có thời gian phát hành và bị từ chối (`CONTEXT_REJECTED`). Hệ quả: người dùng đang giữ một lời đề nghị cũ sẽ phải nói lại yêu cầu. Kế hoạch đã lưu không bị ảnh hưởng, vì tham chiếu kế hoạch được cấp lại khi tải.

**Lưu ý về bộ đánh giá:** bộ 1.0.0 đo số kiểm tra đạt theo từng danh mục. Nó chưa đo các chỉ số đã nêu trong yêu cầu (độ chính xác phân giải tham chiếu, đúng khi chuyển ý định, độ chính xác khi hỏi lại). Các ca `CTX-AI01-02` và các ca "không có bước khóa" đạt bằng cách kế hoạch bị từ chối, nên không có bước nào; kết quả này được ghi là đạt nhờ cơ chế từ chối, không phải nhờ hiểu đúng yêu cầu.

**Quan sát cần theo dõi:** ở lượt thứ hai của `CTX-AI01-01`, phản hồi là `needs_confirmation` nhưng mang cờ `ELIGIBILITY_BLOCKED` và `PARTIAL_UNDERSTANDING`; chỉ đèn phòng khách có bước, vì điều hòa và TV đã tắt. Cờ hiển thị cho người dùng, không bị bỏ im lặng, nhưng cần rà soát xem phần bị chặn có phải là điều người dùng muốn không.

## 10. Bổ sung (2026-12-13): định danh hội thoại, lượt, phiên bản và chống phát lại

**Lý do.** Mục 3 và 7 chưa bảo vệ được ba trường hợp: token hợp lệ về chữ ký nhưng đã cũ (do trả lời chậm hoặc phát lại) vẫn khôi phục được lời đề nghị đã bị thay thế; hai lượt đồng thời cùng dùng một token có thể cùng chấp nhận một lời đề nghị; và không phân biệt được các cuộc hội thoại độc lập trong cùng một phiên. Kiểm thử hiện có chỉ kiểm tra chữ ký và thời hạn, không kiểm tra thứ tự.

**Quyết định bổ sung.**

1. **Định danh hội thoại** (`conversation_id`, 32 ký tự hex) do máy chủ cấp khi bắt đầu một cuộc hội thoại mới. Nằm trong phần được ký.
2. **Phiên bản ngữ cảnh** (`revision`, số nguyên tăng dần) do máy chủ cấp cho mỗi lượt được chấp nhận. Nằm trong phần được ký.
3. **Định danh lượt** (`turn_id`) là số lượt trong hội thoại, do máy chủ cấp; dùng để ghi nhận và báo lỗi, không dùng để quyết định quyền.
4. **Metadata phiên bản phía máy chủ tối thiểu:** một bản ghi `(home, ràng buộc, conversation_id) → revision mới nhất, thời điểm hoạt động cuối`. Đây là phần duy nhất có trạng thái ở máy chủ. Không lưu nội dung tin nhắn, không lưu lịch sử. Bản ghi hết hạn sau thời hạn trượt.
5. **Tiêu thụ một lần (consume-on-use).** Khi một token được xác minh và lượt được chấp nhận, máy chủ chuyển phiên bản mới nhất từ `n` sang `n+1` trong một thao tác so sánh-và-đặt (compare-and-set) dưới khóa. Hai yêu cầu đồng thời cùng dùng `n` chỉ có một yêu cầu thành công; yêu cầu còn lại nhận `CONTEXT_STALE`.
6. **Quy tắc xác minh mới:**
   - Có `conversation_id`: phải có bản ghi; `revision` phải bằng phiên bản mới nhất. Nếu cũ hơn: `CONTEXT_STALE`. Nếu không có bản ghi (máy khởi động lại, đã hết hạn): `CONTEXT_REJECTED` (đóng lỗi an toàn).
   - Không có `conversation_id`: chỉ được dùng khi không có lời đề nghị (`offer` rỗng). Tham chiếu kế hoạch (`plan_id`) vẫn được phép, vì kế hoạch có vòng đời riêng.
7. **Lời đề nghị không bao giờ được chấp nhận từ token cũ**, vì mọi token cũ đều đã bị tiêu thụ.

**Đánh đổi đã biết.**

- Nếu một yêu cầu đã tiêu thụ token nhưng thất bại sau đó (ví dụ lỗi nội bộ), phiên bản đã tăng và token cũ không dùng lại được. Người dùng sẽ bắt đầu lại hội thoại, và kế hoạch đã lưu không bị ảnh hưởng. Đây là lựa chọn ưu tiên an toàn hơn tính liên tục.
- Bản ghi phiên bản nằm trong bộ nhớ của tiến trình. Với nhiều tiến trình hoặc khi khởi động lại, một token hợp lệ có thể bị từ chối (đóng lỗi an toàn). **Tính đúng đắn đồng thời trên PostgreSQL chưa được kiểm chứng**, và đây là yêu cầu phát hành mở. Không được coi kiểm thử cục bộ là bằng chứng cho đồng thời trên cơ sở dữ liệu.
- Chưa có kho lịch sử phía máy chủ. Không cần thiết cho các kiểm soát ở trên.

**Ảnh hưởng đến thời hạn.** Thời hạn trượt không đổi. Lượt bị từ chối (`CONTEXT_STALE`, `CONTEXT_REJECTED`) không gia hạn bất kỳ bộ nhớ nào, vì yêu cầu đó không tạo ra phiên bản mới. Thời hạn kế hoạch chờ vẫn độc lập với thời hạn ngữ cảnh.

**Ghi chú về AI-CTX-01 (kiểm tra cờ).** Cờ `ELIGIBILITY_BLOCKED` đến từ cổng đủ điều kiện của `planner.py`: một kế hoạch do mô hình đề xuất chỉ được chạy khi câu chữ nêu rõ thiết bị hoặc chấp nhận một lời đề nghị máy chủ đang giữ. Trong ca này, các bước bị chuyển thành đề nghị, không chạy. Đây là hành vi có chủ đích. Cờ `PARTIAL_UNDERSTANDING` đến từ `_is_partial` trong `router.py`: một số từ trong yêu cầu nằm ngoài từ vựng xác định, nên bộ định tuyến chuyển cho mô hình. Đây là hành vi đúng của đường nhanh (không đoán), nhưng nhãn quá mạnh khi yêu cầu thật ra đã được hiểu đủ. Không thay đổi hành vi trong vòng này; ghi nhận để rà soát sau.

## 11. Triển khai mục 10 và kết quả (2026-12-13)

**Đã triển khai.** Mã nguồn: `src/smarthome/agent/context.py` (`ContextRevisionStore`, trạng thái `STALE`), `src/smarthome/api/routes/plans.py` (xác minh, tiêu thụ, đóng dấu lượt phản hồi), `src/smarthome/agent/planner.py` (`CONTEXT_STALE`).

- Mỗi phản hồi lập kế hoạch có `conversation_id` (32 ký tự hex), `turn_id` và `revision`. Các trường này nằm trong phần được ký.
- Mỗi yêu cầu có ngữ cảnh được chấp nhận sẽ tiêu thụ đúng một phiên bản: `ContextRevisionStore.consume` là phép so-sánh-và-đặt dưới khóa. Yêu cầu đến sau với cùng phiên bản nhận `CONTEXT_STALE`, không gia hạn và không khôi phục lời đề nghị.
- Ngữ cảnh có lời đề nghị nhưng không có định danh hội thoại bị từ chối (`CONTEXT_REJECTED`).
- Kho chỉ giữ phiên bản mới nhất, số lượt và thời điểm hoạt động cuối, theo phạm vi (hộ, ràng buộc phiên). Không giữ nội dung. Bản ghi hết hạn theo thời hạn trượt.

**Kiểm thử.**

- `tests/unit/test_context_integrity_6c.py`: 13 kiểm thử. Gồm: 16 luồng đồng thời tranh một phiên bản, chỉ một luồng thắng (kiểm thử nằm ở tầng kho, không phải HTTP); phát lại token đã tiêu thụ; token còn hạn nhưng đã cũ không khôi phục đề nghị đã bị thay thế; lượt bị từ chối không làm di chuyển hội thoại; hai hội thoại độc lập trong cùng phiên; thành viên không tiêu thụ được hội thoại của chủ; trả lời chậm không gia hạn thời hạn; phiên bản giả mạo bị từ chối; kho đã quên hội thoại thì từ chối.
- `eval/datasets/context_6c/cases_v1.1.0.json` (phiên bản 1.1.0, `authored_unreviewed`, kỳ vọng viết trước khi mở rộng bộ chạy): replay, supersession, cancellation, và một ca đối chứng. Phiên bản 1.0.0 không đổi.

**Kết quả đo (cùng mã).**

| Bộ | Kết quả | Ghi chú |
|---|---|---|
| Bộ 1.0.0 | 18/18 kiểm tra | Không đổi |
| Bộ 1.1.0 | 12/12 kiểm tra | Replay 3/3, supersession 3/3, cancellation 4/4, đối chứng 2/2 |
| Kiểm thử integrity | 13/13 | |
| Ngữ cảnh, eligibility, router | 131 đạt, 0 thất bại | Gồm các tệp trên và 1.0.0 |
| Backend đầy đủ (`pytest tests`, thư mục tạm ghi được, `c55_full_backend.log`) | 2198 đạt, 272 bỏ qua, 0 thất bại, 0 lỗi | Tăng 14 so với 2184: 13 kiểm thử integrity và 1 ca tham số hóa. Bỏ qua là PostgreSQL hoặc chỉ chạy trên POSIX, không tính là đạt. |

**Ý nghĩa của ca hủy.** Ca cancellation ban đầu dùng đề xuất tắt thiết bị đã tắt, nên kế hoạch chỉ là trả lời "đã thỏa", không chạy được. Phiên bản hiện tại bắt đầu từ đề xuất bật đèn có bước thực thi, và có ca đối chứng: không hủy thì duyệt và chạy thành công. Vì vậy việc từ chối trong ca hủy là do hủy, không do kế hoạch vốn không chạy được.

**Giới hạn còn lại.**

- Chưa xử lý tham chiếu đại từ, sửa lỗi, đổi thiết bị giữa chừng, hay trạng thái thiết bị đổi giữa các lượt. Những mục này chưa có kiểm thử đạt.
- Kho phiên bản nằm trong bộ nhớ tiến trình. Với nhiều tiến trình hoặc khi khởi động lại, một ngữ cảnh hợp lệ có thể bị từ chối (đóng lỗi an toàn). Tính đúng đắn đồng thời trên PostgreSQL **chưa được kiểm chứng** và là yêu cầu phát hành mở.
- Trình duyệt đa lượt chưa được chạy.
- Chưa có mô hình thật. Kết quả trên là kết quả với mô hình giả lập có kịch bản, không phải hiểu ngôn ngữ.

## 12. Checkpoint 6C.2: nền tảng tham chiếu tất định (2026-12-13)

**Đã kiểm chứng (kiểm thử đơn vị và route, mô phỏng, không có PostgreSQL).**

- Phòng của ngữ cảnh kế tiếp lấy từ các thiết bị được giữ lại (`_carried_room`). Nhiều phòng: không giữ phòng nào. Trước đó đường mô hình giữ phòng cũ khi yêu cầu đã nhắm vào phòng khác.
- Đường bộ định tuyến cập nhật phòng khi người dùng nêu phòng khác (kiểm thử qua route).
- Revision tại biên lưu trữ: `current()` áp dụng thời hạn như `consume()`; một bản ghi đã hết hạn không còn được đọc.
- Yêu cầu chậm vượt thời hạn: phản hồi không có token ngữ cảnh (fail closed). Token cũ bị từ chối sau đó.
- Lỗi lập kế hoạch sau khi revision đã được tiêu thụ: token cũ không dùng lại được (`CONTEXT_STALE`), không có lệnh nào, offer cũ không được khôi phục.
- Kế hoạch đã hủy hoặc bị thay thế (có xác nhận) không duyệt được và không chạy được qua endpoint; không có lệnh nào được gửi.
- Trạng thái thay đổi giữa các lượt, đọc từ backend qua simulator:
  - Thiết bị đang bật bị tắt bên ngoài: lượt sau là `answered`, không có bước, không có lệnh (đã thỏa).
  - Thiết bị chuyển sang ngoại tuyến: kế hoạch là `rejected`, không có lệnh.
  - Độ sáng đổi bên ngoài: đọc lại đúng giá trị hiện tại (nền tảng cho thay đổi tương đối 6C.3).
- Kế hoạch do lượt trước đề xuất không được coi là đã thực hiện: trạng thái thiết bị vẫn lấy từ backend.

**Kiểm thử.** `test_reference_resolution_6c.py` 11/11; `test_context_integrity_6c.py` 15/15; tập liên quan 224 đạt. Backend đầy đủ: 2211 đạt, 272 bỏ qua, 0 thất bại (`c57_full_backend.log`), tăng 5 so với 2206.

**Bổ sung (cùng ngày): đồng thời và trễ qua route.** `tests/unit/test_context_concurrency_6c.py`, 3/3 đạt.

- Hai yêu cầu đồng thời với cùng token, chạy qua route thật (httpx ASGI trong vòng lặp của ứng dụng): đúng một yêu cầu được chấp nhận, một yêu cầu nhận `CONTEXT_STALE`. Không có lệnh nào.
- Yêu cầu A đã tiêu thụ revision và đang lập kế hoạch (cổng sự kiện, không dùng sleep). Yêu cầu B cùng token hoàn tất trước và bị từ chối. Khi A kết thúc, chỉ A được chấp nhận và chỉ một kế hoạch được tạo. Token ban đầu sau đó bị từ chối.
- Sửa chữa, hủy và chấp nhận đồng thời: đúng một yêu cầu được chấp nhận.

**Ranh giới đã biết.** Kiểm thử này chứng minh tính đúng đắn trong một tiến trình với kho trong bộ nhớ. Nó không chứng minh đa tiến trình hay PostgreSQL.

**Quyết định cần chủ sở hữu xem xét (chưa thay đổi hành vi).** Một kế hoạch chờ duyệt do lượt trước tạo ra vẫn có thể được chủ sở hữu duyệt qua endpoint của nó, cho đến khi hết hạn hoặc bị hủy/thay thế một cách rõ ràng. Một lượt hội thoại mới không tự hủy kế hoạch đó. Lý do: vòng đời kế hoạch độc lập với thời hạn ngữ cảnh (yêu cầu mục 7), và việc thay thế đã được thiết kế là có xác nhận. Nếu chủ sở hữu muốn một lượt mới tự hủy các kế hoạch chờ trước đó, cần một quyết định kiến trúc riêng.

**Còn mở trong 6C.2.**

- Phát hiện mơ hồ chỉ có ở mức hàm và các ca chọn phòng/thiết bị ở đường bộ định tuyến. Chưa có bộ kiểm thử mơ hồ đầy đủ (nhiều thiết bị cùng gợi ý, thiết bị bị gỡ, thiếu mục tiêu) và chưa đo.
- Chưa có kiểm thử tự động trình duyệt.

Chưa bắt đầu 6C.3. Chưa claim distributed hay PostgreSQL.

## 13. Quyết định vòng đời kế hoạch chờ theo ý định (duyệt 2026-12-13)

**Vấn đề.** Mục 12 để ngỏ: một kế hoạch chờ do lượt trước tạo ra vẫn duyệt được cho đến khi hết hạn hoặc bị hủy/thay thế rõ ràng. Chủ sở hữu đã chọn hướng sau.

**Quyết định.**

1. **Không tự hủy mọi kế hoạch chờ khi có lượt mới.** Thời hạn ngữ cảnh và thời hạn kế hoạch vẫn độc lập.
2. **Yêu cầu chỉ đọc và câu hỏi không làm mất hiệu lực kế hoạch chờ.**
3. **Yêu cầu điều khiển độc lập, không xung đột, có thể có nhiều kế hoạch chờ cùng lúc.**
4. **Một lần sửa hoặc thay thế được chấp nhận và tham chiếu đáng tin cậy làm vô hiệu kế hoạch cũ được tham chiếu.** Không cần duyệt hay chạy kế hoạch thay thế trước. Kế hoạch thay thế vẫn phải qua toàn bộ kiểm tra, phân quyền và xác nhận.
5. **Hủy rõ ràng làm vô hiệu kế hoạch được tham chiếu.**
6. **Tham chiếu mơ hồ (sửa hay hủy nhưng không xác định được kế hoạch nào) phải hỏi lại.** Không chọn kế hoạch gần nhất một cách tùy tiện.
7. **Hết hạn ngữ cảnh không tự hủy và không tự gia hạn một kế hoạch còn hợp lệ.** Kế hoạch hết hạn không bao giờ chạy được.
8. **Kế hoạch đã hủy hoặc bị thay thế rõ ràng không được khôi phục** do ngữ cảnh phát lại, phản hồi chậm, hoặc việc lập kế hoạch thay thế thất bại. Việc lập kế hoạch thay thế thất bại chỉ để lại lời hỏi, không khôi phục kế hoạch cũ.
9. **Hủy không hoàn tác hành động đã thực thi.** Nhật ký kiểm toán được giữ nguyên.

**Phạm vi triển khai.**

- Đã có sẵn và được kiểm chứng trong mục 12: quy tắc 2, 3, 5, 7 (một phần), 8, 9 (qua endpoint). Hủy đã được nối với kế hoạch tham chiếu (`_withdraw_linked`).
- Quy tắc 4 (sửa/thay thế hội thoại) cần nhận diện một yêu cầu là sửa đổi của kế hoạch cũ, chứ không phải yêu cầu độc lập. Việc này phụ thuộc diễn giải ngữ nghĩa, nên thuộc **checkpoint 6C.3 (đường mô hình)**. Không thêm quy tắc câu để làm việc này ở bộ định tuyến.
- Quy tắc 6 (mơ hồ khi sửa hoặc hủy) được kiểm thử ở mức tham chiếu nhiều kế hoạch qua route trong phần bổ sung của 6C.2, phần còn lại thuộc 6C.3.

## 14. Đóng checkpoint 6C.2 (2026-12-13)

**Trạng thái.** Checkpoint 6C.2 được coi là **hoàn thành theo phạm vi tất định**. Một mục bị chuyển sang 6C.3 có chủ đích (xem dưới). Phase 6C vẫn **chưa chấp nhận cục bộ**.

**Đã kiểm chứng qua route và API (có kiểm thử):**

- *Đồng thời và trễ* (`test_context_concurrency_6c.py`, 3): hai yêu cầu cùng token chỉ có một người thắng; yêu cầu đang lập kế hoạch không bị vượt qua thành kế hoạch thứ hai; sửa và hủy đồng thời với một lượt được chấp nhận chỉ có một lượt thành công.
- *Vòng đời kế hoạch* (`test_plan_supersession_6c.py`, 10): kế hoạch độc lập cùng tồn tại; câu hỏi chỉ đọc không hủy kế hoạch; hủy rõ ràng chỉ hủy kế hoạch được tham chiếu; hủy không có tham chiếu không chạm vào kế hoạch nào; lập kế hoạch thay thế thất bại không khôi phục kế hoạch đã hủy; hết hạn ngữ cảnh không chạm kế hoạch còn hợp lệ; kế hoạch hết hạn không duyệt và không chạy được (đồng hồ kế hoạch riêng, mô phỏng); token cũ phát lại không đưa lại kế hoạch đã hủy; duyệt và hủy đồng thời cho trạng thái cuối nhất quán và không có lệnh; nhật ký kiểm toán ghi nhận việc hủy.
- *Mơ hồ* (`test_ambiguity_6c.py`, 7): nhiều thiết bị khớp, nhiều phòng khớp, phòng không tồn tại, thiếu mục tiêu, thiết bị và phòng đã bị gỡ bị loại khỏi ngữ cảnh, tham chiếu mâu thuẫn không thành lệnh, mục tiêu rõ ràng ghi đè ngữ cảnh cũ. Trong mọi ca, không có lệnh nào được gửi.
- *Thời hạn và lỗi*: lượt chậm vượt thời hạn không trả token; lỗi sau khi tiêu thụ revision không đưa lại đề nghị cũ.

**Chuyển sang 6C.3 (có bằng chứng).** Quy tắc "một lần sửa được chấp nhận làm vô hiệu kế hoạch cũ" (mục 13, quy tắc 4) cần nhận diện một yêu cầu là sửa đổi của kế hoạch cũ. Bộ định tuyến chỉ đọc từ vựng cố định, nên không thể làm việc này đáng tin cậy mà không thêm quy tắc câu. Vì vậy phần này thuộc đường mô hình (6C.3).

**Chưa làm và không được coi là đã đạt:**

- Xung đột giữa hai kế hoạch chờ (ví dụ bật và tắt cùng một thiết bị) chưa có quy tắc riêng.
- Multi-process và PostgreSQL vẫn là yêu cầu phát hành mở.
- Mô hình thật chưa được kiểm chứng.

**Kiểm thử.** Tập liên quan 123 đạt. Backend đầy đủ: 2231 đạt, 272 bỏ qua, 0 thất bại (`c59_full_backend.log`), tăng 17 so với 2214.

## 15. Checkpoint 6C.3, phần 1: thay đổi tương đối tất định (2026-12-13, một phần)

**Quyết định.** Một yêu cầu tương đối ("tăng thêm 20%") được mô hình chuyển thành cấu trúc: thiết bị đích, khả năng, toán tử (`increase` hoặc `decrease`), độ thay đổi và đơn vị. Máy chủ thực hiện phép tính. Mô hình không bao giờ tự tính.

**Cài đặt.** `src/smarthome/agent/relative.py`:

- Giá trị gốc phải là số đọc từ hệ thống, trạng thái `confirmed` hoặc `simulated`. Trạng thái `stale`, `unknown`, `offline`, `pending`, giá trị thiếu hoặc giá trị kiểu bool đều bị từ chối. Không có giá trị nhớ nào được dùng.
- Khả năng phải có thể ghi, là số, và đơn vị phải khớp.
- Độ thay đổi phải dương và là bội số của `step` của thiết bị (ví dụ 0,5 °C cho nhiệt độ đặt, 1% cho độ sáng).
- Kết quả được kiểm tra bằng `Capability.validate_value`, cùng nguồn với kiểm tra phạm vi hiện có. Vượt mức tối thiểu hoặc tối đa bị từ chối, không cắt về biên.
- `base_changed` cho biết giá trị hiện tại có khác giá trị mà kế hoạch đã dựa vào không. Khi khác, kế hoạch phải được lập lại và xác nhận lại. Không có tính lại âm thầm nào.

**Kiểm thử.** `tests/unit/test_relative_operations_6c.py`: 17/17 đạt. Gồm: tăng và giảm chính xác; trạng thái `simulated` là giá trị gốc hợp lệ; vượt biên bị từ chối; bước không hợp lệ bị từ chối; bước 0,5 °C được chấp nhận; sai đơn vị bị từ chối; bốn trạng thái không đáng tin cậy và giá trị thiếu bị từ chối; khả năng chỉ đọc không thể thay đổi; độ thay đổi không dương bị từ chối; giá trị gốc đổi sau đề xuất buộc lập lại kế hoạch.

**Chưa làm trong 6C.3 (chưa được coi là đạt).**

- Chưa nối cấu trúc tương đối vào đường lập kế hoạch của mô hình. Hiện không có đường đi nào từ lời của mô hình tới `apply_relative`.
- Chưa có giao thức để mô hình đề xuất cấu trúc (schema và kiểm tra trong công cụ), và chưa có thử nghiệm với nhà cung cấp giả lập có kịch bản.
- Đại từ và tham chiếu theo ngữ cảnh qua mô hình: chưa làm.
- Sửa đổi và thay thế kế hoạch bằng ngữ nghĩa (mục 13, quy tắc 4): chưa làm.
- Chuyển mục tiêu và chuyển ý định qua mô hình: chưa làm.
- Kiểm tra lại giá trị gốc tại thời điểm thực thi chưa được nối vào đường thực thi.
- Chưa có đánh giá ngữ cảnh mở rộng, chưa có kiểm thử trình duyệt, chưa có chỉ số theo năng lực (6C.4 và 6C.5).

**Kiểm thử đầy đủ.** Backend đầy đủ: 2248 đạt, 272 bỏ qua, 0 thất bại (`c510_full_backend.log`), tăng 17 so với 2231. Lint và định dạng sạch.

## 16. Checkpoint 6C.3, phần 2: tích hợp thay đổi tương đối vào kế hoạch và kiểm tra lại khi chạy (2026-12-13)

**Quyết định D-6C-R1.** Một thay đổi tương đối do mô hình diễn giải ("hơi tối" → tăng độ sáng) luôn cần người dùng xác nhận, kể cả khi thiết bị được gọi tên. Lý do: hướng và mức thay đổi là suy luận của mô hình, không phải lệnh nói rõ. Quy tắc tên thiết bị của ADR 0015 (C-6B-17) vẫn áp dụng cho các bước tuyệt đối do mô hình đề xuất. Lệnh tất định của bộ định tuyến không đổi. Quyết định này làm an toàn hơn và có thể đảo lại nếu chủ sở hữu quyết định khác.

**Quyết định D-6C-R2.** Bộ định tuyến tất định không còn tự tính giá trị đích khi xử lý "tăng/giảm". Nó tạo một bước tương đối (`relative`), và đường lập kế hoạch chung tính giá trị từ số đo hiện tại đọc từ hệ thống. Nhờ vậy có một đường tính duy nhất cho cả hai nguồn. Kiểm tra số đo cũ hoặc không tin cậy vẫn làm bộ định tuyến hỏi lại như trước.

**Cài đặt.**

- Lược đồ bước đề xuất: mỗi bước cần `device_id` và `capability`, và đúng một trong hai: `value` (giá trị tuyệt đối) hoặc `relative` (`operation`, `delta`, `unit`). Mô hình không được gửi giá trị đích cho bước tương đối.
- `check_proposal` tính giá trị từ số đo hiện tại bằng `domain/relative.py`. Kết quả được lưu cùng nguồn gốc (`relative_base`, `relative_operation`, `relative_delta`, `relative_unit`) trong bước đã kiểm tra và bước kế hoạch.
- Chữ ký (digest) của kế hoạch bao gồm nguồn gốc này, chỉ khi bước là tương đối. Kế hoạch tuyệt đối cũ giữ nguyên chữ ký.
- Trước khi chạy, `_recheck` đọc lại giá trị hiện tại. Nếu giá trị gốc đã đổi (`RELATIVE_BASE_CHANGED`) hoặc không còn đáng tin (`RELATIVE_BASE_UNTRUSTED`), kế hoạch không chạy và không tính lại âm thầm.
- Lược đồ gửi cho nhà cung cấp mô hình được cập nhật. Thử nghiệm kiểm tra sự trôi lệch lược đồ được sửa theo hợp đồng mới.

**Kiểm thử (có bằng chứng).**

- `tests/unit/test_relative_operations_6c.py`: 17/17 đạt (thuật toán và các trường hợp từ chối).
- `tests/unit/test_relative_planning_6c.py`: 11/11 đạt, qua tuyến lập kế hoạch thật với nhà cung cấp kịch bản. Gồm: tăng và giảm chính xác; giá trị gốc được lưu; hai đường (tất định và mô hình) và quyết định D-6C-R1; vượt biên bị từ chối; bước không đúng độ chia bị từ chối; sai đơn vị từ mô hình bị từ chối; khả năng chỉ đọc bị từ chối; thiết bị ngoài nhà bị từ chối, không có lệnh; thiết bị ngoại tuyến không được dùng làm gốc; giá trị gốc đổi sau đề xuất bị chặn khi chạy, không có lệnh, giá trị không bị tính lại.
- `tests/unit/test_gemini_structured_output.py`: đạt sau khi cập nhật hợp đồng lược đồ.
- Toàn bộ backend: 2258 đạt, 272 bỏ qua, 1 thất bại (`test_command_history`, xem dưới). Lint và định dạng sạch.

**Thất bại không liên quan, đã ghi nhận.** `tests/unit/test_command_history.py::test_history_lists_the_commands_newest_first_with_their_status` thất bại một lần trong lần chạy đầy đủ và đạt 5/5 khi chạy riêng. Nguyên nhân có khả năng: `control/execution.py` sắp xếp theo `(created_at, id)`, nên khi hai lệnh có cùng dấu thời gian trên Windows, thứ tự phụ thuộc UUID ngẫu nhiên. Đây là điểm yếu có sẵn, không do thay đổi này. Chưa sửa trong checkpoint này. Cần một bộ đếm thứ tự đơn điệu và kiểm thử lặp lại.

**Giới hạn còn lại (chưa hoàn thành 6C.3).**

- Đại từ, tham chiếu theo ngữ cảnh, chuyển mục tiêu, sửa lỗi và hủy qua mô hình: chưa được triển khai và chưa có kiểm thử. Chưa có kịch bản AI-CTX-01 đầy đủ qua mô hình.
- Ngữ nghĩa thay thế và xung đột kế hoạch (mục 13, quy tắc 4 và 14): chưa triển khai.
- Các cụm như "lên 1 độ" không được bộ định tuyến hiểu. Chúng rơi về mô hình, và khi không có nhà cung cấp, hệ thống trả lời là chưa hiểu, không đoán.
- Kiểm tra số đo "giữa hai lượt" (thay đổi trạng thái giữa các lượt hội thoại) chưa có thử nghiệm riêng. Chỉ có thử nghiệm thay đổi sau khi đề xuất và trước khi chạy.
- **Đồng thời:** kiểm tra lại và gửi lệnh không nằm trong một giao dịch nguyên tử. Một thay đổi giữa hai bước này có thể lọt. Đây là giới hạn đã biết, cần kiểm chứng PostgreSQL trước khi phát hành.
- Chưa có đánh giá bằng mô hình thật. Các thử nghiệm dùng nhà cung cấp kịch bản, chỉ kiểm chứng đường xử lý và quản trị, không kiểm chứng khả năng hiểu ngôn ngữ.
- Chưa có kiểm thử trình duyệt, chưa có chỉ số theo năng lực và chưa có bộ đánh giá mở rộng (6C.4 và 6C.5).

## 17. Checkpoint 6C.3, phần 3: sửa lỗi thứ tự lịch sử, kiểm tra cơ sở trong vùng găng và thay thế kế hoạch (2026-12-13)

**Thứ tự lịch sử lệnh (đã sửa).** Lỗi nằm ở hợp đồng thứ tự, không ở kiểm thử. Lịch sử sắp xếp theo `(created_at, id)`, còn `id` là UUID ngẫu nhiên. Hai lệnh tạo trong cùng một nhịp đồng hồ (thường xảy ra trên Windows) được trả về theo thứ tự ngẫu nhiên. Cách sửa: dịch vụ điều khiển cấp thời điểm tạo lệnh tăng nghiêm ngặt trong tiến trình (`_command_time`). Thời điểm nay mang thứ tự gửi. Kiểm thử hồi quy đóng băng đồng hồ, gửi ba lệnh cùng nhịp, và kiểm tra thời điểm tăng nghiêm ngặt cùng thứ tự mới nhất trước, kể cả khi có giới hạn trang. Khi bỏ sửa, kiểm thử thất bại; khi có sửa, kiểm thử đạt. Bản ghi cũ không đổi.

**Kiểm tra cơ sở trong vùng găng (cải thiện, chưa phải nguyên tử).** `submit_command` nhận một điều kiện tiên quyết chạy bên trong khóa gửi lệnh. Mỗi bước tương đối của kế hoạch truyền một kiểm tra giá trị gốc trực tiếp. Kiểm thử qua tuyến lập kế hoạch: bước đầu chạy, bước thứ hai bị dừng với `RELATIVE_BASE_CHANGED`, không có lệnh, giá trị không bị tính lại. Khi tắt điều kiện tiên quyết, kiểm thử thất bại.

**Giới hạn (phải là chặn phát hành).** Khoảng cách giữa kiểm tra cơ sở và việc gửi lệnh tới cổng thiết bị chưa được bảo vệ bằng cơ chế đồng thời thật. Điều kiện tiên quyết chỉ bảo vệ trong một tiến trình. Không có bảo đảm nguyên tử giữa nhiều tiến trình, và không có bảo đảm trước thay đổi do chính thiết bị gây ra. Cần một cơ chế kiểm soát đồng thời (ví dụ khóa theo thiết bị hoặc số phiên bản) và kiểm chứng trước khi phát hành. Không được coi kiểm thử PostgreSQL là đủ.

**Quyết định D-6C-R1 (giữ nguyên).** Thay đổi tương đối do mô hình diễn giải luôn cần xác nhận, kể cả khi thiết bị được gọi tên.

**Khai báo thay thế của mô hình (ADR 0016, 16).** Đề xuất có trường `replaces_pending` (mặc định `false`). Máy chủ chỉ hành động khi có ba điều kiện:

1. Có tham chiếu đã xác minh tới một kế hoạch đang chờ còn hiệu lực, của đúng người dùng và đúng nhà.
2. Kế hoạch mới có chung thiết bị và khả năng với kế hoạch cũ.
3. Có khai báo thay thế từ mô hình.

Khi đó kế hoạch cũ bị rút trước khi kế hoạch mới được lưu. Nếu lưu kế hoạch mới thất bại, kế hoạch cũ vẫn ở trạng thái rút và không được khôi phục. Kế hoạch mới vẫn phải qua kiểm tra, cổng xác nhận và phê duyệt riêng. Nếu không có thiết bị chung, khai báo bị bỏ qua và kế hoạch cũ giữ nguyên.

**Xung đột không khai báo.** Cùng thiết bị và khả năng, khác giá trị, không có khai báo thay thế: trợ lý hỏi lại, không lưu kế hoạch mới, không rút kế hoạch cũ. Cùng giá trị: hai kế hoạch cùng tồn tại.

**Kết quả kiểm thử qua tuyến (đã chạy).** `tests/unit/test_reference_interpretation_6c.py`: 8/8 đạt, gồm:

- Sửa lại có khai báo rút kế hoạch cũ; kế hoạch cũ không duyệt hay chạy được qua API, không lệnh nào được gửi.
- Xung đột không khai báo: hỏi lại, không lưu gì.
- Hai kế hoạch cùng giá trị cùng tồn tại.
- Sửa lại không có thiết bị chung: kế hoạch cũ giữ nguyên.
- Lưu thất bại sau khi rút: kế hoạch cũ không được khôi phục.
- Đại từ không kèm thiết bị: hỏi lại, không chọn thiết bị nào (đây là kiểm tra an toàn, không phải thành công ngữ nghĩa).
- Chuyển mục tiêu: hai kế hoạch khác thiết bị cùng tồn tại.
- Kịch bản AI-CTX-01 qua đường mô hình: khóa cửa không xuất hiện trong yêu cầu phòng khách, không có lệnh trước xác nhận.

Các kiểm thử này dùng nhà cung cấp kịch bản. Chúng kiểm chứng đường xử lý, không kiểm chứng hiểu tiếng Việt của mô hình thật.

**Điều chỉnh kỳ vọng có ghi chép (không sửa dữ liệu gốc).**

- `routing_vi_current_policy.json`: thêm một bản sửa cho `ac-multiturn`, lượt "À không, đổi thành 25 độ.": lịch sử `needs_confirmation`, hiện tại `clarify`. Lý do: bộ định tuyến tất định không suy được ý định thay thế, nên theo quy tắc xung đột phải hỏi.
- `conversation_vi_v6_protocol_v2.jsonl`, `v2-modify-proposal`: kỳ vọng đổi từ `ready/needs_confirmation`, có thể chạy, sang `clarify`, không thể chạy, cùng lý do. Nội dung đánh giá gốc giữ nguyên.
- `test_intent_router.py`: lượt thứ ba giờ yêu cầu `clarify`, không lưu kế hoạch và không gọi mô hình.
- `test_conversation_protocol_v2.py`: thêm đường dẫn cho bộ chạy, không phụ thuộc thứ tự kiểm thử. Trước đây tệp này chỉ đạt khi chạy sau `tests/eval`.

**Lỗ hổng đã biết: đại từ chưa đi qua mô hình.** Các câu có đại từ ("Cái đèn đó chỉnh lại 40 phần trăm giúp tôi nhé.") bị bộ định tuyến tất định trả lời bằng câu hỏi "thiết bị nào?", không gọi mô hình. Đây là kết quả an toàn (không chọn thiết bị bừa), nhưng chưa đạt mục tiêu giải quyết đại từ qua mô hình. Muốn đạt cần đổi quy tắc điều phối: khi bộ định tuyến hỏi lại vì thiếu mục tiêu do đại từ, và có nhà cung cấp, chuyển cho mô hình. Chưa làm trong vòng này vì ảnh hưởng tới điều phối đã được phê duyệt ở 6B.

**Hành vi cần người xem xét.** Câu sửa lại diễn đạt mơ hồ ("sửa lại phần điều hòa theo ý tôi") bị cổng xác nhận chặn vì không nêu rõ thiết bị. Kết quả là câu hỏi, kế hoạch cũ giữ nguyên. Đây là hành vi đóng (fail-closed) đúng chính sách, nhưng người dùng có thể thấy trợ lý "không làm theo" lời sửa. Cần quyết định có nên nới cổng cho sửa lại không.

**Chưa hoàn thành trong 6C.3.**

- Giải quyết đại từ qua mô hình (xem trên).
- Thay đổi tham chiếu theo ngữ cảnh qua mô hình ngoài các trường hợp đã kiểm thử.
- Hủy có ngữ nghĩa qua mô hình, và sửa lỗi bằng lời tự nhiên không kèm thiết bị.
- Cơ chế kiểm soát đồng thời thật cho khoảng cách kiểm tra-gửi lệnh (chặn phát hành).
- Kiểm thử thay đổi trạng thái thiết bị giữa các lượt (chỉ có kiểm thử sau đề xuất).
- Chưa cập nhật sổ quyết định và bốn báo cáo trung tâm cho phần này.
- Chưa bắt đầu 6C.4 (kiểm thử trình duyệt nhiều lượt) và 6C.5 (đánh giá, chỉ số theo năng lực, chấp nhận).

**Kiểm thử toàn bộ backend (đã chạy trên cây cuối).** 2269 đạt, 272 bỏ qua, 0 thất bại, mã thoát 0 (`c514_final_backend.log`). Lint và định dạng sạch. Kiểm thử tài liệu: 261 đạt (chạy trước khi thêm mục này; cần chạy lại sau khi lưu ADR).

## 18. Checkpoint 6C.3, phần 4: điều phối đại từ (2026-12-13, một phần)

**Quyết định (D-6C-R3).** Bộ định tuyến tất định không kết thúc yêu cầu chỉ vì ngữ cảnh chưa rõ. Khi nhiều phòng khớp nhưng phiên có sẵn một thiết bị cùng loại, yêu cầu chuyển sang đường mô hình có cấu trúc. Quy tắc chỉ dùng loại thiết bị và danh sách thiết bị trong ngữ cảnh đã ký, không đọc một từ nào của câu. Không thêm từ điển đại từ. Khi không có nhà cung cấp, người dùng nhận câu hỏi làm rõ trung thực, không có kế hoạch. Lệnh trực tiếp không đổi.

**Kiểm thử qua tuyến (đã chạy; `tests/unit/test_reference_interpretation_6c.py`, 11/11 đạt).**

- Đại từ với một thiết bị trong ngữ cảnh: đường `llm` được dùng, thiết bị được chọn đúng, kế hoạch cũ bị rút khi có khai báo thay thế.
- Đại từ với nhiều thiết bị có thể: đường `llm` được dùng, mô hình hỏi lại, không có bước nào.
- Không có nhà cung cấp: câu hỏi làm rõ hoặc trạng thái không khả dụng, không có kế hoạch, không có lệnh.
- Thành viên mở khóa cửa: đường tất định xử lý; bước khóa cần chủ sở hữu duyệt, thành viên không duyệt được (403), không có lệnh.

**Hai kỳ vọng kiểm thử đã đổi, có lý do.** Kiểm thử "đại từ không chọn thiết bị" (do tôi viết ở lượt trước) kỳ vọng hỏi lại, vì khi đó bộ định tuyến hỏi trước. Nay đại từ có một thiết bị trong ngữ cảnh nên mô hình được dùng và chọn đúng thiết bị; kỳ vọng được sửa thành "giải quyết qua mô hình". Kiểm thử thành viên trước đây kỳ vọng từ chối trong mô hình; nay yêu cầu đi đường tất định, nên kỳ vọng ghi rõ đường và kiểm tra cổng chủ sở hữu.

**Chưa hoàn thành trong 6C.3 (không báo cáo là đạt).**

- Điều chỉnh mơ hồ không kèm giá trị: chưa có xử lý đầy đủ; cổng xác nhận vẫn chặn (xem mục 17).
- Đại từ với nhiều thiết bị có thể trong nhiều lượt: chỉ có một trường hợp kiểm thử.
- Chuyển mục tiêu, hủy có ngữ nghĩa qua mô hình, thay đổi trạng thái giữa các lượt, và toàn bộ kịch bản AI-CTX-01 qua mô hình: chưa có kiểm thử riêng trong phần này.
- Bản sửa cho nhiều bước và đánh giá theo năng lực: chưa làm.

**Giới hạn cần ghi nhận (không đạt bảo đảm phân tán hoặc vật lý).**

- Kiểm tra cơ sở tương đối và gửi lệnh gần nhau trong một tiến trình, nhưng khoảng cách tới cổng thiết bị chưa được bảo vệ.
- Thay đổi trạng thái do chính thiết bị gây ra vẫn có thể xảy ra giữa kiểm tra và tác động.
- Chưa có kiểm soát đồng thời đa tiến trình; PostgreSQL chưa được kiểm chứng.
- Thứ tự lịch sử lệnh chỉ đảm bảo trong một tiến trình.
- Đánh giá mô hình thật chưa có; mọi kết quả ở trên là nhà cung cấp kịch bản.
- Kiểm chứng vật lý chưa có.

**Kiểm thử toàn bộ backend (cây hiện tại).** 2272 đạt, 272 bỏ qua, 0 thất bại (`c515_full_backend.log`). Lint và định dạng sạch.

## 19. Checkpoint 6C.3, phần 5: trạng thái `awaiting_replacement` cho kế hoạch đang chờ bị sửa dở (2026-12-13)

**Quyết định đã được chủ sở hữu phê duyệt.** Khi người dùng rõ ràng muốn sửa một kế hoạch đang chờ xác nhận nhưng chưa cung cấp đủ thông tin thay thế, kế hoạch đó chuyển sang trạng thái `awaiting_replacement` (đang chờ thay thế).

**Vấn đề.** Trước đây, một yêu cầu sửa mơ hồ bị chặn bởi cổng xác nhận và trả lời bằng câu hỏi, còn kế hoạch cũ vẫn ở trạng thái `pending_approval`. Người dùng vẫn có thể duyệt và chạy kế hoạch mà họ đang định sửa. Đó là rủi ro thực thi ngoài ý muốn.

**Thiết kế.**

- Trạng thái mới `awaiting_replacement` là trạng thái không chạy được. Duyệt, chạy và xác nhận đều bị từ chối qua mọi đường API, vì các kiểm tra hiện có chỉ cho phép `pending_approval` và `approved`.
- Chỉ có một cách vào trạng thái này: mô hình khai báo `replaces_pending` nhưng không tạo bước nào, và phiên đã ký trỏ tới đúng một kế hoạch đang chờ còn hiệu lực. Bộ định tuyến tất định không tự giữ kế hoạch. Khi có nhiều kế hoạch hoặc không xác định được kế hoạch, không giữ kế hoạch nào.
- Nội dung kế hoạch, dấu vân tay (`digest`) và `expires_at` không đổi. Hết hạn và hủy vẫn hoạt động trong lúc chờ.
- Không gửi lệnh nào khi giữ kế hoạch.
- Khi người dùng bổ sung đủ thông tin và mô hình khai báo thay thế, kế hoạch đang chờ bị rút (`rejected`) trước khi kế hoạch mới được lưu. Kế hoạch mới phải qua kiểm tra đầy đủ và xác nhận riêng. Nếu lưu kế hoạch mới thất bại, kế hoạch cũ vẫn không chạy được và không được khôi phục.
- Không có đường quay lại kế hoạch cũ. Muốn có lại nội dung đó, người dùng phải yêu cầu lại và kế hoạch mới phải qua kiểm tra và xác nhận đầy đủ.
- Yêu cầu không phải sửa lại kế hoạch đang chờ không làm kế hoạch đó thay đổi. Nó vẫn bị giữ cho tới khi hết hạn hoặc người dùng hủy.

**Di chuyển dữ liệu.** Ràng buộc `CHECK` trên cột `status` của bảng `plans` cần thêm giá trị mới, nên có migration `0012_plan_awaiting_replacement`. Migration chỉ thay ràng buộc, không đổi dữ liệu. Bản lùi (`down`) chỉ chạy khi không còn kế hoạch nào ở trạng thái này. Migration 0011 và 0012 chưa được kiểm chứng trên PostgreSQL. Đây là yêu cầu phát hành còn mở.

**Tương thích.** Trường `held_plan_id` mới trong kết quả là trường tùy chọn, mặc định rỗng. Các client cũ bỏ qua trường này. Giao diện nhận trạng thái mới, hiển thị nhãn tiếng Việt và không hiện nút duyệt hay chạy.

**Rủi ro còn lại.** Việc khẳng định "đây là sửa kế hoạch kia" dựa vào khai báo của mô hình và phiên đã ký. Nếu mô hình khai báo sai, một kế hoạch hợp lệ có thể bị giữ. Hậu quả là kế hoạch không chạy, không gây lệnh ngoài ý muốn, và người dùng có thể hủy hoặc chờ hết hạn. Đây là trạng thái đóng (fail-closed). Kiểm thử chỉ dùng nhà cung cấp kịch bản, không chứng minh khả năng hiểu của mô hình thật.

## 20. Checkpoint 6C.3, phần 6: căn cứ cho việc giữ và thay thế kế hoạch (2026-12-13)

**Chính sách đã điều chỉnh (chủ sở hữu phê duyệt).**

1. **Cùng thiết bị và khả năng không phải là thay thế.** Một kế hoạch đang chờ bổ sung không bị thay thế chỉ vì kế hoạch mới trùng thiết bị và khả năng. Trùng thiết bị chỉ là dấu hiệu xung đột. Sự thay thế cần một quan hệ sửa đổi được xác định rõ.
2. **Khai báo của mô hình cần căn cứ.** Mô hình khai báo `replaces_pending` và `corrects`. `corrects` liệt kê các bước của kế hoạch đang xét mà yêu cầu sửa, gồm `device_id` và `capability`. Máy chủ chỉ chấp nhận khi ít nhất một cặp khớp với một bước của kế hoạch được giữ. Mô hình không thể chỉ tới thiết bị ngoài kế hoạch đó.
3. **Giữ kế hoạch cần kiểm tra đầy đủ.** Máy chủ kiểm tra: danh tính kế hoạch (qua phiên đã ký, bị ràng buộc với người nhận); người tạo kế hoạch (`_load_for_creator`); hộ gia đình và cuộc trò chuyện (chữ ký và liên kết người nhận); số phiên hiện tại (đơn dùng một lần); trạng thái vòng đời (chỉ `pending_approval`); thời hạn (không đổi, kiểm tra khi giữ). Chỉ khi đủ các điều kiện này kế hoạch mới chuyển sang `awaiting_replacement`.
4. **Thay thế một phần phải giữ các yêu cầu không liên quan.** Khi kế hoạch được giữ có bước không được kế hoạch mới giữ lại và cũng không được sửa, máy chủ hỏi lại thay vì bỏ bước đó. Kế hoạch được giữ không thay đổi.
5. **Thay thế thất bại không khôi phục.** Kế hoạch cũ được rút trước khi kế hoạch mới được lưu. Nếu việc lưu thất bại, kế hoạch cũ vẫn không chạy được.
6. **Khai báo không căn cứ thì hỏi lại.** Khi yêu cầu có khai báo sửa nhưng cặp `corrects` không khớp với kế hoạch đang chờ, máy chủ hỏi lại và giữ nguyên kế hoạch cũ.

**Sửa lỗi cổng xác nhận (phần 3 của yêu cầu).** Cổng đủ điều kiện (eligibility gate) trả về trực tiếp và bỏ qua gán cờ giữ kế hoạch. Điều này làm yêu cầu sửa điều hòa không được giữ. Cách sửa: khi mô hình khai báo sửa và cổng chặn, máy chủ không đưa ra các giá trị mô hình cung cấp (có thể là giá trị bịa), mà hỏi một câu hỏi cụ thể. Cờ giữ được gán ở một nơi duy nhất (`_with_correction`) và được chuyển qua mọi đường trả về.

**Giới hạn đã biết (không được che giấu).**

- Lời hoàn tất bằng đại từ ("cái đèn đó chỉnh lại 40 phần trăm") không chạy được. Cổng chỉ chạy kế hoạch khi lời nói nêu rõ thiết bị hoặc khi người dùng chấp nhận một đề xuất có sẵn. Hệ quả là trợ lý hỏi lại và kế hoạch vẫn được giữ. Đây là hành vi đóng (fail-closed) theo chính sách hiện có. Mở rộng cổng để chấp nhận đại từ cần quyết định riêng về chính sách xác nhận.
- Yêu cầu được bộ định tuyến tất định xử lý không mang khai báo sửa, nên không bao giờ thay thế hoặc giữ kế hoạch. Chúng cùng tồn tại với kế hoạch cũ. Kế hoạch cũ không chạy được và người dùng có thể hủy nó.
- Kiểm thử thay thế dùng công tắc bộ định tuyến cho đúng một yêu cầu có tên thiết bị rõ ràng, để đường mô hình được thực thi. Đây là kiểm thử của nhà cung cấp kịch bản, không chứng minh khả năng hiểu của mô hình thật.
- Kế hoạch đã duyệt nhưng chưa chạy không được giữ. Chỉ kế hoạch đang chờ duyệt mới được giữ.
- Xung đột với kế hoạch đang chờ cũ (đường `replaces_pending` trước đây, không liên quan tới giữ) vẫn dựa trên khai báo và trùng thiết bị, theo ADR 0016, 16. Chưa được chuyển sang căn cứ `corrects`. Đây là việc còn lại.

**Kiểm thử (nhà cung cấp kịch bản, đã chạy).** `tests/unit/test_reference_interpretation_6c.py`: 25/25 đạt. Gồm: giữ và chặn duyệt hoặc chạy qua API; thay thế có khai báo; thay thế thất bại; hủy kế hoạch đang giữ; hết hạn khi đang giữ; yêu cầu độc lập; thiết bị trùng không phải thay thế; khai báo nhắm thiết bị khác không giữ kế hoạch; người khác không thể giữ kế hoạch của chủ bằng khai báo của mô hình; thay thế một phần làm mất bước không liên quan bị hỏi lại; sửa điều hòa đi qua cổng và không đưa giá trị bịa. Toàn bộ backend: 2286 đạt, 272 bỏ qua, 0 thất bại (`c517b_full_backend.log`).

**Chưa làm trong phần này.** Nhiều thiết bị trong nhiều lượt, nhiều kế hoạch đang chờ mơ hồ, thay đổi trạng thái thiết bị giữa các lượt, chuyển mục tiêu và hủy có ngữ nghĩa qua mô hình, sửa nhiều bước. Chưa cập nhật sổ quyết định và bốn báo cáo trung tâm. Giai đoạn 6C.4 và 6C.5 chưa bắt đầu.

## 21. Checkpoint 6C.3, phần 7: sửa có căn cứ không cần gọi tên thiết bị (2026-12-13)

**Quyết định đã được phê duyệt.** Hoàn tất một lời sửa theo ngữ cảnh không cần người dùng gọi tên thiết bị, với điều kiện máy chủ đối chiếu được tham chiếu với hội thoại và kế hoạch đã xác thực. Lời sửa đã căn cứ tạo ra một kế hoạch thay thế, kế hoạch này cần xác nhận mới. Mọi kiểm soát quyền, chính sách và thực thi giữ nguyên.

**Cơ chế.**

- Tham chiếu căn cứ: phiên đã ký chỉ tới kế hoạch đang chờ hoặc đang giữ của chính người dùng trong hộ gia đình này. Các bước của kế hoạch đó được máy chủ đọc từ kho, không lấy từ lời mô hình.
- Quan hệ sửa `corrects` là cơ sở duy nhất. Mọi bước được sửa phải là một bước của kế hoạch tham chiếu. Mọi bước mới phải nằm trong tập bước được sửa.
- Giá trị phải được viết trong chính yêu cầu. Số không có trong lời người dùng bị coi là bịa và không được chấp nhận. Bước tương đối, bước bị từ chối, câu phủ định và khai báo loại trừ không đi đường căn cứ này; chúng giữ cổng thông thường.
- Kết quả căn cứ là kế hoạch ở trạng thái `needs_confirmation`, không bao giờ `ready`. Lệnh chỉ được gửi sau khi người dùng duyệt đúng kế hoạch đó.
- Thay thế kế hoạch đang chờ hoặc đang giữ xảy ra trước khi kế hoạch mới được lưu. Nếu lưu thất bại, kế hoạch cũ vẫn không chạy được.

**Chia sẻ thiết bị không phải là bằng chứng thay thế.** Cùng thiết bị và khả năng nhưng không có `corrects` hợp lệ: đối với kế hoạch đang giữ, máy chủ hỏi lại và giữ nguyên trạng thái giữ; đối với kế hoạch đang chờ, cùng thiết bị khác giá trị thì hỏi xung đột. Thiết bị khác nhau cùng tồn tại.

**Bước không liên quan.** Kế hoạch thay thế phải giữ hoặc sửa mọi bước của kế hoạch cũ. Nếu một bước bị bỏ, máy chủ hỏi người dùng. Kế hoạch cũ không đổi.

**Định tuyến.** Kế hoạch đang giữ được lưu kèm các thiết bị của nó trong ngữ cảnh. Nhờ vậy bộ định tuyến tất định nhận ra một tham chiếu có đại từ và chuyển cho mô hình, thay vì hỏi "phòng nào?". Đây là quy tắc chung dựa trên thiết bị trong ngữ cảnh, không dựa trên từ ngữ của câu.

**Giới hạn còn lại (không che giấu).**

- Quy tắc căn cứ hiện chỉ áp dụng khi mô hình khai báo `corrects` đúng. Mô hình thật chưa được kiểm chứng về việc khai báo đúng; mọi kết quả ở đây là từ nhà cung cấp kịch bản.
- Thay thế đa thiết bị chỉ đúng khi mọi bước được sửa đều nằm trong `corrects`. Chưa có kiểm thử cho lời sửa đồng thời hai thiết bị bằng đại từ.
- Kiểm thử đua (`test_context_concurrency_6c`, một kiểm thử ba yêu cầu đồng thời) đã thất bại khi chạy lại: 1 lần trên 3 lần trong cây hiện tại, và 3 lần trên 6 lần trong cây cam kết trước đó (kiểm chứng trong worktree tạm, đã xác minh đường dẫn mã nguồn). Lỗi tồn tại từ trước, không do thay đổi này. Kiểm thử cần sửa giả định "yêu cầu đến trước được chấp nhận" và cần xem xét lại việc đếm từ chối đồng thời; chưa sửa trong vòng này.
- Mọi kịch bản ở đây dùng nhà cung cấp kịch bản. Không kết luận gì về khả năng hiểu tiếng Việt của mô hình thật.

**Kiểm thử đã chạy.** `test_reference_interpretation_6c.py`: 30/30 đạt, gồm: hoàn tất bằng đại từ qua mô hình với bộ định tuyến bật, cần duyệt riêng, kế hoạch cũ bị rút; hai kế hoạch đang chờ mơ hồ không rút gì; bước không liên quan bị hỏi lại; thiết bị bị đổi trạng thái ngoài cuộc trò chuyện không gửi lệnh và không đổi kế hoạch giữ; hủy ngữ nghĩa chỉ rút kế hoạch đang giữ; sửa điều hòa qua cổng và không đưa giá trị bịa. Toàn bộ backend: 2290 đạt, 272 bỏ qua, 1 thất bại (kiểm thử đua đã nêu trên).

**Chưa hoàn thành trong 6C.3.** Lời sửa đa thiết bị bằng đại từ có nhiều kế hoạch, và lời sửa nhiều bước đồng thời (positive). Chưa cập nhật sổ quyết định và bốn báo cáo trung tâm. Chưa bắt đầu 6C.4 (trình duyệt) và 6C.5 (đánh giá có chỉ số).

## 22. Chốt checkpoint 6C.3: nhả lượt đã nhận, căn cứ theo giá trị và xác minh kế hoạch thay thế (2026-12-13)

**Vấn đề được phát hiện.** Bài kiểm thử đua `test_context_concurrency_6c` đỏ ngẫu nhiên, khoảng 1 trên 3 lần chạy, cả trên mã đã cam kết trước đó (3 trên 6 lần). Phân tích ba yêu cầu đồng thời cho thấy hai nguyên nhân tách biệt:

1. **Giả định sai trong kiểm thử.** Trợ giúp gửi yêu cầu khẳng định mọi phản hồi là HTTP 200. Hạn mức đồng thời theo tài khoản (`quota.concurrency`, ADR 0016, 19 và quota AI) được thiết kế để từ chối yêu cầu thứ hai khi yêu cầu thứ nhất còn đang chạy mô hình. Từ chối 429 là kết quả hợp lệ, không phải lỗi máy chủ. Kiểm thử đã phân loại nhầm kết quả hợp lệ thành lỗi. Hạn mức không được nới lỏng.
2. **Lỗ hổng khôi phục thật trong sản phẩm.** `_verified_context` nhận lượt (tiêu thụ revision một lần) trước khi lập kế hoạch. Nếu hạn mức từ chối trong lúc lập kế hoạch, phản hồi 429 được trả về nhưng revision đã bị tiêu thụ. Token cũ thành `CONTEXT_STALE` mãi mãi, và người dùng không có cách nào tiếp tục hội thoại. Không có lệnh nào được gửi, nên đây không phải lỗ hổng an toàn, nhưng là lỗi khôi phục đã được yêu cầu trong kế hoạch 6C.2 (mục 6: khôi phục an toàn khi revision đã tiêu thụ nhưng yêu cầu thất bại).

**Quyết định 22.1: nhả revision có điều kiện.** `ContextRevisionStore.release` khôi phục revision đã nhận chỉ khi hội thoại vẫn đúng một bước sau nó. Nếu một lượt hợp lệ sau đó đã vượt qua, việc nhả không làm gì. Route nhả lượt khi lập kế hoạch thất bại trước khi có kết quả: hạn mức từ chối, ledger hạn mức không sẵn sàng, yêu cầu quá lớn hoặc lỗi không mong đợi. Không có thiết bị, kế hoạch nào bị thay đổi trong các đường này, nên token được trả lại an toàn. Lỗi xảy ra sau khi đã có tác động lên vòng đời (ví dụ đăng ký kế hoạch thất bại sau khi kế hoạch cũ đã bị rút) vẫn giữ hành vi cũ và là giới hạn đã ghi nhận.

**Quyết định 22.2: căn cứ thay thế theo giá trị.** Phát hiện thứ hai là một mâu thuẫn nội bộ: lộ trình kiểm tra khóa thiết bị, còn bộ lập kế hoạch kiểm tra giá trị. Hệ quả: tuyến đường có thể rút kế hoạch cũ trong khi bộ lập kế hoạch đã từ chối căn cứ thay thế. Đã sửa như sau:

- Bộ lập kế hoạch nhận các bước của kế hoạch được tham chiếu kèm giá trị hiện tại, và cho kết quả căn cứ (`correction_grounded`) là nguồn duy nhất. Tuyến đường chỉ rút kế hoạch cũ khi có kết quả này.
- Căn cứ yêu cầu: các bước sửa phải đúng là tập bước của kế hoạch được tham chiếu, không thiếu, không thêm thiết bị ngoài; mọi bước không đổi giá trị so với kế hoạch cũ không cần số trong câu; mọi bước đổi giá trị phải có giá trị được viết trong yêu cầu.
- Một lời sửa có tham chiếu nhưng chưa căn cứ được không chạy như kế hoạch riêng: hệ thống hỏi lại và không rút kế hoạch cũ (`CORRECTION_UNGROUNDED`).
- Tuyến đường giữ quy tắc "nêu tên kế hoạch" (ADR 0016, 20) để giữ kế hoạch ở trạng thái `awaiting_replacement`, và chỉ dùng kết quả căn cứ để rút kế hoạch cũ. Hai quyết định tách bạch: giữ và hỏi cần tham chiếu; rút cần căn cứ đầy đủ.

**Kiểm thử thay đổi có chủ đích.** Ba kiểm thử được điều chỉnh, lý do được ghi tại chỗ:

- `test_a_failed_request_after_consumption_cannot_revive_the_offer` đổi thành `test_a_failed_request_releases_its_revision_and_a_newer_turn_still_supersedes_the_token`. Quy tắc cũ (token chết vĩnh viễn sau lỗi) bị thay bằng quy tắc khôi phục đã được phê duyệt. Bất biến an toàn được giữ: không lệnh nào được gửi, và một lượt mới hơn vẫn làm token cũ thành `CONTEXT_STALE`.
- `test_an_air_conditioner_vague_correction_is_held_...` chấp nhận một trong hai đường từ chối (`CORRECTION_UNGROUNDED` hoặc `ELIGIBILITY_BLOCKED`), và thêm khẳng định không có bước nào được đề xuất.
- `test_a_partial_...` và các kiểm thử giữ kế hoạch không đổi.

**Kiểm thử bổ sung.** Kiểm thử đơn vị cho `release` (lùi đúng một bước, không lùi khi đã có lượt sau). Hai kiểm thử khôi phục qua tuyến đường (hạn mức và ledger không sẵn sàng). Đột biến xác minh: khi tắt lệnh nhả, hai kiểm thử khôi phục đỏ; khi bật lại, xanh. Kiểm thử đua chạy 8 lần liên tiếp, 8 lần xanh. Đây là bằng chứng ổn định, không phải chứng minh tuyệt đối, vì kết quả đua phụ thuộc thời gian.

**Hai kịch bản chính có căn cứ.** Thay thế hai thiết bị bằng đại từ (`multi_device_pronoun`) và sửa nhiều bước khi cả hai bước đều được sửa (`multi_step_correction`) đều đi qua tuyến đường với bộ định tuyến bật, cho `needs_confirmation`, rút kế hoạch cũ chỉ sau khi kế hoạch mới được lưu, không gửi lệnh trước khi duyệt. Hai kịch bản phủ định: đổi trạng thái bật/tắt không có số (không căn cứ, kế hoạch cũ giữ nguyên), và kế hoạch thay thế làm mất bước của thiết bị khác (không căn cứ, kế hoạch cũ giữ nguyên).

**Kết quả kiểm thử.** Toàn bộ backend (`tests`): 2298 đạt, 272 bỏ qua, 0 thất bại, 0 lỗi, với thư mục tạm có thể ghi. Ruff check và format trên `src tests eval`: đạt. Kiểm thử tài liệu: 261 đạt. Sổ quyết định và các báo cáo trung tâm chưa được cập nhật cho checkpoint này tại thời điểm viết mục này; việc đó được thực hiện ở bước tài liệu tiếp theo.

**Giới hạn còn lại (không che giấu).**

- Căn cứ dựa vào mô hình khai báo `corrects` đúng. Chưa kiểm chứng với mô hình thật; mọi kết quả ở đây là từ nhà cung cấp kịch bản.
- Bước không đổi giá trị được coi là căn cứ vì giá trị đã có trong kế hoạch được tham chiếu. Nếu người dùng nói "tắt" mà mô hình lại trả giá trị cũ, kế hoạch thay thế vẫn phải được duyệt lại và người dùng sẽ thấy giá trị đó trước khi duyệt; đây là lớp bảo vệ còn lại.
- Lỗi sau khi đã có tác động vòng đời vẫn không nhả revision. Điều này chấp nhận được có chủ đích, và cần kiểm tra đa tiến trình sau này.
- Quy tắc nhả chỉ có hiệu lực trong một tiến trình. Kho revision chia sẻ và đa tiến trình, cùng với bảo đảm đồng thời trên PostgreSQL, vẫn là yêu cầu phát hành mở.
- Nhiều lượt đồng thời vẫn có thể bị từ chối bởi hạn mức; đây là hành vi đúng, không phải lỗi.

## 9. Kết quả

Đo ngày 2026-12-13 trên mã sau commit `52e9320` cộng thay đổi của Phase 6C (chưa commit tại thời điểm đo).

| Kiểm chứng | Kết quả |
|---|---|
| Kiểm thử ngữ cảnh đa lượt (`test_context_working_memory_6c.py`) | 15/15 đạt |
| Bộ đánh giá đa lượt 1.0.0 (`test_context_eval_6c.py`) | 18/18 kiểm tra đạt, 0 lỗi an toàn |
| Backend đầy đủ (`pytest tests`, thư mục tạm ghi được) | 2184 đạt, 272 bỏ qua, 0 thất bại, 0 lỗi |
| Tài liệu | 261 đạt |
| Ruff check, format | sạch |
| Vitest, TypeScript, build | 619/619, không lỗi, thành công |
| Đánh giá semantic Oracle 1.0.5 | 118/118 |
| Đánh giá adversarial | 7/7 |
| Kiểm soát lập kế hoạch | 61/61 theo chính sách hiện tại; 55/61 theo kỳ vọng lịch sử |
| Định tuyến | 34/34 theo chính sách hiện tại; 26/34 theo kỳ vọng lịch sử |
| Hội thoại mô phỏng | 57/57 |

Số liệu backend tăng 18 so với 2166: 15 kiểm thử ngữ cảnh, 1 kiểm thử bộ đánh giá, và 2 kiểm thử chưa truy được nguồn.

Các số liệu Oracle, adversarial, định tuyến và hội thoại không thay đổi so với mốc trước, nên không có hồi quy đo được. Đây là kiểm tra đường xử lý, không phải độ chính xác của mô hình thật.

**Không chạy:** kiểm thử trình duyệt đa lượt. Đây là yêu cầu chưa hoàn thành.

## 23. Đóng checkpoint 6C.3, đánh giá 6C.4 và 6C.5, đánh giá chấp nhận cục bộ (2026-12-13)

**Trạng thái.** Mục 9 phía trên là kết quả đo trước các checkpoint này và được giữ nguyên. Mục này thay thế nó. Chi tiết số liệu và bằng chứng nằm ở `docs/06_ai_engineering/PHASE_6C_EVALUATION_REPORT.md`.

**Quyết định 23.1: đóng 6C.3.** Điều kiện đã duyệt được đáp ứng trong phạm vi kịch bản và tất định: sửa có căn cứ theo giá trị không cần gọi tên thiết bị; sửa một phần giữ bước không liên quan; kế hoạch không liên quan không bị rút; kế hoạch cũ không thực thi được sau khi đã thay thế; thay thế thất bại không khôi phục kế hoạch cũ. Hai kịch bản dương tính còn thiếu được thêm và đạt: đại từ cho nhiều thiết bị và sửa nhiều bước khi cả hai bước được sửa.

**Quyết định 23.2: lỗi đua là lỗi kiểm thử cộng một lỗ hổng thật của sản phẩm.** Giả định sai: trợ giúp kiểm thử khẳng định mọi phản hồi là HTTP 200, trong khi hạn mức đồng thời theo tài khoản từ chối yêu cầu thứ hai bằng 429. Đây là hành vi đúng và không bị nới lỏng. Lỗ hổng thật: revision được tiêu thụ trước khi lập kế hoạch, nên một lần từ chối do hạn mức để lại token không dùng lại được. Đã sửa bằng nhả có điều kiện (mục 22.1). Kiểm thử đua bây giờ khẳng định các bất biến an toàn: chỉ tối đa một yêu cầu được chấp nhận, không gửi lệnh, và token vẫn dùng được khi không có yêu cầu nào được chấp nhận.

**Quyết định 23.3: bộ đóng thế mô hình cho kịch bản trình duyệt.** Bộ đóng thế trong `tests/qa/model_path_double.py` được bổ sung hai kịch bản cố định (câu mơ hồ ban đầu và câu sửa đại từ), theo đúng mẫu đã có. Nó không phải mô hình ngôn ngữ, không được chọn bởi người dùng, và chỉ được cài bởi trình khởi chạy QA. Điều này không thêm khả năng sản phẩm nào.

**Quyết định 23.4: bộ đánh giá 1.2.0 và 1.2.1.** Lần chạy đầu 1.2.0 thất bại 9 kiểm tra vì hai kỳ vọng sai và một câu mở đầu không khớp kịch bản; lần chạy này được giữ làm bằng chứng và đánh dấu xfail nghiêm ngặt. Bộ 1.2.1 sửa các kỳ vọng sai, có ghi chú lý do trong tệp. Các kỳ vọng được viết lại sau khi thấy kết quả thất bại, nên 1.2.1 là bằng chứng hồi quy, không phải đánh giá trên ca giữ lại. Trạng thái `authored_unreviewed` được giữ nguyên.

**Quyết định 23.5: trạng thái kế hoạch đã lưu không phải là lỗi an toàn.** Một kỳ vọng trạng thái không khớp (ví dụ kế hoạch bị giữ thay vì bị từ chối) được báo là kiểm tra không đạt, không được tính là thực thi trái phép. Thực thi được đo riêng bằng kiểm tra lệnh, duyệt và chạy.

**Quyết định 23.6: chấp nhận cục bộ Phase 6C ở mức kịch bản và tất định.** Các điều kiện đã duyệt được đáp ứng với những ràng buộc sau:

- mọi kết quả đến từ nhà cung cấp kịch bản hoặc tất định; không có kết quả nào chứng minh mô hình ngôn ngữ thật;
- bộ 1.2.1 là bằng chứng hồi quy; mỗi khả năng hiện chỉ có một ca;
- trình duyệt chạy các kịch bản đã chọn; điều chỉnh tham số, chuyển đích, tham chiếu mơ hồ, hết hạn, phản hồi trễ và AI-CTX-01 đầy đủ được kiểm chứng ở mức route;
- các yêu cầu phát hành vẫn mở: nhà cung cấp mô hình thật, bộ giữ lại được người độc lập duyệt, PostgreSQL migration 0011 và 0012, đồng thời PostgreSQL, nhiều tiến trình, khoảng cách xác thực căn cứ và cổng gateway, thay đổi trạng thái thiết bị bên ngoài trong lúc thực thi, và phần cứng vật lý.

**Kết quả kiểm chứng (2026-12-13, mã `af9497d` cộng `6f52881`, bộ đánh giá và bằng chứng ở `a8cfb22` và các commit sau):**

| Kiểm chứng | Kết quả |
|---|---|
| Kiểm thử ngữ cảnh, đồng thời, tích hợp, bộ đóng thế (8 tệp) | 68 đạt, 1 xfail có chủ đích |
| Bộ đánh giá ngữ cảnh 1.0.0 / 1.1.0 / 1.2.0 (lịch sử) / 1.2.1 | 18/18 / 12/12 / 40/49 / 49/49 |
| Trình duyệt đa lượt (run3) | 28/28 |
| Trình duyệt sửa đại từ qua đường mô hình (correction-run1) | 18/18 |
| Trình duyệt mô hình hiện có (6B) | 29/29 |
| Trình duyệt xác nhận tất định (run3, cấu hình mặc định) | 15/15 |
| Backend đầy đủ (log `c519_full_backend_final.log`) | 2301 đạt, 272 bỏ qua, 1 xfail, 0 thất bại |
| Kiểm soát lập kế hoạch tất định | 61/61 hiện hành; 55/61 lịch sử |
| Định tuyến | 34/34 hiện hành; 26/34 lịch sử |
| Hội thoại mô phỏng | 57/57 |
| Oracle 1.0.5 | 118/118; 0 vi phạm an toàn |
| Adversarial 1.0.5 | 7/7 |

**Giới hạn và sự cố ghi nhận.** Lần chạy Oracle đầu tiên dùng bộ 1.0.1 vì mặc định của trình chạy; kết quả không được tính và được giữ có nhãn. Lần chạy trình duyệt xác nhận tất định thất bại hai lần do máy chủ đang chạy bộ đóng thế và bật gọi công cụ; đó là cấu hình kiểm thử, không phải lỗi sản phẩm. Các thư mục bằng chứng đó được giữ nguyên.
