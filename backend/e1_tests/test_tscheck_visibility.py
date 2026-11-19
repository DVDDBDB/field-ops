from conftest import c, h, demo, login


def _ids():
    sa = demo("super_admin")["token"]
    return {u["email"]: u for u in c().get("/users", params={"limit": 200}, headers=h(sa)).json()["items"]}


def test_field_employee_self_only():
    u = _ids()
    t = demo("field_employee")["token"]
    other = u["pooja.verma@acme-demo.in"]["id"]
    assert c().get(f"/users/{other}", headers=h(t)).status_code == 403
    r = c().get("/users", headers=h(t))
    assert r.status_code == 403 or all(x["email"] == "amit.kumar@acme-demo.in" for x in r.json()["items"])


def test_supervisor_counts():
    for email, n in [("arjun.singh@acme-demo.in", 3), ("sneha.patil@acme-demo.in", 4), ("karthik.reddy@acme-demo.in", 4), ("meera.nair@acme-demo.in", 2)]:
        t = login(email)
        items = c().get("/users", headers=h(t)).json()["items"]
        others = [x for x in items if x["email"] != email and not x["email"].startswith("tscheck-")]
        assert len(others) == n, (email, [x["name"] for x in others])


def test_rm_north_scope():
    u = _ids()
    t = login("rm.north@acme-demo.in")
    items = c().get("/users", headers=h(t)).json()["items"]
    assert all(all(r["name"] == "North" for r in x["regions"]) for x in items if x["regions"])
    assert c().get(f"/users/{u['siddharth.joshi@acme-demo.in']['id']}", headers=h(t)).status_code == 403
    assert c().get(f"/users/{u['divya.menon@acme-demo.in']['id']}", headers=h(t)).status_code == 403
    r = c().get("/users", params={"q": "Siddharth"}, headers=h(t))
    assert r.json()["items"] == []
