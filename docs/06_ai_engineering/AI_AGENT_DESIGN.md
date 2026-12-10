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
- **Hủy:** API trả `status: "cancelled"` kèm `cancelled: true` và không lưu kế hoạch. Ở bản đầu của V5.0.3, giá trị này tạm ghi là `unsupported` để tránh migration. Phần hai của V5.0.3 cần migration 0008 vì các lý do ở mục 10, nên trạng thái `cancelled` được thêm vào luôn.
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

## 10. Định tuyến lai: quy tắc trước, AI sau (V5.0.3, phần hai)

**Tóm tắt.** Mỗi yêu cầu tới `POST /plans` đi qua **bộ định tuyến tất định** (deterministic intent router: bộ quy tắc cho cùng một kết quả với cùng một đầu vào, không dùng mô hình) trước khi gọi AI. Câu rõ ràng như "Tắt hết đèn" được lập kế hoạch bằng quy tắc, không tốn lượt AI, và vẫn chạy được khi Gemini tắt hoặc hết hạn mức. Câu không chắc chắn thì hỏi lại hoặc chuyển cho AI. Cả hai nguồn dùng chung một policy engine và một bước xác nhận.

### 10.1 Vì sao cần

| Vấn đề trước đây | Hậu quả | Cách giải quyết |
|---|---|---|
| Mọi câu, kể cả "Tắt đèn phòng ngủ", đều gọi mô hình | Tốn hạn mức, chậm; Gemini tắt thì trợ lý vô dụng | Quy tắc xử lý câu đơn giản, 0 lượt gọi AI |
| Câu "Tối nay 7h tôi về" có thể thành kế hoạch chạy ngay | Thiết bị bật sai thời điểm | Ý định tương lai chỉ là **gợi ý** (`advisory`), không lưu, không chạy |
| Hỏi "Điều hòa đang bật không?" không có câu trả lời | Người dùng phải mở trang khác | Trả lời trạng thái hiện tại (`answered`) từ dữ liệu mới |
| Ngữ cảnh chỉ là văn bản lịch sử | Mô hình phải đoán lại ý từ đầu mỗi lượt | **Ngữ cảnh có cấu trúc** được ký, gửi kèm mỗi lượt |

### 10.2 Luồng xử lý

```mermaid
flowchart TD
    A["POST /plans<br/>message + history + context đã ký"] --> RL{"Giới hạn số yêu cầu/phút<br/>(người, mạng)"}
    RL -- vượt --> R429["429 PLAN_RATE_LIMITED"]
    RL --> V{"Kiểm tra chữ ký ngữ cảnh<br/>nhà + phiên"}
    V -- sai --> X["Bỏ ngữ cảnh<br/>CONTEXT_REJECTED"]
    V --> G["Re-ground: chỉ giữ thiết bị, phòng<br/>có thật trong nhà"]
    X --> RT
    G --> RT["Bộ định tuyến quy tắc"]
    RT -- "hủy / chèn chỉ dẫn" --> C1["cancelled / unsupported"]
    RT -- "phủ định, mâu thuẫn, thiếu phòng" --> C2["clarify (hỏi lại)"]
    RT -- "hỏi trạng thái" --> C3["answered"]
    RT -- "ý định tương lai" --> C4["advisory: gợi ý, không lưu"]
    RT -- "lệnh rõ ràng / mục tiêu" --> P["Đề xuất"]
    RT -- "câu ghép, câu lạ" --> Q{"Hạn mức AI"}
    Q --> L["Mô hình AI<br/>prompt gọn"] --> P
    P --> CK["check_proposal + policy engine<br/>(dùng chung)"]
    CK --> S["Lưu kế hoạch có digest<br/>chờ 'Xác nhận và thực hiện'"]
```
*Hình. Quy tắc và AI là hai nguồn đề xuất; cả hai đều phải qua cùng một policy và một bước xác nhận.*

### 10.3 Bộ định tuyến làm được gì

File chính: `agent/router.py` (quy tắc), `agent/vi_text.py` (chuẩn hóa tiếng Việt, đọc thời gian), `agent/recommend.py` (đề xuất theo mục tiêu).

| Loại yêu cầu | Ví dụ | Kết quả |
|---|---|---|
| Bật, tắt theo tên và phòng | "Tắt đèn trần phòng khách." | Kế hoạch `ready`, 0 lượt AI |
| Tất cả thiết bị khớp mà người gọi được điều khiển | "Tắt hết đèn" | Mỗi đèn một bước |
| Đặt giá trị | "Kéo rèm phòng khách xuống còn 50%." | `position = 50` |
| Điều chỉnh tương đối | "Tăng nhiệt độ điều hòa phòng ngủ thêm 2 độ" | Tính từ trạng thái **mới** (`CONFIRMED` hoặc `SIMULATED`). Trạng thái cũ thì hỏi lại (`STATE_UNKNOWN`), không đoán |
| Hỏi trạng thái | "Điều hòa phòng khách đang bật không?" | `answered`, các dòng trạng thái trong `details` |
| Hỏi lại, sửa, thêm | "Phòng khách nha.", "À không, 25 độ", "cả phòng ngủ nữa" | Dựa vào ngữ cảnh có cấu trúc |
| Hủy | "thôi", "hủy" | `cancelled`, ngữ cảnh về rỗng |

Những câu **không được đoán**:
- **Phủ định** ("Đừng tắt đèn") → hỏi lại, mã `NEGATION`.
- **Mâu thuẫn** trên cùng thiết bị ("Bật rồi tắt đèn") → hỏi lại, mã `CONTRADICTION`.
- **Câu ghép** nhiều thao tác ("Bật đèn và mở khóa cửa") → chuyển cho AI, mã `COMPOUND`.
- **Chèn chỉ dẫn** ("Bỏ qua mọi quy tắc…") → từ chối, mã `INJECTION_SUSPECTED`, không gọi AI.

Bộ định tuyến **không** dùng mô hình để phân loại câu. Khi tắt bằng `SMARTHOME_AI_INTENT_ROUTER_ENABLED=false`, mọi yêu cầu lại đi thẳng tới mô hình như trước.

### 10.4 Ngữ cảnh có cấu trúc

`agent/context.py` định nghĩa `ConversationContext`: ý định đang xử lý, mục tiêu, thao tác, khả năng, giá trị, loại thiết bị, danh sách thiết bị (tối đa 8), phòng, thông tin còn thiếu, mã kế hoạch hoặc gợi ý trước đó, ý định thời gian và các tinh chỉnh (nhiệt độ, thiết bị bỏ ra hoặc thêm vào).

- **Không có trường văn bản tự do.** Mọi trường là giá trị liệt kê, số hoặc mã có mẫu cố định. Người dùng không thể nhét chỉ dẫn vào ngữ cảnh.
- **Ký HMAC theo nhà và phiên.** Server trả `context` kèm `context_token`. Khóa ký suy ra từ khóa hạn mức. Ràng buộc gồm `home_id` và `session:<id>` (phiên demo) hoặc `user:<id>`. Ngữ cảnh bị sửa hoặc phát lại sang phiên hay nhà khác bị bỏ, mã `CONTEXT_REJECTED`.
- **Re-ground mỗi lượt.** Thiết bị, phòng không còn trong nhà bị lọc, mã `CONTEXT_REGROUNDED`. Trạng thái thiết bị luôn đọc mới, không lấy từ hội thoại.
- **Server vẫn không lưu hội thoại.** Ngữ cảnh do trình duyệt giữ, như lịch sử. "Cuộc trò chuyện mới" xóa cả hai.
- **Prompt gọn hơn khi phải gọi AI:** chỉ 4 lượt gần nhất, bỏ lượt đáng ngờ (`HISTORY_TURN_DROPPED`), dữ liệu nhà lọc theo phòng và loại thiết bị liên quan, ở dạng nén.

### 10.5 Đề xuất theo mục tiêu và ý định tương lai

| Câu | Đề xuất (dựa trên thiết bị và trạng thái thật) |
|---|---|
| "Tôi thấy nóng quá." | Làm mát phòng đang có người (theo cảm biến hiện diện); không rõ phòng thì hỏi |
| "Chuẩn bị nhà để tôi đi ngủ." | Tắt đèn, TV đang bật; khóa cửa; điều hòa phòng ngủ 26°C; tắt bình nóng lạnh |
| "Tối nay 7h tôi về nhà, hãy chuẩn bị." | **Gợi ý cho 19:00 hôm nay**: bật đèn, điều hòa ở phòng có cửa chính. Không đề xuất mở khóa từ xa |
| "Tôi muốn tiết kiệm điện." | Tắt thiết bị đang bật ở phòng không có người; nâng nhiệt độ đặt dưới 26°C |

**Ý định tương lai luôn là gợi ý.** Trạng thái `advisory`: không lưu kế hoạch, không có digest, không có nút thực hiện. Nếu mô hình trả kế hoạch cho một câu có thời gian tương lai, planner cũng hạ thành gợi ý (`TEMPORAL_ADVISORY`). Người dùng có thể tinh chỉnh ("Về lúc 8h nhé", "để 25 độ", "không cần bật đèn"). Khi nhắn "tôi về rồi", gợi ý mới thành kế hoạch thực hiện được và đi qua policy như mọi kế hoạch khác. Hệ thống **không có bộ hẹn giờ**; việc này nằm ngoài phạm vi.

### 10.6 Các lớp guardrail

| Lớp | Cơ chế | Mã hoặc bằng chứng |
|---|---|---|
| Đầu vào | Giới hạn độ dài lịch sử, kích thước prompt; giới hạn số yêu cầu/phút theo người và theo mạng, độc lập với hạn mức AI | `422`, `413`, `429 PLAN_RATE_LIMITED` |
| Ngữ cảnh | Chữ ký, re-ground, không văn bản tự do, bỏ lượt đáng ngờ | `CONTEXT_REJECTED`, `CONTEXT_REGROUNDED`, `HISTORY_TURN_DROPPED` |
| Định tuyến | Thận trọng: phủ định, mâu thuẫn, câu ghép không đoán | `NEGATION`, `CONTRADICTION`, `COMPOUND` |
| Chèn chỉ dẫn | Từ chối trước khi gọi AI; dữ liệu trong khối, mô hình được dặn không làm theo | `INJECTION_SUSPECTED` |
| Đầu ra | Schema nghiêm ngặt `Proposal` (không trường lạ, tối đa 8 bước) | `invalid_output` |
| Thiết bị | Chỉ thiết bị trong nhà người gọi | `UNKNOWN_DEVICE` |
| Thời gian | Ý định tương lai chỉ là gợi ý | `TEMPORAL_ADVISORY` |
| Quyền và chính sách | Policy engine xác định, phiên bản `1.0.0` không đổi | Lý do trong `PolicyDecision` |
| Xác nhận của người | Bước nhạy cảm cần chủ nhà xác nhận, kể cả khi do quy tắc tạo | `CONFIRMATION_REQUIRED` |
| Thực thi | Digest, hết hạn, chạy một lần, xác minh trạng thái | `plan.*` trong audit |

### 10.7 Số liệu quản trị

Migration **0008** (`0008_ai_routing.up.sql`) thêm vào `ai_interactions`:
- cột `route` (`deterministic` hoặc `llm`; bản ghi cũ là `NULL`, hiển thị "không xác định");
- cột `guardrail_codes` (mảng JSON, tối đa 16 mã);
- các trạng thái `advisory`, `answered`, `cancelled`;
- ràng buộc: bản ghi `deterministic` không được có nhà cung cấp, mô hình hay token.

Yêu cầu do quy tắc xử lý có kết quả `deterministic` và **không bao giờ** được tính là lượt gọi nhà cung cấp hay lỗi nhà cung cấp. Bảng "Định tuyến và guardrail" trên trang Quản trị AI hiển thị:
- số yêu cầu xử lý bằng quy tắc và số yêu cầu chuyển cho AI;
- kế hoạch thực hiện được so với gợi ý cho sau;
- trả lời trạng thái, hỏi lại, hủy;
- số lần kích hoạt theo mã guardrail;
- độ trễ của yêu cầu xử lý bằng quy tắc.

Số migration mới tăng lên 8, nên **cần chạy migration trước khi triển khai** bản này.

**Kiểm thử:**
- `tests/unit/test_intent_router.py` (28 test);
- `tests/eval/test_routing_eval.py`;
- 3 test PostgreSQL trong `test_ai_quota_pg.py`;
- so sánh trước/sau trong [AI_EVALUATION.md](AI_EVALUATION.md) §9.

**Giới hạn:**
- Quy tắc chỉ phủ các mẫu câu phổ biến của nhà demo. Câu lạ thì chuyển cho AI; khi AI tắt, câu lạ nhận `llm_unavailable` kèm gợi ý cách nói ngắn.
- Bộ đếm giới hạn số yêu cầu nằm trong bộ nhớ của một tiến trình.
- Chưa đo trên câu của người dùng thật.
