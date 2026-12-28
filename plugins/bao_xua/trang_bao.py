"""Ghép một tấm ảnh vào mẫu trang nhất báo xưa.

Không phụ thuộc vào photobooth-app, nên chạy thử riêng được:
    .venv/bin/python plugins/bao_xua/trang_bao.py anh.jpg thu-muc-ra
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime
from pathlib import Path

import pilgram2
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

logger = logging.getLogger(__name__)

DANH_SACH = Path("userdata/newspaper/mau/danh-sach.json")

# Bản xem trước dựng ở nửa kích thước cho nhanh, bản in dựng đủ kích thước.
TI_LE_XEM_TRUOC = 0.5

_THANG = {
    "en": "January February March April May June July August September October November December".split(),
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
    "de": "Januar Februar März April Mai Juni Juli August September Oktober November Dezember".split(),
    "it": "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split(),
    "ru": "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split(),
}


def _ngay_anh(d: date) -> str:
    return f"{_THANG['en'][d.month - 1]} {d.day}, {d.year}"


# Cách viết ngày của từng tờ báo. Mẫu nào không có ở đây thì viết ngày/tháng/năm.
_CACH_VIET_NGAY = {
    "saigon": lambda d: f"{d.day} tháng {d.month} năm {d.year}",
    "london": _ngay_anh,
    "newyork": lambda d: _ngay_anh(d).upper(),
    "paris": lambda d: f"{'1er' if d.day == 1 else d.day} {_THANG['fr'][d.month - 1]} {d.year}",
    "berlin": lambda d: f"{d.day}. {_THANG['de'][d.month - 1]} {d.year}",
    "roma": lambda d: f"{'1º' if d.day == 1 else d.day} {_THANG['it'][d.month - 1]} {d.year}",
    "moskva": lambda d: f"{d.day} {_THANG['ru'][d.month - 1]} {d.year} г.",
    "tokyo": lambda d: f"{d.year}年{d.month}月{d.day}日",
    "shanghai": lambda d: f"{d.year}年{d.month}月{d.day}日",
    "mientay": _ngay_anh,
}


# ---------- bộ lọc ảnh khách chọn sau khi chụp ----------
def _loc_nau(anh: Image.Image) -> Image.Image:
    return ImageOps.colorize(pilgram2.inkwell(anh).convert("L"), black="#2a1c10", white="#f3e4c2")


def _loc_dam(anh: Image.Image) -> Image.Image:
    xam = ImageOps.autocontrast(anh.convert("L"), cutoff=2)
    return ImageEnhance.Contrast(xam).enhance(1.45).convert("RGB")


BO_LOC = {
    "": lambda anh: pilgram2.inkwell(anh).convert("RGB"),  # đen trắng, mặc định
    "nau": _loc_nau,  # nâu xưa
    "mau": lambda anh: pilgram2.earlybird(anh).convert("RGB"),  # màu phim cũ
    "dam": _loc_dam,  # đen trắng đậm nét
}

# ---------- dòng tít riêng của khách, in thành băng chữ ở đáy ảnh ----------
_PHONG = "userdata/newspaper/fonts/"
# tiếng của từng tờ báo và phông chữ tít của nó
NGON_NGU = {
    "saigon": ("vi", "PlayfairDisplay-Variable.ttf"),
    "london": ("en", "OldStandard-Bold.ttf"),
    "newyork": ("en", "Anton-Regular.ttf"),
    "paris": ("fr", "PlayfairDisplay-Variable.ttf"),
    "berlin": ("de", "OldStandard-Bold.ttf"),
    "roma": ("it", "Anton-Regular.ttf"),
    "moskva": ("ru", "PTSerif-Bold.ttf"),
    "tokyo": ("ja", "ShipporiMincho-ExtraBold.ttf"),
    "shanghai": ("zh", "NotoSerifTC-Variable.ttf"),
    "mientay": ("en", "AlfaSlabOne-Regular.ttf"),
}
KHACH_KHONG_TEN = {
    "vi": "KHÁCH QUÝ",
    "en": "OUR GUEST",
    "fr": "NOTRE INVITÉ",
    "de": "UNSER GAST",
    "it": "L'OSPITE D'ONORE",
    "ru": "НАШ ГОСТЬ",
    "ja": "本日の主役",
    "zh": "今日主角",
}
# Câu tít viết sẵn theo chủ đề. Khi có khóa API thì thay hàm viet_tit bằng lời AI viết; phần in lên báo giữ nguyên.
CAU_TIT = {
    "anh-hung": {
        "vi": "{ten} CỨU CẢ BỮA TIỆC!",
        "en": "{ten} SAVES THE PARTY!",
        "fr": "{ten} SAUVE LA SOIRÉE !",
        "de": "{ten} RETTET DAS FEST!",
        "it": "{ten} SALVA LA FESTA!",
        "ru": "{ten} СПАСАЕТ ПРАЗДНИК!",
        "ja": "{ten}、宴を救う！",
        "zh": "{ten}拯救全場！",
    },
    "hai-huoc": {
        "vi": "{ten} LÀM CẢ PHÒNG CƯỜI NGHIÊNG NGẢ!",
        "en": "{ten} HAS THE WHOLE ROOM IN STITCHES!",
        "fr": "{ten} FAIT RIRE TOUTE LA SALLE !",
        "de": "{ten} BRINGT DEN SAAL ZUM LACHEN!",
        "it": "{ten} FA RIDERE TUTTA LA SALA!",
        "ru": "{ten} СМЕШИТ ВЕСЬ ЗАЛ!",
        "ja": "{ten}、会場を笑わせる！",
        "zh": "{ten}逗笑全場！",
    },
    "noi-tieng": {
        "vi": "{ten} VỪA TỚI, ỐNG KÍNH ĐỔ DỒN!",
        "en": "{ten} ARRIVES, CAMERAS GO WILD!",
        "fr": "{ten} ARRIVE, LES FLASHS CRÉPITENT !",
        "de": "{ten} KOMMT, ALLE KAMERAS KLICKEN!",
        "it": "{ten} ARRIVA, I FLASH IMPAZZISCONO!",
        "ru": "{ten} В ЗАЛЕ, КАМЕРЫ НЕ УМОЛКАЮТ!",
        "ja": "{ten}登場、カメラ殺到！",
        "zh": "{ten}登場　鏡頭齊聚！",
    },
}


def viet_tit(slug: str, ten: str, chu_de: str) -> str | None:
    """Dòng tít của khách bằng tiếng của tờ báo, hoặc None nếu khách chưa chọn chủ đề."""
    theo_tieng = CAU_TIT.get(chu_de)
    if not theo_tieng or slug not in NGON_NGU:
        return None
    tieng = NGON_NGU[slug][0]
    return theo_tieng[tieng].format(ten=ten or KHACH_KHONG_TEN[tieng])


def viet_ngay(slug: str, d: date) -> str:
    cach = _CACH_VIET_NGAY.get(slug)
    return cach(d) if cach else d.strftime("%d/%m/%Y")


def doc_danh_sach(duong_dan: Path = DANH_SACH) -> dict[str, dict]:
    """Danh sách mẫu do tao_trang_bao.py ghi ra, xếp theo slug."""
    try:
        return {mau["slug"]: mau for mau in json.loads(duong_dan.read_text(encoding="utf-8"))}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        logger.warning("không đọc được danh sách mẫu báo %s: %s", duong_dan, exc)
        return {}


class MayIn:
    """Giữ sẵn các lớp phủ cỡ xem trước để lướt qua 10 mẫu không phải đọc lại file lớn."""

    def __init__(self, danh_sach: Path = DANH_SACH):
        self.mau = doc_danh_sach(danh_sach)
        self._lop_nho: dict[str, tuple[float, Image.Image]] = {}
        # khách đang đứng ở quầy: {"ten": ..., "chu_de": ...}; màn hình khách gửi sang, xem bao_xua.py
        self.khach: dict[str, str] = {}

    def _lop_phu(self, slug: str, xem_truoc: bool) -> Image.Image:
        duong_dan = Path(self.mau[slug]["giay_cu"])
        if not xem_truoc:
            return Image.open(duong_dan).convert("RGBA")

        sua_luc = duong_dan.stat().st_mtime
        da_co = self._lop_nho.get(slug)
        if da_co and da_co[0] == sua_luc:
            return da_co[1]

        lop = Image.open(duong_dan).convert("RGBA")
        lop = lop.resize((round(lop.width * TI_LE_XEM_TRUOC), round(lop.height * TI_LE_XEM_TRUOC)), Image.Resampling.LANCZOS)
        self._lop_nho[slug] = (sua_luc, lop)
        return lop

    def in_trang(self, anh: Image.Image, slug: str, xem_truoc: bool = False, ngay: date | None = None, loc: str = "") -> Image.Image:
        """Trả về trang báo hoàn chỉnh (RGB) có ảnh đặt trong ô ảnh của mẫu."""
        if slug not in self.mau:
            raise ValueError(f"không có mẫu báo '{slug}'")
        if loc not in BO_LOC:
            raise ValueError(f"không có bộ lọc ảnh '{loc}'")

        mau = self.mau[slug]
        lop = self._lop_phu(slug, xem_truoc)
        ti_le = TI_LE_XEM_TRUOC if xem_truoc else 1.0

        o = mau["o_anh"]
        x, y = round(o["pos_x"] * ti_le), round(o["pos_y"] * ti_le)
        rong, cao = round(o["width"] * ti_le), round(o["height"] * ti_le)

        trong_o = ImageOps.fit(anh.convert("RGB"), (rong, cao), Image.Resampling.LANCZOS, centering=(0.5, 0.5))
        trong_o = BO_LOC[loc](trong_o)
        self._ve_tit_khach(trong_o, slug)

        trang = Image.new("RGB", lop.size, "white")
        trang.paste(trong_o, (x, y))
        trang.paste(lop, (0, 0), lop)

        self._ve_ngay(trang, slug, ti_le, ngay or datetime.now().date())
        return trang

    def _ve_tit_khach(self, trong_o: Image.Image, slug: str) -> None:
        """Băng đen chữ kem ở đáy ảnh, kiểu chú thích ảnh của báo lá cải; chữ tự co cho vừa một dòng."""
        tit = viet_tit(slug, self.khach.get("ten", ""), self.khach.get("chu_de", ""))
        if not tit:
            return

        rong, cao = trong_o.size
        cao_bang = round(cao * 0.17)
        le = round(rong * 0.03)
        phong = _PHONG + NGON_NGU[slug][1]
        co = round(cao_bang * 0.62)
        while True:
            font = ImageFont.truetype(phong, size=co)
            if "Variable" in phong:
                try:
                    font.set_variation_by_axes([900])  # nét đậm nhất của phông biến thiên
                except OSError:
                    pass
            x0, y0, x1, y1 = font.getbbox(tit)
            if x1 - x0 <= rong - 2 * le or co <= 8:
                break
            co -= max(1, co // 14)

        ve = ImageDraw.Draw(trong_o, "RGBA")
        ve.rectangle((0, cao - cao_bang, rong, cao), fill=(14, 11, 9, 235))
        ve.line((0, cao - cao_bang, rong, cao - cao_bang), fill=(238, 226, 196, 255), width=max(1, cao_bang // 28))
        ve.text((rong / 2 - (x0 + x1) / 2, cao - cao_bang / 2 - (y0 + y1) / 2), tit, fill=(244, 234, 208, 255), font=font)

    def _ve_ngay(self, trang: Image.Image, slug: str, ti_le: float, ngay: date) -> None:
        dong = self.mau[slug].get("ngay")
        if not dong:
            return

        chu = dong["text"].format(date=viet_ngay(slug, ngay))
        font = ImageFont.truetype(dong["font"], size=max(1, round(dong["font_size"] * ti_le)))
        ImageDraw.Draw(trang).text((round(dong["pos_x"] * ti_le), round(dong["pos_y"] * ti_le)), chu, fill=dong["color"], font=font)


if __name__ == "__main__":
    import sys

    anh_vao, thu_muc_ra = Path(sys.argv[1]), Path(sys.argv[2])
    thu_muc_ra.mkdir(parents=True, exist_ok=True)
    may = MayIn()
    with Image.open(anh_vao) as anh_goc:
        for ten in may.mau:
            for xem_truoc in (True, False):
                duoi = "nho" if xem_truoc else "lon"
                may.in_trang(anh_goc, ten, xem_truoc).save(thu_muc_ra / f"{ten}-{duoi}.jpg", quality=88)
                print(ten, duoi)
