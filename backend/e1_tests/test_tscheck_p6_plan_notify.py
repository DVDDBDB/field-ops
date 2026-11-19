import datetime as dt
from conftest import c, h, uid
from p6_helpers import fresh_company, ist_today


def test_plan_review_notification_texts():
    _, sa, sup, emp, toks = fresh_company("p6pn")
    cr = c().post("/customers", json={"name": f"tscheck-pn-{uid()}", "category": "Retail", "status": "active",
                                       "sites": [{"name": "Main", "address": "Mumbai", "lat": 19.08, "lng": 72.88}],
                                       "assigned_employee_id": emp["id"]}, headers=h(sa)).json()
    days = [(ist_today() + dt.timedelta(days=n)).isoformat() for n in (2, 3, 4)]
    for d in days:
        r = c().post("/meetings", json={"customer_id": cr["id"], "site_id": cr["sites"][0]["id"], "date": d, "start_time": "10:00",
                                        "duration_min": 30, "timing": "flexible", "priority": "medium", "purpose": "tscheck pn",
                                        "employee_id": emp["id"]}, headers=h(sa))
        assert r.status_code in (200, 201), r.text
        assert c().post(f"/plans/{emp['id']}/{d}/submit", json={}, headers=h(toks["emp"])).status_code == 200
    assert c().post(f"/plans/{emp['id']}/{days[0]}/approve", json={}, headers=h(toks["sup"])).status_code == 200
    assert c().post(f"/plans/{emp['id']}/{days[1]}/request-changes", json={"comment": "tscheck reorder"}, headers=h(toks["sup"])).status_code == 200
    r = c().patch(f"/plans/{emp['id']}/{days[2]}", json={"travel_mode": "two_wheeler"}, headers=h(toks["sup"]))
    assert r.status_code == 200, r.text
    titles = " | ".join(f"{n.get('title','')} {n.get('body','')}" for n in c().get("/notifications", headers=h(toks["emp"])).json()["items"])
    assert "Plan approved by" in titles, titles
    assert "Changes requested by" in titles and "tscheck reorder" in titles, titles
    assert "Plan updated by" in titles, titles
