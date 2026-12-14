# Phase 7A: kịch bản trình diễn portfolio (Smart Home Future)

**Ngày:** 2026-12-14
**Đối tượng:** người xem portfolio, giảng viên, nhà tuyển dụng
**Thời lượng đề xuất:** 10 đến 12 phút cho bảy kịch bản
**Trạng thái kiểm chứng:** xem bảng ở mục 3. Chỉ trình bày những kịch bản đã có bằng chứng, và nêu rõ giới hạn.

---

## 1. Tóm tắt trình diễn

Smart Home Future là hệ thống nhà thông minh **trên thiết bị mô phỏng**. Trợ lý tiếng Việt có thể đề xuất hành động, nhưng **không bao giờ điều khiển thiết bị trực tiếp**. Mọi lệnh đi qua một đường duy nhất có kiểm tra quyền, có xác nhận khi rủi ro cao, và có nhật ký.

```mermaid
flowchart LR
  U["Người dùng<br/>tiếng Việt"] --> T["Trợ lý<br/>đề xuất kế hoạch"]
  T --> P["Kiểm tra quyền<br/>và rủi ro"]
  P -->|Cần xác nhận| C["Người dùng xác nhận"]
  P -->|Đủ điều kiện| X["Đường lệnh duy nhất"]
  C --> X
  X --> S["Thiết bị mô phỏng"]
  X --> L["Nhật ký"]
  style S fill:#e6f4ea,stroke:#1e7b3a
```

**Thông điệp cốt lõi:** trợ lý đề xuất, còn hệ thống kiểm soát và ghi lại.

---

## 2. Chuẩn bị trước buổi trình diễn

| Việc | Lệnh hoặc thao tác | Ghi chú |
|---|---|---|
| Khởi động API (chế độ phát triển, cục bộ) | `SMARTHOME_ENVIRONMENT=local SMARTHOME_DEV_IDENTITY_ENABLED=true SMARTHOME_LIVING_HOME_ENABLED=true SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173 python -m uvicorn smarthome.api.main:app --port 8000` | Chế độ bộ nhớ, dữ liệu mất khi dừng |
| Khởi động giao diện | `cd web && npx vite --port 5173 --strictPort` | Vite chuyển tiếp `/api` tới cổng 8000 |
| Mở trình duyệt | `http://localhost:5173/` | Dùng Chrome để khớp bằng chứng |
| Hoặc chạy container production cục bộ | `docker build -t smart-home-future:sprint1 .` rồi `bash scripts/docker_smoke.sh` | Kiểm tra cấu hình production |
| Bản công khai | `https://smart-home-future-demo.onrender.com/` | **Gói miễn phí ngủ sau 15 phút.** Lần mở đầu có thể chậm khoảng 30 đến 60 giây. Mở trước buổi |

**Tài khoản:** dùng vai trò `owner` (chủ nhà) cho các kịch bản chính, `guest` (khách) cho kịch bản phân quyền. Trên môi trường cục bộ, đăng nhập bằng identity phát triển (`X-Dev-User`) qua route giả lập trong trình duyệt. **Đây không phải đăng nhập thật.** Nói rõ điều này khi trình diễn.

---

## 3. Bảy kịch bản và mức kiểm chứng

| Mã | Kịch bản | Bạn sẽ thấy | Đã kiểm chứng ngày 2026-12-14 |
|---|---|---|---|
| **K1** | Xem nhà Living 3D và 2D | Mặt bằng hai tầng, phòng, điểm đánh dấu | **Đạt.** Ảnh chụp xác nhận hiển thị; bước chuyển 2D đạt trong kịch bản quản trị |
| **K2** | Bật đèn bằng điểm đánh dấu | Đèn trần phòng khách bật, trạng thái "Đã xác nhận (mô phỏng)" | **Đạt.** `ownerTurnsLightOn`: nhãn đúng, trạng thái API bật |
| **K3** | Trợ lý: "Bật đèn phòng khách" | Trợ lý đề xuất kế hoạch, người dùng xác nhận, thiết bị đổi trạng thái | **Đạt.** Bảy lệnh tiếng Việt, sáu khớp kỳ vọng; ca còn lại là hành vi đúng (đèn đã tắt) |
| **K4** | Khách yêu cầu tắt đèn | Bị từ chối theo vai trò, thiết bị không đổi | **Chưa xác nhận trên trình duyệt** (M-2). Có kiểm tra API: người không phải thành viên nhận 404 |
| **K5** | "Bật lại đèn đó" (ngữ cảnh ngắn hạn) | Trợ lý nhớ thiết bị vừa nói | **Chưa chạy lại trong 7A.** Có bằng chứng kịch bản từ Phase 6C |
| **K6** | Sở thích nhiệt độ điều hòa cá nhân | Sở thích được áp dụng cho đúng chủ sở hữu | **Chưa chạy lại trong 7A.** Có bằng chứng kịch bản từ Phase 6D |
| **K7** | Lịch sử và phê duyệt | Danh sách kế hoạch, nhật ký, trạng thái xác nhận | **Đạt có giới hạn.** Vòng đời kế hoạch 18/18; ảnh giao diện có sẵn trong `docs/04_ui_ux_and_frontend/assets/v6-1-living/` |

**Quy tắc khi trình diễn:** chỉ nói "Đã kiểm chứng" cho K1, K2, K3 và K7 (một phần). K4 nói "có kiểm tra API, chưa kiểm trên giao diện". K5 và K6 nói "có bằng chứng kịch bản từ các phase trước".

---

## 4. Kịch bản chi tiết

### K1: Nhà Living 3D và 2D (2 phút)

1. Mở trang **Mô hình 3D**, chọn **Nhà Living**.
2. Nói: "Đây là nhà mô phỏng, dữ liệu do máy chủ quản lý. Không có thiết bị thật."
3. Bấm **Sơ đồ 2D**. Chỉ tầng trệt và tầng lầu.
4. Chọn phòng **Phòng khách**. Điểm đánh dấu đèn xuất hiện.

> Lưu ý: chế độ điểm đánh dấu mặc định là **Thông minh**: chỉ hiện điểm cần chú ý và phòng đang chọn. Đây là thiết kế có chủ đích, không phải lỗi.

### K2: Bật đèn bằng điểm đánh dấu (2 phút)

1. Bấm điểm **Đèn trần phòng khách**.
2. Trong ngăn chi tiết, bấm **Bật**.
3. Chỉ nhãn: "Đã xác nhận (mô phỏng). Bật". Nói: "Trạng thái này do máy chủ xác nhận, không phải do giao diện tự nói."

### K3: Trợ lý tiếng Việt (3 phút)

```mermaid
sequenceDiagram
  participant U as Người dùng
  participant A as Trợ lý
  participant P as Kiểm tra quyền
  participant S as Thiết bị mô phỏng
  U->>A: Bật đèn phòng khách
  A->>P: Đề xuất kế hoạch có một bước
  P-->>A: Đủ điều kiện, cần xác nhận
  A-->>U: Hiện kế hoạch chờ xác nhận
  U->>P: Xác nhận
  P->>S: Thực thi qua đường duy nhất
  S-->>U: Trạng thái đã xác nhận
```

1. Mở **Trợ lý**, gõ "Bật đèn phòng khách".
2. Chỉ kế hoạch được tạo và trạng thái chờ xác nhận.
3. Xác nhận. Chỉ kết quả và nhật ký.
4. Nói: "Trợ lý không tự chạy. Đây là bộ định tuyến xác định, không phải mô hình ngôn ngữ thật. Mô hình thật chưa được kiểm chứng."

### K4: Khách bị từ chối (2 phút)

1. Chuyển sang vai trò **khách**.
2. Thử bật đèn. Nói: "Khách không có quyền điều khiển."
3. **Giới hạn:** trên trình duyệt, lần kiểm tra song song chưa xanh (M-2). Chỉ khẳng định phần API: người không phải thành viên nhận 404 và không thấy thiết bị nhà Living.

### K5: Ngữ cảnh "đèn đó" (1 phút, không trình diễn trực tiếp)

Nói ngắn: "Trợ lý giữ ngữ cảnh lượt gần nhất, có hạn sống. Bằng chứng nằm trong đánh giá Phase 6C." Không chạy trực tiếp trong 7A.

### K6: Sở thích cá nhân (1 phút, không trình diễn trực tiếp)

Nói ngắn: "Sở thích do người dùng tự đặt, gắn với chủ sở hữu, không học ngầm. Bằng chứng nằm trong đánh giá Phase 6D."

### K7: Lịch sử và phê duyệt (2 phút)

1. Mở **Lịch sử** và **Hoạt động AI**.
2. Chỉ từng bước: người yêu cầu, nguồn (giao diện hay trợ lý), kết quả.
3. Nói: "Mọi thay đổi trạng thái đều có dấu vết."

---

## 5. Những điều không nói

| Không nói | Lý do |
|---|---|
| "Điều khiển thiết bị thật" | Mọi thiết bị là mô phỏng |
| "Mô hình AI chính xác X%" | Chưa có bằng chứng mô hình thật đạt ngưỡng |
| "Chạy trên GPU" hoặc "30 fps" | Mọi số đo là SwiftShader (render CPU); mục tiêu 30 fps chưa xác nhận |
| "Đã kiểm PostgreSQL" | Chưa chạy (M-1) |
| "Tuân thủ pháp luật hay bảo vệ dữ liệu" | Chưa có đánh giá pháp lý (R-08, xóa tài khoản) |
| "Bảo mật đã kiểm toán" | Chỉ có smoke test và rà soát mẫu; tiêu đề bảo mật HTTP còn thiếu (M-3) |

---

## 6. Giới hạn đã biết để nêu khi được hỏi

1. Gói miễn phí của Render ngủ, và CSDL miễn phí hết hạn 2027-01-07.
2. Chế độ điểm đánh dấu mặc định ẩn đèn đã xác nhận trừ khi chọn phòng (thiết kế có chủ đích).
3. Hiệu năng 3D đo trên CPU, chưa đo trên GPU hay thiết bị di động.
4. Firefox và Safari chưa được kiểm.

---

## 7. Lệnh tái lập

```text
# Backend và kiểm tra
python -m ruff check . && python -m ruff format --check .
python -m pytest tests -q --basetemp=<thư mục ghi được>
python eval/scripts/run_eval.py
python eval/scripts/release_gate.py --json-out <tệp JSON>

# Giao diện
cd web && npm run typecheck && npx vitest run && npm run build

# Trình duyệt (cần API và Vite đang chạy)
NODE_PATH=web/node_modules node web/qa/cp3-smoke.mjs
NODE_PATH=web/node_modules PHASE_PREFIX=<tiền tố> OUT_DIR=<thư mục> node web/qa/phase5b-governance.mjs

# Container
docker build -t smart-home-future:sprint1 .
PYTHON=python bash scripts/docker_smoke.sh smart-home-future:sprint1
```

Bằng chứng của phiên này: `eval/results/phase7a/` và `eval/results/phase7a/browser/`.
