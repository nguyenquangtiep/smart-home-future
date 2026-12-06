# Chứng chỉ TLS tổng hợp cho test (S2-06)

Các file trong thư mục này là **chứng chỉ và khóa riêng tổng hợp, chỉ dùng cho test tự động**. Chúng không bảo vệ hệ thống thật nào và không được dùng ngoài bộ test.

| File | Vai trò |
|---|---|
| `ca.pem` | CA test "Smart Home Future Synthetic Test CA". Khóa của CA đã bị xóa ngay sau khi ký, nên không ai ký thêm chứng chỉ được |
| `ha.pem`, `ha.key` | Chứng chỉ server cho `ha.test`, do CA test ký: ca hợp lệ |
| `other.pem`, `other.key` | Chứng chỉ cho `other.test`, do CA test ký: ca sai hostname |
| `untrusted.pem`, `untrusted.key` | Chứng chỉ tự ký cho `ha.test`, không qua CA test: ca không tin cậy |

Tất cả đều là ECDSA P-256, hạn tới năm 2126, được tạo bằng OpenSSL ngày 2026-12-06. Server HA giả (`tests/integration/ha_mock.py`) dùng chúng trên địa chỉ loopback.
