"""JRN-252..258, Q-60: expenses & travel allowance (throwaway company) + scoped report (demo, read-only)."""
import datetime as dt
from conftest import c, h, today_ist, login, ARJUN_EMAIL, SITE
from p8_helpers import p8_company, upload, pt, post_points


def _list(tok, **p):
    r = c().get("/expenses", params=p, headers=h(tok))
    assert r.status_code == 200, r.text
    j = r.json()
    return j.get("items", j)


def test_travel_allowance_and_policy_flow():
    ctx = p8_company("exp")
    e, d = ctx["emp"], today_ist()
    yday = (dt.date.fromisoformat(d) - dt.timedelta(days=1)).isoformat()
    r = c().get("/expenses/travel-allowance", params={"date": yday}, headers=h(e))
    assert r.status_code == 200 and r.json() == {"available": False, "message": "No tracked distance for this day"}, r.text
    r = c().post("/attendance/check-in", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10, "is_mock": False}, headers=h(e))
    assert r.status_code in (200, 201), r.text
    post_points(e, [pt(SITE[0], SITE[1]), pt(SITE[0] + 0.01, SITE[1], off=1), pt(SITE[0] + 0.02, SITE[1], off=2)])
    pv = c().get("/expenses/travel-allowance", params={"date": d}, headers=h(e)).json()
    assert pv["available"] and pv["rate"] == 4 and pv["travel_mode"] == "two_wheeler", pv
    assert abs(pv["amount"] - round(pv["km"] * 4, 2)) < 0.01, pv
    r = c().post("/expenses", json={"type": "Travel allowance", "date": d, "amount": 99999}, headers=h(e))
    assert r.status_code == 201, r.text
    ta = r.json()
    assert ta["amount"] == pv["amount"] and ta["km"] == pv["km"], ta
    r = c().post("/expenses", json={"type": "Travel allowance", "date": d}, headers=h(e))
    assert r.status_code == 400 and r.json()["detail"] == f"Travel allowance already claimed for {dt.date.fromisoformat(d).strftime('%d %b')}", r.text
    r = c().post("/expenses", json={"type": "Food", "date": d, "amount": 200}, headers=h(e))
    assert r.status_code == 400 and r.json()["detail"] == "Attach a receipt", r.text
    fid = upload(e, "receipt", ctx["emp_u"]["id"])
    r = c().post("/expenses", json={"type": "Food", "date": d, "amount": 600, "receipt_file_id": fid}, headers=h(e))
    assert r.status_code == 201, r.text
    food = r.json()
    assert food.get("over_limit") or "Over policy limit" in str(food), food
    fid2 = upload(e, "receipt", ctx["emp_u"]["id"])
    r = c().post("/expenses", json={"type": "Parking/Toll", "date": d, "amount": 100, "receipt_file_id": fid2}, headers=h(e))
    assert r.status_code == 201, r.text
    park = r.json()
    # rate change affects only new claims
    r = c().put("/tracking/settings", json={"expense_rates": {"two_wheeler": 5, "car": 10}}, headers=h(ctx["sa"]))
    assert r.status_code == 200, r.text
    assert c().get("/expenses/travel-allowance", params={"date": d}, headers=h(e)).json()["rate"] == 5
    mine = {x["id"]: x for x in _list(e)}
    assert mine[ta["id"]]["amount"] == pv["amount"] and mine[ta["id"]]["rate"] == 4, mine[ta["id"]]
    # supervisor decisions
    r = c().post(f"/expenses/{food['id']}/decide", json={"decision": "approve", "approved_amount": 400, "reduce_reason": "tscheck limit", "comment": ""}, headers=h(ctx["sup"]))
    assert r.status_code == 200, r.text
    r = c().post(f"/expenses/{park['id']}/decide", json={"decision": "reject", "comment": "tscheck no"}, headers=h(ctx["sup"]))
    assert r.status_code == 200, r.text
    r = c().post(f"/expenses/{ta['id']}/decide", json={"decision": "approve", "comment": ""}, headers=h(ctx["sup"]))
    assert r.status_code == 200, r.text
    nt = c().get("/notifications", headers=h(e)).json()["items"]
    assert sum("expense" in (n.get("title", "") + n.get("body", "")).lower() or "₹" in n.get("title", "") + n.get("body", "") for n in nt) >= 2, [n.get("title") for n in nt][:6]
    r = c().post(f"/expenses/{food['id']}/paid", json={"reference": "tscheck-NEFT", "paid_date": d}, headers=h(ctx["sup"]))
    assert r.status_code == 403, r.text
    r = c().post(f"/expenses/{food['id']}/paid", json={"reference": "tscheck-NEFT", "paid_date": d}, headers=h(ctx["sa"]))
    assert r.status_code == 200, r.text
    x = {i["id"]: i for i in _list(ctx["sa"], mine="false")}[food["id"]]
    assert x["status"] == "paid" and "tscheck-NEFT" in str(x), x
    rep = c().get("/reports/expenses", params={"range": "week"}, headers=h(ctx["sa"])).json()
    assert rep["rows"] and rep["totals"], rep


def test_expense_report_scoped_and_totals():
    t = login(ARJUN_EMAIL)
    rep = c().get("/reports/expenses", params={"range": "month"}, headers=h(t))
    assert rep.status_code == 200, rep.text
    rep = rep.json()
    blob = str(rep["rows"])
    for n in ("Siddharth", "Kavya", "Lakshmi", "Vignesh"):
        assert n not in blob, f"{n} leaked into Arjun's expense report"
    x = c().get("/reports/expenses", params={"range": "month", "format": "xlsx"}, headers=h(t))
    assert x.status_code == 200 and len(x.content) > 100, x.status_code
    print(rep["totals"], rep.get("by_status"))
