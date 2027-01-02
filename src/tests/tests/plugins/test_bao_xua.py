import json
import sys
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest
import requests
from PIL import Image

from photobooth.container import container
from photobooth.plugins import pm
from photobooth.plugins.filter_ai_restyler.config import DEFAULT_STYLES, AiStyle
from photobooth.plugins.filter_ai_restyler.filter_ai_restyler import FilterAiRestyler
from photobooth.plugins.filter_ai_restyler.models import MODELS

COLORS = {"saigon-ao-dai": (200, 10, 10), "saigon-cong-tu": (10, 200, 10), "saigon-cho-noi": (10, 10, 200), "saigon-cai-luong": (200, 200, 10)}


def _plugin(name: str):
    return next(plugin for plugin in pm.get_plugins() if type(plugin).__name__ == name)


@pytest.fixture
def ai(monkeypatch: pytest.MonkeyPatch):
    ai = _plugin("FilterAiRestyler")
    monkeypatch.setattr(ai._config.common, "enabled", True)

    def paint(self, image, style, size=None):
        return Image.new("RGB", size or image.size, COLORS.get(style.id, (90, 90, 90)))

    monkeypatch.setattr(FilterAiRestyler, "do_filter", paint)
    return ai


@pytest.fixture
def url(monkeypatch: pytest.MonkeyPatch):
    """an own instance on a free port, a running app may use the default one"""
    cls = type(_plugin("BaoXua"))
    monkeypatch.setattr(sys.modules[cls.__module__], "CONG", 0)
    plugin = cls()
    plugin.start()
    yield f"http://127.0.0.1:{plugin._cong.server_address[1]}"
    plugin.stop()


def test_guest_gets_a_new_photo_per_costume_next_to_the_real_one(ai, url: str):
    collection = container.mediacollection_service
    real = collection.get_item_latest()
    assert real.captured_original
    before = real.captured_original.read_bytes()

    styles = [style["ma"] for style in requests.get(f"{url}/khach").json()["hoa_trang"]["saigon"]]
    assert sorted(styles) == sorted(COLORS)

    # the guest screen asks for all of them at the same time
    with ThreadPoolExecutor(len(styles)) as pool:
        responses = list(pool.map(lambda style: requests.post(f"{url}/hoa-trang", data=json.dumps({"id": str(real.id), "kieu": style})), styles))

    assert [response.status_code for response in responses] == [200] * len(styles)
    costumes = [collection.get_item(UUID(response.json()["id"])) for response in responses]
    try:
        assert len({real.id, *(costume.id for costume in costumes)}) == len(styles) + 1
        for style, costume in zip(styles, costumes, strict=True):
            assert costume.captured_original
            for path in (costume.captured_original, costume.processed):
                with Image.open(path) as image:
                    pixel = image.convert("RGB").getpixel((10, 10))
                assert pixel == pytest.approx(COLORS[style], abs=12)
        assert collection.get_item(real.id).captured_original == real.captured_original
        assert real.captured_original.read_bytes() == before
    finally:
        for costume in costumes:
            collection.delete_item(costume)


def test_every_newspaper_has_four_costumes_of_its_own(ai, url: str):
    answer = requests.get(f"{url}/khach").json()
    costumes = answer["hoa_trang"]

    assert costumes.keys() == answer["tit"].keys()  # one entry per newspaper template
    assert all(len(styles) == 4 for styles in costumes.values())
    ids = [style["ma"] for styles in costumes.values() for style in styles]
    assert len(set(ids)) == len(ids)


def test_lunar_new_year_photos_are_portraits(ai, url: str):
    collection = container.mediacollection_service
    real = collection.get_item_latest()
    styles = requests.get(f"{url}/khach").json()["tet"]
    assert len({style["ma"] for style in styles}) == 6

    response = requests.post(f"{url}/hoa-trang", data=json.dumps({"id": str(real.id), "kieu": styles[0]["ma"]}))

    assert response.status_code == 200
    photo = collection.get_item(UUID(response.json()["id"]))
    try:
        with Image.open(photo.processed) as image:
            assert image.size == (1024, 1536)
    finally:
        collection.delete_item(photo)


def test_guests_choose_from_the_styles_of_the_admin_page(ai, url: str, monkeypatch: pytest.MonkeyPatch):
    seen = []

    def paint(self, image, style, size=None):
        seen.append(style)
        return Image.new("RGB", size or image.size)

    monkeypatch.setattr(FilterAiRestyler, "do_filter", paint)
    offered = AiStyle(id="anime", name="Anime", prompt="an anime drawing")
    translated = next(style for style in DEFAULT_STYLES if style.id == "watercolor")
    renamed = AiStyle(id="watercolor-2", name="My Watercolor", prompt="a watercolor")
    hidden = AiStyle(id="hidden", name="Hidden", prompt="hidden", userselectable=False)
    monkeypatch.setattr(ai._config, "styles", [offered, translated, renamed, hidden])
    collection = container.mediacollection_service
    real = collection.get_item_latest()

    styles = requests.get(f"{url}/khach").json()["phong_cach"]
    assert [(style["ma"], style["ten"]) for style in styles] == [
        ("ai-anime", "Anime"),
        ("ai-watercolor", "Màu nước"),
        ("ai-watercolor-2", "My Watercolor"),
    ]
    assert all(style["mau"] in ai.mp_avail_filter() for style in styles)  # shows the sample picture of the style

    assert requests.post(f"{url}/hoa-trang", data=json.dumps({"id": str(real.id), "kieu": "ai-hidden"})).status_code == 400
    response = requests.post(f"{url}/hoa-trang", data=json.dumps({"id": str(real.id), "kieu": "ai-anime"}))
    assert response.status_code == 200
    photo = collection.get_item(UUID(response.json()["id"]))
    try:
        with Image.open(photo.processed) as image:
            assert image.size == (1536, 1024)
    finally:
        collection.delete_item(photo)
    assert seen[0].prompt.startswith("an anime drawing ") and "younger than 18" in seen[0].prompt
    assert offered.prompt == "an anime drawing"  # the style of the admin page itself stays as it is


def test_university_polo_on_a_white_square(ai, url: str, monkeypatch: pytest.MonkeyPatch):
    seen = []

    def paint(self, image, style, size=None):
        seen.append((image.size, ai.build_prompt(style, MODELS["gpt-image-2.6-sunburst"]), style.reference_images))
        picture = Image.new("RGB", size or image.size, (253, 254, 252))  # almost white, like the AI paints it
        picture.paste((240, 110, 30), (400, 500, 800, 1248))
        return picture

    monkeypatch.setattr(FilterAiRestyler, "do_filter", paint)
    collection = container.mediacollection_service
    [style] = requests.get(f"{url}/khach").json()["fpt"]

    response = requests.post(f"{url}/hoa-trang", data=json.dumps({"id": str(collection.get_item_latest().id), "kieu": style["ma"]}))

    assert response.status_code == 200
    photo = collection.get_item(UUID(response.json()["id"]))
    try:
        with Image.open(photo.processed) as image:
            assert image.size == (1248, 1248)
            assert image.convert("RGB").getpixel((5, 5)) == (255, 255, 255)
            assert image.convert("RGB").getpixel((600, 900)) == pytest.approx((240, 110, 30), abs=6)
    finally:
        collection.delete_item(photo)
    [(size, prompt, references)] = seen
    assert size == (1248, 1248)
    assert "younger than 18" in prompt and "style references only" not in prompt
    assert len(references) == 2 and all(path.is_file() for path in references)


def test_no_costumes_while_the_ai_plugin_is_disabled(ai, url: str, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(ai._config.common, "enabled", False)
    photo_id = str(container.mediacollection_service.get_item_latest().id)

    answer = requests.get(f"{url}/khach").json()
    assert answer["hoa_trang"] == {} and answer["tet"] == [] and answer["phong_cach"] == [] and answer["fpt"] == []
    assert requests.post(f"{url}/hoa-trang", data=json.dumps({"id": photo_id, "kieu": "saigon-ao-dai"})).status_code == 502


def test_unknown_costume_is_refused(ai, url: str):
    photo_id = str(container.mediacollection_service.get_item_latest().id)

    assert requests.post(f"{url}/hoa-trang", data=json.dumps({"id": photo_id, "kieu": "khong-co"})).status_code == 400
    assert requests.post(f"{url}/hoa-trang", data=json.dumps({"id": photo_id})).status_code == 400


def test_failed_costume_adds_no_photo(ai, url: str, monkeypatch: pytest.MonkeyPatch):
    def fail(self, image, style, size=None):
        raise RuntimeError("provider is down")

    monkeypatch.setattr(FilterAiRestyler, "do_filter", fail)
    collection = container.mediacollection_service
    count = collection.count()

    for photo_id in (str(collection.get_item_latest().id), str(uuid4()), "no-id"):
        assert requests.post(f"{url}/hoa-trang", data=json.dumps({"id": photo_id, "kieu": "saigon-ao-dai"})).status_code == 502

    assert collection.count() == count


def test_costume_is_refused_for_other_websites(ai, url: str):
    response = requests.post(f"{url}/hoa-trang", data="{}", headers={"Origin": "https://example.com"})

    assert response.status_code == 403
