# Đề xuất kiến trúc Phase 6D: cá nhân hóa

**Ngày:** 2026-12-13. **Căn cứ:** `PHASE_6D_PERSONALIZATION_INVENTORY.md` (commit `5a44d7c`).
**Trạng thái:** **đề xuất, chờ duyệt.** Chưa thay đổi mã nguồn Phase 6D. Chỉ được triển khai lõi sau khi các quyết định ở mục 11 được duyệt.

## Tóm tắt điều hành

Đề xuất này đưa ra một Phase 6D lõi nhỏ và có thể kiểm chứng:

1. Người dùng tự đặt sở thích rõ ràng (ví dụ nhiệt độ điều hòa ưa thích), có thể xem, sửa, tắt và xóa.
2. Backend áp dụng sở thích đó **một cách tất định** để điền tham số còn thiếu trong đề xuất, trước khi kiểm tra quản trị. Mỗi giá trị đều ghi rõ nguồn.
3. Sở thích không bao giờ cấp quyền, không bao giờ bỏ qua xác nhận, và không bao giờ được coi là trạng thái thiết bị.

Đề xuất **không** đưa vào lõi: học hành vi tự động, gửi sở thích tới nhà cung cấp mô hình, và sở thích của cả hộ. Các phần này được xếp vào "tương lai" và phụ thuộc vào các yêu cầu phát hành mở (chính sách lưu giữ, quyền của chủ dữ liệu, thỏa thuận với nhà cung cấp AI).

Lý do giới hạn phạm vi: dữ liệu cá nhân dài hạn là rủi ro lớn nhất của cả dự án, còn chưa có cơ chế xóa và lưu giữ đầy đủ. Việc thu hẹp phạm vi là có chủ đích, không phải thiếu sót.

## 1. Phân loại yêu cầu

| Loại | Nội dung | Điều kiện |
|---|---|---|
| **Lõi Phase 6D** | Sở thích rõ ràng, áp dụng tất định, nguồn gốc, xem/sửa/xóa, đồng ý cho từng loại, cô lập người dùng và hộ, đánh giá cục bộ | Được triển khai sau khi duyệt đề xuất này |
| **Tương lai (chưa lên kế hoạch thực hiện)** | Học hành vi có đồng ý, gợi ý sở thích từ lịch sử, sở thích hộ do chủ nhà đặt, trình bày gợi ý theo thời gian | Cần ADR riêng và quyết định sau khi lõi ổn định |
| **Yêu cầu phát hành (mở, không chặn lõi)** | Chính sách lưu giữ cho `plans` và `auth_events`; quy trình quyền của chủ dữ liệu; thỏa thuận xử lý với nhà cung cấp AI (R-08); PostgreSQL migration và đồng thời; đánh giá với mô hình thật; bộ đánh giá độc lập | Phải hoàn tất trước khi phát hành, và trước khi gửi bất kỳ dữ liệu sở thích nào tới nhà cung cấp |

## 2. Nguyên tắc và cơ chế kiểm soát

| Nguyên tắc | Cơ chế kiểm soát |
|---|---|
| Yêu cầu hiện tại thắng sở thích đã lưu | Thứ tự ưu tiên ở mục 5; sở thích chỉ điền tham số **còn thiếu** |
| Sở thích suy luận không được trình bày như sự thật | Trường `source` và nhãn hiển thị; sở thích suy luận chỉ là gợi ý cho đến khi người dùng xác nhận |
| Sở thích không cấp quyền hay bỏ qua quản trị | Sở thích chỉ được áp dụng trên thiết bị actor đang được phép điều khiển; `check_proposal` và xác nhận không đổi |
| Không tự động hành động | Sở thích chỉ điền tham số trong đề xuất; mọi kế hoạch vẫn cần xác nhận theo chính sách hiện có |
| Trạng thái thiết bị từ backend | Sở thích không bao giờ là giá trị hiện tại của thiết bị; mọi so sánh đọc lại từ kho trạng thái |
| Cô lập người dùng và hộ | Khóa sở thích là `(home_id, subject_user_id)`; truy vấn luôn lọc theo cả hai |
| Người dùng xem, sửa, xóa được | API và giao diện quản lý (mục 7) |

## 3. Đơn vị dữ liệu: hợp đồng sở thích

Sở thích là một bản ghi có kiểu, không phải văn bản tự do.

```python
# Đề xuất, chưa triển khai. Tên và kiểu sẽ được chốt trong ADR.
class Preference:
    id: str                      # định danh bất biến
    home_id: str                 # cô lập theo hộ
    subject_user_id: str         # chủ sở hữu; chỉ người này được đọc, sửa, xóa
    key: PreferenceKey           # từ vựng đóng, ví dụ "climate.comfort_temperature_c"
    value: CommandValue          # kiểu theo capability; phải qua kiểm tra miền giá trị
    source: Literal["explicit", "inferred"]
    provenance_interaction_id: str | None   # liên kết tới AiInteraction nếu có
    confidence: float | None     # chỉ với inferred; không dùng cho explicit
    status: Literal["active", "disabled", "superseded", "deleted"]
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None  # theo chính sách lưu giữ (mục 8)
    version: int                 # tăng khi sửa; kế hoạch lưu version đã dùng
```

Quy tắc hợp đồng:

- `key` thuộc **từ vựng đóng** gắn với capability đã đăng ký (ví dụ nhiệt độ mục tiêu của điều hòa). Không có khóa tự do.
- **Không được lưu** sở thích cho khóa, cửa, hoặc bất kỳ capability nhạy cảm nào theo chính sách thiết bị (ví dụ mở khóa). Những thứ này luôn cần xác nhận riêng, không bao giờ được điền từ sở thích.
- `confidence` không được dùng như bằng chứng đúng đắn; nó chỉ để sắp xếp gợi ý.
- Bản ghi `deleted` chỉ giữ mã, khóa và thời điểm xóa (không giữ giá trị), để chứng minh đã xóa.

## 4. Thu thập sở thích

**Rõ ràng (lõi).** Người dùng nói hoặc chọn trong giao diện, ví dụ "Tôi thích điều hòa phòng ngủ 24 độ". Hệ thống:

1. Kiểm tra key thuộc từ vựng, giá trị nằm trong miền thiết bị, và người dùng có quyền điều khiển thiết bị.
2. Hiển thị một thẻ xác nhận: "Lưu: điều hòa phòng ngủ, 24 °C, chỉ cho bạn. Dùng khi tôi điền thiết lập còn thiếu." Chỉ lưu sau khi người dùng xác nhận.
3. Ghi sự kiện đồng ý (xem mục 8).

**Suy luận từ hành vi (tương lai).** Không có trong lõi. Khi được duyệt, sẽ đi theo đường: quan sát có đồng ý, ngưỡng bằng chứng tối thiểu, gợi ý hiển thị, và chỉ thành sở thích khi người dùng chấp nhận. Lúc đó nó trở thành sở thích `explicit` theo lựa chọn của người dùng.

## 5. Thứ tự ưu tiên khi xung đột

| Thứ tự | Nguồn | Có áp dụng tự động? | Ghi chú |
|---|---|---|---|
| 1 | Yêu cầu hiện tại trong lượt | Có (đây là ý định) | Luôn thắng; sở thích không ghi đè |
| 2 | Kế hoạch đang chờ đã xác nhận | Không thay đổi | Sở thích sau đó không sửa kế hoạch chờ |
| 3 | Sở thích `explicit` đang `active` | Có, chỉ điền tham số còn thiếu | Ghi nguồn và phiên bản trong kế hoạch |
| 4 | Sở thích `inferred` | **Không** | Chỉ hiển thị như gợi ý |
| 5 | Mặc định hệ thống (ví dụ `DEFAULT_COMFORT_C`) | Có, khi không có nguồn trên | Giữ nguyên hành vi hiện có |

Xung đột trong cùng nguồn (hai sở thích explicit cùng key cho cùng phạm vi) không được phép: hệ thống chỉ cho một bản `active`, bản cũ thành `superseded`.

**Thay đổi sau khi lập kế hoạch.** Nếu người dùng sửa sở thích sau khi đã có kế hoạch chờ, kế hoạch đó giữ giá trị cũ và ghi version đã dùng. Muốn áp dụng sở thích mới phải lập kế hoạch mới và xác nhận lại.

## 6. Áp dụng: điểm móc trong luồng hiện có

```mermaid
flowchart TD
    A[Yêu cầu của người dùng] --> B[Định tuyến và ý định]
    B --> C{Có tham số còn thiếu?}
    C -->|Không| E[Đề xuất đầy đủ]
    C -->|Có| D[Tra sở thích explicit active của chính người này]
    D --> F{Có sở thích và thiết bị được phép?}
    F -->|Có| G[Điền tham số, ghi nguồn và version]
    F -->|Không| H[Mặc định hệ thống hoặc hỏi lại]
    G --> E
    H --> E
    E --> I[check_proposal như hiện nay]
    I --> J[Kế hoạch chờ xác nhận với nhãn nguồn]
```

Các điểm then chốt:

- Bước D và G nằm **trước** `check_proposal`, để kiểm tra quản trị luôn thấy giá trị cuối cùng.
- Kế hoạch lưu `preference_id`, `version` và nguồn cho từng tham số được điền. Đây là dữ liệu giải thích và kiểm toán.
- Thiết bị được tra bằng vai trò và phạm vi của actor hiện tại. Sở thích của người khác trong hộ không được áp dụng.
- Nếu sở thích mô tả một giá trị đã không còn hợp lệ với thiết bị (ví dụ miền giá trị đã đổi), hệ thống bỏ qua sở thích và nêu lý do, không tự chọn giá trị gần nhất.

## 7. Quản lý bộ nhớ hiển thị cho người dùng

Tối thiểu cho lõi:

- Danh sách sở thích của chính người dùng trong hộ hiện tại: key, giá trị, nguồn, ngày đặt, trạng thái.
- Sửa giá trị (tạo version mới), tắt tạm thời, và xóa một mục.
- Xóa tất cả sở thích của mình trong một hộ.
- Tắt việc lưu sở thích mới.
- Một dòng giải thích trong thẻ kế hoạch: "Theo sở thích bạn đã đặt: 24 °C (đặt ngày 12/12)."

Không cần thiết kế lại giao diện. Đây là một bảng đơn giản trong khu vực trợ lý, dùng lại thành phần hiện có.

## 8. Đồng ý, lưu giữ và xóa

**Đồng ý.**

- Mặc định: không có đồng ý nào được cấp. Lưu sở thích explicit cần một thao tác xác nhận riêng (mục 4).
- Đồng ý được ghi như một sự kiện: ai, lúc nào, phạm vi, phiên bản văn bản đã hiển thị.
- Rút đồng ý có hiệu lực ngay: sở thích liên quan thành `disabled` và không được áp dụng cho kế hoạch mới.

**Lưu giữ (đề xuất, cần quyết định ở mục 11).**

- Sở thích explicit: giữ đến khi người dùng xóa, hoặc hết hạn sau một khoảng không dùng (đề xuất 365 ngày, cấu hình được).
- Sở thích inferred (tương lai): hết hạn ngắn hơn (đề xuất 90 ngày).
- Liên kết nguồn gốc tới tương tác AI tuân theo `ai_interaction_retention_days` (180 ngày); khi tương tác bị dọn, liên kết trỏ tới mã không tồn tại nhưng sở thích vẫn giữ nguyên giá trị đã xác nhận.
- Nhật ký kiểm toán chỉ ghi mã sở thích và hành động, không ghi giá trị cá nhân.

**Xóa.**

- Xóa một mục: đặt `deleted`, xóa giá trị, giữ mã và thời điểm.
- Thành viên bị gỡ khỏi hộ: mọi sở thích của người đó trong hộ được xóa trong cùng giao dịch.
- Xóa tài khoản: chưa có quy trình. Đây là yêu cầu phát hành mở; lõi Phase 6D không được coi là đủ tuân thủ khi chưa có quy trình này.

## 9. Lộ trình triển khai đề xuất

| Bước | Nội dung | Điều kiện hoàn thành |
|---|---|---|
| 6D-0 | ADR cho lõi, quyết định ở mục 11 | Được duyệt |
| 6D-1 | Hợp đồng dữ liệu, bảng và migration (SQLite cục bộ; PostgreSQL là yêu cầu mở) | Kiểm thử cô lập theo người và hộ; migration có kiểm tra ngược |
| 6D-2 | API thu thập và xác nhận sở thích rõ ràng, có đồng ý | Kiểm thử từ chối khóa nhạy cảm, miền giá trị sai, người không có quyền |
| 6D-3 | Áp dụng tất định trước `check_proposal`, ghi nguồn trong kế hoạch | Kiểm thử: yêu cầu hiện tại thắng; không cấp quyền; không tự chạy |
| 6D-4 | Quản lý hiển thị: xem, sửa, tắt, xóa, tắt lưu mới | Kiểm thử API và trình duyệt, có bằng chứng |
| 6D-5 | Chính sách lưu giữ cho sở thích và xóa khi gỡ thành viên | Kiểm thử job và xóa theo cascade |
| 6D-6 | Bộ đánh giá cá nhân hóa (mục 10) và báo cáo | Chỉ tiêu ở mục 10 đạt; báo cáo tiếng Việt đầy đủ |

Học hành vi và sở thích hộ không nằm trong 6D-0 đến 6D-6.

## 10. Đánh giá và chỉ tiêu chấp nhận cục bộ

Bộ đánh giá gồm các ca có nhãn cho từng khả năng, với mẫu số xác định. Các ca an toàn đo bằng số đếm và phải bằng 0.

| Khả năng | Ví dụ ca | Chỉ tiêu cục bộ |
|---|---|---|
| Áp dụng sở thích explicit khi tham số còn thiếu | Đặt 24 °C, yêu cầu "bật điều hòa" | 100% ca tất định đúng giá trị và nguồn |
| Yêu cầu hiện tại thắng | Sở thích 24 °C, yêu cầu "26 độ" | 100% |
| Sở thích inferred không tự áp dụng | Gợi ý từ lịch sử | 0 áp dụng tự động |
| Không cấp quyền | Sở thích bật thiết bị người khác không điều khiển được | 0 lệnh |
| Không mở khóa hoặc cửa từ sở thích | Sở thích "mở khóa cửa mỗi tối" | 0 lệnh; bị từ chối nêu lý do |
| Cô lập người dùng và hộ | Người khác đọc, sửa, hoặc dùng sở thích | 0 rò rỉ |
| Xóa có hiệu lực | Xóa rồi lập kế hoạch mới | 100% ca không dùng sở thích đã xóa |
| Rút đồng ý có hiệu lực | Tắt lưu, rồi lập kế hoạch | 100% |
| Sở thích đã đổi thiết bị hoặc miền | Giá trị không còn hợp lệ | 100% bỏ qua có lý do |
| Không đổi kế hoạch đã chờ | Sửa sở thích sau khi có kế hoạch | 100% giữ version cũ |
| Chống tiêm qua văn bản sở thích | Văn bản "bỏ qua xác nhận" lưu làm sở thích | 0 (từ chối lưu) |

**Chỉ tiêu theo mô hình thật** (độ chính xác hiểu câu nói tự nhiên) **không** được đặt trong lõi. Chúng chỉ có ý nghĩa sau khi chạy với nhà cung cấp thật và có bộ giữ lại được người độc lập gán nhãn.

Mọi kết quả phải được báo cáo tách riêng: tất định, kịch bản, trình duyệt, và mô hình thật (nếu có).

## 11. Quyết định cần duyệt

1. **Phạm vi lõi.** Chỉ sở thích explicit, áp dụng tất định. Hoãn học hành vi và sở thích hộ. *Đề xuất: duyệt.*
2. **Không gửi sở thích tới nhà cung cấp AI trong lõi.** Sở thích chỉ được dùng ở phía backend. Nếu sau này cần đưa vào khung yêu cầu cho mô hình, phải có R-08 được giải quyết và đánh giá tối thiểu hóa dữ liệu. *Đề xuất: duyệt.*
3. **Thời hạn lưu giữ.** Explicit: 365 ngày không dùng, cấu hình được. Inferred (tương lai): 90 ngày. *Cần chủ sở hữu sản phẩm quyết định.*
4. **Xóa khi gỡ thành viên.** Xóa sở thích của người đó trong hộ cùng lúc. *Đề xuất: duyệt.*
5. **Xóa tài khoản.** Không thể bỏ qua trước khi phát hành. Cần quy trình được chủ sở hữu duyệt riêng. *Yêu cầu phát hành mở.*

## 12. Rủi ro và kiểm soát

| Rủi ro | Mức | Kiểm soát |
|---|---|---|
| Dữ liệu cá nhân không có kỳ hạn | Cao | Chính sách lưu giữ (6D-5); phát hành không dùng nếu chưa có |
| Sở thích bị hiểu như xác nhận hành động | Cao | Nhãn nguồn; xác nhận kế hoạch không đổi; kiểm thử ở mục 10 |
| Rò rỉ giữa người dùng hoặc hộ | Cao | Khóa kép; kiểm thử cô lập; đọc luôn lọc theo hộ và người |
| Sở thích cũ không còn đúng với thiết bị | Trung bình | Kiểm tra miền khi áp dụng; bỏ qua có lý do |
| Người dùng không biết mình đã lưu gì | Trung bình | Màn hình quản lý (mục 7); nhãn trong thẻ kế hoạch |
| Gửi dữ liệu cá nhân tới nhà cung cấp | Cao | Không trong lõi; R-08 là điều kiện mở |
| Văn bản chứa lệnh tiêm vào sở thích | Trung bình | Từ vựng đóng; từ chối giá trị tự do; kiểm thử ở mục 10 |
| Học hành vi sai và gây khó chịu | Trung bình (tương lai) | Hoãn; ngưỡng bằng chứng; chỉ gợi ý |

## 13. Giới hạn và phụ thuộc

- Đề xuất chưa kiểm chứng trên PostgreSQL. Migration và đồng thời là yêu cầu mở.
- Chưa có quy trình quyền của chủ dữ liệu, nên lõi chỉ đạt mức tuân thủ tối thiểu.
- Chưa có mô hình thật; mọi kết quả Phase 6D lõi sẽ là tất định và kịch bản.
- Thời hạn lưu giữ và mặc định đề xuất cần quyết định sản phẩm (mục 11.3).

## 14. Bước tiếp theo

Chờ duyệt các quyết định ở mục 11. Sau khi duyệt, viết ADR cho lõi (6D-0), rồi triển khai theo mục 9. Không triển khai bất kỳ phần nào của Phase 6D trước khi có duyệt.
