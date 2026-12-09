# Báo cáo phát hành V5 lên bản demo công khai — 2026-12-09

## Tóm tắt

- **Kết luận: GO cho bản demo portfolio công khai.** Đây **không** phải đánh giá sẵn sàng cho sản phẩm thương mại.
- **Commit đã triển khai:** `9be49408d5d8758fbdd300fad0e7a18efa936122` (merge PR #48), trùng với `main` tại thời điểm phát hành.
- **Địa chỉ demo:** https://smart-home-future-demo.onrender.com/
- **Migration:** cơ sở dữ liệu (CSDL) production được nâng từ revision 3 lên 6 (`applied migrations [4, 5, 6]`).
- **Smoke test:** 30/30 kiểm tra API đạt, kiểm tra giao diện trên trình duyệt đạt. Không có lỗi máy chủ 5xx hay lỗi phiên bản lược đồ.
- **Còn mở:** quy tắc mạng cấp workspace trên Render vẫn cho mọi IP kết nối tới CSDL (xem mục 6). Rủi ro này có từ trước, lần phát hành này không tạo ra nó, nhưng cần chủ dự án xử lý.

Đây là báo cáo thủ công, ghi lại kết quả tại thời điểm kiểm tra, không phải hệ thống giám sát trực tiếp.

## 1. Cổng phát hành

| Cổng | Kết quả | Bằng chứng |
|---|---|---|
| Bản sao lưu mới nhất còn truy cập được | Đạt | `smarthome_v4_rev3_20261209T102202Z.dump`: `sha256sum -c` đạt, `pg_restore --list` đọc được 15 mục dữ liệu bảng, thư mục chỉ tài khoản chủ dự án có quyền |
| Đủ mới cho lần triển khai | Đạt | Chụp lúc 10:22:02 UTC, triển khai lúc 10:30:00 UTC (cách 8 phút) |
| Đã gỡ quyền IP tạm thời trên CSDL | Đạt | Danh sách "PostgreSQL Inbound IP Rules" của CSDL rỗng (xem lưu ý về quy tắc workspace ở mục 6) |
| Đã xóa biến môi trường kết nối sao lưu | Đạt | `SMARTHOME_BACKUP_DATABASE_URL` không có ở cả ba phạm vi Process, User, Machine trên máy đã dùng để sao lưu |
| SHA phát hành và khả năng fast-forward | Đạt | `9be4940` = `origin/main`; `deploy/render-demo` cũ (`e7ad33a`) là tổ tiên của nó; CI `checks` và `docker` trên SHA này đều thành công |
| Trợ lý AI chạy mô hình thật (live LLM) vẫn tắt | Đạt | Dịch vụ có 10 biến môi trường, không biến nào là `SMARTHOME_LLM_*`, Gemini hay Anthropic; workspace không có Environment Group nào; mặc định trong code là `llm_provider = "none"` |
| Giữ tài liệu khôi phục chưa commit | Đạt | `DATABASE_BACKUP_RECOVERY.md` được đưa nguyên vẹn vào PR tài liệu này |

## 2. Triển khai

```mermaid
sequenceDiagram
    participant Dev as Máy phát hành
    participant GH as GitHub
    participant R as Render
    participant DB as PostgreSQL (Render)
    Dev->>GH: push 9be4940 → deploy/render-demo (fast-forward, không force)
    GH->>R: Auto-Deploy (một lần duy nhất)
    R->>R: build Docker, khởi động phiên bản mới
    R->>DB: nâng lược đồ 3 → 6
    Note over R: phiên bản mới chờ (standby) đến khi phiên bản cũ nhả khóa
    R->>DB: lấy khóa phiên bản, seed demo đã tồn tại
    R-->>GH: deployment 8406489254 = success
```

| Mốc (UTC) | Sự kiện |
|---|---|
| 10:30:00 | Push `e7ad33a..9be4940` lên `deploy/render-demo` |
| 10:30:03 | GitHub tạo deployment `8406489254` (duy nhất cho SHA này) |
| 10:30:51 | Log: `public demo: applied migrations [4, 5, 6]` |
| 10:30:52 | Phiên bản cũ tắt; Render báo "Your service is live" |
| 10:30:54 | Log: `standby: database instance lock acquired; starting` |
| 10:30:58 | Log: `public demo: seed exists` |
| 10:31:04 | Trạng thái deployment trên GitHub: `success`; Render: "Deploy live for 9be4940" |

Không kích hoạt deploy thủ công, không chạy lại các kiểm thử tích hợp hay migration đã hoàn tất trước đó.

## 3. Bằng chứng migration

- Trên production: log ứng dụng ghi `applied migrations [4, 5, 6]`. Sau đó, các API dùng bảng mới đều trả 200: `scenes`, `plans`, `ai_interactions` (danh sách và tổng hợp quản trị).
- Trước phát hành, trên CSDL tạm khôi phục từ bản sao lưu: chu trình 3 → 6 → 3 → 6 đạt, 15 bảng V4 khớp nguồn ở mọi giai đoạn. Chi tiết ở [DATABASE_BACKUP_RECOVERY.md](DATABASE_BACKUP_RECOVERY.md).

## 4. Smoke test production

Chỉ dùng ba tài khoản demo tổng hợp. Số thao tác ghi tối thiểu: bật rồi tắt lại một đèn giả lập (đèn phòng ngủ), và 3 yêu cầu tới trợ lý AI đang tắt.

| Hạng mục | Kết quả | Chi tiết |
|---|---|---|
| Health và giao diện | Đạt | `/health` → `{"status":"ok"}`, trang chủ 200 |
| Đăng nhập demo owner, member, guest | Đạt | Cả ba 200; truy cập không đăng nhập → 401 |
| Điều khiển thiết bị giả lập | Đạt | Owner gửi lệnh `on_off` → 202 → `succeeded`; đèn được trả về trạng thái tắt như trước |
| Đồng bộ dashboard và 3D | Đạt | Sau khi tắt trên dashboard, điểm 3D hiển thị "Đèn phòng ngủ: Tắt" |
| WebSocket | Đạt | Kết nối với subprotocol `smarthome.realtime.v1`, nhận `snapshot` rồi `command.updated` cho đúng thiết bị |
| Lịch sử lệnh | Đạt | API 200; giao diện hiển thị hai lệnh thử ở 17:33 và 17:34 (giờ Việt Nam) |
| Danh sách cảnh và giới hạn ghi của demo | Đạt | Liệt kê cảnh 200; tạo cảnh bằng tài khoản demo → 403 `DEMO_SESSION_LIMITED` ở cả ba vai trò |
| Trợ lý AI khi tắt mô hình thật | Đạt | API trả `status: llm_unavailable`, không có bước nào và `can_run: false`; giao diện hiện "Trợ lý AI chưa sẵn sàng" |
| Owner vào Governance Dashboard | Đạt | API tổng hợp và danh sách 200; trang "Quản trị AI" hiển thị số liệu |
| Giới hạn member và guest | Đạt | API quản trị AI → 403; không có mục "Quản trị AI" trên menu; guest không có công tắc điều khiển |
| Lộ bí mật | Không phát hiện | Không thấy khóa API, chuỗi kết nối hay mật khẩu demo trong HTML, bundle JS và phản hồi phiên |
| Lỗi máy chủ lặp lại hoặc lỗi lược đồ | Không có | Log ứng dụng trong 1 giờ: không có `ERROR` và không có phản hồi 5xx từ ứng dụng. Các phản hồi 503 duy nhất là Render thăm dò phiên bản đang standby trong lúc bàn giao, đúng thiết kế |

## 5. Sao lưu và khôi phục

- Hai bản sao lưu V4 (revision 3) ngày 2026-12-09 đều đạt kiểm tra checksum, khôi phục và so khớp 15/15 bảng.
- Bản mới nhất được kiểm tra lại ngay trước khi phát hành (mục 1).
- Bản sao lưu nằm ngoài repo (`<BACKUP_DIR>`). Không commit bản sao lưu, chuỗi kết nối hay dữ liệu dòng.
- Quy trình và giới hạn: [DATABASE_BACKUP_RECOVERY.md](DATABASE_BACKUP_RECOVERY.md).
- **Quay lui:** không hạ cấp riêng ứng dụng khi CSDL đang ở revision 6. Nếu cần quay về V4, cách an toàn là khôi phục bản sao lưu vào CSDL mới rồi trỏ phiên bản V4 vào đó. Đây là thao tác phá hủy và cần Giám đốc phê duyệt riêng.

## 6. Giới hạn còn lại

| Giới hạn | Ảnh hưởng | Việc tiếp theo |
|---|---|---|
| **Quy tắc mạng workspace `0.0.0.0/0`.** Trang Networking của CSDL ghi "Affected by: Workspace" với nguồn `0.0.0.0/0`, nên ai có thông tin đăng nhập đều kết nối được từ Internet. Điều này trái với chú thích `ipAllowList: []` trong `render.yaml` | Mật khẩu CSDL do Render sinh và dữ liệu chỉ là dữ liệu tổng hợp, nhưng lớp bảo vệ mạng không như thiết kế | Chủ dự án xem lại quy tắc mạng cấp workspace trên Render (thay đổi này có thể ảnh hưởng dịch vụ khác) |
| CSDL gói miễn phí hết hạn ngày 2027-01-07 | Demo mất dữ liệu nếu không nâng gói hoặc di chuyển CSDL | Quyết định trước ngày hết hạn |
| Bảng quản trị AI tính `llm_unavailable` là "Lỗi hệ thống 100%" / "Lỗi nhà cung cấp AI" | Dễ hiểu nhầm khi trợ lý cố ý bị tắt | Cân nhắc tách nhãn "AI chưa bật" |
| Một ngoại lệ React `removeChild` trên console khi chuyển trang | Giao diện vẫn hoạt động tiếp; chưa rõ nguyên nhân (có thể do tiện ích trình duyệt) | Theo dõi, tái hiện trên trình duyệt sạch |
| Gói miễn phí tự ngủ khi không có truy cập | Lần mở đầu có thể chậm 50 giây trở lên | Chấp nhận cho demo |
| Chưa kiểm chứng khôi phục nguyên bản vào một CSDL Render; chưa đo RTO/RPO | Thời gian và mức dữ liệu mất khi khôi phục chưa biết | Xem DATABASE_BACKUP_RECOVERY.md |
| Không có thiết bị vật lý, không bật mô hình AI thật trên demo | Demo chỉ chứng minh luồng giả lập | Ngoài phạm vi lần phát hành này |

## 6.1. Cập nhật sau phát hành (2026-12-09, khoảng 20:50 giờ Việt Nam)

Bảng ở mục 6 giữ nguyên làm hồ sơ tại thời điểm phát hành. Những thay đổi sau đó:

| Hạng mục | Hiện trạng | Bằng chứng và giới hạn |
|---|---|---|
| Quyền truy cập mạng tới CSDL | Chủ dự án đã chỉnh quy tắc. Trang Networking của CSDL hiện ghi "0 IP ranges are allowed from outside of your private network" và "All internet traffic is blocked by PostgreSQL inbound IP rules". Quy tắc workspace `0.0.0.0/0` vẫn được liệt kê ở cấp workspace | **Chỉ là quan sát trên giao diện Render** (đọc, không thay đổi cấu hình). **Chưa** chạy phép thử kết nối PostgreSQL độc lập từ bên ngoài, nên chưa chứng minh được việc chặn ở tầng mạng |
| Thẻ quản trị AI tính "AI chưa bật" là lỗi | Đã sửa trong nhánh `fix/v5-post-release-stabilization`, chưa triển khai | [Bảng điều khiển, mục 3.1](../09_security_and_governance/ai-governance-dashboard/AI_GOVERNANCE_DASHBOARD.md#31-phân-loại-kết-quả-theo-bằng-chứng-v501) |
| Ngoại lệ React `removeChild` | Đã tái hiện trên demo (mở 3D rồi đổi vai trò), tìm ra nguyên nhân gốc và sửa trong cùng nhánh, chưa triển khai | [DIGITAL_TWIN_3D.md, mục 9](../04_ui_ux_and_frontend/DIGITAL_TWIN_3D.md#9-lớp-gắn-nhãn-3d-và-lỗi-removechild-v501-2026-12-09) |

## 7. Kết luận

**GO** cho bản demo portfolio công khai V5 tại https://smart-home-future-demo.onrender.com/. Mọi cổng bắt buộc đều đạt và smoke test không có lỗi chặn. Giới hạn đầu tiên ở mục 6 là rủi ro bảo mật cần chủ dự án xử lý, nhưng không chặn bản demo dùng dữ liệu tổng hợp. Kết luận này không phải đánh giá sẵn sàng cho sản phẩm thương mại.
