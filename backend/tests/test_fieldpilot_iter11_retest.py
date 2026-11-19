"""Iteration 11 retest: overview overdue scope (Fix 3), org delete/duplicate 409 (Fix 4), light Phase 6 regression.
All demo-company data created here is TEST_-prefixed and removed by id."""
import asyncio
import datetime as dt
import os
import uuid

import pytest
import requests
from bson import ObjectId
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
load_dotenv("/app/mobile/.env")
B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
PW = "Demo@1234"


def H(email, web=False):
    r = requests.post(f"{B}/auth/login", json={"email": email, "password": PW}, headers={"X-Client": "web"} if web else {})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}, r.json()


def run(coro):
    async def wrap():
        db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
        return await coro(db)
    return asyncio.run(wrap())


# --- Fix 3: overview overdue_follow_ups excludes caller only when narrowed
def test_overview_overdue_excludes_caller_when_narrowed():
    h, me = H("sneha.patil@acme-demo.in", web=True)
    uid, cid = me["user"]["id"], me["company"]["id"]
    sid = requests.get(f"{B}/users?q=siddharth", headers=h).json()
    sid = (sid.get("items") if isinstance(sid, dict) else sid)[0]["id"]

    def ov(q=""):
        r = requests.get(f"{B}/web/overview?range=today{q}", headers=h)
        assert r.status_code == 200, r.text
        return r.json()["kpis"]["overdue_follow_ups"]

    base_all, base_emp, base_sup = ov(), ov(f"&employee_id={sid}"), ov(f"&supervisor_id={uid}")

    async def ins(db):
        now = dt.datetime.utcnow()
        return (await db.follow_ups.insert_one({"company_id": cid, "responsible_id": uid, "title": "TEST_ overdue iter11",
                                                "status": "open", "due_at": now - dt.timedelta(days=1), "created_at": now})).inserted_id
    fid = run(ins)
    try:
        assert ov() == base_all + 1, "unfiltered must include caller's own overdue follow-up"
        assert ov(f"&employee_id={sid}") == base_emp, "employee filter must not include caller's follow-up"
        assert ov(f"&supervisor_id={uid}") == base_sup, "supervisor filter must not include caller's follow-up"
    finally:
        async def rm(db):
            await db.follow_ups.delete_one({"_id": fid})
        run(rm)


# --- Fix 4: branches/departments duplicate + delete-with-people 409
@pytest.mark.parametrize("kind,label", [("branches", "branch"), ("departments", "department")])
def test_org_unit_delete_blocked_with_people(kind, label):
    h, _ = H("admin@acme-demo.in", web=True)
    sneha_h, sneha = H("sneha.patil@acme-demo.in")
    name = f"TEST_ {label} {uuid.uuid4().hex[:6]}"
    r = requests.post(f"{B}/org/{kind}", json={"name": name, "city": "Mumbai"}, headers=h)
    assert r.status_code in (200, 201), r.text
    unit = r.json().get("id") or r.json().get(label, {}).get("id")
    uid = None
    try:
        d = requests.post(f"{B}/org/{kind}", json={"name": name}, headers=h)
        assert d.status_code == 409 and "already exists" in d.json()["detail"], d.text
        email = f"test_iter11_{uuid.uuid4().hex[:6]}@example.com"
        u = requests.post(f"{B}/users", headers=h, json={"name": "TEST_ iter11 person", "email": email, "role": "field_employee",
                                                        "manager_id": sneha["user"]["id"], f"{label}_id": unit})
        assert u.status_code in (200, 201), u.text
        uj = u.json()
        uid = uj.get("id") or uj.get("user", {}).get("id")
        lst = requests.get(f"{B}/users?{label}_id={unit}", headers=h).json()
        lst = lst.get("items") if isinstance(lst, dict) else lst
        assert [x["id"] for x in lst] == [uid]
        dl = requests.delete(f"{B}/org/{kind}/{unit}", headers=h)
        assert dl.status_code == 409 and dl.json()["detail"] == f"Move the 1 people in this {label} first", dl.text
        p = requests.patch(f"{B}/users/{uid}", headers=h, json={f"{label}_id": None})
        assert p.status_code == 200, p.text
        dl = requests.delete(f"{B}/org/{kind}/{unit}", headers=h)
        assert dl.status_code == 200, dl.text
        unit = None
    finally:
        if uid:
            requests.post(f"{B}/users/{uid}/deactivate", headers=h)

            async def rmu(db):
                await db.users.delete_one({"_id": ObjectId(uid)})
                await db.sessions.delete_many({"user_id": uid})
                await db.notifications.delete_many({"user_id": uid})
            run(rmu)
        if unit:
            requests.delete(f"{B}/org/{kind}/{unit}", headers=h)


# --- Regression: web endpoints
def test_regression_web_endpoints():
    h, _ = H("admin@acme-demo.in", web=True)
    sid = requests.get(f"{B}/users?q=siddharth", headers=h).json()
    sid = (sid.get("items") if isinstance(sid, dict) else sid)[0]["id"]
    r = requests.get(f"{B}/web/employees/{sid}/360", headers=h)
    assert r.status_code == 200 and "attendance_30_days" in r.json(), r.text
    v = requests.get(f"{B}/web/visits?tab=planned&range=week", headers=h)
    assert v.status_code == 200 and "counts" in v.json() and "items" in v.json()
    for k in ("meetings", "customers", "people"):
        t = requests.get(f"{B}/imports/{k}/template", headers=h)
        assert t.status_code == 200 and t.content[:2] == b"PK"
    for k in ("attendance", "visits", "follow-ups", "travel"):
        j = requests.get(f"{B}/reports/{k}?range=week", headers=h)
        assert j.status_code == 200 and "totals" in j.json()
    fe = requests.post(f"{B}/auth/login", json={"email": "amit.kumar@acme-demo.in", "password": PW}, headers={"X-Client": "web"})
    assert fe.status_code == 403 and fe.json()["detail"] == "The web dashboard is for managers. Please use the FieldPilot mobile app."


def test_regression_theme_roundtrip():
    h, me = H("rm.north@acme-demo.in")
    orig = me["user"].get("theme") or "system"
    try:
        assert requests.put(f"{B}/auth/me/preferences", json={"theme": "dark"}, headers=h).json()["theme"] == "dark"
        assert requests.get(f"{B}/auth/me", headers=h).json()["user"]["theme"] == "dark"
        assert requests.put(f"{B}/auth/me/preferences", json={"theme": "neon"}, headers=h).status_code in (400, 422)
    finally:
        requests.put(f"{B}/auth/me/preferences", json={"theme": orig}, headers=h)


def test_regression_ai_toggle_reflected_in_me():
    h, _ = H("superadmin@acme-demo.in")
    try:
        r = requests.put(f"{B}/tracking/settings", json={"ai_features": {"plan_ai": False}}, headers=h)
        assert r.status_code == 200, r.text
        me = requests.get(f"{B}/auth/me", headers=h).json()
        assert me["company"]["ai_features"]["plan_ai"] is False
        adm, _ = H("admin@acme-demo.in")
        assert requests.put(f"{B}/tracking/settings", json={"ai_features": {"plan_ai": True}}, headers=adm).status_code == 403
    finally:
        requests.put(f"{B}/tracking/settings", json={"ai_features": {k: True for k in
                     ("why_order", "plan_ai", "dispatch_reason", "fill_ai", "follow_up_suggestions")}}, headers=h)
    assert all(requests.get(f"{B}/auth/me", headers=h).json()["company"]["ai_features"].values())
