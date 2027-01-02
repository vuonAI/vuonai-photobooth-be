import sys

import cv2
import numpy as np
import pytest
from PIL import Image, ImageEnhance, ImageFilter

from photobooth.plugins import pm
from photobooth.plugins.filter_ai_restyler.filter_ai_restyler import SHIPPED_PREVIEWS

plugin = next(plugin for plugin in pm.get_plugins() if type(plugin).__name__ == "BaoXua")
khuon_mat = sys.modules[type(plugin).__module__.rpartition(".")[0] + ".khuon_mat"]


@pytest.fixture
def photo():
    with Image.open(SHIPPED_PREVIEWS / "original.png") as image:
        return image.convert("RGB")


def _faces(image: Image.Image):
    return khuon_mat.tim_mat(cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR))


def test_the_head_is_placed_where_the_portrait_needs_it(photo: Image.Image):
    canvas = khuon_mat.dat_vao_khung(photo, 1000)

    assert canvas.size == (1000, 1000)
    [face] = _faces(canvas)
    assert face[0] + face[2] / 2 == pytest.approx(500, abs=15)
    assert face[3] == pytest.approx(205, abs=15)


def test_a_group_fits_into_the_picture(photo: Image.Image):
    group = Image.new("RGB", (photo.width * 2, photo.height))
    group.paste(photo, (0, 0))
    group.paste(photo, (photo.width, 0))

    faces = _faces(khuon_mat.dat_vao_khung(group, 1000))

    assert len(faces) == 2
    assert faces[0][0] > 50 and faces[1][0] + faces[1][2] < 950


def test_photo_without_a_face_is_cropped_to_a_square():
    canvas = khuon_mat.dat_vao_khung(Image.new("RGB", (1280, 720), (10, 200, 10)), 1000)

    assert canvas.size == (1000, 1000)
    assert canvas.getpixel((3, 3)) == (10, 200, 10)


def test_the_real_face_replaces_the_painted_one(photo: Image.Image):
    truth = khuon_mat.dat_vao_khung(photo, 1000)
    painted = ImageEnhance.Brightness(truth.filter(ImageFilter.GaussianBlur(1.5))).enhance(1.1)  # the painter lost the details of the face

    result = khuon_mat.ghep_mat_that(photo, painted)

    x, y, w, h = _faces(truth)[0][:4]
    eyes = (int(x + 0.25 * w), int(y + 0.3 * h), int(x + 0.75 * w), int(y + 0.5 * h))

    def details(image: Image.Image):
        crop = np.asarray(image.crop(eyes).convert("L"), np.float32)
        return crop - cv2.GaussianBlur(crop, (0, 0), 6)

    assert np.corrcoef(details(result).ravel(), details(truth).ravel())[0, 1] > 0.98
    assert np.abs(details(result) - details(truth)).mean() < 0.4 * np.abs(details(painted) - details(truth)).mean()
    assert result.crop((0, 700, 1000, 1000)).tobytes() == painted.crop((0, 700, 1000, 1000)).tobytes()  # the clothes are untouched


def _skin(image: Image.Image) -> tuple[int, int, int, int]:
    x, y, w, h = _faces(image)[0][:4]
    return int(x + 0.2 * w), int(y + 0.2 * h), int(x + 0.8 * w), int(y + 0.8 * h)


def _sharpness(image: Image.Image) -> float:
    return float(cv2.Laplacian(np.asarray(image.convert("L"), np.float32), cv2.CV_32F).std())


def test_glare_on_the_skin_is_toned_down(photo: Image.Image):
    lit = np.asarray(photo, np.float32) * (1.5, 1.35, 1.2)  # a lamp close to the face: the red of the skin hits the ceiling
    glaring = Image.fromarray(np.clip(lit, 0, 255).astype(np.uint8))
    skin = _skin(photo)

    better, burnt = khuon_mat.bot_chay(glaring)

    before, after = (np.asarray(image.crop(skin), np.float32) for image in (glaring, better))
    burnt_skin = before[..., 0] >= 250
    assert burnt_skin.mean() > 0.3
    assert (after[..., 0] >= 250).mean() < 0.01
    red, green, blue = after[burnt_skin].mean(axis=0)
    assert red > green > blue  # still the colour of skin, neither grey nor pink
    assert burnt[skin[1] : skin[3], skin[0] : skin[2]][burnt_skin].mean() > 0.8
    assert burnt[:20, :20].max() == 0


@pytest.mark.parametrize("light", [1.0, 0.45])
def test_a_photo_without_glare_is_not_changed(photo: Image.Image, light: float):
    photo = ImageEnhance.Brightness(photo).enhance(light)

    same, burnt = khuon_mat.bot_chay(photo)

    assert same.tobytes() == photo.tobytes() and burnt.max() == 0


def test_a_blurred_photo_gets_its_fine_detail_from_the_painted_face(photo: Image.Image):
    painted = khuon_mat.dat_vao_khung(photo, 1000)
    blurred = photo.filter(ImageFilter.GaussianBlur(5))
    skin = _skin(painted)

    result = khuon_mat.ghep_mat_that(blurred, painted)

    assert _sharpness(khuon_mat.dat_vao_khung(blurred, 1000).crop(skin)) < 0.5 * _sharpness(painted.crop(skin))
    assert _sharpness(result.crop(skin)) > 0.85 * _sharpness(painted.crop(skin))


def test_burnt_skin_is_not_put_back(photo: Image.Image):
    painted = ImageEnhance.Brightness(khuon_mat.dat_vao_khung(photo, 1000)).enhance(0.9)

    result = khuon_mat.ghep_mat_that(photo, painted, np.ones((photo.height, photo.width), np.float32))

    assert result.crop(_skin(painted)).tobytes() == painted.crop(_skin(painted)).tobytes()


def test_a_different_face_is_left_alone(photo: Image.Image):
    painted = khuon_mat.dat_vao_khung(photo, 1000).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    assert khuon_mat.ghep_mat_that(photo, painted).tobytes() == painted.tobytes()

    nobody = Image.new("RGB", (1000, 1000), "white")
    assert khuon_mat.ghep_mat_that(photo, nobody).tobytes() == nobody.tobytes()
