"""JRN-205..210: alert rules raise / auto-resolve / acknowledge (throwaway company, shortened thresholds)."""
import time
from conftest import c, h, SITE, today_ist, audit_items
from p7_helpers import p7_company, checkin, run_job, alerts, customer_meeting, hm_off


def by_label(items, prefix):
    return [a for a in items if a["label"].startswith(prefix)]


def test_alert_rules_raise_resolve_ack():
    ctx = p7_company("alerts")
    sa, sup, emp = ctx["sa"], ctx["sup"], ctx["emp"]
    assert hm_off(-40) and hm_off(10), "too close to midnight for this test"
    # missed check-in
    run_job(ctx, "alerts")
    mci = by_label(alerts(sup), "Missed check-in")
    assert len(mci) == 1 and mci[0]["status"] == "open", alerts(sup)
    checkin(ctx)
    run_job(ctx, "alerts")
    assert [a for a in alerts(sup) if a["id"] == mci[0]["id"]][0]["status"] == "resolved"
    # Fixed meeting, no arrival: 35 min late → alert; 15 min late (< tolerance 20) → none
    c35, m35 = customer_meeting(ctx, hm_off(-35), timing="fixed")
    c15, m15 = customer_meeting(ctx, hm_off(-15), timing="fixed")
    # Flexible meeting started 25 min ago, arrival now → late by ~25
    cfx, mfx = customer_meeting(ctx, hm_off(-25), timing="flexible")
    r = c().post(f"/meetings/{mfx['id']}/arrive", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10}, headers=h(emp))
    assert r.status_code == 200, r.text
    r = c().post(f"/meetings/{mfx['id']}/depart", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10}, headers=h(emp))
    assert r.status_code == 200, r.text
    # overdue follow-up due in 1 minute
    r = c().post("/follow-ups", json={"customer_id": c15["id"], "date": today_ist(), "time": hm_off(1), "remarks": "tscheck fu",
                                      "responsible_id": ctx["emp_u"]["id"]}, headers=h(sa))
    assert r.status_code in (200, 201), r.text
    run_job(ctx, "alerts")
    items = alerts(sup)
    late = by_label(items, "Late arrival:")
    assert any(a["label"].startswith(f"Late arrival: {c35['name']} by ") for a in late), [a["label"] for a in items]
    assert not any(c15["name"] in a["label"] for a in late), "late tolerance 20 min not applied"
    assert any(a["label"].startswith(f"Late arrival: {cfx['name']} by 2") for a in late), [a["label"] for a in late]
    time.sleep(125)  # report threshold 1 min + follow-up due
    run_job(ctx, "alerts")
    items = alerts(sup)
    rep = [a for a in items if a["label"] == f"Incomplete meeting report: {cfx['name']}"]
    assert rep and rep[0]["status"] == "open", [a["label"] for a in items]
    fu = [a for a in items if a["label"] == f"Overdue follow-up: {c15['name']}"]
    assert fu, [a["label"] for a in items]
    # submit report → auto-resolve
    r = c().post(f"/meetings/{mfx['id']}/report", json={"notes": "tscheck notes", "outcome": "interested", "work_completed": "w", "requirements": "q"},
                 headers=h(emp))
    assert r.status_code == 200, r.text
    st = c().get(f"/alerts/{rep[0]['id']}", headers=h(sup)).json()
    assert (st.get("alert", st))["status"] == "resolved", st
    # manager acknowledge with note → Acknowledged + audit
    r = c().post(f"/alerts/{fu[0]['id']}/acknowledge", json={"note": "tscheck calling customer"}, headers=h(sup))
    assert r.status_code == 200, r.text
    st = c().get(f"/alerts/{fu[0]['id']}", headers=h(sup)).json()
    st = st.get("alert", st)
    assert st["status"] == "acknowledged" and st["acknowledged"]["note"] == "tscheck calling customer", st
    assert any("acknowledged" in (a.get("action") or "") for a in audit_items(sa)), "no audit entry for acknowledge"
    # field employee cannot acknowledge
    assert c().post(f"/alerts/{fu[0]['id']}/acknowledge", json={"note": "x"}, headers=h(emp)).status_code in (403, 404)
