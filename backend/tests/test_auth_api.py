def _admin_headers(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_login_and_me(client, admin_user):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    assert r.json()["user"]["role"] == "admin"
    r2 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r2.status_code == 200 and r2.json()["username"] == "admin"


def test_login_wrong_password(client, admin_user):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "bad"})
    assert r.status_code == 401


def test_user_endpoints_require_admin(client, admin_user):
    admin_h = _admin_headers(client)
    resp = client.post(
        "/api/users",
        json={"username": "u1", "password": "pw123456", "role": "user"},
        headers=admin_h,
    )
    assert resp.status_code == 201
    u = client.post("/api/auth/login", json={"username": "u1", "password": "pw123456"}).json()
    user_h = {"Authorization": f"Bearer {u['access_token']}"}
    assert client.get("/api/users", headers=user_h).status_code == 403
    assert client.get("/api/auth/me", headers=user_h).json()["role"] == "user"


def test_inactive_user_cannot_login(client, admin_user):
    h = _admin_headers(client)
    uid = client.post(
        "/api/users",
        json={"username": "u2", "password": "pw123456", "role": "user"},
        headers=h,
    ).json()["id"]
    client.patch(f"/api/users/{uid}", json={"is_active": False}, headers=h)
    assert client.post(
        "/api/auth/login", json={"username": "u2", "password": "pw123456"}
    ).status_code in (401, 403)


def test_error_envelope_on_auth_failure(client, admin_user):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "bad"})
    assert r.status_code == 401
    body = r.json()
    assert body["code"] == "UNAUTHORIZED" and body["message"]


def test_validation_error_has_fields(client, admin_user):
    h = _admin_headers(client)
    resp = client.post(
        "/api/users",
        json={"username": "u3", "password": "123", "role": "user"},
        headers=h,
    )
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "VALIDATION_ERROR" and body["fields"]


def test_spa_fallback_and_unknown_api(client, admin_user):
    r = client.get("/limit")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    r2 = client.get("/api/does-not-exist")
    assert r2.status_code == 404 and r2.json()["code"] == "NOT_FOUND"
