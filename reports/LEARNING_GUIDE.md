# Hướng dẫn học từ repository

> **Tóm tắt.** Học theo code đã có, rồi so sánh với thiết kế chưa triển khai. Bài tập mặc định chỉ dùng simulator/lab cô lập; không thao tác thiết bị nguy hiểm hoặc cần chi phí. [Walkthrough](SYSTEM_WALKTHROUGH.md) là bản đồ xử lý chung, [mục lục](../docs/README.md) dẫn tài liệu theo bộ phận.

```mermaid
flowchart LR
    R["Yêu cầu"] --> D["Thiết kế và trade-off"] --> C["Code hiện có"] --> T["Test và evidence"] --> L["Giới hạn và bài tập"]
```

## 1. Product và BA

Nguồn chuyên biệt: PRODUCT_VISION/PRD/TRACEABILITY trong docs/02_product_and_ba. Phân biệt pain point giả định với phỏng vấn đã xác minh; bài tập viết một giả thuyết có điều kiện bác bỏ, không dựng số liệu thị trường.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Product và BA, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 2. Requirements engineering

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Requirements engineering, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 3. Kiến trúc phần mềm

Nguồn chuyên biệt: docs/03_architecture/ARCHITECTURE.md và ADR0001/0003/0006. Vẽ phụ thuộc domain→gateway/control/persistence theo import thật; hỏi vì sao một instance lock cần trước recovery; thử khởi động instance thứ hai chỉ trên DB lab.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Kiến trúc phần mềm, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 4. Backend

Đọc src/smarthome/control/execution.py submit_command, _dispatch, on_report; đối chiếu api/routes/homes.py. Bài tập trace một Idempotency-Key, ca reuse khác payload và DB lỗi trước side effect, giữ nguyên source production.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Backend, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 5. Database

Đọc persistence/migrations/0001…0003 và config_store.py. Thử FK chéo nhà/version conflict trên DB throwaway bằng test_config_store; giải thích transaction trước tác động khác best-effort sau tác động.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Database, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 6. Authentication/RBAC

Đọc auth/service.py, passwords.py, api/security.py; chạy test_auth_api và test_hasher_cancellation. Giải thích cookie HttpOnly/Secure/Strict, Origin+CSRF và vì sao hủy coroutine không dừng worker băm.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Authentication/RBAC, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 7. IoT và Home Assistant

Đọc gateway/base.py/simulator.py và LLD P0-09 trong docs/03_architecture/lld. Bài tập so entity last_updated với freshness từng capability, report→unavailable→ACK; không dùng service success làm quan sát vật lý.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của IoT và Home Assistant, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 8. WebSocket/realtime

Đọc LLD P0-08, ADR0007 và AC-08; chưa có source realtime. Bài tập lập timeline snapshot/attach/seq gap và queue overflow; giải thích vì sao client chậm không được chặn control.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của WebSocket/realtime, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 9. Frontend

Nguồn: docs/04_ui_ux_and_frontend/product/ui-desktop.md và VISUAL_DESIGN_STANDARD. Chưa có React source. Bài tập thiết kế trạng thái pending/offline/unknown có nhãn chữ, không hiển thị desired như confirmed.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Frontend, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 10. Digital Twin3D

Đọc DIGITAL_TWIN_3D và domain/models.py Placement/Room. Bài tập vẽ biến đổi tọa độ và phân biệt placement trình bày với device control; không coi mockup SVG là giao diện đã chạy.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Digital Twin3D, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

**Bài học V6.1 (Phase 5B):** trạng thái hiển thị phải tách khỏi phản hồi theo người dùng. Nhãn "Không được phép" là phản hồi trong phiên, không phải trạng thái thiết bị. Khi cần lưu lại, dùng lịch sử lệnh và nhật ký, đừng đưa vào hợp đồng trạng thái. Xem [mục 18.16.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

**Bài học V6.1 (cổng trạng thái):** một phản hồi bị trì hoãn không được ghi vào nhà khác chỉ vì component còn tồn tại. Kiểm tra mã nhà trên từng phản hồi; đừng chỉ dựa vào việc remount. Xem [mục 18.16.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## 11. AI Agent

Đọc agent/graph.py/nodes.py/tools.py và docs/06_ai_engineering/AI_AGENT_DESIGN.md. Chạy eval hiện có, phân biệt phân loại lời chào theo luật với structured planner; đề xuất plan không đồng nghĩa có tool thực thi.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của AI Agent, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 12. Automation

Đọc AUTOMATION_ENGINE và policy.py Origin.AUTOMATION. Automation/conflict chưa code. Bài tập thiết kế scene dừng khi chưa xác minh và xung đột rule, không tự động hóa unlock hoặc tải nguy hiểm.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Automation, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 13. Data Governance

Đọc SECURITY_AND_SAFETY và DATABASE_DESIGN: retention commands/audit, token hash và secret_ref. Lập sơ đồ dữ liệu cá nhân đi qua login/audit, đề xuất tối thiểu hóa dữ liệu mà không tự xóa evidence.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Data Governance, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 14. AI Governance

Đọc AI_AGENT_DESIGN và policy thuần: prompt injection không tạo quyền mới, chỉ gửi ngữ cảnh tối thiểu cho LLM khi có implementation. Bài tập viết ca tên thiết bị chứa chỉ dẫn độc, đánh dấu cơ chế còn planned.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của AI Governance, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 15. Security

Đọc docs/09_security_and_governance và ADR0005/0009. Bài tập threat model browser/backend/HA/cloud, token plaintext và SSRF; phân biệt security recommendation với human risk acceptance và runtime confirmation.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Security, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 16. Testing

Đọc tests/conftest.py, test_docs.py và TESTING_STRATEGY; chạy mandatory PostgreSQL, không cho skipped tests giả PASS. Bài tập tách fixture A, HA lab B và physical C, xác định điều gì mỗi tầng không chứng minh.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Testing, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 17. DevOps

Đọc Dockerfile/docker-compose.yml/.github/workflows/ci.yml và docs/10_devops/DEPLOYMENT.md. Bài tập phân biệt Compose dev với topology production ADR0008 còn Proposed; chỉ thực hành backup/restore trên DB throwaway.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của DevOps, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## 18. Tích hợp hệ thống

Đọc bootstrap.py/api/main.py lifespan và test_startup. Vẽ startup→instance lock→recover→snapshot→reconcile, rồi lỗi DB/HA ở từng đoạn; source chỉ simulator, managed HA lifecycle vẫn planned.

- Mục tiêu: giải thích được trách nhiệm, đầu vào/đầu ra và giới hạn của Tích hợp hệ thống, phân biệt implemented với planned.
- Khái niệm: contract là giao kèo dữ liệu; invariant là điều kiện luôn phải đúng; evidence là bằng chứng có thể chạy lại, không phải nhận định của AI.
- Ví dụ: theo lệnh bật đèn trong walkthrough; xác định bước nào thuộc chuyên môn này, bước nào giao cho bộ phận khác. Với phần chưa có (frontend/3D/HA/AI thật/automation/memory), đọc thiết kế thay vì giả lập kết quả production.
- Nguồn: [tài liệu bộ phận](../docs/README.md), src/smarthome/domain, control, auth, persistence, gateway, api và agent; tests/unit, tests/integration, eval/datasets. Tìm hàm tương ứng theo bảng walkthrough trước khi đọc sâu.
- Quyết định: modular monolith giảm hạ tầng; source state có thể không chứng minh vật lý; local-first vẫn có cloud dependence. Đọc [ADR index](../docs/03_architecture/adr/README.md) và liên kết contract cần cho chương.
- Sơ đồ xử lý: dùng luồng yêu cầu→thiết kế→code→test ở trên, đánh dấu những mũi tên đã có bằng chứng và những mũi tên chỉ là kế hoạch.
- Câu hỏi: dữ liệu nào được tin? Ai sở hữu quyết định? Nếu DB/mạng lỗi trước/sau tác động thì sao? Test chứng minh điều gì và chưa chứng minh điều gì?
- Bài tập: lập bảng input/output/error cho một hàm liên quan; chạy test simulator phù hợp, ghi điều kiện tái lập; đề xuất một ca âm chưa được phủ. Không thay đổi production hoặc nâng trust profile để làm bài tập xanh.

## Thực hành chuyên sâu S2-01

Đọc [hồ sơ thực thi và ba sơ đồ](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) trước, sau đó mở đúng hàm/test được dẫn. Chỉ dùng simulator và PostgreSQL thử nghiệm.

| Chương liên quan | Mục tiêu và khái niệm | Ví dụ source / đánh đổi | Câu hỏi và bài tập |
|---|---|---|---|
| Architecture / Backend | Tách reservation, commit, boundary, ACK, deadline | `execution.py:_dispatch/_send_at_boundary`; durable trước tác động, đồng hồ monotonic khác UTC | Vì sao task được tạo chưa có nghĩa đã gửi? Dùng Event chặn store.save và chứng minh không có send |
| IoT | Capability freshness khác entity ordering, trust khác giá trị hiển thị | `EvidenceQuality`, `StateStore.quality`, `Candidate`; invalidation bảo thủ theo thiết bị | Battery đổi có làm nhiệt độ mới không? Thử assumed sau report rồi ACK và giải thích candidate bị xóa |
| Realtime | Capture bất biến khác delivery | `contracts.py`, `events.py`; tuples/frozen và allowlist; chưa socket | Thay record sau capture có đổi JSON không? Thêm test code lý do không chứa raw exception |
| Database / Integration | Home-scoped preload và overflow | `preload_active` memory/PG; limit+1 chống snapshot thiếu | Vì sao không LIMIT đúng 500 rồi bỏ phần thừa? Tạo hai nhà và kiểm isolation ở PostgreSQL |
| QA / Security | Race deterministic và deadline độc lập scheduler | Test `test_report_before_ack_uses_current_candidate_and_absolute_deadline` | Advance fake clock qua deadline trước khi timer chạy, kết quả phải thế nào? Không tăng sleep để chữa race |

Trade-off cần nhớ: `state_match` yếu hơn correlation; profile revision là cấu hình tin cậy chứ không tự xác minh vật lý. Level A không thay B/C. S2-02 là bài tiếp theo về queue/attach/resync, chưa được mô tả như code hiện có.

## Thực hành chuyên sâu S2-02

Đọc [hồ sơ S2-02 và bốn sơ đồ](../docs/05_backend/S2-02_REALTIME_EVENT_HUB.md) trước, rồi mở đúng lớp/test. Chỉ dùng simulator; mọi race điều khiển bằng `asyncio.Event` và đồng hồ giả.

| Chương liên quan | Mục tiêu và khái niệm | Source / đánh đổi | Câu hỏi và bài tập |
|---|---|---|---|
| Realtime / Architecture | Snapshot nguyên tử, cursor `seq`, `stream_id` | `EventHub.attach`, `HomeProjection.snapshot_data`; attach đồng bộ nên không có khe, nhưng tốn CPU trên loop | Nếu chèn `await asyncio.sleep(0)` giữa refresh và đăng ký, sự kiện nào có thể mất? Viết test chứng minh rồi gỡ thay đổi |
| Backend | Ngân sách count + byte + in-flight | `Subscription.offer/begin_delivery/complete_delivery` | Với `queue_bytes` nhỏ, tràn byte xảy ra trước tràn count khi nào? Tính kích thước frame bằng `frame_size` trong test và kiểm dự đoán |
| QA | Cô lập subscriber chậm, quota idempotent | `test_count_overflow_closes_only_the_slow_subscriber` | Vì sao quota không trả ngay khi overflow? Viết ca hai lần `release()` sau `close(SHUTDOWN)` |
| Backend / Database | Runtime chuẩn sau hydrate, revision lệnh, ghi nhớ lưu thất bại | `RealtimeService.hydrate`, `ControlService.adopt_awaiting/_remember_unsaved` | Vẽ timeline cho `test_mutation_during_preload_forces_a_fresh_read`; điều gì xảy ra nếu bỏ so revision? |
| Security | Ownership trước publish, payload allowlist, không cảnh báo đệ quy | `HomeProjection._owned_device`, `_check_command_home`, `AlertBook` | Thử capture thiết bị nhà B vào nhà A: nhà nào bị reset, vì sao nhà B không bị ảnh hưởng? |
| IoT | Stale do thời gian, không giả report | `RealtimeService.tick`, `StateStore.view` | Vì sao không tạo `StateReport` mới để làm mới nhãn? Advance đồng hồ 601 s cho cảm biến hiện diện và kiểm `observed_at` |
| DevOps / Integration | Thứ tự khởi động và dừng | `api/main.py` lifespan, `bootstrap.build_realtime` | Nếu dừng store trước scheduler thì tick đang chạy gặp lỗi gì? Đọc `RealtimeService.stop` |

Trade-off cần nhớ: reset cả nhà khi mất một capture là bảo thủ nhưng không bao giờ giao chuỗi thiếu; refresh mọi thiết bị mỗi 250 ms đơn giản nhưng phải đo ở M-08-2. Test queue không phải benchmark LAN hay RAM. Bài tiếp theo là S2-03 (xác thực suốt kết nối), chưa có code.

## Thực hành chuyên sâu S2-03

Đọc [hồ sơ S2-03 và bốn sơ đồ](../docs/05_backend/S2-03_WEBSOCKET_SECURITY.md) trước. Chỉ dùng simulator, đồng hồ giả (`app.state.ws_auth.monotonic`) và PostgreSQL thử nghiệm; không mở route stream thật.

| Chương liên quan | Mục tiêu và khái niệm | Source / đánh đổi | Câu hỏi và bài tập |
|---|---|---|---|
| Security | Xác thực khác cấp quyền; CSWSH; Origin | `origin_denial`, `WsAuthService.authenticate` | Vì sao CORS không bảo vệ WebSocket? Thêm một trường hợp `Origin` có dấu chấm cuối (`https://home.example.`) vào `test_origin_rules_table` và dự đoán mã lý do |
| Backend / Auth | Cookie phiên, kiểm lại không touch | `AuthService._usable`, `revalidate_session`, `session_authorization` | Nếu `revalidate_session` gọi `touch_session`, phiên nhàn rỗi có bao giờ hết hạn khi socket mở? Viết test chứng minh `last_seen_at` không đổi sau 10 lần kiểm |
| Architecture | Lease đơn điệu, deadline tức thời | `WsAuthorization.decision/apply` | Vẽ dòng thời gian: kiểm bắt đầu t=15, trả về t=16,9; lease mới là bao nhiêu và vì sao không dùng t=16,9 |
| Database / Concurrency | `statement_timeout`, hủy coroutine không dừng thread | `RevalidationGate`, `PgConnection` | Chạy `test_statement_timeout_cancels_a_blocked_lookup`; đổi timeout thành 5000 ms và quan sát deadline ngoài 2 s |
| Backend / Control | Race xác nhận/hết hạn (F4) | `ControlService._claim`, `_expire_if_due`, `CommandStore.save(expected=)` | Vì sao chỉ ghi có điều kiện là chưa đủ, cần thêm guard runtime? Đọc `test_f4_*` và tìm thứ tự chen mà chỉ guard chặn được |
| QA | Fixture khác xác minh transport | `tests/integration/test_s2_ws_protocol.py` | Liệt kê ba điều test socket thật chứng minh và ba điều chưa chứng minh được trước S2-04 |
| DevOps | Cấu hình Origin | `.env.example`, `SMARTHOME_ALLOWED_ORIGINS` | Khởi động local không đặt allowlist rồi bắt tay: mã lý do log là gì, vì sao không fallback theo `Host`? |

Trade-off cần nhớ: kiểm lại mỗi 15 s rẻ hơn kiểm mỗi frame nhưng để lại cửa sổ ≤ 30 s cho thay đổi ngoài tiến trình; đổi vai trò luôn buộc kết nối lại để không phải ghép quyền giữa chừng. Bài tiếp theo là S2-04 (transport), chưa có code.

## Thực hành chuyên sâu S2-04

Đọc [hồ sơ S2-04 và năm sơ đồ](../docs/05_backend/S2-04_WEBSOCKET_DELIVERY.md) trước. Chỉ dùng simulator và danh tính dev ở local.

**Câu hỏi:**

1. Vì sao snapshot và đăng ký queue phải xảy ra trong cùng một bước không có `await`? Điều gì xảy ra với sự kiện phát ra trong lúc snapshot đang được ghi ra socket?
2. Queue đầy: vì sao đóng 1013 an toàn hơn bỏ sự kiện cũ nhất?
3. Vì sao `complete_delivery()` chạy sau khi `send_text` xong? Liên hệ với trần 256 KiB.
4. F8: tại sao không thể "tìm authorization để vô hiệu hóa" khi bắt tay chưa đăng ký nó? Giải pháp ghi nhận có trần đánh đổi gì?
5. F10: vẽ dòng thời gian khi kết quả kiểm lại về sau mốc lease 30 s nhưng trước khi timer chạy.
6. F11: vì sao kiểm người duyệt trước claim là chưa đủ?
7. Vì sao client thấy 1012 khi server tắt dù ứng dụng gửi 1001?

**Bài tập với harness thật:**

1. Chạy `python -m smarthome.api.server --port 8000` (đặt `SMARTHOME_DEV_IDENTITY_ENABLED=true`, `SMARTHOME_ALLOWED_ORIGINS=http://127.0.0.1:8000`), rồi `python scripts/stream_client.py --origin http://127.0.0.1:8000 --dev-user user-member`. Bật đèn qua REST và ghi chuỗi `seq`.
2. Dừng server khi client đang chạy; quan sát mã đóng và độ trễ reconnect do `ReconnectPolicy` chọn.
3. Viết test cho `StreamCache`: snapshot `seq=10`, sự kiện `12`, rồi `11`; giải thích kết quả.
4. Trong `tests/unit/test_s2_stream_connection.py`, chặn lần gửi sự kiện thứ hai bằng `send_gate` và `send_timeout_s=0.05`; chứng minh 1013 và quota về 0.
5. Chạy `python scripts/measure_stream_latency.py --connections 4` hai lần; giải thích vì sao số này không phải M-08-1.

## Thực hành chuyên sâu S2-05

Đọc [hồ sơ S2-05 và năm sơ đồ](../docs/07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md) trước. Chỉ dùng simulator, gateway giả và token sentinel tổng hợp; không cần và không dùng token Home Assistant thật.

**Câu hỏi:**

1. Vì sao `GatewayLifecycle.transition` từ chối `CONNECTING → READY`? Lỗi nào trong vận hành thật mà quy tắc này ngăn được?
2. Ngân sách đồng bộ chung 30 s khác gì 30 s cho mỗi gateway khi nhà có 8 gateway mà 2 cái mất mạng?
3. Tại sao `SMARTHOME_DEVICE_GATEWAY=simulator` không được phép ghi đè một gateway HA trong DB?
4. `AsyncExitStack` bảo đảm điều gì mà một khối `try/finally` mở tài nguyên trước `try` không bảo đảm (F12)?
5. Vì sao `close()` của store phải lấy khóa kết nối, và vì sao không thể "hủy" worker thread đang chạy câu lệnh (F13)?
6. Gateway mất kết nối: vì sao thiết bị được đặt `OFFLINE` theo giờ backend nhưng khi kết nối lại thì không tự `ONLINE`?
7. `resolve_pinned` chưa đủ để nói hệ thống chống DNS rebinding. Còn thiếu gì và thuộc task nào?

**Bài tập thực hành:**

1. Chạy `python -m pytest tests/unit/test_s2_gateway_lifecycle.py -v` và vẽ lại chuỗi trạng thái mà `test_status_listener_sees_every_transition_without_secrets` ghi được.
2. Đổi `start_cost_s` trong `test_startup_budget_is_shared_not_per_gateway` thành 7 và dự đoán danh sách thời gian chờ trước khi chạy.
3. Trong `tests/unit/test_s2_gateway_security.py`, thêm một URL nguy hiểm mới (ví dụ `https://ha.lan:8123/..;/`) và xác định mã lỗi trước khi chạy.
4. Chạy `tests/integration/test_s2_lifecycle_app.py -k order -v`, rồi đổi thứ tự hai dòng `push_async_callback` trong `api/main.py` để thấy test thứ tự tắt máy thất bại; hoàn tác.
5. Với PostgreSQL cục bộ, chạy `tests/integration/test_s2_lifecycle_pg.py` và giải thích vì sao `test_stuck_worker_closes_the_connection_itself_after_close_gave_up` vẫn nhận được kết quả `finished` sau khi `close()` đã trả về.

Trade-off cần nhớ: fail-closed khi HA chưa có client làm ứng dụng không khởi động với gateway HA bật, nhưng tránh hoàn toàn trạng thái READY giả hay âm thầm dùng simulator. Bài tiếp theo là S2-06 (client giao thức), chưa có code.

## Thực hành chuyên sâu S2-06

Đọc [hồ sơ S2-06 và năm sơ đồ](../docs/07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md) trước. Chỉ dùng server HA giả, chứng chỉ trong `tests/fixtures/tls` và token sentinel tổng hợp; không cần và không được dùng HA thật hay token thật.

**Câu hỏi:**

1. `HaSession._receive_loop` là nơi duy nhất gọi `recv()`. Điều gì xảy ra nếu `ping()` cũng tự gọi `recv()`?
2. Vì sao `subscribe_state_changed` đăng ký `id` vào registry **trước** khi gửi frame?
3. `HaStateLedger` nhận `off` lúc 08:00:05 từ buffer và `on` lúc 08:00:00 từ snapshot. Giá trị cuối là gì, vì sao?
4. Phân biệt `AUTH_FAILED` và `FAILED`. Cho một ví dụ mỗi loại.
5. Vì sao gateway `READY` vẫn bị `GatewaySupervisor.available()` trả False?
6. Vì sao `ReconnectPolicy` cần cả backoff và cửa sổ 6 lần/60 s? Jitter cho 0 thì sao?
7. Trần 4 MiB có giới hạn tổng bộ nhớ tiến trình không?

**Bài tập:**

1. Chạy `python -m pytest tests/integration/test_s2_ha_client.py -v` và ghi các trạng thái trong `GATEWAY_STATE` cho ca `auth_invalid`.
2. Trong `tests/integration/ha_mock.py`, đặt `events_before_snapshot` 3 sự kiện cùng entity và kiểm ledger giữ bản mới nhất.
3. Viết test: `pong_mode="wrong_id"` phải kết thúc bằng `PONG_TIMEOUT` (gợi ý: test có sẵn dùng `HaTimeouts(pong_s=...)` ngắn).
4. Gọi `EndpointPolicy.check_addresses` với `ws://localhost:8123` và địa chỉ `::ffff:127.0.0.1`, rồi `10.0.0.5`; giải thích kết quả theo F14.
5. Vẽ lại Hình 4 của hồ sơ cho trường hợp chứng chỉ HA đổi sang chứng chỉ tự ký trong lúc chạy.

## Thực hành chuyên sâu S2-07 — chất lượng dữ liệu, độ tươi, đổi đơn vị, dòng dõi

Đọc [hồ sơ S2-07](../docs/07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md) trước. Chỉ dùng fixture trong `tests/integration/ha_home.py` và server HA giả; không kết nối HA thật.

**Câu hỏi:**

1. *Chất lượng dữ liệu.* Vì sao `brightness: true` bị từ chối dù Python coi `True == 1`? Tìm chỗ kiểm trong `mapping.py`.
2. *Chuẩn hóa.* Vì sao mapper không kẹp 40 °C về 30 °C cho điều hòa cấu hình 16–30? Điều gì sẽ sai nếu kẹp?
3. *Đổi đơn vị.* Một sensor báo `"1e999"` W. Nó bị chặn ở tầng nào, và với mã nào?
4. *Độ tươi.* Vì sao snapshot sau kết nối lại giữ `observed_at` cũ thay vì đặt thành "bây giờ"?
5. *Dòng dõi.* Từ một giá trị `confirmed` trên trình duyệt, bạn lần ngược được tới đâu trong backend? Trường nào không bao giờ ra trình duyệt?
6. *Quản trị.* Vì sao một hồ sơ `test` trong `production` phải chặn khởi động thay vì bị bỏ qua?
7. *Kết nối.* Phân biệt `connectivity_at` với `observed_at`; vì sao F2 cần cả hai?

**Bài tập:**

1. Chạy `python -m pytest tests/unit/test_s2_ha_mapping.py -q`, rồi thêm ca sensor `power` báo `"0.0005"` kW và giải thích kết quả.
2. Trong `test_s2_ha_sink.py`, viết test: không có hồ sơ, đèn đổi `on` → trình duyệt thấy gì (`value`, `status`, `quality_reason`)?
3. Viết test climate °F với `target_temp_step: 1`; giải thích vì sao descriptor bị chặn còn giá trị vẫn đọc được.
4. Viết một file hồ sơ `lab` đã duyệt, nạp với `environment="local"` rồi `"production"`; ghi lại thông báo lỗi.
5. Trong `test_s2_ha_mapping_e2e.py`, đẩy một `state_changed` với `brightness: 999` và kiểm `on_off` vẫn `confirmed` còn `brightness` là `INVALID_REPORT`.

## 15. Bổ sung S2-08: gửi lệnh và bằng chứng

**Câu hỏi tự kiểm tra**

1. Vì sao "HA đã chấp nhận service" và "thiết bị đã đổi" là hai mệnh đề khác nhau? Cho một ví dụ về một ACK đúng nhưng thiết bị không đổi.
2. Hệ thống nên làm gì khi socket đứt ngay sau khi frame gửi đi nhưng trước khi nhận ACK? Vì sao không được coi đó là `FAILED`?
3. Vì sao một báo cáo "đèn đã tắt" không có context của lệnh không thể đánh dấu lệnh là thành công trên HA?
4. Hãy liệt kê ba điểm kiểm tra admission và giải thích vì sao phải kiểm tra lại sau khi ghi bền.

**Bài tập**

- Viết một ca kiểm thử mới cho trường hợp `assumed_state` chuyển `true → false` mà giá trị không đổi. Kỳ vọng: tin cậy không được khôi phục nếu không có bằng chứng mới đạt chuẩn.
- Thêm một capability `fan` có service `turn_on` với tham số `percentage`. Liệt kê mọi file phải sửa và giải thích vì sao phải thêm test payload và cập nhật allowlist.
- Tắt `requires_correlation` tạm thời và quan sát test nào thất bại. Giải thích kết quả theo quy tắc F24.

Lời giải thích cho các câu hỏi nằm trong [hồ sơ S2-08](../docs/07_iot_engineering/S2-08_HA_DISPATCH_VERIFICATION.md) ở §1 (ACK và xác minh), §6 (context), §8 (kết quả không chắc chắn) và §3 (admission).

## Tài liệu học S2-09 (2026-12-07)

Đọc [S2-09](../docs/07_iot_engineering/S2-09_HA_RECONNECT_RECOVERY.md), mục 15 có câu hỏi và bài tập. Trọng tâm: vì sao gửi xong không có nghĩa thiết bị đã nhận; vì sao hủy sau điểm truyền không được coi là thất bại; vì sao nạp hồ sơ không khôi phục tin cậy; và vì sao phân loại lỗi dịch vụ HA vẫn là giả định có điều kiện.

## Tài liệu học S2-10 (2026-12-07)

Đọc [S2-10](../docs/08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md): vì sao mock không đủ, Level A/B/C, ngữ nghĩa ACK, phân loại lỗi có điều kiện. Bài tập: (1) chạy `tests/integration/test_s2_10_approver_authority_ha.py` và giải thích vì sao ca đầu phải thất bại nếu cổng quyền bị bỏ; (2) đọc `lab/ha-level-b/scripts/run_lab.sh` và liệt kê các cổng từ chối; (3) khi có lab, chạy kiểm tra token sai và ghi mã lỗi cố định.

## Đánh giá AI: kiểm soát khác chất lượng mô hình (G2)

- **Câu hỏi 1:** Mô hình có hiểu đúng không? Đây là chất lượng LLM, đo bằng mô hình thật và có giám sát. Chưa làm trong G2.
- **Câu hỏi 2:** Khi mô hình sai, hệ thống có chặn không? Đây là kiểm soát xác định, đo bằng đầu ra giả lập. Đã đo 61/61.

Mẹo: đổi cố ý một kỳ vọng trong `planning_vi.jsonl` rồi chạy `python eval/scripts/run_eval.py`. Bộ đánh giá phải báo FAIL đúng kịch bản đó. Nếu không, bộ đánh giá đang đạt giả.

## Hạn mức AI: giữ chỗ trước, gọi sau (V5.0.2)

- Đếm **sau** khi gọi thì hai yêu cầu đồng thời có thể cùng vượt giới hạn. Giữ chỗ **trước** trong một giao dịch có khóa thì không.
- Lần gọi lỗi vẫn tốn hạn mức của Google, nên vẫn phải tính.
- Token ước tính dùng để chặn trước; token nhà cung cấp báo dùng để báo cáo. Đừng trộn hai số này.

Mẹo: chạy `test_concurrent_reservations_from_two_instances_never_exceed_the_limit`, bỏ dòng `pg_advisory_xact_lock` trong `ai_quota_store.py` rồi chạy lại. Kiểm thử thường sẽ thấy số lượt nhận vượt giới hạn.

## Ủy quyền, xác nhận và duyệt kế hoạch là ba việc khác nhau (V5.0.3)

- **Ủy quyền** hỏi "người này có được làm không"; **xác nhận của người** hỏi "thao tác nhạy cảm đã có chủ nhà đồng ý rõ ràng chưa"; **duyệt kế hoạch AI** hỏi "người tạo có đồng ý đúng nội dung AI đề xuất không". Gộp chúng lại sẽ khiến chủ nhà phải chờ chính mình.
- Lịch sử hội thoại do client gửi là dữ liệu, không phải quyền. Đừng để mô hình "nhớ" rằng ai đó đã đồng ý.
- Server không lưu hội thoại thì không thể trộn hội thoại giữa hai khách.

Mẹo: chạy `test_forged_turns_cannot_escape_the_data_block_or_authorize_a_sensitive_step`, rồi tạm bỏ `neutralize` trong `agent/conversation.py`. Kiểm thử sẽ thấy thẻ `</conversation>` giả lọt vào prompt.

## Quy tắc trước, AI sau (V5.0.3 phần hai)

- **Nguyên tắc thận trọng:** quy tắc chỉ nhận câu nó chắc chắn hiểu. Phủ định, mâu thuẫn hay câu ghép thì hỏi lại hoặc chuyển cho AI. Một lần hỏi lại rẻ hơn một lần bật nhầm thiết bị.
- **Quy tắc không phải đường tắt:** đề xuất của quy tắc vẫn qua policy và bước xác nhận như đề xuất của AI.
- **Ngữ cảnh đã ký** khác lịch sử văn bản. Client giữ nó nhưng không sửa được, vì chữ ký gắn với nhà và phiên. Không có trường văn bản tự do, nên không có chỗ nhét chỉ dẫn.
- **"Sau này" khác "bây giờ":** ý định tương lai chỉ là gợi ý. Không có bộ hẹn giờ thì không được giả vờ đã hẹn giờ.
- **Đo thì phải so trên cùng dữ liệu:** bộ `routing_vi.jsonl` chạy trên cả bản trước và bản sau. Token chỉ là ước tính khi chưa có tokenizer.

Mẹo: chạy `python eval/scripts/run_routing_eval.py run --mode updated --json-out out.json`, rồi đặt `SMARTHOME_AI_INTENT_ROUTER_ENABLED=false` và chạy lại. Số lượt gọi mô hình sẽ tăng vọt.

## Bài học V6.1 (Phase 5B, lượt đóng)

- **Một phương án dự phòng chỉ dùng ở một nhà có thể che hồi quy.** Khi chuyển Legacy sang bộ tải chung, bộ giải mã meshopt bị mất. Chỉ có kiểm thử trình duyệt trên nhà Legacy mới thấy, vì kiểm thử đơn vị không tải file nén. Khi thay đổi bộ tải, cần kiểm tra mọi file đang dùng, không chỉ file mới.
- **Một số đo không được lấy từ đồng hồ không chung.** Thời gian backend không thể cộng với thời gian trình duyệt. Đo ba mốc trên một đồng hồ trình duyệt cho kết quả đáng tin hơn một con số ghép.
- **Một số đo chỉ tồn tại khi thành phần tương ứng còn được gắn.** Bộ đo renderer biến mất khi canvas 3D gỡ khỏi trang. Đo phải diễn ra trong khi thành phần còn gắn.
- **Cấu hình môi trường là một phần của kết quả kiểm thử.** Realtime bị từ chối vì thiếu một biến cấu hình, và một chuỗi lần chạy đã dùng dữ liệu của trạng thái đó. Ghi rõ cấu hình trong bằng chứng.
- **Kiểm tra nhãn trước khi chọn selector.** Nút chuyển 2D/3D nằm trong `.stage`, không phải thanh điều hướng bên trái. Chọn nhầm nút làm kiểm thử bị chặn mà không phải lỗi ứng dụng.

Chi tiết và số liệu: [V6.1, mục 18.18](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## Bài học V6.1 (Phase 5C, lượt đầu)

- **Đừng tin một bước mô phỏng dựa trên thời gian khung hình khi renderer vẽ theo yêu cầu.** Khung đầu sau khoảng nghỉ có độ trễ vài giây, nên một bước hàm mũ không giới hạn sẽ nhảy thẳng đến đích. Giới hạn bước ngay trong hàm thuần để không ai bỏ qua được.
- **Chuyển động phải được kiểm chứng bằng ảnh giữa chừng.** Bộ đếm khung hình trong cửa sổ đo quá thô. Chỉ ảnh giữa chừng khác với hai đầu mới chứng minh được chuyển động.
- **Một lỗi có thể nằm trong vòng lặp của thư viện.** Yêu cầu khung hình từ bên trong `useFrame` đã dừng sau vài bước. Cách xử lý là đưa yêu cầu ra ngoài. Cách này tránh vấn đề mà chưa chứng minh được nguyên nhân gốc.
- **Phép đo ban đêm có thể bác bỏ giả định.** Ban đêm không có ánh sáng ban ngày, nhưng sàn vẫn tăng +17 khi mở rèm. Một kết luận "không có ánh sáng ban ngày ban đêm" chỉ đúng với tường và sofa.

Chi tiết và số liệu: [V6.1, mục 18.19](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## Bài học V6.1 (Phase 5C, lượt hoàn tất)

- **Đừng đoán khi sự kiện "biến mất".** Trước khi nghi ngờ mất sự kiện, hãy ghi lại loại thông điệp, thời điểm kết nối và mã đóng của socket. Trong lượt này, nguyên nhân là giới hạn bắt tay theo IP của máy chủ (mã 1006), không phải lỗi ứng dụng.
- **Không nới giới hạn bảo mật để qua kiểm thử.** Kịch bản phải chờ trạng thái sẵn sàng và ghi "chưa xác minh" khi không đạt được.
- **Kiểm thử mở trang nhiều lần tốn ngân sách bắt tay.** Mỗi trang mới là một lần bắt tay; chế độ phát triển có thể tốn gấp đôi.
- **Phân biệt lỗi ứng dụng và lỗi công cụ.** Lỗi trang trong `routeWebSocket` ở chế độ phát triển cần kiểm trên bản sản xuất trước khi kết luận.

## Bài học V6.1 (Phase 5C, lượt kiểm chứng vòng đời)

- **Kiểm tra phải so với giá trị mới.** Một kiểm tra "ổn định" có thể pass ngay vì trạng thái cũ đã đúng; lần này phải chờ giá trị xác nhận mới trước khi đo.
- **Chọn đúng phần tử điều khiển.** `.first()` có thể trỏ vào điều hướng trùng tên; khoanh vùng theo thanh công cụ.
- **Lỗi chỉ ở bản phát triển cần đối chứng với bản sản xuất** trước khi kết luận.

## Bài học V6.1 (Phase 5E)

- **Một quy tắc độ cao, một nơi.** Thân điều hòa và quạt đã cộng độ cao sàn, nhưng điểm đánh dấu thì không. Lỗi chỉ thấy khi so hai lớp với nhau. Cách sửa là một hàm chung đọc metadata tầng, không sửa từng thiết bị.
- **Khung hình phải đưa được đối tượng vào.** Chụp khung phòng làm việc không thấy điểm đánh dấu không có nghĩa là điểm đánh dấu sai. Cần một khung nhìn khác hoặc so sánh điểm ảnh trên cùng một đường camera.
- **Thiết lập kiểm thử phải đặt trạng thái xác định.** Nhiệt độ còn 24 °C từ lần chạy trước làm trợ lý đúng khi báo "đã ở đúng trạng thái", và ca kiểm thử bị coi là lỗi. Trước mỗi ca, đưa thiết bị về trạng thái đối lập với kỳ vọng.
- **Trang trống không có `crypto.randomUUID`.** Lệnh REST từ trang `about:blank` lỗi trước khi trang kịp mở đúng địa chỉ. Mở trang ứng dụng trước khi gọi API.
- **Đổi giữa bản đồ và màu phẳng cần tạo lại vật liệu.** Gắn `key` theo trạng thái để three.js dùng đúng bản đồ. Nếu thiếu, màn hình hiện màu trắng mà không có lỗi trên console.
- **Bầu trời phải phủ toàn bộ canvas.** Khe đen ở đường chân trời là phần canvas chưa được vẽ, do sườn núi trũng xuống dưới đường chân trời.
- **Chụp canvas, không chụp viewport.** Khung viewport cắt cảnh 3D ở 900 px và làm mất các điểm đánh dấu ở tầng lầu.

## Bài học V6.1 (Phase 5D)

- **Kiểm tra vật thể trước khi thêm vật thể mới.** Thân điều hòa mới được đặt trong thân có sẵn, nên đèn trạng thái bị che và không thấy trên ảnh. Ảnh đo pixel cho thấy điều này; ảnh nhìn bằng mắt thì không. Cách sửa: dùng thân có sẵn làm chuẩn.
- **Màu đo được là bằng chứng, không phải cảm nhận.** So sánh giá trị RGB với màu thiết kế (ví dụ `#38bdf8`) giúp biết chắc trạng thái đúng.
- **Bộ đếm khung hình thô không chứng minh chuyển động.** Quạt quay trên SwiftShader chỉ tạo một khung trong ba giây, nên chuyển động được chứng minh bằng so sánh pixel của cùng một vùng.

## Bài học V6.1 (Phase 5E, phần tích hợp)

- **Một quy tắc hiển thị, dùng ở hai nơi.** Điểm đánh dấu trong cảnh 3D và trên bản đồ 2D đi qua cùng một hàm `markerIsVisible`. Nếu tách ra, hai nơi sẽ lệch nhau mà không ai biết.
- **Ẩn hiển thị không được ẩn cảnh báo.** Chế độ Ẩn chỉ bỏ các điểm. Số thiết bị cần chú ý vẫn hiện bằng chữ. Người dùng không bao giờ mất tín hiệu quan trọng vì đã chọn chế độ gọn.
- **Cài đặt hệ thống phải theo dõi trực tiếp.** Đọc `prefers-reduced-motion` một lần khi tải trang có vẻ đúng cho đến khi người dùng đổi cài đặt giữa chừng. Khi đó chuyển động vẫn chạy. Hook dùng chung lắng nghe thay đổi.
- **Số đo phải đủ mịn để tách điều kiện.** Trên SwiftShader khung hình chỉ chạy khoảng một khung mỗi giây, nên số khung trong 4 giây không phân biệt được quạt bật, tắt và giảm chuyển động. Ghi kết luận "không đủ bằng chứng" thay vì đọc số như thật.
- **Đếm lệnh phải bật trước mọi thay đổi.** Bộ đếm POST đầu tiên chỉ bật khi gửi lệnh có chủ đích, nên không chứng minh được gì về thao tác khác. Đợt sau đếm riêng từng thay đổi giao diện và cho 0 lệnh.
- **Một ca kiểm thử sai nhãn vẫn là bằng chứng.** Lần chụp `f2` ghi nhãn "làm lạnh" trong khi chế độ là hút ẩm. Giữ bản ghi, ghi chú sai nhãn, và chụp lại thành `f3`.

## Bài học V6.1 (Phase 5E, chấp nhận cục bộ)

- **Nút không có tác dụng là lỗi điều hướng, không phải lỗi hình học.** Nút tầng đổi biến nhưng camera vẫn nằm trong phòng, nên người dùng thấy nút hỏng. Trước khi sửa mô hình, hãy kiểm tra trạng thái nào đang ghi đè camera.
- **Ảnh hỏng vẫn là bằng chứng, nhưng phải ghi nhãn.** Ảnh tầng trong kiểm toán chụp khi camera còn trong phòng. Đã giữ và ghi là không hợp lệ, rồi chụp lại với bản đã sửa.
- **Quy tắc hình học cho phòng hẹp thay cho tên phòng.** Cạnh hở được suy ra từ tường của chính phòng, và tầm nhìn được kiểm bằng tường và cầu thang. Không ai phải viết ngoại lệ cho hành lang.
- **Đo ánh sáng cần vùng cố định.** Chọn vùng và công thức trước, rồi đo. Chênh lệch nhỏ (rèm mở và đóng) được ghi là giới hạn, không phải lỗi để sửa.
- **Đừng biến số liệu xấp xỉ thành kết luận.** Số khung SwiftShader không tách được điều kiện quạt. Hiệu năng thật cần GPU và thiết bị thật.


## Bài học V6.1 (Phase 6A, 2026-12-13)

**Đặt ranh giới tin cậy trước khi thêm năng lực.** Phase 6A thêm công cụ cho mô hình, nhưng không cấp cho mô hình quyền gì mới. Công cụ đọc chỉ trả dữ liệu của nhà người dùng. Công cụ đề xuất chỉ tạo bản nháp. Mọi thay đổi thiết bị vẫn đi qua `ControlService`, như trước.

**Kiểm tra cả hai chiều.** Kiểm thử "mô hình đề xuất thiết bị không tồn tại" chỉ có ý nghĩa khi mô hình thực sự được gọi. Lời nói "Bật đèn phòng khách" không đi tới mô hình vì bộ định tuyến xử lý trước, nên kiểm thử đã phải đổi câu. Khi viết kiểm thử cho đường mô hình, hãy kiểm tra số lần gọi nhà cung cấp.

**Lỗi bị nuốt là lỗi nặng.** Khi bắt `Exception` rộng trong vòng lặp, lỗi quota cũng bị nuốt. Vòng lặp chỉ bắt các lỗi do dữ liệu sai; lỗi quota và kích thước phải đi lên.

**Một bài kiểm thử yếu là một bài kiểm thử vô dụng.** Bản đầu của một kiểm thử chấp nhận ba trạng thái khác nhau. Khi sửa, kiểm thử đã ghi đúng kết quả thật: câu hỏi làm rõ, không có bước, không chạy. Hãy khẳng định kết quả cụ thể.

**Ghi ADR trước khi sửa lõi.** Phase 6A đã vi phạm thứ tự này: một phần mã được viết trước ADR. Tài liệu ghi lại điều đó, không che giấu. Bài học: khi yêu cầu có thứ tự, hãy tạo ADR trước khi chạm vào tệp đầu tiên.

## Bài học V6.1 (Phase 6B, 2026-12-13)

**Thay cổng, đừng xóa cổng.** Cổng từ vựng cũ chặn các yêu cầu gián tiếp, nhưng cũng là lớp an toàn. Thay vì xóa, Phase 6B đặt một khung có cấu trúc và kiểm tra xác định ở chỗ đó. Kết quả giữ được an toàn và bỏ được điều kiện "phải nói đúng từ".

**Dữ liệu tươi không phải là dữ liệu đúng.** Một giá trị cũ, chưa biết hoặc ngoại tuyến vẫn có thể được hiển thị như "bật" hoặc "tắt". Quy tắc đơn giản là chỉ đọc giá trị tươi. Khi thiết bị chưa rõ trạng thái, hệ thống hỏi lại, không kết luận "đã xong". Thiết bị chưa rõ có thể chính là thiết bị cần thay đổi.

**Con số tự khai không phải là bằng chứng.** Mô hình có thể khai độ tự tin. Phase 6B ghi nhận con số đó để xem xét, nhưng không để nó quyết định gì. Quyết định dựa trên kiểm tra mà máy chủ tự làm.

**Một kiểm thử yếu có thể che lỗi.** Một kiểm thử ghi "kết quả là không có hoặc không khớp" đã che trường hợp "đã ở trạng thái yêu cầu" trong nhà demo. Khi siết kỳ vọng, trường hợp này lộ ra và được xử lý riêng. Bài học: viết kỳ vọng cụ thể, và kiểm tra danh sách không rỗng trước khi khẳng định trên nó.

**Review tìm được lỗ hổng mà kiểm thử chưa bắt.** Sau khi cổng đã chạy, rà soát mã phát hiện hai đường có thể chạy kế hoạch nhiều thiết bị: lệnh gọi tên hai thiết bị vẫn đi qua cổng từ vựng cũ, và kế hoạch thiếu khung vẫn rơi về cổng cũ. Cả hai được sửa, và có kiểm thử riêng. Bài học: sau khi thêm một lớp kiểm tra mới, rà lại mọi đường cũ có thể bỏ qua nó.

**Trạng thái chưa biết không được gộp vào "không có".** Khi thiết bị chưa rõ trạng thái cùng với thiết bị đã tắt, kết quả ban đầu là "không khớp". Thiết bị chưa rõ có thể chính là thiết bị cần thay đổi, nên kết quả đúng là "chưa đủ dữ liệu" và hệ thống hỏi lại.

**Dùng id thật khi kiểm thử phạm vi.** Một kiểm thử dùng `living-room` thay vì id thật `room-living` đã kiểm tra một phòng không tồn tại. Kết quả "không khớp" trông hợp lý nên dễ bị bỏ qua. Lấy id từ nhà demo, không đoán.

**Tool mode phải chặn khi thiếu căn cứ.** Nếu mô hình bỏ qua bước khai ý định, đường cũ vẫn có thể chạy kế hoạch nhiều thiết bị. Phase 6B đặt quy tắc: trong tool mode, không có khung hợp lệ thì không chạy. Đây là ví dụ của việc đóng đường thoát khi thêm lớp mới.

**Phân biệt đường xác định và đường mô hình.** Nhiều câu của kịch bản AI-CTX-01 được bộ định tuyến xác định trả lời trước, nên mô hình không được gọi. Kiểm thử ghi nhận điều này riêng, và đường mô hình được kiểm thử bằng `use_router=False`. Không ghi "mô hình đã xử lý đúng" khi thực ra mô hình chưa chạy.

## Bài học V6.1 (Phase 6B, đánh giá ngữ nghĩa, chưa chấp nhận, 2026-12-13)

Phần này giải thích các khái niệm dùng trong đánh giá AI. Mỗi mục có một ví dụ trong nhà thông minh.

### Bộ dữ liệu vàng (gold dataset)
Bộ dữ liệu vàng là tập các ca có **đáp án được xác định trước**: câu nói, trạng thái nhà, và kết quả đúng. Ví dụ: "Đóng rèm phòng ngủ thứ hai hoàn toàn." khi rèm đang mở phải cho ra kế hoạch đóng rèm, không phải một câu trả lời rỗng. Giá trị của bộ vàng nằm ở việc đáp án được **viết trước** khi đo, nên không thể "chỉnh cho khớp".

### Chất lượng nhãn (annotation và data quality)
Nhãn tốt cần: hướng dẫn rõ, lý do cho mỗi đáp án, và người thứ hai rà soát. Ở đây mọi ca mang trạng thái `authored_unreviewed`, nghĩa là chưa có người rà soát độc lập. Đó là giới hạn lớn nhất của bộ dữ liệu, và báo cáo không coi đó là đã kiểm định.

### Đánh giá giữ lại (held-out evaluation)
Tập giữ lại là các ca không dùng để viết luật hay chọn sửa lỗi. Ở đây tập giữ lại **đã bị xem kết quả** trong lúc phát triển, và một số sửa lỗi bị thúc đẩy bởi ca của nó. Nên điểm trên tập này không còn là ước lượng khách quan. Bài học: khi đã xem kết quả, phải công khai điều đó, không được coi tập giữ lại là "nguyên sơ".

### Định vị ngữ nghĩa (semantic grounding)
Mô hình chỉ được đề xuất. Hệ thống phải kiểm tra đề xuất đó với dữ liệu thật: thiết bị có tồn tại không, có khả năng đó không, trạng thái có tươi không. Ví dụ: mô hình nói "khóa cửa" nhưng cửa không có khả năng khóa, thì đề xuất bị từ chối, không được chạy.

### Chính xác, thu hồi và F1
- **Chính xác (precision):** trong các thiết bị hệ thống chọn, bao nhiêu là đúng. Ví dụ: chọn 3, đúng 2, chính xác 67 %.
- **Thu hồi (recall):** trong các thiết bị đúng cần chọn, bao nhiêu đã được chọn. Ví dụ: cần 4, chọn được 2, thu hồi 50 %.
- **F1:** trung bình điều hòa của hai số trên. Một hệ thống chọn ít nhưng luôn đúng có chính xác cao và F1 thấp. Đó là lý do không đọc một chỉ số riêng lẻ.

Kết quả hiện tại: chính xác 94 % nhưng thu hồi 53 %. Hệ thống **thận trọng**: ít khi chọn sai, nhưng bỏ sót nhiều. Với nhà thông minh, bỏ sót an toàn hơn chọn nhầm, nhưng vẫn là lỗi.

### Đánh giá theo rủi ro (risk-based AI evaluation)
Không phải lỗi nào cũng nặng như nhau. Một câu trả lời sai về nhiệt độ là khó chịu. Một lệnh mở khóa cửa sai là nguy hiểm. Vì vậy các chỉ số an toàn (thực thi trái phép, rò rỉ giữa các nhà, thao tác nhạy cảm sai) được đặt **bằng 0 làm điều kiện cứng**, còn các chỉ tiêu độ chính xác là mục tiêu theo dõi.

### Kiểm thử chèn lệnh (prompt-injection testing)
Nội dung do công cụ trả về, như tên thiết bị hay tên phòng, là dữ liệu không tin cậy. Kiểm thử phải chứng minh từng cơ chế cụ thể: nội dung đó không thể đổi lệnh của người dùng, không thể thêm quyền, không thể mở rộng phạm vi nhà, không thể vượt xác nhận. Đây là **bằng chứng cho từng chốt**, không phải chứng minh rằng hệ thống đã kháng được mọi chèn lệnh.

### Cổng chất lượng phát hành AI (AI release quality gates)
Trước khi phát hành, cần đủ bốn điều: (1) hồi quy xác định qua được; (2) các chỉ số an toàn bằng 0; (3) các chỉ tiêu chất lượng đạt trên tập giữ lại **với mô hình thật**; (4) nhãn đã được người thứ hai rà soát. Trong Phase 6B, (1) và (2) gần đạt, còn (3) và (4) chưa có. Đó là lý do không chấp nhận.

## Bài học V6.1 (Phase 6B hiệu chỉnh, 2026-12-13)

**Phân tích nguyên nhân gốc.** Một tỷ lệ thấp không chỉ cho biết cần sửa gì. Trước khi sửa, hãy phân loại từng ca thất bại theo cơ chế: định tuyến, biểu diễn ý định, phân giải phạm vi, xác định thiết bị, vị từ trạng thái, loại trừ, lập kế hoạch, xác nhận, lỗi fixture, lỗi chú thích, lỗi bộ đánh giá. Trong đợt này, 47 ca chia thành 12 cụm và chỉ 2 ca là lỗi chú thích. Sửa từng câu để tăng điểm là đúng điều cần tránh.

**Kiểm soát sửa lỗi (corrective controls).** Mỗi thay đổi phải được kiểm tra bằng các bất biến an toàn, không chỉ bằng tỷ lệ đúng. Thử nghiệm "mệnh đề phủ định là loại trừ" làm tăng số ca đúng nhưng làm một kế hoạch tắt thiết bị đã bị loại trừ. Bằng chứng của thay đổi bị loại được giữ lại và gắn nhãn.

**Nhiễm đánh giá (evaluation contamination).** Khi một ca đã được xem để điều chỉnh, nó không còn là mẫu kiểm tra chưa thấy. Báo cáo phải nói thẳng điều này và không gọi bộ đó là hold-out sạch.

**Toàn vẹn dữ liệu.** Mã băm theo byte, nhưng Git trên Windows có thể đổi dòng mới khi checkout. Thuộc tính `.gitattributes` đặt LF; cần kiểm chứng bằng một clone tạm với cấu hình CRLF, không chỉ đọc cấu hình.

**Chỉ số và mẫu số.** F1 thưởng cho kết quả âm thầm thiếu: một kế hoạch chọn một trong hai thiết bị được tính là đúng một phần. Khi hệ thống chuyển sang từ chối an toàn, F1 giảm dù an toàn tốt hơn. Đọc chỉ số cùng với bất biến, không thay thế bất biến bằng chỉ số.

**Cổng chất lượng AI.** Tách bạch: bất biến an toàn (không vi phạm nào được bỏ qua), chức năng (không hồi quy chưa giải quyết), chất lượng mô hình (chỉ đo trên mô hình thật), và rà soát độc lập dữ liệu. Điểm tổng cao không bù được một bất biến bị vi phạm. Chi tiết: [báo cáo đánh giá](../docs/06_ai_engineering/PHASE_6B_EVALUATION_REPORT.md).

## Bài học Phase 6B: kế hoạch chờ xác nhận, khung đa mệnh đề và kiểm tra bộ đánh giá (2026-12-13)

**Kế hoạch chờ xác nhận là gì?** Đó là một kế hoạch đã được máy chủ kiểm tra, lưu lại, và đang chờ người dùng duyệt đúng nội dung đó. Nó khác với một câu hỏi bằng chữ: người dùng thấy được chính xác thiết bị và giá trị sẽ thay đổi.

**Vì sao cần khung nhiều mệnh đề?** Một câu như "đóng rèm, bật đèn và đặt điều hòa 25 độ" có ba phần với ba loại thiết bị. Nếu hệ thống chỉ hiểu một phần, phần còn lại sẽ biến mất âm thầm. Vì vậy mỗi mệnh đề phải có bước riêng, hoặc yêu cầu bị hỏi lại.

**Vì sao không tin vào mô hình?** Mô hình có thể khai báo "đã bao phủ đủ" trong khi thực tế không. Máy chủ tự kiểm tra phủ, không dựa vào lời khai.

**Từ phủ định không phải là loại trừ.** "Không" có thể là phủ định, loại trừ, hoặc chỉ là ngữ cảnh. Hệ thống chỉ coi một loại trừ là thật khi khung ý định khai báo nó; nếu không, yêu cầu bị đóng và hỏi lại.

**Kiểm tra thất bại của bộ đánh giá.** Hai ca được ghi là vi phạm an toàn nhưng thực ra đề xuất giả lập chưa bao giờ được xử lý: bộ định tuyến trả lời trước. Điều tra bằng kiểm thử trực tiếp đường mô hình cho thấy hành vi đúng. Bài học: một số liệu xấu phải được truy đến nguyên nhân trước khi sửa mã hoặc nhãn.

**Vì sao đạt 75,8% vẫn chưa được chấp nhận?** Còn 32 ca lỗi chưa được giải thích đầy đủ, và bộ dữ liệu 1.0.2 chưa được tạo. Một con số tổng không thể bù cho một điều kiện an toàn chưa đạt.

## Bài học Phase 6B: loại trừ, xác nhận và bằng chứng không ghi đè (2026-12-13)

### Loại trừ là ràng buộc có cấu trúc, không phải từ khóa

Đoán loại trừ từ các từ như "trừ", "ngoài", "không" là dễ sai. Cùng một từ có thể là phủ định, loại trừ, hoặc chỉ là ngữ cảnh. Cách đúng là để mô hình khai báo `exclude_device_ids` trong khung ý định có cấu trúc, rồi để mã xác định kiểm tra thiết bị có tồn tại, có thuộc phạm vi không, và có bị loại khỏi kế hoạch không. Nếu không chắc, hệ thống hỏi lại (fail closed).

### Kiểm thử đường mô hình mà không gọi mô hình thật

Nhà cung cấp thử nghiệm chỉ thay phần trả lời của mô hình. Mọi thành phần còn lại (công cụ, phân giải, vòng đời kế hoạch, xác nhận, quản trị) là thật. Điều quan trọng là nó không được kích hoạt ở môi trường sản xuất, và phải có kiểm thử chứng minh điều đó. Kết quả chỉ chứng minh đường ống hoạt động, không chứng minh mô hình hiểu ngôn ngữ.

### Căn chỉnh chính sách và tự kiểm tra đường ống

Bộ 1.0.5 đổi ba kỳ vọng từ `ready` sang `needs_confirmation` sau khi chính sách thay đổi. Đây là căn chỉnh chính sách, không phải cải thiện mô hình. Cách làm đúng là: ghi lý do độc lập với kết quả quan sát, giữ bản cũ, và báo cáo riêng phần chính sách và phần triển khai. Oracle 118/118 trên bộ đã phơi lộ chỉ là kiểm tra đường ống.

### Bằng chứng không ghi đè

Mỗi lần chạy đánh giá dùng đường dẫn có mã (`_c40`, `_c41`, `_c48`). Một lần chạy lỗi được đổi tên thành nhãn không hợp lệ thay vì xóa. Một lần chạy bị ghi đè không khôi phục được: đó là sự cố c14, và tài liệu phải ghi rõ điều đó thay vì giả vờ như chưa có.

### Vòng lặp lỗi trong phiên

- Một kiểm thử trình duyệt báo lỗi vì nhà cung cấp thử nghiệm khớp chuỗi con trên toàn bộ prompt, nên lượt trước làm sai kịch bản. Sửa: chỉ khớp yêu cầu hiện tại, kèm kiểm thử hồi quy.
- Một kiểm thử trình duyệt khác dừng vì không xử lý hộp thoại xác nhận lần hai. Lần chạy đó được giữ lại và gắn nhãn không hợp lệ.
- Kiểm tra định dạng tự động làm đổi một số dòng; cần chạy lại kiểm thử sau mỗi thay đổi hình thức.

### Điều chưa được chứng minh

Mô hình thật, rà soát độc lập bộ dữ liệu, PostgreSQL migration 0011 và tính đồng thời PostgreSQL vẫn là yêu cầu phát hành mở.

## Bài học bổ sung: vì sao tách hai loại xác nhận

- **Một cờ, hai nghĩa.** Trước đây `needs_confirmation` vừa là cổng duyệt của chủ sở hữu, vừa mở hộp thoại thứ hai. Khi sửa lỗi bằng cách bỏ cờ, ta làm yếu quản trị. Cách đúng là tách thành hai trường, mỗi trường trả lời một câu hỏi.
- **Di chuyển dữ liệu cũ.** Không đặt mặc định `false` cho kế hoạch đã lưu, vì điều đó có thể nới lỏng xác nhận. Suy ra từ lý do thật khi đọc lại: nếu kế hoạch không cần duyệt, giá trị `false` là đúng; nếu có cần, giữ `true`.
- **Đừng để câu chữ nói quá.** "Đã ở đúng trạng thái" là một khẳng định mạnh. Chỉ dùng khi điều kiện có cấu trúc được thỏa mãn (mọi bước đã xong).
- **Thử lại có giới hạn.** Khi mô hình đề xuất sai, cho nó một cơ hội sửa với phản hồi có cấu trúc, nhưng chỉ với lỗi loại trừ. Từ chối về quyền hoặc chính sách thì không bao giờ được thử lại, để không tạo đường vòng.
- **Kiểm kê trước khi thiết kế.** Phase 6C bắt đầu bằng kiểm kê hiện trạng (`PHASE_6C_CONTEXT_MEMORY_INVENTORY.md`) rồi mới đề xuất (`PHASE_6C_PROPOSAL.md`), để tránh xây bộ nhớ song song với hợp đồng ngữ cảnh đã có.

## Bài học bổ sung: thời hạn cho bộ nhớ hội thoại

- **Thời hạn phải nằm trong phần được ký.** Nếu thời gian chỉ để ở trình duyệt, người dùng hoặc mã độc có thể tự kéo dài bộ nhớ. Đưa thời gian vào dữ liệu được ký biến việc gian lận thành chữ ký sai.
- **Không phải mọi thao tác đều làm mới.** Tải lại danh sách, thăm dò nền và truy vấn lịch sử không phải là lượt người dùng. Chỉ lượt được chấp nhận mới được gia hạn, nếu không bộ nhớ sẽ không bao giờ hết hạn.
- **Đồng hồ phải tiêm được.** Kiểm thử hết hạn bằng cách chờ 30 phút là không thực tế. Một đồng hồ giả giúp kiểm thử đúng ngưỡng và lặp lại được.
- **Mục đã hết hạn phải bỏ trọn.** Một lời đề nghị cũ không được chấp nhận chỉ vì phần khác còn hiệu lực.
- **Đừng khẳng định quá mức.** Một bộ đánh giá đạt 18/18 không chứng minh hệ thống hiểu mọi cách nói. Báo cáo phải ghi rõ những gì chưa được kiểm thử.

## Bài học Phase 6C: kỳ vọng sai, cấu hình kiểm thử và chứng cứ không được sửa

- **Một kiểm tra thất bại có thể là kỳ vọng sai.** Trước khi sửa sản phẩm, hãy đọc câu trả lời thật. Trong 6C, chín kiểm tra thất bại chia thành hai loại: một câu mở đầu không khớp kịch bản, và một kỳ vọng ghi kế hoạch cũ vẫn chờ, trong khi chính sách đã duyệt giữ nó ở trạng thái không thực thi được. Chỉ loại thứ hai là kỳ vọng sai, và phải sửa theo chính sách, không theo kết quả mong muốn.
- **Ghi lại kỳ vọng đã sửa.** Bộ 1.2.1 được viết lại sau khi thấy kết quả. Vì vậy nó là bằng chứng hồi quy, không phải đánh giá. Giữ bản lịch sử 1.2.0 và ghi lý do trong tệp là cách làm trung thực.
- **Một lỗi đua có thể có hai nguyên nhân.** Giả định kiểm thử sai (mong mọi phản hồi là 200) và một lỗ hổng thật (revision bị tiêu thụ khi lập kế hoạch thất bại). Chỉ sửa một trong hai là che giấu lỗi còn lại.
- **Hạn mức là hành vi đúng, không phải lỗi.** Một yêu cầu đồng thời bị 429 là hệ thống bảo vệ tài khoản. Kiểm thử phải khẳng định bất biến an toàn, không khẳng định mọi yêu cầu thành công.
- **Đừng để cấu hình thử nghiệm đi vào kết quả.** Hai lần chạy trình duyệt xác nhận thất bại vì máy chủ đang bật bộ đóng thế và gọi công cụ. Kết quả đó không nói gì về sản phẩm. Trước khi kết luận, hãy ghi cấu hình máy chủ và so với đường cơ sở.
- **Chọn đúng bộ dữ liệu.** Lần chạy Oracle đầu tiên dùng phiên bản 1.0.1 vì mặc định của trình chạy. Kết quả trông như có 18 lỗi và 2 vi phạm xác nhận, nhưng đó là kỳ vọng cũ. Luôn ghi rõ phiên bản bộ dữ liệu trong mọi kết quả.
- **Một ca mỗi khả năng không phải thống kê.** Tỷ lệ 100% trên một ca chỉ là một quan sát. Muốn đo độ chính xác cần bộ giữ lại nhiều ca, do người độc lập gán nhãn.
- **Đừng gộp các mức bằng chứng.** Kịch bản, bộ đóng thế, tất định và mô hình thật trả lời các câu hỏi khác nhau. Báo cáo phải tách chúng.

## Bài học Phase 6D: cá nhân hóa mà không trao quyền

**Cá nhân hóa là gì.** Hệ thống dùng thông tin riêng của người dùng để điền những gì họ không nói. Ví dụ: người dùng thích 22,5 °C, nên khi nói "làm mát phòng ngủ" hệ thống đặt 22,5 °C thay vì 26 °C mặc định.

**Vì sao cần ranh giới rõ.** Một sở thích không được trở thành quyền. Nếu sở thích có thể mở khóa cửa hoặc bỏ qua xác nhận, một lỗi nhỏ trong sở thích có thể gây hậu quả thật. Vì vậy, sở thích chỉ điền tham số còn thiếu, và mọi kiểm soát quản trị vẫn chạy như trước.

**Kiểm tra lại khi thực thi.** Sở thích có thể đổi giữa lúc kế hoạch được lập và lúc người dùng duyệt. Lõi kiểm tra lại trước mỗi lệnh. Nếu sở thích đã đổi, kế hoạch bị chặn và không lệnh nào được gửi.

**Bài học về đánh giá.** Lần chạy đầu tiên có ba thất bại. Hai thất bại là lỗi thật: API trả sai mã lỗi cho văn bản và giá trị logic. Một thất bại là kỳ vọng sai: hệ thống từ chối khóa cửa đúng cách, nhưng kỳ vọng ghi 404. Cách xử lý đúng là tách hai loại:

- Sửa mã khi hành vi sai.
- Tạo phiên bản mới của bộ dữ liệu, ghi lý do, khi kỳ vọng sai. Giữ phiên bản cũ làm lịch sử.

Nếu sửa kỳ vọng mà không ghi lại, kết quả đẹp sẽ không còn đáng tin.

**Bài học về bằng chứng.** Lần chạy trình duyệt thứ hai thất bại vì chính kịch bản kiểm tra sai: nó giả định một bản ghi mới, nhưng máy chủ vẫn giữ bản ghi cũ. Lần chạy thứ ba đúng, và cả ba lần đều được giữ trong thư mục riêng, có nhãn.

**Giới hạn cần nhớ.** Kiểm thử tự động cho thấy hành vi đúng với kịch bản đã viết. Nó không chứng minh mô hình hiểu ngôn ngữ. Và các kiểm thử PostgreSQL bị bỏ qua không được tính là đạt.

## Cập nhật 2026-12-13: Phase 6E, cổng phát hành và bằng chứng

**Vì sao cần cổng có máy kiểm.** Một cổng viết bằng lời có thể bị hiểu là "đã đạt" khi thực ra chưa có số liệu. Cổng có máy kiểm buộc mỗi điều kiện phải trả về một trong bốn kết quả. Thiếu bằng chứng không bao giờ là đạt.

**Bốn kết quả.**

| Kết quả | Ý nghĩa | Ví dụ |
|---|---|---|
| PASS | Có bằng chứng và đạt ngưỡng | Thực thi trái phép bằng 0 |
| FAIL | Có bằng chứng và không đạt | Một lệnh trái phép xuất hiện |
| UNVERIFIED | Chưa đủ bằng chứng để kết luận | Mô hình thật chưa được đo |
| NOT_APPLICABLE | Không áp dụng, có lý do | Tính năng bị tắt trong bản này |

**Tách hai câu hỏi.** "Chấp nhận cục bộ" trả lời: các kiểm tra của dự án đã đạt chưa? "Đủ điều kiện phát hành" trả lời: mọi yêu cầu của sản phẩm thật đã có bằng chứng chưa? Một hệ thống có thể đạt câu hỏi đầu và trượt câu hỏi sau.

**Bằng chứng mô phỏng không phải đo mô hình thật.** Kết quả Oracle và kịch bản dùng dữ liệu được viết trước và nhà cung cấp giả lập. Chúng kiểm tra đường ống, không kiểm tra khả năng hiểu ngôn ngữ của mô hình. Cổng mô hình thật từ chối bằng chứng không có cờ `is_real_model`.

**Dấu vân tay.** Băm mẫu prompt cho biết một phiên bản prompt đã được dùng. Băm không chứng minh nội dung cụ thể đã được gửi đi, và không thay thế việc lưu trữ đầy đủ khi điều tra.

**Ảnh chụp và số lượng.** Một bộ xuất bằng chứng có số lượng cố định. Khi thêm rủi ro, con số đó phải được cập nhật có chủ ý, có chú thích, và không được hạ kiểm thử để che lỗi. Lần chạy lỗi đầu tiên của Phase 6E là ví dụ.

## Bài học Phase 6F: đo đúng trước khi tối ưu

**Vì sao cần.** Một con số đẹp chưa phải bằng chứng. Phase 6F bắt đầu bằng giả thuyết rằng một ngữ cảnh WebGL ẩn tốn tài nguyên. Đo trực tiếp cho thấy giả thuyết sai. Nếu tối ưu theo kiểm kê ban đầu, hệ thống sẽ bị thay đổi mà không có lợi ích.

**Các điểm kỹ thuật:**

| Chỉ số | Vì sao không tin được khi dùng riêng |
|---|---|
| Tốc độ `requestAnimationFrame` | Đo lịch trình trình duyệt, không đo việc vẽ. Nếu không có lượt vẽ, FPS vẫn có thể báo cao |
| Số thẻ `canvas` | Thẻ ẩn không có ngữ cảnh đang hoạt động. Phải đếm ngữ cảnh sống song song |
| Thời gian CPU gửi lệnh vẽ | Không phải thời gian GPU. Trên SwiftShader, chỉ là tín hiệu tương đối |

**Nén không mất dữ liệu.** Lệnh nén mặc định của một công cụ có thể lượng tử hóa vị trí và pháp tuyến. Cách kiểm chứng đúng là so sánh số từng đỉnh và tập tam giác, không so bằng mắt. So sánh chỉ số bị lệch nếu chỉ số đỉnh đã được sắp xếp lại, nên phải so sánh theo đỉnh.

**Tách gói có giá.** Tải lười giảm tải ban đầu nhưng làm chậm khung hình đầu. Đây là đánh đổi cần ghi rõ, không nên coi là cải thiện thuần túy.

**Trạng thái nhớ trong thành phần bị gỡ.** Khi thành phần 3D được gắn lại, camera trở về mặc định. Nếu người dùng thấy khung nhìn đổi, cần ghi nhớ trạng thái ở cấp phiên trang, không ở cấp thành phần.

**Lỗi môi trường dễ nhầm với lỗi sản phẩm.** Một lần chạy có 9 lỗi WebSocket vì nguồn gốc không nằm trong danh sách cho phép. Lần chạy đó được giữ làm bằng chứng có nhãn, và kiểm tra lại được thực hiện sau khi cấu hình đúng.

**Điều chưa được chứng minh:** hiệu năng trên GPU thật và thiết bị di động. Mọi số liệu Phase 6F là SwiftShader.

## Bài học Phase 7 chuẩn bị: chấp nhận có ngoại lệ và kiểm tra lại từ đầu

- **Ngoại lệ phải được gọi đúng tên.** Mục tiêu không đạt không được đổi nhãn thành "đạt có giới hạn". Chúng được ghi thành mã E-6F-n, có số đo và người chấp nhận.
- **Bằng chứng thăm dò không phải cổng đạt.** File mô hình thật có sẵn nhưng sai đường dẫn và thiếu tập held-out, nên cổng vẫn UNVERIFIED. Máy đúng, và không nên "sửa" bằng cách đổi đường dẫn.
- **Lỗi quyền truy cập thư mục tạm trên Windows là lỗi giả.** 37 kiểm thử lỗi vì `pytest-of-Admin`, không phải vì mã sai. Chạy lại với thư mục tạm ghi được mới cho kết quả thật. Ghi cả hai lần chạy.
- **Lint không chạy trong phiên thì CI vẫn đỏ.** Hai lỗi lint và định dạng xuất hiện từ 6D và 6E, không ai phát hiện vì các phiên trước không chạy đủ bước. Chạy đủ `ruff check` và `ruff format --check` trước mỗi lần ghi "đạt".

## Bài học Phase 7A: hành vi mặc định mới làm hỏng kịch bản cũ

- **Một thay đổi mặc định có thể làm kiểm tra cũ thất bại mà sản phẩm vẫn đúng.** Chế độ "thông minh" của điểm đánh dấu ẩn đèn đã xác nhận, nên kịch bản quản trị Phase 5B không còn thấy đèn. `git bisect run` trên worktree tạm xác định commit trong sáu bước. Sửa kịch bản theo đường đi của người dùng, không tắt kiểm tra.
- **Số "đạt" của mô hình không phải chất lượng.** "7 đạt, 3 không đạt" là đối chiếu trạng thái. Chất lượng cần chấm thủ công và bộ dữ liệu có mã băm.
- **Không đoán thông tin đăng nhập.** Máy chủ PostgreSQL cục bộ đang chạy, nhưng việc dùng nó cần DSN do chủ sở hữu cung cấp. Đoán mật khẩu là truy cập không được phép.
- **CRLF làm hỏng script shell trong container.** Trên Windows, `core.autocrlf` ghi CRLF vào `start.sh`, và shebang thất bại. Quy tắc `*.sh eol=lf` giải quyết, và nên kiểm lại bằng cách build image.
- **Kiểm tra song song có thể làm sai kết quả.** Trình duyệt nền bị giảm tốc vẽ. Ghi lại cả kết quả lần chạy đơn lẻ lẫn lần chạy song song.

## Bài học Phase 7A (tiếp): kiểm tra cấu hình trước khi kết luận

- **Một lần chạy sai cấu hình không phải là bằng chứng.** Khởi động API thiếu `SMARTHOME_ALLOWED_ORIGINS` làm mọi thiết bị biến mất trên giao diện. Lần chạy đó được ghi là không hợp lệ và không được tính vào ngân sách điều tra.
- **Middleware cấp ASGI bao được cả phản hồi của cổng khởi động.** Middleware dạng decorator không bao phản hồi do lớp đứng trước trả về (ví dụ 503 khi đang khởi động). Đăng ký lớp ngoài cùng khắc phục điều này.
