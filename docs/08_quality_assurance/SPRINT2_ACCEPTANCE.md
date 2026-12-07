# Sprint 2 — Tiêu chí nghiệm thu và truy vết

> **Cập nhật S2-03 — 2026-12-06:** Đã triển khai cổng xác thực/cấp quyền WebSocket (`api/ws_security.py`): dispatch `HTTPConnection` default-deny, Origin/subprotocol, phiên và membership trước accept, lease 15/30 s đơn điệu, kiểm lại không touch, hook thu hồi sau commit, worker kiểm lại có trần. Đã sửa F4 (race xác nhận/hết hạn), F5 (trần projection), F6 (sức khỏe lưu trữ); F7 là hợp đồng cho S2-04. Chưa có route stream sản xuất/transport. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

> **Cập nhật S2-02 — 2026-12-04:** Đã triển khai projection theo nhà, Event Hub có giới hạn (attach nguyên tử, queue count/byte/in-flight, quota, reset stream khi mất capture, hydrate từ preload có giới hạn, stale timer, hết hạn xác nhận, vòng đời cảnh báo). Chưa có WebSocket route/auth (S2-03/04) hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending.

> **Cập nhật S2-01 — 2026-12-04:** Đã triển khai hợp đồng sự kiện bất biến, evidence gate, candidate/epoch/generation, capture sink và preload command có giới hạn. Chưa có hub, WebSocket endpoint hay HA networking. P0 vẫn **7/18**; M-07-1/M-08/M-09 pending. AGENTS.md là quy trình tự chủ hiện hành; các yêu cầu duyệt thủ công thường lệ trước đây chỉ còn giá trị lịch sử, không chặn công việc đã được giao.

> **Trạng thái hiện hành — 2026-12-04:** Giám đốc đã phê duyệt D1–D7 tại commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`; xem [hồ sơ phê duyệt chính thức](../03_architecture/SPRINT2_DESIGN_REVIEW.md). ADR 0007/0009 **Accepted**, ADR 0008 **Proposed**. Các mô tả đề xuất/chờ duyệt phía dưới được giữ như lịch sử trước phê duyệt; hồ sơ chính thức có hiệu lực ưu tiên về trạng thái. Phê duyệt thiết kế không thay cho nghiệm thu triển khai Sprint 2; P0 giữ **7/18**, M-07-1/M-08/M-09 vẫn pending. PR #4 đã tích hợp; triển khai trong phạm vi được giao theo AGENTS.md, không thêm gate duyệt thường lệ.

> **Tóm tắt.** Đây là kế hoạch kiểm chứng, không phải báo cáo tính năng đã đạt. Mọi AC được thiết kế nhưng chưa triển khai; hiệu năng và phần cứng chưa đo. A kiểm logic giao thức, B kiểm HA thật trong lab, C kiểm thiết bị vật lý; ba mức không thay thế nhau. P0-08/P0-09 chưa được nghiệm thu, tiến độ vẫn 7/18.

Ngày 2026-12-04. Tham chiếu: [LLD realtime](../03_architecture/lld/P0-08_REALTIME_WEBSOCKET.md), [LLD HA](../03_architecture/lld/P0-09_HOME_ASSISTANT.md), [kế hoạch S2](../01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md), [review](../03_architecture/SPRINT2_DESIGN_REVIEW.md). FR/NFR dùng ID hiện có ở [TRACEABILITY](../02_product_and_ba/TRACEABILITY.md). AC là tiêu chí hành vi; M là phép đo cần lưu môi trường và số liệu thô đã khử bí mật.

## 1. Quy tắc bằng chứng

`DESIGNED` nghĩa là có đặc tả; `NOT IMPLEMENTED` nghĩa là chưa có code; `PENDING VERIFICATION` là chưa đo/chạy; `PENDING HARDWARE` là thiếu môi trường vật lý. Bảng dưới ghi trạng thái **ban đầu**, không có dòng PASS. Khi triển khai, mỗi dòng bổ sung commit SHA, tên test **thực sự tồn tại**, lệnh, môi trường/version, kết quả dương/âm/biên và liên kết artifact. Các test tương lai chỉ ghi tên nhóm, không giả tạo đường dẫn test đã có.

Chạy thành công regression Sprint 1 không đóng AC Sprint 2. Mock không đóng B; HA demo không đóng C; CI không đóng benchmark máy đích. Không tự cộng 2 task P0 vì đã viết xong LLD.

## 2. AC-08 — WebSocket Realtime

| ID / yêu cầu / task | Hành vi mong đợi | Ca dương | Ca âm và biên | Cách kiểm | Bằng chứng cần lưu | Trạng thái đầu |
|---|---|---|---|---|---|---|
| AC-08-1 · FR-08 · S2-01/04 | Endpoint/subprotocol và đủ 4 type JSON v1 đúng schema; không field secret | Client hợp lệ nhận snapshot rồi device/command/alert | Version lạ, thiếu trường, bool làm seq, NaN, subprotocol thiếu, frame > giới hạn | Unit schema + WS integration | Fixture JSON và validator report, Uvicorn trace đã lọc | DESIGNED / NOT IMPLEMENTED |
| AC-08-2 · FR-08,NFR-04 · S2-02/04 | Snapshot đúng nhà, đủ thiết bị/active command/alert ở một cursor | Hai nhà có external_ref giống nhau vẫn độc lập | Home lạ, command/device của nhà B bị inject vào nhà A phải reject; không snapshot phân trang ngầm | Unit projection + integration PG | Diff snapshot với ControlService tại cursor, isolation assertions | DESIGNED / NOT IMPLEMENTED |
| AC-08-3 · FR-08 · S2-01/02/04 | Không mất event giữa snapshot và attach; queue có event > snapshot seq | Event trước attach ở snapshot, sau attach ở queue | Event trong lúc encode/send snapshot, overflow, mutable record đổi sau enqueue | Clock/barrier deterministic, concurrency integration | Danh sách seq và state cuối đối chiếu nguồn, overflow close | DESIGNED / NOT IMPLEMENTED |
| AC-08-4 · FR-02/03/08,NFR-03 · S2-01/04/08 | Publish đủ vòng đời và pending/stale/offline; desired không thay confirmed | requested→dispatching→dispatched→succeeded hoặc timeout; stale tự đổi | Report sớm trước ACK, bị reject, approval cancel/expire, recovery và best-effort save lỗi; không event "success" từ ack | Unit hook capture + control integration | Timeline revision và REST record, không alias mutable object | PARTIAL — Level A (S2-08, 2026-12-07): vòng đời DISPATCHING→DISPATCHED→SUCCEEDED/TIMED_OUT/FAILED kiểm tra với HA giả và ControlService (`test_s2_08_ha_dispatch.py`, `test_s2_08_evidence.py`). Chưa có PostgreSQL trong CI cục bộ, chưa có WebSocket trình duyệt; Level B chờ |
| AC-08-5 · FR-08 · S2-04/09 | Duplicate bỏ qua, gap dừng apply, reconnect thay snapshot và đối soát command ID | last+1 áp dụng, reconnect sau restart với stream_id mới | seq cũ, gap, sai home, khác stream giữa socket; command đã terminal khi offline không còn trong active snapshot | Client harness deterministic + reconnect integration | Cursor/cache assertions và GET command sau reconnect | DESIGNED / NOT IMPLEMENTED |
| AC-08-6 · FR-08,NFR-02 · S2-02/04/11 | Client chậm không chặn control/client khác; queue count/bytes không vượt trần | Client khỏe tiếp tục nhận khi client khác không đọc | Queue 129th event, byte overflow trước count, snapshot >1 MiB, send >2 s, quota vượt | Unit + load harness thật | Queue peaks, close1013, control latency, RSS/task counts | DESIGNED / NOT IMPLEMENTED |
| AC-08-7 · FR-07,NFR-04 · S2-03/04 | Cookie+Origin+membership bắt buộc; không dựa HTTP middleware | owner/member/guest đúng nhà đọc DTO tối thiểu | Không cookie, token revoked, user disabled, Origin thiếu/null/lạ/đa giá trị, khác nhà, dev identity ngoài local/test | PG auth + WS thật/TestClient | Role/home matrix và denial trước snapshot | DESIGNED / NOT IMPLEMENTED |
| AC-08-8 · FR-07,NFR-04 · S2-03/11 | Quyền mất/role đổi đóng4401 ≤30 s dưới loop khỏe; expiry đóng đúng deadline; không gia hạn idle bởi heartbeat | HTTP activity cập nhật idle được phản ánh ở revalidation | Logout, password revoke, CLI disable, membership remove/demote; DB timeout đóng1011, không gửi sau lease hết | Clock giả + PG thay đổi ngoài process + timed integration | Mốc commit thay quyền/last send/close; session last_seen không tăng từ server events | DESIGNED / NOT IMPLEMENTED |
| AC-08-9 · NFR-07 · S2-01/02/11 | Không secret/PII không cần thiết trong event/log; cùng projection được phép cả ba vai trò | JSON allowlist fields, reasons chỉ code | Sentinel token/CSRF/idempotency key/raw exception/HA user ID không xuất hiện; audit không lẫn stream | Unit serializer + captured log + diff scan | Báo cáo redaction không chứa chính secret thật | DESIGNED / NOT IMPLEMENTED |
| AC-08-10 · FR-08 · S2-02/04/09 | Disconnect/shutdown trả quota, không task/queue leak; heartbeat dọn peer chết | 10 chu kỳ connect/disconnect quay lại baseline task count | Peer chết không FIN, sender exception, auth fail sau attach, shutdown khi snapshot đang gửi | Uvicorn loopback + task accounting | Deadline shutdown≤5 s, registry=0, close1001/timeout trace | DESIGNED / NOT IMPLEMENTED |
| AC-08-11 · FR-03/04/07,NFR-03 · S2-03/04/10 | WS chỉ đọc; REST auth/CSRF/idempotency/error handling giữ nguyên | POST REST cùng key trả cùng command | JSON command trên WS bị đóng1008, frame binary/oversize, REST thiếu CSRF vẫn403, key khác payload409 | Regression API + WS integration | Gateway sent count=1 và auth/error matrix | PARTIAL — Simulator regression 1035 passed cục bộ (1 lỗi có sẵn trên main: `test_slow_client_is_cut_with_1013`); REST/WS với HA chưa kiểm; Level B chờ |

## 3. AC-09 — Home Assistant Integration

| ID / yêu cầu / task | Hành vi mong đợi | Ca dương | Ca âm và biên | Cách kiểm | Bằng chứng cần lưu | Trạng thái đầu |
|---|---|---|---|---|---|---|
| AC-09-1 · FR-01/06/09,NFR-04 · S2-01/05/07 | Device ID/gateway instance của dự án là chuẩn; HA schema chỉ ở adapter | Entity đổi ref nhưng ID/lịch sử/placement giữ khi cấu hình đổi có kiểm | Hai nhà cùng entity ref, report device foreign/unknown bị chặn trước StateStore, DB config không bị auto-write | A + PG config regression | Assertions source imports/scope/config version, migration hashes | DESIGNED / NOT IMPLEMENTED |
| AC-09-2 · FR-09 · S2-05/06/09 | Lifecycle đầy đủ, timeout/backoff bounded, auth failure không bão retry | Startup→READY, degraded→recover, stop ở mọi state | Thiếu secret/sai URL fail startup; mạng lỗi app degraded; auth_invalid startup fail hoặc runtime AUTH_FAILED; jitter toàn0 vẫn rate cap 6/phút | A clock giả + B mạng thật | Transition log mã hóa trạng thái không token, attempt/timing trace | DESIGNED / NOT IMPLEMENTED |
| AC-09-3 · FR-02/09 · S2-06/09 | Subscribe trước snapshot, merge watermark/tombstone, không mất khoảng cập nhật | Event trước/trong/sau get_states có state cuối đúng | Duplicate, equal-time conflict, removed entity, buffer/frame quá trần, epoch cũ; snapshot old-time không làm entity kẹt offline sau reconnect | A deterministic + B subscribe/snapshot | Normalized event order, expected state, connectivity_at và observed_at riêng | DESIGNED / NOT IMPLEMENTED |
| AC-09-4 · FR-01/09 · S2-07 | Mapping đủ 8 domain **tập con đã nêu**, feature/units đúng, read-only đúng | Đèn dimmer, relay, cover%, climate °F/°C, media on/off, sensor W/kW, occupancy, lock trạng thái | Thiếu feature/unit, climate range-only, media standby mơ hồ, binary door không occupancy, PIN/tilt/color unsupported, NaN/Inf và bool-number | A table fixtures + B domain thực có | Matrix từng loại/model, conversions và expected service target | DESIGNED / NOT IMPLEMENTED |
| AC-09-5 · FR-02/09,NFR-03 · S2-01/07 | unknown/unavailable/assumed và optimistic không thành confirmed giả | Report trusted mới cập nhật; unavailable offline, report hợp lệ phục hồi | `unknown` không false/0; assumed/untrusted không đè confirmed; `assumed_state=false` thiếu profile vẫn untrusted; một entity lỗi không offline cả nhà | A + B state fixtures | Observation trước/sau và view evidence/quality_reason | DESIGNED / NOT IMPLEMENTED |
| AC-09-6 · FR-03/09,NFR-03 · S2-01/08 | SUCCEEDED chỉ từ acceptable StateReport, cùng predicate verify/adopt | Report correlated hợp lệ cả trước/sau result; no-context reported profile dùng state_match (chỉ với gateway không yêu cầu correlation; HA luôn cần correlation khớp, S2-09) | Chỉ result success không report, optimistic/assumed, report trước dispatch, timestamp tương lai, foreign context, profile thiếu, snapshot cache cũ/no-op | A execution/adopt + B call/report | Command timeline + observation quality, zero false success trong ca âm | PARTIAL — Level A (S2-08): report trước/sau ACK, ingress trước dispatch bị từ chối (F22), profile/assumed/conflict/epoch invalidation (F21, F23), correlation bắt buộc và context lạ không xác minh (F24). Chưa có HA thật (Level B) và PostgreSQL từ CI |
| AC-09-7 · FR-03/04/09 · S2-08 | Dispatch có durable gate, một target, policy/RBAC/approval không bypass | Member gửi light; unlock chỉ sau owner approval đúng nhà | Guest, removed/demoted requester, unknown capability, target all/script/toggle, storage fail trước send, replay approval/key | PG regression + A/B spy service calls | Audit và sent count, REST errors giữ hợp đồng | PARTIAL — Level A (S2-08): admission theo capability (`test_s2_08_admission.py`), payload allowlist 11 tổ hợp (`test_s2_08_payloads.py`), persistence lỗi trước send không gửi frame, unlock của member chờ owner. Chưa có PostgreSQL từ CI; chưa có kiểm thử A/B spy đầy đủ với dữ liệu thật |
| AC-09-8 · FR-03/09,NFR-03 · S2-06/08/09 | Outcome unknown không auto retry; terminal không hồi sinh | ACK mất→đợi report hoặc timed_out; report hợp lệ đến sớm thắng ACK trễ | Socket fail trước/sau write, partial error, late result/report, duplicate, registry cancellation; explicit reject khác unknown | A fault injection + B stop HA | Sent count≤1/request, status/reasons/correlation timeline, Future cleanup | PARTIAL — Level A (S2-08): ACK mất → TIMED_OUT, một frame, không resend; đứt socket sau khi gửi → TIMED_OUT (không FAILED); hủy caller sau khi gửi → ACK trễ được adopt; deadline tuyệt đối. Chưa có HA thật (Level B) |
| AC-09-9 · FR-06/09 · S2-05/09 | Restart giữ config/session/audit, in-flight interrupted không resend, reconcile đúng scope | HA snapshot sau restart cập nhật state nhưng command vẫn interrupted | Device removed, HA không sync trước timeout, multiple gateway ready khác lúc; không clear backlog sai | PG + B restart | Before/after rows, no service resend, reconcile code unknown/matches/differs | DESIGNED / NOT IMPLEMENTED |
| AC-09-10 · FR-07/09,NFR-07 · S2-05/06/11 | Token ngoài DB, redaction, URL/DNS/TLS và quyền HA tối thiểu được kiểm | SecretStr/env ref exact, WSS certificate đúng, non-admin đọc/điều khiển lab | Token missing/rotated/revoked, URL credentials/query/redirect, DNS rebind/public/link-local, wrong CA/host, insecure WS production, read-only unauthorized | A validation/log + B TLS/non-admin/rotation | Sanitized settings/schema/log assertions, permissions report; không token thật | DESIGNED / NOT IMPLEMENTED |
| AC-09-11 · NFR-02/05,FR-09 · S2-05/09/11 | Mất HA/device/Internet/DB có degraded rõ, bounded resources, local dependency trung thực | Local entity hoạt động khi cắt Internet trong lab, socket reconnect và sync | Cloud entity cache không falsely confirmed, DB revalidation lỗi, gateway shutdown cùng control tasks, buffer đầy | A + B mạng lab, C riêng M-09 | Failure matrix thực tế, task/buffer peaks, không lệnh mù/retry | DESIGNED / NOT IMPLEMENTED |
| AC-09-12 · FR-09 · S2-10/12 | Có báo cáo A/B/C tách riêng và compatibility theo model, không claim universal | A suite, B HA WebSocket thật có pinned version, C có quan sát riêng khi phần cứng sẵn | B thiếu domain/HA unavailable phải pending; không dùng fixtures thay B hay demo thay C | Review evidence + opt-in B + M-09 C | Version/digest, config khử bí mật, command/assertions, hardware matrix | DESIGNED / NOT IMPLEMENTED |

## 4. Các phép đo

| ID / yêu cầu | Môi trường và ngưỡng | Dương / âm / biên | Phương pháp và bằng chứng | Trạng thái đầu |
|---|---|---|---|---|
| M-08-1 · ROADMAP P0-08,FR-08 | 10 thiết bị, 8 client/2 nhà, 10 report/s trong 10 phút sau 30 s warmup; mọi mẫu hợp lệ tới client≤500 ms | Có command và báo cáo ngoài; report bị loại đếm riêng; đo khi snapshot/revalidation cùng lúc | t0 đầu ControlService listener, t1 client parse frame; p50/p95/p99/max và loss count, workload/version/máy/mạng, NTP sai số≤5 ms cho LAN khác máy; số thô đã lọc | PENDING VERIFICATION |
| M-08-2 · NFR-02 | Event-loop probe mỗi10 ms cùng tải chuẩn; p99≤20 ms, max<50 ms | Login hợp lệ, REST và stream cùng chạy; quá tải báo số thật | Drift histogram, peaks, so control latency baseline, máy dev/CI/máy đích tách báo cáo | PENDING VERIFICATION |
| M-08-3 · FR-08,NFR-02 | 64 client/2 nhà,100 report/s15 phút + burst500/s10 s; hard queue limits, RSS tăng<128 MiB, 10 chu kỳ cleanup không rò | Slow consumer, disconnect giữa send, queue byte đầy trước count; quota 65th reject | RSS/CPU/task/file-descriptor time series, queue peaks và close deadlines; 500 ms ở tải quá mức chỉ báo cáo, không dùng làm thay workload chuẩn | PENDING VERIFICATION |
| M-09-1 · FR-09,NFR-03 | Đèn thật và ổ cắm **không tải**, mỗi chiều on/off≥20 lần/model | Điều khiển REST + công tắc tay; service success nhưng thiết bị im lặng phải chưa xác minh | Model/firmware/HA integration, trạng thái quan sát vật lý có timestamp vs backend, zero false success trong tập thử; profile approval riêng | PENDING HARDWARE |
| M-09-2 · FR-02/09 | Cảm biến không quan trọng, nhiệt/hiện diện; giữ đúng units và stale/unknown | Tạo biến đổi vật lý an toàn; ngắt nguồn hoặc dùng dữ liệu cũ | Nhật ký phép đo/thiết bị tham chiếu, thời gian báo cáo và max_age_s config; không coi demo sensor là vật lý | PENDING HARDWARE |
| M-09-3 · NFR-05,FR-09 | Backend/HA/máy client trong nhà, phân loại local vs cloud từng model | Cắt Internet nhưng giữ LAN, dừng HA, khởi động backend, reconnect; không tự resend | Network diagram, dependency matrix và outcome từng thiết bị; local entity hoạt động, cloud entity hạn chế được ghi | PENDING HARDWARE |
| M-09-4 · FR-09,NFR-03 | Cover/climate/media/lock thật nếu được chọn pilot | State trung gian, nguồn state optimistic, context loss; thiết bị nguy hiểm chỉ sau quy trình duyệt | Quy trình an toàn, model/version/profile và kết quả vật lý riêng; không có phần cứng thì chưa xác minh, không universal compatibility | PENDING HARDWARE |

M-08 phải đo lại trên máy đích; A/CI có thể chứng minh logic và harness, không chứng minh LAN/máy đích. M-09-4 không là yêu cầu đưa khóa/cửa cuốn vào nhà để hoàn tất thiết kế. Nếu pilot chỉ chọn đèn/ổ/cảm biến thì loại khác ở trạng thái designed/mock/lab tùy evidence và ghi rõ phạm vi. [M-07-1](SPRINT1_ACCEPTANCE.md#m-07-1-argon2id) vẫn **PENDING TARGET HARDWARE**, không được mất dấu hoặc đóng bởi đo realtime.

## 5. Truy vết tổng hợp và cổng hoàn tất

| Yêu cầu | Thiết kế | AC / phép đo | Task / cổng |
|---|---|---|---|
| FR-08 Realtime | LLD08 §2…7, ADR0007 | AC-08-1…11, M-08-1…3 | S2-01…04,10…12; duyệt D1/D2/D5 |
| FR-09 HA | LLD09 §1…9, ADR0004/0009 | AC-09-1…12, M-09-1…4 | S2-05…12; duyệt D3/D4, B cần lab, C cần hardware |
| FR-01/02 capability/state | LLD09 §4/6, LLD08 §2/3 | AC-09-1/4/5, AC-08-2/4 | S2-01/07; regression domain/simulator |
| FR-03/04 command/approval | LLD09 §5, LLD08 §2.4 | AC-09-6…9, AC-08-4/11 | S2-01/08/09; không sửa status/REST contract |
| FR-06 persistence | LLD09 §3.2/4 | AC-09-1/9, AC-08-2/3 | S2-01/05/09; PG thật bắt buộc |
| FR-07,NFR-04 auth/isolation | LLD08 §5, LLD09 §7 | AC-08-7/8/9/11, AC-09-1/7/10 | S2-03/11; không chỉ test route OpenAPI |
| NFR-03 evidence | LLD09 §4/5 | AC-09-5/6/8, M-09-1/2/4 | S2-01/07/08/12; không service-ack success |
| NFR-05 local-first | LLD09 §8 | AC-09-11, M-09-3 | S2-09/10/12; không tuyên bố cloud device offline được |
| NFR-07 secrets | LLD08 §5, LLD09 §7 | AC-08-9, AC-09-10 | S2-03/05/11; không token trong DB/PR/log |
| NFR-02 responsiveness | LLD08 §6/7, LLD09 §3.1 | AC-08-6/10, AC-09-11, M-08-2/3 | S2-02/06/11; LLM thật chưa có, không claim đo LLM |

Nghiệm thu thiết kế cần tài liệu, traceability, quality gates thực và PR review; không cần giả định hardware sẵn. Nghiệm thu tính năng cần code + test tương ứng. Chỉ ghi P0-08/P0-09 đạt khi các AC và gate thực tế liên quan có bằng chứng, physical compatibility được ghi đúng phạm vi thiết bị. Chủ dự án phê duyệt quyết định và residual risk, không công cụ tự chuyển Proposed sang Accepted.

## 6. Bổ sung bắt buộc cho tái review R1–R5

Không thêm ID trùng; đây là mở rộng các AC hiện có, chưa là bằng chứng triển khai.

| AC | Ca bắt buộc bổ sung | Bằng chứng tương lai / trạng thái |
|---|---|---|
| AC-09-6 | External change khi persistence pending không verify; report ngay trong send entry có thể verify; adopt dùng cùng predicate, retained report sau unavailable/untrusted/disconnect không verify; foreign context reject | A clock/barrier fake và B protocol trace; DESIGNED / NOT IMPLEMENTED |
| AC-09-8 | ACK trễ không gia hạn deadline; report/ACK sau deadline bị reject dù timeout task chưa chạy; receipt đúng hạn nhưng xử lý quá hạn cũng reject; DB failure trước send không tác động; terminal success hợp lệ không đổi khi offline sau đó | Monotonic timeline, sent count, status/audit; DESIGNED / NOT IMPLEMENTED |
| AC-09-3/4/5 | Attribute battery đổi không refresh temperature; same-value temperature không tự refresh; brightness-only không refresh on_off; reconnect snapshot không refresh mọi capability; duplicate/out-of-order không hồi phục candidate invalidated | A fixture và B pinned HA patch/digest, fields/quyền external WS thực có; PENDING VERIFICATION cho B |
| AC-09-10/12, M-09-1…4 | Profile approval theo capability/model/firmware/integration/version; qualification vẫn untrusted, physical observations độc lập command status; chủ dự án duyệt, thay fingerprint invalidate | Profile revision và evidence/approval record; PENDING HARDWARE cho C |
| AC-08-4/11 | WS giữ current state tách outcome lịch sử; simulator qua gate mới không bỏ report tới sớm; REST vẫn đường lệnh duy nhất | Regression A/PG và stream; NOT IMPLEMENTED |
| AC-09-4/12 | Đủ tám domain qua mốc B/C, climate thiếu on_off không bị UI/AI tự suy ra thao tác; mỗi cấp compatibility ghi riêng | Checklist scope và contract tương lai; DESIGNED |

Các M-08/M-09 chưa chạy và M-07-1 vẫn pending máy đích. Milestone không là bằng chứng tương thích hay nghiệm thu P0.

## Bằng chứng thành phần S2-01

Các hàng ban đầu là trạng thái tại lúc thiết kế, không đại diện hoàn tất runtime toàn AC. Bộ test và cách tái lập ở [hồ sơ S2-01](../05_backend/S2-01_EVIDENCE_EVENTS.md), kết quả chạy ở [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md).

| Tiêu chí | Phần có kiểm chứng tự động | Phần còn thiếu | Trạng thái hiện hành |
|---|---|---|---|
| AC-08-1/3/4/9 | DTO, finite/UTC/seq, frozen capture, reasons allowlist, lifecycle capture | WS/subprotocol, atomic attach, stale timer, redaction qua transport | PARTIAL |
| AC-08-2 | Preload memory/PG đúng home, limit+1 phát hiện overflow | Projection snapshot/attach cursor | PARTIAL |
| AC-09-1/4/5 | Scope gateway/device/home/capability/value, quality mặc định fail-closed | HA mappings, lab, fingerprint/profile qualification | PARTIAL |
| AC-09-6/8 | Durable gate, trước ACK, invalidation, epoch, deadline kể cả timer trễ, foreign correlation | HA thật, reconnect protocol và vật lý | Level A đạt (CI `0ccc374`); HA thật, reconnect ngoài môi trường thử và vật lý chờ Mức B và C |
| M-07-1/M-08/M-09 | Không có phép đo mới | Máy đích, realtime LAN, thiết bị vật lý | PENDING VERIFICATION / PENDING HARDWARE |

Các test điều khiển/RBAC/policy/idempotency/persistence cũ vẫn bắt buộc. Fixture timeout được cấu hình dispatch 0,1 giây để ngân sách tuyệt đối dispatch+verify nằm trong thời gian chờ test cũ; giữ toàn bộ assertion, không nới kỳ vọng an toàn.

## Bằng chứng thành phần S2-02

Tên test và giải thích ở [hồ sơ S2-02](../05_backend/S2-02_REALTIME_EVENT_HUB.md); số chạy thật ở [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md).

| Tiêu chí | Phần có kiểm chứng tự động | Phần còn thiếu | Trạng thái hiện hành |
|---|---|---|---|
| AC-08-2 | Snapshot đúng nhà, đủ thiết bị/lệnh active/cảnh báo tại một cursor; device/command nhà khác bị từ chối; preload overflow fail-closed | Integration qua WebSocket thật | PARTIAL |
| AC-08-3 | Trước/sau attach, event trong lúc gửi snapshot vào queue, payload bytes bất biến | Gửi snapshot qua socket thật đang có event | PARTIAL |
| AC-08-4 | Vòng đời lệnh tới subscriber theo seq, stale timer, expiry qua ControlService, lưu best effort lỗi | Transport | PARTIAL |
| AC-08-6 | Count/byte/in-flight overflow, subscriber khỏe không bị ảnh hưởng, quota 64/32/4, snapshot >1 MiB | Send timeout 2 s, load harness thật | PARTIAL |
| AC-08-9 | Payload cảnh báo allowlist, không actor/idempotency trong frame | Redaction qua transport/log WebSocket | PARTIAL |
| AC-08-10 | Release idempotent, shutdown đóng subscriber, scheduler cancel/join | Uvicorn loopback, peer chết, 10 chu kỳ connect | PARTIAL |
| M-08-1/2/3 | Không có phép đo mới | LAN, event loop, RSS | PENDING VERIFICATION |

## Theo dõi finding F2/F3 cho S2-07/S2-09

Hai finding từ review S2-01 **chưa được đóng**; S2-02 không cần sửa chúng để projection đúng. Mỗi dòng là regression bắt buộc khi task tương ứng thay đổi mã liên quan.

| Finding | Hành vi phải chứng minh | Task | Trạng thái |
|---|---|---|---|
| F2 | Khi adapter cung cấp `connectivity_at` độc lập, một report giá trị có `observed_at` mới hơn nhưng không mang connectivity không được tự đặt `online` đè lên trạng thái offline/unknown mới hơn theo mốc connectivity; ngược lại connectivity mới không làm mới giá trị capability | S2-07 (mapping), S2-09 (reconnect) | OPEN — chưa có adapter cung cấp mốc độc lập |
| F3 | Thu hồi profile hoặc đổi revision trong registry phải chặn xác minh (đã có ở predicate S2-01) **và** phát `device.view` mới với nhãn tin cậy đã hạ qua `_invalidate`, không để view cũ hiển thị confirmed | S2-07 (profile), S2-09 | OPEN — chưa có loader/thu hồi profile |

## Bằng chứng thành phần S2-03 và F4–F7

Tên test ở [hồ sơ S2-03](../05_backend/S2-03_WEBSOCKET_SECURITY.md#10-kiểm-thử-và-bằng-chứng); số chạy thật ở [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md). Mọi bằng chứng WebSocket dưới đây là **fixture** (route test cô lập); không thay thế xác minh transport S2-04.

| Tiêu chí | Phần có kiểm chứng tự động | Phần còn thiếu | Trạng thái hiện hành |
|---|---|---|---|
| AC-08-7 | Cookie thật/PG, owner/member/guest, khác nhà, không cookie, token giả/đã thu hồi, Origin thiếu/null/lạ/trùng (socket thật), subprotocol, query, dev header khi cờ tắt, user disabled | Snapshot DTO qua route stream thật | PARTIAL |
| AC-08-8 | Logout, đổi mật khẩu, xóa/đổi vai trò (hook sau commit), CLI disable và SQL đổi vai trò (kiểm lại), idle/absolute, không touch, HTTP activity được thấy, lease hết, DB timeout/quá tải → 1011, rollback không thu hồi | Mốc đóng socket thật ≤ 30 s dưới tải (S2-11) | PARTIAL |
| AC-08-11 | `PUBLIC_ROUTES` không đổi, HTTP 401/CSRF regression toàn bộ, WS ngoài allowlist bị từ chối | Từ chối frame lệnh trên WS (S2-04) | PARTIAL |
| AC-09-10 (phần redaction) | Log/ngữ cảnh không có token, ID phiên, CSRF | Quét log transport và HA | PARTIAL |

| Finding | Hành vi đã chứng minh | Test | Trạng thái |
|---|---|---|---|
| F4 | Claim đã commit không bị hết hạn ghi đè; hết hạn trước thì claim không chạy; kiểm lại sau `await` membership; ghi có điều kiện thua thì nhường DB; hủy sau claim → `CANCELLED` không gửi; lỗi DB khi claim/hết hạn fail-closed; bản ghi cũ không hồi sinh; quyền người yêu cầu vẫn kiểm lại | `test_f4_*` (memory), `tests/integration/test_s2_foundation_pg.py` (memory + PostgreSQL) | FIXED |
| F5 | Biên 200 thiết bị, 500 lệnh, 128 cảnh báo khớp DTO; vượt trần fail-closed, kiểm lại chỉ đếm, phục hồi khi về trong trần | `test_f5_*`, `test_snapshot_count_limit_refuses_attach_without_truncation` | FIXED |
| F6 | A lỗi rồi B thành công vẫn cảnh báo; nhiều kết quả chưa lưu, đối soát từng phần, rebuild giữ cảnh báo, không gửi lại lệnh, tràn theo dõi giữ cảnh báo | `test_f6_*`, `test_storage_degraded_alert_is_deduplicated_and_resolved` | FIXED |
| F7 | Hợp đồng gửi: không frame mới sau invalidation, timeout, hủy sender, kiểm quyền trước giao, release idempotent, không hứa thu hồi | Chỉ tài liệu | OPEN — S2-04 |

## Bằng chứng thành phần S2-04 và F7–F11

**Cập nhật S2-04 — 2026-12-06.** Tên test ở [hồ sơ S2-04](../05_backend/S2-04_WEBSOCKET_DELIVERY.md#12-kiểm-thử-và-bằng-chứng); số chạy thật ở [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md). Phân biệt mức bằng chứng: **socket giả** (deterministic, hub và ControlService thật), **uvicorn thật** (loopback một máy, cấu hình production), **PostgreSQL thật** (phiên và membership). Không có hàng nào là đo LAN, máy đích hay thiết bị vật lý; "xác minh cục bộ" không có nghĩa là đã nghiệm thu.

| Tiêu chí | Phần có kiểm chứng tự động | Phần còn thiếu | Trạng thái hiện hành |
|---|---|---|---|
| AC-08-1 | Route sản xuất, subprotocol, snapshot/`device.view`/`command.updated` qua uvicorn thật đúng schema; text frame; không field secret | — (`safety.alert` `STORAGE_DEGRADED` qua socket thật đã có ở bản bổ sung sau PR #9) | IMPLEMENTED — VERIFIED LOCALLY |
| AC-08-2 | Snapshot đúng nhà qua route thật (uvicorn, PostgreSQL); cùng DTO cho owner/member/guest | — | IMPLEMENTED — VERIFIED LOCALLY |
| AC-08-3 | Sự kiện trong lúc gửi snapshot theo sau không khoảng hở; tràn khi snapshot đang gửi → 1013, không gửi dở | Ca đồng thời trên socket thật dùng bằng chứng socket giả | IMPLEMENTED — VERIFIED LOCALLY |
| AC-08-4 | Vòng đời requested → dispatching → dispatched → succeeded tới client qua uvicorn và PostgreSQL | — | IMPLEMENTED — VERIFIED LOCALLY |
| AC-08-5 | Harness: duplicate, gap, sai nhà/stream, schema lạ, reconnect lấy snapshot mới, đối soát lệnh qua REST trên uvicorn | Frontend thật chưa có | IMPLEMENTED — VERIFIED LOCALLY (harness) |
| AC-08-6 | Client chậm bị cắt 1013 trên socket thật, timeout gửi 2 s, quota phiên, frame đang gửi vẫn được tính | Load harness M-08-3 (64 kết nối, burst, RSS) | PARTIAL |
| AC-08-7 | Cookie + Origin + membership qua route stream thật; từ chối trước accept (403/400) | — | IMPLEMENTED — VERIFIED LOCALLY |
| AC-08-8 | Thu hồi qua REST (4401), CLI disable, DB lỗi (1011), lease/idle không có sự kiện, F8/F10 | Mốc đóng ≤ 30 s dưới tải (S2-11) | PARTIAL |
| AC-08-9 | Snapshot không chứa session/CSRF/password/actor/idempotency; lý do đóng là mã cố định | Quét log transport dưới tải và HA | IMPLEMENTED — VERIFIED LOCALLY |
| AC-08-10 | Ngắt sạch, tắt máy trong < 5 s (uvicorn 1012 rồi drain), ping không pong → 1011, drain hủy kết nối treo kể cả khi snapshot đang gửi, 10 chu kỳ connect/disconnect quay lại số task ban đầu; registry/quota/authorization về 0 | Mã 1001 của ứng dụng chỉ có bằng chứng socket giả (uvicorn đóng 1012 trước); RSS dưới tải thuộc M-08-3 | IMPLEMENTED — VERIFIED LOCALLY |
| AC-08-11 | Frame text/binary → 1008, > 4096 byte → 1009 trên socket thật; REST + CSRF vẫn là đường lệnh duy nhất; regression REST toàn bộ | — | IMPLEMENTED — VERIFIED LOCALLY |
| M-08-1/2/3 | `scripts/measure_stream_latency.py` (thăm dò cục bộ) | Workload chuẩn, LAN, máy đích | PENDING VERIFICATION |
| M-07-1, M-09 | Không đổi | Máy đích, thiết bị vật lý | PENDING VERIFICATION / PENDING HARDWARE |

| Finding | Hành vi đã chứng minh | Test | Trạng thái |
|---|---|---|---|
| F7 | Không bắt đầu frame mới sau invalidation; hủy lần gửi đang dở; timeout 2 s; quota trả sau khi join; gửi/đóng không chồng nhau; release idempotent. Frame đã ghi ra mạng không thu hồi được (giới hạn ghi nhận) | `tests/unit/test_s2_stream_connection.py`, `tests/integration/test_s2_stream_uvicorn.py` | FIXED |
| F8 | Thu hồi phiên/khóa người dùng/xóa membership/đổi vai trò trong lúc bắt tay → từ chối; ghi nhận có trần 32, tràn fail-closed; hủy không đăng ký gì | `test_f8_*` | FIXED |
| F9 | Bắt tay đồng thời không vượt 64; trả chỗ khi từ chối/timeout/hủy/tắt máy; worker treo giữ slot; authorization không được nhận bị dọn sau 5 s | `test_f9_*` | FIXED |
| F10 | Kết quả muộn không hồi sinh lease/phiên; deadline mới đánh thức `wait_closed` | `test_f10_*` | FIXED |
| F11 | Người duyệt mất quyền owner trong lúc claim → `REJECTED/APPROVER_NOT_AUTHORIZED`, không gửi lệnh; lỗi tra cứu và hủy fail-closed | `test_f11_*`, `test_f11_approver_demoted_while_the_durable_claim_is_pending` (memory + PostgreSQL) | FIXED |
| F2, F3 | Không đổi | — | OPEN — S2-07/S2-09 |

**Mốc Sprint 2A (S2-01…S2-04).** Mã đã đủ bốn task và các AC-08 chức năng đã có bằng chứng cục bộ. Mốc **chưa** được coi là nghiệm thu đầy đủ vì AC-08-6/8 còn phụ thuộc đo dưới tải (S2-11) và M-08 chưa đo. PR #9 đã merge thành main `e907343` ([CI main 47625211403](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47625211403), 817 test PostgreSQL). P0-08 và P0-09 chưa hoàn tất.

## Bằng chứng thành phần S2-05 và F12–F13

**Cập nhật S2-05 — 2026-12-06.** Tên test ở [hồ sơ S2-05](../07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md#13-kiểm-thử-và-bằng-chứng); số chạy thật ở [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md). Mọi bằng chứng là **Level A**: chính sách cấu hình, gateway giả, simulator và PostgreSQL thật. Chưa có client giao thức HA (S2-06), chưa chạy HA thật (Level B) hay thiết bị vật lý (Level C). Các dòng AC-09 ở bảng mục 3 giữ nguyên làm đặc tả; trạng thái hiện hành là bảng dưới đây.

| Tiêu chí | Phần có kiểm chứng tự động | Phần còn thiếu | Trạng thái hiện hành |
|---|---|---|---|
| AC-09-1 (phần gateway instance) | Gateway id toàn cục, không trùng giữa hai nhà; thiết bị gắn gateway nhà khác bị từ chối; simulator chỉ nhận trạng thái thiết bị của chính nó; báo cáo đúng scope gateway | Entity ref HA, mapping, đổi ref có kiểm (S2-07) | PARTIAL — A |
| AC-09-2 (phần lifecycle) | State machine không cho `READY` khi chưa đồng bộ; startup → READY (simulator); mạng lỗi → `BACKOFF`, app mở; `AUTH_FAILED` lúc start → dừng startup; không tự retry sau `AUTH_FAILED`; stop từ mọi trạng thái; ≤ 4 start; ngân sách chung 30 s; thiếu secret/sai URL → fail startup | Backoff/jitter/rate cap 6/phút, timeout từng bước, HA mạng thật (S2-06, Level B) | PARTIAL — A |
| AC-09-9 (phần restart) | Lệnh dở → `INTERRUPTED` không gửi lại (memory + PostgreSQL); đối soát chỉ với gateway đã đồng bộ và giá trị đáng tin hiện tại; mỗi bản ghi một lần; gateway đồng bộ muộn không đổi kết quả; thiết bị đã gỡ → unknown | HA snapshot thật sau restart (Level B) | PARTIAL — A |
| AC-09-10 (phần secret/URL/TLS) | `secret_ref` khớp tuyệt đối, không đọc env tùy ý; token trống = thiếu; một secret một gateway; redaction Settings/lỗi/log bằng sentinel; URL credentials/query/fragment/path; host:port allowlist; mạng cấm và pin địa chỉ; TLS luôn kiểm; `ws://` chỉ loopback local/test | TLS/CA với HA thật, DNS rebinding đầu-cuối, quyền non-admin, xoay vòng token (Level B) | PARTIAL — A |
| AC-09-11 (phần tài nguyên) | Gateway offline → thiết bị offline + `GATEWAY_OFFLINE`, resolve khi đồng bộ lại; task simulator/control/gateway dừng có hạn; store không mở lại sau đóng; worker treo tự đóng kết nối; REST vẫn chạy khi một gateway offline | Mất HA/Internet/DB trong lab, buffer HA (S2-06/S2-09, Level B) | PARTIAL — A |
| AC-08-6/8 | Không đổi | Đo dưới tải (S2-11) | PARTIAL |
| M-07-1, M-08-1/2/3, M-09, HA Level B/C | Không đổi | Máy đích, LAN, HA lab, phần cứng | PENDING |

| Finding | Hành vi đã chứng minh | Test | Trạng thái |
|---|---|---|---|
| F12 | Mỗi bước khởi động lỗi chỉ dọn tài nguyên đã có, đúng một lần, thứ tự ngược (store, config, auth, lock, cấu hình, ControlService, hydrate, scheduler, WS auth, start gateway, hủy). Tái hiện trên code cũ: mở ConfigStore lỗi làm rò CommandStore | `test_failed_resource_step_releases_exactly_what_was_acquired`, `test_failure_after_gateways_exist_stops_them_and_closes_every_store`, `test_gateway_start_failure_stops_started_gateways_and_closes_stores`, `test_startup_cancellation_leaves_gateways_for_stop_all` | FIXED |
| F13 | Thứ tự tắt máy mười bước; lệnh mới 503 `SERVICE_STOPPING`; task xác minh bị hủy, lệnh đang bay giữ cho recovery, không gửi lại; báo cáo trễ của simulator bị hủy; store không đóng dưới câu lệnh đang chạy, không mở lại kết nối sau đóng, worker treo tự đóng; instance lock nhả cuối. Tái hiện trên code cũ: gọi sau close âm thầm kết nối lại, close không chờ câu lệnh | `test_shutdown_runs_in_the_documented_order_and_each_step_once`, `test_command_in_flight_at_shutdown_is_kept_for_recovery_and_never_resent`, `tests/integration/test_s2_lifecycle_pg.py` | FIXED (giới hạn: câu lệnh PostgreSQL treo có thể kéo dài quá thời hạn dọn; an toàn giữ bằng cờ đóng) |
| F2, F3 | Không đổi; S2-05 chỉ thêm nguồn `GATEWAY_OFFLINE` | — | OPEN — S2-07/S2-09 |

## Bằng chứng thành phần S2-06 và F14–F16

**Cập nhật S2-06 — 2026-12-06.** Tên test ở [hồ sơ S2-06](../07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md#15-file-lớp-và-test); số chạy thật ở [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md). Mọi bằng chứng là **Level A**: server HA giả trên loopback, chứng chỉ TLS và token tổng hợp, socket thật. Không có HA thật (Level B, xem [kế hoạch lab](S2-06_HA_LEVEL_B_LAB_PLAN.md)) hay thiết bị (Level C). Các tiêu chí tổng hợp vẫn **PARTIAL — A**.

| Tiêu chí | Phần có kiểm chứng tự động | Phần còn thiếu | Trạng thái hiện hành |
|---|---|---|---|
| AC-09-2 (phần giao thức) | Backoff full jitter ≤ 60 s, 6 lần/60 s trượt (cả khi jitter cho 0), reset sau 60 s READY; timeout kết nối/xác thực từng bước/đồng bộ; `auth_invalid` → `AUTH_FAILED` đúng 1 kết nối, startup dừng; mạng lỗi → `BACKOFF`, app mở với thiết bị offline; dừng ở 6 giai đoạn không rò task/socket | HA thật khởi động lại, thu hồi token khi chạy (Level B) | PARTIAL — A |
| AC-09-3 | Subscribe trước `get_states`; sự kiện trước/trong/sau snapshot không mất, thứ tự giữ; ledger: cũ hơn bị bỏ, cùng thời điểm khác nội dung là xung đột, tombstone không hồi sinh, epoch cũ không ghi; frame 4 MiB, 5 000 entity, hàng đợi và byte chung quá trần → kết thúc epoch | Merge theo capability, watermark, offline theo entity (S2-07/S2-09); thứ tự của HA thật (Level B) | PARTIAL — A |
| AC-09-8 (phần registry) | Id theo epoch từ 1; tối đa 64; kết quả lạ/trùng/muộn bị bỏ và đếm; sai kiểu kết thúc epoch; hủy/timeout dọn Future; mất socket làm mọi request thất bại; không gửi lại | Outcome lệnh thật, ACK so với report (S2-08) | PARTIAL — A |
| AC-09-10 (phần transport) | Plaintext chỉ khi mọi địa chỉ loopback (F14); kết nối tới IP đã kiểm với tên TLS và `Host` cấu hình; chứng chỉ sai tên/không tin cậy → `FAILED`, không gửi token; redirect bị từ chối; biến proxy bị bỏ qua; DNS kiểm lại mỗi lần kết nối, rebinding → `FAILED`; không token/frame trong log | TLS với CA vận hành và HA thật (Level B) | PARTIAL — A |
| AC-08-6/8 | Không đổi | Đo dưới tải (S2-11) | PARTIAL |
| M-07-1, M-08-1/2/3, M-09, HA Level B/C | Không đổi | Máy đích, LAN, HA lab, phần cứng | PENDING |

| Finding | Hành vi đã chứng minh | Test | Trạng thái |
|---|---|---|---|
| F14 | Endpoint không TLS: mọi địa chỉ phân giải phải là loopback (kể cả IPv4-mapped); địa chỉ LAN trong mạng cho phép không còn đủ; trên socket thật server giả nhận 0 kết nối; kết nối chỉ tới IP đã kiểm; không proxy, không redirect | `test_s2_ha_findings.py::test_f14_*`, `test_s2_ha_client.py` (loopback, pinned TLS, redirect, proxy) | RESOLVED — Level A |
| F15 | `build()` lỗi dọn gateway đã dựng; `start()` quá ngân sách hoặc bị hủy được supervisor giữ và join khi dừng; factory HA chỉ dựng object `INACTIVE`; dừng ở mọi giai đoạn không còn task/socket; không kết nối lại sau `stop()` | `test_s2_ha_findings.py::test_f15_*`, `test_stop_during_each_phase_cleans_up_everything` | RESOLVED — Level A; thread `getaddrinfo` không dừng được bằng hủy coroutine (kết quả bị bỏ) |
| F16 | Trạng thái `FAILED` vào được lúc khởi động và lúc chạy; `AUTH_FAILED` cho token/quyền subscribe; lỗi nghiêm trọng không thử lại, dừng startup; lúc chạy chỉ cô lập gateway đó | `test_s2_ha_findings.py::test_f16_*`, `test_dns_is_checked_again_on_reconnect_and_rebinding_is_fatal_at_runtime`, `test_home_assistant_auth_invalid_at_startup_refuses_startup` | RESOLVED — Level A |
| F2, F3 | Không đổi | — | OPEN — S2-07/S2-09 |

## Bằng chứng thành phần S2-07, F17–F20 và một phần F2/F3

**Cập nhật S2-07 — 2026-12-06.** Tên test ở [hồ sơ S2-07](../07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md#17-file-lớp-và-test); số chạy thật ở [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md). Mọi bằng chứng là **Level A**: fixture entity tổng hợp theo mô hình attribute đã công bố của HA, server HA giả trên loopback, hồ sơ tin cậy phạm vi `test`. Không có HA thật (Level B) hay thiết bị (Level C). `commands_enabled` vẫn `False`, nên các tiêu chí cần lệnh thật (AC-09-6/8) chưa thể đạt.

| Tiêu chí | Phần có kiểm chứng tự động | Phần còn thiếu | Trạng thái hiện hành |
|---|---|---|---|
| AC-09-1 (phần mapping) | `(gateway_id, external_ref) → device_id` một-một; entity lạ chỉ được đếm, không tạo device; device của gateway hoặc nhà khác không bao giờ được địa chỉ hóa; mapper không ghi cấu hình; schema HA chỉ nằm trong `gateway/ha/` | Đổi ref có kiểm qua cấu hình (P0-10); HA thật (Level B) | PARTIAL — A |
| AC-09-4 | 8 domain, mỗi domain có ca hỗ trợ, thiếu feature, thiếu attribute, sai dạng, unknown/unavailable, biên đổi đơn vị, lệch capability cấu hình; °F/°C (đơn vị từ `get_config`), W/kW, kWh bị từ chối, range-only, standby, binary door, PIN, NaN/Inf, bool khác số; descriptor dịch vụ chỉ trong `ALLOWED_SERVICES` | Ma trận theo model thật và service target thật (Level B); gửi lệnh (S2-08) | PARTIAL — A |
| AC-09-5 | `unknown` không thành false/0; `unavailable`/gỡ/thiếu → offline chỉ entity đó; assumed/untrusted không ghi đè confirmed và hiện `quality_reason`; `assumed_state=false` hay vắng mặt mà không có hồ sơ vẫn untrusted; snapshot không tạo quan sát; pin/độ sáng không làm mới capability khác; giá trị lặp không làm tươi | Trạng thái của integration thật (Level B) | PARTIAL — A |
| AC-09-6 (phần tiền đề) | Báo cáo tin cậy mang `observed_at` = revision HA, `correlation_id` = context HA, `profile_revision`; hồ sơ đổi/gỡ làm mất quyền xác minh (generation, candidate) | Xác minh lệnh thật, ACK so với report (S2-08) | PARTIAL — A |
| AC-09-3 | Như S2-06, thêm: watermark xóa đơn điệu, tombstone cũ bị bỏ, tombstone/xung đột có trần và vượt trần kết thúc epoch (F17); receipt snapshot đứng trước sự kiện nhận sau nó (F19) | Thứ tự của HA thật (Level B) | PARTIAL — A |
| AC-08-6/8 | Không đổi | Đo dưới tải (S2-11) | PARTIAL |
| M-07-1, M-08-1/2/3, M-09, HA Level B/C | Không đổi | Máy đích, LAN, HA lab, phần cứng | PENDING |

| Finding | Hành vi đã chứng minh | Test | Trạng thái |
|---|---|---|---|
| F17 | Tombstone cũ không hạ watermark; state không mới hơn watermark không hồi sinh; entity, tombstone, xung đột có trần; vượt trần → `BUFFER_OVERFLOW`, không xóa watermark | `test_s2_ha_ledger_findings.py::test_f17_*`, `test_s2_ha_sink.py::test_conflict_tombstone_and_old_epoch_through_the_sink` | RESOLVED — Level A |
| F18 | Một deadline monotonic cho gửi + chờ + đồng bộ; gửi chậm ăn vào ngân sách chờ; hết hạn không gửi; hủy dọn Future, không gửi lại | `test_s2_ha_ledger_findings.py::test_f18_*` | RESOLVED — Level A |
| F19 | `Receipt(seq, at, mono)` đóng ngay sau `recv()`, giữ qua result, snapshot và sự kiện, dù xử lý bị trễ | `test_s2_ha_ledger_findings.py::test_f19_*`, `test_s2_ha_mapping_e2e.py::test_snapshot_receipt_orders_before_events_received_after_it` | RESOLVED — Level A |
| F20 | `new_state: null` là tombstone; thiếu/sai dạng → `INVALID_EVENT`; `NaN`, `±Infinity`, `1e999` → `MALFORMED_JSON`; mapper kiểm số hữu hạn | `test_s2_ha_ledger_findings.py::test_f20_*`, `test_s2_ha_mapping.py::test_sensor_rejects_unsupported_units_and_non_numbers` | RESOLVED — Level A |
| F2 | Báo cáo có `connectivity_at` riêng không suy ra online (`infer_connectivity=False`); giá trị cũ không ghi đè offline mới hơn; entity offline không ảnh hưởng entity khác; snapshot kết nối lại khôi phục kết nối, giữ `observed_at` cũ | `test_s2_ha_sink.py::test_f2_*` | PARTIAL — phần mapping xong; kết nối lại đầu-cuối với HA thật thuộc S2-09 |
| F3 | Registry có phiên bản, mặc định không tin, phạm vi test/lab/pilot cô lập; `set_reliability_profiles` vô hiệu hóa thiết bị có hồ sơ đổi/gỡ và phát `device.view` đã hạ tin cậy; báo cáo mang revision cũ không còn được tin | `test_s2_ha_sink.py::test_f3_*`, `test_profile_scopes_do_not_leak_between_environments`, `test_invalid_profiles_file_refuses_startup` | PARTIAL — phần hồ sơ xong; thay hồ sơ khi đang chạy và vòng đời qua kết nối lại thuộc S2-09 |

## Cập nhật S2-09 — 2026-12-07

Nhánh `feat/s2-09-completion` (từ `main` `0680856`). Bằng chứng là **Level A** (giả lập loopback, fixture tổng hợp, PostgreSQL trong CI). Không có bằng chứng HA thật (Level B) hay thiết bị thật (Level C). Hồ sơ chi tiết: [S2-09](../07_iot_engineering/S2-09_HA_RECONNECT_RECOVERY.md).

| Tiêu chí | Trạng thái sau S2-09 | Bằng chứng (test) | Còn thiếu |
|---|---|---|---|
| AC-09-2 (vòng đời, backoff) | PARTIAL — A | `test_s2_ha_client.py` (đã có), `test_s2_09_ha_recovery.py::test_failure_publishes_backoff_before_any_other_coroutine_runs` | Chưa kiểm tiết lưu lượng reconnect với HA thật |
| AC-09-3 (subscribe trước snapshot, bộ đệm) | PARTIAL — A | `test_s2_09_ha_recovery.py`, `test_s2_ha_client.py`; bộ đệm đồng bộ được lọc theo `registry_generation` khi bàn giao | Thứ tự sự kiện của HA thật (Level B) |
| AC-09-8 (timeout, outcome unknown, không gửi lại) | PARTIAL — A | `test_s2_09_settlement.py`, `test_s2_09_settlement_lifecycle.py` (8 ca, đã đột biến) | Độ trễ mạng thật |
| AC-09-9 (khởi động lại, INTERRUPTED) | PARTIAL — A | `test_s2_09_recovery.py` (5 ca); đối soát một lần, không gửi lại | Chưa có kiểm thử tiến trình khởi động lại thật; quyết định đối soát không bền qua khởi động lại |
| AC-09-11 (tài nguyên, degraded) | PARTIAL — A | `test_s2_09_ha_recovery.py`; cảnh báo lưu trữ qua socket thật trong `test_s2_stream_uvicorn.py` | `GATEWAY_OFFLINE`, `COMMAND_UNVERIFIED` chưa được kiểm qua socket thật |
| AC-08-5 (duplicate, gap, reconnect) | PARTIAL — A | Harness hiện có trong `test_s2_stream_uvicorn.py`; chuỗi đầu-cuối HA chưa có trình duyệt | Trình duyệt WebSocket thật |
| AC-08-10 (ngắt sạch, quota, task) | PARTIAL — A | Kiểm thử hiện có trong `test_s2_stream_uvicorn.py` và `test_s2_stream_connection.py` | Kiểm thử điều tra Windows `test_slow_client_is_cut_with_1013` chưa kết thúc |

Ghi chú về `test_slow_client_is_cut_with_1013`: chưa tái hiện được lỗi và chưa xác định nguyên nhân gốc. Các unit test backpressure xác định vẫn đạt. Không coi AC-08-10 là đạt hoàn toàn.

Ghi chú về trạng thái: Level B, Level C, M-07-1, M-08, M-09 và P0 (7/18) vẫn **chờ**. Không có tiêu chí nào trong bảng được nâng lên "đạt" hoàn toàn trong S2-09.

## Cập nhật S2-10 — 2026-12-07 (PARTIAL)

Dòng gốc giữ nguyên lịch sử. Trạng thái hiện tại theo S2-10: AC-08-2, AC-08-7, AC-08-8, AC-08-11 có kiểm thử Level A được liệt kê trong [S2-10](S2-10_HA_INTEGRATION_VERIFICATION.md) mục 10; AC-09-7 thêm ca quyền người phê duyệt trong HA; AC-09-12 **PARTIAL**: A đã củng cố, B **BLOCKED** (không có môi trường), C **PENDING HARDWARE**.
