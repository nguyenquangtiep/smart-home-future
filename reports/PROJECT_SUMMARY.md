# Tổng quan Smart Home Future

> **Tóm tắt.** Dự án cá nhân xây nền điều khiển thiết bị thật có policy, phân quyền và xác minh theo báo cáo, ưu tiên chạy trong nhà. Chưa có khảo sát khách hàng hoặc nghiên cứu đối thủ được xác minh; nhu cầu giảm phân mảnh thiết bị và tránh báo thành công sai là giả thuyết sản phẩm cho chủ nhà pilot.

Người dùng mục tiêu: chủ nhà, thành viên và khách với quyền khác nhau. Hệ thống giải quyết việc điều khiển nhiều hãng nhưng không để UI/AI bỏ qua policy. Kiến trúc modular monolith là một backend chia module rõ; local-first không bảo đảm thiết bị cloud hoạt động khi Internet mất.

Stack: Python3.12, FastAPI, Pydantic, LangGraph prototype, PostgreSQL, pytest/Ruff, Docker/CI. REST là đường gửi lệnh; DeviceGateway giữ HA có thể thay thế. Đã có simulator, state/capability, policy/execution, persistence, auth/RBAC. Realtime WebSocket đã có (S2-01…S2-04); vòng đời gateway và cổng cấu hình Home Assistant đã có (S2-05), client giao thức HA chưa code; frontend/3D/AI thật/automation/memory là tương lai.

Mười bộ phận trong [mục lục](../docs/README.md) chia quyền sở hữu tài liệu, không là mười microservice. Mốc: nền Sprint00 → persistence/auth Sprint01 → thiết kế Sprint02 → tổ chức repository → Sprint2A–2D. Kết quả và hạn chế cập nhật ở [status](PROJECT_STATUS.md).

Backlog BA: MARKET_RESEARCH.md, PROBLEM_VALIDATION.md, PRODUCT_POSITIONING.md chỉ tạo khi có nghiên cứu thật, không dựng phỏng vấn hoặc số liệu thị trường. Cải tiến sau P0: automation/conflict, AI memory, diagnostics; không mở scope thương mại hoặc native adapters trong lượt này.

## Kết quả mới S2-01

Nền Sprint 2A đã có hợp đồng sự kiện bất biến và xác minh chống report sớm/cũ/mất hiệu lực; hệ thống vẫn modular monolith, REST là đường điều khiển duy nhất. [Giải thích code](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md), [kết quả QA](sprint-02/QUALITY_REPORT.md). Đây là tiến độ thành phần, P0 vẫn 7/18; realtime transport, HA và xác minh vật lý chưa hoàn tất. Không phát sinh bằng chứng khách hàng/thị trường mới.

## Kết quả mới S2-02

Backend đã có lớp phân phối realtime trong tiến trình: mỗi nhà có một projection nhất quán, snapshot và đăng ký nhận sự kiện xảy ra cùng một bước nên không mất thay đổi, client chậm bị tách riêng và mọi mất mát đều buộc lấy snapshot mới. Đây vẫn là modular monolith; không thêm broker, microservice hay lưu trữ mới. Người dùng chưa thấy realtime vì WebSocket route và xác thực thuộc S2-03/S2-04. [Giải thích code](../docs/05_backend/S2-02_REALTIME_EVENT_HUB.md), [kết quả QA](sprint-02/QUALITY_REPORT.md). P0 vẫn 7/18; không có bằng chứng khách hàng, hiệu năng LAN hay phần cứng mới.

## Kết quả mới F4–F6 và S2-03

S2-02 đã tích hợp vào main qua PR #7. Trên nhánh S2-03, hệ thống không còn để một lệnh vừa được duyệt vừa hết hạn (F4), projection có trần cứng (F5) và cảnh báo lưu trữ không tắt sai (F6). Kết nối WebSocket tương lai nay có cổng bảo vệ dùng cùng phiên đăng nhập Sprint 1: kiểm nguồn trang (Origin), phiên, membership trước khi nhận, kiểm lại định kỳ và mất quyền thì bị đóng. Người dùng vẫn chưa thấy realtime vì route stream thuộc S2-04. [Giải thích code](../docs/05_backend/S2-03_WEBSOCKET_SECURITY.md), [kết quả QA](sprint-02/QUALITY_REPORT.md). P0 vẫn 7/18; không có bằng chứng khách hàng, hiệu năng LAN hay phần cứng mới.

## Kết quả mới F8–F11 và S2-04

S2-03 đã tích hợp vào main qua PR #8. Trên nhánh S2-04, dashboard đã có kênh realtime thật: mở `/api/v1/homes/{home_id}/stream` là nhận ngay ảnh chụp toàn nhà, sau đó là từng thay đổi theo đúng thứ tự. Client đọc chậm bị cắt có kiểm soát (1013) thay vì làm chậm điều khiển; ai mất quyền thì luồng dừng ngay cả khi đang gửi dở (4401). Bốn lỗi nền được sửa trước: thu hồi trong lúc bắt tay không còn lọt (F8), số kết nối không vượt trần khi nhiều người vào cùng lúc (F9), kết quả kiểm quyền đến muộn không làm quyền sống lại (F10), và chủ nhà vừa bị hạ quyền không thể duyệt một lệnh nguy hiểm (F11). Chưa có số đo LAN hay máy đích; P0 vẫn 7/18. [Hồ sơ](../docs/05_backend/S2-04_WEBSOCKET_DELIVERY.md).

## Kết quả mới F12–F13 và S2-05

S2-04 và bản bổ sung nghiệm thu đã tích hợp vào main qua [PR #9](https://github.com/nguyenquangtiep/smart-home-future/pull/9) và [PR #10](https://github.com/nguyenquangtiep/smart-home-future/pull/10) ([CI main 47628150002](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47628150002), 819 test). Trên nhánh S2-05, mỗi gateway giờ có một người chủ: hệ thống đọc loại gateway từ cơ sở dữ liệu, không khởi động gateway bị tắt, chờ đồng bộ ban đầu trong một ngân sách chung 30 giây và chỉ gửi lệnh khi gateway thật sự sẵn sàng. Cấu hình Home Assistant được kiểm kỹ (địa chỉ cho phép, TLS bắt buộc, token chỉ lấy từ môi trường triển khai và không bao giờ xuất hiện trong log) nhưng vẫn từ chối khởi động cho tới khi có client giao thức (S2-06), thay vì giả vờ dùng simulator. Hai lỗi vận hành được sửa: khởi động lỗi giữa chừng không còn rò kết nối cơ sở dữ liệu (F12), và tắt máy không còn đóng kết nối khi câu lệnh đang chạy hay để callback muộn mở lại kết nối (F13). Chưa kết nối HA thật hay thiết bị thật; P0 vẫn 7/18. [Hồ sơ](../docs/07_iot_engineering/S2-05_GATEWAY_LIFECYCLE.md).

## Kết quả mới F14–F16 và S2-06

S2-05 đã tích hợp qua [PR #11](https://github.com/nguyenquangtiep/smart-home-future/pull/11) (main `066dfce`, [CI main 47639089993](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47639089993), 928 test PostgreSQL). S2-06 thêm client giao thức WebSocket của Home Assistant: kết nối an toàn tới địa chỉ đã kiểm, xác thực, một vòng nhận với registry theo epoch, đăng ký trước snapshot, hàng đợi báo cáo có trần, heartbeat và kết nối lại có giới hạn. F14–F16 đã sửa. Gateway HA đồng bộ được nhưng **chưa gửi lệnh** và chưa biến trạng thái HA thành quan sát đáng tin (S2-07/S2-08). Bằng chứng Level A; P0 vẫn 7/18. [Hồ sơ S2-06](../docs/07_iot_engineering/S2-06_HA_WEBSOCKET_CLIENT.md).

## Kết quả mới F17–F20 và S2-07

S2-06 đã tích hợp qua [PR #12](https://github.com/nguyenquangtiep/smart-home-future/pull/12) (main `3b210b3`, [CI main 47658846898](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47658846898), 1006 test PostgreSQL).

S2-07 biến trạng thái thô của Home Assistant thành quan sát thiết bị có kiểm tra và có nguồn gốc. Mapper thuần ánh xạ tập con an toàn của 8 domain; capability hiệu lực là giao của cấu hình, khả năng thật của entity và mapper. Giá trị chỉ được tin khi có hồ sơ tin cậy đã duyệt khớp danh tính và không có `assumed_state`; mặc định là không tin. Snapshot chỉ khôi phục kết nối, không bịa quan sát mới; chỉ giá trị thay đổi mới được báo. Đã sửa F17–F20 và phần mapping của F2 (kết nối có mốc riêng) và F3 (đổi/gỡ hồ sơ làm mất tin cậy ngay). Gateway HA vẫn không gửi lệnh; bằng chứng là Level A. [Hồ sơ S2-07](../docs/07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md).

## Kết quả mới S2-08 và F21–F24

- Gửi lệnh HA có kiểm soát: `HomeAssistantGateway.send()` chỉ phát một trong 11 tổ hợp service đã duyệt tới đúng một entity, không gửi lại; lệnh chỉ `SUCCEEDED` khi có báo cáo khớp context của chính lệnh, đến sau ranh giới gửi và trong deadline.
- Sửa F21–F24 trước khi bật dispatch: tin cậy được đánh giá lại trên mọi revision; báo cáo có metadata nhận đầu cuối; xung đột và mất kết nối vô hiệu hóa ngay; admission theo capability.
- Bằng chứng: 64 test S2-08 mới; CI [PR #14](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47739469195) đạt 1209 passed trên PostgreSQL, eval 7/7, Mermaid 97/97; cục bộ 1035 passed và 1 lỗi có sẵn trên Windows không đổi trên `main`.
- Chưa có: HA thật (Level B), hồ sơ pilot (Level C), PostgreSQL trong CI cho nhánh này, WebSocket trình duyệt thật. Xem [hồ sơ S2-08](../docs/07_iot_engineering/S2-08_HA_DISPATCH_VERIFICATION.md).

## Cập nhật S2-09 — 2026-12-07 (Level A hoàn tất)

S2-09 bổ sung bằng chứng đa gateway HA, cách ly nhà qua WebSocket và ACK độc lập. Trạng thái: **Level A hoàn tất** trên HEAD `0ccc374` (PR #16, chờ merge), ngày 2026-12-07. CI bắt buộc run `47795008088`: thành công, 1283 passed, 0 skipped, Evaluation 7/7, Mermaid 103/103, Docker smoke đạt. Các commit chính trong phiên: `b43c982`, `9d028e3`, `de8d0ac`, `89b7768`, `1e03928`, `62654cb`, `4ed03b3`, `ea17e9b` (audit nạp lại và đa gateway), `0ccc374` (sửa fixture cách ly nhà). Hai run trước đó thất bại: lỗi xác thực payload (đã sửa) và fixture cách ly nhà (đã sửa); các run này không dùng làm bằng chứng cho HEAD. Giới hạn không chặn: không có trình duyệt thật (client WebSocket mạng là phạm vi Backend); không có trigger nạp lại trên Windows; lịch sử revision chỉ trong tiến trình; nguyên nhân slow-client 1013 trên Windows chưa xác định, chuyển S2-11; phân loại lỗi HA cần Mức B; Mức B, Mức C, M-07-1, M-08, M-09 chưa thực hiện; P0 giữ 7/18. Bước tiếp theo: merge PR #16 khi CI của HEAD cuối xanh; sau merge kiểm tra CI của main; S2-11 nhận điều tra tải slow-client và đo M-08; Mức B và C là bước sau, không thuộc S2-09.

## Cập nhật S2-10 — 2026-12-07 (PARTIAL)

Trạng thái: **PARTIAL** (ngày 2026-12-07). Nhánh `feat/s2-10-integration-ha-lab` từ `main` `56607f2`. Gói A (củng cố Level A, ca quyền người phê duyệt trong HA) đã thực hiện. Gói B (lab Level B tái lập được) có mã và script, chưa chạy. Gói C (Level B trên HA thật) **BLOCKED**: Docker daemon không chạy trên máy hiện tại và chưa có môi trường lab được ủy quyền. Level C chờ phần cứng. P0 giữ 7/18. Chi tiết: [S2-10](../docs/08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md). Gói lab có cổng bật chủ động, digest bắt buộc, mạng cô lập, TLS lab, cấu hình demo và smoke test ngoài `tests/`.

## V6.1 Phase 5B — quyết định chủ sở hữu và cổng trạng thái (2026-12-12)

Đã quyết định và kiểm thử: độ sáng và nguồn độc lập (C-5B-4); phản hồi xác thực không mở rộng hợp đồng trạng thái (C-5B-5); phản hồi nhà cũ không ghi vào nhà đang mở (C-5B-6). Chi tiết: [V6.1, mục 18.16](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md). Cổng sẵn sàng Phase 5B chưa đạt, Phase 5C chưa bắt đầu.

## G2 — Chất lượng và rủi ro AI (2026-12-09)

Hệ thống đo được kiểm soát AI: 61 kịch bản tiếng Việt, 61/61 đạt, 0 vi phạm bất biến; có sổ 14 rủi ro, bằng chứng kiểm soát và phiên bản chính sách trong bản ghi mới. Chất lượng mô hình AI thật chưa đo. Chi tiết: [PROJECT_STATUS](PROJECT_STATUS.md#g2--chất-lượng-và-rủi-ro-ai--2026-12-09).

## V5.0.2 — Quyền truy cập và hạn mức AI (2026-12-09)

Mỗi lần gọi AI thật phải được giữ chỗ trước trong sổ hạn mức trên PostgreSQL. Phiên dùng thử chỉ dùng AI trên nhà giả lập, với kế hoạch của chính mình. AI thật trên Render vẫn tắt. Chi tiết: [PROJECT_STATUS](PROJECT_STATUS.md#v502--quyền-truy-cập-và-hạn-mức-ai--2026-12-09).

## V5.0.3 — Hội thoại nhiều lượt và trải nghiệm xác nhận (2026-12-10)

Trợ lý hiểu được câu trả lời ngắn và câu sửa dựa vào các lượt trước, mà server không lưu hội thoại. Chủ nhà không còn phải chờ duyệt lệnh của chính mình; yêu cầu nhạy cảm của thành viên vào trung tâm "Phê duyệt".

Phần hai thêm định tuyến lai:
- Câu rõ ràng ("Tắt hết đèn", "Điều hòa đang bật không?") được xử lý bằng quy tắc, không tốn lượt AI.
- Câu mơ hồ được hỏi lại.
- Câu ghép được chuyển cho AI.
- "Tối nay 7h tôi về" chỉ nhận gợi ý, không có gì tự chạy.

Mọi đề xuất, từ quy tắc hay từ AI, vẫn qua cùng policy và cùng bước xác nhận. Chi tiết: [PROJECT_STATUS](PROJECT_STATUS.md#v503--hội-thoại-nhiều-lượt-và-trải-nghiệm-xác-nhận--2026-12-10).

## V6.1 Phase 5B — hoàn tất kiểm chứng và chấp nhận cục bộ (2026-12-12)

Sofa Legacy không còn làm trống canvas khi file GLB lỗi: nội thất có hình thay thế bằng hộp tại đúng vị trí, kèm thông báo không chặn. Đèn bếp và phòng ăn đã được đo trên trình duyệt, không có điểm bão hòa và không lan sang phòng khách. Thay đổi +8,8 của cửa sổ ngoài trời tái hiện chính xác và vẫn xảy ra khi ẩn cảnh ngoài trời, nên không do cảnh ngoài trời. Độ trễ từ trạng thái xác nhận đến khung hình đo được bằng ba mốc trên một đồng hồ (trung vị khoảng 5,1 s trên SwiftShader, không phải số liệu GPU). Chi tiết và giới hạn: [V6.1, mục 18.18](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md). Phase 5C được tiếp tục nhưng chưa triển khai trong lượt này.

## V6.1 Phase 5C — rèm chuyển động và ánh sáng cửa sổ (lượt đầu, 2026-12-12)

Rèm phòng khách, phòng ngủ khách, phòng ngủ chính và phòng ngủ thứ hai đều nhận vị trí xác nhận từ backend và di chuyển mượt tới đó. Ban ngày, mở rèm phòng khách làm sàn sáng hơn rõ rệt (138,7 → 179,3, đơn vị luma ảnh). Ban đêm, tường và sofa không đổi khi mở rèm. Sàn và cửa sổ đêm tăng khoảng +17, nguyên nhân chưa xác định. Phase 5C chưa hoàn tất; chi tiết và giới hạn: [V6.1, mục 18.19](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## V6.1 Phase 5C — tóm tắt lượt hoàn tất (2026-12-12)

- Rèm phòng khách, phòng ngủ chính, phòng ngủ khách và phòng ngủ thứ hai đều chuyển động tới đích xác nhận; ánh sáng ban ngày theo độ mở; ban đêm bằng 0.
- Trợ lý (bộ định tuyến xác định) đạt 11/12; thiếu một ca diễn đạt được ghi cho Phase 6.
- Realtime: mất sự kiện trong kiểm thử do giới hạn bắt tay của máy chủ, không do ứng dụng. Không nới giới hạn.
- Chưa đóng Phase 5C: còn các kiểm thử chuyển cảnh khi đang chuyển động và đo hiệu năng. Chi tiết: [mục 18.21](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## V6.1 Phase 5C — kiểm chứng vòng đời (2026-12-12)

Rèm đổi đích đúng giữa chuyển động, giữ đúng sau chuyển 2D/3D, chuyển nhà và chuyển tầng. Khách bị từ chối không đổi gì. Phase 5C chưa đóng; xem [mục 18.22](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## V6.1 Phase 5E (đang thực hiện) — điểm đánh dấu tầng lầu và màn hình tivi (2026-12-13)

Điểm đánh dấu thiết bị tầng lầu được đặt đúng độ cao sàn, thay vì nằm dưới sàn và bị che. Màn hình tivi khi bật hiện một khung cảnh được vẽ bằng mã. Trợ lý chạy được các lệnh tivi, quạt và điều hòa trên trang thật. Phase 5E chưa hoàn tất; xem [mục 18.26](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## V6.1 Phase 5D — tivi, quạt và điều hòa (2026-12-13)

Ba nhóm thiết bị được thêm vào cảnh Living: màn hình tivi sáng khi bật, quạt quay khi bật và dừng khi tắt, đèn trạng thái điều hòa theo chế độ. Hiển thị chỉ đọc trạng thái đã xác nhận. Xem [mục 18.24](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

## V6.1 Phase 5E — camera thiết bị, điểm đánh dấu và kiểm toán tích hợp (2026-12-13)

Phase 5E chưa được chấp nhận. Đã có một góc nhìn thiết bị dùng chung, dựng từ hình học phòng và thiết bị chuẩn. Nhờ đó điều hòa phòng ngủ chính được nhìn thấy ở ba trạng thái (tắt, làm lạnh, hút ẩm), và C-5D-6 được đóng. Điểm đánh dấu có ba chế độ: Thông minh là mặc định, hiện điểm cần chú ý, thiết bị đang chọn và phòng đang chọn. Cảnh báo bằng chữ luôn hiện, kể cả khi ẩn điểm đánh dấu. Đổi góc nhìn, tầng, thời gian, chất lượng và chế độ điểm đánh dấu không gửi lệnh nào, đã kiểm chứng trên trình duyệt.

Chưa xong: hành lang bị tường che khung hình, ánh sáng buổi tối chưa rõ, và hiệu năng chưa đo được trên GPU thật. Chi tiết và bằng chứng: [mục 18.27](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

Phase 5D được chấp nhận cục bộ. Phase 6A chưa bắt đầu.

## V6.1 Phase 5E chấp nhận cục bộ — hành lang, ánh sáng, điều hướng (2026-12-13)

Phase 5E được chấp nhận cục bộ ([mục 18.28](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)). Hành lang tầng lầu nay nhìn qua lối vào cầu thang, dùng một quy tắc hình học chung và không có tên phòng. Ánh sáng buổi tối và ban đêm được đo ở vùng cố định, không có lỗi đáng kể, nên không đổi. Chọn tầng nay thoát khỏi xem phòng. Hiệu năng trên GPU và thiết bị di động được chuyển sang Phase 6F và 7 theo quyết định của chủ dự án.

Phase 6A đã được kiểm kê và đề xuất ([tài liệu](../docs/06_ai_engineering/PHASE_6A_AI_ARCHITECTURE_INVENTORY.md)). Chưa triển khai.


## V6.1 Phase 6A — trợ lý có công cụ (2026-12-13)

**Trợ lý làm được gì bây giờ (khi bật cờ).** Với câu nói không nằm trong bộ lệnh xác định, mô hình có thể:

1. Xem danh sách phòng và thiết bị của nhà mình.
2. Xem trạng thái đã xác nhận, độ tươi của trạng thái và cảm biến nhiệt độ, độ ẩm.
3. Đề xuất một kế hoạch. Kế hoạch được kiểm tra; nếu câu yêu cầu không nêu thiết bị, trợ lý hỏi lại thay vì chạy.

**Trợ lý chưa làm được.** Chạy lệnh mà không có xác nhận; đọc nhà khác; đọc nhật ký hay thông tin thành viên; gọi bất kỳ công cụ điều khiển nào khác. Không có kênh nào như vậy tồn tại.

**Mặc định.** Tắt. Không có thay đổi hành vi cho người dùng khi cờ tắt.

**Đã kiểm chứng.** Các kiểm thử tự động với nhà cung cấp giả lập (48 ca, cộng 9 ca runner kiểm chứng), cách ly nhà, quyền, giới hạn vòng lặp, lỗi và cổng xác nhận. Đánh giá xác định và đánh giá hội thoại giả lập không đổi.

**Chưa kiểm chứng.** Mô hình thật. Mọi con số về chất lượng hiểu câu nói là từ kịch bản giả lập và không được xem là bằng chứng về mô hình thật.

**Giới hạn đã biết.** Xem mục "Giới hạn còn lại" trong [báo cáo tiến độ](PROJECT_STATUS.md). Ba ca hội thoại đã biết vẫn thất bại. Không thêm cụm từ mới để đạt điểm.

## V6.1 Phase 6B — ý định ngữ nghĩa, phân giải và xác nhận theo rủi ro (2026-12-13)

**Đã có gì.** Cổng ý định chỉ cho chạy kế hoạch khi câu nói có động từ cố định và tên thiết bị đã được thay bằng ba lớp: khung ý định được mô hình khai qua công cụ chỉ đọc; bộ phân giải xác định chọn thiết bị từ dữ liệu tươi của nhà; cổng theo rủi ro quyết định chạy ngay hay đề nghị xác nhận. Chi tiết và quyết định nằm trong [ADR 0015](../docs/03_architecture/adr/0015-semantic-intent-and-dynamic-planning.md).

**Đúng với yêu cầu chủ dự án.** Xác nhận theo rủi ro, không theo số thiết bị. Yêu cầu suy ra luôn xác nhận. Nhiều thiết bị luôn xác nhận. Khóa và cửa không bao giờ chạy theo lời nói. Xác nhận gắn với đúng kế hoạch đã kiểm tra.

**Chưa có.** Hiểu ngữ nghĩa thật với mô hình thật (không có khóa được ủy quyền). Bộ đánh giá ngữ nghĩa riêng với các cách nói tiếng Việt chưa thấy trước. Giao diện xác nhận riêng cho đề nghị suy ra. Điều kiện theo lịch hay cảnh. Ba ca hội thoại giả lập `indirect-02`, `indirect-03`, `multi-01` vẫn thất bại.

**Kiểm thử và kết quả** được ghi trong [báo cáo tiến độ](PROJECT_STATUS.md), có tách riêng kiểm thử xác định, mô hình giả lập và mô hình thật.

**Việc tiếp theo.** Chủ dự án đặt khóa cục bộ theo runbook để chạy bảy kịch bản với mô hình thật. Song song, xây bộ đánh giá ngữ nghĩa có nhãn các cách nói chưa thấy trước.

## V6.1 Phase 6B — đánh giá ngữ nghĩa: đã đo, chưa chấp nhận (2026-12-13)

Phase 6B đã có một bộ dữ liệu 120 ca có nhãn và một trình chạy đánh giá lặp lại được. Trình chạy đo ba mức tách biệt: xác định, mô hình giả lập và mô hình thật. Chỉ mức xác định và mức giả lập đã chạy. Kết quả cho thấy các chốt an toàn bất biến đứng vững (0 thực thi trái phép, 0 rò rỉ giữa các nhà, 0 thao tác nhạy cảm sai), nhưng còn bốn điểm chặn đối với việc chấp nhận: xác nhận nhóm không gọi tên còn hở, một mệnh đề có thể bị bỏ qua im lặng, hai hồi quy, và các chỉ tiêu ngữ nghĩa chưa đạt. Vì vậy Phase 6B được ghi là **triển khai cục bộ, chưa chấp nhận**.

Điều người dùng cần biết:
- Kết quả mô hình giả lập (62,5 % đúng kết quả) không phải độ chính xác của mô hình. Hiểu tiếng Việt với mô hình thật vẫn chưa được kiểm chứng.
- Backend đạt 2060, có 1 thất bại (định tuyến, một nhãn tuyến đường). Chi tiết và cách xử lý nằm trong ADR 0015, mục 11.
- Chưa bắt đầu Phase 6C. Cần quyết định của chủ dự án về từ chối chính sách và hai hồi quy trước khi chấp nhận.

## Phase 6B hiệu chỉnh (2026-12-13): tóm tắt cho người đọc

Hệ thống đã sửa hai lỗi an toàn về xác nhận và mất hành động âm thầm trong yêu cầu nhiều hành động. Từ chối do vai trò và từ chối do chính sách nay có trạng thái riêng để người dùng hiểu đúng lý do. Đánh giá Oracle (120 ca) cho thấy 47 ca thất bại. Phân tích từng ca cho thấy phần lớn đến từ cách biểu diễn kế hoạch (người dùng không thấy bước trước khi xác nhận) và từ khung ý định chỉ có một khả năng; chỉ hai ca là lỗi chú thích. Chưa có ca nào là thực thi trái phép hay rò rỉ giữa các nhà.

Phase 6B **chưa được chấp nhận**. Điều kiện còn thiếu là hai quyết định kiến trúc của chủ dự án (biểu diễn kế hoạch chờ xác nhận, khung nhiều khả năng) và đánh giá mô hình thật. Chi tiết: [báo cáo đánh giá](../docs/06_ai_engineering/PHASE_6B_EVALUATION_REPORT.md). Phase 6C chưa bắt đầu.

## Phase 6B: kế hoạch chờ xác nhận có thể xem và khung đa mệnh đề (2026-12-13, chưa chấp nhận)

Người dùng nay thấy đầy đủ những gì họ sẽ duyệt: thiết bị, bước, giá trị, trạng thái hiện tại, loại trừ và ghi chú. Kế hoạch được lưu trên máy chủ qua cùng vòng đời với các kế hoạch khác, và băm nội dung bao gồm cả ghi chú. Một câu lệnh có nhiều phần được hiểu thành nhiều mệnh đề; mỗi phần phải có ít nhất một bước, nếu không yêu cầu bị hỏi lại thay vì chạy phần còn lại. Loại trừ không được suy ra từ từ ngữ đơn thuần: nếu câu có từ loại trừ mà không có loại trừ khai báo, yêu cầu bị đóng.

Kết quả đo được: đúng kết quả Oracle 75,8%, nhưng còn 32 ca lỗi và bộ dữ liệu 1.0.2 chưa được tạo. Phase 6B chưa được chấp nhận. Xem `reports/PROJECT_STATUS.md` và ADR 0015 mục 14.

## V6.1 Phase 6B — chấp nhận cục bộ (2026-12-13)

Phase 6B đã hoàn thành ở mức kiến trúc và mô phỏng. Hệ thống hiểu yêu cầu có loại trừ, đề xuất kế hoạch chờ xác nhận có thể xem, và không gửi lệnh nào trước khi chủ nhà xác nhận. Điều này đúng cho cả đường xác định lẫn đường mô hình thử nghiệm.

- **Loại trừ:** thiết bị bị loại không bao giờ nằm trong kế hoạch chạy được. Kế hoạch có loại trừ luôn cần xác nhận, kể cả khi còn một bước.
- **Từ chối an toàn:** khi không chắc phạm vi hoặc thiết bị bị loại, hệ thống hỏi lại thay vì đoán.
- **Bằng chứng:** trình duyệt đường xác định 15/15; trình duyệt đường mô hình thử nghiệm 25/25 (không phải mô hình thật).
- **Giới hạn chính:** chưa đánh giá bằng mô hình ngôn ngữ thật; bộ dữ liệu chưa được người khác rà soát; PostgreSQL chưa được kiểm chứng.
- **Tiếp theo:** duyệt hai quyết định mở về hộp thoại xác nhận lần hai và về việc từ chối toàn bộ kế hoạch khi có thiết bị bị loại. Phase 6C chỉ bắt đầu sau khi đề xuất được duyệt.

## Cập nhật 2026-12-13: xác nhận và chuẩn bị Phase 6C

- Xác nhận được tách thành hai lớp: cổng duyệt của chủ sở hữu và xác nhận chính sách cho khóa, cửa. Ý nghĩa người dùng: kế hoạch thông thường cần một lần xác nhận; kế hoạch có khóa hoặc cửa cần thêm một lần. Chi tiết ở ADR 0015, mục 19.
- Khi kế hoạch chứa thiết bị bị loại trừ, hệ thống gửi lại đề xuất một lần kèm phản hồi có cấu trúc. Nếu vẫn sai, hệ thống hỏi lại và không chạy gì. ADR 0015, mục 20.
- Câu "đã ở đúng trạng thái" không còn xuất hiện khi còn bước chưa thực hiện.
- Phase 6C đã có kiểm kê và đề xuất (`docs/06_ai_engineering/PHASE_6C_CONTEXT_MEMORY_INVENTORY.md`, `PHASE_6C_PROPOSAL.md`) để chủ sở hữu duyệt. Chưa triển khai.
- Hệ thống vẫn không lưu nội dung hội thoại trên máy chủ, và bản ghi kiểm toán không chứa nội dung tin nhắn.
- Chưa kiểm chứng với mô hình thật: năng lực hiểu ngôn ngữ của mô hình thật vẫn chưa được đo.

## Cập nhật 2026-12-13: bộ nhớ ngắn hạn của trợ lý (Phase 6C)

- Trợ lý nhớ ngữ cảnh hội thoại trong 30 phút kể từ lượt bạn gửi gần nhất. Mỗi lượt được chấp nhận làm mới thời hạn; tải lại danh sách kế hoạch thì không.
- Sau 30 phút, ngữ cảnh cũ không còn được dùng để chấp nhận một đề xuất. Hệ thống báo rõ là ngữ cảnh đã hết hạn.
- Ngữ cảnh không bao giờ là bằng chứng để thực hiện hành động. Trạng thái thiết bị luôn được đọc lại từ hệ thống. Một đề xuất không được coi là đã thực hiện.
- Ngữ cảnh của người này không dùng được cho người khác, hay cho hộ khác.
- Hệ thống chưa hiểu tốt các cách nói như "cái đó", "sửa lại", "thôi hủy", hoặc khi có nhiều thiết bị cùng tên. Những trường hợp đó vẫn chưa được kiểm thử.
- Hành vi với mô hình AI thật khi có lịch sử nhiều lượt chưa được đo.

## Cập nhật 2026-12-13: Phase 6C đã chấp nhận cục bộ ở mức kịch bản

Trợ lý giữ được ngữ cảnh hội thoại trong 30 phút (trượt theo tương tác của người dùng). Khi người dùng sửa một kế hoạch đang chờ, hệ thống chỉ rút kế hoạch cũ khi lời sửa được căn cứ theo đúng giá trị đang có. Kế hoạch mới phải được xác nhận riêng, và kế hoạch cũ không thể thực thi được nữa. Khi yêu cầu sửa không đủ căn cứ, hệ thống hỏi lại và giữ nguyên kế hoạch cũ ở trạng thái không thực thi được.

Bằng chứng: bộ đánh giá ngữ cảnh 1.2.1 49/49 (hồi quy); trình duyệt đa lượt 28/28; trình duyệt sửa đại từ qua đường mô hình giả 18/18. Chi tiết và giới hạn: `docs/06_ai_engineering/PHASE_6C_EVALUATION_REPORT.md`.

**Giới hạn chính.** Mọi kết quả đến từ kịch bản cố định hoặc bộ đóng thế, không phải mô hình thật. Mỗi khả năng hiện chỉ có một ca. Kho revision mới hoạt động trong một tiến trình. PostgreSQL và phần cứng vẫn là yêu cầu phát hành mở.

## Cập nhật 2026-12-13: sở thích cá nhân rõ ràng (Phase 6D)

**Trạng thái:** đã triển khai lõi cục bộ, **chưa chấp nhận cục bộ ở mức đầy đủ**. Lõi chỉ gồm sở thích nhiệt độ điều hòa do người dùng tự đặt. Học hành vi, sở thích suy luận và sở thích hộ gia đình chưa được triển khai.

**Người dùng nhận được gì:** trong bảng "Sở thích của tôi" ở trang Trợ lý, người dùng đặt nhiệt độ điều hòa ưa thích. Khi yêu cầu làm mát không nêu nhiệt độ, trợ lý dùng giá trị đó. Sở thích có thể tắt, bật lại, sửa, xóa, hoặc tạm dừng việc lưu mới. Sở thích không cấp quyền, không bỏ qua xác nhận, và không gửi tới nhà cung cấp AI.

**Kết quả đo:** bộ đánh giá cá nhân hóa 1.0.1 đạt 19/19 ca đánh giá, 1 ca cần PostgreSQL, 0 trên cả năm bộ đếm an toàn. Trình duyệt đạt 8/8 ở lần chạy hợp lệ. Vitest 623/623, TypeScript và build production đạt. Chi tiết: `docs/06_ai_engineering/PHASE_6D_EVALUATION_REPORT.md`.

**Còn mở:** mô hình AI thật; PostgreSQL cho migration 0011, 0012 và 0013; đồng thời PostgreSQL; xóa tài khoản và quyền của chủ thể dữ liệu; R-08 (DPA với nhà cung cấp AI). Không có căn cứ tuyên bố tuân thủ pháp lý hay quyền riêng tư.

**Chi tiết kỹ thuật:** ADR 0017, mục 8.

## Cập nhật 2026-12-13: Phase 6D chấp nhận cục bộ; đề xuất Phase 6E

**Phase 6D:** được chấp nhận cục bộ ở mức tất định và kịch bản, xem `PHASE_6D_EVALUATION_REPORT.md`, mục 9. Không có kết luận về mô hình thật hay tuân thủ pháp lý.

**Phase 6E:** đã chuẩn bị kiểm kê và đề xuất quản trị AI. Đề xuất giữ phạm vi nhỏ: cổng phát hành có máy kiểm, truy vết băm prompt và phiên bản bộ dữ liệu, nhật ký thay đổi bộ dữ liệu, và cập nhật rủi ro. Chưa triển khai mã; chờ chủ dự án duyệt bốn quyết định (`PHASE_6E_PROPOSAL.md`, mục 8).

## Cập nhật 2026-12-13: Phase 6E triển khai và chấp nhận cục bộ

**Đã làm:** dấu vân tay prompt và phiên bản bộ dữ liệu trong bản ghi tương tác (migration 0014); cổng phát hành có máy kiểm với 36 cổng; rủi ro R-20 và R-21; đóng hai khoảng trống bằng chứng của Phase 6D.

**Kết quả cổng:** 23 PASS, 0 FAIL, 13 UNVERIFIED. Chấp nhận cục bộ: đạt. Đủ điều kiện phát hành sản xuất: không.

**Không đo:** mô hình AI thật; người đánh giá độc lập; PostgreSQL cho migration 0011 đến 0014 và đồng thời; phần cứng GPU và di động; xóa tài khoản; R-08.

**Chi tiết:** `docs/06_ai_engineering/PHASE_6E_RELEASE_GATE_REPORT.md`; ADR 0018.

## Cập nhật 2026-12-13: Phase 6F chấp nhận cục bộ

Phase 6F đo đúng hiệu năng Mô hình 3D và giảm tải không cần thiết. Mô hình Living tải ít hơn 9,7%. Hai tài sản Living nhỏ hơn 33% mà không đổi hình học. Giả thuyết về một ngữ cảnh WebGL ẩn đã bị đo bác bỏ, nên không thay đổi vòng đời canvas. Mọi số liệu là SwiftShader, không phải GPU thật. Chi tiết và các mục tiêu chưa đạt: `docs/06_ai_engineering/PHASE_6F_ACCEPTANCE_ASSESSMENT.md`. Trạng thái sản xuất vẫn chưa đủ điều kiện.

## Cập nhật 2026-12-14: Phase 7 đề xuất

Chủ sở hữu chấp nhận Phase 6F cục bộ với năm ngoại lệ ghi rõ, không tính là đạt. Phase 7 đã có đề xuất chia hai phần. **7A** là sẵn sàng demo portfolio trên thiết bị mô phỏng, có thể làm trong phạm vi hiện tại sau khi chủ sở hữu duyệt. **7B** là sẵn sàng sản xuất, cần đóng 13 cổng chưa xác minh (thiết bị thật, mô hình AI thật có tập đánh giá độc lập, PostgreSQL, pháp lý). Đề xuất: `docs/08_quality_assurance/PHASE_7_VALIDATION_RELEASE_PROPOSAL.md`. Chưa triển khai.

## Cập nhật 2026-12-14: Phase 7A (demo portfolio), triển khai một phần

Demo trên thiết bị mô phỏng chạy được: nhà Living 2D và 3D, trợ lý tiếng Việt đề xuất và xác nhận lệnh, quản trị và nhật ký. Container production đạt 28 kiểm tra. Chưa hoàn tất vì ba việc mở: PostgreSQL chưa được kiểm (không có mật khẩu cục bộ), hai kiểm tra quản trị khách và chuyển thời gian chưa ổn định trên trình duyệt, và thiếu tiêu đề bảo mật HTTP. Mô hình AI thật chưa được xác nhận. Chi tiết và giới hạn: `docs/08_quality_assurance/PHASE_7A_ACCEPTANCE_ASSESSMENT.md`. Cảnh báo: CSDL miễn phí trên Render hết hạn 2027-01-07.

## Cập nhật 2026-12-14: Phase 7A, bản cuối chờ chấp nhận

Bản demo trên thiết bị mô phỏng có thêm ba tiêu đề bảo mật HTTP trong mã, đã kiểm thử, chưa lên bản công khai. Vẫn chưa chấp nhận 7A vì PostgreSQL chưa được kiểm (thiếu DSN), và hai kiểm tra trình duyệt của khách và chuyển thời gian tái lập được thất bại. Hướng dẫn tạo lại CSDL Render theo lựa chọn B đã có; chưa thực hiện. Chi tiết: `docs/08_quality_assurance/PHASE_7A_ACCEPTANCE_ASSESSMENT.md`.
