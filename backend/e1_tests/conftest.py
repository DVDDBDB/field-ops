import uuid
import httpx
import pytest

BASE = "http://localhost:8001/api"
PW = "Demo@1234"


def uid():
    return uuid.uuid4().hex[:8]


def c():
    return httpx.Client(base_url=BASE, timeout=30)


def h(t):
    return {"Authorization": f"Bearer {t}"}


def login(email, pw=PW):
    r = c().post("/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def demo(role):
    r = c().post("/auth/demo-login", json={"role": role})
    assert r.status_code == 200, r.text
    return r.json()


def register(slug):
    email = f"tscheck-{slug}-{uid()}@example.com"
    r = c().post("/auth/register-company", json={"company_name": f"tscheck-{slug} Co", "name": f"tscheck {slug} SA", "email": email, "password": "Passw0rd!"})
    assert r.status_code == 200, r.text
    return r.json()


def create_user(tok, slug, role, **kw):
    body = {"name": f"tscheck-{slug}-{role}-{uid()}", "email": f"tscheck-{slug}-{uid()}@example.com", "role": role, **kw}
    r = c().post("/users", json=body, headers=h(tok))
    assert r.status_code in (200, 201), r.text
    return r.json()


@pytest.fixture
def client():
    return c()


# ---------------- Phase 2 helpers ----------------
import datetime as _dt

ADMIN = "admin@acme-demo.in"
ARJUN_ID = "6aff05fc5d4ca6dedfcb31cb"
SNEHA_ID = "6aff05fc5d4ca6dedfcb31cc"
SIDDHARTH_ID = "6aff05fc5d4ca6dedfcb31d2"
AMIT_ID = "6aff05fc5d4ca6dedfcb31cf"
LAKSHMI_ID = "6aff05fc5d4ca6dedfcb31d6"
WEST_REGION = "6aff05fc5d4ca6dedfcb31c5"
WIDE = {"working_days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"}


def iso(offset_s=0):
    return (_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(seconds=offset_s)).isoformat().replace("+00:00", "Z")


def admin_tok():
    return login(ADMIN)


def put_settings(body):
    r = c().put("/tracking/settings", json=body, headers=h(admin_tok()))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="session", autouse=True)
def _settings_guard():
    """Snapshot tracking settings, widen hours for phase-2 tests, restore afterwards."""
    t = admin_tok()
    orig = c().get("/tracking/settings", headers=h(t)).json()
    orig.pop("defaults", None)
    orig.pop("ai_features", None)
    orig.pop("location_retention_days", None)
    put_settings(WIDE)
    yield
    put_settings(orig)
    t = admin_tok()
    for i in _CREATED:
        c().post(f"/users/{i}/deactivate", headers=h(t))


_CREATED = []


def new_emp(slug, sup_id, consent=True, checkin=None):
    t = admin_tok()
    e = create_user(t, slug, "field_employee", manager_id=sup_id)
    _CREATED.append(e["user"]["id"])
    et = login(e["user"]["email"], e["temporary_password"])
    r = c().post("/auth/change-password", json={"new_password": "LongPass123"}, headers=h(et))
    assert r.status_code == 200, r.text
    et = login(e["user"]["email"], "LongPass123")
    if consent:
        assert c().post("/consent", json={}, headers=h(et)).status_code in (200, 201)
    if checkin:
        r = c().post("/attendance/check-in", json={"lat": checkin[0], "lng": checkin[1], "accuracy": 15, "is_mock": False}, headers=h(et))
        assert r.status_code in (200, 201), r.text
    return e["user"], et


def pt(lat, lng, off=0, acc=12, mock=False, cid=None):
    return {"client_point_id": cid or f"tscheck-{uid()}", "lat": lat, "lng": lng, "accuracy": acc,
            "recorded_at": iso(off), "is_mock": mock, "speed": None, "battery": 0.8}


def post_points(tok, pts):
    r = c().post("/tracking/points", json={"points": pts}, headers=h(tok))
    assert r.status_code == 200, r.text
    return r.json()


def today_ist():
    return (_dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=5, minutes=30)).date().isoformat()


# ---------------- Phase 3 helpers ----------------
SITE = (19.0866, 72.889)


def p3_customer(tok, slug, emp_id=None, sup_id=None, lat=SITE[0], lng=SITE[1], **kw):
    body = {"name": f"tscheck-{slug}-{uid()}", "category": "Retail", "status": "active", "tags": ["tscheck"],
            "sites": [{"name": "tscheck site", "address": "Kurla West, Mumbai", "lat": lat, "lng": lng}],
            "contacts": [{"name": "tscheck contact", "phone": "+919800000001"}], **kw}
    if emp_id:
        body["assigned_employee_id"] = emp_id
    if sup_id:
        body["assigned_supervisor_id"] = sup_id
    r = c().post("/customers", json=body, headers=h(tok))
    assert r.status_code in (200, 201), r.text
    return r.json()


def p3_meeting(tok, cust, emp_id=None, date=None, start="10:00", dur=30, timing="flexible", priority="medium", **kw):
    site = cust["sites"][0]["id"]
    body = {"customer_id": cust["id"], "site_id": site, "date": date or today_ist(), "start_time": start,
            "duration_min": dur, "timing": timing, "priority": priority, "purpose": "tscheck visit", **kw}
    if emp_id:
        body["employee_id"] = emp_id
    return c().post("/meetings", json=body, headers=h(tok))


def future_date(days=5):
    return (_dt.date.fromisoformat(today_ist()) + _dt.timedelta(days=days)).isoformat()


# ---------------- Phase 5 helpers ----------------
SNEHA_EMAIL = "sneha.patil@acme-demo.in"
ARJUN_EMAIL = "arjun.singh@acme-demo.in"
RM_WS_EMAIL = "rm.westsouth@acme-demo.in"


def hm(off_min=0):
    t = _dt.datetime.now(_dt.timezone.utc) + _dt.timedelta(hours=5, minutes=30 + off_min)
    return t.strftime("%H:%M")


def notifs(tok):
    r = c().get("/notifications", headers=h(tok))
    assert r.status_code == 200, r.text
    return r.json()


def notifs_for(tok, mid):
    return [n for n in notifs(tok)["items"] if (n.get("link") or {}).get("id") == mid]


def fixture_sup(slug, like_id=SNEHA_ID):
    """Fresh supervisor placed like a demo supervisor (same manager + regions) so parallel tests never share a demo login."""
    t = admin_tok()
    ref = c().get(f"/users/{like_id}", headers=h(t)).json()
    ref = ref.get("user", ref)
    s = create_user(t, slug, "supervisor", manager_id=ref.get("manager_id"), region_ids=ref.get("region_ids") or [])
    _CREATED.append(s["user"]["id"])
    st = login(s["user"]["email"], s["temporary_password"])
    assert c().post("/auth/change-password", json={"new_password": "LongPass123"}, headers=h(st)).status_code == 200
    return s["user"], login(s["user"]["email"], "LongPass123")


def p5_emp(slug, at, sup_id=SNEHA_ID, age_s=0):
    """fresh employee checked in, consented, with a live point at `at`"""
    u, et = new_emp(slug, sup_id, checkin=at)
    post_points(et, [pt(at[0], at[1], off=-age_s)])
    return u, et


def unassigned_urgent(tok, cust, start=None, **kw):
    body = {"customer_id": cust["id"], "site_id": cust["sites"][0]["id"], "date": today_ist(), "start_time": start or hm(90),
            "duration_min": 30, "priority": "urgent", "purpose": "tscheck urgent", "unassigned": True, "confirm_overlap": True, **kw}
    r = c().post("/meetings", json=body, headers=h(tok))
    assert r.status_code == 201, r.text
    return r.json().get("meeting", r.json())


def plan_ids(tok, emp_id, day="today"):
    r = c().get(f"/plans/{emp_id}/{day}", headers=h(tok))
    assert r.status_code == 200, r.text
    return [s["meeting"]["id"] for s in r.json()["stops"]], r.json()


def audit_items(tok):
    au = c().get("/audit", headers=h(tok)).json()
    return au.get("items", au) if isinstance(au, dict) else au


@pytest.fixture(scope="session", autouse=True)
def _demo_cleanup():
    """Keep the demo company pristine: after the run, remove/deactivate everything tscheck created in it."""
    yield
    import os as _os
    from pymongo import MongoClient
    from dotenv import load_dotenv as _ld
    _ld(_os.path.join(_os.path.dirname(__file__), "..", ".env"))
    db = MongoClient(_os.environ["MONGO_URL"])[_os.environ["DB_NAME"]]
    comp = db.companies.find_one({"is_demo": True})
    if not comp:
        return
    cid = str(comp["_id"])
    users = list(db.users.find({"company_id": cid, "email": {"$regex": "^tscheck-"}}, {"_id": 1}))
    ids = [str(u["_id"]) for u in users]
    db.users.update_many({"_id": {"$in": [u["_id"] for u in users]}}, {"$set": {"status": "inactive", "branch_id": None, "department_id": None}})
    db.sessions.delete_many({"user_id": {"$in": ids}})
    rx = {"$regex": "tscheck", "$options": "i"}
    db.notifications.delete_many({"company_id": cid, "$or": [{"user_id": {"$in": ids}}, {"title": rx}, {"body": rx}]})
    mq = {"company_id": cid, "$or": [{"purpose": rx}, {"customer_name": rx}, {"employee_id": {"$in": ids}}]}
    mids = [str(m["_id"]) for m in db.meetings.find(mq, {"_id": 1})]
    db.notifications.delete_many({"company_id": cid, "link.id": {"$in": mids}})
    db.meetings.delete_many(mq)
    db.follow_ups.delete_many({"company_id": cid, "$or": [{"remarks": rx}, {"customer_name": rx}, {"responsible_id": {"$in": ids}}]})
    db.customers.delete_many({"company_id": cid, "name": rx})
    db.attendance.delete_many({"company_id": cid, "user_id": {"$in": ids}})
    db.location_points.delete_many({"user_id": {"$in": ids}})
    db.tracking_state.delete_many({"user_id": {"$in": ids}})
    for coll in ("exceptions", "timeline_events", "consents"):
        db[coll].delete_many({"user_id": {"$in": ids}})
    db.exceptions.delete_many({"company_id": cid, "user_name": {"$regex": "^tscheck", "$options": "i"}})
    for coll in ("ai_drafts", "plans", "dispatches"):
        db[coll].delete_many({"employee_id": {"$in": ids}})
    db.push_tokens.delete_many({"user_id": {"$in": ids}})
    # hard-delete the throwaway people so team counts and visibility checks stay exact
    db.users.delete_many({"_id": {"$in": [u["_id"] for u in users]}})
