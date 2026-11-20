"""Iteration 15 retest of iteration_14 fixes (public URL): per-employee travel_mode TA rate, number guard (2.0==2),
Ask AI latest-language reply + Pooja pending leave, WhatsApp connected only after test, me/whatsapp validation,
task-types 404, photo/signature file-id guard, expense report by_status approved amounts, workload area label."""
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
CREATED = {"users": [], "meetings": [], "convs": []}
STARTED = datetime.now(timezone.utc)
TRAVEL_MODE_IN_GET = []


def tok(email, pw=PW):
    r = requests.post(f"{B}/auth/login", json={"email": email, "password": pw}, timeout=30)
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


@pytest.fixture(scope="module")
def H():
    return {k: tok(e) for k, e in {"amit": "amit.kumar@acme-demo.in", "arjun": "arjun.singh@acme-demo.in",
                                    "admin": "admin@acme-demo.in", "sa": "superadmin@acme-demo.in"}.items()}


@pytest.fixture(scope="module")
def emp(H):
    arjun = requests.get(f"{B}/auth/me", headers=H["arjun"]).json()["user"]
    email = f"test_i15_{uuid.uuid4().hex[:6]}@example.com"
    r = requests.post(f"{B}/users", headers=H["admin"], json={"name": "TEST_ I15 Emp", "email": email, "role": "field_employee",
                                                            "region_ids": arjun.get("region_ids", []), "manager_id": arjun["id"]})
    assert r.status_code in (200, 201), r.text
    uid = r.json()["user"]["id"]
    CREATED["users"].append(uid)
    tp = r.json()["temporary_password"]
    h = tok(email, tp)
    requests.post(f"{B}/auth/change-password", headers=h, json={"current_password": tp, "new_password": "TestI15@12345"})
    h = tok(email, "TestI15@12345")
    requests.post(f"{B}/consent", headers=h, json={})
    ci = requests.post(f"{B}/attendance/check-in", headers=h, json={"lat": 28.6315, "lng": 77.2167, "accuracy": 10, "is_mock": False})
    assert ci.status_code in (200, 201), ci.text
    now = datetime.now(timezone.utc)
    pts = [{"client_point_id": f"i15-{uuid.uuid4().hex[:8]}", "lat": 28.6315 + i * 0.01, "lng": 77.2167, "accuracy": 10,
            "recorded_at": (now - timedelta(minutes=30 - i * 5)).isoformat().replace("+00:00", "Z"), "is_mock": False} for i in range(5)]
    p = requests.post(f"{B}/tracking/points", headers=h, json={"points": pts})
    print("POINTS", p.status_code, p.text[:200])
    return {"id": uid, "h": h}


# --- HIGH 1: travel allowance per-employee vehicle ---
def test_ta_default_two_wheeler_then_car(H, emp):
    today = requests.get(f"{B}/attendance/today", headers=emp["h"]).json().get("date") or date.today().isoformat()
    u = requests.get(f"{B}/users/{emp['id']}", headers=H["admin"]).json()
    u = u.get("user", u)
    print("USER travel_mode", u.get("travel_mode"))
    ta = requests.get(f"{B}/expenses/travel-allowance?date={today}", headers=emp["h"]).json()
    print("TA default", ta)
    assert ta["available"] is True, ta
    assert ta["rate"] == 4 and ta["travel_mode"] == "two_wheeler"
    assert abs(ta["amount"] - round(ta["km"] * 4, 2)) < 0.01
    bad = requests.patch(f"{B}/users/{emp['id']}", headers=H["admin"], json={"travel_mode": "bus"})
    assert bad.status_code == 400 and bad.json()["detail"] == "Vehicle must be two_wheeler or car"
    ok = requests.patch(f"{B}/users/{emp['id']}", headers=H["admin"], json={"travel_mode": "car"})
    assert ok.status_code == 200, ok.text
    u = requests.get(f"{B}/users/{emp['id']}", headers=H["admin"]).json()
    u = u.get("user", u)
    print("GET user travel_mode after PATCH car:", u.get("travel_mode"))
    TRAVEL_MODE_IN_GET.append(u.get("travel_mode"))
    ta2 = requests.get(f"{B}/expenses/travel-allowance?date={today}", headers=emp["h"]).json()
    print("TA car", ta2)
    assert ta2["rate"] == 10 and ta2["travel_mode"] == "car" and abs(ta2["amount"] - round(ta2["km"] * 10, 2)) < 0.01
    back = requests.patch(f"{B}/users/{emp['id']}", headers=H["admin"], json={"travel_mode": "two_wheeler"})
    assert back.status_code == 200
    assert requests.get(f"{B}/expenses/travel-allowance?date={today}", headers=emp["h"]).json()["rate"] == 4


def test_user_get_exposes_travel_mode():
    assert TRAVEL_MODE_IN_GET and TRAVEL_MODE_IN_GET[0] == "car", "GET /users/{id} does not return travel_mode"


def test_ta_demo_amit_two_wheeler(H):
    y = (date.today() - timedelta(days=1)).isoformat()
    ta = requests.get(f"{B}/expenses/travel-allowance?date={y}", headers=H["amit"]).json()
    print("AMIT TA", ta)
    if ta["available"]:
        assert ta["rate"] == 4 and ta["travel_mode"] == "two_wheeler"


# --- HIGH 2: number guard normalisation ---
def test_numbers_in_normalises():
    import sys
    sys.path.insert(0, "/app/backend")
    from services.ai_plan import numbers_in
    assert numbers_in("2.0 days") == numbers_in("2 days")
    assert numbers_in("2.50") == numbers_in("2.5")
    assert numbers_in('{"days": 2.0}') >= numbers_in("Pooja has 2 days")
    assert numbers_in("10.0") == {"10"} and numbers_in("100") == {"100"}


def test_ask_ai_pending_leave_real_answer(H):
    r = requests.post(f"{B}/ask-ai/messages", headers=H["arjun"], json={"text": "Who has pending leave requests?"}, timeout=180).json()
    CREATED["convs"].append(r.get("conversation_id"))
    t = r["answer"]["text"]
    print("LEAVE ANSWER:", t, "cards:", len(r["answer"].get("cards") or []))
    assert t.strip() != "Here's what I found." and "Pooja" in t


# --- MEDIUM: language of latest question ---
def test_ask_ai_latest_language_english(H):
    r = requests.post(f"{B}/ask-ai/messages", headers=H["arjun"], json={"text": "Aaj Pooja ke kitne visits hain?"}, timeout=180).json()
    cid = r.get("conversation_id")
    CREATED["convs"].append(cid)
    print("HINGLISH:", r["answer"]["text"])
    r2 = requests.post(f"{B}/ask-ai/messages", headers=H["arjun"], json={"text": "How many visits does Rahul have today?", "conversation_id": cid},
                       timeout=180).json()
    t = r2["answer"]["text"]
    print("ENGLISH FOLLOW-UP:", t)
    hinglish = {"hain", "kitne", "aaj", "ke", "hai", "unke", "mein", "aur"}
    words = {w.strip(".,!?").lower() for w in t.split()}
    assert not (words & hinglish), f"Hinglish words in English reply: {words & hinglish}"


# --- MINOR: WhatsApp connected only after successful test ---
def test_whatsapp_save_not_connected(H):
    st = requests.get(f"{B}/integrations", headers=H["admin"]).json()
    had = bool((st.get("whatsapp") or {}).get("phone_number_id"))
    if had:
        pytest.skip("Existing WhatsApp config; not touching it")
    try:
        put = requests.put(f"{B}/integrations/whatsapp", headers=H["admin"], json={"phone_number_id": "TEST_123", "waba_id": "TEST_WABA", "access_token": "TESTTOKENabcdef123456"})
        print("WA PUT", put.status_code, put.text[:300])
        assert put.status_code == 200 and put.json()["connected"] is False
        t = requests.post(f"{B}/integrations/whatsapp/test", headers=H["admin"], timeout=60).json()
        print("WA TEST", t)
        assert t["ok"] is False
        st2 = requests.get(f"{B}/integrations", headers=H["admin"]).json()["whatsapp"]
        assert st2["connected"] is False
        assert requests.get(f"{B}/me/whatsapp", headers=H["amit"]).json()["available"] is False
    finally:
        requests.delete(f"{B}/integrations/whatsapp", headers=H["admin"])


def test_me_whatsapp_validates_with_opt_out(emp):
    bad = requests.put(f"{B}/me/whatsapp", headers=emp["h"], json={"phone": "12345", "opt_in": False})
    assert bad.status_code == 400 and bad.json()["detail"] == "Enter an Indian mobile number starting with +91"
    ok = requests.put(f"{B}/me/whatsapp", headers=emp["h"], json={"phone": "", "opt_in": False})
    assert ok.status_code == 200


def test_task_type_patch_unknown_404(H):
    for tid in ("0" * 24, "unknown"):
        r = requests.patch(f"{B}/task-types/{tid}", headers=H["admin"], json={"name": "TEST_ x", "colour": "#000000", "default_duration": 30})
        print("TT PATCH", tid, r.status_code, r.text[:150])
        assert r.status_code == 404


def test_signature_must_be_file_id(H, emp):
    tts = requests.get(f"{B}/task-types", headers=H["admin"]).json()["items"]
    inst = next(t for t in tts if t["name"].startswith("Installation"))
    cust = requests.get(f"{B}/customers?q=Jangpura", headers=H["arjun"]).json()
    c = (cust["items"] if isinstance(cust, dict) else cust)[0]
    site = requests.get(f"{B}/customers/{c['id']}", headers=H["arjun"]).json()["sites"][0]
    start = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30 + 90)).strftime("%H:%M")
    m = requests.post(f"{B}/meetings", headers=H["arjun"], json={"customer_id": c["id"], "site_id": site["id"], "purpose": "TEST_ i15 install",
                                                                  "date": date.today().isoformat(), "start_time": start, "duration_min": 30,
                                                                  "employee_id": emp["id"], "task_type_id": inst["id"], "confirm_overlap": True})
    assert m.status_code == 201, m.text
    mid = m.json()["id"]
    CREATED["meetings"].append(mid)
    a = requests.post(f"{B}/meetings/{mid}/arrive", headers=emp["h"], json={"lat": site["lat"], "lng": site["lng"], "accuracy": 10})
    assert a.status_code == 200, a.text
    body = {"notes": "TEST_ notes", "outcome": "interested", "custom_answers": {"serial": "TEST_SN1", "units": 2, "kind": "New", "sign": "0" * 24}}
    r = requests.post(f"{B}/meetings/{mid}/report", headers=emp["h"], json=body)
    if r.status_code == 422:
        body["outcome"] = "completed"
        r = requests.post(f"{B}/meetings/{mid}/report", headers=emp["h"], json=body)
    print("SIGN", r.status_code, r.text[:200])
    assert r.status_code == 400 and r.json()["detail"] == "Attach Customer signature again"


def test_expense_report_by_status_uses_approved(H):
    j = requests.get(f"{B}/reports/expenses?range=month", headers=H["admin"]).json()
    print("BY_STATUS", j.get("by_status"))
    print("COLUMNS", j.get("columns"))
    rows = j["rows"]
    exp = {}
    for r in rows:
        st = r["status"].lower()
        amt = r["approved_amount"] if st in ("approved", "paid") and r.get("approved_amount") is not None else r["amount"]
        exp[st] = exp.get(st, 0) + amt
    bs = {k.lower(): v for k, v in j["by_status"].items()}
    for k, v in exp.items():
        got = bs.get(k)
        got = got.get("amount", got) if isinstance(got, dict) else got
        assert abs(float(got) - v) < 0.01, (k, got, v)


def test_workload_area_label(H):
    w = requests.get(f"{B}/workload?date=tomorrow", headers=H["arjun"], timeout=120).json()
    for i in w["items"]:
        print("WL", i.get("line"), "| area:", i.get("area"))
    assert w["items"] and w["items"][0].get("area")


def teardown_module(_m):
    import asyncio
    from bson import ObjectId
    from motor.motor_asyncio import AsyncIOMotorClient

    async def clean():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        for mid in CREATED["meetings"]:
            await db.meetings.delete_one({"_id": ObjectId(mid)})
            await db.notifications.delete_many({"created_at": {"$gte": STARTED}, "data.meeting_id": mid})
        for uid in CREATED["users"]:
            for col in ("attendance", "sessions", "location_points", "consents", "notifications"):
                await db[col].delete_many({"user_id": uid})
            await db.users.delete_one({"_id": ObjectId(uid)})
        for cid in CREATED["convs"]:
            if cid:
                await db.ai_messages.delete_many({"conversation_id": cid})
                await db.ai_actions.delete_many({"conversation_id": cid})
                await db.ai_conversations.delete_one({"_id": ObjectId(cid)})
    asyncio.run(clean())
