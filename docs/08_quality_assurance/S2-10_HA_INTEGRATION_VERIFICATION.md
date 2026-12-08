# S2-10: Tích hợp đầu-cuối và xác minh Home Assistant (Level A đã củng cố, Level B đã chạy cục bộ)

> **Trạng thái: PARTIAL, Level B ĐÃ CHẠY cục bộ (2026-12-08).** Lab Level B chạy trên Home Assistant 2026.12.0 thật: 8/8 test đạt sau khi sửa một lỗi phục hồi (mục 18). Chưa đóng S2-10: workflow thủ công trên runner GitHub chưa có bằng chứng, và chưa có thiết bị vật lý nào được kiểm.
>
> Nhánh: `feat/s2-10-integration-ha-lab`, từ `main` `56607f2` (PR #16 đã merge; CI main sau merge `47797198795` thành công: 1283 passed, Evaluation 7/7, Mermaid 103/103, Docker đạt).

## 0. Điểm kiểm tra ngày 2026-12-08 (checkpoint)

Trạng thái S2-10 **vẫn là PARTIAL**. Điểm kiểm tra này chỉ ghi lại bằng chứng đã có và phần còn thiếu; không đóng bất kỳ tiêu chí chấp nhận nào.

| Hạng mục | Bằng chứng đã kiểm | Trạng thái |
|---|---|---|
| Mã `main` | `b9c72f7005834959b077b920886510a17f267356`, trùng nội dung nhánh `test/s2-10-durable-command-record` (`8346e76`) | Đã kiểm qua GitHub |
| CI `main` | Run `47857000247`, 2 job đều `success` | Bằng chứng kỹ thuật, không phải phê duyệt |
| Level B trên HA thật | Run thủ công `47857001807` (`HA Level B lab (manual)`), log có `6 passed` | Đã chạy; chỉ chứng minh giao thức và ca lab đã liệt kê |
| Tích hợp backend end-to-end | Ca PostgreSQL bền của lệnh trong `test_shf_backend_level_b.py` (commit `8346e76`) | Có bằng chứng trên lab; độ phủ chi tiết xem các mục bên dưới |
| Gói C (Level B đầy đủ) | Chưa có ma trận ca đầy đủ theo B-06 | **Còn mở** |
| Đồng bộ, phục hồi, thu hồi, không gửi lại trên HA thật | Chưa đo trên HA thật | **Còn mở** |
| Xác minh `call_service` và mã lỗi dịch vụ với HA thật (mục 8, 13) | Chưa kiểm | **Còn mở** |
| Level C, M-07-1, M-08, M-09 | Chưa thực hiện | **Còn mở** (chờ phần cứng và môi trường được ủy quyền) |

Ghi chú: các mục 1–17 bên dưới được viết trước điểm kiểm tra này và giữ nguyên làm lịch sử. Khi có mâu thuẫn, bảng trên lấy từ run GitHub đã kiểm.

## 1. Tóm tắt điều hành

S2-09 đã chứng minh chuỗi REST → PostgreSQL → mock HA → WebSocket mạng thật ở mức Level A. S2-10 làm ba việc: (A) gom bằng chứng Level A thành một ma trận có thể kiểm tra lại, và bổ sung ca hồi quy còn thiếu về quyền người phê duyệt; (B) chuẩn bị gói lab Home Assistant thật, tái lập được, có cổng bật chủ động; (C) chạy lab trên HA thật nếu có môi trường được ủy quyền. Kết quả: (A) và (B-mã) xong; (C) bị chặn, và báo cáo nêu đúng điều kiện còn thiếu.

## 2. Vì sao mock không đủ

`MockHA` là máy chủ WebSocket tự viết theo tài liệu. Nó không tái hiện được: timing thật của HA, số phiên bản và hành vi riêng của từng bản, cách HA trả kết quả `call_service` khi lỗi một phần, các thuộc tính entity thật, và cách HA xử lý token thu hồi. Vì vậy mọi kết quả `MockHA` chỉ chứng minh **logic của backend với giao thức đã mô tả**, không chứng minh HA thật hoạt động như vậy. Đó là lý do Level B tồn tại.

## 3. Ba mức bằng chứng

| Mức | Nguồn | Trạng thái S2-10 |
|---|---|---|
| A | Fixture tổng hợp, `MockHA` loopback, PostgreSQL CI, client WebSocket mạng | Đã củng cố (mục 10) |
| B | HA thật, phiên bản và digest cố định, mạng lab cô lập, entity demo | Gói lab có mã; **chưa chạy: BLOCKED** (mục 7) |
| C | Thiết bị vật lý qua HA | **PENDING HARDWARE**, không thuộc phạm vi này |

## 4. Kiến trúc lab

```mermaid
flowchart LR
  subgraph lab["Mạng lab cô lập (internal)"]
    HA["Home Assistant<br/>image pin digest<br/>entity demo"]
    PX["TLS proxy<br/>CA lab, ha.lab.test"]
    PX -->|HTTP nội bộ| HA
  end
  SM["Backend Smart Home Future<br/>SMARTHOME_ENVIRONMENT=staging"] -->|WSS, kiểm tên và CA lab| PX
  PG[("PostgreSQL thử nghiệm")] --- SM
  OP["Người vận hành<br/>token ở biến môi trường"] -.-> SM
```

## 5. Xác thực và quyền

- Lab dùng một tài khoản HA **không phải admin**, chỉ cho lab. Token dài hạn đặt trong biến môi trường `SMARTHOME_HA_TOKEN` của lần chạy, không ghi vào file trong repository.
- Điểm cần kiểm ở Level B: token sai bị từ chối; tài khoản không admin subscribe được `state_changed`; quyền điều khiển chỉ trong các service đã cho phép.
- Smoke test trong `lab/ha-level-b/test_ha_level_b_smoke.py` chỉ đọc `get_states`; không in token hay frame thô.

## 6. TLS và tin cậy

- CA lab được tạo bởi `lab/ha-level-b/scripts/gen_lab_ca.sh` vào thư mục **ngoài** repository; script từ chối nếu thư mục nằm trong repository.
- Backend đặt `SMARTHOME_HA_CA_FILE` trỏ tới CA lab; kiểm tên máy chủ luôn bật. Chứng chỉ sai tên phải làm gateway `FAILED/TLS_CERT_INVALID` mà không gửi token (đã có kiểm thử ở mức giả lập, cần xác nhận ở Level B).

## 7. Gói lab tái lập được (Gói B)

**Phiên bản và digest đã ghim (ngày 2026-12-07).** Nguồn: GitHub API cho bản phát hành stable mới nhất `home-assistant/core` (`2026.12.0`, phát hành 2026-12-02, không phải prerelease) và header `Docker-Content-Digest` của registry. Giá trị nằm trong `lab/ha-level-b/images.env`:

| Thành phần | Tham chiếu | Ghi chú |
|---|---|---|
| Home Assistant | `ghcr.io/home-assistant/home-assistant@sha256:c9919da0…f6b6` | HA `2026.12.0` |
| TLS proxy | `docker.io/library/caddy@sha256:003a9780…36f0` | nhãn `caddy:2-alpine` |
| Image chạy kiểm thử và bootstrap | `docker.io/library/python@sha256:5b5fe805…6016` | nhãn `python:3.12-slim` |

**Topology** (đã kiểm bằng `docker compose config` cho mọi profile): mạng `lab` nội bộ, subnet cố định `172.31.250.0/24`; proxy `172.31.250.10` với alias `ha.lab.test`; HA `172.31.250.20`; container `lab-bootstrap` và `lab-runner` nối cùng mạng. Không publish cổng nào ra host.

```mermaid
flowchart LR
  subgraph lab["lab: internal, 172.31.250.0/24"]
    PX["tls-proxy 172.31.250.10<br/>alias ha.lab.test, TLS 443<br/>không gửi X-Forwarded-*"]
    HA["homeassistant 172.31.250.20<br/>/config = thư mục runtime một lần"]
    BS["lab-bootstrap<br/>onboarding + tài khoản không admin"]
    RN["lab-runner<br/>pytest Level B"]
    PX -->|HTTP 8123| HA
    BS -->|WSS và HTTPS, CA lab| PX
    RN -->|WSS, CA lab| PX
  end
```

**Onboarding tự động (`lab/ha-level-b/bootstrap/bootstrap_ha.py`).** Mọi hình dạng yêu cầu đọc từ mã nguồn HA tag `2026.12.0` (`components/onboarding/views.py`, `components/auth/__init__.py`, `components/auth/login_flow.py`, `components/config/auth.py`, `components/config/auth_provider_homeassistant.py`):

1. Chờ `GET /api/onboarding` trả 200, tối đa 600 s.
2. Từ chối nếu onboarding đã làm dở (runtime phải mới).
3. Tạo owner tạm bằng mật khẩu ngẫu nhiên: `POST /api/onboarding/users` với `name`, `username`, `password`, `client_id`, `language`; đổi `auth_code` lấy token qua `POST /auth/token`.
4. Hoàn tất `core_config`, `analytics`, `integration`; kiểm tra toàn bộ bước đã xong; thu hồi refresh token của owner (`POST /auth/revoke`).
5. Kiểm tra `version` từ `GET /api/config` bằng đúng `2026.12.0`.
6. Bằng WebSocket của owner: `config/auth/create` (không `group_ids`, nên không có nhóm admin) rồi `config/auth_provider/homeassistant/create`.
7. Đăng nhập tài khoản đó qua login flow, đổi lấy token phiên, gọi `auth/current_user` để xác nhận `is_admin=false`.
8. Tạo long-lived token bằng `auth/long_lived_access_token`; kiểm tra token đọc được `get_states` và bị từ chối `config/auth/list`.
9. Ghi token vào `secrets/ha-lab-token` (quyền 0600) trong thư mục lab. Mật khẩu và token owner không được in ra và không được ghi.

Ràng buộc đã biết: `core_config` khởi tạo các integration cần Internet (google_translate, met, radio_browser, shopping_list); mạng lab không có đường ra nên các tác vụ này sẽ lỗi trong log, không ảnh hưởng kiểm thử. Token tạo bởi `lab-bootstrap` không bao giờ là token admin.

**Proxy và TLS.** Caddy vẫn xác thực chứng chỉ của lab CA cho `ha.lab.test`; không tắt xác minh ở đâu. Proxy xóa `X-Forwarded-For`, `X-Forwarded-Proto`, `X-Forwarded-Host`, `Forwarded` chỉ trong lab để HA không phải cấu hình trusted proxy trong UI. Chính sách này **không được áp dụng cho production**. Chưa xác minh trên HA thật tại thời điểm viết tài liệu; kết quả CI là bằng chứng quyết định.

**Vòng đời và dọn dẹp.** `run_lab.sh` làm việc trong một thư mục gốc duy nhất (`SMARTHOME_LAB_ROOT`) do `mktemp` tạo dưới thư mục tạm của runner, có file đánh dấu `.shf-ha-level-b-lab`. `purge` chỉ xóa khi đường dẫn chuẩn hóa nằm ngoài repository, không phải symlink, có file đánh dấu và tên đúng mẫu. Workflow chạy `down` và `purge` ngay cả khi bước trước lỗi.

**Workflow thủ công `.github/workflows/ha-level-b.yml`:** chỉ `workflow_dispatch`; quyền `contents: read`; `timeout-minutes: 40`; không dùng repository secret; không upload artifact. Repository là PUBLIC; theo tài liệu GitHub được dẫn trong yêu cầu, runner tiêu chuẩn cho repository public miễn phí, chưa xác minh lại trên trang bảng giá trong phiên này.

**Lệnh tái lập (đã có trong workflow):** `SMARTHOME_LAB_ROOT=$(mktemp -d …)`, `run_lab.sh init`, `gen_lab_ca.sh`, `run_lab.sh up`, `run_lab.sh bootstrap`, `run_lab.sh test`, rồi `run_lab.sh down` và `run_lab.sh purge`.

**Lần chạy thủ công đầu tiên (run `47810451673`, trên `main` `0ff351f`): thất bại, không có kiểm thử Level B nào chạy.** Nguyên nhân đã xác minh từ log: bước tạo CA ghi `secrets/` vào thư mục gốc trước bước `up`; `up` từ chối vì thư mục không rỗng và không có file đánh dấu (exit 2). Lỗi thứ hai: `compose` được truyền như một chuỗi không đặt trong dấu nháy, nên đường dẫn có khoảng trắng bị tách; lỗi này chỉ lộ ra khi đường dẫn có khoảng trắng, nên CI không bắt được. Bước dọn dẹp cũng thất bại đúng như thiết kế, vì không có file đánh dấu. Sửa: thêm `run_lab.sh init` chạy ngay sau `mktemp`; truyền lệnh compose qua hàm có dấu nháy. Đây là lỗi của quy trình chạy, không phải của HA; bằng chứng HA thật vẫn chưa có.

**Lần chạy 47811880492 (sau PR #18):** thất bại ở bước khởi động: `timeout 900 compose` gọi chương trình ngoài tên `timeout`, không thấy hàm shell. Sửa ở PR #19 (bỏ `timeout` bên trong, giới hạn theo từng bước trong workflow).

**Lần chạy 47813095199 (sau PR #19):** HA và TLS proxy khởi động thành công. Thất bại ở onboarding: container bootstrap chạy uid 10001 không đọc được `ca.crt` (quyền 0600 do `umask 077`); purge không xóa được file runtime do HA chạy root tạo ra. Sửa (nhánh `fix/s2-10-lab-permissions`): CA công khai 0644; bootstrap và runner chạy với uid/gid của máy chủ; purge xóa thư mục runtime bằng container root từ image đã ghim, chỉ trong thư mục lab này.

**Đã kiểm trong phiên này (không cần daemon):** `sh -n` cho script; `docker compose config` cho mọi profile; các guard từ chối thư mục trong repository và thư mục không tồn tại; ruff và định dạng cho `lab/ha-level-b`; kiểm tra collection mặc định vẫn 1287 test và không chứa test lab.

**Chưa thực hiện trong phiên này:** chưa chạy lab nào; chưa có bằng chứng HA thật; kiểm thử backend đầy đủ (REST → ControlService → PostgreSQL → HomeAssistantGateway → WebSocket) chưa được viết.

**Bằng chứng Level B đầu tiên (run `47821993848`, `main`, 2026-12-07):** tất cả các bước xanh, bao gồm bước kiểm thử; `3 passed`. Đây là **bằng chứng giao thức trực tiếp tới HA thật**, chưa phải tích hợp Smart Home Future:

| Kiểm thử | Kết quả |
|---|---|
| `test_wss_with_lab_ca_non_admin_token_and_demo_snapshot` | đạt: WSS qua proxy, CA lab, token không admin xác thực, `get_states` có thực thể `light.*` |
| `test_invalid_token_is_refused` | đạt: token sai nhận `auth_invalid` |
| `test_certificate_not_trusted_by_the_public_store_is_refused` | đạt: kho tin cậy công cộng từ chối chứng chỉ lab |

Các lỗi đã gặp và đã sửa trước lần này (theo thứ tự): quyền tệp; `timeout` gọi hàm shell; thu hồi phiên owner quá sớm (401); tài khoản không nhóm không đọc được thực thể (`Unauthorized` trong log HA; đã chuyển sang nhóm `system-users`); thực thể demo xuất hiện sau khi nền tảng tải xong (đã thêm chờ có giới hạn).

**Chưa có:** tích hợp Smart Home Future đầy đủ trong lab (REST → ControlService → PostgreSQL → `HomeAssistantGateway` → WebSocket); kiểm chứng ngữ nghĩa ACK/context của `call_service`; các ca đồng bộ, khôi phục, thu hồi, không gửi lại; bảng tương thích 8 domain theo kết quả chạy thật.

## 8. Ngữ nghĩa snapshot, sự kiện và ACK

Đã đối chiếu với tài liệu chính thức của HA (developers.home-assistant.io, WebSocket API): kết nối tại `/api/websocket`; `subscribe_events` trả `result` rồi gửi `event` cho từng sự kiện khớp; `get_states` trả danh sách trạng thái trong phạm vi quyền của người dùng; mỗi trạng thái và sự kiện có `context`.

**Chưa xác minh (phải kiểm ở Level B):** hình dạng đầy đủ của kết quả `call_service`, đặc biệt `result.context.id` mà adapter dùng làm correlation; hành vi khi đăng ký trước snapshot; khác biệt `last_changed` / `last_updated`; trạng thái `unavailable` và `unknown`; thuộc tính chỉ thay đổi. Các giả định này nằm trong code và kiểm thử giả lập; không được coi là đã xác minh với HA thật.

Luồng ACK và bằng chứng (đã kiểm ở mức giả lập): ACK chỉ ghi nhận đã nhận, không chứng minh thiết bị đổi trạng thái; chỉ báo cáo mang đúng correlation mới xác minh. Thiếu báo cáo → `TIMED_OUT`, không gửi lại.

## 9. Tái kết nối và phục hồi

Đã kiểm ở Level A: mất kết nối sau khi đã truyền → `TIMED_OUT` với `NOT_VERIFIED`, đúng một lần truyền; kết nối lại tạo epoch mới, không gửi lại lệnh (`test_pending_command_is_not_resent_after_gateway_a_reconnects`); báo cáo xếp hàng trước khi epoch lỗi không đến sink (`test_s2_09_ha_recovery.py`). Ở Level B cần đo: thời gian kết nối lại thực tế và số lần kết nối mỗi phút (mục B-06-8).

## 10. Bằng chứng Level A đã củng cố

| Tiêu chí | Kiểm thử và file | Kết quả | Giới hạn |
|---|---|---|---|
| AC-08-2 snapshot đúng nhà | `tests/unit/test_s2_realtime_hub.py::test_projection_isolation_between_homes`; `tests/integration/test_s2_09_cross_home_ws.py::test_ha_home_and_simulated_home_streams_never_cross` | Đạt (CI `47795008088`) | Chưa có preload overflow qua socket thật |
| AC-08-7 cookie, Origin, membership | `tests/unit/test_s2_ws_security.py::test_origin_rules_table`; `tests/integration/test_s2_stream_pg.py::test_cross_home_and_bad_origin_are_refused_before_accept`; `tests/integration/test_auth_api.py::test_role_matrix_and_isolation_for_every_home_route` | Đạt (PostgreSQL CI) | Trình duyệt thật không có |
| AC-08-8 thu hồi, hết hạn | `tests/integration/test_s2_ws_auth_pg.py::test_membership_removal_and_role_change_close_with_4401`; `tests/unit/test_s2_ws_security.py::test_absolute_and_idle_deadlines_close_immediately_with_4401`; `tests/integration/test_auth_api.py::test_logout_revokes_the_session_and_is_idempotent` | Đạt (PostgreSQL CI) | Mốc đóng ≤ 30 s dưới tải thuộc S2-11 |
| AC-08-11 WebSocket chỉ đọc, REST là đường lệnh | `tests/integration/test_s2_stream_uvicorn.py::test_prohibited_and_oversized_inbound_messages`; `tests/integration/test_s2_stream_pg.py::test_commands_still_go_through_rest_with_csrf_while_streaming` | Đạt | — |
| AC-09-6/8 xác minh, timeout, không gửi lại | `tests/integration/test_s2_08_ha_dispatch.py`; `tests/integration/test_s2_09_ha_regressions.py` (4 ca) | Đạt, 44 ca HA và client (cục bộ), 4 ca hồi quy (cục bộ) | Chưa có HA thật |
| AC-09-7 cổng ghi bền, phê duyệt | `tests/integration/test_s2_10_approver_authority_ha.py` (2 ca, mục 11); `tests/unit/test_s2_foundation_f11.py` | Đạt (cục bộ 3/3 lần) | — |
| AC-09-12 báo cáo A/B/C tách riêng | Mục này và mục 12 | Chỉ có A; B bị chặn; C chờ phần cứng | — |

## 11. Quyền người phê duyệt trong HA

Ca mới trong `tests/integration/test_s2_10_approver_authority_ha.py`. Thiết bị là công tắc công suất cao (`switch.heater`) mà thành viên có thể yêu cầu, nhưng bật cần owner xác nhận.

- `test_owner_authority_revoked_during_confirmation_sends_nothing_to_ha`: owner được duyệt; claim đã commit; trong lúc quyết định đang mở, test thu hồi quyền owner; kết quả `REJECTED` với mã `APPROVER_NOT_AUTHORIZED`; **không có frame dịch vụ nào tới mock HA**.
- `test_authorized_approval_still_reaches_ha_exactly_once`: đối chứng không thu hồi; lệnh được duyệt gửi đúng một frame `switch`.

Cửa ngăn không bị nới: ca đầu chứng minh quyền bị thu hồi thì không truyền; ca sau chứng minh cổng không chặn lệnh hợp lệ. Hai ca chạy ổn định 3/3 lần cục bộ. Thu hồi trong lúc chuẩn bị dispatch được bao phủ vì bước tái ủy quyền nằm sau claim trong cùng cửa sổ quyết định.

## 12. Ma trận tương thích 8 domain

Nguồn cài đặt và kiểm thử: `docs/07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md` (mục 4), `src/smarthome/gateway/ha/mapping.py` (`ALLOWED_SERVICES`, 11 cặp). Cột "HA lab" và "Vật lý" chưa có bằng chứng.

| Domain | Mapping đã cài | Mock/giả lập | HA lab (B) | Vật lý (C) | Giới hạn đã biết |
|---|---|---|---|---|---|
| light | `on_off`, `brightness` | Có (unit + socket giả) | Chưa | Chưa | Màu, hiệu ứng, transition không hỗ trợ |
| switch | `on_off` | Có | Chưa | Chưa | Không suy công suất cao từ domain |
| cover | `position` | Có | Chưa | Chưa | Không suy vị trí từ `open`/`closed` |
| climate | `hvac_mode`, `target_temperature`, `temperature` | Có (gồm °F qua `get_config` giả) | Chưa | Chưa | Không coi `hvac_action` là mode |
| media_player | `on_off` | Có | Chưa | Chưa | `standby` không coi là bật/tắt |
| sensor | `temperature`, `humidity`, `power` | Có | Chưa | Chưa | Chỉ đọc; `kWh` bị từ chối làm công suất |
| binary_sensor | `occupancy` | Có | Chưa | Chưa | Cửa, khói, khóa không phải occupancy |
| lock | `lock` (chỉ đọc và descriptor) | Có | Chưa | Chưa | Lệnh khóa/mở **không chạy trong lab** vì an toàn vật lý |

Ghi chú: một entity demo hoạt động không chứng minh tương thích với mọi thiết bị HA cùng domain.

## 13. Phân loại lỗi dịch vụ HA (giả định có điều kiện)

`SERVICE_REFUSAL_BEFORE_EXECUTION = {invalid_format, not_found}`: chỉ hai mã này được coi là từ chối xác định (không thực thi). Mọi lỗi khác sau điểm truyền là `GATEWAY_OUTCOME_UNKNOWN`, và lệnh kết thúc `TIMED_OUT` nếu không có bằng chứng. Giả định này **chưa được xác minh** với phiên bản HA cụ thể; cần thử ở Level B: gửi `service` không tồn tại, `entity_id` không tồn tại, và một lỗi trong lúc thực thi, rồi ghi mã thực tế. Cho đến khi xác minh, không mở rộng danh sách.

## 14. Rủi ro còn lại

1. Level B chưa chạy: mọi giả định về HA thật ở mục 8 và 13 còn mở.
2. Hình dạng kết quả `call_service` chưa được kiểm với HA thật; nếu khác, correlation sẽ không khớp và lệnh kết thúc `TIMED_OUT`, không phải thành công sai.
3. Trình duyệt thật và thiết bị vật lý chưa có.
4. Điều tra slow-client trên Windows chuyển S2-11; không phải lỗi an toàn đã biết.
5. Chưa đo M-07-1, M-08, M-09.

## 15. Trạng thái và bước tiếp theo

- Gói A: đã thực hiện (mục 10–11).
- Gói B: onboarding tự động, topology, workflow thủ công và dọn dẹp đã được viết và kiểm cú pháp; **chưa chạy trên HA thật** tại thời điểm viết mục này.
- Gói C: **chưa có bằng chứng Level B**. Chạy workflow thủ công trên runner GitHub tiêu chuẩn là bước tiếp theo, sau khi PR được merge để workflow có mặt trên nhánh mặc định.
- Còn thiếu: kiểm thử backend đầy đủ trong lab (REST → ControlService → PostgreSQL → HomeAssistantGateway → WebSocket); xác minh thực tế cấu hình proxy không có `X-Forwarded-*`; bảng tương thích 8 domain theo kết quả chạy thật.
- Level C, M-07-1, M-08, M-09: chờ bằng chứng riêng.

## 16. Câu hỏi học tập và bài tập thực hành

1. Vì sao một lần `call_service` thành công nhưng không có báo cáo vẫn không được coi là đã bật đèn? Trả lời bằng khái niệm ACK và bằng chứng vật lý.
2. Vì sao `MockHA` không được ghi là Level B dù nó nói đúng giao thức?
3. Bài tập: chạy `python -m pytest tests/integration/test_s2_10_approver_authority_ha.py -q` và đổi `remove` thành không làm gì; quan sát kết quả và giải thích vì sao ca đầu phải thất bại.
4. Bài tập: đọc `run_lab.sh` và liệt kê từng cổng từ chối; thêm một ca tương ứng vào kế hoạch.
5. Thực hành (khi có lab): chạy B-06-2 với token sai và ghi mã lỗi cố định, không ghi token.

## 17. Tham chiếu

- Kế hoạch Level B gốc: `docs/08_quality_assurance/S2-06_HA_LEVEL_B_LAB_PLAN.md`.
- Ánh xạ: `docs/07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md`; dispatch: `S2-08_HA_DISPATCH_VERIFICATION.md`; phục hồi: `S2-09_HA_RECONNECT_RECOVERY.md`.
- Tài liệu chính thức HA: https://developers.home-assistant.io/docs/api/websocket/

## 18. Kết quả Level B trên Home Assistant thật (2026-12-08)

> Đây là kiểm thử với **Home Assistant thật** (phiên bản ghim `2026.12.0`) và **thực thể demo** của Home Assistant. Không phải thiết bị vật lý. Không có thiết bị trong nhà nào được kết nối.

### 18.1 Tóm tắt

| Hạng mục | Kết quả |
|---|---|
| Kết nối Home Assistant thật qua WSS, CA của lab | Đạt |
| Xác thực bằng token không phải admin; token sai bị từ chối | Đạt |
| Khám phá thực thể và snapshot READY | Đạt |
| Lệnh bật/tắt tới đèn demo, trạng thái xác minh theo tương quan | Đạt (cả hai đường: gateway và REST → backend) |
| Lệnh tới thực thể không tồn tại: không bao giờ được xác minh | Đạt (gateway degraded, lệnh bị từ chối) |
| Khởi động lại Home Assistant: gateway tự phục hồi | Đạt **sau khi sửa lỗi** (xem 18.2) |
| Kết nối lại trong cùng tiến trình sau `homeassistant.restart` | Đạt (cùng một gateway, không khởi tạo lại) |
| Thực thể `unavailable`: gateway DEGRADED, thiết bị OFFLINE, lệnh bị từ chối, không có giá trị | Đạt (thiết kế DEGRADED: thực thể hỏng bị loại, thực thể khác vẫn dùng được) |
| Simulator | Không đổi; test đơn vị và tích hợp: 1160 passed (không PostgreSQL) |

Bằng chứng: [test-results.txt](evidence/ha-level-b-2026-12-08/test-results.txt), [restart-defect-before-after.txt](evidence/ha-level-b-2026-12-08/restart-defect-before-after.txt).

### 18.2 Lỗi phát hiện và đã sửa

```mermaid
sequenceDiagram
    participant HA as Home Assistant (restart)
    participant P as TLS proxy
    participant G as Gateway (trước sửa)
    participant G2 as Gateway (sau sửa)
    HA-->>P: đang khởi động
    P-->>G: HTTP 502 (khoảng 2 s)
    Note over G: 502 bị coi là PROTOCOL_ERROR
    G->>G: 3 lần liên tiếp
    Note over G: PROTOCOL_INCOMPATIBLE, fatal: dừng vĩnh viễn
    P-->>G2: HTTP 502 (khoảng 2 s)
    Note over G2: 5xx là NETWORK_UNAVAILABLE, thử lại
    HA-->>G2: kết nối bình thường
    Note over G2: READY, không cần can thiệp
```

- **Triệu chứng:** sau khi khởi động lại HA, backend không bao giờ trở lại READY; lệnh bị từ chối.
- **Nguyên nhân gốc (đã xác minh bằng mã và probe):** `InvalidStatus` là lớp con của `InvalidHandshake`, nên lỗi HTTP 5xx tạm thời bị phân loại là lỗi giao thức. Ba lần liên tiếp kích hoạt `PROTOCOL_INCOMPATIBLE` (fatal).
- **Sửa:** `src/smarthome/gateway/ha/client.py`, HTTP 5xx → `NETWORK_UNAVAILABLE` (thử lại, không fatal, không đếm vào ngưỡng giao thức). Lỗi 4xx vẫn là lỗi giao thức.
- **Hồi quy:** `test_transient_5xx_during_restart_is_retried_not_counted_as_protocol_error`.

### 18.3 Kiểm tra thực thể `unavailable` và kết nối lại trong tiến trình

- **Thực thể `unavailable` thật:** đèn template trong cấu hình lab có `availability: "{{ false }}"`. HA báo `unavailable` (đã kiểm bằng API trạng thái). Một đèn trả `unknown` không đủ: adapter đúng khi ánh xạ `unknown` thành "không biết", không phải "offline".
- **Hành vi DEGRADED là thiết kế:** khi một thực thể cấu hình không dùng được, gateway chuyển DEGRADED nhưng vẫn phục vụ các thực thể khác (`gateway.py`). Test ban đầu kỳ vọng READY là sai; đã sửa để kỳ vọng DEGRADED.
- **Kết nối lại trong tiến trình:** test gọi `homeassistant.restart` bằng **token admin chỉ dùng trong lab** (xem 18.5), chờ gateway rời READY rồi trở lại READY trong cùng tiến trình, sau đó xác minh một lệnh mới.
- **Backoff sau khi HA hỏng:** trong một lần chạy, cấu hình template sai làm HA không khởi động được và backoff tăng. Backoff tối đa 60 giây (`RECONNECT_MAX_DELAY_S`), nên lệnh gửi ngay bị 409 là từ chối đúng. Test backend giờ chờ thiết bị ONLINE trước khi gửi lệnh.

### 18.4 Sửa công cụ lab trên Windows

Script `run_lab.sh` chạy dưới Git Bash gửi đường dẫn `/c/...` cho Docker CLI của Windows, Docker không mở được file. Đã thêm hàm chuyển sang đường dẫn Windows bằng `cygpath -m` (chỉ khi có `cygpath`, nên không ảnh hưởng runner Linux). Ngoài ra thêm giai đoạn `restart-ha`, chỉ khởi động lại container Home Assistant để kiểm tra phục hồi.

### 18.5 Cách chạy lại (máy Windows)

Chạy từ Git Bash ở thư mục gốc repository. Đặt `MSYS_NO_PATHCONV=1` để Git Bash không đổi đường dẫn tham số của Docker. Thư mục lab phải nằm ngoài repository và có tên bắt đầu bằng `shf-ha-level-b.`.

```bash
export SMARTHOME_LAB_OPT_IN=1
export SMARTHOME_LAB_ROOT=/c/Users/<you>/AppData/Local/Temp/shf-ha-level-b.<tên-tùy-ý>
mkdir -p "$SMARTHOME_LAB_ROOT"
S=lab/ha-level-b/scripts/run_lab.sh
MSYS_NO_PATHCONV=1 sh $S init
MSYS_NO_PATHCONV=1 SMARTHOME_LAB_SECRETS_DIR="$SMARTHOME_LAB_ROOT/secrets" sh -c 'mkdir -p "$SMARTHOME_LAB_SECRETS_DIR" && sh lab/ha-level-b/scripts/gen_lab_ca.sh'
MSYS_NO_PATHCONV=1 sh $S up
MSYS_NO_PATHCONV=1 sh $S bootstrap
MSYS_NO_PATHCONV=1 sh $S seed
MSYS_NO_PATHCONV=1 sh $S backend
MSYS_NO_PATHCONV=1 sh $S test          # 8 passed
MSYS_NO_PATHCONV=1 sh $S restart-ha    # khởi động lại HA, chờ trả lời
MSYS_NO_PATHCONV=1 sh $S test          # kiểm phục hồi
MSYS_NO_PATHCONV=1 sh $S down
MSYS_NO_PATHCONV=1 sh $S purge         # xóa thư mục lab, mật khẩu và token tạm
```

Lần đầu, Docker có thể lỗi khi kéo image (EOF từ CDN). Chạy `docker pull` từng image ghim trong `images.env` rồi thử lại.

### 18.6 Giới hạn

- **Không phải CI:** các lần chạy này trên máy Windows cục bộ. Workflow thủ công trên runner GitHub chưa chạy, nên tiêu chí "Gói C" của S2-10 chưa đóng.
- **Thực thể demo, không phải thiết bị vật lý.** Không kiểm bất kỳ thiết bị Zigbee, Wi-Fi hay Matter nào.
- **Token admin trong lab:** bootstrap cấp thêm một token admin (`ha-admin-token`, mode 0600) để test gọi `homeassistant.restart`. Backend không bao giờ nhận token này; nó được truyền chỉ cho container test và bị xóa cùng thư mục lab. Đây là đặc quyền thêm, chỉ tồn tại trong lab tạm.
- **Thực thể `unavailable` là thực thể template tổng hợp** trong cấu hình lab, không phải thiết bị thật.
- **Test PostgreSQL và các test khác chạy trên CI:** máy này không có `SMARTHOME_TEST_DATABASE_URL` riêng cho test.

