"""Phase 4 plan API: scope, home base, no-key unavailable path, reorder, approval, running late, AI draft."""
from conftest import c, h, login, admin_tok, new_emp, p3_customer, p3_meeting, future_date, SNEHA_ID, uid

SNEHA = "sneha.patil@acme-demo.in"
ARJUN = "arjun.singh@acme-demo.in"
UNAVAIL = "Route data unavailable: Google Maps key not configured"


def setup_plan(slug, n=3):
    emp, et = new_emp(slug, SNEHA_ID)
    st = login(SNEHA)
    d = future_date(3)
    ids = []
    cust = None
    for i in range(n):
        cust = p3_customer(st, slug, emp_id=emp["id"], sup_id=SNEHA_ID, lat=19.08 + i * 0.01, lng=72.88)
        r = p3_meeting(st, cust, emp_id=emp["id"], date=d, start=f"{10 + i}:00", timing="fixed" if i == 0 else "flexible")
        assert r.status_code in (200, 201), r.text
        ids.append(r.json()["id"])
    return emp, et, st, d, ids


def test_scope_home_base_and_unavailable():
    emp, et, st, d, ids = setup_plan("p4scope")
    url = f"/plans/{emp['id']}/{d}"
    r = c().get(url, headers=h(st))
    assert r.status_code == 200, r.text
    p = r.json()
    assert {s["meeting"]["id"] for s in p["stops"]} >= set(ids)
    assert p["route_error"] == UNAVAIL and p["totals"] is None
    for s in p["stops"]:
        assert all(s.get(k) is None for k in ("eta", "leave_by", "travel_km", "travel_min")), s
    assert c().get(url, headers=h(login(ARJUN))).status_code == 403
    r = c().patch(url, json={"travel_mode": "two_wheeler", "mode": "shortest", "start_time": "09:15"}, headers=h(st))
    assert r.status_code == 200 and r.json()["travel_mode"] == "two_wheeler"
    assert c().patch(url, json={"start_point": "home"}, headers=h(et)).status_code == 400
    assert c().put("/me/home-base", json={"lat": 19.11, "lng": 72.84, "address": "tscheck home"}, headers=h(et)).status_code == 200
    r = c().patch(url, json={"start_point": "home"}, headers=h(et))
    assert r.status_code == 200 and r.json()["start_point"] == "home", r.text
    r = c().post(url + "/optimise", json={"mode": "balanced"}, headers=h(et))
    assert r.status_code == 503 and r.json()["detail"] == UNAVAIL
    r = c().post(url + "/why", json={}, headers=h(et))
    assert r.status_code == 503


def test_reorder_approval_workflow_and_late():
    emp, et, st, d, ids = setup_plan("p4appr")
    url = f"/plans/{emp['id']}/{d}"
    new = [ids[2], ids[1], ids[0]]
    r = c().put(url + "/order", json={"meeting_ids": new}, headers=h(et))
    assert r.status_code == 200, r.text
    assert [s["meeting"]["id"] for s in r.json()["stops"]][:3] == new
    assert c().post(url + "/submit", headers=h(et)).json()["status"] == "submitted"
    aw = c().get("/plans/awaiting-approval", headers=h(st)).json()
    assert emp["id"] in str(aw)
    assert c().post(url + "/approve", headers=h(et)).status_code == 403
    r = c().post(url + "/approve", headers=h(st)).json()
    assert r["status"] == "approved" and r["approval"]["by"]["name"] == "Sneha Patil" and r["approval"]["at"]
    # employee change on approved -> submitted
    r = c().put(url + "/order", json={"meeting_ids": ids}, headers=h(et)).json()
    assert r["status"] == "submitted"
    # supervisor edit on submitted -> approved with changes
    r = c().put(url + "/order", json={"meeting_ids": new}, headers=h(st)).json()
    assert r["status_label"] == "Approved with changes" and r["update_note"] == "Plan updated by Sneha Patil"
    assert c().post(url + "/request-changes", json={"comment": ""}, headers=h(st)).status_code == 400
    r = c().post(url + "/request-changes", json={"comment": "tscheck please swap"}, headers=h(st)).json()
    assert r["status"] == "changes_requested" and r["approval"]["comment"] == "tscheck please swap"
    r = c().post(url + "/running-late", json={"minutes": 20}, headers=h(et))
    assert r.status_code == 200 and r.json()["route_error"] == UNAVAIL
    r = c().post(f"/plans/{emp['id']}/{d}/stops/{ids[2]}/remove", headers=h(et))
    assert r.status_code == 200 and ids[2] not in [s["meeting"]["id"] for s in r.json()["stops"]]


def test_ai_draft_apply_discard_guardrails():
    emp, et, st, d, ids = setup_plan("p4ai", n=4)
    url = f"/plans/{emp['id']}/{d}"
    before = [s["meeting"]["id"] for s in c().get(url, headers=h(st)).json()["stops"]]
    prop = {"include": [ids[1], ids[2], "000000000000000000000000"], "reasons": {ids[1]: "tscheck near"},
            "move": [{"meeting_id": ids[0], "start": "15:00"}], "summary": "tscheck"}
    r = c().post(url + "/ai-draft", json={"proposal": prop}, headers=h(st))
    assert r.status_code == 200, r.text
    dr = r.json()
    inc = [x["meeting"]["id"] for x in dr["include"]]
    assert ids[0] in inc  # Fixed kept
    assert any("Fixed meeting" in s for s in dr["skipped"]) and any("outside" in s for s in dr["skipped"])
    assert all(s.startswith("AI suggestion skipped: ") for s in dr["skipped"])
    assert [s["meeting"]["id"] for s in c().get(url, headers=h(st)).json()["stops"]] == before
    assert c().delete(f"{url}/ai-draft/{dr['id']}", headers=h(st)).status_code == 200
    assert [s["meeting"]["id"] for s in c().get(url, headers=h(st)).json()["stops"]] == before
    dr = c().post(url + "/ai-draft", json={"proposal": prop}, headers=h(st)).json()
    r = c().post(f"{url}/ai-draft/{dr['id']}/apply", json={"drop": []}, headers=h(st))
    assert r.status_code == 200, r.text
    got = {s["meeting"]["id"] for s in r.json()["stops"]}
    assert ids[3] not in got and ids[0] in got
    au = c().get("/audit", params={"action": "plan.ai_applied", "limit": 20}, headers=h(admin_tok())).json()
    assert emp["id"] in str(au)


def test_ai_failure_simulation():
    emp, et, st, d, ids = setup_plan("p4aifail", n=2)
    url = f"/plans/{emp['id']}/{d}"
    at = admin_tok()
    assert c().post("/admin/test/ai-failure", json={"enabled": True}, headers=h(at)).status_code == 200
    try:
        r = c().post(url + "/ai-draft", json={}, headers=h(st))
        assert r.status_code == 503 and r.json()["detail"] == "AI assistant is unavailable right now"
        assert c().put(url + "/order", json={"meeting_ids": ids[::-1]}, headers=h(et)).status_code == 200
    finally:
        c().post("/admin/test/ai-failure", json={"enabled": False}, headers=h(at))
    assert c().post("/admin/test/ai-failure", json={"enabled": True}, headers=h(et)).status_code == 403
