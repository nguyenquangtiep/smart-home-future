# Quy trình sao lưu và khôi phục cơ sở dữ liệu (Render → PostgreSQL 18 chuẩn)

## Tóm tắt

- **Là gì:** quy trình tái lập được để sao lưu cơ sở dữ liệu (CSDL) PostgreSQL của bản demo trên Render và khôi phục vào một PostgreSQL 18 chuẩn, tách biệt, chạy cục bộ.
- **Vì sao cần:** bản dump định dạng custom lấy từ Render chứa tùy chọn cột riêng của nhà cung cấp `pg_attver`. PostgreSQL chuẩn từ chối tùy chọn này (`ERROR: unrecognized parameter "pg_attver"`), nên lệnh `pg_restore` thông thường thất bại.
- **Cách giải quyết:** tách bản lưu trữ thành ba phần `pre-data`, `data`, `post-data`. Phần `pre-data` được lọc hẹp: chỉ xóa đúng các lệnh `ALTER TABLE ONLY … ALTER COLUMN … SET (pg_attver=N);`. Hai phần `data` và `post-data` được khôi phục thẳng từ bản lưu trữ gốc, không chỉnh sửa.
- **Trạng thái:** đã kiểm thử ngày 2026-12-09 trên hai bản sao lưu V4 (revision 3). Lần 1: khôi phục, so khớp 15 bảng, nâng cấp 3→6, hạ cấp về 3 và nâng cấp lại đều đạt trên CSDL tạm. Lần 2 (cổng phát hành, bản sao lưu mới): khôi phục và so khớp 15 bảng cùng toàn bộ lược đồ đều đạt; không chạy lại migration vì lược đồ nguồn không đổi. Lần 3 (cổng phát hành V5.0.2, CSDL demo đã ở revision 6 của V5.0.1): khôi phục và so khớp 19/19 bảng cùng toàn bộ lược đồ đều đạt; chu trình migration 6→7→6→7 đạt trên CSDL tạm (xem [mục Lần 3](#lần-3-cổng-phát-hành-v502)). Việc **khôi phục nguyên bản trên Render chưa được kiểm chứng**.

Trong tài liệu này, `<BACKUP_DIR>` là thư mục lưu bản sao lưu **nằm ngoài repo**, chỉ tài khoản của chủ dự án được truy cập (trên Windows: tắt kế thừa quyền và chỉ cấp Full Control cho tài khoản chủ dự án). Các script hỗ trợ nằm trong `<BACKUP_DIR>/tools/`, cũng không đưa vào repo.

## Bằng chứng kiểm thử ngày 2026-12-09

| Hạng mục | Lần 1 (kiểm thử khôi phục + migration) | Lần 2 (cổng phát hành V5) |
|---|---|---|
| Bản sao lưu | `smarthome_v4_rev3_20261209T100742Z.dump`, 61 401 byte | `smarthome_v4_rev3_20261209T102202Z.dump`, 61 401 byte |
| SHA-256 | `96f9677ca561b6415dc954bca63b1e2b0b298311a8b92508c48d184080303ea6` | `67713b1a180094a003aa4e1bf39a683fb4ca35cfcf7e383b58f8e2fbce372d0e` |
| Script dấu vân tay | `fingerprint.py` (băm theo môi trường phiên) | `fingerprint_v2.py` (cố định phiên, sắp xếp `collate "C"`) |
| Kết quả so khớp | 15/15 bảng, 144 ràng buộc, 31 chỉ mục, 3 sequence | 15/15 bảng, 144 ràng buộc, 31 chỉ mục, 3 sequence, 0 đối tượng không hợp lệ |

Chung cho cả hai lần:

| Hạng mục | Giá trị |
|---|---|
| Nguồn | PostgreSQL 18.7 (Render), revision 3, đọc qua SSL (TLS 1.3) trong phiên chỉ đọc. Số dòng đếm và bản dump lấy từ **cùng một snapshot** (`pg_export_snapshot` + `pg_dump --snapshot`) |
| Môi trường phiên nguồn (đọc trực tiếp ở lần 2) | `TimeZone=UTC`, collation CSDL `en_US.UTF8` |
| Công cụ | `pg_dump`/`pg_restore`/`initdb` 18.3 |
| Bản phát hành (release candidate) | commit `9be49408d5d8758fbdd300fad0e7a18efa936122` |

Hai bản dump có cùng số dòng ở cả 15 bảng và cùng lược đồ. Phần `pre-data` sau khi lọc của hai bản chỉ khác nhau ở token ngẫu nhiên `\restrict`/`\unrestrict` mà `pg_restore` 18 sinh ra mỗi lần chạy, còn nội dung lược đồ giống hệt nhau.

## Luồng khôi phục

```mermaid
flowchart TD
    A[Kiểm tra SHA-256 bản dump] --> B[pg_restore --list]
    B --> C[Tạo cụm PostgreSQL 18 mới, chỉ 127.0.0.1]
    C --> D[Tách 3 phần: pre-data / data / post-data]
    D --> E[Lọc pre-data: chỉ xóa dòng SET pg_attver]
    E --> F{Số dòng bị xóa = số cột, mọi dòng pg_attver khớp quy tắc?}
    F -- Không --> X[DỪNG, điều tra]
    F -- Có --> G[psql ON_ERROR_STOP: pre-data đã lọc]
    G --> H[pg_restore --section=data từ bản gốc]
    H --> I[pg_restore --section=post-data từ bản gốc]
    I --> J[So khớp số dòng + mã băm 15 bảng với snapshot nguồn]
    J --> K[Kiểm tra ràng buộc, chỉ mục, sequence, revision]
```

## Quy tắc lọc (phạm vi hẹp)

Chỉ một dòng khớp **toàn bộ** biểu thức chính quy sau mới bị xóa:

```
^ALTER TABLE ONLY public\.("?)[a-z_][a-z0-9_]*\1 ALTER COLUMN ("?)[a-z_][a-z0-9_]*\2 SET \(pg_attver=[0-9]+\);$
```

- Gặp bất kỳ dòng nào khác có chứa `pg_attver` thì script **dừng hẳn**, không đoán.
- Không đụng đến dữ liệu `COPY`, định nghĩa cột, giá trị mặc định, ràng buộc, chỉ mục hay bất kỳ lệnh nào khác.
- Phần `data` và `post-data` phải có 0 dòng `pg_attver`. Hai phần này được khôi phục thẳng từ bản lưu trữ gốc.
- Kết quả lần kiểm thử: xóa **111** lệnh, trùng khớp với số lần xuất hiện quan sát trước đó. Phân bổ trên 15 bảng, mỗi cột một lệnh (tổng số cột trong lược đồ là 111). `diff` chỉ ra đúng 111 dòng bị xóa, không có dòng nào được thêm.

Script: `<BACKUP_DIR>/tools/filter_pg_attver.py`.

## Lệnh khôi phục

Chạy trong Git Bash. Thư mục làm việc `$W` phải nằm ngoài repo và cần xóa sau khi kiểm tra xong, vì các tệp SQL tách ra có chứa dữ liệu thật.

```bash
B=<BACKUP_DIR>; D=<ten_ban_dump>; F="$B/$D.dump"; W=<thu_muc_tam>
cd "$B" && sha256sum -c "$D.dump.sha256"
pg_restore --list "$F" > "$W/toc.txt"

initdb -D "$W/pgdata" -U restore_admin -A trust -E UTF8 --no-locale
pg_ctl -D "$W/pgdata" -o "-p 55432 -c listen_addresses=127.0.0.1" -l "$W/pg.log" -w start
export PGHOST=127.0.0.1 PGPORT=55432 PGUSER=restore_admin
createdb smarthome_restore

for s in pre-data data post-data; do pg_restore --section=$s --no-owner --no-acl -f "$W/$s.sql" "$F"; done
grep -c pg_attver "$W/data.sql" "$W/post-data.sql"          # phải bằng 0
python "$B/tools/filter_pg_attver.py" "$W/pre-data.sql" "$W/pre-data.filtered.sql"

psql -X -v ON_ERROR_STOP=1 --single-transaction -d smarthome_restore -f "$W/pre-data.filtered.sql"
pg_restore --section=data      --dbname=smarthome_restore --no-owner --no-acl --exit-on-error --single-transaction "$F"
pg_restore --section=post-data --dbname=smarthome_restore --no-owner --no-acl --exit-on-error --single-transaction "$F"
```

Khi khôi phục thật vào một CSDL đích khác, thay `smarthome_restore` bằng CSDL đích và bỏ `-A trust`. Không bao giờ khôi phục đè lên CSDL production đang chạy.

## Kiểm tra toàn vẹn

Mã băm chuẩn của mỗi bảng được tính như sau:

```sql
select count(*), md5(coalesce(string_agg(x::text, E'\n' order by x::text), '')) from public."<bang>" x;
```

**Lưu ý quan trọng (rút ra từ lần kiểm thử):** mã băm này phụ thuộc vào **môi trường phiên làm việc**, không chỉ vào dữ liệu.

| Yếu tố | Nguồn (Render, suy ra từ việc mã băm khớp; chưa đọc trực tiếp) | Cụm cục bộ | Ảnh hưởng | Cách đồng bộ |
|---|---|---|---|---|
| `TimeZone` | UTC | Asia/Bangkok | `timestamptz` hiển thị khác nhau, nên 11 bảng lệch mã băm | `PGOPTIONS="-c TimeZone=UTC"` |
| Collation sắp xếp | glibc `en_US.UTF-8` (bỏ qua dấu câu) | `C` | 3 bảng có khóa số tăng dần (`audit_events`, `auth_events`, `login_attempts`) sắp thứ tự khác, nên lệch mã băm | `CREATE COLLATION diag_en_shifted (provider=icu, locale='en-US-u-ka-shifted')` rồi `order by x::text collate diag_en_shifted` |

Sau khi đồng bộ hai yếu tố trên, cả 15 bảng khớp **chính xác** số dòng và mã băm với snapshot nguồn. Script `tools/verify_v4.py` còn kiểm tra thêm: 144 ràng buộc và 31 chỉ mục gốc vẫn còn đủ, không có ràng buộc hay chỉ mục nào ở trạng thái không hợp lệ, 3 sequence khớp giá trị, revision = 3. Dấu vân tay nguồn (chỉ có số dòng và mã băm, không có dữ liệu dòng) được lưu thành tệp `<ten_ban_dump>.source_fingerprint.json` cạnh bản dump.

### Mã băm chuẩn V2 (dùng từ lần 2)

Để không phụ thuộc vào môi trường phiên, `fingerprint_v2.py` cố định phiên ở **cả nguồn lẫn đích**: `TimeZone=UTC`, `DateStyle=ISO, MDY`, `IntervalStyle=postgres`, `extra_float_digits=1`, `bytea_output=hex`, đồng thời sắp xếp theo thứ tự byte:

```sql
select count(*), md5(coalesce(string_agg(x::text, E'\n' order by x::text collate "C"), '')) from public."<bang>" x;
```

Collation `"C"` có sẵn trên mọi PostgreSQL, nên không cần tạo collation ICU tạm như lần 1. Script cũng ghi lại các tham số phiên vào tệp dấu vân tay và **dừng trước khi dump** nếu revision nguồn khác giá trị mong đợi (`--expect-revision 3`). Khi so khớp sau nâng cấp, bảng `schema_migrations` chỉ được so trên các dòng `version <= 3`.

## Lần 3: cổng phát hành V5.0.2

Ngày 2026-12-09, trước khi phát hành V5.0.2 (thêm migration 0007), chụp bản sao lưu mới của CSDL demo đang chạy V5.0.1 rồi khôi phục và thử migration trên một cụm PostgreSQL 18 tạm. Toàn bộ thao tác trên nguồn chạy trong phiên chỉ đọc (`default_transaction_read_only=on`, giao dịch `repeatable read, read only`); không có lệnh ghi nào tới production.

| Hạng mục | Giá trị |
|---|---|
| Bản sao lưu | `smarthome_v5_0_1_rev6_20261209T155555Z.dump`, 79 073 byte, chụp lúc 2026-12-09 15:55:55 UTC |
| SHA-256 | `50e768773acd313968dac3a92becf59b9debdb77b1fdd2c15640332c7ee5bc71`; `sha256sum -c` đạt |
| Nguồn | PostgreSQL 18.7 (Render), revision 6, `transaction_read_only=on`; `fingerprint_v2.py --expect-revision 6`, `pg_dump` rc=0 |
| Mã dùng cho migration | `main` tại commit `c1f2d378e955f6f86143d6283f16450ded0699f0` (V5.0.2) |
| Lọc `pg_attver` | Xóa 157 lệnh trên 19 bảng, bằng đúng 157 cột của lược đồ; `diff` không có dòng thêm; phần `data` và `post-data` có 0 dòng `pg_attver` |
| So khớp sau khôi phục | 19/19 bảng khớp số dòng và mã băm V2; 209 ràng buộc, 40 chỉ mục, 3 sequence trùng nguồn; 0 đối tượng không hợp lệ |

Chu trình migration trên CSDL tạm:

| Giai đoạn | Revision | Bảng | Dữ liệu nguồn | Ghi chú |
|---|---|---|---|---|
| Sau khôi phục | 6 | 19 | Khớp 19/19 | Lược đồ trùng hoàn toàn với nguồn |
| `upgrade` | 7 | 21 | Khớp 18/18 bảng gốc (trừ `schema_migrations`, nay thêm dòng 7) | `applied=[7]`; thêm `ai_quota_attempts`, `ai_quota_denials`; 234 ràng buộc, 44 chỉ mục; không mất ràng buộc hay chỉ mục gốc nào |
| `downgrade --to 6` thiếu cờ | 7 | 21 | — | Bị từ chối đúng thiết kế (rc=2) |
| `downgrade --to 6 --confirm-data-loss` | 6 | 19 | Khớp 19/19 | `reverted=[7]`; lược đồ và dữ liệu trùng chính xác bản gốc |
| `upgrade` lại | 7 | 21 | Khớp 18/18 | `status`: `current=7 latest=7`; 0 đối tượng không hợp lệ |

Bảng `plans` của nguồn rỗng, nên phép so khớp không thể hiện được ảnh hưởng của cột mới `plans.session_binding` lên dữ liệu có sẵn; cột này cho phép rỗng và không đổi giá trị cũ. Thư mục làm việc tạm (chứa tệp SQL có dữ liệu thật) và cụm PostgreSQL tạm đã được dừng và xóa sau khi kiểm tra.

## Nâng cấp và quay lui (chỉ trên CSDL tạm)

Dùng mã nguồn của commit phát hành, trỏ `SMARTHOME_DATABASE_URL` vào CSDL tạm:

```bash
python -m smarthome.persistence status                                 # current=3 latest=6
python -m smarthome.persistence upgrade                                # applied=[4, 5, 6]
python -m smarthome.persistence downgrade --to 3 --confirm-data-loss   # reverted=[6, 5, 4]
python -m smarthome.persistence upgrade                                # applied=[4, 5, 6]
```

| Giai đoạn | Revision | Bảng | 15 bảng V4 khớp nguồn | Ghi chú |
|---|---|---|---|---|
| Sau khôi phục | 3 | 15 | Có | Lược đồ trùng hoàn toàn với nguồn |
| Sau nâng cấp 3→6 | 6 | 19 | Có | Thêm `scenes`, `scene_runs`, `plans`, `ai_interactions` (đều rỗng) |
| `downgrade` thiếu cờ | 6 | 19 | — | Bị từ chối đúng thiết kế (rc=2) |
| Sau hạ cấp về 3 | 3 | 15 | Có | Lược đồ quay lại trùng hoàn toàn với V4 |
| Sau nâng cấp lại | 6 | 19 | Có | 209 ràng buộc, 40 chỉ mục, 0 đối tượng không hợp lệ |

Hạ cấp sẽ **xóa dữ liệu** của các bảng V5 (cảnh, kế hoạch, nhật ký AI). Nếu V5 đã chạy và tạo dữ liệu, cách quay lui an toàn hơn là khôi phục từ bản dump chụp trước khi deploy.

## Rủi ro và giới hạn còn lại

- Chưa kiểm chứng khôi phục nguyên bản vào một CSDL Render. Kiểm thử cục bộ thành công không chứng minh điều đó.
- Việc lọc bỏ `pg_attver` làm mất một siêu dữ liệu nội bộ của Render. Kiểm thử cho thấy ứng dụng không cần nó, nhưng chưa có tài liệu nào từ Render mô tả ý nghĩa của tùy chọn này.
- Bản dump mới nhất phản ánh dữ liệu tại 2026-12-09 15:55:55 UTC (revision 6). Dữ liệu phát sinh sau thời điểm đó không có trong bản sao lưu. Nếu deploy V5.0.2 muộn hơn đáng kể hoặc có hoạt động ghi trong lúc chờ, cần chụp lại.
- Cả ba bản sao lưu đều nằm trên cùng một máy, chưa mã hóa khi lưu (chỉ được bảo vệ bằng quyền truy cập tệp). Chưa có bản sao thứ hai ở nơi khác.
- Bản dump V4 thứ hai (lần 2) chưa được thử với migration 3→6; đó là suy luận từ lược đồ trùng lần 1. Bản dump lần 3 đã được thử trực tiếp với migration 6→7→6→7.
- Thời gian khôi phục thực tế (RTO) và lượng dữ liệu tối đa có thể mất (RPO) chưa được đo hay cam kết.

## Việc tiếp theo

1. Chủ dự án gỡ quyền truy cập IP tạm thời trên Render (đưa `ipAllowList` về rỗng) và xóa biến môi trường `SMARTHOME_BACKUP_DATABASE_URL` khỏi máy đã dùng để sao lưu.
2. Nếu deploy V5.0.2 không diễn ra ngay, chụp lại bản dump bằng `fingerprint_v2.py` và chạy lại quy trình khôi phục này.
3. Cân nhắc lưu thêm một bản sao lưu đã mã hóa ở vị trí thứ hai.
