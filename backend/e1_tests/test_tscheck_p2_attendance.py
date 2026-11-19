from conftest import *


def test_checkin_low_accuracy_no_duplicate_checkout():
    u, et = new_emp("att", SNEHA_ID)
    body = {"lat": 19.1197, "lng": 72.8468, "accuracy": 250, "is_mock": False}
    r1 = c().post("/attendance/check-in", json=body, headers=h(et)); assert r1.status_code in (200, 201), r1.text
    print(r1.json())
    assert "Low accuracy (±250 m)" in r1.text or "low_accuracy" in r1.text
    r2 = c().post("/attendance/check-in", json=body, headers=h(et)); assert r2.status_code in (200, 201)
    assert r2.json().get("already_checked_in") is True
    sup = login("sneha.patil@acme-demo.in")
    today = c().get("/attendance/today", headers=h(sup)).json()
    assert u["id"] in str(today) and "Checked in" in str(today), str(today)[:400]
    r = c().post("/attendance/check-out", json={"lat": 19.12, "lng": 72.85, "accuracy": 15, "is_mock": False}, headers=h(et))
    assert r.status_code == 200, r.text
    print("checkout", r.text[:400])
    today = c().get("/attendance/today", headers=h(sup)).text
    assert "Checked out" in today


def test_settings_defaults_and_outside_hours():
    t = admin_tok()
    s = c().get("/tracking/settings", headers=h(t)).json()
    d = s["defaults"]
    assert d["interval_s"] == 60 and d["start"] == "09:00" and d["end"] == "19:00" and d["working_days"] == [0, 1, 2, 3, 4, 5]
    u, et = new_emp("hours", SNEHA_ID, checkin=(19.12, 72.85))
    import datetime as dt
    now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)
    # window that excludes now
    st = (now + dt.timedelta(hours=2)).strftime("%H:%M"); en = (now + dt.timedelta(hours=3)).strftime("%H:%M")
    if st > en:
        st, en = "00:00", "00:01"
    try:
        put_settings({"working_days": [0, 1, 2, 3, 4, 5, 6], "start": st, "end": en, "interval_s": 30})
        assert c().get("/tracking/settings", headers=h(t)).json()["interval_s"] == 30
        res = post_points(et, [pt(19.121, 72.851)])
        assert res["accepted"] == 0 and res["rejected"][0]["reason"] == "outside_working_hours", res
        u2, et2 = new_emp("hours2", SNEHA_ID)
        r = c().post("/attendance/check-in", json={"lat": 19.12, "lng": 72.85, "accuracy": 15, "is_mock": False}, headers=h(et2))
        assert r.status_code == 400 and "Tracking paused: outside working hours" in r.text, r.text
    finally:
        put_settings({**WIDE, "interval_s": 60})
