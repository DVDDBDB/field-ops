"""JRN-265..268: workload balancing (demo read-only + throwaway apply) and integrations off-state."""
from conftest import c, h, login, ARJUN_EMAIL, future_date, audit_items
from p8_helpers import p8_company, meeting


def test_demo_recommendation_matches_data():
    t = login(ARJUN_EMAIL)
    r = c().get("/workload", params={"date": "tomorrow"}, headers=h(t))
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    it = [i for i in items if "Rahul" in str(i.get("from")) and "Pooja" in str(i.get("to"))]
    assert it, r.json()
    it = it[0]
    print(it["line"])
    assert "Rahul" in it["line"] and "Pooja" in it["line"] and "closer" in it["line"], it["line"]
    tom = future_date(1)
    users = {u: [m for m in c().get("/meetings", params={"employee": u, "from": tom, "to": tom}, headers=h(t)).json()["items"]
                 if m.get("status") != "cancelled"] for u in (it["from"]["id"] if isinstance(it["from"], dict) else None,
                                                             it["to"]["id"] if isinstance(it["to"], dict) else None) if u}
    counts = sorted(len(v) for v in users.values())
    assert all(f"({n} visits)" in it["line"] for n in counts), (counts, it["line"])
    fixed = {m["id"] for v in users.values() for m in v if m.get("timing") == "fixed"}
    assert not ({mv["meeting_id"] for mv in it["moves"]} & fixed), "Fixed meeting proposed"
    to_id = it["to"]["id"]
    r = c().post("/workload/apply", json={"moves": [{"meeting_id": mv["meeting_id"], "to_employee_id": to_id} for mv in it["moves"]], "confirm": False}, headers=h(t))
    assert r.status_code == 200 and r.json()["confirm_required"] and len(r.json()["changes"]) == len(it["moves"]), r.text


def test_apply_confirm_reassigns_and_audits():
    ctx = p8_company("wl")
    d = future_date(4)
    _, m1 = meeting(ctx, date=d, start="10:00")
    _, m2 = meeting(ctx, date=d, start="12:00", timing="fixed")
    moves = [{"meeting_id": m1["id"], "to_employee_id": ctx["emp2_u"]["id"]}, {"meeting_id": m2["id"], "to_employee_id": ctx["emp2_u"]["id"]}]
    r = c().post("/workload/apply", json={"moves": moves, "confirm": False}, headers=h(ctx["sup"]))
    assert r.status_code == 200, r.text
    ch = {x["customer"]: x for x in r.json()["changes"]}
    assert len(ch) == 2
    r = c().post("/workload/apply", json={"moves": moves, "confirm": True}, headers=h(ctx["sup"]))
    assert r.status_code == 200, r.text
    j = r.json()
    print(j)
    g = c().get(f"/meetings/{m1['id']}", headers=h(ctx["sa"])).json()
    g = g.get("meeting", g)
    assert (g.get("employee") or {}).get("id", g.get("employee_id")) == ctx["emp2_u"]["id"], g
    assert any(a.get("label") == "AI workload change applied" or "workload" in (a.get("action") or "") for a in audit_items(ctx["sa"]))


def test_integrations_off_and_invalid_whatsapp():
    ctx = p8_company("integ")
    sa = ctx["sa"]
    g = c().get("/integrations", headers=h(sa)).json()
    assert g["whatsapp"]["connected"] is False and g["google_calendar"]["configured"] is False, g
    r = c().get("/integrations", headers=h(ctx["emp"]))
    assert r.status_code == 403, r.text
    r = c().post("/me/google-calendar/connect", headers=h(ctx["emp"]))
    assert r.status_code == 400 and "isn't set up" in r.json()["detail"], r.text
    r = c().put("/integrations/whatsapp", json={"phone_number_id": "tscheck-000", "waba_id": "tscheck-111", "access_token": "tscheck-bad-token",
                                                "templates": {}, "language": "en"}, headers=h(sa))
    assert r.status_code == 200, r.text
    assert "tscheck-bad-token" not in r.text, "token not masked"
    r = c().post("/integrations/whatsapp/test", json={}, headers=h(sa))
    assert r.status_code >= 400 or r.json().get("ok") is False, r.text
    print(r.status_code, r.text[:200])
    g = c().get("/integrations", headers=h(sa)).json()
    assert g["whatsapp"]["connected"] is False, g
    assert c().get("/me/whatsapp", headers=h(ctx["emp"])).json()["available"] is False
    c().delete("/integrations/whatsapp", headers=h(sa))
