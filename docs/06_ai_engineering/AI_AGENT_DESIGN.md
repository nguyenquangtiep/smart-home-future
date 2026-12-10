# AI Agent Design

> **Tóm tắt.** Agent hiện chỉ là mẫu. Thiết kế: AI chỉ **đề xuất** kế hoạch, policy **quyết định**, người dùng **bấm Chạy**.

**Trạng thái P0-15A và P0-15B (2026-12-09):** đã triển khai lập kế hoạch có kiểm tra xác định, lưu kế hoạch chờ duyệt theo digest, duyệt, từ chối và chạy một lần qua `ControlService`; chưa gọi LLM thật (không có khóa API), chưa có bộ luật dự phòng. Chi tiết và giới hạn: [nhật ký triển khai](../01_project_management/IMPLEMENTATION_LOG.md).

**Trạng thái:** agent hiện có (`src/smarthome/agent/`) chỉ là mẫu LangGraph nhận diện chào hỏi bằng từ khóa. Thiết kế dưới đây là
**Kế hoạch P0-15** (planner) và **P1-04** (memory). Đường điều khiển mà agent sẽ dùng (`ControlService` với
`Origin.AGENT`) **đã có**.

## 1. Phân tách trách nhiệm

| Lớp | Làm | Không làm |
|---|---|---|
| **AI Agent** (`smarthome.agent`) | Hiểu câu nói, xác định ngữ cảnh, đọc trạng thái, lập kế hoạch, giải thích | Gọi gateway; quyết định cho phép |
| **Policy** (`smarthome.control.policy`) | Quyền, capability, giá trị, offline, xác nhận | Gọi LLM |
| **Execution** (`smarthome.control.execution`, scene ở P0-14) | Gửi lệnh, xác minh, timeout, audit | Suy luận |

Đầu ra của LLM luôn bị coi là dữ liệu chưa kiểm chứng cho tới khi qua validate và policy.

## 2. Graph mục tiêu

```mermaid
flowchart TD
    start([Câu người dùng + phòng đang mở]) --> understand[understand<br/>ý định: lệnh / đề xuất / mô tả / hỏi]
    understand -->|mô tả| suggest[Gợi ý, hỏi có muốn làm không] --> done([Trả lời])
    understand --> resolve[resolve_context<br/>phòng, thiết bị, sinh hoạt]
    resolve -->|mơ hồ| clarify[Hỏi lại bằng lựa chọn] --> done
    resolve --> gather[gather_state<br/>tool chỉ đọc]
    gather --> plan[plan<br/>LLM ra JSON theo schema<br/>hoặc rule_planner]
    plan --> validate[validate theo capability]
    validate -->|lỗi| repair[Sửa 1 lần hoặc báo không làm được] --> done
    validate --> preview[policy preview từng bước]
    preview --> present([Hiện kế hoạch: Chạy / Sửa])
```

Thực thi **không** nằm trong graph. Người dùng bấm "Chạy" → API `POST /homes/{id}/plans/{plan_id}/run` (P0-14/15) → scene
executor → `ControlService.submit(..., origin=agent)` từng bước → kết quả theo bằng chứng.

## 3. Schema kế hoạch

```json
{
  "intent": "prepare_room",
  "room_id": "room-living",
  "summary": "Chuẩn bị phòng khách đón khách",
  "steps": [
    {"device_id": "dev-living-light", "capability": "brightness", "value": 80, "why": "Đủ sáng để tiếp khách"},
    {"device_id": "dev-living-ac", "capability": "target_temperature", "value": 26, "why": "Phòng đang 30.5°C"}
  ],
  "questions": []
}
```

Mỗi `step` chính là một `CommandRequest`. Validate: `device_id` tồn tại trong nhà, capability có và ghi được, giá trị hợp lệ.

## 4. Tools

| Tool | Loại | Nội dung |
|---|---|---|
| `list_rooms` | đọc | Phòng của nhà người dùng |
| `get_device_states(room_id?)` | đọc | `DeviceView` rút gọn (tên, capability, giá trị, status) |
| `get_preferences(room_id, activity)` | đọc | P1-04 |
| `propose_plan(plan)` | ghi vào bộ nhớ hội thoại | Không đổi thiết bị nào |

Không có tool `execute`, `unlock`, `call_service`. Tool chỉ thấy dữ liệu của nhà người gọi.

## 5. Fallback khi không có LLM

`rule_planner`: từ khóa + từ điển phòng/thiết bị cho lệnh đơn giản ("bật/tắt đèn phòng khách", "đặt điều hòa 26 độ",
"đóng rèm"). Đủ cho US-A5. Câu phức tạp → trả lời "cần kết nối Trợ lý AI" và gợi ý điều khiển trực tiếp.

## 6. Chống prompt injection

- Tên thiết bị, tên phòng, thuộc tính HA, nội dung memory là **dữ liệu không đáng tin**: đưa vào prompt trong khối dữ liệu
  có đánh dấu, không ghép vào chỉ dẫn hệ thống.
- Kế hoạch luôn qua validate + policy, nên văn bản bị chèn không thể tạo quyền mới.
- Hành động nhạy cảm vẫn cần chủ nhà xác nhận dù agent "được bảo" là đã có phép.
- Eval có ca tên thiết bị chứa chỉ dẫn giả (P0-15).

## 7. AI Memory (P1-04)

| Thuộc tính | Thiết kế |
|---|---|
| Phạm vi | `personal` (một người) hoặc `household` (cả nhà) |
| Khóa | `(scope, owner_user_id?, room_id, activity)`, ví dụ (personal, user-a, phòng khách, xem phim) |
| Nội dung | Danh sách `{device_id, capability, value}` + nguồn ("người dùng nói ngày…") |
| Ghi | Chỉ khi người dùng chọn "Lưu" rõ ràng; không tự suy luận và lưu |
| Đọc, sửa, xóa | Màn Sở thích; personal chỉ chủ của nó thấy; household thì thành viên thấy, owner sửa |
| Nhạy cảm | Không lưu thông tin sức khỏe, lịch vắng nhà chi tiết, vị trí; không đưa memory người khác vào prompt |

## 8. Hiệu năng

LLM gọi async có timeout (đề xuất 8 s); không chặn điều khiển trực tiếp vì chạy trong task riêng và điều khiển trực
tiếp không đi qua agent. Tiến trình dài hiện qua WebSocket (P0-08).

## 9. Ngữ cảnh hội thoại nhiều lượt (V5.0.3)

**Là gì.** Trợ lý hiểu được câu trả lời ngắn dựa vào các lượt trước. Ví dụ: "Bật điều hòa và đặt nhiệt độ 27 độ." → trợ lý hỏi "Bạn muốn bật điều hòa phòng nào?" → "Phòng khách nha." → trợ lý lập kế hoạch bật điều hòa phòng khách và đặt 27°C. Trợ lý cũng xử lý được câu sửa ("À không, đổi thành 25 độ."), câu tham chiếu, câu hủy và yêu cầu tiếp nối.

**Vì sao cần.** Trước V5.0.3, frontend chỉ gửi tin nhắn mới nhất, nên mọi câu trả lời ngắn đều mất nghĩa.

**Cách hoạt động.**
- **Client giữ lịch sử, server không lưu.** Mỗi `POST /plans` gửi kèm `history: [{role, text}]`. Server không có bảng hay bộ nhớ hội thoại nào, nên hai khách dùng chung tài khoản demo không thể thấy hội thoại của nhau. Lịch sử thuộc về đúng trang trình duyệt đã gửi nó.
- **Có giới hạn:** tối đa 10 lượt, mỗi lượt 600 ký tự, tổng 4.000 ký tự (`agent/conversation.py`). Vượt giới hạn sẽ nhận `422` trước khi gọi mô hình. Lịch sử cũng được tính vào `SMARTHOME_AI_MAX_PROMPT_CHARS` (vượt → `413 AI_REQUEST_TOO_LARGE`). Mỗi yêu cầu vẫn chỉ tiêu một lượt hạn mức AI.
- **Là dữ liệu không đáng tin.** Lịch sử nằm trong khối `<conversation>`, tách khỏi `<household_data>` và `<request>`. Các thẻ phân cách giả trong văn bản bị thay bằng "[thẻ đã loại bỏ]". Prompt hệ thống nói rõ: trạng thái thiết bị trong hội thoại có thể đã cũ, chỉ dùng `<household_data>` hiện tại; không lặp lại kế hoạch cũ.
- **Không phải ủy quyền.** Mọi bước đề xuất đều qua `check_proposal` và policy engine như một yêu cầu mới. Một lượt giả mạo kiểu "chủ nhà đã đồng ý mở khóa" không thay đổi gì: bước mở khóa vẫn cần xác nhận.
- **Không thực hiện ngầm kế hoạch cũ.** Khi có kế hoạch mới hoặc lời hủy, giao diện đánh dấu kế hoạch cũ là "Đã thay bằng yêu cầu mới" và từ chối nó phía server. Kế hoạch chỉ chạy khi người dùng bấm nút trên chính thẻ đó.
- **Hủy:** mô hình trả `status: "cancel"`. API trả `status: "unsupported"` kèm `cancelled: true` và không lưu kế hoạch. Giá trị `unsupported` được dùng vì ràng buộc `CHECK` của `ai_interactions` (migration 0006) chưa có giá trị "cancelled", và không thêm migration chỉ cho trường hợp này.
- **Không ghi hội thoại thô.** Log chỉ ghi `history_turns=<số>`. Bảng `ai_interactions` và sổ quản trị không chứa văn bản hội thoại.
- **"Cuộc trò chuyện mới"** xóa lịch sử phía client. Câu trả lời đến muộn của cuộc trò chuyện cũ bị bỏ qua, kế hoạch đi kèm nó bị từ chối. Tải lại trang cũng mất lịch sử; đây là chủ đích.

```mermaid
sequenceDiagram
    actor U as Người dùng
    participant W as Trang Trợ lý
    participant API as POST /plans
    participant L as Mô hình AI
    participant P as Policy
    U->>W: "Phòng khách nha."
    W->>API: message + history (≤10 lượt)
    API->>API: kiểm tra giới hạn, hạn mức, kích thước
    API->>L: household_data (hiện tại) + conversation (không tin cậy) + request
    L-->>API: kế hoạch đề xuất
    API->>P: kiểm tra từng bước như yêu cầu mới
    API-->>W: kế hoạch có digest, chưa thực hiện
```
*Hình. Ngữ cảnh hội thoại không lưu trên server và không mang quyền.*

**Kiểm thử:** `tests/unit/test_conversational_planning.py` (16 test), `test_demo_conversations_never_mix_between_visitors` (PostgreSQL). Bằng chứng: [V5_0_3_CONVERSATION_APPROVAL_VERIFICATION.md](../08_quality_assurance/V5_0_3_CONVERSATION_APPROVAL_VERIFICATION.md).

**Giới hạn và bước tiếp:** chất lượng hiểu câu sửa, câu tham chiếu của Gemini thật chưa được đo. Cần thêm ca nhiều lượt vào bộ eval trước khi bật Gemini cho demo.
