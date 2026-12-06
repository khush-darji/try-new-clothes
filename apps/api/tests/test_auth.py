"""Clerk session-token auth: tokens are signed with a test RSA key instead of Clerk's JWKS."""

import time
from collections.abc import Iterator

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app import auth
from app.config import Settings, get_settings
from app.main import app
from tests.conftest import sql

ISSUER = "https://test-app.clerk.accounts.dev"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def token(sub: str, *, key=KEY, iss: str = ISSUER, exp_in: int = 60, **extra: object) -> str:
    now = int(time.time())
    claims = {"sub": sub, "iss": iss, "iat": now, "nbf": now, "exp": now + exp_in, **extra}
    return jwt.encode(claims, key, algorithm="RS256")


def bearer(t: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {t}"}


@pytest.fixture
def clerk_client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    settings = Settings(auth_mode="clerk", clerk_issuer=ISSUER, anthropic_api_key=None)
    app.dependency_overrides[get_settings] = lambda: settings
    monkeypatch.setattr(auth, "signing_key_for", lambda _t, _iss: KEY.public_key())
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_requests_without_token_are_rejected(clerk_client: TestClient) -> None:
    r = clerk_client.get("/looks")
    assert r.status_code == 401
    assert r.headers["www-authenticate"] == "Bearer"
    assert clerk_client.get("/health").status_code == 200  # health stays public


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(lambda: token("user_a", key=OTHER_KEY), id="wrong-signature"),
        pytest.param(lambda: token("user_a", iss="https://evil.example"), id="wrong-issuer"),
        pytest.param(lambda: token("user_a", exp_in=-60), id="expired"),
        pytest.param(lambda: token("user_a", azp="https://evil.example"), id="wrong-azp"),
        pytest.param(lambda: "not-a-jwt", id="garbage"),
    ],
)
def test_invalid_tokens_are_rejected(clerk_client: TestClient, bad) -> None:  # type: ignore[no-untyped-def]
    assert clerk_client.get("/looks", headers=bearer(bad())).status_code == 401


def test_valid_token_creates_user_once(clerk_client: TestClient) -> None:
    t = token("user_a", azp="http://localhost:3000", email="a@example.com")
    first = clerk_client.get("/me", headers=bearer(t)).json()
    second = clerk_client.get("/me", headers=bearer(token("user_a"))).json()
    assert first["id"] == second["id"]
    assert first["email"] == "a@example.com" and first["authMode"] == "clerk"
    assert sql("SELECT auth_subject, email FROM users") == [("user_a", "a@example.com")]


def test_native_token_without_azp_is_accepted(clerk_client: TestClient) -> None:
    assert clerk_client.get("/me", headers=bearer(token("user_mobile"))).status_code == 200


def test_users_only_see_their_own_data(clerk_client: TestClient) -> None:
    a, b = bearer(token("user_a")), bearer(token("user_b"))
    gid = clerk_client.post("/garments", json={"kind": "upload", "imageUrl": "https://x.test/a.jpg"}, headers=a).json()["id"]
    assert clerk_client.post("/looks", json={"name": "A's look", "garmentIds": [gid], "tryOnResultIds": []},
                             headers=a).status_code == 200

    assert [lk["name"] for lk in clerk_client.get("/looks", headers=a).json()] == ["A's look"]
    assert clerk_client.get("/looks", headers=b).json() == []
    # B cannot use A's garment.
    assert clerk_client.post("/try-on", json={"personPhotoId": "p", "garmentIds": [gid]}, headers=b).status_code == 404
    assert clerk_client.post("/suggestions", json={"garmentId": gid}, headers=b).status_code == 404


def test_dev_mode_needs_no_token(client: TestClient) -> None:
    me = client.get("/me").json()
    assert me["authMode"] == "dev"


def test_body_profile_is_private_to_each_user(clerk_client: TestClient) -> None:
    a, b = bearer(token("user_a")), bearer(token("user_b"))
    assert clerk_client.put("/me/body-profile", json={"heightCm": 180}, headers=a).status_code == 200
    assert clerk_client.get("/me/body-profile", headers=b).json()["heightCm"] is None
    assert clerk_client.get("/me/body-profile", headers=a).json()["heightCm"] == 180
    assert clerk_client.get("/me/body-profile").status_code == 401


def test_wardrobe_is_private_to_each_user(clerk_client: TestClient) -> None:
    a, b = bearer(token("user_a")), bearer(token("user_b"))
    gid = clerk_client.post("/garments", json={"kind": "upload", "imageUrl": "https://x.test/a.jpg"}, headers=a).json()["id"]
    assert [g["id"] for g in clerk_client.get("/garments", headers=a).json()] == [gid]
    assert clerk_client.get("/garments", headers=b).json() == []
    assert clerk_client.patch(f"/garments/{gid}", json={"season": "winter"}, headers=b).status_code == 404


def test_deleting_one_account_keeps_other_users_data(clerk_client: TestClient) -> None:
    a, b = bearer(token("user_a")), bearer(token("user_b"))
    clerk_client.post("/garments", json={"kind": "upload", "imageUrl": "https://x.test/a.jpg"}, headers=a)
    clerk_client.post("/garments", json={"kind": "upload", "imageUrl": "https://x.test/b.jpg"}, headers=b)
    assert clerk_client.delete("/me", headers=a).status_code == 204
    assert sql("SELECT auth_subject FROM users") == [("user_b",)]
    assert len(clerk_client.get("/garments", headers=b).json()) == 1


def test_looks_are_private_to_each_user(clerk_client: TestClient) -> None:
    a, b = bearer(token("user_a")), bearer(token("user_b"))
    gid = clerk_client.post("/garments", json={"kind": "upload", "imageUrl": "https://x.test/a.jpg"}, headers=a).json()["id"]
    lid = clerk_client.post("/looks", json={"name": "A", "garmentIds": [gid], "tryOnResultIds": []}, headers=a).json()["id"]
    for method, path in (("get", f"/looks/{lid}"), ("patch", f"/looks/{lid}"), ("delete", f"/looks/{lid}")):
        kwargs = {"json": {"name": "x"}} if method == "patch" else {}
        assert getattr(clerk_client, method)(path, headers=b, **kwargs).status_code == 404
