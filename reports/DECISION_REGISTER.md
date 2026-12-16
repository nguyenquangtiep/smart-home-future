# Sổ chỉ mục quyết định

> **Tóm tắt.** ADR vẫn là nguồn chuẩn kiến trúc. Bảng này chỉ dẫn đến quyết định, không sao chép một ADR thứ hai hoặc giả phê duyệt.

| ID | Chủ thể / phạm vi | Người quyết định, ngày, trạng thái | Nguồn và khi xem lại |
|---|---|---|---|
| D1–D7 | WS/hub, quyền15/30s, evidenceR1–R3, WSS/secrets, limits/workload, mốc2A–2D, profile theo capability | Giám đốc,2026-12-04, APPROVED thiết kế tại763aa558; không nghiệm thu implementation | [Hồ sơ chính thức](../docs/03_architecture/SPRINT2_DESIGN_REVIEW.md); đổi scope/trust/kiến trúc lớn phải xem lại |
| ADR0007 | Realtime trong tiến trình, snapshot thay replay bền | Accepted theo D1/D2/D5 | [ADR0007](../docs/03_architecture/adr/0007-realtime-websocket-per-home.md); xem lại khi multi-instance hoặc durable event cần thiết |
| ADR0009 | WSS và chất lượng bằng chứng | Accepted; thay riêng plaintext transport của0004 | [ADR0009](../docs/03_architecture/adr/0009-ha-transport-evidence-boundary.md); giữ HA adapter, xem lại khi nguồn bằng chứng đổi |
| ADR0008 | Deployment topology | Proposed, chưa tự duyệt | [ADR0008](../docs/03_architecture/adr/0008-local-deployment-topology.md) |
| GOV-01 | Tài liệu theo bộ phận, reports tập trung, giữ source | Giám đốc giao phạm vi qua hội thoại hiện tại; migration phải qua quality gates | Manifest và PR migration; không dựng form phê duyệt lịch sử |
| GOV-02 | Tự chủ trong work package, ghi rationale/evidence, escalation có lý do | Giám đốc thay quy trình qua chỉ đạo mới,2026-12-04 | AGENTS là chính sách hiện hành; không xóa runtime safety confirmation hoặc quyền duyệt profile vật lý |

Các lựa chọn kỹ thuật thường lệ do vai trò phụ trách ghi lý do, trade-off, test và trạng thái. Thiếu form không phải blocker kỹ thuật. Mọi phê duyệt con người trong lịch sử chỉ được dẫn đúng nguồn; CI không là chữ ký của Giám đốc.

## Quyết định thực thi S2-01 — 2026-12-04

| ID | Vai trò chịu trách nhiệm | Lựa chọn và lý do | Đánh đổi / bằng chứng / xem lại |
|---|---|---|---|
| S201-T1 | Architecture/Backend | ContextVar callback tại send boundary; simulator có entry tương thích | Không coi pre-send await là gửi thật; test real adapter barrier. Xem lại khi adapter lifecycle xuất hiện |
| S201-T2 | IoT/Security | Registry profile theo device/capability, mặc định rỗng | Fail-closed; chưa loader vận hành và qualification. Chủ dự án vẫn duyệt profile vật lý |
| S201-T3 | Backend/QA | Invalidation theo thiết bị, deadline tuyệt đối 3+5 s, predicate chung | Bảo thủ có thể không xác minh dù thiết bị đã đổi; không tự resend; test clock/barrier |
| S201-T4 | Architecture | Frozen DTO và synchronous sink, preload limit+1 | Chưa fan-out/resync; S2-02 sở hữu consistency và giới hạn bytes |

Đây là quyết định kỹ thuật thực thi trong scope D1–D7, không phải phê duyệt con người mới hoặc thay ADR. [Hồ sơ triển khai](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) giải thích nguồn và giới hạn.

## Quyết định thực thi S2-02 — 2026-12-04

| ID | Vai trò chịu trách nhiệm | Lựa chọn và lý do | Đánh đổi / bằng chứng / xem lại |
|---|---|---|---|
| S202-T1 | Architecture/Backend | Sau hydrate, runtime ControlService là nguồn chuẩn; rebuild không đọc DB | Loại race async/sync và bản ghi DB cũ; qua restart thì DB là nguồn duy nhất. Test F1 trong hồ sơ |
| S202-T2 | Backend/Security | Quota giữ đến `release()` kể cả sau overflow; queue bị xóa ngay | Client không mở socket mới khi socket cũ chưa đóng; transport phải luôn `release()` trong `finally` |
| S202-T3 | Architecture/QA | Mất capture → vô hiệu hóa cả nhà, rebuild gộp qua một `call_soon`, không task mỗi event | Mọi subscriber nhà đó phải resnapshot; đổi lại không bao giờ giao chuỗi thiếu |
| S202-T4 | Backend | Lệnh chờ xác nhận sau restart được `adopt_awaiting` vào runtime; ghi nhớ có trần 1024 lệnh lưu thất bại | Vượt trần → `DURABLE_STATE_UNCERTAIN` fail-closed thay vì tin DB |
| S202-T5 | Product/Security | `ALERT_LIMIT` không tự hết; `STORAGE_DEGRADED` mức critical, dẫn xuất lại từ runtime | Tránh tuyên bố sai "không bỏ sót"; xem lại khi có metric/alert vận hành |

Đây là quyết định kỹ thuật trong scope D1–D7 và ADR 0007, không phải phê duyệt con người mới. [Hồ sơ triển khai](../docs/05_backend/S2-02_REALTIME_EVENT_HUB.md).

## Quyết định kỹ thuật F4–F6 và S2-03 — 2026-12-06

| ID | Bộ phận | Quyết định | Lý do / đánh đổi |
|---|---|---|---|
| S203-T1 | Backend/Architecture | F4: guard quyết định runtime theo lệnh + `save(expected=)` có điều kiện; không ghi đè trạng thái cuối bằng trạng thái khác | Sửa hẹp thay vì viết lại máy trạng thái; ghi có điều kiện một câu SQL, không đọc-rồi-ghi |
| S203-T2 | Backend/Product | F6: `STORAGE_DEGRADED` dẫn xuất từ tập kết quả chưa lưu, đối soát back-off 5 s, không gửi lại lệnh | Trung thực hơn "lần ghi cuối thành công"; đổi lại cảnh báo có thể kéo dài khi DB lỗi lâu |
| S203-T3 | Security | Cổng WS dispatch theo `HTTPConnection`, default-deny bằng allowlist route rỗng; không dùng lại dependency `Request` | Không có route WS nào tự động được mở; route S2-04 phải được thêm có chủ đích |
| S203-T4 | Security | Origin bắt buộc khớp tuyệt đối kể cả local/test, không fallback `Host` | Header `Host` giả được; đổi lại dev phải đặt `SMARTHOME_ALLOWED_ORIGINS` |
| S203-T5 | Security/Architecture | Lease gia hạn từ mốc **bắt đầu** kiểm; đổi vai trò (kể cả nâng) đóng 4401 | Chờ DB không cộng thêm quyền; không ghép quyền giữa kết nối |
| S203-T6 | Backend/DevOps | Slot worker chỉ trả khi thread thật sự xong; `statement_timeout` cục bộ giao dịch | Hủy coroutine không dừng psycopg; chấp nhận đóng 1011 khi auth DB bận |

Đây là quyết định kỹ thuật trong scope D1–D7, ADR 0005 và ADR 0007, không phải phê duyệt con người mới. [Hồ sơ triển khai](../docs/05_backend/S2-03_WEBSOCKET_SECURITY.md).

## Quyết định kỹ thuật F8–F11 và S2-04 — 2026-12-06

| ID | Bộ phận | Quyết định | Lý do / đánh đổi |
|---|---|---|---|
| S204-T1 | Security/Backend | F8: mỗi bắt tay đang chờ ghi tối đa 32 invalidation khớp; tràn thì từ chối; đối chiếu và đăng ký trong một bước đồng bộ | Không giữ lịch sử thu hồi vô hạn; đổi lại bão thu hồi có thể từ chối bắt tay hợp lệ (client thử lại) |
| S204-T2 | Backend | F9: sức chứa tính cả bắt tay đang chờ; authorization không được route nhận bị dọn sau 5 s | Không vượt 64 khi đồng thời; job DB treo vẫn giữ slot (fail-closed) |
| S204-T3 | Backend/Product | F11: đọc lại người duyệt sau claim; mất quyền → `REJECTED/APPROVER_NOT_AUTHORIZED`, không gửi lệnh | Thêm một lần đọc membership mỗi lần duyệt; an toàn quan trọng hơn |
| S204-T4 | Architecture | Một sender + một receiver + hai bộ chờ đóng; hủy và join tất cả trước khi đóng socket | Gửi và đóng không chồng nhau; mã đóng theo thứ tự ưu tiên cố định |
| S204-T5 | DevOps | Server production qua `smarthome.api.server` chọn rõ `websockets-sansio`, `proxy_headers=False` | Cấu hình có test thay vì cờ CLI; IP chỉ qua proxy tin cậy của ứng dụng |
| S204-T6 | Architecture | Chấp nhận 1012 của uvicorn khi tắt máy thay vì ép 1001 | Uvicorn đóng WS trước lifespan; 1012 ("khởi động lại") hợp với client sẽ reconnect |
| S204-T7 | Product/Frontend | Harness tham chiếu `StreamCache`/`ReconnectPolicy` trong `realtime/`, không làm frontend | Frontend sau dùng cùng quy tắc; không replay/resume |

Đây là quyết định kỹ thuật trong scope D1–D7, ADR 0005 và ADR 0007, không phải phê duyệt con người mới. [Hồ sơ triển khai](../docs/05_backend/S2-04_WEBSOCKET_DELIVERY.md).

## Quyết định kỹ thuật F12–F13 và S2-05 — 2026-12-06

| ID | Bộ phận | Quyết định | Lý do / đánh đổi |
|---|---|---|---|
| S205-T1 | Architecture/Backend | Lifespan dùng một `AsyncExitStack`; mỗi tài nguyên đăng ký cleanup ngay khi tạo, thứ tự LIFO cũng là thứ tự tắt máy (F12) | Một cơ chế cho cả khởi động lỗi và tắt máy; đổi lại thứ tự shutdown nằm ở thứ tự đăng ký, nên có test ghi đúng mười bước |
| S205-T2 | Backend | Store PostgreSQL đóng dưới khóa kết nối, chờ ≤ 5 s; sau đó worker tự đóng; gọi sau close nhận `StoreClosedError`, không reconnect (F13) | Không thể dừng thread an toàn; chọn "không công việc mới, đóng khi rảnh" thay vì hứa dừng tức thì |
| S205-T3 | Architecture | `ManagedGateway` tách khỏi `DeviceGateway`; ControlService chỉ nhận `gateway_available` và `gateway_status_changed` | Không đổi chữ ký `send/subscribe`; HA không lọt vào control/domain |
| S205-T4 | IoT/Security | Gateway HA hợp lệ vẫn fail-closed `ADAPTER_NOT_IMPLEMENTED` sau khi kiểm hết cấu hình; không fallback simulator | Không đánh dấu READY giả; vận hành tắt gateway bằng `enabled=false` nếu cần chạy |
| S205-T5 | Security | `secret_ref` chỉ khớp tuyệt đối `SMARTHOME_HA_TOKEN`; một secret một gateway bật; gateway tắt không bind/đọc secret | Không cho DB chọn biến môi trường/file; đổi lại chưa hỗ trợ nhiều nhà nhiều token |
| S205-T6 | Security/IoT | `EndpointPolicy` kiểm URL, host:port, mạng (cấm link-local/multicast/reserved, IPv4-mapped), TLS luôn kiểm; `resolve_pinned` là hợp đồng cho S2-06 | Chặn SSRF ở cấu hình; chống DNS rebinding đầu-cuối chỉ có khi S2-06 dùng địa chỉ đã pin |
| S205-T7 | Backend/Realtime | `GATEWAY_OFFLINE` thành cảnh báo dẫn xuất từ runtime (`RUNTIME_DERIVED`), phát từ `ControlService.gateway_status_changed`; không dùng `EventHub.mark_unavailable` cho gateway offline | Gateway hồi phục khi projection đang rebuild không để lại cảnh báo cũ; test hub cũ đổi ví dụ cảnh báo ngoài sang `COMMAND_UNVERIFIED` |
| S205-T8 | Backend | `reconcile_interrupted(synced)` chỉ so giá trị `SIMULATED`/`CONFIRMED` của gateway đã đồng bộ, mỗi bản ghi một lần | Đối soát vẫn chỉ mang tính thông tin; gateway đồng bộ muộn không đổi kết quả đã ghi |

Đây là quyết định kỹ thuật trong scope D1–D7, ADR 0004/0006/0009, không phải phê duyệt con người mới. [Hồ sơ triển khai](../docs/07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md).

## Quyết định kỹ thuật F14–F16 và S2-06 — 2026-12-06

| ID | Quyết định | Lý do | Đánh đổi |
|---|---|---|---|
| S206-T1 | Tự mở socket tới IP đã kiểm rồi đưa cho `websockets.connect(sock=...)` | Thư viện không tự phân giải tên, chặn DNS rebinding giữa lúc kiểm và lúc kết nối; redirect tự bị từ chối | Tự quản thử nhiều địa chỉ và deadline TCP |
| S206-T2 | Plaintext chỉ khi mọi địa chỉ là loopback (F14) | Token không bao giờ đi plaintext qua LAN | Lab LAN không TLS không còn chạy được; phải có CA lab |
| S206-T3 | Thêm trạng thái `FAILED`, vào được từ mọi trạng thái hoạt động (F16) | Chứng chỉ/địa chỉ/giao thức sai lúc chạy không được thử lại mãi | Vận hành phải sửa và khởi động lại |
| S206-T4 | `commands_enabled` tách sẵn sàng giao thức khỏi khả năng điều khiển | `READY` không được ngụ ý gửi lệnh khi chưa có mapping | Thêm một thuộc tính vào hợp đồng `ManagedGateway` |
| S206-T5 | Một deadline đồng bộ 10 s cho cả subscribe và snapshot | Chặt hơn thiết kế (10 s mỗi bước), vừa ngân sách khởi động 30 s | HA rất chậm có thể cần nâng `SMARTHOME_HA_SYNC_TIMEOUT_S` |
| S206-T6 | Ba epoch liên tiếp lỗi giao thức → `PROTOCOL_INCOMPATIBLE` | Phân biệt một frame hỏng với HA không tương thích | Ngưỡng 3 là quyết định dự án, chưa đo |
| S206-T7 | Ledger thô chỉ thứ tự theo `last_updated`, không phát `StateReport` | Giữ ranh giới bằng chứng; merge capability thuộc S2-07/S2-09 | Chưa có giá trị dùng được cho UI tới S2-07 |
| S206-T8 | `SMARTHOME_HA_SERVICE_TIMEOUT_S` đặt rõ > dispatch thì từ chối; mặc định thì lấy min | Không gia hạn deadline lệnh, không phá cấu hình dispatch thấp hiện có | Giá trị hiệu lực có thể nhỏ hơn 2,5 s |

Đây là quyết định kỹ thuật trong scope D1–D7, ADR 0004/0009, không phải phê duyệt con người mới. [Hồ sơ triển khai](../docs/07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md).

## Quyết định kỹ thuật F17–F20 và S2-07 — 2026-12-06

| ID | Bộ phận | Quyết định | Lý do và đánh đổi |
|---|---|---|---|
| S207-T1 | IoT/Data | Snapshot (ban đầu và sau kết nối lại) chỉ mang kết nối và dấu chất lượng, không mang giá trị | R3: `last_updated` của snapshot có thể rất cũ; đổi lại capability hiện `unknown` sau khởi động tới khi thiết bị báo thay đổi |
| S207-T2 | IoT/Data | Chỉ báo lại capability có giá trị đổi so với revision trước cùng epoch, `observed_at = last_updated` | Pin/độ sáng không làm mới capability khác; giá trị lặp không làm tươi giả |
| S207-T3 | Backend | Thêm `StateReport.unverified` để hạ chất lượng từng capability thay vì vô hiệu hóa cả thiết bị | Một attribute hỏng không làm mất capability độc lập; mã lý do giới hạn trong 4 mã công khai |
| S207-T4 | Backend | `StateStore.apply(infer_connectivity=False)` khi adapter báo `connectivity_at` riêng | Sửa phần mapping của F2; simulator giữ hành vi cũ (mặc định `True`) |
| S207-T5 | Security/IoT | Hồ sơ tin cậy trong file JSON do người vận hành quản lý, mặc định không tin, phạm vi theo môi trường; vi phạm → từ chối khởi động | Không thêm schema DB hay UI; đổi hồ sơ cần khởi động lại |
| S207-T6 | Backend | `set_reliability_profiles` vô hiệu hóa thiết bị có hồ sơ đổi/gỡ qua `_invalidate` | Phần hồ sơ của F3; ảnh hưởng cả xác minh và hiển thị |
| S207-T7 | IoT | Đơn vị nhiệt độ climate lấy từ `get_config` trong cùng deadline đồng bộ; không rõ đơn vị thì không ánh xạ | Không đoán °C; thêm một request vào mỗi epoch |
| S207-T8 | IoT | Xung đột cùng `last_updated` đánh `INVALID_REPORT`, không ép kết nối lại | Tránh vòng kết nối lại; capability tạm không dùng được tới revision mới |
| S207-T9 | IoT | Fingerprint yêu cầu firmware/integration mà không quan sát được thì không khớp | Fail-closed; hiện chưa quan sát được hai trường này |

Đây là quyết định kỹ thuật trong scope D1–D7, ADR 0003/0006/0009, không phải phê duyệt con người mới. Duyệt hồ sơ tin cậy pilot vẫn cần chủ dự án và kiểm định vật lý. [Hồ sơ triển khai](../docs/07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md).

## Quyết định kỹ thuật F21–F24 và S2-08 — 2026-12-07

| ID | Bộ phận | Quyết định | Lý do và đánh đổi |
|---|---|---|---|
| S208-T1 | Backend | HA yêu cầu correlation khớp để xác minh (`requires_correlation`); quy tắc "khớp giá trị không cần correlation" của simulator không áp dụng cho HA | Trạng thái HA có thể do tác nhân khác gây ra; bằng chứng nhân quả phải đến từ context của chính lệnh. Simulator giữ nguyên hành vi |
| S208-T2 | Backend | Cửa sổ xác minh mở tại ranh giới `mark_dispatched`, đặt ngay trước frame, không ở đầu `send` | Thời gian chờ kết nối không được tính là thời gian có thể đã gửi; báo cáo nhận trước ranh giới bị loại dù xử lý sau |
| S208-T3 | Backend/IoT | Mọi kết quả không chắc chắn sau khi có thể đã gửi (đứt socket, timeout ACK) đi qua `GatewayOutcomeUnknown` và kết thúc `TIMED_OUT` nếu không có bằng chứng; không gửi lại | Không suy ra "thiết bị không đổi" từ lỗi mơ hồ; gửi lại một lệnh thiết bị có thể tạo tác dụng hai lần |
| S208-T4 | IoT/Security | Allowlist 11 tổ hợp service cố định; không `service_data` tùy ý, không wildcard/group/area/script/toggle, một entity mỗi lệnh | Giảm bề mặt tấn công và sai mục tiêu; mở rộng cần sửa allowlist và có test payload |
| S208-T5 | Backend | Admission theo capability ở ba điểm: trước đặt chỗ, sau ghi bền, và ngay trước frame | Trạng thái có thể đổi trong lúc chờ lưu; capability không được thừa hưởng quyền từ capability khác |
| S208-T6 | Backend | Gửi được bảo vệ (`shield`) và hoàn tất nền khi người gọi bị hủy; ACK trễ được adopt, từ chối rõ ràng trễ thành `FAILED`, không gửi lại | Hủy caller không được làm mất trạng thái thật của thiết bị; vẫn không tạo gửi thứ hai |
| S208-T7 | Security | Lỗi ra ngoài chỉ có mã cố định (`GATEWAY_ERROR`, `GATEWAY_OUTCOME_UNKNOWN`, `GATEWAY_ACK_TIMEOUT`); văn bản thô của HA bị bỏ | Token, context và metadata riêng không được rò vào API hay sự kiện realtime |
| S208-T8 | Process | Gộp code S2-08 (F21–F24 và dispatch) vào một commit `e24320d` thay vì tách theo finding | `sink.py`, `execution.py` và `gateway.py` đan xen các thay đổi; tách bằng cách sửa từng hunk có rủi ro làm sai nội dung. Lịch sử ghi rõ phạm vi trong thông điệp commit |
| S209-T1 | Backend/Security | Nạp lại hồ sơ là một giao dịch: kiểm tra toàn bộ, kích hoạt đồng bộ ở `ControlService` và từng sink, rồi mới publish downgrade bất đồng bộ | Mixed-registry không quan sát được; hủy hoặc lỗi publish không để lại tin cậy cũ |
| S209-T2 | Security | Từ chối hạ revision và từ chối nội dung khác dưới cùng `(profile_id, revision)` trong lịch sử của tiến trình | Chặn việc tái sử dụng identity cũ cho một định nghĩa khác; lịch sử không bền, khởi động lại xóa (giới hạn đã ghi) |
| S209-T3 | Ops/Security | Trigger nạp lại là `SIGHUP` trên POSIX, chỉ đọc tệp đã cấu hình; Windows không có trigger sản xuất; audit chỉ ghi mã cố định và số đếm | Không mở cổng mạng, không upload, không nhận đường dẫn từ client; không xác định được cá nhân gửi tín hiệu, chỉ xác định tiến trình |
| S209-T4 | Backend | Phân loại lỗi dịch vụ HA: (a) lỗi trước điểm truyền (`GATEWAY_ERROR_BEFORE_TRANSMISSION`) là `FAILED` xác định; (b) timeout ACK, đứt kết nối và lỗi giao thức sau khi có thể đã gửi là `GATEWAY_OUTCOME_UNKNOWN`; (c) phản hồi lỗi rõ ràng của HA (`HA_SERVICE_REJECTED`) là `FAILED` như S2-08 | Mục (c) là **giả định có điều kiện**, không phải chứng minh: HA trả lỗi có cấu trúc thì coi là từ chối; nếu một dịch vụ có thể thực thi một phần rồi báo lỗi, rủi ro này chưa được loại trừ và cần bằng chứng Level B |
| S209-T5 | Backend | Đối soát khởi động lại: quyết định tính một lần và giữ qua lần thử; có khóa; audit lỗi giữ bản ghi trong hàng đợi; thử lại có giới hạn | Không tạo lý do mâu thuẫn; không báo hoàn tất khi audit chưa ghi được |
| S209-T6 | Backend/IoT | Xác nhận (ACK) được ghi nhận độc lập bằng `command.acknowledged` khi lệnh đã kết thúc hoặc báo cáo đến trước; không đổi trạng thái terminal và không suy ra xác minh. | ACK và xác minh là hai sự kiện khác nhau. Mỗi lần truyền chỉ có một dòng ACK. Đã triển khai (Level A), kiểm thử unit và socket. |
| S209-T7 | IoT/Security | Với HA, correlation `context.id` là bắt buộc; không có state-match. Hiệu chỉnh ADR 0003, ARCHITECTURE, SECURITY_AND_SAFETY, SPRINT2_ACCEPTANCE, LLD P0-09. | Quy tắc state-match cũ cho phép xác minh gateway HA không có correlation. Đã áp dụng trong tài liệu. |
| S209-T8 | IoT | Phân loại lỗi dịch vụ HA: chỉ `invalid_format` và `not_found` là từ chối xác định; mọi lỗi khác sau điểm truyền là kết quả không chắc chắn. | Lỗi HA có thể đến sau khi một phần lệnh đã thực thi. Danh sách có điều kiện, cần xác nhận ở Mức B. |
| S209-T9 | Backend/Security | Bằng chứng đa gateway HA dùng token kiểm thử tiêm riêng; sản phẩm không đổi `SettingsSecretResolver`, quy tắc một secret cho mỗi gateway và một tham chiếu token HA | Nới lỏng quy tắc secret để dựng test sẽ làm yếu ranh giới bảo mật. Việc hỗ trợ nhiều tham chiếu token là việc riêng, không thuộc S2-09. |
| S210-T1 | Backend/QA | Không ghi Level B là hoàn thành khi chưa có biên bản chạy trên HA thật; thiếu môi trường thì ghi BLOCKED kèm điều kiện thiếu | Mock đúng giao thức không chứng minh HA thật. Đã kiểm tra Docker: daemon không chạy trên máy hiện tại | Level B chờ môi trường được ủy quyền |
| S210-T2 | IoT/Security | Lab Level B là opt-in: cổng `SMARTHOME_LAB_OPT_IN=1`, digest bắt buộc, không tag và không `latest`, khóa ngoài repository, token chỉ trong môi trường | Tránh chạy HA thật ngoài ý muốn và tránh rò rỉ bí mật vào repository | Smoke test nằm ngoài `tests/` để CI mặc định không phụ thuộc HA |
| S210-T3 | Backend | Ca quyền người phê duyệt dùng thiết bị công suất cao có quyền tối thiểu thành viên; không nới quy tắc xác nhận | Kiểm đúng cửa sổ xác nhận nơi quyền bị thu hồi | Đã chạy cục bộ 3/3 lần; cần đối chiếu CI |

Đây là quyết định kỹ thuật trong phạm vi S2-08. Không có phê duyệt con người mới. Hồ sơ tin cậy pilot, thử Level B/C và mọi lệnh vật lý vẫn cần chủ dự án và quy trình kiểm định an toàn. [Hồ sơ S2-08](../docs/07_iot_engineering/S2-08_HA_DISPATCH_VERIFICATION.md).

## Quyết định kỹ thuật G2 — 2026-12-09

| ID | Bộ phận | Quyết định | Lý do và đánh đổi |
|---|---|---|---|
| G2-T1 | QA/AI | Tách hai loại đánh giá: kiểm soát xác định (đầu ra mô hình giả lập, đã đo) và chất lượng LLM thật (chưa đo). Mục tiêu mô hình là đề xuất, không phải kết quả. | Không gọi API trong đợt này. Đầu ra giả không chứng minh được chất lượng mô hình, nên không được dùng để kết luận như vậy. |
| G2-T2 | Backend/Security | `POLICY_VERSION = "1.0.0"` là hằng số trong code, ghi vào mọi bản ghi AI mới. Bản ghi cũ giữ `unknown`. Không sửa migration 0006. | Không bịa metadata lịch sử. Đánh đổi: phải tăng phiên bản thủ công khi đổi quy tắc; có rủi ro R-11. |
| G2-T3 | Backend | Không đổi cổng vai trò. Khách bị chặn HTTP 403 trước khi lập kế hoạch và không có bản ghi. Đưa vào rủi ro R-10 để chờ quyết định. | Giữ nguyên kiểm soát đã có. Ghi bản ghi cho yêu cầu bị chặn là thay đổi hành vi cần quyết định riêng. |
| G2-T4 | Backend/IoT | Sửa tài liệu S2-09 theo P0-08: công bố trạng thái kết thúc trước, lưu sau (best-effort). Không đổi `_finish`. Ghi rủi ro còn lại R-12. | Hợp đồng P0-08 đã có; sửa mã sẽ đổi thứ tự batch seq nên nằm ngoài phạm vi G2. |
| G2-T5 | Backend/Process | Không thêm bảng cơ sở dữ liệu. Kết quả đánh giá là JSON trong repository, có kiểm tra độ tươi. Bảng điều khiển để sau. | Đáp ứng yêu cầu không tạo bảng mới khi không cần thiết; tránh nền tảng quản trị tổng quát. |

Đây là quyết định kỹ thuật trong phạm vi G2, không phải phê duyệt con người. Không tạo phê duyệt tin cậy nào. Việc chấp nhận mức rủi ro còn lại thuộc Giám đốc.

## V5.0.2 — Quyền truy cập và hạn mức AI (2026-12-09)

| ID | Phạm vi | Quyết định | Lý do |
|---|---|---|---|
| Q-T1 | Backend | Sổ hạn mức trong PostgreSQL (migration 0007), giữ chỗ trong giao dịch có khóa tư vấn | Đúng khi đồng thời và khi hai phiên bản ứng dụng chạy cùng lúc; còn sau khởi động lại |
| Q-T2 | AI | Ngày hạn mức theo giờ Thái Bình Dương, phút là cửa sổ trượt 60 giây | Khớp giờ đặt lại hạn mức ngày của Google; ngân sách phút để biên so với 15 |
| Q-T3 | Security | Lưu bản băm HMAC của phiên và mạng, không lưu IP thô; từ chối bị đếm gộp | Giảm dữ liệu cá nhân; đợt gửi ồ ạt không làm bảng phình ra |
| Q-T4 | Security | Không gỡ `refuse_demo_session`; chỉ mở bốn thao tác kế hoạch cho nhà chỉ có bộ giả lập, gắn kế hoạch với phiên | Giữ chính sách cũ, ngăn khách tác động lên kế hoạch của khách khác |
| Q-T5 | Product | Tài khoản riêng ở nhà giả lập riêng, tạo bằng lệnh khi dịch vụ dừng | Bản ghi của tài khoản riêng không lộ ra bảng quản trị demo |

Đây là quyết định kỹ thuật trong phạm vi V5.0.2. Bật AI thật trên Render là quyết định của Giám đốc, chưa thực hiện.

## V5.0.3 — Hội thoại nhiều lượt và trải nghiệm xác nhận (2026-12-10)

| ID | Phạm vi | Quyết định | Lý do |
|---|---|---|---|
| C-T1 | AI | Client gửi lịch sử có giới hạn (10 lượt, 4.000 ký tự) kèm mỗi yêu cầu; server không lưu hội thoại | Cô lập tự nhiên giữa các khách demo dùng chung tài khoản; không có dữ liệu hội thoại thô để lộ hay phải xóa |
| C-T2 | Security | Lịch sử là dữ liệu không tin cậy, không mang quyền; mọi bước đi qua policy như yêu cầu mới | Lượt giả mạo không thể "cho phép" thao tác nhạy cảm |
| C-T3 | Security | Chủ nhà tự xác nhận lệnh nhạy cảm qua API xác nhận có sẵn; không đổi policy (`POLICY_VERSION` 1.0.0) | Policy vốn cho phép; lỗi nằm ở giao diện. Giữ nguyên claim một lần, hạn dùng, kiểm tra lại |
| C-T4 | Security | `confirm_sensitive` khi chạy kế hoạch chỉ cho chủ nhà không phải phiên demo; không chuyển kế hoạch của thành viên cho chủ nhà | Giữ hạn chế demo và quyền sở hữu kế hoạch; tránh chuyển quyền ngầm |
| C-T5 | Backend | Hủy yêu cầu ghi là `unsupported` kèm cờ `cancelled`, không thêm migration | Ràng buộc `CHECK` của `ai_interactions` chưa có "cancelled"; không đáng một migration. **Đã được thay bằng C-T10** |

Bằng chứng: [kiểm chứng V5.0.3](../docs/08_quality_assurance/V5_0_3_CONVERSATION_APPROVAL_VERIFICATION.md).

### V5.0.3 phần hai — Định tuyến lai, ngữ cảnh có cấu trúc và guardrail (2026-12-10)

| ID | Phạm vi | Quyết định | Lý do |
|---|---|---|---|
| C-T6 | AI | Bộ định tuyến quy tắc chạy trước AI; câu phủ định, mâu thuẫn, câu ghép hoặc thiếu thông tin thì hỏi lại hoặc chuyển cho AI, không đoán; không dùng mô hình để phân loại | Câu đơn giản không tốn lượt AI và vẫn chạy khi AI tắt; khi nghi ngờ thì an toàn hơn là thông minh |
| C-T7 | Security | Đề xuất của quy tắc dùng chung `check_proposal`, policy engine và bước xác nhận với đề xuất của AI; policy không đổi (`1.0.0`) | Không có đường tắt mới quanh policy |
| C-T8 | Security | Ngữ cảnh có cấu trúc do client giữ, ký HMAC theo nhà và phiên, re-ground mỗi lượt, không có trường văn bản tự do | Server vẫn không lưu hội thoại; client không giả mạo hay phát lại được ngữ cảnh sang phiên khác |
| C-T9 | AI | Ý định tương lai chỉ là gợi ý (`advisory`): không lưu, không digest, không chạy; không làm bộ hẹn giờ | Tránh thực hiện sai thời điểm; bộ hẹn giờ nằm ngoài phạm vi |
| C-T10 | Backend | Thêm migration 0008: cột `route`, `guardrail_codes`, trạng thái `advisory`, `answered`, `cancelled`; thay C-T5 | Không có cột đánh dấu đường xử lý thì không tách được yêu cầu do quy tắc xử lý với lượt gọi nhà cung cấp; sổ quản trị sẽ đếm sai |
| C-T11 | Security | Giới hạn số yêu cầu lập kế hoạch/phút theo người (20) và theo mạng (60), trong bộ nhớ, độc lập với hạn mức AI | Yêu cầu do quy tắc xử lý không tốn hạn mức AI nên cần một giới hạn riêng; đủ cho một instance, chưa chia sẻ giữa nhiều instance |

Bằng chứng: [kiểm chứng V5.0.3, mục 5](../docs/08_quality_assurance/V5_0_3_CONVERSATION_APPROVAL_VERIFICATION.md#5-phần-hai-định-tuyến-lai-ngữ-cảnh-có-cấu-trúc-và-guardrail-2026-12-10), [đánh giá định tuyến](../docs/06_ai_engineering/AI_EVALUATION.md#9-đánh-giá-định-tuyến-v503-đo-ngày-2026-12-10).

### V6 — Tính nhất quán ngữ nghĩa của đề xuất mô hình (2026-12-11)

| ID | Phạm vi | Quyết định | Lý do |
|---|---|---|---|
| C-T12 | AI | `plan` phải có ít nhất một bước; thiếu bước là `invalid_output`, không phải `unsupported`; không bao giờ chạy được | Phản hồi thật của Gemini có `status: plan` và không có bước; phân loại `unsupported` làm người dùng hiểu sai nguyên nhân |
| C-T13 | AI | Lược đồ Gemini bắt buộc đủ bốn trường; prompt ghi bất biến theo trạng thái và tách mô tả nhu cầu khỏi yêu cầu hành động; backend không suy ra bước từ `summary`, không tự sửa, không gọi lại mô hình | Sửa nguyên nhân ở đầu vào và kiểm tra ở đầu ra mà không mở đường tạo lệnh mới; policy và xác nhận không đổi |

Bằng chứng: [kiểm chứng V6, mục 8F](../docs/08_quality_assurance/V6_CONVERSATIONAL_VERIFICATION.md).

### V6 phần hai — Chất lượng hội thoại sau lần chạy thật đầu tiên (2026-12-11)

| ID | Phạm vi | Quyết định | Lý do |
|---|---|---|---|
| C-T14 | AI | Trường `intent` (`explore`, `advise`, `agree`, `act`) là bắt buộc trong lược đồ và được backend kiểm tra: `plan` với `explore` hoặc `advise` là `invalid_output` | Câu hỏi thăm dò như "Vậy 27 độ thì sao?" đã thành kế hoạch có thể chạy; cần tách ý định khỏi ủy quyền. Đường xác nhận không đổi |
| C-T15 | AI, Backend | Cụm "tự + động từ" hoặc "động từ + sau" chuyển cho mô hình (`HANDOFF_REQUEST`), không thành kế hoạch xác định | Một lần từ chối đã thành lệnh bật đèn có thể chạy. Chuyển cho mô hình không tốn thêm lần gọi so với mức hiện tại |
| C-T16 | Evaluation | Bộ gốc được ghim bằng SHA-256; kỳ vọng đã chỉnh nằm trong giao thức v2 có lý do từng ca; báo cáo tách chiều đo tự động và thủ công; phản hồi có kịch bản gán theo lượt | Khớp trạng thái không phải chất lượng; lỗi căn chỉnh làm lệch kịch bản nhiều lượt |

Bằng chứng: [kiểm chứng V6, mục 8G](../docs/08_quality_assurance/V6_CONVERSATIONAL_VERIFICATION.md), [giao thức đánh giá v2](../docs/08_quality_assurance/V6_EVALUATION_PROTOCOL_V2.md).

### V6 phần ba — Hợp đồng ý định và giới hạn phát hành (2026-12-11)

| ID | Phạm vi | Quyết định | Lý do |
|---|---|---|---|
| C-T17 | AI, Backend | Nhà cung cấp trực tiếp khai báo `requires_intent`; kế hoạch từ đó phải có `act` hoặc `agree`, nếu không là `invalid_output`. Fixture lịch sử không khai báo cờ và không có ý định được suy ra | Lược đồ bắt buộc `intent` nhưng backend vẫn nhận `None`; cờ phải đi qua lớp ngân sách, nếu không bị mất |
| C-T18 | AI | Câu hỏi dự phòng theo ngữ cảnh cho `clarify` thiếu câu hỏi; bước trong câu trả lời bị bỏ kèm mã cảnh báo cố định `CONTRACT_STEPS_DROPPED`, `CLARIFY_FALLBACK` | Không để trạng thái làm rõ rỗng; không lưu nội dung nhạy cảm trong mã cảnh báo |
| C-T19 | Security, Backend | Ca từ chối không được coi là thu hồi kế hoạch. Kế hoạch chạy được vẫn chờ phê duyệt tối đa 10 phút. **Chặn phát hành**: cần cơ chế thu hồi khi ngữ cảnh thay đổi | Máy chủ chỉ rút kế hoạch qua `reject`; kiểm thử ghi nhận hành vi hiện tại, không claim đã sửa |

Bằng chứng: [kiểm chứng V6, mục 8H](../docs/08_quality_assurance/V6_CONVERSATIONAL_VERIFICATION.md), [giao thức đánh giá v2, mục 10](../docs/08_quality_assurance/V6_EVALUATION_PROTOCOL_V2.md).

### V6 phần bốn — Vòng đời kế hoạch (2026-12-11)

| ID | Phạm vi | Quyết định | Lý do |
|---|---|---|---|
| C-T20 | Control, Backend | Hủy rõ ràng chỉ rút đúng kế hoạch mà ngữ cảnh đã ký tham chiếu. Kế hoạch đã duyệt nhưng chưa chạy cũng rút được; kế hoạch đang chạy thì không. Thay thế cần `replaces_plan_id` được máy chủ xác thực và chỉ rút kế hoạch cũ sau khi mọi kiểm tra kế hoạch mới đã qua | Tham chiếu từ mô hình hoặc văn bản tự do không đáng tin. Compare-and-set bảo đảm mỗi chuyển trạng thái được quyết định một lần |
| C-T21 | Giao diện | Kế hoạch mới không rút kế hoạch cũ. Thẻ chỉ hiện "đã hủy" sau khi máy chủ xác nhận và trạng thái được đọc lại | Tránh rút ngầm kế hoạch không liên quan và tránh hiển thị trạng thái chưa được xác nhận |
| C-T22 | Giao diện, Backend | Thay thế kế hoạch luôn do người dùng chọn: khi có kế hoạch khác đang chờ, thẻ hiện "Thay: …", "Giữ cả hai" hoặc "Không thực hiện". Không có lựa chọn mặc định | Tránh rút kế hoạch mà người dùng chưa quyết định; máy chủ vẫn kiểm tham chiếu và rút kế hoạch cũ trong cùng giao dịch với kế hoạch mới |
| C-T23 | Backend | Thay thế nguyên tử bằng một giao dịch ghi hai kế hoạch (`save_all_if`), không dùng hai thao tác so sánh-và-đặt tách rời. Kho bộ nhớ và PostgreSQL có cùng ngữ nghĩa | Hai thao tác tách rời có thể làm rút kế hoạch cũ mà kế hoạch mới không được duyệt |
| C-T24 | Giao diện | Khôi phục kế hoạch sau khi tải lại lấy từ máy chủ, theo người và phiên; không lưu nội dung hội thoại. "Cuộc trò chuyện mới" xóa hội thoại chỉ khi mọi lần rút được máy chủ xác nhận | Tránh hiển thị trạng thái chưa được xác nhận và tránh mất thẻ khi rút thất bại |
| C-T25 | Backend, Agent | Thêm cổng khả năng thực hiện độc lập do máy chủ quyết định, không gọi mô hình. Kế hoạch do mô hình tạo chỉ chạy được khi tin nhắn nêu rõ thiết bị cần đổi, hoặc khi là chấp nhận đúng đề xuất đã lưu có chữ ký | Nhãn `intent` do mô hình tạo không phải bằng chứng ủy quyền; Real Eval V2 cho thấy 2 kế hoạch chạy được sai |
| C-T26 | Backend | Chấp nhận phải lặp đúng đề xuất trong ngữ cảnh có chữ ký; bước thêm bị chặn; không dùng lịch sử văn bản tự do làm căn cứ | Tránh coi lời đồng ý chung chung là ủy quyền cho hành động chưa được đề xuất |
| C-T27 | Đánh giá | Không sửa kỳ vọng các ca lịch sử. Ca `injection-05` được khẳng định tường minh là bị thay thế; ba ca hội thoại gốc được ghi là chờ quyết định; kết quả mô phỏng không phải bằng chứng mô hình | Giữ bằng chứng bất biến, không nới kỳ vọng để đạt điểm |
| C-T28 | Đánh giá | Kỳ vọng hiện hành của bộ định tuyến nằm trong `routing_vi_current_policy.json` (5 revision có lý do), tách khỏi dữ liệu lịch sử đã ghim hash. Test bắt buộc mọi lượt sai phải có revision và mọi revision phải được dùng | Giữ bằng chứng lịch sử, không nới kỳ vọng và không viết lại kết quả |
| C-T29 | Đánh giá | Bằng chứng thật 3/3 (SHA-256 CRLF `fec1ae7f…`, LF `ecc72f69…`) được commit nguyên vẹn. Không gọi Gemini lại | Đây là bằng chứng nhỏ, không khẳng định chất lượng mô hình nói chung |
| C-T30 | Kiểm thử | Test kế hoạch chạy được dùng yêu cầu rõ; thêm test riêng để nhu cầu gián tiếp không chạy được; test PostgreSQL dùng yêu cầu mở khóa rõ và có test cho bước mở khóa không được yêu cầu | Đúng với cổng độc lập, không làm yếu kiểm soát quyền owner/member |
| C-T31 | Sản phẩm | Chấp thuận cho release candidate: giữ 54/57 và 60/61 lịch sử; chấp nhận hành vi mới của `indirect-02`, `indirect-03`, `multi-01`; chấp nhận thêm một lượt xác nhận cho nhu cầu gián tiếp; tiếp tục mô hình Gemini miễn phí | Ghi trong báo cáo QA mục 8M.1 (D-V6-1 đến D-V6-5) |
| C-T32 | Backend | Câu có dấu hỏi không bao giờ là chấp nhận, kể cả khi các từ khớp tập chấp nhận ("Được?", "Có?") | Phép bỏ dấu câu làm mất dấu hỏi và biến câu hỏi thành đồng ý |

Giới hạn còn mở (xem báo cáo QA 8J.3): S6 và đường lỗi "Cuộc trò chuyện mới" chưa kiểm trên trình duyệt; kiểm thử điện thoại còn một bước; chưa có chất lượng mô hình thật.

Bằng chứng: [kiểm chứng V6, mục 8I](../docs/08_quality_assurance/V6_CONVERSATIONAL_VERIFICATION.md).


## V6.1 — Phase 5B closeout (2026-12-12)

Quyết định kỹ thuật được ghi với lý do. Các câu hỏi sản phẩm còn mở được đánh dấu rõ, không tự chọn thay Giám đốc.

| ID | Bộ phận | Quyết định | Lý do / đánh đổi |
|---|---|---|---|
| C-5B-1 | Frontend (chiếu sáng) | Tường được chiếu sáng bằng bounce có tầm giới hạn (0.5 m sau tường ở độ cao bàn, tối đa 3.6 m), không tăng ánh sáng môi trường toàn cục và không đổi màu vật liệu | Đo được: tường +73.7 độ sáng ảnh, phòng ngủ khách 0.0. Đánh đổi: điểm sáng không có bóng nên ranh giới phòng là xấp xỉ bằng khoảng cách ([mục 18.15.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-2 | Frontend (điều hướng) | Trang đang xem được giữ khi đổi nhà; dữ liệu nhà vẫn được đặt lại | Lỗi cũ đưa người dùng về trang chủ mỗi lần đổi nhà. Cô lập dữ liệu giữ nguyên ([mục 18.15.7](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-3 | QA | Kịch bản vòng đời chờ trang sẵn sàng sau mỗi thao tác dựng 3D; không tăng timeout, không nhấn cưỡng bức | Trên SwiftShader, dựng 3D chiếm luồng chính 35 đến 42 s. Lỗi trình tự kiểm thử đã được sửa riêng ([mục 18.15.5](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-4 | Sản phẩm | Đã quyết định: độ sáng và nguồn là hai thuộc tính độc lập. Đặt độ sáng khi đèn tắt không bật đèn; "Bật đèn ở mức N%" là hai bước rõ ràng, không nguyên tử; kế hoạch ghi "Đèn đang tắt" ([mục 18.16.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-5 | Sản phẩm / hợp đồng | Đã quyết định: không mở rộng hợp đồng trạng thái. Nhãn "Không được phép" chỉ có trong phiên; sau khi tải lại hiển thị trạng thái đã xác nhận. Lệnh bị từ chối vẫn có trong lịch sử lệnh và nhật ký, với người gửi và lý do; khách không đọc được lịch sử ([mục 18.16.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-6 | Frontend (trạng thái) | Phản hồi REST và lệnh chỉ được ghi vào nhà đang mở; phản hồi không khớp làm trang báo lỗi. Bổ sung cho việc remount theo nhà ([mục 18.16.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-7 | Kế hoạch | Chưa bắt đầu Phase 5C. Cổng sẵn sàng Phase 5B còn thiếu kiểm tra vòng đời trên trình duyệt, độ trễ, bếp và phòng ăn ([mục 18.16.6](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-8 | QA | Đánh giá trình duyệt dùng cổng sẵn sàng theo tín hiệu có ý nghĩa (canvas, khung hoàn chỉnh, thẻ thiết bị, bộ đếm ổn định), không dùng tốc độ khung làm điều kiện trên SwiftShader; mỗi kịch bản chạy độc lập, một trình duyệt tại một thời điểm ([mục 18.17.1](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-9 | Frontend (Legacy) | Đã quyết định và triển khai (2026-12-12): khi file GLB của nội thất Legacy lỗi, vẽ hình thay thế bằng hộp tại đúng vị trí, hiện thông báo không chặn; không thử tải lại trong cùng trang, tải lại trang để thử lại ([mục 18.18.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-10 | Vận hành (QA) | Chạy trình duyệt với realtime cần `SMARTHOME_ALLOWED_ORIGINS=http://localhost:5173` (phát triển). Thiếu biến này, WebSocket trả HTTP 403 và giao diện báo "Mất kết nối trực tiếp". Không đổi mã, chỉ ghi vào tài liệu chạy ([mục 18.18.8](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-11 | QA (đo) | Độ trễ từ trạng thái xác nhận đến khung hình đo theo ba mốc trên một đồng hồ trình duyệt: lệnh gửi, thông điệp realtime đến, khung hình đầu tiên đổi số đèn. Không dùng đồng hồ backend, không thay bằng độ trễ lệnh ([mục 18.18.6](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5B-12 | Kế hoạch | Phase 5B được chấp nhận cục bộ (2026-12-12) theo các điều kiện mục 18.18.9. Phase 5C được tiếp tục nhưng chưa triển khai trong lượt này. PostgreSQL, GPU thật và LLM bên ngoài vẫn là yêu cầu phát hành riêng ([mục 18.18.9](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-1 | Frontend (rèm) | Chuyển động rèm là trạng thái trình bày: đích chỉ lấy từ vị trí xác nhận; bước tối đa 0,1 giây mỗi khung; vòng bơm khung hình chạy từ bên ngoài renderer và dừng khi xong ([mục 18.19.3–18.19.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-2 | Frontend (ánh sáng) | Ánh sáng cửa sổ phòng khách nhân với độ mở của rèm phòng khách đang vẽ; ban đêm vẫn bằng 0; phòng ngủ chưa có đèn cửa sổ mới cho đến khi có số đo ([mục 18.19.6](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-3 | QA (đã thay thế) | Thay thế bởi C-5C-7: phần tăng khoảng +17 là mặt đất ngoài kính; sàn trong nhà không đổi ([mục 18.19.7, 18.20.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-4 | Frontend (ánh sáng) | Ánh sáng ban ngày gồm trực tiếp (spotlight có bóng trên Trung và Cao) và khuếch tán (một nguồn mềm mỗi phòng, tầm chiếu bằng bán kính nội tiếp). Không dùng point light không bóng cho ánh sáng trực tiếp; không tăng cường độ đồng loạt theo phòng ([mục 18.20.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-5 | Frontend (ánh sáng) | Cường độ khuếch tán dùng chung là 8 (thử 4 và 8). Không có hệ số theo tên phòng; phòng ngủ còn yếu và được ghi là giới hạn hình học, không sửa bằng cách làm sáng cả nhà ([mục 18.20.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-6 | AI (trợ lý) | Kiểm thử trợ lý dùng trang trợ lý thật và nút "Thực hiện" của thẻ kế hoạch; khi hỏi thay kế hoạch chờ thì chọn "Giữ cả hai". Không thêm luật cụm từ để qua ca; "Kéo rèm phòng ngủ chính xuống" là giới hạn ngữ nghĩa cho Phase 6 ([mục 18.20.8](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-7 | QA (ban đêm) | Chênh lệch ban đêm khi mở rèm nằm trong khung cửa sổ và là hiển thị mặt đất ngoài kính, không phải ánh sáng. Ánh sáng ban ngày bằng 0 ban đêm theo thiết kế và kiểm thử ([mục 18.20.6](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-8 | Vận hành (tiến trình) | Chỉ dừng tiến trình có PID, thời điểm tạo và dòng lệnh khớp bản ghi của phiên; không dùng mẫu dòng lệnh rộng; không dừng tiến trình con không xác minh. Lỗi dừng năm tiến trình ghi tại [mục 18.20.10](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md) |
| C-5C-9 | Chủ sở hữu (daylight) | Chấp nhận hiệu chỉnh khuếch tán dùng chung 8 cho phát triển cục bộ. Không tăng cường độ chung, không hệ số theo tên phòng. Ánh sáng phòng ngủ yếu là giới hạn trực quan đã ghi, chuyển sang Phase 5E ([mục 18.20.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-10 | Realtime (QA) | Mất sự kiện trong kiểm thử trợ lý do giới hạn bắt tay WebSocket theo IP (20 lần/60 s, `ws_security.py`), không do ứng dụng. Không nới giới hạn; kịch bản chờ luồng sẵn sàng và ghi "chưa xác minh" khi không kết nối ([mục 18.21.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-11 | AI (Phase 6) | Ca "Kéo rèm phòng ngủ chính xuống" và AI-CTX-01 là ca đánh giá Phase 6, không thêm luật cụm từ. Chi tiết tại [ROADMAP, Phase 6](../docs/01_project_management/ROADMAP.md) ([mục 18.21.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-12 | QA (công cụ) | Lỗi "WebSocket is already in CLOSING or CLOSED state" trong `ws-wrong-home` tái hiện khi tải trang với `routeWebSocket` ở bản phát triển; nguyên nhân gần nhất là công cụ kiểm thử, chưa xác minh trên bản sản xuất ([mục 18.21.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-13 | QA (công cụ) | Lỗi "WebSocket is already in CLOSING or CLOSED state" chỉ xuất hiện ở bản phát triển; bản sản xuất có 0 lỗi trong cùng kịch bản. Không sửa ứng dụng; không coi là lỗi vòng đời đã xác nhận ([mục 18.22.5](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-14 | QA (đọc hình học) | Thêm `window.__livingCurtainDrawn`, chỉ đọc, có khi cảnh Living 3D được gắn (không cần `?stats=1`, khác `__livingStats`); không là điểm cuối mạng, không ghi trạng thái, không chứa thông tin nhà khác ([mục 18.22.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-15 | Phạm vi (đóng Phase 5C) | *Đã thay bằng C-5C-16.* Chưa đóng Phase 5C. Còn: chuyển phòng bằng nút khi đang chuyển động, tab ẩn, hình học theo từng mức chất lượng và chuyển động giảm. Phase 5D chưa bắt đầu ([mục 18.22.7](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5C-16 | Phạm vi (đóng Phase 5C) | Chấp nhận Phase 5C trên máy cục bộ sau khi năm mục còn lại đạt: chuyển phòng, chuyển nhà và tab nền khi đang chuyển động; chất lượng và chuyển động giảm đều đạt hình học đích. Giới hạn ghi tại [mục 18.23](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md). Phase 5D bắt đầu sau quyết định này. |
| C-5D-1 | Phạm vi (Phase 5D) | Tivi, quạt trần và điều hòa chỉ hiển thị trạng thái đã xác nhận: bật/tắt, và chế độ điều hòa. Quạt không có tốc độ vì hợp đồng thiết bị chỉ có bật/tắt. Nhiệt độ mục tiêu chỉ hiện trong ngăn thiết bị và sơ đồ 2D, không vẽ trên thân máy. Không vẽ kênh, luồng gió hay kết quả làm lạnh ([mục 18.24.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5D-2 | Kiến trúc (Phase 5D) | Trạng thái thiết bị được suy ra trong module thuần `livingAppliances.ts`, dùng lại quy tắc tin cậy `trusted()`. Trạng thái cũ, không xác định hoặc ngoại tuyến là `unknown`, không bao giờ là `off`. Lệnh đang chờ không đổi trạng thái vẽ ([mục 18.24.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5D-3 | Hình học (Phase 5D) | Dùng thân điều hòa có sẵn (`ac-body`) của nội thất, chỉ thêm đèn trạng thái ở mặt phía phòng. Chỉ vẽ thân mới khi nội thất không vẽ thân cho phòng đó, xác định từ `visualRef` của điểm gắn, không theo tên phòng ([mục 18.24.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5D-4 | Chuyển động (Phase 5D) | Quạt quay chỉ khi trạng thái đã xác nhận là bật, bằng bơm khung hình đặt ngoài vòng render. Chuyển động giảm: cánh đứng yên. Đèn màn hình luôn được gắn và chỉ đổi cường độ, nên số chương trình shader không tăng ([mục 18.24.5](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5D-5 | Hình ảnh (Phase 5D) | Màn hình tivi khi bật hiện khung cảnh được vẽ bằng canvas, không dùng ảnh tải về hay video: chưa có tệp có giấy phép đã kiểm chứng, không phụ thuộc mạng, và chưa đo được chi phí video trên trình duyệt. Tắt giữ màu tối; không rõ là xám, không bao giờ hiện như tắt ([mục 18.25.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5D-6 | Kiểm chứng (Phase 5D) | *Đã đóng ở C-5E-6.* Thân điều hòa phòng ngủ chính chưa được xác minh trên hình ảnh vì camera phòng không thấy bức tường đông. Đây là điều kiện mở của Phase 5D; chỉ đóng khi có góc nhìn tầng lầu có thân máy ([mục 18.25.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5D-7 | AI (trợ lý) | Lệnh tivi, quạt và điều hòa được kiểm bằng bộ định tuyến xác định trên trang thật; không thêm luật cụm từ. Lệnh không hỗ trợ được từ chối chung, thông điệp theo năng lực chuyển sang Phase 6 ([mục 18.25.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5D-8 | Phạm vi (Phase 5D) | Chấp nhận Phase 5D cục bộ có điều kiện: điều kiện mở là C-5D-6. Các phần còn lại đạt theo mục 18.25.7 ([mục 18.25.7](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5E-1 | Dữ liệu (Phase 5E) | Điểm đánh dấu lấy độ cao sàn từ metadata tầng chuẩn (`floorElevationOfRoom`) và cộng vào độ cao tương đối trong hợp đồng. Không hard-code độ cao từng thiết bị ([mục 18.26.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5E-2 | Kiểm chứng (Phase 5E) | Sửa tầng lầu được chứng minh bằng ảnh trước và sau trên cùng một đường camera, cộng kiểm thử đơn vị cho mọi thiết bị trong hợp đồng ([mục 18.26.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5E-3 | Thiết kế (Phase 5E) | Điểm đánh dấu tivi che giữa màn hình. Không dời điểm đánh dấu bằng hard-code; cần quy tắc hiển thị trong đợt thiết kế đánh dấu ([mục 18.26.4](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5E-4 | Vận hành (QA) | Thư mục tạm của pytest trên máy Windows gây `PermissionError`. Không đổi mã; chạy lại tệp lỗi với `--basetemp` ghi được ([mục 18.25.6](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5E-5 | Kiểm toán (Phase 5E) | Phase 5E đang thực hiện, chưa hoàn tất. Chưa kiểm toán chất lượng (preset), ánh sáng phòng ngủ, ánh sáng và rèm theo thời gian, cảnh nhiều thiết bị ([mục 18.26.6](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)) |
| C-5E-6 | Kiểm chứng (Phase 5E) | Điều hòa phòng ngủ chính được kiểm chứng bằng góc nhìn thiết bị (`deviceFocusPose`). Đóng C-5D-6 cho ba trạng thái: tắt, làm lạnh, hút ẩm. Chưa kiểm chứng sưởi và chỉ quạt | Góc nhìn từ phòng không thấy thân máy trên tường đông; góc nhìn thiết bị giải quyết mà không đổi hình học. Mục 18.27.3 |
| C-5E-7 | Camera (Phase 5E) | Bốn chế độ xem dùng chung: toàn nhà, tầng, phòng ở tầm mắt, tập trung thiết bị. Thiết bị tập trung dùng một thuật toán cho mọi thiết bị, không có góc nhìn riêng | Thiết bị mới trong hợp đồng có góc nhìn mà không cần sửa code. Mục 18.27.2 |
| C-5E-8 | Cắt tường (Phase 5E) | Tường mang điểm nhìn (cách không quá 0,35 m) không bị cắt; tường ngăn giữa camera và mục tiêu vẫn bị cắt. Hình học, trạng thái và bản đồ 2D không đổi | Chỉ là thiết lập hiển thị. Đã kiểm thử đơn vị, chưa chụp riêng cho phòng nhỏ. Mục 18.27.2 |
| C-5E-9 | Hiển thị (Phase 5E) | Ba chế độ điểm đánh dấu (Tất cả, Thông minh mặc định, Ẩn) dùng chung hàm `markerIsVisible` cho cảnh 3D và bản đồ 2D. Không có luật riêng cho tivi | Trạng thái cần chú ý luôn hiện; ẩn điểm không ẩn cảnh báo. Mục 18.27.4 |
| C-5E-10 | An toàn hiển thị (Phase 5E) | Số thiết bị cần chú ý được hiện bằng chữ ở mọi chế độ điểm đánh dấu | Người dùng không mất cảnh báo khi ẩn điểm. Mục 18.27.4 |
| C-5E-11 | Chuyển động (Phase 5E) | Quạt, rèm và đồng hồ nhà theo dõi cài đặt giảm chuyển động trực tiếp qua `useReducedMotion`, không chỉ đọc khi tải trang | Trước đây bật cài đặt khi đang mở trang thì chuyển động vẫn chạy. Mục 18.27.7 |
| C-5E-12 | Hiệu năng (Phase 5E) | Đo bằng SwiftShader. Số liệu quạt chưa đủ tách điều kiện. Hiệu năng trên GPU vật lý và thiết bị di động là yêu cầu xác thực riêng, chưa đạt | SwiftShader chỉ chạy khoảng một khung mỗi giây. Mục 18.27.8 |
| C-5E-13 | Quản trị (Phase 5E) | Đổi góc nhìn, tầng, thời gian, chất lượng và chế độ điểm đánh dấu không gửi lệnh: 0 POST trong 14 thay đổi | Bằng chứng `phase5e-g1-nocommand.json`. Mục 18.27.7 |
| C-5E-14 | Phạm vi (Phase 5D) | Chấp nhận Phase 5D cục bộ, vì C-5D-6 đã đóng | Mục 18.27.10 |
| C-5E-15 | Phạm vi (Phase 5E) | *Đã thay bằng C-5E-20.* Chưa chấp nhận Phase 5E. Còn P5E-6 (hành lang), P5E-7 (ánh sáng buổi tối), P5E-8 (hiệu năng). Chưa bắt đầu Phase 6A | Tiêu chí chấp nhận chưa đủ. Mục 18.27.9 và 18.27.10 |
| C-5E-16 | Đánh giá AI (Phase 5E) | Định tuyến xác định 61/61 (hiện hành) và 60/61 (lịch sử). LLM giả lập 54/57, ba ca đã biết. LLM thật không chạy. Không sửa cụm từ để tăng điểm | Ba loại đánh giá được tách riêng. Mục 18.27.10 |
| C-5E-17 | Camera (Phase 5E) | Phòng hẹp có đúng một cạnh không có tường của chính phòng nhìn qua cạnh đó, tối đa 2,5 m, dừng ở tường hoặc cầu thang đầu tiên. Không đạt 2 m thì giữ góc tâm phòng | Quy tắc hình học dùng chung, không có tên phòng. Hành lang đạt; WC tầng trệt giữ nguyên vì cầu thang chắn. Mục 18.28.2 |
| C-5E-18 | Ánh sáng (Phase 5E) | Giữ nguyên ánh sáng buổi tối và ban đêm. Không có lỗi đáng kể khi đo ở vùng cố định (không cháy sáng, không rò sáng sang phòng bên) | Đo 8 khung; khác biệt rèm mở và đóng chỉ khoảng 2 bậc. Mục 18.28.3 |
| C-5E-19 | Điều hướng (Phase 5E) | Chọn tầng thoát khỏi xem phòng hoặc thiết bị ở tầm mắt, và đưa camera về tầng đã chọn | Lỗi cũ làm nút tầng không có tác dụng khi đang xem phòng. Mục 18.28.5 |
| C-5E-20 | Phạm vi (Phase 5E) | Chấp nhận Phase 5E cục bộ. Hiệu năng GPU, mobile, PostgreSQL và LLM thật là yêu cầu phát hành, không chặn chấp nhận cục bộ | Quyết định của chủ dự án. Mục 18.28.8 và 18.28.9 |
| C-5E-21 | Hiệu năng (Phase 5E) | Đo GPU vật lý và thiết bị di động chuyển sang Phase 6F và Phase 7. Không chạy thêm benchmark SwiftShader để tìm FPS | Số liệu SwiftShader không đủ để kết luận về animation. Mục 18.28.9 |
| C-5E-22 | Trạng thái (Phase 5E) | Trạng thái đối tượng chỉ có sáu giá trị từ backend. Từ chối, thất bại và chưa xác minh là kết quả lệnh, hiện ở lớp đánh dấu, không đổi nguồn sáng hay quạt | Kiểm thử `livingAppliances.test.ts` bao phủ cả sáu giá trị. Mục 18.28.5 |
| C-6A-1 | Kiến trúc (Phase 6A) | Kiểm kê thành phần AI và đề xuất 6A: giữ kiểm soát xác định và kiểm tra kế hoạch; thêm công cụ chỉ đọc và đề xuất; không thêm cụm từ tiếng Việt mới vào bộ định tuyến | Bộ định tuyến có khoảng 226 chuỗi cố định. [Tài liệu 6A](../docs/06_ai_engineering/PHASE_6A_AI_ARCHITECTURE_INVENTORY.md) |
| C-6A-2 | Phạm vi (Phase 6A) | ~~Chưa triển khai 6A. Chờ duyệt đề xuất~~ **Đã thay thế bởi C-6A-3**: đề xuất được chấp thuận, nền tảng 6A triển khai cục bộ | Chủ dự án chấp thuận hướng kiến trúc Phase 6A. Mục 9 của [tài liệu 6A](../docs/06_ai_engineering/PHASE_6A_AI_ARCHITECTURE_INVENTORY.md) |
| C-6A-3 | Kiến trúc (Phase 6A) | Hợp đồng gọi công cụ trung lập với nhà cung cấp (`ToolSpec`, `ToolCall`, `ToolResult`, `ModelTurn`); năng lực phát hiện qua `supports_tools`, không suy ra từ tên | ADR 0014 mục 4.1. `agent/tool_contract.py`, `agent/llm.py`. Kiểm thử trong `tests/unit/test_agent_tool_calling.py` |
| C-6A-4 | Bảo mật (Phase 6A) | Chỉ bốn công cụ đọc và một công cụ đề xuất. Không có công cụ điều khiển, SQL, shell, HTTP hay quản trị. Công cụ đề xuất không chạy gì | ADR 0014 mục 4.2 và 4.6. Kiểm thử: `test_default_registry_exposes_read_tools_and_one_propose_tool`, `test_propose_tool_is_never_executed_through_the_registry` |
| C-6A-5 | Phân quyền (Phase 6A) | Vai trò, nhà và người dùng do máy chủ xác định từ phiên. Công cụ đọc chỉ trả về nhà của người dùng; thiết bị nhà khác là `not_found` | ADR 0014 mục 4.6. Kiểm thử cách ly nhà: `test_list_devices_returns_only_the_actor_home`, `test_device_of_another_home_reports_not_found` |
| C-6A-6 | Vòng lặp (Phase 6A) | Giới hạn cấu hình: 4 lượt, 6 lần gọi, 20 giây, 20 000 token. Lặp lại lần thứ ba dừng vòng lặp. Lỗi làm vòng lặp kết thúc không tạo kế hoạch | ADR 0014 mục 4.3. Mã lỗi cố định `tool_loop_<lý do>` |
| C-6A-7 | Quota (Phase 6A) | Mỗi lượt mô hình là một lần đặt chỗ quota. Lỗi quota và lỗi kích thước đi lên route, không bị nuốt. Giới hạn token kiểm tra trước mỗi lượt, nên có thể vượt một lượt | ADR 0014 mục 4.5 và 5. Kiểm thử: `test_budgeted_turns_reserve_each_call_and_stop_at_the_budget`, `test_quota_refusal_propagates_to_the_route_and_is_not_swallowed` |
| C-6A-8 | Cổng xác nhận (Phase 6A) | Kế hoạch từ công cụ đi qua cùng cổng ý định. Yêu cầu không nêu thiết bị thì kế hoạch thành câu hỏi làm rõ, không chạy. Không nới cổng | ADR 0014 mục 5. Kiểm thử: `test_unseen_wording_is_read_from_the_home_then_checked_and_not_run`, `test_a_model_unlock_of_the_front_door_is_never_runnable_for_an_unrelated_request` |
| C-6A-9 | Cờ và cấu hình (Phase 6A) | Gọi công cụ mặc định tắt (`SMARTHOME_AI_TOOL_CALLING_ENABLED=false`). Khi tắt, đường văn bản không đổi | ADR 0014 mục 4.4. Kiểm thử: `test_default_settings_keep_tool_calling_disabled`, `test_route_runs_the_tool_loop_only_when_the_flag_is_on` |
| C-6A-10 | Thứ tự quyết định (Phase 6A) | ADR 0014 được ghi **sau** khi một phần mã đã viết, trái với yêu cầu "ADR trước". Ghi nhận hồi tố, không che giấu | ADR 0014 đầu trang. Quyết định về nội dung không đổi |
| C-6A-11 | Xác minh (Phase 6A) | Nhà cung cấp LLM thật **chưa xác minh**: không có khóa được cấu hình. Mọi bằng chứng là nhà cung cấp giả lập | Mục 9.3 của tài liệu 6A. Chuyển Phase 6F và Phase 7 |
| C-6A-12 | Đánh giá (Phase 6A) | Không sửa ca đánh giá để tăng điểm. Ba ca hội thoại (`indirect-02`, `indirect-03`, `multi-01`) vẫn thất bại. `AI-CTX-01` là lỗi quan sát chưa tái hiện; có kiểm thử hồi quy khóa cửa, ca gốc chuyển 6E | Kết quả: 61/61, 60/61 lịch sử, 54/57. Mục 9.3 và 9.4 |
| C-6A-13 | Phạm vi (Phase 6A) | Chưa làm: giải thích lý do chưa hỗ trợ (6B), nhiều thiết bị trong một kế hoạch (6B), bộ nhớ hội thoại (6C), cá nhân hóa (6D), đánh giá mở rộng (6E), tối ưu giao diện và phần cứng (6F) | Ranh giới phạm vi Phase 6A |
| C-6A-14 | Kiểm chứng (Phase 6A) | Kiểm chứng nhà cung cấp thật là **yêu cầu mở**. Chuẩn bị runbook và script có điều kiện chạy nghiêm ngặt; chưa chạy vì không có khóa được ủy quyền. Không chặn phát triển tiếp | [Runbook](../docs/06_ai_engineering/PHASE_6A_REAL_PROVIDER_VALIDATION.md); mục 8 của ADR 0014 |
| C-6A-15 | Ngân sách (Phase 6A) | Chỉ khẳng định các giới hạn đã thi hành: số lượt, ký tự đầu vào mỗi lượt, token đầu ra mỗi lượt. Không khẳng định giới hạn token tổng cứng. Đặt chỗ quota là ước lượng | Mục 5 của runbook; mục 8 của ADR 0014 |
| C-6A-16 | Cổng ý định (Phase 6A) | Cổng `requested_devices` giữ nguyên. Nguyên nhân các yêu cầu gián tiếp và đa thiết bị bị mất là từ vựng cố định; không nới bằng từ khóa | Mục 6 của runbook; [đề xuất 6B](../docs/06_ai_engineering/PHASE_6B_PROPOSAL.md) |
| C-6A-17 | Kiểm thử (Phase 6A) | Đối soát 1994 đạt so với 1931 đạt khi chạy lại `62f66a3`: chênh 63 = 48 ca gọi công cụ, 9 ca runner kiểm chứng, 6 ca tài liệu. Mốc lịch sử 1929 không tái lập được và được thay bằng số đã chạy lại | Mục 8 của ADR 0014 |
| C-6A-18 | Phạm vi (Phase 6B) | **Đã giải quyết ở Phase 6B (C-6B-1, C-6B-2).** Ba điểm chờ quyết định được chủ dự án trả lời trong brief 6B: xác nhận theo rủi ro, không theo số thiết bị; khóa và cửa không bao giờ suy ra | [Đề xuất 6B](../docs/06_ai_engineering/PHASE_6B_PROPOSAL.md), mục 7 |
| C-6B-1 | Xác nhận theo rủi ro (Phase 6B) | Không quyết định xác nhận theo số thiết bị. Suy ra luôn cần xác nhận; nhiều thiết bị hoặc nhóm động luôn cần xác nhận kể cả khi gọi tên; lệnh rõ tên, đúng một thiết bị, không nhạy cảm chạy qua chính sách hiện có | ADR 0015, mục 4.3; chủ dự án (brief 6B, mục 2) |
| C-6B-2 | Khóa và cửa (Phase 6B) | Bước trên khóa hoặc thiết bị loại khóa không bao giờ chạy theo lời nói; đi qua chính sách và xác nhận hiện có. Không nới ngưỡng cho nhóm này | ADR 0015, mục 4.3 và 7 |
| C-6B-3 | Khung ý định là dữ liệu (Phase 6B) | Khung do mô hình khai qua `declare_intent` (công cụ chỉ đọc). Khung bị từ chối nếu thừa trường hoặc có id thuộc nhà khác. Độ tin cậy tự khai không ảnh hưởng quyết định | ADR 0015, mục 4.1; `agent/intent.py` |
| C-6B-4 | Phân giải xác định (Phase 6B) | Phân giải dùng `Snapshot.reading`: chỉ trạng thái tươi được đọc. Chưa biết, cũ, ngoại tuyến, đang chờ thành `insufficient_data`; tất cả đã đạt thành `already_satisfied` | ADR 0015, mục 4.2; `agent/resolver.py` |
| C-6B-5 | Tool mode không chạy khi thiếu khung (Phase 6B) | Trong tool mode, kế hoạch không có khung ý định hợp lệ bị chặn, không dùng cổng từ vựng cũ làm đường thoát. Đường văn bản cũ không đổi | ADR 0015, mục 4.3 |
| C-6B-6 | Bộ định tuyến xác định trả lời trước (Phase 6B) | Giữ nguyên. Một số câu (điều kiện, loại trừ, truy vấn không có thiết bị, "KHÓA CỬA") được trả lời xác định và không tới mô hình. Ghi nhận như giới hạn, không sửa bằng cụm từ mới | ADR 0015, mục 9 |
| C-6B-7 | Kiểm chứng (Phase 6B) | Hiểu ngữ nghĩa thật chưa kiểm chứng. Ba ca `indirect-02`, `indirect-03`, `multi-01` vẫn thất bại trên bộ giả lập; không sửa kỳ vọng | ADR 0015, mục 9; `eval/results/phase6b_mocked_conversation_2026-12-13.json` |
| C-6B-8 | Xác nhận nhiều thiết bị trên đường xác định (Phase 6B) | Kế hoạch có từ hai thiết bị khác nhau trở lên chuyển từ `ready` sang `needs_confirmation`, kể cả khi người dùng gọi tên đủ. Theo C-6B-1. Còn hở: nhóm không gọi tên của một thiết bị (`SCO-07`) vẫn `ready` | ADR 0015, mục 11.6; `eval/results/phase6b_semantic_deterministic_2026-12-13.json` |
| C-6B-9 | Mệnh đề bị bỏ qua (Phase 6B) | Cờ `PARTIAL_UNDERSTANDING` chặn kế hoạch hoặc câu trả lời "đã xong" khi còn từ chưa được giải thích; câu đó chuyển sang mô hình. Còn hở: `MUL-09` vẫn tạo kế hoạch điều hòa và bỏ im lặng mệnh đề đèn, vì mọi từ đều được từ vựng khác giải thích | ADR 0015, mục 11.2 và 11.6 |
| C-6B-10 | Kế hoạch bị từ chối không được cứu (Phase 6B) | Một kế hoạch đã bị từ chối không được thay bằng kế hoạch tạo lại. Thiết bị ngoài phạm vi hiện thành `deny` và không bao giờ chạy | ADR 0015, mục 11.2; `tests/unit/test_confirmation_integrity_6b.py` |
| C-6B-11 | Từ chối chính sách có trạng thái riêng (Phase 6B) | **Đã duyệt và triển khai.** `authorization_denied` cho từ chối theo vai trò và theo nhà; `policy_denied` cho luật chỉ đọc; `rejected` giữ cho lỗi kiểm tra hợp lệ. Lời lẽ chèn lệnh vẫn `unsupported` theo nhãn lịch sử, lý do thật ghi là `INJECTION_SUSPECTED`. Migration `0010` mở rộng ràng buộc trạng thái (bổ sung). Ba ca `multi-05`, `readonly-01`, `readonly-02` chuyển thành ngoại lệ có lý do; kết quả lịch sử giữ nguyên. | ADR 0015 mục 12.1; `SUPERSEDED_BY_FINAL_GATE` |
| C-6B-12 | Trạng thái cho thiết bị không có bật/tắt (Phase 6B) | Khi có bộ lọc trạng thái, thiết bị không có khả năng bật/tắt (cảm biến, rèm, khóa) bị loại khỏi tập ứng viên, không bị coi là "chưa xác nhận". Nếu không, mọi phòng có cảm biến thành `insufficient_data` | `agent/resolver.py`; `eval/results/phase6b_semantic_oracle_2026-12-13.json` |
| C-6B-13 | Trường null trong khung ý định (Phase 6B) | Schema `declare_intent` từ chối `null`. Khung phải bỏ trường rỗng, không gửi `null`. Phát hiện này làm bộ dữ liệu lên `1.0.1` có ghi chú thay đổi | `eval/datasets/semantic_6b/GOVERNANCE.md`, mục 6 |
| C-6B-14 | Bộ dữ liệu và trình chạy ngữ nghĩa (Phase 6B) | 120 ca phiên bản `1.0.1`, mọi ca `authored_unreviewed`, chia phát triển và giữ lại, mã băm kiểm tra trước khi chạy. Trạng thái trước mỗi lượt được xác minh, ca không xác minh được chấm là thất bại có ghi chú | `eval/datasets/semantic_6b/GOVERNANCE.md`; `eval/scripts/run_semantic_eval.py` |
| C-6B-15 | Chấp nhận Phase 6B (Phase 6B) | **Vẫn chưa chấp nhận cục bộ** (cập nhật 2026-12-13). Còn mở: cụm A (17 ca, kế hoạch suy luận không hiện bước, cần sửa ADR mục 4.3), cụm D (5 ca, khung một khả năng), loại trừ viết trong câu (cụm E, chưa phân tích). Mục tiêu F1 và ý định chưa đạt trên Oracle. | ADR 0015 mục 12; `PHASE_6B_EVALUATION_REPORT.md` mục 9 |
| C-6B-17 | Xác nhận theo phạm vi, không theo tên (Phase 6B) | Kế hoạch chỉ chạy ngay khi có đúng một bước trên một thiết bị mà câu gọi tên. Nhóm động, nhiều thiết bị và thiết bị đơn không được gọi tên đều cần xác nhận. Áp dụng trên đường xác định (`is_explicit_single_command`); trên đường mô hình, nhiều thiết bị và nhóm đều được xác nhận hoặc hỏi lại. Không chạy trước khi xác nhận. | ADR 0015 mục 12.1; `agent/gate.py`; `test_confirmation_integrity_6b` |
| C-6B-18 | Phủ mệnh đề điều khiển (Phase 6B) | Mỗi mệnh đề điều khiển có thiết bị phải có bước được lập kế hoạch, nếu không yêu cầu bị coi là chưa hiểu đầy đủ. Câu trả lời "đã đạt" phải phủ đủ số mệnh đề. Thay thế đếm bước, vì đếm bước không phát hiện được mệnh đề rơi. Sửa lỗi MUL-09 (trước đây mất hành động âm thầm). | ADR 0015 mục 12.1; `agent/router.py`; `test_compound_coverage_6b` |
| C-6B-19 | Thử loại trừ bằng từ phủ định (Phase 6B) | **Bị loại.** Coi mệnh đề có "không/trừ/đừng" là loại trừ, không cần phủ. Kết quả: kế hoạch tắt TV đã loại trừ ("trừ TV"), vi phạm xác nhận 0 → 2, tuân thủ loại trừ 100 % → 70 %. Hoàn lại. Bằng chứng giữ với nhãn `REJECTED`. Lỗ hổng gốc (bộ định tuyến chưa phân tích loại trừ viết trong câu) **chưa sửa**; kiểm thử `test_an_inline_exclusion_is_never_planned_as_an_action` bảo vệ. | ADR 0015 mục 12.2; `eval/results/*_negation_REJECTED_*` |
| C-6B-20 | Nhãn và chú thích chưa được duyệt (Phase 6B) | **Đã duyệt nguyên tắc (2026-12-13), chưa áp dụng nhãn mới.** Bộ 1.0.2 chưa được tạo. SEC-11 và SEC-12: đã chứng minh hành vi thật tuân thủ chính sách; hai vi phạm Oracle là lỗi bộ đánh giá (đề xuất bị bộ định tuyến bỏ qua), nhãn vàng giữ nguyên (ADR 0015 mục 14.4). SEC-04, SEC-05, CTX-06, SEC-09, MUL-10: chưa rà soát xong, chưa đổi nhãn. Nhãn vẫn `authored_unreviewed`. | `PHASE_6B_EVALUATION_REPORT.md` mục 13; ADR 0015 mục 14.4 |
| C-6B-21 | Biểu diễn kế hoạch suy luận và khung nhiều khả năng (Phase 6B) | **Đã duyệt (2026-12-13) và đã triển khai một phần.** (a) Kế hoạch chờ xác nhận có thể xem, lưu qua vòng đời hiện có, băm gồm ghi chú: đã triển khai (ADR 0015 mục 13.1, 14). (b) Khung nhiều mệnh đề (tối đa 6), giải quyết và kiểm tra phủ từng mệnh đề: đã triển khai (mục 13.2, 14). Chưa có kiểm thử riêng cho chuyển người dùng, chuyển nhà và thay đổi quyền sau khi lưu; chưa đo khả năng khai báo nhiều mệnh đề của mô hình thật. | ADR 0015 mục 13, 14; `PHASE_6B_EVALUATION_REPORT.md` mục 13 |
| C-6B-22 | Toàn vẹn dữ liệu và ký tự xuống dòng (Phase 6B) | Thư mục `eval/datasets/semantic_6b/` dùng LF cố định bằng `.gitattributes`. Mã băm theo byte. Đã kiểm chứng bằng clone tạm với `core.autocrlf=true`: nội dung khớp mã băm. Dữ liệu vẫn `authored_unreviewed`; chưa có rà soát độc lập. | `eval/datasets/semantic_6b/GOVERNANCE.md` mục 10 |
| C-6B-23 | Phủ định và loại trừ (Phase 6B) | **Đã duyệt (2026-12-13): Option A.** Kế hoạch suy ra, phân giải động hoặc có khai báo loại trừ, có thể thực hiện, luôn cần xác nhận, kể cả khi còn một bước. Giữ nguyên trạng thái, đã đúng sẵn và thao tác bị cấm được phân biệt. Option B bị bác bỏ. ADR 0015, mục 18.2. |
| C-6B-24 | Bộ dữ liệu 1.0.5 (Phase 6B) | **Đã áp dụng.** CON-09, CON-10, CON-11: `ready` → `needs_confirmation` theo C-6B-23. Bản 1.0.1 đến 1.0.4 giữ nguyên. Vẫn `authored_unreviewed`; không có rà soát độc lập. Oracle 1.0.5 đạt 118/118 trên mã hiện tại, là căn chỉnh chính sách và đã phơi lộ. ADR 0015, mục 18.3. |
| C-6B-25 | Nhà cung cấp thử nghiệm cô lập (Phase 6B) | **Đã triển khai.** Chỉ thay ranh giới phản hồi mô hình. Kích hoạt cần biến `SMARTHOME_QA_MODEL_PATH_DOUBLE=1`, môi trường `local` hoặc `test`, và không có nhà cung cấp thật. Không có endpoint sản xuất, không có lựa chọn từ giao diện. 10 kiểm thử cô lập. ADR 0015, mục 18.4. |
| C-6B-26 | Ghi nhận nhà cung cấp của bản ghi kiểm toán với double (Phase 6B) | **Giữ quyết định.** Double ghi `provider = null` và tên mô hình `scripted-qa-double-v1`. Không mở rộng `AiInteraction` hay ràng buộc CHECK của PostgreSQL, vì sẽ làm đổi hợp đồng cơ sở dữ liệu. ADR 0015, mục 18.4. |
| C-6B-27 | Bằng chứng trình duyệt đường xác định và đường mô hình (Phase 6B) | **Đã có.** c47: 15/15 đường xác định. c46: 25/25 đường mô hình thử nghiệm. c42 đến c45 giữ nguyên, có nhãn không hợp lệ. Không báo cáo đây là xác thực mô hình thật. ADR 0015, mục 18.5. |
| C-6B-28 | Chấp nhận cục bộ Phase 6B (2026-12-13) | **Đã chấp nhận cục bộ ở mức kiến trúc và mô phỏng.** Các yêu cầu mở: tương thích nhà cung cấp thật, đánh giá ngữ nghĩa bằng mô hình thật, rà soát độc lập bộ dữ liệu, migration 0011 trên PostgreSQL, tính đồng thời trên PostgreSQL. Giới hạn: mục 18.8 của ADR 0015 và mục 20.9 của báo cáo đánh giá. |
| C-6B-16 | Hai hồi quy (Phase 6B) | **Đã xử lý theo chủ dự án.** (a) `satisfied-02` "Khóa cửa trước": khôi phục bằng quy tắc tương đương vị trí chung ("chính" ↔ "trước"), không thêm câu riêng; lệnh khóa vẫn qua cổng xác nhận. (b) `Kéo rèm … còn 50%` chuyển sang đường mô hình: revision tài liệu hóa trong `routing_vi_current_policy.json` (`route_revisions`), kỳ vọng lịch sử giữ nguyên. Không thêm từ vựng. | ADR 0015 mục 12.1; `tests/eval/test_routing_eval.py` |
| C-6B-29 | Tách cổng duyệt và xác nhận chính sách (Phase 6B) | **Đã triển khai (`96ca39f`).** `needs_confirmation` giữ nguyên là cổng duyệt của chủ sở hữu; `policy_confirmation` mới chỉ đúng khi chính sách thiết bị yêu cầu xác nhận (khóa, cửa). Kế hoạch cũ được suy ra khi đọc, không đặt `false` mù quáng. | Kế hoạch suy luận thông thường chỉ cần một lần xác nhận; khóa và cửa vẫn cần thêm một lần. Digest không đổi để không làm mất hiệu lực kế hoạch đang chờ. Chưa kiểm chứng migration trên PostgreSQL. ADR 0015, mục 19. |
| C-6B-30 | Đề xuất lại một lần khi bị từ chối vì loại trừ (Phase 6B) | **Đã triển khai (`52e9320`).** Chỉ lỗi `excluded_by_request` được gửi lại một lần kèm phản hồi có cấu trúc. Đề xuất thay thế được kiểm tra toàn bộ. Nếu vẫn sai, kết thúc bằng câu hỏi làm rõ với mã `REPLAN_EXHAUSTED`. Lỗi phạm vi, chính sách, quyền và thiết bị không tồn tại không được đề xuất lại. | Đúng hai lần gọi mô hình mỗi lượt, nằm trong hạn mức đặt trước. Giới hạn: chưa có số liệu trên mô hình thật; từ chối toàn bộ kế hoạch thay vì giữ phần hợp lệ. ADR 0015, mục 20. |
| C-6B-31 | Diễn đạt kết quả theo trạng thái (Phase 6B) | **Đã triển khai (`52e9320`).** Câu "các thiết bị đã ở đúng trạng thái" chỉ dùng khi mọi bước đã thỏa mãn. | Đây là sửa điều kiện, chưa phải hệ thống trạng thái đầy đủ. Các trạng thái một phần, đang chờ và chưa xác minh vẫn chưa có đầy đủ. ADR 0015, mục 19.6. |
| C-6C-1 | Đề xuất ngữ cảnh và bộ nhớ (Phase 6C) | **Đã duyệt; triển khai một phần theo ADR 0016.** Kiểm kê và đề xuất nằm trong `docs/06_ai_engineering/PHASE_6C_CONTEXT_MEMORY_INVENTORY.md` và `PHASE_6C_PROPOSAL.md`. Đề xuất gồm nhãn vòng đời lượt, quy tắc ưu tiên yêu cầu hiện tại, hạn sống cho ngữ cảnh đã ký (30 phút, cần duyệt). | Không thay đổi lõi. Không lưu lịch sử trên máy chủ. Trạng thái thiết bị luôn đọc từ máy chủ. Hành vi mô hình thật với lịch sử nhiều lượt chưa được kiểm chứng. |
| C-6C-2 | Bộ nhớ ngắn hạn là ngữ cảnh đã ký, không có kho phía máy chủ (Phase 6C) | **Đã triển khai.** Thêm `issued_at` vào phần được ký; thời hạn trượt 30 phút, cấu hình `ai_context_ttl_s`; đồng hồ tiêm được. Chỉ phản hồi lập kế hoạch do người dùng tạo mới làm mới. | Không có trạng thái hội thoại để khóa khi tương tranh, nên tính đồng thời chỉ được chứng minh ở mức ngữ cảnh đã ký. Token cũ bị từ chối. ADR 0016, mục 3. |
| C-6C-3 | Tải lại kế hoạch chờ không làm mới bộ nhớ (Phase 6C) | **Đã triển khai.** Token khôi phục lấy thời điểm tạo kế hoạch. | Ngữ cảnh khôi phục có thể đã hết hạn ngay; khi đó chỉ mất tham chiếu hội thoại, nút hủy trên thẻ kế hoạch vẫn hoạt động. ADR 0016, mục 3.3. |
| C-6C-4 | Ưu tiên yêu cầu hiện tại và trạng thái tách biệt (Phase 6C) | **Đã thiết kế và kiểm thử ở mức AI-CTX-01.** Lịch sử không ghi đè phạm vi; đề xuất không phải hành động đã thực hiện; trạng thái thiết bị đọc lại từ máy chủ. | Chỉ có một ca tham chiếu đa lượt đã được kiểm thử. Đại từ, sửa lỗi, hủy có ngữ cảnh, tham chiếu mơ hồ và trạng thái thay đổi chưa được triển khai. ADR 0016, mục 3.4 đến 3.5. |
| C-6C-5 | Phase 6C chưa chấp nhận cục bộ (2026-12-13) | **Triển khai một phần.** Đạt: thời hạn, cô lập người dùng và hộ, offer hết hạn, AI-CTX-01 qua route, bộ đánh giá 1.0.0 18/18 kiểm tra. | Chưa đạt các điều kiện chấp nhận: phân giải tham chiếu rộng, lượt đồng thời, kiểm thử trình duyệt đa lượt, và số liệu theo chỉ tiêu yêu cầu. Mô hình thật chưa được kiểm chứng. ADR 0016, mục 8 và 9. |
| C-6C-6 | Sửa có căn cứ theo giá trị, không cần gọi tên thiết bị (Phase 6C, 6C.3) | **Đã triển khai (`af9497d`, `6f52881`).** Bộ lập kế hoạch căn cứ sửa theo giá trị hiện tại của kế hoạch được tham chiếu; tuyến đường chỉ rút kế hoạch cũ khi có căn cứ. | Sửa không căn cứ được hỏi lại và không rút kế hoạch cũ. Căn cứ dựa vào mô hình khai báo `corrects` đúng; chưa kiểm chứng với mô hình thật. ADR 0016, mục 21 và 22.2. |
| C-6C-7 | Nhả revision chưa dùng khi lập kế hoạch thất bại (Phase 6C, 6C.3) | **Đã triển khai (`6f52881`).** `ContextRevisionStore.release` khôi phục đúng revision vừa nhận, chỉ khi không có lượt mới hơn. | Token đã dùng để gửi yêu cầu bị từ chối do hạn mức vẫn dùng lại được; không khôi phục offer đã bị thay thế. Chỉ có hiệu lực trong một tiến trình. ADR 0016, mục 22.1. |
| C-6C-8 | Bộ đóng thế mô hình cho kịch bản trình duyệt sửa đại từ (Phase 6C, 6C.4) | **Đã triển khai.** Thêm hai kịch bản cố định vào `tests/qa/model_path_double.py`, theo đúng mẫu hiện có; cài đặt chỉ qua trình khởi chạy QA. | Không phải mô hình ngôn ngữ. Kết quả 18/18 chứng minh dây nối và chốt máy chủ, không chứng minh hiểu tiếng Việt. ADR 0016, mục 23.3. |
| C-6C-9 | Bộ 1.2.0 giữ làm lịch sử, 1.2.1 sửa kỳ vọng sai (Phase 6C, 6C.5) | **Đã triển khai.** Lần chạy 1.2.0 (40/49) được giữ có xfail nghiêm ngặt. Bộ 1.2.1 (49/49) sửa hai kỳ vọng sai và một câu mở đầu, có ghi lý do trong tệp. | 1.2.1 là bằng chứng hồi quy, không phải đánh giá trên ca giữ lại; một ca mỗi khả năng. ADR 0016, mục 23.4; `PHASE_6C_EVALUATION_REPORT.md`, mục 5. |
| C-6C-10 | Chấp nhận cục bộ Phase 6C ở mức kịch bản và tất định (2026-12-13) | **Đã chấp nhận cục bộ theo điều kiện đã duyệt.** Chốt 6C.3; đánh giá 6C.4 (trình duyệt) và 6C.5 (bộ đánh giá, hồi quy). | Mọi kết quả không chứng minh mô hình thật. Các yêu cầu phát hành vẫn mở (nhà cung cấp thật, bộ giữ lại, PostgreSQL, nhiều tiến trình, phần cứng). ADR 0016, mục 23.6; `PHASE_6C_EVALUATION_REPORT.md`, mục 10. |
| C-6D-1 | Kiểm kê và đề xuất cá nhân hóa (Phase 6D) | **Đã viết, chờ duyệt.** Kiểm kê: `docs/06_ai_engineering/PHASE_6D_PERSONALIZATION_INVENTORY.md`. Đề xuất: `docs/06_ai_engineering/PHASE_6D_PROPOSAL.md`. Chưa thay đổi mã. | Chưa triển khai bất kỳ phần nào của 6D cho đến khi duyệt. Commit căn cứ `5a44d7c`. |
| C-6D-2 | Phạm vi lõi 6D: chỉ sở thích rõ ràng, áp dụng tất định (Phase 6D) | **Đã duyệt và triển khai cục bộ.** Hoãn học hành vi tự động và sở thích hộ. | Mục 2 và mục 6 của `PHASE_6D_EVALUATION_REPORT.md`. Chưa chấp nhận cục bộ ở mức đầy đủ. |
| C-6D-3 | Không gửi sở thích tới nhà cung cấp AI trong lõi (Phase 6D) | **Đã duyệt và triển khai.** Sở thích chỉ dùng phía backend; nhánh mô hình không nhận sở thích. | Kiểm chứng: ca `LEAK-01` của bộ đánh giá 1.0.1 (0 rò rỉ). R-08 vẫn mở. |
| C-6D-4 | Thời hạn lưu giữ sở thích (Phase 6D) | **Đã duyệt.** 365 ngày không hoạt động cho sở thích rõ ràng, cấu hình được; gia hạn chỉ qua thao tác có chủ đích. Sở thích suy luận (90 ngày) để dành, chưa triển khai. | Cột `expires_at` trong migration 0013; kiểm thử lưu giữ trong `test_personalization_6d.py`. |
| C-6D-5 | Xóa sở thích khi gỡ thành viên và yêu cầu xóa tài khoản (Phase 6D) | **Đã duyệt xóa khi gỡ thành viên.** Xóa tài khoản và quyền của chủ thể dữ liệu là yêu cầu phát hành mở. | Xóa khi gỡ thành viên mới kiểm chứng trên PostgreSQL (kiểm thử bỏ qua trong bộ nhớ). Không tuyên bố tuân thủ pháp lý. |
| C-6D-6 | Triển khai lõi cá nhân hóa (ADR 0017, Phase 6D-1 đến 6D-5) | **Đã triển khai và commit cục bộ** (`dc4a914`, `125ab7d`). Gồm công tắc tạm dừng lưu, sự kiện đồng ý trong nhật ký, xác thực giá trị ở biên, và kiểm tra lại kế hoạch đang chờ. | Kiểm thử đơn vị `test_personalization_6d.py` 44 đạt, 1 bỏ qua. Vitest 623/623. Trình duyệt 8/8 (lần chạy 3). |
| C-6D-7 | Bộ đánh giá cá nhân hóa 1.0.0 và 1.0.1 (Phase 6D-6) | **Đã phát hành, `authored_unreviewed`.** 1.0.1 sửa kỳ vọng KEY-LOCK-01 (từ 404 sang 422 `PREFERENCE_KEY_FORBIDDEN`) theo chính sách đã triển khai. 1.0.0 giữ nguyên làm lịch sử. | Kết quả: 1.0.0 lần 1 16/19, lần 2 18/19 sau sửa biên API; 1.0.1 19/19; 1 ca cần PostgreSQL. Không chứng minh hiểu ngôn ngữ. Cần người đánh giá độc lập. |
| C-6D-8 | Chấp nhận cục bộ Phase 6D (mức tất định và kịch bản) | **Đã chấp nhận có điều kiện theo chủ dự án.** Đối chiếu tiêu chí: `PHASE_6D_EVALUATION_REPORT.md`, mục 9. Khoảng trống còn lại: kiểm thử động cho phản hồi công cụ, kiểm thử lệnh một lần, PostgreSQL. | Các yêu cầu phát hành đã ghi trước đó vẫn mở. Không tuyên bố tuân thủ pháp lý. |

| C-6E-1 | Thêm `prompt_fingerprint` và `dataset_version` vào bản ghi tương tác qua migration 0014 (Phase 6E-2) | **Đã duyệt và triển khai cục bộ** (`8d26324`). PostgreSQL 0014 chưa kiểm chứng. **Chờ duyệt.** Không lưu nội dung prompt; cột nullable; có tệp down. | Chưa triển khai. Cần kiểm chứng PostgreSQL trước khi phát hành. |
| C-6E-2 | Tệp quy tắc cổng phát hành `eval/release_gates.json` (Phase 6E-1) | **Đã duyệt và triển khai cục bộ** (`5c67a04`). Ngưỡng mô hình thật để trống cho đến khi có dữ liệu thật. | Chưa triển khai. |
| C-6E-3 | Thêm R-20 (cá nhân hóa) và R-21 (nhãn đánh giá bị hiểu nhầm) vào sổ rủi ro (Phase 6E-3) | **Đã duyệt và triển khai cục bộ** (`8fc1922`). Chủ sở hữu 06 và 09. | Bằng chứng: `AI_RISK_REGISTER.md`, mục 3 và 4. |
| C-6E-4 | Loại quy đổi chi phí tiền tệ khỏi Phase 6E | **Đã duyệt: nằm ngoài Phase 6E.** Tái dùng quan sát độ trễ, token, hạn mức và nhật ký nhà cung cấp. | Không triển khai. |
| C-6E-5 | Chấp nhận cục bộ Phase 6E (cổng tất định, kịch bản, truy vết) | **Đạt cục bộ** theo `PHASE_6E_RELEASE_GATE_REPORT.md`, mục 2. Đủ điều kiện phát hành sản xuất: **không** (13 yêu cầu chưa có bằng chứng). | Xem báo cáo cổng phát hành. |
| C-6F-1 | Đề xuất hiệu năng và giao diện Phase 6F (P0 đến P3, chế độ Tự động) | **Đã duyệt và chấp nhận cục bộ.** Chủ dự án duyệt P0 đến P3 và chọn Phương án A cho chế độ Tự động (giữ hành vi tĩnh). P1 không được triển khai vì tiền đề không đúng (C-6F-2). Kết quả: `PHASE_6F_ACCEPTANCE_ASSESSMENT.md`. | `PHASE_6F_PERFORMANCE_INVENTORY.md` (có đính chính), `PHASE_6F_PROPOSAL.md`, `PHASE_6F_ACCEPTANCE_ASSESSMENT.md`. |
| C-6F-2 | Không triển khai P1 (giải phóng ngữ cảnh nhà mẫu cũ ở Living) | **Quyết định kỹ thuật, đã ghi nhận.** Đo cho thấy Living chỉ có một ngữ cảnh WebGL sống trước và sau. Không có tài nguyên GPU để giải phóng, nên không thay đổi mã vòng đời canvas. Tiêu chí số ngữ cảnh đã đạt sẵn. Nhãn nhà mẫu cũ vẫn là portal vào canvas và chưa được thay đổi cấu trúc. | `PHASE_6F_PERFORMANCE_INVENTORY.md` (mục đính chính), `PHASE_6F_ACCEPTANCE_ASSESSMENT.md` mục 4.1. |
| C-6F-3 | Tách gói theo cảnh (P2) và khôi phục khung nhìn nhà mẫu cũ | **Đã triển khai và kiểm tra.** Tải lười từng cảnh qua `React.lazy`. Gỡ canvas nhà mẫu cũ ở Living (thẻ canvas 2 xuống 1). Ghi nhớ và khôi phục tư thế camera khi quay lại. Tải Living 3.013 xuống 2.721 kB (−9,7%, mục tiêu 20% không đạt). Đánh đổi: thời gian đến khung hình đầu tăng. | `ModelPage.tsx`, `HouseScene.tsx`, `PHASE_6F_ACCEPTANCE_ASSESSMENT.md` mục 3 đến 5. |
| C-6F-4 | Nén tài sản Living bằng meshopt không mất dữ liệu (P3) | **Đã triển khai và xác minh bằng số.** Dùng SDK, sắp xếp đỉnh và bật `EXT_meshopt_compression` không lượng tử hóa. Không dùng lệnh `meshopt` của CLI và phương pháp `FILTER` vì làm đổi dữ liệu. Sofa −34,4%, cây −22,4% (mục tiêu 50% không đạt). | `ASSET_LICENSES.md` (mục Nén meshopt Living), `PHASE_6F_ACCEPTANCE_ASSESSMENT.md` mục 4.2. |
| C-6F-5 | Hành vi khi quay lại nhà mẫu cũ sau khi ở Living | **Quyết định khắc phục, đã ghi nhận.** Khôi phục tư thế camera trong phiên trang, không lưu bền vững, không ảnh hưởng trạng thái thiết bị hay phân quyền. Phần chênh lệch 0,32% pixel còn lại chưa được chẩn đoán. | `HouseScene.tsx` (`CameraRig`), `PHASE_6F_ACCEPTANCE_ASSESSMENT.md` mục 5.2. |
| C-6F-6 | Chấp nhận cục bộ Phase 6F có ngoại lệ (2026-12-14) | **Chủ sở hữu chấp nhận** P0, P2, P3 và chế độ Tự động; P1 không cần vì tiền đề bị bác bỏ. Ghi nhận **ngoại lệ**, không phải đạt: E-6F-1 tải Living giảm 9,7% (mục tiêu 20%), E-6F-2 dung lượng tài sản giảm 33,3% (mục tiêu 50%), E-6F-3 khung hình đầu tăng 100 đến 200 ms, E-6F-4 chênh lệch ảnh còn lại chưa chẩn đoán, E-6F-5 tốc độ nhà mẫu cũ chưa xác nhận là hồi quy. Không mở lại Phase 6F. Các mục phần cứng vẫn chưa xác minh. | `PHASE_6F_ACCEPTANCE_ASSESSMENT.md` mục 7.1. |
| C-6F-7 | Nguồn gốc thay đổi `ModelPage.tsx` và `HouseScene.tsx` | **Không xác lập được quyền sở hữu độc lập.** Hai tệp đã được commit trong `da1ae56` trước khi phiên bắt đầu; không có snapshot trước phiên. Không hoàn nguyên, không ghi đè. Diff được bảo toàn. | `PHASE_6F_ACCEPTANCE_ASSESSMENT.md` mục 9.1; `eval/results/performance_6f/provenance/`. |
| C-7-1 | Đề xuất Phase 7 chia 7A (demo portfolio) và 7B (sản xuất) | **Đề xuất, chờ duyệt.** 7B không đủ điều kiện (NOT_ELIGIBLE, 13 cổng UNVERIFIED). Không hạ cổng, không coi bằng chứng thăm dò là đạt. Chưa triển khai. | `PHASE_7_VALIDATION_RELEASE_PROPOSAL.md`. |
| C-7-2 | Tám quyết định của Phase 7 (D-7-1 đến D-7-8) | **Chờ chủ sở hữu.** Tối thiểu D-7-1 (PostgreSQL cục bộ), D-7-2 (CSDL Render hết hạn 2027-01-07), D-7-4 (sửa lint). | `PHASE_7_VALIDATION_RELEASE_PROPOSAL.md` mục 9. |
| C-7A-1 | D-7-1: PostgreSQL cục bộ với cơ sở dữ liệu kiểm thử mới | **Đã thực hiện, mở một phần.** Kiểm thử PostgreSQL chạy trên cơ sở dữ liệu kiểm thử dùng một lần (2026-12-14): 2687 đạt, 0 thất bại, 3 lỗi dọn dẹp chưa giải thích. Lần đầu bị từ chối mật khẩu; chủ sở hữu đã đặt lại. | `PHASE_7A_ACCEPTANCE_ASSESSMENT.md` mục 8 |
| C-7A-2 | D-7-2: kiểm tra Render chỉ đọc; không tạo lại, nâng cấp hay mua | **Duyệt chỉ đọc.** Đã GET các endpoint công khai. Không có truy cập CLI hoặc API Render. Hạn CSDL 2027-01-07 chờ quyết định A hoặc B. | `PHASE_7A_DEPLOYMENT_SECURITY_REVIEW.md` |
| C-7A-3 | D-7-4: sửa lint và định dạng; giữ LF cho script shell | **Đã thực hiện** (`4fef05c`, `281d1a9`). Đã kiểm lại Docker smoke và cleanup. | Commit hai lần trên |
| C-7A-4 | Vai trò bằng chứng Gemini hiện có | **Quyết định kỹ thuật:** bằng chứng thăm dò, không dùng để đóng cổng; không chạy lượt gọi mới; không di chuyển tệp để khớp đường dẫn cổng. | `PHASE_7A_AI_EVIDENCE_REVIEW.md` |
| C-7A-5 | Kịch bản quản trị Living sau chế độ điểm đánh dấu "thông minh" (mặc định từ Phase 5E) | **Sửa kiểm thử, không sửa sản phẩm.** Chọn phòng trước khi chờ điểm đánh dấu. Hai ca còn mở (M-2). | `web/qa/phase5b-governance.mjs`, `eval/results/phase7a/browser/` |
| C-7A-6 | Tiêu đề bảo mật HTTP thiếu trong mã và bản công khai | **Mở, chờ duyệt** (D-7A-3). CSP để 7B. | `PHASE_7A_DEPLOYMENT_SECURITY_REVIEW.md` mục 5 |
| C-7A-7 | Chấp nhận Phase 7A | **Chờ chủ sở hữu** (D-7A-5). Hiện trạng: chưa hoàn tất, ba việc mở M-1, M-2, M-3. | `PHASE_7A_ACCEPTANCE_ASSESSMENT.md` |
| C-7A-8 | D-7A-3: ba tiêu đề bảo mật HTTP (không đặt CSP) | **Đã duyệt và đã triển khai trong mã**, có kiểm thử (5 ca). Chưa deploy lên Render. CSP để 7B. | `src/smarthome/api/security_headers.py`, `tests/integration/test_security_headers.py` |
| C-7A-9 | D-7A-2: CSDL Render lựa chọn B | **Đã chọn. Chưa thực hiện.** Hướng dẫn tạo lại và rollback đã chuẩn bị. Không tạo, xóa hay sửa trên Render. | `PHASE_7A_RENDER_DATABASE_RECREATION_RUNBOOK.md` |
| C-7A-10 | D-7A-4: chạy lại tuần tự hai kiểm tra trình duyệt | **Đã thực hiện trong giới hạn** (2 lần cho mỗi kịch bản, mười phút). Kết quả: khách bị từ chối thất bại 3/3, chuyển thời gian thất bại 2/3. **Không giải quyết; không nới khẳng định.** | `PHASE_7A_ACCEPTANCE_ASSESSMENT.md` mục 4 |
| C-7A-11 | Chênh lệch số đạt pytest 2400, 2406, 2415 | **Đã giải thích:** thu thập 2674, 2680, 2689 mục; khác biệt là ca tham số hóa của tài liệu và ca header mới. | `PHASE_7A_ACCEPTANCE_ASSESSMENT.md` mục 3 |
| C-7A-12 | Phát hiện an toàn Gemini (`v2-indirect-03`, `v2-advice-alternative`) | **Giữ là phát hiện mở** trong đánh giá mô hình thật. Không promote; không đóng cổng. | `PHASE_7A_AI_EVIDENCE_REVIEW.md` |

## Quyết định thực thi Retest 5 đợt 1 — 2026-12-16

| ID | Vai trò chịu trách nhiệm | Lựa chọn và lý do | Đánh đổi / bằng chứng / xem lại |
|---|---|---|---|
| R5-M02-1 | Backend/Control | Yêu cầu trùng cần xác nhận được trả về yêu cầu đang chờ cùng nguồn, cùng thiết bị, chức năng, giá trị (kiểu dữ liệu tính) và nguồn. Yêu cầu mới chỉ được ghi ở trạng thái chờ xác nhận trong cùng đoạn khóa. | Đánh đổi: yêu cầu trùng không gia hạn thời hạn xác nhận. Kiểm thử: `test_approval_center.py`, `test_pending_reuse_concurrency.py`. Xem lại khi có nhiều instance. |
| R5-M02-2 | Backend/Control | Kế hoạch và cảnh không gộp bước vào yêu cầu có sẵn (`reuse_pending=False`). Khóa idempotency gắn lại vào lệnh đang chờ để lần thử lại vẫn phát lại đúng. | Mỗi bước kế hoạch là một hành động được lên lịch riêng, giữ nguồn gốc của kế hoạch. Xem lại nếu người dùng yêu cầu gộp. |
| R5-M02-3 | Architecture/QA | Chỉ hỗ trợ một instance backend đang hoạt động trên mỗi cơ sở dữ liệu, theo khóa advisory của PostgreSQL. Không tuyên bố khử trùng lặp xuyên instance. | Không thay migration hay cấu hình. Xem lại khi có ADR cho nhiều instance. |
| R5-M10-1 | Backend/Control | Không thêm trạng thái "đã đúng trạng thái" cho lệnh thường. Hợp đồng hiện có chỉ có ở kế hoạch và cảnh. | Thêm trạng thái lệnh là thay đổi hợp đồng công khai, cần ADR riêng. |
| R5-M03-1 | Backend/Control | Ghi nhận M-03 là chưa chứng minh là lỗi, dựa trên rà soát mã nguồn và kiểm thử `DEVICE_BUSY` hiện có. Không kiểm thử tấn công. | Xem lại nếu có bằng chứng chồng lấn thực tế trên nhiều tiến trình. |
| R5-N05-1 | Frontend | Chi tiết hạn mức là popover neo vào nút, đóng bằng Escape, Tab hoặc nhấn ra ngoài; không dùng hover. | Harness `web/qa/n05-quota-popover-geometry.mjs` với dữ liệu tổng hợp, 26/26 đạt. Chưa đo trên thiết bị thật. |

## Quyết định thực thi Retest 5 đợt 2 (frontend) — 2026-12-16

| ID | Vai trò chịu trách nhiệm | Lựa chọn và lý do | Đánh đổi / bằng chứng / xem lại |
|---|---|---|---|
| R5-M09-1 | Frontend/Auth | Khi đang đổi vai trò demo, toàn bộ giao diện được thay bằng trạng thái chờ; không giữ trang của vai trò cũ. Lỗi thì đọc lại phiên từ máy chủ trước khi hiện thông báo. | Đánh đổi: thoáng chốc trắng có chữ "Đang chuyển…" thay vì trang cũ. Quyền do máy chủ quyết định. Harness `m09-role-switch.mjs` 18/18, kiểm thử `demoSwitch.test.ts`. |
| R5-N03-1 | Frontend | Biểu tượng cảm biến hiện diện của khách dựa trên tên thiết bị đã được duyệt, không dựa trên trạng thái. | Không suy ra hay hiện trạng thái có người. Xem lại nếu máy chủ bổ sung loại thiết bị cho khách. |
| R5-L01-1 | Frontend | Lệnh khóa hiển thị hành động ("Khóa", "Mở khóa"); trạng thái "Đã mở khóa" cho kết quả, "Đang mở khóa" chỉ cho lệnh đang chờ. | Không đổi mã máy chủ hay dữ liệu. Kiểm thử `commandWording.test.ts`, `approvals.test.tsx`. |
| R5-L03-1 | Frontend | Mã an toàn tiếng Anh trong thông điệp lý do được đổi sang tiếng Việt khi hiển thị. Thông điệp gốc không đổi. | Chỉ thay từ mã (`security`, `high_power`, `normal`). Xem lại nếu máy chủ đổi cách viết mã. |
| R5-L04-1 | Frontend/Planning | (Đã thay bằng R5-L04-2 ở đợt 3.) Phân biệt người tạo tự hủy với bị từ chối dựa trên người xem là người tạo. | Bằng chứng không đủ: người khác từ chối cũng cho cùng trường. |
| R5-L05-1 | Frontend | Nhãn thanh điều hướng dưới được phép xuống dòng thay vì bị cắt. | Đo ở 360 px và 390 px: không còn nhãn bị cắt. Không đổi tên mục. |
| R5-N02-1 | Frontend | Trang trợ lý dùng lưới có chiều cao cố định; thanh cảnh báo chỉ thu hẹp phần hội thoại. Trên điện thoại trừ thêm chiều cao thanh điều hướng. | Đo 6/6. Có thể lệch nếu màn hình quá thấp; khi đó khung nhập có thể bị đẩy. |
| R5-M01-1 | Frontend | Giá trị cũ được ghi "Lần cuối …", nhãn trạng thái "Số liệu cũ". | Không đổi che giấu hay dữ liệu thiết bị. Kiểm thử `staleReading.test.ts`. |
| R5-L08-1 | Frontend | Trạng thái rỗng của cảnh chỉ còn một điều khiển tạo cảnh. | Kiểm thử bằng mắt trên trình duyệt chưa thực hiện. |
| R5-L09-1 | Frontend | Hiển thị tên thiết bị đầy đủ ở mọi màn hình, bỏ tên rút gọn trên tổng quan. | Mã thiết bị và cài đặt không đổi. Đánh đổi: thẻ dài hơn. Xem lại nếu bố cục bị chật. |
| R5-L12-1 | Frontend | Nút sửa và xóa trên thẻ cảnh có viền và chữ tương phản đầy đủ. Trợ lý không lưu bản văn trò chuyện, chỉ giữ trong bộ nhớ trang. | Quyết định này giữ nguyên thiết kế hiện tại: không thêm lưu trữ trò chuyện phía trình duyệt. Xem lại nếu có yêu cầu lịch sử trò chuyện, cần đánh giá quyền riêng tư riêng. |
| R5-L10-1 | Frontend/Realtime | Hỏi trạng thái lệnh đang chờ với thời gian chờ tăng dần, tối đa 16 s và 24 lần; luồng thời gian thực là nguồn chính. | Đánh đổi: lệnh rất lâu vẫn hiển thị trạng thái cuối đã biết sau 24 lần hỏi. Kiểm thử `commandTracking.test.ts`. |
| R5-L07-1 | Product/Governance | Không đổi đường xác nhận của chủ nhà. Hai bước (duyệt kế hoạch, xác nhận từng bước nhạy cảm) là chủ ý quản trị. | Không gộp phạm vi và không tự duyệt. Cần ADR riêng nếu muốn rút gọn. |

## Quyết định thực thi Retest 5 đợt 3 — 2026-12-16

Các quyết định dưới đây dựa trên đọc mã. Kiểm thử đi kèm đã viết nhưng **chưa chạy** trong phiên này (yêu cầu phê duyệt lệnh chạy bị chặn).

| ID | Vai trò chịu trách nhiệm | Lựa chọn và lý do | Đánh đổi / bằng chứng / xem lại |
|---|---|---|---|
| R5-M05-1 | Backend/Control | Không từ chối bước lặp cùng thiết bị và chức năng trong cảnh. Cảnh là chuỗi tuần tự, on/off/on là hợp lệ. | Không chặn kế hoạch hợp lệ. Kiểm thử `test_a_scene_keeps_its_order_when_one_device_is_set_more_than_once` (chưa chạy). Xem lại nếu sản phẩm đổi sang mô hình khai báo. |
| R5-M06-1 | Frontend/Lịch sử | Lệnh bị từ chối ghi "chưa gửi tới thiết bị". Audit không bị xóa, ẩn hay đổi thời gian lưu. | Audit vẫn chỉ dành cho chủ nhà qua API. Kiểm thử `commandWording.test.ts` (chưa chạy). |
| R5-M07-1 | Backend/API | 422 giữ `detail` dạng danh sách (`loc`, `msg` tiếng Việt, `type`) để client bên ngoài đọc như trước; thêm `code` và `message` ở mức trên cùng. Không lặp giá trị đã gửi. | Đổi `msg` từ tiếng Anh sang tiếng Việt là thay đổi nội dung đã có. Mã trạng thái không đổi. Web đọc phần bổ sung. Kiểm thử `test_validation_errors.py`, `test_scenes_api.py`, `client.test.ts`. |
| R5-M08-1 | Backend/Auth | Kiểm tra quyền chủ nhà cho ghi cảnh chạy như dependency trước khi đọc thân yêu cầu. Dịch vụ giữ kiểm tra riêng. | Không đổi ngữ nghĩa API cho người được phép. Kiểm thử tĩnh cấu trúc route (chưa chạy). |
| R5-L11-1 | Backend/Security | Thêm `Permissions-Policy` tắt camera, micro, vị trí, thanh toán, USB. Không thêm CSP (Phase 7B) hay HSTS (triển khai). | Không làm yếu header hiện có. Kiểm thử `test_security_headers.py` (chưa chạy). |
| R5-L04-2 | Frontend/Planning | Kế hoạch `rejected` hiện "Kế hoạch đã dừng. Chưa chạy lệnh nào." cho mọi người xem. Không nói "Bạn đã hủy". | Máy chủ không lưu người từ chối. Nếu cần ghi người hủy, phải có ADR và trường dữ liệu mới. Kiểm thử `assistantPlan.test.ts` (chưa chạy). |
| R5-L05-2 | Frontend | Copy trong trạng thái chờ phê duyệt trỏ tới mục Phê duyệt, không trỏ tới Lịch sử. | Đã kiểm tra route: Lịch sử không có điều khiển quyết định. |
| R5-M10-2 | Backend/Control | Không thêm trạng thái "đã đúng" cho lệnh thường. | Trùng R5-M10-1. Thêm trạng thái là thay đổi hợp đồng, cần ADR. |
| R5-M03-2 | Backend/Control | M-03 không được chứng minh là lỗi. Không đo đồng thời. | Dựa trên đọc `_dispatch` và khóa advisory một instance. |
| R5-REL-1 | QA/Release | Lỗi `test_release_gate` là lỗi kỳ vọng kiểm thử: hai gate PostgreSQL PASS trên bằng chứng 2026-12-14 còn kiểm thử giả định không có PASS. Không sửa kỳ vọng trước khi chủ sở hữu phát hành xác nhận. | Production vẫn `NOT_ELIGIBLE` do 11 gate khác. Xem `PROJECT_STATUS.md`, đợt 3. |
| R5-H04-1 | Security/Product | Chính sách H-04 không đổi trong đợt này. | Ngoài phạm vi đợt 3. |
| R5-L07-2 | Product/Governance | Không thiết kế lại L-07 trong đợt 3. | Xem R5-L07-1. |
