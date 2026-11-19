"""Phase 4: recurring meetings, carry-forward (isolated tscheck company), pending tasks."""
import datetime as dt
from conftest import c, h, login, register, create_user, new_emp, p3_customer, p3_meeting, future_date, today_ist, SNEHA_ID, WIDE

SNEHA = "sneha.patil@acme-demo.in"


def _meetings(tok, emp_id, f, t):
    r = c().get("/meetings", params={"employee": emp_id, "from": f, "to": t}, headers=h(tok))
    assert r.status_code == 200, r.text
    return r.json()["items"]


def test_weekly_recurrence_and_edit_scopes():
    emp, et = new_emp("p4rec", SNEHA_ID)
    st = login(SNEHA)
    cust = p3_customer(st, "p4rec", emp_id=emp["id"], sup_id=SNEHA_ID)
    base = dt.date.fromisoformat(today_ist()) + dt.timedelta(days=7)
    start = base - dt.timedelta(days=base.weekday())  # a Monday >= 1 week out
    until = start + dt.timedelta(days=27)
    r = p3_meeting(st, cust, emp_id=emp["id"], date=start.isoformat(), start="11:00",
                   repeat={"freq": "weekly", "weekdays": [0, 3], "until": until.isoformat()})
    assert r.status_code in (200, 201), r.text
    items = sorted(_meetings(st, emp["id"], start.isoformat(), (until + dt.timedelta(days=21)).isoformat()), key=lambda m: m["date"])
    items = [m for m in items if m["customer"]["id"] == cust["id"]]
    dates = [dt.date.fromisoformat(m["date"]) for m in items]
    assert len(dates) == 8, dates
    assert all(d.weekday() in (0, 3) and start <= d <= until for d in dates)
    # this only
    r = c().patch(f"/meetings/{items[1]['id']}", json={"purpose": "tscheck only-one", "scope": "this"}, headers=h(st))
    assert r.status_code == 200, r.text
    # this and future from 5th
    r = c().patch(f"/meetings/{items[4]['id']}", json={"purpose": "tscheck future", "scope": "future"}, headers=h(st))
    assert r.status_code == 200, r.text
    after = {m["id"]: m["purpose"] for m in _meetings(st, emp["id"], start.isoformat(), until.isoformat())}
    purposes = [after[m["id"]] for m in items]
    assert purposes[1] == "tscheck only-one"
    assert purposes[0] == purposes[2] == purposes[3] == "tscheck visit"
    assert purposes[4:] == ["tscheck future"] * 4, purposes


def _iso_company():
    reg = register("p4cf")
    sa = reg["token"]
    sup = create_user(sa, "p4cf", "supervisor")["user"]
    e = create_user(sa, "p4cf", "field_employee", manager_id=sup["id"])
    assert c().put("/tracking/settings", json=WIDE, headers=h(sa)).status_code == 200
    return sa, e["user"]


def test_carry_forward_flexible_and_fixed_and_toggle():
    sa, emp = _iso_company()
    d = today_ist()
    cust = p3_customer(sa, "p4cf", emp_id=emp["id"])
    flex = p3_meeting(sa, cust, emp_id=emp["id"], date=d, start="23:30", timing="flexible")
    fixed = p3_meeting(sa, cust, emp_id=emp["id"], date=d, start="23:40", dur=10, timing="fixed", confirm_overlap=True)
    assert flex.status_code in (200, 201), flex.text
    assert fixed.status_code in (200, 201), fixed.text
    r = c().post("/admin/end-of-day", json={"date": d}, headers=h(sa))
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["carried_forward"] == 1 and res["needs_rescheduling"] == 1, res
    nxt = res["next_working_day"]
    p = c().get(f"/plans/{emp['id']}/{nxt}", headers=h(sa)).json()
    label = "Carried forward from " + dt.date.fromisoformat(d).strftime("%d %b")
    assert label in str(p["stops"]), [s["meeting"].get("carried_from_label") for s in p["stops"]]
    assert fixed.json()["id"] in str(p["needs_rescheduling"])
    # toggle off -> nothing carried
    assert c().put("/tracking/settings", json={"auto_carry_forward": False}, headers=h(sa)).status_code == 200
    d2 = nxt
    p3_meeting(sa, cust, emp_id=emp["id"], date=d2, start="15:00", timing="flexible")
    res2 = c().post("/admin/end-of-day", json={"date": d2}, headers=h(sa)).json()
    assert res2["carried_forward"] == 0, res2


def test_pending_follow_up_add_as_visit():
    emp, et = new_emp("p4pend", SNEHA_ID)
    st = login(SNEHA)
    cust = p3_customer(st, "p4pend", emp_id=emp["id"], sup_id=SNEHA_ID)
    r = c().post("/follow-ups", json={"customer_id": cust["id"], "date": future_date(2), "time": "11:00",
                                      "remarks": "tscheck pending", "responsible_id": emp["id"]}, headers=h(st))
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    d = future_date(5)
    p = c().get(f"/plans/{emp['id']}/{d}", headers=h(et)).json()
    assert fid in [x["id"] for x in p["pending_tasks"]]
    r = c().post(f"/plans/{emp['id']}/{d}/pending/{fid}/add", headers=h(et))
    assert r.status_code == 200, r.text
    p = r.json()
    assert cust["id"] in [s["meeting"]["customer"]["id"] for s in p["stops"]]
    assert fid not in [x["id"] for x in p["pending_tasks"]]


def test_approval_toggle_off_removes_submit_step():
    sa, emp = _iso_company()
    d = future_date(3)
    assert c().get(f"/plans/{emp['id']}/{d}", headers=h(sa)).json()["approval_required"] is True
    assert c().put("/tracking/settings", json={"plans_require_approval": False}, headers=h(sa)).status_code == 200
    assert c().get(f"/plans/{emp['id']}/{d}", headers=h(sa)).json()["approval_required"] is False
