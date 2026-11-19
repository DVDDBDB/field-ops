from conftest import c, h, uid, create_user, login
from p6_helpers import fresh_company, xlsx, ist_today
import datetime as dt

MH = ['customer', 'site', 'date', 'start_time', 'duration_min', 'priority', 'timing', 'employee_email', 'purpose']


def _cust(tok, emp_id, name=None):
    r = c().post("/customers", json={"name": name or f"tscheck-p6-{uid()}", "category": "Retail", "status": "active",
                                      "sites": [{"name": "Main", "address": "Kurla West, Mumbai", "lat": 19.0866, "lng": 72.889}],
                                      "assigned_employee_id": emp_id}, headers=h(tok))
    assert r.status_code in (200, 201), r.text
    return r.json()


def _mtg(tok, cust, emp_id, date, start="10:00", timing="flexible"):
    r = c().post("/meetings", json={"customer_id": cust["id"], "site_id": cust["sites"][0]["id"], "date": date, "start_time": start,
                                    "duration_min": 30, "timing": timing, "priority": "medium", "purpose": "tscheck p6", "employee_id": emp_id}, headers=h(tok))
    assert r.status_code in (200, 201), r.text
    return r.json().get("meeting", r.json())


def test_move_fixed_confirm_and_bulk_assign():
    reg, sa, sup, emp, _ = fresh_company("p6sched")
    emp2 = create_user(sa, "p6sched", "field_employee", manager_id=sup["id"])["user"]
    d = (ist_today() + dt.timedelta(days=6)).isoformat()
    cust = _cust(sa, emp["id"])
    fx = _mtg(sa, cust, emp["id"], d, "11:00", "fixed")
    r = c().post(f"/web/visits/{fx['id']}/move", json={"employee_id": emp2["id"]}, headers=h(sa))
    assert r.status_code == 409 and "fixed appointment" in r.text.lower(), r.text
    r = c().post(f"/web/visits/{fx['id']}/move", json={"employee_id": emp2["id"], "confirm_fixed": True, "assign_anyway": True}, headers=h(sa))
    assert r.status_code == 200, r.text
    assert c().get(f"/meetings/{fx['id']}", headers=h(sa)).json().get("employee_id", emp2["id"]) == emp2["id"]
    fl = _mtg(sa, cust, emp["id"], d, "15:00")
    r = c().post("/web/visits/bulk-assign", json={"meeting_ids": [fl["id"], "000000000000000000000000"], "employee_id": emp2["id"]}, headers=h(sa))
    assert r.status_code == 200, r.text
    assert "1 assigned, 1 skipped" in r.json()["message"]


def test_meetings_import_preview_confirm_and_rejections():
    reg, sa, sup, emp, _ = fresh_company("p6imp")
    cust = _cust(sa, emp["id"], name=f"tscheck-imp-{uid()}")
    d = (ist_today() + dt.timedelta(days=8)).isoformat()
    rows = [[cust["name"], "Main", d, f"{9 + i}:00".zfill(5), 30, "medium", "flexible", emp["email"], "tscheck import"] for i in range(8)]
    rows += [["No Such Customer", "Main", d, "10:00", 30, "medium", "flexible", emp["email"], "x"],
             [cust["name"], "Main", "not-a-date", "10:00", 30, "medium", "flexible", emp["email"], "x"]]
    files = {"file": ("m.xlsx", xlsx(MH, rows), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    r = c().post("/imports/meetings/preview", files=files, headers=h(sa))
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["valid_rows"] == 8 and p["error_rows"] == 2
    assert all(e.startswith("Row ") for e in p["errors"])
    before = c().get(f"/web/visits?tab=planned&range=custom&from={d}&to={d}", headers=h(sa)).json()["counts"]["planned"]
    assert before == 0
    r = c().post(f"/imports/confirm/{p['token']}", headers=h(sa))
    assert r.status_code == 200 and "8 imported, 2 skipped" in r.text, r.text
    # csv rejected
    r = c().post("/imports/meetings/preview", files={"file": ("m.csv", b"customer,date\n", "text/csv")}, headers=h(sa))
    assert r.status_code == 400, r.text
    # missing columns
    r = c().post("/imports/meetings/preview", files={"file": ("m.xlsx", xlsx(["customer"], [["x"]]), "application/octet-stream")}, headers=h(sa))
    assert r.status_code == 400 and "start_time" in r.text, r.text
    # customer duplicates
    CH = ['name', 'category', 'status', 'site_name', 'site_address', 'lat', 'lng', 'contact_name', 'contact_phone', 'assigned_employee_email']
    crow = [[f"tscheck-cimp-{uid()}", "Retail", "lead", "HO", "Linking Road, Mumbai", 19.06, 72.83, "tscheck c", "+919800000002", emp["email"]]]
    f = lambda: {"file": ("c.xlsx", xlsx(CH, crow), "application/octet-stream")}
    p1 = c().post("/imports/customers/preview", files=f(), headers=h(sa)).json()
    assert c().post(f"/imports/confirm/{p1['token']}", headers=h(sa)).status_code == 200
    p2 = c().post("/imports/customers/preview", files=f(), headers=h(sa))
    assert "duplicate" in p2.text.lower(), p2.text
