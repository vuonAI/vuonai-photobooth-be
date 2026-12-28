"""Plugin "Báo xưa": mỗi mẫu trang nhất là một bộ lọc ảnh của photobooth-app.

Bộ lọc `BaoXua.<slug>` nhận một tấm ảnh chụp và trả về cả trang báo có tấm ảnh đó; `BaoXua.<slug>--<loc>` dùng thêm
một bộ lọc ảnh (nau, mau, dam). Màn hình khách xem trước bằng GET /api/filter/<id>?filter=..., chốt bằng PATCH cùng
địa chỉ. Trang được chốt nằm trong thư viện của app nên in và chia sẻ dùng như ảnh thường.

API bộ lọc của app chỉ nhận mã bộ lọc, không nhận chữ tự do. Tên khách và chủ đề của dòng tít vì thế đi qua một cổng
riêng do plugin này mở ở 127.0.0.1:8001 (POST /khach); plugin nhớ khách đang đứng ở quầy và in dòng tít của họ lên
mọi trang dựng sau đó, cho tới khi màn hình khách gửi tin xóa.
"""

import json
import logging
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from PIL import Image

from photobooth.plugins import hookimpl
from photobooth.plugins.base_plugin import BaseFilter

from .trang_bao import BO_LOC, CAU_TIT, MayIn, viet_tit

logger = logging.getLogger(__name__)

CONG = int(os.environ.get("BAO_XUA_CONG", "8001"))
MAY_DUOC_GOI = {"127.0.0.1", "localhost", "::1"}       # chỉ trang mở từ chính máy này mới được gửi tên khách
TEN_DAI_NHAT = 16
_KHONG_HOP_LE = re.compile(r"[^0-9A-ZÀ-ỹ .'-]", re.IGNORECASE)


def lam_sach_ten(ten: object) -> str:
    """Tên in hoa, chỉ gồm chữ, số, dấu cách và vài dấu thường gặp trong tên."""
    ten = _KHONG_HOP_LE.sub("", str(ten or ""))
    return " ".join(ten.split())[:TEN_DAI_NHAT].strip().upper()


class BaoXua(BaseFilter):
    def __init__(self):
        super().__init__()

        self._may_in = MayIn()
        self._cong: ThreadingHTTPServer | None = None
        logger.info("báo xưa: %d mẫu trang nhất", len(self._may_in.mau))

    @hookimpl
    def start(self) -> None:
        plugin = self

        class NhanKhach(BaseHTTPRequestHandler):
            def log_message(self, format, *args):               # noqa: A002 - tên tham số của thư viện chuẩn
                logger.debug("cổng báo xưa: " + format, *args)

            def _nguon_hop_le(self) -> str | None:
                nguon = self.headers.get("Origin")
                if not nguon:
                    return ""                                   # gọi thẳng từ máy (curl), không phải từ một trang web
                return nguon if urlparse(nguon).hostname in MAY_DUOC_GOI else None

            def _tra(self, ma: int, noi_dung: dict) -> None:
                nguon = self._nguon_hop_le()
                than = json.dumps(noi_dung, ensure_ascii=False).encode()
                self.send_response(ma)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(than)))
                if nguon:
                    self.send_header("Access-Control-Allow-Origin", nguon)
                    self.send_header("Vary", "Origin")
                self.end_headers()
                self.wfile.write(than)

            def do_GET(self):                                   # noqa: N802
                if self._nguon_hop_le() is None:
                    return self._tra(403, {"loi": "nguồn không được phép"})
                self._tra(200, plugin.trang_thai())

            def do_POST(self):                                  # noqa: N802
                if self._nguon_hop_le() is None:
                    return self._tra(403, {"loi": "nguồn không được phép"})
                if urlparse(self.path).path != "/khach":
                    return self._tra(404, {"loi": "không có địa chỉ này"})
                try:
                    dai = min(int(self.headers.get("Content-Length") or 0), 4096)
                    tin = json.loads(self.rfile.read(dai) or b"{}")
                    if not isinstance(tin, dict):
                        raise ValueError("phải là một đối tượng JSON")
                except ValueError as exc:
                    return self._tra(400, {"loi": f"tin gửi không đọc được: {exc}"})
                plugin.dat_khach(tin.get("ten"), tin.get("chu_de"))
                self._tra(200, plugin.trang_thai())

        try:
            self._cong = ThreadingHTTPServer(("127.0.0.1", CONG), NhanKhach)
        except OSError as exc:
            logger.error("báo xưa: không mở được cổng %s để nhận tên khách: %s", CONG, exc)
            return
        self._cong.daemon_threads = True
        threading.Thread(target=self._cong.serve_forever, name="bao_xua_cong", daemon=True).start()
        logger.info("báo xưa: nhận tên khách ở http://127.0.0.1:%s/khach", CONG)

    @hookimpl
    def stop(self) -> None:
        if self._cong:
            self._cong.shutdown()
            self._cong.server_close()
            self._cong = None

    def dat_khach(self, ten: object, chu_de: object) -> None:
        chu_de = chu_de if chu_de in CAU_TIT else ""
        self._may_in.khach = {"ten": lam_sach_ten(ten), "chu_de": chu_de} if chu_de else {}

    def trang_thai(self) -> dict:
        khach = self._may_in.khach
        return {
            "khach": khach,
            "chu_de": list(CAU_TIT),
            # dòng tít sẽ in trên từng tờ, để màn hình khách hiện cho khách đọc
            "tit": {slug: viet_tit(slug, khach.get("ten", ""), khach.get("chu_de", "")) for slug in self._may_in.mau},
        }

    @hookimpl
    def mp_avail_filter(self) -> list[str]:
        return [self.unify(f"{slug}--{loc}" if loc else slug) for slug in self._may_in.mau for loc in BO_LOC]

    @hookimpl
    def mp_filter_pipeline_step(self, image: Image.Image, plugin_filter: str, preview: bool) -> Image.Image | None:
        ten_plugin, _, ma = str(getattr(plugin_filter, "value", plugin_filter)).partition(".")
        if ten_plugin != type(self).__name__ or not ma:
            return None  # bộ lọc của plugin khác

        slug, _, loc = ma.partition("--")
        return self._may_in.in_trang(image, slug, xem_truoc=preview, loc=loc)
