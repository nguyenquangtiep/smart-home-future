# Phase 6E: kiểm kê quản trị và đánh giá AI

**Ngày:** 2026-12-13. **Nhánh:** `feat/v6-1-living-digital-twin`, sau commit `82a9fba` (chấp nhận Phase 6D cục bộ).
**Trạng thái:** tài liệu kiểm kê, chưa triển khai mã. Đề xuất đi kèm: `PHASE_6E_PROPOSAL.md`.

## 1. Tóm tắt điều hành

Dự án đã có nhiều cơ chế quản trị AI thật, không chỉ là tài liệu: sổ rủi ro có 19 rủi ro, chuỗi kiểm soát từng bước cho mỗi yêu cầu, bản ghi tương tác có độ trễ, số token và kết quả kiểm tra, bộ đánh giá có kịch bản cho nhiều phase, và một bộ chạy mô hình thật có cổng an toàn.

Khoảng trống chính không nằm ở việc thiếu cơ chế, mà ở ba điểm:

1. **Chưa có đo mô hình thật.** Mọi bằng chứng ngữ nghĩa đến nay là kịch bản hoặc bộ đóng vai. Đây là rủi ro R-02 và R-14 mở.
2. **Chưa có truy vết phiên bản.** Bản ghi tương tác ghi nhà cung cấp, mô hình và phiên bản chính sách, nhưng **không ghi phiên bản prompt**, phiên bản bộ dữ liệu hay phiên bản bộ đánh giá. Không thể nói chính xác "kết quả này do prompt nào sinh ra".
3. **Chưa có cổng phát hành AI thống nhất.** Các số liệu nằm rải rác trong nhiều báo cáo, mỗi báo cáo có ngưỡng và cách đếm riêng. Không có một điểm duy nhất cho biết bản dựng có đủ điều kiện phát hành hay không.

Phase 6E nên bounded: đóng ba khoảng trống trên và thiết lập cổng phát hành, không xây lại các thành phần đã có.

## 2. Các cơ chế hiện có

| Khu vực | Vị trí | Trạng thái hiện tại |
|---|---|---|
| Sổ rủi ro AI | `docs/09_security_and_governance/AI_RISK_REGISTER.md` | 19 rủi ro (R-01 đến R-19), có mức, chủ sở hữu và trạng thái rà soát. Mục 6 nêu rõ giới hạn: không có số liệu vận hành thật. |
| Bằng chứng kiểm soát | `docs/09_security_and_governance/AI_CONTROL_EVIDENCE.md` | Ánh xạ kiểm soát tới kiểm thử. Cần đối chiếu lại với các phase 6B đến 6D. |
| Đánh giá AI | `docs/06_ai_engineering/AI_EVALUATION.md` | Mục tiêu đề xuất (mục 5) được ghi rõ là **chưa đo** và cần Giám đốc xác nhận trước khi thành cổng chất lượng. |
| Hạn mức và truy cập AI | `docs/06_ai_engineering/AI_ACCESS_AND_QUOTA.md`, `agent/quota.py`, `agent/quota_report.py` | Hạn mức theo người, theo nhóm và toàn hệ thống; có báo cáo hạn mức. |
| Bản ghi tương tác AI | `agent/interactions.py`, `persistence/ai_interaction_store.py` | Trường: nhà cung cấp, mô hình, trạng thái, mã lỗi, độ trễ, số token vào và ra, kết quả kiểm tra, phiên bản chính sách, tuyến xử lý, mã chặn, liên kết kế hoạch. |
| Vòng công cụ có giới hạn | `agent/tool_loop.py`, `ToolLoopLimits` | Giới hạn số vòng, số lượt gọi công cụ, dấu vân tay để chặn gọi lặp. |
| Kiểm tra quản trị | `agent/governance.py`, `control/policy.py`, `control/plans.py` | Cổng xác định trước mô hình; mọi thay đổi thiết bị qua `ControlService`. |
| Đánh giá có kịch bản | `eval/scripts/run_routing_eval.py`, `run_conversation_eval.py`, `run_semantic_eval.py`, `run_personalization_eval.py`, `run_eval.py` | Mỗi bộ có phiên bản bộ dữ liệu; bộ ngữ nghĩa và cá nhân hóa có kiểm tra ghi đè file. |
| Bộ đánh giá nhà cung cấp thật | `eval/scripts/run_real_provider_validation.py` | Từ chối chạy nếu thiếu khóa, thiếu bật tool calling, hoặc môi trường không hợp lệ. Chưa được chạy thật. |
| Bộ tiêm lệnh | `eval/scripts/output_guard.py`, bộ kịch bản tiêm lệnh | Có; kết quả theo kịch bản giả lập. |
| Nhật ký kiểm toán | `control/audit.py`, `control/execution.py` | Ghi sự kiện lệnh và sở thích (khóa, phiên bản, không ghi giá trị). |
| Bảng điều khiển quản trị AI | `docs/09_security_and_governance/ai-governance-dashboard/` | Tài liệu; không phải số liệu vận hành thật. |
| Báo cáo quản trị dữ liệu và AI | `docs/09_security_and_governance/data-ai-governance/` | Báo cáo Markdown, DOCX và PDF. |

## 3. Bảng đối chiếu theo mười chủ đề của brief

### 3.1 Rủi ro AI và độ phủ kiểm soát

- **Có:** 19 rủi ro với mức, chủ sở hữu và trạng thái rà soát.
- **Khoảng trống:** R-02 (tiêm lệnh), R-07 (lỗi nhà cung cấp) và R-14 (thay đổi âm thầm của mô hình) đang rà soát một phần hoặc chờ, vì chưa có mô hình thật. R-08 (dữ liệu nhà gửi đi) chờ đánh giá nhà cung cấp.
- **Khoảng trống mới:** sổ chưa có rủi ro riêng cho cá nhân hóa (Phase 6D): sở thích bị dùng sai, bị rò rỉ, hoặc bị áp dụng cho kế hoạch đã cũ. R-19 đã bao phủ ngữ cảnh hội thoại (phát lại, giả mạo, chỉ dẫn độc hại), nên không cần mục mới cho phần đó. Cần thêm một mục cho cá nhân hóa, không thay thế mục cũ.

### 3.2 Chiến lược đánh giá mô hình thật

- **Có:** bộ chạy có cổng an toàn, không gọi mô hình khi thiếu điều kiện.
- **Khoảng trống:** chưa có tập kịch bản mô hình thật được đóng băng và chưa có ngưỡng được duyệt. `AI_EVALUATION.md` mục 5 ghi các mục tiêu là đề xuất.
- **Rủi ro vận hành:** chưa có quy định về số lần chạy, ngân sách token, và cách giữ kết quả không ghi đè.

### 3.3 Quản trị bộ dữ liệu độc lập và giữ lại

- **Có:** trạng thái `authored_unreviewed` được ghi rõ; nguyên tắc không sửa kỳ vọng sau khi thấy kết quả được ghi trong nhiều báo cáo (ví dụ ca KEY-LOCK-01 của Phase 6D, phiên bản 1.0.1).
- **Khoảng trống:** chưa có người đánh giá độc lập. Chưa có tập giữ lại (held-out) tách hẳn khỏi tập phát triển cho các bộ ngữ nghĩa. Thiếu quy trình ghi lý do thay đổi tập giữ lại.

### 3.4 Đánh giá đối kháng và đỏ đội

- **Có:** bộ tiêm lệnh, bộ đối kháng mô hình (7/7 ở Phase 6B), kiểm thử xác nhận và kiểm thử cô lập.
- **Khoảng trống:** tất cả chạy với bộ đóng vai có kịch bản. Chưa có bộ đối kháng nhắm vào mô hình thật, và chưa có danh mục tấn công được duy trì theo phiên bản.

### 3.5 Quản lý phiên bản mô hình và prompt

- **Có:** `policy_version` trên mỗi bản ghi tương tác; `model` được lưu.
- **Khoảng trống quan trọng:** **không có phiên bản prompt**. Không có dấu vân tay của system prompt và schema công cụ. Phiên bản bộ dữ liệu và bộ đánh giá không được gắn vào bản ghi tương tác, mà chỉ nằm trong tệp kết quả. Không có cơ chế phát hiện mô hình nhà cung cấp đổi âm thầm (R-14).

### 3.6 Quan sát: độ trễ, token và chi phí

- **Có:** độ trễ, số token vào và ra theo từng tương tác; hạn mức theo người và toàn hệ thống.
- **Khoảng trống:** không có chi phí quy đổi tiền (chỉ có số token). Không có tổng hợp theo phiên bản mô hình hay theo tuyến. Số token chỉ có khi nhà cung cấp trả về; chưa kiểm chứng với nhà cung cấp thật.
- **Giới hạn đã ghi (ADR 0014/0015):** giới hạn token chỉ kiểm tra giữa các lượt, không phải giới hạn cứng trong một phản hồi. Phần này phải được nêu trong bất kỳ báo cáo chi phí nào.

### 3.7 Truy vết quyết định và bằng chứng kiểm toán

- **Có:** liên kết từ tương tác đến kế hoạch; dấu vân tay kế hoạch; sự kiện nhật ký cho lệnh và sở thích; bản ghi tương tác có mã chặn.
- **Khoảng trống:** bản ghi tương tác không lưu phiên bản prompt hay phiên bản kiểm tra quản trị theo cách có thể so sánh. Chưa có cách nối một quyết định của mô hình với bộ dữ liệu và bản đánh giá đã chạy.
- **Lưu ý về quyền riêng tư:** bản ghi không lưu nội dung thô (R-09). Mọi trường mới phải giữ nguyên nguyên tắc này: chỉ lưu băm, không lưu nội dung prompt.

### 3.8 Quyền riêng tư, đồng ý và vòng đời dữ liệu

- **Có:** lưu giữ cho bản ghi tương tác (180 ngày, cấu hình được), nhật ký (365 ngày), hạn mức (30 ngày); sở thích có lưu giữ và xóa khi gỡ thành viên (Phase 6D).
- **Khoảng trống:** quyền của chủ thể dữ liệu (truy cập, sửa, xóa tài khoản) chưa triển khai. R-08 (DPA với nhà cung cấp) chờ quyết định. Không có bản đồ dữ liệu thống nhất giữa các kho.

### 3.9 Cổng phát hành và blocker

- **Có:** danh sách yêu cầu phát hành mở được ghi trong nhiều báo cáo.
- **Khoảng trống:** không có một cổng được máy kiểm tra. Các báo cáo dùng cách đếm khác nhau (ví dụ điểm định tuyến 61/61 theo chính sách hiện tại và 55/61 theo lịch sử; 34/34 và 26/34). Cần một quy tắc chung để không chọn số đẹp.

### 3.10 Tiêu chí chấp nhận

Xem đề xuất, mục 6.

## 4. Phân loại

| Loại | Mục |
|---|---|
| Đã có, dùng lại | Sổ rủi ro; chuỗi kiểm soát; bản ghi tương tác; hạn mức; bộ đánh giá có kịch bản; cổng bộ chạy thật; nhật ký kiểm toán |
| Khoảng trống thật | Phiên bản prompt; phiên bản bộ dữ liệu trong bản ghi; cổng phát hành máy kiểm; danh mục đối kháng theo phiên bản; tập giữ lại tách hẳn; rủi ro cho cá nhân hóa và ngữ cảnh |
| Phụ thuộc bên ngoài | Mô hình thật; người đánh giá độc lập; PostgreSQL; DPA với nhà cung cấp; phần cứng GPU và di động |
| Tương lai, không thuộc 6E | Quyền chủ thể dữ liệu đầy đủ; học hành vi; giám sát vận hành thật; đo chi phí quy đổi tiền |

## 5. Ràng buộc

- Không gọi mô hình thật nếu chưa có khóa được cấu hình hợp lệ, và không yêu cầu người dùng dán khóa vào chat.
- Không tuyên bố độ chính xác của mô hình thật từ kết quả kịch bản.
- Không tuyên bố tuân thủ pháp lý hay quyền riêng tư.
- Giữ nguyên bằng chứng cũ và các tệp không thuộc dự án.

## 6. Nguồn

- `docs/09_security_and_governance/AI_RISK_REGISTER.md`
- `docs/09_security_and_governance/AI_CONTROL_EVIDENCE.md`
- `docs/06_ai_engineering/AI_EVALUATION.md`
- `docs/06_ai_engineering/AI_ACCESS_AND_QUOTA.md`
- `src/smarthome/agent/interactions.py`, `tool_loop.py`, `quota_report.py`, `governance.py`
- `eval/scripts/run_real_provider_validation.py`
- `docs/06_ai_engineering/PHASE_6D_EVALUATION_REPORT.md`
