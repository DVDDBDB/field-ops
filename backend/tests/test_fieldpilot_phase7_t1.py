"""T1 Phase 7 HTTP-level tests: push capture/deep link/logout, prefs+unsubscribe, alerts API on a throwaway company,
summaries scope + AI number guard, assistant, prediction, analytics, customer insights, multi-tenant safety of test triggers."""
import os
import re
import time
import uuid
from datetime import timedelta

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
    s = {k: login(e) for k, e in {"adm": "admin@acme-demo.in", "sa": "superadmin@acme-demo.in", "sup": "sneha.patil@acme-demo.in",
                                     "sid": "siddharth.joshi@acme-demo.in", "arjun": "arjun.singh@acme-demo.in"}.items()}
    yield s
    requests.post(f"{B}/admin/test/push-mode", headers=s["adm"][0], json={"mode": "expo"})


# ---- Push (JRN-200/201) ----
def test_push_capture_deeplink_dead_token_and_logout(S):
    db = _db()
    adm, sup, (sid, sid_id) = S["adm"][0], S["sup"][0], S["sid"]
    good, dead = f"ExponentPushToken[TEST_t1_{uuid.uuid4().hex[:6]}]", f"ExponentPushToken[TEST_t1_invalid_{uuid.uuid4().hex[:6]}]"
    assert requests.post(f"{B}/admin/test/push-mode", headers=adm, json={"mode": "capture"}).json()["mode"] == "capture"
    sess2, _ = login("siddharth.joshi@acme-demo.in")
    lo_tok = f"ExponentPushToken[TEST_t1_logout_{uuid.uuid4().hex[:6]}]"
    try:
        for t in (good, dead):
            assert requests.post(f"{B}/push/tokens", headers=sid, json={"token": t, "platform": "ios"}).status_code == 200
        r = requests.post(f"{B}/assistant/remind", headers=sup, json={"employee_id": sid_id, "message": "TEST_ t1 push"})
        assert r.status_code == 200 and "Siddharth" in r.json()["message"]
        items = []
        for _ in range(20):
            items = [i for i in requests.get(f"{B}/admin/test/push-outbox", headers=adm, params={"user_id": sid_id}).json()["items"]
                     if "TEST_ t1 push" in i["title"]]
            if len(items) >= 2:
                break
            time.sleep(0.3)
        assert {i["to"] for i in items} == {good, dead}, items
        print("push data:", items[0]["data"])
        from services import channels
        assert items[0]["data"]["kind"] == "nudge"
        # iteration 13: nudge without item → employee's plan for today
        assert items[0]["data"]["link"]["type"] == "plan" and items[0]["data"]["link"]["id"] == sid_id, items[0]["data"]
        assert items[0]["data"]["url"].startswith(f"/plan?employee={sid_id}&date="), items[0]["data"]
        assert channels.deep_link({"type": "alert", "id": "abc"}), "deep link for alerts"
        print("alert deep link:", channels.deep_link({"type": "alert", "id": "abc"}), channels.deep_link({"type": "summary", "id": "s1"}))
        toks = [t["token"] for t in requests.get(f"{B}/push/tokens", headers=sid).json()["items"]]
        assert good in toks and dead not in toks
        assert db.notifications.find_one({"user_id": sid_id, "title": {"$regex": "TEST_ t1 push"}})
        # logout removes this session's tokens only
        requests.post(f"{B}/push/tokens", headers=sess2, json={"token": lo_tok, "platform": "android"})
        assert requests.post(f"{B}/auth/logout", headers=sess2).status_code == 200
        assert not db.push_tokens.find_one({"token": lo_tok})
        assert db.push_tokens.find_one({"token": good})
    finally:
        db.push_tokens.delete_many({"token": {"$in": [good, dead, lo_tok]}})
        db.push_outbox.delete_many({"to": {"$in": [good, dead, lo_tok]}})
        db.notifications.delete_many({"user_id": sid_id, "title": {"$regex": "TEST_ t1"}})
        requests.post(f"{B}/admin/test/push-mode", headers=adm, json={"mode": "expo"})


# ---- Preferences (JRN-202/203) ----
def test_prefs_shape_validation_and_unsubscribe(S):
    sid, sid_id = S["sid"]
    db = _db()
    p = requests.get(f"{B}/me/notification-prefs", headers=sid).json()
    print("prefs keys:", list(p.keys()), p["categories"][0])
    cats = {c["key"]: c for c in p["categories"]}
    assert all(c["in_app"] is True for c in cats.values())
    assert requests.put(f"{B}/me/notification-prefs", headers=sid, json={"categories": {"alerts": {"in_app": False}}}).status_code == 400
    assert requests.put(f"{B}/me/notification-prefs", headers=sid, json={"categories": {"nope": {"push": False}}}).status_code == 400
    from services import channels
    tok = channels.unsubscribe_token(sid_id, "alerts")
    try:
        r = requests.get(f"{B}/email/unsubscribe", params={"t": tok})
        assert r.status_code == 200
        p2 = {c["key"]: c for c in requests.get(f"{B}/me/notification-prefs", headers=sid).json()["categories"]}
        assert p2["alerts"]["email"] is False and p2["alerts"]["push"] is True
        assert requests.get(f"{B}/email/unsubscribe", params={"t": "x" + tok[1:]}).status_code == 400
        assert requests.get(f"{B}/email/unsubscribe", params={"t": "garbage"}).status_code == 400
    finally:
        db.users.update_one({"_id": __import__("bson").ObjectId(sid_id)}, {"$set": {"notification_prefs.alerts.email": True}})


# ---- Alerts over HTTP on a throwaway company (JRN-205..212) ----
@pytest.fixture(scope="module")
def T():
    """Throwaway company: SA (register), RM, supervisor, FE with an overdue follow-up."""
    from bson import ObjectId
    from core.security import hash_password
    from core.models import utcnow
    db = _db()
    em = f"test_t1_sa_{uuid.uuid4().hex[:6]}@example.com"
    r = requests.post(f"{B}/auth/register-company", json={"company_name": "TEST_ T1 P7 Co", "name": "TEST_ SA", "email": em, "password": PW})
    assert r.status_code == 200, r.text
    cid = r.json()["company"]["id"]
    db.companies.update_one({"_id": ObjectId(cid)}, {"$set": {"timezone": "Asia/Kolkata", "tracking_settings": {
        "working_days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59", "missed_checkin_min": 1,
        "escalation_employee_min": 1, "escalation_supervisor_min": 1}}})
    pw = hash_password(PW)
    base = {"company_id": cid, "status": "active", "password_hash": pw, "must_change_password": False, "created_at": utcnow()}
    rm = db.users.insert_one({**base, "name": "TEST_ RM", "email": f"t1rm_{cid}@example.com", "role": "regional_manager"}).inserted_id
    sup = db.users.insert_one({**base, "name": "TEST_ Sup", "email": f"t1sup_{cid}@example.com", "role": "supervisor", "manager_id": str(rm)}).inserted_id
    fe = db.users.insert_one({**base, "name": "TEST_ Fe", "email": f"t1fe_{cid}@example.com", "role": "field_employee", "manager_id": str(sup)}).inserted_id
    db.follow_ups.insert_one({"company_id": cid, "customer_name": "TEST_ Cust", "responsible_id": str(fe), "status": "open",
                              "date": "2020-01-01", "due_at": utcnow() - timedelta(days=2)})
    t = {"cid": cid, "sa": {"Authorization": f"Bearer {r.json()['token']}"}, "sup": login(f"t1sup_{cid}@example.com"),
         "fe": login(f"t1fe_{cid}@example.com"), "rm": login(f"t1rm_{cid}@example.com")}
    yield t
    nids = [str(n["_id"]) for n in db.notifications.find({"company_id": cid}, {"_id": 1})]
    db.deliveries.delete_many({"notification_id": {"$in": nids}})
    for coll in ("exceptions", "notifications", "follow_ups", "users", "sessions", "audit_logs", "audit", "summaries"):
        db[coll].delete_many({"company_id": cid})
    db.companies.delete_one({"_id": ObjectId(cid)})


def test_alerts_api_flow(T):
    db = _db()
    r = requests.post(f"{B}/admin/test/run-job", headers=T["sa"], json={"job": "alerts"})
    assert r.status_code == 200, r.text
    assert r.json()["raised"] == 2, r.json()
    assert requests.post(f"{B}/admin/test/run-job", headers=T["sa"], json={"job": "alerts"}).json()["raised"] == 0
    sup = T["sup"][0]
    lst = requests.get(f"{B}/alerts", headers=sup).json()
    assert {i["type"] for i in lst["items"]} == {"missed_checkin", "overdue_follow_up"} and lst["counts"]["open"] == 2
    fe_list = requests.get(f"{B}/alerts", headers=T["fe"][0]).json()["items"]
    assert len(fe_list) == 2
    a = next(i for i in lst["items"] if i["type"] == "missed_checkin")
    b = next(i for i in lst["items"] if i["type"] == "overdue_follow_up")
    assert requests.get(f"{B}/alerts/{a['id']}", headers=sup).json()["label"] == "Missed check-in"
    assert requests.post(f"{B}/alerts/{a['id']}/acknowledge", headers=T["fe"][0], json={"note": "x"}).status_code == 403
    # demo supervisor of other company cannot see it
    demo_sup, _ = login("sneha.patil@acme-demo.in")
    assert requests.get(f"{B}/alerts/{a['id']}", headers=demo_sup).status_code == 404
    r = requests.post(f"{B}/alerts/{a['id']}/acknowledge", headers=sup, json={"note": "TEST_ calling him"})
    assert r.status_code == 200 and r.json()["status"] == "acknowledged" and r.json()["acknowledged"]["note"] == "TEST_ calling him"
    assert requests.post(f"{B}/alerts/{a['id']}/acknowledge", headers=sup, json={"note": ""}).status_code == 400
    # acknowledged alert must not escalate; open one escalates once per level
    from bson import ObjectId
    old = __import__("datetime").datetime.now(__import__("datetime").timezone.utc) - timedelta(hours=1)
    db.exceptions.update_many({"company_id": T["cid"]}, {"$set": {"created_at": old}})
    requests.post(f"{B}/admin/test/run-job", headers=T["sa"], json={"job": "escalation"})
    ea = requests.get(f"{B}/alerts/{a['id']}", headers=sup).json()
    eb = requests.get(f"{B}/alerts/{b['id']}", headers=sup).json()
    assert ea["escalation_level"] == 0, ea
    assert eb["escalation_level"] == 1 and eb["escalations"][0]["to"][0]["name"] == "TEST_ Sup"
    db.exceptions.update_one({"_id": ObjectId(b["id"])}, {"$set": {"escalations.0.at": old}})
    for _ in range(2):
        requests.post(f"{B}/admin/test/run-job", headers=T["sa"], json={"job": "escalation"})
    eb = requests.get(f"{B}/alerts/{b['id']}", headers=sup).json()
    assert [e["level"] for e in eb["escalations"]] == [1, 2]
    names = {t["name"] for t in eb["escalations"][1]["to"]}
    assert {"TEST_ RM", "TEST_ SA"} <= names, names
    # iteration 13: escalated RM (no region scope) can open the alert
    assert requests.get(f"{B}/alerts/{b['id']}", headers=T["rm"][0]).status_code == 200
    r = requests.post(f"{B}/alerts/{b['id']}/resolve", headers=sup, json={"note": "TEST_ done"})
    assert r.status_code == 200 and r.json()["status"] == "resolved"
    assert requests.post(f"{B}/alerts/{b['id']}/resolve", headers=sup, json={"note": ""}).status_code == 400
    logs = [x for c in ("audit_logs", "audit") for x in db[c].find({"company_id": T["cid"], "action": {"$in": ["alert.acknowledged", "alert.resolved"]}})]
    assert len(logs) == 2, logs


# ---- Test-trigger tenant isolation ----
def test_throwaway_admin_cannot_read_other_company_outbox(T, S):
    r = requests.get(f"{B}/admin/test/push-outbox", headers=T["sa"]).json()
    _, sid_id = S["sid"]
    demo_items = requests.get(f"{B}/admin/test/push-outbox", headers=T["sa"], params={"user_id": sid_id}).json()
    print("foreign outbox items:", len(r["items"]), "demo user via foreign admin:", len(demo_items["items"]), demo_items["tokens"])
    assert demo_items["tokens"] == [] or demo_items["tokens"] is None, "foreign admin can read demo user's push tokens"


# ---- Summaries (JRN-213..217) ----
def test_summaries_jobs_scope_and_ai_guard(S):
    db = _db()
    from core.models import utcnow
    start = utcnow()
    adm, sup, sid = S["adm"][0], S["sup"][0], S["sid"][0]
    d = (__import__("datetime").date.today() - timedelta(days=1)).isoformat()
    created = []
    try:
        r1 = requests.post(f"{B}/admin/test/run-job", headers=adm, json={"job": "daily", "date": d}, timeout=120).json()
        r2 = requests.post(f"{B}/admin/test/run-job", headers=adm, json={"job": "daily", "date": d}, timeout=120).json()
        print("daily", d, r1, r2)
        assert r2["created"] == 0
        b1 = requests.post(f"{B}/admin/test/run-job", headers=adm, json={"job": "briefing", "date": d}, timeout=180).json()
        b2 = requests.post(f"{B}/admin/test/run-job", headers=adm, json={"job": "briefing", "date": d}, timeout=180).json()
        print("briefing", b1, b2)
        assert b2["created"] == 0
        mine = requests.get(f"{B}/summaries", headers=sid).json()["items"]
        assert all(s["kind"] == "daily" for s in mine)
        team_ids = {p["id"] for p in requests.get(f"{B}/users", headers=sup).json()["items"]}
        for s in requests.get(f"{B}/summaries", headers=sup, params={"kind": "team"}).json()["items"][:3]:
            full = requests.get(f"{B}/summaries/{s['id']}", headers=sup).json()
            live = {r["employee_id"] for r in full["rows"] if _db().users.find_one({"_id": __import__("bson").ObjectId(r["employee_id"])})}
            assert live <= team_ids  # historic rows may reference since-deleted fixture users
        # foreign summary → 404
        if mine:
            assert requests.get(f"{B}/summaries/{mine[0]['id']}", headers=sup).status_code == 404
        br = [s for s in requests.get(f"{B}/summaries", headers=adm, params={"kind": "briefing"}).json()["items"] if s["period"] == d]
        assert br
        full = requests.get(f"{B}/summaries/{br[0]['id']}", headers=adm).json()
        print("briefing ai_text:", (full["ai_text"] or "")[:300], "| note:", full["ai_note"])
        from services import ai7
        if full["ai_text"]:
            assert ai7.unsupported_numbers(full["ai_text"], {"stats": full["stats"], "rows": full["rows"], "date": d}) == set()
        else:
            assert full["ai_note"] == "AI briefing unavailable today"
    finally:
        created = [s["_id"] for s in db.summaries.find({"created_at": {"$gte": start}, "period": d})]
        print("summaries created by test:", len(created))
        ids = [str(x) for x in created]
        nids = [str(n["_id"]) for n in db.notifications.find({"link.id": {"$in": ids}}, {"_id": 1})]
        db.deliveries.delete_many({"notification_id": {"$in": nids}})
        db.notifications.delete_many({"link.id": {"$in": ids}})
        db.summaries.delete_many({"_id": {"$in": created}})


def test_ai_toggle_off_assistant_and_summaries(S):
    sa, sup = S["sa"][0], S["sup"][0]
    r = requests.put(f"{B}/tracking/settings", headers=sa, json={"ai_features": {"assistant": False, "ai_summaries": False}})
    assert r.status_code == 200, r.text
    try:
        r = requests.get(f"{B}/assistant/needs-attention", headers=sup)
        assert r.status_code == 403 and r.json()["detail"] == "This AI feature is turned off by your admin"
    finally:
        r = requests.put(f"{B}/tracking/settings", headers=sa, json={"ai_features": {"assistant": True, "ai_summaries": True}})
        assert r.json()["ai_features"]["assistant"] is True


def test_needs_attention_shape(S):
    sup = S["sup"][0]
    r = requests.get(f"{B}/assistant/needs-attention", headers=sup, timeout=90)
    assert r.status_code == 200
    d = r.json()
    print("needs-attention keys:", list(d.keys()), "n=", len(d["items"]), d["items"][:1])
    for i in d["items"]:
        assert i.get("line") and i.get("actions")


# ---- Analytics (JRN-224..227) ----
def test_analytics(S):
    adm, sup, sid = S["adm"][0], S["sup"][0], S["sid"][0]
    a = requests.get(f"{B}/analytics?range=month", headers=adm).json()
    for k in ("planned", "completed", "missed"):
        assert sum(r[k] for r in a["per_employee"]) == a["totals"][k], k
    assert requests.get(f"{B}/analytics?range=month", headers=sid).status_code == 403
    ins = requests.get(f"{B}/analytics/insights?range=month", headers=sup, timeout=90).json()
    print("insights:", str(ins)[:400])
    assert ("items" in ins and 3 <= len(ins["items"]) <= 5) or ins.get("message")
    p = requests.get(f"{B}/analytics/export?format=pdf&range=month", headers=adm)
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    assert requests.get(f"{B}/analytics/export?format=csv", headers=adm).status_code == 400
    me = requests.get(f"{B}/analytics/me", headers=sid).json()
    tm = requests.get(f"{B}/analytics/me", headers=sup).json()
    print("me:", me, "\nteam:", tm)
    assert me["title"] == "My performance" and me["people"] <= 1 and tm["title"] == "Team performance"


# ---- Customer insights (JRN-228..230) ----
def test_customer_insights_and_apply(S):
    db = _db()
    sup = S["sup"][0]
    cs = requests.get(f"{B}/customers", headers=sup, params={"q": "Shree Ganesh"}).json()["items"]
    assert cs, "Shree Ganesh Electronics not visible to sneha"
    cid = cs[0]["id"]
    r = requests.get(f"{B}/customers/{cid}/insights", headers=sup, timeout=90).json()
    print("insights:", {k: r.get(k) for k in ("empty", "relationship_status", "summary", "actions", "message")})
    if r.get("empty"):
        pytest.skip("no completed visits for this customer: " + r["message"])
    assert r.get("actions"), r
    r2 = requests.post(f"{B}/customers/{cid}/insights/refresh", headers=sup, timeout=90).json()
    assert r2.get("actions") is not None
    act = r2["actions"][0]
    before_fu = db.follow_ups.count_documents({"customer_id": cid})
    before_m = db.meetings.count_documents({"customer_id": cid})
    res = requests.post(f"{B}/customers/{cid}/insights/actions/{act['id']}/apply", headers=sup, json={})
    try:
        assert res.status_code == 200, res.text
        ref = res.json()["created"]
        assert (db.follow_ups.count_documents({"customer_id": cid}) - before_fu) + (db.meetings.count_documents({"customer_id": cid}) - before_m) == 1
        assert requests.post(f"{B}/customers/{cid}/insights/actions/99/apply", headers=sup, json={}).status_code == 404
        res2 = requests.post(f"{B}/customers/{cid}/insights/actions/{act['id']}/apply", headers=sup, json={})
        print("re-apply same action:", res2.status_code, res2.text[:200])
        if res2.status_code == 200:
            ref2 = res2.json()["created"]
            from bson import ObjectId
            db["follow_ups" if ref2["type"] == "follow_up" else "meetings"].delete_one({"_id": ObjectId(ref2["id"])})
        # iteration 13: duplicate apply → 409 while created item alive
        assert res2.status_code == 409 and res2.json()["detail"].startswith("Already added"), res2.text
        g = requests.get(f"{B}/customers/{cid}/insights", headers=sup, timeout=90).json()
        assert act["id"] in g["applied"], g.get("applied")
        # delete the created item → no longer applied, apply works again
        from bson import ObjectId
        db["follow_ups" if ref["type"] == "follow_up" else "meetings"].delete_one({"_id": ObjectId(ref["id"])})
        g = requests.get(f"{B}/customers/{cid}/insights", headers=sup, timeout=90).json()
        assert act["id"] not in g["applied"], g.get("applied")
        res3 = requests.post(f"{B}/customers/{cid}/insights/actions/{act['id']}/apply", headers=sup, json={})
        assert res3.status_code == 200, res3.text
        ref3 = res3.json()["created"]
        # cancel path (meeting) / complete path (follow-up) via API
        if ref3["type"] == "meeting":
            rc = requests.post(f"{B}/meetings/{ref3['id']}/cancel", headers=sup, json={"reason": "TEST_ cancel"})
            print("cancel meeting:", rc.status_code, rc.text[:150])
            if rc.status_code == 200:
                g = requests.get(f"{B}/customers/{cid}/insights", headers=sup, timeout=90).json()
                assert act["id"] not in g["applied"], "cancelled meeting still listed as applied"
        db["follow_ups" if ref3["type"] == "follow_up" else "meetings"].delete_one({"_id": ObjectId(ref3["id"])})
    finally:
        if res.status_code == 200:
            from bson import ObjectId
            ref = res.json()["created"]
            db["follow_ups" if ref["type"] == "follow_up" else "meetings"].delete_one({"_id": ObjectId(ref["id"])})


def test_customer_without_history(S):
    db = _db()
    adm = S["adm"][0]
    company_id = db.users.find_one({"email": "admin@acme-demo.in"})["company_id"]
    done = set(db.meetings.distinct("customer_id", {"company_id": company_id, "status": "completed"}))
    c = next((c for c in db.customers.find({"company_id": company_id}) if str(c["_id"]) not in done), None)
    if not c:
        pytest.skip("every customer has visits")
    r = requests.get(f"{B}/customers/{c['_id']}/insights", headers=adm).json()
    assert r.get("message") == "Not enough history for insights yet", r
