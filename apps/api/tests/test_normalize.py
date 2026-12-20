"""TNC-17: garment background removal and normalisation."""

import io

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.services import normalize


def shirt(bg=(255, 255, 255), fabric=(30, 60, 160), size=(300, 400), with_person=False) -> bytes:  # type: ignore[no-untyped-def]
    img = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(img)
    d.rectangle((80, 120, 220, 300), fill=fabric)  # body
    d.rectangle((50, 120, 250, 160), fill=fabric)  # shoulders
    d.rectangle((120, 135, 150, 150), fill=bg)  # hole: backdrop colour inside the garment must survive
    if with_person:
        d.ellipse((120, 40, 180, 110), fill=(224, 172, 140))  # head and neck
        d.rectangle((140, 100, 160, 125), fill=(224, 172, 140))
        d.rectangle((20, 130, 50, 260), fill=(224, 172, 140))  # arm
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def load(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGBA")


def test_cut_out_is_transparent_centred_and_standard_size() -> None:
    out = normalize.normalise(shirt(size=(300, 400)))
    assert out is not None
    img = load(out)
    assert img.size == (normalize.CANVAS, normalize.CANVAS)
    assert img.getpixel((2, 2))[3] == 0  # corner is transparent
    box = img.getchannel("A").point(lambda a: 255 if a > 16 else 0).getbbox()
    assert box is not None
    left, top, right, bottom = box
    assert abs(left - (img.width - right)) <= 4 and abs(top - (img.height - bottom)) <= 4  # centred
    cx, cy = img.width // 2, int(img.height * 0.6)
    assert img.getpixel((cx, cy))[3] == 255 and img.getpixel((cx, cy))[2] > 120  # fabric kept, still blue


def test_works_on_coloured_backdrops() -> None:
    img = load(normalize.normalise(shirt(bg=(200, 220, 190), fabric=(150, 20, 20))) or b"")
    assert img.getpixel((5, 5))[3] == 0
    assert img.getpixel((img.width // 2, int(img.height * 0.6)))[3] == 255


def test_removes_the_person_wearing_it() -> None:
    img = load(normalize.normalise(shirt(with_person=True)) or b"")
    alpha = img.getchannel("A")
    # Skin pixels (head/arm) are gone: no skin-coloured pixel stays opaque.
    opaque = [(r, g, b) for (r, g, b, a) in img.getdata() if a > 128]
    skin = sum(1 for p in opaque if normalize._is_skin(*p))
    assert skin / len(opaque) < 0.01  # only anti-aliased edge pixels, not the head or arm
    assert alpha.getbbox() is not None


def test_no_plain_backdrop_keeps_the_original() -> None:
    assert normalize.normalise(shirt(bg=(30, 60, 160), fabric=(30, 60, 160))) is None  # all one colour
    assert normalize.normalise(b"not an image") is None


def test_unavailable_rembg_falls_back_to_basic() -> None:
    assert normalize.normalise(shirt(), "rembg") is not None


def test_upload_garment_stores_cutout_next_to_original(client: TestClient) -> None:
    up = client.post("/uploads", content=shirt(), headers={"content-type": "image/png"}).json()
    g = client.post("/garments", json={"kind": "upload", "uploadId": up["id"]}).json()
    assert g["originalImageUrl"].split("?")[0] == up["imageUrl"].split("?")[0]
    assert g["imageUrl"].split("?")[0] != up["imageUrl"].split("?")[0]
    cut = client.get(g["imageUrl"].replace("http://localhost:8000", ""))
    assert cut.headers["content-type"] == "image/png"
    assert load(cut.content).getpixel((2, 2))[3] == 0
    assert client.get(up["imageUrl"].replace("http://localhost:8000", "")).content == shirt()  # original untouched
    assert g["colors"] and g["colors"][0] == "blue"  # colours still read from the original
    assert client.get("/garments").json()[0]["originalImageUrl"].split("?")[0] == up["imageUrl"].split("?")[0]


def test_upload_without_backdrop_keeps_original(client: TestClient) -> None:
    flat = shirt(bg=(200, 30, 30), fabric=(200, 30, 30))
    up = client.post("/uploads", content=flat, headers={"content-type": "image/png"}).json()
    g = client.post("/garments", json={"kind": "upload", "uploadId": up["id"]}).json()
    assert g["imageUrl"].split("?")[0] == up["imageUrl"].split("?")[0] and g["originalImageUrl"] is None
