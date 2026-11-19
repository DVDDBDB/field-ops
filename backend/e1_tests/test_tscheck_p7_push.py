"""JRN-200..203 / Q-49: push tokens, channels, preferences, unsubscribe."""
import sys, os
from conftest import create_user, c, h, SITE, future_date, p3_customer, p3_meeting
from p7_helpers import p7_company, wait_until, hm_off
from conftest import today_ist


def outbox(ctx):
    r = c().get("/admin/test/push-outbox", params={"user_id": ctx["emp_u"]["id"]}, headers=h(ctx["sa"]))
    assert r.status_code == 200, r.text
    return r.json()


def test_push_tokens_fanout_prefs_unsubscribe():
    ctx = p7_company("push")
    sa, emp, eid = ctx["sa"], ctx["emp"], ctx["emp_u"]["id"]
    assert c().post("/admin/test/push-mode", json={"mode": "capture"}, headers=h(sa)).status_code == 200
    try:
        good, dead = "ExponentPushToken[tscheck-good]", "ExponentPushToken[tscheck-invalid]"
        for t in (good, dead):
            r = c().post("/push/tokens", json={"token": t, "platform": "android"}, headers=h(emp))
            assert r.status_code == 200, r.text
        # meeting assignment → in-app + push with title + deep link
        cust = p3_customer(sa, "p7push", emp_id=eid, sup_id=ctx["sup_u"]["id"])
        other = create_user(sa, "p7push", "field_employee", manager_id=ctx["sup_u"]["id"])["user"]["id"]
        r = p3_meeting(sa, cust, emp_id=other, date=future_date(3), start="11:00")
        assert r.status_code == 201, r.text
        mid = r.json().get("meeting", r.json())["id"]
        r = c().post(f"/meetings/{mid}/assign", json={"employee_id": eid, "assign_anyway": True}, headers=h(ctx["sup"]))
        assert r.status_code == 200, r.text
        notes = wait_until(lambda: [n for n in c().get("/notifications", headers=h(emp)).json()["items"] if (n.get("link") or {}).get("id") == mid])
        assert notes, "in-app notification for assignment missing"
        nid = notes[0]["id"]
        items = wait_until(lambda: [i for i in outbox(ctx)["items"] if i["data"].get("notification_id") == nid and len(outbox(ctx)["items"]) and True])
        push = [i for i in outbox(ctx)["items"] if i["data"].get("notification_id") == nid]
        assert {p["to"] for p in push} == {good, dead}, push
        assert all(p["title"] for p in push) and push[0]["data"].get("url"), push[0]
        assert len(push) == 2, "duplicate push per token"
        # dead token dropped, in-app kept
        toks = wait_until(lambda: dead not in (outbox(ctx)["tokens"] or []) and outbox(ctx)["tokens"])
        assert good in toks and dead not in toks, toks
        d = c().get(f"/admin/test/deliveries/{nid}", headers=h(sa)).json()["items"]
        chans = [x["channel"] for x in d]
        assert len(chans) == len(set(chans)), f"duplicate deliveries {d}"
        # prefs: follow-ups push off, email on → next reminder in-app + email only
        r = c().put("/me/notification-prefs", json={"categories": {"follow_ups": {"push": False, "email": True}}}, headers=h(emp))
        assert r.status_code == 200, r.text
        fu = next(x for x in r.json()["categories"] if x["key"] == "follow_ups")
        assert fu["push"] is False and fu["email"] is True
        assert c().put("/me/notification-prefs", json={"categories": {"follow_ups": {"in_app": False}}}, headers=h(emp)).status_code == 400
        r = c().post("/follow-ups", json={"customer_id": cust["id"], "date": today_ist(), "time": hm_off(5), "remarks": "tscheck fu",
                                          "responsible_id": eid}, headers=h(sa))
        assert r.status_code in (200, 201), r.text
        fid = r.json().get("follow_up", r.json())["id"]
        assert c().post("/admin/test/run-reminders", headers=h(sa)).status_code == 200
        fn = wait_until(lambda: [n for n in c().get("/notifications", headers=h(emp)).json()["items"] if (n.get("link") or {}).get("id") == fid])
        assert fn, "follow-up reminder not created"
        d = wait_until(lambda: (lambda it: it if any(x["channel"] == "email" and x["status"] != "pending" for x in it) else None)(
            c().get(f"/admin/test/deliveries/{fn[0]['id']}", headers=h(sa)).json()["items"]))
        assert d, "no email delivery for follow-up reminder"
        by = {x["channel"]: x["status"] for x in d}
        assert by.get("email") in ("sent", "suppressed_demo_address"), d
        assert by.get("push") in (None, "skipped", "muted", "off", "disabled"), f"push should not be sent: {d}"
        assert not [i for i in outbox(ctx)["items"] if i["data"].get("notification_id") == fn[0]["id"]], "push sent despite pref off"
        # unsubscribe link (HMAC token generated in-process) turns that category's email off
        sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
        from dotenv import load_dotenv
        load_dotenv(os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env"))
        from services import channels
        r = c().get("/email/unsubscribe", params={"t": channels.unsubscribe_token(eid, "follow_ups")})
        assert r.status_code == 200, r.text
        p = c().get("/me/notification-prefs", headers=h(emp)).json()
        assert next(x for x in p["categories"] if x["key"] == "follow_ups")["email"] is False
        # logout removes token
        assert c().post("/auth/logout", headers=h(emp)).status_code == 200
        assert good not in (outbox(ctx)["tokens"] or [])
    finally:
        c().post("/admin/test/push-mode", json={"mode": "expo"}, headers=h(sa))
