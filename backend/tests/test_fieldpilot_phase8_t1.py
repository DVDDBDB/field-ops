"""Phase 8 T1 tests (public URL): holidays, leave types, approvals demo counts, meeting custom form, report required-field
guard on a TEST meeting, breaks on a TEST checked-in employee, workload preview, Ask AI (Hinglish/toggle/rate), integrations."""
import os
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
load_dotenv("/app/mobile/.env")
B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
PW = "Demo@1234"
CREATED = {"users": [], "meetings": [], "holidays": [], "leave_types": [], "forms": [], "task_types": [], "convs": []}


def tok(email, pw=PW):
    r = requests.post(f"{B}/auth/login", json={"email": email, "password": pw}, timeout=30)
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


@pytest.fixture(scope="module")
def H():
    return {k: tok(e) for k, e in {"amit": "amit.kumar@acme-demo.in", "arjun": "arjun.singh@acme-demo.in", "sneha": "sneha.patil@acme-demo.in",
                                    "admin": "admin@acme-demo.in", "sa": "superadmin@acme-demo.in"}.items()}


# --- workload preview (run first, before TEST user exists) ---
def test_workload_preview(H):
    w = requests.get(f"{B}/workload?date=tomorrow", headers=H["arjun"], timeout=120).json()
    print("WORKLOAD", w.get("message"), [i["line"] for i in w["items"]])
    assert w["items"], "expected demo imbalance recommendation"
    rec = w["items"][0]
    assert rec["from"]["name"] == "Rahul Yadav" and rec["to"]["name"] == "Pooja Verma"
    moves = [{"meeting_id": m["meeting_id"], "to_employee_id": rec["to"]["id"]} for m in rec["moves"]]
    p = requests.post(f"{B}/workload/apply", headers=H["arjun"], json={"moves": moves, "confirm": False}).json()
    assert p["confirm_required"] is True and len(p["changes"]) == len(moves)
    assert all(c["to"] == "Pooja Verma" for c in p["changes"])
    assert requests.get(f"{B}/workload", headers=H["amit"]).status_code == 403


# --- approvals with demo data ---
def test_approvals_demo_counts(H):
    r = requests.get(f"{B}/approvals", headers=H["arjun"]).json()
    print("APPROVALS counts", r["counts"])
    assert r["counts"]["leave"] >= 1 and any(x["employee"]["name"] == "Pooja Verma" for x in r["leave"])
    names = [(e["employee"]["name"], e["type"]) for e in r["expenses"]]
    print("EXP", names)
    assert any("Amit" in n and t == "Food" for n, t in names)
    assert any("Pooja" in n and t.startswith("Parking") for n, t in names)
    assert r["counts"]["total"] == r["counts"]["plans"] + r["counts"]["leave"] + r["counts"]["expenses"]
    assert requests.get(f"{B}/approvals", headers=H["amit"]).status_code == 403


# --- holidays / leave types / task types / forms ---
def test_holidays_leave_types_crud(H):
    hs = requests.get(f"{B}/holidays", headers=H["amit"]).json()
    assert "items" in hs
    d = (date.today() + timedelta(days=300)).isoformat()
    r = requests.post(f"{B}/holidays", headers=H["admin"], json={"date": d, "name": "TEST_ Holiday"})
    assert r.status_code == 201, r.text
    hid = r.json()["id"]
    CREATED["holidays"].append(hid)
    assert any(h["id"] == hid for h in requests.get(f"{B}/holidays", headers=H["admin"]).json()["items"])
    assert requests.post(f"{B}/holidays", headers=H["arjun"], json={"date": d, "name": "TEST_ X"}).status_code == 403
    assert requests.delete(f"{B}/holidays/{hid}", headers=H["admin"]).status_code in (200, 204)
    CREATED["holidays"].remove(hid)
    lt = requests.get(f"{B}/leave-types", headers=H["amit"]).json()["items"]
    assert {"casual", "sick", "earned", "unpaid"} <= {t["key"] for t in lt}
    bal = requests.get(f"{B}/leave/balances", headers=H["amit"]).json()["items"]
    assert all({"key", "used", "remaining"} <= set(b) for b in bal)
    # out-of-scope balance
    assert requests.get(f"{B}/leave/balances?user_id={_uid(H, 'Siddharth')}", headers=H["arjun"]).status_code in (403, 404)


def _uid(H, q):
    r = requests.get(f"{B}/users?q={q}", headers=H["admin"]).json()
    items = r["items"] if isinstance(r, dict) else r
    return items[0]["id"]


def test_task_types_and_installation_form(H):
    tts = requests.get(f"{B}/task-types", headers=H["amit"]).json()["items"]
    assert any(t["is_default"] and t["name"] == "Visit" for t in tts)
    inst = next(t for t in tts if t["name"].startswith("Installation"))
    assert inst["form_id"]
    today = requests.get(f"{B}/meetings", headers=H["amit"]).json()
    items = sorted(today["items"], key=lambda m: m.get("start_time") or "")
    first = items[0]
    f = requests.get(f"{B}/meetings/{first['id']}/form", headers=H["amit"]).json()
    print("AMIT first meeting", first.get("customer_name"), first.get("start_time"), "form:", (f.get("form") or {}).get("name"))
    assert f["form"] and "Installation" in f["form"]["name"]
    labels = [x["label"] for x in f["form"]["fields"]]
    assert "Unit serial number" in labels and "Customer signature" in labels


def test_expense_reports_pdf_xlsx_and_ta_preview(H):
    pdf = requests.get(f"{B}/reports/expenses?range=month&format=pdf", headers=H["admin"])
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    x = requests.get(f"{B}/reports/expenses?range=month&format=xlsx", headers=H["admin"])
    assert x.status_code == 200 and x.content[:2] == b"PK"
    j = requests.get(f"{B}/reports/expenses?range=month", headers=H["arjun"]).json()
    assert all("Siddharth" not in r["employee"] for r in j["rows"])
    y = (date.today() - timedelta(days=1)).isoformat()
    ta = requests.get(f"{B}/expenses/travel-allowance?date={y}", headers=H["amit"]).json()
    print("TA preview", ta)
    if ta["available"]:
        assert ta["rate"] in (4, 10, 4.0, 10.0) and abs(ta["amount"] - round(ta["km"] * ta["rate"], 2)) < 0.01
    fut = requests.post(f"{B}/expenses", headers=H["amit"], json={"type": "Food", "date": (date.today() + timedelta(days=3)).isoformat(), "amount": 5})
    assert fut.status_code == 400
    bad = requests.post(f"{B}/expenses", headers=H["amit"], json={"type": "Food", "date": date.today().isoformat(), "amount": 10, "receipt_file_id": "0" * 24})
    assert bad.json()["detail"] == "Attach a receipt"


# --- TEST employee fixture: create, change pw, consent, check in ---
@pytest.fixture(scope="module")
def emp(H):
    arjun = requests.get(f"{B}/auth/me", headers=H["arjun"]).json()["user"]
    email = f"test_p8_{uuid.uuid4().hex[:6]}@example.com"
    r = requests.post(f"{B}/users", headers=H["admin"], json={"name": "TEST_ P8 Emp", "email": email, "role": "field_employee",
                                                            "region_ids": arjun.get("region_ids", []), "manager_id": arjun["id"]})
    assert r.status_code in (200, 201), r.text
    uid = r.json()["user"]["id"]
    CREATED["users"].append(uid)
    h = tok(email, r.json()["temporary_password"])
    requests.post(f"{B}/auth/change-password", headers=h, json={"current_password": r.json()["temporary_password"], "new_password": "TestP8@12345"})
    h = tok(email, "TestP8@12345")
    requests.post(f"{B}/consent", headers=h, json={})
    ci = requests.post(f"{B}/attendance/check-in", headers=h, json={"lat": 28.6315, "lng": 77.2167, "accuracy": 10, "is_mock": False})
    assert ci.status_code in (200, 201), ci.text
    return {"id": uid, "h": h}


def test_breaks(H, emp):
    h = emp["h"]
    st = requests.get(f"{B}/attendance/break", headers=h).json()
    assert st["on_break"] is False and st["max_break_min"] == 60
    assert requests.post(f"{B}/attendance/break/end", headers=h).json()["detail"] == "You're not on a break"
    assert requests.post(f"{B}/attendance/break/start", headers=h, json={"kind": "Nap"}).status_code == 400
    s = requests.post(f"{B}/attendance/break/start", headers=h, json={"kind": "Tea"}).json()
    assert s["on_break"] is True and s["kind"] == "Tea"
    assert requests.post(f"{B}/attendance/break/start", headers=h, json={"kind": "Lunch"}).json()["detail"] == "You're already on a break"
    e = requests.post(f"{B}/attendance/break/end", headers=h).json()
    assert e["on_break"] is False and len(e["breaks"]) == 1 and e["breaks"][0]["end"]
    # FE without check-in (Amit not checked in? only assert message if 400)
    r = requests.post(f"{B}/attendance/break/start", headers=H["sneha"], json={"kind": "Tea"})
    assert r.status_code == 400


def test_report_custom_form_required(H, emp):
    tts = requests.get(f"{B}/task-types", headers=H["admin"]).json()["items"]
    inst = next(t for t in tts if t["name"].startswith("Installation"))
    cust = requests.get(f"{B}/customers?q=Jangpura", headers=H["arjun"]).json()
    c = (cust["items"] if isinstance(cust, dict) else cust)[0]
    cd = requests.get(f"{B}/customers/{c['id']}", headers=H["arjun"]).json()
    site = cd["sites"][0]
    start = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30 + 60)).strftime("%H:%M")
    m = requests.post(f"{B}/meetings", headers=H["arjun"], json={"customer_id": c["id"], "site_id": site["id"], "purpose": "TEST_ install",
                                                                  "date": date.today().isoformat(), "start_time": start, "duration_min": 30,
                                                                  "employee_id": emp["id"], "task_type_id": inst["id"], "confirm_overlap": True})
    assert m.status_code == 201, m.text
    mid = m.json()["id"]
    CREATED["meetings"].append(mid)
    form = requests.get(f"{B}/meetings/{mid}/form", headers=emp["h"]).json()
    assert form["form"] and form["submitted"] is False
    a = requests.post(f"{B}/meetings/{mid}/arrive", headers=emp["h"], json={"lat": site["lat"], "lng": site["lng"], "accuracy": 10})
    assert a.status_code == 200, a.text
    body = {"notes": "TEST_ notes", "outcome": next(iter(["interested"])), "custom_answers": {"units": 2, "kind": "New"}}
    r = requests.post(f"{B}/meetings/{mid}/report", headers=emp["h"], json=body)
    if r.status_code == 422:
        body["outcome"] = "completed"
        r = requests.post(f"{B}/meetings/{mid}/report", headers=emp["h"], json=body)
    print("REPORT missing", r.status_code, r.text[:200])
    assert r.status_code == 400 and r.json()["detail"] == "Fill in Unit serial number"
    body["custom_answers"] = {"serial": "TEST_SN1", "units": 2, "kind": "New"}
    r = requests.post(f"{B}/meetings/{mid}/report", headers=emp["h"], json=body)
    assert r.json()["detail"] == "Fill in Customer signature"
    body["custom_answers"]["kind"] = "Bogus"
    body["custom_answers"]["sign"] = "abc"
    r = requests.post(f"{B}/meetings/{mid}/report", headers=emp["h"], json=body)
    assert r.status_code == 400 and "valid option" in r.json()["detail"]


# --- Ask AI ---
def test_ask_ai_scope_and_hinglish(H):
    r = requests.post(f"{B}/ask-ai/messages", headers=H["arjun"], json={"text": "Where is Siddharth?"}, timeout=180).json()
    CREATED["convs"].append(("arjun", r.get("conversation_id")))
    print("SID:", r["answer"]["text"])
    assert r["answer"]["text"] == "I couldn't find Siddharth in your team"
    r = requests.post(f"{B}/ask-ai/messages", headers=H["arjun"], json={"text": "Aaj Pooja ke kitne visits hain?"}, timeout=180).json()
    CREATED["convs"].append(("arjun", r.get("conversation_id")))
    print("HINGLISH:", r["answer"]["text"][:300], "cards:", len(r["answer"]["cards"]))
    assert r["answer"]["text"] and r["answer"]["text"] != "AI assistant is unavailable right now"


def test_ask_ai_action_cancel(H):
    r = requests.post(f"{B}/ask-ai/messages", headers=H["arjun"], json={"text": "Remind Amit to submit his reports"}, timeout=180).json()
    CREATED["convs"].append(("arjun", r.get("conversation_id")))
    acts = r["answer"]["actions"]
    print("ACT", acts)
    assert acts and acts[0]["status"] == "pending"
    aid = acts[0]["id"]
    assert requests.post(f"{B}/ask-ai/actions/{aid}/cancel", headers=H["sneha"]).status_code == 409
    assert requests.post(f"{B}/ask-ai/actions/{aid}/cancel", headers=H["arjun"]).json()["status"] == "cancelled"
    assert requests.post(f"{B}/ask-ai/actions/{aid}/confirm", headers=H["arjun"]).status_code == 409


def test_ask_ai_toggle_and_rate(H):
    try:
        assert requests.put(f"{B}/tracking/settings", headers=H["admin"], json={"ai_features": {"ask_ai": False}}).status_code == 403
        assert requests.put(f"{B}/tracking/settings", headers=H["sa"], json={"ai_features": {"ask_ai": False}}).status_code == 200
        st = requests.get(f"{B}/ask-ai/status", headers=H["amit"]).json()
        assert st["enabled"] is False
        m = requests.post(f"{B}/ask-ai/messages", headers=H["amit"], json={"text": "hi"}).json()
        assert m.get("unavailable") and m["message"] == "AI assistant is unavailable right now"
    finally:
        requests.put(f"{B}/tracking/settings", headers=H["sa"], json={"ai_features": {"ask_ai": True}})
    assert requests.get(f"{B}/ask-ai/status", headers=H["amit"]).json()["enabled"] is True
    try:
        requests.put(f"{B}/tracking/settings", headers=H["admin"], json={"ask_ai_rate_per_hour": 1})
        lim = requests.post(f"{B}/ask-ai/messages", headers=H["arjun"], json={"text": "hi"}, timeout=120).json()
        assert lim.get("rate_limited") and lim["message"].startswith("You've reached the Ask AI limit for now. Try again in ")
        assert lim["message"].endswith(" minutes.")
    finally:
        requests.put(f"{B}/tracking/settings", headers=H["admin"], json={"ask_ai_rate_per_hour": 30})
    assert requests.get(f"{B}/ask-ai/status", headers=H["arjun"]).json()["limit_per_hour"] == 30


# --- integrations ---
def test_integrations(H):
    st = requests.get(f"{B}/integrations", headers=H["admin"]).json()
    print("INTEGRATIONS", st)
    assert requests.get(f"{B}/integrations", headers=H["arjun"]).status_code == 403
    before_connected = (st.get("whatsapp") or {}).get("connected")
    put = requests.put(f"{B}/integrations/whatsapp", headers=H["admin"], json={"phone_number_id": "TEST_123", "access_token": "TESTTOKENabcdef123456"})
    print("WA PUT", put.status_code, put.text[:300])
    if put.status_code == 200:
        assert "TESTTOKENabcdef123456" not in put.text
        if not before_connected:
            requests.delete(f"{B}/integrations/whatsapp", headers=H["admin"])
    ok = requests.put(f"{B}/me/whatsapp", headers=H["amit"], json={"phone": "+919876543210", "opt_in": False})
    print("ME WA", ok.status_code, ok.text[:200])
    assert ok.status_code == 200
    g = requests.post(f"{B}/me/google-calendar/connect", headers=H["amit"])
    assert g.status_code == 400


def teardown_module(_m):
    import asyncio
    from bson import ObjectId
    from motor.motor_asyncio import AsyncIOMotorClient

    async def clean():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        for mid in CREATED["meetings"]:
            await db.meetings.delete_one({"_id": ObjectId(mid)})
        for uid in CREATED["users"]:
            await db.attendance.delete_many({"user_id": uid})
            await db.sessions.delete_many({"user_id": uid})
            await db.location_points.delete_many({"user_id": uid})
            await db.consents.delete_many({"user_id": uid})
            await db.users.delete_one({"_id": ObjectId(uid)})
        for hid in CREATED["holidays"]:
            await db.holidays.delete_one({"_id": ObjectId(hid)})
        for _, cid in CREATED["convs"]:
            if cid:
                await db.ai_messages.delete_many({"conversation_id": cid})
                await db.ai_conversations.delete_one({"_id": ObjectId(cid)})
    asyncio.run(clean())
