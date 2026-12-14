# Phase 7: kiểm chứng cuối và chuẩn bị phát hành (đề xuất)

**Ngày:** 2026-12-14
**Nhánh:** `feat/v6-1-living-digital-twin` (chưa có upstream trên GitHub)
**HEAD khảo sát:** `411d404` (Phase 6F đã chấp nhận cục bộ có ngoại lệ, xem `PHASE_6F_ACCEPTANCE_ASSESSMENT.md`, mục 7.1)
**Trạng thái:** Đề xuất đã được chủ sở hữu duyệt cho 7A (D-7-1, D-7-2 chỉ đọc, D-7-4). **7A đã triển khai một phần**, kết quả và giới hạn nằm trong `PHASE_7A_ACCEPTANCE_ASSESSMENT.md`. Chưa push, chưa merge, chưa triển khai, chưa mua dịch vụ. 7B không thuộc phạm vi phiên này.

---

## 1. Tóm tắt điều hành

Phase 7 được chia thành hai phần để không làm lẫn hai câu hỏi khác nhau:

| Phần | Câu hỏi | Mục tiêu | Trạng thái hôm nay |
|---|---|---|---|
| **7A: sẵn sàng demo portfolio** | Có thể trình diễn hệ thống trung thực, trên thiết bị mô phỏng, không? | Demo chạy được, có kịch bản, có bằng chứng tái lập, nêu rõ giới hạn | **Gần sẵn sàng.** Còn 2 lỗi CI cần sửa, một số kiểm thử cần cơ sở dữ liệu, và một tác vụ vận hành có hạn ngày 2027-01-07 |
| **7B: sẵn sàng sản xuất** | Có thể đưa hệ thống vào sử dụng thật không? | Đóng đủ 13 cổng phát hành chưa xác minh | **Chưa đủ điều kiện (NOT_ELIGIBLE).** Cần thiết bị thật, mô hình AI thật có tập đánh giá độc lập, PostgreSQL, và quyết định pháp lý |

```mermaid
flowchart LR
  A["Phase 6F<br/>chấp nhận cục bộ có ngoại lệ"] --> B["Phase 7A<br/>demo portfolio"]
  B --> C{"Chủ sở hữu duyệt?"}
  C -->|Có| D["Triển khai 7A<br/>theo mục 7"]
  C -->|Chưa| E["Giữ nguyên, chờ quyết định"]
  D --> F["Phase 7B<br/>sản xuất: cần 13 mục chưa xác minh"]
  style F fill:#fde2e2,stroke:#b42318
  style B fill:#e6f4ea,stroke:#1e7b3a
```

**Kết luận ngắn:** 7A có thể hoàn tất trong phạm vi hiện tại nếu chủ sở hữu duyệt tám quyết định ở mục 9. 7B không thuộc phạm vi phiên này và không được coi là gần đạt chỉ vì 7A xanh.

---

## 2. Trạng thái kiểm chứng hôm nay (baseline 2026-12-14)

Mọi số dưới đây được chạy lại trong phiên này trên HEAD `411d404`. Không lấy từ báo cáo cũ.

| Kiểm tra | Lệnh | Kết quả | Đánh giá |
|---|---|---|---|
| Backend đầy đủ | `python -m pytest tests -q --basetemp=<thư mục ghi được>` | **2400 đạt**, 273 bỏ qua, 1 xfail, **0 lỗi** | **Đạt có giới hạn**: 254 ca bỏ qua vì thiếu `SMARTHOME_TEST_DATABASE_URL` |
| Lỗi môi trường đã loại trừ | Chạy mặc định | 37 lỗi `PermissionError` ở thư mục tạm `pytest-of-Admin` | Lỗi quyền truy cập Windows cục bộ, không phải lỗi sản phẩm. Đã xác nhận bằng `--basetemp` |
| Giao diện: kiểm kiểu | `npm run typecheck` | Đạt | Đạt |
| Giao diện: kiểm thử | `npx vitest run` | **623/623** đạt, 64 tệp | Đạt |
| Đánh giá tất định | `python eval/scripts/run_eval.py` | 55/61 theo kỳ vọng lịch sử; **61/61** theo chính sách V6 hiện tại | Đạt theo chính sách hiện hành |
| Cổng phát hành | `python eval/scripts/release_gate.py` | **23 PASS** (cục bộ), **13 UNVERIFIED** (phát hành), `NOT_ELIGIBLE` | Đúng như đã ghi nhận |
| Kiểm tra tài liệu | pytest có lọc tài liệu | 313 đạt, 7 bỏ qua | Đạt |
| Lint (CI: `ruff check .`) | `python -m ruff check .` | **1 lỗi** E501 tại `tests/unit/test_governance_evidence.py:42` (104 ký tự, giới hạn 100) | **Không đạt. CI sẽ thất bại** |
| Định dạng (CI: `ruff format --check .`) | `python -m ruff format --check .` | **1 tệp** cần định dạng lại: `docs/06_ai_engineering/PHASE_6D_PROPOSAL.md:45` | **Không đạt. CI sẽ thất bại** (cần xác minh với phiên bản ruff của CI) |
| CI trên GitHub cho HEAD | `gh run list` | Không có lần chạy nào | **Chưa xác minh**: nhánh chưa có upstream |

**Hai lỗi lint và định dạng xuất hiện từ các commit 6D và 6E.** Chúng không được phát hiện vì các phiên trước chưa chạy đủ bước lint. Đây là lý do đầu tiên của 7A: một bản phát hành không thể xanh nếu bước đầu của CI đã đỏ.

---

## 3. Mười ba cổng phát hành chưa xác minh

Đây là danh sách trung thực. Mỗi cổng được phân loại theo loại bằng chứng cần có. **Không cổng nào được tính là đạt trong 7A.** Trong 7A, chúng được trình bày như giới hạn.

```mermaid
pie showData
  title Trạng thái cổng phát hành (14/12/2026)
  "PASS cục bộ (23)" : 23
  "UNVERIFIED phát hành (13)" : 13
```

| Mã cổng | Loại bằng chứng | Thiếu gì | Phạm vi |
|---|---|---|---|
| R-REAL-INTENT | Mô hình thật | Tệp `eval/results/real_model/semantic_heldout.json` chưa tồn tại | 7B |
| R-REAL-SCOPE | Mô hình thật | Như trên | 7B |
| R-REAL-DEVICE-F1 | Mô hình thật | Như trên | 7B |
| R-REAL-PROVIDER-INTEROP | Mô hình thật | Tệp `eval/results/real_provider/interop.json` chưa tồn tại | 7B |
| R-DATASET-INDEPENDENT-REVIEW | Con người | Người đánh giá độc lập chưa kiểm bộ dữ liệu | 7B |
| R-POSTGRES-MIGRATIONS | Hạ tầng | Migration 0011 đến 0014 trên PostgreSQL | 7A có thể chạy trên PostgreSQL cục bộ (xem mục 5) |
| R-POSTGRES-CONCURRENCY | Hạ tầng | Kiểm thử đồng thời trên PostgreSQL | 7A có thể chạy; 7B cần cơ sở dữ liệu phát hành |
| R-MULTIPROCESS-REVISION | Hạ tầng | Kho revision nhiều tiến trình | 7B |
| R-RELATIVE-BASE-GATEWAY | Hạ tầng | Xác thực base tương đối qua gateway | 7B |
| R-EXTERNAL-STATE-CHANGE | Hạ tầng | Thay đổi trạng thái thiết bị bên ngoài khi thực thi | 7B |
| R-HARDWARE-GPU-MOBILE | Phần cứng | GPU thật, thiết bị di động, Firefox, Safari | 7B |
| R-ACCOUNT-DELETION | Pháp lý và quyền riêng tư | Xóa tài khoản và quyền của chủ thể dữ liệu | 7B |
| R-08-DPA | Pháp lý và quyền riêng tư | Thỏa thuận xử lý dữ liệu (DPA) với nhà cung cấp AI | 7B |

**Về bằng chứng mô hình thật có sẵn:** trên đĩa có các tệp `eval/results/real_model_latest.json`, `real_model_protocol_v2.json` và `real_model_followup_v3.json`, ghi kết quả gọi mô hình Gemini ngày 2026-12-10 và 2026-12-11 (ví dụ 7 đạt, 3 không đạt trên 10 ca, ngân sách 12 lần gọi). Các tệp này **không đáp ứng cổng**, vì cổng đọc từ đường dẫn khác và yêu cầu tập held-out. Chúng được ghi là **bằng chứng thăm dò**, không phải kết quả đạt. Các tệp `real_model_debug*.json` và `probe_ABC.json` vẫn chưa được theo dõi trong git và được giữ nguyên.

---

## 4. Triển khai, bảo mật và vận hành

### 4.1 Bản demo công khai trên Render

Cấu hình hiện có: một dịch vụ web miễn phí và một cơ sở dữ liệu PostgreSQL miễn phí, khai báo trong `render.yaml`. Môi trường `staging`, cookie an toàn, đăng nhập demo bật, dữ liệu tổng hợp, không có thiết bị thật.

```mermaid
flowchart LR
  B["Trình duyệt người xem"] -->|HTTPS| R["Render: web service miễn phí<br/>FastAPI và giao diện tĩnh"]
  R -->|mạng riêng Render| D[("PostgreSQL miễn phí<br/>không có địa chỉ công khai")]
  X["Internet"] -.->|bị chặn theo báo cáo| D
```

| # | Vấn đề | Bằng chứng | Mức độ | Hành động đề xuất |
|---|---|---|---|---|
| S-1 | **Cơ sở dữ liệu miễn phí hết hạn ngày 2027-01-07** (còn 24 ngày kể từ hôm nay). Hết hạn thì dữ liệu demo mất | `docs/10_devops/V5_RELEASE_REPORT.md`, mục 6 | **Cao, có hạn** | Chủ sở hữu quyết định: nâng gói hay tạo lại và seed lại (quyết định D-7-2) |
| S-2 | Quy tắc mạng của workspace Render vẫn liệt kê `0.0.0.0/0` ở cấp workspace. Trang CSDL ghi chặn mọi lưu lượng Internet | `V5_RELEASE_REPORT.md`, mục 6.1 | Trung bình. **Chỉ là quan sát trên giao diện**, chưa kiểm từ bên ngoài | Chủ sở hữu xác nhận; thử kết nối từ bên ngoài nếu được phép |
| S-3 | Nhánh sửa lỗi sau phát hành `fix/v5-post-release-stabilization` **chưa merge**. Bản demo có thể không khớp HEAD | `V5_RELEASE_REPORT.md`, mục 6.1 | Trung bình | Chủ sở hữu quyết định phiên bản demo (D-7-8) |
| S-4 | Thời gian khôi phục (RTO) và mức mất dữ liệu (RPO) **chưa đo**; chưa kiểm khôi phục vào một CSDL Render | `V5_RELEASE_REPORT.md`, mục 6 | Thấp cho demo, cao cho sản xuất | Ghi là giới hạn của 7A; đo ở 7B |
| S-5 | Gói miễn phí tự ngủ; lần mở đầu có thể chậm hơn 50 giây | `PUBLIC_DEMO_RENDER.md` | Thấp | Ghi trong kịch bản trình diễn: mở trước buổi |
| S-6 | Trạng thái hiện tại của URL công khai **chưa được kiểm trong phiên này** | Không có | Chưa xác minh | Chủ sở hữu cung cấp URL nếu muốn kiểm chỉ đọc |

### 4.2 Bảo mật và quản trị

Tài liệu hiện có và có thể tái sử dụng, không viết lại:

| Tài liệu | Vai trò trong Phase 7 |
|---|---|
| `docs/09_security_and_governance/SECURITY_AND_SAFETY.md` | Nguồn chính cho mục bảo mật của demo |
| `docs/09_security_and_governance/AUDIT_REPORT.md`, `HARDENING_2026-11.md` | Bằng chứng rà soát và gia cố trước đó |
| `docs/09_security_and_governance/AI_RISK_REGISTER.md` | 21 rủi ro AI (R-01 đến R-21) |
| `docs/09_security_and_governance/AI_CONTROL_EVIDENCE.md` | Bằng chứng kiểm soát AI |
| `docs/09_security_and_governance/data-ai-governance/` | Báo cáo quản trị dữ liệu và AI |

Điểm cần rà soát lại trước khi trình diễn: đăng nhập demo bật (`SMARTHOME_DEMO_LOGIN_ENABLED=true`) với ba tài khoản tổng hợp. Mật khẩu do Render sinh và không nằm trong repository. Việc rà soát này chỉ là đọc tài liệu và cấu hình; không có kiểm thử xâm nhập trong đề xuất này.

### 4.3 Docker cục bộ

Docker 29.6.1 có sẵn trên máy. CI có bước build và smoke test Docker, nhưng **chưa chạy trong phiên này**. 7A đề xuất chạy lại bước này cục bộ để có bằng chứng của HEAD đề xuất.

---

## 5. Kiểm thử PostgreSQL

PostgreSQL là hệ quản trị cơ sở dữ liệu quan hệ. Hệ thống có hai đường lưu trữ: bộ nhớ trong quá trình (dùng cho phát triển và kiểm thử nhanh) và PostgreSQL (dùng cho demo và sản xuất).

| Nguồn | Phiên bản | Trạng thái |
|---|---|---|
| CI trên GitHub (`ci.yml`) | `postgres:16` | Đã chạy trên các nhánh trước; **không có lần chạy cho HEAD này** |
| Máy cục bộ | PostgreSQL **18.3**, đang nhận kết nối ở cổng 5432 | **Đã phát hiện, chưa dùng** |
| Render | PostgreSQL miễn phí (xem mục 4.1) | Không kiểm trong phiên này |

Có **254 ca kiểm thử** bị bỏ qua vì thiếu `SMARTHOME_TEST_DATABASE_URL`. Đề xuất 7A là chạy chúng trên một cơ sở dữ liệu kiểm thử **riêng, mới**, không đụng cơ sở dữ liệu nào khác trên máy. Đây là hành động ghi dữ liệu, nên cần chủ sở hữu đồng ý (D-7-1).

---

## 6. Kịch bản trình diễn và bằng chứng AI

### 6.1 Nhà mô phỏng dùng cho demo

| Thành phần | Số lượng | Ghi chú |
|---|---|---|
| Phòng | 2 | Phòng khách, phòng ngủ (tầng 1) |
| Thiết bị mô phỏng | 10 | Đèn, rèm, điều hòa, tivi, cảm biến, khóa, bình nóng lạnh |
| Vai trò | 3 | Chủ nhà, thành viên, khách |
| Nguồn | `src/smarthome/demo_home.py` | Chỉ mô phỏng, không có thiết bị thật |

### 6.2 Kịch bản đề xuất (bảy kịch bản)

```mermaid
sequenceDiagram
  participant U as Người xem
  participant A as Trợ lý
  participant P as Chính sách và xác nhận
  participant S as Thiết bị mô phỏng
  U->>A: Tắt đèn phòng khách
  A->>P: Đề xuất kế hoạch
  P-->>U: Yêu cầu xác nhận
  U->>P: Xác nhận
  P->>S: Thực thi qua đường duy nhất
  S-->>U: Kết quả đã xác nhận
```

| # | Kịch bản | Mục đích trình diễn | Bằng chứng hiện có | Trạng thái |
|---|---|---|---|---|
| K1 | Chủ nhà đăng nhập, xem nhà mẫu 2D và 3D | Giao diện và mô hình 3D | Ảnh trong `docs/04_ui_ux_and_frontend/assets/v6-1-living/` (chưa theo dõi) | Có bằng chứng ảnh; **cần chạy lại trên demo** |
| K2 | Bật tắt đèn bằng nút | Điều khiển trực tiếp | UI_V2_RELEASE_GATE: 24/24 kiểm tra trình duyệt | Có bằng chứng |
| K3 | Trợ lý: "tắt đèn phòng khách" → xác nhận → kết quả | Luồng xác nhận đầy đủ | Phase 6B, 6C đánh giá kịch bản | Có bằng chứng mô phỏng |
| K4 | Khách yêu cầu tắt đèn | Phân quyền (S7 trong Phase 6A) | Kiểm thử phân quyền | Có bằng chứng mô phỏng |
| K5 | "Bật lại đèn đó" | Ngữ cảnh ngắn hạn (6C) | Đánh giá 6C chấp nhận cục bộ | Có bằng chứng kịch bản |
| K6 | Sở thích nhiệt độ điều hòa cá nhân | Cá nhân hóa (6D), có nguồn gốc | Đánh giá 6D chấp nhận cục bộ | Có bằng chứng kịch bản |
| K7 | Trang quản trị AI hiển thị kết quả đã xác nhận, thất bại, chưa xác minh | Quản trị và minh bạch (6E) | Ảnh `phase4e-governance-*` (chưa theo dõi) | Có ảnh; **cần chọn lọc và commit** (D-7-6) |

**Ràng buộc trình diễn:** mọi kịch bản chạy trên thiết bị mô phỏng. Không khẳng định mô hình thật đạt độ chính xác nào. Các kịch bản dùng bộ định tuyến xác định hoặc mô hình thật phải được ghi nhãn rõ.

### 6.3 Bằng chứng AI theo mức

| Mức | Ý nghĩa | Ví dụ trong dự án | Được trình bày như |
|---|---|---|---|
| Tất định | Kết quả lặp lại được, không gọi mô hình | Bộ định tuyến 6A, kiểm thử 6C, 6D | Bằng chứng kỹ thuật |
| Kịch bản | Kịch bản có kỳ vọng, chạy trên mô phỏng | Đánh giá 6B, 6C, 6D | Bằng chứng có giới hạn |
| Mô hình thật (thăm dò) | Gọi Gemini thật, số lượng nhỏ | `real_model_latest.json`, 7/10 | **Không phải đạt**, không dùng để khẳng định độ chính xác |
| Mô hình thật (phát hành) | Tập held-out, ngưỡng đã đặt | Chưa có | 7B |

---

## 7. Kế hoạch đề xuất (sau khi duyệt)

Các bước được sắp theo phụ thuộc. Kích thước: S (nhỏ, vài tệp), M (vừa), L (lớn).

```mermaid
flowchart TD
  A1["7A-1 Sửa lint và định dạng<br/>(2 lỗi, S)"] --> A2["7A-2 Chạy PostgreSQL trên DB test riêng<br/>(254 ca, M)"]
  A1 --> A3["7A-3 Docker build và smoke cục bộ<br/>(M)"]
  A2 --> A4["7A-4 Hồi quy tích hợp<br/>và bằng chứng tái lập (M)"]
  A3 --> A4
  A4 --> A5["7A-5 Kịch bản trình diễn K1 đến K7<br/>và sơ đồ kiến trúc (M)"]
  A5 --> A6["7A-6 Báo cáo 7A, cập nhật 4 báo cáo trung tâm (S)"]
  A6 --> A7["7A-7 Kiểm tra demo công khai, chỉ đọc<br/>nếu chủ sở hữu cho URL (S)"]
  A7 --> G{"Chủ sở hữu duyệt 7A"}
  G --> B1["7B: đóng 13 cổng chưa xác minh<br/>(ngoài phạm vi phiên này)"]
```

| Bước | Việc làm | Bằng chứng đầu ra | Phụ thuộc |
|---|---|---|---|
| 7A-1 | Sửa `test_governance_evidence.py:42` (xuống dưới 100 ký tự). Định dạng `PHASE_6D_PROPOSAL.md:45` nếu CI yêu cầu | Lint và định dạng xanh cục bộ | Không |
| 7A-2 | Chạy PostgreSQL trên cơ sở dữ liệu kiểm thử mới, xóa sau khi xong | Số liệu 254 ca, hoặc lỗi được ghi | D-7-1 |
| 7A-3 | Build Docker và smoke test như CI | Log và mã thoát | Không |
| 7A-4 | Chạy lại toàn bộ kiểm thử, đánh giá, cổng phát hành; ghi commit HEAD | Tệp JSON kết quả trong `eval/results/phase7a/` | 7A-1, 7A-2, 7A-3 |
| 7A-5 | Viết kịch bản trình diễn bằng tiếng Việt, có ảnh và sơ đồ; chọn ảnh | `docs/08_quality_assurance/PHASE_7A_DEMO_WALKTHROUGH.md` | 7A-4, D-7-6, D-7-7 |
| 7A-6 | Báo cáo 7A theo mẫu; cập nhật `PROJECT_STATUS`, `PROJECT_SUMMARY`, `DECISION_REGISTER`, `SYSTEM_WALKTHROUGH`, `LEARNING_GUIDE` | Báo cáo có liên kết bằng chứng | 7A-5 |
| 7A-7 | Kiểm tra chỉ đọc URL demo nếu có | Ghi nhận trạng thái và thời điểm | Cần URL và đồng ý (D-7-2) |

**Ranh giới:** 7A không thêm tính năng, không đổi kiến trúc, không đổi ngưỡng trong `eval/release_gates.json`, không hạ cổng, không push, không merge, không triển khai.

---

## 8. Ranh giới 7A và 7B

| Nội dung | 7A (demo portfolio) | 7B (sản xuất) |
|---|---|---|
| Thiết bị | Mô phỏng. Ghi rõ "không có thiết bị thật" | Thiết bị thật được kiểm trong buổi kiểm chứng có quy trình an toàn |
| Mô hình AI | Trình bày bằng chứng theo mức (mục 6.3) | Cổng `real_model` đạt với tập held-out |
| Hiệu năng 3D | SwiftShader, ghi rõ | GPU thật, thiết bị di động |
| Cơ sở dữ liệu | Kiểm thử PostgreSQL cục bộ; demo trên Render | Migration và đồng thời trên cơ sở dữ liệu phát hành |
| Pháp lý | Không khẳng định tuân thủ | DPA, xóa tài khoản, đánh giá pháp lý |
| Được phép nói | "Mô phỏng, dữ liệu tổng hợp, có bằng chứng kịch bản" | Chỉ khi đủ 13 cổng đạt |
| Không được nói | "Điều khiển thiết bị thật", "AI chính xác", "tuân thủ pháp luật" | — |

---

## 9. Quyết định cần chủ sở hữu

Mỗi quyết định có khuyến nghị. Nếu không có phản hồi, phiên sau sẽ không triển khai các bước phụ thuộc vào quyết định đó.

| Mã | Câu hỏi | Khuyến nghị | Ảnh hưởng |
|---|---|---|---|
| D-7-1 | Cho phép chạy 254 ca PostgreSQL trên PostgreSQL 18.3 cục bộ, bằng một cơ sở dữ liệu kiểm thử mới và xóa sau khi xong? | **Đồng ý** | Mở khóa 7A-2 |
| D-7-2 | Bản demo Render: nâng gói hay tạo lại cơ sở dữ liệu trước 2027-01-07? Chủ sở hữu có muốn cho phép kiểm chỉ đọc URL demo không? | Quyết định trước khi trình diễn | 7A-7, rủi ro S-1 |
| D-7-3 | Có cần chạy lại mô hình Gemini thật trong 7A không? (Mặc định: không. Nếu có: ngân sách và khóa do chủ sở hữu cấp) | **Không** trong 7A; để 7B | Chi phí, phạm vi bằng chứng |
| D-7-4 | Cho phép sửa lint và định dạng (2 tệp, thay đổi nhỏ) như một phần của 7A? | **Đồng ý** | 7A-1 |
| D-7-5 | Nhánh chưa có upstream: giữ local đến khi chủ sở hữu quyết định push? | **Giữ local** | Không push trong 7A |
| D-7-6 | Ảnh giao diện chưa theo dõi (`phase4b-*`: 10 tệp; `phase4e-*`: 5 tệp): commit có chọn lọc làm bằng chứng demo? | Commit **có chọn lọc** sau khi chủ sở hữu xem | 7A-5 |
| D-7-7 | Kịch bản trình diễn: bảy kịch bản (K1 đến K7) hay rút gọn còn năm? | **Bảy**, vì K3 đến K7 là phần đặc trưng nhất của dự án | 7A-5 |
| D-7-8 | Phiên bản demo: có merge `fix/v5-post-release-stabilization` trước khi trình diễn? | Chủ sở hữu quyết định; phiên này không merge | Rủi ro S-3 |

---

## 10. Giới hạn kế thừa

Các giới hạn sau được mang sang Phase 7 và phải được nêu trong mọi tài liệu trình diễn:

1. Toàn bộ số liệu 3D là SwiftShader (render bằng CPU), không phải GPU thật. Mục tiêu 30 fps **chưa xác nhận**.
2. Hai mục tiêu tải và dung lượng của Phase 6F **không đạt** và được ghi là ngoại lệ đã chấp nhận (E-6F-1, E-6F-2).
3. Hồi quy thời gian đến khung hình đầu (E-6F-3) và chênh lệch ảnh 0,32% còn lại (E-6F-4) **chưa được chẩn đoán**.
4. Nguồn gốc các thay đổi trong `ModelPage.tsx` và `HouseScene.tsx` **không xác lập được độc lập**. Hồ sơ nằm ở `PHASE_6F_ACCEPTANCE_ASSESSMENT.md`, mục 9.1.
5. Mô hình thật chỉ có bằng chứng thăm dò; không có tập held-out đạt ngưỡng.
6. Không có thiết bị vật lý nào được điều khiển trong bất kỳ bước nào của đề xuất này.

---

## 11. Tái lập

Các lệnh dưới đây là lệnh mà phiên này đã chạy, cùng hai điều kiện môi trường:

```text
python -m pip install -e ".[dev]"
python -m pytest tests -q --basetemp=<thư mục tạm ghi được>
python -m ruff check .
python -m ruff format --check .
python eval/scripts/run_eval.py
python eval/scripts/release_gate.py --json-out <tệp JSON mới>
cd web && npm run typecheck && npx vitest run
```

- **Điều kiện 1 (Windows):** thư mục tạm mặc định có thể bị từ chối quyền, gây 37 lỗi giả. Dùng `--basetemp`.
- **Điều kiện 2 (PostgreSQL):** đặt `SMARTHOME_TEST_DATABASE_URL` trỏ tới cơ sở dữ liệu kiểm thử riêng để chạy 254 ca.

---

## 12. Tài liệu và bằng chứng sẽ tạo hoặc cập nhật

| Loại | Đường dẫn | Trạng thái |
|---|---|---|
| Đề xuất này | `docs/08_quality_assurance/PHASE_7_VALIDATION_RELEASE_PROPOSAL.md` | Đã viết, chờ duyệt |
| Bằng chứng nguồn gốc 6F | `eval/results/performance_6f/provenance/` | Đã lưu |
| Kịch bản trình diễn | `docs/08_quality_assurance/PHASE_7A_DEMO_WALKTHROUGH.md` | Chưa tạo |
| Báo cáo 7A | `docs/08_quality_assurance/PHASE_7A_DEMO_READINESS_REPORT.md` | Chưa tạo |
| Bằng chứng tái lập | `eval/results/phase7a/` | Chưa tạo |
| Báo cáo trung tâm | `reports/PROJECT_STATUS.md`, `PROJECT_SUMMARY.md`, `DECISION_REGISTER.md`, `SYSTEM_WALKTHROUGH.md`, `LEARNING_GUIDE.md` | Đã cập nhật phần đề xuất |

---

## 13. Hành động tiếp theo

1. **Chủ sở hữu duyệt mục 9** (tối thiểu D-7-1, D-7-2, D-7-4). Các quyết định còn lại có khuyến nghị và có thể chấp nhận mặc định.
2. Sau khi duyệt, phiên triển khai bắt đầu từ 7A-1 theo thứ tự mục 7.
3. Phiên này **không** triển khai 7A, không push, không merge, không triển khai, không chạy PostgreSQL trên máy cục bộ.
