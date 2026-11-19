"""Iteration 13 retest (Phase 7 action items): tenant-scoped test hooks, remind deep link w/ item, analytics 'due',
summary hours for a past day without check-out."""
import asyncio
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", "mobile", ".env"))
B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
PW = "Demo@1234"


def _db():
    from pymongo import MongoClient
    return MongoClient(os.environ["MONGO_URL"], tz_aware=True)[os.environ["DB_NAME"]]


def login(email, pw=PW):
    d = requests.post(f"{B}/auth/login", json={"email": email, "password": pw}).json()
    return {"Authorization": f"Bearer {d['token']}"}, d["user"]["id"]


@pytest.fixture(scope="module")
def S():
    s = {k: login(e) for k, e in {"adm": "admin@acme-demo.in", "sup": "sneha.patil@acme-demo.in",
                                     "sid": "siddharth.joshi@acme-demo.in"}.items()}
    yield s
    requests.post(f"{B}/admin/test/push-mode", headers=s["adm"][0], json={"mode": "expo"})
    requests.post(f"{B}/admin/test/fake-routes", headers=s["adm"][0], json={"enabled": False})


@pytest.fixture(scope="module")
def T():
    """Second (throwaway) company registered through the public API + one FE."""
    from bson import ObjectId
    from core.security import hash_password
    from core.models import utcnow
    db = _db()
    em = f"test_i13_sa_{uuid.uuid4().hex[:6]}@example.com"
    r = requests.post(f"{B}/auth/register-company", json={"company_name": "TEST_ I13 Co", "name": "TEST_ SA", "email": em, "password": PW})
    assert r.status_code == 200, r.text
    cid = r.json()["company"]["id"]
    fe = db.users.insert_one({"company_id": cid, "status": "active", "password_hash": hash_password(PW), "must_change_password": False,
                              "created_at": utcnow(), "name": "TEST_ I13 Fe", "email": f"i13fe_{cid}@example.com",
                              "role": "field_employee"}).inserted_id
    t = {"cid": cid, "sa": {"Authorization": f"Bearer {r.json()['token']}"}, "fe_id": str(fe), "fe": login(f"i13fe_{cid}@example.com")}
    yield t
    requests.post(f"{B}/admin/test/push-mode", headers=t["sa"], json={"mode": "expo"})
    requests.post(f"{B}/admin/test/fake-routes", headers=t["sa"], json={"enabled": False})
    nids = [str(n["_id"]) for n in db.notifications.find({"company_id": cid}, {"_id": 1})]
    db.deliveries.delete_many({"notification_id": {"$in": nids}})
    for coll in ("exceptions", "notifications", "follow_ups", "users", "sessions", "audit_logs", "audit", "summaries",
                 "push_tokens", "push_outbox", "attendance"):
        db[coll].delete_many({"company_id": cid})
    db.attendance.delete_many({"user_id": str(fe)})
    db.companies.delete_one({"_id": ObjectId(cid)})


def _wait_outbox(h, uid, needle, n=1):
    items = []
    for _ in range(25):
        items = [i for i in requests.get(f"{B}/admin/test/push-outbox", headers=h, params={"user_id": uid}).json()["items"] if needle in i["title"]]
        if len(items) >= n:
            break
        time.sleep(0.3)
    return items


# Tenant-scoped push capture / outbox / deliveries
def test_push_mode_is_per_company(S, T):
    db = _db()
    adm, sup, (_, sid_id) = S["adm"][0], S["sup"][0], S["sid"]
    tok = f"ExponentPushToken[TEST_i13_{uuid.uuid4().hex[:6]}]"
    fe_tok = f"ExponentPushToken[TEST_i13fe_{uuid.uuid4().hex[:6]}]"
    try:
        r = requests.post(f"{B}/admin/test/push-mode", headers=T["sa"], json={"mode": "capture"}).json()
        assert r == {"mode": "capture", "scope": "this company only"}, r
        # demo company still expo
        assert requests.get(f"{B}/admin/test/push-outbox", headers=adm).json()["mode"] == "expo"
        # demo push should go to Expo, NOT the outbox
        requests.post(f"{B}/push/tokens", headers=S["sid"][0], json={"token": tok, "platform": "ios"})
        requests.post(f"{B}/assistant/remind", headers=sup, json={"employee_id": sid_id, "message": "TEST_ i13 iso"})
        time.sleep(4)
        assert not db.push_outbox.find_one({"to": tok}), "demo push captured while only throwaway company is in capture mode"
        n = db.notifications.find_one({"user_id": sid_id, "title": {"$regex": "TEST_ i13 iso"}})
        assert n
        dl = {d["channel"]: d["status"] for d in db.deliveries.find({"notification_id": str(n["_id"])})}
        print("demo delivery (expo mode):", dl)
        assert dl.get("push") in ("sent", "failed")
        # throwaway SA cannot read the demo notification deliveries
        assert requests.get(f"{B}/admin/test/deliveries/{n['_id']}", headers=T["sa"]).status_code == 404
        assert requests.get(f"{B}/admin/test/deliveries/{n['_id']}", headers=adm).status_code == 200
        # throwaway FE push is captured in throwaway outbox only
        requests.post(f"{B}/push/tokens", headers=T["fe"][0], json={"token": fe_tok, "platform": "android"})
        from core.models import utcnow
        # create a notification for the FE via remind from the throwaway SA
        rr = requests.post(f"{B}/assistant/remind", headers=T["sa"], json={"employee_id": T["fe_id"], "message": "TEST_ i13 fe"})
        assert rr.status_code == 200, rr.text
        items = _wait_outbox(T["sa"], T["fe_id"], "TEST_ i13 fe")
        assert items and items[0]["to"] == fe_tok
        assert items[0]["data"]["link"]["type"] == "plan" and items[0]["data"]["url"].startswith(f"/plan?employee={T['fe_id']}")
        # demo admin outbox never shows the throwaway rows; throwaway outbox never shows demo rows
        assert not [i for i in requests.get(f"{B}/admin/test/push-outbox", headers=adm).json()["items"] if i["to"] == fe_tok]
        foreign = requests.get(f"{B}/admin/test/push-outbox", headers=T["sa"], params={"user_id": sid_id}).json()
        assert foreign["items"] == [] and foreign["tokens"] == [], foreign
        all_t = requests.get(f"{B}/admin/test/push-outbox", headers=T["sa"]).json()["items"]
        assert all(i["to"] == fe_tok for i in all_t), all_t
        nfe = db.notifications.find_one({"user_id": T["fe_id"], "title": {"$regex": "TEST_ i13 fe"}})
        assert requests.get(f"{B}/admin/test/deliveries/{nfe['_id']}", headers=adm).status_code == 404
        assert requests.get(f"{B}/admin/test/deliveries/{nfe['_id']}", headers=T["sa"]).json()["items"]
    finally:
        requests.post(f"{B}/admin/test/push-mode", headers=T["sa"], json={"mode": "expo"})
        ids = [str(x["_id"]) for x in db.notifications.find({"user_id": sid_id, "title": {"$regex": "TEST_ i13"}}, {"_id": 1})]
        db.deliveries.delete_many({"notification_id": {"$in": ids}})
        db.notifications.delete_many({"user_id": sid_id, "title": {"$regex": "TEST_ i13"}})
        db.push_tokens.delete_many({"token": {"$in": [tok, fe_tok]}})
        db.push_outbox.delete_many({"to": {"$in": [tok, fe_tok]}})


def test_demo_capture_does_not_capture_other_company(S, T):
    db = _db()
    fe_tok = f"ExponentPushToken[TEST_i13b_{uuid.uuid4().hex[:6]}]"
    try:
        assert requests.post(f"{B}/admin/test/push-mode", headers=S["adm"][0], json={"mode": "capture"}).json()["mode"] == "capture"
        assert requests.get(f"{B}/admin/test/push-outbox", headers=T["sa"]).json()["mode"] == "expo"
        requests.post(f"{B}/push/tokens", headers=T["fe"][0], json={"token": fe_tok, "platform": "android"})
        requests.post(f"{B}/assistant/remind", headers=T["sa"], json={"employee_id": T["fe_id"], "message": "TEST_ i13 rev"})
        time.sleep(4)
        assert not db.push_outbox.find_one({"to": fe_tok})
    finally:
        requests.post(f"{B}/admin/test/push-mode", headers=S["adm"][0], json={"mode": "expo"})
        db.push_tokens.delete_many({"token": fe_tok})
        db.push_outbox.delete_many({"to": fe_tok})


def test_fake_routes_per_company(S, T):
    r = requests.post(f"{B}/admin/test/fake-routes", headers=T["sa"], json={"enabled": True, "kmh": 20})
    try:
        assert r.status_code == 200 and "other tenants are unaffected" in r.json()["note"], r.text
        p = requests.get(f"{B}/plans/{S['sid'][1]}/today/prediction", headers=S["sup"][0]).json()
        print("demo prediction while throwaway fake-routes on:", p)
        assert p.get("available") is False, p
        j = requests.post(f"{B}/admin/test/run-job", headers=T["sa"], json={"job": "predictive"})
        assert j.status_code == 200, j.text
    finally:
        requests.post(f"{B}/admin/test/fake-routes", headers=T["sa"], json={"enabled": False})


def test_predictive_job_only_clears_own_company_state(S, T):
    db = _db()
    sid_id = S["sid"][1]
    marker = {"_id": f"TEST_i13_state_{uuid.uuid4().hex[:6]}"}
    had = db.predict_state.find_one({"_id": sid_id})
    db.predict_state.insert_one({**marker, "at": datetime.now(timezone.utc)})
    try:
        requests.post(f"{B}/admin/test/run-job", headers=T["sa"], json={"job": "predictive"})
        assert db.predict_state.find_one(marker), "foreign predict_state cleared by another company's job"
        if had:
            assert db.predict_state.find_one({"_id": sid_id}), "demo user's predict_state cleared by throwaway job"
    finally:
        db.predict_state.delete_one(marker)


# Remind deep link with item
def test_remind_item_link(S):
    db = _db()
    sup = S["sup"][0]
    na = requests.get(f"{B}/assistant/needs-attention", headers=sup, timeout=90).json()["items"]
    item = next((i for i in na if (i.get("link") or {}).get("type") in ("meeting", "follow_up", "plan")), None)
    if not item:
        pytest.skip("no needs-attention item with an item link")
    emp = item["employee"]["id"]
    print("item:", {k: item.get(k) for k in ("id", "title", "link", "employee_id")})
    r = requests.post(f"{B}/assistant/remind", headers=sup, json={"employee_id": emp, "item_id": item["id"]})
    assert r.status_code == 200, r.text
    n = None
    for _ in range(10):
        n = db.notifications.find_one({"user_id": emp, "kind": "nudge"}, sort=[("created_at", -1)])
        if n:
            break
        time.sleep(0.3)
    try:
        assert n["link"]["type"] == item["link"]["type"] and n["link"].get("id") == item["link"].get("id"), (n["link"], item["link"])
    finally:
        db.deliveries.delete_many({"notification_id": str(n["_id"])})
        db.notifications.delete_one({"_id": n["_id"]})


# Analytics 'due'
def test_analytics_due(S):
    for who in ("sid", "sup"):
        me = requests.get(f"{B}/analytics/me", headers=S[who][0]).json()
        print(who, {k: me[k] for k in ("planned", "due", "completed", "missed", "completion_rate")})
        assert me["due"] <= me["planned"] and me["completed"] <= me["due"]
        exp = round(100 * me["completed"] / me["due"]) if me["due"] else 0
        assert me["completion_rate"] == exp
    a = requests.get(f"{B}/analytics?range=month", headers=S["adm"][0]).json()
    assert sum(r["due"] for r in a["per_employee"]) == a["totals"]["due"]


# Daily summary hours for a past day without check-out (in-process)
def test_hours_past_day_no_checkout(T):
    db = _db()
    from services import summaries, tracking as tr, geo
    from core.models import Company
    comp = Company.from_mongo(db.companies.find_one({"_id": __import__("bson").ObjectId(T["cid"])}))
    d = (datetime.now(timezone.utc) - timedelta(days=3)).date().isoformat()
    s = tr.settings_for(comp)
    st, en = geo.parse_hhmm(s["start"]), geo.parse_hhmm(s["end"])
    day0 = geo.day_bounds(comp.timezone, d)[0]
    cin = day0 + timedelta(hours=st.hour, minutes=st.minute)
    db.attendance.insert_one({"company_id": T["cid"], "user_id": T["fe_id"], "date": d, "check_in": {"at": cin}})
    expected = int(((day0 + timedelta(hours=en.hour, minutes=en.minute)) - cin).total_seconds() // 60)

    async def go():
        return await summaries.employee_day(comp, T["fe_id"], d)
    row = asyncio.new_event_loop().run_until_complete(go())
    print("settings", s["start"], s["end"], "row:", row["minutes_worked"], row["hours_worked"], "expected", expected)
    assert row["minutes_worked"] == expected
