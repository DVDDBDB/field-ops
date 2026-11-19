from conftest import *

SNEHA = "sneha.patil@acme-demo.in"


def test_customer_create_filters_scope_category():
    u, et = new_emp("p3cust", SNEHA_ID)
    at = admin_tok()
    cu = p3_customer(at, "p3cust", u["id"], SNEHA_ID, tags=["tscheck", "key-account"])
    assert cu["sites"][0]["has_location"] and cu["contacts"][0]["name"] == "tscheck contact"
    # site without location flagged
    r = c().post("/customers", json={"name": f"tscheck-noloc-{uid()}", "category": "Retail", "assigned_employee_id": u["id"],
                 "sites": [{"name": "s", "address": "x", "lat": None, "lng": None}]}, headers=h(at))
    assert r.status_code == 400 and "Add a map location for this site" in r.text, r.text
    # filters
    for q in [f"q={cu['name']}", f"q={cu['name']}&status=active", f"q={cu['name']}&category=Retail",
              f"q={cu['name']}&tag=key-account", f"q={cu['name']}&employee={u['id']}"]:
        r = c().get(f"/customers?{q}", headers=h(at)).json()
        assert r["count"] == 1 and r["items"][0]["id"] == cu["id"], (q, r)
    assert c().get(f"/customers?q={cu['name']}&status=lead", headers=h(at)).json()["count"] == 0
    # employee scope
    mine = c().get("/customers", headers=h(et)).json()
    ids = {i["id"] for i in mine["items"]}
    assert cu["id"] in ids and all(i["assigned_employee"]["id"] == u["id"] for i in mine["items"])
    other = c().get("/customers?q=Shree Ganesh", headers=h(at)).json()["items"][0]["id"]
    r = c().get(f"/customers/{other}", headers=h(et))
    assert r.status_code == 403, r.text
    # employee-created -> Lead, assigned to them + supervisor
    r = c().post("/customers", json={"name": f"tscheck-empcreated-{uid()}", "category": "Retail", "status": "active",
                                      "sites": [{"name": "s", "address": "a", "lat": 19.1, "lng": 72.8}]}, headers=h(et))
    assert r.status_code in (200, 201), r.text
    j = r.json()
    assert j["status"] == "lead" and j["assigned_employee"]["id"] == u["id"] and j["assigned_supervisor"]["id"] == SNEHA_ID, j
    # admin-added category appears in meta
    cat = f"tscheck-cat-{uid()}"
    r = c().post("/customer-categories", json={"name": cat}, headers=h(at))
    assert r.status_code in (200, 201), r.text
    assert cat in c().get("/customers/meta", headers=h(et)).json()["categories"]
    c().delete(f"/customer-categories/{cat}", headers=h(at))
