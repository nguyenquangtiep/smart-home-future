# Kế hoạch lab Home Assistant Level B cho client S2-06

> **Tóm tắt — 2026-12-06.** Đây là kế hoạch kiểm thử **chỉ chạy khi có người chủ động bật (opt-in)**, có thể tái lập, cho client giao thức Home Assistant (HA) của S2-06 trên một HA thật trong mạng cô lập. Kế hoạch **chưa được thực hiện**: chưa có môi trường lab được giao và phù hợp, nên Level B vẫn **PENDING**. Bộ test mặc định và CI không bao giờ kết nối tới HA thật hay thiết bị. Bằng chứng từ server giả (Level A) không bao giờ được ghi là Level B. Thử trên thiết bị vật lý là Level C, ngoài phạm vi kế hoạch này.

## 1. Ba mức bằng chứng

| Mức | Nội dung | Trạng thái S2-06 |
|---|---|---|
| A | Server HA giả trên loopback, chứng chỉ tổng hợp, token tổng hợp | Đã chạy tự động (xem [QUALITY_REPORT](../../reports/sprint-02/QUALITY_REPORT.md)) |
| B | HA thật (image cố định) trong mạng cô lập, entity demo | **PENDING**: kế hoạch này |
| C | Thiết bị vật lý qua HA | **PENDING HARDWARE**, ngoài phạm vi |

## 2. Điều kiện trước khi chạy

- Có một máy lab **được giao** cho việc này, không phải máy cá nhân của chủ dự án; đủ tài nguyên cho một container HA (khoảng 2 GB RAM trống).
- Người chạy có quyền cài container trên máy lab. Không cài hay khởi động HA tự động từ repository.
- Không dùng nhà pilot, không dùng token của tài khoản thật đang dùng hằng ngày.

## 3. Môi trường

| Mục | Yêu cầu |
|---|---|
| Phiên bản HA | Một bản stable cụ thể, chọn khi chạy. Ghi `ha_version` từ `auth_ok` (client tự ghi vào `HomeAssistantGateway.ha_version`) |
| Image | Pin bằng **digest bất biến** (`ghcr.io/home-assistant/home-assistant@sha256:...`), không dùng `latest` hay chỉ tag. Ghi digest vào biên bản |
| Mạng | Mạng container hoặc VLAN cô lập, không route ra Internet ngoài việc kéo image lần đầu; backend Smart Home Future và HA trong cùng mạng này |
| TLS | CA lab riêng (không dùng `tests/fixtures/tls`), chứng chỉ server cho tên lab, ví dụ `ha.lab.test`. HA bật TLS hoặc đứng sau reverse proxy TLS. Backend đặt `SMARTHOME_HA_CA_FILE` trỏ tới CA lab |
| Cấu hình backend | `SMARTHOME_ENVIRONMENT=staging` (không cho `ws://`), `SMARTHOME_HA_ALLOWED_HOSTS=ha.lab.test:8123`, `SMARTHOME_HA_ALLOWED_NETWORKS=<dải mạng lab>` |
| Tài khoản | Một người dùng HA **không phải admin**, chỉ dành cho lab; tạo long-lived token cho người dùng này, đưa vào `SMARTHOME_HA_TOKEN` qua môi trường của lần chạy, không ghi vào file trong repo |
| Entity | Chỉ entity demo hoặc tổng hợp (integration `demo` hoặc helper `input_boolean`/`input_number`), không thiết bị thật |

## 4. Các phép kiểm

| ID | Phép kiểm | Kỳ vọng | Ghi nhận |
|---|---|---|---|
| B-06-1 | Khởi động backend với gateway HA bật | `CONNECTING → AUTHENTICATING → SUBSCRIBING → SNAPSHOTTING → READY` trong ngân sách 30 s | Trạng thái, thời gian, `ha_version` |
| B-06-2 | Token sai | `AUTH_FAILED/AUTH_INVALID`, khởi động dừng, đúng 1 lần kết nối | Log đã khử bí mật |
| B-06-3 | Tài khoản không phải admin subscribe `state_changed` | Thành công. Nếu bị từ chối thì ghi `SUBSCRIPTION_UNAUTHORIZED` và dừng | Kết quả |
| B-06-4 | Snapshot | Số entity khớp số entity demo; ledger có đúng các `entity_id` | Số lượng, kích thước byte |
| B-06-5 | Đổi trạng thái entity demo khi đang READY | Ledger nhận thay đổi theo thứ tự `last_updated` | Thời gian nhận |
| B-06-6 | Đổi entity liên tục trong lúc kết nối lại (snapshot đang lấy) | Không mất thay đổi: giá trị cuối trong ledger khớp HA | Trace thứ tự nhận |
| B-06-7 | Heartbeat 10 phút | Ping/pong đều; không epoch mới | Số ping, độ trễ pong |
| B-06-8 | Khởi động lại HA | `BACKOFF/CONNECTION_LOST` rồi epoch mới, snapshot mới; ≤ 6 lần kết nối/phút | Delay thực tế |
| B-06-9 | Thu hồi token khi đang chạy | Epoch sau → `AUTH_FAILED`, không thử lại; gateway khác (nếu có) vẫn chạy | Trạng thái |
| B-06-10 | Chứng chỉ sai tên | `FAILED/TLS_CERT_INVALID`, không gửi token | Log |
| B-06-11 | Proxy idle timeout (nếu có reverse proxy) | Ping 20 s giữ kết nối; ghi idle timeout của proxy | Cấu hình proxy |

## 5. Định dạng bằng chứng đã khử bí mật

Mỗi lần chạy lưu một biên bản trong `reports/` (không lưu file thô):

- Ngày giờ, người chạy, digest image, `ha_version`, phiên bản `websockets`, commit của backend.
- Với mỗi phép kiểm: ID, kết quả (PASS/FAIL/BLOCKED), mã lỗi cố định, số liệu.
- Log chỉ chứa dòng `GATEWAY_STATE`, `HA_EPOCH_ENDED`, `HA_SYNCHRONIZED` (đã không có token hay frame). Trước khi lưu, quét chuỗi token và tên miền nhà thật: phải không còn.
- Không chụp hay lưu frame `auth`, header `Authorization` hay nội dung `attributes` có thông tin cá nhân.

## 6. Dọn dẹp

1. Thu hồi long-lived token trên HA lab.
2. Dừng và xóa container HA, volume cấu hình và mạng lab.
3. Xóa CA và khóa lab khỏi máy chạy.
4. Xóa `SMARTHOME_HA_TOKEN` khỏi môi trường shell hay file của lần chạy.
5. Ghi vào biên bản rằng đã dọn xong.

## 7. Khi nào được ghi Level B

Chỉ khi một biên bản theo §5 tồn tại cho phép kiểm tương ứng. Trước đó, các tiêu chí AC-09 liên quan giữ trạng thái **PARTIAL — A** trong [SPRINT2_ACCEPTANCE](SPRINT2_ACCEPTANCE.md).

## Cập nhật S2-10 — gói lab tái lập được

Kế hoạch trên nay có gói thực thi trong `lab/ha-level-b/`. Trạng thái: vẫn **chưa chạy**; Level B **BLOCKED** vì thiếu môi trường được ủy quyền và Docker daemon. Chi tiết: [S2-10](S2-10_HA_INTEGRATION_VERIFICATION.md).
