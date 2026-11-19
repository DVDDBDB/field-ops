# FieldPilot AI Phase 1 - backend regression tests (auth, companies, hierarchy, people mgmt, visibility, permissions, audit)
import os
import time
import uuid

import pytest
import requests
from dotenv import dotenv_values

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or dotenv_values("/app/mobile/.env")["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"
PW = "Demo@1234"
CREATED_USER_IDS: list = []
CREATED_COMPANY_IDS: list = []


def login(email, password=PW):
    return requests.post(f"{API}/auth/login", json={"email": email, "password": password}, timeout=30)


def tok(email, password=PW):
    r = login(email, password)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def H(t):
    return {"Authorization": f"Bearer {t}"}


def uid():
    return uuid.uuid4().hex[:8]


@pytest.fixture(scope="session")
def T():
    return {k: tok(e) for k, e in {
        "sa": "superadmin@acme-demo.in", "admin": "admin@acme-demo.in", "rmn": "rm.north@acme-demo.in",
        "rmws": "rm.westsouth@acme-demo.in", "arjun": "arjun.singh@acme-demo.in", "sneha": "sneha.patil@acme-demo.in",
        "karthik": "karthik.reddy@acme-demo.in", "meera": "meera.nair@acme-demo.in", "amit": "amit.kumar@acme-demo.in",
    }.items()}


@pytest.fixture(scope="session", autouse=True)
def baseline(T):
    # snapshot seed counts BEFORE any test creates data
    return {
        "teams": {k: requests.get(f"{API}/dashboard", headers=H(T[k])).json()["team_count"] for k in ["arjun", "sneha", "karthik", "meera"]},
        "roles": requests.get(f"{API}/dashboard", headers=H(T["sa"])).json()["role_counts"],
    }


@pytest.fixture(scope="session")
def people(T):
    r = requests.get(f"{API}/users", headers=H(T["admin"]))
    items = r.json()["items"]
    by_email = {u["email"]: u for u in items}
    me = requests.get(f"{API}/auth/me", headers=H(T["admin"])).json()
    by_email["admin@acme-demo.in"] = me["user"]
    return by_email, me


@pytest.fixture(scope="session")
def regions(T):
    return {r["name"]: r for r in requests.get(f"{API}/regions", headers=H(T["admin"])).json()["items"]}


def mk_fe(T, people, regions, sup_email="sneha.patil@acme-demo.in", region="West"):
    by_email, _ = people
    body = {"name": f"TEST_FE {uid()}", "email": f"test_{uid()}@example.com", "phone": "+91 9876543210",
            "employee_code": f"T{uid()}", "role": "field_employee",
            "region_ids": [regions[region]["id"]], "manager_id": by_email[sup_email]["id"]}
    r = requests.post(f"{API}/users", json=body, headers=H(T["admin"]))
    assert r.status_code == 201, r.text
    d = r.json()
    CREATED_USER_IDS.append(d["user"]["id"])
    return d, body


def walk(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, v
            yield from walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v)


# ---------- Login & sessions ----------
class TestAuth:
    def test_sa_login_payload(self):
        r = login("superadmin@acme-demo.in")
        assert r.status_code == 200
        d = r.json()
        assert d["user"]["role"] == "super_admin" and "token" in d and "capabilities" in d
        assert "password_hash" not in str(d)

    def test_wrong_password(self):
        r = login("admin@acme-demo.in", "wrong-pass")
        assert r.status_code == 401 and r.json()["detail"] == "Incorrect email or password"

    def test_demo_login_all_roles(self):
        for role in ["super_admin", "admin", "regional_manager", "supervisor", "field_employee"]:
            r = requests.post(f"{API}/auth/demo-login", json={"role": role})
            assert r.status_code == 200, (role, r.text)
            assert r.json()["user"]["role"] == role

    def test_logout_invalidates_token(self):
        t = tok("rm.north@acme-demo.in")
        assert requests.post(f"{API}/auth/logout", headers=H(t)).status_code in (200, 204)
        assert requests.get(f"{API}/auth/me", headers=H(t)).status_code == 401

    def test_google_invalid_session(self):
        r = requests.post(f"{API}/auth/google", json={"session_id": "invalid_xyz"})
        assert r.status_code in (401, 502), r.text
        assert "token" not in r.json()

    def test_openapi(self):
        r = requests.get(f"{API}/openapi.json")
        assert r.status_code == 200
        paths = r.json()["paths"]
        for p in ["/api/auth/login", "/api/users", "/api/org/tree", "/api/permissions", "/api/audit"]:
            assert p in paths, p

    def test_lockout_throwaway(self, T, people, regions):
        d, body = mk_fe(T, people, regions)
        for i in range(5):
            r = login(body["email"], "badpass99")
            assert r.status_code == 401, (i, r.text)
        r = login(body["email"], d["temporary_password"])
        assert r.status_code == 429 and r.json()["detail"] == "Too many attempts. Try again in 15 minutes."


# ---------- Companies ----------
class TestCompanies:
    def test_register_and_isolation(self, people):
        by_email, _ = people
        email = f"test_owner_{uid()}@example.com"
        r = requests.post(f"{API}/auth/register-company",
                          json={"company_name": "TEST_Co", "name": "TEST Owner", "email": email, "password": "Passw0rd!"})
        assert r.status_code in (200, 201), r.text
        d = r.json()
        CREATED_COMPANY_IDS.append(d["company"]["id"])
        CREATED_USER_IDS.append(d["user"]["id"])
        assert d["user"]["role"] == "super_admin"
        t = d["token"]
        dash = requests.get(f"{API}/dashboard", headers=H(t)).json()
        assert dash["has_team"] is False
        lst = requests.get(f"{API}/users", headers=H(t)).json()
        assert lst["count"] == 0
        demo_id = by_email["amit.kumar@acme-demo.in"]["id"]
        assert requests.get(f"{API}/users/{demo_id}", headers=H(t)).status_code == 404
        for verb, path in [("patch", f"/users/{demo_id}"), ("post", f"/users/{demo_id}/deactivate"),
                           ("post", f"/users/{demo_id}/reset-password")]:
            rr = getattr(requests, verb)(f"{API}{path}", json={"phone": "+911234567890"}, headers=H(t))
            assert rr.status_code == 404, (path, rr.status_code)
        assert requests.get(f"{API}/org/tree", headers=H(t)).json()["total"] == 1

    def test_register_duplicate(self):
        r = requests.post(f"{API}/auth/register-company",
                          json={"company_name": "Dup", "name": "X", "email": "admin@acme-demo.in", "password": "Passw0rd!"})
        assert r.status_code == 409 and r.json()["detail"] == "A user with this email already exists"

    def test_company_defaults(self, T):
        c = requests.get(f"{API}/company", headers=H(T["sa"])).json()
        assert c["timezone"] == "Asia/Kolkata" and c["currency"] == "INR"
        assert requests.patch(f"{API}/company", json={"timezone": "UTC"}, headers=H(T["admin"])).status_code == 403


# ---------- Hierarchy & visibility ----------
class TestVisibility:
    def test_seed_team_counts(self, baseline):
        assert baseline["teams"] == {"arjun": 3, "sneha": 4, "karthik": 4, "meera": 2}, baseline["teams"]

    def test_sa_role_counts(self, baseline):
        assert baseline["roles"] == {"super_admin": 1, "admin": 1, "regional_manager": 2, "supervisor": 4, "field_employee": 12}, baseline["roles"]

    def test_org_tree_meera_under_admin(self, T):
        d = requests.get(f"{API}/org/tree", headers=H(T["admin"])).json()
        sa = d["roots"][0]
        assert sa["role"] == "super_admin"
        admin = [c for c in sa["children"] if c["role"] == "admin"][0]
        assert any(c["name"] == "Meera Nair" for c in admin["children"])

    def test_reporting_loop(self, T, people):
        by_email, _ = people
        rm = by_email["rm.north@acme-demo.in"]["id"]
        r = requests.patch(f"{API}/users/{rm}", json={"manager_id": by_email["arjun.singh@acme-demo.in"]["id"]}, headers=H(T["admin"]))
        assert r.status_code in (400, 409, 422) and "reporting loop" in r.json()["detail"], r.text

    def test_fe_scope(self, T, people):
        by_email, _ = people
        r = requests.get(f"{API}/users", headers=H(T["amit"]))
        assert r.status_code == 403 or [u["email"] for u in r.json()["items"]] == ["amit.kumar@acme-demo.in"]
        assert requests.get(f"{API}/users/{by_email['pooja.verma@acme-demo.in']['id']}", headers=H(T["amit"])).status_code == 403
        assert requests.get(f"{API}/org/tree", headers=H(T["amit"])).status_code == 403

    def test_supervisor_scope(self, T, people):
        by_email, _ = people
        r = requests.get(f"{API}/users", headers=H(T["karthik"])).json()
        emails = {u["email"] for u in r["items"]}
        assert "nikhil.pawar@acme-demo.in" in emails and "amit.kumar@acme-demo.in" not in emails
        assert requests.get(f"{API}/users/{by_email['amit.kumar@acme-demo.in']['id']}", headers=H(T["karthik"])).status_code == 403
        r2 = requests.get(f"{API}/users", params={"q": "ni"}, headers=H(T["sneha"])).json()
        assert all(u["role"] == "field_employee" for u in r2["items"])

    def test_rm_north_scope(self, T, people):
        by_email, _ = people
        d = requests.get(f"{API}/dashboard", headers=H(T["rmn"])).json()
        assert [r["name"] for r in d["regions"]] == ["North"]
        emails = {u["email"] for u in requests.get(f"{API}/users", headers=H(T["rmn"])).json()["items"]}
        assert emails == {"arjun.singh@acme-demo.in", "amit.kumar@acme-demo.in", "pooja.verma@acme-demo.in", "rahul.yadav@acme-demo.in"}, emails
        for e in ["sneha.patil@acme-demo.in", "lakshmi.s@acme-demo.in", "meera.nair@acme-demo.in", "admin@acme-demo.in"]:
            assert requests.get(f"{API}/users/{by_email[e]['id']}", headers=H(T["rmn"])).status_code == 403, e

    def test_nikhil_two_supervisors(self, T, people):
        by_email, _ = people
        d = requests.get(f"{API}/users/{by_email['nikhil.pawar@acme-demo.in']['id']}", headers=H(T["admin"])).json()
        assert d["manager"]["name"] == "Sneha Patil"
        assert [s["name"] for s in d["additional_supervisors"]] == ["Karthik Reddy"]

    def test_no_password_hash_anywhere(self, T, people):
        by_email, _ = people
        for path in ["/auth/me", "/users", f"/users/{by_email['amit.kumar@acme-demo.in']['id']}", "/org/tree",
                     "/dashboard", "/audit?limit=200", "/users/eligible-managers?role=field_employee"]:
            body = requests.get(f"{API}{path}", headers=H(T["sa"])).json()
            keys = {k for k, _ in walk(body)}
            assert not keys & {"password_hash", "password", "_id"}, (path, keys & {"password_hash", "password", "_id"})
            assert "$2b$" not in str(body), path


# ---------- Employee management ----------
class TestPeople:
    def test_add_fe_and_forced_change(self, T, people, regions):
        d, body = mk_fe(T, people, regions)
        assert d["temporary_password"]
        team = requests.get(f"{API}/dashboard", headers=H(T["sneha"])).json()["team"]
        assert body["email"] in [u["email"] for u in team]
        r = login(body["email"], d["temporary_password"])
        assert r.status_code == 200 and r.json()["must_change_password"] is True
        t = r.json()["token"]
        short = requests.post(f"{API}/auth/change-password", json={"new_password": "abc123"}, headers=H(t))
        assert short.status_code in (400, 422) and short.json()["detail"] == "Password must be at least 8 characters"
        ok = requests.post(f"{API}/auth/change-password", json={"new_password": "NewPass#2026", "current_password": d["temporary_password"]}, headers=H(t))
        assert ok.status_code == 200, ok.text
        dash = requests.get(f"{API}/dashboard", headers=H(t))
        if dash.status_code == 401:
            t = tok(body["email"], "NewPass#2026")
            dash = requests.get(f"{API}/dashboard", headers=H(t))
        dd = dash.json()
        assert dd["primary_supervisor"]["name"] == "Sneha Patil"
        assert dd["today"]["empty_message"] == "Your visits will appear here"

    def test_duplicate_email(self, T):
        r = requests.post(f"{API}/users", json={"name": "TEST dup", "email": "amit.kumar@acme-demo.in", "role": "field_employee"}, headers=H(T["admin"]))
        assert r.status_code == 409 and r.json()["detail"] == "A user with this email already exists"

    def test_fe_requires_supervisor(self, T, regions):
        r = requests.post(f"{API}/users", json={"name": "TEST nosup", "email": f"test_{uid()}@example.com", "role": "field_employee",
                                                "region_ids": [regions["West"]["id"]]}, headers=H(T["admin"]))
        assert r.status_code in (400, 422) and r.json()["detail"] == "Choose a supervisor for this field employee", r.text

    def test_reassign_admin_and_rm(self, T, people, regions):
        by_email, _ = people
        d, _ = mk_fe(T, people, regions)
        fid = d["user"]["id"]
        k0 = requests.get(f"{API}/dashboard", headers=H(T["karthik"])).json()["team_count"]
        s0 = requests.get(f"{API}/dashboard", headers=H(T["sneha"])).json()["team_count"]
        kid = by_email["karthik.reddy@acme-demo.in"]["id"]
        r = requests.post(f"{API}/users/{fid}/reassign", json={"primary_supervisor_id": kid}, headers=H(T["admin"]))
        assert r.status_code == 200 and r.json()["manager"]["name"] == "Karthik Reddy"
        assert requests.get(f"{API}/dashboard", headers=H(T["karthik"])).json()["team_count"] == k0 + 1
        assert requests.get(f"{API}/dashboard", headers=H(T["sneha"])).json()["team_count"] == s0 - 1
        a = requests.get(f"{API}/audit", params={"action": "user.reassigned"}, headers=H(T["sa"])).json()["items"]
        assert a and a[0]["target"]["id"] == fid and a[0]["before"] != a[0]["after"], a[:1]
        # RM West+South reassigns back within region
        sid = by_email["sneha.patil@acme-demo.in"]["id"]
        r = requests.post(f"{API}/users/{fid}/reassign", json={"primary_supervisor_id": sid}, headers=H(T["rmws"]))
        assert r.status_code == 200, r.text
        # RM West+South on North employee -> 403
        r = requests.post(f"{API}/users/{by_email['amit.kumar@acme-demo.in']['id']}/reassign", json={"primary_supervisor_id": sid}, headers=H(T["rmws"]))
        assert r.status_code == 403
        # RM North moving own employee to out-of-region supervisor -> 403
        r = requests.post(f"{API}/users/{by_email['amit.kumar@acme-demo.in']['id']}/reassign", json={"primary_supervisor_id": sid}, headers=H(T["rmn"]))
        assert r.status_code == 403

    def test_deactivate_fe(self, T, people, regions):
        d, body = mk_fe(T, people, regions)
        t = tok(body["email"], d["temporary_password"])
        r = requests.post(f"{API}/users/{d['user']['id']}/deactivate", headers=H(T["admin"]))
        assert r.status_code == 200 and r.json()["status"] == "inactive"
        assert requests.get(f"{API}/auth/me", headers=H(t)).status_code == 401
        r = login(body["email"], d["temporary_password"])
        assert r.status_code == 403 and r.json()["detail"] == "Your account is deactivated. Contact your admin."

    def test_deactivate_manager_with_team(self, T, people):
        by_email, _ = people
        n = requests.get(f"{API}/dashboard", headers=H(T["sneha"])).json()["team_count"]
        r = requests.post(f"{API}/users/{by_email['sneha.patil@acme-demo.in']['id']}/deactivate", headers=H(T["admin"]))
        assert r.status_code in (400, 409) and r.json()["detail"] == f"Reassign this person's {n} team members before deactivating", r.text
        assert requests.get(f"{API}/users/{by_email['sneha.patil@acme-demo.in']['id']}", headers=H(T["admin"])).json()["status"] == "active"
        r = requests.post(f"{API}/users/{by_email['karthik.reddy@acme-demo.in']['id']}/deactivate", headers=H(T["admin"]))
        assert r.json()["detail"] == "Reassign this person's 4 team members before deactivating", r.text

    def test_reset_password(self, T, people, regions):
        d, body = mk_fe(T, people, regions)
        t = tok(body["email"], d["temporary_password"])
        r = requests.post(f"{API}/users/{d['user']['id']}/reset-password", headers=H(T["admin"]))
        assert r.status_code == 200
        newp = r.json()["temporary_password"]
        assert requests.get(f"{API}/auth/me", headers=H(t)).status_code == 401
        assert login(body["email"], d["temporary_password"]).status_code == 401
        r2 = login(body["email"], newp)
        assert r2.status_code == 200 and r2.json()["must_change_password"] is True

    def test_last_super_admin_guard(self, T, people):
        _, me = people
        sa_id = requests.get(f"{API}/auth/me", headers=H(T["sa"])).json()["user"]["id"]
        r = requests.patch(f"{API}/users/{sa_id}", json={"role": "admin"}, headers=H(T["admin"]))
        assert r.status_code == 400 and r.json()["detail"] == "A company needs at least one Super Admin", r.text
        r = requests.post(f"{API}/users/{sa_id}/deactivate", headers=H(T["admin"]))
        assert r.status_code == 400 and r.json()["detail"] == "A company needs at least one Super Admin", r.text


# ---------- Permissions & audit ----------
class TestPermissionsAudit:
    def test_admin_permissions_forbidden(self, T):
        assert requests.get(f"{API}/permissions", headers=H(T["admin"])).status_code == 403
        assert requests.put(f"{API}/permissions/supervisors_edit_team_profiles", json={"enabled": True}, headers=H(T["admin"])).status_code == 403

    def test_supervisor_edit_toggle(self, T, people):
        by_email, _ = people
        sid = by_email["siddharth.joshi@acme-demo.in"]["id"]
        orig = requests.get(f"{API}/users/{sid}", headers=H(T["admin"])).json()["phone"]
        assert requests.patch(f"{API}/users/{sid}", json={"phone": "+91 9000000001"}, headers=H(T["sneha"])).status_code == 403
        try:
            r = requests.put(f"{API}/permissions/supervisors_edit_team_profiles", json={"enabled": True}, headers=H(T["sa"]))
            assert r.status_code == 200
            g = requests.get(f"{API}/users/{sid}", headers=H(T["sneha"])).json()
            assert g["can"].get("edit") is True, g["can"]
            r = requests.patch(f"{API}/users/{sid}", json={"phone": "+91 9000000001"}, headers=H(T["sneha"]))
            assert r.status_code == 200, r.text
            assert "9000000001" in requests.get(f"{API}/users/{sid}", headers=H(T["admin"])).json()["phone"]
        finally:
            requests.put(f"{API}/permissions/supervisors_edit_team_profiles", json={"enabled": False}, headers=H(T["sa"]))
            requests.patch(f"{API}/users/{sid}", json={"phone": orig}, headers=H(T["admin"]))
        assert requests.patch(f"{API}/users/{sid}", json={"phone": "+91 9000000002"}, headers=H(T["sneha"])).status_code == 403
        a = requests.get(f"{API}/audit", params={"action": "permission.changed"}, headers=H(T["sa"])).json()["items"]
        assert a[0]["before"] == {"enabled": True} and a[0]["after"] == {"enabled": False}

    def test_audit_access_and_order(self, T):
        for k in ["arjun", "rmn", "amit"]:
            assert requests.get(f"{API}/audit", headers=H(T[k])).status_code == 403, k
        items = requests.get(f"{API}/audit", params={"limit": 100}, headers=H(T["admin"])).json()["items"]
        ts = [i["created_at"] for i in items]
        assert ts == sorted(ts, reverse=True)
        acts = {i["action"] for i in items}
        assert any("login" in a and "fail" in a for a in acts), acts
        f = requests.get(f"{API}/audit", params={"action": "user.created"}, headers=H(T["sa"])).json()["items"]
        assert f and all(i["action"] == "user.created" for i in f) and f[0]["actor"] and f[0]["target"]


def teardown_module(module):
    # cleanup: remove ONLY records created by this run, by id
    from pymongo import MongoClient
    from bson import ObjectId
    env = dotenv_values("/app/backend/.env")
    db = MongoClient(env["MONGO_URL"])[env["DB_NAME"]]
    ids = [ObjectId(i) for i in CREATED_USER_IDS]
    db.users.delete_many({"_id": {"$in": ids}})
    db.sessions.delete_many({"user_id": {"$in": CREATED_USER_IDS}})
    for cid in CREATED_COMPANY_IDS:
        db.companies.delete_one({"_id": ObjectId(cid)})
        db.regions.delete_many({"company_id": cid})
        db.audit_logs.delete_many({"company_id": cid})
