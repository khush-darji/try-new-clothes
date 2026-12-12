"""TNC-38: garment templates draped on the avatar in layer order, on the locked body shape."""

import base64
import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.services import avatar, garment_mesh
from tests.test_avatar import parse
from tests.test_body_shape import figure, upload

BETAS = [0.0] * 5


def data_url() -> str:
    out = io.BytesIO()
    Image.new("RGB", (40, 60), (200, 30, 30)).save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def png() -> bytes:
    return base64.b64decode(data_url().split(",", 1)[1])


@pytest.mark.parametrize(
    ("category", "title", "template"),
    [
        ("top", "Plain tee", "tshirt"), ("top", "Oxford shirt", "shirt"), ("bottom", "Slim jeans", "pants"),
        ("bottom", "Chino shorts", "shorts"), ("bottom", "Pleated skirt", "skirt"), ("dress", None, "dress"),
        ("outerwear", "Bomber", "jacket"), ("shoes", "Runners", "shoes"),
    ],
)  # fmt: skip
def test_every_template_builds_a_valid_skinned_glb(category: str, title: str | None, template: str) -> None:
    mesh = garment_mesh.build_garment_mesh(category, title, BETAS, png())
    assert mesh.template == template and mesh.parts
    doc, blob = parse(avatar.build_glb(BETAS, None, [mesh]))
    prims = doc["meshes"][0]["primitives"]
    assert len(prims) == 3 and {"JOINTS_0", "WEIGHTS_0"} <= set(prims[2]["attributes"])
    assert doc["extras"]["garments"][0]["template"] == template
    assert doc["buffers"][0]["byteLength"] == len(blob)
    assert len(doc["images"]) == 2 and doc["materials"][2]["pbrMetallicRoughness"]["baseColorTexture"]["index"] == 1


def test_accessories_have_no_template() -> None:
    with pytest.raises(garment_mesh.UnsupportedGarment):
        garment_mesh.build_garment_mesh("accessory", "Watch", BETAS, None)


def test_garment_without_image_gets_a_flat_colour() -> None:
    mesh = garment_mesh.build_garment_mesh("top", "Tee", BETAS, None, ["navy"])
    doc, _ = parse(avatar.build_glb(BETAS, None, [mesh]))
    assert len(doc["images"]) == 1 and "baseColorTexture" not in doc["materials"][2]["pbrMetallicRoughness"]


def test_cloth_clears_the_body_and_layers_nest() -> None:
    inner = garment_mesh.build_garment_mesh("top", "Tee", BETAS, None)
    outer = garment_mesh.build_garment_mesh("outerwear", "Coat", BETAS, None)
    assert garment_mesh.check_layering(inner, outer)
    assert not garment_mesh.check_layering(outer, inner)
    body = garment_mesh._Body(BETAS)
    for y, (rx, _rz) in zip(inner.torso_ys, inner.torso_radii, strict=True):
        assert rx >= body.torso(float(y))[0] + garment_mesh.LAYER_GAP["top"] - 1e-6


def test_garments_follow_the_locked_body_shape() -> None:
    wide = garment_mesh.build_garment_mesh("top", "Tee", [0.0, 3.0, 0.0, 0.0, 0.0], None)
    slim = garment_mesh.build_garment_mesh("top", "Tee", [0.0, -3.0, 0.0, 0.0, 0.0], None)
    assert wide.torso_radii[:, 0].max() > slim.torso_radii[:, 0].max()


OWN = "http://localhost:8000/uploads/abc"


@pytest.fixture(autouse=True)
def own_image(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.services import face_identity

    async def load(url: str) -> bytes:
        return png()

    monkeypatch.setattr(face_identity, "load_image_bytes", load)


def mk_look(client: TestClient, items: list[tuple[str, str, str]]) -> str:
    ids = []
    for title, category, url in items:
        gid = client.post("/garments", json={"kind": "upload", "imageUrl": url}).json()["id"]
        client.patch(f"/garments/{gid}", json={"title": title, "category": category})
        ids.append(gid)
    r = client.post("/looks", json={"name": "Outfit", "garmentIds": ids, "tryOnResultIds": []})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_look_avatar_endpoint_layers_garments(client: TestClient) -> None:
    client.put("/me/body-profile", json={"heightCm": 178})
    upload(client, figure())
    lid = mk_look(client, [
        ("Coat", "outerwear", OWN), ("Jeans", "bottom", OWN), ("Tee", "top", "https://example.com/tee.jpg"),
        ("Watch", "accessory", OWN),
    ])  # fmt: skip
    r = client.get(f"/looks/{lid}/avatar.glb")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "model/gltf-binary" and "no-store" in r.headers["cache-control"]
    doc, _ = parse(r.content)
    assert [g["template"] for g in doc["extras"]["garments"]] == ["pants", "tshirt", "jacket"]  # inner -> outer
    assert doc["extras"]["betas"] == client.get("/me/body-profile").json()["shape"]["betas"]
    # own-origin images become textures; an arbitrary host is never fetched (flat colour instead)
    assert len(doc["images"]) == 3  # face + coat + jeans, not the example.com tee


def test_look_avatar_endpoint_guards(client: TestClient) -> None:

    assert client.get("/looks/00000000-0000-0000-0000-000000000000/avatar.glb").status_code == 404
    lid = mk_look(client, [("Tee", "top", OWN)])
    assert client.get(f"/looks/{lid}/avatar.glb").status_code == 422  # nothing to fit the body from
    client.delete("/me/photo-consent")
    client.put("/me/body-profile", json={"heightCm": 170})
    assert client.get(f"/looks/{lid}/avatar.glb").status_code == 403
