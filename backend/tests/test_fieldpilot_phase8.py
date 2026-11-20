"""Phase 8 backend tests: leave, expenses, approvals, forms, workload, Ask AI guards, integrations.
Runs against the local API (demo company). Every row created here is tagged TEST_ and cleaned up."""
import os
from datetime import date, datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")

B = os.environ.get("API_URL", "http://localhost:8001/api")
STARTED = datetime.now(timezone.utc)


def tok(email):
    r = requests.post(f"{B}/auth/login", json={"email": email, "password": "Demo@1234"})
    return {"Authorization": "Bearer " + r.json()["token"]}


@pytest.fixture(scope="module")
def H():
    return {k: tok(e) for k, e in {"amit": "amit.kumar@acme-demo.in", "arjun": "arjun.singh@acme-demo.in", "sneha": "sneha.patil@acme-demo.in",
                                    "admin": "admin@acme-demo.in", "sid": "siddharth.joshi@acme-demo.in"}.items()}


def far(days):
    d = date.today() + timedelta(days=days)
    while d.weekday() == 6:
        d += timedelta(days=1)
    return d.isoformat()


def test_leave_flow_balance_and_rules(H):
    before = {b["key"]: b for b in requests.get(f"{B}/leave/balances", headers=H["amit"]).json()["items"]}
    d = far(40)
    r = requests.post(f"{B}/leave", headers=H["amit"], json={"type_key": "casual", "from_date": d, "to_date": d, "half_day": "first", "reason": "TEST_"})
    assert r.status_code == 201 and r.json()["days"] == 0.5
    lid = r.json()["id"]
    # overlapping full day rejected
    assert requests.post(f"{B}/leave", headers=H["amit"], json={"type_key": "sick", "from_date": d, "to_date": d, "reason": "TEST_"}).status_code == 400
    # quota exceeded
    r2 = requests.post(f"{B}/leave", headers=H["amit"], json={"type_key": "sick", "from_date": far(60), "to_date": far(120), "reason": "TEST_"})
    assert r2.status_code == 400 and "left" in r2.json()["detail"]
    # out-of-scope supervisor can't decide; reject needs comment
    assert requests.post(f"{B}/leave/{lid}/decide", headers=H["sneha"], json={"decision": "approve"}).status_code == 403
    assert requests.post(f"{B}/leave/{lid}/decide", headers=H["arjun"], json={"decision": "reject"}).status_code == 400
    assert requests.post(f"{B}/leave/{lid}/decide", headers=H["arjun"], json={"decision": "approve"}).json()["status"] == "approved"
    after = {b["key"]: b for b in requests.get(f"{B}/leave/balances", headers=H["amit"]).json()["items"]}
    assert after["casual"]["used"] == before["casual"]["used"] + 0.5
    assert requests.post(f"{B}/leave/{lid}/decide", headers=H["arjun"], json={"decision": "approve"}).status_code == 400  # no double decide
    assert requests.post(f"{B}/leave/{lid}/cancel", headers=H["amit"]).json()["status"] == "cancelled"
    again = {b["key"]: b for b in requests.get(f"{B}/leave/balances", headers=H["amit"]).json()["items"]}
    assert again["casual"]["used"] == before["casual"]["used"]


def test_expense_rules(H):
    r = requests.post(f"{B}/expenses", headers=H["amit"], json={"type": "Food", "date": date.today().isoformat(), "amount": 100})
    assert r.json()["detail"] == "Attach a receipt"
    ta = requests.post(f"{B}/expenses", headers=H["amit"], json={"type": "Travel allowance", "date": far(-200)})
    assert ta.status_code == 400
    inbox = requests.get(f"{B}/approvals", headers=H["arjun"]).json()
    assert set(inbox["counts"]) == {"plans", "leave", "expenses", "total"}
    assert requests.get(f"{B}/approvals", headers=H["amit"]).status_code == 403
    eid = _insert_test_expense()  # never touch demo claims
    if eid:
        assert requests.post(f"{B}/expenses/{eid}/decide", headers=H["sneha"], json={"decision": "approve"}).status_code == 403
        bad = requests.post(f"{B}/expenses/{eid}/decide", headers=H["arjun"], json={"decision": "approve", "approved_amount": 50})
        assert bad.json()["detail"] == "Give a reason for the reduced amount"
        ok = requests.post(f"{B}/expenses/{eid}/decide", headers=H["arjun"], json={"decision": "approve", "approved_amount": 100, "reduce_reason": "TEST_ policy"})
        assert ok.json()["approved_amount"] == 100
        assert requests.post(f"{B}/expenses/{eid}/paid", headers=H["arjun"], json={"reference": "R", "paid_date": "2026-01-01"}).status_code == 403
        assert requests.post(f"{B}/expenses/{eid}/paid", headers=H["admin"], json={"reference": "TEST_REF", "paid_date": date.today().isoformat()}).json()["status"] == "paid"
    rep = requests.get(f"{B}/reports/expenses?range=month", headers=H["admin"]).json()
    assert "by_status" in rep and rep["columns"][0] == ["date", "Date"]
    assert requests.get(f"{B}/reports/expenses?range=month&format=xlsx", headers=H["admin"]).status_code == 200


def _insert_test_expense():
    import asyncio
    from motor.motor_asyncio import AsyncIOMotorClient

    async def ins():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        u = await db.users.find_one({"email": "pooja.verma@acme-demo.in"})
        res = await db.expenses.insert_one({"company_id": u["company_id"], "user_id": str(u["_id"]), "user_name": u["name"], "type": "Other",
                                            "date": date.today().isoformat(), "amount": 150.0, "status": "submitted", "notes": "TEST_",
                                            "created_at": datetime.now(timezone.utc), "receipt_file_id": None})
        return str(res.inserted_id)
    return asyncio.run(ins())


def test_form_validation_and_versioning(H):
    from routers.hr import validate_answers
    form = {"id": "x", "version": 2, "version_id": "x:2", "fields": [
        {"id": "a", "label": "Serial", "type": "short_text", "required": True, "options": []},
        {"id": "b", "label": "Units", "type": "number", "required": False, "options": []},
        {"id": "c", "label": "Kind", "type": "dropdown", "required": False, "options": ["New"]}]}
    with pytest.raises(Exception) as e:
        validate_answers(form, {})
    assert "Fill in Serial" in str(e.value.detail)
    out = validate_answers(form, {"a": "S1", "b": "3", "c": "New"})
    assert out["answers"]["b"] == 3.0 and out["version"] == 2
    r = requests.post(f"{B}/forms", headers=H["admin"], json={"name": "TEST_ form", "fields": [{"label": "Q", "type": "short_text", "required": True}]})
    fid = r.json()["id"]
    v2 = requests.put(f"{B}/forms/{fid}", headers=H["admin"], json={"name": "TEST_ form", "fields": [{"label": "Q2", "type": "signature"}]}).json()
    assert v2["version"] == 2 and v2["versions"] == [1, 2]
    assert requests.post(f"{B}/forms", headers=H["arjun"], json={"name": "x", "fields": []}).status_code == 403
    tts = requests.get(f"{B}/task-types", headers=H["amit"]).json()["items"]
    assert any(t["is_default"] and t["name"] == "Visit" for t in tts)


def test_workload_preview_then_confirm(H):
    w = requests.get(f"{B}/workload?date=tomorrow", headers=H["arjun"]).json()
    assert requests.get(f"{B}/workload", headers=H["amit"]).status_code == 403
    if not w["items"]:
        pytest.skip("demo imbalance already applied today")
    rec = w["items"][0]
    assert rec["from"]["name"] == "Rahul Yadav" and rec["to"]["name"] == "Pooja Verma"
    moves = [{"meeting_id": m["meeting_id"], "to_employee_id": rec["to"]["id"]} for m in rec["moves"]]
    p = requests.post(f"{B}/workload/apply", headers=H["arjun"], json={"moves": moves}).json()
    assert p["confirm_required"] and len(p["changes"]) == len(moves)


def test_ask_ai_action_scope_and_limits(H):
    r = requests.post(f"{B}/ask-ai/messages", headers=H["arjun"], json={"text": "Remind Amit to submit his reports"}, timeout=120).json()
    acts = r["answer"]["actions"]
    assert acts and acts[0]["status"] == "pending"
    aid = acts[0]["id"]
    assert requests.post(f"{B}/ask-ai/actions/{aid}/confirm", headers=H["sneha"]).status_code == 404  # only the asker
    done = requests.post(f"{B}/ask-ai/actions/{aid}/confirm", headers=H["arjun"]).json()
    assert done["status"] == "done"
    assert requests.post(f"{B}/ask-ai/actions/{aid}/confirm", headers=H["arjun"]).status_code == 409
    r = requests.post(f"{B}/ask-ai/messages", headers=H["arjun"], json={"text": "Where is Siddharth?"}, timeout=120).json()
    assert r["answer"]["text"] == "I couldn't find Siddharth in your team"
    # rate limit via the configurable setting
    s = requests.get(f"{B}/tracking/settings", headers=H["admin"]).json()
    orig = s.get("ask_ai_rate_per_hour", 30)
    requests.put(f"{B}/tracking/settings", headers=H["admin"], json={"ask_ai_rate_per_hour": 1})
    try:
        lim = requests.post(f"{B}/ask-ai/messages", headers=H["arjun"], json={"text": "hi"}, timeout=120).json()
        assert lim.get("rate_limited") and lim["message"].startswith("You've reached the Ask AI limit for now. Try again in ")
    finally:
        requests.put(f"{B}/tracking/settings", headers=H["admin"], json={"ask_ai_rate_per_hour": orig})


def test_integrations_off_and_masked(H):
    st = requests.get(f"{B}/integrations", headers=H["admin"]).json()
    assert "whatsapp" in st and "google_calendar" in st
    assert requests.get(f"{B}/integrations", headers=H["arjun"]).status_code == 403
    g = requests.get(f"{B}/me/google-calendar", headers=H["amit"]).json()
    if not g["configured"]:
        assert requests.post(f"{B}/me/google-calendar/connect", headers=H["amit"]).status_code == 400
    bad = requests.put(f"{B}/me/whatsapp", headers=H["amit"], json={"phone": "12345", "opt_in": True})
    assert bad.json()["detail"] == "Enter an Indian mobile number starting with +91"
    prefs = requests.get(f"{B}/me/notification-prefs", headers=H["amit"]).json()["categories"]
    assert {c["key"] for c in prefs if c["whatsapp_available"]} == {"urgent", "follow_ups", "alerts", "summaries"}


def test_break_math():
    from services import hr
    t0 = datetime(2026, 1, 1, 4, 0, tzinfo=timezone.utc)
    att = {"check_in": {"at": t0}, "breaks": [{"kind": "Lunch", "start": t0 + timedelta(hours=3), "end": t0 + timedelta(hours=3, minutes=45)}]}
    assert hr.net_minutes(att, t0 + timedelta(hours=8)) == 8 * 60 - 45


def teardown_module(_m):
    import asyncio
    from motor.motor_asyncio import AsyncIOMotorClient
    from dotenv import load_dotenv
    load_dotenv("/app/backend/.env")

    async def clean():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        await db.leave_requests.delete_many({"reason": "TEST_"})
        amit = await db.users.find_one({"email": "amit.kumar@acme-demo.in"})
        convs = [str(c["_id"]) async for c in db.ai_conversations.find({"created_at": {"$gte": STARTED}})]
        await db.ai_messages.delete_many({"conversation_id": {"$in": convs}})
        await db.ai_actions.delete_many({"created_at": {"$gte": STARTED}})
        await db.ai_conversations.delete_many({"_id": {"$in": [c for c in [__import__("bson").ObjectId(x) for x in convs]]}})
        await db.users.update_one({"_id": amit["_id"]}, {"$unset": {"whatsapp": ""}})
        await db.expenses.delete_many({"notes": "TEST_"})
        await db.audit_logs.delete_many({"target.name": {"$regex": "^Send reminder to Amit"}})
        await db.forms.delete_many({"name": "TEST_ form"})
        await db.notifications.delete_many({"created_at": {"$gte": STARTED},
                                            "title": {"$regex": "^(Reminder from Arjun|Leave request: Amit|Leave approved|Expense (approved|paid|rejected): Other|Expense: )"}})
    asyncio.run(clean())
