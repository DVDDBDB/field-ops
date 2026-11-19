"""JRN-218..220 / Q-52: Needs attention ranked, scoped, Remind sends in-app + push and is audited."""
from conftest import c, h, audit_items, login, SNEHA_EMAIL, ARJUN_EMAIL
from p7_helpers import p7_company, run_job, wait_until, customer_meeting, hm_off


def test_needs_attention_remind_and_scope():
    ctx = p7_company("na")
    sa, sup, eid = ctx["sa"], ctx["sup"], ctx["emp_u"]["id"]
    c().post("/admin/test/push-mode", json={"mode": "capture"}, headers=h(sa))
    try:
        assert c().post("/push/tokens", json={"token": "ExponentPushToken[tscheck-na]", "platform": "android"}, headers=h(ctx["emp"])).status_code == 200
        cust, m = customer_meeting(ctx, hm_off(-30))  # delayed visit + unproductive schedule
        r = c().get("/assistant/needs-attention", headers=h(sup), timeout=90)
        assert r.status_code == 200, r.text
        items = r.json()["items"]
        assert items and all(i["employee"]["id"] == eid for i in items), items
        urg = [i["urgency"] for i in items]
        assert urg == sorted(urg, reverse=True), "not ranked"
        assert any(i["title"] == f"Delayed visit: {cust['name']}" for i in items), [i["title"] for i in items]
        assert all(i.get("line") and "open" in i["actions"] and "remind" in i["actions"] for i in items), items[0]
        assert c().get("/assistant/needs-attention", headers=h(ctx["emp"])).status_code == 403
        r = c().post("/assistant/remind", json={"employee_id": eid, "item_id": items[0]["id"]}, headers=h(sup))
        assert r.status_code == 200, r.text
        nudges = wait_until(lambda: [n for n in c().get("/notifications", headers=h(ctx["emp"])).json()["items"] if n["kind"] == "nudge"])
        assert nudges, "no in-app nudge"
        push = wait_until(lambda: [i for i in c().get("/admin/test/push-outbox", params={"user_id": eid}, headers=h(sa)).json()["items"]
                                   if i["data"].get("notification_id") == nudges[0]["id"]])
        assert push, "no push for nudge"
        assert any("remind" in (a.get("action") or "").lower() or "nudge" in (a.get("action") or "").lower() for a in audit_items(sa)), \
            [a.get("action") for a in audit_items(sa)][:10]
    finally:
        c().post("/admin/test/push-mode", json={"mode": "expo"}, headers=h(sa))
    # demo North supervisor sees only own team (read-only)
    at = login(ARJUN_EMAIL)
    team = {u["id"] for u in c().get("/users", headers=h(at)).json()["items"]}
    r = c().get("/assistant/needs-attention", headers=h(at), timeout=90)
    assert r.status_code == 200
    assert all(i["employee"]["id"] in team for i in r.json()["items"])
