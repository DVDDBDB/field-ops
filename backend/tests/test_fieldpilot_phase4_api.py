"""Phase 4 API tests: day plans (route fallback), settings, reorder, approval, AI drafts, carry-forward, recurrence."""
import os
from datetime import date, timedelta

import pytest
import requests
from bson import ObjectId

B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
ROUTE_ERR = "Route data unavailable: Google Maps key not configured"
AI_ERR = "AI assistant is unavailable right now"
PW = os.environ.get("DEMO_PASSWORD", "Demo@1234")
CREATED_MEETINGS = []


def login(email):
    r = requests.post(f"{B}/auth/login", json={"email": email, "password": PW}, timeout=30)
    assert r.status_code == 200, r.text
    j = r.json()
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {j['token']}"
    s.uid = j["user"]["id"]
    return s


@pytest.fixture(scope="module")
def sid():
    return login("siddharth.joshi@acme-demo.in")


@pytest.fixture(scope="module")
def sneha():
    return login("sneha.patil@acme-demo.in")


@pytest.fixture(scope="module")
def admin():
    a = login("admin@acme-demo.in")
    yield a
    a.post(f"{B}/admin/test/ai-failure", json={"enabled": False})
    for mid in CREATED_MEETINGS:  # cleanup: cancel meetings this run created
        a.post(f"{B}/meetings/{mid}/cancel", json={"reason": "TEST_ cleanup"})


@pytest.fixture(scope="module")
def kavya():
    return login("kavya.deshmukh@acme-demo.in")


def plan(s, uid, d="tomorrow"):
    r = s.get(f"{B}/plans/{uid}/{d}", timeout=60)
    assert r.status_code == 200, r.text
    return r.json()


# ---- Route fallback (no Google key) ----
@pytest.mark.parametrize("d", ["today", "tomorrow"])
def test_route_fallback_no_numbers(sid, d):
    p = plan(sid, sid.uid, d)
    assert p["route_error"] == ROUTE_ERR
    assert p["totals"] is None
    for st in p["stops"]:
        assert st["eta"] is None and st["leave_by"] is None and st["travel_km"] is None and st["travel_min"] is None


def test_tomorrow_demo_composition(sid):
    p = plan(sid, sid.uid)
    ms = [s["meeting"] for s in p["stops"]]
    flex = [m for m in ms if m["timing"] == "flexible" and m.get("is_demo")]
    assert len(flex) >= 6
    fixed = [m for m in ms if m["timing"] == "fixed"]
    assert any(m["customer"]["name"] == "Powai Lake Clinics" and m["start_time"] == "12:00" for m in fixed)
    assert any(m["customer"]["name"] == "Western Pharma Distributors" and "Weekly stock review" in (m.get("purpose") or "")
               and m.get("repeat_label") for m in ms)
    assert any(f.get("overdue") for f in p["pending_tasks"])


def test_optimise_and_why_503(sid):
    for ep in ("optimise", "why"):
        r = sid.post(f"{B}/plans/{sid.uid}/tomorrow/{ep}", json={})
        assert r.status_code == 503, (ep, r.text)
        assert r.json()["detail"] == ROUTE_ERR


# ---- Settings / home base ----
def test_plan_settings_patch(sid):
    r = sid.patch(f"{B}/plans/{sid.uid}/tomorrow", json={"start_point": "current", "start_time": "09:15", "travel_mode": "two_wheeler", "mode": "fastest"})
    assert r.status_code == 200, r.text
    p = plan(sid, sid.uid)
    assert (p["start_point"], p["start_time"], p["travel_mode"], p["mode"]) == ("current", "09:15", "two_wheeler", "fastest")
    r = sid.patch(f"{B}/plans/{sid.uid}/tomorrow", json={"start_point": "office", "start_time": "09:30", "travel_mode": "car", "mode": "balanced"})
    assert r.status_code == 200 and r.json()["start_point"] == "office"
    assert sid.patch(f"{B}/plans/{sid.uid}/tomorrow", json={"start_point": "moon"}).status_code == 400
    assert sid.patch(f"{B}/plans/{sid.uid}/tomorrow", json={"travel_mode": "bus"}).status_code == 400
    assert sid.patch(f"{B}/plans/{sid.uid}/tomorrow", json={"start_time": "99:99"}).status_code in (400, 422)


def test_home_base_flow(kavya):
    hb = kavya.get(f"{B}/me/home-base").json()["home_base"]
    if not hb:
        r = kavya.patch(f"{B}/plans/{kavya.uid}/tomorrow", json={"start_point": "home"})
        assert r.status_code == 400 and "Home base" in r.json()["detail"]
    r = kavya.put(f"{B}/me/home-base", json={"lat": 19.1, "lng": 72.9, "address": "TEST_ Andheri"})
    assert r.status_code == 200
    assert kavya.get(f"{B}/me/home-base").json()["home_base"]["address"] == "TEST_ Andheri"
    r = kavya.patch(f"{B}/plans/{kavya.uid}/tomorrow", json={"start_point": "home"})
    assert r.status_code == 200 and r.json()["origin"]["label"] == "From Home base"
    kavya.patch(f"{B}/plans/{kavya.uid}/tomorrow", json={"start_point": "office"})


# ---- Reorder / remove / pending ----
def test_reorder_persists(sid):
    p = plan(sid, sid.uid)
    ids = [s["meeting"]["id"] for s in p["stops"]]
    rev = list(reversed(ids))
    r = sid.put(f"{B}/plans/{sid.uid}/tomorrow/order", json={"meeting_ids": rev})
    assert r.status_code == 200, r.text
    assert [s["meeting"]["id"] for s in plan(sid, sid.uid)["stops"]] == rev
    fixed = next(s["meeting"] for s in plan(sid, sid.uid)["stops"] if s["meeting"]["timing"] == "fixed")
    assert fixed["start_time"] == "12:00"
    assert sid.put(f"{B}/plans/{sid.uid}/tomorrow/order", json={"meeting_ids": ids[:-1]}).status_code == 400
    sid.put(f"{B}/plans/{sid.uid}/tomorrow/order", json={"meeting_ids": ids})


def test_remove_fixed_rejected(sneha, sid):
    p = plan(sid, sid.uid)
    fixed = next(s["meeting"]["id"] for s in p["stops"] if s["meeting"]["timing"] == "fixed")
    r = sneha.post(f"{B}/plans/{sid.uid}/tomorrow/stops/{fixed}/remove")
    still = fixed in [s["meeting"]["id"] for s in plan(sid, sid.uid)["stops"]]
    if not still:  # restore via AI-draft proposal hook (include everything)
        ids = [s["meeting"]["id"] for s in p["stops"]]
        d = sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft", json={"proposal": {"include": ids, "summary": "TEST_ restore"}}).json()
        sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft/{d['id']}/apply", json={"drop": []})
    assert still, f"Fixed meeting was removed by supervisor (status {r.status_code})"


def test_supervisor_remove_flexible(sneha, sid):
    p = plan(sid, sid.uid)
    ids = [s["meeting"]["id"] for s in p["stops"]]
    flex = next(s["meeting"]["id"] for s in p["stops"] if s["meeting"]["timing"] == "flexible")
    r = sneha.post(f"{B}/plans/{sid.uid}/tomorrow/stops/{flex}/remove")
    assert r.status_code == 200, r.text
    assert flex not in [s["meeting"]["id"] for s in plan(sid, sid.uid)["stops"]]
    d = sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft", json={"proposal": {"include": ids, "summary": "TEST_ restore"}}).json()
    assert sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft/{d['id']}/apply", json={"drop": []}).status_code == 200
    assert flex in [s["meeting"]["id"] for s in plan(sid, sid.uid)["stops"]]


def test_pending_add(sid):
    p = plan(sid, sid.uid)
    if not p["pending_tasks"]:
        pytest.skip("no pending follow-ups")
    fid = p["pending_tasks"][0]["id"]
    n = len(p["stops"])
    r = sid.post(f"{B}/plans/{sid.uid}/tomorrow/pending/{fid}/add")
    assert r.status_code == 200, r.text
    j = r.json()
    assert len(j["stops"]) == n + 1 and fid not in [f["id"] for f in j["pending_tasks"]]
    assert j["stops"][-1]["meeting"]["purpose"].startswith("Follow-up")


# ---- Approval ----
def test_approval_flow(sid, sneha):
    u = sid.uid
    r = sid.post(f"{B}/plans/{u}/tomorrow/submit")
    assert r.status_code == 200 and r.json()["status_label"] == "Submitted"
    items = sneha.get(f"{B}/plans/awaiting-approval").json()["items"]
    assert any(i["employee"]["id"] == u for i in items)
    assert sneha.post(f"{B}/plans/{u}/tomorrow/request-changes", json={"comment": " "}).status_code == 400
    r = sneha.post(f"{B}/plans/{u}/tomorrow/request-changes", json={"comment": "TEST_ please add Powai"})
    assert r.json()["status_label"] == "Changes requested" and r.json()["approval"]["comment"] == "TEST_ please add Powai"
    assert plan(sid, u)["approval"]["comment"] == "TEST_ please add Powai"
    sid.post(f"{B}/plans/{u}/tomorrow/submit")
    r = sneha.post(f"{B}/plans/{u}/tomorrow/approve")
    assert r.json()["status_label"] == "Approved"
    assert sid.post(f"{B}/plans/{u}/tomorrow/approve").status_code == 403
    r = sid.patch(f"{B}/plans/{u}/tomorrow", json={"start_time": "09:30"})
    assert r.json()["status_label"] == "Submitted"
    r = sneha.patch(f"{B}/plans/{u}/tomorrow", json={"mode": "balanced"})
    j = r.json()
    assert j["status_label"] == "Approved with changes" and j["update_note"] == "Plan updated by Sneha Patil"


def test_out_of_scope_and_cross_company(sid):
    arjun = login("arjun.singh@acme-demo.in")
    assert arjun.get(f"{B}/plans/{sid.uid}/tomorrow").status_code == 403
    assert arjun.post(f"{B}/plans/{sid.uid}/tomorrow/approve").status_code == 403
    assert sid.get(f"{B}/plans/{ObjectId()}/tomorrow").status_code in (403, 404)


# ---- AI ----
def test_ai_draft_real_and_discard(sid):
    before = [s["meeting"]["id"] for s in plan(sid, sid.uid)["stops"]]
    r = sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft", json={}, timeout=180)
    assert r.status_code == 200, r.text
    j = r.json()
    for k in ("summary", "include", "excluded", "add_follow_ups", "skipped"):
        assert k in j
    assert any(x["meeting"]["timing"] == "fixed" for x in j["include"])
    print("AI summary:", j["summary"], "include", len(j["include"]), "excluded", len(j["excluded"]))
    assert [s["meeting"]["id"] for s in plan(sid, sid.uid)["stops"]] == before  # nothing persisted
    assert sid.delete(f"{B}/plans/{sid.uid}/tomorrow/ai-draft/{j['id']}").status_code == 200
    assert sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft/{j['id']}/apply", json={"drop": []}).status_code == 404


def test_ai_apply_fixed_kept_and_audit(sid, admin):
    p = plan(sid, sid.uid)
    ids = [s["meeting"]["id"] for s in p["stops"]]
    fixed = next(s["meeting"]["id"] for s in p["stops"] if s["meeting"]["timing"] == "fixed")
    flex = [i for i in ids if i != fixed]
    d = sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft", json={"proposal": {"include": flex[:3], "summary": "TEST_ draft"}}).json()
    assert fixed in [x["meeting"]["id"] for x in d["include"]]
    r = sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft/{d['id']}/apply", json={"drop": [flex[0], fixed]})
    assert r.status_code == 200, r.text
    now_ids = [s["meeting"]["id"] for s in r.json()["stops"]]
    assert fixed in now_ids and flex[0] not in now_ids and set(flex[1:3]) <= set(now_ids)
    au = admin.get(f"{B}/audit", params={"limit": 20}).json()
    items = au.get("items", au) if isinstance(au, dict) else au
    assert any("AI plan applied" in str(x) or "plan.ai_applied" in str(x) for x in items)
    d = sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft", json={"proposal": {"include": ids, "summary": "TEST_ restore"}}).json()
    sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft/{d['id']}/apply", json={"drop": []})
    assert len(plan(sid, sid.uid)["stops"]) == len(ids)


def test_ai_failure_simulation(sid, admin):
    assert sid.post(f"{B}/admin/test/ai-failure", json={"enabled": True}).status_code == 403
    try:
        assert admin.post(f"{B}/admin/test/ai-failure", json={"enabled": True}).status_code == 200
        r = sid.post(f"{B}/plans/{sid.uid}/tomorrow/ai-draft", json={})
        assert r.status_code == 503 and r.json()["detail"] == AI_ERR
        w = sid.post(f"{B}/plans/{sid.uid}/tomorrow/why", json={})
        print("why under ai-failure:", w.status_code, w.json())
    finally:
        assert admin.post(f"{B}/admin/test/ai-failure", json={"enabled": False}).json()["ai_failure_simulated"] is False


# ---- Settings / carry-forward ----
def test_tracking_settings_toggles(admin):
    s = admin.get(f"{B}/tracking/settings").json()
    s = s.get("settings", s)
    assert s["auto_carry_forward"] is True and s["plans_require_approval"] is True


def _site(s):
    cs = s.get(f"{B}/customers").json()
    for c in cs.get("items", cs):
        full = s.get(f"{B}/customers/{c['id']}").json()
        full = full.get("customer", full)
        for site in full.get("sites", []):
            if site.get("lat") is not None:
                return c["id"], site["id"]
    pytest.skip("no customer site")


def test_carry_forward(kavya, admin):
    # far-future working day + employee-scoped trigger: never touches demo data
    d = date.fromisoformat(plan(kavya, kavya.uid, "today")["date"]) + timedelta(days=150)
    d += timedelta(days=(2 - d.weekday()) % 7)  # a Wednesday
    today = d.isoformat()
    cid, site = _site(kavya)
    ids = []
    for t, timing in (("17:45", "flexible"), ("17:50", "fixed")):
        r = kavya.post(f"{B}/meetings", json={"customer_id": cid, "site_id": site, "date": today, "start_time": t, "duration_min": 5,
                                               "timing": timing, "purpose": "TEST_ carry", "confirm_overlap": True})
        assert r.status_code == 201, r.text
        j = r.json()
        ids.append((j.get("meeting") or j)["id"])
    CREATED_MEETINGS.extend(ids)
    r = admin.post(f"{B}/admin/end-of-day", json={"date": today, "employee_id": kavya.uid})
    assert r.status_code == 200, r.text
    res = r.json()
    print("eod:", res)
    assert res["carried_forward"] >= 1 and res["needs_rescheduling"] >= 1
    nxt = plan(kavya, kavya.uid, res["next_working_day"])
    carried = [s["meeting"] for s in nxt["stops"] if s["meeting"].get("carried_from_id") == ids[0]]
    assert carried and carried[0]["carried_from_label"].startswith("Carried forward from ")
    CREATED_MEETINGS.append(carried[0]["id"])
    assert any(x["meeting_id"] == ids[1] for x in nxt["needs_rescheduling"])
    again = admin.post(f"{B}/admin/end-of-day", json={"date": today, "employee_id": kavya.uid}).json()
    assert again["carried_forward"] == 0  # idempotent
    st = kavya.get(f"{B}/meetings/{ids[0]}").json()
    print("original after carry:", (st.get("meeting") or st).get("status"))


# ---- Recurrence ----
def test_recurrence_weekly_and_scoped_edit(kavya):
    cid, site = _site(kavya)
    d0 = date.fromisoformat(plan(kavya, kavya.uid, "today")["date"]) + timedelta(days=14)
    d0 += timedelta(days=(7 - d0.weekday()) % 7)  # next Monday
    until = (d0 + timedelta(days=16)).isoformat()
    r = kavya.post(f"{B}/meetings", json={"customer_id": cid, "site_id": site, "date": d0.isoformat(), "start_time": "16:00", "duration_min": 30,
                                           "purpose": "TEST_ recurring", "confirm_overlap": True,
                                           "repeat": {"freq": "weekly", "weekdays": [0, 2], "until": until}})
    assert r.status_code == 201, r.text
    items = kavya.get(f"{B}/meetings", params={"employee": kavya.uid, "from": d0.isoformat(), "to": until}).json()["items"]
    occ = sorted([m for m in items if m.get("purpose") == "TEST_ recurring"], key=lambda m: m["date"])
    CREATED_MEETINGS.extend(m["id"] for m in occ)
    assert len(occ) == 6, [m["date"] for m in occ]
    assert all(date.fromisoformat(m["date"]).weekday() in (0, 2) for m in occ)
    assert occ[0]["repeat_label"] and "Weekly" in occ[0]["repeat_label"]
    r = kavya.patch(f"{B}/meetings/{occ[2]['id']}", json={"start_time": "17:00", "scope": "future"})
    assert r.status_code == 200, r.text
    r = kavya.patch(f"{B}/meetings/{occ[0]['id']}", json={"start_time": "15:00", "scope": "this"})
    assert r.status_code == 200
    items = kavya.get(f"{B}/meetings", params={"employee": kavya.uid, "from": d0.isoformat(), "to": until}).json()["items"]
    times = [m["start_time"] for m in sorted([m for m in items if m.get("purpose") == "TEST_ recurring"], key=lambda m: m["date"])]
    assert times == ["15:00", "16:00", "17:00", "17:00", "17:00", "17:00"], times


def test_repeat_without_end_date_allowed(kavya):
    """UI labels 'Ends on (optional)' and has no count field, so the API should accept a repeat with no end."""
    cid, site = _site(kavya)
    r = kavya.post(f"{B}/meetings", json={"customer_id": cid, "site_id": site, "date": "2026-12-28", "start_time": "16:00",
                                           "purpose": "TEST_ norepeat_end", "confirm_overlap": True, "repeat": {"freq": "weekly", "weekdays": [0]}})
    if r.status_code == 201:
        CREATED_MEETINGS.append(r.json()["id"])
    assert r.status_code == 201, r.text
