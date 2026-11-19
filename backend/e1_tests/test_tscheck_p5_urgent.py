from conftest import *
import json, re

POS = (19.1550, 72.9300)


def _flex(st, cu, emp, start, **kw):
    r = p3_meeting(st, cu, emp, start=start, dur=30, confirm_overlap=True, **kw)
    assert r.status_code == 201, r.text
    return r.json()


def test_urgent_insert_accept_decline_cancel():
    st = login(SNEHA_EMAIL)
    u, et = p5_emp("p5urg", POS)
    cu = p3_customer(admin_tok(), "p5urg", u["id"], SNEHA_ID, lat=POS[0] + 0.01, lng=POS[1])
    f1 = _flex(st, cu, u["id"], hm(60))
    f2 = _flex(st, cu, u["id"], hm(120))
    fx = _flex(st, cu, u["id"], hm(240), timing="fixed")
    m = unassigned_urgent(st, cu, start=hm(150))
    pv = c().post(f"/meetings/{m['id']}/assign/preview", json={"employee_id": u["id"]}, headers=h(st))
    assert pv.status_code == 200, pv.text
    pv = pv.json()
    print("PREVIEW", json.dumps(pv)[:600])
    assert pv["origin_note"].startswith("From the latest live position")
    assert pv["route_error"] and pv["previous"] is None and pv["revised"] is None  # no fake numbers
    r = c().post(f"/meetings/{m['id']}/assign", json={"employee_id": u["id"]}, headers=h(st))
    assert r.status_code == 200, r.text
    ids, plan = plan_ids(et, u["id"])
    print("ORDER", [(s["meeting"]["id"][-4:], s["meeting"]["start_time"], s["meeting"]["timing"]) for s in plan["stops"]])
    assert ids.index(m["id"]) < ids.index(f1["id"]) and ids.index(m["id"]) < ids.index(f2["id"]), ids
    fxs = next(s["meeting"] for s in plan["stops"] if s["meeting"]["id"] == fx["id"])
    assert fxs["start_time"] == fx["start_time"]
    n = [x for x in notifs_for(et, m["id"]) if x["kind"] == "urgent_assigned"]
    assert n and n[0]["title"] == f"Urgent visit assigned: {cu['name']}", n
    # accept -> manager notified
    r = c().post(f"/meetings/{m['id']}/urgent/accept", headers=h(et))
    assert r.status_code == 200, r.text
    assert any(x["title"].startswith(f"{u['name']} accepted") for x in notifs_for(st, m["id"]))
    # second urgent: decline with reason
    m2 = unassigned_urgent(st, cu, start=hm(170))
    assert c().post(f"/meetings/{m2['id']}/assign", json={"employee_id": u["id"]}, headers=h(st)).status_code == 200
    r = c().post(f"/meetings/{m2['id']}/urgent/decline", json={"reason": "tscheck vehicle issue"}, headers=h(et))
    assert r.status_code == 200, r.text
    assert any(x["title"] == f"{u['name']} declined: tscheck vehicle issue" for x in notifs_for(st, m2["id"]))
    j = c().get(f"/meetings/{m2['id']}", headers=h(st)).json()
    assert not j.get("employee_id") and j["status"] == "planned"
    assert m2["id"] not in plan_ids(et, u["id"])[0]
    # accept after cancel rejected
    m3 = unassigned_urgent(st, cu, start=hm(180))
    assert c().post(f"/meetings/{m3['id']}/assign", json={"employee_id": u["id"]}, headers=h(st)).status_code == 200
    assert c().post(f"/meetings/{m3['id']}/cancel", json={"reason": "tscheck cancelled"}, headers=h(st)).status_code == 200
    r = c().post(f"/meetings/{m3['id']}/urgent/accept", headers=h(et))
    assert r.status_code in (400, 404, 409), r.text
    print("ACCEPT-AFTER-CANCEL", r.status_code, r.text)


def test_stale_location_note():
    """Read-only preview for an employee whose latest point is old (>=15 min)."""
    st = login(SNEHA_EMAIL)
    u, _ = p5_emp("p5stale", POS)
    cu = p3_customer(admin_tok(), "p5stale", u["id"], SNEHA_ID, lat=POS[0], lng=POS[1])
    m = unassigned_urgent(st, cu)
    d = c().post(f"/meetings/{m['id']}/dispatch/candidates", headers=h(st), timeout=120).json()
    stale = [x for x in d["candidates"] if x["location_stale"]]
    if not stale:
        import pytest; pytest.skip("no stale-location candidate in scope right now")
    pv = c().post(f"/meetings/{m['id']}/assign/preview", json={"employee_id": stale[0]["employee"]["id"]}, headers=h(st)).json()
    print("STALE", stale[0]["location_age_min"], pv["origin_note"], pv.get("stale"))
    assert pv["stale"] is True and re.search(r"^Using last known (stop|position) — live location \d+ min old$", pv["origin_note"]), pv["origin_note"]
    assert str(stale[0]["location_age_min"]) in pv["origin_note"]
