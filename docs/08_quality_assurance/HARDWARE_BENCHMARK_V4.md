# Hướng dẫn đo hiệu năng 3D trên phần cứng thật (V4)

Trạng thái: **chưa thực hiện**. Tài liệu này để chủ sản phẩm hoặc người kiểm thử chạy trên máy có GPU. Mục tiêu 30 fps **chưa được xác nhận**.

## 1. Tóm tắt

| Câu hỏi | Trả lời |
|---|---|
| Số fps hiện có là gì? | Đo bằng GPU phần mềm SwiftShader. Chỉ phản ánh máy kiểm không có GPU. Không dùng làm kết luận hiệu năng. |
| Cần làm gì để có số thật? | Chạy `web/qa/perf2.mjs` với `GPU_MODE=hardware` trên máy có GPU, trình duyệt xác nhận tăng tốc phần cứng. |
| Đạt khi nào? | Trung bình ≥ 30 fps trong 3 lần đo liên tiếp, trên ít nhất một máy desktop và một máy di động đại diện. |

## 2. Chuẩn bị (một lần)

| Mục | Yêu cầu |
|---|---|
| Máy | Có GPU rời hoặc GPU tích hợp hiện đại. Ghi lại model GPU, driver, RAM. |
| Trình duyệt | Google Chrome bản ổn định mới nhất. Ghi lại số phiên bản. |
| Node.js | Phiên bản 20 trở lên. |
| Nguồn điện | Cắm sạc (laptop). Tắt chế độ tiết kiệm pin. |
| Ứng dụng nền | Đóng các ứng dụng nặng (game, video, trình biên tập lớn). |
| Công cụ đo | `playwright-core` cài **ngoài repo**: `mkdir C:\tmp\qa-tools && cd C:\tmp\qa-tools && npm init -y && npm install playwright-core` |

## 3. Chạy ứng dụng cục bộ

Từ thư mục gốc repo, trên nhánh `ui/redesign-v4`:

```
cd web
npm ci
npm run build
npx vite preview --port 4173
```

API (cửa sổ khác, từ thư mục gốc):

```
set SMARTHOME_DEV_IDENTITY_ENABLED=true
set SMARTHOME_ALLOWED_ORIGINS=http://localhost:4173,http://127.0.0.1:4173
python -m uvicorn smarthome.api.main:app --host 127.0.0.1 --port 8000
```

Kiểm tra: mở `http://localhost:4173/` trong Chrome và thấy dashboard có dữ liệu demo.

## 4. Xác nhận tăng tốc phần cứng

1. Mở Chrome, vào `chrome://gpu`.
2. Tìm mục **Graphics Feature Status**. Dòng **WebGL** và **WebGL2** phải là **Hardware accelerated**.
3. Nếu thấy **Software only** hoặc **SwiftShader**, kết quả không hợp lệ. Kiểm tra lại driver và cờ trình duyệt, không tiếp tục đo.

Script in ra `renderer`. Chuỗi này **không được** chứa `SwiftShader`. Ví dụ hợp lệ: tên GPU như `ANGLE (NVIDIA, ...)`, `ANGLE (Intel, ...)`, `Apple M...`.

## 5. Chạy benchmark

```
cd C:\tmp\qa-tools
set GPU_MODE=hardware
set BASE_URL=http://localhost:4173/
node <đường_dẫn_repo>\web\qa\perf2.mjs
```

Chạy **ba lần liên tiếp**, ghi lại từng kết quả. Script in một dòng JSON, ví dụ:

```
{"dashboardTransferKB":297,"modelTransferKB":2667,"modelFiles":[...],"fps4s":...,"jsHeapMB":...,"renderer":"..."}
```

Trường `fps4s` là số khung hình mỗi giây trong 4 giây trên trang 3D, trung bình. Trường `renderer` phải khớp mục 4.

## 6. Ghi nhận kết quả

Điền vào bảng sau cho từng máy:

| Máy | GPU | Driver | Chrome | Độ phân giải | DPR | Lần 1 fps | Lần 2 fps | Lần 3 fps | Trung bình | Renderer hợp lệ |
|---|---|---|---|---|---|---|---|---|---|---|
| (điền) | | | | | | | | | | Có / Không |

Kèm theo: ảnh chụp `chrome://gpu` và kết quả JSON của ba lần chạy.

## 7. Tiêu chí đạt

- [ ] `renderer` không chứa `SwiftShader` (phần cứng đã được dùng).
- [ ] Trung bình ≥ 30 fps trên máy desktop đại diện.
- [ ] Trung bình ≥ 30 fps trên máy di động đại diện (nếu có), hoặc ghi rõ không kiểm.
- [ ] Ba lần đo có độ lệch dưới 15%. Nếu lớn hơn, đo lại và ghi nguyên nhân.

Nếu không đạt: ghi con số, máy, và không tự suy diễn. Đây là dữ liệu để quyết định tối ưu thêm.

## 8. Giới hạn

- Script đo trên trang 3D cục bộ, không đo qua mạng thật.
- Script không đo được trên iOS Safari hoặc Android Chrome thật. Cần đo tay trên thiết bị đó.
- Chỉ đo fps và tải. Không đo nhiệt độ hay mức tiêu thụ pin.
