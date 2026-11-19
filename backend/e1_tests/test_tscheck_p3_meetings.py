from conftest import *
import datetime as _dt

SNEHA = "sneha.patil@acme-demo.in"


def now_hm(off_min=0):
    t = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=5, minutes=30 + off_min)
    return t.strftime("%H:%M")


def test_schedule_overlap_scope_views_cancel():
    u, et = new_emp("p3meet", SNEHA_ID)
    st = login(SNEHA)
    cu = p3_customer(admin_tok(), "p3meet", u["id"], SNEHA_ID)
    d = future_date(6)
    r = p3_meeting(st, cu, u["id"], date=d, start="10:00", dur=60, timing="fixed", priority="high")
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["status_label"] == "Planned" and m["priority_label"] == "High" and m["site"]["lat"] == 19.0866
    r = p3_meeting(st, cu, u["id"], date=d, start="10:30", dur=30, timing="fixed")
    assert r.status_code == 409 or r.status_code == 400, r.text
    assert f"Overlaps with {cu['name']} at 10:00" in r.text, r.text
    r = p3_meeting(st, cu, u["id"], date=d, start="10:30", dur=30, timing="fixed", confirm_overlap=True)
    assert r.status_code == 201, r.text
    m2 = r.json()
    # employee scheduling for another employee -> 403
    u2, et2 = new_emp("p3meet2", SNEHA_ID)
    r = p3_meeting(et, cu, u2["id"], date=d, start="15:00")
    assert r.status_code == 403, r.text
    # list view
    lst = c().get(f"/meetings?employee={u['id']}&from={d}&to={d}", headers=h(st)).json()
    ids = [i["id"] for i in lst["items"]]
    assert m["id"] in ids and m2["id"] in ids
    # cancel with reason
    r = c().post(f"/meetings/{m2['id']}/cancel", json={"reason": "tscheck customer unavailable"}, headers=h(st))
    assert r.status_code == 200, r.text
    j = c().get(f"/meetings/{m2['id']}", headers=h(st)).json()
    assert j["status_label"] == "Cancelled" and "tscheck customer unavailable" in str(j["history"]), j["history"]


def test_arrival_gps_rules_and_depart_pending():
    u, et = new_emp("p3arr", SNEHA_ID)
    st = login(SNEHA)
    cu = p3_customer(admin_tok(), "p3arr", u["id"], SNEHA_ID)
    m = p3_meeting(st, cu, u["id"], start=now_hm(-5), dur=60).json()
    r = c().post(f"/meetings/{m['id']}/arrive", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10}, headers=h(et))
    assert r.status_code == 400 and "Check in for the day first" in r.text, r.text
    assert c().post("/attendance/check-in", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10, "is_mock": False}, headers=h(et)).status_code in (200, 201)
    far = (SITE[0] + 0.0072, SITE[1])  # ~800 m north
    r = c().post(f"/meetings/{m['id']}/arrive", json={"lat": far[0], "lng": far[1], "accuracy": 10}, headers=h(et))
    assert r.status_code == 400 and "m from the site. Move closer to check in." in r.text, r.text
    print(r.text)
    r = c().post(f"/meetings/{m['id']}/arrive", json={"lat": far[0], "lng": far[1], "accuracy": 10, "reason": "tscheck gate closed"}, headers=h(et))
    assert r.status_code == 200, r.text
    j = c().get(f"/meetings/{m['id']}", headers=h(st)).json()
    assert j["status_label"] == "In progress" and "Outside site radius (" in str(j), str(j)[:800]
    # report pending after depart
    r = c().post(f"/meetings/{m['id']}/depart", json={"lat": far[0], "lng": far[1], "accuracy": 10}, headers=h(et))
    assert r.status_code == 200, r.text
    j = c().get(f"/meetings/{m['id']}", headers=h(st)).json()
    assert j["status_label"] == "Report pending" and j["time_on_site_label"], j
    # inside radius -> no flag
    m2 = p3_meeting(st, cu, u["id"], start=now_hm(-5), dur=60, confirm_overlap=True).json()
    r = c().post(f"/meetings/{m2['id']}/arrive", json={"lat": SITE[0] + 0.0005, "lng": SITE[1], "accuracy": 10}, headers=h(et))
    assert r.status_code == 200, r.text
    j = c().get(f"/meetings/{m2['id']}", headers=h(st)).json()
    assert j["status_label"] == "In progress" and "Outside site radius" not in str(j)


def test_report_rules_files_followups():
    u, et = new_emp("p3rep", SNEHA_ID, checkin=SITE)
    st = login(SNEHA)
    cu = p3_customer(admin_tok(), "p3rep", u["id"], SNEHA_ID)
    m = p3_meeting(st, cu, u["id"], start=now_hm(-5), dur=60).json()
    r = c().post(f"/meetings/{m['id']}/report", json={"notes": "x", "outcome": "interested"}, headers=h(et))
    assert r.status_code == 400 and "Mark arrival before submitting a report" in r.text, r.text
    assert c().post(f"/meetings/{m['id']}/arrive", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10}, headers=h(et)).status_code == 200
    r = c().post(f"/meetings/{m['id']}/report", json={"notes": "", "outcome": None}, headers=h(et))
    assert r.status_code == 400 and "Add notes and an outcome to complete this visit" in r.text, r.text
    big = b"\xff\xd8\xff" + b"0" * (11 * 1024 * 1024)
    r = c().post("/files", files={"file": ("big.jpg", big, "image/jpeg")}, data={"kind": "photo", "owner_type": "meeting", "owner_id": m["id"]}, headers=h(et))
    assert r.status_code in (400, 413) and "File too large" in r.text, r.text[:200]
    for name, kind, mime in [("p.jpg", "photo", "image/jpeg"), ("d.pdf", "document", "application/pdf"), ("v.m4a", "voice", "audio/mp4")]:
        data = {"kind": kind, "owner_type": "meeting", "owner_id": m["id"]}
        if kind == "voice":
            data["duration_s"] = "4"
        r = c().post("/files", files={"file": (f"tscheck-{name}", b"\xff\xd8\xffdata" if kind == "photo" else b"%PDF-1.4 x", mime)}, data=data, headers=h(et))
        assert r.status_code in (200, 201), (name, r.text)
    # past follow-up rejected
    past = (_dt.date.fromisoformat(today_ist()) - _dt.timedelta(days=1)).isoformat()
    r = c().post(f"/meetings/{m['id']}/report", json={"notes": "n", "outcome": "follow_up_needed", "follow_up": {"date": past, "time": "10:00", "remarks": "r"}}, headers=h(et))
    assert r.status_code == 400 and "Follow-up date must be in the future" in r.text, r.text
    r = c().post(f"/meetings/{m['id']}/report", json={"notes": "tscheck notes", "outcome": "follow_up_needed", "work_completed": "w", "requirements": "q",
                                                      "follow_up": {"date": future_date(3), "time": "11:00", "remarks": "tscheck fu"}}, headers=h(et))
    assert r.status_code == 200, r.text
    j = c().get(f"/meetings/{m['id']}", headers=h(et)).json()
    assert j["status_label"] == "Completed" and len(j["files"]) == 3 and j["can"]["edit_report"] is False, (j["status_label"], j["can"])
    for scope, tok in [("my", et), ("team", st)]:
        fu = c().get(f"/follow-ups?scope={scope}", headers=h(tok)).json()
        mine = [f for f in fu["items"] if f.get("meeting_id") == m["id"]]
        assert mine and mine[0]["status_label"] == "Open" and mine[0]["customer"]["id"] == cu["id"], (scope, fu)
    fid = mine[0]["id"]
    # supervisor edit audit-logged
    r = c().patch(f"/meetings/{m['id']}/report", json={"notes": "tscheck edited by sup"}, headers=h(st))
    assert r.status_code == 200, r.text
    j = c().get(f"/meetings/{m['id']}", headers=h(st)).json()
    assert "edit" in str(j["history"]).lower(), j["history"]
    # mark follow-up done
    r = c().patch(f"/follow-ups/{fid}", json={"status": "done"}, headers=h(et))
    assert r.status_code == 200, r.text
    # history
    hist = c().get(f"/visits/history?employee={u['id']}&from={today_ist()}&to={today_ist()}", headers=h(st)).json()
    assert m["id"] in str(hist)
    cust = c().get(f"/customers/{cu['id']}", headers=h(st)).json()
    assert m["id"] in str(cust["visits"])


def test_offline_queued_and_missed_visit():
    u, et = new_emp("p3off", SNEHA_ID, checkin=SITE)
    st = login(SNEHA)
    cu = p3_customer(admin_tok(), "p3off", u["id"], SNEHA_ID)
    m = p3_meeting(st, cu, u["id"], start=now_hm(-5), dur=60).json()
    cid = f"tscheck-off-{uid()}"
    body = {"lat": SITE[0], "lng": SITE[1], "accuracy": 10, "at": iso(-60), "client_id": cid, "queued": True}
    r1 = c().post(f"/meetings/{m['id']}/arrive", json=body, headers=h(et)); assert r1.status_code == 200, r1.text
    r2 = c().post(f"/meetings/{m['id']}/arrive", json=body, headers=h(et)); assert r2.status_code == 200, r2.text
    rep = {"notes": "offline", "outcome": "interested", "client_id": f"{cid}-r", "queued": True, "at": iso(-30)}
    assert c().post(f"/meetings/{m['id']}/report", json=rep, headers=h(et)).status_code == 200
    assert c().post(f"/meetings/{m['id']}/report", json=rep, headers=h(et)).status_code == 200
    j = c().get(f"/meetings/{m['id']}", headers=h(st)).json()
    assert j["arrival"]["synced_later"] is True and j["report"]["synced_later"] is True, (j["arrival"], j["report"])
    assert sum(1 for x in j["history"] if x["type"] in ("arrived", "arrival")) <= 1, j["history"]
    # missed
    put_settings({"missed_visit_grace_min": 0})
    try:
        mm = p3_meeting(st, cu, u["id"], start=now_hm(-40), dur=15, confirm_overlap=True).json()
        j = c().get(f"/meetings/{mm['id']}", headers=h(st)).json()
        assert j["status_label"] == "Missed", j["status_label"]
        ex = c().get("/exceptions", headers=h(st)).text
        assert "Missed visit" in ex and cu["name"] in ex
    finally:
        put_settings({"missed_visit_grace_min": 60})


def test_seeded_overdue_followup_visible():
    st = login(SNEHA)
    fu = c().get("/follow-ups?scope=team", headers=h(st)).json()
    assert fu["overdue_count"] >= 1 and any(f["overdue"] and f["responsible"]["name"] == "Siddharth Joshi" for f in fu["items"])
