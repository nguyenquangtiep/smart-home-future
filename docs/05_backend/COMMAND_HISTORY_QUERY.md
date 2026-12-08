# Lịch sử lệnh có phân trang, tìm kiếm và lọc

## Tóm tắt

Trang **Lịch sử** giờ đọc lịch sử lệnh từ máy chủ theo từng trang. Mọi lọc, sắp xếp, phân trang và đếm tổng đều chạy trong cơ sở dữ liệu. Trình duyệt không tải toàn bộ lịch sử. Chủ nhà và thành viên xem được; khách không xem được.

Endpoint mới: `GET /api/v1/homes/{home_id}/command-history`. Endpoint cũ `GET /api/v1/homes/{home_id}/commands?limit=` giữ nguyên để tương thích.

## Tham số truy vấn

| Tham số | Giá trị | Mặc định | Ghi chú |
|---|---|---|---|
| `page` | số nguyên ≥ 1 | 1 | Trang ngoài phạm vi trả về rỗng kèm `total` |
| `page_size` | 10, 20, 50 | 20 | Giá trị khác bị từ chối (422) |
| `sort` | `newest`, `oldest` | `newest` | Cùng khóa phụ theo `id` nên thứ tự xác định |
| `q` | chuỗi ≤ 80 ký tự | — | Xem mục "Tìm kiếm" |
| `status` | một trạng thái lệnh | — | Ví dụ `succeeded`, `timed_out`, `awaiting_confirmation` |
| `device_id` | mã thiết bị | — | Chỉ thiết bị của nhà này |
| `room_id` | mã phòng | — | Mọi thiết bị trong phòng |
| `device_id` + `room_id` | — | — | Giao của hai điều kiện |
| `range` | `all`, `today`, `last_7_days`, `last_30_days`, `custom` | `all` | Xem mục "Thời gian" |
| `from`, `to` | ngày `YYYY-MM-DD` | — | Chỉ dùng với `range=custom`; cả hai đều bắt buộc |

Phản hồi:

```json
{
  "items": [ /* CommandRecord */ ],
  "total": 27,
  "page": 2,
  "page_size": 20,
  "total_pages": 2,
  "timezone": "Asia/Ho_Chi_Minh"
}
```

Lỗi tham số có mã ổn định: `422 INVALID_HISTORY_QUERY` (ví dụ `from` sau `to`, khoảng quá 366 ngày, tìm kiếm quá 80 ký tự). Lỗi kiểu (ví dụ `range=yesterday`) do FastAPI trả 422 chuẩn.

## Thời gian

```mermaid
flowchart LR
    A["Ngày lịch trong múi giờ nhà<br/>(SMARTHOME_DISPLAY_TIMEZONE)"] --> B["Đổi sang UTC<br/>nửa mở [từ, đến)"]
    B --> C["WHERE created_at >= từ<br/>AND created_at < đến"]
```

- Mọi thời điểm lưu và trả về ở UTC. Chỉ **ranh giới ngày** dùng múi giờ hiển thị. Mặc định `Asia/Ho_Chi_Minh`; giá trị không hợp lệ làm ứng dụng không khởi động.
- `today`: từ 00:00 hôm nay (giờ nhà) đến nay.
- `last_7_days`: từ 00:00 của 6 ngày trước đến nay, tức 7 ngày lịch kể cả hôm nay. `last_30_days` tương tự với 30 ngày.
- `custom`: từ 00:00 ngày `from` đến hết ngày `to` (ranh giới trên là 00:00 ngày `to + 1`, loại trừ). Yêu cầu `from ≤ to` và khoảng không quá 366 ngày.
- Trang hiển thị múi giờ đang dùng trong trường `timezone` để giao diện định dạng giờ cùng múi giờ.

## Tìm kiếm

`q` được cắt khoảng trắng đầu cuối và so khớp **không phân biệt hoa thường**, chứa một phần, với:

1. mã lệnh (toàn bộ UUID);
2. tên kỹ thuật của thao tác (`on_off`, `lock`, …);
3. giá trị lệnh dạng JSON (`true`, `false`, số, chuỗi);
4. thiết bị có **tên** chứa chuỗi tìm kiếm (tên hiện tại, lấy từ cấu hình nhà).

Ký tự đại diện `%` và `_` được coi là ký tự thường (escape bằng `!`). Tên thiết bị đã gỡ khỏi cấu hình không tìm được theo tên, nhưng vẫn lọc được theo `device_id`.

Giới hạn đã biết: chưa tìm theo nhãn tiếng Việt của thao tác (ví dụ "Bật"). Đây là việc cho bước sau.

## Phân quyền và cách ly

- Chủ nhà và thành viên: đọc được. Khách: `403 FORBIDDEN_ROLE`, kể cả khi tham số hợp lệ.
- Nhà khác hoặc người ngoài nhà: `404`, như mọi endpoint của nhà.
- Mọi truy vấn lọc `home_id` lấy từ danh tính, không từ đường dẫn tin cậy.
- Mọi giá trị người dùng gửi vào SQL đi qua tham số ràng buộc. Chỉ các mảnh hằng số được ghép chuỗi.

## Kiểm thử

| Lớp | File | Kiểm gì |
|---|---|---|
| Đơn vị (chạy mọi nơi) | `tests/unit/test_command_history_query.py` | Biên ngày theo múi giờ, khoảng tùy chọn, kiểm tra tham số, khớp bộ lọc, sắp xếp và phân trang của store bộ nhớ |
| Tích hợp HTTP (chạy mọi nơi) | `tests/integration/test_command_history_api.py` | Hợp đồng endpoint, 422 có mã, 403 cho khách, 404 nhà khác, endpoint cũ |
| PostgreSQL (chạy trên CI) | `tests/integration/test_command_history_pg.py` | Cùng bộ lọc bằng SQL: ILIKE có escape, `value::text`, `ANY`, đếm và phân trang, còn nguyên sau khởi động lại |
| Trình duyệt | `web/qa/command-history-shots.mjs` | 16 kiểm tra trên bản chạy thật (xem bên dưới) |

Kết quả và ảnh chụp: xem mục "Trạng thái" trong [`reports/PROJECT_STATUS.md`](../../reports/PROJECT_STATUS.md). Ảnh nằm trong [`docs/08_quality_assurance/assets/command-history/`](../08_quality_assurance/assets/command-history/).

## Giới hạn và việc tiếp theo

- Trình duyệt được kiểm trên **dữ liệu mẫu cục bộ** (27 lệnh, bộ nhớ, định danh phát triển). Chưa kiểm trên PostgreSQL thật qua trình duyệt; phần SQL được kiểm bởi test PostgreSQL trên CI.
- Đăng nhập vẫn được giả lập trong trình duyệt (như các kiểm tra V4 trước); dữ liệu và quyền đi qua API thật.
- Trang trên điện thoại dài khi có nhiều lệnh (mỗi lệnh là một thẻ). Chưa có tải thêm theo cuộn.
- Chưa có chỉ mục riêng cho `status` và `device_id`. Chỉ mục `(home_id, created_at DESC)` đã có sẵn và đủ cho lịch sử của một nhà hiện tại.
