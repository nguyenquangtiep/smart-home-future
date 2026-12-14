# Phase 7A: hướng dẫn tạo lại cơ sở dữ liệu Render (lựa chọn B)

**Ngày:** 2026-12-14
**Trạng thái:** **Chỉ là hướng dẫn. Chưa thực hiện bước nào.** Chủ sở hữu chọn lựa chọn B (D-7A-2). Việc tạo, xóa, nâng cấp hoặc thay đổi trên Render do chủ sở hữu thực hiện trên tài khoản của mình. Không thay đổi cơ sở dữ liệu trực tiếp của bản demo trong phiên này.
**Căn cứ:** `docs/10_devops/PUBLIC_DEMO_RENDER.md`, `render.yaml`, `PHASE_7A_DEPLOYMENT_SECURITY_REVIEW.md`.

---

## 1. Tóm tắt

Lựa chọn B: tạo một PostgreSQL miễn phí mới, trỏ dịch vụ web sang đó, để ứng dụng tự chạy migration và seed dữ liệu demo tổng hợp, rồi chỉ xóa CSDL cũ sau khi đã kiểm tra xong. Dữ liệu demo là tổng hợp nên không cần sao lưu nội dung, nhưng vẫn ghi lại trạng thái trước khi làm.

```mermaid
flowchart LR
  A["1. Ghi trạng thái hiện tại"] --> B["2. Tạo CSDL miễn phí mới"]
  B --> C["3. Đổi SMARTHOME_DATABASE_URL<br/>sang CSDL mới"]
  C --> D["4. Dịch vụ tự migrate và seed"]
  D --> E{"5. Kiểm tra đạt?"}
  E -->|Có| F["6. Xóa CSDL cũ<br/>khi chủ sở hữu duyệt"]
  E -->|Không| G["Hoàn lại URL cũ<br/>CSDL cũ còn đến hạn"]
```

## 2. Trước khi bắt đầu

| Việc | Chi tiết |
|---|---|
| Xác nhận lựa chọn | Chỉ làm sau khi chủ sở hữu xác nhận B bằng văn bản trong phiên làm việc |
| Thời hạn | Hạn CSDL cũ: **2027-01-07**. Làm trước ít nhất vài ngày để có thời gian rollback |
| Quyền | Cần tài khoản Render có quyền tạo database và sửa biến môi trường của web service |
| Mật khẩu | Không dán mật khẩu hay chuỗi kết nối vào bất kỳ tài liệu, trò chuyện hay commit nào |
| Ghi trạng thái | Chụp màn hình trang dịch vụ và danh sách biến môi trường (che giá trị bí mật) |

## 3. Các bước

### Bước 1: ghi trạng thái hiện tại (chỉ đọc)

1. Mở `https://smart-home-future-demo.onrender.com/health`. Mong đợi: `{"status":"ok"}`.
2. Mở `https://smart-home-future-demo.onrender.com/api/v1/auth/demo-options`. Mong đợi: ba vai trò.
3. Ghi lại tên CSDL hiện tại (`smart-home-future-db`) và biến `SMARTHOME_DATABASE_URL` (chỉ ghi "đã liên kết", không ghi giá trị).

### Bước 2: tạo CSDL mới

1. Trong Render: **New → PostgreSQL**, gói **Free**, cùng vùng với web service.
2. Đặt tên khác tên cũ, ví dụ `smart-home-future-db-2027`. Không trùng tên để tránh nhầm lẫn khi liên kết.
3. Trong mục **Access Control / IP Allow List** của CSDL mới: để trống (không có IP ngoài), giống khai báo `ipAllowList: []` trong `render.yaml`.
4. **Kiểm tra quy tắc workspace:** báo cáo V5 ghi nhận quy tắc `0.0.0.0/0` ở cấp workspace (mục 6.1 của `V5_RELEASE_REPORT.md`). Xác nhận quy tắc này đã được gỡ trước khi đưa dữ liệu mới vào. Đây là việc chủ sở hữu kiểm trên giao diện Render; không có cách kiểm từ bên ngoài trong phiên này.

### Bước 3: trỏ web service sang CSDL mới

1. Mở web service `smart-home-future-demo` → **Environment**.
2. Thay giá trị `SMARTHOME_DATABASE_URL` bằng **Internal Database URL** của CSDL mới (chọn từ mục liên kết, không gõ tay).
3. Lưu. Render sẽ triển khai lại. Trong lúc chuyển, `SMARTHOME_STANDBY_ON_LOCK=true` giúp phiên bản mới chờ khóa thay vì lỗi.

### Bước 4: ứng dụng tự khởi tạo

- Migration chạy khi khởi động (dưới khóa instance).
- Seed demo chạy vì `SMARTHOME_DEMO_SEED_ENABLED=true` (chỉ tạo nhà mô phỏng, từ chối nếu không phải `staging`).
- Mật khẩu ba tài khoản demo do Render sinh và đã nằm trong biến môi trường. **Không cần đổi.**

### Bước 5: kiểm tra (chỉ đọc)

| Kiểm tra | Mong đợi |
|---|---|
| `GET /health` | 200 `{"status":"ok"}` |
| `GET /api/v1/auth/demo-options` | `{"roles":["owner","member","guest"]}` |
| Đăng nhập `user-owner@demo.invalid` bằng mật khẩu trong Render | Vào được trang chủ |
| Danh sách thiết bị nhà mẫu | 10 thiết bị |
| Nhật ký Render (Logs) | Không có lỗi migration; không có `refusing` |

Nếu có lỗi, **không xóa CSDL cũ**. Xem mục 4.

### Bước 6: dọn dẹp (chỉ khi chủ sở hữu duyệt)

Sau khi kiểm tra đạt và đã chạy ổn định ít nhất vài ngày, chủ sở hữu có thể xóa CSDL cũ `smart-home-future-db` trên Render. CSDL cũ sẽ hết hạn 2027-01-07 dù có xóa hay không.

## 4. Rollback

Nếu kiểm tra thất bại:

1. Đặt lại `SMARTHOME_DATABASE_URL` về Internal Database URL của CSDL cũ (còn đến 2027-01-07).
2. Chờ triển khai lại và chạy lại bước 5 với CSDL cũ.
3. Ghi lại nguyên nhân trước khi thử lần nữa.

## 5. Điều không làm trong tài liệu này

- Không tạo, xóa, nâng cấp hay mua CSDL.
- Không đổi `render.yaml` (blueprint hiện vẫn tạo CSDL có tên `smart-home-future-db`; chọn tên mới trên giao diện là đủ cho lựa chọn B).
- Không kiểm tra từ bên ngoài quy tắc mạng.
- Không khẳng định kết quả nào của các bước chưa thực hiện.

## 6. Giới hạn đã biết

- Chưa kiểm khôi phục sao lưu vào CSDL Render; RTO và RPO chưa đo (`DATABASE_BACKUP_RECOVERY.md`).
- Gói miễn phí tự ngủ; lần đầu có thể chậm khoảng 30 đến 60 giây.
- Không có truy cập Render (CLI hoặc API) từ môi trường phát triển này; mọi bước trên Render do chủ sở hữu thực hiện.
