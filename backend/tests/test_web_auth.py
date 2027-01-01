from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from app.api.routes.web_auth import COOKIE, create_auth_router

KEY = "a" * 64
ORIGIN = {"Origin": "https://localhost:8443"}


@pytest.fixture
def client(tmp_path):
    key = tmp_path / "api-key.txt"
    key.write_text(KEY)
    app = FastAPI()
    app.include_router(create_auth_router(str(key)))
    with TestClient(app, base_url="https://localhost:8443") as client:
        yield client


def login(client, password=KEY, username="demo", headers=ORIGIN):
    return client.post("/web-auth/login", json={"username": username, "password": password}, headers=headers)


def test_key_client_and_unauthenticated_access(client):
    assert client.get("/web-auth/check").status_code == 401
    assert client.get("/web-auth/check", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/web-auth/check", headers={"X-API-Key": KEY}).status_code == 204


def test_password_and_origin_are_required(client):
    assert login(client, password="x" * 64).status_code == 401
    assert login(client, username="unknown").status_code == 401
    assert login(client, headers={"Origin": "https://example.com"}).status_code == 403
    assert COOKIE not in client.cookies


def test_cookie_and_logout_revoke_session(client):
    response = login(client)
    assert response.status_code == 204
    set_cookie = response.headers["set-cookie"]
    assert "HttpOnly" in set_cookie and "Secure" in set_cookie and "SameSite=strict" in set_cookie
    assert KEY not in set_cookie
    token = client.cookies[COOKIE]
    assert client.get("/web-auth/check").status_code == 204
    assert client.post("/web-auth/logout", headers={"Origin": "https://example.com"}).status_code == 403
    assert client.get("/web-auth/check").status_code == 204
    response = client.post("/web-auth/logout", headers=ORIGIN, follow_redirects=False)
    assert response.status_code == 303
    assert client.get("/web-auth/check").status_code == 401
    client.cookies.set(COOKIE, token)
    assert client.get("/web-auth/check").status_code == 401


def test_malformed_and_invalid_key_file(client, tmp_path):
    assert client.post("/web-auth/login", content="broken", headers=ORIGIN).status_code == 400
    invalid = tmp_path / "invalid.txt"
    invalid.write_text("wrong")
    with pytest.raises(RuntimeError):
        create_auth_router(str(invalid))


def test_same_origin_browser_form_with_null_origin(client):
    assert login(client).status_code == 204
    assert client.post("/web-auth/logout", headers={"Origin": "null", "Sec-Fetch-Site": "cross-site"}).status_code == 403
    assert client.post("/web-auth/logout", headers={"Origin": "null"}).status_code == 403
    assert client.get("/web-auth/check").status_code == 204
    result = client.post("/web-auth/logout", headers={"Origin": "null", "Sec-Fetch-Site": "same-origin"},
                         follow_redirects=False)
    assert result.status_code == 303
    assert client.get("/web-auth/check").status_code == 401
