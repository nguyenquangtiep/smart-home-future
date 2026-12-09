# Báo cáo sẵn sàng phát hành V5 (kiểm thử tích hợp)

**Ngày:** 2026-12-09 · **Nhánh:** `test/v5-release-readiness` · **Cơ sở:** `origin/main` sau PR #46

## Tóm tắt điều hành

Kiểm thử tích hợp V5 trên PostgreSQL thật, xác thực thật (đăng nhập qua API), lập kế hoạch bằng bộ lập kế hoạch có kịch bản (không gọi LLM thật), thiết bị mô phỏng và bảng điều khiển G3.

- **Đã kiểm chứng:** nâng cấp V4 → 0004/0005/0006, khôi phục dữ liệu, hoàn tác về V4 và nâng cấp lại; số liệu G3 khớp bản ghi PostgreSQL; phân quyền chủ nhà/thành viên/khách; cô lập hộ; luồng đơn thiết bị và đa thiết bị có phê duyệt; ghi nhận lịch sử, nhật ký và bản ghi AI không chứa nội dung thô.
- **Chưa kiểm chứng:** gọi Gemini thật (không có khóa API được phép); ảnh chụp tích hợp; WebSocket và đồng bộ 3D trong luồng tích hợp mới; thiết bị vật lý.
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
| Gemini / Anthropic thật | **Bị chặn** | Không có khóa API được phép; chưa xác nhận gói miễn phí; không bật thanh toán |
| Ảnh chụp tích hợp thật | **Chưa thực hiện** | Chưa có bước chụp trong phiên này |
| WebSocket cập nhật trong luồng tích hợp mới | **Chưa kiểm** | Chỉ có kiểm thử từ các đợt trước |
| Đồng bộ 3D | **Chưa kiểm** | Ngoài phạm vi kiểm thử tự động |
| Thiết bị vật lý | **Chưa kiểm** | Mọi kiểm thử dùng thiết bị mô phỏng |
| Triển khai Render, production | **Không thực hiện** | Theo yêu cầu |

## Giới hạn đã biết

1. Bộ lập kế hoạch thật chưa được kiểm; chất lượng mô hình chưa đo trong phiên này.
2. Khách bị chặn ở cổng vai trò không có bản ghi AI (quyết định R-10 còn mở).
3. Thời gian lưu trữ dữ liệu vẫn thủ công.
4. Số liệu tổng hợp chạy trong bộ nhớ ứng dụng; nhiều bản ghi cần chuyển sang SQL.
5. Ảnh chụp G3 trước đó dùng phiên đăng nhập giả lập; chưa có ảnh tích hợp thật.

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

1. Xác nhận khóa Gemini được phép và gói miễn phí trước khi gọi thật.
2. Chụp ảnh tích hợp thật và kiểm WebSocket.
3. Quyết định về R-10 và việc chấp nhận rủi ro (thuộc Giám đốc).
