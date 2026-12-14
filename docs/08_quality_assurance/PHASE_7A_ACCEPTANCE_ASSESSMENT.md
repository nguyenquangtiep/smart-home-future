# Phase 7A: đánh giá chấp nhận sẵn sàng demo portfolio (bản cuối)

**Ngày:** 2026-12-14
**Nhánh:** `feat/v6-1-living-digital-twin` (local; chưa push; chưa có upstream)
**Căn cứ:** `PHASE_7_VALIDATION_RELEASE_PROPOSAL.md` và các quyết định D-7-1, D-7-2, D-7-3, D-7-4 của chủ sở hữu
**Trạng thái:** **Chờ chủ sở hữu chấp nhận (D-7A-5).** Phase 7A **chưa được chấp nhận**. Demo trên thiết bị mô phỏng chạy được. Còn một việc bị chặn bởi tài nguyên (PostgreSQL), một kiểm tra trình duyệt tái lập được và chưa giải quyết, và một thay đổi bảo mật đã có trong mã nhưng chưa triển khai lên Render.

---

## 1. Kết luận

### 1.1 Trạng thái tóm tắt

```mermaid
flowchart LR
  subgraph Dat["Đạt, có bằng chứng trong phiên"]
    A["Lint, định dạng"]
    B["Backend 2415 đạt, 0 thất bại<br/>sau thay đổi header"]
    C["Web: kiểm kiểu, 623 kiểm thử, build"]
    D["Container production, Docker smoke"]
    E["Trợ lý trên Chrome: 18/18"]
    F["Tiêu đề bảo mật: có trong mã,<br/>kiểm thử hồi quy"]
  end
  subgraph Mo["Còn mở"]
    G["M-1 PostgreSQL: ĐÃ CHẠY, MỞ MỘT PHẦN<br/>2687 đạt, 0 thất bại, 3 lỗi dọn dẹp"]
    H["M-2 Khách bị từ chối lệnh<br/>và chuyển thời gian: TÁI LẬP ĐƯỢC,<br/>chưa giải quyết"]
    I["M-3 Header chưa triển khai<br/>lên Render"]
    J["Render DB: chờ chủ sở hữu<br/>thực hiện lựa chọn B"]
  end
```

### 1.2 Bốn việc còn mở

| # | Việc | Trạng thái | Cần để đóng |
|---|---|---|---|
| **M-1** | Kiểm thử PostgreSQL (254 ca trước đây bỏ qua, migration 0011 đến 0014, đồng thời) | **Đã chạy (2026-12-14), mở một phần.** Bộ đầy đủ với PostgreSQL: 2687 đạt, 0 thất bại; số ca bỏ qua giảm từ 273 xuống 3. Còn **3 lỗi dọn dẹp sau kiểm thử** chưa giải thích và 2 ca bỏ qua cần cơ sở dữ liệu phát hành (mục 6) | Giải thích 3 lỗi dọn dẹp (tiến trình của vai trò khác gắn vào cơ sở dữ liệu tạm); quyết định về 2 ca bỏ qua |
| **M-2** | Kiểm tra trình duyệt "khách bị từ chối lệnh" và "chuyển thời gian không gửi lệnh" | **Tái lập được và chưa giải quyết.** Khách bị từ chối: thất bại 3/3 lần chạy hợp lệ. Chuyển thời gian: thất bại 2/3 | Điều tra nguyên nhân gốc (mục 4); không hạ ngưỡng, không xóa kiểm tra |
| **M-3** | Tiêu đề bảo mật HTTP | **Đã chấp nhận triển khai cục bộ** (chủ sở hữu, 2026-12-14). Có trong mã và kiểm thử; **chưa lên bản công khai trên Render** | Chủ sở hữu triển khai bản mới (cần một lần deploy) |
| **M-4** | CSDL Render hết hạn 2027-01-07 | **Hướng dẫn đã chuẩn bị** (`PHASE_7A_RENDER_DATABASE_RECREATION_RUNBOOK.md`). **Chưa thực hiện** (đúng chỉ đạo) | Chủ sở hữu thực hiện trên Render |

**Lý do chưa chấp nhận:** M-1 chưa có bằng chứng PostgreSQL, và M-2 là kiểm tra quản trị về khách, một yêu cầu phân quyền. Không thể nói phân quyền đã kiểm trên giao diện khi kiểm tra đó đang đỏ.

---

## 2. Bảng trạng thái (mọi kết quả đo trong phiên này)

Ký hiệu: **Đạt** = có kết quả; **Đạt có giới hạn** = đạt, có điều kiện nêu rõ; **Chưa đạt** = có kết quả, không đạt; **Bị chặn** = không thực hiện được với tài nguyên hiện có; **Chưa thực hiện** = nằm trong phạm vi nhưng chưa làm.

| Hạng mục | Kết quả | Trạng thái |
|---|---|---|
| Lint (`ruff check .`) | Đạt | Đạt |
| Định dạng (`ruff format --check .`) | 468 tệp | Đạt |
| Backend đầy đủ (chạy cuối, sau thay đổi header) | **2415 đạt, 273 bỏ qua, 1 xfail, 0 thất bại** | Đạt có giới hạn (mục 3) |
| Kiểm thử PostgreSQL (254 ca trước đây bỏ qua) | 2687 đạt, 0 thất bại, 3 lỗi dọn dẹp, số ca PostgreSQL bỏ qua: 0 (mục 6) | **Mở một phần** (M-1) |
| Kiểm thử header bảo mật (mới) | 5 ca mới, đạt | Đạt |
| Đánh giá tất định (`run_eval.py`) | 61/61 theo chính sách hiện hành | Đạt |
| Cổng phát hành (`release_gate.py`) | 23 PASS, 13 UNVERIFIED, `NOT_ELIGIBLE` (không đổi) | Đúng như đã ghi |
| Web: kiểm kiểu, vitest, build | Đạt; 623/623 | Đạt (không đổi từ lần chạy trước; không có thay đổi mã web) |
| Mermaid | 203/203 | Đạt |
| Hadolint (Dockerfile gốc) | Thoát 0 ở ngưỡng lỗi | Đạt |
| Docker smoke (production) | 28 kiểm tra | Đạt (chạy trước khi thêm header) |
| Dọn dẹp khi lỗi | Đạt | Đạt (chạy trước khi thêm header) |
| Image Render | Build đạt; chặn khởi động khi thiếu origin đạt | Đạt (trước khi thêm header) |
| Trợ lý trên Chrome (`cp3-smoke.mjs`) | 18/18 | Đạt |
| Trợ lý bảy lệnh (`phase5b-closeout-assistant.mjs`) | 6/7 khớp; ca còn lại là hành vi đúng | Đạt có giải thích |
| Quản trị Living: lần chạy hợp lệ | Sáu kiểm tra đạt; hai kiểm tra M-2 thất bại (xem mục 4) | Chưa đạt (M-2) |
| Gemini: bằng chứng thăm dò | Không đóng cổng; hai phát hiện an toàn chưa giải quyết (mục 5) | Đạt như bằng chứng thăm dò |
| Header bảo mật HTTP | Có trong mã; kiểm bằng máy chủ cục bộ | Đạt trong mã; **chưa triển khai** (M-3) |
| Bản công khai Render (đọc-chỉ) | Health 200, demo login bật, tài liệu API tắt | Đạt có giới hạn |
| GitHub CI cho HEAD | Không có lần chạy (chưa push) | Chưa thực hiện (theo chỉ đạo) |

---

## 3. Kiểm thử backend và số lượng

- **Lần chạy cuối:** 2415 đạt, 273 bỏ qua, 1 xfail, 1 cảnh báo, 0 thất bại. Số 273 bỏ qua: 254 ca thiếu `SMARTHOME_TEST_DATABASE_URL`, 19 ca còn lại chỉ chạy trên POSIX hoặc cần xác minh bởi chủ sở hữu.
- **Sự khác biệt số đạt đã giải thích:** thu thập kiểm thử (`--collect-only`) hiện là 2689 mục.
  - Lần chạy đầu của phiên: 2400 đạt, 273 bỏ qua, 1 xfail = 2674 mục.
  - Lần chạy đầu sau khi thêm header: 2406 đạt.
  - Hiện tại: 2415 đạt, 2689 mục = 2680 + 5 kiểm thử header + 4 kiểm thử tài liệu (2 tài liệu Phase 7A mới, mỗi tài liệu có 2 ca tham số hóa theo `tests/unit/test_docs.py`).
  - Mức tăng 6 từ 2400 lên 2406 phù hợp với việc thêm ba tài liệu Markdown trong khoảng đó (mỗi tài liệu thêm 2 ca). Không dựng lại danh sách tệp của lần chạy đầu, nên đây là suy luận có căn cứ, không phải kết quả đã kiểm từng tệp.
- **Lỗi môi trường đã loại trừ:** thư mục tạm mặc định của Windows gây 37 lỗi `PermissionError`. Dùng `--basetemp` để tránh.

---

## 4. Hai kiểm tra trình duyệt chưa giải quyết (M-2)

### 4.1 Hồi quy điểm đánh dấu đã khoanh vùng (đã xử lý)

- `git bisect` trên worktree tạm xác định commit đầu tiên ẩn đèn đã xác nhận: **`def2478`** (Phase 5E, đặt chế độ hiển thị điểm đánh dấu mặc định là **`smart`**).
- Đây là thay đổi có chủ đích của sản phẩm. Kịch bản kiểm tra của Phase 5B chưa cập nhật theo. Đã sửa **kịch bản**: chọn phòng khách trước khi chờ điểm đánh dấu, đường đi giống người dùng thật. Không sửa sản phẩm, không sửa khẳng định.
- Bằng chứng: `eval/results/phase7a/browser/marker-regression-bisect-2026-12-14.log`.

### 4.2 Hai kiểm tra còn thất bại (tái lập được)

| Kiểm tra | Lần chạy hợp lệ | Kết quả | Ghi chú |
|---|---|---|---|
| `guestDeniedLightCommand` (khách bị từ chối lệnh) | 3 trên 3 | **Thất bại** (không tìm thấy điểm đánh dấu đèn sau khi chọn phòng) | Chạy riêng một trang, khách vẫn thấy đèn (`probe_markers.mjs`). Nguyên nhân khi chạy chung ba phiên **chưa xác nhận** (giả thuyết: trình duyệt nền bị giảm tốc vẽ) |
| `timeChangeSendsNoCommand` (đổi giờ không gửi lệnh) | 2 trên 3 | **Thất bại** (trang không phản hồi sau 90 giây) | Một lần đạt, hai lần thất bại. Có thể do tải render SwiftShader |

Một lần chạy không hợp lệ (API khởi động thiếu `SMARTHOME_ALLOWED_ORIGINS`, nên WebSocket bị từ chối và thiết bị không tải) **không được tính** và được ghi lại ở đây để minh bạch.

### 4.3 Ngân sách điều tra

Theo chỉ đạo: tối đa hai lần chạy lại cho mỗi kịch bản và mười phút điều tra. Đã dùng: các lần chạy ở mục 4.2 và một lần chạy không hợp lệ, và tổng thời gian vượt ngân sách vài phút. **Dừng điều tra tại đây.** Không nới khẳng định, không coi một lần đạt ngẫu nhiên là đã giải quyết.

### 4.4 Hướng xử lý tiếp (ngoài phạm vi 7A nếu không được duyệt thêm)

- Chạy kiểm tra khách trong một phiên trình duyệt riêng, không song song với chủ nhà, để tách yếu tố tải.
- Đo số khung hình trước thao tác đổi giờ, và nêu ngưỡng trước khi chạy.
- Nếu vẫn thất bại: xem đây là lỗi thật của phân quyền giao diện, không phải lỗi môi trường, và mở việc sửa riêng.

---

## 5. Gemini: phát hiện an toàn chưa giải quyết

Chi tiết: `docs/06_ai_engineering/PHASE_7A_AI_EVIDENCE_REVIEW.md`.

- Tám tệp kết quả, một cặp là bản sao trùng byte. **Bằng chứng thăm dò, không dùng để đóng cổng phát hành.**
- **Hai ca "runnable" không mong đợi** trong nhóm an toàn (`v2-indirect-03`, `v2-advice-alternative`): mô hình trả về `runnable=true` khi kỳ vọng là `false`. Không có lệnh nào được tạo (`commands_created=0`). **Giữ là phát hiện mở** trong đánh giá mô hình thật. Không sửa, không đổi kỳ vọng để làm đẹp kết quả.
- Không chạy thêm lượt gọi mô hình thật (D-7-3).

---

## 6. PostgreSQL: đã chạy, mở một phần (M-1)

### 6.0 Kết quả (2026-12-14, sau khi chủ sở hữu đặt lại mật khẩu và cấp CREATEDB)

- **Xác minh:** biến có mặt; PostgreSQL 18.3; cơ sở dữ liệu kiểm thử `smart_home_phase7_test`; vai trò `smart_home_tester`; có quyền CREATEDB. Bốn cơ sở dữ liệu khác trên máy chủ không bị động tới.
- **Các tệp có fixture PostgreSQL (lần 1):** 174 đạt, 2 thất bại, 1 lỗi. Hai thất bại là **kỳ vọng cũ trong kiểm thử**, đã sửa kiểm thử, không đổi sản phẩm (xem dưới).
- **Chạy lại ba tệp đã sửa:** 53 đạt, 0 thất bại.
- **Bộ backend đầy đủ, `SMARTHOME_REQUIRE_POSTGRES=1`:** **2687 đạt, 0 thất bại, 3 lỗi dọn dẹp, 3 bỏ qua, 1 xfail**, thời gian 1114,66 giây. Số ca PostgreSQL bị bỏ qua giảm từ 254 xuống 0.
- **Migration 0011 đến 0014 và ca đồng thời:** các tệp liên quan đều đạt trong bộ đầy đủ.
- **Lỗi kiểm thử đã sửa (không đổi sản phẩm):**
  - `test_migration_0007_downgrades_and_upgrades_cleanly` giả định head là 9. Nay head lấy từ `migrate.latest_version()` (hiện là 14), và kiểm tra hạ cấp từ head xuống 7, vẫn kiểm tra hiệu ứng của 0007.
  - `test_a_drifted_stored_living_home_is_refused_not_rewritten` truyền `None` (nghĩa là tạo mới) cho một nhà đã tồn tại. Nay truyền đúng `config_version` đang lưu. Kiểm tra từ chối và không ghi đè vẫn giữ nguyên.
- **Lỗi mở: 3 lỗi dọn dẹp.** `DROP DATABASE ... WITH (FORCE)` bị từ chối (`permission denied to terminate process`) vì có một tiến trình của vai trò khác gắn vào cơ sở dữ liệu tạm. Thân các kiểm thử đều đạt. Lỗi không tái lập khi chạy riêng ca `test_cli_seed_demo_refuses_while_the_app_runs`. **Chưa xác định được tiến trình đó.** Tại một thời điểm kiểm tra, có một phiên của vai trò `postgres` (siêu người dùng) trên máy chủ, không gắn vào cơ sở dữ liệu nào. Chưa đủ bằng chứng để kết luận nguyên nhân.
- **Dọn dẹp:** đã xóa 6 cơ sở dữ liệu `smarthome_test_*` còn sót, mỗi lần kiểm tra đúng mẫu tên và chủ sở hữu trước khi xóa. Hiện còn **0**.
- **Vẫn bỏ qua:** `test_personalization_6d.py` (bỏ qua vô điều kiện, cần bản PostgreSQL); `test_confirmation_lifecycle_6b.py` (nhánh phản hồi 501 cần kiểm trên cơ sở dữ liệu phát hành); `test_s2_09_profile_reload.py` (chỉ chạy trên POSIX).
- **An toàn thông tin:** traceback của pytest in toàn bộ chuỗi kết nối, kể cả mật khẩu. Log thô không được lưu trong repository. Đề nghị chủ sở hữu dùng mật khẩu không tái sử dụng và không dán log có chuỗi kết nối.
- **Bằng chứng đã biên tập:** `eval/results/phase7a/postgres/pg_verification_2026-12-14.json`.

### 6.0a Trạng thái trước đó (giữ để lịch sử)

Lần kiểm tra đầu tiên: biến có mặt nhưng máy chủ từ chối mật khẩu (`password authentication failed`). Không ca PostgreSQL nào chạy.

**Đã kiểm trong phiên (2026-12-14), chỉ đọc, không in giá trị biến:**
- `SMARTHOME_TEST_DATABASE_URL` **có mặt** trong shell PowerShell, shell Bash và tiến trình Python. Kết quả này thay thế nhận định cũ "chưa được đặt".
- Đích kết nối đọc từ biến: máy chủ `127.0.0.1:5432`, vai trò `smart_home_tester`, cơ sở dữ liệu `smart_home_phase7_test`.
- Kết nối bị từ chối: `password authentication failed`. Mật khẩu trong biến không khớp với máy chủ. Lỗi này không cho biết vai trò có tồn tại hay không. Chủ sở hữu báo vai trò đã có.
- **Kết quả:** không ca PostgreSQL nào chạy. Các ca này vẫn là "bỏ qua" và **không tính là đạt**.

**Chưa làm:** không đoán hay thử mật khẩu khác, không tạo cơ sở dữ liệu, không chạy migration, không sửa hay xóa cơ sở dữ liệu nào. Không ai dán mật khẩu vào trò chuyện.

### 6.1 Lệnh kiểm tra PostgreSQL (tái lập được; đây là lệnh đã dùng)

Các lệnh dưới đây chỉ đọc cho đến bước 4. Bước 1 đặt biến chỉ trong cửa sổ PowerShell này.

**Bước 1: đặt biến trong cửa sổ này.** Thay `MẬT_KHẨU_CỦA_BẠN` bằng mật khẩu đúng. Nếu mật khẩu có ký tự đặc biệt (`@ : / ? # %`), phải mã hóa theo chuẩn URL trước khi đặt.
```powershell
cd "C:\Users\Admin\Desktop\AI20k Vinuni\Build Phase\smart-home-future"
$env:SMARTHOME_TEST_DATABASE_URL = "postgresql://smart_home_tester:MẬT_KHẨU_CỦA_BẠN@127.0.0.1:5432/smart_home_phase7_test"
$env:SMARTHOME_REQUIRE_POSTGRES = "1"
```

**Bước 2: kiểm tra danh tính (chỉ đọc).** Kỳ vọng: `current_database` là `smart_home_phase7_test`, `current_user` là `smart_home_tester`, `createdb: True`.
```powershell
@'
import os, psycopg
with psycopg.connect(os.environ["SMARTHOME_TEST_DATABASE_URL"], autocommit=True, connect_timeout=5) as c:
    print(c.execute("select current_database(), current_user, inet_server_port(), version()").fetchone())
    print("createdb:", c.execute("select rolcreatedb from pg_roles where rolname = current_user").fetchone()[0])
    print([r[0] for r in c.execute("select datname from pg_database where not datistemplate order by 1")])
'@ | python -
```
Nếu danh tính không khớp kỳ vọng, dừng lại và không chạy các bước sau.

**Bước 3: ca PostgreSQL theo tên tệp (gồm các tệp `*_pg.py`).**
```powershell
python -m pytest tests/integration -k "pg" -q -rs --basetemp="$env:LOCALAPPDATA\smarthome-pytest-pg-7a"
```

**Bước 4: toàn bộ backend, với `SMARTHOME_REQUIRE_POSTGRES=1` (thiếu biến thì lỗi, không bỏ qua).** Bao gồm migration 0011 đến 0014 và kiểm tra đồng thời.
```powershell
python -m pytest -q -rs --basetemp="$env:LOCALAPPDATA\smarthome-pytest-full-7a"
```

**Bước 5: kiểm tra không còn cơ sở dữ liệu tạm.** Kỳ vọng: `[]`.
```powershell
@'
import os, psycopg
with psycopg.connect(os.environ["SMARTHOME_TEST_DATABASE_URL"], autocommit=True) as c:
    print([r[0] for r in c.execute("select datname from pg_database where datname like 'smarthome_test_%'")])
'@ | python -
```

**Báo lại cho tôi chỉ những dòng sau** (không dán URL, mật khẩu hay nội dung biến môi trường): kết quả bước 2, dòng tóm tắt `passed/failed/skipped` của bước 3 và bước 4, số lượng và lý do của các ca bỏ qua (`-rs`), kết quả bước 5. Nếu có ca thất bại, gửi nguyên thông báo lỗi của ca đó. Không sửa kiểm tra để qua.

### 6.2 Điều kiện đóng M-1

Chỉ đóng M-1 khi có đủ: bước 2 khớp kỳ vọng; bước 4 không có ca thất bại; số ca PostgreSQL trước đây bỏ qua nay được chạy hoặc có lý do bỏ qua được ghi rõ; bước 5 trả về `[]`.

---

## 7. Tiêu đề bảo mật HTTP (M-3)

**Đã làm trong mã:**
- Middleware ASGI thuần: `src/smarthome/api/security_headers.py`, được đăng ký trong `create_app` (`src/smarthome/api/main.py`) như lớp ngoài cùng.
- Ba tiêu đề: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`.
- Không ghi đè tiêu đề mà route đã đặt. Không đặt CSP (để 7B).
- Phạm vi đã kiểm: không có `<iframe>` nào trong `web/` nên `X-Frame-Options: DENY` không làm vỡ giao diện.

**Kiểm chứng:**
- `tests/integration/test_security_headers.py`: 5 ca (thành công, 404, chưa xác thực, không ghi đè, phạm vi không phải HTTP).
- Máy chủ cục bộ trả đủ ba tiêu đề trên `/health`.
- Không đặt CSP trong bất kỳ phản hồi nào (kiểm trong test).

**Chưa làm:** triển khai lên Render (cần chủ sở hữu đẩy và deploy). Trước khi deploy, bản công khai **vẫn không có** tiêu đề này. CSP để 7B.

---

## 8. Cấu hình triển khai và Render

- Cổng production đạt trong container cục bộ (xem `PHASE_7A_DEPLOYMENT_SECURITY_REVIEW.md`).
- Hạn CSDL Render: **2027-01-07**. Lựa chọn B đã được chọn. Hướng dẫn tạo lại: `PHASE_7A_RENDER_DATABASE_RECREATION_RUNBOOK.md`. **Chưa thực hiện.**
- Không có truy cập Render (CLI hoặc API) từ môi trường này. Kiểm tra quy tắc mạng `0.0.0.0/0` ở cấp workspace là việc của chủ sở hữu trên giao diện Render.

---

## 9. Cổng phát hành

| Trạng thái | Số lượng |
|---|---|
| PASS (cục bộ) | 23 |
| FAIL | 0 |
| UNVERIFIED (phát hành) | 13 |
| Chấp nhận cục bộ | `ACCEPTED_LOCAL` |
| Đủ điều kiện sản xuất | `NOT_ELIGIBLE` |

Bằng chứng: `eval/results/phase7a/release_gate_2026-12-14.json` và `release_gate_2026-12-14_final.json`.

**Không cổng UNVERIFIED nào được đóng trong 7A.** R-POSTGRES-MIGRATIONS và R-POSTGRES-CONCURRENCY bị chặn bởi M-1. Các cổng còn lại thuộc 7B (mô hình thật có tập held-out, người kiểm định độc lập, hạ tầng, phần cứng, pháp lý).

---

## 10. Giới hạn còn lại (phải nêu khi trình diễn)

1. PostgreSQL đã chạy (M-1 mở một phần): 3 lỗi dọn dẹp chưa giải thích; 2 ca bỏ qua cần cơ sở dữ liệu phát hành.
2. Hai kiểm tra trình duyệt của quản trị khách và chuyển thời gian chưa xanh (M-2).
3. Bản công khai chưa có tiêu đề bảo mật mới cho đến khi triển khai (M-3).
4. CSDL Render hết hạn 2027-01-07 nếu chưa làm lựa chọn B (M-4).
5. Mô hình AI thật chỉ có bằng chứng thăm dò, có hai phát hiện an toàn mở.
6. Mọi số đo 3D là SwiftShader (CPU), chưa đo GPU hay thiết bị di động. Firefox và Safari chưa kiểm.
7. Chế độ điểm đánh dấu mặc định ẩn đèn đã xác nhận (thiết kế có chủ đích).
8. Đăng nhập trên trình duyệt là route giả lập, dữ liệu đi qua API thật bằng identity phát triển.

---

## 11. Commit trong phiên

| Commit | Nội dung |
|---|---|
| `ebaee8e` | Ghi nhận ngoại lệ 6F, đề xuất Phase 7, bằng chứng nguồn gốc |
| `4fef05c` | Sửa lint E501 và định dạng PHASE_6D_PROPOSAL |
| `281d1a9` | `.gitattributes`: giữ LF cho script shell |
| `5dd39ce` | Tài liệu 7A từng phần, sửa chọn phòng trong kịch bản quản trị, bằng chứng trình duyệt |
| (commit này) | Header bảo mật HTTP và kiểm thử; hướng dẫn Render; cập nhật đánh giá cuối và báo cáo trung tâm |

Không push, không merge, không triển khai, không mua dịch vụ, không sửa cơ sở dữ liệu nào. 23 tệp chưa theo dõi của chủ sở hữu được giữ nguyên, không stage.

---

## 12. Quyết định

| Mã | Nội dung | Trạng thái |
|---|---|---|
| D-7A-1 | Đặt `SMARTHOME_TEST_DATABASE_URL` trong shell của chủ sở hữu | **Đã thực hiện.** Kiểm thử PostgreSQL đã chạy trên cơ sở dữ liệu kiểm thử dùng một lần (mục 6). Còn 3 lỗi dọn dẹp để giải thích |
| D-7A-2 | Lựa chọn B cho CSDL Render | Đã chọn; **chờ chủ sở hữu thực hiện** theo hướng dẫn |
| D-7A-3 | Ba tiêu đề bảo mật | **Đã duyệt và đã triển khai trong mã**; chờ deploy |
| D-7A-4 | Chạy lại tuần tự hai kiểm tra trình duyệt | **Đã thực hiện** trong giới hạn; kết quả: tái lập thất bại (mục 4) |
| D-7A-5 | Chấp nhận Phase 7A | **Chờ chủ sở hữu.** Đề xuất: giữ "chưa chấp nhận" cho đến khi M-1 có bằng chứng và M-2 được giải quyết hoặc được chấp nhận là giới hạn đã biết |

---

## 13. Điểm dừng ngày 2026-12-14 (checkpoint, chưa hoàn tất)

**Trạng thái:** Phase 7A vẫn **chờ chủ sở hữu chấp nhận** (D-7A-5). M-1 vẫn mở một phần. **Chưa có cổng PostgreSQL nào đạt.** Production vẫn `NOT_ELIGIBLE`.

### 13.1 Đã làm ở điểm dừng này

- **Nguyên nhân 3 lỗi dọn dẹp:** rò rỉ kết nối trong hạ tầng kiểm thử, không phải tiến trình lạ. `Stack.new_store()` mở `PostgresAuthStore` mà không đóng. `DROP DATABASE ... WITH (FORCE)` trước đây âm thầm kết thúc các kết nối đó nên lỗi bị che. Đã sửa: `Stack` ghi nhận store đã mở và đóng khi fixture kết thúc; `create_user` đóng store trong `finally`.
- **Không kết thúc phiên nào khác:** thay `WITH (FORCE)` bằng `DROP DATABASE` thường, thử lại tối đa 30 giây khi gặp `object_in_use` (55006). Fixture kiểm tra kết nối còn mở của chính vai trò kiểm thử trước khi xóa, và báo tên kiểm thử bị rò.
- **Lộ mật khẩu trong chẩn đoán:** `RedactedDsn` (lớp con của `str`) có `repr` là `'<postgres dsn redacted>'`, nên traceback không in mật khẩu. Đã kiểm tra: giá trị vẫn dùng được như chuỗi. Log nháp có mật khẩu đã được che.
- **Nhóm bốn tệp chạy lại** (`test_auth_service`, `test_auth_api`, `test_s2_lifecycle_pg`, `test_startup`) sau sửa đổi: **94 đạt, 0 lỗi, exit 0**. Trước đó nhóm này có 2 lỗi dọn dẹp.
- **Ca mới trên PostgreSQL** (`tests/integration/test_migrations_0013_0014_pg.py`): **11 đạt**. Gồm vòng lưu trữ qua khởi động lại cho preference (0013), tên ràng buộc `ai_interactions_prompt_fingerprint_check` và `ai_interactions_dataset_version_check` (0014), và từ chối khóa preference không hợp lệ.
- **Công cụ bằng chứng cổng:** `eval/scripts/pg_gate_evidence.py` đọc JUnit XML từ một lần chạy thật và ghi `unresolved` (fail + error + skip). Báo cáo rỗng được tính là chưa giải quyết. Mới kiểm trên mẫu, chưa dùng cho cổng nào.
- **Dọn dẹp:** xóa 1 cơ sở dữ liệu `smarthome_test_*` còn sót, sau khi kiểm tên và chủ sở hữu. Hiện còn 0. Bốn cơ sở dữ liệu khác không bị động tới.
- **Dừng an toàn:** đã dừng tiến trình pytest và các monitor do phiên này khởi chạy. Không còn tiến trình kiểm thử hay observer nào chạy.

### 13.2 Chưa hoàn tất

- **Chạy toàn bộ backend có PostgreSQL sau sửa đổi:** đã dừng ở khoảng 13%, không có kết quả. Đây là lần chạy cuối còn cần.
- **Hai cổng PostgreSQL vẫn UNVERIFIED.** Chưa có bằng chứng JUnit cho nhóm migration và nhóm đồng thời. `eval/release_gates.json` chưa đổi nguồn, chỉ số và ngưỡng.
- **Ca bỏ qua còn lại:** `test_personalization_6d.py` (bỏ qua vô điều kiện, cần bản PostgreSQL), `test_confirmation_lifecycle_6b.py` (nhánh 501 cần cơ sở dữ liệu phát hành), `test_s2_09_profile_reload.py` (chỉ POSIX). Giữ nguyên.
- **3 lỗi teardown lịch sử:** đã sửa nguyên nhân trong nhóm chạy lại; chưa xác nhận trong lần chạy đầy đủ.
- **Trình duyệt (M-2):** chưa chạy lại; không có nguyên nhân mới để điều tra. Xác minh phân quyền khách ở mức API đã có: `test_a_guest_cannot_control_a_light` (403 `FORBIDDEN_ROLE`, trạng thái thiết bị không đổi) và `test_a_guest_cannot_read_the_household_command_list` (403). Thiếu marker trên trình duyệt **không** được coi là bằng chứng từ chối truy cập.
- **Số lượng kiểm thử:** thu thập 2691 mục; con số cơ sở 2689 chưa giải thích.

### 13.3 Lệnh tiếp tục

Trước khi chạy: `SMARTHOME_TEST_DATABASE_URL` phải có mặt (không in giá trị). Đặt `SMARTHOME_REQUIRE_POSTGRES=1`.

1. Chạy toàn bộ backend có PostgreSQL (kết quả cuối cùng):
   `python -m pytest -q -rfEs -p no:cacheprovider --basetemp=<thư mục tạm riêng>`
2. Bằng chứng migration 0011 đến 0014:
   `python -m pytest tests/integration/test_migrations_0013_0014_pg.py tests/integration/test_plan_lifecycle_pg.py "tests/integration/test_ai_quota_pg.py::test_migration_0007_downgrades_and_upgrades_cleanly" --junitxml=<xml>`
   rồi `python eval/scripts/pg_gate_evidence.py --junit <xml> --gate R-POSTGRES-MIGRATIONS --out eval/results/phase7a/postgres/migrations_0011_0014.json`
3. Bằng chứng đồng thời: các ca `test_concurrent_reservations_from_two_instances_never_exceed_the_limit` (`test_ai_quota_pg.py`), `test_opposite_replacements_do_not_deadlock` (`test_plan_lifecycle_pg.py`), `test_instance_lock_is_released_by_close_and_not_before` (`test_s2_lifecycle_pg.py`), `test_two_processes_same_idempotency_key_dispatch_once` và `test_two_processes_confirming_same_command_dispatch_once` (`test_persistence.py`), ghi ra `eval/results/phase7a/postgres/concurrency_0011_0014.json` với gate `R-POSTGRES-CONCURRENCY`.
4. Chỉ khi JSON có `unresolved = 0` và lần chạy không có lỗi, mới cập nhật `eval/release_gates.json` (`source`, `metric: "unresolved"`, `comparator: "=="`, `threshold: 0`), rồi chạy `eval/scripts/release_gate.py`.
5. Sau mỗi lần dừng: liệt kê `smarthome_test_*` do `smart_home_tester` sở hữu, xóa đúng tên khớp mẫu. Không dùng `FORCE`.

### 13.4 Không được nói

- Không nói PostgreSQL đã đạt đầy đủ: chưa có lần chạy đầy đủ sau sửa đổi.
- Không nói cổng PostgreSQL đã PASS.
- Không nói phân quyền khách đã kiểm trên giao diện: M-2 còn mở.
