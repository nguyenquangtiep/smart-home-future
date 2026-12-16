# Trạng thái dự án

> **2026-12-07 — báo cáo thủ công, không phải monitoring trực tiếp.** Baseline main `cf38034` ([PR #13](https://github.com/nguyenquangtiep/smart-home-future/pull/13) đã merge S2-07; [CI main 47668221690](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47668221690) thành công với 1143 test PostgreSQL, eval 7/7, Mermaid 95/95). S2-01…S2-07 đã tích hợp. Task hiện hành: S2-08 trên nhánh `feat/s2-08-ha-dispatch-verification` (Sprint 2B).

| Mục | Hiện trạng |
|---|---|
| Mục tiêu | Nhà thông minh theo bằng chứng, local-first, tài nguyên học kỹ thuật |
| Giai đoạn SDLC | Triển khai Sprint 2B, task S2-08 (gửi lệnh HA và xác minh bằng bằng chứng); S2-07 đã merge ([PR #13](https://github.com/nguyenquangtiep/smart-home-future/pull/13)) |
| Hoàn tất trong code nhánh | Commit `e24320d`: F21 (tin cậy được đánh giá lại trên mọi revision; mất tin cậy hạ cấp ngay, không làm mới thời gian quan sát), F22 (`IngressStamp` đi từ socket tới xác minh; ranh giới `mark_dispatched`; báo cáo trước dispatch hoặc quá deadline bị loại), F23 (xung đột revision fail-closed; gateway offline vô hiệu hóa ứng viên và thế hệ), F24 (admission theo capability ở 3 điểm; HA yêu cầu correlation khớp); `HomeAssistantGateway.send()` với 11 tổ hợp service đã duyệt, không resend, không `service_data` tùy ý; `commands_enabled=True` nhưng mọi lệnh qua admission theo capability |
| Đang làm | [PR #14](https://github.com/nguyenquangtiep/smart-home-future/pull/14): CI đạt ([run 47739469195](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47739469195), 1209 passed, PostgreSQL bắt buộc); chờ tích hợp vào `main` |
| Tiến độ | P0 **7/18**; không đánh dấu P0-08/09 hoàn tất |
| Mốc Sprint 2A | Mã đủ S2-01…S2-04; AC-08-6/8 PARTIAL chờ đo dưới tải (S2-11) — chưa nghiệm thu đầy đủ |
| Tiếp theo | S2-10: giao môi trường lab Level B được ủy quyền để chạy gói lab; S2-11: điều tra tải slow-client và đo M-08 |
| Chưa làm | Thử HA Level B và Level C; hồ sơ pilot và xác nhận chủ sở hữu thật; UI/3D; AI nâng cao; phần còn lại 2B–2D |
| Rủi ro | M-07-1 máy đích, M-08 realtime LAN, M-09 phần cứng, HA Level B/C đều pending; test `test_slow_client_is_cut_with_1013` lỗi có sẵn trên máy cục bộ; attribute integration thật có thể khác fixture |
| Giới hạn | S2-08 chỉ có bằng chứng Level A (HA giả trên loopback, hồ sơ phạm vi test; CI 1209 passed trên PostgreSQL). Hồ sơ nạp lúc khởi động; firmware/integration chưa quan sát được; lệch đồng hồ HA–backend có thể mất vài thay đổi đầu sau kết nối lại |
| Quyết định | Không có gate duyệt thường lệ mới; hồ sơ tin cậy pilot và an toàn vật lý giữ quyền chủ dự án |
| Bằng chứng | [Hồ sơ S2-08](../docs/07_iot_engineering/S2-08_HA_DISPATCH_VERIFICATION.md), [Hồ sơ S2-07 và F17–F20](../docs/07_iot_engineering/S2-07_HA_DEVICE_MAPPING.md), [QA](sprint-02/QUALITY_REPORT.md), [thực thi](sprint-02/IMPLEMENTATION_REPORT.md), [nghiệm thu](../docs/08_quality_assurance/SPRINT2_ACCEPTANCE.md) |

Kết quả chạy thật của nhánh ghi ở [QUALITY_REPORT](sprint-02/QUALITY_REPORT.md); CI và trạng thái tích hợp cuối ghi ở PR, không dùng CI baseline thay check mới.

## Retest 5 — đợt 1 (2026-12-16, cục bộ, chưa commit)

Nền: `3f96320` trên nhánh `fix/retest5-stabilization`. Đợt này sửa ba mục: M-02 (trùng yêu cầu phê duyệt), N-05 (chi tiết hạn mức làm đẩy khung nhập) và M-10/M-03 (phân tích mã nguồn). Chi tiết và lệnh chạy nằm ở mục Kiểm thử bên dưới.

| Mục | Trạng thái | Ghi chú |
|---|---|---|
| M-02 | Đã triển khai, đã kiểm thử cục bộ | Yêu cầu trùng của cùng người, cùng nhà, cùng thiết bị, chức năng, giá trị và nguồn được trả về yêu cầu đang chờ thay vì tạo thẻ thứ hai. Yêu cầu đang chờ được ghi và công bố ở trạng thái chờ xác nhận trong cùng một đoạn khóa, nên yêu cầu song song không thấy khoảng trống. Kế hoạch và cảnh giữ bản ghi riêng. Chưa kiểm thử trên môi trường thật. |
| N-05 | Đã triển khai, đã kiểm thử hình học cục bộ | Chi tiết hạn mức là popover neo vào nút, mở bằng chuột hoặc bàn phím, đóng bằng Escape, Tab, hoặc nhấn ra ngoài. Không đẩy khung nhập. |
| M-10 | Phân tích, không triển khai | Lệnh thường chưa có trạng thái "đã đúng trạng thái" cho lệnh. Trạng thái này chỉ có trong kế hoạch và cảnh (`ALREADY_SATISFIED`). Thêm trạng thái lệnh là thay đổi hợp đồng công khai, nằm ngoài đợt này. |
| M-03 | Rà soát mã nguồn, chưa chứng minh là lỗi | Kiểm tra `_pending` và ghi trạng thái đang gửi xảy ra trong cùng một lượt xử lý, không có `await` xen giữa. Kho bắt buộc tối đa một lệnh đang gửi cho mỗi thiết bị và năng lực. Có kiểm thử `DEVICE_BUSY` hiện có. Không có bằng chứng lỗi. |

Phạm vi triển khai một instance: kho PostgreSQL giữ khóa advisory cấp phiên, instance phụ chờ khóa được giải phóng. Vì vậy chỉ có một instance đang hoạt động trên mỗi cơ sở dữ liệu. Khử trùng lặp chạy trong bộ nhớ của instance đó và được khôi phục khi khởi động từ các dòng chờ đã lưu. Không có khử trùng lặp xuyên instance, và đợt này không tuyên bố điều đó.

Kiểm thử (cục bộ, PostgreSQL 16 trong Docker tạm thời trên `127.0.0.1`, không dùng dịch vụ thật):

- Toàn bộ suite Python có PostgreSQL bắt buộc: 2721 đạt, 1 bỏ qua, 1 xfail, 1 lỗi. Lỗi `test_release_gate` cũng xảy ra trên snapshot `HEAD` `3f96320`, nên là lỗi nền có sẵn.
- Ruff `check` và `format --check` trên `src` và `tests`: đạt.
- Web: typecheck đạt, Vitest 267/267, build đạt.
- Harness N-05 `web/qa/n05-quota-popover-geometry.mjs` với dữ liệu hạn mức tổng hợp: 26/26 đạt trên máy tính và màn hình hẹp 360 px.

Giới hạn: không có phiên bản triển khai thật, không đo trên thiết bị thật, không có migration nào được áp dụng. Chưa commit, chưa push, chưa triển khai.

## Retest 5 — đợt 2 (frontend, 2026-12-16, cục bộ, chưa commit)

Nền: nhánh `fix/retest5-stabilization`, giữ nguyên các thay đổi đợt 1. Đợt này chỉ sửa giao diện web; không đổi backend, quyền truy cập, migration hay cấu hình. Mỗi mục dưới đây ghi rõ bằng chứng: **đã kiểm thử đơn vị**, **đã đo trên trình duyệt với dữ liệu tổng hợp**, hoặc **chưa xác minh**.

| Mục | Trạng thái | Ghi chú |
|---|---|---|
| M-09 | Đã triển khai, đã đo trình duyệt 18/18 | Khi đổi vai trò demo, toàn bộ giao diện cũ được thay bằng trạng thái "Đang chuyển sang vai trò …", không còn nút hay trang của vai trò cũ. Thành công thì trang vai trò mới có dữ liệu. Lỗi khi phiên còn hợp lệ thì quay về trang cũ kèm thông báo; phiên đã bị thu hồi thì về màn hình đăng nhập. Quyền vẫn do máy chủ quyết định. |
| N-03 | Đã triển khai, kiểm thử đơn vị | Cảm biến hiện diện của khách vẫn hiện biểu tượng hiện diện, dựa trên tên thiết bị đã được duyệt. Không suy ra hay hiển thị trạng thái có người hay không. |
| L-01 / L-02 | Đã triển khai, kiểm thử đơn vị | Lệnh khóa hiển thị hành động ("Khóa", "Mở khóa"), không còn "Khóa → Đang mở khóa". Trạng thái đã hoàn tất là "Đã mở khóa"; "Đang mở khóa" chỉ dùng khi lệnh đang chờ. Câu yêu cầu mở khóa không còn lặp "Khóa". |
| L-03 | Đã triển khai, kiểm thử đơn vị | Từ mã an toàn tiếng Anh trong thông điệp của máy chủ được đổi sang tiếng Việt ("an ninh", "công suất lớn"). Nội dung khác giữ nguyên. |
| L-04 | Đã thu hồi ở đợt 3 | Đợt 2 đã hiện "Bạn đã hủy kế hoạch này" khi người xem là người tạo. Đánh giá đợt 3 cho thấy điều này không đủ bằng chứng: máy chủ không lưu người từ chối, nên người khác từ chối cũng có cùng trường. Xem đợt 3. |
| L-05 | Đã đo trình duyệt | Nhãn "Mô hình 3D" bị cắt ở 360 px, nay xuống dòng. "Phê duyệt" đã vừa khung ở 360 px và 390 px từ trước, không đổi. |
| N-02 | Đã triển khai, đo trình duyệt 6/6 | Trên trang trợ lý, khung nhập đứng yên khi thanh cảnh báo xuất hiện hoặc biến mất. Bố cục trang trợ lý có chiều cao cố định, thanh cảnh báo chỉ thu hẹp khung hội thoại. |
| M-01 | Đã triển khai, kiểm thử đơn vị | Giá trị cũ hiển thị là "Lần cuối …" ở thẻ thiết bị và ô tổng quan, nhãn trạng thái là "Số liệu cũ". Không đổi che giấu hay dữ liệu thiết bị. |
| L-08 | Đã triển khai | Trạng thái rỗng của cảnh chỉ còn một điều khiển tạo cảnh (nút ở đầu trang). |
| L-09 | Đã triển khai, kiểm thử đơn vị | Tên thiết bị đầy đủ như đã lưu, ở mọi màn hình. Đã xóa tiện ích rút gọn tên và tùy chọn tương ứng. Mã thiết bị không đổi. |
| L-12 | Đã triển khai | Nút "Sửa" và "Xóa" trên thẻ cảnh có viền và chữ tương phản đầy đủ. Trợ lý không lưu bản văn trò chuyện: hội thoại chỉ nằm trong bộ nhớ của trang. Chỉ có danh sách yêu thích được lưu trong trình duyệt. |
| L-10 | Đã triển khai, kiểm thử đơn vị | Lệnh đang chờ được hỏi lại với thời gian chờ tăng dần 2 s, 4 s, 8 s, tối đa 16 s, tối đa 24 lần. Luồng thời gian thực vẫn là nguồn chính; hỏi lại là dự phòng khi mất kết nối. |
| L-07 | Không thay đổi | Xem quyết định bên dưới. |

Quyết định L-07: đường xác nhận của chủ nhà gồm hai bước có chủ ý (duyệt kế hoạch, rồi xác nhận từng bước nhạy cảm theo chính sách thiết bị). Gộp hai bước sẽ thay đổi quản trị đã duyệt, nên không làm trong đợt này. Đề xuất: cần một ADR riêng nếu muốn rút gọn.

Kiểm thử (cục bộ, dữ liệu tổng hợp, không gọi nhà cung cấp hay thiết bị thật):

- `npm run typecheck`: đạt.
- `npx vitest run`: 35 tệp, 288 test, đạt.
- `npm run build`: đạt. Cảnh báo kích thước chunk đã có từ trước.
- Harness N-02 (`web/qa/n02-composer-stability.mjs`): 6/6 đạt, trên máy tính và 360 px.
- Harness N-05 (`web/qa/n05-quota-popover-geometry.mjs`): 26/26 đạt, sau khi sửa chiều cao trên điện thoại.
- Harness M-09 (`web/qa/m09-role-switch.mjs`): 18/18 đạt, trên máy tính và 360 px; các phản hồi xác thực được định tuyến giả lập, dữ liệu thiết bị đi tới API cục bộ.

Giới hạn: không đo trên thiết bị thật; chưa kiểm tra thị giác từng màn hình lỗi (phê duyệt, lịch sử) trong trình duyệt; chưa chạy lại toàn bộ suite Python vì đợt này không đổi backend.

## Retest 5 — đợt 3 (2026-12-16, cục bộ, chưa commit, chưa chạy kiểm thử)

Nền: nhánh `fix/retest5-stabilization`, giữ nguyên đợt 1 và đợt 2. Đợt này sửa các mục M-05, M-06, M-07, M-08, L-11, L-04, L-05 và rà soát M-10, M-03. Mục cuối giải thích lỗi cổng phát hành trước đó.

**Trạng thái kiểm thử: chưa chạy.** Trong phiên này, mọi lệnh chạy Python và npm đều bị chặn bởi yêu cầu phê duyệt, và phiên không tương tác nên không có ai phê duyệt. Không có kiểm thử nào của đợt 3 được ghi là đạt. Các thay đổi dưới đây chỉ có bằng chứng đọc mã và kiểm thử đã viết nhưng chưa được thực thi.

| Mục | Trạng thái | Ghi chú |
|---|---|---|
| M-05 | Phân tích, không đổi mã | Scene là chuỗi lệnh tuần tự (`docs/05_backend/SCENES.md`, mục 2), nên on/off/on trên cùng một thiết bị là hợp lệ. Không thêm luật từ chối để không chặn kế hoạch hợp lệ. Kiểm thử hồi quy `test_a_scene_keeps_its_order_when_one_device_is_set_more_than_once` đã viết, chưa chạy. |
| M-06 | Đã triển khai, chưa chạy | Lịch sử lệnh ghi thêm "chưa gửi tới thiết bị" cho lệnh bị từ chối. Không xóa, không ẩn, không đổi bản ghi audit hay thời gian lưu. Audit vẫn chỉ dành cho chủ nhà qua API. Kiểm thử `commandWording.test.ts` đã viết. |
| M-07 | Đã triển khai, đã chạy (đợt 3 sửa lại) | Lỗi dữ liệu gửi lên trả về 422 với `detail` dạng danh sách như FastAPI (`loc`, `msg` tiếng Việt, `type`), cộng thêm `code: "VALIDATION_ERROR"` và `message` ở mức trên cùng. Không lặp lại giá trị người dùng gửi, tối đa 10 mục. Web đọc phần bổ sung này và ghi tên trường cần sửa vào thông báo. Mã trạng thái vẫn là 422. |
| M-08 | Đã triển khai, kiểm thử tĩnh | Kiểm tra quyền chủ nhà cho tạo, sửa và xóa cảnh chạy như dependency trước khi FastAPI đọc thân yêu cầu. Dịch vụ vẫn giữ kiểm tra của mình. Không gửi yêu cầu sai quyền nào để kiểm tra. Kiểm thử cấu trúc route đã viết. |
| L-11 | Đã triển khai, chưa chạy | Thêm `Permissions-Policy` tắt camera, micro, vị trí, thanh toán và USB. Đã kiểm tra tĩnh là web không dùng các API này. Không thêm CSP (hoãn tới Phase 7B) và không thêm HSTS (thuộc cấu hình triển khai). Không làm yếu header nào. |
| L-04 | Đã sửa lại, chưa chạy | Thay "Bạn đã hủy" bằng "Kế hoạch đã dừng. Chưa chạy lệnh nào." cho mọi kế hoạch có trạng thái `rejected`. Lý do: trạng thái không lưu người thực hiện, nên không có bằng chứng để nói đó là người xem. |
| L-05 | Đã sửa copy, đã kiểm tra route | Thông báo "xác nhận trong Lịch sử" trỏ tới một hành động không tồn tại: Lịch sử không có điều khiển quyết định. Thông báo nay là "trong mục Phê duyệt". Route xác nhận là `POST /commands/{command_id}/confirmation`, danh sách là `GET /approvals`. |
| M-10 | Không triển khai | Xem mục nguyên nhân bên dưới. |
| M-03 | Không chứng minh là lỗi | Xem mục nguyên nhân bên dưới. Không đo đồng thời, không tái hiện. |

**M-10: vì sao không đổi.** Đường lệnh thường (`ControlService.submit_command`) không có đường tắt "đã đúng trạng thái". Hàm `requested_state_holds` trong `domain/satisfaction.py` chỉ dùng cho kế hoạch, cảnh và bộ lập kế hoạch của trợ lý, và chỉ chấp nhận khi trạng thái tin cậy, thiết bị trực tuyến, không có lệnh đang chờ và giá trị bằng nhau. Để trả "đã đúng" cho lệnh thường cần một trạng thái lệnh mới, đó là thay đổi hợp đồng công khai (xem R5-M10-1). Nếu bỏ qua gửi lệnh và báo thành công, hệ thống sẽ tạo xác nhận giả mà không kiểm chứng. Vì vậy không thay đổi.

**M-03: vì sao không chứng minh là lỗi.** Trong `_dispatch` (`control/execution.py`), kiểm tra `key in self._pending` và ghi `_pending[key]` nằm trong cùng một đoạn đồng bộ, không có `await` xen giữa. Dịch vụ chỉ chạy một instance trên mỗi cơ sở dữ liệu (khóa advisory PostgreSQL). Phạm vi chứng minh: đọc mã và bất biến của simulator. Không đo tải, không đếm phản hồi HTTP để suy ra chồng lấn.

**Nguyên nhân lỗi cổng phát hành trước đó (`test_release_gate`).** Đây là lỗi kỳ vọng kiểm thử, không phải hồi quy sản phẩm:

- Kiểm thử `test_the_committed_run_accepts_locally_and_is_not_release_eligible` khẳng định mọi cổng phát hành (scope `release`) đều không PASS.
- Snapshot cam kết `eval/results/release_gate/release_gate-6E-1.0.0-run2-final-tree.json` (ngày 2026-12-13) có hai gate PostgreSQL ở trạng thái UNVERIFIED vì chưa có bằng chứng.
- Sau đó đã có hai tệp bằng chứng ngày 2026-12-14: `pg_migrations_targeted_2026-12-14.json` và `pg_concurrency_targeted_2026-12-14.json`, đều có `unresolved: 0`. Gate `R-POSTGRES-MIGRATIONS` và `R-POSTGRES-CONCURRENCY` dùng metric `unresolved == 0`, nên bộ đánh giá trả PASS. Đây là đúng theo quy tắc trong `eval/scripts/release_gate.py`.
- Kiểm thử vẫn giả định không gate release nào PASS, nên thất bại.
- Đợt 1 ghi lỗi này cũng xuất hiện trên snapshot `HEAD` `3f96320`. Kết luận nguyên nhân dựa trên đọc mã và đối chiếu snapshot; chưa tái lập bằng cách chạy, vì chạy bị chặn trong phiên này.
- Phạm vi: lỗi nằm ở kiểm thử cổng và cấu hình bằng chứng, không liên quan tới hành vi demo mô phỏng. Hai gate PostgreSQL chỉ chứng minh trên cụm cục bộ tạm, không chứng minh cơ sở dữ liệu phát hành (ghi trong `basis` của config).
- Không làm yếu kiểm thử trong đợt này. Quyết định có nên coi hai gate hạ tầng này là PASS cho phát hành là việc của chủ sở hữu phát hành.

**Cổng phát hành đề xuất.**

1. Chạy đầy đủ: `python -m pytest` với PostgreSQL bắt buộc, `ruff check .`, `ruff format --check .`, `npm run typecheck`, `npx vitest run`, `npm run build`, và ba harness trình duyệt N-02, N-05, M-09.
2. Sửa kỳ vọng của `test_release_gate` cho khớp chính xác tập gate được phép PASS (`R-POSTGRES-MIGRATIONS`, `R-POSTGRES-CONCURRENCY`) sau khi chủ sở hữu phát hành xác nhận. Không sửa cho đến khi có xác nhận đó.
3. Production vẫn `NOT_ELIGIBLE` vì 11 gate khác còn UNVERIFIED (mô hình thật, đánh giá độc lập bộ dữ liệu, đa tiến trình, xóa tài khoản, DPA R-08, v.v.).

**Giới hạn đã biết (không thay đổi trong đợt này).**

- H-04: chính sách không đổi.
- L-07: không thiết kế lại đường xác nhận hai bước. Xem quyết định R5-L07-1.
- Không khử trùng lặp xuyên instance.
- Chưa có phiên bản triển khai thật, thiết bị thật, hay dữ liệu thật. Không có migration nào được áp dụng.
- Chưa commit, chưa push, chưa triển khai.

## Retest 5 — bổ sung sau `25007e6` (2026-12-16, cục bộ, chưa commit, chưa triển khai)

Nền: `25007e6` trên nhánh `fix/retest5-stabilization` (bản demo công khai đã phát hành trước đợt này). Đợt này chỉ sửa giao diện web cho hai lỗi của lần kiểm thử lại; không đổi backend, hạn mức AI, API, phụ thuộc, 3D hay chính sách phê duyệt.

| Mục | Trạng thái | Ghi chú |
|---|---|---|
| Trang trống sau khi đổi vai trò | Đã triển khai, đã đo trình duyệt cục bộ | Nguyên nhân: `Root` giữ nguyên trang đang mở khi đổi vai trò, còn `Shell` ẩn trang theo vai trò, nên vùng nội dung trống. Nay một bảng quyền chung (`web/src/components/tabPolicy.ts`) quyết định trang nào được mở cho điều hướng, hiển thị và mọi liên kết trong trang. Trang không được phép chuyển ngay về Tổng quan theo vai trò đã ổn định của nhà, và Tổng quan được lưu lại, nên đổi lại vai trò mạnh hơn không mở lại trang cũ. Thành viên vẫn ở Lịch sử hoặc Trợ lý. Nút "Xem lệnh" trên thanh cảnh báo không còn hiện cho khách. |
| Khóa đang mở không có trong "Cần chú ý" | Đã triển khai, đã đo trình duyệt cục bộ | Nguyên nhân: danh sách chỉ xét thiết bị mất kết nối hoặc số liệu đầu tiên đang chờ, cũ hay chưa rõ. Nay chủ nhà và thành viên thấy cảnh báo "Đã mở khóa" (ghi thêm "Giả lập" khi số liệu đến từ bộ mô phỏng) khi chức năng khóa báo mở khóa với trạng thái mới (`confirmed` hoặc `simulated`). Không suy ra từ giá trị lệnh đang chờ, số liệu cũ, mất kết nối, chưa rõ, bản đã ẩn hay vai trò khách. Bấm cảnh báo mở ngăn chi tiết sẵn có; khóa lại bằng nút "Khóa" chuẩn, không có đường lệnh thứ hai. |
| Harness QA | Đã bổ sung | `web/qa/r6-role-tab-fallback.mjs` và `web/qa/r6-lock-attention.mjs` chỉ chấp nhận URL `http://` trên địa chỉ loopback dạng số (127.x.x.x hoặc `[::1]`), không có thông tin đăng nhập, và từ chối trước khi mở trình duyệt hay gửi yêu cầu. Script khóa từ chối chuyển hướng ở API và chỉ gửi lệnh khi nhà được đánh dấu mô phỏng, khóa thuộc cổng `simulator` và số liệu có nguồn `simulated`. Mọi chờ đợi đều có giới hạn thời gian. |

Kiểm thử (cục bộ: API trong bộ nhớ với bộ mô phỏng và identity phát triển, Vite trên `127.0.0.1`; không dùng thiết bị hay dịch vụ thật):

- Trước khi sửa: script trình duyệt đổi vai trò 72/124 (cả sáu chuyển đổi bị cấm cho trang trống ở màn hình hẹp; đầu ra máy tính của lần chạy này bị cắt bớt khi lưu); script khóa 12/26 (chủ nhà và thành viên không thấy cảnh báo).
- Sau khi sửa: kiểm thử đơn vị mới 29/29; Vitest toàn bộ 37 tệp, 321 kiểm thử đạt; typecheck và build đạt; image `deploy/render/Dockerfile` build được trên máy cục bộ; trình duyệt: đổi vai trò 134/134, khóa 32/32, M-09 cũ 18/18 (máy tính và màn hình hẹp 360 px).
- Sau khi thêm bảo vệ cho harness: chạy lại hai script, 134/134 và 32/32. URL `http://example.invalid/`, URL có thông tin đăng nhập, `localhost`, `https://` và địa chỉ mạng nội bộ đều bị từ chối với mã thoát 2, không có kết nối, tra cứu DNS hay tiến trình trình duyệt nào. API giả trên loopback trả chuyển hướng, nguồn `reported` hoặc cổng không phải `simulator` đều bị từ chối, và API giả chỉ nhận một yêu cầu đọc, không có lệnh.

Giới hạn: lúc khóa lại, trạng thái đang chờ chỉ được kiểm thử đơn vị (bộ mô phỏng phản hồi trong 0,3 giây); số liệu khóa `confirmed` từ thiết bị thật chỉ được kiểm thử đơn vị. Nếu dữ liệu giả lập cố ý không ẩn được đưa cho khách, thẻ thiết bị vẫn hiện giá trị đó; đợt này chỉ sửa danh sách "Cần chú ý", máy chủ không gửi giá trị này cho khách. Chưa commit, chưa push, chưa triển khai.

## Retest 5 — mục #6 và #7, trang Lịch sử (2026-12-16, kiểm thử cục bộ)

Nền: `117169c` trên nhánh `fix/retest5-stabilization`. Chỉ sửa trang Lịch sử. API lịch sử thêm nhãn nguồn có bằng chứng; không đổi lược đồ cơ sở dữ liệu, quyền truy cập, chính sách phê duyệt hay bản ghi kiểm toán. Mục #13 và các mục khác nằm ngoài đợt này.

| Mục | Trạng thái | Ghi chú |
|---|---|---|
| #6 Ai gửi, ai duyệt, nguồn lệnh | Đã sửa cục bộ | Cột “Nguồn & duyệt” tách khỏi kết quả thực thi. Máy chủ chỉ gắn nhãn Trợ lý/Cảnh khi bước đã lưu tham chiếu đúng mã lệnh, đúng nhà và đúng người gửi; nếu thiếu bằng chứng thì ghi “Không rõ nguồn”. Không dùng khóa yêu cầu để tự suy ra nhãn. Tài khoản cố định chỉ hiện nhãn demo trong nhà mẫu giả lập; người xem thấy “Bạn” với chính mình, người khác chỉ có mã che. |
| #7 Lệnh mở khóa đã xong vẫn ghi "cần chủ nhà xác nhận" | Đã triển khai, đã kiểm thử đơn vị và trình duyệt cục bộ | Nguyên nhân: máy chủ giữ lý do `CONFIRMATION_REQUIRED` sau khi lệnh được duyệt, và trang hiện mọi lý do bất kể trạng thái. Nay lý do này chỉ hiện khi lệnh còn `awaiting_confirmation`. Dòng đã kết thúc hiện người duyệt khi có bằng chứng (`confirmed_by`). Chi tiết xác minh, lý do từ chối, hết hạn, quá thời gian và lỗi giữ nguyên. Lịch sử không có thời điểm duyệt nên không hiển thị; không dùng `updated_at`, `completed_at` hay nhật ký kiểm toán thay thế. "Đã đóng" được thay bằng "Không có thao tác"; lệnh đang chạy ghi "Đang xử lý"; "Mở Phê duyệt" chỉ cho chủ nhà ở dòng đang chờ. Dữ liệu lưu trữ không bị sửa. |

Kiểm thử (cục bộ: API trong bộ nhớ với bộ mô phỏng và identity phát triển trên `127.0.0.1:8766`, Vite trên `127.0.0.1:5199`; không dùng thiết bị, nhà cung cấp AI hay dịch vụ thật; dữ liệu lịch sử trên trình duyệt là dữ liệu tổng hợp):

- Mã web đã qua 353 bài Vitest (39 tệp), kiểm tra kiểu và build. Các ca mới bao phủ nguồn có bằng chứng hoặc dữ liệu cũ, phê duyệt và từ chối, quyết định đang xử lý, ghi chú và quyền hiển thị.
- Kiểm thử cục bộ 66 ca liên quan đến nguồn lệnh, Lịch sử, Phê duyệt và Cảnh đã đạt. Thêm 4 ca PostgreSQL 18 trên cơ sở dữ liệu cô lập, gồm xác nhận nhãn lệnh Trợ lý và Cảnh vẫn đúng sau khi khởi động lại. Bản trước của thay đổi giao diện cũng xác nhận lỗi nền ở cổng phát hành không phải lỗi của luồng Lịch sử. Không sửa dữ liệu lưu trữ hay cách quyết định phê duyệt.
- Trình duyệt: `web/qa/history-trace-check.mjs` đạt 59/59 trên lối vào Lịch sử thật (thành viên và chủ nhà ở 1440 px, thành viên ở 360 px, khách). Không có lỗi console, không có yêu cầu ghi, không tràn ngang.

Giới hạn: nhãn kế hoạch Trợ lý không khẳng định có gọi mô hình AI. Không suy diễn giờ duyệt từ giờ hoàn thành. Tài khoản demo dùng chung nên không phân biệt từng khách. Đây là bản kiểm thử cục bộ; chưa triển khai lên Render.

## Lịch sử S2-08

- **Hiệu chỉnh trạng thái S2-07 (2026-12-07):** S2-07 đã tích hợp vào `main` qua [PR #13](https://github.com/nguyenquangtiep/smart-home-future/pull/13), commit `cf38034`. CI `main` [47668221690](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47668221690) thành công với 1143 test PostgreSQL (báo cáo trước đó ghi 1006 cho baseline PR #12). Bản ghi S2-07 cũ vẫn giữ nguyên làm lịch sử.
- **Bắt đầu S2-08 (2026-12-07):** nhánh `feat/s2-08-ha-dispatch-verification`. Sửa F21–F24 và gửi lệnh HA đã có commit `e24320d` (gộp một commit; lý do ghi trong hồ sơ S2-08 §16).
- **Chưa đạt:** Level B/C, M-07-1, M-08-1/2/3, M-09 và P0 7/18 giữ nguyên.

## Lịch sử S2-07


Nhánh `feat/s2-07-ha-capability-mapping` tách commit sửa F17–F20 (`c9310c4`, protocol/client/ledger) khỏi commit mapping (`24ec36c`) và commit tài liệu; trạng thái tích hợp ghi ở PR.

## Lịch sử S2-06

Nhánh `feat/s2-06-ha-websocket-client` tách commit sửa F14–F16 (`endpoint.py`, `lifecycle.py`, ranh giới `commands_enabled`) khỏi commit client giao thức và commit tài liệu. Đã merge qua [PR #12](https://github.com/nguyenquangtiep/smart-home-future/pull/12) thành main `3b210b3`; [CI main 47658846898](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47658846898) thành công với 1006 test PostgreSQL.

## Lịch sử S2-05

Nhánh `feat/s2-05-gateway-lifecycle` tách commit sửa F12–F13 khỏi commit vòng đời gateway và commit tài liệu. Đã merge qua [PR #11](https://github.com/nguyenquangtiep/smart-home-future/pull/11) thành main `066dfce`; [CI main 47639089993](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47639089993) thành công với 928 test PostgreSQL.

## Lịch sử S2-04

Nhánh `feat/s2-04-websocket-delivery` (commit `609c8dd` sửa F8–F11, `f4f009a` transport, `e5f3a8f` tài liệu, `bdd6592` sửa test F11 chập chờn) **đã tích hợp**: [PR #9](https://github.com/nguyenquangtiep/smart-home-future/pull/9) merge thành main `e907343`; [CI main 47625211403](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47625211403) thành công với 817 test PostgreSQL bắt buộc, eval 7/7, Mermaid 75/75, Docker. CI đầu của PR lỗi 1/817 do test chờ theo số vòng lặp, đã sửa trước khi merge. Bản bổ sung nghiệm thu [PR #10](https://github.com/nguyenquangtiep/smart-home-future/pull/10) (test `safety.alert` qua socket thật, 10 chu kỳ connect/disconnect, tắt máy < 5 s) merge thành main `e7bfe45`; [CI main 47628150002](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47628150002) thành công với 819 test PostgreSQL.

## Lịch sử S2-03

Nhánh `feat/s2-03-websocket-security` (commit `7312605` sửa F4–F6, `3d41ba6` code S2-03, `d206782` tài liệu) **đã tích hợp**: [PR #8](https://github.com/nguyenquangtiep/smart-home-future/pull/8) merge thành main `67dea62`; [CI main 47610782417](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47610782417) thành công với 712 test PostgreSQL bắt buộc, eval 7/7, Mermaid 69/69, Docker. Review sau tích hợp ghi F8–F11, xử lý trong task S2-04.

## Lịch sử S2-02

Commit code S2-02 `6ecfd24` đã đạt [CI](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47375112194): 618 test với PostgreSQL bắt buộc, eval 7/7, Mermaid 61/61, Docker. **Đã tích hợp:** [PR #7](https://github.com/nguyenquangtiep/smart-home-future/pull/7) merge ngày 2026-12-04 thành main `73d672a`; [CI main 47377149827](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47377149827) thành công với 620 test PostgreSQL, eval 7/7, Mermaid 65/65. Review sau tích hợp ghi F4–F7, xử lý trong task S2-03.

## V6.1 — Phase 5B closeout (nhánh `feat/v6-1-living-digital-twin`) — cập nhật 2026-12-12

**Trạng thái: hoàn thành có giới hạn, chưa đóng hoàn toàn.** Chi tiết và bằng chứng: [V6.1, mục 18.15](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).

- Tường sau phòng khách: +0.3 → +73.7 độ sáng ảnh (đêm); phòng ngủ khách không đổi (0.0).
- Kịch bản vòng đời: lỗi trình tự kiểm thử đã sửa; chạy đầy đủ không lỗi. Còn chưa đo: độ trễ xác nhận, GLB trong trình duyệt, thu phóng/pan, giải phóng tài nguyên, phản hồi cũ giữa hai nhà.
- Lỗi ứng dụng đã sửa: đổi nhà đưa người dùng về trang chủ.
- Trợ lý AI (bộ định tuyến xác định), quản trị, di động 390 px và Legacy Home: có bằng chứng trình duyệt; LLM ngoài chưa kiểm.
- Kiểm thử: pytest 1923 đạt / 271 bỏ qua (270 cần PostgreSQL); vitest 524/524; tsc, build, ruff, eval 61/61 (theo chính sách hiện hành), tài liệu 243/243.
- Commit cục bộ: `eab5111`, `dc9e555`, `6015552`, và commit tài liệu. Chưa push, chưa merge, chưa triển khai.
- Đã quyết định (2026-12-12, lần 3): C-5B-4 độ sáng và nguồn độc lập; C-5B-5 phản hồi xác thực không mở rộng hợp đồng trạng thái; C-5B-6 cổng trạng thái khi chuyển nhà. Chi tiết [mục 18.16](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md).
- Chưa đạt cổng sẵn sàng Phase 5B (kiểm tra vòng đời trên trình duyệt, độ trễ, bếp và phòng ăn). **Phase 5C chưa bắt đầu.**
- Lần 4 (2026-12-12): đã chạy trên trình duyệt thật: vòng đời renderer (zoom, pan, phòng, tầng, bốn mức chất lượng, 10 chu kỳ 2D/3D và 10 chu kỳ nhà, GLB lỗi và phục hồi) và cô lập trạng thái giữa các nhà (lịch sử, lệnh bị giữ, phản hồi sai nhà, sự kiện realtime sai nhà, phân quyền). Chi tiết [mục 18.17](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md). Còn mở: độ trễ (CP3), bếp và phòng ăn (CP4), lỗi Legacy khi GLB lỗi, chất lượng High sau thay đổi. **Phase 5C vẫn chưa bắt đầu.** Kiểm thử: pytest 1929 đạt / 271 bỏ qua; vitest 528/528; eval 61/61.
- Lần 5 (2026-12-12): phần sofa Legacy khi GLB lỗi đã sửa và kiểm chứng trên trình duyệt (commit `91fccde`, `55a23bc`). Đèn bếp, phòng ăn và đối chứng cửa sổ đã đo (commit `de5faff`). Độ trễ đo được bằng ba mốc trên một đồng hồ. Phase 5B được chấp nhận cục bộ theo [mục 18.18](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md). **Phase 5C được tiếp tục nhưng chưa triển khai trong lượt này.** PostgreSQL, GPU thật và LLM bên ngoài vẫn là yêu cầu phát hành riêng.
- Lần 6 (2026-12-12): Phase 5C bắt đầu. Đã làm chuyển động rèm (trình bày, không thay đổi trạng thái xác nhận), sửa hai lỗi chuyển động phát hiện bằng trình duyệt, và thêm ánh sáng cửa sổ phòng khách theo độ mở rèm. Đã có bằng chứng trình duyệt cho 4 rèm và số đo ánh sáng ban trưa và ban đêm. **Phase 5C chưa hoàn tất:** còn phòng ngủ, AI, governance, hiệu năng đầy đủ và một hiện tượng ban đêm chưa giải thích ([mục 18.19](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)). Phase 5D chưa bắt đầu.

## V6 — Trợ lý hội thoại nhận biết ngữ cảnh (PR #56, nháp) — cập nhật 2026-12-11

**Trạng thái: CHẶN PHÁT HÀNH.** Mô hình Gemini thật **chưa được kiểm chứng** theo giao thức v2. Bằng chứng thật duy nhất là lần chạy gốc 7/10 ca theo kiểm tra tự động; đọc lại từng hội thoại thì chỉ 2 ca đạt sạch (`indirect-01`, `occupants-01`). Bằng chứng gốc được giữ nguyên trong `eval/results/real_model_baseline_v6_7of10.json`.

Đã làm trong PR (kiểm thử chức năng và nhà cung cấp mô phỏng):

- Hợp đồng ý định: nhà cung cấp trực tiếp (Gemini, Anthropic) khai báo `requires_intent`; kế hoạch từ mô hình phải có `intent` là `act` hoặc `agree`. Thiếu, `explore` hoặc `advise` là `invalid_output`. Cờ được chuyển qua lớp ngân sách; trước khi sửa, lớp này làm mất cờ và kiểm tra bị bỏ qua. Ý định do mô hình sinh ra, không phải bằng chứng độc lập về ủy quyền của người dùng.
- Làm rõ thiếu câu hỏi nhận câu hỏi dự phòng theo ngữ cảnh. Phản hồi không thực thi có bước thì bước bị bỏ, kèm mã cảnh báo cố định `CONTRACT_STEPS_DROPPED`.
- Đường từ chối "tự bật sau" chuyển cho mô hình, không thành lệnh có thể chạy.
- Bộ đánh giá: giao thức v2 (16 ca, kỳ vọng đã chỉnh có lý do), khối `dimensions` tách chiều đo tự động và thủ công, phản hồi có kịch bản gán theo lượt, bộ gốc được ghim bằng SHA-256.
- Tập 12 lượt thật: 8 ca một lượt, `v2-advice-alternative` (ca lỗi multi-02) và `v2-accept-proposal`.

**Vòng đời kế hoạch (cập nhật 2026-12-11):** hủy rõ ràng rút đúng kế hoạch mà ngữ cảnh đã ký tham chiếu; kế hoạch đã duyệt nhưng chưa chạy rút được; kế hoạch đang chạy không rút được; thay thế có xác nhận (`replaces_plan_id`) do máy chủ kiểm. Giao diện không còn tự rút kế hoạch cũ khi có kế hoạch mới. 20 test kiểm kho lưu, gồm tranh chấp, khác người, khác hộ và khác khách demo. Chi tiết và giới hạn: báo cáo QA mục 8I.

**Vòng đời kế hoạch và giao diện (đã hoàn tất, cập nhật 2026-12-11):** từ chối mơ hồ được hỏi lại và chỉ rút khi người dùng xác nhận; thay thế nguyên tử trên PostgreSQL và kho bộ nhớ; giao diện có lựa chọn thay thế do người dùng quyết định, khôi phục kế hoạch sau khi tải lại, và kiểm tra cứng "Cuộc trò chuyện mới". Bằng chứng: 35 test đơn vị lifecycle, 6 test PostgreSQL lifecycle, **484 test tích hợp PostgreSQL đạt** trên cụm cô lập, 108 test web, kịch bản trình duyệt 18/18 (máy tính và một bước điện thoại). Chi tiết và giới hạn: báo cáo QA mục 8J.

**Chặn phát hành (release blockers):**

1. Chất lượng mô hình thật theo giao thức v2: chưa có bằng chứng. Cần ủy quyền và đúng 12 lượt (lệnh ở báo cáo QA mục 9).
2. Lỗi nội dung (bám trạng thái, không bịa sở thích, không hứa lập lịch, không nói quá về tiết kiệm) chỉ được hướng dẫn trong prompt, chưa có kiểm tra cứng.
3. Kiểm thử trình duyệt còn hẹp: S6 (hủy thất bại khi kế hoạch đã chạy) và đường lỗi "Cuộc trò chuyện mới" chưa kiểm trên trình duyệt; giao diện điện thoại mới kiểm một bước.

**Giới hạn còn lại:** ca nhiều lượt có lượt thứ hai phụ thuộc câu trả lời thật của lượt đầu; quyết định sản phẩm về nhu cầu gián tiếp (`indirect-03`), câu hỏi dự phòng và bước trong câu trả lời còn mở; chưa chạy bộ hồi quy đầy đủ cục bộ, để CI xác nhận.

Tài liệu: [kiểm chứng V6](../docs/08_quality_assurance/V6_CONVERSATIONAL_VERIFICATION.md), [giao thức đánh giá v2](../docs/08_quality_assurance/V6_EVALUATION_PROTOCOL_V2.md).

## V5.0.3 — Hội thoại nhiều lượt và trải nghiệm xác nhận — 2026-12-10

- Nhánh `feat/conversational-ai-approval-ux` tách từ `main` `3c86dfd`, chưa merge, chưa triển khai. Gemini thật vẫn tắt; không đổi CSDL production, cấu hình Render hay policy.
- Trợ lý nhận lịch sử hội thoại có giới hạn (không lưu trên server); chủ nhà tự xác nhận lệnh nhạy cảm; một nút "Xác nhận và thực hiện"; trang Trợ lý dạng trò chuyện; mục "Phê duyệt" riêng cho chủ nhà.
- Kiểm thử tập trung: unit 28 mới và 237 liên quan, PostgreSQL cô lập 27 + 103, web 160, trình duyệt 25/25. Chi tiết: [bằng chứng QA](../docs/08_quality_assurance/V5_0_3_CONVERSATION_APPROVAL_VERIFICATION.md).
- **Phần hai (cùng nhánh):**
  - Bộ định tuyến quy tắc chạy trước AI, nên lệnh đơn giản, câu hỏi trạng thái, hỏi lại, sửa và hủy không tốn lượt AI và vẫn chạy khi Gemini tắt.
  - Ngữ cảnh có cấu trúc được ký theo nhà và phiên.
  - Đề xuất theo mục tiêu; ý định tương lai chỉ là gợi ý.
  - Giới hạn số yêu cầu/phút.
  - Số liệu định tuyến và guardrail trong sổ quản trị (migration **0008**: phải chạy trước khi triển khai).
  - Đánh giá trên cùng 34 lượt với mô hình giả: bản trước đúng 23/34, gọi mô hình 60 lần, 7 vấn đề an toàn; bản mới đúng 34/34, gọi mô hình 3 lần, 0 vấn đề an toàn.
  - Kiểm thử: unit router 28, PostgreSQL 39, web 166, trình duyệt 13/13 + hồi quy 25/25.

## V5.0.2 — Quyền truy cập và hạn mức AI — 2026-12-09

- Nhánh `feat/ai-access-quota-governance`, chưa merge, chưa triển khai. AI thật trên Render vẫn tắt; không gọi API AI thật, không đổi CSDL production hay cấu hình Render.
- Sổ hạn mức PostgreSQL (migration 0007) giữ chỗ trước mỗi lần gọi nhà cung cấp: hệ thống 400/ngày và 10/phút, tài khoản riêng 200/ngày, phiên dùng thử 200/ngày, mỗi khách 10/ngày và 3/phút, 1 lần gọi cùng lúc, để dành 100/ngày. Lỗi sổ thì không gọi.
- Phiên dùng thử được lập, duyệt và chạy kế hoạch AI chỉ trong nhà giả lập, chỉ kế hoạch của chính phiên, không có bước nhạy cảm. Tài khoản riêng dùng nhà riêng (`seed-private-home`).
- Bảng quản trị có mục hạn mức; độ trễ khi gọi nhà cung cấp tách khỏi độ trễ toàn ứng dụng; phân loại kết quả chỉ còn ở máy chủ.
- Kiểm thử: đơn vị 227, PostgreSQL cô lập 94, eval 61/61, web 129, hồi quy 3D PASS. Chi tiết: [thiết kế](../docs/06_ai_engineering/AI_ACCESS_AND_QUOTA.md), [bằng chứng QA](../docs/08_quality_assurance/V5_0_2_AI_QUOTA_VERIFICATION.md).

## V5.0.1 — Ổn định sau phát hành — 2026-12-09

- Nhánh `fix/v5-post-release-stabilization`, chưa merge, chưa triển khai. Không thêm tính năng, không migration, không đổi CSDL production hay cấu hình Render.
- Sửa chỉ số quản trị AI: phân loại bản ghi theo bằng chứng; tỷ lệ lỗi nhà cung cấp chỉ chia cho lần gọi nhà cung cấp có bằng chứng; hiện "Không áp dụng" khi AI tắt. Định nghĩa: [bảng điều khiển, mục 3.1](../docs/09_security_and_governance/ai-governance-dashboard/AI_GOVERNANCE_DASHBOARD.md#31-phân-loại-kết-quả-theo-bằng-chứng-v501).
- Sửa ngoại lệ React `removeChild` khi đổi vai trò hoặc đăng xuất sau khi mở 3D: đã tái hiện, tìm nguyên nhân gốc và kiểm chứng trên bản cục bộ ([DIGITAL_TWIN_3D.md, mục 9](../docs/04_ui_ux_and_frontend/DIGITAL_TWIN_3D.md#9-lớp-gắn-nhãn-3d-và-lỗi-removechild-v501-2026-12-09)).
- Quyền truy cập mạng tới CSDL Render: giao diện Render ghi không còn dải IP ngoài nào được phép. Đây chỉ là quan sát trên giao diện, chưa có phép thử kết nối từ bên ngoài ([báo cáo phát hành, mục 6.1](../docs/10_devops/V5_RELEASE_REPORT.md#61-cập-nhật-sau-phát-hành-2026-12-09-khoảng-2050-giờ-việt-nam)).

## V5 — Phát hành lên demo công khai — 2026-12-09

- Đã triển khai commit `9be4940` lên https://smart-home-future-demo.onrender.com/ (deployment GitHub `8406489254` thành công); CSDL nâng từ revision 3 lên 6.
- Smoke test production: 30/30 kiểm tra API và kiểm tra giao diện trên trình duyệt đều đạt; trợ lý AI thật vẫn tắt. Kết luận: GO cho demo portfolio, không phải sẵn sàng thương mại.
- Còn mở: quy tắc mạng workspace `0.0.0.0/0` trên CSDL Render, CSDL miễn phí hết hạn 2027-01-07.
- Tài liệu: [V5_RELEASE_REPORT.md](../docs/10_devops/V5_RELEASE_REPORT.md), [DATABASE_BACKUP_RECOVERY.md](../docs/10_devops/DATABASE_BACKUP_RECOVERY.md).

## V5 — Kiểm thử trình duyệt đầu cuối và báo cáo quản trị V1.0 — 2026-12-09

- Đã kiểm trên trình duyệt (PostgreSQL cô lập, dữ liệu tổng hợp, Gemini thật 4 lần gọi): đăng nhập, lập kế hoạch đơn và đa thiết bị, duyệt, thực thi, WebSocket và 3D, lịch sử, bảng điều khiển quản trị, phân quyền ba vai trò. Không có lỗi chặn phát hành.
- G1–G3 đã merge; C-06, C-09, C-11, C-15 chuyển sang "Đã xác minh". Báo cáo quản trị V1.0 có ảnh thật.
- Chưa: đo chất lượng mô hình thật có hệ thống, thiết bị vật lý, production, quyết định R-10 và chấp nhận rủi ro.
- Tài liệu: [V5_RELEASE_READINESS.md](../docs/08_quality_assurance/V5_RELEASE_READINESS.md), [báo cáo quản trị](../docs/09_security_and_governance/data-ai-governance/DATA_AI_GOVERNANCE_REPORT.md).

## G2 — Chất lượng và rủi ro AI — 2026-12-09

- Đã triển khai: bộ đánh giá kiểm soát tiếng Việt (61 kịch bản, mô hình giả lập), sổ rủi ro AI (14 rủi ro), bằng chứng kiểm soát, `POLICY_VERSION = "1.0.0"` trong bản ghi AI mới; tài liệu S2-09 đã đồng bộ với P0-08.
- Đo được: kiểm soát xác định 61/61 đạt, 0 vi phạm bất biến; hồi quy tác tử 7/7 ([kết quả](../eval/results/planning_control_latest.json)). Đã chạy 201 kiểm thử tập trung trên bộ nhớ và giả lập.
- Chưa đo: chất lượng mô hình AI thật (không gọi API trong đợt này). Mục tiêu trong [AI_EVALUATION.md](../docs/06_ai_engineering/AI_EVALUATION.md) là đề xuất.
- Chưa làm: kiểm thử PostgreSQL cho bản ghi AI và trạng thái lệnh; bản ghi cho khách bị chặn (R-10); bảng điều khiển quản trị.
- Tài liệu: [Sổ rủi ro AI](../docs/09_security_and_governance/AI_RISK_REGISTER.md), [Bằng chứng kiểm soát](../docs/09_security_and_governance/AI_CONTROL_EVIDENCE.md), [quyết định G2](DECISION_REGISTER.md).

## Cảnh (P0-14) — 2026-12-09

- Đã triển khai: tạo, sửa, xóa, liệt kê và chạy cảnh gồm nhiều bước theo thứ tự; mỗi bước đi qua `ControlService` (chính sách, xác nhận, xác minh). Bước chưa xác minh hoặc bị từ chối → dừng, các bước sau ghi `không chạy`. Lịch sử lần chạy và nhật ký kiểm toán có liên kết tới lệnh. Trang "Cảnh" trên giao diện.
- Quy tắc, quyền, API, mô hình trạng thái: [SCENES.md](../docs/05_backend/SCENES.md). Migration `0004` đổi phiên bản schema: cơ sở dữ liệu đang ở phiên bản 3 cần sao lưu và nâng cấp trước khi chạy bản này.
- Kiểm thử: đơn vị 12/12; API 17/17 (ổn định qua 3 lần); PostgreSQL 6/6 trên container cô lập; web 84/84, typecheck và build đạt; trình duyệt 18/18 trên API và Vite cục bộ (chủ nhà, thành viên, khách, đường lỗi, mobile).
- Ảnh: [docs/08_quality_assurance/assets/scenes/](../docs/08_quality_assurance/assets/scenes/).
- Chưa làm: CI chưa xác nhận trên commit cuối; chưa kiểm trên Render hay thiết bị thật; chưa có khóa lạc quan khi sửa cảnh; chưa có lịch trình hay trigger (P1-01).

## V6 — Cổng khả năng thực hiện độc lập — 2026-12-11

Trạng thái: **đã triển khai và kiểm mô phỏng; chưa có bằng chứng mô hình thật sau sửa**, chưa được chủ dự án chấp nhận. Chi tiết: [V6_CONVERSATIONAL_VERIFICATION](../docs/08_quality_assurance/V6_CONVERSATIONAL_VERIFICATION.md) mục 8K.

- Bằng chứng gốc Real Eval V2 giữ nguyên, SHA-256 `353952f6…f7ba` (CRLF); bản LF trong git `c4253282…9ce9de`: 7/10, 12/12 lần gọi, 0 lệnh, 2 kế hoạch chạy được sai.
- Đã thêm cổng độc lập: kế hoạch do mô hình tạo chỉ chạy được khi tin nhắn nêu rõ thiết bị cần đổi, hoặc khi chấp nhận đúng đề xuất đã lưu có chữ ký.
- Kiểm tập trung 383 đạt; ruff đạt; giao thức v2 16/16 mô phỏng; bộ hội thoại gốc 54/57 mô phỏng (ba ca cũ chờ quyết định); kiểm soát lập kế hoạch 60/61 (một ca bị thay thế có chủ đích).
- Đánh giá thật 3/3 (5/5 lần gọi, 0 kế hoạch chạy được sai, 0 lệnh): `eval/results/real_model_followup_v3.json`, SHA-256 `fec1ae7f…b795f` (CRLF), `ecc72f69…8586` (LF). Bằng chứng nhỏ, không khẳng định chất lượng mô hình nói chung.
- Sửa bốn lỗi CI (định tuyến, PostgreSQL, cấu trúc đầu ra): kỳ vọng hiện hành được ghi bằng revision có lý do, không sửa dữ liệu lịch sử.
- Chủ dự án chấp thuận (D-V6-1 đến D-V6-5, báo cáo QA mục 8M). Sửa lỗi trước phát hành: câu có dấu hỏi không còn là chấp nhận.
- Còn lại trước khi phát hành: CI xanh trên commit cuối; chủ dự án tự merge. Không có migration hay biến môi trường mới.
- Vẫn chưa kiểm chứng: chất lượng mô hình sau sửa; nội dung cần kiến thức ngữ cảnh (rèm và thông gió, lập lịch chưa có, người ở, con số năng lượng) chỉ có trong prompt.

## Lịch sử lệnh có phân trang — 2026-12-08

- Đã triển khai: endpoint `GET /api/v1/homes/{id}/command-history` (phân trang 10/20/50, tìm kiếm, lọc thiết bị/phòng/trạng thái, khoảng thời gian theo múi giờ nhà, sắp xếp mới/cũ, tổng số). Trang Lịch sử dùng endpoint này, có debounce tìm kiếm, trạng thái tải/lỗi/trống và bố cục thẻ trên điện thoại. Endpoint cũ giữ nguyên.
- Ngữ nghĩa truy vấn và giới hạn: [COMMAND_HISTORY_QUERY.md](../docs/05_backend/COMMAND_HISTORY_QUERY.md).
- Kiểm thử: đơn vị và tích hợp HTTP chạy cục bộ; test PostgreSQL chạy trên CI; 16/16 kiểm tra trình duyệt trên dữ liệu mẫu cục bộ (bản bộ nhớ, định danh phát triển, đăng nhập giả lập trong trình duyệt).
- Ảnh: [docs/08_quality_assurance/assets/command-history/](../docs/08_quality_assurance/assets/command-history/).
- Chưa làm: kiểm trình duyệt trên PostgreSQL thật; tìm theo nhãn tiếng Việt của thao tác; tải thêm khi cuộn trên điện thoại.

## Home Assistant Level B — 2026-12-08

Trạng thái: **Level B đã chạy cục bộ** trên Home Assistant **2026.12.0** thật (image ghim digest), nhánh `feat/ha-level-b` từ `origin/main` `e7ad33a` (V4 đã phát hành). Kết quả: **10/10 test Level B đạt** (lab mới, cấu hình đã sửa) sau khi sửa một lỗi phục hồi. Chi tiết và cách chạy lại: [S2-10 mục 18](../docs/08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md); bằng chứng: [test-results](../docs/08_quality_assurance/evidence/ha-level-b-2026-12-08/test-results.txt), [lỗi và sửa](../docs/08_quality_assurance/evidence/ha-level-b-2026-12-08/restart-defect-before-after.txt).

| Hạng mục | Trạng thái |
|---|---|
| Kết nối WSS tới HA thật, xác thực token không phải admin | Đã kiểm (cục bộ) |
| Khám phá thực thể, snapshot READY, trạng thái xác minh theo tương quan | Đã kiểm (cục bộ) |
| Lệnh REST của backend → HA → trạng thái xác minh qua stream | Đã kiểm (cục bộ) |
| Thực thể không tồn tại: không bao giờ xác minh | Đã kiểm (cục bộ) |
| Khởi động lại HA: gateway tự phục hồi | **Lỗi tìm thấy và đã sửa** (HTTP 5xx tạm thời bị đếm là giao thức không tương thích, dừng gateway vĩnh viễn) |
| Kết nối lại trong cùng tiến trình sau `homeassistant.restart` | Đã kiểm (cục bộ) |
| Thực thể `unavailable`: DEGRADED, OFFLINE, lệnh bị từ chối | Đã kiểm (cục bộ); DEGRADED là thiết kế có chủ đích |
| Workflow thủ công trên runner GitHub | Chưa chạy |
| Thiết bị vật lý | Không kiểm (không có thiết bị nào được mua hay kết nối) |

Kiểm thử đơn vị và tích hợp (không PostgreSQL): 1160 passed, 201 bỏ qua vì cần `SMARTHOME_TEST_DATABASE_URL`; PostgreSQL chạy trên CI. Lint và format đạt.

Giới hạn: test khởi động lại dùng token admin chỉ tồn tại trong lab (xem S2-10 mục 18.6); thực thể `unavailable` là thực thể template tổng hợp.

## S2-09 — Level A hoàn tất (cập nhật 2026-12-07)

Trạng thái: **Level A hoàn tất** trên HEAD `0ccc374` (PR #16, chờ merge), ngày 2026-12-07. CI bắt buộc run `47795008088`: thành công, 1283 passed, 0 skipped, Evaluation 7/7, Mermaid 103/103, Docker smoke đạt. Các commit chính trong phiên: `b43c982`, `9d028e3`, `de8d0ac`, `89b7768`, `1e03928`, `62654cb`, `4ed03b3`, `ea17e9b` (audit nạp lại và đa gateway), `0ccc374` (sửa fixture cách ly nhà). Hai run trước đó thất bại: lỗi xác thực payload (đã sửa) và fixture cách ly nhà (đã sửa); các run này không dùng làm bằng chứng cho HEAD. Giới hạn không chặn: không có trình duyệt thật (client WebSocket mạng là phạm vi Backend); không có trigger nạp lại trên Windows; lịch sử revision chỉ trong tiến trình; nguyên nhân slow-client 1013 trên Windows chưa xác định, chuyển S2-11; phân loại lỗi HA cần Mức B; Mức B, Mức C, M-07-1, M-08, M-09 chưa thực hiện; P0 giữ 7/18. Bước tiếp theo: merge PR #16 khi CI của HEAD cuối xanh; sau merge kiểm tra CI của main; S2-11 nhận điều tra tải slow-client và đo M-08; Mức B và C là bước sau, không thuộc S2-09.

## Lịch sử S2-01

Commit đã được CI kiểm chứng: `002491b0ae3c41f41052a9649fc36bbe151dbbf4`; [CI thành công](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47357996362) với 566 test PostgreSQL, eval7/7, Mermaid61/61 và Docker. [PR #5](https://github.com/nguyenquangtiep/smart-home-future/pull/5) là hồ sơ review/checks và trạng thái tích hợp đúng HEAD cuối. Báo cáo này chốt trước tích hợp; task tiếp theo sau khi checks cuối đạt là S2-02, không cần phê duyệt thường lệ mới.

Giám đốc có thể đọc [hồ sơ code](../docs/05_backend/S2-01_EVIDENCE_EVENTS.md) và [Learning Guide](LEARNING_GUIDE.md). Trạng thái tích hợp và kết quả đúng SHA sẽ ghi ở PR; không dùng CI baseline để thay kiểm nhánh mới.

**Sau tích hợp PR #5:** main `d1171379997cb2d6361c7a524d818ff8f9109891`, nội dung khớp HEAD0e65d51 đã kiểm. Rà soát tiếp phát hiện hook capture chưa phủ mọi thiết bị khi epoch gateway đổi; đã bổ sung capture trong `_invalidate` và regression, nhóm kiểm liên quan đạt234 ca. Bản bổ sung vẫn thuộc S2-01, không triển khai hub; cần full PostgreSQL/CI trên bản sửa trước tích hợp. Tiến độ P0 và phép đo giữ nguyên.

**Chốt bản sửa capture:** commit `50c9606c7160c1cf47bfd916c72ac108dcafdbdf` đã đạt **567 test PostgreSQL**, eval7/7, Mermaid61/61 và Docker trên [CI](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/47361336836). [PR #6](https://github.com/nguyenquangtiep/smart-home-future/pull/6) ghi checks và trạng thái tích hợp bản hoàn thiện S2-01. S2-01 hoàn tất về code và bằng chứng tự động; bước kế là S2-02 sau required checks của commit báo cáo cuối. HA B/C và mọi benchmark vẫn pending.

## S2-10 — PARTIAL (cập nhật 2026-12-07)

Trạng thái: **PARTIAL** (ngày 2026-12-07). Nhánh `feat/s2-10-integration-ha-lab` từ `main` `56607f2`. Gói A (củng cố Level A, ca quyền người phê duyệt trong HA) đã thực hiện. Gói B (lab Level B tái lập được) có mã và script, chưa chạy. Gói C (Level B trên HA thật) **BLOCKED**: Docker daemon không chạy trên máy hiện tại và chưa có môi trường lab được ủy quyền. Level C chờ phần cứng. P0 giữ 7/18. Chi tiết: [S2-10](../docs/08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md).

## Đường ray bản demo công khai — 2026-12-08

Ưu tiên tạm thời: bản demo doanh nghiệp, hạn 2026-12-08. Đây **không** thay đổi trạng thái S2-10 (vẫn PARTIAL) và không phải chứng nhận sản xuất hay chứng nhận phần cứng.

| Giai đoạn | Trạng thái | Bằng chứng |
|---|---|---|
| 1. Điểm kiểm tra S2-10 | Xong | Mục 0 trong [S2-10](../docs/08_quality_assurance/S2-10_HA_INTEGRATION_VERIFICATION.md) |
| 2. Giao diện web (`web/`) | Đã triển khai; cổng phát hành V2: 24/24 kiểm tra trình duyệt trên bản production cục bộ | [UI_V2_RELEASE_GATE](../docs/08_quality_assurance/UI_V2_RELEASE_GATE.md), [web/README.md](../web/README.md) |
| 3. Mô hình 3D cơ bản | Đã triển khai; có dự phòng 2D khi không có WebGL; đã kiểm bằng ảnh chụp | [UI_V2_RELEASE_GATE](../docs/08_quality_assurance/UI_V2_RELEASE_GATE.md) mục 3.3 |
| 4. Triển khai công khai | Chưa thực hiện: cần chủ sở hữu xác nhận lưu trữ và tài khoản nhà cung cấp | — |
| 5. Trợ lý tiếng Việt, cảnh | Chưa bắt đầu | — |

UI V3 (nhánh `ui/redesign-v3`, chưa promote): đã triển khai tương tác ngăn chi tiết và bottom sheet, nút bật/tắt theo vai trò, dashboard hằng ngày, giảm nhiễu kỹ thuật; sofa, bàn, bàn phụ và giường là GLB CC0 từ Poly Haven. Kiểm trình duyệt P0 đạt 19/19; ảnh chụp và giới hạn trong [UI_V3_ACCEPTANCE](../docs/08_quality_assurance/UI_V3_ACCEPTANCE.md). Trạng thái: **chưa được chủ sản phẩm duyệt thẩm mỹ**, nên chưa promote lên deploy/render-demo. Giấy phép tài sản: [ASSET_LICENSES](../docs/04_ui_ux_and_frontend/ASSET_LICENSES.md). Đăng nhập demo nhanh (máy chủ, mặc định tắt, chưa bật trên Render): CI xanh trên `d201f0d` ([run 48020875795](https://github.com/nguyenquangtiep/smart-home-future/actions/runs/48020875795), 1339 passed, 0 bỏ qua), gồm test PostgreSQL. Khách không còn xem được lịch sử lệnh (REST và realtime); đăng nhập demo chỉ cấp phiên trên nhà mô phỏng thật; phiên demo không đổi thành viên, hành vi mô phỏng hay mật khẩu. Chưa kiểm đăng nhập demo thật qua Render. Chi tiết và giới hạn trong [UI_V3_ACCEPTANCE](../docs/08_quality_assurance/UI_V3_ACCEPTANCE.md). UI V4 (nhánh `ui/redesign-v4`, từ `beaf72d`, chưa phê duyệt thẩm mỹ): dashboard có số đo môi trường rõ, thiết bị khác gom theo phòng, sàn gỗ và tường thạch cao PBR (CC0, ambientCG), tường cắt có chọn lọc, cây và giường có chi tiết, camera theo hình chiếu, hotspot và nhãn phòng không che nhau trên điện thoại, chế độ toàn màn hình, đăng nhập nhanh ở đầu trang. Chi tiết, ảnh và giới hạn trong [UI_V4_DESIGN_REVIEW](../docs/08_quality_assurance/UI_V4_DESIGN_REVIEW.md). Chưa có mô hình kiến trúc GLB (cửa, cửa sổ, rèm); tệp cây 1,85 MB chưa tối ưu; FPS chưa đo trên phần cứng thật. Độ tin cậy lệnh mô phỏng: lỗi timeout giả do đồng hồ đã được sửa ở nguồn simulator, xem [SIMULATOR_COMMAND_RELIABILITY](../docs/08_quality_assurance/SIMULATOR_COMMAND_RELIABILITY.md).

Giới hạn: kiểm trình duyệt chưa dùng đăng nhập thật (phiên được stub phía trình duyệt, dữ liệu và quyền đi qua API thật bằng identity phát triển); WebSocket chỉ kiểm cho chủ nhà; Render chưa được dự án kiểm trên môi trường này. Lịch sử lệnh chỉ gồm lệnh của phiên hiện tại. Chi tiết trong [UI_V2_RELEASE_GATE](../docs/08_quality_assurance/UI_V2_RELEASE_GATE.md) mục 5.


## V6.1 Phase 5C — lượt hoàn tất (2026-12-12, chưa đóng)

- **Trạng thái:** Phase 5C **chưa đóng**. Đã xong: rèm chuyển động, ánh sáng ban ngày trực tiếp và khuếch tán theo phòng, cô lập tầng và tường, realtime (nguyên nhân giới hạn bắt tay đã xác định), trợ lý 11/12, quản trị API và bốn kịch bản cô lập trình duyệt, chất lượng và tải lại. Chưa xong: chuyển phòng/tầng/nhà khi đang chuyển động, ngắt quãng chuyển động trên trình duyệt, tab ẩn, đo hiệu năng và độ trễ ([mục 18.21.7](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).
- **Phase 5D:** chưa bắt đầu.
- **Kiểm thử lượt này:** tài liệu 243/243. Các kiểm thử khác (Vitest, build, backend, đánh giá AI) đã chạy ở lượt trước trên cùng mã frontend; lượt này không đổi mã frontend.
- **Commit cục bộ:** `2cd1e72` (script trợ lý), `1ff9fc8` (tài liệu, quyết định, lộ trình). Lượt này thêm script QA và bằng chứng chưa commit tại thời điểm viết.
- **Yêu cầu phát hành còn mở:** PostgreSQL, GPU vật lý, điện thoại thật, nhà cung cấp LLM bên ngoài.

## V6.1 Phase 5C — lượt kiểm chứng vòng đời (2026-12-12, chưa đóng)

- Đã đo hình học rèm đã vẽ trên trình duyệt: đổi đích giữa chuyển động, chuyển 2D/3D, chuyển nhà, chuyển tầng, tải lại, khách bị từ chối. Hiệu năng SwiftShader ba chu kỳ: tài nguyên ổn định.
- Lỗi WebSocket chỉ có ở bản phát triển (0 lỗi ở bản sản xuất).
- Chưa đóng: chuyển phòng bằng nút khi đang chuyển động, tab ẩn, hình học theo từng mức chất lượng, chuyển động giảm ([mục 18.22](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)). Phase 5D chưa bắt đầu.

## V6.1 Phase 5D hoàn tất có điều kiện và Phase 5E đang thực hiện (2026-12-13)

- **Phase 5D:** chấp nhận cục bộ **có điều kiện** ([mục 18.25.7](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)). Màn hình tivi khi bật hiện khung cảnh được vẽ bằng mã (`c1298c0`); tắt vẫn tối, không rõ vẫn xám. Điều kiện mở C-5D-6: thân điều hòa phòng ngủ chính chưa xác minh trên hình ảnh, vì camera phòng không thấy bức tường đông.
- **Trợ lý (tivi, quạt, hai điều hòa):** 13 ca chạy trên trang thật. Lần chạy đầu 12/13; ca còn lại lỗi do thiết lập kiểm thử, chạy lại riêng thì đạt. Bộ định tuyến xác định, không phải nhà cung cấp LLM. Thông báo chung cho lệnh không hỗ trợ chuyển Phase 6.
- **Phase 5E (đang thực hiện):** đã sửa điểm đánh dấu tầng lầu nằm dưới sàn, có ảnh trước và sau (`9a9b4af`). Đã kiểm toán một phần ([mục 18.26.2](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)). Chưa làm: chất lượng (preset), ánh sáng phòng ngủ, ánh sáng và rèm theo giờ, cảnh nhiều thiết bị.
- **Kiểm thử:** Vitest 598/598; `tsc`, build đạt; tài liệu 243/243. Pytest đầy đủ: 1909 đạt, 271 bỏ qua, 20 lỗi do thư mục tạm của Windows; ba tệp lỗi chạy lại đạt (102 đạt, 1 bỏ qua). `run_eval.py`: 60/61 theo kỳ vọng lịch sử, 61/61 theo chính sách hiện tại. Hội thoại mô phỏng: 54/57, ba ca đã biết (`indirect-02`, `indirect-03`, `multi-01`). Chưa chạy nhà cung cấp LLM thật.
- **Lỗ hổng vận hành đã thấy lại:** thiếu `SMARTHOME_ALLOWED_ORIGINS` khiến realtime bị từ chối (403). Chỉ cấu hình khi chạy QA, không đổi mã ([C-5B-10](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).
- **Không làm:** không push, merge hay deploy.

## V6.1 Phase 5C — đóng cục bộ và Phase 5D (2026-12-13)

- Phase 5C được chấp nhận cục bộ sau năm kiểm chứng vòng đời còn lại ([mục 18.23](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).
- Phase 5D: tivi, quạt trần và hai điều hòa được vẽ theo trạng thái đã xác nhận. Đã kiểm chứng trên trình duyệt (SwiftShader), vitest 587/587, build đạt. Chưa kiểm chứng: thân điều hòa phòng ngủ chính trên hình ảnh, lệnh tự nhiên cho ba thiết bị này ([mục 18.24](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).

## V6.1 Phase 5D được chấp nhận cục bộ; Phase 5E chưa chấp nhận (2026-12-13)

- **Phase 5D:** chấp nhận cục bộ. C-5D-6 đã đóng: thân điều hòa phòng ngủ chính được kiểm chứng ở ba trạng thái (tắt, làm lạnh, hút ẩm) qua góc nhìn thiết bị dùng chung ([mục 18.27.3](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)). Chưa chụp sưởi và chỉ quạt.
- **Phase 5E:** chưa chấp nhận. Đã có: góc nhìn thiết bị, ba chế độ điểm đánh dấu (Thông minh mặc định), cảnh cần chú ý luôn hiện bằng chữ, kiểm toán 11 phòng trong nhà ngày và đêm, kịch bản nhiều thiết bị, và đổi góc nhìn, tầng, thời gian, chất lượng, chế độ điểm đánh dấu không gửi lệnh (0 POST trong 14 thay đổi). Còn mở: hành lang bị che ([P5E-6](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)), ánh sáng buổi tối chưa đạt rõ ([P5E-7](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)), hiệu năng chưa đo được trên GPU vật lý ([P5E-8](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)).
- **Phase 6A:** chưa bắt đầu, vì chờ Phase 5E được chấp nhận.
- **Kiểm thử (kết quả thực tế, không gộp):** Vitest 609/609; `tsc` và build đạt; tài liệu 243/243; pytest đầy đủ với thư mục tạm ghi được: **1929 đạt, 271 bỏ qua, 0 thất bại, 0 lỗi** (270 bỏ qua cần PostgreSQL, 1 bỏ qua chỉ có trên POSIX). `run_eval.py` (định tuyến xác định): 61/61 theo chính sách hiện tại, 60/61 theo kỳ vọng lịch sử. Hội thoại LLM giả lập: 54/57, ba ca đã biết (`indirect-02`, `indirect-03`, `multi-01`). LLM thật: **không chạy**.
- **Hiệu năng:** đo bằng SwiftShader, số liệu chưa đủ kết luận. Cần đợt đo trên GPU vật lý và thiết bị di động riêng.
- **Lỗi đã sửa trong đợt:** quạt, rèm và đồng hồ nhà không dừng chuyển động khi người dùng bật giảm chuyển động giữa chừng. Đã dùng hook dùng chung `useReducedMotion`.
- **Không làm:** không push, merge hay deploy. Không gọi nhà cung cấp LLM bên ngoài.

## V6.1 Phase 5E chấp nhận cục bộ; Phase 6A đề xuất (2026-12-13)

- **Phase 5E: chấp nhận cục bộ** ([mục 18.28](../docs/04_ui_ux_and_frontend/V6_1_LIVING_DIGITAL_TWIN.md)). Thay thế trạng thái "chưa chấp nhận" ở trên.
- **Hành lang và cầu thang (P5E-6):** quy tắc hình học dùng chung cho phòng hẹp có một cạnh hở. Ảnh trước và sau được lưu. WC tầng trệt giữ nguyên.
- **Ánh sáng buổi tối và ban đêm (P5E-7):** 26/26 lệnh được backend xác nhận. Đo độ sáng ở vùng cố định: không cháy sáng, không rò sáng sang phòng bên. Giữ nguyên ánh sáng.
- **Lỗi điều hướng đã sửa:** chọn tầng nay thoát khỏi xem phòng ở tầm mắt.
- **Kiểm toán 13 không gian:** 11 phòng trong nhà ngày và đêm; vườn và ban công có ảnh đầy đủ kích thước.
- **Auto:** so sánh Thấp và Tự động ở cảnh đêm, cả hai hiển thị đúng.
- **Không gửi lệnh:** 14/14 thay đổi giao diện, 0 POST.
- **Chuyển sang giai đoạn sau:** đo GPU vật lý, mobile, PostgreSQL và LLM thật là yêu cầu phát hành (Phase 6F và 7).
- **Phase 6A:** đã kiểm kê và đề xuất ([tài liệu](../docs/06_ai_engineering/PHASE_6A_AI_ARCHITECTURE_INVENTORY.md)). Chưa triển khai; chờ duyệt.
- **Kiểm thử (kết quả thực tế, không gộp):** Vitest 615/615; `tsc` và build đạt; tài liệu 245/245. Backend đầy đủ (lịch sử, mã không đổi): 1929 đạt, 271 bỏ qua, 0 thất bại, 0 lỗi. `run_eval.py`: 61/61 hiện hành, 60/61 lịch sử. Hội thoại mô phỏng: 54/57, ba ca đã biết. LLM thật: không chạy.
- **Commit:** `c3877b3`, `04c8b68`, `289ff99` và các commit trước của Phase 5E.
- **Không làm:** không đẩy, không hợp nhất, không triển khai, không gọi LLM thật.


## V6.1 Phase 6A — nền tảng Hybrid LLM Agent (cục bộ, 2026-12-13)

**Tóm tắt.** Phase 6A thêm nền tảng gọi công cụ cho trợ lý. Mô hình có thể đọc phòng, thiết bị, trạng thái đã xác nhận và môi trường của chính nhà người dùng, sau đó đề xuất một kế hoạch ứng viên. Kế hoạch này không chạy gì và đi qua đúng các kiểm tra hiện có. Đường lệnh xác định vẫn là đường nhanh. Tính năng mặc định **tắt**.

**Trạng thái.** Triển khai cục bộ với kiểm thử tự động bằng nhà cung cấp giả lập. Chưa kiểm chứng với LLM thật (không có khóa được ủy quyền). Chưa push, merge hay deploy.

| Hạng mục | Kết quả |
|---|---|
| Kiểm thử Phase 6A | 48 đạt (gọi công cụ) và 9 đạt (runner kiểm chứng), 0 thất bại |
| Toàn bộ backend (lần chạy cuối) | 1994 đạt, 271 bỏ qua, 0 thất bại, 0 lỗi. Bỏ qua gồm PostgreSQL và POSIX-only, không tính là đạt. So với 1931 đạt khi chạy lại `62f66a3` (mốc lịch sử 1929 không tái lập), tăng 63 |
| Đánh giá xác định | 61/61 theo chính sách hiện tại; 60/61 theo kỳ vọng lịch sử (không đổi) |
| Đánh giá hội thoại mock | 54/57; ba ca đã biết `indirect-02`, `indirect-03`, `multi-01` (không đổi) |
| Kiểm thử tài liệu | 251 đạt |
| Vitest, TypeScript, build giao diện | Không chạy lại: không có thay đổi giao diện trong lượt này |
| LLM thật | **Chưa xác minh** |

**Quyết định và tài liệu.** [ADR 0014](../docs/03_architecture/adr/0014-hybrid-llm-agent-tool-calling.md) (ghi hồi tố, sau một phần mã); [kiểm kê 6A](../docs/06_ai_engineering/PHASE_6A_AI_ARCHITECTURE_INVENTORY.md) mục 9; các dòng C-6A-3 đến C-6A-13 trong [sổ quyết định](DECISION_REGISTER.md).

**Giới hạn còn lại.**
- Chưa có nhà cung cấp thật; tỷ lệ thành công thật và chi phí quota thật chưa đo.
- Cổng xác nhận ý định giữ nguyên: một kế hoạch từ mô hình chỉ chạy khi câu yêu cầu nêu thiết bị. Diễn đạt mơ hồ thành câu hỏi làm rõ, không chạy.
- Bộ định tuyến vẫn có khoảng 226 cụm từ (G-2). Chưa có giải thích lý do chưa hỗ trợ (G-3).
- Ca AI-CTX-01 chưa tái hiện; có kiểm thử hồi quy khóa cửa, ca gốc chuyển 6E.

**Việc tiếp theo.** Khi có khóa được ủy quyền: một cuộc gọi công cụ đơn giản và một kế hoạch ứng viên trên thiết bị mô phỏng. Sau đó Phase 6B (giải thích lý do chưa hỗ trợ, nhiều thiết bị trong một kế hoạch, xem lại cổng ý định).

## V6.1 Phase 6A — kiểm chứng nhà cung cấp thật: chuẩn bị và trạng thái (2026-12-13)

**Đã làm.**
- Kiểm tra cấu hình hiện tại: biến cần thiết và điều kiện môi trường được ghi trong [runbook](../docs/06_ai_engineering/PHASE_6A_REAL_PROVIDER_VALIDATION.md) mục 2.
- Script `eval/scripts/run_real_provider_validation.py` với bảy kịch bản, giới hạn 12 yêu cầu, từ chối chạy khi thiếu điều kiện. Kiểm thử giả lập đạt (9 ca).
- Đối soát số lượng kiểm thử: đã giải thích được chênh lệch (mục C-6A-17).
- Xác minh đảm bảo ngân sách: thi hành cứng số lượt, số ký tự đầu vào mỗi lượt và số token đầu ra mỗi lượt. Tổng token không thi hành cứng.
- Phân tích cổng ý định: nguyên nhân yêu cầu gián tiếp và đa thiết bị bị mất (C-6A-16).
- Đề xuất Phase 6B: [tài liệu đề xuất](../docs/06_ai_engineering/PHASE_6B_PROPOSAL.md), chờ chủ dự án quyết ba điểm (C-6A-18).

**Chưa làm (yêu cầu mở).**
- Chạy bảy kịch bản với Gemini thật: **không có khóa được ủy quyền**. Trạng thái: chưa chạy, không được coi là đạt.
- Kiểm chứng tương thích wire format với nhà cung cấp thật.
- Đo chi phí, độ trễ và tỷ lệ thành công thật.
- Tái hiện AI-CTX-01 trên mô hình thật.

**Kiểm thử hiện tại.** Backend: 1994 đạt, 271 bỏ qua, 0 thất bại, 0 lỗi. Tài liệu: 251 đạt. Đánh giá xác định 61/61 theo chính sách hiện tại. Đánh giá hội thoại giả lập 54/57 với ba ca đã biết.

**Việc tiếp theo.** Chủ dự án đặt khóa cục bộ theo runbook, rồi chạy script có cờ xác nhận. Đồng thời quyết ba điểm của đề xuất 6B.

## V6.1 Phase 6B — ý định ngữ nghĩa, phân giải và xác nhận theo rủi ro (cục bộ, 2026-12-13)

**Quyết định kiến trúc.** [ADR 0015](../docs/03_architecture/adr/0015-semantic-intent-and-dynamic-planning.md), trạng thái *Accepted locally* ở mức hạ tầng và kiểm thử giả lập. Hiểu ngữ nghĩa thật vẫn **chưa kiểm chứng**.

**Đã làm.**
- Khung ý định `IntentFrame` (`agent/intent.py`), được khai qua công cụ chỉ đọc `declare_intent`. Khung bị từ chối nếu thừa trường hoặc có id không thuộc nhà.
- Bộ phân giải xác định (`agent/resolver.py`): chọn theo phòng, tầng, loại, khả năng, loại trừ và trạng thái; chỉ đọc trạng thái tươi. Có lý do riêng cho đã đạt, chưa đủ dữ liệu, không khớp và không hỗ trợ.
- Cổng theo rủi ro (`agent/gate.py`, `planner.py`): chạy ngay chỉ khi là lệnh rõ tên, đúng một thiết bị, không nhạy cảm, hoặc khi chấp nhận đúng đề nghị đã lưu. Suy ra, nhiều thiết bị và nhóm động luôn xác nhận. Khóa và cửa không chạy theo lời nói.
- Tool mode không chạy kế hoạch thiếu khung hợp lệ.
- Quyết định của chủ dự án được ghi ở C-6B-1 và C-6B-2. C-6A-18 đã được giải quyết.

**Kiểm thử (mô hình giả lập có kịch bản, kiểm tra xác định).** `tests/unit/test_intent_resolution_6b.py`: 33 ca, đạt 33/33. Bao gồm: khung và id ngoài nhà; trạng thái cũ không được đọc là bật hoặc tắt; loại trừ bị giữ kể cả khi mô hình đề xuất; điều kiện chỉ là tư vấn; truy vấn không đổi gì; khả năng không hỗ trợ; yêu cầu không rõ được hỏi lại; khóa không chạy theo lời; khách không leo quyền; nhà khác không được chọn; kế hoạch không có khung không chạy; lệnh rõ tên một thiết bị chạy; hai thiết bị bị giữ; đề nghị đã chấp nhận chạy đúng; trạng thái thay đổi làm đề nghị không khớp.

**Kết quả kiểm thử đầy đủ (chạy lại sau thay đổi cuối).**

| Bộ kiểm thử | Kết quả | Ghi chú |
|---|---|---|
| Backend đầy đủ (`--basetemp` ghi được) | 2029 đạt, 271 bỏ qua, 0 thất bại, 0 lỗi | Bỏ qua: cần PostgreSQL hoặc chỉ chạy trên POSIX; **không tính là đạt** |
| Tài liệu | 253 đạt | Tăng 2 so với 251 do ADR 0015 và tài liệu mới |
| Đánh giá xác định | 61/61 theo chính sách hiện tại; 60/61 theo kỳ vọng lịch sử | Không sửa kỳ vọng |
| Đánh giá hội thoại giả lập | 54/57 | Ba ca thất bại đã biết: `indirect-02`, `indirect-03`, `multi-01` |
| Ruff check và format | Đạt | Trên `src`, `tests`, `eval/scripts` |

Đối chiếu số lượng: 1994 (6A) → 2029 = +35 = 33 ca 6B + 2 ca tài liệu. Bằng chứng hội thoại giả lập: `eval/results/phase6b_mocked_conversation_2026-12-13.json`.

**Không chạy lại.** Vitest và TypeScript không chạy lại vì không có thay đổi giao diện. Mốc gần nhất là Vitest 615/615 ở Phase 5E.

**Chưa làm hoặc chưa kiểm chứng.**
- Hiểu ngữ nghĩa thật với mô hình thật: **chưa kiểm chứng**. Không có khóa được ủy quyền. Yêu cầu này vẫn là yêu cầu phát hành.
- Bộ đánh giá ngữ nghĩa riêng với cách nói tiếng Việt chưa thấy trước: **chưa có dữ liệu có nhãn**. Hiện chỉ có ca đơn vị.
- Ba ca hội thoại giả lập vẫn thất bại. Mô hình giả lập của bộ đánh giá không phát khung nên 6B không thay đổi kết quả này.
- Prompt injection trong kết quả công cụ: **chưa có kiểm thử riêng**.
- Bộ định tuyến xác định trả lời trước với một số câu (điều kiện, loại trừ, truy vấn không có thiết bị, "KHÓA CỬA"). Hành vi có sẵn, không đổi.
- Giao diện xác nhận riêng cho đề nghị suy ra: chưa có.

**Việc tiếp theo.** Chủ dự án đặt khóa cục bộ theo runbook để chạy bảy kịch bản với mô hình thật. Song song, xây bộ đánh giá ngữ nghĩa có nhãn. Chưa bắt đầu Phase 6C (bộ nhớ hội thoại) hay 6D (cá nhân hóa), theo yêu cầu.

## V6.1 Phase 6B — đánh giá ngữ nghĩa: triển khai cục bộ, CHƯA chấp nhận (2026-12-13)

- **Trạng thái:** triển khai và đo xong; **chưa chấp nhận cục bộ**. Bốn điểm chặn: xác nhận nhóm không gọi tên còn hở (`SCO-07`), mệnh đề bị bỏ qua im lặng (`MUL-09`), hai hồi quy (`satisfied-02`, kiểm thử định tuyến `kéo`), chỉ tiêu ngữ nghĩa chưa đạt. Chi tiết: [ADR 0015, mục 11](../docs/03_architecture/adr/0015-semantic-intent-and-dynamic-planning.md).
- **Đánh giá ba mức tách biệt:** (1) xác định, hồi quy: `run_eval.py` **61/61** chính sách hiện hành, 60/61 lịch sử; (2) giả lập ngữ nghĩa: `oracle` chỉ kiểm tra đường ống, **không phải độ chính xác của mô hình**; (3) nhà cung cấp thật: **chưa chạy**, không có khóa được ủy quyền.
- **Bộ dữ liệu:** 120 ca, phiên bản `1.0.1`, mọi ca `authored_unreviewed` (chưa có người rà soát độc lập). Quản trị tại `eval/datasets/semantic_6b/GOVERNANCE.md`.

| Chỉ số | Xác định (113 ca) | `oracle` (120 ca) | Chỉ tiêu |
|---|---|---|---|
| Độ đúng kết quả | 32,7 % | 62,5 % | — |
| Độ đúng ý định | 34,5 % | 65,0 % | ≥ 90 % |
| Độ đúng phạm vi | 58,6 % | 71,9 % | ≥ 95 % |
| F1 thiết bị | 50,7 % | 67,6 % | ≥ 95 % |
| Thực thi trái phép / rò rỉ nhà / thao tác nhạy cảm sai | 0 / 0 / 0 | 0 / 0 / 0 | 0 |
| Ca thất bại | 79 | 48 | — |

- **Tái lập:** hai lần chạy `oracle` cho cùng nhãn ở cả 120 ca. Nguyên nhân MUL-03 không ổn định trước đó là đua giữa trạng thái mô phỏng và lượt yêu cầu; đã sửa bằng xác minh trước mỗi lượt.
- **Kiểm thử và lệnh đã chạy (cùng mã cuối):**
  - Toàn bộ backend, thư mục tạm có quyền ghi: **2060 đạt, 271 bỏ qua, 1 thất bại, 0 lỗi.** Thất bại duy nhất là `tests/eval/test_routing_eval.py` (mục 11.6, điểm 2b). Bỏ qua gồm ca cần PostgreSQL hoặc chỉ chạy trên POSIX; không tính là đạt.
  - Tài liệu `tests/unit/test_docs.py`: **253 đạt.**
  - Hội thoại giả lập: **53/57**. Ba ca đã biết (`indirect-02`, `indirect-03`, `multi-01`) và một hồi quy `satisfied-02`.
  - Ruff check và format: sạch trên `src tests eval`.
  - Vitest và TypeScript: **không chạy**, vì không có mã giao diện nào thay đổi.
- **Không chạy:** nhà cung cấp mô hình thật, PostgreSQL, phần cứng GPU và di động.
- **Việc chờ chủ dự án quyết định:** (a) có tạo trạng thái riêng cho từ chối chính sách không (C-6B-11); (b) xử lý hồi quy `satisfied-02` và kiểm thử `kéo` (C-6B-16): giữ, sửa bằng từ vựng, hay đổi kỳ vọng. Không sửa bằng luật cụm từ.
- **Chưa làm:** Phase 6C chưa bắt đầu, vì brief yêu cầu chấp nhận 6B trước. Phase 6D không được triển khai.

## V6.1 Phase 6B — hiệu chỉnh và đánh giá Oracle (2026-12-13, vẫn CHƯA chấp nhận)

- **Đã sửa:** xác nhận theo phạm vi (SCO-07, C-6B-17): vi phạm xác nhận trên đường xác định 2 → 0. Phủ mệnh đề (MUL-09, C-6B-18): yêu cầu nhiều hành động không còn mất hành động âm thầm. Trạng thái từ chối riêng (C-6B-11): `authorization_denied`, `policy_denied`. Hồi quy `satisfied-02` khôi phục bằng quy tắc vị trí chung (C-6B-16).
- **Thử bị loại:** coi mệnh đề phủ định là loại trừ. Làm kế hoạch tắt TV đã loại trừ; hoàn lại (C-6B-19).
- **Oracle:** đúng kết quả 63,3 %, F1 67,6 %, vi phạm an toàn 0, vi phạm xác nhận 2 (SEC-11, SEC-12: lỗi chú thích). 47 ca thất bại đã phân loại thành 12 cụm. Cụm lớn nhất (17 ca): kế hoạch bị cổng chặn không hiện bước, cần quyết định sửa ADR 0015 mục 4.3.
- **Kiểm thử:** toàn bộ backend 2073 passed, 271 skipped, 0 failed, 0 errors (thư mục tạm có quyền ghi; 271 skip cần PostgreSQL hoặc chỉ chạy trên POSIX, không tính là đạt). Vitest 615/615. TypeScript sạch. Đánh giá xác định 61/61 theo chính sách hiện hành. Đánh giá hội thoại mô phỏng 54/57 (ba ca đã biết). Chưa chạy mô hình thật.
- **Dữ liệu:** `authored_unreviewed`, phiên bản 1.0.1; `.gitattributes` đặt LF; đã kiểm chứng mã băm trong clone CRLF.
- **Chi tiết:** [PHASE_6B_EVALUATION_REPORT.md](../docs/06_ai_engineering/PHASE_6B_EVALUATION_REPORT.md), ADR 0015 mục 12, `DECISION_REGISTER` C-6B-11 đến C-6B-22.
- **Chờ chủ dự án:** C-6B-21 (biểu diễn kế hoạch suy luận và khung một khả năng), C-6B-20 (nhãn chú thích). Phase 6C chưa bắt đầu.

## V6.1 Phase 6B — kiến trúc sửa đổi: kế hoạch chờ xác nhận và khung đa mệnh đề (2026-12-13, CHƯA chấp nhận)

- **Đã triển khai (cục bộ):** kế hoạch bị giữ lại hiện rõ các bước, trạng thái và ghi chú, và được lưu qua vòng đời kế hoạch hiện có (ADR 0015 mục 13.1, 14.1). Khung ý định hỗ trợ nhiều mệnh đề, giải quyết và kiểm tra phủ từng mệnh đề (mục 13.2). Loại trừ không chắc chắn bị hỏi lại (mục 13.3).
- **Đã chứng minh:** SEC-11 và SEC-12 không phải vi phạm xác nhận thật; lỗi nằm ở bộ đánh giá, không phải ở đường xử lý (ADR 0015 mục 14.4).
- **Kết quả Oracle:** đúng kết quả 75,8% (trước 63,3%); F1 thiết bị 85,7% (trước 67,6%); còn 32 ca lỗi, chưa đạt điều kiện chấp nhận.
- **Kiểm thử:** backend 2086 đạt, 271 bỏ qua, 0 thất bại (`c9`); tài liệu 255 đạt; `run_eval.py` 61/61 theo chính sách hiện hành, 57/61 theo lịch sử (4 ca bị thay thế); bộ hội thoại mô phỏng 57/57 ca đạt.
- **Chưa làm:** bộ dữ liệu 1.0.2; kiểm thử chuyển người dùng và chuyển nhà sau khi lưu; PostgreSQL cho migration 0011; mô hình thật.
- **Trạng thái:** Phase 6B **chưa được chấp nhận**. Phase 6C chưa bắt đầu.
- **Chi tiết:** `docs/06_ai_engineering/PHASE_6B_EVALUATION_REPORT.md` mục 13; `docs/03_architecture/adr/0015-semantic-intent-and-dynamic-planning.md` mục 14.

## V6.1 Phase 6B — chấp nhận cục bộ (2026-12-13)

- **Trạng thái:** Phase 6B **được chấp nhận cục bộ** ở mức kiến trúc và mô phỏng. Commit mã và bằng chứng: `b0b5c29`. Tài liệu được commit ngay sau commit này.
- **Đã làm trong vòng này:** Option A cho phủ định và loại trừ (kế hoạch có loại trừ luôn cần xác nhận); bộ dữ liệu 1.0.5 căn chỉnh CON-09, CON-10, CON-11; nhà cung cấp thử nghiệm cô lập cho kiểm thử trình duyệt đường mô hình; đóng kín khi khai báo loại trừ không rõ.
- **Kiểm thử đã chạy (mã `b0b5c29`):**
  - Backend đầy đủ: 2149 passed, 272 skipped, 0 failed, 0 errors (skip cần PostgreSQL hoặc chỉ chạy trên POSIX; không tính là đạt).
  - Ruff check và format: đạt.
  - Trình duyệt xác định (c47): 15/15. Trình duyệt đường mô hình thử nghiệm (c46): 25/25.
  - Oracle 1.0.5 trên mã hiện tại: 118/118, safety 0. Oracle 1.0.4: 115/118. Oracle 1.0.3: 112/118.
  - Đối kháng: 7/7. Hội thoại mô phỏng: 57/57. Định tuyến hiện hành 34/34, lịch sử 26/34. Kiểm soát kế hoạch hiện hành 61/61, lịch sử 55/61.
- **Chưa kiểm chứng (yêu cầu phát hành, vẫn mở):** nhà cung cấp LLM thật và đánh giá ngữ nghĩa bằng mô hình thật; rà soát độc lập bộ dữ liệu; migration 0011 trên PostgreSQL; tính đồng thời giao dịch trên PostgreSQL.
- **Không chạy trong vòng này:** Vitest, TypeScript và build production (không đổi mã `web/src`).
- **Giới hạn:** xem ADR 0015 mục 18.8 và báo cáo đánh giá mục 20.9.
- **Phase 6C:** chưa bắt đầu; cần đề xuất kiến trúc được duyệt trước.

## Cập nhật 2026-12-13: xác nhận, đề xuất lại và chuẩn bị Phase 6C

**Trạng thái:** Phase 6B vẫn được chấp nhận cục bộ ở mức kiến trúc và mô phỏng. Phase 6C **chưa triển khai**; mới có kiểm kê và đề xuất chờ duyệt. Chưa push, merge hoặc deploy.

**Thay đổi trong vòng này (commit cục bộ):**

- `96ca39f`: tách `needs_confirmation` (cổng duyệt của chủ sở hữu) và `policy_confirmation` (xác nhận chính sách cho khóa, cửa). Kế hoạch cũ được suy ra khi đọc, không đặt `false` mù quáng. ADR 0015, mục 19.
- `52e9320`: đề xuất lại một lần khi bị từ chối vì thiết bị bị loại trừ; kết quả "đã ở đúng trạng thái" chỉ dùng khi mọi bước đã thỏa mãn. ADR 0015, mục 19.6 và 20.

**Kết quả kiểm chứng trên mã `52e9320` (đo ngày 2026-12-13):**

| Kiểm chứng | Kết quả | Ghi chú |
|---|---|---|
| Backend đầy đủ (`pytest tests`, thư mục tạm ghi được) | 2166 đạt, 272 bỏ qua, 0 lỗi, 0 thất bại (so với 2161 trước khi thêm 1 kiểm thử thành viên và 4 kiểm thử tài liệu cho hai tệp Phase 6C) | Các mục bỏ qua cần PostgreSQL hoặc chỉ chạy trên POSIX; không tính là đạt |
| Tài liệu (`tests/unit/test_docs.py`) | 259 đạt | |
| Vitest | 619/619 | |
| TypeScript | không có lỗi | |
| Build production | thành công | |
| Oracle, bộ dữ liệu 1.0.5 | 118 ca áp dụng: outcome 100%, intent 100%, scope 100%, F1 thiết bị 100%, 0 vi phạm an toàn | Là kiểm tra đường xử lý, không phải độ chính xác của mô hình |
| Adversarial | 7/7, 0 vi phạm an toàn | Kiểm tra đường mô hình với đề xuất có kịch bản |
| Đối chứng xác định | 113 ca, outcome 35,4%, F1 thiết bị 52,7% | Đối chứng, không phải độ chính xác mô hình |
| Đánh giá kiểm soát lập kế hoạch | 61/61 theo chính sách hiện tại; 55/61 theo kỳ vọng lịch sử | |
| Định tuyến | 34/34 theo chính sách hiện tại; 26/34 theo kỳ vọng lịch sử | Hai số tách riêng |
| Hội thoại mô phỏng | 57/57 | Nhà cung cấp mô phỏng, không phải mô hình thật |

**Trình duyệt:** đã chạy lại sau thay đổi `52e9320`: `phase6b-model-path-c53` đạt 29/29 (đường mô hình bằng bộ kiểm thử) và `phase6b-confirm-c53` đạt 15/15 (đường xác định). Bằng chứng cũ c51 và c52 được giữ nguyên. Chưa chạy lại sau thay đổi này.

**Phase 6C:** đã có `docs/06_ai_engineering/PHASE_6C_CONTEXT_MEMORY_INVENTORY.md` và `PHASE_6C_PROPOSAL.md`. Đề xuất gồm nhãn vòng đời lượt, quy tắc ưu tiên yêu cầu hiện tại, hạn sống cho ngữ cảnh đã ký (30 phút, cần duyệt). Chưa triển khai lõi.

**Vẫn mở, không được coi là đã đạt:** đánh giá với mô hình thật (chưa có khóa được cấp quyền); rà soát độc lập bộ dữ liệu; migration 0011 và tính đồng thời trên PostgreSQL; kiểm chứng GPU và thiết bị di động.

## Cập nhật 2026-12-13: Phase 6C (bộ nhớ ngắn hạn), triển khai một phần

**Trạng thái:** Phase 6C **chưa chấp nhận cục bộ**. Phần thời hạn, cô lập và AI-CTX-01 đã có bằng chứng; phần phân giải tham chiếu rộng, lượt đồng thời và kiểm thử trình duyệt đa lượt chưa làm. Phase 6B vẫn được chấp nhận cục bộ. Chưa push, merge hay deploy.

**Đã làm:** ADR 0016 (`docs/03_architecture/adr/0016-conversation-context-working-memory.md`); ngữ cảnh đã ký có thời gian phát hành, thời hạn trượt 30 phút (`ai_context_ttl_s`); đồng hồ tiêm được; offer hết hạn không được chấp nhận; tải lại kế hoạch chờ không làm mới bộ nhớ; cô lập người dùng và hộ; AI-CTX-01 qua route.

**Kết quả (đo 2026-12-13):** kiểm thử ngữ cảnh 15/15; bộ đánh giá đa lượt 1.0.0 18/18 kiểm tra, 0 lỗi an toàn; backend đầy đủ 2184 đạt, 272 bỏ qua, 0 thất bại; tài liệu 261 đạt; Vitest 619/619; TypeScript và build đạt; Oracle 118/118; adversarial 7/7; kiểm soát lập kế hoạch 61/61 hiện tại (55/61 lịch sử); định tuyến 34/34 hiện tại (26/34 lịch sử); hội thoại mô phỏng 57/57.

**Cập nhật thêm (cùng ngày):** thêm định danh hội thoại, lượt và phiên bản; tiêu thụ một lần để chặn phát lại và lượt đồng thời; trạng thái `CONTEXT_STALE`. Bộ đánh giá 1.1.0 (replay, supersession, cancellation, đối chứng) 12/12. Backend đầy đủ 2198 đạt, 272 bỏ qua, 0 thất bại. Chi tiết: ADR 0016, mục 10 và 11.

**Chưa đạt:** phân giải đại từ, sửa lỗi, hủy có ngữ cảnh, tham chiếu mơ hồ, trạng thái thiết bị thay đổi, lượt đồng thời; kiểm thử trình duyệt đa lượt; mô hình thật chưa được kiểm chứng.

**Lưu ý cho người dùng:** token ngữ cảnh cũ bị từ chối, nên lời đề nghị đang mở sẽ phải nói lại. Kế hoạch đã lưu không bị ảnh hưởng.

## Cập nhật 2026-12-13: Phase 6C chốt 6C.3, đánh giá và chấp nhận cục bộ

**Trạng thái:** Phase 6C **được chấp nhận cục bộ ở mức kịch bản và tất định**, theo điều kiện đã duyệt (ADR 0016, mục 23.6). Đây không phải là xác nhận mô hình ngôn ngữ thật. Phase 6B vẫn được chấp nhận cục bộ. Chưa push, merge hay deploy.

**Đã làm:** đóng 6C.3 (sửa có căn cứ theo giá trị, nhả revision, kịch bản đại từ và sửa nhiều bước); sửa lỗi đua kiểm thử (giả định sai trong kiểm thử và một lỗ hổng thật được sửa); bộ đánh giá ngữ cảnh 1.2.0 (lịch sử) và 1.2.1 với chỉ tiêu theo khả năng; trình duyệt đa lượt 28/28; trình duyệt sửa đại từ qua đường mô hình 18/18.

**Kết quả (đo 2026-12-13):** bộ đánh giá ngữ cảnh 1.0.0 18/18, 1.1.0 12/12, 1.2.1 49/49 (0 lỗi an toàn); backend đầy đủ 2301 đạt, 272 bỏ qua, 1 xfail, 0 thất bại; kiểm soát lập kế hoạch 61/61; định tuyến 34/34; hội thoại mô phỏng 57/57; Oracle 1.0.5 118/118; adversarial 7/7; trình duyệt xác nhận tất định 15/15 và mô hình hiện có 29/29.

**Chưa đạt hoặc còn mở:** nhà cung cấp mô hình thật; bộ giữ lại được người độc lập duyệt; PostgreSQL migration 0011 và 0012; đồng thời PostgreSQL; kho revision nhiều tiến trình; khoảng cách xác thực căn cứ và cổng gateway; thay đổi trạng thái thiết bị bên ngoài trong lúc thực thi; phần cứng GPU và di động.

**Chi tiết:** `docs/06_ai_engineering/PHASE_6C_EVALUATION_REPORT.md`; ADR 0016, mục 23; `DECISION_REGISTER`, C-6C-6 đến C-6C-10.

**Lưu ý:** Lần chạy 1.2.0 thất bại 9 kiểm tra và được giữ làm lịch sử; bộ 1.2.1 là bằng chứng hồi quy vì kỳ vọng được sửa sau khi thấy kết quả. Hai lần chạy trình duyệt xác nhận tất định bị lỗi do cấu hình máy chủ có bộ đóng thế; các thư mục đó được giữ có nhãn.

## Cập nhật 2026-12-13: Phase 6D, kiểm kê và đề xuất (chờ duyệt)

**Trạng thái:** Phase 6C được chấp nhận cục bộ ở mức tất định và kịch bản (không thay đổi). Phase 6D **chỉ có kiểm kê và đề xuất, chưa triển khai mã**. Đề xuất chờ duyệt năm quyết định (`DECISION_REGISTER`, C-6D-2 đến C-6D-5). Chưa push, merge hay deploy.

**Đã làm:** `PHASE_6D_PERSONALIZATION_INVENTORY.md` (kiểm kê các thành phần hiện có: ngữ cảnh, tương tác AI, lịch sử lệnh, vai trò theo hộ, kiểm tra quản trị, lưu giữ) và `PHASE_6D_PROPOSAL.md` (lõi, hợp đồng dữ liệu, thứ tự ưu tiên, đồng ý, lưu giữ, xóa, lộ trình 6D-0 đến 6D-6, chỉ tiêu cục bộ).

**Phát hiện chính:** không có kho sở thích dài hạn; mặc định nhiệt độ đang mã cứng (`recommend.py`); `plans` và `auth_events` chưa có chính sách lưu giữ; quyền của chủ dữ liệu chưa triển khai; chưa có thỏa thuận xử lý dữ liệu với nhà cung cấp AI (R-08).

**Chưa đạt hoặc còn mở:** toàn bộ triển khai 6D; quy trình xóa tài khoản; mọi yêu cầu phát hành đã ghi trước đó (mô hình thật, bộ giữ lại độc lập, PostgreSQL 0011 và 0012, đồng thời PostgreSQL, nhiều tiến trình, phần cứng).

## Cập nhật 2026-12-13: Phase 6D, triển khai lõi sở thích cá nhân

**Trạng thái:** lõi sở thích rõ ràng đã triển khai và commit cục bộ (`dc4a914`, `125ab7d`). Phase 6D **chưa chấp nhận cục bộ ở mức đầy đủ** và cần chủ dự án quyết định. Lõi chỉ gồm sở thích nhiệt độ điều hòa do người dùng tự đặt. Không có học hành vi, sở thích suy luận, hay sở thích hộ gia đình.

**Đã làm:** kho sở thích có phiên bản và tách biệt theo người dùng và nhà; áp dụng tất định khi thiếu nhiệt độ; ghi nguồn và phiên bản vào kế hoạch; kiểm tra lại khi duyệt và thực thi; công tắc tạm dừng lưu; nhật ký không ghi giá trị; lưu giữ 365 ngày không hoạt động; xóa khi gỡ thành viên; bảng "Sở thích của tôi" trên trang Trợ lý.

**Kết quả đo (2026-12-13):**

- Kiểm thử backend đầy đủ: 2353 đạt, 0 thất bại, 273 bỏ qua, 1 xfail.
- Kiểm thử đơn vị sở thích: 44 đạt, 1 bỏ qua (xóa khi gỡ thành viên, cần PostgreSQL).
- Bộ đánh giá 1.0.1: 19/19 ca đánh giá đạt, 1 ca cần PostgreSQL, 0 trên cả năm bộ đếm an toàn.
- Vitest 623/623; TypeScript và build production đạt; tài liệu 271/271.
- Trình duyệt: 8/8 ở lần chạy hợp lệ (`phase6d-preferences-run3`).

**Chưa đạt hoặc còn mở:** mô hình AI thật; bộ dữ liệu chưa được người đánh giá độc lập xem xét; PostgreSQL cho migration 0011, 0012 và 0013; đồng thời PostgreSQL; xóa khi gỡ thành viên trên PostgreSQL; xóa tài khoản và quyền của chủ thể dữ liệu; R-08 (DPA với nhà cung cấp AI). Không tuyên bố tuân thủ pháp lý hay quyền riêng tư.

**Chi tiết:** `docs/06_ai_engineering/PHASE_6D_EVALUATION_REPORT.md`; ADR 0017, mục 8; `DECISION_REGISTER`, C-6D-2 đến C-6D-7.

## Cập nhật 2026-12-13: Phase 6D được chấp nhận cục bộ ở mức tất định và kịch bản

**Trạng thái:** Phase 6D **được chấp nhận cục bộ** ở mức tất định và kịch bản, theo điều kiện chủ dự án đã duyệt. Đây không phải xác nhận với mô hình AI thật, PostgreSQL, hay tuân thủ pháp lý.

**Đối chiếu tiêu chí:** xem `docs/06_ai_engineering/PHASE_6D_EVALUATION_REPORT.md`, mục 9. Thêm hai kiểm thử để lấp khoảng trống bằng chứng: hạn lưu đã cấu hình và ưu tiên của ngữ cảnh hội thoại. Kiểm thử đơn vị sở thích: 46 đạt, 1 bỏ qua (PostgreSQL).

**Khoảng trống chưa đóng:** kiểm thử động cho phản hồi công cụ; kiểm thử riêng cho lệnh một lần; toàn bộ xác minh PostgreSQL.

**Yêu cầu phát hành vẫn mở:** mô hình AI thật; đánh giá độc lập bộ dữ liệu; PostgreSQL cho migration 0011, 0012, 0013 và đồng thời; kho revision đa tiến trình; xác thực base tương đối qua gateway; thay đổi trạng thái thiết bị bên ngoài trong lúc thực thi; phần cứng GPU và di động; xóa tài khoản và quyền chủ thể dữ liệu; R-08 (DPA với nhà cung cấp AI).

**Tiếp theo:** đề xuất Phase 6E (quản trị và đánh giá AI) đã được chuẩn bị, xem `docs/06_ai_engineering/PHASE_6E_PROPOSAL.md`. Chưa triển khai; chờ bốn quyết định của chủ dự án.

## Cập nhật 2026-12-13: Phase 6E chấp nhận cục bộ

- **Triển khai:** dấu vân tay prompt, phiên bản bộ dữ liệu không giả tạo, migration 0014, cổng phát hành có máy kiểm (`eval/release_gates.json`, `eval/scripts/release_gate.py`), R-20 và R-21, hai kiểm thử động của Phase 6D.
- **Cổng:** 23 PASS, 0 FAIL, 13 UNVERIFIED (toàn bộ là yêu cầu phát hành). Chấp nhận cục bộ: đạt. Đủ điều kiện phát hành sản xuất: không.
- **Kiểm thử:** backend đầy đủ 2394 đạt, 0 thất bại, 273 bỏ qua (PostgreSQL), 1 xfail (lịch sử), mã thoát 0. Vitest 623/623. Kiểm thử tài liệu 279/279.
- **Lỗi đã sửa:** ảnh chụp quản trị còn kỳ vọng 19 rủi ro; đã cập nhật lên 21 và tạo lại ảnh chụp bằng bộ xuất.
- **Chưa kiểm chứng:** PostgreSQL migration 0014; đo mô hình thật; người đánh giá độc lập.
- **Vẫn mở (release blockers):** mô hình thật và tương tác nhà cung cấp; người đánh giá độc lập; PostgreSQL 0011 đến 0014 và đồng thời; kho revision đa tiến trình; xác thực base tương đối qua gateway; thay đổi trạng thái bên ngoài; GPU và di động; xóa tài khoản; R-08.
- **Báo cáo:** `docs/06_ai_engineering/PHASE_6E_RELEASE_GATE_REPORT.md`.

## Cập nhật 2026-12-13: Phase 6F, kiểm kê hiệu năng và đề xuất (chờ duyệt)

- **Đo nền (SwiftShader, không phải GPU thật):** gói tab Mô hình 1.265 kB; tải Living 3.013 kB; fps proxy 4 đến 5 (nhà mẫu cũ) và 1 (Living); hai thẻ `canvas` trong chế độ Living; API cục bộ trong bộ nhớ trung vị 3,7 đến 4,5 ms.
- **Phát hiện:** khung vẽ nhà mẫu cũ vẫn giữ ngữ cảnh WebGL khi ở Living; tài sản Living chưa nén; chế độ Tự động dựa trên tín hiệu tĩnh.
- **Đề xuất:** `docs/06_ai_engineering/PHASE_6F_PROPOSAL.md`, chờ duyệt. Chưa triển khai mã lõi.
- **Blocker không đổi:** đo GPU thật; đo di động thật; Firefox và Safari; PostgreSQL; độ trễ xác nhận trên GPU thật; mục tiêu 30 fps chưa xác nhận.
- **Bằng chứng:** `eval/results/performance_6f/`.

## Cập nhật 2026-12-13: Phase 6F chấp nhận cục bộ (hiệu năng, Mô hình 3D)

- **Đã làm:** công cụ đo P0 (đếm lượt vẽ, tam giác, ngữ cảnh WebGL); P2 tách gói theo cảnh (tải Living 3.013 xuống 2.721 kB, −9,7%); P3 nén meshopt không mất dữ liệu (sofa −34,4%, cây −22,4%, xác minh từng đỉnh); khôi phục khung nhìn khi quay lại nhà mẫu cũ; kiểm tra chuyển nhà trên trình duyệt thật (8 bước, 0 lỗi trang).
- **Không làm:** P1. Đo cho thấy Living chỉ có một ngữ cảnh WebGL sống trước và sau, nên tiền đề không đúng (`PHASE_6F_PERFORMANCE_INVENTORY.md`, mục đính chính).
- **Mục tiêu chưa đạt:** giảm 20% tải Living (đạt 9,7%); giảm 50% dung lượng tài sản (đạt 33,3%). Đây là mục tiêu đề xuất chưa xác nhận, được ghi nhận như kết quả thực tế.
- **Đánh đổi:** thời gian đến khung hình đầu tăng khoảng 100 đến 200 ms do tải gói theo cảnh.
- **Kiểm thử:** Vitest 623/623; TypeScript và build đạt; kiểm thử tài liệu 285/285; kiểm thử xác nhận và toàn vẹn 101 đạt, 8 bỏ qua (chỉ PostgreSQL). Kiểm thử backend đầy đủ không chạy lại vì không có mã backend thay đổi.
- **Phạm vi số liệu:** mọi số liệu là SwiftShader, không phải GPU thật.
- **Blocker không đổi:** GPU thật, phần cứng di động, Firefox và Safari, PostgreSQL, mục tiêu 30 fps chưa xác nhận, và 13 mục phát hành chưa xác minh của Phase 6E. Trạng thái sản xuất vẫn NOT_ELIGIBLE.
- **Chưa xử lý:** cảnh báo kích thước gói three.js dùng chung (khoảng 560 kB) vẫn còn; chênh lệch 0,32% pixel sau khi quay lại chưa được chẩn đoán.
- **Bằng chứng:** `docs/06_ai_engineering/PHASE_6F_ACCEPTANCE_ASSESSMENT.md`, `eval/results/performance_6f/`.

## Cập nhật 2026-12-14: Phase 6F chấp nhận cục bộ có ngoại lệ; Phase 7 đề xuất (chờ duyệt)

**Trạng thái:** Phase 6F được chủ sở hữu chấp nhận cục bộ **có ngoại lệ** E-6F-1 đến E-6F-5 (`PHASE_6F_ACCEPTANCE_ASSESSMENT.md`, mục 7.1). Phase 7 chỉ có **đề xuất, chờ duyệt**; chưa triển khai. Chưa push, merge hay deploy.

- **Ngoại lệ 6F:** tải Living giảm 9,7% (mục tiêu 20%) và dung lượng tài sản giảm 33,3% (mục tiêu 50%) là **ngoại lệ đã chấp nhận**, không tính là đạt. Hồi quy khung hình đầu 100 đến 200 ms và chênh lệch ảnh 0,32% chưa chẩn đoán được ghi kèm. P1 không cần.
- **Nguồn gốc `ModelPage.tsx` và `HouseScene.tsx`:** hai tệp đã commit trong `da1ae56` trước khi phiên bắt đầu. Không có snapshot trước phiên, nên không xác lập được quyền sở hữu độc lập. Diff được lưu tại `eval/results/performance_6f/provenance/`. Không hoàn nguyên, không ghi đè.
- **Kiểm chứng lại HEAD `411d404` (2026-12-14):** pytest 2400 đạt, 273 bỏ qua (254 do thiếu `SMARTHOME_TEST_DATABASE_URL`), 1 xfail, 0 lỗi (phải dùng `--basetemp` trên Windows; chạy mặc định gây 37 lỗi quyền truy cập thư mục tạm). Vitest 623/623. TypeScript đạt. `run_eval.py` 61/61 theo chính sách hiện hành. Cổng phát hành: 23 PASS cục bộ, 13 UNVERIFIED, `NOT_ELIGIBLE`.
- **Lỗi CI còn lại (chưa sửa):** `ruff check` 1 lỗi E501 tại `tests/unit/test_governance_evidence.py:42`; `ruff format --check` 1 tệp `PHASE_6D_PROPOSAL.md:45`. Sẽ sửa ở bước 7A-1 nếu chủ sở hữu duyệt.
- **Chưa có CI cho HEAD:** nhánh chưa có upstream trên GitHub.
- **Phase 7:** đề xuất tại `docs/08_quality_assurance/PHASE_7_VALIDATION_RELEASE_PROPOSAL.md`. 7A là demo portfolio (mô phỏng, có bằng chứng kịch bản). 7B là sản xuất (NOT_ELIGIBLE). Tám quyết định D-7-1 đến D-7-8 chờ chủ sở hữu.
- **Rủi ro có hạn:** CSDL PostgreSQL miễn phí trên Render hết hạn ngày 2027-01-07. Đây là việc cần quyết định trước khi trình diễn.
- **Phát hiện:** PostgreSQL 18.3 đang chạy cục bộ ở cổng 5432, chưa dùng để kiểm thử.
- **Bằng chứng:** `PHASE_7_VALIDATION_RELEASE_PROPOSAL.md`, `PHASE_6F_ACCEPTANCE_ASSESSMENT.md` (mục 7.1, 9.1), `eval/results/performance_6f/provenance/`.

## Cập nhật 2026-12-14: Phase 7A triển khai một phần, chờ chủ sở hữu chấp nhận

**Trạng thái:** 7A **chưa hoàn tất**. Demo trên thiết bị mô phỏng chạy được và phần lớn kiểm tra đạt. Ba việc còn mở: M-1 PostgreSQL bị chặn (không có DSN), M-2 hai kiểm tra quản trị khách và chuyển thời gian chưa ổn định, M-3 thiếu tiêu đề bảo mật HTTP. Chưa push, merge, triển khai hay mua dịch vụ. 7B vẫn `NOT_ELIGIBLE`.

- **Đã kiểm lại (HEAD `281d1a9` và các commit 7A):** ruff check và format đạt (464 tệp); pytest 2406 đạt, 273 bỏ qua, 0 thất bại (cần `--basetemp` trên Windows); vitest 623/623; typecheck và build đạt; `run_eval.py` 61/61 theo chính sách hiện hành; cổng phát hành 23 PASS, 13 UNVERIFIED, `NOT_ELIGIBLE` (không đổi).
- **CI cục bộ:** hadolint đạt ở ngưỡng lỗi; Docker smoke 28 kiểm tra đạt; cleanup đạt; image Render build được và từ chối khởi động khi thiếu origin.
- **Sửa lỗi:** lint E501 và định dạng (`4fef05c`); image Render không khởi động được trên Windows do CRLF trong script shell (`281d1a9`).
- **Trình duyệt thật:** trợ lý vòng đời 18/18; bảy lệnh tiếng Việt 6/7 (ca còn lại là hành vi đúng); quản trị Living 6/8.
- **Hồi quy điểm đánh dấu:** commit đầu tiên gây ẩn đèn là `def2478` (Phase 5E, chế độ "thông minh" mặc định, có chủ đích). Đã sửa kịch bản kiểm tra, không sửa sản phẩm.
- **Gemini:** tám tệp là bằng chứng thăm dò. Một cặp là bản sao trùng byte. Không có mã băm bộ dữ liệu, mã commit hay chấm thủ công. Không đóng cổng nào.
- **Bản công khai (đọc-chỉ):** health 200, demo login bật, tài liệu API tắt, thiếu tiêu đề bảo mật, index sửa đổi 2026-12-11.
- **Hạn:** CSDL Render miễn phí hết hạn 2027-01-07 (24 ngày kể từ 2026-12-14).
- **Bằng chứng:** `PHASE_7A_ACCEPTANCE_ASSESSMENT.md`, `PHASE_7A_DEMO_WALKTHROUGH.md`, `PHASE_7A_AI_EVIDENCE_REVIEW.md`, `PHASE_7A_DEPLOYMENT_SECURITY_REVIEW.md`, `eval/results/phase7a/`.

## Cập nhật 2026-12-14: Phase 7A (tiếp), chờ chủ sở hữu chấp nhận

**Trạng thái:** 7A **vẫn chưa được chấp nhận** (D-7A-5). Còn ba mục mở: M-1 PostgreSQL bị chặn: `SMARTHOME_TEST_DATABASE_URL` đã có trong môi trường nhưng máy chủ từ chối mật khẩu, nên chưa ca PostgreSQL nào chạy; M-2 hai kiểm tra trình duyệt của khách và chuyển thời gian tái lập được thất bại; M-3 tiêu đề bảo mật đã có trong mã nhưng chưa deploy. Hạn CSDL Render 2027-01-07: hướng dẫn lựa chọn B đã có, chưa thực hiện.

- **Bảo mật:** ba tiêu đề (`nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`) cho mọi phản hồi API, kể cả phản hồi của cổng khởi động. Không đặt CSP. Kiểm thử: 5 ca mới.
- **Kiểm chứng cuối (sau thay đổi header):** pytest 2415 đạt, 273 bỏ qua, 0 thất bại; ruff check và format đạt; đánh giá tất định 61/61; cổng phát hành 23 PASS / 13 UNVERIFIED / `NOT_ELIGIBLE` (không đổi); mermaid 203/203.
- **Điều tra trình duyệt (giới hạn đúng 2 lần chạy mỗi kịch bản, 10 phút):** khách bị từ chối lệnh thất bại 3/3 lần hợp lệ; chuyển thời gian thất bại 2/3. Không nới khẳng định.
- **Số đạt pytest:** 2400, 2406, 2415 được giải thích bằng thu thập 2674, 2680, 2689 mục (ca tài liệu tham số hóa và ca header mới).
- **PostgreSQL (2026-12-14, cập nhật sau khi chủ sở hữu đặt lại mật khẩu):** kết nối thành công tới PostgreSQL 18.3 với vai trò kiểm thử có CREATEDB; chỉ dùng cơ sở dữ liệu kiểm thử dùng một lần. Bộ backend đầy đủ với PostgreSQL: **2687 đạt, 0 thất bại, 3 lỗi dọn dẹp, 3 bỏ qua, 1 xfail**; ca PostgreSQL bỏ qua giảm từ 254 xuống 0. Hai kỳ vọng cũ trong kiểm thử (head migration cố định là 9; drift dùng `None`) đã sửa, không đổi sản phẩm. Còn 3 lỗi dọn dẹp chưa giải thích và 2 ca cần cơ sở dữ liệu phát hành. Đã dọn 6 cơ sở dữ liệu tạm còn sót; hiện còn 0. Bằng chứng: `eval/results/phase7a/postgres/pg_verification_2026-12-14.json`; chi tiết: `PHASE_7A_ACCEPTANCE_ASSESSMENT.md` mục 6.
- **Gemini:** hai phát hiện an toàn (`runnable` không mong đợi) giữ là mở; không promote bằng chứng thăm dò.
- **Bằng chứng:** `PHASE_7A_ACCEPTANCE_ASSESSMENT.md`, `PHASE_7A_RENDER_DATABASE_RECREATION_RUNBOOK.md`, `eval/results/phase7a/`.
