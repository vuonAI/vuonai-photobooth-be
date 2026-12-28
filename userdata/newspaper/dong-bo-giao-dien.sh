#!/bin/sh
# Đồng bộ với kho giao diện (https://github.com/vuonAI/vuonai-photobooth), mặc định nằm cạnh kho này.
#   - lấy khach/ và holobox/ từ kho giao diện về đây để app phục vụ
#   - đưa bản nhỏ của mẫu báo (do tao_trang_bao.py vẽ) sang kho giao diện
#
#   sh userdata/newspaper/dong-bo-giao-dien.sh [thư-mục-kho-giao-diện]
set -e
day="$(cd "$(dirname "$0")" && pwd)"
gd="${1:-$day/../../../vuonai-photobooth}"
if [ ! -f "$gd/khach/index.html" ]; then
  echo "Không thấy kho giao diện ở $gd. Tải về: git clone https://github.com/vuonAI/vuonai-photobooth.git" >&2
  exit 1
fi
mkdir -p "$day/khach" "$day/holobox" "$gd/mau/nho" "$gd/mau/hop-nho"
cp -R "$gd/khach/." "$day/khach/"
cp -R "$gd/holobox/." "$day/holobox/"
cp "$day"/mau/nho/*.png "$gd/mau/nho/"
cp "$day"/mau/hop-nho/*.webp "$gd/mau/hop-nho/"
cp "$day"/mau/danh-sach.json "$day"/mau/danh-sach-hop.json "$gd/mau/"
echo "Đã đồng bộ với $gd"
