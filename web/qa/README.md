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
| `cp3-smoke.mjs` | Vòng đời kế hoạch trợ lý: hủy rõ ràng, hỏi lại khi từ chối mơ hồ, thay thế có xác nhận, tải lại, cô lập người dùng (máy tính và điện thoại). Đối chiếu từng bước với trạng thái kế hoạch trên máy chủ | `OUT_DIR` (mặc định `shots`). Yêu cầu API chạy `SMARTHOME_DEV_IDENTITY_ENABLED=true`, Vite ở cổng 5173, và bắt đầu từ trạng thái bộ nhớ sạch |

Ví dụ: `BASE_URL=http://127.0.0.1:4173/ OUT_DIR=C:\tmp\shots node poc-shots.mjs`

`CHROME_PATH` có thể trỏ tới Chrome khác. Mặc định là đường dẫn Chrome trên Windows.

## Giới hạn

- Phiên đăng nhập là **route giả lập** phía trình duyệt. Dữ liệu và lệnh vẫn đi qua API thật bằng identity phát triển (`X-Dev-User`). Đây không phải đăng nhập thật.
- FPS đo bằng SwiftShader chỉ là tham khảo, không phải hiệu năng phần cứng thật.
- Cần API chạy với `SMARTHOME_ALLOWED_ORIGINS` chứa origin của trang đang chụp, nếu không WebSocket bị từ chối.

## Phase 5B closeout (V6.1)

Các script dưới đây chạy tuần tự, mỗi lúc một trình duyệt. Cần API ở `127.0.0.1:8000` (có `SMARTHOME_LIVING_HOME_ENABLED=true` và `SMARTHOME_DEV_IDENTITY_ENABLED=true`) và Vite ở `BASE_URL`. Chạy từ thư mục `web/`. Mỗi lần chạy dùng `PHASE_PREFIX` hoặc `OUT_FILE` riêng để không ghi đè bằng chứng cũ.

| Script | Mục đích | Kết quả ghi vào |
|---|---|---|
| `phase5b-lighting-lifecycle.mjs` | Vòng đời renderer: nhàn rỗi, bật/tắt đèn, đổi giờ, chất lượng, tầng, chuyển nhà, xoay camera | `OUT_FILE` |
| `phase5b-closeout-light-sequence.mjs` | Chạy từng bước của lệnh bật/tắt đèn, có hoặc không chờ trang sẵn sàng, để tìm bước lỗi | `OUT_FILE` |
| `phase5b-closeout-probe-2d.mjs` | Đo thời gian từ lúc bấm nút 2D đến khi marker xuất hiện | `OUT_FILE` |
| `phase5b-closeout-assistant.mjs` | Trợ lý AI qua bộ định tuyến xác định, lệnh tiếng Việt, rồi đọc lại trạng thái và nhật ký | `OUT_FILE`, `PHASE_PREFIX` |
| `phase5b-closeout-mobile-legacy.mjs` | Smoke test 390 × 844: nhà Living, đèn qua marker, chuyển sang Legacy Home, điều khiển thiết bị Legacy, quay lại | `OUT_FILE`, `PHASE_PREFIX` |
| `phase5b-closeout-house-switch-probe.mjs` | Đọc không thay đổi trạng thái: kiểm tra chuyển nhà trên màn hình điện thoại (phát hiện lỗi quay về trang chủ) | stdout |
| `phase5b-closeout-canvas-probe.mjs` | Đọc không thay đổi trạng thái: liệt kê canvas WebGL của trang 3D | stdout |
| `phase5b-governance.mjs` | Kiểm thử quản trị trên luồng đèn (từ chối theo vai trò, cô lập người dùng và nhà, thời gian mô phỏng không gửi lệnh) | `PHASE_PREFIX` |

Ví dụ lệnh tái lập:

```bash
cd web
PHASE_PREFIX=phase5b-closeout-lifecycle OUT_FILE=../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-lifecycle.json node qa/phase5b-lighting-lifecycle.mjs
PHASE_PREFIX=phase5b-closeout-assistant-run4 OUT_FILE=../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-assistant-run4.json node qa/phase5b-closeout-assistant.mjs  # đặt tiền tố mới cho mỗi lần chạy
PHASE_PREFIX=phase5b-closeout-mobile-final2 OUT_FILE=../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-mobile-legacy-final2.json node qa/phase5b-closeout-mobile-legacy.mjs
PHASE_PREFIX=phase5b-closeout-governance node qa/phase5b-governance.mjs
python qa/phase5b-lighting-brightness.py ../docs/04_ui_ux_and_frontend/assets/v6-1-living phase5b-closeout-wall1 ../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-wall1-brightness.json --overlay ../docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-closeout-wall1-roi-overlay.png
```

Giới hạn: đo bằng SwiftShader (WebGL phần mềm), không phải GPU thật. Các số thời gian chờ là số đo trên máy này. Phiên đăng nhập vẫn là route giả lập phía trình duyệt; dữ liệu và lệnh đi qua API thật.

## Phase 5E (V6.1)

Chạy từ `web/` với API có `SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173` (thiếu biến này, realtime bị từ chối với HTTP 403) và Vite ở cổng 5173. Mỗi lần chạy dùng `RUN_ID` mới; không ghi đè bằng chứng cũ.

| Script | Mục đích | Kết quả ghi vào |
|---|---|---|
| `phase5e-markers.mjs` | Chụp khung tầng lầu và phòng làm việc (`SCENARIO=upper` hoặc `study`) để so sánh điểm đánh dấu trước và sau khi sửa | `phase5e-<RUN_ID>-<scenario>.*` |
| `phase5e-television.mjs` | Tivi bật giữa trưa, bật ban đêm, tắt ban đêm qua lệnh thật | `phase5e-<RUN_ID>-tv.*` |
| `phase5e-master-ac.mjs` | Điều hòa phòng ngủ chính tắt và bật làm mát, từ camera phòng. Thân máy không nằm trong khung (xem mục 18.25.3) | `phase5e-<RUN_ID>-master-ac.*` |
| `phase5e-assistant-appliances.mjs` | 13 ca lệnh trợ lý cho tivi, quạt và hai điều hòa qua thẻ kế hoạch thật. `ONLY=key1,key2` chạy một phần | `phase5e-assistant-appliances-<RUN_ID>-run.json` |

Lỗi chạy ghi vào `*-diagnostics.json` và ảnh kèm, không xóa. Đánh giá trợ lý dùng bộ định tuyến xác định, không phải nhà cung cấp LLM.

### Phase 5E: kịch bản tích hợp và chẩn đoán bổ sung

| Script | Mục đích | Lệnh chạy | Bằng chứng |
|---|---|---|---|
| `phase5e-device-focus.mjs` | Góc nhìn thiết bị cho điều hòa phòng ngủ chính; `MODE=cool\|dry` | `RUN_ID=f3 MODE=dry node qa/phase5e-device-focus.mjs` | `phase5e-f1-*`, `phase5e-f3-*` (`f2` có nhãn sai, giữ nguyên) |
| `phase5e-marker-modes.mjs` | Ba chế độ điểm đánh dấu trên hai tầng và trong phòng khách | `RUN_ID=k1 node qa/phase5e-marker-modes.mjs` | `phase5e-k1-markers-*` |
| `phase5e-room-audit.mjs` | Kiểm toán 11 phòng trong nhà, ngày và đêm, cùng hai góc tầng | `RUN_ID=r1 node qa/phase5e-room-audit.mjs` | `phase5e-r1-audit-*` |
| `phase5e-integrated.mjs` | Kịch bản A đến H, chất lượng, quạt, giảm chuyển động, đổi nhà | `RUN_ID=s1 node qa/phase5e-integrated.mjs` | `phase5e-s1-int-*` |
| `phase5e-fan-render.mjs` | Số khung khi quạt bật, giảm chuyển động và tắt (SwiftShader, chỉ mang tính gợi ý) | `RUN_ID=p2 node qa/phase5e-fan-render.mjs` | `phase5e-p1-fan.json` (trước sửa), `phase5e-p2-fan.json` |
| `phase5e-no-command-check.mjs` | Đếm POST khi đổi tầng, thời gian, chất lượng, chế độ điểm đánh dấu, phòng và thiết bị (kỳ vọng 0) | `RUN_ID=g1 node qa/phase5e-no-command-check.mjs` | `phase5e-g1-nocommand.json` |

Các script cần API với `SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173` để realtime kết nối. Chạy tuần tự, không song song. Mỗi lần chạy có `RUN_ID` riêng để không ghi đè bằng chứng cũ.
