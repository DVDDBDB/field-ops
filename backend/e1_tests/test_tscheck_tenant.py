from conftest import c, h, demo, register


def test_register_isolation_settings():
    sa = register("tenant")
    t = sa["token"]
    email = sa["user"]["email"]
    r = c().post("/auth/register-company", json={"company_name": "x", "name": "x", "email": email, "password": "Passw0rd!"})
    assert r.status_code >= 400 and "A user with this email already exists" in r.text
    items = c().get("/users", headers=h(t)).json()["items"]
    assert all(not u.get("is_demo") for u in items)
    demo_id = demo("field_employee")["user"]["id"]
    assert c().get(f"/users/{demo_id}", headers=h(t)).status_code == 404
    co = c().get("/company", headers=h(t)).json()
    assert co["timezone"] == "Asia/Kolkata" and co["currency"] == "INR"
    r = c().patch("/company", json={"name": "tscheck-tenant Renamed"}, headers=h(t))
    assert r.status_code == 200, r.text
    assert c().get("/company", headers=h(t)).json()["name"] == "tscheck-tenant Renamed"
