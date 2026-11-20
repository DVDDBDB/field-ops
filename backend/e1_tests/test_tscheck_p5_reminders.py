from conftest import *
import datetime as _d


def _fu(et, cu, date, time, **kw):
    r = c().post("/follow-ups", json={"customer_id": cu["id"], "date": date, "time": time, "remarks": f"tscheck-rem-{uid()}", **kw}, headers=h(et))
    assert r.status_code == 201, r.text
    return r.json()


def test_reminders_once_each():
    sup, st = fixture_sup("p5remsup")  # own supervisor: no shared demo session
    u, et = p5_emp("p5rem", SITE, sup_id=sup["id"])
    cu = p3_customer(admin_tok(), "p5rem", u["id"], sup["id"])
    put_settings({"follow_up_reminder_min": 5})
    try:
        over = _fu(et, cu, today_ist(), hm(2))
        import time; time.sleep(125)
        due = _fu(et, cu, today_ist(), hm(3))
        m = p3_meeting(st, cu, u["id"], start=hm(20), confirm_overlap=True).json()
        at = admin_tok()
        r1 = c().post("/admin/test/run-reminders", headers=h(at)).json()
        r2 = c().post("/admin/test/run-reminders", headers=h(at)).json()
        print("RUNS", r1, r2)
        assert r1["sent"] >= 1 and r2["sent"] == 0  # background job may have sent some already
    finally:
        put_settings({"follow_up_reminder_min": 30})
    items = notifs(et)["items"]
    def hits(i):
        return [n["title"] for n in items if (n.get("link") or {}).get("id") == i]
    print(hits(due["id"]), hits(over["id"]), hits(m["id"]))
    assert hits(due["id"]) == [f"Follow-up due at {due['time']}: {cu['name']}"]
    assert [t for t in hits(over["id"]) if "overdue" in t] == [f"Follow-up overdue: {cu['name']}"]
    assert [t for t in hits(m["id"]) if t.startswith("Next visit")] == [f"Next visit at {m['start_time']}: {cu['name']}"]


def test_weekly_followup_next_occurrence():
    sup, _st = fixture_sup("p5weeklysup")
    u, et = p5_emp("p5weekly", SITE, sup_id=sup["id"])
    cu = p3_customer(admin_tok(), "p5weekly", u["id"], sup["id"])
    d = future_date(2)
    f = _fu(et, cu, d, "11:00", repeat={"freq": "weekly"})
    assert c().patch(f"/follow-ups/{f['id']}", json={"status": "done"}, headers=h(et)).status_code == 200
    c().patch(f"/follow-ups/{f['id']}", json={"status": "done"}, headers=h(et))
    nxt = [x for x in c().get("/follow-ups", headers=h(et)).json()["items"] if x.get("customer", {}).get("id", x.get("customer_id")) == cu["id"] and x["id"] != f["id"]]
    exp = (_d.date.fromisoformat(d) + _d.timedelta(days=7)).isoformat()
    assert len(nxt) == 1 and nxt[0]["date"] == exp and nxt[0]["status"] == "open", nxt
