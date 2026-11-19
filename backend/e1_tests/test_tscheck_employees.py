from conftest import c, h, demo, register, create_user


def test_employee_lifecycle():
    sa = register("emp")
    t = sa["token"]
    s1 = create_user(t, "emp", "supervisor")["user"]
    s2 = create_user(t, "emp", "supervisor")["user"]
    e = create_user(t, "emp", "field_employee", manager_id=s1["id"])
    assert e["temporary_password"]
    eu = e["user"]
    assert eu["manager_id"] == s1["id"]
    # duplicate
    r = c().post("/users", json={"name": "d", "email": eu["email"], "role": "field_employee", "manager_id": s1["id"]}, headers=h(t))
    assert r.status_code >= 400 and "A user with this email already exists" in r.text
    # missing supervisor
    r = c().post("/users", json={"name": "d", "email": "tscheck-emp-nosup@example.com", "role": "field_employee"}, headers=h(t))
    assert r.status_code >= 400, r.text
    # first login forces change
    r = c().post("/auth/login", json={"email": eu["email"], "password": e["temporary_password"]})
    assert r.status_code == 200 and r.json()["must_change_password"] is True
    et = r.json()["token"]
    r = c().post("/auth/change-password", json={"new_password": "short"}, headers=h(et))
    assert r.status_code >= 400
    r = c().post("/auth/change-password", json={"new_password": "LongPass123"}, headers=h(et))
    assert r.status_code == 200, r.text
    # reassign + audit
    r = c().post(f"/users/{eu['id']}/reassign", json={"primary_supervisor_id": s2["id"]}, headers=h(t))
    assert r.status_code == 200, r.text
    assert c().get(f"/users/{eu['id']}", headers=h(t)).json()["manager_id"] == s2["id"]
    aud = c().get("/audit", headers=h(t)).json()["items"]
    assert any(a["target"] and a["target"].get("id") == eu["id"] and "assign" in a["action"] for a in aud), [a["action"] for a in aud[:5]]
    # block deactivating supervisor with team
    r = c().post(f"/users/{s2['id']}/deactivate", headers=h(t))
    assert r.status_code >= 400 and "1" in r.text, r.text
    # reset password invalidates token
    r = c().post(f"/users/{eu['id']}/reset-password", headers=h(t))
    assert r.status_code == 200, r.text
    assert c().get("/auth/me", headers=h(et)).status_code == 401
    newpw = r.json().get("temporary_password")
    et = c().post("/auth/login", json={"email": eu["email"], "password": newpw}).json()["token"]
    # deactivate
    assert c().post(f"/users/{eu['id']}/deactivate", headers=h(t)).status_code == 200
    assert c().get("/auth/me", headers=h(et)).status_code == 401
    r = c().post("/auth/login", json={"email": eu["email"], "password": newpw})
    assert "Your account is deactivated. Contact your admin." in r.text
    # last SA protected
    adm = create_user(t, "emp", "admin")
    at = c().post("/auth/login", json={"email": adm["user"]["email"], "password": adm["temporary_password"]}).json()["token"]
    c().post("/auth/change-password", json={"new_password": "LongPass123"}, headers=h(at))
    at = c().post("/auth/login", json={"email": adm["user"]["email"], "password": "LongPass123"}).json()["token"]
    r = c().post(f"/users/{sa['user']['id']}/deactivate", headers=h(at))
    assert r.status_code >= 400 and "A company needs at least one Super Admin" in r.text, r.text


def test_rm_reassign_outside_region_403():
    rm = demo("regional_manager")["token"]  # Ananya West+South
    sa = demo("super_admin")["token"]
    users = c().get("/users", headers=h(sa)).json()["items"]
    amit = next(u for u in users if u["email"] == "amit.kumar@acme-demo.in")
    arjun = next(u for u in users if u["email"] == "arjun.singh@acme-demo.in")
    r = c().post(f"/users/{amit['id']}/reassign", json={"primary_supervisor_id": arjun["id"]}, headers=h(rm))
    assert r.status_code in (403, 404), r.text
