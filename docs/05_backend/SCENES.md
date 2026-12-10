# Cảnh (Scene) — P0-14

> **Tóm tắt.** Cảnh là một danh sách bước điều khiển thiết bị, chạy **lần lượt** qua `ControlService`.
> Mỗi bước là một lệnh thường: có kiểm tra chính sách, xác nhận và xác minh riêng. Khi một bước
> không được xác minh, lần chạy **dừng ngay**, các bước sau ghi `không chạy`. Hệ thống không bao giờ
> báo một cảnh đã hoàn tất khi chưa xác minh đủ.
>
> **Trạng thái:** đã triển khai trên nhánh `feat/scene-management`. Đã kiểm bằng test đơn vị, test API,
> test PostgreSQL trên container cô lập và kiểm trình duyệt trên máy chủ cục bộ (xem §8). **Chưa** kiểm trên
> Render, chưa kiểm trên thiết bị thật, chưa được chủ sản phẩm duyệt.

## 1. Cảnh là gì, vì sao cần

Ví dụ thực tế: "Đi ngủ" = tắt đèn phòng khách, kéo rèm về 0%, đặt điều hòa 26 °C. Nếu không có cảnh,
người dùng phải bấm từng nút; nếu có cảnh, một lần bấm chạy đủ ba bước.

Rủi ro cần tránh: bước 1 thất bại (thiết bị ngoại tuyến) nhưng bước 2, 3 vẫn chạy. Nhà ở trạng thái
lẫn lộn và người dùng tưởng cảnh đã xong. Thiết kế dừng ở bước lỗi và ghi rõ bước nào, vì sao.

## 2. Luồng chạy

```mermaid
sequenceDiagram
    participant U as Người dùng
    participant A as API /scenes/{id}/runs
    participant S as SceneService
    participant C as ControlService
    participant D as Thiết bị (qua gateway)
    U->>A: POST (Idempotency-Key)
    A->>S: execute(actor, scene)
    S->>S: ghi scene_runs = running (DB chặn 2 lần chạy cùng lúc)
    loop từng bước theo thứ tự
        S->>C: submit_command(actor, bước i)
        C->>D: gửi lệnh (chính sách, xác nhận, xác minh)
        D-->>C: báo trạng thái
        C-->>S: trạng thái cuối
        S->>S: lưu bước i
        alt succeeded
            S->>S: tiếp tục bước i+1
        else chưa xác minh / bị từ chối / chờ xác nhận
            S->>S: dừng, bước còn lại = không chạy
        end
    end
    S->>S: scene_runs = succeeded hoặc stopped
    S-->>A: lần chạy đầy đủ
    A-->>U: 202 (kèm trạng thái, tiếp tục hỏi GET /scene-runs/{id})
```

Ranh giới quan trọng: **chỉ `ControlService` đổi thiết bị.** Scene không gọi gateway trực tiếp, nên mọi
kiểm tra chính sách, vai trò và xác minh của lệnh đều áp dụng cho từng bước.

## 3. Vòng đời của một lần chạy

```mermaid
stateDiagram-v2
    [*] --> running: bắt đầu
    running --> succeeded: mọi bước verified
    running --> stopped: một bước không verified
    running --> interrupted: backend khởi động lại giữa chừng
    succeeded --> [*]
    stopped --> [*]
    interrupted --> [*]
```

| Trạng thái bước | Ý nghĩa |
|---|---|
| `succeeded` | Lệnh đã được xác minh |
| `awaiting_confirmation` | Chính sách yêu cầu người xác nhận (ví dụ mở khóa). Lần chạy dừng; scene **không tự xác nhận** |
| `stopped` | Lệnh kết thúc không xác minh; lý do ghi ở `reason` |
| `not_run` | Một bước trước đã dừng lần chạy |

Lý do thường gặp: `NOT_VERIFIED` (thiết bị không báo trạng thái mới trong thời gian chờ), `GATEWAY_ERROR`
(thiết bị từ chối), `DEVICE_OFFLINE`, `CONFIRMATION_REQUIRED`, `DEVICE_NOT_FOUND`.

## 4. Quy tắc quyền

| Thao tác | Chủ nhà | Thành viên | Khách | Phiên dùng thử |
|---|:-:|:-:|:-:|:-:|
| Xem danh sách cảnh | ✅ | ✅ | ✅ | ✅ |
| Tạo, sửa, xóa cảnh | ✅ | ❌ | ❌ | ✅ cảnh của chính nhóm khách; cảnh chung của nhà thì chặn `403` |
| Chạy cảnh | ✅ | ✅ | ❌ | ✅ cảnh nhìn thấy được (mỗi bước vẫn qua chính sách) |
| Xem lịch sử lần chạy | ✅ | ✅ | ❌ | ✅ |

Lý do: định nghĩa cảnh là cấu hình của nhà, nên chỉ chủ nhà sửa. Lịch sử lần chạy là hoạt động của cả nhà,
cùng quy tắc với lịch sử lệnh (`docs/05_backend/COMMAND_HISTORY_QUERY.md`).

## 5. Dữ liệu và chống chạy trùng

- `scenes`: định nghĩa (tối đa 20 bước, tên tối đa 60 ký tự).
- `scene_runs`: mỗi lần chạy, kèm **ảnh chụp** từng bước (tên thiết bị lúc chạy, giá trị, `command_id`).
  Nhờ ảnh chụp, lịch sử còn đọc được sau khi cảnh bị sửa hoặc xóa.
- Chỉ mục duy nhất một phần `scene_runs_one_running (home_id, scene_id) WHERE status = 'running'`:
  cơ sở dữ liệu bảo đảm **một cảnh chỉ có một lần chạy đang diễn ra**, kể cả khi hai yêu cầu đến cùng lúc.
- `Idempotency-Key`: gửi lại cùng khóa trả về đúng lần chạy cũ (`Idempotent-Replayed: true`). Dùng khóa
  đó cho cảnh khác bị từ chối 409.
- Khi backend khởi động lại giữa chừng, lần chạy còn `running` được đóng là `interrupted`. Không chạy lại,
  không gửi lại lệnh. Bước đang dở có trạng thái không chắc chắn; lệnh tương ứng do cơ chế khôi phục lệnh có sẵn xử lý.

Migration: `0004_scenes.up.sql` (có `down` để quay lui).

## 6. API

| Phương thức | Đường dẫn | Ghi chú |
|---|---|---|
| GET | `/api/v1/homes/{home_id}/scenes` | Mọi vai trò trong nhà |
| POST | `/api/v1/homes/{home_id}/scenes` | Chủ nhà; trả 201 |
| GET / PUT / DELETE | `/api/v1/homes/{home_id}/scenes/{scene_id}` | Sửa, xóa: chủ nhà |
| POST | `/api/v1/homes/{home_id}/scenes/{scene_id}/runs` | Thành viên trở lên; trả 202; hỗ trợ `Idempotency-Key` |
| GET | `/api/v1/homes/{home_id}/scene-runs?scene_id=&limit=` | Thành viên trở lên; `limit` 1–50 |
| GET | `/api/v1/homes/{home_id}/scene-runs/{run_id}` | Thành viên trở lên |

Mã lỗi: `INVALID_SCENE` (422, kèm lý do từng bước), `FORBIDDEN_ROLE` (403), `NOT_FOUND` (404),
`SCENE_RUN_IN_PROGRESS` (409), `IDEMPOTENCY_CONFLICT` (409).

Khi lưu, máy chủ kiểm tra: thiết bị có trong nhà, khả năng có trên thiết bị, giá trị hợp lệ. Thiết bị đang
ngoại tuyến vẫn được lưu (cảnh là kế hoạch); lúc chạy, bước đó sẽ dừng cảnh qua chính sách bình thường.

## 7. Nhật ký kiểm toán

Mỗi sự kiện được ghi vào `audit_events`: `scene.created`, `scene.updated`, `scene.deleted`,
`scene.run.started`, `scene.run.finished` (kèm `status`, `verified`, `total`). Mỗi lệnh của bước vẫn có
bản ghi lệnh riêng, liên kết qua `command_id` trong ảnh chụp lần chạy.

## 8. Kiểm chứng

| Lớp | Phạm vi | Kết quả | Môi trường |
|---|---|---|---|
| Test đơn vị | Quy tắc kết quả, tên, vai trò, kho bộ nhớ (một lần chạy mỗi cảnh, cô lập nhà) | 12/12 | Cục bộ |
| Test API | CRUD, kiểm tra kịch bản, chạy nhiều thiết bị, dừng khi lỗi, từ chối, chạy lại, quyền, cách ly nhà, nhật ký | 17/17 (lặp 3 lần ổn định) | Cục bộ, giả lập |
| Test PostgreSQL | Lưu và đọc lại qua khởi động lại, kiểu giá trị, chỉ mục duy nhất, khôi phục, cách ly nhà | 6/6 | Container PostgreSQL 16 cô lập |
| Bộ test Python đầy đủ | Toàn bộ | 1458 passed, 1 skipped (chỉ chạy trên POSIX) | Cục bộ, PostgreSQL cô lập |
| Web | Quy tắc form, kiểu, build | 84/84; typecheck và build đạt | Cục bộ |
| Trình duyệt | Chủ nhà tạo/chạy/xóa, thành viên, khách, đường lỗi, mobile không tràn ngang | 18/18 | Chrome, API và Vite cục bộ |

Ảnh chụp: `docs/08_quality_assurance/assets/scenes/` (chỉnh sửa, kết quả thành công, thành viên, khách,
kết quả dừng, mobile). Ảnh là chụp thực tế của bản triển khai này.

Ghi chú về môi trường kiểm: trình duyệt dùng phiên được stub phía trình duyệt với identity phát triển
(`X-Dev-User`); dữ liệu và lệnh đi qua API thật. Identity này không gửi được qua WebSocket, nên luồng
thời gian thực báo "mất kết nối" một phần thời gian trong kiểm thử; script ghi nhận riêng số thông báo đó.

## 9. Giới hạn còn lại

- Chưa có kiểm trên Render, với PostgreSQL production, hay trên thiết bị thật.
- Khi lưu không có cơ chế khóa lạc quan (không có `version`): hai người sửa cùng lúc, bản lưu sau thắng.
- Chưa có lịch trình, trigger và quy tắc tự động (thuộc P1-01); scene chỉ chạy khi người dùng bấm.
- Mở khóa trong cảnh luôn dừng ở bước chờ xác nhận; xác nhận bằng tay trong lịch sử, rồi chạy lại cảnh.
- Giới hạn bước (20) và thời gian chờ mỗi bước (15 giây) là giá trị chọn ra, chưa đo trên phần cứng thật.
- Giao diện cho trường số dùng khoảng giá trị của thiết bị demo; máy chủ luôn là nguồn kiểm tra cuối.

## 10. Việc tiếp theo

1. Chủ sản phẩm xem ảnh trong `assets/scenes/` và xác nhận hành vi "chạy dừng khi lỗi".
2. Chạy lại kiểm PostgreSQL trên CI (đã xác nhận trên container cô lập; cần xác nhận trên CI).
3. Trước khi triển khai: migration 0004 làm cơ sở dữ liệu production đổi phiên bản schema; cần sao lưu và
   chạy `python -m smarthome.persistence upgrade` theo quy trình đã có. Không tự triển khai.
