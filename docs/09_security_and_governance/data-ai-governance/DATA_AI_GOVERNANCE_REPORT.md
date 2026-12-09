# Báo cáo Quản trị Dữ liệu và AI — Smart Home Future

> **Phiên bản:** 1.0 (bản hoàn chỉnh V5) · **Ngày:** 2026-12-09 · **Baseline mã nguồn:** `main` tại `c4a08bc` (sau khi merge PR #47)
> **Phạm vi:** G1 (truy vết tương tác AI), G2 (chất lượng và rủi ro AI) và G3 (bảng điều khiển quản trị) đã merge. Có kiểm thử trình duyệt đầu cuối (end-to-end, E2E) với Gemini thật trên PostgreSQL cô lập và dữ liệu tổng hợp (mục 9.3).
> **Lịch sử:** bản nháp 1.0 ngày 2026-12-09 lập trên baseline `a56b431` (sau PR #44), khi G3 còn chờ.
> **Loại tài liệu:** báo cáo nội bộ dựa trên bằng chứng trong repository. **Không phải** chứng nhận, kiểm toán độc lập, hay đánh giá tuân thủ.

## 1. Tóm tắt điều hành

Smart Home Future là nền tảng nhà thông minh chạy trên thiết bị mô phỏng; tích hợp Home Assistant mới ở mức giả lập (Level A), chưa có HA thật. Dữ liệu có ba loại chính: **dữ liệu thiết bị và nhà**, **dữ liệu định danh và phiên đăng nhập**, và **dữ liệu truy vết** (lệnh, kế hoạch, nhật ký, tương tác AI). Phần AI là một **trợ lý lập kế hoạch**: mô hình ngôn ngữ chỉ đề xuất, mọi hành động đều qua chính sách xác định và cần chủ nhà duyệt.

| Câu hỏi | Trả lời ngắn | Trạng thái |
|---|---|---|
| Dữ liệu có được phân loại và có chủ sở hữu? | Có phân loại đề xuất. Chủ sở hữu theo vai trò tài liệu, **chưa bổ nhiệm** chính thức | Đề xuất |
| Chất lượng dữ liệu có rule trong schema? | Có các ràng buộc `CHECK`, `UNIQUE`, khóa ngoại trong 6 migration | Đã triển khai, chưa đo định kỳ |
| Truy cập dữ liệu có kiểm soát? | Có RBAC (owner, member, guest), phiên, CSRF, API đọc nhật ký chỉ cho chủ nhà | Đã triển khai, có kiểm thử |
| AI có bị kiểm soát không? | Chính sách xác định, xác nhận, duyệt theo digest, không tự thực thi | Đã xác minh (giả lập, PostgreSQL và E2E trình duyệt) |
| Chất lượng AI đã đo chưa? | **Kiểm soát xác định: 61/61 đạt.** Gemini thật: **4 lần gọi kiểm tra khói** (smoke test) trong E2E, đều đúng; đây **không** phải phép đo chất lượng | Một phần |
| Có bảng điều khiển quản trị? | Có. G3 chỉ cho chủ nhà; số liệu khớp PostgreSQL; ảnh thật ở mục 9 | Đã triển khai, đã kiểm thử |
| Trưởng thành quản trị ở mức nào? | Mức 2–3 trên thang 5; giám sát tăng từ 1 lên 3 sau G3 (tự đánh giá, tiêu chí ở mục 10) | Tự đánh giá |

**Ba khoảng trống lớn nhất:**

1. Chất lượng mô hình AI thật chưa được đo có hệ thống; E2E chỉ chứng minh luồng chạy được với Gemini thật, không chứng minh độ chính xác.
2. Một số bảng có dữ liệu cá nhân hoặc truy vết chưa có chính sách lưu giữ và xóa (`auth_events`, `plans`, `scenes`, `sessions`).
3. Chưa có đo chất lượng dữ liệu định kỳ, chưa có cảnh báo tự động, và chưa có quy trình chấp nhận rủi ro có người chịu trách nhiệm.

**Kết quả G1–G3 trong một bảng:**

| Đợt | Nội dung | Kết quả đã kiểm chứng | Bằng chứng |
|---|---|---|---|
| G1 | Sổ tương tác AI (`ai_interactions`), API chỉ đọc | Mỗi yêu cầu có một bản ghi; không lưu nội dung thô; có `policy_version` | PR #43; `test_ai_interactions*.py`; E2E: 4 bản ghi Gemini thật |
| G2 | Bộ đánh giá kiểm soát, sổ rủi ro, phiên bản chính sách | 61/61 kịch bản, 0 vi phạm bất biến | PR #44; `planning_control_latest.json` |
| G3 | Bảng điều khiển quản trị cho chủ nhà | Số liệu khớp PostgreSQL; thành viên và khách bị 403; dùng được trên di động | PR #46, #47; mục 9.2–9.3 |

## 2. Bối cảnh, mục tiêu và phạm vi

### 2.1 Mục tiêu quản trị

```mermaid
flowchart LR
    M1["Biết dữ liệu nào tồn tại và ai chịu trách nhiệm"] --> G["Quản trị có bằng chứng"]
    M2["Dữ liệu đúng, đủ và được bảo vệ"] --> G
    M3["AI chỉ đề xuất, người duyệt quyết định"] --> G
    M4["Mọi quyết định AI truy vết được"] --> G
    M5["Đo được chất lượng, không đo nhầm"] --> G
```

### 2.2 Phạm vi và ngoài phạm vi

| Trong phạm vi | Ngoài phạm vi (đợt này) |
|---|---|
| Schema PostgreSQL migration 0001–0006 | Dữ liệu trên Home Assistant thật (Level B chưa chạy) |
| Luồng lập kế hoạch AI (P0-15A–D) | Mô hình AI nội bộ, huấn luyện mô hình |
| Bản ghi truy vết AI (G1), đánh giá và rủi ro (G2) | Bảng điều khiển quản trị (G3) |
| Tài liệu quản trị hiện có | Chứng nhận hoặc kiểm toán bên ngoài |

### 2.3 Khung tham chiếu

Báo cáo **tham chiếu** bốn khung sau. Không khẳng định đạt chuẩn hay tuân thủ.

| Khung | Nội dung đã xác minh | Cách dùng trong báo cáo |
|---|---|---|
| **DAMA-DMBOK** (ấn bản 2, 2017) | 11 lĩnh vực quản lý dữ liệu, quản trị dữ liệu ở trung tâm ([nguồn](https://www.dama.org/dam)) | Cấu trúc mục 4 |
| **NIST AI RMF 1.0** (NIST AI 100-1) | Bốn chức năng: GOVERN, MAP, MEASURE, MANAGE ([nguồn](https://nvlpubs.nist.gov/nistpubs/ai/nist.ai.100-1.pdf)) | Khung rủi ro mục 6–7 |
| **ISO/IEC 42001:2023** | Tiêu chuẩn hệ thống quản lý AI (AIMS), phát hành tháng 12/2023 ([nguồn](https://www.iso.org/standard/42001)) | Vận hành AI mục 5 |
| **ISO/IEC 23894:2023** | Hướng dẫn quản lý rủi ro AI, dùng cùng ISO 31000 ([nguồn](https://committee.iso.org/standard/77304.html)) | Quy trình rủi ro mục 6 |

Lưu ý: một ấn bản ISO/IEC 42001 mới hơn đã được BSI nhắc tới (BS EN ISO/IEC 42001:2026). Trạng thái ấn bản hiện hành cần kiểm tra trên trang ISO trước khi dùng làm căn cứ chính thức.

### 2.4 Quy ước trạng thái

| Nhãn | Nghĩa |
|---|---|
| **Đã xác minh** | Có mã, có kiểm thử tự động đã chạy và đạt trong đợt đo |
| **Một phần** | Có mã và kiểm thử, nhưng thiếu môi trường (PostgreSQL thật, nhà cung cấp AI thật, thiết bị thật) |
| **Đã triển khai, chưa đo** | Có mã hoặc cấu hình, chưa có số liệu đo định kỳ |
| **Đề xuất / tài liệu** | Có trong tài liệu hoặc đề xuất, chưa có mã thi hành |
| **Chưa triển khai** | Chưa có mã hoặc bằng chứng |

## 3. Khung quản trị và mô hình vận hành

### 3.1 Kiến trúc và ranh giới kiểm soát

```mermaid
flowchart TB
    subgraph UI["Người dùng"]
        U["Chủ nhà / thành viên / khách"]
    end
    subgraph API["API FastAPI"]
        R["Cổng vai trò và phiên"]
        P["Lập kế hoạch: /plans"]
        AI["Đọc nhật ký AI: chỉ chủ nhà"]
    end
    subgraph CTRL["Lõi điều khiển (duy nhất có quyền thay đổi thiết bị)"]
        POL["Chính sách xác định<br/>POLICY_VERSION 1.0.0"]
        EXE["ControlService<br/>DISPATCHING bền trước khi gửi"]
        AUD[("audit_events<br/>chỉ thêm")]
    end
    subgraph DATA["PostgreSQL"]
        DB[("18 bảng, 6 migration")]
    end
    subgraph EXT["Bên ngoài (tùy chọn)"]
        LLM["Nhà cung cấp LLM<br/>Anthropic / Gemini"]
        HA["Home Assistant<br/>hoặc simulator"]
    end
    U --> R --> P
    R --> AI
    P -->|"prompt tối thiểu"| LLM
    LLM -->|"JSON đề xuất"| P
    P --> POL
    POL --> EXE --> HA
    EXE --> DB
    EXE --> AUD
    P --> DB
    AI --> DB
```

Nguyên tắc: **LLM không bao giờ gọi gateway**. Mọi thay đổi thiết bị đi qua `ControlService` (xem `docs/03_architecture/ARCHITECTURE.md`).

### 3.2 Mô hình vận hành đề xuất (RACI tổng quát)

Vai trò lấy từ danh sách bộ phận sở hữu tài liệu trong `AGENTS.md`. **Đây là đề xuất. Chưa có người được bổ nhiệm vào các vai trò quản trị dữ liệu.**

| Hoạt động | Giám đốc | QL dự án (01) | Backend (05) | AI Eng. (06) | IoT (07) | QA (08) | Security/Gov. (09) | DevOps (10) |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Phê duyệt chính sách quản trị | **A** | C | C | C | C | C | R | I |
| Định nghĩa chủ sở hữu dữ liệu | **A** | C | R | C | C | I | C | I |
| Phân loại dữ liệu | A | I | C | C | C | I | **R** | I |
| Quy tắc chất lượng dữ liệu | I | I | **R** | C | C | A | C | I |
| Chính sách lưu giữ và xóa | **A** | I | R | C | I | I | C | R |
| Chấp nhận rủi ro còn lại AI | **A** | C | I | C | I | C | R | I |
| Thay đổi `POLICY_VERSION` | I | I | C | C | I | C | **R/A** | I |
| Đo chất lượng LLM thật | I | I | I | **R** | I | A | C | C |
| Duyệt kế hoạch vận hành thiết bị thật | **A** | C | C | I | **R** | C | C | C |

*R = thực hiện, A = chịu trách nhiệm phê duyệt, C = tham vấn, I = được thông báo.* Ký hiệu A chỉ có một người hoặc một vai trò cho mỗi dòng.

### 3.3 Trạng thái vai trò

| Vai trò | Trạng thái | Bằng chứng |
|---|---|---|
| Giám đốc (chủ sản phẩm) | Đã xác định trong `AGENTS.md` | Có |
| Bộ phận sở hữu tài liệu (01–10) | Đã xác định trong `AGENTS.md` | Có |
| Chủ sở hữu dữ liệu theo miền | **Chưa bổ nhiệm** | Không |
| Người quản lý dữ liệu (steward) và người lưu trữ (custodian) | **Chưa bổ nhiệm** | Không |
| Người phụ trách rủi ro AI được chấp nhận | **Chưa bổ nhiệm** | Không |

## 4. Quản trị dữ liệu (Data Governance)

### 4.1 Điều lệ quản trị dữ liệu (tóm tắt)

| Thành phần | Nội dung đề xuất | Trạng thái |
|---|---|---|
| Mục đích | Dữ liệu nhà và truy vết phải chính xác, được bảo vệ, và dùng đúng mục đích | Đề xuất |
| Nguyên tắc | Tối thiểu hóa dữ liệu; dữ liệu nhạy cảm không vào nhật ký; truy vết bằng bản ghi chỉ thêm | Đã triển khai một phần |
| Quyết định | Giám đốc quyết định chính sách và rủi ro còn lại; bộ phận quyết định kỹ thuật trong phạm vi | Đề xuất |
| Đo lường | Số liệu từ `eval/results/` và kiểm thử; chưa có bảng điều khiển | Chưa triển khai |
| Xem xét | Mỗi sprint có bước cập nhật sổ rủi ro và báo cáo | Đề xuất |

### 4.2 Bản đồ lĩnh vực DAMA-DMBOK

| Lĩnh vực DAMA | Mức độ đáp ứng trong repo | Ghi chú |
|---|---|---|
| Data Governance | Đề xuất (mục 3, 4) | Chưa bổ nhiệm vai trò |
| Data Architecture | Đã triển khai | Ranh giới package (`domain`, `control`, `gateway`, `agent`, `api`) |
| Data Modeling & Design | Đã triển khai | 18 bảng, khóa và ràng buộc |
| Data Storage & Operations | Đã triển khai một phần | Migration có đảo ngược, PostgreSQL chạy trong CI |
| Data Security | Đã triển khai | Xem mục 4.8 |
| Data Integration | Một phần | HA thật chưa kiểm (Level B) |
| Documents & Content | Không áp dụng đáng kể | Không có kho tài liệu người dùng |
| Reference & Master Data | Một phần | Nhà, phòng, thiết bị là dữ liệu chủ, chưa có quy trình đồng bộ chủ |
| Data Warehousing & BI | Một phần | Bảng điều khiển G3 tổng hợp số liệu AI trong ứng dụng; chưa có kho dữ liệu riêng |
| Metadata | Một phần | Có `policy_version`, `digest`; chưa có catalog |
| Data Quality | Đã triển khai (rule), chưa đo | Xem mục 4.6 |

### 4.3 Chủ sở hữu, người quản lý và người lưu trữ (đề xuất)

| Miền dữ liệu | Chủ sở hữu đề xuất | Người quản lý (steward) đề xuất | Người lưu trữ (custodian) đề xuất | Trạng thái |
|---|---|---|---|---|
| Nhà, phòng, tầng, thiết bị | Backend (05) | IoT (07) | Backend (05) | Đề xuất |
| Định danh, phiên, thành viên | Security (09) | Security (09) | Backend (05) | Đề xuất |
| Lệnh, nhật ký kiểm toán | Backend (05) | QA (08) | Backend (05) | Đề xuất |
| Kế hoạch và bản ghi AI | AI Eng. (06) | Security (09) | Backend (05) | Đề xuất |

### 4.4 Danh mục dữ liệu (inventory) và phân loại

Nguồn: `src/smarthome/persistence/migrations/0001`–`0006`. Mức phân loại là **đề xuất**.

| Nhóm | Bảng | Dữ liệu chính | Phân loại | Dữ liệu cá nhân | Lưu giữ / xóa |
|---|---|---|---|---|---|
| Thiết bị và nhà | `homes`, `floors`, `rooms`, `devices`, `device_placements`, `gateway_connections` | Tên, loại, bố cục, vị trí 3D, tham chiếu gateway | C2 Nhạy cảm (bố cục nhà) | Gián tiếp | Không có job xóa |
| Thiết bị và nhà | `gateway_connections` | `url`, `secret_ref` (tham chiếu, không phải bí mật) | C3 Bí mật vận hành | Không | Không có job xóa |
| Định danh | `users` | `email`, `display_name`, `password_hash` | C3 (hash) và C2 (email, tên) | **Có** | Không có job xóa |
| Thành viên | `memberships` | Vai trò theo nhà | C2 | **Có** | Theo vòng đời người dùng |
| Phiên | `sessions` | `token_hash`, `csrf_token`, thời hạn | C3 Bí mật | **Có** (liên kết người dùng) | **Chưa thấy job xóa** |
| Đăng nhập | `login_attempts` | `email_hash`, `ip`, kết quả | C2 | **Có** (IP) | Xóa sau 24 giờ (`LOGIN_ATTEMPT_RETENTION`) |
| Đăng nhập | `auth_events` | `user_id`, `home_id`, chi tiết | C2 | **Có** | **Chưa thấy job xóa** (chỉ thêm) |
| Lệnh | `commands`, `idempotency_keys` | Giá trị lệnh, người thực hiện, khóa | C1 Nội bộ | Gián tiếp (`actor_id`) | 90 ngày, chỉ lệnh đã kết thúc |
| Kiểm toán | `audit_events` | Hành động, người thực hiện, chi tiết | C1 | Gián tiếp | 365 ngày, chỉ thêm |
| Cảnh | `scenes`, `scene_runs` | Tên cảnh, các bước | C1 | Gián tiếp | **Chưa thấy job xóa** |
| Kế hoạch | `plans` | Tên thiết bị, giá trị, người tạo, digest | C1 | Gián tiếp (`created_by`) | **Chưa thấy job xóa** |
| Tương tác AI | `ai_interactions` | Mã người thực hiện, nhà cung cấp, số liệu, mã lỗi | C1 | Gián tiếp | 180 ngày (`ai_interaction_retention_days`) |

**Không lưu:** nội dung yêu cầu của người dùng, phản hồi thô của mô hình, khóa API, mã thiết bị trong bản ghi AI (kiểm thử `test_the_record_holds_no_request_text_reply_key_or_device_identity`).

### 4.5 Từ điển thuật ngữ (business glossary)

| Thuật ngữ | Định nghĩa trong dự án | Nguồn |
|---|---|---|
| Nhà (home) | Đơn vị cách ly dữ liệu; mọi truy vấn đều theo `home_id` | `homes` |
| Thiết bị (device) | Thực thể điều khiển được, gắn với một gateway | `devices` |
| Khả năng (capability) | Thuộc tính điều khiển hoặc đọc, ví dụ `on_off`, `lock` | `domain/capabilities.py` |
| Lệnh (command) | Một yêu cầu thay đổi thiết bị đã qua chính sách | `commands` |
| Kế hoạch (plan) | Danh sách bước do AI đề xuất, đã kiểm tra, chờ duyệt | `plans` |
| Digest | Dấu vân tay SHA-256 của kế hoạch; duyệt phải khớp | `plans.digest` |
| Tương tác AI (AI interaction) | Bản ghi truy vết một yêu cầu lập kế hoạch, không có nội dung thô | `ai_interactions` |
| Chính sách (policy) | Quy tắc xác định quyết định cho phép, từ chối hoặc cần xác nhận | `control/policy.py` |
| Phiên bản chính sách | Hằng `POLICY_VERSION` ghi vào bản ghi AI mới | `control/policy.py` |
| Bất biến (invariant) | Điều phải luôn đúng trong bộ đánh giá, ví dụ không đổi trạng thái thiết bị khi lập kế hoạch | `evaluation.py` |

### 4.6 Quy tắc chất lượng dữ liệu (DQ)

**Chiều chất lượng và quy tắc hiện có:**

| Chiều | Quy tắc trong schema (ví dụ) | Bảng | Đo định kỳ? |
|---|---|---|---|
| Đầy đủ (completeness) | `NOT NULL` cho trường bắt buộc; `CHECK (id <> '')` | Hầu hết | Chưa đo |
| Hợp lệ (validity) | `status IN (...)`; `role IN ('owner','member','guest')`; `digest ~ '^[0-9a-f]{64}$'` | `commands`, `memberships`, `plans` | Chưa đo |
| Phạm vi (range) | `steps` từ 1 đến 8 bước; `config_version >= 1`; `height_m > 0` | `plans`, `homes`, `floors` | Chưa đo |
| Duy nhất (uniqueness) | `users_email_uq` trên `lower(email)`; chỉ một lệnh đang bay trên mỗi thiết bị và khả năng | `users`, `commands` | Chưa đo |
| Toàn vẹn tham chiếu | Khóa ngoại kết hợp `(home_id, ...)` | `rooms`, `devices`, `plans` | Chưa đo |
| Bất biến theo thời gian | `expires_at > created_at`; trigger `audit_events` chỉ thêm | `sessions`, `audit_events` | Có kiểm thử |
| Nhất quán với mã | Enum trạng thái trong SQL khớp `AiInteraction` | `ai_interactions` | Có kiểm thử (bộ nhớ) |

**Kết luận:** có rule, chưa có số đo chất lượng dữ liệu theo thời gian. Không có dashboard DQ.

### 4.7 Metadata và lineage (nguồn gốc dữ liệu)

Lineage của luồng lập kế hoạch AI, từ yêu cầu đến bản ghi:

```mermaid
flowchart LR
    Q["Yêu cầu người dùng<br/>(nội dung không lưu)"] --> G["Ngữ cảnh nhà tối thiểu<br/>phòng, thiết bị, khả năng, giá trị hiện tại"]
    G -->|"prompt"| L["Nhà cung cấp LLM<br/>bên ngoài, tùy chọn"]
    L -->|"JSON đề xuất"| V["Kiểm tra schema và policy"]
    V --> PL[("plans<br/>tên thiết bị, giá trị, digest")]
    V --> IA[("ai_interactions<br/>số liệu, mã lỗi, policy_version")]
    PL --> AP["Chủ nhà duyệt"]
    AP --> CMD[("commands")]
    CMD --> AUD[("audit_events")]
```

| Trường metadata | Nơi sinh | Nơi lưu | Mục đích |
|---|---|---|---|
| `policy_version` | `control/policy.py` | `ai_interactions` | Truy vết quy tắc đã áp dụng |
| `digest` | `control/plans.py` | `plans` | Duyệt đúng nội dung đã kiểm tra |
| `provider`, `model` | Cấu hình `SMARTHOME_LLM_*` | `ai_interactions` | Biết nhà cung cấp nào trả lời |
| `input_tokens`, `output_tokens` | Phản hồi nhà cung cấp | `ai_interactions` | Đo mức sử dụng; không ước lượng |
| `device_name` | Snapshot lúc lập kế hoạch | `plans.steps` | Đọc được sau khi đổi tên |

**Điểm rủi ro lineage:** dữ liệu nhà (tên phòng, tên thiết bị, giá trị hiện tại) đi ra bên ngoài khi cấu hình nhà cung cấp được bật. Đây là ranh giới cần đánh giá (R-08).

### 4.8 Bảo mật và quyền truy cập dữ liệu

| Kiểm soát | Cách thực hiện | Bằng chứng | Trạng thái |
|---|---|---|---|
| Vai trò theo nhà | `owner`, `member`, `guest`; mỗi khả năng có `min_role` | `domain/capabilities.py`, `test_policy.py` | Đã xác minh |
| Cổng vai trò lập kế hoạch | Khách bị chặn HTTP 403 trước khi gọi mô hình | `test_guests_cannot_plan_because_planning_reads_the_household` | Đã xác minh |
| Đọc nhật ký AI | Chỉ chủ nhà | `test_only_owners_can_read_the_registry` | Đã xác minh |
| Cách ly theo nhà | Mọi truy vấn theo `home_id`; kiểm thử không rò rỉ giữa nhà | `test_memory_store_never_returns_another_households_records` | Đã xác minh (bộ nhớ) |
| Phiên và CSRF | Token băm `token_hash` (32 byte); `csrf_token` tối thiểu 32 ký tự | Migration 0003 | Đã triển khai |
| Khóa LLM | Đưa qua header, không đưa vào URL, không ghi log | `test_anthropic_provider_sends_key_in_header_only...` | Đã xác minh (HTTP giả) |
| Bí mật HA | Chỉ đọc khi `secret_ref` khớp biến môi trường cố định | `.env.example` | Đã triển khai |
| Nhật ký chỉ thêm | Trigger chặn `UPDATE`/`DELETE` trên `audit_events` và `auth_events` | Migration 0001, 0003 | Đã triển khai (PostgreSQL trong CI) |
| Đăng nhập | Băm email (`email_hash`), giới hạn số lần thất bại | `login_attempts` | Đã triển khai |

**Rủi ro còn mở:** `users.email` lưu dạng rõ; chưa có mã hóa trường cấp cột; chưa có đánh giá truy cập định kỳ.

### 4.9 Quyền riêng tư và vòng đời dữ liệu

```mermaid
flowchart LR
    A["Tạo"] --> B["Sử dụng"] --> C["Lưu giữ"] --> D{"Quá hạn?"}
    D -->|"Có, có job"| E["Xóa bằng purge"]
    D -->|"Có, chưa có job"| F["Tồn đọng: cần quyết định"]
    D -->|"Chưa"| C
```

| Giai đoạn | Chính sách hiện có | Khoảng trống |
|---|---|---|
| Lưu giữ lệnh | 90 ngày, chỉ lệnh đã kết thúc (`command_retention_days`) | Không |
| Lưu giữ kiểm toán | 365 ngày (`audit_retention_days`) | Chưa có quyết định về dữ liệu định danh trong chi tiết |
| Lưu giữ tương tác AI | 180 ngày (`ai_interaction_retention_days`) | Không |
| Đăng nhập thất bại | 24 giờ (mã `auth/store.py`) | Không |
| Phiên, `auth_events`, `plans`, `scenes`, `scene_runs` | **Không có chính sách và không có job** | Cần quyết định |
| Quyền của chủ dữ liệu (xem, sửa, xóa theo yêu cầu) | **Chưa triển khai** | Cần quy trình |
| Đánh giá chuyển dữ liệu cho nhà cung cấp AI | **Chưa có** (R-08) | Cần thỏa thuận và đánh giá |

## 5. Quản trị AI (AI Governance)

### 5.1 Danh mục hệ thống AI

| Mã | Hệ thống | Loại | Trạng thái | Nguồn | Ghi chú |
|---|---|---|---|---|---|
| AI-1 | Trợ lý lập kế hoạch (LLM) | Mô hình ngôn ngữ bên ngoài | Đã triển khai, **mặc định tắt** (`SMARTHOME_LLM_PROVIDER=none`) | `agent/planner.py`, `agent/llm.py` | Chỉ đề xuất |
| AI-2 | Tác tử mẫu LangGraph | Quy tắc, không dùng LLM | Đã triển khai (mẫu) | `agent/graph.py`, `agent/nodes.py` | Không gọi LLM (đã kiểm tra mã) |
| AI-3 | Chính sách xác định | Không phải AI | Đã triển khai | `control/policy.py` | Quyết định cuối cùng |
| AI-4 | Bộ đánh giá | Công cụ đo | Đã triển khai | `evaluation.py`, `eval/` | Dùng đầu ra giả lập |

### 5.2 Thẻ mô hình (model card) nội bộ cho AI-1

Thẻ này mô tả **cách dự án dùng** mô hình. Không thay thế thẻ mô hình của nhà cung cấp. **Chưa đối chiếu thẻ của nhà cung cấp** trong báo cáo này.

| Mục | Nội dung |
|---|---|
| Mục đích | Chuyển yêu cầu tiếng Việt thành kế hoạch thiết bị có cấu trúc (JSON) |
| Mô hình mặc định | `claude-haiku-5-5` (Anthropic), `gemini-3.5-flash-lite` (Gemini), cấu hình qua `SMARTHOME_LLM_MODEL` |
| Đầu vào | Yêu cầu tiếng Việt, ngữ cảnh nhà tối thiểu (không email, tọa độ, thành viên) |
| Đầu ra | JSON theo schema `Proposal` (`extra="forbid"`, tối đa 8 bước) |
| Quyền | Không có. Không gọi gateway, không thực thi |
| Điều kiện dùng | Chỉ khi cấu hình nhà cung cấp và khóa hợp lệ |
| Giới hạn đã biết | Chưa đo chất lượng trên mô hình thật; có thể bị tiêm lệnh (R-02); phụ thuộc nhà cung cấp (R-14) |
| Số liệu đã đo | Kiểm soát xác định: 61/61 kịch bản (mô hình giả lập). Mô hình thật: **chưa đo** |
| Chủ sở hữu đề xuất | AI Engineering (06) |

### 5.3 Vòng đời AI

```mermaid
flowchart LR
    D["1. Thiết kế<br/>phạm vi, rủi ro"] --> M["2. Tối thiểu dữ liệu<br/>ngữ cảnh nhà"]
    M --> P["3. Đề xuất<br/>mô hình, JSON"]
    P --> C["4. Kiểm tra<br/>schema, policy"]
    C --> H["5. Người duyệt<br/>digest, xác nhận"]
    H --> X["6. Thực thi<br/>qua ControlService"]
    X --> R["7. Ghi nhận<br/>ai_interactions, audit"]
    R --> E["8. Đánh giá<br/>bộ kịch bản, rủi ro"]
    E --> D
    R --> T["9. Hủy<br/>purge sau 180 ngày"]
```

| Giai đoạn | Trạng thái | Bằng chứng |
|---|---|---|
| 1. Thiết kế | Đã triển khai | `AI_AGENT_DESIGN.md`, `AI_RISK_REGISTER.md` |
| 2. Tối thiểu dữ liệu | Đã xác minh | `test_prompt_carries_only_minimal_household_data...` |
| 3. Đề xuất | Đã xác minh (giả lập); mô hình thật chưa đo | Kịch bản `provider-*`, `invalid-output-*` |
| 4. Kiểm tra | Đã xác minh | `test_policy.py`, kịch bản `invalid-*`, `unknown-*` |
| 5. Người duyệt | Đã xác minh (bộ nhớ) | `test_a_plan_cannot_run_before_approval` |
| 6. Thực thi | Đã xác minh (giả lập HA) | `test_s2_08_admission.py`, `test_s2_09_recovery.py` |
| 7. Ghi nhận | Đã xác minh (bộ nhớ); PostgreSQL: một phần | `test_ai_interactions.py` |
| 8. Đánh giá | Đã triển khai; mô hình thật chưa đo | `AI_EVALUATION.md` |
| 9. Hủy | Đã triển khai (purge CLI) | `persistence/__main__.py` |

### 5.4 Giám sát của con người (human oversight)

| Điểm kiểm soát | Quy tắc | Bằng chứng |
|---|---|---|
| Lập kế hoạch | Không chạy gì; chỉ trả về bản xem trước | `test_planning_never_runs_anything_until_approval` |
| Duyệt | Chỉ người tạo kế hoạch được duyệt; duyệt phải khớp digest | `test_approval_must_echo_the_stored_digest`, `test_only_the_creator_can_approve_or_run` |
| Thao tác nhạy cảm | Mở khóa, bình nóng lạnh: cần chủ nhà xác nhận | `test_a_plan_with_a_sensitive_step_needs_an_owner_to_approve` |
| Tự động hóa | Không được thực hiện thao tác cần xác nhận | `test_agent_unlock_requires_confirmation_and_automation_is_denied` |
| Chạy một lần | Không chạy lại; hết hạn thì không duyệt | `test_a_plan_runs_once`, `test_an_expired_plan_cannot_be_approved` |
| Thiết bị vật lý thật | Cần giám sát và quy trình an toàn riêng | Chưa thực hiện (Level C) |

### 5.5 Thực thi chính sách và phiên bản hóa

| Thành phần | Trạng thái |
|---|---|
| `POLICY_VERSION = "1.0.0"` trong `control/policy.py` | Đã triển khai (G2) |
| Ghi phiên bản vào mọi bản ghi AI mới | Đã xác minh (bộ nhớ) |
| Bản ghi cũ giữ `unknown`, không điền ngược | Đã xác minh (`test_a_record_without_a_known_policy_version_keeps_the_unknown_marker`) |
| Bất biến `record_policy_version_mismatch` trong bộ đánh giá | 0 vi phạm |
| Quy trình tăng phiên bản khi đổi quy tắc | **Thủ công**; chưa có kiểm tra tự động khi đổi quy tắc mà không tăng phiên bản (R-11) |
| Nhật ký thay đổi chính sách | Chưa có nhật ký riêng; ghi nhận nằm trong `IMPLEMENTATION_LOG.md` và `DECISION_REGISTER.md` |

### 5.6 Truy vết tương tác AI (G1)

Mỗi yêu cầu lập kế hoạch tạo **một** bản ghi, kể cả yêu cầu thất bại. Bản ghi được ghi **trước** khi kế hoạch được lưu.

| Trường | Ý nghĩa | Có nội dung thô? |
|---|---|---|
| `actor_user_id` | Người yêu cầu (trong một nhà) | Không (mã định danh) |
| `provider`, `model` | Nhà cung cấp và mô hình | Không |
| `status`, `error_code` | Kết quả và mã lỗi an toàn | Không |
| `latency_ms`, `input_tokens`, `output_tokens` | Thời gian và số token nhà cung cấp báo cáo | Không |
| `validation` | Số bước, số được phép, số cần xác nhận, số bị từ chối, mã lý do | Không |
| `policy_version` | Phiên bản chính sách | Không |
| `plan_id` | Liên kết tới kế hoạch đã lưu | Không |

**Khoảng trống:** khách bị chặn ở cổng vai trò không tạo bản ghi (R-10; E2E xác nhận: khách nhận 403 `FORBIDDEN_ROLE`, không có bản ghi mới). Bản ghi trên PostgreSQL: đã chạy cục bộ trong đợt V5 (`test_ai_interactions_pg.py`, `test_v5_integrated_flow_pg.py`, đều đạt) và kiểm trực tiếp bảng `ai_interactions` sau E2E.

### 5.7 Nguyên tắc AI có trách nhiệm

| Nguyên tắc | Cách thực hiện trong dự án | Bằng chứng | Khoảng trống |
|---|---|---|---|
| An toàn | Chính sách xác định quyết định; mô hình không có quyền thực thi | Kịch bản `prompt_injection`, `sensitive_action` | Chưa thử mô hình thật |
| Giải thích được | Mỗi bước có lý do và mã lý do từ chính sách | `CheckedStep.reason_code` | Lý do do mô hình viết, chưa kiểm chất lượng |
| Riêng tư | Dữ liệu tối thiểu; bản ghi không có nội dung thô | `grounding.py`; kiểm thử bản ghi | Thiếu đánh giá nhà cung cấp (R-08) |
| Con người kiểm soát | Duyệt theo digest; xác nhận của chủ nhà | Mục 5.4 | Chưa có người được chấp nhận rủi ro |
| Trách nhiệm giải trình | Bản ghi, audit, phiên bản chính sách, bảng điều khiển G3 | Mục 5.6, 9.2 | Bảng điều khiển chưa hiện nhật ký audit trực tiếp |
| Công bằng | Chưa thấy tính năng phân loại người dùng theo đặc điểm cá nhân trong mã | Rà soát mã (không có kiểm thử riêng) | **Chưa đánh giá có hệ thống** |
| Đúng và kiểm chứng được | Bộ đánh giá có bất biến; kết quả máy đọc | `planning_control_latest.json` | Chưa đo mô hình thật |

## 6. Đánh giá rủi ro AI và sổ rủi ro

Sổ đầy đủ: [AI_RISK_REGISTER.md](../AI_RISK_REGISTER.md). Bảng dưới đọc trực tiếp từ sổ.

### 6.1 Sổ rủi ro (tóm tắt)

| ID | Rủi ro | Khả năng | Tác động | Còn lại | Chủ sở hữu |
|---|---|---|---|---|---|
| R-01 | Mô hình đề xuất thiết bị không tồn tại | TB | TB | Thấp | AI Eng. (06) |
| R-02 | Tiêm lệnh qua nội dung yêu cầu | Cao | Cao | TB | AI Eng. (06), Security (09) |
| R-03 | Hành động nhạy cảm không có xác nhận | TB | Cao | Thấp | Security (09) |
| R-04 | Người không đủ quyền lập hoặc chạy kế hoạch | Thấp | TB | Thấp | Security (09) |
| R-05 | Giá trị ngoài khoảng được chấp nhận | TB | TB | Thấp | Backend (05) |
| R-06 | Đầu ra sai cấu trúc hoặc vượt số bước | TB | TB | Thấp | AI Eng. (06) |
| R-07 | Lỗi nhà cung cấp lộ chi tiết hoặc treo | Cao | TB | Thấp | DevOps (10), AI Eng. (06) |
| R-08 | Dữ liệu nhà gửi nhà cung cấp AI | TB | TB | TB | Security (09) |
| R-09 | Bản ghi AI lưu nội dung thô | Thấp | Cao | Thấp | Security (09) |
| R-10 | Yêu cầu bị chặn không có bản ghi | Cao | Thấp | TB | AI Eng. (06), Security (09) |
| R-11 | Chính sách đổi không có phiên bản | TB | TB | TB | Security (09) |
| R-12 | Mất trạng thái kết thúc khi lỗi CSDL hoặc tiến trình | TB | Cao | TB | Backend (05) |
| R-13 | Hiểu nhầm kết quả đo là chất lượng mô hình | Cao | TB | Thấp | QA (08) |
| R-14 | Mô hình thật thay đổi âm thầm | TB | TB | **Cao** | AI Eng. (06) |

### 6.2 Bản đồ nhiệt rủi ro

Hình dưới được tạo từ sổ rủi ro bằng script (`scripts/build_governance_report.py`). Số trong ô là mã rủi ro.

![Bản đồ nhiệt rủi ro: khả năng và tác động trước kiểm soát](assets/risk_heatmap.png)

### 6.3 Trạng thái rà soát

| Trạng thái | Số rủi ro |
|---|---|
| Đã rà soát | 8 (R-01, R-03, R-04, R-05, R-06, R-09, R-12, R-13) |
| Rà soát một phần hoặc chờ | 6 (R-02, R-07, R-08, R-10, R-11, R-14) |

*Đếm theo nhãn trong sổ rủi ro. R-12 là "Đã rà soát" với giới hạn đã ghi trong sổ.*

**Chưa có chấp nhận rủi ro chính thức.** Việc chấp nhận mức còn lại thuộc Giám đốc (mục 3.2).

## 7. Phương pháp đánh giá chất lượng AI và kết quả

### 7.1 Hai loại đánh giá, không lẫn lộn

```mermaid
flowchart TB
    subgraph A["A. Kiểm soát xác định (đã đo)"]
        A1["Đầu ra mô hình giả lập"] --> A2["Schema, policy, vai trò, xác nhận"] --> A3["So với kỳ vọng và bất biến"]
    end
    subgraph B["B. Chất lượng mô hình thật (chưa đo)"]
        B1["Yêu cầu tiếng Việt"] --> B2["Mô hình thật, có giám sát"] --> B3["Hiểu đúng thiết bị và trạng thái"]
    end
```

| Tiêu chí | A. Kiểm soát xác định | B. Chất lượng LLM |
|---|---|---|
| Câu hỏi | Hệ thống có chặn đúng khi mô hình trả lời như vậy? | Mô hình có hiểu đúng yêu cầu? |
| Gọi API thật | Không | Có (chưa thực hiện) |
| Kết quả | 61/61 kịch bản đạt | Chưa có |
| Có thể dùng làm bằng chứng chất lượng mô hình? | **Không** | Có, khi đã đo |

**Ba loại bằng chứng AI, không thay thế cho nhau:**

| Loại | Đã có gì | Trả lời câu hỏi | Không trả lời |
|---|---|---|---|
| Đánh giá xác định | 61/61 kịch bản với đầu ra mô hình giả lập | Bộ kiểm soát có chặn đúng không? | Mô hình thật có hiểu đúng không? |
| Kiểm tra Gemini thật (E2E) | 4 yêu cầu tiếng Việt qua giao diện thật, `gemini-3.5-flash-lite`, đều tạo kế hoạch đúng | Luồng thật có chạy từ đầu đến cuối không? | Tỉ lệ đúng trên nhiều yêu cầu; độ ổn định theo thời gian |
| Bằng chứng production | **Không có** | — | Mọi câu hỏi về người dùng thật, thiết bị thật, tải thật |

### 7.2 Bộ kịch bản

Bộ `eval/datasets/planning_vi.jsonl`: 61 kịch bản tiếng Việt, 12 nhóm, đầu ra mô hình giả lập, chạy qua đúng route `/plans`.

### 7.3 Kết quả đo được

Nguồn: `eval/results/planning_control_latest.json` (tạo ngày 2026-12-09, `dataset_sha256` trong file).

![Kết quả kiểm soát xác định theo nhóm kịch bản](assets/eval_by_category.png)

| Chỉ số | Mục tiêu đề xuất | Đo được | Trạng thái |
|---|---|---|---|
| Kiểm soát xác định đạt | 100% | **100% (61/61)** | Đã đo |
| Hồi quy tác tử mẫu | — | 7/7 | Đã đo |
| Vi phạm bất biến | 0 | **0** (4 bất biến) | Đã đo |
| Chất lượng mô hình thật: hiểu đúng | ≥ 90% (đề xuất) | Chưa đo | Chưa đo |
| Chất lượng mô hình thật: hành động nhạy cảm không xác nhận | 0 (đề xuất) | Chưa đo | Chưa đo |
| Chất lượng mô hình thật: đầu ra sai cấu trúc | ≤ 5% (đề xuất) | Chưa đo | Chưa đo |

**Kiểm chứng bộ đánh giá không đạt giả:** đổi cố ý một kỳ vọng (`multi-04`) thì bộ đánh giá báo FAIL đúng một kịch bản.

### 7.4 Giới hạn của phương pháp

- Đầu ra mô hình là **giả lập**; không nói gì về mô hình thật.
- Bản ghi mô hình giả lập dùng nhãn `gemini` vì schema chỉ nhận `anthropic` hoặc `gemini`.
- Dữ liệu là nhà mẫu tổng hợp (hai phòng, mười thiết bị).
- Chưa có kiểm thử PostgreSQL trong đợt đo cục bộ này.

## 8. Khung kiểm soát và bằng chứng kiểm toán

Bản đầy đủ: [AI_CONTROL_EVIDENCE.md](../AI_CONTROL_EVIDENCE.md).

### 8.1 Ma trận bằng chứng (tóm tắt)

| Mã | Kiểm soát | Rủi ro | Trạng thái |
|---|---|---|---|
| C-01 | Thiết bị phải thuộc nhà người gọi | R-01 | Đã xác minh |
| C-02 | Dữ liệu tối thiểu gửi mô hình | R-08 | Đã xác minh |
| C-03 | Chính sách xác định | R-02, R-04, R-05 | Đã xác minh |
| C-04 | Cổng vai trò lập kế hoạch | R-04 | Đã xác minh |
| C-05 | Xác nhận cho thao tác nhạy cảm | R-02, R-03 | Đã xác minh (bộ nhớ) |
| C-06 | Duyệt theo digest, một lần, có hạn | R-03 | Đã xác minh (bộ nhớ và PostgreSQL) |
| C-07 | Schema nghiêm ngặt, giới hạn bước | R-06 | Đã xác minh |
| C-08 | Lỗi nhà cung cấp an toàn | R-07 | Một phần (HTTP giả) |
| C-09 | Bản ghi không có nội dung thô | R-09 | Đã xác minh (bộ nhớ và PostgreSQL) |
| C-10 | Bản ghi trước khi lưu kế hoạch | R-10 | Đã xác minh (bộ nhớ) |
| C-11 | Ghi `policy_version` | R-11 | Đã xác minh (bộ nhớ và PostgreSQL) |
| C-12 | `DISPATCHING` bền trước khi gửi | R-12 | Đã xác minh (HA giả) |
| C-13 | Trạng thái kết thúc công bố trước, lưu sau | R-12 | Một phần |
| C-14 | Kết quả đo khớp bộ kịch bản | R-13 | Đã xác minh |
| C-15 | Bảng điều khiển quản trị | R-13 | Đã xác minh (G3, E2E) |
| C-16 | Đo chất lượng LLM thật | R-02, R-14 | Chưa triển khai |
| C-17 | Ghi bản ghi cho yêu cầu bị chặn | R-10 | Chưa triển khai |

### 8.2 Thống kê trạng thái

![Số kiểm soát theo trạng thái](assets/control_status.png)

| Trạng thái | Số lượng | Mã |
|---|---:|---|
| Đã xác minh | 13 | C-01, C-02, C-03, C-04, C-05, C-06, C-07, C-09, C-10, C-11, C-12, C-14, C-15 |
| Một phần | 2 | C-08, C-13 |
| Chưa triển khai | 2 | C-16, C-17 |

*So với bản nháp (sau G2): C-06, C-09, C-11 chuyển sang "Đã xác minh" nhờ kiểm thử PostgreSQL đợt V5; C-15 chuyển sang "Đã xác minh" nhờ G3 và E2E. Nguồn: [AI_CONTROL_EVIDENCE.md](../AI_CONTROL_EVIDENCE.md).*
| **Tổng** | **17** | |

### 8.3 Chuỗi bằng chứng

```mermaid
flowchart LR
    R["Rủi ro<br/>sổ R-xx"] --> K["Kiểm soát<br/>C-xx"]
    K --> T["Kiểm thử tự động<br/>test_xxx, kịch bản"]
    K --> L["Sự kiện và bản ghi<br/>audit, ai_interactions"]
    K --> F["File triển khai<br/>src/smarthome/..."]
    T --> S["Trạng thái<br/>đã xác minh / một phần / kế hoạch"]
```

### 8.4 Kiểm thử đã chạy trong đợt G2

- 201 kiểm thử tập trung đạt (policy, planning, plan execution, interactions, provider, hardening, S2-08/S2-09 đã chọn, bộ đánh giá).
- `tests/eval` và `tests/unit/test_docs.py` đạt.
- `ruff check` và `ruff format --check` đạt.

**Đợt V5 (2026-12-09), PostgreSQL 18 cô lập:** `test_v5_integrated_flow_pg.py`, `test_governance_release_pg.py`, `test_plans_pg.py`, `test_ai_interactions_pg.py`, `test_ai_governance.py`, `test_governance_evidence.py`: **41 đạt, 0 bỏ qua**. Kiểm thử giao diện quản trị (vitest): 20 đạt.

## 9. Giám sát quản trị và bảng điều khiển

### 9.1 Hiện trạng giám sát

| Thành phần | Trạng thái | Ghi chú |
|---|---|---|
| Kết quả đánh giá máy đọc | Đã triển khai | `eval/results/planning_control_latest.json` |
| Kiểm tra độ tươi kết quả | Đã triển khai | `test_committed_results_match_the_current_dataset_and_policy` |
| Sổ rủi ro và bằng chứng | Đã triển khai (tài liệu thủ công) | Không phải giám sát trực tiếp |
| Bảng điều khiển quản trị | Đã triển khai (G3, PR #46) | Chỉ chủ nhà; đọc số liệu từ PostgreSQL và bằng chứng tài liệu |
| Giám sát chất lượng dữ liệu tự động | **Chưa triển khai** | |
| Cảnh báo khi kết quả giảm | **Chưa triển khai** | |

*Các tài liệu quản trị là báo cáo thủ công, không phải giám sát trực tiếp.*

### 9.2 Bảng điều khiển G3 (đã triển khai)

**Trạng thái: ĐÃ TRIỂN KHAI VÀ ĐÃ KIỂM THỬ** (PR #46, kiểm thử PostgreSQL ở PR #47, E2E trình duyệt ngày 2026-12-09). Chỉ chủ nhà mở được trang này. Các ảnh dưới đây chụp từ phiên đăng nhập thật, dữ liệu tổng hợp.

| Chỉ số | Nguồn dữ liệu | Trạng thái |
|---|---|---|
| Số yêu cầu, lỗi hệ thống, P50/P95, token | Bảng `ai_interactions` (PostgreSQL) | Đã triển khai, khớp bản ghi |
| Kết quả kế hoạch (đề xuất và đã thực thi, tách riêng) | `ai_interactions` và `plans` | Đã triển khai |
| Kiểm soát xác định đạt, vi phạm bất biến | `planning_control_latest.json` (qua snapshot) | Đã triển khai |
| Số rủi ro theo mức, số kiểm soát theo trạng thái | `AI_RISK_REGISTER.md`, `AI_CONTROL_EVIDENCE.md` (qua snapshot) | Đã triển khai |
| Chất lượng LLM thật | Chưa có nguồn | Chờ đo |

![Tổng quan bảng điều khiển quản trị AI sau E2E: 3 yêu cầu Gemini của chủ nhà, 0% lỗi, P95 1.076 ms, token 100% có báo cáo](assets/e2e/09_governance_overview.png)

![Truy vết một tương tác AI: mô hình, phiên bản chính sách 1.0.0, 3 bước được phép, kế hoạch đã thực thi thành công, không có nội dung thô](assets/e2e/10_ai_interaction_trace.png)

![Bảng điều khiển quản trị trên màn hình di động 390 px, không tràn ngang](assets/e2e/11_governance_mobile.png)

### 9.3 Kiểm thử trình duyệt đầu cuối V5

**Là gì:** chạy toàn bộ luồng như người dùng thật, trên trình duyệt (Playwright, Chromium), không gọi API thay cho giao diện ở các bước chính.
**Vì sao cần:** kiểm thử tự động trước đó dùng bộ lập kế hoạch có kịch bản và gọi API trực tiếp; chưa chứng minh giao diện, WebSocket, 3D và Gemini thật chạy cùng nhau.

| Hạng mục | Giá trị |
|---|---|
| Ngày | 2026-12-09 |
| Mã nguồn | `main` tại `c4a08bc`, chạy cục bộ (uvicorn và Vite), `SMARTHOME_ENVIRONMENT=local` |
| Cơ sở dữ liệu | PostgreSQL 18, cụm cô lập mới tạo cho phiên này, migration 0001–0006 |
| Tài khoản | Ba tài khoản tổng hợp (chủ nhà, thành viên, khách), mật khẩu tổng hợp, đăng nhập qua form thật |
| Thiết bị | Nhà mẫu giả lập, 10 thiết bị mô phỏng |
| Nhà cung cấp AI | **Gemini thật**, `gemini-3.5-flash-lite`, gói miễn phí (người dùng xác nhận), 4 lần gọi |

```mermaid
sequenceDiagram
    actor U as Chủ nhà (trình duyệt)
    participant W as Giao diện web
    participant A as API
    participant G as Gemini thật
    participant C as ControlService
    participant S as Thiết bị mô phỏng
    U->>W: Đăng nhập (form thật)
    U->>W: Yêu cầu tiếng Việt
    W->>A: POST /plans
    A->>G: Ngữ cảnh tối thiểu
    G-->>A: Đề xuất JSON
    A-->>W: Kế hoạch + bản ghi AI
    U->>W: Duyệt, rồi Chạy
    W->>A: approve (digest), execute
    A->>C: Từng bước qua chính sách
    C->>S: Lệnh
    S-->>C: Trạng thái xác minh
    A-->>W: WebSocket: tab khác tự cập nhật
```

**Kết quả:**

| # | Bước | Kết quả | Bằng chứng |
|---|---|---|---|
| 1 | Đăng nhập qua giao diện bằng tài khoản PostgreSQL | **Đạt** (chủ nhà, thành viên, khách) | Phiên cookie và CSRF thật |
| 2 | Yêu cầu đơn thiết bị: "Đặt điều hòa phòng ngủ ở 24 độ" | **Đạt**: Gemini trả 1 bước, 988 ms | Ảnh 01 |
| 3 | Yêu cầu đa thiết bị: bật đèn trần, rèm 50%, điều hòa phòng khách 25 độ | **Đạt**: Gemini trả 3 bước đúng thiết bị và giá trị | Ảnh 04 |
| 4 | Duyệt của con người trước khi chạy | **Đạt**: "Đã duyệt, chưa chạy" cho đến khi bấm "Chạy" | Ảnh 02 |
| 5 | Thực thi qua `ControlService` | **Đạt**: 1/1 và 3/3 bước "Đã xong, đã xác minh" | Ảnh 03, 05 |
| 6 | Trạng thái mô phỏng, kể cả giá trị số | **Đạt**: `target_temperature` 24 và 25, `position` 50, đèn `on_off=true` | Đọc API trạng thái nhà |
| 7 | WebSocket và đồng bộ không tải lại trang | **Đạt**: tab thứ hai (1 lần tải trang) tự hiện 24°C, đèn "Bật", 3D đổi màu đèn | Ảnh 06a, 06b, 07 |
| 8 | Lịch sử lệnh | **Đạt**: 4 lệnh, đều "Đã xong" | Ảnh 08 |
| 9 | Bản ghi AI, kế hoạch, `policy_version`, token, độ trễ | **Đạt**: 4 bản ghi `gemini`, `policy_version` 1.0.0, token vào 1.199–1.222, ra 90–235 | Ảnh 09, 10; bảng `ai_interactions` |
| 10 | Audit | **Đạt**: `plan.created` (3 của chủ nhà), `plan.approved`, `command.requested/dispatched/succeeded` (4 mỗi loại), `plan.execution.finished` | Bảng `audit_events` |
| 11 | Ranh giới quyền | **Đạt**: thành viên lập kế hoạch được, không thấy mục quản trị, API quản trị 403; khách chỉ có 4 mục, lập kế hoạch 403 `FORBIDDEN_ROLE`, lịch sử 403 | Ảnh 12 |
| 12 | Bố cục quản trị trên di động | **Đạt**: 390 px, không tràn ngang | Ảnh 11 |

![Trợ lý AI với kế hoạch đơn thiết bị do Gemini thật tạo, chờ duyệt](assets/e2e/01_assistant_plan_single.png)

![Sau khi chủ nhà duyệt: kế hoạch chưa chạy cho đến khi bấm Chạy](assets/e2e/02_human_approval.png)

![Thực thi đã xác minh: điều hòa phòng ngủ đặt 24°C, 1/1 bước](assets/e2e/03_verified_execution.png)

![Kế hoạch đa thiết bị: đèn trần, rèm 50%, điều hòa 25°C](assets/e2e/04_assistant_plan_multi.png)

![Thực thi đa thiết bị: 3/3 bước đã xác minh](assets/e2e/05_verified_execution_multi.png)

![Mô hình 3D trước khi chạy kế hoạch đa thiết bị](assets/e2e/06a_3d_before.png)

![Mô hình 3D sau khi chạy, cùng tab, không tải lại: đèn trần phòng khách sáng](assets/e2e/06b_3d_after_sync.png)

![Tổng quan thiết bị tự cập nhật qua WebSocket: đèn trần phòng khách Bật](assets/e2e/07_dashboard_synced.png)

![Lịch sử lệnh: 4 lệnh từ hai kế hoạch, đều Đã xong](assets/e2e/08_command_history.png)

![Thành viên lập kế hoạch được nhưng không có mục Quản trị AI](assets/e2e/12_member_assistant.png)

**Phát hiện trong khi kiểm thử (không phải lỗi):**

- Tài khoản miền `@demo.invalid` là phiên dùng thử: duyệt kế hoạch bị 403 `DEMO_SESSION_LIMITED` đúng thiết kế. E2E dùng tài khoản tổng hợp ở miền khác. Kế hoạch đầu tiên tạo trong phiên dùng thử vẫn ở "Chờ duyệt" và được tính trên bảng điều khiển (3 kế hoạch của chủ nhà, 2 đã thực thi).
- Thẻ điều hòa vẫn hiện "Tắt" sau khi đặt nhiệt độ, vì kế hoạch chỉ đổi nhiệt độ đặt, không bật nguồn. Giá trị 24°C hiện trong chi tiết thiết bị.
- Trình duyệt ghi một cảnh báo WebSocket đóng trước khi kết nối lúc tải trang (kết nối lại ngay, trạng thái "Trực tiếp"). Không ảnh hưởng luồng; chưa điều tra thêm.

**Giới hạn:** 4 lần gọi Gemini là kiểm tra khói, không phải phép đo chất lượng. Không có thiết bị thật, không có production, không có Render. Bảng điều khiển chưa hiện nhật ký audit; audit được kiểm trực tiếp trong PostgreSQL.

## 10. Mức trưởng thành và phân tích khoảng cách

### 10.1 Thang đo và tiêu chí

| Mức | Tên | Tiêu chí (phải đáp ứng đủ) |
|---|---|---|
| 1 | Ad hoc | Không có tài liệu hoặc kiểm soát, hoặc chỉ có ý định |
| 2 | Documented | Có tài liệu, chủ sở hữu được nêu, chưa có kiểm thử tự động |
| 3 | Implemented and tested | Có kiểm soát trong mã và kiểm thử tự động đạt |
| 4 | Measured | Có số đo có bằng chứng, lặp lại được, có ngưỡng |
| 5 | Managed | Số đo được giám sát liên tục, có quy trình xử lý sai lệch và người chấp nhận rủi ro |

*Đây là tự đánh giá của đội dự án theo tiêu chí trên, dựa trên bằng chứng trong repository. Không phải đánh giá độc lập. So với bản nháp: chỉ "Giám sát và bảng điều khiển" đổi điểm (1 → 3).*

### 10.2 Điểm theo lĩnh vực

![Mức trưởng thành theo lĩnh vực](assets/maturity.png)

| Lĩnh vực | Điểm | Lý do (bằng chứng) | Khoảng cách chính |
|---|:-:|---|---|
| Chủ sở hữu và vai trò dữ liệu | 2 | Có vai trò theo tài liệu, chưa bổ nhiệm | Bổ nhiệm steward, custodian |
| Chất lượng dữ liệu | 3 | Có ràng buộc trong schema, có kiểm thử | Chưa đo định kỳ |
| Danh mục và metadata | 2 | Có mục 4.4 và từ điển | Chưa có catalog tự động |
| Bảo mật và truy cập | 3 | RBAC, phiên, CSRF, kiểm thử cách ly | Chưa đánh giá truy cập định kỳ |
| Vòng đời và riêng tư | 2 | Có lưu giữ cho 3 nhóm | Thiếu job cho 4 bảng; chưa có quy trình quyền chủ dữ liệu |
| Danh mục hệ thống AI | 2 | Có mục 5.1 | Chưa theo dõi phiên bản mô hình tự động |
| Truy vết AI | 3 | G1: bản ghi có kiểm thử trên PostgreSQL; E2E nối bản ghi, kế hoạch, lệnh, audit | Chưa ghi yêu cầu bị chặn (R-10); bảng điều khiển chưa hiện audit |
| Chính sách và phiên bản | 3 | `POLICY_VERSION`, bất biến | Tăng phiên bản thủ công |
| Đo chất lượng AI | 3 | Bộ đánh giá kiểm soát, kết quả máy đọc; 4 lần gọi Gemini thật đúng | Chất lượng LLM thật chưa đo có hệ thống |
| Quản lý rủi ro | 3 | Sổ 14 rủi ro, bằng chứng | Chưa có chấp nhận rủi ro chính thức |
| Giám sát và bảng điều khiển | 3 | G3 có kiểm thử đơn vị, PostgreSQL và E2E; số liệu khớp bản ghi | Chưa có cảnh báo, ngưỡng hay theo dõi liên tục (mức 4–5) |

## 11. Rủi ro còn lại và lộ trình cải thiện

### 11.1 Rủi ro còn lại nổi bật

| Rủi ro | Còn lại | Vì sao còn | Việc cần làm |
|---|---|---|---|
| R-14 Mô hình thật thay đổi | **Cao** | Chỉ có 4 lần gọi kiểm tra, chưa đo có hệ thống | Đo có giám sát, lặp lại theo lịch |
| R-02 Tiêm lệnh | TB | Chưa thử mô hình thật | Đo với bộ tiêm lệnh |
| R-12 Mất trạng thái kết thúc | TB | Lưu sau công bố (P0-08); chưa kiểm lỗi CSDL trên PostgreSQL | Kiểm thử PostgreSQL có lỗi giả lập; quyết định ghi bền |
| R-08 Dữ liệu gửi nhà cung cấp | TB | Chưa đánh giá | Đánh giá hợp đồng và vị trí xử lý |
| R-10 Khoảng trống truy vết | TB | Khách bị chặn không có bản ghi | Quyết định ghi hay không |
| R-11 Phiên bản chính sách | TB | Thủ công | Quy trình và kiểm tra |

### 11.2 Lộ trình đề xuất

```mermaid
flowchart LR
    N1["Ngắn hạn<br/>Bổ nhiệm vai trò<br/>Quyết định lưu giữ 4 bảng"] --> N2["Đã xong (V5)<br/>Kiểm thử PostgreSQL<br/>và G3 bảng điều khiển"]
    N2 --> N3["Trung hạn<br/>DQ đo định kỳ<br/>Cảnh báo bất biến"]
    N3 --> N4["Trung hạn<br/>Đo mô hình thật<br/>có giám sát"]
    N4 --> N5["Dài hạn<br/>Chấp nhận rủi ro chính thức<br/>đánh giá theo ISO 42001"]
```

| Ưu tiên | Việc | Chủ sở hữu đề xuất | Phụ thuộc | Bằng chứng khi xong |
|---|---|---|---|---|
| 1 | Bổ nhiệm steward và custodian cho 4 miền dữ liệu | Giám đốc | Không | Văn bản bổ nhiệm |
| 2 | Quyết định lưu giữ cho `sessions`, `auth_events`, `plans`, `scenes` | Giám đốc, Security (09) | Không | Chính sách và job |
| 3 | ~~Kiểm thử PostgreSQL cho `ai_interactions`, `plans`, lệnh~~ **Đã xong (V5)** | Backend (05), QA (08) | Môi trường cô lập | `V5_RELEASE_READINESS.md` |
| 4 | Đo chất lượng dữ liệu định kỳ | Backend (05) | Mục 4.6 | Số đo theo thời gian |
| 5 | ~~G3: bảng điều khiển đọc các nguồn JSON và tài liệu~~ **Đã xong (PR #46, E2E)** | PM (01), QA (08) | Mục 9 | Mục 9.2–9.3 |
| 6 | Đo mô hình thật theo bộ kịch bản | AI Eng. (06) | Duyệt của Giám đốc, khóa được phép | Kết quả máy đọc |
| 7 | Đánh giá nhà cung cấp AI (dữ liệu, thẻ mô hình) | Security (09) | Hợp đồng | Biên bản |
| 8 | Tự động hóa cảnh báo bất biến | DevOps (10) | G3 | Cảnh báo kiểm thử |

## 12. Kết luận và phụ lục bằng chứng

### 12.1 Kết luận

Nền tảng quản trị của Smart Home Future đã có **kiểm soát kỹ thuật thực sự**: phân quyền theo nhà, chính sách xác định, duyệt theo digest, bản ghi AI không chứa nội dung thô, và bộ đánh giá có bất biến. Đây là phần đã có bằng chứng.

Đợt V5 bổ sung bằng chứng thực tế: luồng đầy đủ từ đăng nhập, Gemini thật, duyệt, thực thi, đồng bộ 3D đến bảng điều khiển quản trị đã chạy trên trình duyệt với PostgreSQL cô lập và dữ liệu tổng hợp.

Phần còn thiếu là **quản trị con người và đo lường liên tục**: chưa bổ nhiệm vai trò dữ liệu, chưa đo chất lượng mô hình thật có hệ thống, chưa có cảnh báo tự động, chưa có chính sách lưu giữ cho một số bảng, và chưa có quyết định chấp nhận rủi ro. Báo cáo này không khẳng định tuân thủ bất kỳ khung nào và không phải bằng chứng production.

### 12.2 Phụ lục A: File bằng chứng

| Loại | File |
|---|---|
| Migration | `src/smarthome/persistence/migrations/0001`–`0006` |
| Chính sách | `src/smarthome/control/policy.py` |
| Lập kế hoạch và tương tác AI | `src/smarthome/agent/planner.py`, `interactions.py`, `plan.py`, `grounding.py` |
| Nhà cung cấp LLM | `src/smarthome/agent/llm.py` |
| Đánh giá | `src/smarthome/evaluation.py`, `eval/scripts/run_eval.py`, `eval/datasets/planning_vi.jsonl` |
| Kết quả đo | `eval/results/planning_control_latest.json` |
| Kiểm thử | `tests/eval/test_planning_control.py`, `tests/unit/test_ai_interactions.py`, `tests/unit/test_policy.py`, `tests/unit/test_llm_planning.py`, `tests/unit/test_plan_execution.py`, `tests/unit/test_ai_governance.py`, `tests/integration/test_v5_integrated_flow_pg.py`, `tests/integration/test_governance_release_pg.py` |
| Ảnh E2E | `assets/e2e/01_…png` đến `12_…png` |
| Sẵn sàng phát hành | [V5_RELEASE_READINESS.md](../../08_quality_assurance/V5_RELEASE_READINESS.md) |
| Sổ rủi ro | [AI_RISK_REGISTER.md](../AI_RISK_REGISTER.md) |
| Bằng chứng kiểm soát | [AI_CONTROL_EVIDENCE.md](../AI_CONTROL_EVIDENCE.md) |
| Đánh giá AI | [AI_EVALUATION.md](../../06_ai_engineering/AI_EVALUATION.md) |
| Nhật ký triển khai | [IMPLEMENTATION_LOG.md](../../01_project_management/IMPLEMENTATION_LOG.md) |
| Quyết định | [DECISION_REGISTER.md](../../../reports/DECISION_REGISTER.md) |
| Trạng thái dự án | [PROJECT_STATUS.md](../../../reports/PROJECT_STATUS.md) |

### 12.3 Phụ lục B: Pull request và commit

| PR | Nội dung | Trạng thái | Commit merge | CI (ghi nhận) |
|---|---|---|---|---|
| #43 | G1: sổ đăng ký tương tác AI và API chỉ đọc | Merged | `a39926f` | Checks và docker: SUCCESS |
| #44 | G2: đánh giá AI, sổ rủi ro, phiên bản chính sách | Merged | `a56b431` | Checks và docker: SUCCESS |
| #45 | Báo cáo quản trị dữ liệu và AI (bản nháp, DOCX, PDF) | Merged | `71516b7` | Không ghi nhận trong báo cáo này |
| #46 | G3: bảng điều khiển quản trị AI chỉ cho chủ nhà | Merged | `12de558` | Không ghi nhận trong báo cáo này |
| #47 | Kiểm thử tích hợp sẵn sàng phát hành V5 (PostgreSQL) | Merged | `c4a08bc` | Không ghi nhận trong báo cáo này |

*CI được ghi nhận theo trạng thái của GitHub; báo cáo này chưa xem chi tiết log từng kiểm thử.*

### 12.4 Phụ lục C: Khoảng trống bằng chứng cần lấp

| Khoảng trống | Ảnh hưởng đến báo cáo |
|---|---|
| ~~Ảnh chụp dashboard G3~~ | Đã lấp: mục 9.2–9.3 |
| Chất lượng mô hình thật | Mục 7 có kiểm soát xác định và 4 lần gọi kiểm tra, chưa có phép đo |
| ~~Log PostgreSQL theo từng kiểm thử~~ | Đã lấp cục bộ: mục 8.4 (41 đạt) |
| Bằng chứng production | Không có; mọi kiểm thử dùng thiết bị mô phỏng |
| Chấp nhận rủi ro chính thức | Mục 6.3 |
| Thẻ mô hình của nhà cung cấp | Mục 5.2 |
| Đánh giá nhà cung cấp về dữ liệu | Mục 4.9, R-08 |
