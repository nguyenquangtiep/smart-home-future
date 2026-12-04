# Smart Home Future

## Bắt đầu tại đây

Smart Home Future là dự án cá nhân điều khiển nhà thông minh theo bằng chứng và tài nguyên học kỹ thuật lâu dài. **P0:7/18**; Sprint 2A đã có nền S2-01 về hợp đồng sự kiện và chất lượng bằng chứng, cùng S2-02 về projection theo nhà và Event Hub có giới hạn (trong tiến trình). Chưa có endpoint WebSocket, xác thực WebSocket hoặc kết nối HA thật. Quy trình tự chủ trong phạm vi được giao; không cần ký lại cổng duyệt thường lệ. Xác nhận an toàn runtime và thao tác phần cứng nguy hiểm vẫn được kiểm soát.

- Giám đốc: [trạng thái và bước tiếp](reports/PROJECT_STATUS.md), [tổng quan](reports/PROJECT_SUMMARY.md), [Sprint2](reports/sprint-02/SUMMARY.md), [quyết định/escalation](reports/DECISION_REGISTER.md).
- Học hệ thống: [walkthrough](reports/SYSTEM_WALKTHROUGH.md), [curriculum](reports/LEARNING_GUIDE.md).
- Tài liệu: [mục lục mười bộ phận](docs/README.md), [báo cáo](reports/README.md), [manifest đường dẫn](docs/01_project_management/MIGRATION_MANIFEST.json).

Các đoạn phê duyệt trong hồ sơ lịch sử dưới đây giữ bằng chứng tại thời điểm đó; quy trình hiện hành ở AGENTS.md có hiệu lực ưu tiên. Cài đặt, phát triển và hợp đồng runtime bên dưới được bảo toàn.

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](docs/03_architecture/SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Phê duyệt thiết kế không thay cho nghiệm thu triển khai Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. PR #4 đã tích hợp; công việc hiện hành tuân theo AGENTS.md, không thêm gate duyệt thường lệ.

> **[Tổng quan sản phẩm](docs/02_product_and_ba/project-overview.md)**: vấn đề, người dùng đầu tiên, bốn wireframe web và phạm vi theo mốc.

| Trạng thái 2026-12-04 | |
|---|---|
| ✅ Đã có | Đường điều khiển thiết bị: policy fail-closed, xác minh theo bằng chứng, idempotency, lưu bền Postgres, REST API |
| 🧪 Giả lập | Mọi thiết bị hiện là **simulator**; chưa điều khiển thiết bị thật |
| ✅ Sprint 1 | Đăng nhập thật, phiên cookie, CSRF và RBAC theo nhà; PR #2 đã merge |
| 📐 Sprint 2 | Thiết kế đã duyệt; đã triển khai nền [S2-01](docs/05_backend/S2-01_EVIDENCE_EVENTS.md) và [S2-02](docs/05_backend/S2-02_REALTIME_EVENT_HUB.md), chưa hoàn tất P0-08/09 |
| ⏳ Chưa có | WebSocket, Home Assistant, web UI, Digital Twin 3D, AI Agent thật; M-07-1 còn chờ máy đích |
| 📊 Tiến độ P0 | **7/18 task đạt** (Sprint 1 xong) · [Báo cáo tiến độ](docs/01_project_management/PROGRESS.md) |

```mermaid
flowchart LR
    user["Người dùng<br/>web · Kế hoạch P0-11"] -->|HTTPS| be["Backend Python<br/>· Đã có"]
    be -->|LAN| gw["Gateway<br/>simulator · Đã có<br/>Home Assistant · P0-09"]
    gw --> dev["Thiết bị trong nhà"]
    be --> db[("Postgres<br/>· Đã có")]
    be -.->|tùy chọn| llm["LLM<br/>· Kế hoạch P0-15"]
```
*Hình 1. Tổng quan. Chi tiết: [Kiến trúc](docs/03_architecture/ARCHITECTURE.md).*

**Smart Home Future** là quản gia số cho ngôi nhà: nói hoặc gõ yêu cầu, xem Trợ lý định làm gì với từng thiết bị, lưu sở
thích cho những sinh hoạt lặp lại.

**Repo:** `smart-home-future` (public), tách từ repo gốc với baseline sạch, không mang lịch sử cũ; xem
[Repo và nguồn gốc nội dung](docs/02_product_and_ba/product/repo-migration.md).

**Scaffold kỹ thuật:** **FastAPI** làm HTTP API, **LangGraph** điều phối agent. Tên package `smarthome`, tiền tố `SMARTHOME_` và các
lệnh bên dưới giữ nguyên tới lượt triển khai. Luồng mẫu chạy hoàn toàn bằng dữ liệu cục bộ nên **không cần API key**.

```
HTTP POST /api/v1/agent/invoke ──► FastAPI (validate) ──► LangGraph: classify ──► respond ──► {"reply": ...}
```

## Cấu trúc

| Thư mục | Nội dung |
|---|---|
| `src/smarthome/agent/` | LangGraph: `state.py` (trạng thái), `nodes.py` (các bước), `tools.py` (công cụ nhận diện ý định), `graph.py` (build + compile) |
| `src/smarthome/api/` | FastAPI: `main.py` (app), `routes/` (endpoint), `schemas.py` (Pydantic), `deps.py` (cung cấp graph đã compile) |
| `src/smarthome/domain/` | Mô hình nhà, phòng, thiết bị, capability và trạng thái quan sát (Device Abstraction) |
| `src/smarthome/gateway/` | Hợp đồng gateway và simulator (Home Assistant: kế hoạch) |
| `src/smarthome/control/` | Policy Engine, Execution Engine (`ControlService`), audit log |
| `src/smarthome/demo_home.py` | Nhà mẫu **giả lập**: 2 phòng, 10 thiết bị, 3 người dùng |
| `src/smarthome/core/` | Cấu hình (`pydantic-settings`) và logging |
| `src/smarthome/evaluation.py` | Logic eval dùng chung cho runner và eval test |
| `tests/unit`, `tests/integration`, `tests/eval` | Test node/graph, test endpoint, test hồi quy |
| `eval/datasets/`, `eval/scripts/` | Dataset JSONL mẫu và runner |
| `docs/` | Sản phẩm, kiến trúc, hợp đồng API, roadmap |

## Cài đặt

Yêu cầu: Python 3.12.

**Linux/macOS**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
cp .env.example .env   # tuỳ chọn
```

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env   # tuỳ chọn
```

Biến môi trường dùng tiền tố `SMARTHOME_` (xem `.env.example`): `SMARTHOME_APP_NAME`, `SMARTHOME_ENVIRONMENT`,
`SMARTHOME_LOG_LEVEL`, `SMARTHOME_LLM_API_KEY` (để trống, dành cho node LLM sau này).

## Chạy ứng dụng

```bash
uvicorn smarthome.api.main:app --reload --host 127.0.0.1 --port 8000
```

Tài liệu tương tác: http://127.0.0.1:8000/docs

Chạy agent không qua HTTP:

```bash
python -m smarthome.agent "xin chào"
```

## Gọi API

```bash
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/api/v1/agent/invoke \
  -H "Content-Type: application/json" \
  -d '{"message": "xin chào"}'
# {"reply":"Xin chào! Tôi là trợ lý Smart Home Future. Tôi có thể giúp gì cho bạn?"}
```

> Trên Windows (Git Bash/cmd), curl có thể không gửi tham số `-d` dưới dạng UTF-8, khiến server
> trả `400`. Khi đó hãy lưu body vào file UTF-8 và gửi bằng `--data-binary @body.json`.

PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/agent/invoke `
  -ContentType "application/json; charset=utf-8" `
  -Body ([System.Text.Encoding]::UTF8.GetBytes('{"message": "xin chào"}'))
```

Chuỗi rỗng hoặc chỉ có khoảng trắng bị từ chối với mã `422`.

### Control API (thiết bị giả lập)

Đường điều khiển thiết bị chạy với simulator. **Mọi route (kể cả `/api/v1/agent/invoke`) cần đăng nhập**, trừ `GET /health`,
`POST /api/v1/auth/login` và `POST /api/v1/auth/logout`. Hai cách có danh tính:

- **Đăng nhập thật** (cần PostgreSQL): tạo chủ nhà đầu tiên bằng `python -m smarthome.auth create-owner`, rồi
  `POST /api/v1/auth/login` (cần header `Origin` hợp lệ). Phiên là cookie `HttpOnly; Secure; SameSite=Strict`; mọi request ghi
  cần thêm `Origin` và header `X-CSRF-Token` (token trả ở login). Quản lý thành viên: `/api/v1/homes/{id}/members`.
- **Danh tính dev** (chỉ `local`/`test`): `SMARTHOME_DEV_IDENTITY_ENABLED=true` rồi gửi header `X-Dev-User` (`user-owner`,
  `user-member`, `user-guest`). Bị từ chối khi khởi động ở `staging`/`production`.

`202` chỉ nghĩa là đã nhận lệnh; đợi `status` thành `succeeded` (đã xác minh), hoặc `timed_out`/`interrupted` (chưa xác
minh). Chi tiết: [Control API](docs/05_backend/api/control-api.md).

### Lưu bền (PostgreSQL)

Không đặt `SMARTHOME_DATABASE_URL` thì lệnh, audit và nhà mẫu chỉ nằm trong bộ nhớ (chỉ `local`/`test`). `SMARTHOME_ENVIRONMENT`
chỉ nhận `local`, `test`, `staging`, `production`; ngoài `local`/`test` app từ chối khởi động nếu thiếu DB, thiếu
`SMARTHOME_ALLOWED_ORIGINS`, bật danh tính dev hoặc cookie không `Secure`. Có DB thì **cấu hình nhà lấy từ DB**: DB trống thì app
từ chối khởi động (không rơi về nhà mẫu).

```powershell
$env:SMARTHOME_DATABASE_URL = "postgresql://smarthome:change-me@127.0.0.1:5432/smarthome"
python -m smarthome.persistence status
python -m smarthome.persistence upgrade
python -m smarthome.persistence seed-demo   # chỉ local/test, app phải đang dừng
```

Backup trước khi nâng cấp (`pg_dump`). Rollback schema (`downgrade --to 0 --confirm-data-loss`) **xóa dữ liệu**. Dọn dữ liệu
quá hạn: `python -m smarthome.persistence purge` (lệnh 90 ngày, audit 365 ngày, cấu hình qua `SMARTHOME_*_RETENTION_DAYS`).

Test Postgres chạy khi có `SMARTHOME_TEST_DATABASE_URL` (server cho phép tạo database), nếu không sẽ bị bỏ qua:

```powershell
$env:SMARTHOME_TEST_DATABASE_URL = "postgresql://postgres@127.0.0.1:5432/postgres"; python -m pytest
```

## Kiểm tra

```bash
ruff check .
ruff format --check .
python -m pytest                       # toàn bộ test
python -m pytest tests/unit            # một nhóm
python -m pytest tests/unit/test_graph.py::test_graph_end_to_end_greeting   # một test
python eval/scripts/run_eval.py        # in "đạt/tổng", mã thoát ≠ 0 nếu có ca lỗi
```

Thêm ca eval: thêm một dòng vào `eval/datasets/agent_regression.jsonl` với các trường
`id`, `message`, `expected_intent`, `expected_reply_contains`. Runner và `tests/eval` cùng đọc file này.

CI (`.github/workflows/ci.yml`) chạy trên mọi push và pull request: Ruff, pytest với Postgres 16 (bắt buộc, không
bỏ qua), eval, và render mọi sơ đồ Mermaid bằng mermaid-cli (`python scripts/render_mermaid.py`).

## Docker

```bash
docker compose up -d --build
curl http://127.0.0.1:8000/health
docker compose down
```

Image chạy bằng user `app` (không phải root) và có `HEALTHCHECK` gọi `/health`.

## Makefile và lệnh PowerShell tương đương

| `make` | PowerShell |
|---|---|
| `make install` | `python -m pip install -e ".[dev]"` |
| `make lint` | `ruff check .; ruff format --check .` |
| `make format` | `ruff check --fix .; ruff format .` |
| `make test` | `python -m pytest` |
| `make eval` | `python eval/scripts/run_eval.py` |
| `make check` | `ruff check .; ruff format --check .; python -m pytest; python eval/scripts/run_eval.py` |
| `make run` | `uvicorn smarthome.api.main:app --reload --host 127.0.0.1 --port 8000` |
| `make docker-build` | `docker compose build` |
| `make up` | `docker compose up -d --build` |
| `make down` | `docker compose down` |

## Tài liệu

Sprint 2 (thiết kế 2026-12-04, chưa triển khai): [Review](docs/03_architecture/SPRINT2_DESIGN_REVIEW.md) ·
[LLD WebSocket](docs/03_architecture/lld/P0-08_REALTIME_WEBSOCKET.md) · [LLD Home Assistant](docs/03_architecture/lld/P0-09_HOME_ASSISTANT.md) ·
[Kế hoạch triển khai](docs/01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md) · [Tiêu chí nghiệm thu](docs/08_quality_assurance/SPRINT2_ACCEPTANCE.md).
Quy chuẩn lâu dài: [AGENTS.md](AGENTS.md) — kỹ thuật/code dùng tiếng Anh; tài liệu cho người đọc dùng tiếng Việt có dấu.

Sản phẩm:

- [Tổng quan sản phẩm](docs/02_product_and_ba/project-overview.md)
- [Phạm vi và hành vi](docs/02_product_and_ba/product/scope.md)
- [Giao diện web desktop](docs/04_ui_ux_and_frontend/product/ui-desktop.md)
- [Repo và nguồn gốc nội dung](docs/02_product_and_ba/product/repo-migration.md)

Nền tảng (định hướng AI Smart Home Digital Twin, cập nhật 2026-11-23):

- [Audit hiện trạng](docs/09_security_and_governance/AUDIT_REPORT.md) · [Roadmap](docs/01_project_management/ROADMAP.md) · [Nhật ký triển khai](docs/01_project_management/IMPLEMENTATION_LOG.md)
- [Tầm nhìn](docs/02_product_and_ba/PRODUCT_VISION.md) · [PRD](docs/02_product_and_ba/PRD.md) · [Kiến trúc](docs/03_architecture/ARCHITECTURE.md) · [Control API](docs/05_backend/api/control-api.md)
- [Báo cáo tiến độ](docs/01_project_management/PROGRESS.md) · [Design Review 2026-11](docs/03_architecture/DESIGN_REVIEW_2026-11.md) · [ADR](docs/03_architecture/adr/README.md) ·
  [Traceability](docs/02_product_and_ba/TRACEABILITY.md) · [LLD P0-06](docs/03_architecture/lld/P0-06_PERSISTENCE.md) · [LLD P0-07](docs/03_architecture/lld/P0-07_AUTH_RBAC.md) ·
  [Deployment](docs/10_devops/DEPLOYMENT.md) · [Tiêu chuẩn Visual-first](docs/04_ui_ux_and_frontend/VISUAL_DESIGN_STANDARD.md) ·
  [Hardening 2026-11](docs/09_security_and_governance/HARDENING_2026-11.md) · [Digital Twin 3D](docs/04_ui_ux_and_frontend/DIGITAL_TWIN_3D.md) · [IoT](docs/07_iot_engineering/IOT_INTEGRATION.md) · [AI Agent](docs/06_ai_engineering/AI_AGENT_DESIGN.md) ·
  [Automation](docs/06_ai_engineering/AUTOMATION_ENGINE.md) · [An toàn](docs/09_security_and_governance/SECURITY_AND_SAFETY.md) · [Database](docs/05_backend/DATABASE_DESIGN.md) ·
  [Kiểm thử](docs/08_quality_assurance/TESTING_STRATEGY.md)

Kỹ thuật của scaffold:

- [Hợp đồng API agent mẫu](docs/06_ai_engineering/api/agent-api.md)
