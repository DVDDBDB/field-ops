from conftest import c, h, login, new_emp, SNEHA_ID, ARJUN_ID
from p6_helpers import web_login, fresh_company

MSG = "The web dashboard is for managers. Please use the FieldPilot mobile app."


def test_field_employee_blocked_on_web():
    r = web_login("amit.kumar@acme-demo.in")
    assert r.status_code == 403 and r.json()["detail"] == MSG
    # mobile login (no X-Client) still works
    t = login("amit.kumar@acme-demo.in")
    a = c().get("/web/access", headers=h(t)).json()
    assert a["allowed"] is False and a["message"] == MSG
    assert c().get("/web/overview?range=today", headers=h(t)).status_code == 403
    assert c().get("/reports/visits?range=week", headers=h(t)).status_code == 403


def test_admin_and_supervisor_scope():
    at = web_login("admin@acme-demo.in").json()["token"]
    st = web_login("sneha.patil@acme-demo.in").json()["token"]
    ov_a = c().get("/web/overview?range=week", headers=h(at)).json()
    ov_s = c().get("/web/overview?range=week", headers=h(st)).json()
    assert ov_s["kpis"]["employees"] < ov_a["kpis"]["employees"]
    names = {e["employee"] for e in ov_s["latest_exceptions"]}
    assert not names & {"Amit Kumar", "Lakshmi Subramanian", "Pooja Verma"}
    assert c().get("/audit", headers=h(st)).status_code == 403
    # focus on Arjun's team
    r = c().get(f"/web/overview?range=week&supervisor_id={ARJUN_ID}", headers=h(at))
    assert r.status_code == 200
    # week range differs from today
    assert c().get("/web/overview?range=week", headers=h(at)).json()["range"]["key"] == "week"


def test_theme_preference_roundtrip():
    _, _, sup, _, toks = fresh_company("p6theme")
    t = toks["sup"]
    r = c().put("/auth/me/preferences", json={"theme": "dark"}, headers=h(t))
    assert r.status_code == 200, r.text
    assert c().get("/auth/me", headers=h(t)).json()["user"]["theme"] == "dark"
