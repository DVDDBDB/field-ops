"""JRN-245..251, Q-61: holidays, leave, breaks (throwaway company)."""
import datetime as dt
import time
from conftest import c, h, today_ist, future_date
from p8_helpers import p8_company, meeting, run_job, alerts


def _fmt(d):
    return dt.date.fromisoformat(d).strftime("%d %b")


def _bal(ctx, key):
    j = c().get("/leave/balances", headers=h(ctx["emp"])).json()
    return [i for i in j["items"] if (i.get("key") or i.get("type_key")) == key or i.get("name", "").lower() == key][0]


def test_holiday_suppresses_missed_checkin_and_carry_forward_skips():
    ctx = p8_company("hol", missed_checkin_min=1)
    r = c().post("/holidays", json={"name": "tscheck today hol", "date": today_ist(), "branch_ids": []}, headers=h(ctx["sa"]))
    assert r.status_code == 201, r.text
    r = c().post("/holidays", json={"name": "tscheck tmrw hol", "date": future_date(1), "branch_ids": []}, headers=h(ctx["sa"]))
    assert r.status_code == 201, r.text
    run_job(ctx, "alerts")
    assert not [a for a in alerts(ctx["sup"]) if a["label"].startswith("Missed check-in")], [a["label"] for a in alerts(ctx["sup"])]
    _, m = meeting(ctx, date=today_ist(), start="10:00")
    r = c().post("/admin/end-of-day", json={"date": "today"}, headers=h(ctx["sa"]))
    assert r.status_code == 200, r.text
    assert r.json()["next_working_day"] == future_date(2), r.text
    j = c().get("/meetings", params={"employee": ctx["emp_u"]["id"], "from": future_date(1), "to": future_date(2)}, headers=h(ctx["sa"])).json()
    dates = [x["date"] for x in j["items"]]
    assert future_date(2) in dates and future_date(1) not in dates, dates


def test_leave_apply_validations_approve_reject():
    ctx = p8_company("leave")
    d1, d2 = future_date(20), future_date(21)
    _, m = meeting(ctx, date=d1)
    before = _bal(ctx, "casual")
    r = c().post("/leave", json={"type_key": "casual", "from_date": d1, "to_date": d2, "reason": "tscheck"}, headers=h(ctx["emp"]))
    assert r.status_code == 201 and r.json()["status"] == "pending", r.text
    lid = r.json()["id"]
    ap = c().get("/approvals", headers=h(ctx["sup"])).json()
    assert any(x["id"] == lid for x in ap["leave"]) and ap["counts"]["leave"] >= 1, ap["counts"]
    nt = c().get("/notifications", headers=h(ctx["sup"])).json()["items"]
    assert any("leave" in (n.get("title", "") + n.get("body", "")).lower() for n in nt), [n.get("title") for n in nt][:5]
    r = c().post("/leave", json={"type_key": "sick", "from_date": d2, "to_date": d2}, headers=h(ctx["emp"]))
    assert r.status_code == 400 and r.json()["detail"].startswith(f"Overlaps your leave on {_fmt(d2)}"), r.text
    r = c().post("/leave", json={"type_key": "casual", "from_date": future_date(30), "to_date": future_date(45)}, headers=h(ctx["emp"]))
    assert r.status_code == 400 and r.json()["detail"].startswith("Only ") and "Casual days left" in r.json()["detail"], r.text
    r = c().post(f"/leave/{lid}/decide", json={"decision": "approve", "comment": ""}, headers=h(ctx["sup"]))
    assert r.status_code == 200, r.text
    after = _bal(ctx, "casual")
    assert str(after) != str(before), (before, after)
    nt = c().get("/notifications", headers=h(ctx["emp"])).json()["items"]
    assert any("leave" in (n.get("title", "") + n.get("body", "")).lower() for n in nt), [n.get("title") for n in nt][:5]
    mm = c().get(f"/meetings/{m['id']}", headers=h(ctx["sa"])).json()
    assert "Employee on leave — reassign" in str(mm), mm
    # half-day reject keeps balance
    hd = future_date(25)
    r = c().post("/leave", json={"type_key": "casual", "from_date": hd, "to_date": hd, "half_day": "first"}, headers=h(ctx["emp"]))
    assert r.status_code == 201 and r.json()["days"] == 0.5, r.text
    r = c().post(f"/leave/{r.json()['id']}/decide", json={"decision": "reject", "comment": "tscheck no"}, headers=h(ctx["sup"]))
    assert r.status_code == 200, r.text
    assert str(_bal(ctx, "casual")) == str(after)
    # new leave type
    r = c().post("/leave-types", json={"name": "tscheck Comp off", "quota": 3, "active": True}, headers=h(ctx["sa"]))
    assert r.status_code == 201, r.text
    j = c().get("/leave/balances", headers=h(ctx["emp"])).json()
    assert any("tscheck Comp off" in str(i) for i in j["items"]), j


def test_long_break_alert_and_hours():
    ctx = p8_company("brk", max_break_min=5)
    r = c().post("/attendance/check-in", json={"lat": 19.0866, "lng": 72.889, "accuracy": 10, "is_mock": False}, headers=h(ctx["emp"]))
    assert r.status_code in (200, 201), r.text
    r = c().post("/attendance/break/start", json={"kind": "Lunch"}, headers=h(ctx["emp"]))
    assert r.status_code in (200, 201), r.text
    time.sleep(305)
    run_job(ctx, "alerts")
    labels = [a["label"] for a in alerts(ctx["sup"])]
    assert any(l.startswith("Long break:") and " min" in l for l in labels), labels
    assert not any(l.lower().startswith("inactive") for l in labels), labels
    r = c().post("/attendance/break/end", json={}, headers=h(ctx["emp"]))
    assert r.status_code == 200, r.text
    b = c().get("/attendance/break", headers=h(ctx["emp"])).json()
    assert b["on_break"] is False and b["break_minutes"] >= 1, b
