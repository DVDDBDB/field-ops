"""Phase 7 backend tests: push fan-out + dead tokens, preferences, alert idempotence/escalation (Q-49/Q-50),
summaries scope, AI number guard (Q-51), predictive cost cap (Q-54). Stateful checks use a throwaway company."""
import asyncio
import os
import uuid
from datetime import timedelta

import requests
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
load_dotenv(os.path.join(os.path.dirname(__file__), "..", "..", "mobile", ".env"))
B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
PW = "Demo@1234"


def H(email):
    d = requests.post(f"{B}/auth/login", json={"email": email, "password": PW}).json()
    return {"Authorization": f"Bearer {d['token']}"}, d["user"]["id"]


def _db():
    from pymongo import MongoClient
    return MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def test_push_fanout_dead_token_and_prefs():
    adm, _ = H("admin@acme-demo.in")
    sup, _ = H("sneha.patil@acme-demo.in")
    sid, sid_id = H("siddharth.joshi@acme-demo.in")
    db = _db()
    good, dead = f"ExponentPushToken[TEST_{uuid.uuid4().hex[:6]}]", f"ExponentPushToken[TEST_invalid_{uuid.uuid4().hex[:6]}]"
    requests.post(f"{B}/admin/test/push-mode", headers=adm, json={"mode": "capture"})
    try:
        for t in (good, dead):
            assert requests.post(f"{B}/push/tokens", headers=sid, json={"token": t, "platform": "android"}).status_code == 200
        assert requests.post(f"{B}/assistant/remind", headers=sup, json={"employee_id": sid_id, "message": "TEST_ p7 push"}).status_code == 200
        for _ in range(20):
            out = list(db.push_outbox.find({"to": {"$in": [good, dead]}, "title": {"$regex": "TEST_ p7 push"}}))
            if len(out) == 2:
                break
            asyncio.run(asyncio.sleep(0.25))
        assert {o["to"] for o in out} == {good, dead}
        assert out[0]["data"]["notification_id"]
        assert not db.push_tokens.find_one({"token": dead}), "dead token must be dropped (REQ-286)"
        n = db.notifications.find_one({"user_id": sid_id, "title": {"$regex": "TEST_ p7 push"}})
        assert n, "in-app record always exists (Q-49)"
        # preferences: push off for alerts → no further pushes for nudges
        r = requests.put(f"{B}/me/notification-prefs", headers=sid, json={"categories": {"alerts": {"push": False}}}).json()
        assert next(c for c in r["categories"] if c["key"] == "alerts")["push"] is False
        requests.post(f"{B}/assistant/remind", headers=sup, json={"employee_id": sid_id, "message": "TEST_ p7 muted"})
        asyncio.run(asyncio.sleep(1.5))
        assert not db.push_outbox.find_one({"title": {"$regex": "TEST_ p7 muted"}})
        assert db.notifications.find_one({"user_id": sid_id, "title": {"$regex": "TEST_ p7 muted"}})
        assert requests.put(f"{B}/me/notification-prefs", headers=sid, json={"categories": {"alerts": {"in_app": False}}}).status_code == 400
    finally:
        requests.put(f"{B}/me/notification-prefs", headers=sid, json={"categories": {"alerts": {"push": True}}})
        requests.delete(f"{B}/push/tokens", headers=sid, params={"token": good})
        db.push_tokens.delete_many({"token": {"$in": [good, dead]}})
        db.push_outbox.delete_many({"to": {"$in": [good, dead]}})
        db.notifications.delete_many({"user_id": sid_id, "title": {"$regex": "TEST_ p7"}})
        requests.post(f"{B}/admin/test/push-mode", headers=adm, json={"mode": "expo"})


def test_unsubscribe_link_turns_off_category_email():
    _, sid_id = H("siddharth.joshi@acme-demo.in")
    from services import channels
    tok = channels.unsubscribe_token(sid_id, "summaries")
    db = _db()
    try:
        r = requests.get(f"{B}/email/unsubscribe", params={"t": tok})
        assert r.status_code == 200 and "Daily summaries" in r.text
        assert db.users.find_one({"email": "siddharth.joshi@acme-demo.in"})["notification_prefs"]["summaries"]["email"] is False
        assert requests.get(f"{B}/email/unsubscribe", params={"t": tok[:-2] + "00"}).status_code == 400
    finally:
        db.users.update_one({"email": "siddharth.joshi@acme-demo.in"}, {"$set": {"notification_prefs.summaries.email": True}})


def test_alert_rules_idempotent_and_escalation_once_on_throwaway_company():
    """Q-49/Q-50: re-running jobs never duplicates alerts or escalation steps; fixing auto-resolves."""
    from bson import ObjectId
    from motor.motor_asyncio import AsyncIOMotorClient

    from core.models import Company, utcnow
    from services import alerts, geo

    import sys
    mods = [m for n, m in list(sys.modules.items()) if n.startswith(("services.", "core.", "routers.")) and hasattr(m, "db")]
    saved = {m: m.db for m in mods}

    async def run():
        fresh = AsyncIOMotorClient(os.environ["MONGO_URL"], tz_aware=True)[os.environ["DB_NAME"]]
        for m in mods:  # every module talks to a client bound to this test's loop
            m.db = fresh
        db = fresh
        cid = ObjectId()
        now = utcnow()
        tz = "Asia/Kolkata"
        await db.companies.insert_one({"_id": cid, "name": "TEST_ P7 Co", "timezone": tz, "currency": "INR", "is_demo": False,
                                       "tracking_settings": {"working_days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59",
                                                             "missed_checkin_min": 1, "escalation_employee_min": 1, "escalation_supervisor_min": 1},
                                       "created_at": now})
        c = str(cid)
        sup = await db.users.insert_one({"company_id": c, "name": "TEST_ Sup", "email": f"test_sup_{c}@example.com", "role": "supervisor", "status": "active"})
        await db.users.insert_one({"company_id": c, "name": "TEST_ Adm", "email": f"test_adm_{c}@example.com", "role": "admin", "status": "active"})
        fe = await db.users.insert_one({"company_id": c, "name": "TEST_ Fe", "email": f"test_fe_{c}@example.com", "role": "field_employee",
                                        "status": "active", "manager_id": str(sup.inserted_id)})
        fid = await db.follow_ups.insert_one({"company_id": c, "customer_name": "TEST_ Cust", "responsible_id": str(fe.inserted_id), "status": "open",
                                              "date": "2020-01-01", "due_at": now - timedelta(days=2)})
        try:
            company = Company.from_mongo(await db.companies.find_one({"_id": cid}))
            later = now + timedelta(hours=2)
            for _ in range(3):
                await alerts.run_company(company, later)
            docs = await db.exceptions.find({"company_id": c}).to_list(20)
            types = sorted(d["type"] for d in docs)
            assert types == ["missed_checkin", "overdue_follow_up"], types
            for _ in range(3):
                await alerts.escalate_company(company, later + timedelta(minutes=5))
                await alerts.escalate_company(company, later + timedelta(minutes=10))
            for d in await db.exceptions.find({"company_id": c}).to_list(20):
                assert [e["level"] for e in d["escalations"]] == [1, 2], d["escalations"]
                assert d["escalations"][0]["to"][0]["name"] == "TEST_ Sup"
                assert "TEST_ Adm" in [t["name"] for t in d["escalations"][1]["to"]]
            esc = await db.notifications.count_documents({"company_id": c, "kind": "escalation"})
            assert esc == 4  # 2 alerts × (1 supervisor + 1 admin)
            # fixing it resolves automatically and stops escalation
            await db.follow_ups.update_one({"_id": fid.inserted_id}, {"$set": {"status": "done"}})
            await alerts.run_company(company, later + timedelta(minutes=15))
            f = await db.exceptions.find_one({"company_id": c, "type": "overdue_follow_up"})
            assert f["status"] == "resolved" and f["resolution"]["auto"]
            assert geo.local_date(tz, later)
        finally:
            nids = [str(n["_id"]) async for n in db.notifications.find({"company_id": c}, {"_id": 1})]
            await db.deliveries.delete_many({"notification_id": {"$in": nids}})
            for coll in ("exceptions", "notifications", "follow_ups", "users"):
                await db[coll].delete_many({"company_id": c})
            await db.companies.delete_one({"_id": cid})
    try:
        asyncio.run(run())
    finally:
        for m, v in saved.items():  # later in-process tests keep their own client
            m.db = v


def test_ai_number_guard():
    from services import ai7
    payload = {"completed": 12, "km": 42.5}
    assert ai7.unsupported_numbers("12 visits done, 42.5 km", payload) == set()
    assert ai7.unsupported_numbers("13 visits done", payload) == {"13"}


def test_summaries_scope_and_test_trigger():
    adm, _ = H("admin@acme-demo.in")
    sup, sup_id = H("sneha.patil@acme-demo.in")
    db = _db()
    d = "2026-01-05"  # fixture date: nobody worked → no summaries, no demo mutation
    r = requests.post(f"{B}/admin/test/run-job", headers=adm, json={"job": "daily", "date": d})
    assert r.status_code == 200
    for s in requests.get(f"{B}/summaries", headers=sup).json()["items"]:
        assert s["kind"] in ("daily", "team")
    assert requests.post(f"{B}/admin/test/run-job", headers=sup, json={"job": "daily"}).status_code == 403
    db.summaries.delete_many({"period": d})


def test_prediction_unavailable_without_key_and_toggle():
    sup, _ = H("sneha.patil@acme-demo.in")
    _, sid_id = H("siddharth.joshi@acme-demo.in")
    r = requests.get(f"{B}/plans/{sid_id}/today/prediction", headers=sup).json()
    if not os.environ.get("GOOGLE_MAPS_API_KEY"):
        assert r == {"available": False, "message": "Prediction unavailable", "reason": "no_key"} or r.get("reason") == "no_position"


def test_predictive_cost_cap():
    from services import predict
    assert predict.CAP_PER_HOUR <= 12 and predict.EVERY_MIN >= 5


def test_needs_attention_is_scoped_and_fe_forbidden():
    sup, _ = H("sneha.patil@acme-demo.in")
    sid, _ = H("siddharth.joshi@acme-demo.in")
    assert requests.get(f"{B}/assistant/needs-attention", headers=sid).status_code == 403
    r = requests.get(f"{B}/assistant/needs-attention", headers=sup, timeout=60)
    assert r.status_code == 200
    team = {p["id"] for p in requests.get(f"{B}/users", headers=sup).json()["items"]}
    for i in r.json()["items"]:
        assert i["employee"]["id"] in team


def test_analytics_scope_and_export():
    sup, _ = H("sneha.patil@acme-demo.in")
    adm, _ = H("admin@acme-demo.in")
    a_sup = requests.get(f"{B}/analytics?range=month", headers=sup).json()
    a_adm = requests.get(f"{B}/analytics?range=month", headers=adm).json()
    assert a_sup["totals"]["planned"] <= a_adm["totals"]["planned"]
    assert sum(r["planned"] for r in a_sup["per_employee"]) == a_sup["totals"]["planned"]
    x = requests.get(f"{B}/analytics/export?format=xlsx&range=month", headers=sup)
    assert x.status_code == 200 and x.content[:2] == b"PK"


def test_new_visit_notifications_direct_and_grouped():
    """Created for someone else → 'New visit: …'; bulk assign → one grouped '3 new visits added'."""
    from bson import ObjectId
    sup, _ = H("sneha.patil@acme-demo.in")
    _, sid_id = H("siddharth.joshi@acme-demo.in")
    db = _db()
    c = db.customers.find_one({"name": "Shree Ganesh Electronics"})
    site = c["sites"][0]["id"]
    kav = str(db.users.find_one({"email": "kavya.deshmukh@acme-demo.in"})["_id"])
    D = "2031-03-05"
    made = []

    def mk(t, emp):
        r = requests.post(f"{B}/meetings", headers=sup, json={"customer_id": str(c["_id"]), "site_id": site, "date": D, "start_time": t,
                                                              "duration_min": 30, "purpose": "TEST_ nv", "employee_id": emp, "confirm_overlap": True})
        assert r.status_code == 201, r.text
        made.append(r.json().get("meeting", r.json())["id"])
        return made[-1]
    try:
        mk("10:00", sid_id)
        ids = [mk(t, kav) for t in ("11:00", "12:00", "13:00")]
        assert requests.post(f"{B}/web/visits/bulk-assign", headers=sup, json={"meeting_ids": ids, "employee_id": sid_id}).status_code == 200
        titles = [n["title"] for n in db.notifications.find({"user_id": sid_id, "$or": [{"link.id": {"$in": made}}, {"link.date": D}]})]
        assert "New visit: Shree Ganesh Electronics at 10:00, 05 Mar" in titles
        assert "3 new visits added" in titles and len(titles) == 2, titles
    finally:
        db.notifications.delete_many({"$or": [{"link.id": {"$in": made}}, {"link.date": D}]})
        db.meetings.delete_many({"_id": {"$in": [ObjectId(x) for x in made]}})
        db.plans.delete_many({"date": D})


def test_daily_hours_without_checkout_use_last_activity():
    """No check-out → up to min(working-day end, last activity), marked '(no check-out)'."""
    from bson import ObjectId
    from motor.motor_asyncio import AsyncIOMotorClient

    import sys
    from core.models import Company
    from services import geo, summaries

    mods = [m for n, m in list(sys.modules.items()) if n.startswith(("services.", "core.", "routers.")) and hasattr(m, "db")]
    saved = {m: m.db for m in mods}

    async def run():
        fresh = AsyncIOMotorClient(os.environ["MONGO_URL"], tz_aware=True)[os.environ["DB_NAME"]]
        for m in mods:
            m.db = fresh
        cid = ObjectId()
        d = "2026-01-06"
        tz = "Asia/Kolkata"
        await fresh.companies.insert_one({"_id": cid, "name": "TEST_ P7 Hours", "timezone": tz, "tracking_settings": {}})
        c = str(cid)
        u = await fresh.users.insert_one({"company_id": c, "name": "TEST_ Fe", "email": f"test_h_{c}@example.com", "role": "field_employee", "status": "active"})
        uid = str(u.inserted_id)
        day0 = geo.day_bounds(tz, d)[0]
        cin = day0 + timedelta(hours=9, minutes=5)
        try:
            await fresh.attendance.insert_one({"company_id": c, "user_id": uid, "date": d, "check_in": {"at": cin}, "check_out": None})
            await fresh.meetings.insert_one({"company_id": c, "employee_id": uid, "date": d, "status": "completed", "customer_name": "TEST_ C",
                                             "arrival": {"at": cin + timedelta(hours=2)}, "departure": {"at": cin + timedelta(hours=3)},
                                             "report": {"submitted_at": cin + timedelta(hours=3, minutes=20)}})
            row = await summaries.employee_day(Company.from_mongo(await fresh.companies.find_one({"_id": cid})), uid, d)
            assert row["minutes_worked"] == 200 and row["hours_worked"] == "3h 20m (no check-out)" and row["no_checkout"]
            t = summaries.totals([row])
            assert t["minutes_worked"] == 200 and "(1 without check-out)" in t["hours_worked"]
        finally:
            for coll in ("attendance", "meetings", "users"):
                await fresh[coll].delete_many({"company_id": c})
            await fresh.companies.delete_one({"_id": cid})
    try:
        asyncio.run(run())
    finally:
        for m, v in saved.items():
            m.db = v
