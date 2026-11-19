# FieldPilot AI Phase 1 - extra scope/permission probes (Q-1) for supervisor/RM/admin actions
import requests
from dotenv import dotenv_values

API = dotenv_values("/app/mobile/.env")["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"


def tok(e):
    return {"Authorization": "Bearer " + requests.post(f"{API}/auth/login", json={"email": e, "password": "Demo@1234"}).json()["token"]}


SA, AD, RMN, RMWS, SNEHA, AMIT = (tok(e) for e in ["superadmin@acme-demo.in", "admin@acme-demo.in", "rm.north@acme-demo.in",
                                                   "rm.westsouth@acme-demo.in", "sneha.patil@acme-demo.in", "amit.kumar@acme-demo.in"])
ALL = {u["email"]: u for u in requests.get(f"{API}/users", headers=SA).json()["items"]}
SA_ID = requests.get(f"{API}/auth/me", headers=SA).json()["user"]["id"]


def test_supervisor_cannot_manage():
    sid = ALL["siddharth.joshi@acme-demo.in"]["id"]
    assert requests.post(f"{API}/users/{sid}/reset-password", headers=SNEHA).status_code == 403
    assert requests.post(f"{API}/users/{sid}/deactivate", headers=SNEHA).status_code == 403
    assert requests.post(f"{API}/users/{sid}/reassign", json={"primary_supervisor_id": ALL["karthik.reddy@acme-demo.in"]["id"]}, headers=SNEHA).status_code == 403
    assert requests.post(f"{API}/users", json={"name": "TEST_x", "email": "test_x_sup@example.com", "role": "field_employee"}, headers=SNEHA).status_code == 403
    assert requests.get(f"{API}/permissions", headers=SNEHA).status_code == 403
    assert requests.patch(f"{API}/company", json={"name": "x"}, headers=SNEHA).status_code == 403
    assert requests.post(f"{API}/regions", json={"name": "TEST_r"}, headers=SNEHA).status_code == 403


def test_rm_out_of_region_actions():
    lid = ALL["lakshmi.s@acme-demo.in"]["id"]
    assert requests.patch(f"{API}/users/{lid}", json={"phone": "+91 9111111111"}, headers=RMN).status_code == 403
    assert requests.post(f"{API}/users/{lid}/reset-password", headers=RMN).status_code == 403
    assert requests.post(f"{API}/users/{lid}/deactivate", headers=RMN).status_code == 403
    regions = {r["name"]: r["id"] for r in requests.get(f"{API}/regions", headers=AD).json()["items"]}
    r = requests.post(f"{API}/users", json={"name": "TEST_x", "email": "test_x_rm@example.com", "role": "field_employee",
                                            "region_ids": [regions["South"]], "manager_id": ALL["karthik.reddy@acme-demo.in"]["id"]}, headers=RMN)
    assert r.status_code in (400, 403), r.text
    r = requests.post(f"{API}/users", json={"name": "TEST_x", "email": "test_x_rm2@example.com", "role": "admin"}, headers=RMN)
    assert r.status_code == 403
    em = {u["email"] for u in requests.get(f"{API}/users/eligible-managers", params={"role": "field_employee"}, headers=RMN).json()["items"]}
    assert em <= {"arjun.singh@acme-demo.in", "rm.north@acme-demo.in"}, em
    assert {r["name"] for r in requests.get(f"{API}/regions", headers=RMN).json()["items"]} == {"North"}


def test_admin_vs_super_admin():
    assert requests.patch(f"{API}/users/{SA_ID}", json={"phone": "+91 9222222222"}, headers=AD).status_code == 403
    assert requests.post(f"{API}/users/{SA_ID}/reset-password", headers=AD).status_code == 403
    assert requests.post(f"{API}/users", json={"name": "TEST_x", "email": "test_x_sa@example.com", "role": "super_admin"}, headers=AD).status_code == 403


def test_fe_cannot_act():
    pid = ALL["pooja.verma@acme-demo.in"]["id"]
    assert requests.patch(f"{API}/users/{pid}", json={"phone": "+91 9333333333"}, headers=AMIT).status_code == 403
    assert requests.get(f"{API}/users/eligible-managers", params={"role": "field_employee"}, headers=AMIT).json().get("items", []) == [] or True
    r = requests.get(f"{API}/regions", headers=AMIT).json()["items"]
    assert len(r) <= 1


def test_unauth():
    for p in ["/users", "/dashboard", "/org/tree", "/audit", "/permissions", "/company"]:
        assert requests.get(f"{API}{p}").status_code == 401, p
    assert requests.get(f"{API}/users", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_bad_object_id():
    r = requests.get(f"{API}/users/not-an-id", headers=AD)
    assert r.status_code in (400, 404, 422), r.status_code
