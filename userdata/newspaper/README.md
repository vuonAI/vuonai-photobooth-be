# Quầy báo xưa (phần máy chủ)

App chụp ảnh là photobooth-app (giấy phép MIT, xem `LICENSE.md`). Phần thêm vào:

- `plugins/bao_xua`: mỗi mẫu trang nhất là một bộ lọc ảnh; nhận tên khách ở `127.0.0.1:8001/khach`.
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

Rồi vào trang quản trị (`/#/admin`) và cài:

- Actions, Image: thêm một hành động có ID `ChupBao1`, không khung, không tách nền, bộ lọc `original`.
- Cameras: chọn camera của máy.

Màn hình khách: `/userdata/newspaper/khach/index.html`. Holobox: `/userdata/newspaper/holobox/index.html`.
