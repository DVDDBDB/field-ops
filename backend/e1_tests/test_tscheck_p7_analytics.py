"""JRN-223..226 / Q-53: analytics charts, filters, AI insights numbers, export totals, performance cards."""
import io
import re
import time
import openpyxl
from conftest import c, h, login, admin_tok, SNEHA_EMAIL, SIDDHARTH_ID

SECTIONS = ["totals", "completion_trend", "per_employee", "workload", "location", "branch", "supervisor", "route_efficiency"]


def test_analytics_filters_insights_export_cards():
    adm = admin_tok()
    t0 = time.time()
    r = c().get("/analytics", params={"range": "month"}, headers=h(adm), timeout=30)
    assert r.status_code == 200 and time.time() - t0 < 6, (r.status_code, time.time() - t0)
    a = r.json()
    for s in SECTIONS:
        assert s in a, s
    assert a["route_note"], "route efficiency note expected without Google key"
    # filter changes data
    f = c().get("/analytics", params={"range": "month", "employee_id": SIDDHARTH_ID}, headers=h(adm)).json()
    assert {p.get("employee_id") or p.get("id") for p in f["per_employee"]} <= {SIDDHARTH_ID}, f["per_employee"][:2]
    assert f["totals"]["planned"] < a["totals"]["planned"]
    # insights 3-5 with numbers present in data
    r = c().get("/analytics/insights", params={"range": "month"}, headers=h(adm), timeout=90)
    assert r.status_code == 200, r.text
    ins = r.json()["items"]
    assert 3 <= len(ins) <= 5, len(ins)
    blob = str(a)
    bad = [(n, i["text"]) for i in ins for n in re.findall(r"\b\d+(?:\.\d+)?\b", i["text"]) if n not in blob]
    assert not bad, f"insight numbers not in analytics data: {bad}"
    # Excel export totals match screen
    x = c().get("/analytics/export", params={"format": "xlsx", "range": "month"}, headers=h(adm), timeout=60)
    assert x.status_code == 200 and x.content[:2] == b"PK"
    wb = openpyxl.load_workbook(io.BytesIO(x.content), data_only=True)
    cells = " ".join(str(v) for ws in wb.worksheets for row in ws.iter_rows(values_only=True) for v in row if v is not None)
    for k in ("planned", "completed", "missed"):
        assert str(a["totals"][k]) in cells, (k, a["totals"][k])
    p = c().get("/analytics/export", params={"format": "pdf", "range": "month"}, headers=h(adm), timeout=60)
    assert p.status_code == 200 and p.content[:4] == b"%PDF"
    # performance cards
    sid = login("siddharth.joshi@acme-demo.in")
    me = c().get("/analytics/me", headers=h(sid)).json()
    assert me["kind"] == "my" and me["people"] == 1
    assert c().get("/analytics", headers=h(sid)).status_code == 403
    sup = login(SNEHA_EMAIL)
    team = c().get("/analytics/me", headers=h(sup)).json()
    assert team["kind"] == "team" and team["title"] == "Team performance", team
    ids = {u["id"] for u in c().get("/users", headers=h(sup)).json()["items"] if u["role"] == "field_employee"}
    per = c().get("/analytics", params={"range": "week"}, headers=h(sup)).json()["per_employee"]
    assert {p.get("employee_id") or p.get("id") for p in per} <= ids and team["people"] <= len(ids), per
