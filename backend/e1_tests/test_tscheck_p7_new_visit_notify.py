"""Phase 7 retest: 'New visit' notification on direct create; grouped for bulk assign and import."""
import datetime as dt
from conftest import c, h, uid, create_user, login, notifs
from p6_helpers import fresh_company, xlsx, ist_today
from test_tscheck_p6_schedule import MH, _cust, _mtg


def titles(tok):
    return [n["title"] for n in notifs(tok)["items"]]


def test_direct_bulk_import_notifications():
    reg, sa, sup, emp, toks = fresh_company("p7nv")
    emp2 = create_user(sa, "p7nv", "field_employee", manager_id=sup["id"])
    e2u = emp2["user"]
    d = (ist_today() + dt.timedelta(days=7)).isoformat()
    cust = _cust(sa, emp["id"])
    # direct create by manager for employee
    _mtg(sa, cust, emp["id"], d, "10:00")
    dd = dt.date.fromisoformat(d).strftime("%d %b")
    t = titles(toks["emp"])
    assert f"New visit: {cust['name']} at 10:00, {dd}" in t, t
    # bulk assign 3 visits from emp2 to emp -> one grouped
    ids = [_mtg(sa, cust, e2u["id"], d, s)["id"] for s in ("12:00", "13:00", "14:00")]
    before = titles(toks["emp"])
    r = c().post("/web/visits/bulk-assign", json={"meeting_ids": ids, "employee_id": emp["id"]}, headers=h(sa))
    assert r.status_code == 200, r.text
    new = titles(toks["emp"])[: len(titles(toks["emp"])) - len(before)]
    assert "3 new visits added" in new and len(new) == 1, new
    # import 4 visits for emp -> one grouped
    before = titles(toks["emp"])
    d2 = (ist_today() + dt.timedelta(days=9)).isoformat()
    rows = [[cust["name"], "Main", d2, f"{9 + i:02d}:00", 30, "medium", "flexible", emp["email"], "tscheck nv"] for i in range(4)]
    files = {"file": ("m.xlsx", xlsx(MH, rows), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
    p = c().post("/imports/meetings/preview", files=files, headers=h(sa)).json()
    r = c().post(f"/imports/confirm/{p['token']}", headers=h(sa))
    assert r.status_code == 200, r.text
    after = titles(toks["emp"])
    new = after[: len(after) - len(before)]
    print("IMPORT NEW", new)
    assert "4 new visits added" in new and len(new) == 1, new
