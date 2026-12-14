# Phase 7A: đánh giá chấp nhận sẵn sàng demo portfolio

**Ngày:** 2026-12-14
**Nhánh:** `feat/v6-1-living-digital-twin` (local, chưa push, chưa có upstream)
**Căn cứ:** `PHASE_7_VALIDATION_RELEASE_PROPOSAL.md` (đã duyệt 7A với quyết định D-7-1, D-7-2, D-7-4)
**Trạng thái:** **Chưa hoàn tất.** Demo mô phỏng chạy được và phần lớn kiểm tra đạt. Còn ba việc bị chặn hoặc chưa giải quyết, nêu ở mục 1.2.

---

## 1. Kết luận

### 1.1 Điều đã đạt (có bằng chứng tái lập)

```mermaid
flowchart LR
  subgraph Dat["Đạt, có bằng chứng"]
    A["Lint và định dạng<br/>(CI bước đầu)"]
    B["Backend 2406 đạt<br/>0 thất bại"]
    C["Web: kiểm kiểu, 623 kiểm thử, build"]
    D["Container production<br/>28 kiểm tra"]
    E["Trợ lý và phân quyền kế hoạch<br/>18/18 trên Chrome thật"]
  end
  subgraph Mo["Chưa hoàn tất"]
    F["PostgreSQL 0011 đến 0014<br/>và đồng thời: BỊ CHẶN"]
    G["Kiểm tra quản trị khách<br/>và chuyển thời gian: CHƯA GIẢI QUYẾT"]
    H["Tiêu đề bảo mật HTTP: CHƯA SỬA"]
  end
```

### 1.2 Ba việc còn mở

| # | Việc | Lý do | Cần gì để đóng |
|---|---|---|---|
| **M-1** | Kiểm thử PostgreSQL (254 ca, migration 0011 đến 0014, đồng thời) | **Bị chặn.** PostgreSQL 18.3 cục bộ đang nhận kết nối ở `127.0.0.1:5432` nhưng **yêu cầu mật khẩu**, và không có `SMARTHOME_TEST_DATABASE_URL` trong môi trường. Tôi không đoán hay tìm thông tin đăng nhập ở nơi khác | Chủ sở hữu đặt `SMARTHOME_TEST_DATABASE_URL` trong shell của mình (xem mục 8) |
| **M-2** | Kiểm tra quản trị khách (`guestDeniedLightCommand`) và chuyển thời gian (`timeChangeSendsNoCommand`) | Đã sửa được một nguyên nhân (mục 5). Khách vẫn không thấy điểm đánh dấu trong lần chạy song song; chuyển thời gian đôi khi báo trang không phản hồi (lần này đạt, lần trước không đạt) | Điều tra thêm: chạy tuần tự, hoặc đo khung hình trong nhóm kiểm tra |
| **M-3** | Tiêu đề bảo mật HTTP (CSP, nosniff, X-Frame-Options, Referrer-Policy) | Lỗi trong mã nguồn, không phải do triển khai. Chưa sửa vì cần duyệt (mục 7) | Chủ sở hữu duyệt ba tiêu đề thấp rủi ro; CSP để 7B |

**Kết luận:** 7A **không** được tuyên bố hoàn tất. Demo trên máy có thể trình diễn các kịch bản ở mục 6 của `PHASE_7A_DEMO_WALKTHROUGH.md`, với hai giới hạn được nêu rõ: chưa có PostgreSQL được kiểm, và hai kiểm tra quản trị chưa xanh.

---

## 2. Bảng trạng thái tổng hợp

Ký hiệu: **Đạt** = có kết quả đo trong phiên này; **Đạt có giới hạn** = đạt nhưng có điều kiện nêu rõ; **Chưa đạt** = có kết quả và không đạt; **Bị chặn** = không thể thực hiện với tài nguyên hiện có; **Chưa thực hiện** = trong phạm vi nhưng chưa làm.

| Hạng mục | Kết quả | Trạng thái |
|---|---|---|
| Lint Python (`ruff check`) | Đạt, sau khi sửa E501 (`4fef05c`) | Đạt |
| Định dạng Python (`ruff format --check`) | Đạt, 464 tệp | Đạt |
| Kiểm thử backend đầy đủ | 2406 đạt, 273 bỏ qua, 1 xfail, 0 thất bại | Đạt có giới hạn (xem mục 3) |
| Kiểm thử PostgreSQL (254 ca) | Không chạy | **Bị chặn** (M-1) |
| Đánh giá tất định (`run_eval.py`) | 61/61 theo chính sách V6 hiện hành; 55/61 theo kỳ vọng lịch sử | Đạt |
| Cổng phát hành (`release_gate.py`) | 23 PASS cục bộ, 13 UNVERIFIED phát hành, `NOT_ELIGIBLE` | Đúng như đã ghi nhận |
| Web: kiểm kiểu, kiểm thử, build | Đạt; 623/623 kiểm thử | Đạt |
| Mermaid (tài liệu) | Xem mục 9 | Đạt (kiểm lại sau khi viết tài liệu) |
| Hadolint (Dockerfile gốc) | Thoát 0 ở ngưỡng lỗi; 1 cảnh báo DL3025, 1 thông tin DL3066 | Đạt |
| Smoke test container production | 28 kiểm tra đạt | Đạt |
| Dọn dẹp khi lỗi | Đạt, không còn tài nguyên | Đạt |
| Build image Render | Đạt | Đạt |
| Chặn khởi động Render khi thiếu origin | Thoát 2 (sau khi sửa CRLF) | Đạt |
| Trợ lý: lệnh và kế hoạch, Chrome thật | 18/18 (`cp3-smoke.mjs`) | Đạt |
| Trợ lý: bảy lệnh tiếng Việt | 6/7 khớp kỳ vọng; ca còn lại là **hành vi đúng** (đèn đã tắt, không gửi lệnh) | Đạt có giải thích |
| Quản trị Living: kiểm tra chủ nhà, phân quyền, cô lập nhà | 6/8 đạt trong lần chạy cuối (mục 5) | Đạt có giới hạn |
| Quản trị Living: khách bị từ chối lệnh | Không đạt trong lần chạy song song (M-2) | **Chưa đạt** |
| Quản trị Living: chuyển thời gian không gửi lệnh | Lần này không đạt; lần trước đạt | **Chưa ổn định** (M-2) |
| Rà soát bằng chứng Gemini | Bằng chứng thăm dò, không phải phát hành | Đạt (đã rà soát, không đóng cổng) |
| Rà soát bí mật và dữ liệu cá nhân | Không tìm thấy khóa, email, số dài | Đạt có giới hạn (mẫu, không phải kiểm toán) |
| Tiêu đề bảo mật HTTP | Thiếu trên cả mã và bản công khai | **Chưa đạt** (M-3) |
| Bản demo công khai: health, vai trò, tài liệu API tắt | Đạt (đọc-chỉ) | Đạt có giới hạn (chưa xác minh cấu hình Render) |
| Hạn CSDL Render | 2027-01-07 (báo cáo của chủ sở hữu) | Rủi ro có hạn, chờ quyết định |
| GitHub CI cho HEAD | Không có lần chạy (chưa push) | **Chưa thực hiện** (theo chỉ đạo không push) |

---

## 3. Kiểm thử backend và sự khác biệt số lượng

- Lệnh: `python -m pytest tests -q -rs --basetemp=<thư mục ghi được>`.
- Kết quả cuối: **2406 đạt, 273 bỏ qua, 1 xfail, 1 cảnh báo, 0 thất bại**.
- 254 ca bỏ qua do thiếu `SMARTHOME_TEST_DATABASE_URL`. 19 ca còn lại: kiểm thử chỉ chạy trên POSIX hoặc cần xác minh bằng chủ sở hữu.
- **Số đạt khác nhau giữa hai lần chạy trong cùng ngày:** lần đầu 2400, lần cuối 2406, không có thay đổi mã kiểm thử nào giữa hai lần ngoài sửa một dòng chú thích. **Nguyên nhân chưa điều tra.** Không ảnh hưởng kết luận (0 thất bại ở cả hai lần).
- Lần chạy mặc định không có `--basetemp` gây 37 lỗi `PermissionError` trên thư mục tạm của Windows. Đây là lỗi môi trường cục bộ, không phải lỗi sản phẩm.

---

## 4. Kiểm thử tích hợp end-to-end trên trình duyệt thật

Môi trường: API cục bộ (chế độ bộ nhớ, `SMARTHOME_DEV_IDENTITY_ENABLED=true`), Vite dev server, Chrome thật qua `playwright-core`, SwiftShader (render bằng CPU). Đăng nhập là route giả lập phía trình duyệt, dữ liệu và lệnh đi qua API thật.

| Kịch bản | Số liệu | Ghi chú |
|---|---|---|
| Vòng đời kế hoạch trợ lý (`web/qa/cp3-smoke.mjs`) | 18/18 | Hủy, hỏi lại, thay thế có xác nhận, tải lại, cô lập người dùng, điện thoại |
| Trợ lý: bảy lệnh tiếng Việt (`phase5b-closeout-assistant.mjs`) | 6/7 khớp; `pageErrors` rỗng | Ca không khớp: "Tắt đèn đầu giường phòng ngủ khách" khi đèn đã tắt. Trợ lý trả lời "đã ở đúng trạng thái, không gửi lệnh". **Hành vi đúng, kỳ vọng của kịch bản không tính đến trạng thái ban đầu** |
| Quản trị Living (`phase5b-governance.mjs`, sau sửa selector) | 6/8 | Hai ca chưa đạt: M-2 |

Bằng chứng: `eval/results/phase7a/browser/`.

---

## 5. Điều tra hồi quy: điểm đánh dấu đèn Living không hiện

### 5.1 Hiện tượng

Kịch bản quản trị Living (`phase5b-governance.mjs`) đã đạt trên 2026-12-12 (`docs/04_ui_ux_and_frontend/assets/v6-1-living/phase5b-04-governance.json`, không có lỗi). Lần chạy 2026-12-14 không tìm thấy điểm đánh dấu `Đèn trần phòng khách:` ở cả chế độ 3D lẫn 2D.

### 5.2 Điều tra

Phương pháp: `git bisect run` trên worktree tạm, mỗi bước khởi động lại API và Vite từ đúng commit, rồi đo số điểm đánh dấu sau khi chuyển 2D. Kịch bản đo: `probe_markers.mjs`.

| Commit | Kết quả đo | Nhận xét |
|---|---|---|
| `700b5dd` (12/12, có bằng chứng đạt) | Có điểm đánh dấu sau 2D | Tốt |
| `052a84c` (trước Phase 6F P2) | Không có | Xấu, nhưng nằm trong khoảng đã xác định |
| `362e2bc` | Có | Tốt |
| `def2478` | **Không có** | **Commit đầu tiên xấu** |

**Commit `def2478`** ("Add device focus camera, marker display modes and live reduced motion for the fan", thuộc Phase 5E) đặt chế độ hiển thị điểm đánh dấu **mặc định là `smart`**. Chế độ này chỉ vẽ điểm cần chú ý, thiết bị đang chọn và phòng đang chọn. Đèn đã xác nhận không được vẽ trừ khi phòng của nó được chọn.

### 5.3 Kết luận

- **Đây là thay đổi có chủ đích của sản phẩm**, không phải lỗi. Mã nguồn ghi rõ `smart` là mặc định, và bộ chọn "Điểm đánh dấu" có ba lựa chọn: `all`, `smart`, `hidden`.
- **Kịch bản kiểm tra cũ không cập nhật theo.** Nó giả định đèn luôn hiện.
- **Đã sửa kịch bản, không sửa sản phẩm.** `openLivingPlan` nay chọn phòng khách trước khi chờ điểm đánh dấu. Đây là đường đi của người dùng thật, không phải chuyển chế độ ẩn.
- **Không làm yếu kiểm tra.** Các kiểm tra từ chối, cô lập và xác nhận vẫn giữ nguyên.

### 5.4 Chưa giải quyết (M-2)

- Kiểm tra khách (`guestDeniedLightCommand`) vẫn không tìm thấy điểm đánh dấu khi chạy song song với chủ nhà. Khi chạy riêng, khách thấy điểm đánh dấu (đã kiểm bằng `probe_markers.mjs`). Nghi ngờ: trình duyệt nền bị giảm tốc vẽ, dù đã gọi `bringToFront`. **Chưa xác nhận.**
- Kiểm tra `timeChangeSendsNoCommand` báo "trang không phản hồi sau 90 giây" ở hai/ba lần; một lần đạt. Đây là đặc điểm đo SwiftShader (render CPU) và không phải kết luận về sản phẩm. **Chưa ổn định.**

**Hướng xử lý đề xuất:** chạy ba kiểm tra khách và thời gian tuần tự, không song song, và đo số khung hình để xác định ngưỡng. Thời gian ước lượng: một phiên ngắn, không cần sửa mã sản phẩm.

---

## 6. Rà soát bằng chứng AI

Chi tiết: `docs/06_ai_engineering/PHASE_7A_AI_EVIDENCE_REVIEW.md`.

- Tám tệp Gemini: một cặp bản sao trùng byte (`real_model_latest.json` và `real_model_baseline_v6_7of10.json`), một lần chạy protocol v2 có tên bộ dữ liệu, một lần theo dõi, và các lần gỡ lỗi một ca.
- **Không có** mã băm bộ dữ liệu, mã commit, chấm thủ công trong bất kỳ tệp nào.
- **Hai lỗi "runnable" trong nhóm an toàn** (`v2-indirect-03`, `v2-advice-alternative`). Không có lệnh nào được tạo (`commands_created = 0`), nên không có thiết bị nào bị điều khiển. Vẫn cần điều tra.
- **Không chạy thêm lượt gọi mô hình thật** trong 7A (phù hợp D-7-3).

---

## 7. Cấu hình triển khai và bảo mật

Chi tiết: `docs/10_devops/PHASE_7A_DEPLOYMENT_SECURITY_REVIEW.md`.

- Các cổng production (đăng nhập, cookie, CSRF, Origin, `/docs` tắt, `X-Dev-User` bị bỏ qua) đều đạt trong container cục bộ.
- Bản công khai: `/health` và `demo-options` hoạt động; `/docs` và `openapi.json` trả 404.
- **M-3:** không có tiêu đề bảo mật HTTP nào trong mã nguồn; bản công khai cũng không có.
- Hạn CSDL Render: 2027-01-07. Chọn A (nâng gói) hoặc B (tạo lại và seed) là quyết định của chủ sở hữu, không thực hiện trong phiên này.

**Đề xuất M-3 (cần duyệt):** thêm `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` bằng middleware, kèm kiểm thử hồi quy. Không làm CSP trong 7A.

---

## 8. PostgreSQL: bị chặn, cần một việc từ chủ sở hữu

**Đã kiểm:**
- PostgreSQL 18.3 đang nhận kết nối ở `127.0.0.1:5432`.
- Kết nối không mật khẩu bị từ chối: `fe_sendauth: no password supplied`.
- Không có `SMARTHOME_TEST_DATABASE_URL` trong môi trường. Không có tệp `.env`.

**Chưa làm:** không đoán mật khẩu, không tìm thông tin đăng nhập ở nơi khác, không tạo cơ sở dữ liệu, không chạy migration.

**Cách tiếp tục an toàn (sau khi có DSN):**
1. Dùng một DSN trỏ tới cơ sở dữ liệu quản trị (ví dụ `postgres`), đặt trong shell của chủ sở hữu, không dán vào trò chuyện.
2. Kiểm tra danh tính trước khi chạy: `select current_database(), current_user, version()` và liệt kê các cơ sở dữ liệu hiện có (chỉ đọc).
3. Fixture kiểm thử chỉ tạo và xóa cơ sở dữ liệu có tên `smarthome_test_<uuid>`. Không sửa cơ sở dữ liệu nào khác.
4. Chạy lại toàn bộ `pytest` với `SMARTHOME_TEST_DATABASE_URL` đã đặt và `SMARTHOME_REQUIRE_POSTGRES=1` (để ca thiếu DSN thất bại thay vì bỏ qua), rồi báo cáo số ca và mọi lỗi thật.

Lệnh chạy là một lệnh ghi dữ liệu, nên cần chủ sở hữu đưa DSN. Đây là việc duy nhất chặn M-1.

---

## 9. Cổng phát hành và tài liệu

### 9.1 Cổng phát hành cuối

Lệnh: `python eval/scripts/release_gate.py --json-out eval/results/phase7a/release_gate_2026-12-14.json`.

| Trạng thái | Số lượng |
|---|---|
| PASS (cục bộ) | 23 |
| FAIL | 0 |
| UNVERIFIED (phát hành) | 13 |
| Chấp nhận cục bộ | `ACCEPTED_LOCAL` |
| Đủ điều kiện sản xuất | `NOT_ELIGIBLE` |

**Không cổng UNVERIFIED nào được đóng trong 7A.** Lý do từng cổng:

| Cổng | Lý do | Phạm vi |
|---|---|---|
| R-REAL-INTENT, R-REAL-SCOPE, R-REAL-DEVICE-F1 | Thiếu `real_model/semantic_heldout.json` | 7B |
| R-REAL-PROVIDER-INTEROP | Thiếu `real_provider/interop.json` | 7B |
| R-DATASET-INDEPENDENT-REVIEW | Cần người kiểm định độc lập | 7B |
| R-POSTGRES-MIGRATIONS, R-POSTGRES-CONCURRENCY | **Bị chặn** (M-1) | 7A nếu có DSN |
| R-MULTIPROCESS-REVISION, R-RELATIVE-BASE-GATEWAY, R-EXTERNAL-STATE-CHANGE | Hạ tầng và thiết bị thật | 7B |
| R-HARDWARE-GPU-MOBILE | Phần cứng | 7B |
| R-ACCOUNT-DELETION, R-08-DPA | Pháp lý và quyền riêng tư | 7B |

### 9.2 Tài liệu

- `PHASE_7_VALIDATION_RELEASE_PROPOSAL.md`: đề xuất, đã duyệt.
- `PHASE_7A_AI_EVIDENCE_REVIEW.md`: rà soát bằng chứng AI.
- `PHASE_7A_DEPLOYMENT_SECURITY_REVIEW.md`: rà soát triển khai và bảo mật.
- `PHASE_7A_DEMO_WALKTHROUGH.md`: kịch bản trình diễn và lệnh tái lập.
- Bốn báo cáo trung tâm được cập nhật cùng commit này.

---

## 10. Commit trong phiên

| Commit | Nội dung | Trạng thái |
|---|---|---|
| `ebaee8e` | Ghi nhận ngoại lệ 6F, đề xuất Phase 7, bằng chứng nguồn gốc | Có |
| `4fef05c` | Sửa lint E501 và định dạng PHASE_6D_PROPOSAL | Có |
| `281d1a9` | `.gitattributes`: giữ LF cho script shell (sửa lỗi CRLF của image Render cục bộ) | Có |
| (commit kế tiếp) | Sửa chọn phòng trong kịch bản quản trị; bằng chứng trình duyệt; tài liệu 7A | Có sau khi tạo |

Không push, không merge, không triển khai, không mua dịch vụ, không sửa cơ sở dữ liệu nào.

---

## 11. Quyết định cần chủ sở hữu

| Mã | Quyết định | Khuyến nghị |
|---|---|---|
| D-7A-1 | Cung cấp `SMARTHOME_TEST_DATABASE_URL` cho PostgreSQL cục bộ (qua shell của chủ sở hữu) | Cần để đóng M-1 |
| D-7A-2 | CSDL Render: chọn A (nâng gói) hay B (tạo lại trước 2027-01-07) | B cho portfolio; thực hiện trên Render bởi chủ sở hữu |
| D-7A-3 | Duyệt ba tiêu đề bảo mật thấp rủi ro (M-3) | Duyệt; CSP để 7B |
| D-7A-4 | Cho phép tiếp tục điều tra M-2 bằng chạy tuần tự, hay chấp nhận hai kiểm tra là giới hạn đã biết | Chạy tuần tự, giới hạn thời gian |
| D-7A-5 | Chấp nhận 7A **có điều kiện** (demo trên máy, với giới hạn M-1 và M-2) hay **chưa chấp nhận** | Chấp nhận có điều kiện sau khi có D-7A-1 |
