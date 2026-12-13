# Phase 6E: đề xuất quản trị và đánh giá AI (chờ duyệt)

**Ngày:** 2026-12-13. **Trạng thái:** đề xuất, **chưa triển khai**. Chờ chủ dự án duyệt trước khi thay đổi mã lõi.
**Đầu vào:** `PHASE_6E_GOVERNANCE_INVENTORY.md`.

## 1. Tóm tắt điều hành

Phase 6E không xây lại quản trị AI. Dự án đã có sổ rủi ro, chuỗi kiểm soát, bản ghi tương tác, bộ đánh giá có kịch bản và bộ chạy mô hình thật có cổng an toàn. Phase 6E làm ba việc:

1. **Cổng phát hành có máy kiểm:** một bộ kiểm gom các kết quả đã có, theo phiên bản, và trả đạt/không đạt theo quy tắc đã duyệt.
2. **Truy vết phiên bản:** ghi dấu vân tay prompt, phiên bản bộ dữ liệu và phiên bản bộ đánh giá vào bản ghi tương tác, không ghi nội dung.
3. **Quản trị bộ dữ liệu và rủi ro:** nhật ký thay đổi bộ dữ liệu, tách tập giữ lại, bổ sung rủi ro cho cá nhân hóa, và đối chiếu bằng chứng kiểm soát.

Phần đo mô hình thật, người đánh giá độc lập, PostgreSQL và DPA **không** thuộc phạm vi đóng được bằng mã. Chúng vẫn là yêu cầu phát hành mở, và Phase 6E chỉ chuẩn bị để chúng có thể được thực hiện có kiểm soát.

## 2. Sơ đồ luồng quản trị đề xuất

```mermaid
flowchart TD
    D[Bộ dữ liệu có phiên bản và băm] --> R[Bộ chạy đánh giá]
    P[Prompt và schema công cụ có băm] --> R
    R --> T[Kết quả theo phiên bản bộ dữ liệu và bộ đánh giá]
    R --> I[Bản ghi tương tác có dấu vân tay prompt]
    T --> G{Bộ kiểm cổng phát hành}
    G -->|đạt| OK[Đủ điều kiện xem xét]
    G -->|không đạt| BLK[Chặn, ghi lý do]
    OK --> H[Chủ dự án quyết định]
```

Sơ đồ cho thấy: cổng chỉ đọc kết quả đã có và không chạy mô hình. Quyết định cuối vẫn thuộc chủ dự án.

## 3. Phạm vi bounded

| Gói | Nội dung | Tái sử dụng | Mới |
|---|---|---|---|
| 6E-1 Cổng phát hành | Bộ kiểm đọc các tệp kết quả theo phiên bản, kiểm tra bộ đếm an toàn bằng 0, kiểm tra mỗi bộ bắt buộc có phiên bản, và xuất báo cáo đạt/không đạt | Các tệp `eval/results`, các bộ chạy hiện có | Một bộ kiểm và một tệp quy tắc cổng |
| 6E-2 Truy vết phiên bản | Băm system prompt và schema công cụ; ghi băm, phiên bản bộ dữ liệu và bộ đánh giá vào tương tác AI | `AiInteraction`, `policy_version` | Trường mới, cần migration |
| 6E-3 Rủi ro và bằng chứng | Thêm rủi ro cá nhân hóa; đối chiếu `AI_CONTROL_EVIDENCE.md` với 6B đến 6D | `AI_RISK_REGISTER.md` | Cập nhật tài liệu |
| 6E-4 Quản trị bộ dữ liệu | Nhật ký thay đổi bộ dữ liệu có lý do; quy định tập giữ lại; kiểm tra băm | Bộ dữ liệu đã có | Tệp nhật ký và kiểm tra |
| 6E-5 Kế hoạch đỏ đội | Kế hoạch chạy có ủy quyền cho mô hình thật; **không chạy** trong Phase 6E | Bộ tiêm lệnh, bộ đối kháng | Tài liệu |

Ngoài phạm vi: đo mô hình thật, quy đổi chi phí tiền tệ, học hành vi, giám sát vận hành, quyền chủ thể dữ liệu đầy đủ.

## 4. Thiết kế chi tiết

### 4.1 Cổng phát hành (6E-1)

- **Đầu vào:** các tệp kết quả đã ghi trong `eval/results` và tệp quy tắc cổng (`eval/release_gates.json`, do chủ dự án duyệt).
- **Quy tắc:** mỗi bộ bắt buộc phải có bản ghi; bộ đếm an toàn phải bằng 0; phiên bản bộ dữ liệu và bộ đánh giá phải khớp quy tắc; kết quả mô hình thật và kết quả tất định phải được báo cáo tách riêng, không cộng gộp.
- **Đầu ra:** báo cáo đạt/không đạt, liệt kê từng bộ, và lý do chặn.
- **Không làm:** không chạy lại đánh giá, không đổi kỳ vọng, không gọi mô hình.
- **Ví dụ:** bộ cá nhân hóa 1.0.1 đạt 19/19 với bộ đếm an toàn bằng 0; bộ chạy mô hình thật không có kết quả nên bị ghi là "chưa kiểm chứng", không phải đạt.

### 4.2 Truy vết phiên bản (6E-2)

- **Thêm:** `prompt_fingerprint` (băm SHA-256 rút gọn, 16 ký tự), `dataset_version` và `evaluator_version` khi có, trong bản ghi tương tác.
- **Không lưu:** nội dung prompt, nội dung yêu cầu, hay tham số thiết bị dạng thô. Chỉ lưu băm (nguyên tắc R-09).
- **Migration:** thêm cột nullable qua migration 0014, có tệp down. Bản ghi cũ giữ giá trị rỗng và **không bị điền lại**.
- **Kiểm thử:** kiểm tra băm thay đổi khi prompt thay đổi; kiểm tra không có chuỗi prompt trong bản ghi; kiểm tra bản ghi cũ vẫn đọc được.
- **Giới hạn:** PostgreSQL migration chưa được kiểm chứng và là yêu cầu phát hành mở.

### 4.3 Rủi ro và bằng chứng (6E-3)

- Thêm **R-20:** dữ liệu sở thích bị dùng sai, bị rò rỉ sang nhà cung cấp, hoặc áp dụng cho kế hoạch đã cũ. Kiểm soát: xem Phase 6D.
- Thêm **R-21:** nhãn "đã đánh giá" bị hiểu nhầm là đã có người độc lập xem xét. Kiểm soát: trạng thái `authored_unreviewed` và báo cáo ghi rõ.
- Đối chiếu `AI_CONTROL_EVIDENCE.md`: mỗi kiểm soát phải trỏ tới một kiểm thử hoặc một bằng chứng cụ thể, và ghi rõ khi bằng chứng chỉ là kịch bản.

### 4.4 Quản trị bộ dữ liệu (6E-4)

- **Nhật ký thay đổi:** mỗi phiên bản bộ dữ liệu có một dòng: phiên bản, băm, lý do, người đề xuất, ngày.
- **Tập giữ lại:** chủ dự án chỉ định các ca giữ lại trước khi tinh chỉnh; các ca này không được dùng để sửa bộ quy tắc.
- **Kiểm tra băm:** bộ chạy đánh giá so băm bộ dữ liệu với nhật ký, và từ chối nếu không khớp.
- **Quy tắc không sửa kỳ vọng sau khi xem kết quả** được đưa vào tài liệu quy trình, kèm yêu cầu phát hành phiên bản mới có lý do.

### 4.5 Kế hoạch đỏ đội (6E-5)

Chỉ viết kế hoạch: danh mục tấn công, tiêu chí đạt/không đạt, điều kiện ủy quyền, và cam kết không ghi đè bằng chứng. Việc chạy cần khóa hợp lệ và ủy quyền riêng, không thuộc Phase 6E.

## 5. Rủi ro và kiểm soát

| Rủi ro | Kiểm soát |
|---|---|
| Cổng trở thành số đẹp được chọn | Quy tắc cổng duyệt trước; báo cáo liệt kê mọi thất bại |
| Băm prompt lộ nội dung | Chỉ lưu băm rút gọn; kiểm thử không có chuỗi prompt |
| Migration làm hỏng bản ghi cũ | Cột nullable, tệp down, kiểm thử đọc bản ghi cũ; PostgreSQL vẫn mở |
| Báo cáo bị đọc như đo mô hình thật | Tách nhãn tất định, kịch bản, bộ đóng vai và mô hình thật ở mọi báo cáo |
| Dữ liệu tập giữ lại bị lộ vào tinh chỉnh | Chủ dự án chỉ định; nhật ký truy cập; không dùng trong sửa bộ quy tắc |

## 6. Tiêu chí chấp nhận cục bộ (đo được)

1. Bộ kiểm cổng chạy trên các tệp kết quả hiện có và trả báo cáo đạt/không đạt với lý do cụ thể. Kiểm chứng: kiểm thử đơn vị cho ít nhất ba trường hợp (đạt, thiếu bộ, bộ đếm an toàn khác 0).
2. Bản ghi tương tác mới có `prompt_fingerprint` ở 100% các trường hợp được kiểm thử, và không chứa chuỗi prompt. Kiểm chứng: kiểm thử tự động.
3. Băm prompt thay đổi khi prompt thay đổi. Kiểm chứng: kiểm thử tự động.
4. Bộ chạy đánh giá từ chối bộ dữ liệu có băm không khớp với nhật ký. Kiểm chứng: kiểm thử tự động.
5. Rủi ro R-20 và R-21 có chủ sở hữu, kiểm soát và trạng thái rà soát.
6. Toàn bộ kiểm thử backend không có thất bại; tài liệu đạt; ruff đạt.
7. Không có số liệu mô hình thật mới nào được ghi nhận.

Tiêu chí 2 đến 4 chỉ được coi là đạt khi có kết quả chạy thật, không phải khi chỉ có mã.

## 7. Yêu cầu phát hành vẫn mở (không đóng trong Phase 6E)

- Đo mô hình thật trên tập giữ lại đã đóng băng.
- Người đánh giá độc lập cho bộ dữ liệu.
- PostgreSQL cho migration 0011 đến 0014 và đồng thời.
- Kho revision đa tiến trình.
- Xác thực base tương đối qua gateway; thay đổi trạng thái thiết bị bên ngoài khi thực thi.
- Phần cứng GPU và di động.
- Xóa tài khoản và quyền chủ thể dữ liệu.
- R-08: DPA với nhà cung cấp AI.

## 8. Quyết định cần chủ dự án

1. **Thêm cột `prompt_fingerprint` và `dataset_version` vào bản ghi tương tác qua migration 0014** (6E-2). Đề xuất: đồng ý, vì không lưu nội dung và có tệp down.
2. **Tạo tệp quy tắc cổng `eval/release_gates.json`** với các ngưỡng cụ thể (6E-1). Đề xuất: chủ dự án duyệt nội dung; các ngưỡng mô hình thật để trống cho đến khi có dữ liệu thật.
3. **Thêm R-20 và R-21** vào sổ rủi ro (6E-3). Đề xuất: đồng ý, chủ sở hữu 06 và 09.
4. **Loại quy đổi chi phí tiền tệ khỏi Phase 6E** (đề xuất giữ ngoài phạm vi). Đề xuất: đồng ý.

Khi đã duyệt, thứ tự triển khai là 6E-4 (không đổi mã), 6E-1, 6E-3, rồi 6E-2 có migration và kiểm thử.

Nếu chủ dự án muốn duyệt cả bốn quyết định một lượt, hãy trả lời theo số thứ tự. Tôi sẽ không thay đổi mã lõi cho đến khi có câu trả lời đó.
