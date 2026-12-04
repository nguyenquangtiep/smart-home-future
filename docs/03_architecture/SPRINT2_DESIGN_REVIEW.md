# Sprint 2 — Rà soát thiết kế Realtime và tích hợp IoT

## Hồ sơ phê duyệt chính thức ngày 2026-12-04

Kiểm tra bản ghi phê duyệt: PostgreSQL regression bắt buộc **468 passed, 0 failed, 0 skipped** (275,59 s); Ruff lint/format đạt; eval **7/7**; tài liệu/link/anchor **95/95**; Mermaid render thật **56/56**, gồm render lại sơ đồ kế hoạch sau cập nhật trạng thái. Diff chỉ gồm tài liệu, không source/tests/scripts/CI/dependency/runtime config. Đây là kiểm tra bản ghi và regression, không phải nghiệm thu tính năng Sprint2. CI của commit cuối được ghi ở PR #3.

**Người quyết định:** Chủ dự án, trong vai trò Giám đốc/Product Owner và thẩm quyền phê duyệt cuối cùng.
**Artifact đã duyệt:** PR #3, nhánh `design/sprint2-realtime-iot`, commit `763aa55833f79cfda580f7fd05e3a640a9b81d80`.
**Nguồn ủy quyền:** chỉ đạo “OFFICIAL DIRECTOR AUTHORIZATION” do chủ dự án cung cấp trực tiếp trong hội thoại ChatGPT của dự án ngày 2026-12-04. Đây là ghi nhận ủy quyền con người qua hội thoại, không phải GitHub human-review event. Baseline remote được đối chiếu và không thay đổi so commit đã duyệt.
**Điều kiện bổ sung:** Không có. Phạm vi: phê duyệt thiết kế, không phê duyệt implementation hoặc nghiệm thu cuối Sprint. R1–R5 hiện có trạng thái **RESOLVED AT DESIGN LEVEL** theo kết luận tái review được Giám đốc truyền đạt; không phải runtime-verified. Ma trận PENDING RE-REVIEW bên dưới giữ lịch sử trước quyết định này.

| Quyết định | Nội dung được phê duyệt | Trạng thái |
|---|---|---|
| D1 | Event Hub WebSocket trong tiến trình và snapshot | APPROVED |
| D2 | Auth/quyền đọc hiện hành, revalidation15 s, authorization lease30 s | APPROVED |
| D3 | Xác minh theo bằng chứng, gồm hợp đồng R1–R3 đã sửa | APPROVED |
| D4 | WSS/TLS và bảo vệ credential HA | APPROVED |
| D5 | Giới hạn tài nguyên ban đầu và workload benchmark | APPROVED |
| D6 | Triển khai tăng dần theo Sprint2A–2D | APPROVED |
| D7 | Profile reliability theo capability, chỉ chủ dự án phê duyệt | APPROVED |

Theo ủy quyền, reviewer đã tái review commit trên và kết luận READY FOR OWNER APPROVAL; R1–R5 được giải quyết **ở mức thiết kế**. Không có bằng chứng runtime Sprint2 được suy ra từ quyết định này. ADR0007/0009 chuyển Accepted; ADR0008 giữ Proposed. ADR0009 thay riêng quyết định plaintext WS trong LAN của ADR0004; kiến trúc HA adapter và secret ngoài DB của ADR0004 giữ nguyên.

Các mục chờ duyệt trong nhật ký/ma trận lịch sử phía dưới phản ánh thời điểm trước hồ sơ này, không còn là trạng thái hiện hành. Trạng thái hiện hành: DESIGN APPROVED; chờ quality gates của commit ghi nhận để READY TO MERGE. Không tự merge PR3. Implementation readiness tiếp tục chờ PR quản trị repository riêng được phê duyệt; chưa tạo nhánh quản trị hoặc code Sprint2. P0 vẫn7/18; M-07-1/M-08/M-09 vẫn pending, final acceptance chưa được duyệt.

> **Tóm tắt.** Thiết kế đề xuất giữ backend một tiến trình trong LAN, Home Assistant là adapter có thể thay thế, REST là đường gửi lệnh duy nhất. WebSocket chỉ phân phối trạng thái theo nhà; báo cáo HA phải vượt qua kiểm tra chất lượng, thời gian và correlation mới có thể xác minh lệnh. Hai LLD, kế hoạch 12 task và ma trận AC đã được lập; **chưa triển khai P0-08/P0-09, chưa kiểm HA hay thiết bị thật**. Kết luận thiết kế: **DESIGN READY FOR REVIEW**, chờ chủ dự án quyết định D1…D5, không phải phê duyệt triển khai hay nghiệm thu tính năng.

Ngày review: 2026-12-04. Nguồn chuẩn chi tiết: [LLD P0-08](lld/P0-08_REALTIME_WEBSOCKET.md), [LLD P0-09](lld/P0-09_HOME_ASSISTANT.md), [kế hoạch](../01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md), [AC và truy vết](../08_quality_assurance/SPRINT2_ACCEPTANCE.md). Thuật ngữ và giải thích đầy đủ đặt tại LLD để tránh nhân bản hợp đồng ở nhiều tài liệu.

## 1. Tóm tắt điều hành

Sau Sprint 2 được duyệt và triển khai, người dùng có thể xem đèn đổi trạng thái từ công tắc tay gần như ngay trên dashboard/3D tương lai, và backend có thể điều khiển tập thiết bị qua HA. Lệnh vẫn phải qua phân quyền theo vai trò (RBAC), Policy Engine và xác nhận của owner nếu nhạy cảm. Không thêm microservice, Kubernetes, broker sự kiện hay viết lại Zigbee/Matter.

Hai điểm dễ gây hiểu nhầm đã có hướng xử lý: socket không tự an toàn nhờ middleware HTTP, và HA service success không chứng minh thiết bị đã đổi. Thiết kế giải quyết bằng kiểm quyền suốt kết nối và evidence quality — chất lượng bằng chứng — mặc định không tin nguồn chưa được kiểm. Tài nguyên hữu hạn, client chậm bị ngắt và đồng bộ lại; sự cố mạng không dẫn đến tự gửi lại lệnh chưa rõ kết quả.

Chủ dự án cần quyết định phương án transport và mức bảo đảm, chưa cần cung cấp token. Thiếu HA lab và thiết bị thật chỉ chặn kiểm B/C ở giai đoạn tương ứng, không chặn việc review thiết kế. Rủi ro M-07-1 của Sprint 1 vẫn chờ benchmark máy đích trước triển khai/pilot.

Các chữ viết tắt dùng chung trong bộ tài liệu:

| Thuật ngữ | Giải thích trong dự án |
|---|---|
| API — Application Programming Interface | Giao diện để các phần mềm trao đổi; REST là cách dùng các endpoint HTTP để đọc dữ liệu/gửi yêu cầu |
| LAN — Local Area Network | Mạng cục bộ trong nhà; có LAN không bảo đảm Internet hay cloud hãng còn hoạt động |
| WS / WSS | WebSocket / WebSocket qua đường truyền mã hóa TLS; browser stream và kết nối HA là hai socket riêng |
| TLS — Transport Layer Security | Giao thức bảo vệ đường truyền; CA là tổ chức hoặc bộ chứng thư tin cậy dùng kiểm danh tính server |
| HA — Home Assistant | Nền tảng tích hợp thiết bị được dùng như adapter, không thay backend nghiệp vụ |
| LLD — Low-Level Design | Thiết kế chi tiết đủ contract, thuật toán, lỗi và test để triển khai; ADR là bản ghi quyết định kiến trúc |
| DTO — Data Transfer Object | Đối tượng dữ liệu chọn trường để truyền, không phải model mutable đang được execution cập nhật |
| Snapshot / projection | Ảnh chụp dữ liệu tại một mốc / bản biểu diễn dữ liệu phục vụ view; không phải lịch sử sự kiện bền |
| Heartbeat / backpressure | Tín hiệu kiểm tra kết nối sống / kiểm soát khi bên nhận xử lý chậm hơn tốc độ gửi |
| Idempotency / correlation | Gửi lại cùng yêu cầu không thực hiện trùng / thông tin liên hệ báo cáo với lệnh, không tự chứng minh kết quả vật lý |
| RSS — Resident Set Size | Bộ nhớ vật lý tiến trình đang dùng; cần đo cùng queue/CPU/task khi kiểm tải |

## 2. Hiện trạng dự án

| Mục xác minh | Kết quả / bằng chứng |
|---|---|
| Working tree trước thực hiện | Sạch (`git status --short` rỗng), nhánh `main`; không có thay đổi người dùng bị ghi đè |
| Fetch và baseline | `git fetch origin` thành công; HEAD và origin/main đều `5cdb65af61f30a02c4a8866e6973bb06a8fa55d8`; khớp baseline được giao, không có khác biệt |
| PR #2 | [Đã merge](https://github.com/nguyenquangtiep/smart-home-future/pull/2) lúc 2026-12-04 07:08:51 UTC; merge SHA đúng baseline. Body PR còn số438 của vòng cũ; baseline cuối và tài liệu nghiệm thu ghi456, không dùng body cũ để thay số cuối |
| CI main | [Run 47286865025](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47286865025), SHA baseline, success; jobs `checks` và `docker` đều success, hoàn tất 07:11:53 UTC |
| Sprint 1 | P0-01…07 đã triển khai/nghiệm thu trong phạm vi đã ghi; 456 test ở baseline. M-07-1 **PENDING TARGET HARDWARE**, không thay bằng số đo máy dev |
| Nhánh review | `design/sprint2-realtime-iot`, tạo từ origin/main mới fetch |
| Hướng dẫn | Root `AGENTS.md` tồn tại; không thấy CLAUDE.md hay AGENTS con áp dụng trong cây project. Bổ sung chính sách ngôn ngữ duy nhất vào AGENTS, bảo toàn hướng dẫn cũ |
| Chức năng hiện tại | StateStore và simulator, ControlService, PG config/auth, REST và agent mẫu có code; WS và HA chưa có; bootstrap chủ động từ chối kind HA |

Đã đối chiếu README, ARCHITECTURE/ROADMAP/PROGRESS, nghiệm thu/review Sprint 1, IoT/DB/security/testing/traceability, ADR0001/0003…0007 và hai LLD Sprint 1. Đọc gateway/domain/control/auth/API/persistence/bootstrap cùng test startup, state, verification, auth, config và kiểm tài liệu. Những đoạn stale liên quan trực tiếp được sửa ở tài liệu hiện hành; lịch sử nghiệm thu/review cũ giữ nguyên.

## 3. Mục tiêu Sprint 2

P0-08: nhận snapshot và cập nhật trạng thái/lệnh/cảnh báo theo nhà, không rò dữ liệu chéo hộ, mục tiêu LAN≤500 ms sau backend nhận report. P0-09: adapter HA qua WebSocket, mapping tám domain trong tập con đã định nghĩa, lifecycle/reconnect và xác minh có căn cứ. Hỗ trợ frontend/3D tương lai bằng DTO nội bộ; không đưa schema HA lên UI.

Tách rõ trạng thái: **đã thiết kế** không đồng nghĩa **đã triển khai**, test regression không đồng nghĩa **đã kiểm thử Sprint 2**, và chưa có **nghiệm thu vật lý**. Các trạng thái máy đọc dùng giá trị tiếng Anh, giải thích cho người đọc bằng tiếng Việt.

## 4. Phạm vi và ngoài phạm vi

| Trong giai đoạn này | Trong triển khai Sprint 2 sau duyệt | Ngoài Sprint 2 |
|---|---|---|
| Nghiên cứu official docs, LLD, security/reliability, compatibility, task/AC/test plan, ADR Proposed, PR review | Event contracts/hub/WS auth, HA client/mapping/evidence/recovery, A/B tests, hướng dẫn C | Web dashboard/3D, AI thật, automation nâng cao, import YAML P0-10, production topology P0-17, commercial/multi-instance |
| Ghi chính sách ngôn ngữ lâu dài | Khai báo dependency client WebSocket trực tiếp, cấu hình bảo mật cần thiết | Redis/Kafka/RabbitMQ, MQTT/Matter/LAN adapters mới, tự viết giao thức IoT |

PR này không sửa source, test, dependency, migration hoặc cấu hình runtime. Không kết nối HA/thiết bị thật và không merge PR. Việc chạy regression dùng simulator và PostgreSQL thử nghiệm riêng.

## 5. Kiến trúc đề xuất

```mermaid
flowchart LR
    U["Client tương lai<br/>Dashboard / Digital Twin"] -->|"REST command"| A["API + Auth/RBAC<br/>đã có"]
    A --> C["Policy + ControlService<br/>đã có, mở rộng S2-01/08"]
    C --> G["DeviceGateway<br/>đã có"]
    G --> H["HA Adapter<br/>S2-05…09"]
    H --> HA["Home Assistant trong LAN<br/>cần lab/pilot"]
    C --> P["PostgreSQL<br/>đã có"]
    C --> E["Projection + Event Hub<br/>S2-01/02"]
    E --> W["WS theo nhà + kiểm quyền<br/>S2-03/04"]
    W --> U
```
*Hình 1. Kiến trúc Sprint 2 đề xuất, giữ modular monolith — một ứng dụng có các module ranh giới rõ. HA không sở hữu identity, config, policy hoặc AI của dự án.*

ControlService sở hữu trạng thái lệnh, StateStore sở hữu quan sát; projection chỉ là bản chọn trường để phân phối. DB giữ lệnh/audit/config/session, không giữ token HA hoặc stream replay. Bootstrap giữ instance lock, recovery và lifecycle; shutdown đóng các tác vụ trước store. Adapter tương lai thay HA qua DeviceGateway, không viết lại nghiệp vụ.

## 6. Thiết kế WebSocket Realtime

[LLD P0-08](lld/P0-08_REALTIME_WEBSOCKET.md) định nghĩa endpoint, envelope v1, bốn payload cùng JSON mẫu, seq theo nhà/epoch, snapshot/attach nguyên tử, reconnect/resync và giới hạn tài nguyên. Queue có cả trần count và byte; quá tải đóng client chậm 1013 thay vì chặn control. Lệnh giữ REST, Idempotency-Key và CSRF — token chống yêu cầu ghi giả mạo — hiện tại.

Snapshot chứa đủ DeviceView, active command và alert tại cursor; client bị ngắt dùng snapshot mới và REST command ID để đối soát kết quả đã bỏ lỡ. Không hứa giao mọi sự kiện quá khứ. Quota64 tổng/32 nhà/4 phiên và auth lease 30 s là đề xuất có task/test/measurement, không tuyên bố đã đo tốt. API event không chứa audit, membership, key idempotency hoặc danh tính cá nhân không cần thiết.

## 7. Thiết kế Home Assistant Adapter

[LLD P0-09](lld/P0-09_HOME_ASSISTANT.md) ghi official sources/redirects/ngày đọc, phân biệt documented/experimental/unresolved; không biết version pilot và chưa thực nghiệm. Receive loop riêng tách result routing khỏi xử lý report để không deadlock khi report đến trước service result. Subscribe trước get_states, buffer có trần rồi merge watermark; reconnect tạo epoch mới và không gửi lại command.

Mapping tám loại phụ thuộc feature, unit, profile của từng entity. Đặc biệt brightness dùng %, climate setpoint không phải nhiệt độ phòng, binary_sensor door không tự thành occupancy. `unknown`, `unavailable` và `assumed_state` không biến thành false/0 hay physical success. Quality tổng quát và connectivity timestamp riêng là phần mở rộng hợp đồng có lý do, không kéo model HA vào domain. Trạng thái mock/lab/physical được ghi riêng; không có tương thích phổ quát.

## 8. Phân tích bảo mật

Các ranh giới: browser↔backend; backend↔DB/env; backend↔HA; HA↔device/cloud. Browser cookie gửi tự động có rủi ro CSWSH — trang khác chiếm socket để đọc dữ liệu — nên Origin phải kiểm ngay handshake. Mỗi phiên/membership tiếp tục kiểm trong kết nối; server traffic không gia hạn session idle. Lỗi DB khi kiểm quyền phải đóng stream, không dùng cache quyền vô hạn.

HA token chỉ từ env qua SecretStr/resolver exact, không raw token trong DB/log/fixture/PR. WSS có kiểm CA/hostname được đề xuất cả LAN; token plaintext qua WS có thể bị nghe lén/MITM — kẻ đứng giữa sửa hoặc đọc lưu lượng — nên exception chỉ local/test loopback. URL allowlist, pin địa chỉ DNS đã kiểm và không redirect để chặn SSRF — truy cập mạng ngoài ý định do cấu hình/đầu vào độc hại. HA non-admin chuyên dụng vẫn có quyền entity rộng ở nhiều cấu hình: không gọi đó là token scoped an toàn tuyệt đối.

Sự cố hoặc người dùng điều khiển bằng HA UI có thể đi ngoài Policy Engine dự án; adapter không thể ngăn mọi đường điều khiển HA. Không trao token cho frontend/AI, không endpoint service proxy tùy ý. Cần chủ nhà hiểu trust boundary và giới hạn báo cáo state; các phát hiện chi tiết ở §10.

## 9. Các tình huống lỗi và cơ chế phục hồi

| Lỗi | Phục hồi / hành vi | Không được kết luận sai |
|---|---|---|
| Browser chậm/mất socket | Cắt queue có trần, reconnect full jitter, snapshot mới | Browser offline không đồng nghĩa thiết bị offline |
| Quyền hết/DB auth lỗi | Stop send, đóng4401 hoặc1011; login/check session lại qua REST | Heartbeat không duy trì quyền vô hạn |
| HA service accepted nhưng im lặng | Chờ acceptable report đến deadline rồi timed_out | Ack không physical success |
| Socket HA mất sau send | Offline adapter, unknown outcome, không retry; reconnect+snapshot | Không coi chưa nhận ACK là chắc chưa tác động |
| State assumed/optimistic/old | Giữ confirmed value cũ kèm unknown/stale, quarantine nếu timestamp lỗi | Không viết desired vào confirmed |
| HA hoặc device trở lại | Sync/merge rồi online bằng connectivity timestamp riêng | Không sửa observed_at cũ thành giờ hiện tại |
| Backend restart | INTERRUPTED không resend, cache trống rồi sync, stream_id mới | Snapshot sau restart không hồi sinh command |
| DB lỗi sau tác động | Giữ evidence RAM theo Sprint1, log/cảnh báo storage; recover lần sau | Stream runtime không cam kết DB đã ghi hết |

Chi tiết timeout, backoff có jitter — thời gian chờ ngẫu nhiên tránh các kết nối dồn lại — và state machine ở LLD09 §3/5; cleanup ở LLD08 §6. Không tự sửa triển khai production để vượt failure test.

## 10. Danh sách rủi ro và phát hiện

Mức Critical/High/Medium/Low là mức ảnh hưởng nếu triển khai thiếu biện pháp. Đây không phải tuyên bố Sprint 1 simulator đang điều khiển thiết bị thật sai. Không còn vấn đề kỹ thuật chưa có phương án ngăn hoàn tất **thiết kế**; phê duyệt và evidence còn thiếu có cổng riêng.

| ID / mức / loại | Vấn đề là gì? Nguyên nhân là gì? | Ảnh hưởng thế nào? | Phương án xử lý | Giai đoạn | Kiểm chứng |
|---|---|---|---|---|---|
| R2-C01 · Critical · chặn triển khai an toàn | HA state optimistic/assumed có thể bị coi confirmed; source hiện không thể hiện quality, nhánh adopt đọc Observation | Báo succeeded giả, người dùng tin thiết bị/khóa đã đổi | D3: quality fail-closed, cùng predicate verify/adopt, profile nguồn; không physical claim | S2-01/07/08 trước real dispatch | AC-09-5/6/8, M-09 C |
| R2-H01 · High · chặn triển khai bảo mật | HTTP Request dependency không bảo vệ WS hoặc không phát hiện revoked session | Rò hiện diện/trạng thái hoặc giữ quyền sau logout | WS dependency riêng, Origin/session/membership, lease có trần, invalidation | S2-03/04 | AC-08-7/8/9, PG CLI revoke |
| R2-H02 · High · chặn triển khai bảo mật | Token qua WS plaintext; accepted0004 ghi ws LAN | Kẻ trên mạng lấy quyền HA, bypass policy qua HA API | ADR0009 Proposed WSS, certificate validation; WS chỉ loopback test; secret redaction | D4 trước S2-05/06, trước B/C | AC-09-10, TLS sai phải reject |
| R2-H03 · High · chặn triển khai reliability | Snapshot trước subscribe, await giữa capture, mutable DTO hoặc unknown resend | Bỏ state hoặc lặp lệnh có tác động | Attach/projection nguyên tử, merge HA buffer/watermark, typed unknown không resend | S2-01/02/06/08/09 | AC-08-3/5, AC-09-3/8/9 |
| R2-H04 · High · chặn kiểm chứng vật lý | Chưa model/firmware/HA version/profile và hardware | Không biết độ trễ/physical feedback hoặc phụ thuộc cloud | Phân tầng A/B/C, chọn đèn/ổ không tải/sensor trước; thiết bị nguy hiểm có quy trình riêng | S2-10/12, C khi có phần cứng | M-09-1…4, versioned compatibility |
| R2-H05 · High · tồn đọng Sprint1 | M-07-1 chưa đo Argon2id trên máy đích | Máy yếu có thể chậm/cạn tài nguyên login ảnh hưởng loop | Giữ gate benchmark trước P0-17/18; không đổi tham số từ CI | Máy đích trước deployment | Benchmark scripts/bench_argon2.py theo nghiệm thu S1 |
| R2-M01 · Medium · chặn nghiệm thu triển khai | Queue/task/handshake vô hạn hoặc sync report chặn receive loop | Cạn RAM, slow consumer chặn control hoặc deadlock ACK | Count+bytes limits, single reader/Future router, timeout/cleanup, admission quotas | S2-02/04/06/11 | AC-08-6/10, AC-09-11, M-08-2/3 |
| R2-M02 · Medium · rủi ro còn lại | Context không được integration truyền, đồng hồ lệch, state_match cùng giá trị do người khác | Bằng chứng yếu hoặc lệnh thật timeout | Giữ foreign context, NTP/quarantine, nhãn verification yếu, không hứa causation/vật lý | S2-07/08, B/C; theo dõi pilot | AC-09-6/8, M-09; không đủ thì untrusted |
| R2-M03 · Medium · rủi ro hoãn có kiểm soát | Audit sau tác động best effort và stream không replay; DB/mạng lỗi | Thiếu dòng audit hoặc bỏ cảnh báo đã resolved | Không hứa durable event; log storage degraded, đối soát REST; observability P0-16 | Giữ semantics S1, S2-04/11 và P0-16 | AC-08-5/9, AC-09-9/11 |
| R2-M04 · Medium · rủi ro còn lại | Tài khoản HA mặc định có quyền entity rộng; HA UI/automation là đường riêng | Token lộ ảnh hưởng rộng, policy dự án không bao mọi tác động | Non-admin riêng, không token frontend/LLM, TLS/network isolation, ghi rõ external changes | S2-05/06/11, lab và pilot | AC-09-7/10, kiểm quyền non-admin B |
| R2-L01 · Low · hoãn ngoài phạm vi | Settings.device_gateway legacy và tài liệu stale dễ bị hiểu là nguồn config; lệnh chờ expire lazy | Chọn adapter sai hoặc hiển thị quá hạn trễ | Factory theo HomeConfig; preload/expire active projection và stale timer; không refactor auth/store ổn định | S2-01/05; docs trong PR này | Startup regression, AC-08-2/4, AC-09-1 |

Design blocker: chỉ còn lựa chọn cần owner D1…D5; không cần token/phần cứng để đọc/duyệt. Implementation blocker: chưa duyệt ADR0007/0009 và toàn bộ task chưa code. Physical validation blocker: thiếu HA/máy đích/model, quy trình nguy hiểm chưa duyệt. Deferred risk: durable replay, wider HA account rights, audit best effort, multi-instance và production topology theo sprint sau; không bị che bằng một chữ PASS.

## 11. Đánh giá tương thích với Sprint 1

| Thành phần | Hiện trạng | Thay đổi cần thiết | Lý do | Rủi ro | Kiểm thử hồi quy |
|---|---|---|---|---|---|
| DeviceGateway | send→correlation/None và subscribe | Giữ chữ ký; lifecycle protocol riêng, typed unknown exception | HA có kết nối dài và kết quả không chắc | GatewayError sai semantics | Simulator/ACK timeout/send-before-report |
| GatewayConnection | kind HA đã có, URL/secret_ref/enabled trong DB | Validate URL/ref theo adapter, tôn trọng enabled | Không cần migration kind mới | Legacy settings override DB | HomeConfig roundtrip/startup |
| Device | ID toàn cục, gateway instance/external_ref | Giữ model, mapping per gateway; multi-entity dùng Device riêng | Không khóa nghiệp vụ vào HA | Entity rename, same ref khác nhà | Config FK/unique, ID history |
| StateReport | Chưa quality và connectivity timestamp riêng | Thêm optional evidence/connectivity_at, scoped listener | Unknown/assumed và reconnect đúng | Default reported quá tin | Source simulated, invalid/foreign report |
| StateStore | Cache, monotonic theo observed_at; equal timestamp vẫn nhận | Quality marker/receipt, guard out-of-order/tie adapter; giữ confirmed cũ | Không giả tươi hoặc confirmed | REST status thay khi unreliable | State/view/pending/stale/unknown/offline |
| ControlService | Chủ lệnh, hooks chưa có | Synchronous capture sink, check scope trước apply | Projection không lệch/foreign cache | Await interleaving | Unit execution/hardening/issue_repro |
| Execution Engine | Correlation/state_match, adopt sớm đã có | Cùng predicate quality/time cả hai đường; unknown ack vẫn chờ | Không success giả | Late ACK ghi đè terminal | Report-before-result, late/duplicate, no resend |
| PostgreSQL Persistence | 0001…0003, durable gates, instance lock | Query scoped preload active/awaiting; không migration dự kiến | Snapshot sau restart đủ | Backlog vô hạn, gọi DB khi attach | Memory/PG contract, migrations frozen, restart |
| HomeConfigStore | DB nguồn chuẩn, CLI ghi khi app dừng | Giữ nguyên; lab seed qua interface lúc app dừng | Không kéo P0-10 vào Sprint2 | Runtime capability tự ghi config | Config version/FK/seed/instance lock |
| Authentication | Session cookie, AuthService.authenticate touch idle | Revalidate by session ID không touch; post-commit invalidation | Socket lâu dài không giữ token/idle vô hạn | Duplicate logic hết hạn | Auth expiry/revoke/password/cancellation |
| RBAC | MembershipSource dynamic, owner-only audit | Đọc lại cho stream, close role change | Cô lập/lifetime quyền | Window cập nhật ngoài process | Role/home matrix, remove/demote CLI |
| Startup | build_control chỉ simulator, recover+snapshot+reconcile | Factory/supervisor start sau listeners; degraded timeout | HA không có initial seed trong code | Reconcile trước ready | StartupError/config-empty/offline/restart |
| Shutdown | lifespan hiện đóng stores, không lifecycle gateway | Stop/join streams/gateways/control task trước stores | Không use-after-close hoặc leak | Cancellation nửa chừng | Partial startup fail, stop mọi state |
| Simulator | Source simulated, delayed-report tasks | Lifecycle cleanup, explicit simulated quality, no-op start | Bảo toàn dev/tests | Real/simulated nhầm | Toàn bộ simulator/API/eval hiện có |
| Agent prototype | Intent luật, không gọi gateway/control | Không nối HA/WS vào agent | P0-15 chưa làm, boundary giữ | Tạo bypass tiện demo | Graph/tools/eval và import review |
| REST API | Idempotency/CSRF/error contracts ổn định | Giữ endpoints/status, thêm quality fields optional vào DeviceView | UI hiểu state không tin cậy | Strict client không chấp nhận field mới | API response/assertions, schema/version review |
| Configuration | SMARTHOME_, kind thực từ DB | HA_TOKEN SecretStr, URL/trust/limits; legacy field không chọn thay DB | Cấu hình bảo mật tường minh | Fail-open/insecure local lan sang prod | Environment gate, missing secret, invalid limit |
| Security/audit logs | Metadata/path, append-only, post-effect best effort | Log WS/HA code/count, không wire/token; lifecycle audit tối thiểu | Có chẩn đoán mà không lộ bí mật | Exception chứa auth/state/user | Sentinel redaction, audit append-only/PG failure |

Chỉ xử lý debt có liên quan trực tiếp ở bảng này. Không đổi migration đã áp dụng, không dọn vòng import lịch sử hay đổi policy/DB cho đẹp thiết kế.

## 12. Chiến lược kiểm thử

A: protocol fixtures và clock giả xác định kết quả, regression simulator/PG chạy CI. B: HA dev instance thật, tài khoản non-admin, WSS/CA, demo entities, pinned image digest và ha_version; ghi integration-tested riêng. C: người quan sát thiết bị an toàn, model/firmware và bằng chứng vật lý riêng; khóa/tải lớn chờ quy trình. Không tầng nào thay tầng khác.

M-08 định nghĩa t0 lúc ControlService nhận report, t1 lúc client parse xong, LAN tách máy phải ghi sai số clock. Workload chuẩn 8 client/10 thiết bị/10 report mỗi giây, 10 phút; mọi mẫu≤500 ms, có p50/p95/p99/max và loss. Tải64 client, queue/resource cap và event-loop probe riêng, không đổi latency requirement thành trung bình. M-07-1 và các M-08/M-09 chưa đo máy đích giữ trạng thái pending.

### Kết quả quality gates của PR thiết kế

Kết quả cuối ngày 2026-12-04 được ghi dưới đây. Lần chạy đầu thiếu dependency Argon2; đã cài đúng `.[dev]` vào .venv, không đổi pyproject. PostgreSQL mặc định cần mật khẩu nên không dùng hay sửa DB đó; tạo cụm PG18 thử nghiệm riêng chỉ loopback55432. Lần chạy giữa lúc soạn tài liệu có 3 lỗi link tới file đang được tạo; bản hoàn chỉnh đã đạt, không sửa test hoặc production để che lỗi.

| Kiểm tra | Kết quả thực tế / giới hạn |
|---|---|
| Baseline Git/PR2/main CI | Đã xác minh như §2 |
| Ruff lint/format | `.venv/Scripts/ruff.exe check .` đạt; `format --check .` đạt, 131 file đã đúng định dạng |
| pytest với PG bắt buộc | Python 3.12.6, PG18 thử nghiệm tại127.0.0.1:55432, `SMARTHOME_REQUIRE_POSTGRES=1`: **468 passed, 0 failed, 0 skipped**, 286,57 s. Lệnh `python -m pytest -rs --tb=short -o cache_dir=<thư mục tạm>`; cache tạm tránh quyền ghi cache cũ, không đổi lựa chọn test |
| Eval | `python eval/scripts/run_eval.py`: **7/7** |
| Link/anchor/Markdown | `tests/unit/test_docs.py`: **95 passed** sau cập nhật cuối; kiểm bổ sung đủ30 AC/M duy nhất,10 JSON mẫu parse được, không fence lỗi/Unicode hỏng, không secret pattern phát hiện; toàn bộ21 file thay đổi đều .md. Hai phân cách bảng lịch sử trong IMPLEMENTATION_LOG đã tồn tại ở baseline, không mở rộng phạm vi sửa |
| Mermaid render thật | `python scripts/render_mermaid.py --mmdc <mmdc.cmd> --out <thư mục tạm>` với mermaid-cli11.17.1 + Chromium: **56/56** SVG hợp lệ; artifact CI sẽ tạo `mermaid-svg` khi push |
| Diff và truy vết | `git diff --check` đạt; source/tests/dependencies/migrations không đổi; soát thủ công terminology, assumptions, ADR Proposed và ma trận dương/âm/biên hoàn tất |
| HA A/B/C, M-08/M-09 | Chưa chạy, tính năng chưa code; không nằm trong kiểm chứng PR thiết kế |
| Docker local | Daemon không chạy; PR chỉ docs. Main CI đã kiểm Docker ở baseline, CI nhánh sẽ kiểm sau push |
| M-07-1 | PENDING TARGET HARDWARE; giữ gate trước P0-17/P0-18 |

Baseline có456 test; thêm6 tài liệu làm tăng12 kiểm tra tài liệu tự sinh (link và Mermaid mỗi file), thành468. Không thêm test chức năng Sprint 2. Kết quả CI nhánh xem tại PR để luôn gắn đúng SHA, không dùng success main thay cho CI nhánh.

## 13. Kế hoạch triển khai

[Kế hoạch chi tiết](../01_project_management/SPRINT2_IMPLEMENTATION_PLAN.md) có12 task với objective/scope/non-scope/files/dependencies/approach/AC/test/risk/DoD và đồ thị phụ thuộc. Thứ tự: contract trước; hub/auth/lifecycle/mapping là các nhánh độc lập; delivery và HA dispatch/recovery tiếp theo; tích hợp A/B, security/load và nghiệm thu cuối. Mỗi task là diff review độc lập, không một PR lớn trộn auth/HA/UI.

Không bắt buộc HA nhà thật để viết A; lab fixture seed qua HomeConfigStore khi app dừng nên không cần triển khai importer sớm. Chưa có ước lượng ngày/công khi chưa biết môi trường; sau approval người triển khai cập nhật kế hoạch dựa số đo và lab availability.

## 14. Tiêu chí nghiệm thu

[Ma trận AC](../08_quality_assurance/SPRINT2_ACCEPTANCE.md) có AC-08-1…11, AC-09-1…12, M-08-1…3 và M-09-1…4. Mỗi dòng liên kết FR/NFR/task, hành vi, dương/âm/biên, cách kiểm, evidence và trạng thái ban đầu. Không PASS cho unimplemented/untested. Điều kiện cốt lõi: không cross-home leak, không success từ service result, không assumed confirmation, không duplicate resend, không slow-client block, không token DB/log và latency có số đo đúng môi trường.

## 15. Các vấn đề chưa thống nhất

Đây là các lựa chọn cần chủ dự án duyệt, khuyến nghị đã đủ cụ thể để review; chưa có lựa chọn nào được tự ghi Accepted.

| ID | Vấn đề / phương án | Ưu và nhược | Khuyến nghị / lý do | Nếu chọn khác / cổng |
|---|---|---|---|---|
| D1 | WebSocket snapshot trong tiến trình; SSE; polling; broker/replay | WS kiểm connection rõ nhưng phải lifecycle; SSE hợp một chiều nhưng vẫn cần cursor/auth; polling dễ nhưng tốn tải; replay bền nhiều hạ tầng | WS không replay bền, snapshot+REST recovery, phù hợp ADR0001 và pilot | SSE đổi transport/tests; replay cần ADR/event-log mới; trước S2-02/04, ADR0007 |
| D2 | DTO tối thiểu cả ba vai trò + lease15/30 s; per-send DB; stream quyền chi tiết | Một projection dễ chứng minh no-gap, cửa sổ revoke≤30 s; per-send DB chặt hơn nhưng tăng tải; lọc từng vai trò cần cursor riêng | Projection tối thiểu như REST read hiện có, revalidate không touch idle, close role change | Phân quyền field cần đổi scope/contract, kiểm DB từng send cần đo; trước S2-03, vẫn giữ ADR0005 trần60 s |
| D3 | Quality tổng quát/profile fail-closed; filter adapter-only; bắt cảm biến độc lập | Core quality chặn cả adopt và adapter sau, thêm regression; filter ít code nhưng dễ bypass; cảm biến mạnh nhưng thiếu hardware | Quality + receipt/connectivity timestamps, profile thật chỉ sau evidence; không physical claim | Cần sửa LLD/verification nếu chọn filter; physical-only tăng hardware/scope; trước S2-01 phần evidence/S2-07/08, ADR0009 |
| D4 | WSS+CA mặc định, WS chỉ local/test loopback; WS trusted LAN; tunnel riêng | WSS bảo vệ token nhưng cần CA/proxy; WS đơn giản nhưng plaintext; tunnel thêm vận hành | WSS, secret env exact, non-admin riêng, ADR0009 partial supersession | Giữ WS LAN phải chấp nhận risk token và thiết kế bổ sung, không tự bypass security gate; trước S2-05/06 và lab/device |
| D5 | Quota/workload/latency và phạm vi pilot; trần cao hơn; bắt mọi loại physical | Giới hạn đề xuất có budget và dễ đo, có thể từ chối tải lớn; trần cao tăng RAM/CPU; mọi loại vật lý cần thêm phần cứng/quy trình | 64/32/4 connections, 128 event/256KiB, ≤500ms workload chuẩn; C ưu tiên đèn/ổ không tải/sensor | Khác số phải cập nhật limits/AC và đo; C loại nguy hiểm cần quy trình; trước implementation limits và nghiệm thu |

Thông tin còn thiếu: HA đã cài chưa/phiên bản, topology LAN/DNS/CA, máy backend đích và client đo, danh sách entity/domain/feature đã khử bí mật, model/firmware/integration và local/cloud dependence, HA lab/thiết bị sẵn có. Owner cấu hình credential trực tiếp trong hệ vận hành, **không gửi token qua chat hoặc GitHub**.

## 16. Nhật ký quyết định

| Ngày | Nội dung | Trạng thái |
|---|---|---|
| 2026-12-04 | Xác minh origin/main/PR2/CI; baseline không đổi | Đã xác minh |
| 2026-12-04 | Giữ accepted0001/0003/0004/0005/0006; HA là adapter, REST là đường lệnh | Giữ nguyên quyết định cốt lõi |
| 2026-12-04 | Làm rõ ADR0007 WS contract/security/limits | Proposed, chờ D1/D2/D5 |
| 2026-12-04 | Tạo ADR0009 thay riêng điều khoản transport của0004 khi được duyệt; quality boundary tổng quát | Proposed, chờ D3/D4; chưa supersede thực tế |
| 2026-12-04 | Ghi ngôn ngữ engineering English/documentation tiếng Việt vào AGENTS | Đã ghi chính sách theo yêu cầu chủ dự án |
| 2026-12-04 | Không implement production, không cộng P0 progress, M-07-1 còn mở | Ràng buộc tiếp tục |

## 17. Danh sách kiểm tra phê duyệt thiết kế

- [x] Baseline sạch và mới được kiểm, PR2 merge/main CI có URL và SHA.
- [x] Có hai LLD, schema/race/auth/lifecycle/capability/evidence/security được phân tích.
- [x] Có compatibility matrix, 12 task, traceability và AC/M đo được.
- [x] Có official sources, phân biệt tài liệu mô tả và thực nghiệm chưa có.
- [x] Có mức A/B/C, hardware pending, không universal/offline/physical claim.
- [x] Quy chuẩn lâu dài nằm tại [AGENTS.md](../../AGENTS.md), không nhân bản policy.
- [ ] Chủ dự án duyệt D1…D5/ADR0007/ADR0009 hoặc yêu cầu sửa cụ thể.
- [ ] Tính năng được triển khai/kiểm thử/nghiệm thu: **ngoài giai đoạn thiết kế, chưa làm**.

Quality gate cuối và thông tin PR nằm ở §12 và PR; kết luận **DESIGN READY FOR REVIEW** chỉ nói tài liệu sẵn sàng cho chủ dự án xem xét. Bước tiếp: đọc tóm tắt và §15, chọn/đổi từng D, ghi quyết định vào PR; sau approval mới lên nhánh implementation task đầu, không merge tự động.

## 18. Ma trận xử lý review R1–R5

Kiểm tra bản hiệu chỉnh: pytest với PostgreSQL bắt buộc đạt **468/468**, không skip (259,05 s); Ruff lint/format đạt; eval **7/7**; test tài liệu **95/95**; Mermaid CLI render thật **56/56**; git diff --check đạt. Chỉ 7 tài liệu hiện hữu thay đổi, không source/migration hoặc di chuyển file. Kết quả này kiểm regression và tài liệu, không kiểm chứng độc lập logic Sprint 2 chưa triển khai. M-07-1/M-08/M-09 vẫn pending theo môi trường tương ứng.

Baseline tái kiểm: remote branch/HEAD vẫn511f607, PR3 OPEN, CI cũ thành công, working tree sạch; không có thay đổi người dùng cần giữ riêng. Source execution hiện mở pending trước save và thời hạn chờ được task quản lý; PR này chỉ sửa hợp đồng thiết kế, không sửa hành vi code đó.

| Mã finding | Mức độ | Vấn đề | Phương án xử lý | Tài liệu ảnh hưởng | Tiêu chí nghiệm thu | Giới hạn còn lại | Trạng thái |
|---|---|---|---|---|---|---|---|
| R1 | High | Report có thể verify trước gửi hoặc quá hạn | Gate sau durable tại send entry, receipt/baseline monotonic và deadline tuyệt đối kiểm mỗi đường | LLD09 §10, kế hoạch, AC | AC-09-6/8 | Chưa code/kiểm độc lập | DESIGN REVISED — PENDING RE-REVIEW |
| R2 | High | Retained observation vẫn được adopt sau invalidation | Candidate tách display, predicate chung quality/connectivity/epoch/generation/profile, không sửa terminal lịch sử | LLD08/09, ADR0009, AC | AC-09-5/6/8 | Chưa regression hành vi mới | DESIGN REVISED — PENDING RE-REVIEW |
| R3 | High | Entity timestamp bị hiểu thành freshness mọi capability | Ordering watermark riêng, freshness bảo thủ; same-value/external WS cần B theo version | LLD09 §10, AC, traceability | AC-09-3/4/5/12 | HA pilot/version và external behavior chưa kiểm | DESIGN REVISED — PENDING RE-REVIEW |
| R4 | Medium | Profile thiếu lifecycle và qualification bị vòng lặp trust | Qualification untrusted qua REST/policy; quan sát vật lý riêng; owner duyệt capability/fingerprint | LLD09 §10, ADR0009, kế hoạch | AC-09-10/12, M-09 | Hardware/profile approval còn thiếu | DESIGN REVISED — PENDING RE-REVIEW |
| R5 | Medium | 12 task khó giao tăng dần | Mốc2A…2D giữ nguyên task/scope, climate không tự có on_off, compatibility từng tầng | Kế hoạch §4/5, AC, traceability | AC-09-4/12 và toàn AC gốc | Chưa triển khai mốc nào | DESIGN REVISED — PENDING RE-REVIEW |

Chủ dự án đã đồng ý hướng tổ chức tài liệu theo bộ phận và reports/ cho PR riêng sau PR3 được duyệt/merge; không tái cấu trúc hoặc chuyển file ở đây. ADR0007/0009 vẫn Proposed, P0 vẫn7/18. Verdict của hiệu chỉnh: DESIGN READY FOR RE-REVIEW, không có nghĩa các finding đã được kiểm chứng độc lập.
