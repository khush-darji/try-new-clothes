"""TNC-39: GLB/USDZ export job with versioned private storage and signed links."""

import io
import time
import zipfile
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from app.services import look_export
from tests.test_avatar import parse
from tests.test_body_shape import figure, upload
from tests.test_garment_mesh import mk_look


def make_look(client: TestClient) -> str:
    upload(client, figure())
    client.post("/me/photo-consent")
    client.put("/me/body-profile", json={"heightCm": 172})
    return mk_look(client, [("Blue tee", "top", "https://example.com/tee.png")])


def path(url: str) -> str:
    u = urlsplit(url)
    return f"{u.path}?{u.query}"


def test_export_goes_pending_to_ready_with_signed_links(client: TestClient) -> None:
    lid = make_look(client)
    r = client.post(f"/looks/{lid}/export")
    assert r.status_code == 202 and r.json()["status"] == "pending" and r.json()["version"] == 1
    got = client.get(f"/looks/{lid}/export/v1").json()  # the background job has run
    assert got["status"] == "ready", got
    glb = client.get(path(got["glbUrl"]))
    assert glb.status_code == 200 and glb.headers["content-type"] == "model/gltf-binary"
    parse(glb.content)
    usdz = client.get(path(got["usdzUrl"]))
    assert usdz.headers["content-type"] == "model/vnd.usdz+zip"
    z = zipfile.ZipFile(io.BytesIO(usdz.content))
    assert z.namelist() == ["look.usda"] and z.read("look.usda").startswith(b"#usda 1.0")


def test_versions_are_never_overwritten(client: TestClient) -> None:
    lid = make_look(client)
    assert client.post(f"/looks/{lid}/export").json()["version"] == 1
    assert client.post(f"/looks/{lid}/export").json()["version"] == 2
    versions = client.get(f"/looks/{lid}/export").json()
    assert [v["version"] for v in versions] == [2, 1] and all(v["status"] == "ready" for v in versions)


def test_links_need_a_valid_unexpired_signature(client: TestClient) -> None:
    lid = make_look(client)
    client.post(f"/looks/{lid}/export")
    url = path(client.get(f"/looks/{lid}/export/v1").json()["glbUrl"])
    assert client.get(url.replace("sig=", "sig=0")).status_code == 403
    assert client.get(url.split("?")[0] + "?exp=1&sig=abc").status_code == 403
    assert client.get(url.replace("export/v1.glb", "export/v1.usdz")).status_code == 403  # signature is per format
    assert client.get(url.replace("export/v1.glb", "export/v2.glb")).status_code == 403  # and per version


def test_expired_signature_is_rejected() -> None:
    past = int(time.time()) - 5
    sig = look_export.sign("k", "l", 1, "glb", past)
    assert not look_export.verify("k", "l", 1, "glb", past, sig)
    future = int(time.time()) + 60
    assert look_export.verify("k", "l", 1, "glb", future, look_export.sign("k", "l", 1, "glb", future))


def test_export_fails_cleanly_without_consent(client: TestClient) -> None:
    upload(client, figure())
    lid = mk_look(client, [("Tee", "top", "https://example.com/tee.png")])
    client.delete("/me/photo-consent")
    client.post(f"/looks/{lid}/export")
    got = client.get(f"/looks/{lid}/export/v1").json()
    assert got["status"] == "failed" and "photos" in got["error"] and got["glbUrl"] is None


def test_unknown_look_and_version_are_404(client: TestClient) -> None:
    assert client.post("/looks/00000000-0000-0000-0000-000000000000/export").status_code == 404
    lid = make_look(client)
    assert client.get(f"/looks/{lid}/export/v9").status_code == 404


def test_export_is_deleted_with_the_look(client: TestClient) -> None:
    lid = make_look(client)
    client.post(f"/looks/{lid}/export")
    url = path(client.get(f"/looks/{lid}/export/v1").json()["glbUrl"])
    assert client.delete(f"/looks/{lid}").status_code == 204
    assert client.get(url).status_code == 404


def test_usdz_is_64_byte_aligned() -> None:
    from app.services import avatar

    z = zipfile.ZipFile(io.BytesIO(look_export.glb_to_usdz(avatar.build_glb([0.0] * 10, None))))
    info = z.infolist()[0]
    assert (info.header_offset + 30 + len(info.filename) + len(info.extra)) % 64 == 0
    assert info.compress_type == zipfile.ZIP_STORED
