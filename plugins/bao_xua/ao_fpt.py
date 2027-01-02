"""Ảnh chân dung mặc áo polo Đại học FPT, nền trắng.

AI chỉ thay áo quần và nền, tư thế tay chân giữ theo ảnh chụp. Khách được đặt sẵn vào khung trước khi gửi đi, mặt chụp thật
được ghép lại sau khi nhận về, nên nét mặt trong ảnh ra là của ảnh chụp chứ không phải do AI nghĩ ra.
Thư mục fpt/ giữ ảnh áo, logo trắng và lời nhắc; đổi áo hay logo thì thay tệp cùng tên.
"""

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from photobooth.plugins.filter_ai_restyler.config import AiStyle
from photobooth.plugins.filter_ai_restyler.filter_ai_restyler import FilterAiRestyler

from .khuon_mat import bot_chay, dat_vao_khung, ghep_mat_that

_THU_MUC = Path(__file__).with_name("fpt")
CANH = 1248  # cạnh ảnh vuông, chia hết cho 16

KIEU_FPT = AiStyle(
    id="fpt-ao-polo",
    name="Áo polo FPT",
    prompt=(_THU_MUC / "loi-nhac.txt").read_text(encoding="utf-8"),
    reference_images=[_THU_MUC / "ao.jpg", _THU_MUC / "logo.png"],
)


def ve_ao_fpt(ai: FilterAiRestyler, anh: Image.Image) -> Image.Image:
    anh, chay = bot_chay(anh)
    ve = ai.do_filter(dat_vao_khung(anh, CANH), KIEU_FPT, size=(CANH, CANH))
    return _nen_trang(ghep_mat_that(anh, ve, chay))


def _nen_trang(anh: Image.Image) -> Image.Image:
    """Nền AI vẽ gần trắng nhưng còn lợn cợn: đưa phần nền nối liền với mép ảnh về đúng #FFFFFF."""
    ra = np.asarray(anh.convert("RGB")).copy()
    gan_trang = (ra.min(axis=2) >= 242).astype(np.uint8)
    _, nhan = cv2.connectedComponents(gan_trang, connectivity=4)
    mep = np.unique(np.concatenate([nhan[0], nhan[-1], nhan[:, 0], nhan[:, -1]]))
    ra[np.isin(nhan, mep[mep > 0])] = 255
    return Image.fromarray(ra)
