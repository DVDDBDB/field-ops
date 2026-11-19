"""JRN-227..230: customer insights summary + next actions, apply once (audited), no-history message."""
from conftest import c, h, SITE, audit_items, p3_customer
from p7_helpers import p7_company, checkin, customer_meeting, hm_off


def test_customer_insights_apply_once():
    ctx = p7_company("ins")
    sa, sup, emp = ctx["sa"], ctx["sup"], ctx["emp"]
    checkin(ctx)
    cust, m = customer_meeting(ctx, hm_off(-5))
    for step in ("arrive", "depart"):
        assert c().post(f"/meetings/{m['id']}/{step}", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10}, headers=h(emp)).status_code == 200
    r = c().post(f"/meetings/{m['id']}/report", json={"notes": "tscheck customer wants a quote for 40 units, budget approval next week",
                                                       "outcome": "interested", "work_completed": "demo done", "requirements": "quote for 40 units"}, headers=h(emp))
    assert r.status_code == 200, r.text
    r = c().get(f"/customers/{cust['id']}/insights", headers=h(sup), timeout=90)
    assert r.status_code == 200, r.text
    j = r.json()
    print("INSIGHTS", str(j)[:800])
    assert j.get("summary"), j
    acts = j.get("actions") or []
    assert 1 <= len(acts) <= 3, acts
    r = c().post(f"/customers/{cust['id']}/insights/refresh", headers=h(sup), timeout=90)
    assert r.status_code == 200, r.text
    acts = r.json()["actions"]
    fu = next((a for a in acts if "follow" in (a.get("kind") or a.get("type") or a.get("label") or "").lower()), acts[0])
    r1 = c().post(f"/customers/{cust['id']}/insights/actions/{fu['id']}/apply", json={}, headers=h(sup))
    assert r1.status_code in (200, 201), r1.text
    r2 = c().post(f"/customers/{cust['id']}/insights/actions/{fu['id']}/apply", json={}, headers=h(sup))
    assert r2.status_code in (400, 409), r2.text
    assert any(a.get("summary", "").startswith("AI customer action applied") or "ai customer action" in str(a).lower() for a in audit_items(sa)), \
        [a.get("action") for a in audit_items(sa)][:8]
    # no history
    bare = p3_customer(sa, "p7ins-bare", emp_id=ctx["emp_u"]["id"], sup_id=ctx["sup_u"]["id"])
    r = c().get(f"/customers/{bare['id']}/insights", headers=h(sup), timeout=60)
    assert r.status_code == 200 and "Not enough history for insights yet" in r.text, r.text
