# Test thanh toán SePay Sandbox

Trang `kiem-tra-thanh-toan.html` tạo đơn test và hiển thị QR chứa tài khoản ngân hàng Test mode, số tiền gói và nội dung giao dịch của đơn. Backend lấy tài khoản sandbox từ SePay API v2 rồi tạo ảnh QR VietQR cho đơn.

## Cấu hình backend

Trong `.env`, cấu hình:

```dotenv
SEPAY_MODE=sandbox
SEPAY_API_TOKEN=
VUONAI_PRICE_HOA_TRANG_VND=100000
VUONAI_PRICE_TET_VND=200000
```

`SEPAY_API_TOKEN` phải là token API Access của **Test mode**. Backend dùng token để đối soát giao dịch. Sau khi sửa `.env`, khởi động lại backend.

## Chuyển sang Production

Luồng QR hỗ trợ `SEPAY_MODE=live`. Trước khi bật, cần API token tạo ở **Live**, tài khoản ngân hàng thật đã liên kết SePay, giá gói đã chốt, và webhook Live dùng xác thực **HMAC-SHA256** với cùng secret lưu ở `SEPAY_BANK_WEBHOOK_SECRET`. Nếu Live có nhiều tài khoản ngân hàng, đặt `SEPAY_PAYMENT_BANK_ACCOUNT_ID` đúng ID tài khoản nhận tiền; nếu chỉ có một tài khoản thì có thể bỏ trống.

SePay Live dùng API `https://userapi.sepay.vn/v2`; token Sandbox không dùng được ở Live. Webhook vẫn nhận tại `https://photobooth.dcloud.io.vn/api/payments/sepay/bank-webhook`. Không bật live trước khi đã cấu hình token, webhook HMAC và giá thật cho từng gói.

## Cấu hình webhook Test mode

Trong SePay **Test mode → Webhook**, tạo webhook cho tài khoản ngân hàng Sandbox, nhận cả giao dịch tiền vào lẫn tiền ra, trỏ URL tới:

```text
https://photobooth.dcloud.io.vn/api/payments/sepay/bank-webhook
```

Để xác thực tắt trong sandbox. Khi chạy live, cấu hình `SEPAY_BANK_WEBHOOK_SECRET` và bật xác thực tương ứng.

## Chạy thử

Mở `http://127.0.0.1:8080/kiem-tra-thanh-toan.html`, chọn gói và bấm **Tạo đơn test**. Trang hiển thị QR, số tiền và nội dung `SEVQR VAIPB...`. Mẫu mã thanh toán trong SePay Test mode phải nhận tiền tố `VAIPB` (ví dụ `VAIPB[A-Za-z0-9]{8,20}`).

Sandbox không nhận tiền thật qua QR. Không quét bằng app ngân hàng thật. Vào SePay Test mode → **Mô phỏng tạo mã VietQR**, chọn cùng tài khoản Sandbox, nhập đúng số tiền và nội dung trên trang rồi bấm mô phỏng chuyển khoản. Sau khi giao dịch được ghi nhận, webhook hoặc đối soát API v2 sẽ chuyển đơn sang `paid`.

VietinBank yêu cầu nội dung chuyển khoản có `SEVQR`; trang test đã thêm tiền tố này. SePay Test mode và dữ liệu giao dịch được cách ly khỏi Live.

## State và đối soát

Đơn có state thanh toán riêng với quyền dùng gói và tiến trình AI:

| Nhóm | State |
| --- | --- |
| Thanh toán | `pending`, `partially_paid`, `paid`, `overpaid`, `review_required`, `expired`, `cancelled`, `refund_pending`, `partially_refunded`, `refunded`, `reversal_pending`, `reversed` |
| Quyền dùng | `not_granted`, `available`, `partially_used`, `exhausted`, `suspended`, `revoked` |
| Tác vụ | `not_started`, `queued`, `processing`, `succeeded`, `partial_success`, `retryable_failure`, `terminal_failure` |

Giao dịch SePay được lưu riêng để chống nhận webhook trùng và giữ giao dịch chưa khớp mã/đơn cho đối soát. Đơn chỉ cấp quyền khi tổng tiền vào khớp chính xác; thiếu tiền giữ `partially_paid`, thừa tiền hoặc giao dịch đến muộn chuyển `review_required` và không cấp quyền tự động. Timeout API SePay được lưu ở `failure_code`, không bị hiểu nhầm là thanh toán thất bại. QR hết hạn sau 15 phút mặc định; điều chỉnh bằng `VUONAI_PAYMENT_ORDER_TTL_MINUTES` (1–1440 phút).

API quản trị (Bearer token admin): `GET /api/admin/sepay/payment-orders`, `payment-transactions`, `payment-refunds`, `payment-uses`; ghép giao dịch chưa khớp bằng `POST /api/admin/sepay/payment-transactions/{id}/link`; xác nhận đơn cần rà soát bằng `POST /api/admin/sepay/payment-orders/{invoice}/review/confirm-paid`. Yêu cầu hoàn tiền tạo qua `POST /api/admin/sepay/payment-orders/{invoice}/refunds`; chỉ webhook tiền ra khớp mã đơn và số tiền mới xác nhận hoàn. `POST /api/admin/sepay/payment-orders/{invoice}/reversal/request` chờ giao dịch tiền ra đảo khoản đã nhận.

Không đánh dấu refund/reversal hoàn tất chỉ vì đã gửi lệnh/chuyển tiền. SePay phải gửi webhook tiền ra; các giao dịch không khớp được giữ `review_required` để quản trị viên xử lý.

## Hosted Checkout cũ

Luồng `/api/payments/orders` vẫn còn để thử Hosted Checkout sandbox. Luồng đó dùng `SEPAY_ENV=sandbox`, `SEPAY_MERCHANT_ID`, `SEPAY_SECRET_KEY` và IPN URL `/api/payments/sepay/ipn`. IPN secret chỉ cần nếu bật xác thực `SECRET_KEY` trong cấu hình IPN. Merchant Secret và IPN Secret là hai khóa riêng.
