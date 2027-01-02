# State machine thanh toán SePay

Tài liệu này mô tả các state hiện được backend dùng cho đơn thanh toán, quyền dùng gói, tác vụ AI và từng giao dịch ngân hàng. Ba nhóm state được lưu riêng để một lỗi xử lý AI không làm sai kết quả thanh toán.

## 1. State đơn thanh toán

| State | Ý nghĩa | Cách đi vào / ra |
| --- | --- | --- |
| `pending` | Đã tạo đơn, chưa ghi nhận tiền | State khởi đầu. Hết TTL thì thành `expired`; nhận đủ tiền đúng hạn thì `paid`; nhận thiếu thì `partially_paid`. |
| `partially_paid` | Đã nhận một phần tiền | Giao dịch vào tiếp tục cộng dồn. Đủ chính xác số tiền đơn thì `paid`; quá số tiền thì `overpaid`; hết TTL thì `expired`. |
| `paid` | Tổng tiền vào khớp số tiền đơn | Cấp quyền gói. Có thể tạo yêu cầu hoàn tiền thành `refund_pending`, hoặc yêu cầu đảo tiền thành `reversal_pending`. |
| `overpaid` | Tiền vào lớn hơn số tiền đơn | Không tự cấp quyền; cần rà soát/hoàn phần dư. Tiền hoàn khớp có thể đưa đơn về `paid`; giao dịch bất thường thành `review_required`. |
| `review_required` | Cần quản trị viên đối soát thủ công | Dùng khi giao dịch đến muộn, sai tài khoản, sai tiền, mã đơn không khớp hoặc chuyển tiền bất thường. Đơn chỉ được xác nhận `paid` thủ công khi số tiền tích lũy bằng chính xác giá đơn. |
| `expired` | Quá thời hạn thanh toán | Đơn hết TTL nhưng vẫn được giữ để đối soát. Tiền đến sau hạn chuyển `review_required`; backend không tự cấp quyền. |
| `cancelled` | Đơn chưa nhận tiền đã bị hủy | Chỉ hủy được khi `pending` và chưa nhận tiền. Tiền đến sau khi hủy chuyển `review_required`. |
| `refund_pending` | Có yêu cầu hoàn đang chờ giao dịch tiền ra | Chỉ hoàn tất khi webhook/đối soát nhận được giao dịch tiền ra phù hợp. |
| `partially_refunded` | Đã hoàn một phần tiền | Quyền dùng bị tạm khóa. Hoàn đủ số còn phải hoàn có thể thành `refunded`; hoàn thất bại có thể khôi phục trạng thái trước đó. |
| `refunded` | Đã hoàn hết tiền đã nhận | Quyền dùng bị thu hồi (`revoked`). Tiền vào phát sinh sau đó cần rà soát. |
| `reversal_pending` | Đang chờ đảo khoản tiền đã nhận | Chỉ thành `reversed` khi giao dịch tiền ra khớp đúng số còn phải đảo; sai số tiền chuyển `review_required`. |
| `reversed` | Khoản tiền đã được đảo lại | Quyền dùng bị thu hồi. Đây là state kết thúc của luồng reversal. |

`failure_code` lưu nguyên nhân như `payment_timeout`, `underpaid`, `overpaid`, `late_payment`, `account_mismatch`, `unexpected_outgoing_transfer` hoặc lỗi gọi API SePay. Lỗi kỹ thuật/timeout không tự biến đơn thành một state thất bại thanh toán.

### State yêu cầu hoàn tiền

| State | Ý nghĩa |
| --- | --- |
| `refund_pending` | Đã yêu cầu hoàn, đang chờ hoặc đang nhận giao dịch tiền ra. |
| `partially_refunded` | Đã nhận một phần giao dịch hoàn. |
| `refunded` | Đã nhận đủ số tiền hoàn yêu cầu. |
| `refund_failed` | Quản trị viên đánh dấu yêu cầu hoàn thất bại; đơn được khôi phục theo số tiền còn nhận. |

## 2. State quyền sử dụng gói

| State | Ý nghĩa |
| --- | --- |
| `not_granted` | Chưa cấp quyền, thường vì đơn chưa thanh toán đủ hoặc cần rà soát. |
| `available` | Đã thanh toán và còn nguyên lượt. |
| `partially_used` | Đã dùng một phần, vẫn còn lượt. |
| `exhausted` | Đã dùng hết lượt. |
| `suspended` | Tạm khóa do cần rà soát, đang hoàn tiền hoặc đã hoàn một phần. |
| `revoked` | Thu hồi quyền sau khi hoàn/đảo toàn bộ tiền. |

Luồng thường gặp: `not_granted → available → partially_used → exhausted`. Khi tác vụ AI lỗi có thể hoàn lại một lượt và cập nhật lại thành `available` hoặc `partially_used`. Hoàn tiền đang chờ làm quyền thành `suspended`; hoàn hết tiền làm quyền thành `revoked`.

## 3. State tác vụ AI

| State | Ý nghĩa |
| --- | --- |
| `not_started` | Chưa có tác vụ dùng gói. |
| `queued` | Đã trừ một lượt và ghi nhận tác vụ. |
| `processing` | Đang chạy xử lý AI. |
| `succeeded` | Tác vụ hoàn tất. |
| `partial_success` | Tác vụ chỉ hoàn tất một phần. |
| `retryable_failure` | Lỗi có thể thử lại; với luồng hóa trang hiện tại, backend hoàn lại lượt khi xử lý lỗi. |
| `terminal_failure` | Lỗi kết thúc, không tự thử lại. |

Luồng hiện tại: `queued → processing → succeeded`, hoặc từ `queued`/`processing` sang `retryable_failure` hay `terminal_failure`. `failure_code` ghi nguyên nhân lỗi của tác vụ. State này độc lập với state tiền: đơn vẫn có thể `paid` khi một tác vụ AI bị lỗi.

## 4. State từng giao dịch SePay

Ledger giao dịch lưu webhook và giao dịch tìm thấy qua API đối soát. Các state đang dùng:

| State | Ý nghĩa |
| --- | --- |
| `unmatched` | Không tìm thấy mã đơn hoặc đơn đích chưa tồn tại. Giữ giao dịch để quản trị viên ghép đơn sau. |
| `review_required` | Giao dịch có vấn đề cần người kiểm tra, ví dụ sai tài khoản hoặc tiền ra không khớp yêu cầu hoàn. |
| `accepted` | Giao dịch tiền vào đã được cộng vào đơn; nếu tổng tiền vừa đủ, đơn thành `paid`. |
| `underpaid` | Giao dịch tiền vào đã ghi nhận nhưng tổng tiền vẫn thấp hơn giá đơn. |
| `overpaid` | Tổng tiền vào vượt giá đơn. |
| `partially_refunded` | Một phần yêu cầu hoàn đã được ghi nhận. |
| `refunded` | Yêu cầu hoàn đã được ghi nhận đủ. |
| `reversed` | Giao dịch tiền ra đã đảo đủ số tiền còn phải đảo. |

Webhook trùng được bỏ qua theo khóa chống trùng; lần gọi trả về `duplicate` nhưng không tạo thêm ledger entry hoặc cộng tiền lần nữa. Giao dịch không được tự gắn vào đơn chỉ dựa trên số tiền.

## 5. Quy tắc tiền và đối soát

- Tổng tiền vào phải bằng đúng giá đơn mới tự cấp quyền. Thiếu tiền không cấp quyền; thừa tiền hoặc đến muộn cần rà soát.
- Mã đơn trong nội dung chuyển khoản dùng để nối giao dịch với đơn. Giao dịch thiếu mã được lưu `unmatched` và có API admin để ghép thủ công.
- Hoàn tiền/reversal không hoàn tất khi chỉ tạo yêu cầu. Backend đợi giao dịch **tiền ra** khớp mã đơn và số tiền.
- Webhook SePay cần nhận cả giao dịch tiền vào và tiền ra để tự cập nhật hai chiều.
- TTL đơn QR mặc định 15 phút, cấu hình bằng `VUONAI_PAYMENT_ORDER_TTL_MINUTES` từ 1 đến 1440 phút.

## 6. API quản trị liên quan

Các endpoint nằm dưới `/api/admin/sepay` và cần Bearer token admin:

| Endpoint | Tác dụng |
| --- | --- |
| `GET /payment-orders` | Danh sách đơn, state thanh toán/quyền dùng/tác vụ và số tiền. |
| `GET /payment-transactions` | Danh sách giao dịch ledger và state đối soát. |
| `GET /payment-refunds` | Danh sách yêu cầu hoàn và tiến độ. |
| `GET /payment-uses` | Danh sách lượt dùng và trạng thái tác vụ AI. |
| `POST /payment-transactions/{id}/link` | Ghép giao dịch tiền vào chưa khớp với mã đơn sau khi kiểm tra. |
| `POST /payment-orders/{invoice}/review/confirm-paid` | Xác nhận thủ công đơn cần rà soát khi đã nhận chính xác đủ tiền. |
| `POST /payment-orders/{invoice}/refunds` | Tạo yêu cầu hoàn một phần hoặc toàn bộ khoản còn có thể hoàn. |
| `POST /payment-refunds/{refund_number}/fail` | Đánh dấu yêu cầu hoàn thất bại và khôi phục state phù hợp. |
| `POST /payment-orders/{invoice}/reversal/request` | Đưa đơn vào `reversal_pending` để đối soát khoản tiền ra. |\n