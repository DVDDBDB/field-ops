import io
import openpyxl
from conftest import c, h, uid
from p6_helpers import web_login, fresh_company, ist_today
import datetime as dt


def test_visits_export_totals_match_json():
    t = web_login("admin@acme-demo.in").json()["token"]
    j = c().get("/reports/visits?range=month&group_by=employee", headers=h(t)).json()
    assert any(r.get("demo") for r in j["rows"])
    x = c().get("/reports/visits?range=month&group_by=employee&format=xlsx", headers=h(t))
    assert x.status_code == 200
    ws = openpyxl.load_workbook(io.BytesIO(x.content)).active
    cells = [[v for v in r] for r in ws.iter_rows(values_only=True)]
    flat = " ".join(str(v) for r in cells for v in r if v is not None)
    assert "Acme Field Services" in flat and "Generated" in flat and "Demo" in flat
    tot = [str(v) for r in cells for v in r if v is not None and str(v).lower().startswith("total")]
    assert any(str(j["totals"]["total"]) in v for v in tot) or j["totals"]["total"] in [v for r in cells for v in r], (tot, j["totals"])
    assert f"completed: {j['totals']['completed']}" in flat
    p = c().get("/reports/visits?range=month&group_by=employee&format=pdf", headers=h(t))
    assert p.status_code == 200 and p.content[:4] == b"%PDF"


def test_sneha_travel_only_team():
    t = web_login("sneha.patil@acme-demo.in").json()["token"]
    j = c().get("/reports/travel?range=week", headers=h(t)).json()
    names = {r.get("group") or r.get("employee") for r in j["rows"]}
    assert not names & {"Amit Kumar", "Lakshmi Subramanian", "Pooja Verma", "Vignesh Rao"}, names


def test_custom_attendance_every_day():
    _, sa, _, emp, _ = fresh_company("p6att")
    f = (ist_today() - dt.timedelta(days=10)).isoformat()
    to = (ist_today() - dt.timedelta(days=8)).isoformat()
    j = c().get(f"/reports/attendance?range=custom&from={f}&to={to}", headers=h(sa)).json()
    mine = [r for r in j["rows"] if r.get("employee") == emp["name"]]
    assert len(mine) == 3, mine
    assert {r.get("status_label") or r.get("status") for r in mine} <= {"Not checked in", "Day off"}


def test_follow_up_reschedule_past_rejected():
    _, sa, sup, emp, _ = fresh_company("p6fu")
    cr = c().post("/customers", json={"name": f"tscheck-fu-{uid()}", "category": "Retail", "status": "active",
                                       "sites": [{"name": "Main", "address": "Mumbai", "lat": 19.08, "lng": 72.88}], "assigned_employee_id": emp["id"]}, headers=h(sa)).json()
    d = (ist_today() + dt.timedelta(days=3)).isoformat()
    r = c().post("/follow-ups", json={"customer_id": cr["id"], "date": d, "time": "11:00", "remarks": "tscheck fu", "responsible_id": emp["id"]}, headers=h(sa))
    assert r.status_code in (200, 201), r.text
    fid = r.json().get("id") or r.json()["follow_up"]["id"]
    r = c().post(f"/web/follow-ups/{fid}/reschedule", json={"date": "2020-01-01"}, headers=h(sa))
    assert r.status_code == 400 and "Follow-up date must be in the future" in r.text
    nd = (ist_today() + dt.timedelta(days=9)).isoformat()
    r = c().post(f"/web/follow-ups/{fid}/reschedule", json={"date": nd}, headers=h(sa))
    assert r.status_code == 200 and nd in r.text, r.text


def test_plan_review_notifies_employee():
    from conftest import login as _l
    _, sa, sup, emp, toks = fresh_company("p6plan")
    cr = c().post("/customers", json={"name": f"tscheck-pl-{uid()}", "category": "Retail", "status": "active",
                                       "sites": [{"name": "Main", "address": "Mumbai", "lat": 19.08, "lng": 72.88}], "assigned_employee_id": emp["id"]}, headers=h(sa)).json()
    days = [(ist_today() + dt.timedelta(days=n)).isoformat() for n in (2, 3)]
    for d in days:
        r = c().post("/meetings", json={"customer_id": cr["id"], "site_id": cr["sites"][0]["id"], "date": d, "start_time": "10:00", "duration_min": 30,
                                        "timing": "flexible", "priority": "medium", "purpose": "tscheck plan", "employee_id": emp["id"]}, headers=h(sa))
        assert r.status_code in (200, 201), r.text
        assert c().post(f"/plans/{emp['id']}/{d}/submit", json={}, headers=h(toks["emp"])).status_code == 200
    assert c().post(f"/plans/{emp['id']}/{days[0]}/approve", json={}, headers=h(toks["sup"])).json()["status"] == "approved"
    r = c().post(f"/plans/{emp['id']}/{days[1]}/request-changes", json={"comment": "tscheck reorder"}, headers=h(toks["sup"]))
    assert r.status_code == 200 and r.json()["status"] == "changes_requested"
    items = c().get("/notifications", headers=h(toks["emp"])).json()["items"]
    assert len(items) >= 2, f"employee got {len(items)} notifications after approve + request-changes"
