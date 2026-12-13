# ADR 0014: Nền tảng Hybrid LLM Agent với gọi công cụ (Phase 6A)

- **Trạng thái:** 🟡 **Proposed, đã triển khai cục bộ**. Mã, kiểm thử tự động với nhà cung cấp giả lập và tài liệu đã có trên nhánh `feat/v6-1-living-digital-twin`. Chưa kiểm chứng với nhà cung cấp LLM thật. Chưa push, chưa merge.
- **Ngày:** 2026-12-13 · **Phiên bản:** V6.1 · **Liên quan:** [ADR 0013](0013-conversational-contract.md), [Phase 6A inventory](../../06_ai_engineering/PHASE_6A_AI_ARCHITECTURE_INVENTORY.md), [Tài liệu V6.1](../../04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)

> **Ghi chú về thứ tự.** Giám đốc yêu cầu viết ADR trước khi sửa kiến trúc AI lõi. Thực tế, một phần mã (hợp đồng nhà cung cấp, bộ công cụ, vòng lặp, điều chỉnh bộ đếm lượt trong quota) đã được viết trước khi ADR này được ghi. ADR vẫn mô tả đúng các quyết định đó và đánh dấu đây là việc ghi nhận hồi tố. Phần còn lại của triển khai (các kiểm thử tích hợp, tài liệu) được làm sau ADR.

## 1. Tóm tắt

Trợ lý hiện tại hiểu yêu cầu bằng hai cách: một bộ định tuyến xác định với khoảng 226 cụm từ tiếng Việt viết tay, và một lần gọi mô hình chỉ trả về văn bản JSON. Mô hình không đọc được nhà một cách chủ động, và mỗi cách diễn đạt mới đòi hỏi thêm luật. ADR này quyết định xây nền tảng gọi công cụ (tool calling) theo hợp đồng không phụ thuộc nhà cung cấp:

- Mô hình được cấp **công cụ chỉ đọc** (danh sách phòng, danh sách thiết bị, trạng thái thiết bị đã xác nhận, môi trường) và **một công cụ đề xuất** (`propose_plan`) để gửi kế hoạch ứng viên theo đúng lược đồ kế hoạch hiện có.
- Mọi lần gọi công cụ chạy trên máy chủ, trong phạm vi nhà của người dùng đã xác thực, qua vòng lặp có giới hạn.
- Kế hoạch ứng viên không phải là quyền thực thi. Nó đi qua toàn bộ kiểm tra hiện có (`check_proposal`, phân quyền, xác nhận, duyệt bằng digest) như kế hoạch từ mô hình trước đây.
- Bộ định tuyến xác định vẫn là đường nhanh cho lệnh rõ ràng. Không thêm cụm từ mới nào.

## 2. Bối cảnh (có dẫn chứng từ mã nguồn)

| Phát hiện | Bằng chứng trong repository |
|---|---|
| Nhà cung cấp LLM chỉ trả về văn bản, không có đường gọi công cụ | `src/smarthome/agent/llm.py` (trước Phase 6A): `LlmProvider.complete`, `complete_detailed(system, user) -> Completion` |
| Bộ định tuyến xác định có hàng trăm cụm từ viết tay | `src/smarthome/agent/router.py`: khoảng 226 dòng chứa chuỗi tiếng Việt có dấu |
| Kế hoạch từ mô hình phải qua kiểm tra và phân quyền | `planner.py`: `check_proposal`, `eligibility.decide`, `finish` |
| Mô hình không đọc được nhà một cách chủ động | Ngữ cảnh nhà được gửi cố định trong một lời nhắc (`household_context`) |
| Quota theo lượt gọi | `agent/quota.py`: `BudgetedProvider` đặt chỗ hạn mức trước mỗi lần gọi và ghi kết quả sau đó |

Yêu cầu từ Giám đốc: ngữ nghĩa, không thêm luật cụm từ; mọi lệnh điều khiển vẫn qua cùng đường an toàn; không tạo kho trạng thái thiết bị thứ hai.

## 3. Phương án đã cân nhắc

| Phương án | Ưu điểm | Nhược điểm | Kết luận |
|---|---|---|---|
| A. Thêm cụm từ cho từng cách diễn đạt | Nhanh, dễ kiểm | Không mở rộng; trái yêu cầu Phase 6A | **Loại** |
| B. Mô hình tự viết kế hoạch từ ngữ cảnh gửi sẵn (đường hiện có) | Đã có | Không đọc được nhà khi ngữ cảnh lớn; không có ranh giới công cụ | Giữ làm đường dự phòng khi tắt công cụ |
| C. Dùng khung LangGraph đầy đủ làm lõi | Có sẵn vòng lặp | Repository chỉ có đồ thị mẫu; thêm phụ thuộc và trạng thái mới; khó giới hạn | **Loại** cho Phase 6A, xem lại sau |
| D. Hợp đồng công cụ không phụ thuộc nhà cung cấp, vòng lặp có giới hạn, công cụ chỉ đọc và một công cụ đề xuất | Tách biệt nhà cung cấp; kiểm được từng lần gọi; không có công cụ ghi | Phải viết bộ chuyển đổi cho từng nhà cung cấp; mỗi lượt là một lần gọi quota | **Chọn** |

## 4. Quyết định

### 4.1 Hợp đồng nhà cung cấp (`agent/tool_contract.py`, `agent/llm.py`)

- Các kiểu trung lập: `ToolSpec` (tên, mô tả, JSON Schema), `ToolCall` (mã gọi, tên, đối số), `ToolResult` (kết quả hoặc mã lỗi cố định), `ModelTurn` (văn bản, lệnh gọi công cụ, số token, phiên bản mô hình), `TranscriptItem`.
- Giao thức `ToolCallingProvider` với `supports_tools` và `complete_turn`. Lõi chỉ dùng các kiểu này.
- **Phát hiện năng lực:** `supports_tool_calling(provider)` chỉ trả về True khi nhà cung cấp khai báo `supports_tools is True` và có `complete_turn`. Không suy ra từ tên nhà cung cấp.
- Anthropic và Gemini có hàm dựng yêu cầu và phân tích phản hồi thuần (không gọi mạng), được kiểm thử riêng.
- Lỗi HTTP, hết thời gian chờ, phản hồi sai đều được rút gọn thành `LlmError` với lý do cố định. Khóa API, nội dung yêu cầu và phản hồi thô không bao giờ đi vào thông báo lỗi (có kiểm thử).

### 4.2 Bộ công cụ (`agent/tool_registry.py`)

| Công cụ | Loại | Dữ liệu trả về | Ghi chú |
|---|---|---|---|
| `list_rooms` | chỉ đọc | id và tên phòng của nhà | Chỉ nhà của người dùng |
| `list_devices` | chỉ đọc | id, tên, phòng, loại thiết bị | Lọc theo phòng hoặc loại (enum) |
| `get_device_state` | chỉ đọc | thiết bị, khả năng, giá trị hiện tại, độ tươi (`confirmed`, `stale`, `unknown`, `offline`, `pending`) | Thiết bị của nhà khác trả về `not_found` |
| `get_environment` | chỉ đọc | cảm biến nhiệt độ và độ ẩm, giờ địa phương | Không gửi tọa độ hay định danh thành viên |
| `propose_plan` | đề xuất | không chạy gì | Đối số là lược đồ kế hoạch hiện có; đi qua `Proposal` và `check_proposal` |

- Không có công cụ điều khiển, SQL, shell, HTTP tùy ý hay quản trị. Kiểm thử đăng ký kiểm tra điều này.
- Trình xác thực đối số hỗ trợ một tập con JSON Schema (kiểu, enum, trường bắt buộc, trường thừa, độ dài, giới hạn số). Đối số sai bị từ chối **trước** khi hàm chạy.
- Kết quả bị giới hạn 4000 ký tự. Lỗi trả về mã cố định (`unknown_tool`, `invalid_arguments`, `not_found`, `tool_failed`, `result_too_large`).

### 4.3 Vòng lặp có giới hạn (`agent/tool_loop.py`)

Mỗi yêu cầu đi qua tối đa các giới hạn có cấu hình:

| Giới hạn | Mặc định | Cấu hình |
|---|---|---|
| Số lượt mô hình | 4 | `SMARTHOME_AI_TOOL_MAX_ITERATIONS` (1–8) |
| Số lần gọi công cụ | 6 | `SMARTHOME_AI_TOOL_MAX_CALLS` (0–16) |
| Thời gian | 20 giây | `SMARTHOME_AI_TOOL_TIMEOUT_S` (≤ 60) |
| Tổng token | 20 000 | `SMARTHOME_AI_TOOL_MAX_TOTAL_TOKENS` |

- Một lệnh gọi có cùng tên và đối số lặp lần thứ ba sẽ dừng vòng lặp (`loop_detected`).
- Khi gặp giới hạn, lỗi nhà cung cấp hoặc phản hồi sai, vòng lặp kết thúc với trạng thái `failed` và **không tạo kế hoạch nào**. Không có kế hoạch một phần nào được chạy.
- Kết thúc có thể là `proposal` (một lần `propose_plan` hợp lệ về lược đồ), `text` (phản hồi văn bản không có lệnh gọi, được phân tích như trước) hoặc `failed`.
- Giới hạn token được kiểm tra **trước** mỗi lượt. Một lượt vượt ngưỡng đã được trả tiền nên có thể vượt ngưỡng một lần; giới hạn cứng nằm ở đặt chỗ quota.

### 4.4 Tích hợp với đường lập kế hoạch hiện có (`agent/planner.py`, `api/routes/plans.py`)

- `plan_request` nhận thêm `tool_limits`. Mặc định là `None`: không có vòng lặp, đường văn bản như cũ.
- Thứ tự xử lý:
  1. Bộ định tuyến xác định (không đổi). Lệnh rõ ràng không gọi mô hình.
  2. Nếu cần mô hình và `tool_limits` có giá trị và nhà cung cấp hỗ trợ công cụ: chạy vòng lặp.
  3. Ngược lại: đường văn bản như trước.
- Đầu ra vòng lặp đi vào **cùng** đường sau đó: phân tích `Proposal`, kiểm tra yêu cầu ý định, `check_proposal`, `eligibility.decide`, lưu trữ, audit. Không có đường tắt.
- Lời nhắc công cụ không chứa dữ liệu nhà; mô hình tự đọc qua công cụ. Nội dung yêu cầu được trung hòa như trước.
- Cờ `SMARTHOME_AI_TOOL_CALLING_ENABLED` mặc định **tắt**. Bật cờ chỉ có ý nghĩa khi có nhà cung cấp hỗ trợ công cụ.

### 4.5 Quota và ngân sách lượt (`agent/quota.py`)

- `BudgetedProvider.complete_turn` đặt chỗ hạn mức trước mỗi lượt, ghi số token sau đó (kể cả khi lỗi), và từ chối lượt vượt `max_calls`.
- Route đặt `max_calls` bằng `max_iterations` khi bật công cụ, và bằng 1 khi tắt. Một vòng lặp N lượt cần N lần đặt chỗ.
- Lỗi quota, lỗi kích thước và lỗi ngân sách **không bị nuốt**: chúng đi lên route và được trả về bằng mã HTTP hiện có (có kiểm thử).

### 4.6 Ranh giới tin cậy

```mermaid
flowchart LR
    subgraph Browser[Trình duyệt]
        U[Người dùng]
    end
    subgraph Server[Máy chủ SmartHome]
        ID[Xác thực: người dùng, vai trò, nhà]
        R[Bộ định tuyến xác định]
        L[Vòng lặp có giới hạn]
        T[Công cụ chỉ đọc]
        P[propose_plan: không chạy]
        G[Kiểm tra, phân quyền, xác nhận, digest]
        C[ControlService: duy nhất được đổi thiết bị]
    end
    M[(Mô hình LLM bên ngoài)]

    U -->|yêu cầu| ID --> R
    R -->|rõ ràng| G
    R -->|cần mô hình| L
    L <-->|lượt và lệnh gọi| M
    L -->|lệnh gọi đã kiểm tra| T
    L -->|đối số đề xuất| P --> G
    G -->|được duyệt| C
```

- Vai trò, nhà và người dùng do **máy chủ** xác định từ phiên. Mô hình không có đường để đặt chúng.
- Kết quả công cụ, tên thiết bị và nội dung yêu cầu là **dữ liệu không đáng tin**; lời nhắc hệ thống yêu cầu bỏ qua mọi chỉ dẫn nằm trong dữ liệu.
- Kế hoạch đề xuất không phải là quyền thực thi. Kiểm tra cuối cùng vẫn là `check_proposal` và phân quyền tại thời điểm thực thi.

### 4.7 Quan sát được (`agent/tool_loop.py`, `agent/planner.py`)

- Mỗi lần kết thúc vòng lặp ghi một dòng `AGENT_LOOP_ENDED` với kết quả, số lượt, số lần gọi, số lần từ chối và độ trễ. Không ghi nội dung yêu cầu, khóa, lời nhắc hay suy luận nội bộ của mô hình.
- Bản ghi tương tác AI giữ nhà nước, nhà cung cấp, mô hình, số token, mã lỗi cố định (`tool_loop_<lý do>`), và kết quả kiểm tra.

## 5. Hệ quả

- **Chi phí:** một yêu cầu cần mô hình có thể dùng tới 4 lượt thay vì 1. Trên hạn mức miễn phí, số lần gọi tăng đáng kể; cần đo bằng nhà cung cấp thật (chưa làm).
- **Độ trễ:** tăng theo số lượt; giới hạn 20 giây được áp dụng.
- **Độ chính xác đường mô hình:** chưa đo trên mô hình thật. Các kết quả trong báo cáo là từ nhà cung cấp giả lập.
- **Cổng xác nhận ý định vẫn giữ nguyên:** kế hoạch từ mô hình chỉ chạy khi câu yêu cầu nêu rõ thiết bị hoặc chấp nhận một đề nghị mà máy chủ đã lưu. Một kế hoạch đúng về ngữ nghĩa nhưng diễn đạt mơ hồ sẽ thành câu hỏi làm rõ, không chạy. Đây là hành vi an toàn có chủ đích, nhưng nó giới hạn mức độ "hiểu" thực tế của trợ lý.
- **Không có kho trạng thái mới.** Công cụ đọc từ `ControlService` và `grounding`.
- **Mặc định tắt:** không có thay đổi hành vi cho người dùng hiện tại khi cờ tắt.

## 6. Giới hạn đã biết (chuyển sang các phase sau)

| Mã | Giới hạn | Phase dự kiến |
|---|---|---|
| G-2 | Bộ định tuyến xác định vẫn có khoảng 226 cụm từ. Chưa xóa vì là đường an toàn và đường dự phòng khi tắt công cụ. | 6B |
| G-3 | Thông báo "chưa hỗ trợ" chưa nêu lý do cụ thể. Công cụ `explain_capability` chưa được thêm. | 6B |
| G-5 | Chưa có bộ đánh giá paraphrase tiếng Việt cho đường công cụ. | 6E |
| G-6 | Ba ca hội thoại đã biết (`indirect-02`, `indirect-03`, `multi-01`) vẫn thất bại; `AI-CTX-01` cũng vẫn cần xem lại. Không sửa để đạt điểm. | 6B/6E |
| G-7 | Chưa kiểm chứng với nhà cung cấp LLM thật. | 6F, Phase 7 |
| — | Chưa có công cụ đề xuất cho nhiều thiết bị theo phòng; mô hình chỉ có một lệnh `propose_plan` mỗi vòng. | 6B |
| — | Chưa có bộ nhớ hội thoại dài hạn. | 6C |

## 7. Khi nào xem lại

- Có nhà cung cấp LLM thật được ủy quyền: chạy kiểm thử tích hợp nhỏ (đã có kế hoạch trong tài liệu, mục 11 của yêu cầu Phase 6A).
- Nếu số lần gọi mô hình trên thực tế vượt ngân sách, điều chỉnh `max_iterations` hoặc chuyển công cụ đọc sang bộ nhớ đệm.
- Nếu cổng xác nhận ý định làm giảm đáng kể tỷ lệ thành công của các diễn đạt hợp lệ, xem lại trong Phase 6B (không nới cổng này trong Phase 6A).
- Nếu cần nhiều luồng công việc phức tạp, cân nhắc lại LangGraph (phương án C).

## 8. Cập nhật 2026-12-13: kiểm chứng ngân sách, số lượng kiểm thử và trạng thái nhà cung cấp

- **Nhà cung cấp thật:** chưa kiểm chứng. Không có khóa được ủy quyền trong phiên. Runbook và script kiểm chứng có điều kiện chạy nghiêm ngặt đã được chuẩn bị: [runbook](../../06_ai_engineering/PHASE_6A_REAL_PROVIDER_VALIDATION.md), `eval/scripts/run_real_provider_validation.py`. Script từ chối chạy khi thiếu cờ xác nhận, khóa, cờ công cụ hoặc môi trường phù hợp.
- **Đảm bảo ngân sách (đã kiểm tra mã):** thi hành cứng số lượt (`max_calls`), số ký tự đầu vào mỗi lượt (`max_prompt_chars`) và số token đầu ra mỗi lượt (1024 trong yêu cầu gửi nhà cung cấp). Đặt chỗ quota dùng ước lượng `ký tự/2 + 1024`. **Tổng token của một yêu cầu không được thi hành cứng**: kiểm tra giữa các lượt dựa trên số token nhà cung cấp báo cáo, nên một lượt có thể vượt ngưỡng. Không được gọi đây là giới hạn cứng.
- **Thời gian:** kiểm tra giữa các lượt; một lượt đang chạy không bị cắt. Thời gian chờ HTTP từng lượt là giới hạn cứng.
- **Số lượng kiểm thử (đã đối soát):** chạy lại `62f66a3` cho 1931 đạt và 271 bỏ qua (mốc lịch sử 1929 không tái lập được). Hiện tại: 1994 đạt, 271 bỏ qua. Chênh 63 = 48 ca gọi công cụ + 9 ca runner kiểm chứng + 6 ca tài liệu (245 lên 251, do thêm tài liệu được quét).
- **Cổng ý định:** đã xác định nguyên nhân: `requested_devices` yêu cầu động từ điều khiển và thiết bị nêu tên bằng từ vựng cố định. Đây là cơ chế cùng loại với bộ định tuyến, không phải lỗi cài đặt riêng. Không nới lỏng. Thay thế được đề xuất trong [đề xuất 6B](../../06_ai_engineering/PHASE_6B_PROPOSAL.md) (xác nhận tập đã phân giải).
- **Quyết định mới:** giữ mặc định tắt; giữ cổng ý định; không thêm cụm từ; 6B là đề xuất cần chủ dự án quyết ba điểm (trải nghiệm xác nhận, ngưỡng số thiết bị, khóa và cửa).

