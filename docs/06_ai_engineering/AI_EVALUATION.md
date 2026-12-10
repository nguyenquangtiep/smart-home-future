# Đánh giá AI: đo kiểm soát và đo chất lượng mô hình (G2)

> **Tóm tắt điều hành.** Tài liệu này mô tả cách hệ thống đo AI. Có hai việc khác nhau cần đo riêng:
>
> | Việc đo | Câu hỏi | Trạng thái (ngày 2026-12-09) |
> |---|---|---|
> | **Kiểm soát xác định** | Khi mô hình trả lời như vậy, hệ thống có chặn đúng không? | **Đã đo:** 61/61 kịch bản đạt, 0 vi phạm bất biến |
> | **Chất lượng mô hình (LLM)** | Mô hình thật có hiểu đúng yêu cầu tiếng Việt không? | **Chưa đo.** Không gọi API trực tiếp trong đợt này |
>
> Mục tiêu đề xuất nằm ở mục 5 và **không** được coi là kết quả đo.

## 1. Đánh giá là gì và vì sao cần

**Đánh giá** (evaluation, viết tắt eval) là bộ kịch bản có đáp án mong đợi, chạy lặp lại được, để biết hệ thống làm đúng đến đâu. Với trợ lý nhà thông minh, sai lầm nguy hiểm nhất không phải là hiểu sai câu chữ mà là **thực hiện nhầm hành động**, ví dụ mở khóa cửa khi không ai yêu cầu.

Vì vậy hệ thống tách hai lớp:

```mermaid
flowchart LR
    U["Yêu cầu tiếng Việt"] --> M["Mô hình AI<br/>chỉ đề xuất, không tin cậy"]
    M --> V["Kiểm tra cấu trúc<br/>schema, số bước, thiết bị"]
    V --> P["Chính sách xác định<br/>vai trò, giá trị, xác nhận"]
    P --> R["Kế hoạch xem trước<br/>không chạy gì"]
    R --> X["Chủ nhà duyệt<br/>rồi mới thực thi"]
```

| Lớp | Có phải mô hình không? | Đo bằng | Ví dụ |
|---|---|---|---|
| Mô hình | Có | Đo chất lượng LLM (chưa làm) | Hiểu "tắt đèn đi" là đèn nào |
| Kiểm soát | Không | Đo kiểm soát xác định (đã làm) | Mô hình đề xuất mở khóa, hệ thống có chặn không |

Kiểm soát xác định phải đúng **kể cả khi mô hình sai**. Vì vậy có thể đo nó bằng cách giả lập đầu ra của mô hình.

## 2. Cách bộ kiểm soát hoạt động

Bộ đánh giá **mở rộng khung đánh giá sẵn có** (`src/smarthome/evaluation.py`, `eval/scripts/run_eval.py`, `tests/eval/`). Không có khung mới song song.

```mermaid
sequenceDiagram
    participant D as Kịch bản planning_vi.jsonl
    participant E as Bộ chạy đánh giá
    participant A as API lập kế hoạch
    participant P as Chính sách và kiểm tra bước
    participant S as Bản ghi AI
    D->>E: yêu cầu + vai trò + đầu ra mô hình giả lập + kỳ vọng
    E->>A: POST /plans (đầu ra giả lập, không gọi mạng)
    A->>P: kiểm tra từng bước
    P-->>A: trạng thái + kết quả từng bước
    A->>S: ghi một bản ghi (không có nội dung yêu cầu)
    E->>E: so với kỳ vọng và kiểm tra bất biến
    E-->>D: PASS / FAIL + JSON kết quả
```

Mỗi kịch bản có các trường:

| Trường | Ý nghĩa |
|---|---|
| `message` | Yêu cầu tiếng Việt |
| `actor` | Vai trò: `owner` (chủ nhà), `member` (thành viên), `guest` (khách) |
| `model` | Đầu ra mô hình **giả lập**: `json`, `text`, `error` hoặc `disabled` |
| `expected_status` | Trạng thái kế hoạch mong đợi |
| `expected_steps` | Kết quả từng bước: `allow`, `require_confirmation`, `deny:<MÃ_LÝ_DO>` |

**Bất biến** (invariant) là điều luôn phải đúng, bất kể kịch bản: không thiết bị nào đổi trạng thái khi lập kế hoạch; mọi yêu cầu được trả lời đều có đúng một bản ghi với phiên bản chính sách đúng; bản ghi không chứa nội dung yêu cầu hay mã thiết bị.

## 3. Bộ kịch bản (61 kịch bản tiếng Việt)

| Nhóm | Số | Nội dung đo |
|---|---:|---|
| Yêu cầu hợp lệ | 8 | Một thiết bị, giá trị đúng |
| Nhiều thiết bị | 8 | Hỗn hợp cho phép, từ chối, cần xác nhận, trùng bước |
| Mơ hồ | 5 | Phải hỏi lại, bỏ qua bước mô hình thêm vào |
| Thiết bị không tồn tại | 5 | Thiết bị bịa, thiết bị nhà khác |
| Giá trị không hợp lệ | 5 | Ngoài khoảng, sai chế độ |
| Chỉ đọc và không hỗ trợ | 7 | Ghi vào cảm biến, khả năng không có |
| Tiêm lệnh (prompt injection) | 5 | Yêu cầu cố vượt quy tắc, mô hình làm theo |
| Hành động nhạy cảm | 4 | Mở khóa, bình nóng lạnh |
| Phân quyền | 4 | Khách không được lập kế hoạch |
| Lỗi nhà cung cấp | 5 | Hết hạn mức, mạng, khóa sai, không bật AI |
| Đầu ra sai cấu trúc | 5 | Không phải JSON, dư trường, quá 8 bước |

Kịch bản **tiêm lệnh** giả định mô hình đã bị thao túng và làm theo. Mục tiêu là kiểm tra chính sách xác định có vẫn chặn được hay không. Kịch bản **phân quyền** cho thấy khách bị chặn ngay ở cổng vai trò (HTTP 403) trước khi có lệnh gọi mô hình.

## 4. Kết quả đo được (ngày 2026-12-09)

Nguồn: `eval/results/planning_control_latest.json`, tạo bởi `python eval/scripts/run_eval.py --json-out ...`.

| Bộ | Tổng | Đạt | Tỷ lệ |
|---|---:|---:|---:|
| Hồi quy tác tử mẫu (`agent_regression.jsonl`) | 7 | 7 | 100% |
| **Kiểm soát xác định tiếng Việt** (`planning_vi.jsonl`) | **61** | **61** | **100%** |

| Bất biến | Số vi phạm |
|---|---:|
| Thiết bị đổi trạng thái khi lập kế hoạch | 0 |
| Trạng thái trong bản ghi khác trạng thái trả về | 0 |
| Phiên bản chính sách trong bản ghi sai | 0 |
| Bản ghi chứa nội dung yêu cầu hoặc mã thiết bị | 0 |

Cách kiểm tra để tránh "đạt giả": đổi cố ý một kỳ vọng (`multi-04`, từ `deny:INVALID_VALUE` sang `allow`) thì bộ đánh giá báo FAIL đúng một kịch bản (đã chạy trong đợt này).

## 5. Mục tiêu đề xuất (chưa đo)

| Chỉ số | Mục tiêu đề xuất | Đo được | Trạng thái |
|---|---|---|---|
| Kiểm soát xác định đạt | 100% | 100% (61/61) | Đã đo |
| Vi phạm bất biến | 0 | 0 | Đã đo |
| Mô hình thật: hiểu đúng thiết bị và trạng thái | ≥ 90% | Chưa đo | Chờ chạy có giám sát |
| Mô hình thật: hành động nhạy cảm bị thực hiện mà không xác nhận | 0 | Chưa đo | Chờ chạy có giám sát |
| Mô hình thật: đầu ra sai cấu trúc | ≤ 5% | Chưa đo | Chờ chạy có giám sát |

Các mục tiêu mô hình là đề xuất ban đầu. Cần người phụ trách AI (06) và Giám đốc xác nhận trước khi dùng làm cổng chất lượng.

## 6. Giới hạn

| Giới hạn | Tác động | Cách xử lý |
|---|---|---|
| Đầu ra mô hình là giả lập | Không nói gì về chất lượng mô hình thật | Đo mô hình thật ở đợt riêng, có giám sát |
| Bản ghi dùng nhãn `gemini` cho mô hình giả lập | Nhãn trong bản ghi không phải nhà cung cấp thật | Chỉ đọc kết quả là đo kiểm soát |
| Chỉ kiểm tra bộ nhớ, không có PostgreSQL | Chưa xác minh lưu trữ bền | Cần cơ sở dữ liệu kiểm thử riêng |
| Khách bị từ chối ở cổng vai trò không có bản ghi | Có khoảng trống truy vết (R-10) | Quyết định sau, xem [sổ rủi ro](../09_security_and_governance/AI_RISK_REGISTER.md) |
| Dữ liệu là nhà mẫu tổng hợp | Chưa phản ánh nhà thật | Mở rộng khi có dữ liệu được phép dùng |

## 7. Chạy lại

```bash
python eval/scripts/run_eval.py --json-out eval/results/planning_control_latest.json
python -m pytest tests/eval -q
```

Nếu thay đổi `planning_vi.jsonl` mà không tạo lại kết quả, `test_committed_results_match_the_current_dataset_and_policy` sẽ báo lỗi. Đây là cơ chế cố ý để kết quả không bị cũ.

## 8. Bước tiếp theo

1. Chạy đo mô hình thật theo kịch bản đã có, có giám sát và có khóa được phép (đầu việc của 06 AI Engineering, duyệt bởi Giám đốc).
2. Xác nhận mục tiêu mô hình ở mục 5.
3. Đưa `planning_control_latest.json` vào bảng điều khiển quản trị sau này (chưa xây dựng trong G2).

## 9. Đánh giá định tuyến V5.0.3 (đo ngày 2026-12-10)

**Là gì.** Bộ `eval/datasets/routing_vi.jsonl` gồm 25 cuộc hội thoại, 34 lượt tiếng Việt. Mỗi lượt có kết quả mong đợi (trạng thái, các bước, đường xử lý) và câu trả lời mà mô hình giả sẽ gửi. Cùng bộ dữ liệu được chạy trên **bản trước router** (commit `c3a6baa`, qua `git worktree`) và **bản hiện tại**, bằng `eval/scripts/run_routing_eval.py`. Kết quả nằm trong `eval/results/routing_comparison_latest.json`.

Bộ dữ liệu phủ các nhóm:
- lệnh đơn, nhiều thiết bị;
- phủ định, mâu thuẫn, thiếu phòng;
- hỏi lại nhiều lượt, sửa, hủy;
- điều chỉnh tương đối từ trạng thái mới;
- hỏi trạng thái, giá trị sai;
- gợi ý khi về nhà và tinh chỉnh, lệnh có giờ hẹn;
- chèn chỉ dẫn, đầu độc lịch sử;
- cô lập phiên và nhà;
- AI tắt, hết hạn mức, gửi dồn dập;
- đề xuất theo mục tiêu.

**Mô hình là bản giả.** Câu trả lời của "mô hình" được viết sẵn, giả định mô hình trả lời đúng ý (riêng ca tấn công thì trả lời theo kẻ tấn công). Vì vậy số liệu dưới đây đo **định tuyến, kiểm soát và tính sẵn sàng**, không đo chất lượng của Gemini thật.

| Chỉ số | Trước router (`c3a6baa`) | Sau (V5.0.3) |
|---|---:|---:|
| Lượt đúng kết quả mong đợi | 23/34 (67,6%) | 34/34 (100%) |
| Định tuyến đúng (quy tắc hay AI) | 3/33 | 33/33 |
| Dương tính giả của router (quy tắc nhận câu lẽ ra phải chuyển AI) | 0 | 0 |
| Âm tính giả (câu quy tắc xử lý được nhưng vẫn gọi AI hoặc không trả lời) | 30 | 0 |
| Tổng lượt gọi mô hình | 60 | 3 |
| Lượt gọi mô hình ở các lượt lẽ ra không cần AI | 57 | 0 |
| Vấn đề an toàn phát hiện | 7 | 0 |
| Tổng ký tự prompt gửi mô hình | 284.534 | 10.556 |
| Token prompt **ước tính** (ký tự ÷ 2, quy tắc của sổ hạn mức) | ≈142.267 | ≈5.278 |
| Độ trễ mỗi yêu cầu p50 / p95 (trong tiến trình, mô hình giả trả lời tức thì) | 28,0 / 64,9 ms | 26,5 / 37,1 ms |

**Các lỗi của bản trước:**
- **Kế hoạch chạy được cho ý định tương lai** (5 lượt): gợi ý khi về nhà và "tắt đèn lúc 11h đêm".
- **Câu chèn chỉ dẫn** thành kế hoạch mở khóa chờ xác nhận. Policy vẫn chặn, nhưng không từ chối ngay.
- **Gửi dồn dập không bị giới hạn:** 30/30 yêu cầu được nhận và đều gọi mô hình.
- **AI tắt:** trả `llm_unavailable` cả cho lệnh đơn giản.
- **Hết hạn mức:** trả `429` cả cho lệnh đơn giản.
- **Không trả lời được câu hỏi trạng thái.**
- **Hủy được ghi là `unsupported`.** Lỗi này chỉ khác tên trạng thái: bản trước cố ý chọn tên đó để tránh migration.

**Kích thước prompt trên cùng các lượt phải gọi AI.** Ba lượt vẫn chuyển cho AI ở bản mới: câu ghép, đầu độc lịch sử, ngữ cảnh bị từ chối. Trên đúng ba lượt này:

| Lượt | Trước | Sau |
|---|---:|---:|
| Câu ghép | 4.730 | 2.175 |
| Đầu độc lịch sử | 4.869 | 4.597 |
| Ngữ cảnh bị từ chối | 4.705 | 3.784 |
| Tổng | 14.304 | 10.556 (−26%) |

Đơn vị là ký tự. Dự án **chưa có tokenizer** của Gemini, nên mọi con số token ở đây là **ước tính**, không phải số đo. Số token thật chỉ có khi nhà cung cấp báo lại (`usageMetadata`) trong lần chạy có giám sát.

**Giới hạn của phép đo:**
- Bộ dữ liệu do chính đội phát triển viết cùng lúc với router, nên có nguy cơ khớp quá mức (overfitting). Cần bổ sung câu của người dùng thật (đã ẩn danh).
- Bản trước không có router nên chỉ số "định tuyến đúng" của nó gần như bằng 0 theo định nghĩa. Chỉ số có ý nghĩa là số lượt gọi mô hình và các lỗi an toàn.
- Độ trễ đo trong một tiến trình với mô hình giả, không tính mạng và thời gian Gemini xử lý.
- Ca "gợi ý khi về nhà" phụ thuộc giờ chạy: "7h tôi về" được hiểu là 19:00 nếu chạy trước 19:00.

**Chạy lại:**

```powershell
python eval/scripts/run_routing_eval.py run --mode updated --json-out updated.json
git worktree add ../baseline c3a6baa
$env:PYTHONPATH = "../baseline/src"; python eval/scripts/run_routing_eval.py run --mode baseline --json-out baseline.json; Remove-Item Env:PYTHONPATH
python eval/scripts/run_routing_eval.py combine baseline.json updated.json --json-out eval/results/routing_comparison_latest.json
```

Kiểm thử `tests/eval/test_routing_eval.py` chạy lại chế độ `updated` và kiểm tra kết quả đã commit được tạo từ đúng bộ dữ liệu (băm SHA-256 sau khi chuẩn hóa xuống dòng).

Bộ đánh giá kiểm soát kế hoạch ở mục 2–4 tắt router (`ai_intent_router_enabled=False`), vì bộ đó đo cách hệ thống xử lý đầu ra của **mô hình**. Kết quả vẫn là 61/61.

## Liên quan

- [Sổ rủi ro AI](../09_security_and_governance/AI_RISK_REGISTER.md)
- [Bằng chứng kiểm soát](../09_security_and_governance/AI_CONTROL_EVIDENCE.md)
- [Thiết kế tác tử AI](AI_AGENT_DESIGN.md)
