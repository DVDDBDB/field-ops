from conftest import c, h, register, create_user, demo


def test_supervisor_edit_toggle_in_own_tenant():
    sa = register("perm")
    t = sa["token"]
    s = create_user(t, "perm", "supervisor")
    e = create_user(t, "perm", "field_employee", manager_id=s["user"]["id"])["user"]
    st = c().post("/auth/login", json={"email": s["user"]["email"], "password": s["temporary_password"]}).json()["token"]
    c().post("/auth/change-password", json={"new_password": "LongPass123"}, headers=h(st))
    st = c().post("/auth/login", json={"email": s["user"]["email"], "password": "LongPass123"}).json()["token"]
    assert c().patch(f"/users/{e['id']}", json={"phone": "+919800000001"}, headers=h(st)).status_code == 403
    assert c().put("/permissions/supervisors_edit_team_profiles", json={"enabled": True}, headers=h(t)).status_code == 200
    r = c().patch(f"/users/{e['id']}", json={"phone": "+919800000002"}, headers=h(st))
    assert r.status_code == 200, r.text
    c().put("/permissions/supervisors_edit_team_profiles", json={"enabled": False}, headers=h(t))
    assert c().patch(f"/users/{e['id']}", json={"phone": "+919800000003"}, headers=h(st)).status_code == 403
    # admin default OFF
    a = create_user(t, "perm", "admin")
    at = c().post("/auth/login", json={"email": a["user"]["email"], "password": a["temporary_password"]}).json()["token"]
    c().post("/auth/change-password", json={"new_password": "LongPass123"}, headers=h(at))
    at = c().post("/auth/login", json={"email": a["user"]["email"], "password": "LongPass123"}).json()["token"]
    assert c().put("/permissions/supervisors_edit_team_profiles", json={"enabled": True}, headers=h(at)).status_code == 403


def test_audit_order_filter_failed_logins():
    sa = register("audit")
    t = sa["token"]
    c().post("/auth/login", json={"email": sa["user"]["email"], "password": "wrong"})
    items = c().get("/audit", headers=h(t)).json()["items"]
    ts = [i["created_at"] for i in items]
    assert ts == sorted(ts, reverse=True)
    assert any(i["action"].startswith("login.fail") for i in items), [i["action"] for i in items]
    act = items[0]["action"]
    f = c().get("/audit", params={"action": act}, headers=h(t)).json()["items"]
    assert f and all(i["action"] == act for i in f)
    assert c().get("/audit", headers=h(demo("supervisor")["token"])).status_code == 403
