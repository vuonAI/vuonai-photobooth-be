"""Giữ đúng khuôn mặt thật khi AI thay trang phục: khử chỗ cháy sáng, đặt đầu khách sẵn vào khung ảnh ra, rồi ghép lại mặt chụp
thật lên ảnh AI vẽ. Mặt chụp nét tới đâu thì lấy tới đó, phần webcam làm mờ hay cháy sáng thì lấy của ảnh AI.

Mô hình tìm mặt YuNet (yunet.onnx) lấy từ OpenCV Zoo, giấy phép MIT, (c) 2020 Shiqi Yu.
"""

import logging
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)

_YUNET = Path(__file__).with_name("yunet.onnx")
_GIONG_TOI_THIEU = 0.8  # tương quan giữa mặt thật và mặt AI vẽ sau khi căn, thấp hơn thì hai mặt lệch nhau, ghép vào sẽ lộ


def tim_mat(anh: np.ndarray) -> list[np.ndarray]:
    """Các khuôn mặt từ trái sang phải: x, y, rộng, cao, rồi năm mốc (hai mắt, mũi, hai khóe miệng), cuối cùng là độ chắc chắn."""
    cao, rong = anh.shape[:2]
    ti = min(1.0, 960 / max(cao, rong))
    nho = cv2.resize(anh, None, fx=ti, fy=ti, interpolation=cv2.INTER_AREA) if ti < 1 else anh
    _, mat = cv2.FaceDetectorYN.create(str(_YUNET), "", (nho.shape[1], nho.shape[0]), 0.75).detect(nho)
    if mat is None:
        return []
    mat = [np.concatenate([m[:14] / ti, m[14:]]) for m in mat]
    lon = max(m[3] for m in mat)
    return sorted((m for m in mat if m[3] > lon * 0.45), key=lambda m: m[0])  # bỏ người đi ngang ở xa phía sau


def bot_chay(anh: Image.Image) -> tuple[Image.Image, np.ndarray]:
    """Ảnh đã bớt chói trên mặt, và vùng da bị cháy sáng (0 tới 1). Ảnh không cháy thì giữ nguyên.

    Đèn rọi hoặc nền tối làm webcam chụp da quá sáng: kênh đỏ chạm trần trong khi hai kênh kia còn đủ nét. Chỗ đó lấy độ sáng theo
    kênh xanh lá, sắc da theo vùng chưa cháy bên cạnh, rồi hạ sáng cả ảnh. Chỉ dựa vào chỗ chạm trần nên không đổi màu da của ai.
    """
    goc = cv2.cvtColor(np.asarray(anh.convert("RGB")), cv2.COLOR_RGB2BGR)
    mat = tim_mat(goc)
    khong = np.zeros(goc.shape[:2], np.float32)
    if not mat:
        return anh, khong

    trong, dau = khong.copy(), khong.copy()
    for m in mat:
        trong = np.maximum(trong, _mat_na(m, khong.shape))
        x, y, w, h = (float(v) for v in m[:4])
        cv2.ellipse(dau, ((x + w / 2, y + h * 0.55), (w * 1.5, h * 1.7), 0), 1.0, -1)
    trong = trong > 0.5
    do = goc[..., 2].astype(np.float32)
    if not trong.any() or (do[trong] >= 250).mean() < 0.03:
        return anh, khong

    lam, luc, do_tt = cv2.split(_tuyen_tinh(goc))
    rong_mat = float(max(m[2] for m in mat))

    def quanh(x: np.ndarray) -> np.ndarray:  # trung bình vùng lân cận, tính trên ảnh thu nhỏ cho nhanh
        nho = cv2.GaussianBlur(cv2.resize(x, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA), (0, 0), 0.045 * rong_mat)
        return cv2.resize(nho, (x.shape[1], x.shape[0])) + 1e-5

    con_dung = dau * ((do > 60) & (do < 240))
    da = con_dung * ((do_tt > luc * 1.2) & (luc > lam * 0.8))
    la_da = np.clip((quanh(da) / quanh(con_dung) - 0.4) / 0.3, 0, 1)  # quanh đó chủ yếu là da, không phải áo trắng hay đèn
    ti_do, ti_lam = quanh(da * do_tt) / quanh(da * luc), quanh(da * lam) / quanh(da * luc)
    chay = cv2.GaussianBlur(np.clip((do - 232) / 18, 0, 1) * dau * la_da, (0, 0), 0.3 + 0.006 * rong_mat)

    nhat = 1 - 0.35 * np.clip((luc - 0.6) / 0.4, 0, 1)  # chỗ sáng nhất ngả dần về trắng như da thật
    do_moi = do_tt * (1 - chay) + np.maximum(do_tt, luc * (1 + (ti_do - 1) * nhat)) * chay
    lam_moi = lam * (1 - chay) + np.minimum(lam, luc * (1 + (ti_lam - 1) * nhat)) * chay
    ra = cv2.merge([lam_moi, luc, do_moi]) * min(1.0, 0.9 / float(np.percentile(do_moi[trong], 96)))
    ra = np.where(ra > 0.62, 0.62 + 0.38 * np.tanh((ra - 0.62) / 0.38), ra)
    return Image.fromarray(cv2.cvtColor(_sang_8bit(ra), cv2.COLOR_BGR2RGB)), chay


def dat_vao_khung(anh: Image.Image, canh: int, cao_mat: float = 0.205, tam_mat: float = 0.235) -> Image.Image:
    """Ảnh vuông nền trắng cạnh `canh`, khuôn mặt cao và nằm đúng chỗ như trong ảnh sẽ ra. Không thấy mặt thì cắt vuông ở giữa."""
    goc = np.asarray(anh.convert("RGB"))
    mat = tim_mat(cv2.cvtColor(goc, cv2.COLOR_RGB2BGR))
    if not mat:
        c = min(anh.size)
        trai, tren = (anh.width - c) // 2, (anh.height - c) // 2
        return anh.convert("RGB").crop((trai, tren, trai + c, tren + c)).resize((canh, canh), Image.Resampling.LANCZOS)

    x0, x1 = min(m[0] for m in mat), max(m[0] + m[2] for m in mat)
    cao = max(m[3] for m in mat)
    k = cao_mat * canh / cao
    if len(mat) > 1:  # cả nhóm phải lọt trong khung, chừa vai hai bên
        k = min(k, canh / (x1 - x0 + 2.2 * cao))
    ma_tran = np.array([[k, 0, canh / 2 - (x0 + x1) / 2 * k], [0, k, tam_mat * canh - float(np.mean([m[1] + m[3] / 2 for m in mat])) * k]])
    return Image.fromarray(_bien_doi(goc, ma_tran, (canh, canh), borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255)))


def ghep_mat_that(that: Image.Image, ve: Image.Image, chay: np.ndarray | None = None) -> Image.Image:
    """Ảnh AI vẽ với các khuôn mặt chụp thật. Mặt nào căn không khớp thì để nguyên mặt AI vẽ. `chay`: vùng cháy sáng của ảnh chụp."""
    nguon = cv2.cvtColor(np.asarray(that.convert("RGB")), cv2.COLOR_RGB2BGR)
    dich = cv2.cvtColor(np.asarray(ve.convert("RGB")), cv2.COLOR_RGB2BGR)
    mat_that, mat_ve = tim_mat(nguon), tim_mat(dich)
    if not mat_that or len(mat_that) != len(mat_ve):
        logger.info("báo xưa: thấy %d mặt trong ảnh chụp và %d mặt trong ảnh AI, không ghép mặt thật", len(mat_that), len(mat_ve))
        return ve

    if chay is None:
        chay = np.zeros(nguon.shape[:2], np.float32)
    ra = dich.astype(np.float32)
    for a, b in zip(mat_that, mat_ve, strict=True):
        ra = _ghep(nguon, chay, a, ra, b)
    return Image.fromarray(cv2.cvtColor(np.rint(np.clip(ra, 0, 255)).astype(np.uint8), cv2.COLOR_BGR2RGB))


def _ghep(nguon: np.ndarray, chay: np.ndarray, a: np.ndarray, dich: np.ndarray, b: np.ndarray) -> np.ndarray:
    ma_tran, _ = cv2.estimateAffinePartial2D(a[4:14].reshape(5, 2), b[4:14].reshape(5, 2), method=cv2.LMEDS)
    if ma_tran is None:
        return dich
    cao, rong = dich.shape[:2]
    mat_na = _mat_na(b, (cao, rong))

    # căn lại cho khít từng điểm ảnh theo nét mặt, trên vùng quanh mặt
    x, y, w, h = b[:4]
    x0, y0 = max(0, int(x - 0.15 * w)), max(0, int(y - 0.1 * h))
    x1, y1 = min(rong, int(x + 1.15 * w)), min(cao, int(y + 1.1 * h))
    doi = np.array([[1, 0, -x0], [0, 1, -y0]], np.float64)
    muc_tieu = cv2.cvtColor(dich[y0:y1, x0:x1].astype(np.uint8), cv2.COLOR_BGR2GRAY)
    dat = np.vstack([doi, [0, 0, 1]]) @ np.vstack([ma_tran, [0, 0, 1]])
    vung = cv2.warpAffine(cv2.cvtColor(nguon, cv2.COLOR_BGR2GRAY), dat[:2], (x1 - x0, y1 - y0), flags=cv2.INTER_AREA)
    cho_can = (mat_na[y0:y1, x0:x1] > 0.05).astype(np.uint8) * 255
    try:
        giong, chinh = cv2.findTransformECC(
            muc_tieu, vung, np.eye(2, 3, dtype=np.float32), cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 60, 1e-5), cho_can, 5
        )
    except cv2.error:
        giong, chinh = 0.0, np.eye(2, 3)
    if giong < _GIONG_TOI_THIEU:
        logger.info("báo xưa: mặt AI vẽ lệch mặt thật (%.2f), giữ mặt AI vẽ", giong)
        return dich

    nguoc = np.linalg.inv(np.vstack([chinh, [0, 0, 1]]))
    cuoi = np.linalg.inv(np.vstack([doi, [0, 0, 1]])) @ nguoc @ dat
    that = _bien_doi(nguon, cuoi[:2], (rong, cao), borderMode=cv2.BORDER_REPLICATE).astype(np.float32)

    def mo(x: np.ndarray, sigma: float) -> np.ndarray:
        return cv2.GaussianBlur(x, (0, 0), sigma)

    # ánh sáng chung lấy theo ảnh AI để hết bóng gắt và liền với cổ
    trong = np.clip(mat_na * 4, 0, 1)
    that += mo((dich - that) * trong[..., None], 0.08 * w) / np.maximum(mo(trong, 0.08 * w), 1e-3)[..., None]

    # nét mặt lấy của ảnh thật; chi tiết nhỏ hơn mức webcam còn giữ được (mi mắt, da) thì lấy của ảnh AI
    def do_net(x: np.ndarray, nho: float, lon: float) -> float:
        xam = cv2.cvtColor(np.clip(x, 0, 255).astype(np.uint8), cv2.COLOR_BGR2GRAY).astype(np.float32)
        return max(float((mo(xam, nho * w) - mo(xam, lon * w))[mat_na > 0.5].std()), 1e-3)

    sigma = w * float(np.interp(do_net(that, 0.002, 0.012) / do_net(dich, 0.002, 0.012), (0.55, 0.95), (0.012, 0.004)))
    dam = float(np.clip(do_net(dich, 0.02, 0.08) / do_net(that, 0.02, 0.08), 1, 1.6))  # ảnh mờ thì mắt môi cũng nhạt, đưa về độ đậm thường
    nen = mo(dich, 0.08 * w)
    mat = nen + (mo(that, sigma) - nen) * dam + dich - mo(dich, sigma)

    # chỗ da cháy sáng không còn gì để giữ
    bo = mo(cv2.warpAffine(chay, cuoi[:2], (rong, cao)), 0.03 * w)
    m = (mat_na * (1 - bo))[..., None]
    return dich * (1 - m) + mat * m


def _tuyen_tinh(anh: np.ndarray) -> np.ndarray:
    x = anh.astype(np.float32) / 255
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4).astype(np.float32)


def _sang_8bit(anh: np.ndarray) -> np.ndarray:
    x = np.clip(anh, 0, 1)
    return np.rint(np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055) * 255).astype(np.uint8)


def _bien_doi(anh: np.ndarray, ma_tran: np.ndarray, kich_thuoc: tuple[int, int], **bo_vien) -> np.ndarray:
    """warpAffine giữ nét; thu nhỏ thì làm mượt vừa đủ trước cho khỏi răng cưa"""
    ti = float(np.sqrt(abs(np.linalg.det(ma_tran[:2, :2]))))
    if ti < 0.75:
        anh = cv2.GaussianBlur(anh, (0, 0), 0.3 / ti)
    return cv2.warpAffine(anh, ma_tran, kich_thuoc, flags=cv2.INTER_CUBIC, **bo_vien)


def _mat_na(mat: np.ndarray, kich_thuoc: tuple[int, int]) -> np.ndarray:
    """Hình bầu dục trong khuôn mặt, từ trán tới cằm, nghiêng theo hai mắt, viền tan dần."""
    x, y, w, h = mat[:4]
    (x1, y1), (x2, y2) = mat[4:6], mat[6:8]
    goc = float(np.degrees(np.arctan2(y2 - y1, x2 - x1)))
    m = np.zeros(kich_thuoc, np.float32)
    cv2.ellipse(m, ((float(x + w / 2), float(y + h * 0.52)), (float(w * 0.8), float(h * 0.84)), goc), 1.0, -1)
    return cv2.GaussianBlur(m, (0, 0), float(w * 0.05))
