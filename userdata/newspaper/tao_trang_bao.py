"""Vẽ 10 mẫu trang nhất báo xưa theo phong cách nhiều nước cho photobooth-app.

Chạy từ thư mục gốc của app:

    .venv/bin/python userdata/newspaper/tao_trang_bao.py                     # vẽ cả 10 mẫu
    .venv/bin/python userdata/newspaper/tao_trang_bao.py paris tokyo         # chỉ vẽ vài mẫu
    .venv/bin/python userdata/newspaper/tao_trang_bao.py --xem-thu anh.jpg   # ghép thử một ảnh

Mỗi mẫu ra hai file PNG trong thư mục mau/. Ô ảnh trong file trong suốt, app ghép ảnh
chụp của khách vào đó (canvas_img_front của action collage).

    <mẫu>-giay-cu.png   giấy cũ ngả màu, để xem trên màn hình và chia sẻ
    <mẫu>-in-an.png     nền trắng, mực đen, để in ra giấy thật

mau/danh-sach.json ghi vị trí ô ảnh và dòng ngày của từng mẫu, phải khớp với cấu hình
action trong app. Tên báo đều là tên đặt ra, không dùng tên tờ báo có thật.
Muốn đổi chữ thì sửa trong hàm mau_... của mẫu đó rồi chạy lại; cỡ chữ bài tự co giãn
cho vừa cột.

Thêm --holobox để vẽ bản đứng 9:16 (mau/<mẫu>-hop-giay-cu.png, mau/danh-sach-hop.json).
"""

# ruff: noqa: E501  (bài báo là các câu dài, ngắt dòng chỉ làm khó đọc)

import json
import sys
from functools import cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = Path(__file__).parent
FONTS = HERE / "fonts"
RA = HERE / "mau"

W, H = 1654, 2339  # A4 dọc ở 200 dpi
# Bản cho Holobox (thùng đứng 9:16): trang cao thêm THEM điểm ảnh và phần cao thêm dồn hết vào ô ảnh,
# các phần chữ giữ nguyên. Chạy với --holobox; mặc định THEM = 0 là bản A4 để in.
H_HOLOBOX = round(W * 16 / 9)
THEM = 0


def lon_canh_anh() -> float:
    """Cỡ chữ lớn nhất cho cột đứng cạnh ảnh: bản Holobox cột cao hơn nhiều nên cho chữ to tới mức lấp kín."""
    return 1.3 + THEM / 2400  # to hơn nữa thì tít trong khung và bảng chấm dẫn bị tràn cột


LE = 70
PHAI = W - LE
RONG = W - 2 * LE

OS, OSB, OSI = "OldStandard-Regular.ttf", "OldStandard-Bold.ttf", "OldStandard-Italic.ttf"
PF, PFI = "PlayfairDisplay-Variable.ttf", "PlayfairDisplay-Italic-Variable.ttf"
FELL, FELLI, FELLSC = "IMFeENrm28P.ttf", "IMFeENit28P.ttf", "IMFeENsc28P.ttf"
BODONI, BODONII = "BodoniModa-Variable.ttf", "BodoniModa-Italic-Variable.ttf"
PT, PTB, PTI = "PTSerif-Regular.ttf", "PTSerif-Bold.ttf", "PTSerif-Italic.ttf"
OSWALD, ANTON, SLAB = "Oswald-Variable.ttf", "Anton-Regular.ttf", "AlfaSlabOne-Regular.ttf"
MINCHO, MINCHOB, DELA = "ShipporiMincho-Regular.ttf", "ShipporiMincho-ExtraBold.ttf", "DelaGothicOne-Regular.ttf"
TC = "NotoSerifTC-Variable.ttf"
FRAKTUR = "UnifrakturMaguntia-Book.ttf"


# ---------------------------------------------------------------- CÔNG CỤ VẼ


@cache
def F(ten: str, co: int, dam: int | None = None, opsz: int | None = None) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(FONTS / ten), co)
    if dam is not None or opsz is not None:
        gia_tri: list[float] = []
        for truc in f.get_variation_axes():
            ten_truc = truc["name"].decode() if isinstance(truc["name"], bytes) else truc["name"]
            v: int = truc["default"] or 0
            if "eight" in ten_truc and dam is not None:
                v = dam
            elif "ptical" in ten_truc and opsz is not None:
                v = opsz
            gia_tri.append(int(min(max(v, truc["minimum"] or 0), truc["maximum"] or v)))
        f.set_variation_by_axes(gia_tri)
    return f


class Trang:
    """Một trang báo: lớp mực đen và lớp mực màu thứ hai (son)."""

    def __init__(self):
        self.muc = Image.new("L", (W, H), 0)
        self.son = Image.new("L", (W, H), 0)
        self.d = ImageDraw.Draw(self.muc)
        self.s = ImageDraw.Draw(self.son)


def rong_chu(d, chu, f, gian=0) -> int:
    return round(d.textlength(chu, font=f) + gian * max(len(chu) - 1, 0))


def ve_chu(d, x, y, chu, f, gian=0, fill=255):
    if not gian:
        d.text((x, y), chu, font=f, fill=fill)
        return
    for ky_tu in chu:
        d.text((x, y), ky_tu, font=f, fill=fill)
        x += d.textlength(ky_tu, font=f) + gian


def ve_giua(d, y, chu, f, gian=0, trai=LE, phai=PHAI, fill=255):
    ve_chu(d, trai + (phai - trai - rong_chu(d, chu, f, gian)) // 2, y, chu, f, gian, fill)


def ve_phai(d, x_phai, y, chu, f, gian=0, fill=255):
    ve_chu(d, x_phai - rong_chu(d, chu, f, gian), y, chu, f, gian, fill)


def vua_khit(d, chu, tao_font, rong_toi_da, co, gian=0):
    """Cỡ chữ lớn nhất không vượt quá chiều rộng cho phép."""
    while co > 10 and rong_chu(d, chu, tao_font(co), gian) > rong_toi_da:
        co -= 2
    return tao_font(co)


def cao_net(d, chu, f) -> int:
    hop = d.textbbox((0, 0), chu, font=f)
    return hop[3] - hop[1]


def sat_mep(d, y, chu, f, gian=0, trai=LE, phai=PHAI, fill=255):
    """Vẽ dòng chữ lớn canh giữa với mép trên của nét chữ nằm đúng tại y. Trả về y dưới chân chữ."""
    hop = d.textbbox((0, 0), chu, font=f)
    ve_giua(d, y - hop[1], chu, f, gian, trai, phai, fill)
    return y + hop[3] - hop[1]


def ke(d, y, day=2, trai=LE, phai=PHAI, fill=255):
    d.rectangle([trai, y, phai, y + day - 1], fill=fill)
    return y + day


def ke_doi(d, y, day_tren=6, day_duoi=2, trai=LE, phai=PHAI):
    y = ke(d, y, day_tren, trai, phai) + 5
    return ke(d, y, day_duoi, trai, phai)


def ke_cot(d, cot, khe):
    """Đường kẻ dọc giữa các cột."""
    for x, y0, y1 in cot[1:]:
        d.rectangle([x - khe // 2, y0, x - khe // 2, y1], fill=255)


def ngoi_sao(d, cx, cy, r, fill=255):
    diem = []
    for i in range(10):
        goc = -np.pi / 2 + i * np.pi / 5
        ban_kinh = r if i % 2 == 0 else r * 0.42
        diem.append((cx + ban_kinh * np.cos(goc), cy + ban_kinh * np.sin(goc)))
    d.polygon(diem, fill=fill)


def hinh_thoi(d, cx, cy, r, fill=255):
    d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=fill)


def hoa_van(d, y, trai, phai, kieu_hoa="sao"):
    """Hoa văn ngăn bài: hai nét kẻ và một hình ở giữa."""
    giua = (trai + phai) // 2
    ke(d, y, 1, trai, giua - 26)
    ke(d, y, 1, giua + 26, phai)
    if kieu_hoa == "sao":
        ngoi_sao(d, giua, y + 1, 11)
    else:
        hinh_thoi(d, giua, y, 9)
        hinh_thoi(d, giua - 17, y, 4)
        hinh_thoi(d, giua + 17, y, 4)


def khung_anh(d, o_anh, kieu_khung="don"):
    x, y, w, h = o_anh
    if kieu_khung == "don":
        d.rectangle([x - 4, y - 4, x + w + 3, y + h + 3], outline=255, width=2)
    elif kieu_khung == "dam":
        d.rectangle([x - 8, y - 8, x + w + 7, y + h + 7], outline=255, width=8)
    elif kieu_khung == "doi":
        d.rectangle([x - 5, y - 5, x + w + 4, y + h + 4], outline=255, width=3)
        d.rectangle([x - 14, y - 14, x + w + 13, y + h + 13], outline=255, width=1)
    elif kieu_khung == "hoa":
        d.rectangle([x - 6, y - 6, x + w + 5, y + h + 5], outline=255, width=4)
        d.rectangle([x - 20, y - 20, x + w + 19, y + h + 19], outline=255, width=1)
        d.rectangle([x - 26, y - 26, x + w + 25, y + h + 25], outline=255, width=2)
        for cx, cy in ((x - 23, y - 23), (x + w + 22, y - 23), (x - 23, y + h + 22), (x + w + 22, y + h + 22)):
            d.rectangle([cx - 16, cy - 16, cx + 16, cy + 16], fill=0)
            hinh_thoi(d, cx, cy, 16)
            hinh_thoi(d, cx, cy, 7, fill=0)


def chu_xoay(anh: Image.Image, x, y, chu, f, goc=90, fill=255, gian=0):
    """Dán một dòng chữ đã xoay lên lớp mực."""
    do = ImageDraw.Draw(anh)
    hop = do.textbbox((0, 0), chu, font=f)
    tam = Image.new("L", (round(rong_chu(do, chu, f, gian)) + 8, round(hop[3] - hop[1]) + 8), 0)
    ve_chu(ImageDraw.Draw(tam), 4, 4 - hop[1], chu, f, gian)
    tam = tam.rotate(goc, expand=True)
    anh.paste(fill, (round(x), round(y)), tam)


def ngat_dong(d, chu, f, rong, thut_dau=0):
    dong, hien_tai, rong_ht = [], [], thut_dau
    cach = d.textlength(" ", font=f)
    for tu in chu.split():
        rong_tu = d.textlength(tu, font=f)
        if hien_tai and rong_ht + rong_tu > rong:
            dong.append(hien_tai)
            hien_tai, rong_ht = [], 0
        hien_tai.append(tu)
        rong_ht += rong_tu + cach
    if hien_tai:
        dong.append(hien_tai)
    return dong


def ve_dong(d, x, y, tu, f, rong, thut=0, deu=True, giua=False):
    """Một dòng chữ: canh đều hai bên, canh trái (dòng cuối đoạn) hoặc canh giữa."""
    cach = d.textlength(" ", font=f)
    rong_tu = sum(d.textlength(t, font=f) for t in tu)
    khe = len(tu) - 1
    buoc, cx = cach, x + thut
    if giua:
        cx = x + (rong - rong_tu - cach * khe) / 2
    elif deu and khe:
        buoc = min((rong - thut - rong_tu) / khe, cach * 3)
    for t in tu:
        d.text((cx, y), t, font=f, fill=255)
        cx += d.textlength(t, font=f) + buoc


def doan_giua(d, y, chu, f, cao, trai=LE, phai=PHAI):
    """Đoạn chữ canh giữa, tự xuống dòng. Trả về y sau đoạn."""
    for tu in ngat_dong(d, chu, f, phai - trai):
        ve_dong(d, trai, y, tu, f, phai - trai, giua=True)
        y += cao
    return y


def kieu(s, tit, bai, hop_tit=None, hop=None, **khac):
    """Bộ kiểu chữ cho một dòng chảy, phóng theo hệ số s. Mỗi phông là (file, cỡ, đậm, opsz)."""

    def f(spec):
        return F(spec[0], round(spec[1] * s), *spec[2:])

    hop = hop or bai
    k = {
        "tit": f(tit),
        "tit_cao": round(tit[1] * 1.3 * s),
        "bai": f(bai),
        "cao": round(bai[1] * 1.32 * s),
        "thut": round(bai[1] * 1.2 * s),
        "hop_tit": f(hop_tit or tit),
        "hop_tit_cao": round((hop_tit or tit)[1] * 1.45 * s),
        "hop": f(hop),
        "hop_cao": round(hop[1] * 1.32 * s),
        "s": s,
    }
    k.update(khac)
    return k


class Dong:
    """Dòng chảy của bài qua một dãy cột cùng chiều rộng.

    Khối: ("tit", chữ) tít bài, ("bai", chữ) đoạn văn, ("tin", chữ) tin gạch đầu dòng,
    ("sao",) hoa văn ngăn bài, ("hop", tít, [đoạn | (nhãn, giá trị)]) khung rao vặt.
    """

    def __init__(self, d, cot, rong, k, ve=True):
        self.d, self.cot, self.rong, self.k, self.ve = d, cot, rong, k, ve
        self.i, self.y = 0, cot[0][1]

    def _dong(self, khoi_list):
        d, k, rong = self.d, self.k, self.rong
        ds = []  # (cao, hàm vẽ(x, y), dính dòng sau, là khoảng trống)

        def them(cao, ve=None, dinh=False, trong=False):
            ds.append((cao, ve, dinh, trong))

        for khoi in khoi_list:
            loai = khoi[0]
            if loai == "tit":
                f, kieu_tit, gian = k["tit"], k.get("tit_kieu", "ngan"), k.get("tit_gian", 0)
                if kieu_tit == "nen":  # nhãn chữ trắng trên nền đen
                    cao = k["tit_cao"] + 6
                    them(cao + 14, lambda x, y, c=khoi[1], f=f, cao=cao, gian=gian: self._nhan(x, y, c, f, cao, gian), True)
                    continue
                if kieu_tit == "hai":
                    them(10, lambda x, y: ke(d, y, 2, x, x + rong), True)
                for tu in ngat_dong(d, khoi[1], f, rong):
                    c = " ".join(tu)
                    them(k["tit_cao"], lambda x, y, c=c, f=f, gian=gian: ve_giua(d, y, c, f, gian, x, x + rong), True)
                if kieu_tit == "ngan":
                    them(round(18 * k["s"]), lambda x, y: ke(d, y + 5, 2, x + rong // 2 - 60, x + rong // 2 + 60), True)
                elif kieu_tit == "hai":
                    them(14, lambda x, y: ke(d, y + 4, 1, x, x + rong), True)
                else:
                    them(6, None, True)
            elif loai == "bai":
                f = k["bai"]
                dong = ngat_dong(d, khoi[1], f, rong, k["thut"])
                for i, tu in enumerate(dong):
                    thut, deu = (k["thut"] if i == 0 else 0), i < len(dong) - 1
                    them(k["cao"], lambda x, y, tu=tu, thut=thut, deu=deu, f=f: ve_dong(d, x, y, tu, f, rong, thut, deu))
                them(round(k["cao"] * 0.2), None, False, True)
            elif loai == "tin":
                f, lui = k["bai"], round(k["cao"] * 1.05)
                dong = ngat_dong(d, khoi[1], f, rong - lui)
                for i, tu in enumerate(dong):
                    them(k["cao"], lambda x, y, tu=tu, i=i, n=len(dong), f=f, lui=lui: self._tin(x, y, tu, f, lui, i, n))
                them(round(k["cao"] * 0.25), None, False, True)
            elif loai == "sao":
                them(round(40 * k["s"]), lambda x, y: hoa_van(d, y + round(18 * k["s"]), x + 40, x + rong - 40, k.get("hoa", "sao")))
            elif loai == "hop":
                dem = round(20 * k["s"])
                trong_hop = rong - 2 * dem
                phan = []  # (cao, hàm vẽ(x, y))
                for doan in khoi[2]:
                    if isinstance(doan, tuple):
                        phan.append((k["hop_cao"], lambda x, y, doan=doan, rong=trong_hop: self._cham(x, y, doan, rong)))
                        continue
                    dong = ngat_dong(d, doan, k["hop"], trong_hop)
                    for i, tu in enumerate(dong):
                        deu = i < len(dong) - 1
                        phan.append(
                            (
                                k["hop_cao"],
                                lambda x, y, tu=tu, deu=deu, rong=trong_hop: ve_dong(d, x, y, tu, k["hop"], rong, 0, deu, k.get("hop_giua", False)),
                            )
                        )
                    phan.append((round(k["hop_cao"] * 0.3), None))
                cao = dem + k["hop_tit_cao"] + 14 + sum(c for c, _ in phan) + dem // 2
                them(cao + round(24 * k["s"]), lambda x, y, khoi=khoi, phan=phan, cao=cao, dem=dem: self._hop(x, y, khoi[1], phan, cao, dem))
        return ds

    def _nhan(self, x, y, chu, f, cao, gian):
        d = self.d
        d.rectangle([x, y, x + rong_chu(d, chu, f, gian) + 28, y + cao], fill=255)
        hop = d.textbbox((0, 0), chu, font=f)
        ve_chu(d, x + 14, y + (cao - (hop[3] - hop[1])) // 2 - hop[1], chu, f, gian, fill=0)
        d.rectangle([x, y + cao, x + self.rong, y + cao + 2], fill=255)

    def _tin(self, x, y, tu, f, lui, i, n):
        if i == 0:
            self.d.text((x, y), "—", font=f, fill=255)
        ve_dong(self.d, x + lui, y, tu, f, self.rong - lui, 0, i < n - 1)

    def _cham(self, x, y, doan, rong):
        """Dòng có dấu chấm dẫn: nhãn ........ giá trị."""
        d, f = self.d, self.k["hop"]
        d.text((x, y), doan[0], font=f, fill=255)
        ve_phai(d, x + rong, y, doan[1], f)
        cx = x + d.textlength(doan[0], font=f) + 10
        ket = x + rong - d.textlength(doan[1], font=f) - 16
        while cx < ket:
            d.text((cx, y), ".", font=f, fill=255)
            cx += 11

    def _hop(self, x, y, tit, phan, cao, dem):
        d, k, rong = self.d, self.k, self.rong
        y0 = y
        y += dem
        ve_giua(d, y, tit, k["hop_tit"], k.get("hop_gian", 6), x, x + rong)
        y += k["hop_tit_cao"]
        ke(d, y, 1, x + dem, x + rong - dem)
        y += 14
        for c, ve in phan:
            if ve:
                ve(x + dem, y)
            y += c
        khung = k.get("hop_khung", "doi")
        d.rectangle([x, y0, x + rong - 1, y0 + cao], outline=255, width=6 if khung == "dam" else 3)
        if khung == "doi":
            d.rectangle([x + 7, y0 + 7, x + rong - 8, y0 + cao - 7], outline=255, width=1)

    def rot(self, khoi_list, nguyen=False) -> bool:
        """Rót các khối vào cột. nguyen=True: chỉ đăng khi còn đủ chỗ cho cả khối trong một cột."""
        ds = self._dong(khoi_list)
        if nguyen:
            tong = sum(c for c, *_ in ds)
            if self.y + tong > self.cot[self.i][2]:
                if self.i + 1 >= len(self.cot) or tong > self.cot[self.i + 1][2] - self.cot[self.i + 1][1]:
                    return False
                self.i += 1
                self.y = self.cot[self.i][1]
        j = 0
        while j < len(ds):
            cao, ve, _, trong = ds[j]
            can, m = cao, j
            while ds[m][2] and m + 1 < len(ds):  # tít không được nằm một mình cuối cột
                m += 1
                can += ds[m][0]
            x, y0, y1 = self.cot[self.i]
            if self.y + can > y1:
                if self.y == y0 or self.i + 1 >= len(self.cot):
                    return False
                self.i += 1
                self.y = self.cot[self.i][1]
                continue
            if trong and self.y == y0:
                j += 1
                continue
            if ve and self.ve:
                ve(x, self.y)
            self.y += cao
            j += 1
        return True

    def trong(self) -> int:
        return self.cot[self.i][2] - self.y + sum(y1 - y0 for _, y0, y1 in self.cot[self.i + 1 :])


def vua_cot(d, khoi, cot, rong, tao_kieu, them=(), lon=1.3, nho=0.7, ten=""):
    """Rót bài vào cột với cỡ chữ lớn nhất còn vừa, rồi lấp chỗ trống bằng các tin dự phòng."""
    s = lon
    while s > nho and not Dong(d, cot, rong, tao_kieu(s), ve=False).rot(khoi):
        s -= 0.02
    dong = Dong(d, cot, rong, tao_kieu(s))
    du = dong.rot(khoi)
    for kh in them:
        dong.rot([kh], nguyen=True)
    print(f"    {ten}: cỡ chữ ×{s:.2f}, còn trống {dong.trong()}px" + ("" if du else "   ← KHÔNG ĐỦ CHỖ, hãy rút bớt chữ"))
    return dong


# ---- chữ dọc cho báo Nhật và Trung Hoa

DOC = {"「": "﹁", "」": "﹂", "『": "﹃", "』": "﹄", "（": "︵", "）": "︶", "、": "︑", "。": "︒", "，": "︐", "…": "︙"}
CUOI_DONG = "、。，」』）"
KANA_NHO = "ぁぃぅぇぉっゃゅょゎァィゥェォッャュョ"  # trong chữ dọc nằm lệch lên góc trên bên phải


def cot_doc(d, cx, y, chu, f, o, fill=255):
    """Một cột chữ dọc, tâm cột tại cx. Trả về y sau chữ cuối."""
    for ky_tu in chu:
        if ky_tu not in " 　":
            lech = o * 0.12 if ky_tu in KANA_NHO else 0
            d.text((cx + lech, y + o / 2 - lech), DOC.get(ky_tu, ky_tu), font=f, anchor="mm", fill=fill)
        y += o
    return y


class DongDoc:
    """Dòng chảy chữ dọc qua các tầng; trong mỗi tầng cột chữ đi từ phải sang trái.

    Khối: ("tit", "dòng một|dòng hai"), ("bai", chữ), ("tin", chữ), ("gach",) nét kẻ ngăn bài.
    """

    def __init__(self, d, tang, k, ve=True):
        self.d, self.tang, self.k, self.ve = d, tang, k, ve
        self.i, self.x, self.thua = 0, tang[0][2], 0

    def _hang(self, rong):
        while self.i < len(self.tang):
            x0, y0, x1, y1 = self.tang[self.i]
            if self.x - rong >= x0:
                self.x -= rong
                return self.x + rong / 2, y0, y1
            self.i += 1
            if self.i < len(self.tang):
                self.x = self.tang[self.i][2]
        return None

    def rot(self, khoi_list) -> bool:
        d, k = self.d, self.k
        for khoi in khoi_list:
            loai = khoi[0]
            if loai == "tit":
                self._hang(k["hang"] * 0.3)
                for phan in khoi[1].split("|"):
                    while phan:
                        h = self._hang(k["tit_hang"])
                        if not h:
                            self.thua += len(phan)
                            break
                        cx, y0, y1 = h
                        n = max(int((y1 - y0) // k["tit_o"]), 1)
                        doan, phan = phan[:n], phan[n:]
                        if self.ve:
                            cot_doc(d, cx, y0 + 6, doan, k["tit"], k["tit_o"])
                self._hang(k["hang"] * 0.35)
            elif loai in ("bai", "tin"):
                chu, dau = list(khoi[1]), True
                while chu:
                    h = self._hang(k["hang"])
                    if not h:
                        self.thua += len(chu)
                        break
                    cx, y0, y1 = h
                    n = max(int((y1 - y0) // k["o"]) - (1 if dau else 0), 1)
                    if len(chu) > n and chu[n] in CUOI_DONG and n > 1:
                        n -= 1  # không để dấu câu đứng đầu cột
                    doan, chu = chu[:n], chu[n:]
                    if self.ve:
                        if dau and loai == "tin":
                            hinh_thoi(d, cx, y0 + k["o"] * 0.5, k["o"] * 0.22)
                        cot_doc(d, cx, y0 + (k["o"] if dau else 0), "".join(doan), k["bai"], k["o"])
                    dau = False
            elif loai == "gach":
                h = self._hang(k["hang"])
                if h and self.ve:
                    d.line([(h[0], h[1] + 8), (h[0], h[2] - 8)], fill=255, width=2)
        return self.thua == 0

    def trong(self) -> int:
        if self.i >= len(self.tang):
            return 0
        return round(self.x - self.tang[self.i][0] + sum(x1 - x0 for x0, _, x1, _ in self.tang[self.i + 1 :]))


def vua_doc(d, khoi, tang, tao_kieu, them=(), lon=1.5, nho=0.7, ten=""):
    s = lon
    while s > nho and not DongDoc(d, tang, tao_kieu(s), ve=False).rot(khoi):
        s -= 0.02
    k = tao_kieu(s)
    dong = DongDoc(d, tang, k)
    du = dong.rot(khoi)
    for kh in them:  # tin dự phòng: chỉ đăng khi còn đủ chỗ
        thu = DongDoc(d, tang, k, ve=False)
        thu.i, thu.x = dong.i, dong.x
        if thu.rot([kh]):
            dong.rot([kh])
    print(f"    {ten}: cỡ chữ ×{s:.2f}, còn trống {dong.trong()}px" + ("" if du else "   ← KHÔNG ĐỦ CHỖ, hãy rút bớt chữ"))


def hop_doc(d, o, dong, khung="doi", fill=255):
    """Khung quảng cáo chữ dọc: dong là [(chữ, phông, ô chữ)], xếp từ phải sang trái."""
    x0, y0, x1, y1 = o
    d.rectangle([x0, y0, x1, y1], outline=fill, width=6 if khung == "dam" else 3)
    if khung == "doi":
        d.rectangle([x0 + 7, y0 + 7, x1 - 7, y1 - 7], outline=fill, width=1)
    buoc = (x1 - x0 - 24) / len(dong)
    for i, (chu, f, o_chu) in enumerate(dong):
        cx = x1 - 12 - buoc * (i + 0.5)
        cot_doc(d, cx, y0 + ((y1 - y0) - len(chu) * o_chu) / 2, chu, f, o_chu, fill)


# ---------------------------------------------------------------- CÁC MẪU BÁO
# Mỗi hàm vẽ một mẫu và trả về ô ảnh cùng dòng ngày do app tự điền.


def ngay(chu, vi_tri, phong, co):
    return {"text": chu, "pos_x": round(vi_tri[0]), "pos_y": round(vi_tri[1]), "font": phong, "font_size": co}


def mau_saigon(t: Trang):
    """Sài Gòn thập niên 1930: tên báo chữ gô-tích, hai tai báo, ba cột bài."""
    d = t.d
    d.rectangle([34, 34, W - 35, H - 35], outline=255, width=2)

    ten = "Nhật Báo Kỷ Niệm"
    y = 62
    f_ten = vua_khit(d, ten, lambda co: F("GrenzeGotisch-Variable.ttf", co, 800), RONG - 520, 200)
    hop = d.textbbox((0, 0), ten, font=f_ten)
    cao_ten = hop[3] - hop[1]
    ve_giua(d, y - hop[1] + 8, ten, f_ten)
    for trai, dong in ((LE, ("NĂM THỨ NHẤT", "SỐ 01")), (PHAI - 230, ("GIÁ BÁN", "MỘT NỤ CƯỜI"))):
        ty = y + cao_ten // 2 - 52
        d.rectangle([trai, ty, trai + 229, ty + 112], outline=255, width=2)
        d.rectangle([trai + 5, ty + 5, trai + 224, ty + 107], outline=255, width=1)
        ve_giua(d, ty + 20, dong[0], F(OSB, 23), 2, trai, trai + 230)
        ve_giua(d, ty + 58, dong[1], F(PF, 27, 800), 1, trai, trai + 230)
    y += cao_ten + 34
    ve_giua(d, y, "TIẾNG NÓI CỦA NHỮNG NGÀY VUI  ·  RA MỖI KHI CÓ TIỆC", F(OSB, 23), 4)
    y += 44

    y = ke_doi(d, y) + 12
    vi_tri_ngay = (LE + 6, y)
    ve_giua(d, y - 1, "ẤN BẢN ĐẶC BIỆT", F(PF, 27, 800), 6)
    ve_phai(d, PHAI - 6, y, "Tòa soạn: ngay tại quầy chụp ảnh", F(OSI, 26))
    y = ke_doi(d, y + 46, 2, 6) + 30

    f_phu = F(PF, 30, 700)
    rong_phu = rong_chu(d, "TIN ĐẶC BIỆT TRONG NGÀY", f_phu, 8)
    ve_giua(d, y, "TIN ĐẶC BIỆT TRONG NGÀY", f_phu, 8)
    for cx in (W // 2 - rong_phu // 2 - 34, W // 2 + rong_phu // 2 + 34):
        ngoi_sao(d, cx, y + 22, 13)
    y += 54
    tit = "KHÁCH QUÝ LÊN TRANG NHẤT!"
    y = sat_mep(d, y, tit, vua_khit(d, tit, lambda co: F(PF, co, 900), RONG, 150)) + 26
    sa_po = "Nụ cười rạng rỡ khiến cả tòa soạn phải dừng máy in để kịp đưa tin ngay trong đêm"
    ve_giua(d, y, sa_po, vua_khit(d, sa_po, lambda co: F(PFI, co, 500), RONG - 40, 40))
    y += 58

    o_anh = (LE, y, RONG, 852 + THEM)
    khung_anh(d, o_anh)
    y += o_anh[3] + 16
    chu_thich = "Ảnh do phóng viên bản báo ghi tại chỗ. Nhân vật trong ảnh từ chối bình luận, chỉ cười."
    ve_giua(d, y, chu_thich, vua_khit(d, chu_thich, lambda co: F(OSI, co), RONG, 27))
    y = ke_doi(d, y + 44, 2, 2) + 20

    day = H - 118
    khe = 38
    rong_cot = (RONG - 2 * khe) // 3
    cot = [(LE + i * (rong_cot + khe), y, day) for i in range(3)]
    ke_cot(d, cot, khe)

    def k(s):
        return kieu(s, (PF, 31, 800), (OS, 25), (PF, 34, 900), (OSI, 25))

    bai = [
        ("tit", "CẢ BUỔI TIỆC XÔN XAO"),
        (
            "bai",
            "Theo tin riêng của bản báo, vào lúc buổi tiệc đang vui nhất, một nhóm khách quý đã bước tới trước ống kính và lập tức làm sáng cả gian phòng. Ai có mặt cũng tấm tắc khen.",
        ),
        ("bai", "Phóng viên ảnh chỉ kịp bấm máy một lần. Tấm ảnh ấy nay được đưa lên trang nhất để bạn đọc gần xa cùng thưởng lãm."),
        ("sao",),
        ("tit", "LỜI NGƯỜI CHỨNG KIẾN"),
        (
            "bai",
            "Một vị khách đứng gần đó quả quyết: «Tôi đã dự nhiều đám tiệc, song chưa lần nào thấy ai ăn ảnh như vậy.» Bí quyết, theo lời vị này, rất giản dị: đứng cạnh người mình quý và nghĩ tới một chuyện vui.",
        ),
        ("sao",),
        ("tit", "DỰ BÁO THỜI TIẾT"),
        (
            "bai",
            "Hôm nay trời đẹp, lòng người phơi phới. Chiều tối có mưa lời chúc, gió hiu hiu thổi từ phía bàn tiệc. Đêm về nhiều tiếng cười, đôi nơi có hát hò. Nhiệt độ tình thân tiếp tục tăng. Bà con ra đường nhớ mang theo nụ cười.",
        ),
        ("sao",),
        ("tit", "TIN VẮN"),
        ("tin", "Bàn tiệc báo tin món ngon vẫn còn, xin quý khách chớ ngại."),
        ("tin", "Ban nhạc hứa chơi thêm một bài nếu tiếng vỗ tay đủ lớn."),
        ("tin", "Tòa soạn cảm tạ quý khách đã ghé qua và để lại một kiểu ảnh đẹp."),
    ]
    vua_cot(d, bai, cot[:2], rong_cot, k, [("tin", "Diễn văn ngắn gọn, cả phòng thở phào.")], ten="bài")
    rao = [
        (
            "hop",
            "RAO VẶT",
            [
                "CẦN TÌM người chụp chung thêm một kiểu ảnh nữa. Ai nhận lời xin tới ngay quầy chụp ảnh, không cần hẹn trước.",
                "NHẮN TIN: Ai để quên nụ cười trước ống kính, xin quay lại nhận. Tòa soạn vẫn giữ hộ.",
            ],
        ),
        ("hop", "KÍNH CÁO", ["Số báo này không bán. Xin quý khách giữ làm kỷ niệm, lồng khung treo tường hoặc chuyền tay cho người thân cùng xem."]),
    ]
    vua_cot(d, rao, cot[2:], rong_cot, k, ten="rao vặt")

    ke_doi(d, day + 14, 2, 2)
    ve_giua(d, day + 34, "In tại nhà in Niềm Vui  ·  Đọc xong xin chuyền tay nhau  ·  Hẹn gặp lại ở số báo sau", F(OSI, 23), 1)
    return {"o_anh": o_anh, "ngay": ngay("Phát hành ngày {date}", vi_tri_ngay, OSI, 26)}


def mau_london(t: Trang):
    """London thời Victoria: chữ nhỏ dày đặc, tít xếp tầng, cột tin chạy suốt bên phải."""
    d = t.d
    ten = "The Evening Jubilee"
    y = sat_mep(d, 62, ten, vua_khit(d, ten, lambda co: F("PirataOne-Regular.ttf", co), RONG - 160, 230)) + 22
    ve_giua(d, y, "AND GENERAL ADVERTISER FOR HAPPY OCCASIONS.", F(FELLSC, 27), 5)
    y += 46
    y = ke_doi(d, y, 5, 1) + 10
    vi_tri_ngay = (LE + 6, y)
    ve_giua(d, y, "LATE EDITION.", F(FELLSC, 28), 6)
    ve_phai(d, PHAI - 6, y, "Price One Penny.", F(FELLI, 28))
    y = ke_doi(d, y + 44, 1, 5) + 20

    khe = 30
    rong_cot = (RONG - 3 * khe) // 4
    x4 = LE + 3 * (rong_cot + khe)
    giua_phai = x4 - khe  # mép phải của khối ba cột bên trái
    giua = (LE + giua_phai) // 2
    day = H - 104

    # tít xếp tầng phía trên ảnh
    ya = y
    tit = "A MOST REMARKABLE PORTRAIT."
    ya = sat_mep(d, ya + 4, tit, vua_khit(d, tit, lambda co: F(PF, co, 900), giua_phai - LE, 90), 0, LE, giua_phai) + 14
    ke(d, ya, 2, giua - 90, giua + 90)
    ya += 14
    phu = "DISTINGUISHED GUESTS CAPTURED BY THE CAMERA."
    ve_giua(d, ya, phu, vua_khit(d, phu, lambda co: F(FELLSC, co), giua_phai - LE, 40, 2), 2, LE, giua_phai)
    ya += 52
    ke(d, ya, 1, giua - 60, giua + 60)
    ya += 12
    ya = (
        doan_giua(
            d,
            ya,
            "Scenes of Uncommon Merriment.—The Company Declared the Handsomest of the Season.—Dancing Resumed.",
            F(FELLI, 30),
            38,
            LE,
            giua_phai,
        )
        + 12
    )

    rong_anh = giua_phai - LE
    o_anh = (LE, ya, rong_anh, round(rong_anh / 1.5) + THEM)
    khung_anh(d, o_anh)
    ya += o_anh[3] + 14
    ya = (
        doan_giua(
            d,
            ya,
            "From a photograph taken on the spot by our own artist. The sitters declined to make any statement, and merely smiled.",
            F(FELLI, 24),
            30,
            LE,
            giua_phai,
        )
        + 8
    )
    ya = ke_doi(d, ya, 1, 1) + 14

    def k(s):
        return kieu(s, (FELLSC, 27), (FELL, 24), (PF, 27, 900), (FELLI, 24), tit_gian=1, hoa="thoi")

    cot = [(LE + i * (rong_cot + khe), ya, day) for i in range(3)]
    ke_cot(d, cot, khe)
    bai = [
        ("tit", "THE GRAND OCCASION."),
        (
            "bai",
            "We are requested to state, upon the very best authority, that the entertainment held this evening surpassed in brilliancy every assembly of the present season. The company began to arrive at an early hour, and by the time the lamps were lit the rooms presented a scene of the liveliest animation.",
        ),
        (
            "bai",
            "It was at the height of the festivities that the distinguished persons whose likeness we have the honour to publish above were prevailed upon to stand before the photographic apparatus. The operator, a gentleman of long experience, assures us that he has seldom met with sitters of such natural grace, nor with smiles so entirely unprompted.",
        ),
        (
            "bai",
            "The portrait was secured in a single exposure. Those who were present declare that the room grew perceptibly brighter at the moment the shutter fell, a circumstance which our scientific correspondent is at a loss to explain.",
        ),
        ("sao",),
        ("tit", "OPINION OF THE COMPANY."),
        (
            "bai",
            "A lady of the party, on being shown the result, was heard to remark that it ought to be framed without delay. In this opinion we most heartily concur, and we recommend the same course to every reader who is fortunate enough to obtain a copy of the present number.",
        ),
        (
            "bai",
            "The dancing was afterwards resumed with great spirit, and was kept up, we understand, until an hour which this journal forbears to mention.",
        ),
    ]
    them = [
        ("tin", "The carriages are ordered for a very late hour."),
        ("tin", "No complaints whatever have been received."),
        ("tin", "The cake is spoken of in the highest terms."),
    ]
    vua_cot(d, bai, cot, rong_cot, k, them, ten="bài chính")

    # cột tin chạy suốt bên phải
    d.rectangle([x4 - khe // 2, y, x4 - khe // 2, day], fill=255)
    tin = [
        ("tit", "LATEST INTELLIGENCE."),
        (
            "bai",
            "BY ELECTRIC TELEGRAPH.—Reports from all quarters of the room agree that the evening is a complete success. Further particulars are expected hourly.",
        ),
        ("sao",),
        ("tit", "THE WEATHER."),
        (
            "bai",
            "Fair and settled, with a rising tendency to laughter. Light breezes from the direction of the supper table. Outlook for the remainder of the evening: excellent.",
        ),
        ("sao",),
        ("tit", "COURT AND SOCIETY."),
        (
            "bai",
            "The guests of honour arrived punctually and were received with every mark of affection. They wore, by general consent, the most becoming smiles seen in town this year.",
        ),
        ("sao",),
        ("tit", "THE MUSIC."),
        (
            "bai",
            "The band has undertaken to give one piece more, provided the applause be sufficiently warm. The public is earnestly desired to do its duty.",
        ),
        ("sao",),
        ("hop", "WANTED,", ["A Partner for one more photograph. Apply at once to the camera. No references required."]),
        ("hop", "LOST,", ["One Smile, left before the lens this evening. The owner may recover it upon application; the Editor is keeping it safe."]),
        (
            "hop",
            "NOTICE.",
            [
                "This paper is not for sale. Readers are respectfully invited to keep it as a souvenir, or to pass it from hand to hand among their friends."
            ],
        ),
    ]
    vua_cot(
        d, tin, [(x4, y, day)], rong_cot, k, [("tin", "Supper is announced. Our correspondent lays down his pen.")], lon=lon_canh_anh(), ten="cột tin"
    )

    ke_doi(d, day + 14, 1, 3)
    ve_giua(d, day + 34, "Printed and Published at the Office of Good Cheer, where Orders and Compliments are Received.", F(FELLI, 25))
    return {"o_anh": o_anh, "ngay": ngay("London, {date}.", vi_tri_ngay, FELLI, 28)}


def mau_newyork(t: Trang):
    """New York thập niên 1920: băng EXTRA, tít khổng lồ, bảng tỉ số."""
    d = t.d
    ten = "The Daily Sensation"
    f_ten = vua_khit(d, ten, lambda co: F("ManufacturingConsent-Regular.ttf", co), RONG - 560, 190)
    hop = d.textbbox((0, 0), ten, font=f_ten)
    cao_ten = hop[3] - hop[1]
    y = 58
    ve_giua(d, y - hop[1], ten, f_ten)
    for trai, dong in ((LE, ("WEATHER", "Fair & Jolly")), (PHAI - 250, ("FINAL", "EDITION"))):
        ty = y + cao_ten // 2 - 54
        d.rectangle([trai, ty, trai + 249, ty + 108], outline=255, width=3)
        ve_giua(d, ty + 10, dong[0], F(OSWALD, 30, 700), 3, trai, trai + 250)
        ve_giua(d, ty + 54, dong[1], F(OSWALD, 30, 400), 1, trai, trai + 250)
    y += cao_ten + 20
    y = ke_doi(d, y, 3, 1) + 8
    vi_tri_ngay = (LE + 6, y)
    ve_giua(d, y, "VOL. I  —  No. 1", F(OSB, 26), 2)
    ve_phai(d, PHAI - 6, y, "PRICE: ONE SMILE", F(OSB, 26), 2)
    y = ke(d, y + 42, 1) + 14

    d.rectangle([LE, y, PHAI, y + 104], fill=255)
    f_extra = F(ANTON, 78)
    r = rong_chu(d, "EXTRA!", f_extra, 6)
    for i in range(3):
        cx = W // 2 + (i - 1) * 440
        sat_mep(d, y + 20, "EXTRA!", f_extra, 6, cx - r // 2, cx + r // 2, fill=0)
    for cx in (W // 2 - 220, W // 2 + 220):
        ngoi_sao(d, cx, y + 52, 22, fill=0)
    y += 104 + 22

    for dong in ("GUESTS STEAL", "THE WHOLE SHOW!"):
        y = sat_mep(d, y, dong, vua_khit(d, dong, lambda co: F(ANTON, co), RONG, 290)) + 22
    phu = "CAMERA CATCHES BEST-LOOKING CROWD IN TOWN  —  PARTY DECLARED A SMASH HIT"
    ve_giua(d, y, phu, vua_khit(d, phu, lambda co: F(OSWALD, co, 600), RONG, 42))
    y = ke_doi(d, y + 58, 2, 2) + 18

    rong_anh = 1016
    o_anh = (LE, y, rong_anh, round(rong_anh / 1.5) + THEM)
    khung_anh(d, o_anh, "dam")
    x_ben = LE + rong_anh + 36
    y_duoi = y + o_anh[3] + 18
    y_duoi = (
        doan_giua(
            d,
            y_duoi,
            "CAUGHT IN THE ACT — Our photographer snapped these swell folks having the time of their lives. They did not deny it.",
            F(OSI, 25),
            32,
            LE,
            LE + rong_anh,
        )
        + 4
    )

    def k(s):
        return kieu(s, (OSWALD, 32, 700), (OS, 25), (ANTON, 38), (OSB, 25), tit_kieu="hai", tit_gian=1, hop_khung="dam", hop_gian=3)

    ben = [
        ("hop", "THE BOX SCORE", [("Smiles", "Plenty"), ("Laughs", "Loud"), ("Dull moments", "None"), ("Dances", "Lost count"), ("Regrets", "Zero")]),
        ("tit", "SAYS WHO?"),
        ("bai", "“Best party of the year, and you can print that,” said one guest. So we did."),
        ("bai", "Asked for the secret, another guest said: stand next to somebody you like, look at the camera, and think of something funny."),
    ]
    vua_cot(
        d, ben, [(x_ben, y - 8, y_duoi)], PHAI - x_ben, k, [("tin", "More on Page 2, if there were a Page 2.")], lon=lon_canh_anh(), ten="cột bên"
    )

    y = ke_doi(d, y_duoi + 6, 2, 2) + 16
    day = H - 104
    khe = 36
    rong_cot = (RONG - 2 * khe) // 3
    cot = [(LE + i * (rong_cot + khe), y, day) for i in range(3)]
    ke_cot(d, cot, khe)
    bai = [
        ("tit", "NOBODY WANTS TO GO HOME"),
        (
            "bai",
            "NEW YORK, tonight — The joint was jumping and the band was hot when the folks pictured above stepped up to the camera and stopped the show cold. Eyewitnesses say the flash went off, the crowd let out a cheer, and nobody has quit grinning since.",
        ),
        (
            "bai",
            "Our photographer, a hard-boiled veteran of a thousand parties, called it the easiest picture he ever took. “They just stood there and looked like a million bucks,” he told this paper.",
        ),
        ("tit", "BAND PLAYS ON"),
        (
            "bai",
            "The orchestra promised one more number if the applause got loud enough. It got loud enough. At press time the dance floor was still full and the management had given up looking at the clock.",
        ),
        ("tit", "FLASHES"),
        ("tin", "The cake is going fast. Step lively."),
        ("tin", "Speeches ran short, to general relief."),
        ("tin", "Lost: one dull moment. Nobody is looking for it."),
        (
            "hop",
            "NOTICE TO READERS",
            ["This paper is not for sale. Hang it on the wall, show it to the neighbors, and tell them you made the front page."],
        ),
    ]
    vua_cot(d, bai, cot, rong_cot, k, [("tin", "Weather tomorrow: who cares."), ("tin", "The management thanks you.")], ten="bài")

    ke(d, day + 14, 3)
    ve_giua(d, day + 30, "ALL THE NEWS THAT'S FUN TO PRINT", F(OSWALD, 28, 600), 8)
    return {"o_anh": o_anh, "ngay": ngay("NEW YORK, {date}", vi_tri_ngay, OSB, 26)}


def mau_paris(t: Trang):
    """Paris khoảng năm 1900: phụ trương có tranh lớn, khung hoa văn, ít chữ."""
    d = t.d
    d.rectangle([32, 32, W - 33, H - 33], outline=255, width=3)
    d.rectangle([42, 42, W - 43, H - 43], outline=255, width=1)
    y = 70
    ve_giua(d, y, "PREMIÈRE ANNÉE   ·   NUMÉRO 1   ·   PARAÎT LES JOURS DE FÊTE", F(OSB, 22), 4)
    y += 44
    ten = "La Gazette des Fêtes"
    y = sat_mep(d, y, ten, vua_khit(d, ten, lambda co: F("AbrilFatface-Regular.ttf", co), RONG - 60, 190)) + 28
    phu = "SUPPLÉMENT ILLUSTRÉ"
    f_phu = F(PF, 36, 700)
    r = rong_chu(d, phu, f_phu, 16)
    ve_giua(d, y, phu, f_phu, 16)
    for trai, phai in ((LE + 20, W // 2 - r // 2 - 40), (W // 2 + r // 2 + 40, PHAI - 20)):
        ke(d, y + 22, 1, trai, phai)
        ke(d, y + 28, 1, trai, phai)
        hinh_thoi(d, phai if trai < W // 2 else trai, y + 25, 9)
    y += 64
    y = ke(d, y, 2) + 10
    vi_tri_ngay = (LE + 10, y)
    ve_giua(d, y, "Huit pages de bonne humeur", F(OSI, 27))
    ve_phai(d, PHAI - 10, y, "Prix : un sourire", F(OSI, 27))
    y = ke(d, y + 44, 2) + 54

    rong_anh = 1394
    o_anh = ((W - rong_anh) // 2, y, rong_anh, 960 + THEM)
    khung_anh(d, o_anh, "hoa")
    y += o_anh[3] + 52
    tit = "Un portrait qui fait sensation"
    y = sat_mep(d, y, tit, vua_khit(d, tit, lambda co: F(PFI, co, 700), RONG - 200, 78)) + 26
    phu = "LES INVITÉS D'HONNEUR SURPRIS PAR NOTRE PHOTOGRAPHE AU PLUS FORT DE LA FÊTE"
    ve_giua(d, y, phu, vua_khit(d, phu, lambda co: F(OSB, co), RONG - 80, 26, 3), 3)
    y += 46
    hoa_van(d, y, LE + 300, PHAI - 300, "thoi")
    y += 26

    day = H - 112
    khe = 50
    rong_cot = (RONG - khe - 40) // 2
    cot = [(LE + 20 + i * (rong_cot + khe), y, day) for i in range(2)]
    ke_cot(d, cot, khe)

    def k(s):
        return kieu(s, (PF, 30, 800), (OS, 26), tit_gian=5, hoa="thoi")

    bai = [
        ("tit", "LA SOIRÉE"),
        (
            "bai",
            "La fête battait son plein lorsque les personnes que l'on voit ci-dessus ont bien voulu poser devant l'objectif de notre photographe. De mémoire d'invité, on n'avait jamais vu sourires plus éclatants ni compagnie plus élégante.",
        ),
        (
            "bai",
            "Le cliché fut pris d'un seul coup. Notre opérateur, qui en a pourtant vu d'autres, assure n'avoir jamais eu la tâche aussi facile : « Ils se sont placés, ils ont souri, et la salle s'est éclairée. »",
        ),
        ("sao",),
        ("tit", "ÉCHOS"),
        ("tin", "L'orchestre promet un dernier morceau si les applaudissements sont assez nourris."),
        ("tin", "Le buffet, nous dit-on, n'a pas encore dit son dernier mot."),
        ("tin", "Les discours furent brefs. L'assistance en a paru soulagée."),
        ("tin", "Ce numéro ne se vend pas : on le garde en souvenir, on l'encadre, ou on le fait passer à ses amis."),
    ]
    vua_cot(d, bai, cot, rong_cot, k, [("tin", "On danse encore à l'heure où nous mettons sous presse.")], ten="bài")

    ke(d, day + 16, 1, LE + 20, PHAI - 20)
    ve_giua(d, day + 30, "Imprimerie de la Bonne Humeur  ·  Les compliments sont reçus à toute heure", F(OSI, 24), 1)
    return {"o_anh": o_anh, "ngay": ngay("Paris, le {date}", vi_tri_ngay, OSI, 27)}


def mau_berlin(t: Trang):
    """Berlin thập niên 1920: tên báo và tít chữ Fraktur, ảnh bên phải, bốn cột."""
    d = t.d
    ten = "Berliner Festblatt"
    y = sat_mep(d, 60, ten, vua_khit(d, ten, lambda co: F(FRAKTUR, co), RONG - 60, 250)) + 20
    ve_giua(d, y, "Unabhängige Tageszeitung für gute Laune und frohe Feste", F(FRAKTUR, 36))
    y += 56
    y = ke_doi(d, y, 6, 2) + 10
    vi_tri_ngay = (LE + 6, y)
    ve_giua(d, y - 4, "Abend-Ausgabe", F(FRAKTUR, 34))
    ve_phai(d, PHAI - 6, y, "Preis: ein Lächeln", F(OS, 26))
    y = ke_doi(d, y + 44, 2, 6) + 24

    khe = 30
    rong_cot = (RONG - 3 * khe) // 4
    ve_chu(d, LE, y, "DAS EREIGNIS DES ABENDS", F(OSB, 24), 5)
    y += 48
    tit = "Gäste des Abends erobern die Titelseite!"
    f_tit = vua_khit(d, tit, lambda co: F(FRAKTUR, co), RONG, 130)
    hop = d.textbbox((0, 0), tit, font=f_tit)
    d.text((LE - hop[0], y - hop[1]), tit, font=f_tit, fill=255)
    y += hop[3] - hop[1] + 24
    ke(d, y, 3, LE, LE + 160)
    y += 18
    d.text((LE, y), "Der Photograph berichtet: So strahlend wurde in diesem Saal noch nie gelächelt", font=F(OSI, 36), fill=255)
    y = ke_doi(d, y + 60, 2, 2) + 20

    rong_anh = 3 * rong_cot + 2 * khe
    x_anh = LE + rong_cot + khe
    o_anh = (x_anh, y + 6, rong_anh, round(rong_anh / 1.5) + THEM)
    khung_anh(d, o_anh)
    y_anh = (
        doan_giua(
            d,
            y + o_anh[3] + 22,
            "Die Gäste des Abends, aufgenommen von unserem Photographen. Eine Stellungnahme lehnten sie lächelnd ab.",
            F(OSI, 24),
            31,
            x_anh,
            PHAI,
        )
        + 4
    )

    def k(s):
        return kieu(s, (FRAKTUR, 38), (OS, 24), (FRAKTUR, 40), (OSI, 24), hop_gian=1)

    mo_dau = [
        (
            "bai",
            "Berlin, heute abend. Mitten im schönsten Trubel des Festes traten die nebenstehend abgebildeten Herrschaften vor die Kamera, und augenblicklich wurde es heller im Saal. Unser Photograph, sonst ein Mann von wenig Worten, erklärte, er habe in seiner ganzen Laufbahn noch nie so mühelos eine so glänzende Aufnahme gemacht.",
        ),
        ("sao",),
        ("hop", "Gesucht", ["wird eine Begleitung für noch eine Aufnahme. Meldungen sofort am Photostand, ohne Voranmeldung."]),
    ]
    vua_cot(d, mo_dau, [(LE, y, y_anh)], rong_cot, k, lon=lon_canh_anh(), ten="mở đầu")
    d.rectangle([x_anh - khe // 2, y, x_anh - khe // 2, y_anh], fill=255)

    y = ke_doi(d, y_anh + 12, 2, 2) + 18
    day = H - 104
    cot = [(LE + i * (rong_cot + khe), y, day) for i in range(4)]
    ke_cot(d, cot, khe)
    bai = [
        ("tit", "Stimmen aus dem Saal"),
        (
            "bai",
            "„Ich war schon auf vielen Festen, aber so photogen war noch niemand“, versicherte ein Gast, der in der Nähe stand. Ein anderer verriet das Geheimnis: Man stelle sich neben einen Menschen, den man gern hat, schaue in die Linse und denke an etwas Schönes.",
        ),
        (
            "bai",
            "Die Aufnahme gelang beim ersten Versuch. Die Schriftleitung beschloß einstimmig, sie noch in der Nacht auf die erste Seite zu setzen.",
        ),
        ("sao",),
        ("tit", "Wetterbericht"),
        (
            "bai",
            "Heiter bis ausgelassen. Gegen Abend vereinzelt Glückwünsche, später verbreitet Gelächter. Leichter Wind aus Richtung Büfett. Die Temperatur der Herzlichkeit steigt weiter.",
        ),
        ("sao",),
        ("tit", "Kurze Meldungen"),
        ("tin", "Das Büfett meldet: Es ist noch reichlich da."),
        ("tin", "Die Kapelle spielt eine Zugabe, wenn kräftig genug geklatscht wird."),
        ("tin", "Die Reden waren erfreulich kurz."),
        ("tin", "Vor Mitternacht geht hier niemand nach Hause."),
        ("sao",),
        ("tit", "Letzte Nachricht"),
        ("bai", "Wie wir kurz vor Redaktionsschluß erfahren, wird noch getanzt. Ein Ende ist nicht abzusehen."),
        ("sao",),
        ("tit", "Aus der Gesellschaft"),
        (
            "bai",
            "Die Ehrengäste erschienen pünktlich und wurden mit allgemeiner Herzlichkeit empfangen. Nach übereinstimmendem Urteil trugen sie das kleidsamste Lächeln der Saison.",
        ),
        (
            "hop",
            "Bekanntmachung",
            ["Dieses Blatt ist unverkäuflich. Man bewahre es als Andenken auf, rahme es ein oder reiche es im Freundeskreis herum."],
        ),
    ]
    vua_cot(d, bai, cot, rong_cot, k, [("tin", "Die Torte wird allgemein gelobt."), ("tin", "Beschwerden liegen nicht vor.")], ten="bài")

    ke_doi(d, day + 14, 2, 4)
    ve_giua(d, day + 34, "Druck und Verlag: Haus zur guten Laune  ·  Glückwünsche werden jederzeit entgegengenommen", F(OSI, 24))
    return {"o_anh": o_anh, "ngay": ngay("Berlin, den {date}", vi_tri_ngay, OS, 26)}


def mau_roma(t: Trang):
    """Roma thập niên 1950: giấy hồng kiểu báo thể thao Ý, tít chữ Bodoni rất đậm."""
    d = t.d
    y = 58
    ve_giua(d, y, "GIORNALE INDIPENDENTE DELLE BUONE NOTIZIE", F(OSB, 22), 6)
    y += 42
    ten = "Il Corriere della Festa"
    f_ten = vua_khit(d, ten, lambda co: F(BODONI, co, 900, 96), RONG - 560, 170)
    hop = d.textbbox((0, 0), ten, font=f_ten)
    cao_ten = hop[3] - hop[1]
    ve_giua(d, y - hop[1], ten, f_ten)
    for trai, dong in ((LE, ("EDIZIONE", "STRAORDINARIA")), (PHAI - 250, ("UNA COPIA", "UN SORRISO"))):
        ty = y + cao_ten // 2 - 50
        d.rectangle([trai, ty, trai + 249, ty + 100], fill=255)
        ve_giua(d, ty + 14, dong[0], F(OSB, 24), 3, trai, trai + 250, fill=0)
        ve_giua(d, ty + 52, dong[1], F(OSB, 26), 2, trai, trai + 250, fill=0)
    y += cao_ten + 26
    y = ke(d, y, 4) + 10
    vi_tri_ngay = (LE + 6, y)
    ve_giua(d, y, "ANNO I  —  N. 1", F(OSB, 26), 3)
    ve_phai(d, PHAI - 6, y, "Edizione della sera", F(OSI, 27))
    y = ke(d, y + 44, 1) + 26

    ve_giua(d, y, "LA NOTIZIA DEL GIORNO", F(PF, 28, 700), 10)
    y += 50
    tit = "TUTTI IN PRIMA PAGINA!"
    y = sat_mep(d, y, tit, vua_khit(d, tit, lambda co: F(BODONI, co, 900, 96), RONG, 220)) + 26
    y = (
        doan_giua(
            d,
            y,
            "Sorrisi mai visti alla festa dell'anno: il fotografo scatta, la sala applaude, la tipografia si ferma",
            F(BODONII, 36, 500, 40),
            46,
            LE + 60,
            PHAI - 60,
        )
        + 10
    )
    y = ke_doi(d, y, 2, 2) + 20

    khe = 30
    rong_cot = (RONG - 3 * khe) // 4
    rong_anh = 3 * rong_cot + 2 * khe
    o_anh = (LE, y + 6, rong_anh, round(rong_anh / 1.5) + THEM)
    khung_anh(d, o_anh)
    y_duoi = (
        doan_giua(
            d,
            y + o_anh[3] + 22,
            "Gli ospiti d'onore ripresi dal nostro fotografo. Interrogati, non hanno voluto commentare: hanno soltanto sorriso.",
            F(OSI, 24),
            31,
            LE,
            LE + rong_anh,
        )
        + 4
    )

    def k(s):
        return kieu(
            s,
            (BODONI, 28, 800, 30),
            (OS, 24),
            (BODONI, 34, 900, 40),
            (OSB, 24),
            tit_kieu="hai",
            tit_gian=1,
            hop_khung="dam",
            hop_gian=4,
            hop_giua=True,
        )

    x4 = LE + rong_anh + khe
    ben = [
        ("hop", "ULTIMA ORA", ["Si balla ancora.", "Nessuno vuole andare a casa."]),
        ("tit", "IL FOTOGRAFO RACCONTA"),
        (
            "bai",
            "«In tanti anni di mestiere non mi era mai capitato», dichiara il nostro fotografo. «Sono arrivati davanti all'obiettivo, hanno sorriso, e la sala si è illuminata. Ho scattato una volta sola: era già perfetta.»",
        ),
    ]
    vua_cot(d, ben, [(x4, y, y_duoi)], rong_cot, k, [("tin", "Il servizio continua in sala.")], lon=lon_canh_anh(), ten="cột bên")

    y = ke_doi(d, y_duoi + 6, 2, 2) + 16
    day = H - 104
    cot = [(LE + i * (rong_cot + khe), y, day) for i in range(4)]
    ke_cot(d, cot, khe)
    bai = [
        ("tit", "LA CRONACA"),
        (
            "bai",
            "Roma, stasera. La festa era al culmine quando gli invitati ritratti qui sopra si sono presentati davanti alla macchina fotografica. I presenti assicurano di non aver mai visto sorrisi così belli, e la nostra redazione, vista la fotografia, ha deciso all'unanimità di fermare le rotative per metterla in prima pagina.",
        ),
        ("tit", "PARLANO I TESTIMONI"),
        (
            "bai",
            "Un signore che si trovava lì vicino giura di non aver mai visto persone tanto fotogeniche. Una signora rivela il segreto: basta mettersi accanto a chi si vuol bene, guardare l'obiettivo e pensare a una cosa allegra.",
        ),
        ("tit", "IL TEMPO"),
        (
            "bai",
            "Sereno su tutta la sala. In serata piogge di auguri, venti leggeri dal buffet. Nottata con risate diffuse e canti isolati. Temperatura dell'affetto in ulteriore aumento.",
        ),
        ("tit", "IN BREVE"),
        ("tin", "Il buffet comunica che c'è ancora da mangiare: non fate complimenti."),
        ("tin", "L'orchestra promette un altro pezzo se gli applausi saranno abbastanza forti."),
        ("tin", "I discorsi sono stati brevi, con sollievo generale."),
        ("hop", "CERCASI", ["compagnia per un'altra fotografia.", "Presentarsi subito al banco del fotografo."]),
        ("hop", "AVVISO", ["Questo giornale non è in vendita. Conservatelo per ricordo, mettetelo in cornice o fatelo girare tra parenti e amici."]),
    ]
    vua_cot(d, bai, cot, rong_cot, k, [("tin", "La torta riscuote consensi unanimi."), ("tin", "Nessun reclamo è pervenuto.")], ten="bài")

    ke(d, day + 14, 4)
    ve_giua(d, day + 32, "Stabilimento tipografico dell'Allegria  ·  Gli auguri si ricevono a tutte le ore", F(OSI, 24))
    return {"o_anh": o_anh, "ngay": ngay("Roma, {date}", vi_tri_ngay, OS, 26)}


def mau_moskva(t: Trang):
    """Moskva thập niên 1920: kiểu kiến tạo, mảng đen đỏ, chữ không chân rất đậm."""
    d, s = t.d, t.s
    # dải đỏ dọc bên trái, chữ trắng xoay dọc
    s.rectangle([LE, 60, LE + 96, H - 60], fill=255)
    tam = Image.new("L", (W, H), 0)
    chu_xoay(tam, LE + 16, 76, "ЭКСТРЕННЫЙ ВЫПУСК   —   " * 4, F(OSWALD, 50, 700), 90, gian=6)
    ImageDraw.Draw(tam).rectangle([0, H - 76, W, H], fill=0)
    t.son.paste(0, (0, 0), tam)

    x0 = LE + 96 + 34
    rong = PHAI - x0
    y = 60
    ten1, ten2 = "ПРАЗДНИЧНЫЙ", "ЛИСТОК"
    f1 = vua_khit(d, ten1, lambda co: F("RussoOne-Regular.ttf", co), rong - 60, 150)
    h1, h2 = cao_net(d, ten1, f1), cao_net(d, ten2, f1)
    cao_bang = 30 + h1 + 24 + h2 + 34
    d.rectangle([x0, y, PHAI, y + cao_bang], fill=255)
    yy = sat_mep(d, y + 30, ten1, f1, 0, x0, PHAI, fill=0) + 24
    hop = d.textbbox((0, 0), ten2, font=f1)
    d.text((x0 + 30 - hop[0], yy - hop[1]), ten2, font=f1, fill=0)
    f_nho = F(OSWALD, 30, 600)
    ve_phai(d, PHAI - 30, yy + h2 // 2 - 46, "ГАЗЕТА ХОРОШЕГО НАСТРОЕНИЯ", f_nho, 3, fill=0)
    ve_phai(d, PHAI - 30, yy + h2 // 2 + 2, "ВЫХОДИТ ПО ПРАЗДНИКАМ", f_nho, 3, fill=0)
    y += cao_bang
    s.rectangle([x0, y, PHAI, y + 14], fill=255)
    y += 28
    vi_tri_ngay = (x0 + 4, y)
    ve_giua(d, y, "№ 1", F(PTB, 28), 2, x0, PHAI)
    ve_phai(d, PHAI - 4, y, "Цена — одна улыбка", F(PTI, 27))
    y = ke(d, y + 44, 4, x0) + 24

    tit1, tit2 = "ГОСТИ ВЕЧЕРА —", "НА ПЕРВОЙ ПОЛОСЕ!"
    y = sat_mep(d, y, tit1, vua_khit(d, tit1, lambda co: F(OSWALD, co, 700), rong, 190), 0, x0, PHAI) + 24
    y = sat_mep(s, y, tit2, vua_khit(d, tit2, lambda co: F(OSWALD, co, 700), rong, 190), 0, x0, PHAI) + 34

    rong_anh = 1010
    o_anh = (x0 + 8, y + 8, rong_anh, round(rong_anh / 1.5) + THEM)
    ax, ay, aw, ah = o_anh
    s.rectangle([ax + 26, ay + 26, ax + aw + 33, ay + ah + 33], fill=255)  # mảng đỏ lệch sau ảnh
    s.rectangle([ax - 8, ay - 8, ax + aw + 7, ay + ah + 7], fill=0)
    khung_anh(d, o_anh, "dam")

    # khẩu hiệu xếp chồng bên phải ảnh
    xb = ax + aw + 60
    yb = ay - 8
    cao = (ah + 42 - 3 * 14) // 4
    for chu, lop in (("ВСЕ", d), ("НА", s), ("ПРАЗД-", d), ("НИК!", s)):
        lop.rectangle([xb, yb, PHAI, yb + cao], fill=255)
        f = vua_khit(d, chu, lambda co: F(OSWALD, co, 700), PHAI - xb - 36, cao - 20)
        sat_mep(lop, yb + (cao - cao_net(d, chu, f)) // 2, chu, f, 0, xb, PHAI, fill=0)
        yb += cao + 14
    y = ay + ah + 58
    y = (
        doan_giua(d, y, "Наш фотограф застал гостей в разгар праздника. От комментариев они отказались — только улыбались.", F(PTI, 25), 33, x0, PHAI)
        + 10
    )
    y = ke(d, y, 6, x0) + 20

    day = H - 110
    khe = 34
    rong_cot = (rong - 2 * khe) // 3
    cot = [(x0 + i * (rong_cot + khe), y, day) for i in range(3)]
    ke_cot(d, cot, khe)

    def k(s_):
        return kieu(s_, (OSWALD, 28, 700), (PT, 24), (OSWALD, 32, 700), (PTB, 24), tit_kieu="nen", tit_gian=2, hop_khung="dam", hop_gian=4)

    bai = [
        ("tit", "С МЕСТА СОБЫТИЙ"),
        (
            "bai",
            "Москва, сегодня вечером. В самый разгар праздника гости, которых вы видите на снимке, подошли к фотоаппарату — и в зале сразу стало светлее. Очевидцы уверяют, что таких улыбок здесь не видели давно. Наш фотограф успел нажать на спуск всего один раз, и этого хватило: снимок немедленно отправили на первую полосу.",
        ),
        ("tit", "ГОВОРЯТ ОЧЕВИДЦЫ"),
        (
            "bai",
            "«Я бывал на многих праздниках, но чтобы люди так хорошо получались на карточке — впервые», — заявил гость, стоявший рядом. Секрет, по его словам, прост: встаньте рядом с тем, кто вам дорог, смотрите прямо в объектив и думайте о хорошем.",
        ),
        ("tit", "ПРОГНОЗ ПОГОДЫ"),
        (
            "bai",
            "В зале ясно. К вечеру ожидаются осадки в виде поздравлений, ветер слабый, со стороны стола. Ночью местами смех, возможны песни. Температура дружбы продолжает расти.",
        ),
        ("tit", "КОРОТКО"),
        ("tin", "Стол сообщает: угощения ещё много, не стесняйтесь."),
        ("tin", "Оркестр обещает сыграть ещё, если хлопать как следует."),
        ("tin", "Речи были короткими. Зал вздохнул с облегчением."),
        ("hop", "ОБЪЯВЛЕНИЕ", ["Газета не продаётся. Сохраните её на память, повесьте в рамке на стену или передайте друзьям."]),
    ]
    vua_cot(d, bai, cot, rong_cot, k, [("tin", "Торт хвалят все без исключения."), ("tin", "Жалоб не поступало.")], ten="bài")

    s.rectangle([x0, day + 16, PHAI, day + 24], fill=255)
    ve_giua(d, day + 38, "ТИПОГРАФИЯ «ХОРОШЕЕ НАСТРОЕНИЕ»  ·  ПОЗДРАВЛЕНИЯ ПРИНИМАЮТСЯ КРУГЛОСУТОЧНО", F(OSWALD, 24, 600), 2, x0, PHAI)
    return {"o_anh": o_anh, "ngay": ngay("Москва, {date}", vi_tri_ngay, PT, 27)}


def mau_tokyo(t: Trang):
    """Tokyo thời Chiêu Hòa: chữ dọc, khung tên báo bên phải, băng tít chữ trắng nền đen."""
    d = t.d
    d.rectangle([34, 34, W - 35, H - 35], outline=255, width=3)
    y = 58
    vi_tri_ngay = (LE + 6, y)
    ve_giua(d, y - 2, "第　一　号", F(MINCHOB, 30))
    ve_phai(d, PHAI - 6, y, "定価　笑顔ひとつ", F(MINCHO, 27))
    y = ke_doi(d, y + 46, 5, 1) + 18

    # khung tên báo: chữ trắng trên nền đen
    cao_dau = 876 + THEM
    bx = PHAI - 236
    d.rectangle([bx, y, PHAI, y + cao_dau], fill=255)
    d.rectangle([bx + 10, y + 10, PHAI - 10, y + cao_dau - 10], outline=0, width=2)
    cot_doc(d, bx + 118, y + 44 + THEM // 8, "祝賀新聞", F(MINCHOB, 150), 158 + THEM // 4, fill=0)
    d.rectangle([bx + 30, y + 690 + THEM, PHAI - 30, y + 692 + THEM], fill=0)
    cot_doc(d, bx + 158, y + 706 + THEM, "祝賀新聞社", F(MINCHO, 28), 30, fill=0)
    cot_doc(d, bx + 78, y + 706 + THEM, "慶事特報", F(MINCHO, 28), 30, fill=0)

    # băng tít ngang
    rong_trai = bx - 26 - LE
    d.rectangle([LE, y, LE + rong_trai, y + 142], fill=255)
    tit = "本日の主役　堂々一面を飾る"
    f_tit = vua_khit(d, tit, lambda co: F(DELA, co), rong_trai - 60, 96)
    sat_mep(d, y + (142 - cao_net(d, tit, f_tit)) // 2, tit, f_tit, 0, LE, LE + rong_trai, fill=0)

    o_anh = (LE, y + 166, rong_trai, cao_dau - 166)
    khung_anh(d, o_anh)
    y += cao_dau + 22
    y = ke_doi(d, y, 2, 2) + 16

    day = H - 346
    cao_tang = (day - y - 30) // 2
    tang = [(LE, y, PHAI, y + cao_tang), (LE, y + cao_tang + 30, PHAI, y + 2 * cao_tang + 30)]
    ke(d, y + cao_tang + 14, 1)

    def k(s):
        return {
            "bai": F(MINCHO, round(27 * s)),
            "o": round(29 * s),
            "hang": round(45 * s),
            "tit": F(MINCHOB, round(48 * s)),
            "tit_o": round(51 * s),
            "tit_hang": round(66 * s),
        }

    bai = [
        ("tit", "満場の笑顔に|写真班も驚く"),
        (
            "bai",
            "本日の祝宴がいよいよ佳境に入った頃、写真に見える方々がそろって写真機の前に進み出た。その瞬間、会場はぱっと明るくなり、居合わせた人々は思わず拍手を送ったという。",
        ),
        (
            "bai",
            "本紙写真班は「長年この仕事をしているが、これほど楽に良い写真が撮れたことはない」と語っている。撮影はただ一度。その一枚がただちに本紙一面を飾ることとなった。",
        ),
        ("gach",),
        ("tit", "目撃者は語る"),
        ("bai", "近くにいた来賓の一人は「数々の宴に出たが、これほど写真映えのする人たちは初めてだ」と断言した。"),
        ("bai", "別の来賓によれば秘訣はごく簡単で、大切な人の隣に立ち、レンズをまっすぐ見て、楽しいことを思い浮かべるだけでよいとのことである。"),
        ("gach",),
        ("tit", "本日の天気"),
        ("bai", "会場は終日快晴。夕刻より祝辞の雨、ところにより笑い声。料理の卓の方角から穏やかな風が吹く見込み。友情の温度は引き続き上昇中である。"),
        ("gach",),
        ("tit", "短信"),
        ("tin", "料理はまだ十分にある。遠慮は無用とのこと。"),
        ("tin", "楽団は拍手が大きければもう一曲演奏すると約束した。"),
        ("tin", "挨拶は短く、一同ほっとした様子。"),
    ]
    them = [("tin", "踊りは今なお続いている。"), ("tin", "苦情は一件も届いていない。"), ("tin", "菓子の評判は上々である。")]
    vua_doc(d, bai, tang, k, them, ten="bài")

    # hàng quảng cáo dưới cùng
    y = ke_doi(d, day + 14, 2, 2) + 12
    f_to, f_nho = F(MINCHOB, 46), F(MINCHO, 30)
    qc = [
        [("謹告", f_to, 52), ("本紙は非売品", f_nho, 32), ("記念に保存を", f_nho, 32)],
        [("求む", f_to, 52), ("もう一枚一緒に", f_nho, 32), ("写る方は", f_nho, 32), ("写真機の前へ", f_nho, 32)],
        [("祝", F(MINCHOB, 100), 106), ("ご来場の皆様", F(MINCHOB, 34), 38)],
        [("尋ね笑顔", f_to, 50), ("お忘れの笑顔は", f_nho, 32), ("本社にて", f_nho, 32), ("お預かり中", f_nho, 32)],
        [("御礼", f_to, 52), ("ご来場まことに", f_nho, 32), ("有難う存じます", f_nho, 32)],
    ]
    rong_o = (RONG - 4 * 16) / 5
    for i, dong in enumerate(qc):
        x1 = PHAI - i * (rong_o + 16)
        hop_doc(d, (round(x1 - rong_o), y, round(x1), H - 60), dong, "dam" if i == 2 else "doi")
    return {"o_anh": o_anh, "ngay": ngay("{date}　発行", vi_tri_ngay, MINCHO, 27)}


def mau_shanghai(t: Trang):
    """Thượng Hải thập niên 1930: tên báo màu son đọc từ phải sang, chữ dọc, khung quảng cáo."""
    d, s = t.d, t.s
    d.rectangle([34, 34, W - 35, H - 35], outline=255, width=6)
    d.rectangle([46, 46, W - 47, H - 47], outline=255, width=1)

    y = 66
    cao_dau = 250
    # tên báo đọc từ phải sang trái: 喜 bên phải, 報 bên trái
    f_ten = F(TC, 220, 900)
    for i, ky_tu in enumerate("報喜"):
        s.text((W // 2 + (i - 0.5) * 320, y + cao_dau // 2), ky_tu, font=f_ten, anchor="mm", fill=255)
    for cx in (W // 2 - 400, W // 2, W // 2 + 400):
        hinh_thoi(s, cx, y + cao_dau // 2, 16)
    for x0, dong in (
        (PHAI - 190, [("恭賀嘉賓", F(TC, 44, 900), 50), ("歡樂特刊", F(TC, 34, 500), 40)]),
        (LE, [("每份售價", F(TC, 34, 500), 40), ("笑容一個", F(TC, 44, 900), 50)]),
    ):
        hop_doc(d, (x0, y, x0 + 190, y + cao_dau), dong)
    y += cao_dau + 18
    y = ke_doi(d, y, 6, 2) + 8
    vi_tri_ngay = (LE + 6, y + 4)
    ve_giua(d, y - 2, "第　一　號", F(TC, 30, 800))
    ve_phai(d, PHAI - 6, y - 2, "本報館設於照相處", F(TC, 27, 500))
    y = ke_doi(d, y + 46, 2, 6) + 22

    # tầng đầu: tít lớn bên phải, ảnh ở giữa, tít phụ bên trái
    cao_anh = 680 + THEM
    rong_phai, rong_trai = 290, 190
    o_anh = (LE + rong_trai + 24, y, RONG - rong_phai - rong_trai - 48, cao_anh)
    khung_anh(d, o_anh, "doi")
    f_tit = F(TC, 132, 900)
    for i, chu in enumerate(("嘉賓光臨", "喜登頭版")):
        cot_doc(d, PHAI - 72 - i * 146, y + (cao_anh - 4 * 160) // 2, chu, f_tit, 160)
    f_phu = F(TC, 50, 800)
    for i, chu in enumerate(("滿堂笑容燦爛", "攝影記者稱奇", "全場掌聲雷動")):
        cot_doc(d, LE + rong_trai - 34 - i * 62, y + 10, chu, f_phu, 58)
    ke(d, y + 376, 1, LE + 10, LE + rong_trai - 4)
    cot_doc(d, LE + rong_trai // 2, y + 400, "本報記者攝於會場", F(TC, 28, 500), 32)
    y += cao_anh + 26
    y = ke_doi(d, y, 2, 2) + 16

    day = H - 350
    cao_tang = (day - y - 30) // 2
    tang = [(LE, y, PHAI, y + cao_tang), (LE, y + cao_tang + 30, PHAI, y + 2 * cao_tang + 30)]
    ke(d, y + cao_tang + 14, 1)

    def k(s_):
        return {
            "bai": F(TC, round(30 * s_), 500),
            "o": round(33 * s_),
            "hang": round(50 * s_),
            "tit": F(TC, round(52 * s_), 900),
            "tit_o": round(56 * s_),
            "tit_hang": round(72 * s_),
        }

    bai = [
        ("tit", "盛會空前|笑顏滿堂"),
        ("bai", "本報訊　今日盛會正值高潮之際，圖中諸位嘉賓聯袂步至鏡頭之前，全場頓時為之一亮，在座賓客無不鼓掌稱羨。"),
        ("bai", "本報攝影記者謂，從業多年，未嘗如此輕易攝得如此佳作。快門僅按一次，此照隨即送登頭版，以饗讀者。"),
        ("gach",),
        ("tit", "目擊者言"),
        ("bai", "鄰座一位來賓斷言「赴宴無數，如此上鏡者實屬初見。」另一位來賓透露祕訣甚為簡單，立於心愛之人身旁，直視鏡頭，心中想一件樂事即可。"),
        ("gach",),
        ("tit", "今日天氣"),
        ("bai", "會場終日晴朗。傍晚有祝福陣雨，局部地區笑聲不斷。微風自餐桌方向吹來。友情溫度持續上升，出門請記得攜帶笑容。"),
        ("gach",),
        ("tit", "簡訊"),
        ("tin", "餐桌來電，佳餚尚多，請勿客氣。"),
        ("tin", "樂隊應允，掌聲夠響，再奏一曲。"),
        ("tin", "致詞簡短，全場稱快。"),
    ]
    them = [("tin", "未合影者，暫勿離席。"), ("tin", "舞會仍在進行。"), ("tin", "蛋糕大獲好評。")]
    vua_doc(d, bai, tang, k, them, ten="bài")

    y = ke_doi(d, day + 14, 2, 2) + 12
    f_to, f_nho = F(TC, 52, 900), F(TC, 32, 500)
    qc = [
        [("啟事", f_to, 58), ("本報為非賣品", f_nho, 35), ("敬請留作紀念", f_nho, 35), ("或傳閱親友", f_nho, 35)],
        [("徵求", f_to, 58), ("再合影一張", f_nho, 35), ("請至攝影處", f_nho, 35), ("毋須預約", f_nho, 35)],
        [("恭賀", F(TC, 84, 900), 92), ("蒞臨諸位嘉賓", F(TC, 34, 800), 38)],
        [("招領", f_to, 58), ("鏡頭前所遺", f_nho, 35), ("笑容一個", f_nho, 35), ("本報代為保管", f_nho, 35)],
    ]
    rong_o = (RONG - 3 * 16) / 4
    for i, dong in enumerate(qc):
        x1 = PHAI - i * (rong_o + 16)
        hop_doc(s if i == 2 else d, (round(x1 - rong_o), y, round(x1), H - 64), dong, "dam" if i == 2 else "doi")
    return {"o_anh": o_anh, "ngay": ngay("{date}　發行", vi_tri_ngay, MINCHO, 27)}


def mau_mientay(t: Trang):
    """Miền Tây nước Mỹ thập niên 1880: kiểu bích chương truy nã, mỗi dòng một kiểu chữ gỗ."""
    d = t.d
    d.rectangle([34, 34, W - 35, H - 35], outline=255, width=8)
    d.rectangle([52, 52, W - 53, H - 53], outline=255, width=2)
    for cx, cy in ((43, 43), (W - 44, 43), (43, H - 44), (W - 44, H - 44)):
        d.ellipse([cx - 16, cy - 16, cx + 16, cy + 16], fill=255)
        d.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=0)

    trai, phai = LE + 20, PHAI - 20
    y = 84
    ten = "THE FRONTIER GAZETTE"
    y = sat_mep(d, y, ten, vua_khit(d, ten, lambda co: F("Rye-Regular.ttf", co), RONG - 40, 130), trai=trai, phai=phai) + 22
    y = ke_doi(d, y, 4, 1, trai, phai) + 8
    vi_tri_ngay = (trai + 10, y)
    ve_giua(d, y, "EXTRA EDITION", F(SLAB, 28), 6)
    ve_phai(d, phai - 10, y, "Price: One Grin", F(FELLI, 30))
    y = ke_doi(d, y + 48, 1, 4, trai, phai) + 26

    y = sat_mep(d, y, "WANTED", vua_khit(d, "WANTED", lambda co: F("Sancreek-Regular.ttf", co), RONG - 60, 400)) + 26
    phu = "FOR HAVING TOO MUCH FUN"
    y = sat_mep(d, y, phu, vua_khit(d, phu, lambda co: F(SLAB, co), RONG - 160, 96)) + 22
    ve_giua(d, y, "— DEAD SERIOUS ABOUT DANCING —", F(FELLSC, 36), 6)
    y += 80

    rong_anh = 1140
    o_anh = ((W - rong_anh) // 2, y, rong_anh, round(rong_anh / 1.5) + THEM)
    ax, ay, aw, ah = o_anh
    d.rectangle([ax - 12, ay - 12, ax + aw + 11, ay + ah + 11], outline=255, width=10)
    d.rectangle([ax - 26, ay - 26, ax + aw + 25, ay + ah + 25], outline=255, width=2)
    for cx, cy in ((ax - 19, ay - 19), (ax + aw + 18, ay - 19), (ax - 19, ay + ah + 18), (ax + aw + 18, ay + ah + 18)):
        d.ellipse([cx - 13, cy - 13, cx + 13, cy + 13], fill=255)
    y += ah + 54

    f_r = F("Ewert-Regular.ttf", 136)
    r = rong_chu(d, "REWARD", f_r)
    y2 = sat_mep(d, y, "REWARD", f_r)
    for cx in (W // 2 - r // 2 - 70, W // 2 + r // 2 + 70):
        ngoi_sao(d, cx, (y + y2) // 2, 34)
    y = y2 + 22
    thuong = "ONE MORE DANCE & A SLICE OF CAKE"
    y = sat_mep(d, y, thuong, vua_khit(d, thuong, lambda co: F("Rye-Regular.ttf", co), RONG - 160, 70)) + 24
    y = ke_doi(d, y, 4, 1, trai, phai) + 16

    day = H - 150
    khe = 50
    rong_cot = (RONG - 80 - khe) // 2
    cot = [(LE + 40 + i * (rong_cot + khe), y, day) for i in range(2)]
    ke_cot(d, cot, khe)

    def k(s):
        return kieu(s, (SLAB, 30), (FELL, 28), tit_gian=3)

    bai = [
        ("tit", "DESCRIPTION"),
        (
            "bai",
            "Last seen grinning from ear to ear in front of the camera. Considered charming and powerful photogenic. Approach with a compliment.",
        ),
        ("tit", "TOWN NEWS"),
        ("tin", "The cook reports the grub is holding out. Folks are told not to be shy."),
        ("tin", "The band swears to play one more tune if the hollering is loud enough."),
        ("tin", "This paper ain't for sale. Nail it to the wall, or pass it around to kin."),
    ]
    vua_cot(d, bai, cot, rong_cot, k, [("tin", "Nobody has gone home yet.")], ten="bài")

    ke(d, day + 12, 2, trai, phai)
    cuoi = "BY ORDER OF THE SHERIFF OF GOOD TIMES"
    sat_mep(d, day + 30, cuoi, vua_khit(d, cuoi, lambda co: F(SLAB, co), RONG - 200, 40))
    return {"o_anh": o_anh, "ngay": ngay("Dusty Creek, {date}", vi_tri_ngay, FELLI, 30)}


# slug, ID action trong app, nhãn nút, hàm vẽ, màu giấy, màu mực, màu son, hạt ngẫu nhiên
MAU = [
    ("saigon", "BaoXua01", "Sài Gòn 1935", mau_saigon, (232, 221, 194), (33, 27, 23), None, 1954),
    ("london", "BaoAnh01", "London 1890", mau_london, (226, 219, 198), (28, 26, 24), None, 1890),
    ("newyork", "BaoMy001", "New York 1925", mau_newyork, (227, 222, 205), (24, 23, 22), None, 1925),
    ("paris", "BaoPhap1", "Paris 1900", mau_paris, (238, 226, 197), (46, 33, 24), None, 1900),
    ("berlin", "BaoDuc01", "Berlin 1925", mau_berlin, (224, 214, 188), (30, 27, 24), None, 1926),
    ("roma", "BaoY0001", "Roma 1955", mau_roma, (241, 205, 192), (40, 26, 30), None, 1955),
    ("moskva", "BaoNga01", "Moskva 1925", mau_moskva, (226, 215, 190), (26, 24, 22), (178, 34, 26), 1927),
    ("tokyo", "BaoNhat1", "Tokyo 1935", mau_tokyo, (225, 217, 197), (30, 28, 27), None, 1935),
    ("shanghai", "BaoTrung", "Thượng Hải 1935", mau_shanghai, (236, 222, 190), (32, 27, 24), (172, 30, 24), 1936),
    ("mientay", "BaoCaoBo", "Miền Tây 1880", mau_mientay, (222, 197, 152), (54, 35, 20), None, 1880),
]


# ---------------------------------------------------------------- TÔ MÀU GIẤY


def nhieu(rng, do_tho):
    """Nhiễu tần số thấp trong khoảng 0..1, dùng cho vết ố và mực không đều."""
    nho = rng.random((max(H // do_tho, 2), max(W // do_tho, 2))).astype(np.float32)
    anh = Image.fromarray((nho * 255).astype(np.uint8)).resize((W, H), Image.Resampling.BICUBIC)
    return np.asarray(anh, dtype=np.float32) / 255


def to_mau(t: Trang, o_anh, giay_cu: bool, mau_giay, mau_muc, mau_son, hat) -> Image.Image:
    x, y, w, h = o_anh
    muc = np.asarray(t.muc.filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255
    son = np.asarray(t.son.filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255

    if giay_cu:
        rng = np.random.default_rng(hat)
        giay = np.empty((H, W, 3), dtype=np.float32)
        giay[:] = mau_giay
        giay += (nhieu(rng, 160) - 0.5)[..., None] * np.array([26, 28, 34])  # vết ố loang
        giay += (nhieu(rng, 30) - 0.5)[..., None] * 9
        giay += rng.normal(0, 4.5, (H, W, 1))  # hạt giấy
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        mep = np.minimum(np.minimum(xx, W - xx) / (W * 0.16), np.minimum(yy, H - yy) / (H * 0.11)).clip(0, 1)
        giay -= ((1 - mep) ** 2)[..., None] * np.array([34, 40, 52])  # mép giấy sậm màu
        giay -= np.exp(-((yy - H / 2) ** 2) / 18)[..., None] * 13  # nếp gấp đôi tờ báo
        khong_deu = (0.80 + 0.20 * nhieu(rng, 14)) * (0.93 + 0.07 * rng.random((H, W)))
        muc, son = muc * khong_deu, son * khong_deu
        rgb_muc = np.array(mau_muc, dtype=np.float32)
        rgb_son = np.array(mau_son or mau_muc, dtype=np.float32)
    else:
        giay = np.full((H, W, 3), 255, dtype=np.float32)
        rgb_muc = rgb_son = np.zeros(3, dtype=np.float32)

    rgb = giay * (1 - muc[..., None]) + rgb_muc * muc[..., None]
    rgb = rgb * (1 - son[..., None]) + rgb_son * son[..., None]
    alpha = np.full((H, W), 255, dtype=np.float32)

    # ô ảnh: trong suốt; bản giấy cũ phủ thêm một lớp màu giấy mỏng để ảnh trông như in trên cùng tờ giấy
    o = (slice(y, y + h), slice(x, x + w))
    if giay_cu:
        rgb[o] = giay[o] - 18
        alpha[o] = (56 + rng.normal(0, 9, (h, w))).clip(20, 110)
    else:
        alpha[o] = 0
    return Image.fromarray(np.dstack([rgb.clip(0, 255), alpha]).astype(np.uint8), "RGBA")


def xem_thu(anh_khach: Path, slug, o_anh, ngay_):
    x, y, w, h = o_anh
    mat = Image.open(RA / f"{slug}-giay-cu.png")
    nen = Image.new("RGBA", mat.size, (255, 255, 255, 255))
    nen.paste(ImageOps.fit(ImageOps.grayscale(Image.open(anh_khach)).convert("RGBA"), (w, h)), (x, y))
    nen.paste(mat, mask=mat)
    ImageDraw.Draw(nen).text(
        (ngay_["pos_x"], ngay_["pos_y"]), ngay_["text"].format(date="28/12/2026"), font=F(ngay_["font"], ngay_["font_size"]), fill=(40, 32, 28)
    )
    nen.convert("RGB").save(RA / f"xem-thu-{slug}.jpg", quality=88)


def main():
    global H, THEM
    doi_so = sys.argv[1:]
    holobox = "--holobox" in doi_so
    if holobox:
        doi_so.remove("--holobox")
        H, THEM = H_HOLOBOX, H_HOLOBOX - H
    duoi = "-hop" if holobox else ""
    anh_khach = None
    if "--xem-thu" in doi_so:
        i = doi_so.index("--xem-thu")
        anh_khach = Path(doi_so[i + 1])
        del doi_so[i : i + 2]
    RA.mkdir(exist_ok=True)
    tep_ds = RA / f"danh-sach{duoi}.json"
    danh_sach = {m["slug"]: m for m in json.loads(tep_ds.read_text())} if tep_ds.exists() else {}

    for slug, ma, nhan, ham, mau_giay, mau_muc, mau_son, hat in MAU:
        if doi_so and slug not in doi_so:
            continue
        print(f"{slug}: {ham.__doc__}")
        t = Trang()
        kq = ham(t)
        for hau_to, giay_cu in (("giay-cu", True),) if holobox else (("giay-cu", True), ("in-an", False)):
            to_mau(t, kq["o_anh"], giay_cu, mau_giay, mau_muc, mau_son, hat).save(RA / f"{slug}{duoi}-{hau_to}.png")
        # bản nhỏ cho màn hình khách và bản xem thử Holobox
        nho = Image.open(RA / f"{slug}{duoi}-giay-cu.png")
        rong_nho, tep_nho = (1080, RA / "hop-nho" / f"{slug}.webp") if holobox else (827, RA / "nho" / f"{slug}.png")
        tep_nho.parent.mkdir(exist_ok=True)
        nho = nho.resize((rong_nho, round(rong_nho * H / W)), Image.Resampling.LANCZOS)
        if holobox:
            nho.save(tep_nho, quality=86)
        else:
            nho.save(tep_nho, optimize=True)
        x, y, w, h = kq["o_anh"]
        ngay_ = {**kq["ngay"], "font": f"userdata/newspaper/fonts/{kq['ngay']['font']}", "color": "#{:02x}{:02x}{:02x}".format(*mau_muc)}
        danh_sach[slug] = {
            "slug": slug,
            "id": ma,
            "ten": nhan,
            "giay_cu": f"userdata/newspaper/mau/{slug}{duoi}-giay-cu.png",
            "in_an": None if holobox else f"userdata/newspaper/mau/{slug}-in-an.png",
            "rong": W,
            "cao": H,
            "o_anh": {"pos_x": x, "pos_y": y, "width": w, "height": h},
            "ngay": ngay_,
        }
        print(f"    ô ảnh: x={x} y={y} {w}x{h}   dòng ngày: x={ngay_['pos_x']} y={ngay_['pos_y']}")
        if anh_khach and not holobox:
            xem_thu(anh_khach, slug, kq["o_anh"], kq["ngay"])

    thu_tu = [m[0] for m in MAU]
    tep_ds.write_text(json.dumps(sorted(danh_sach.values(), key=lambda m: thu_tu.index(m["slug"])), ensure_ascii=False, indent=1))
    print(f"Đã ghi {tep_ds}")


if __name__ == "__main__":
    main()
