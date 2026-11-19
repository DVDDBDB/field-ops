"""JRN-221/222 / Q-54: predictive alerts — unavailable without key; fake-routes (test-only) raises Likely late, no repeat; toggle off."""
from conftest import c, h, SITE
from p7_helpers import p7_company, checkin, run_job, alerts, customer_meeting, hm_off
from conftest import p3_customer, p3_meeting

FAR = (SITE[0] + 0.18, SITE[1])  # ~20 km north


def likely(tok):
    return [a for a in alerts(tok) if a["type"] == "likely_late"]


def test_predictive_fake_routes():
    ctx = p7_company("pred")
    sa, sup, eid = ctx["sa"], ctx["sup"], ctx["emp_u"]["id"]
    assert hm_off(60), "too close to midnight"
    checkin(ctx)
    cust = p3_customer(sa, "p7pred", emp_id=eid, sup_id=ctx["sup_u"]["id"], lat=FAR[0], lng=FAR[1])
    r = p3_meeting(sa, cust, emp_id=eid, start=hm_off(20), timing="fixed", confirm_overlap=True)
    assert r.status_code == 201, r.text
    # no key, no fake routes → unavailable, no predictive alerts
    p = c().get(f"/plans/{eid}/today/prediction", headers=h(sup)).json()
    assert p.get("available") is False and p.get("message") == "Prediction unavailable", p
    run_job(ctx, "predictive")
    assert likely(sup) == []
    assert c().post("/admin/test/fake-routes", json={"enabled": True, "kmh": 20}, headers=h(sa)).status_code == 200
    try:
        run_job(ctx, "predictive")
        la = likely(sup)
        assert len(la) == 1 and la[0]["label"].startswith(f"Likely late for {cust['name']} by ~"), [a["label"] for a in alerts(sup)]
        p = c().get(f"/plans/{eid}/today/prediction", headers=h(sup)).json()
        assert p["available"] is True and p["stops"][0]["late_min"] > 20, p
        run_job(ctx, "predictive")
        run_job(ctx, "predictive")
        assert len(likely(sup)) == 1 and likely(sup)[0]["label"] == la[0]["label"], "repeated without ETA worsening"
        n = [x for x in c().get("/notifications", headers=h(ctx["emp"])).json()["items"] if x["title"].startswith("Likely late")]
        assert len(n) <= 1, n
        # predictive toggle off hides feature
        st = c().get("/tracking/settings", headers=h(sa)).json()
        feats = {**(st.get("ai_features") or {}), "predictive": False}
        assert c().put("/tracking/settings", json={"ai_features": feats}, headers=h(sa)).status_code == 200
        p = c().get(f"/plans/{eid}/today/prediction", headers=h(sup))
        assert p.status_code in (200, 403, 404)
        assert not p.json().get("available"), p.text
    finally:
        c().post("/admin/test/fake-routes", json={"enabled": False}, headers=h(sa))
