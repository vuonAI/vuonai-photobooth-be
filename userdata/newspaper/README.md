# Quầy báo xưa (phần máy chủ)

App chụp ảnh là photobooth-app (giấy phép MIT, xem `LICENSE.md`). Phần thêm vào:

- `plugins/bao_xua`: mỗi mẫu trang nhất là một bộ lọc ảnh; nhận tên khách ở `127.0.0.1:8001/khach`, nhờ AI vẽ
  ảnh khách ở `127.0.0.1:8001/hoa-trang`.
- `userdata/newspaper/in-bao.ps1`: in một tờ báo ra khổ A4 trên Windows.
- `userdata/newspaper/tao_trang_bao.py`: vẽ 10 mẫu báo. Không tham số là bản A4, thêm `--holobox` là bản đứng 9:16.
- `userdata/newspaper/dong-bo-giao-dien.sh`: lấy màn hình khách và Holobox từ kho giao diện
  [vuonai-photobooth](https://github.com/vuonAI/vuonai-photobooth).

## Chạy trên máy mới

    git clone https://github.com/vuonAI/vuonai-photobooth-be.git
    git clone https://github.com/vuonAI/vuonai-photobooth.git
    cd vuonai-photobooth-be
    uv sync
    sh userdata/newspaper/dong-bo-giao-dien.sh
    uv run photobooth --host 127.0.0.1 --port 8000

Ứng dụng Flutter trên máy khác trong cùng mạng cần backend lắng nghe LAN bằng `uv run photobooth --host 0.0.0.0 --port 8000`. Đặt `BAO_XUA_HOST=0.0.0.0` để plugin nhận kết nối từ app native và mở cổng plugin `8001` qua firewall. Mặc định plugin vẫn chỉ bind `127.0.0.1`.

Rồi vào trang quản trị (`/#/admin`) và cài:

- Actions, Image: thêm một hành động có ID `ChupBao1`, không khung, không tách nền, bộ lọc `original`.
- Cameras: chọn camera của máy.
- Share, Actions, `Printing`: chọn máy in ở Printer Name. Trên Windows, Share Command là
  `powershell -NoProfile -ExecutionPolicy Bypass -File userdata/newspaper/in-bao.ps1 "{filename}" "{printer_name}"`.
- AI Style Filter (không bắt buộc): chọn Provider, điền API Key rồi bật Enabled. Màn hình khách sẽ có thêm:
  - mục Hóa trang ở tòa soạn: mỗi tờ báo có bốn kiểu riêng, AI vẽ đủ bốn ảnh cho khách lựa;
  - mục Ảnh Tết ở màn đầu: chụp một lần, AI vẽ sáu ảnh dọc theo sáu concept.

  Lời nhắc của mọi kiểu nằm trong `plugins/bao_xua/hoa_trang.py`. Đặt Max Concurrent Requests là 6 để các ảnh vẽ cùng
  lúc. Mỗi ảnh là một lượt gọi AI, và ảnh khách được gửi tới dịch vụ AI đã chọn. Ảnh Tết cần nhà cung cấp cho chọn khổ
  ảnh ra (9Router); nhà cung cấp khác thì ảnh ngang bị cắt hai bên thành ảnh dọc.

Màn hình khách: `/userdata/newspaper/khach/index.html`. Holobox: `/userdata/newspaper/holobox/index.html`.
