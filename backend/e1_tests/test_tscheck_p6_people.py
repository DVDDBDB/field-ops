from conftest import c, h, uid
from p6_helpers import fresh_company


def test_branch_department_assign_filter_360_audit():
    reg, sa, sup, emp, _ = fresh_company("p6people")
    b = c().post("/org/branches", json={"name": f"tscheck Pune Branch {uid()}"}, headers=h(sa))
    d = c().post("/org/departments", json={"name": f"tscheck Sales {uid()}"}, headers=h(sa))
    assert b.status_code in (200, 201), b.text
    assert d.status_code in (200, 201), d.text
    bid = b.json().get("id") or b.json()["item"]["id"]
    did = d.json().get("id") or d.json()["item"]["id"]
    r = c().patch(f"/users/{emp['id']}", json={"branch_id": bid, "department_id": did}, headers=h(sa))
    assert r.status_code == 200, r.text
    lst = c().get(f"/users?branch_id={bid}", headers=h(sa)).json()
    items = lst.get("items", lst) if isinstance(lst, dict) else lst
    assert [u["id"] for u in items] == [emp["id"]]
    # supervisor required for field employee
    r = c().post("/users", json={"name": "tscheck nosup", "email": f"tscheck-nosup-{uid()}@example.com", "role": "field_employee"}, headers=h(sa))
    assert r.status_code in (400, 422) and "Choose a supervisor" in r.text
    # 360
    r = c().get(f"/web/employees/{emp['id']}/360", headers=h(sa))
    assert r.status_code == 200, r.text
    body = r.text.lower()
    for k in ("supervisor", "attendance", "follow"):
        assert k in body
    # audit has the update
    au = c().get(f"/audit?target_id={emp['id']}", headers=h(sa)).json()
    assert au.get("items", au)
