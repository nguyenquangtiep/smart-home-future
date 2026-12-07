# S2-10: Tích hợp đầu-cuối và xác minh Home Assistant (Level A đã củng cố, Level B bị chặn)

> **Trạng thái: PARTIAL.** Gói A (củng cố Level A) đã thực hiện. Gói B (gói lab tái lập được) đã có mã và script, nhưng **chưa chạy**. Gói C (Level B trên HA thật) **BLOCKED**: máy hiện tại không có Docker daemon, và chưa có môi trường lab được ủy quyền. Không tuyên bố Level B, không tuyên bố hoàn thành Definition of Done của S2-10.
>
> Nhánh: `feat/s2-10-integration-ha-lab`, từ `main` `56607f2` (PR #16 đã merge; CI main sau merge `47797198795` thành công: 1283 passed, Evaluation 7/7, Mermaid 103/103, Docker đạt).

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

**Phiên bản và digest đã xác minh (ngày 2026-12-07).** Nguồn: GitHub API cho bản phát hành stable mới nhất của `home-assistant/core` (`2026.12.0`, phát hành 2026-12-02, không phải prerelease) và header `Docker-Content-Digest` của registry. Các giá trị nằm trong `lab/ha-level-b/images.env`:

| Thành phần | Tham chiếu | Ghi chú |
|---|---|---|
| Home Assistant | `ghcr.io/home-assistant/home-assistant@sha256:c9919da0…f6b6` | HA `2026.12.0` |
| TLS proxy | `docker.io/library/caddy@sha256:003a9780…36f0` | nhãn `caddy:2-alpine` |
| Image chạy kiểm thử | `docker.io/library/python@sha256:5b5fe805…6016` | nhãn `python:3.12-slim` |

Digest là chỉ mục đa nền tảng; nền tảng cụ thể được chọn khi kéo image. Chưa kéo image lên máy nào, nên chưa có bằng chứng khởi động.

**Topology (đã kiểm bằng `docker compose config`, không cần daemon):**

```mermaid
flowchart LR
  subgraph lab["lab: internal, 172.31.250.0/24, không có route ra ngoài"]
    PX["tls-proxy 172.31.250.10<br/>alias ha.lab.test, TLS 443"]
    HA["homeassistant 172.31.250.20<br/>/config = runtime ngoài repo, đọc-ghi"]
    RN["lab-runner<br/>repo mount chỉ đọc, CA lab chỉ đọc"]
    PX -->|HTTP 8123| HA
    RN -->|WSS ha.lab.test| PX
  end
  H["Máy chủ lab<br/>không publish cổng nào"] -. không truy cập .- lab
```

Thay đổi so với bản trước: (1) `/config` của HA nay đọc-ghi trong thư mục runtime dùng một lần, nằm ngoài repository; (2) không còn cổng publish trên host, vì cổng publish trên mạng `internal` chưa được kiểm chứng; kiểm thử chạy trong container `lab-runner` nối vào cùng mạng; (3) subnet cố định `172.31.250.0/24` để chính sách endpoint của backend (`SMARTHOME_HA_ALLOWED_NETWORKS`) có thể liệt kê đúng dải này; (4) alias `ha.lab.test` cung cấp phân giải tên trong mạng, không sửa `hosts` của máy.

**Điểm cần người vận hành làm (không lưu trong repository):**

- Chọn "Trust X-Forwarded-For" và thêm `172.31.250.10` vào "Trusted proxies" trong **Settings > System > Network** của HA. Từ HA 2026.8, cấu hình HTTP nằm trong giao diện; khối `http:` trong YAML bị bỏ qua sau khi migrate (nguồn: trang tích hợp HTTP của Home Assistant). Nếu không làm, HA chặn yêu cầu từ proxy. Đây là bước chưa kiểm chứng trên HA thật.
- Tạo tài khoản owner ban đầu (bắt buộc của HA) và một tài khoản **không admin** cho kiểm thử; tạo long-lived token cho tài khoản không admin rồi `export SMARTHOME_HA_TOKEN=...` trong shell. Không ghi token vào file.
- Vì runtime bị xóa sau mỗi lần `purge`, quy trình onboarding phải lặp lại mỗi lần. Chưa có kịch bản tự động hóa onboarding; đây là một blocker.

**Lệnh tái lập (khi có môi trường được ủy quyền):**

1. `export SMARTHOME_LAB_OPT_IN=1 SMARTHOME_LAB_SECRETS_DIR=<thư mục ngoài repo>/secrets SMARTHOME_LAB_RUNTIME_DIR=<thư mục ngoài repo>/ha-runtime`
2. `sh lab/ha-level-b/scripts/gen_lab_ca.sh`: tạo CA lab và chứng chỉ cho `ha.lab.test`, khóa ở ngoài repo.
3. `sh lab/ha-level-b/scripts/run_lab.sh up`: kiểm tra opt-in, digest, thư mục ngoài repo và daemon; seed cấu hình demo; khởi động HA và proxy.
4. Thực hiện onboarding và cấu hình trusted proxy ở mục trên.
5. `export SMARTHOME_HA_TOKEN=...` rồi `sh lab/ha-level-b/scripts/run_lab.sh test`.
6. `sh lab/ha-level-b/scripts/run_lab.sh purge`: dừng container, xóa mạng, xóa runtime và TLS.

**Đã kiểm trong phiên này:** `sh -n` cho hai script; `run_lab.sh up` trả `BLOCKED` (exit 3) khi không có daemon; thư mục nằm trong repository bị từ chối (exit 2); `docker compose config` hợp lệ với các digest đã ghim; workflow thủ công `.github/workflows/ha-level-b.yml` parse được YAML và chỉ có trigger `workflow_dispatch`.

**Chưa làm:** chưa khởi động HA, chưa kéo image, chưa chạy `lab-runner`, chưa có kiểm thử backend đầy đủ (REST, ControlService, PostgreSQL, WebSocket) chạy trong lab; `lab/ha-level-b/test_ha_level_b_smoke.py` chỉ là bằng chứng giao thức trực tiếp tới HA, không phải tích hợp Smart Home Future.

**Đánh giá GitHub Actions:** repository hiện là PUBLIC (kiểm bằng `gh repo view`). Workflow được chuẩn bị ở chế độ thủ công, không chạy tự động. Chưa xác minh bảng giá và giới hạn runner của GitHub trên trang chính thức, nên chưa khẳng định chi phí; workflow chưa được dispatch.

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
- Gói B: đã chỉnh lại topology, digest đã ghim và đã kiểm cú pháp; chưa khởi động lab.
- Gói C: **BLOCKED**. Thiếu: (1) Docker daemon đang chạy trên máy được ủy quyền; (2) quy trình onboarding HA có tự động hóa hoặc người vận hành thực hiện; (3) kiểm chứng trusted proxy trong UI của HA 2026.12.0; (4) kiểm thử backend đầy đủ trong lab chưa được viết.
- Workflow thủ công `.github/workflows/ha-level-b.yml`: đã chuẩn bị, chưa chạy; bị chặn bởi bước onboarding ở trên.
- Bằng chứng CI của PR #17 trên `0e85ed3` (run `47799902342`, thành công): PostgreSQL bắt buộc 1287 passed; Evaluation 7/7; Mermaid 104/104; Ruff; Docker thành công.
- Bước tiếp theo: tự động hóa onboarding trong lab, viết kiểm thử backend đầy đủ, rồi chạy lab trên môi trường được ủy quyền.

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
