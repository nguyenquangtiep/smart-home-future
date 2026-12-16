# Script kiểm tra và chụp ảnh (QA)

Các script này chạy trình duyệt Chrome thật qua `playwright-core`. Không nằm trong `package.json`, không thuộc bản build production.

## Cài đặt (một lần, ngoài repo)

```
mkdir C:\tmp\qa-tools && cd C:\tmp\qa-tools && npm init -y && npm install playwright-core
```

Chỉnh `NODE_PATH` hoặc sao chép thư mục `web/qa` vào thư mục đó.

## Cách chạy

| Script | Mục đích | Biến môi trường |
|---|---|---|
| `poc-shots.mjs` | Chụp 3D sạch, có điểm điều khiển, phòng khách (desktop 2x) và mobile | `BASE_URL`, `OUT_DIR` |
| `perf2.mjs` | Đo tải trang dashboard và trang 3D, FPS (SwiftShader), heap JS | `BASE_URL` |
| `r6-role-tab-fallback.mjs` | Trang đang mở sau khi đổi vai trò demo: sáu chuyển đổi bị cấm (Chủ nhà → Khách từ Trợ lý, Phê duyệt, Hoạt động AI, Lịch sử; Chủ nhà → Thành viên từ Phê duyệt, Hoạt động AI) về Tổng quan ngay, không còn vùng nội dung trống; Thành viên giữ Lịch sử và Trợ lý; đổi lại vai trò mạnh hơn không mở lại trang bị cấm; Khách không có trang được bảo vệ trong DOM (máy tính và điện thoại) | `BASE_URL` (chỉ `http://` trên 127.x.x.x hoặc `[::1]`, không thông tin đăng nhập; sai thì dừng trước khi mở trình duyệt), `OUT`. Yêu cầu API cục bộ `SMARTHOME_DEV_IDENTITY_ENABLED=true` và Vite. Không gửi lệnh nào |
| `r6-lock-attention.mjs` | Mục "Cần chú ý" cảnh báo khóa cửa đang báo mở khóa (trạng thái mới, `confirmed` hoặc `simulated`) cho Chủ nhà và Thành viên; bấm cảnh báo mở ngăn chi tiết sẵn có, khóa lại bằng nút "Khóa" chuẩn, cảnh báo biến mất khi khóa báo đã khóa; Khách không thấy cảnh báo, kể cả với dữ liệu giả lập chưa ẩn (máy tính và điện thoại) | `BASE_URL`, `API_URL` (mặc định `http://127.0.0.1:8765`; cả hai chỉ `http://` loopback dạng số, không thông tin đăng nhập, API không theo chuyển hướng), `OUT`. Chỉ gửi lệnh khi khóa là thiết bị của bộ mô phỏng (nguồn `simulated`); đổi trạng thái khóa trong bộ nhớ của API cục bộ |
| `history-trace-check.mjs` | Trang Lịch sử (retest #6, #7): cột "Nguồn & duyệt" phân biệt thủ công, kế hoạch Trợ lý, cảnh, tự động hóa và bản ghi cũ; người gửi và người duyệt chỉ hiện nhãn tài khoản demo, "Bạn" hoặc mã che; lệnh mở khóa đã hoàn tất không còn ghi "cần chủ nhà xác nhận"; nút "Mở Phê duyệt" chỉ cho chủ nhà ở dòng đang chờ; khách không có Lịch sử (máy tính 1440 px và điện thoại 360 px) | `BASE_URL` (chỉ `http://` loopback dạng số, kiểm tra trước khi mở trình duyệt), `OUT` (mặc định `C:/tmp/history-trace-shots`). Cần API cục bộ `SMARTHOME_DEV_IDENTITY_ENABLED=true` và Vite. Chỉ `command-history` và phiên đăng nhập trả từ dữ liệu tổng hợp; mọi yêu cầu không phải đọc làm script thất bại |
| `cp3-smoke.mjs` | Vòng đời kế hoạch trợ lý: hủy rõ ràng, hỏi lại khi từ chối mơ hồ, thay thế có xác nhận, tải lại, cô lập người dùng (máy tính và điện thoại). Đối chiếu từng bước với trạng thái kế hoạch trên máy chủ | `OUT_DIR` (mặc định `shots`). Yêu cầu API chạy `SMARTHOME_DEV_IDENTITY_ENABLED=true`, Vite ở cổng 5173, và bắt đầu từ trạng thái bộ nhớ sạch |

Ví dụ: `BASE_URL=http://127.0.0.1:4173/ OUT_DIR=C:\tmp\shots node poc-shots.mjs`

`CHROME_PATH` có thể trỏ tới Chrome khác. Mặc định là đường dẫn Chrome trên Windows.

## Giới hạn

- Phiên đăng nhập là **route giả lập** phía trình duyệt. Dữ liệu và lệnh vẫn đi qua API thật bằng identity phát triển (`X-Dev-User`). Đây không phải đăng nhập thật.
- FPS đo bằng SwiftShader chỉ là tham khảo, không phải hiệu năng phần cứng thật.
- Cần API chạy với `SMARTHOME_ALLOWED_ORIGINS` chứa origin của trang đang chụp, nếu không WebSocket bị từ chối.

## Bộ QA Living đã gỡ (lưu trữ)

Các script kiểm thử và đo đạc của Living Home (Phase 5A đến 6F) đã được gỡ khỏi nhánh này cùng với tính năng.
Chúng vẫn có trong Git tại commit `8bc9768`, ví dụ `git show 8bc9768:web/qa/phase5b-governance.mjs`.
Bằng chứng lịch sử (ảnh và số đo đã chụp) vẫn được giữ trong `docs/04_ui_ux_and_frontend/assets/v6-1-living/`
và `eval/results/`, không bị xóa. Không chạy lại các script cũ trên nhánh hiện tại: chúng gọi `home-living` và
các thiết bị `lh-*`, là dữ liệu không còn được tạo.

Các script còn lại trong thư mục này dùng nhà mẫu cơ bản (`home-demo`): `poc-shots.mjs`, `perf2.mjs`, `cp3-smoke.mjs`.
