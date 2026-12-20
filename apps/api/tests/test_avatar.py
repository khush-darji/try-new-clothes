"""TNC-37: rigged A-pose avatar GLB from the locked body shape and the user's own face crop."""

import json
import struct

from fastapi.testclient import TestClient

from app.config import get_settings
from app.services import avatar
from tests.test_body_shape import figure, upload


def parse(glb: bytes) -> tuple[dict, bytes]:
    assert glb[:4] == b"glTF"
    version, length = struct.unpack("<II", glb[4:12])
    assert version == 2 and length == len(glb)
    jlen, jtype = struct.unpack("<I4s", glb[12:20])
    assert jtype == b"JSON"
    doc = json.loads(glb[20 : 20 + jlen])
    blen, btype = struct.unpack("<I4s", glb[20 + jlen : 28 + jlen])
    assert btype == b"BIN\0"
    return doc, glb[28 + jlen : 28 + jlen + blen]


def test_glb_is_valid_and_skinned() -> None:
    doc, blob = parse(avatar.build_glb([0.0] * 10, None))
    assert len(doc["skins"][0]["joints"]) == len(avatar.JOINTS)
    assert doc["buffers"][0]["byteLength"] == len(blob)
    assert {"POSITION", "JOINTS_0", "WEIGHTS_0", "TEXCOORD_0"} <= set(doc["meshes"][0]["primitives"][0]["attributes"])
    assert doc["extras"]["pose"] == "A"


def test_height_follows_betas_and_shape_is_not_changed() -> None:
    betas = [1.0, 0.0, 0.0, 0.0, 0.0]
    before = list(betas)
    tall, _ = parse(avatar.build_glb(betas, None))
    short, _ = parse(avatar.build_glb([-1.0, 0.0, 0.0, 0.0, 0.0], None))
    assert betas == before
    top = lambda d: d["accessors"][d["meshes"][0]["primitives"][1]["attributes"]["POSITION"]]["max"][1]  # noqa: E731
    assert top(tall) > top(short)
    assert abs(tall["extras"]["heightM"] - 1.8) < 1e-6


def test_head_texture_is_the_users_own_photo() -> None:
    tex = avatar.face_texture(figure())
    assert tex[:8] == b"\x89PNG\r\n\x1a\n"
    assert avatar.face_texture(None) != tex


def test_arms_are_in_a_pose() -> None:
    jp = avatar._joint_positions([0.0] * 10)
    names = [n for n, _ in avatar.JOINTS]
    wrist, shoulder = jp[names.index("l_wrist")], jp[names.index("l_shoulder")]
    assert wrist[0] > shoulder[0] and wrist[1] < shoulder[1]  # out and down, not a T-pose


def test_endpoint_needs_consent() -> None:
    from app.main import app

    assert TestClient(app).get("/me/avatar.glb").status_code == 403  # no consent given


def test_endpoint_needs_something_to_fit(client: TestClient) -> None:
    assert client.get("/me/avatar.glb").status_code == 422


def test_endpoint_returns_glb(client: TestClient) -> None:
    client.put("/me/body-profile", json={"heightCm": 180})
    upload(client, figure())
    r = client.get("/me/avatar.glb")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "model/gltf-binary"
    assert "no-store" in r.headers["cache-control"]
    doc, _ = parse(r.content)
    assert doc["extras"]["betas"] == client.get("/me/body-profile").json()["shape"]["betas"]


def test_smplx_backend_is_unavailable_until_configured(client: TestClient, monkeypatch) -> None:
    client.put("/me/body-profile", json={"heightCm": 170})
    monkeypatch.setattr(get_settings(), "avatar_backend", "smplx")
    assert client.get("/me/avatar.glb").status_code == 503
