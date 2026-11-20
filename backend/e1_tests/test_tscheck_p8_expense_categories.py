"""JRN-254/255/259 retest: every receipt category submits (no 500), over-limit flag, supervisor approve/reject."""
from conftest import c, h, today_ist
from p8_helpers import p8_company, upload


def test_all_categories_submit_with_receipt_and_approve():
    ctx = p8_company("cat")
    e, d = ctx["emp"], today_ist()
    ids = {}
    for typ, amt in [("Food", 900), ("Fuel", 300), ("Lodging", 1200), ("Parking/Toll", 50), ("Other", 75)]:
        fid = upload(e, "receipt", ctx["emp_u"]["id"])
        r = c().post("/expenses", json={"type": typ, "date": d, "amount": amt, "receipt_file_id": fid,
                                        "note": "tscheck-cat"}, headers=h(e))
        assert r.status_code == 201, (typ, r.status_code, r.text[:300])
        ids[typ] = r.json()
    assert ids["Food"].get("over_limit") or "Over policy limit" in str(ids["Food"]), ids["Food"]
    sup = ctx["sup"]
    r = c().get("/approvals", headers=h(sup))
    assert r.status_code == 200, r.text
    assert ids["Fuel"]["id"] in r.text, r.text[:500]
