# Báo cáo chất lượng — Thiết kế và tổ chức tài liệu

> **Hiện hành S2-02 — 2026-12-04:** Projection và Event Hub có giới hạn đã có code và kiểm thử trên nhánh `feat/s2-02-realtime-event-hub`; xem phần S2-02 phía dưới. P0 vẫn 7/18.

## Kết quả S2-01 — 2026-12-04

**Rà soát sau PR #5:** bổ sung capture mọi view chịu ảnh hưởng của epoch/quality invalidation trong `_invalidate`; regression mới `test_gateway_epoch_invalidation_captures_every_affected_device`. Bộ evidence/execution/hardening/docs đạt **234 passed** (34 ca S2-01,41 regression điều khiển,159 tài liệu); Ruff đạt. Full PostgreSQL/CI của bản bổ sung phải kiểm riêng trước tích hợp; collection tăng566→567 do một regression, không đổi61 sơ đồ.

**Bằng chứng chốt bản sửa:** tại `50c9606c7160c1cf47bfd916c72ac108dcafdbdf`, [CI47361336836](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47361336836) đạt **567 passed** trong69,96 s với PostgreSQL bắt buộc, eval **7/7**, Mermaid **61/61**, Ruff và Docker smoke/cleanup. Baseline530→567 do34 unit mới,1 integration preload và2 ca tài liệu. [PR #6](https://github.com/nguyenquangtiep/smart-home-future/pull/6) là nguồn kiểm HEAD cuối; commit báo cáo không thay production behavior.

Lần local bổ sung đã bắt đầu trước khi PostgreSQL55432 sẵn sàng, phát sinh lỗi fixture môi trường ở nhóm Argon2; lần gọi nhóm riêng thiếu env cũng có5 skip và không được tính đạt. Đã khởi động đúng PostgreSQL loopback/cổng riêng và gọi lại nhóm với `SMARTHOME_REQUIRE_POSTGRES=1`; full CI567 không skip là bằng chứng hồi quy bắt buộc cho bản sửa. Không che lỗi môi trường bằng bỏ test hoặc thay assertion.

Baseline main `83f1cc5c9995d6597d3e28297a369ed775225679`; nhánh `feat/s2-01-evidence-event-contracts`. Kiểm cục bộ bằng Python 3.12.6, PostgreSQL 18.3 loopback 55432 riêng, `SMARTHOME_REQUIRE_POSTGRES=1`:

| Quality gate | Kết quả thực tế |
|---|---|
| Full pytest, PostgreSQL bắt buộc | **564 passed**, không failed/skip, 293,51 s ở lần chạy sau sửa lỗi UTC và fixture deadline |
| Review lại capture trước await và equal-time | **74 passed** nhóm S2-01/execution/hardening; 33 ca S2-01 đạt sau rà soát boundary |
| Biên equal-time invalidation | **33 passed** bộ S2-01 sau bổ sung offline/freshness cùng timestamp; full trước đó có 31 ca S2-01 |
| Strict/evidence + documentation | **190 passed**: 31 ca S2-01 và 159 ca tài liệu |
| Ruff lint / format | Đạt, 168 file được kiểm formatter |
| Evaluation | **7/7**; vẫn là agent mẫu, không benchmark AI mới |
| Mermaid render thật | **61/61** qua Mermaid CLI/Chromium, bao gồm docs và reports |
| Links/anchors/SVG/manifest | 159 ca tài liệu đạt; giữ 6 SVG và 51 bản ghi migration |
| Git diff check | Đạt; không thêm SQL migration, dependency hoặc thay Docker/CI |
| CI PostgreSQL 16 / Docker | **566 passed**, eval **7/7**, Mermaid **61/61**, lint/format và Docker smoke/cleanup đạt tại `002491b0ae3c41f41052a9649fc36bbe151dbbf4`: [CI thành công](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47357996362) |
| M-07-1/M-08/M-09, HA B/C | PENDING VERIFICATION / PENDING HARDWARE; không có thử vật lý hoặc benchmark mới |

530→564: thêm 31 ca parametrized unit evidence/event, 1 integration preload memory/PG và 2 ca discovery cho tài liệu mới. 58→61 Mermaid do ba sequence diagram S2-01. Không giảm coverage hoặc loại bỏ test. Fixture dispatch timeout được đặt 0,1 s để vẫn kiểm timeout tuyệt đối trong ngân sách chờ cũ; không đổi assertion.

Sau lượt full cục bộ bổ sung 2 ca equal-time, CI đã chạy **566 passed** trong 86,53 s. Tổng tăng 36 ca so baseline 530. `event_capture_generation` là contract báo mất tính nhất quán cho S2-02, chưa phải cơ chế tự phục hồi stream đã triển khai. Commit chốt tiếp theo chỉ chuẩn hóa lấy một mẫu monotonic cho start/deadline và cập nhật tài liệu; required CI đúng HEAD cuối được kiểm tại [PR #5](https://github.com/nguyenquangtiep/smart-home-future/pull/5), không dùng kết quả SHA cũ thay check mới.

Lần full đầu có 4 lỗi (timezone PG và ngân sách fixture), đã sửa và chạy lại đạt. Rà soát tiếp chuyển capture về sát mutation trước await, thêm generation để S2-02 nhận biết capture thất bại. Test dùng fake clock/Event, không tăng sleep để né race. [Hồ sơ thực thi](../../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) dẫn tên test, nguồn dữ liệu và giới hạn từng AC. Các AC tổng hợp vẫn PARTIAL, không nhận toàn P0-08/09.

Các phần bên dưới là bằng chứng lịch sử trước S2-01, giữ nguyên để truy vết; không dùng các câu “production chưa bắt đầu” lịch sử làm trạng thái hiện hành.

## Kết quả migration thực tế — 2026-12-04

CI migration tại commit2a4398c đã **SUCCESS**: [push](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47341917910) và [PR4](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47342099551), cả checks và docker. Các lần cập nhật báo cáo sau đó được kiểm tại HEAD của [PR4](https://github.com/nguyenquangtiep/smart-home-future/pull/4); không dùng CI commit cũ thay cho required checks mới. Không dùng quyền admin để bỏ bảo vệ nhánh.

Baseline main31f23cb (PR3 đã merge, CI main47339416574 success). Python3.12.6, PostgreSQL18.3 thử nghiệm riêng tại loopback55432, SMARTHOME_REQUIRE_POSTGRES=1: **530 passed,0 failed,0 skipped**,264,21 s. Ruff check/format đạt (160 file), eval **7/7**, test tài liệu **157/157**, Mermaid CLI11.17.1/Chromium render thật **58/58**, diff check đạt.

Baseline468→530: thêm30 Markdown vào discovery tạo60 ca link/Mermaid; thêm2 regression manifest/discovery. Mermaid56→58 do walkthrough và learning guide. Coverage giữ mọi tài liệu cũ, mở rộng AGENTS và reports, SVG tìm đệ quy; không loại tài liệu lỗi để đạt test. Manifest51 records gồm45 Markdown gốc và6 SVG;49 lượt di chuyển,2 file root giữ vị trí. Không có source production, dependency, SQL migration, Docker/config runtime hoặc CI workflow thay đổi; chỉ script renderer và test tài liệu mở rộng discovery.

Các số này không chứng minh tính năng Sprint2 hoặc phần cứng. M-07-1/M-08/M-09 giữ pending. Docker daemon local không chạy; build/runtime/cleanup do required CI của PR thực hiện. Trạng thái CI đúng SHA xem PR migration, không dùng CI main làm bằng chứng nhánh. Báo cáo là ảnh chụp trước tích hợp, không live monitoring.

> **Tóm tắt.** R1–R5 resolved ở thiết kế; D1–D7 approved; production chưa bắt đầu. 2A/2B/2C/2D đều NOT IMPLEMENTED. Baseline tham chiếu: `763aa558,085cdd5,31f23cb`. Đây là tổng hợp từ bằng chứng repository, không dựng hồ sơ phê duyệt còn thiếu.

Nguồn: [nhật ký](../../docs/01_project_management/IMPLEMENTATION_LOG.md), [nghiệm thu Sprint1](../../docs/08_quality_assurance/SPRINT1_ACCEPTANCE.md), [review Sprint2](../../docs/03_architecture/SPRINT2_DESIGN_REVIEW.md), [kế hoạch](../../docs/01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md). Hồ sơ riêng từng task không có trong nguồn được coi là chưa có thông tin, không suy diễn hoàn tất.

PM điều phối scope; Architecture sở hữu contract; Backend thực hiện nền; QA kiểm test; Security review quyền/evidence; DevOps kiểm CI/Docker; IoT thiết kế HA nhưng chưa physical validation. Frontend/AI nâng cao OUT OF SCOPE ở lượt tổ chức, không tạo báo cáo triển khai giả. Đầu ra là tài liệu và evidence liên kết; dữ liệu đi theo REST→control→gateway, còn lượt migration chỉ thay đường dẫn tài liệu. Lỗi link do relocation được sửa tương đối và kiểm toàn cây; không đổi production để vượt test.

Giới hạn: chưa đo máy đích, chưa kiểm HA/thiết bị thật; các đề xuất của AI không phải human approval. Bước tiếp theo theo [status](../PROJECT_STATUS.md). Báo cáo cuối migration/test/CI được bổ sung khi có kết quả thực, không lấy số baseline làm kết quả mới.

## Kết quả kiểm thử S2-02 — 2026-12-04

| Kiểm tra | Môi trường | Kết quả thật |
|---|---|---|
| Full pytest, PostgreSQL bắt buộc | CI ubuntu, PostgreSQL 16, `SMARTHOME_REQUIRE_POSTGRES=1`, commit `6ecfd24` | **618 passed** trong 93,72 s ([run 47375112194](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47375112194)) |
| Pytest cục bộ | Windows, Python 3.12.6, không có thông tin đăng nhập PostgreSQL cục bộ | 481 passed, 137 skipped (chỉ ca PostgreSQL); không coi là thay CI |
| Ruff check / format | Cục bộ và CI | Đạt |
| Eval | CI | 7/7 |
| Mermaid render thật | CI, mermaid-cli 11.17.1 | 61/61 trên commit code; commit tài liệu thêm 4 sơ đồ, kiểm tại PR |
| Docker build/smoke | CI job `docker` | Đạt |

Baseline 567 → 618: thêm 51 ca S2-02 (33 unit hub với nguồn runtime giả, 15 unit với ControlService thật và simulator, 3 integration startup trong đó 2 cần PostgreSQL). Commit tài liệu thêm một file Markdown nên dự kiến thêm 2 ca kiểm tài liệu; số thật được ghi ở PR. Không xóa, không nới assertion của test cũ.

Lỗi gặp trong quá trình: 3 ca service ban đầu thất bại do fixture (đồng hồ UTC cố định, kỳ vọng TTL sai, `submit` hợp lệ ném `StoreUnavailableError` khi lưu trước tác động lỗi) — sửa test theo đúng hợp đồng S2-01, không đổi production. Một lỗi production thật được phát hiện qua rà soát: nhà `REBUILD_FAILED` không được scheduler thử lại; đã sửa và có assertion hồi quy trong `test_rebuild_failure_fails_closed_until_runtime_can_be_read`.

Trần hàng đợi và quota được chứng minh bằng test xác định; điều này **không** chứng minh độ trễ LAN ≤ 500 ms, độ trễ event loop hay mức RAM. M-08-1/2/3, M-07-1 và M-09 vẫn pending. Các AC-08 liên quan vẫn PARTIAL.

## Kết quả kiểm thử F4–F6 và S2-03 — 2026-12-06

Baseline: main `73d672a` (PR #7 đã merge; [CI main 47377149827](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47377149827) thành công: 620 passed với PostgreSQL bắt buộc, eval 7/7, Mermaid 65/65, Docker). Số dưới đây là lần chạy thật trên nhánh `feat/s2-03-websocket-security`; kết quả CI của PR được ghi ở PR, không suy ra từ số cục bộ.

| Kiểm tra | Môi trường | Kết quả thật |
|---|---|---|
| Full pytest, PostgreSQL bắt buộc | Windows, Python 3.12.6, PostgreSQL 18 tạm (initdb cục bộ, cổng 55432), `SMARTHOME_REQUIRE_POSTGRES=1`, toàn bộ thay đổi code | **712 passed, 0 skipped trong 382,83 s; 1 cảnh báo `UvicornDeprecationWarning` của triển khai `websockets` cũ (được test cố ý)** |
| Full pytest sau commit nền F4–F6 | Như trên, commit `7312605` | 643 passed, 0 skipped |
| Pytest cục bộ không PostgreSQL | Như trên, không DSN | 556 passed, 156 skipped (chỉ ca PostgreSQL); không coi là thay CI |
| Nhóm S2-03 | unit 35, socket thật 16 (uvicorn `websockets` và `websockets-sansio`), PostgreSQL 16 | Đạt |
| Nhóm F4–F6 | unit 17, contract memory + PostgreSQL 6 | Đạt |
| Ruff check / format | Cục bộ | Đạt |
| Eval | Cục bộ | 7/7 |
| Kiểm tài liệu (link, anchor, Mermaid typed) | `tests/unit/test_docs.py` | Đạt |
| Mermaid render thật | Cục bộ, mermaid-cli 11.17.1 | 69/69 (65 cũ + 4 sơ đồ hồ sơ S2-03) |
| `git diff --check` | Cục bộ | Sạch |

Tăng 620 → 643 (commit nền): 17 unit F4–F6 + 6 contract memory/PostgreSQL. Tăng tiếp: 35 + 16 + 16 ca S2-03 và 2 ca kiểm tài liệu cho file hồ sơ mới. Hai test S2-02 được **siết** theo hành vi đã sửa, không nới: `test_snapshot_count_limit_refuses_attach_without_truncation` nay kỳ vọng `PROJECTION_CAPACITY` (chặn ngay lúc thay đổi); `test_storage_degraded_alert_is_deduplicated_and_resolved` nay kỳ vọng cảnh báo **còn** sau khi lệnh B lưu được, chỉ hết sau đối soát A. Ba bộ store giả trong test cũ được thêm tham số `expected` vào chữ ký `save`.

Lỗi gặp trong quá trình: (1) tái hiện F4 trên `73d672a` bằng script cố định cho thấy audit có cả `command.expired` và `confirmation.approved` và thiết bị vẫn nhận lệnh — đây là bằng chứng lỗi trước khi sửa; (2) guard bị rò nếu tạo coroutine ghi ném lỗi — sửa bằng `try/except` giải phóng guard; (3) một test quá tải giả định thứ tự duyệt `set` — sửa assertion để không phụ thuộc thứ tự (đúng một kiểm được nhận, một bị từ chối), không nới điều kiện; (4) log `smarthome.*` không lan sang root nên `caplog` không thấy — test gắn handler trực tiếp.

Bằng chứng WebSocket là fixture (route test cô lập, socket thật cho bắt tay). Không chứng minh thời điểm đóng socket sau accept, ping/pong, send timeout hay trễ ≤ 30 s dưới tải. M-07-1, M-08-1/2/3, M-09 vẫn **PENDING VERIFICATION**. AC-08-7/8/11 vẫn PARTIAL.

## Kết quả kiểm thử F8–F11 và S2-04 — 2026-12-06

Baseline: main `67dea62` ([PR #8](https://github.com/nguyenquangtiep/smart-home-future/pull/8) đã merge; [CI main 47610782417](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47610782417) thành công: 712 passed với PostgreSQL bắt buộc, eval 7/7, Mermaid 69/69, Docker). Số dưới đây là lần chạy thật trên nhánh `feat/s2-04-websocket-delivery`; kết quả CI của PR được ghi ở PR.

| Kiểm tra | Môi trường | Kết quả thật |
|---|---|---|
| Full pytest, PostgreSQL bắt buộc | Windows, Python 3.12.6, PostgreSQL 18 tạm (cổng 55432), `SMARTHOME_REQUIRE_POSTGRES=1`, toàn bộ code F8–F11 + S2-04 | **815 passed, 0 skipped trong 638,45 s; 1 cảnh báo** (`UvicornDeprecationWarning` của triển khai `websockets` cũ, do test S2-03 cố ý kiểm cả hai triển khai) |
| Pytest không PostgreSQL | Như trên, không DSN | 652 passed, 163 skipped (chỉ ca PostgreSQL) |
| Nhóm S2-04 | socket giả 17, uvicorn thật 23, PostgreSQL 6, cấu hình/harness 27 | Đạt; nhóm socket giả + uvicorn chạy lặp 5 lần đều 40/40 |
| Nhóm F8–F11 | unit 22 + 6, contract memory + PostgreSQL 2 | Đạt |
| Ruff check / format | Cục bộ | Đạt |
| Eval | Cục bộ | 7/7 |
| Kiểm tài liệu | `tests/unit/test_docs.py` | 165 passed |
| Mermaid render thật | Cục bộ, mermaid-cli | 75/75 (69 cũ + 5 sơ đồ hồ sơ S2-04 + 1 sơ đồ ARCHITECTURE) |
| Docker build | Máy dev không có Docker daemon | **Không chạy cục bộ**; dựa vào job CI `docker` |
| `git diff --check` | Cục bộ | Sạch |
| Thăm dò trễ cục bộ (không phải M-08) | `scripts/measure_stream_latency.py`, 2 kết nối, 200 report ở 20/s, cùng máy | p50 ≈ 1,6–1,9 ms, p95 ≈ 3,3–4,7 ms, p99 ≈ 5–18 ms, max ≈ 265–278 ms (3 lần chạy) |

Tăng 712 → 815: 28 ca F8–F11 (unit) + 2 ca contract F11 (memory và PostgreSQL), 73 ca S2-04. Lần chạy này trước khi có hồ sơ S2-04; hồ sơ mới thêm 2 ca kiểm tài liệu, nên CI của PR dự kiến 817; một assertion S2-03 được **cập nhật đúng hợp đồng mới**: `AUTHENTICATED_WS_ROUTES` nay là đúng một route stream thay vì rỗng. Các helper test dựng `WsAuthorization` thủ công đặt `adopted = True` vì F9 dọn authorization không được route nhận; không nới assertion nào.

Lỗi gặp trong quá trình: (1) tái hiện trên baseline — F11 cho DISPATCHED khi người duyệt bị hạ quyền, F8 bắt tay thành công dù đã thu hồi, F10 hồi sinh lease; (2) test tràn queue ban đầu gán sink sai thuộc tính nên đo nhầm `SEND_TIMEOUT` — sửa test dùng `control.events`; (3) test PostgreSQL chờ close frame trong khi còn `device.view` xếp trước — test đọc bỏ frame dữ liệu tới close; (4) script đo dùng `time.monotonic` có độ phân giải ~16 ms trên Windows — đổi sang `time.perf_counter`; (5) một ca Mermaid có dấu `;` trong `Note` — sửa nội dung. (6) CI đầu tiên của PR #9 (run 47624344423, sự kiện `push`) lỗi 1/817 ở `test_f11_approver_still_owner_after_the_claim_dispatches_once`: test chờ bằng 5000 vòng `sleep(0)` trong khi simulator trả lời sau 10 ms thời gian thật, nên trên máy CI nhanh vòng chờ hết trước. Lần chạy `pull_request` cùng commit (run 47624367911) đạt. Đã sửa test sang chờ theo thời gian thực có hạn 5 s, giữ nguyên assertion; đây là lỗi test, không phải lỗi sản phẩm.

**Mức độ bằng chứng.** Uvicorn thật là loopback một máy với cấu hình production; không phải LAN, máy đích hay tải M-08. Mã 1001 do ứng dụng gửi chỉ có bằng chứng socket giả vì uvicorn đóng 1012 trước lifespan. M-07-1, M-08-1/2/3, M-09 vẫn **PENDING VERIFICATION**. AC-08-6/8/10 PARTIAL; các AC-08 còn lại "IMPLEMENTED — VERIFIED LOCALLY", chưa nghiệm thu.

**CI và tích hợp S2-04.** CI PR #9 sau sửa test: 817 passed trên cả hai run (47624801988, 47624807131), eval 7/7, Mermaid 75/75, Docker đạt. [PR #9](https://github.com/nguyenquangtiep/smart-home-future/pull/9) merge thành main `e907343`; [CI main 47625211403](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47625211403) thành công với 817 passed.

**Bản bổ sung nghiệm thu (nhánh `test/s2-04-acceptance-followups`).** Thêm 2 ca uvicorn thật (`safety.alert` `STORAGE_DEGRADED` đúng schema `SafetyEvent`, 10 chu kỳ connect/disconnect quay lại số task ban đầu) và assertion tắt máy < 5 s. Cục bộ: nhóm stream 42/42 chạy lặp 3 lần đều đạt; full không PostgreSQL 656 passed, 163 skipped. Kết quả CI ghi ở PR.

## Kết quả kiểm thử F12–F13 và S2-05 — 2026-12-06

Baseline: main `e7bfe45` ([PR #9](https://github.com/nguyenquangtiep/smart-home-future/pull/9) và [PR #10](https://github.com/nguyenquangtiep/smart-home-future/pull/10) đã merge; [CI main 47628150002](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47628150002) thành công: 819 passed với PostgreSQL bắt buộc, eval 7/7, Mermaid 75/75, Docker). Số dưới đây là lần chạy thật trên nhánh `feat/s2-05-gateway-lifecycle`; kết quả CI của PR được ghi ở PR.

| Kiểm tra | Môi trường | Kết quả thật |
|---|---|---|
| Full pytest, PostgreSQL bắt buộc | Windows, Python 3.12.6, PostgreSQL 18 tạm (cổng 55432), `SMARTHOME_REQUIRE_POSTGRES=1`, toàn bộ code và tài liệu S2-05 | **928 passed, 0 skipped trong 331,67 s; 1 cảnh báo** (`UvicornDeprecationWarning` cũ của test S2-03 cố ý kiểm triển khai `websockets` cũ) |
| Nhóm S2-05 | lifecycle unit 27, secret/endpoint 55, ứng dụng 16, PostgreSQL F13 4, startup PostgreSQL 5 (thay 1 ca cũ), hub 1 | Đạt |
| Ruff check / format | Cục bộ | Đạt |
| Eval | Cục bộ | 7/7 |
| Kiểm tài liệu | `tests/unit/test_docs.py` | 167 passed |
| Mermaid render thật | Cục bộ, mermaid-cli | 81/81 (75 cũ + 5 sơ đồ hồ sơ S2-05 + 1 sơ đồ ARCHITECTURE) |
| Docker build | Máy dev không có Docker daemon | **Không chạy cục bộ**; dựa vào job CI `docker` |
| `git diff --check` | Cục bộ | Sạch |

Tăng 819 → 928 (+109): 27 + 55 + 16 + 4 ca mới, startup +4 (5 ca thay `test_unimplemented_gateway_kind_refuses_startup`, vì hành vi đúng nay là kiểm cấu hình HA rồi fail-closed `ADAPTER_NOT_IMPLEMENTED`), hub +1, kiểm tài liệu +2 cho hồ sơ mới. Hai assertion cũ được **cập nhật theo hợp đồng mới, không nới**: test cảnh báo ngoài của hub đổi ví dụ từ `GATEWAY_OFFLINE` sang `COMMAND_UNVERIFIED` vì `GATEWAY_OFFLINE` nay là cảnh báo dẫn xuất từ runtime (S205-T7), có test riêng chứng minh nó được dựng lại khi reset.

Tái hiện trên code cũ (đã khôi phục sau đó): F12 — mở ConfigStore lỗi làm CommandStore không được đóng (1 ca bước lỗi thất bại); F13 — 3/4 ca PostgreSQL thất bại (gọi sau `close` âm thầm mở kết nối mới, `close` không chờ câu lệnh đang chạy, worker treo không tự đóng kết nối).

Lỗi gặp trong quá trình: (1) `GatewayConnection.kind` là Literal nên gateway giả dùng kind `home_assistant`, kind lạ dựng bằng `model_construct`; (2) `EventHub` kiểm luồng sở hữu, test ứng dụng gọi qua `client.portal.call`; (3) snapshot cũng chứa `DEVICE_UNAVAILABLE`/`COMMAND_UNVERIFIED` hợp lệ nên assertion kiểm chứa `GATEWAY_OFFLINE` thay vì chỉ có nó; (4) gateway HA tắt: policy trả `DEVICE_OFFLINE` trước `GATEWAY_UNAVAILABLE` — assertion theo hành vi thật, có chú thích; (5) lần full đầu 925 passed, 1 failed ở kiểm khám phá tài liệu vì hồ sơ S2-05 được tạo trong lúc suite đang chạy; lần chạy lại trên trạng thái cuối đạt 928/928.

**Mức độ bằng chứng.** Level A: chính sách cấu hình, gateway giả, simulator, PostgreSQL thật. Không có HA thật, mạng thật hay thiết bị. AC-09-1/2/9/10/11 PARTIAL — A; AC-08-6/8 PARTIAL; M-07-1, M-08-1/2/3, M-09, HA Level B/C vẫn **PENDING**.

## Kết quả kiểm thử F14–F16 và S2-06 — 2026-12-06

| Kiểm tra | Môi trường | Kết quả |
|---|---|---|
| Full pytest không PostgreSQL | Windows, Python 3.12.6, websockets 17.4, code S2-06 | **829 passed, 173 skipped** (các ca bỏ qua đều cần PostgreSQL) |
| Full pytest, PostgreSQL bắt buộc | [CI nhánh 47657249824](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47657249824) trên commit code `4fcbda5`, Ubuntu, PostgreSQL CI | **1002 passed** |
| Full pytest PostgreSQL cục bộ | — | **Không chạy**: server PostgreSQL tạm bị hệ điều hành dừng do thiếu bộ nhớ; dựa vào CI bắt buộc |
| Nhóm S2-06 lặp 5 lần | `test_s2_ha_client.py` + `test_s2_ha_protocol.py` | 72/72 mỗi lần |
| Nhóm S2-06 | protocol unit 20, F14–F16 19, socket thật 33, startup PostgreSQL 3 (thay 1 ca cũ), security factory 1 (thay 1 ca cũ) | Đạt |
| Ruff check / format | Cục bộ | Đạt |
| Eval | Cục bộ | 7/7 |
| Kiểm tài liệu (`test_docs.py`) | Cục bộ | Đạt |
| Mermaid render thật | Cục bộ, mermaid-cli | 89/89 (81 cũ + 6 sơ đồ hồ sơ S2-06 + 1 ARCHITECTURE + 1 SYSTEM_WALKTHROUGH) |

Lỗi gặp và sửa trong lúc làm: test ứng dụng đặt `dispatch_timeout_s` thấp làm ràng buộc service ≤ dispatch từ chối mặc định 2,5 s → chỉ từ chối khi đặt rõ, mặc định lấy min (S206-T8). Bằng chứng là **Level A** (server giả loopback, chứng chỉ tổng hợp); không có Level B/C. Kết quả CI của PR và main sau merge ghi ở PR.

## Kết quả kiểm thử F17–F20 và S2-07 — 2026-12-06

| Kiểm tra | Môi trường | Kết quả |
|---|---|---|
| Full pytest không PostgreSQL | Windows, Python 3.12.6, websockets 17.4, code S2-07 | **970 passed, 173 skipped** (các ca bỏ qua đều cần PostgreSQL) |
| Full pytest, PostgreSQL bắt buộc | [CI nhánh 47667115424](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47667115424) trên commit `ff11fb5`, Ubuntu, PostgreSQL CI | **1141 passed** (1006 baseline + 135 test mới) |
| Full pytest PostgreSQL cục bộ | — | **Không chạy**: theo yêu cầu tránh khởi động PostgreSQL tạm trên máy đã từng thiếu bộ nhớ; dựa vào CI bắt buộc |
| Nhóm S2-06 + S2-07 lặp 6 lần | `test_s2_ha_mapping.py`, `test_s2_ha_sink.py`, `test_s2_ha_ledger_findings.py`, `test_s2_ha_mapping_e2e.py`, `test_s2_ha_client.py` | 168/168 mỗi lần (sau khi sửa test chập chờn) |
| Nhóm S2-07 | mapping 87, sink/ControlService 26, socket loopback 5, F17–F20 17 | Đạt |
| Ruff check / format | Cục bộ và CI | Đạt |
| Eval | Cục bộ và CI | 7/7 |
| Kiểm tài liệu (`test_docs.py`) | Cục bộ | 173/173 |
| Mermaid render thật | Cục bộ, mermaid-cli | 95/95 (89 cũ + 5 sơ đồ hồ sơ S2-07 + 1 ARCHITECTURE) |
| `git diff --check` | Cục bộ | Sạch (sau khi xóa dòng trống thừa cuối 6 file tài liệu) |
| Docker | CI | Đạt |

Lỗi gặp và sửa trong lúc làm:

1. **Test chập chờn** `test_live_change_reaches_control_service_as_a_trusted_observation` (lỗi 2/3 lần chạy lặp cục bộ): `last_updated` của sự kiện có thể trùng thời điểm nhận snapshot do đồng hồ Windows phân giải khoảng 15 ms, và `ControlService` cố ý bỏ giá trị không mới hơn mốc vô hiệu hóa epoch. Sửa test để sự kiện mới hơn rõ ràng (commit `bf6b09d`); quy tắc sản phẩm giữ nguyên.
2. **CI nhánh đầu tiên lỗi** ([run 47666817089](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47666817089), 1 failed / 1140 passed): `test_startup.py::test_valid_home_assistant_gateway_synchronizes_but_refuses_commands` kỳ vọng gateway HA `ready`, nhưng thiết bị demo trỏ entity `sim.*` mà server giả không có, nên theo S2-07 gateway đúng ra là `degraded`. Kỳ vọng `ready` đã lỗi thời; sửa thành `degraded` và kiểm thêm thiết bị thiếu entity là offline (commit `ff11fb5`). Ca này cần PostgreSQL nên máy local không chạy được.
3. Bốn kỳ vọng cũ về chuỗi frame và cách đọc `Reply` ở `test_s2_ha_client.py`/`test_s2_ha_protocol.py` được cập nhật vì có thêm request `get_config` (commit `c9310c4`).

Bằng chứng là **Level A** (fixture tổng hợp, server giả loopback, hồ sơ phạm vi test); không có Level B/C. Kết quả CI của PR và main sau merge ghi ở PR.

## Kết quả kiểm thử S2-08 và F21–F24 — 2026-12-07

**Môi trường.** Windows 11, Python 3.12, thư mục tạm `--basetemp` ngoài `%TEMP%` do lỗi quyền có sẵn trên máy. PostgreSQL không cấu hình cục bộ. Dữ liệu tổng hợp, server HA giả trên loopback, không kết nối thiết bị thật.

| Kiểm tra | Kết quả | Ghi chú |
|---|---|---|
| Suite đầy đủ (cục bộ) | 1035 passed, 173 skipped, 1 failed | Skip do không có PostgreSQL; lỗi `test_slow_client_is_cut_with_1013` cũng thất bại trên `main` không đổi (3/3) |
| `ruff check .` | Đạt | Đã sửa các import thừa trong file test mới |
| `ruff format --check .` | Đạt | 232 file |
| `run_eval.py` | 7/7 | |
| `tests/unit/test_docs.py` | 175 passed | Link, neo, khối Mermaid của mọi tài liệu |
| Mutation: tắt `requires_correlation` | Test `…never_success_on_home_assistant` thất bại | Đã khôi phục mã nguồn |
| PostgreSQL bắt buộc (CI) | 1209 passed, 0 failed, 0 skipped | [run 47739469195](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47739469195) trên PR #14, PostgreSQL 16 |
| Mermaid (CI) | 97/97 render | Cùng run |
| Docker smoke (CI) | Đạt | Cùng run |

**Test mới.** 64 ca: F21 (6), F22 và correlation (10), F23 (5), admission (18), payload và allowlist (16), vòng đời HA giả (9).

**Giới hạn.** Chưa có Level B/C; chưa có kiểm thử WebSocket trình duyệt; chưa có kiểm thử REST→PostgreSQL→HA riêng cho lệnh HA.

## Cập nhật S2-09 — 2026-12-07 (Level A hoàn tất)

Bằng chứng kiểm thử: `tests/integration/test_s2_09_e2e_ha.py` (5 ca socket thật và 2 ca TestClient), `tests/integration/test_s2_09_multi_gateway_ha.py` (4 ca, hai gateway HA độc lập), `tests/integration/test_s2_09_cross_home_ws.py` (cách ly nhà qua WebSocket xác thực), `tests/integration/test_s2_09_ha_regressions.py` (đồng thời, trùng khóa, lỗi ghi), `tests/unit/test_s2_09_profile_reload.py` (gồm ca audit nạp lại). Chạy lặp: ba bộ WebSocket và backpressure chạy 3 lần, mỗi lần 76 passed. Trạng thái: **Level A hoàn tất** trên HEAD `0ccc374` (PR #16, chờ merge), ngày 2026-12-07. CI bắt buộc run `47795008088`: thành công, 1283 passed, 0 skipped, Evaluation 7/7, Mermaid 103/103, Docker smoke đạt. Các commit chính trong phiên: `b43c982`, `9d028e3`, `de8d0ac`, `89b7768`, `1e03928`, `62654cb`, `4ed03b3`, `ea17e9b` (audit nạp lại và đa gateway), `0ccc374` (sửa fixture cách ly nhà). Hai run trước đó thất bại: lỗi xác thực payload (đã sửa) và fixture cách ly nhà (đã sửa); các run này không dùng làm bằng chứng cho HEAD. Giới hạn không chặn: không có trình duyệt thật (client WebSocket mạng là phạm vi Backend); không có trigger nạp lại trên Windows; lịch sử revision chỉ trong tiến trình; nguyên nhân slow-client 1013 trên Windows chưa xác định, chuyển S2-11; phân loại lỗi HA cần Mức B; Mức B, Mức C, M-07-1, M-08, M-09 chưa thực hiện; P0 giữ 7/18. Bước tiếp theo: merge PR #16 khi CI của HEAD cuối xanh; sau merge kiểm tra CI của main; S2-11 nhận điều tra tải slow-client và đo M-08; Mức B và C là bước sau, không thuộc S2-09.

## Cập nhật S2-10 — 2026-12-07 (PARTIAL)

Trạng thái: **PARTIAL** (ngày 2026-12-07). Nhánh `feat/s2-10-integration-ha-lab` từ `main` `56607f2`. Gói A (củng cố Level A, ca quyền người phê duyệt trong HA) đã thực hiện. Gói B (lab Level B tái lập được) có mã và script, chưa chạy. Gói C (Level B trên HA thật) **BLOCKED**: Docker daemon không chạy trên máy hiện tại và chưa có môi trường lab được ủy quyền. Level C chờ phần cứng. P0 giữ 7/18. Chi tiết: [S2-10](../../docs/08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md). Chạy cục bộ: `test_s2_10_approver_authority_ha.py` 2 ca (3/3 lần đạt). Gói lab: `lab/ha-level-b/` gồm compose, script cổng, CA lab, cấu hình demo, smoke test. Giới hạn: Level B, C, M-07-1, M-08, M-09 chưa thực hiện.
