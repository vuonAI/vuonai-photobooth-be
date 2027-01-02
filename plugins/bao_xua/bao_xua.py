"""Plugin "Báo xưa": mỗi mẫu trang nhất là một bộ lọc ảnh của photobooth-app.

Bộ lọc `BaoXua.<slug>` nhận một tấm ảnh chụp và trả về cả trang báo có tấm ảnh đó; `BaoXua.<slug>--<loc>` dùng thêm
một bộ lọc ảnh (nau, mau, dam). Màn hình khách xem trước bằng GET /api/filter/<id>?filter=..., chốt bằng PATCH cùng
địa chỉ. Trang được chốt nằm trong thư viện của app nên in và chia sẻ dùng như ảnh thường.

API bộ lọc của app chỉ nhận mã bộ lọc, không nhận chữ tự do. Tên khách và chủ đề của dòng tít vì thế đi qua một cổng
riêng do plugin này mở ở 127.0.0.1:8001 (POST /khach); plugin nhớ khách đang đứng ở quầy và in dòng tít của họ lên
mọi trang dựng sau đó, cho tới khi màn hình khách gửi tin xóa.

Cùng cổng đó, POST /hoa-trang nhờ plugin AI Style Filter vẽ lại tấm ảnh của khách theo một kiểu trong hoa_trang.py.
Kết quả là một ảnh mới trong thư viện, ảnh thật giữ nguyên, nên khách đổi qua lại và ghép báo như với mọi ảnh khác.
Ở mục báo xưa, màn hình khách gọi bốn kiểu của tờ đang xem cho khách lựa, rồi xóa những ảnh khách không lấy.
Ở mục ảnh Tết, một lần chụp gọi đủ sáu concept và giữ cả sáu ảnh dọc.
"""

import json
import logging
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID, uuid4

from PIL import Image, ImageOps

from photobooth import PATH_CAMERA_ORIGINAL, PATH_PROCESSED
from photobooth.plugins import hookimpl, pm
from photobooth.plugins.base_plugin import BaseFilter
from photobooth.plugins.filter_ai_restyler.config import AiStyle
from photobooth.plugins.filter_ai_restyler.filter_ai_restyler import FilterAiRestyler
from photobooth.utils.helper import filename_str_time

from .hoa_trang import KHO_ANH_TET, KIEU_ANH, KIEU_TET, KIEU_THEO_BAO
from .trang_bao import BO_LOC, CAU_TIT, MayIn, viet_tit

logger = logging.getLogger(__name__)

CONG = int(os.environ.get("BAO_XUA_CONG", "8001"))
HOST = os.environ.get("BAO_XUA_HOST", "127.0.0.1")
MAY_DUOC_GOI = {"127.0.0.1", "localhost", "::1"}  # chỉ trang mở từ chính máy này mới được gửi tên khách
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
            def log_message(self, format, *args):  # noqa: A002 - tên tham số của thư viện chuẩn
                logger.debug("cổng báo xưa: " + format, *args)

            def _nguon_hop_le(self) -> str | None:
                nguon = self.headers.get("Origin")
                if not nguon:
                    return ""  # gọi thẳng từ máy (curl), không phải từ một trang web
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

            def do_GET(self):  # noqa: N802
                if self._nguon_hop_le() is None:
                    return self._tra(403, {"loi": "nguồn không được phép"})
                self._tra(200, plugin.trang_thai())

            def do_POST(self):  # noqa: N802
                if self._nguon_hop_le() is None:
                    return self._tra(403, {"loi": "nguồn không được phép"})
                duong_dan = urlparse(self.path).path
                if duong_dan not in ("/khach", "/hoa-trang"):
                    return self._tra(404, {"loi": "không có địa chỉ này"})
                try:
                    dai = min(int(self.headers.get("Content-Length") or 0), 4096)
                    tin = json.loads(self.rfile.read(dai) or b"{}")
                    if not isinstance(tin, dict):
                        raise ValueError("phải là một đối tượng JSON")
                except ValueError as exc:
                    return self._tra(400, {"loi": f"tin gửi không đọc được: {exc}"})
                if duong_dan == "/hoa-trang":
                    return self._hoa_trang(tin.get("id"), tin.get("kieu"), tin.get("payment_order"))
                plugin.dat_khach(tin.get("ten"), tin.get("chu_de"))
                self._tra(200, plugin.trang_thai())

            def _hoa_trang(self, anh_id: object, ma_kieu: object, payment_order: object) -> None:
                kieu = KIEU_ANH.get(str(ma_kieu))
                if not kieu:
                    return self._tra(400, {"loi": "không có kiểu hóa trang này"})
                from photobooth.routers.api.payments import consume_payment_use, refund_payment_use, update_payment_use_status

                action = "tet" if kieu in KIEU_TET else "hoa_trang"
                invoice = str(payment_order or "")
                use_id = consume_payment_use(invoice, action) if invoice else None
                if not use_id:
                    return self._tra(402, {"loi": "thanh toán chưa hoàn tất hoặc đơn đã hết lượt"})
                if not update_payment_use_status(invoice, use_id, "processing"):
                    refund_payment_use(invoice, use_id, "fulfillment_state_update_failed")
                    return self._tra(503, {"loi": "không cập nhật được trạng thái xử lý lượt"})
                try:
                    moi = plugin.hoa_trang(UUID(str(anh_id)), kieu)
                except Exception as exc:
                    refund_payment_use(invoice, use_id)
                    logger.error("báo xưa: không hóa trang được ảnh %s kiểu %s: %s", anh_id, kieu.id, exc)
                    return self._tra(502, {"loi": "không hóa trang được ảnh này"})
                update_payment_use_status(invoice, use_id, "succeeded")
                self._tra(200, {"id": str(moi)})

        try:
            self._cong = ThreadingHTTPServer((HOST, CONG), NhanKhach)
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
        hop_le = isinstance(chu_de, str) and chu_de in CAU_TIT
        self._may_in.khach = {"ten": lam_sach_ten(ten), "chu_de": str(chu_de)} if hop_le else {}

    def trang_thai(self) -> dict:
        khach = self._may_in.khach
        return {
            "khach": khach,
            "chu_de": list(CAU_TIT),
            # các kiểu AI hóa trang của từng tờ báo, rỗng khi plugin AI đang tắt
            "hoa_trang": {slug: [{"ma": kieu.id, "ten": kieu.name} for kieu in bo] for slug, bo in KIEU_THEO_BAO.items()} if self._ai() else {},
            # các concept ảnh Tết, cũng rỗng khi plugin AI đang tắt
            "tet": [{"ma": kieu.id, "ten": kieu.name} for kieu in KIEU_TET] if self._ai() else [],
            # dòng tít sẽ in trên từng tờ, để màn hình khách hiện cho khách đọc
            "tit": {slug: viet_tit(slug, khach.get("ten", ""), khach.get("chu_de", "")) for slug in self._may_in.mau},
        }

    @staticmethod
    def _ai() -> FilterAiRestyler | None:
        ai = next((plugin for plugin in pm.get_plugins() if isinstance(plugin, FilterAiRestyler)), None)
        return ai if ai and ai.mp_avail_filter() else None  # đang tắt thì không có bộ lọc nào

    def hoa_trang(self, anh_id: UUID, kieu: AiStyle) -> UUID:
        """Thêm vào thư viện bản AI hóa trang của một tấm ảnh và trả về mã của bản đó."""
        # app nạp plugin trước khi dựng xong các dịch vụ, nên chỉ lấy chúng lúc dùng tới
        from photobooth.container import container
        from photobooth.database.models import Mediaitem
        from photobooth.services.mediaprocessing.processes import process_phase1images

        ai = self._ai()
        if not ai:
            raise RuntimeError("plugin AI Style Filter đang tắt")

        kho = container.mediacollection_service
        that = kho.get_item(anh_id)
        with Image.open(kho.cache.get_cached_repr(item=that, dimension="full", processed=False).filepath) as anh:
            anh = ImageOps.exif_transpose(anh).convert("RGB")
            ket_qua = ai.do_filter(anh, kieu, size=KHO_ANH_TET if kieu in KIEU_TET else None)

        tep = Path(PATH_CAMERA_ORIGINAL, f"{filename_str_time()}_{kieu.id}.jpg")
        ket_qua.save(tep, quality=95)
        moi = Mediaitem(
            id=uuid4(),
            job_identifier=uuid4(),
            media_type="image",
            captured_original=tep,
            processed=Path(PATH_PROCESSED, tep.name),
            pipeline_config=that.pipeline_config | {"image_filter": "original"},
            show_in_gallery=that.show_in_gallery,
        )
        process_phase1images(tep, moi)
        kho.add_item(moi)
        return moi.id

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
