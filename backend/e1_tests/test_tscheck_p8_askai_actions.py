"""JRN-235, 240, 243, 244, Q-58: Ask AI action confirm/cancel, rate limit, toggle (throwaway company)."""
from conftest import c, h, future_date, audit_items
from p8_helpers import p8_company, ask, meeting


def _reassign_action(ctx, d):
    a = ask(ctx["sup"], f"Reassign {ctx['emp_u']['name']}'s visits on {d} to {ctx['emp2_u']['name']}")["answer"]
    assert a["actions"], a["text"]
    return a["actions"][0]


def _emp_of(ctx, mid):
    r = c().get(f"/meetings/{mid}", headers=h(ctx["sa"]))
    assert r.status_code == 200, r.text
    m = r.json().get("meeting", r.json())
    return (m.get("employee") or {}).get("id") or m.get("employee_id")


def test_action_cancel_confirm_audit_and_guards():
    ctx = p8_company("aiact")
    d = future_date(3)
    _, m = meeting(ctx, date=d)
    act = _reassign_action(ctx, d)
    assert act["status"] == "pending"
    r = c().post(f"/ask-ai/actions/{act['id']}/cancel", headers=h(ctx["sup"]))
    assert r.status_code == 200, r.text
    assert _emp_of(ctx, m["id"]) == ctx["emp_u"]["id"], "cancel changed the meeting"
    act = _reassign_action(ctx, d)
    r = c().post(f"/ask-ai/actions/{act['id']}/confirm", headers=h(ctx["emp"]))
    assert r.status_code == 404, (r.status_code, r.text)
    r = c().post(f"/ask-ai/actions/{act['id']}/confirm", headers=h(ctx["sup"]))
    assert r.status_code == 200, r.text
    assert _emp_of(ctx, m["id"]) == ctx["emp2_u"]["id"], "confirm did not reassign"
    r = c().post(f"/ask-ai/actions/{act['id']}/confirm", headers=h(ctx["sup"]))
    assert r.status_code == 409, (r.status_code, r.text)
    assert any(a.get("label") == "AI chat action confirmed" or "chat_action_confirmed" in (a.get("action") or "") for a in audit_items(ctx["sa"])), \
        [a.get("action") for a in audit_items(ctx["sa"])][:10]


def test_rate_limit_and_toggle():
    ctx = p8_company("airate", ask_ai_rate_per_hour=1)
    ask(ctx["emp"], "How many visits do I have today?")
    j = ask(ctx["emp"], "How many visits do I have today?")
    assert j.get("rate_limited"), j
    assert j["message"].startswith("You've reached the Ask AI limit for now. Try again in ") and j["message"].endswith(" minutes."), j
    r = c().put("/tracking/settings", json={"ai_features": {"ask_ai": False}}, headers=h(ctx["sa"]))
    assert r.status_code == 200, r.text
    st = c().get("/ask-ai/status", headers=h(ctx["sup"])).json()
    assert st["enabled"] is False, st
    r = c().post("/ask-ai/messages", json={"text": "hi"}, headers=h(ctx["sup"]))
    assert r.status_code >= 400 or r.json().get("unavailable"), r.text
