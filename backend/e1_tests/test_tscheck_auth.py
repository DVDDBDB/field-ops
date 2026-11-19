from conftest import c, h, login, demo, register, create_user


def test_login_wrong_and_lockout():
    sa = register("lock")
    sup = create_user(sa["token"], "lock", "supervisor")["user"]
    u = create_user(sa["token"], "lock", "field_employee", manager_id=sup["id"])
    email = u["user"]["email"]
    for _ in range(5):
        r = c().post("/auth/login", json={"email": email, "password": "bad"})
        assert r.status_code == 401
        assert "Incorrect email or password" in r.text
    r = c().post("/auth/login", json={"email": email, "password": u["temporary_password"]})
    assert r.status_code == 429, r.text
    assert "Too many attempts. Try again in 15 minutes." in r.text


def test_demo_roles_and_logout():
    for role in ["super_admin", "admin", "regional_manager", "supervisor", "field_employee"]:
        d = demo(role)
        assert d["user"]["role"] == role
    t = login("admin@acme-demo.in")
    assert c().get("/auth/me", headers=h(t)).status_code == 200
    assert c().post("/auth/logout", headers=h(t)).status_code == 200
    assert c().get("/auth/me", headers=h(t)).status_code == 401


def test_google_unknown_session():
    r = c().post("/auth/google", json={"session_id": "tscheck-bogus-session"})
    assert r.status_code >= 400 and "token" not in r.text
    assert r.status_code < 500, r.text


def test_openapi():
    assert c().get("/openapi.json").status_code == 200
