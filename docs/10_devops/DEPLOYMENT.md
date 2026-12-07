# Deployment

> **Tóm tắt.** **Hiện tại:** Dockerfile (Python 3.12, non-root, 1 worker, healthcheck) mặc định
> `SMARTHOME_ENVIRONMENT=production` nên fail-closed: thiếu PostgreSQL hoặc `SMARTHOME_ALLOWED_ORIGINS` là không khởi động.
> `docker-compose.yml` chỉ dành cho **phát triển**: một service `api`, môi trường `local`, nhà mẫu trong bộ nhớ, chỉ publish
> `127.0.0.1:8000`. Image được build và chạy với PostgreSQL 16 trong CI. **Mục tiêu (P0-17, chưa làm):** Compose production gồm
> proxy TLS + app + Postgres + job migrate + backup ([ADR 0008](../03_architecture/adr/0008-local-deployment-topology.md), Proposed). **Chưa có môi
> trường triển khai nào.**

## 1. Hiện trạng đã xác minh (2026-11-24)

| Thành phần | Trạng thái | Dẫn chứng |
|---|---|---|
| Image | Python 3.12-slim, user `app` (uid 10001), `pip install .`, 1 worker Uvicorn, `SMARTHOME_ENVIRONMENT=production`, không chứa `.env` hay secret | `Dockerfile`, `tests/unit/test_dockerfile.py`, `scripts/docker_smoke.sh` |
| Healthcheck | Gọi `/health`, luôn trả `ok` (không kiểm DB, gateway; tách live/ready ở P0-16) | `Dockerfile`, `api/routes/health.py` |
| Compose (phát triển) | Chỉ service `api`, `SMARTHOME_ENVIRONMENT=local`, `.env` tùy chọn, publish `127.0.0.1:8000`; **không** có Postgres, migrate, proxy, backup. Không dùng để triển khai | `docker-compose.yml` |
| Cổng môi trường | `environment` chỉ nhận `local`, `test`, `staging`, `production` (giá trị khác, gồm `docker`, bị từ chối). `staging` và `production` cùng fail-closed: bắt buộc DB và `SMARTHOME_ALLOWED_ORIGINS`, cấm danh tính dev và cookie không `Secure`, tắt `/docs`, `/openapi.json`, `/redoc` và route simulator | `core/config.py`, `api/main.py`, `tests/unit/test_environment_gate.py` |
| Khởi động có DB | Kiểm schema version, lấy instance lock, nạp cấu hình nhà từ DB (DB trống hoặc dữ liệu sai → thoát), recover, reconcile | `api/main.py`, `bootstrap.py`, `tests/integration/test_startup.py` |
| CLI vận hành | `python -m smarthome.persistence upgrade / status / downgrade / purge / seed-demo` (seed chỉ `local`/`test`, cần app dừng); `python -m smarthome.auth create-owner / set-password / unlock / disable-user` (mật khẩu qua prompt hoặc stdin) | `persistence/__main__.py`, `auth/__main__.py` |
| CI | Job `checks`: ruff, pytest với Postgres 16 bắt buộc, eval, render Mermaid. Job `docker`: hadolint, build, chạy image với PostgreSQL 16 (migration, đăng nhập thật, CSRF, restart, healthcheck), Compose dev, kiểm dọn dẹp khi smoke test lỗi giữa chừng | `.github/workflows/ci.yml`, [CI run 45352819175](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/45352819175) |
| Docker trên máy dev | ✅ `scripts/docker_smoke.sh` đạt 30/30 trên Docker Desktop 29.6.1 (Windows, 2026-11-24), sau một lần Docker Desktop crash khi khởi động rồi tự chạy lại | [SPRINT1_ACCEPTANCE](../08_quality_assurance/SPRINT1_ACCEPTANCE.md#nghiệm-thu-bổ-sung-2026-11-24-f1-f2-f3) |

## 2. Topology mục tiêu

```mermaid
flowchart LR
    subgraph lan["Mạng LAN trong nhà"]
        subgraph host["Mini PC · Docker Compose"]
            proxy["proxy<br/>Caddy, TLS nội bộ<br/>:443"]
            app["app<br/>FastAPI, 1 worker"]
            db[("db<br/>Postgres 16<br/>volume pgdata")]
            mig["migrate<br/>chạy một lần trước app"]
        end
        ha["Home Assistant<br/>máy riêng"]
        dev["Thiết bị<br/>Zigbee · Matter · Wi-Fi"]
        browser["Trình duyệt<br/>điện thoại, laptop"]
    end
    vpn["VPN<br/>WireGuard / Tailscale"]
    llm["LLM cloud<br/>tùy chọn"]
    browser -->|HTTPS| proxy --> app
    app --> db
    mig --> db
    app -->|WebSocket LAN| ha --> dev
    vpn -.->|truy cập từ xa| proxy
    app -.->|Internet, tùy chọn| llm
```
*Hình 1. **Thiết kế mục tiêu (P0-17, chưa triển khai).** Không mở cổng ra Internet. Mất Internet: mọi thứ trong khung LAN vẫn
chạy, chỉ LLM mất.*

## 3. Thứ tự khởi động

```mermaid
sequenceDiagram
    participant C as Compose
    participant DB as db
    participant M as migrate
    participant A as app
    participant P as proxy
    C->>DB: start, chờ pg_isready
    C->>M: python -m smarthome.persistence upgrade
    M-->>C: exit 0 (lỗi → dừng, không start app)
    Note over C,A: Lần đầu: người vận hành chạy import cấu hình nhà và create-owner khi app chưa chạy
    C->>A: start
    A->>DB: kiểm schema version, lấy instance lock
    A->>A: nạp cấu hình nhà (DB trống thì thoát mã khác 0), recover, snapshot gateway, reconcile
    A-->>C: /health/ready = 200
    C->>P: start, chuyển tiếp tới app
```
*Hình 2. Thứ tự trong Compose production mục tiêu (P0-17). Phần của app **đã có code**: từ chối khởi động nếu schema lệch phiên
bản, đã có instance khác, hoặc DB chưa có cấu hình nhà (ADR 0001, 0002, 0006); `create-owner` đã có. Chưa có: job `migrate`
trong Compose, `/health/ready` (P0-16), lệnh `import` cấu hình nhà (P0-10; hiện chỉ có `seed-demo` cho local/test).*

## 4. Cấu hình

| Biến | Ngoài `local`/`test` | Ghi chú |
|---|---|---|
| `SMARTHOME_ENVIRONMENT` | ✅ `staging` hoặc `production` | Chỉ nhận `local`, `test`, `staging`, `production`; giá trị khác bị từ chối khi khởi động. Image mặc định `production`; Compose dev đặt `local` |
| `SMARTHOME_DATABASE_URL` | ✅ bắt buộc | Secret; không commit, không đưa vào image |
| `SMARTHOME_ALLOWED_ORIGINS` | ✅ bắt buộc | Origin của proxy (ví dụ `https://home.lan`), phân cách bằng dấu phẩy; kiểm `Origin` của login và mọi request ghi |
| `SMARTHOME_TRUSTED_PROXY_IPS` | Nên đặt khi có proxy | IP/CIDR của proxy. Rỗng = không tin `X-Forwarded-For`; đặt sai = giới hạn đăng nhập theo IP tính mọi người là IP proxy. Chỉ middleware của app đọc header này (không cần cờ `--proxy-headers`) |
| `SMARTHOME_COOKIE_SECURE` | Phải `true` (mặc định) | `false` bị từ chối ngoài `local`/`test` |
| `SMARTHOME_DEV_IDENTITY_ENABLED` | Phải `false` (mặc định) | `true` bị từ chối ngoài `local`/`test` |
| `SMARTHOME_ARGON2_MAX_CONCURRENT`, `SMARTHOME_ARGON2_MAX_PENDING`, `SMARTHOME_ARGON2_WAIT_S` | Tùy chọn (2, 16, 5) | Giới hạn số phép Argon2id chạy cùng lúc (mỗi phép ~64 MiB) và hàng đợi; vượt ngưỡng trả `503 AUTH_BUSY` + `Retry-After` |
| `SMARTHOME_HA_TOKEN` | ✅ khi có P0-09 | Secret; không lưu DB (ADR 0004) |
| `SMARTHOME_LLM_API_KEY` | Không | Thiếu → agent dùng luật |

## 5. Vận hành

| Việc | Cách | Trạng thái |
|---|---|---|
| Nâng cấp | `pg_dump` → kéo image mới → `migrate` → `app` | Lệnh migrate: ✅ có; quy trình Compose: 📐 |
| Rollback | Image cũ chạy được nếu migration mới chỉ thêm bảng; downgrade cần `--confirm-data-loss` | 📐 |
| Backup | `pg_dump` hằng ngày, giữ 14 bản, thử khôi phục trước pilot | 📐 P0-17 |
| Dọn dữ liệu | `python -m smarthome.persistence purge` theo lịch | Lệnh: ✅ có |
| Đồng hồ | NTP trên host; lệch > 1 s làm `state_match` từ chối báo cáo đúng (ADR 0003) | 📐 |
| Health | Tách `/health/live` và `/health/ready` (DB, gateway, instance lock) | 📐 P0-16 |
| Log | stdout JSON, chỉ metadata (không nội dung, không secret) | Một phần: hiện là log văn bản |

## 6. Giới hạn chưa kiểm chứng

| Mục | Trạng thái |
|---|---|
| Image và Compose dev | ✅ trong CI và trên máy dev |
| Compose production (proxy TLS, Postgres, migrate, backup) | Chưa có, P0-17 |
| Tài nguyên app + Postgres trên mini PC; Argon2id trên máy đích | Chưa đo (M-07-1: PENDING TARGET HARDWARE) |
| VPN, khôi phục backup, NTP | Chưa thử |

## 7. Realtime WebSocket (S2-04)

**Cập nhật S2-04 — 2026-12-06.** Image chạy `python -m smarthome.api.server --host 0.0.0.0 --port 8000` thay cho lệnh `uvicorn` trực tiếp, để cấu hình WebSocket nằm trong code và có test (`src/smarthome/api/server.py`, `test_production_server_configuration_is_what_the_lld_approved`).

| Thiết lập | Giá trị | Lý do |
|---|---|---|
| Cài đặt WebSocket của uvicorn | `websockets-sansio` | Bản `websockets` cũ báo deprecated ở uvicorn 0.54; sansio hỗ trợ ping/pong, giới hạn kích thước, tắt nén (đã kiểm) |
| Ping / pong timeout | 20 s / 10 s | Dọn peer chết; peer không trả pong bị đóng 1011 |
| Nén | Tắt | Giảm CPU và rủi ro nén dữ liệu nhạy cảm |
| Inbound tối đa | 4096 byte | Client không được gửi lệnh qua WS; lớn hơn đóng 1009 |
| Graceful shutdown | 5 s | Uvicorn đóng WebSocket bằng **1012**, rồi lifespan drain kết nối còn lại |
| `proxy_headers` | Tắt | IP thật chỉ qua `SMARTHOME_TRUSTED_PROXY_IPS` của ứng dụng |

Yêu cầu reverse proxy (chưa kiểm trên proxy thật, P0-17): chuyển tiếp `Upgrade`/`Connection` cho `/api/v1/homes/*/stream`; idle timeout **> 60 s**; TLS để client dùng `wss://`; giữ nguyên header `Origin` và `Sec-WebSocket-Protocol`; không bật nén WebSocket ở proxy. `SMARTHOME_ALLOWED_ORIGINS` phải chứa đúng origin của trang, kể cả ở local/test (không suy ra từ `Host`).

Biến `SMARTHOME_REALTIME_*` (xem `.env.example`) có mặc định theo LLD P0-08; giá trị 0/âm, per-session > per-home > tổng, queue bytes nhỏ hơn một sự kiện tối đa, timeout gửi ngoài (0, 10] s, hoặc lease không lớn hơn chu kỳ kiểm + 2 s làm ứng dụng từ chối khởi động.

## 8. Gateway và Home Assistant (S2-05)

**Cập nhật S2-05 — 2026-12-06.** Adapter được chọn theo `gateway_connections.kind` trong DB; `SMARTHOME_DEVICE_GATEWAY` chỉ còn để tương thích. Một gateway HA bật hiện vẫn làm khởi động thất bại với `ADAPTER_NOT_IMPLEMENTED` (client giao thức là S2-06); đặt `enabled=false` để chạy không có nó. Không có thay đổi Dockerfile hay migration.

| Biến | Mặc định | Quy tắc |
|---|---|---|
| `SMARTHOME_HA_TOKEN` | không có | `SecretStr`; chỉ đọc khi gateway bật có `secret_ref=SMARTHOME_HA_TOKEN`; trống = thiếu |
| `SMARTHOME_HA_ALLOWED_HOSTS` | rỗng | `host:port` bắt buộc có cổng; rỗng = không cho gateway nào |
| `SMARTHOME_HA_ALLOWED_NETWORKS` | rỗng | CIDR; từ chối `/0` và dải link-local/multicast/reserved |
| `SMARTHOME_HA_CA_FILE` | không có | CA của vận hành; không có tùy chọn tắt kiểm certificate |
| `SMARTHOME_HA_ALLOW_INSECURE_LOCAL` | `false` | `true` chỉ ở local/test và chỉ tới host loopback có trong allowlist |

Xoay vòng token: tạo token mới trên HA, cập nhật môi trường triển khai, khởi động lại có kiểm soát, xác nhận trạng thái gateway (sau S2-06), rồi thu hồi token cũ trên HA. Không đưa token vào DB, log, CLI hay kho mã.

Tắt máy: ngoài 5 s của transport trình duyệt (§7), dọn tài nguyên có thời hạn riêng: task điều khiển ≤ 5 s, mỗi gateway ≤ 5 s, mỗi store chờ worker ≤ 5 s; worker PostgreSQL bị treo tự đóng kết nối khi câu lệnh xong (log `STORE_CLOSE_DEFERRED`). Instance lock được nhả cuối cùng khi CommandStore đóng.

## 9. Client Home Assistant (S2-06)

**Cập nhật S2-06 — 2026-12-06.** Gateway HA bật giờ thật sự kết nối (không còn `ADAPTER_NOT_IMPLEMENTED`) nhưng chưa nhận lệnh. Dependency mới trực tiếp: `websockets>=17,<18`. Không đổi Dockerfile hay migration.

| Biến | Mặc định | Ghi chú |
|---|---|---|
| `SMARTHOME_HA_CONNECT_TIMEOUT_S` | 5 | DNS + TCP + TLS + nâng cấp WebSocket |
| `SMARTHOME_HA_AUTH_TIMEOUT_S` | 5 | Mỗi bước xác thực |
| `SMARTHOME_HA_SYNC_TIMEOUT_S` | 10 | Subscribe + snapshot của một lần kết nối |
| `SMARTHOME_HA_SERVICE_TIMEOUT_S` | 2,5 | Không vượt `SMARTHOME_DISPATCH_TIMEOUT_S` |
| `SMARTHOME_HA_RECONNECT_MAX_DELAY_S` | 60 | Trần backoff |

Vận hành: mạng phải cho backend tới đúng `host:port` trong `SMARTHOME_HA_ALLOWED_HOSTS`, không qua proxy (client bỏ qua biến proxy). Nếu HA đứng sau reverse proxy, proxy không được redirect và idle timeout phải > 30 s (ping 20 s). Trạng thái `auth_failed` hoặc `failed` cần người vận hành sửa token/chứng chỉ/endpoint rồi khởi động lại; hệ thống không tự thử lại. Kế hoạch lab: [Level B](../08_quality_assurance/S2-06_HA_LEVEL_B_LAB_PLAN.md).

## 10. Hồ sơ tin cậy Home Assistant (S2-07)

**Cập nhật S2-07 — 2026-12-06.** Biến mới: `SMARTHOME_HA_PROFILES_FILE` (đường dẫn file JSON `{"profiles": [...]}`, tối đa 1 MiB và 1000 hồ sơ). Không đặt biến này nghĩa là **không có hồ sơ**: mọi giá trị HA hiển thị `unknown` với `quality_reason=UNTRUSTED_REPORT`, gateway vẫn kết nối bình thường.

| Môi trường | Phạm vi hồ sơ được nạp |
|---|---|
| `test` | test, lab, pilot |
| `local`, `staging` | lab, pilot |
| `production` | chỉ pilot |

File sai dạng, hồ sơ trùng, hồ sơ `approved` thiếu người/ngày duyệt, hồ sơ `pilot` thiếu `qualification_ref`, hoặc phạm vi không được phép đều làm ứng dụng **từ chối khởi động**. Đổi file cần khởi động lại có kiểm soát. File này không chứa bí mật nhưng là dữ liệu kiểm soát an toàn: chỉ người vận hành được sửa, và mỗi thay đổi phải tăng `revision`. Không có migration database mới.

## Cập nhật S2-10: gói lab Level B

Lab được khởi động chỉ bằng `lab/ha-level-b/scripts/run_lab.sh` sau khi bật cổng opt-in và truyền digest. Không đặt `latest` làm định danh. Mục tái lập và dọn dẹp: [S2-10](../08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md) mục 7. Không có triển khai sản xuất trong S2-10.
