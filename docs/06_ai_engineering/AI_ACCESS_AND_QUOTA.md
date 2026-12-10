# Quyền truy cập và hạn mức AI (V5.0.2)

> **Tóm tắt.** V5.0.2 chuẩn bị cho việc bật Gemini thật trên bản demo công khai trên Render. Nhánh này **không bật AI trên Render** và không gọi API AI thật. Mỗi lần gọi nhà cung cấp AI phải được giữ chỗ trước trong một sổ hạn mức lưu trên PostgreSQL. Sổ kiểm tra cùng lúc ngân sách toàn hệ thống, ngân sách theo nhóm (tài khoản riêng và phiên dùng thử) và giới hạn cho từng khách dùng thử. Lần gọi lỗi vẫn bị tính. Nếu không đọc hoặc ghi được sổ thì không có lần gọi nào được gửi. Phiên dùng thử được lập, duyệt và chạy kế hoạch AI, nhưng chỉ trong ngôi nhà mà máy chủ đã xác minh là chỉ có thiết bị giả lập, chỉ với kế hoạch do chính phiên đó tạo, và không bao giờ với bước cần chủ nhà xác nhận. Tài khoản riêng dùng một ngôi nhà giả lập riêng, nên tài khoản demo không thấy dữ liệu của nó.

| Hạng mục | Trạng thái | Bằng chứng |
|---|---|---|
| Sổ hạn mức, giới hạn, cửa sổ thời gian | Đã triển khai, đã kiểm thử (bộ nhớ và PostgreSQL 18 cô lập) | `tests/unit/test_ai_quota.py`, `tests/integration/test_ai_quota_pg.py` |
| Phạm vi AI cho phiên dùng thử | Đã triển khai, đã kiểm thử trên PostgreSQL | `test_ai_quota_pg.py` |
| Mục hạn mức trên bảng quản trị và trợ lý AI | Đã triển khai, đã kiểm thử đơn vị và chụp ảnh | `QuotaPanel.test.tsx`, `assistantQuota.test.ts`, [ảnh](../08_quality_assurance/assets/ai-quota/) |
| Bật Gemini thật trên Render | **Chưa làm** (ngoài phạm vi nhánh này) | Không có |
| Gọi Gemini thật dưới hạn mức | **Chưa kiểm** | Không có |

## 1. Vì sao cần

Gói miễn phí của Google AI Studio cho mô hình `gemini-3.5-flash-lite` có ba giới hạn. Chủ dự án đã xác nhận các con số này; chúng áp dụng chung cho mọi ứng dụng dùng cùng dự án Google và có thể thay đổi:

| Giới hạn của Google | Giá trị |
|---|---|
| Yêu cầu mỗi phút (RPM) | 15 |
| Token mỗi phút (TPM) | 250.000 |
| Yêu cầu mỗi ngày (RPD) | 500 |

Bản demo công khai ai cũng mở được. Nếu không có hạn mức, một người có thể dùng hết ngân sách cả ngày chỉ trong vài phút, kể cả phần ngân sách mà chủ dự án cần cho tài khoản riêng. Ví dụ: một khách bấm "Gửi" liên tục, hoặc đăng nhập lại nhiều lần để lấy phiên mới. Hạn mức chặn những trường hợp đó **trước khi** yêu cầu rời máy chủ.

## 2. Chính sách hạn mức

### 2.1. Giá trị mặc định

| Giới hạn | Mặc định | Biến môi trường | Phạm vi |
|---|---|---|---|
| Toàn hệ thống mỗi ngày | 400 | `SMARTHOME_AI_QUOTA_GLOBAL_DAILY` | Mọi lần gọi |
| Toàn hệ thống mỗi phút (cửa sổ trượt 60 giây) | 10 | `SMARTHOME_AI_QUOTA_GLOBAL_PER_MINUTE` | Mọi lần gọi |
| Tài khoản riêng mỗi ngày | 200 | `SMARTHOME_AI_QUOTA_PRIVATE_DAILY` | Nhóm `private` |
| Phiên dùng thử mỗi ngày | 200 | `SMARTHOME_AI_QUOTA_DEMO_DAILY` | Nhóm `demo` |
| Mỗi khách dùng thử mỗi ngày | 10 | `SMARTHOME_AI_QUOTA_DEMO_VISITOR_DAILY` | Phiên, và riêng từng mạng |
| Mỗi khách dùng thử mỗi phút | 3 | `SMARTHOME_AI_QUOTA_DEMO_VISITOR_PER_MINUTE` | Phiên, và riêng từng mạng |
| Số lần gọi cùng lúc | 1 | `SMARTHOME_AI_QUOTA_CONCURRENCY` | Mỗi tài khoản riêng, mỗi phiên dùng thử, mỗi mạng dùng thử |
| Token ước tính mỗi phút | 200.000 | `SMARTHOME_AI_QUOTA_TOKENS_PER_MINUTE` | Mọi lần gọi |
| Kích thước yêu cầu tối đa | 40.000 ký tự | `SMARTHOME_AI_MAX_PROMPT_CHARS` | Mỗi lần gọi |
| Phần để dành ngoài ứng dụng | 100/ngày | `SMARTHOME_AI_QUOTA_RESERVED_DAILY` | Không cấp cho ứng dụng |
| Giới hạn của Google | 500/ngày, 15/phút, 250.000 token/phút | `SMARTHOME_AI_PROVIDER_*` | Dùng để kiểm cấu hình |

Ứng dụng từ chối khởi động (`ConfigError`) khi cấu hình vượt giới hạn của Google: ngân sách ngày cộng phần để dành lớn hơn 500, ngân sách phút lớn hơn 15, ngân sách token lớn hơn 250.000, ngân sách một nhóm lớn hơn ngân sách toàn hệ thống, hoặc hạn mức một khách lớn hơn ngân sách nhóm dùng thử. Như vậy một lỗi gõ cấu hình không thể vô tình cho phép vượt giới hạn của Google.

### 2.2. Cửa sổ thời gian và giờ đặt lại của Google

- **Ngày hạn mức** là ngày theo lịch ở múi giờ `America/Los_Angeles` (giờ Thái Bình Dương). Theo tài liệu của Google, hạn mức ngày của Gemini API được đặt lại lúc nửa đêm giờ Thái Bình Dương. Ở Việt Nam, mốc này là 15:00 khi đang giờ chuẩn và 14:00 khi đang giờ mùa hè. Ứng dụng xử lý giờ mùa hè bằng cơ sở dữ liệu múi giờ IANA (kiểm thử `test_provider_day_follows_daylight_saving_time`). Nếu Google đổi giờ đặt lại, chỉ cần đổi `SMARTHOME_AI_QUOTA_TIMEZONE`.
- **Phút** là 60 giây gần nhất (cửa sổ trượt). Một lần gọi được tính trong đúng 60 giây; hết thời gian chờ được báo là có thể gọi lại ngay. Google có thể đếm phút theo cách khác, nên ngân sách phút của ứng dụng (10) để biên an toàn so với 15.

### 2.3. Thứ tự kiểm tra và cách giữ chỗ

```mermaid
flowchart TD
    A["POST /plans"] --> B{"AI đang bật?"}
    B -- "Không" --> Z["Trả llm_unavailable, không giữ chỗ"]
    B -- "Có" --> C{"Yêu cầu quá dài?"}
    C -- "Có" --> R413["413 AI_REQUEST_TOO_LARGE, không giữ chỗ"]
    C -- "Không" --> D["Giữ chỗ trong một giao dịch PostgreSQL có khóa"]
    D --> E{"Còn hạn mức?"}
    E -- "Không" --> R429["Cộng bộ đếm từ chối, trả 429 kèm Retry-After"]
    E -- "Có" --> F["Ghi lần gọi in_flight"]
    F --> G["Gọi nhà cung cấp đúng một lần"]
    G --> H["Ghi completed và số token nhà cung cấp báo"]
    D -. "Sổ lỗi" .-> R503["503 AI_QUOTA_UNAVAILABLE, không gọi"]
```

Thứ tự kiểm tra: số lần gọi cùng lúc, giới hạn phút của khách, giới hạn phút của mạng, giới hạn ngày của khách, giới hạn ngày của mạng, ngân sách ngày của nhóm, giới hạn phút toàn hệ thống, giới hạn ngày toàn hệ thống, rồi ngân sách token phút. Mọi giới hạn đều phải còn chỗ; thứ tự chỉ quyết định thông báo nào được hiện.

**Tính nguyên tử.** Giao dịch giữ chỗ lấy khóa `pg_advisory_xact_lock` trước khi đọc các dòng của ngày, nên hai yêu cầu đồng thời, kể cả từ hai phiên bản ứng dụng trong lúc chuyển giao không gián đoạn, được kiểm lần lượt. Kiểm thử `test_concurrent_reservations_from_two_instances_never_exceed_the_limit` gửi 12 yêu cầu đồng thời qua hai kết nối với giới hạn 4: đúng 4 được nhận, 8 bị từ chối.

**Mỗi lần gọi đều tính, kể cả lần thử lại.** Lớp `BudgetedProvider` bọc nhà cung cấp cho từng yêu cầu. Mỗi lần gọi phải có một lần giữ chỗ riêng. Lần gọi thứ hai trong cùng yêu cầu bị chặn (`UnbudgetedCallError`) và không được gửi. Hiện ứng dụng không tự thử lại; nếu sau này thêm thử lại, mỗi lần thử sẽ tự giữ chỗ và bị tính.

**Lỗi đóng (fail closed).** Nếu sổ hạn mức không dùng được (mất kết nối, lỗi truy vấn), yêu cầu nhận 503 và nhà cung cấp không được gọi.

### 2.4. Chống lạm dụng bản demo công khai

| Lớp kiểm soát | Lấy từ đâu | Chặn điều gì |
|---|---|---|
| Phiên phía máy chủ | Phiên đăng nhập trong CSDL, không phải dữ liệu máy khách gửi | Một khách gửi quá 10 lần/ngày hoặc 3 lần/phút |
| Mạng (IP đáng tin) | Địa chỉ kết nối; `X-Forwarded-For` chỉ được đọc từ proxy trong `SMARTHOME_TRUSTED_PROXY_IPS` | Đăng nhập lại để lấy phiên mới (kiểm thử `test_demo_visitor_quota_holds_across_new_sign_ins`) |
| Ngân sách nhóm dùng thử | Sổ hạn mức | Nhiều khách cùng dùng hết ngân sách của tài khoản riêng |
| Ngân sách toàn hệ thống và phần để dành | Sổ hạn mức | Vượt giới hạn của Google |
| Giới hạn đăng nhập demo (có từ trước) | `SMARTHOME_DEMO_LOGIN_MAX_PER_IP` | Tạo phiên hàng loạt |

Địa chỉ IP và mã phiên không được lưu dạng thô. Sổ chỉ lưu bản băm HMAC-SHA256 (cắt còn 32 ký tự hex) với khóa `SMARTHOME_AI_QUOTA_KEY`. Khi không xác định được địa chỉ, mọi yêu cầu đó dùng chung một nhóm "unknown". Nhờ vậy việc ẩn địa chỉ không giúp vượt giới hạn mạng.

**Giới hạn đã biết.** Trên Render, nếu chưa khai báo `SMARTHOME_TRUSTED_PROXY_IPS`, máy chủ chỉ thấy địa chỉ của proxy Render. Khi đó mọi khách dùng chung một "mạng", và cả bản demo chỉ có 10 lần gọi mỗi ngày. Cách này chặt hơn cần thiết, nhưng an toàn. Nhiều người sau cùng một NAT (ví dụ cùng mạng trường học) cũng dùng chung giới hạn mạng.

### 2.5. Thông báo cho người dùng

| Mã | HTTP | Ý nghĩa | Ví dụ thông báo |
|---|---|---|---|
| `AI_QUOTA_EXCEEDED` | 429, có `Retry-After` và `retry_after_s` | Một giới hạn đã hết | "Bạn đã dùng hết lượt AI dùng thử của hôm nay. Thử lại sau khoảng 11 giờ." |
| `AI_QUOTA_UNAVAILABLE` | 503 | Không đọc được sổ hạn mức | "Không kiểm tra được hạn mức AI, nên chưa gửi yêu cầu. Thử lại sau." |
| `AI_REQUEST_TOO_LARGE` | 413 | Yêu cầu vượt giới hạn kích thước | "Dữ liệu gửi cho AI quá lớn. Hãy rút gọn yêu cầu." |

Trường `scope` cho biết giới hạn nào đã hết (`visitor_day`, `pool_day`, `global_minute`...). Yêu cầu bị từ chối không tạo bản ghi tương tác AI, vì không có lần gọi nhà cung cấp nào.

## 3. Quyền truy cập

| Người gọi | Lập kế hoạch AI | Duyệt và chạy | Xem hạn mức của mình | Xem mục hạn mức trên bảng quản trị |
|---|---|---|---|---|
| Chủ nhà, tài khoản riêng | Có (nhóm `private`) | Có, như trước | Có | Có: toàn hệ thống và cả hai nhóm |
| Thành viên, tài khoản riêng | Có (nhóm `private`) | Có, trừ bước cần chủ nhà | Có | Không (403) |
| Chủ nhà demo | Có, nhà chỉ có thiết bị giả lập (nhóm `demo`) | Có, chỉ kế hoạch của khách mình (cùng nhóm khách); bước nhạy cảm do chính chủ nhà demo xác nhận (V5.0.4) | Có | Có, chỉ nhóm `demo` |
| Thành viên demo | Như chủ nhà demo | Như chủ nhà demo; bước nhạy cảm chờ chủ nhà cùng khách xác nhận | Có | Không (403) |
| Khách (riêng hoặc demo) | Không (403) | Không | Không (403) | Không (403) |

Danh tính lấy hoàn toàn từ máy chủ. Phiên dùng thử được nhận ra qua email của phiên trong CSDL (`is_demo_identity`); vai trò lấy từ bảng thành viên ở mỗi yêu cầu. Máy khách không gửi được thông tin nào làm thay đổi các quyết định này.

### 3.1. Thực thi an toàn cho phiên dùng thử

- `refuse_demo_session` vẫn giữ nguyên cho mọi thao tác ghi khác: thêm hoặc xóa thành viên, đổi hành vi bộ giả lập, đổi mật khẩu, cảnh (kiểm thử `test_other_demo_writes_stay_refused`).
- Ngoại lệ hẹp `_allow_demo_simulator_only` chỉ áp dụng cho bốn thao tác: lập, duyệt, từ chối và chạy kế hoạch. Ngoại lệ chỉ có hiệu lực khi `home_is_simulator_only` đúng. Hàm này không tin cờ `simulated` của nhà: mọi thiết bị phải đi qua một bộ giả lập đang chạy. Nhà có cổng Home Assistant không bao giờ đạt (kiểm thử `test_demo_ai_is_refused_when_the_home_is_not_simulator_only`).
- **Gắn kế hoạch với khách, không với phiên.** Tài khoản demo dùng chung cho mọi khách, nên kế hoạch do phiên demo tạo lưu `session_binding` (SHA-256, cột trong migration 0007). Từ V5.0.4, giá trị này là *nhóm khách* (xem [ADR 0012](../03_architecture/adr/0012-demo-visitor-group.md)): mã nhóm ngẫu nhiên nằm trong cookie `smarthome_demo_group`, giữ nguyên khi đăng xuất và đổi vai trò. Chủ nhà và thành viên demo của cùng một trình duyệt nhìn thấy nhau; khách khác không thấy và không duyệt được (kiểm thử `test_unrelated_visitor_cannot_see_or_decide_another_visitors_request`). Giá trị này không xuất hiện trong phản hồi API và không nằm trong digest.
- **Bước nhạy cảm (V5.0.4).** Chủ nhà demo duyệt và tự xác nhận bước nhạy cảm của kế hoạch của mình, giống chủ nhà riêng (kiểm thử `test_demo_owner_confirms_its_own_sensitive_plan_step`, `test_required_example_is_a_three_device_plan_with_owner_confirmation`). Thành viên demo gửi yêu cầu, chủ nhà cùng khách duyệt hoặc từ chối trong trung tâm Phê duyệt. Lệnh và kế hoạch được gắn với nhóm khách; khách khác nhận `404`, không biết lệnh có tồn tại. Phiên demo không bao giờ thay đổi thành viên, hành vi bộ giả lập hay mật khẩu.
- Mọi bảo vệ cũ vẫn giữ: digest khi duyệt, hết hạn, chạy đúng một lần, kiểm lại chính sách ngay trước khi chạy, và thực thi qua `ControlService` có xác minh. Mô hình AI chỉ đề xuất; nó không bao giờ gọi thiết bị.

**Giới hạn về cô lập.** Mọi khách dùng thử cùng điều khiển **một** nhà giả lập. Khi một khách bật đèn, khách khác cũng thấy đèn bật. Lịch sử lệnh của nhà demo cũng dùng chung. Gắn phiên chỉ ngăn người khác duyệt hoặc chạy kế hoạch của bạn, không tạo ra nhà riêng cho từng khách.

## 4. Cấp tài khoản riêng

Tài khoản riêng phải ở trong một ngôi nhà riêng. Nếu đặt nó vào nhà demo, bản ghi AI của nó sẽ hiện trên bảng quản trị của chủ nhà demo.

```mermaid
sequenceDiagram
    participant Op as Người vận hành
    participant DB as PostgreSQL
    participant App as Ứng dụng
    Op->>App: Tạm dừng dịch vụ (giải phóng khóa phiên bản)
    Op->>DB: python -m smarthome.persistence seed-private-home --home home-rieng --name "Nhà riêng"
    Op->>DB: python -m smarthome.auth create-owner --home home-rieng --email ... --name ...
    Note over Op,DB: Mật khẩu nhập ở lời nhắc ẩn, không qua tham số dòng lệnh
    Op->>App: Khởi động lại, nhà mới được nạp
```

1. Sao lưu CSDL theo [quy trình sao lưu](../10_devops/DATABASE_BACKUP_RECOVERY.md).
2. Tạm dừng dịch vụ. Lệnh tạo nhà cần khóa phiên bản (instance lock), giống `seed-demo`.
3. Chạy `python -m smarthome.persistence seed-private-home --home <mã-nhà> --name <tên>`. Lệnh tạo một nhà chỉ có thiết bị giả lập, không có thành viên, không đụng tới nhà demo. Mã nhà phải có dạng `home-...` và khác `home-demo`.
4. Chạy `python -m smarthome.auth create-owner --home <mã-nhà> --email <email> --name <tên>`. Mật khẩu được nhập qua lời nhắc ẩn hoặc `--password-stdin`; lệnh từ chối mật khẩu truyền bằng tham số. Email không được dùng đuôi `@demo.invalid` của tài khoản demo.
5. Khởi động lại dịch vụ, rồi đăng nhập bằng biểu mẫu thường (không phải nút dùng thử).

Không ghi email hay mật khẩu vào kho mã, nhật ký, ảnh chụp hay tài liệu. Kiểm thử `test_private_owner_uses_ai_in_a_home_demo_accounts_never_see` đi đúng quy trình này: nhà riêng đã tồn tại thì lệnh báo `exists`; tài khoản demo nhận 404 với mọi đường dẫn của nhà riêng; bảng quản trị demo không thấy lần gọi của tài khoản riêng.

## 5. Định nghĩa chỉ số

### 5.1. Mục "Hạn mức AI hôm nay" (`GET /ai-quota/summary`, chỉ chủ nhà)

| Chỉ số | Định nghĩa |
|---|---|
| Lượt gọi hôm nay (hệ thống) | Số dòng ở trạng thái `in_flight` hoặc `completed` có `quota_day` là ngày hiện tại. Chỉ chủ nhà tài khoản riêng thấy |
| Lượt gọi 60 giây | Số dòng được tính có `created_at` trong 60 giây gần nhất |
| Token 60 giây | Tổng token của các dòng đó: số token nhà cung cấp báo nếu có đủ cả token vào và ra, nếu không thì số ước tính đã giữ chỗ |
| Đã gọi / còn lại theo nhóm | Số dòng được tính của nhóm trong ngày, so với ngân sách nhóm |
| Bị từ chối | Tổng bộ đếm `ai_quota_denials` của nhóm trong ngày, chia theo giới hạn |
| Token báo cáo (vào/ra) | Tổng `input_tokens` và `output_tokens` của các lần gọi `completed` có đủ cả hai số |
| Độ phủ token | Số lần gọi `completed` có đủ hai số, chia cho số lần gọi `completed`. "Chưa có dữ liệu" khi chưa có lần gọi |
| Token ước tính đã giữ chỗ | `ceil(số ký tự yêu cầu / 2) + 1024` cho mỗi lần gọi. Dùng để chặn trước, không phải số liệu của Google |
| Lần gọi nhà cung cấp hôm nay | Số dòng `completed` cộng `in_flight` trong các nhóm người xem được thấy |

Chủ nhà demo chỉ nhận nhóm `demo`: không có số liệu hệ thống (vì gồm cả lượt gọi riêng), không có nhóm `private`, không có bộ đếm từ chối của nhóm `private` (kiểm thử `test_demo_owner_summary_never_shows_private_usage`).

### 5.2. Trợ lý AI (`GET /ai-quota`, thành viên và chủ nhà)

`today.remaining` là giá trị nhỏ nhất trong mọi giới hạn sẽ áp dụng cho yêu cầu kế tiếp của người gọi: giới hạn khách hoặc mạng, ngân sách nhóm, ngân sách hệ thống. Vì vậy nó có thể nhỏ hơn `limit - used`. Khi AI tắt, `remaining` bằng 0 và trợ lý ghi "AI đang tắt".

### 5.3. Sửa giới hạn còn lại của V5.0.1

| Giới hạn của V5.0.1 | Cách xử lý trong V5.0.2 |
|---|---|
| P50/P95 tính cả yêu cầu khi AI tắt (gần 0 ms) | Thêm `provider_p50_latency_ms` và `provider_p95_latency_ms`, chỉ tính các bản ghi chứng minh có gọi nhà cung cấp; bỏ qua bản ghi AI tắt và bản ghi không đủ bằng chứng. P50/P95 cũ giữ nguyên, nay ghi rõ là độ trễ toàn ứng dụng. P50/P95 theo mô hình cũng chỉ tính lần gọi |
| Quy tắc phân loại có hai bản (máy chủ và giao diện) | Mỗi bản ghi trong API có trường `outcome` do máy chủ tính (`computed_field`). Giao diện đọc trường này; hàm phân loại ở giao diện đã bị xóa |
| Độ phủ token chia cho mọi bản ghi | Chỉ chia cho lần gọi có câu trả lời (`planned`, `policy_rejected`, `no_plan`, `invalid_output`); lần gọi lỗi và AI tắt không thể có số token |

Độ trễ khi gọi nhà cung cấp vẫn là thời gian của **cả yêu cầu lập kế hoạch** đối với các bản ghi đó, không phải riêng lần gọi mạng: sổ bản ghi chưa có bộ đếm giờ riêng cho nhà cung cấp. Bản ghi cũ không bị sửa; bản ghi thiếu bằng chứng vẫn là `unknown`.

## 6. Vòng đời dữ liệu của sổ hạn mức

| Dữ liệu | Nội dung | Không chứa | Giữ bao lâu |
|---|---|---|---|
| `ai_quota_attempts` | Mã, thời điểm, ngày hạn mức, nhóm, bản băm khách và mạng, trạng thái, token ước tính, token nhà cung cấp báo | Nội dung yêu cầu, phản hồi, IP thô, mã phiên, email, khóa API | 30 ngày (`SMARTHOME_AI_QUOTA_RETENTION_DAYS`), xóa bằng `python -m smarthome.persistence purge` |
| `ai_quota_denials` | Ngày, nhóm, giới hạn, số lần | Mọi thông tin về người gửi | Cùng thời hạn |
| `plans.session_binding` | SHA-256 của mã phiên demo | Mã phiên thô | Theo kế hoạch |

Số dòng của sổ bị giới hạn bởi ngân sách ngày, khoảng 400 dòng mỗi ngày. Yêu cầu bị từ chối chỉ tăng một bộ đếm, nên một đợt gửi ồ ạt không làm bảng phình ra. Việc xóa định kỳ vẫn **thủ công**: không có lịch tự động.

## 7. Cấu hình Render an toàn (khi được duyệt bật AI)

Nhánh này không đổi cấu hình Render. Khi chủ dự án quyết định bật AI, người vận hành làm theo thứ tự sau:

1. Triển khai bản có migration 0007. Ứng dụng tự nâng lược đồ khi khởi động; kiểm tra nhật ký có `applied=[7]` hoặc lược đồ đã ở mức 7.
2. Đặt `SMARTHOME_AI_QUOTA_KEY`: một chuỗi ngẫu nhiên tối thiểu 32 ký tự, đặt trong Render dưới dạng secret, không ghi vào `render.yaml`.
3. Khai báo `SMARTHOME_TRUSTED_PROXY_IPS` bằng dải địa chỉ proxy thật của Render (xem [ghi chú WebSocket](../10_devops/PUBLIC_DEMO_RENDER.md#5-giới-hạn-đã-biết)). Không dùng `*`.
4. Giữ các giá trị hạn mức mặc định, hoặc giảm thêm. Không đặt cao hơn giới hạn của Google.
5. Cuối cùng mới đặt `SMARTHOME_LLM_PROVIDER=gemini`, `SMARTHOME_LLM_MODEL=gemini-3.5-flash-lite` và `SMARTHOME_LLM_API_KEY` dưới dạng secret. Kiểm tra cả nhóm biến môi trường (environment group) liên kết với dịch vụ.

Nếu bật AI ở môi trường không phải local/test mà thiếu `SMARTHOME_AI_QUOTA_KEY`, ứng dụng từ chối khởi động.

### 7.1. Công tắc tắt khẩn cấp

> **Đính chính (2026-12-09).** Bản trước ghi rằng chỉ cần đặt `SMARTHOME_AI_QUOTA_DEMO_DAILY=0` để tắt AI cho phiên dùng thử. Cấu hình đó bị từ chối khi khởi động (`ConfigError`), vì hạn mức mỗi khách (mặc định 10) lớn hơn ngân sách nhóm dùng thử (0). Trên Render, bản mới không khởi động được, còn bản cũ vẫn chạy với AI bật. Phải đặt **cả hai** biến như bảng dưới.

| Cách | Hiệu lực | Ghi chú |
|---|---|---|
| Thu hồi khóa API Gemini trong Google AI Studio | **Ngay lập tức**, phía Google | Cách duy nhất có hiệu lực tức thời. Dùng khi nghi lộ khóa hoặc thấy lạm dụng đang diễn ra. Mọi lần gọi sau đó thất bại và được ghi là `provider_failure`, vẫn bị tính vào hạn mức. Muốn bật lại phải tạo khóa mới và đặt lại `SMARTHOME_LLM_API_KEY` |
| Đặt `SMARTHOME_LLM_PROVIDER=none`, hoặc xóa `SMARTHOME_LLM_API_KEY` | Khi bản triển khai mới đã tiếp quản | Cách chính để tắt hẳn. Trợ lý báo "AI chưa bật"; không còn lần gọi nào |
| Đặt **cả** `SMARTHOME_AI_QUOTA_DEMO_DAILY=0` **và** `SMARTHOME_AI_QUOTA_DEMO_VISITOR_DAILY=0` | Khi bản triển khai mới đã tiếp quản | Chỉ tắt AI cho phiên dùng thử; tài khoản riêng vẫn dùng được. Phiên dùng thử nhận 429 (hết lượt trong ngày) và không có lần gọi nào. Chỉ đặt biến thứ nhất thì ứng dụng không khởi động |

**Đổi biến môi trường không có hiệu lực ngay.** Trên Render, đổi biến môi trường tạo một bản triển khai mới. Bản mới chờ khóa phiên bản (`SMARTHOME_STANDBY_ON_LOCK`) trong khi bản cũ **vẫn phục vụ với cấu hình cũ**, nên vẫn có thể gọi AI, cho tới khi bản cũ dừng và bản mới tiếp quản, thường mất vài phút. Nếu cấu hình mới sai và bản mới không khởi động được, bản cũ tiếp tục chạy. Vì vậy:

1. Khi cần chặn ngay: thu hồi khóa trong Google AI Studio trước.
2. Sau đó đổi biến môi trường như trên để tắt hẳn.
3. Kiểm tra nhật ký triển khai có bản mới khởi động thành công, rồi mở trợ lý AI và xác nhận trạng thái "AI chưa bật" (hoặc 429 với phiên dùng thử).

## 8. Migration và khôi phục

Migration 0007 thêm hai bảng (`ai_quota_attempts`, `ai_quota_denials`) và một cột có thể rỗng (`plans.session_binding`). Migration 0001 đến 0006 không đổi; kiểm thử `test_frozen_migration_is_unchanged` khóa nội dung của 0006. Kiểm thử `test_migration_0007_downgrades_and_upgrades_cleanly` chạy 7 → 6 → 7 trên một CSDL cô lập.

- Ứng dụng chỉ chạy với lược đồ đúng bằng phiên bản mới nhất mà mã biết. Bản V5.0.1 (lược đồ 6) **không** khởi động được trên CSDL ở mức 7. **Không** khôi phục riêng ứng dụng khi CSDL đã ở mức 7.
- Muốn quay về V5.0.1: sao lưu trước, dừng dịch vụ, chạy `python -m smarthome.persistence downgrade --to 6 --confirm-data-loss`, rồi triển khai lại V5.0.1. Bước hạ cấp xóa sổ hạn mức và liên kết phiên của kế hoạch. Dữ liệu khác không bị đụng tới.
- Đây là thao tác phá hủy, cần chủ dự án duyệt rõ ràng trước khi chạy trên CSDL thật.

## 9. Quyền quyết định

| Quyết định | Người quyết định | Người thực hiện |
|---|---|---|
| Bật hay tắt AI thật trên Render; mở AI cho phiên dùng thử | Chủ dự án (Giám đốc) | DevOps |
| Thay đổi ngân sách và phần để dành | Chủ dự án | DevOps đổi biến môi trường; ứng dụng kiểm giới hạn khi khởi động |
| Cập nhật giới hạn của Google khi Google thay đổi | Chủ dự án xác nhận con số mới | DevOps đổi `SMARTHOME_AI_PROVIDER_*` |
| Cấp tài khoản riêng | Chủ dự án | Người vận hành, theo mục 4 |
| Bật công tắc tắt khẩn cấp | Bất kỳ người vận hành nào khi thấy lạm dụng hoặc nghi lộ khóa | Báo lại cho chủ dự án |

## 10. Rủi ro và giới hạn còn lại

- **Dự án Google dùng chung.** Ứng dụng chỉ biết những lần gọi do chính nó thực hiện. Ứng dụng khác dùng cùng dự án Google có thể tiêu phần hạn mức của Google mà sổ không thấy; phần để dành 100/ngày chỉ giảm nhẹ rủi ro này. Khi đó Google trả `rate_limited`, và yêu cầu được ghi nhận là `provider_failure`.
- **Ước tính token** (2 ký tự mỗi token, cộng 1024 token đầu ra) chỉ là cận an toàn, không phải phép đo. Số token Google báo được lưu riêng.
- **Hạn mức trên bộ nhớ** (khi không có CSDL) mất khi khởi động lại. Chế độ này chỉ dùng khi phát triển cục bộ.
- **Bảng quản trị** đọc sổ hạn mức của ứng dụng, không đọc bảng điều khiển của Google.
- **Chưa có phép đo với Gemini thật** dưới hạn mức. Mọi kiểm thử dùng bản giả tất định.
- Mọi chủ nhà tài khoản riêng đều thấy số liệu hệ thống. Hiện chỉ có một tài khoản riêng (người vận hành); nếu có thêm, cần xem lại quyền này.

Rủi ro mới ghi ở [sổ rủi ro AI](../09_security_and_governance/AI_RISK_REGISTER.md) (R-15 đến R-17); kiểm soát ghi ở [bằng chứng kiểm soát](../09_security_and_governance/AI_CONTROL_EVIDENCE.md) (C-18 đến C-20).

## 11. Bước tiếp theo

1. Chủ dự án xem xét và quyết định có bật AI trên Render không, theo mục 7.
2. Trước khi bật cho phiên dùng thử, khai báo `SMARTHOME_TRUSTED_PROXY_IPS` và kiểm lại giới hạn mạng.
3. Sau khi bật, chạy một phép thử có giám sát với vài lượt gọi thật để xác nhận số token và độ trễ.
