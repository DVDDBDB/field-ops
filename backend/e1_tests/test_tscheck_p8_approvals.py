"""JRN-259, Q-62: approvals inbox tabs with counts; one-call approve (throwaway company)."""
from conftest import c, h, today_ist, future_date
from p8_helpers import p8_company, upload


def test_approvals_inbox_counts_and_approve():
    ctx = p8_company("appr")
    r = c().post("/leave", json={"type_key": "sick", "from_date": future_date(9), "to_date": future_date(9)}, headers=h(ctx["emp"]))
    assert r.status_code == 201, r.text
    lid = r.json()["id"]
    fid = upload(ctx["emp2"], "receipt", ctx["emp2_u"]["id"])
    r = c().post("/expenses", json={"type": "Food", "date": today_ist(), "amount": 120, "receipt_file_id": fid}, headers=h(ctx["emp2"]))
    assert r.status_code == 201, r.text
    eid = r.json()["id"]
    ap = c().get("/approvals", headers=h(ctx["sup"])).json()
    assert set(ap) >= {"plans", "leave", "expenses", "counts"}, ap.keys()
    assert ap["counts"]["leave"] == 1 and ap["counts"]["expenses"] == 1, ap["counts"]
    assert ap["counts"]["total"] == ap["counts"]["plans"] + 2, ap["counts"]
    assert c().post(f"/leave/{lid}/decide", json={"decision": "approve", "comment": ""}, headers=h(ctx["sup"])).status_code == 200
    assert c().post(f"/expenses/{eid}/decide", json={"decision": "approve", "comment": ""}, headers=h(ctx["sup"])).status_code == 200
    ap = c().get("/approvals", headers=h(ctx["sup"])).json()
    assert ap["counts"]["leave"] == 0 and ap["counts"]["expenses"] == 0, ap["counts"]
    r = c().get("/approvals", headers=h(ctx["emp"]))
    assert r.status_code == 403 or not (r.json().get("leave") or r.json().get("expenses")), r.text
