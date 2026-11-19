import io
import os
import datetime as dt
import openpyxl
from conftest import c, h, uid
from p6_helpers import fresh_company


def test_ai_toggle_and_defaults():
    _, sa, sup, emp, toks = fresh_company("p6ai")
    r = c().put("/tracking/settings", json={"ai_features": {"fill_ai": False}, "default_plan_mode": "fastest", "default_travel_mode": "two_wheeler"}, headers=h(sa))
    assert r.status_code == 200, r.text
    me = c().get("/auth/me", headers=h(toks["emp"])).json()
    assert me["company"]["ai_features"]["fill_ai"] is False
    r = c().post("/meetings/000000000000000000000000/ai-fill", json={"notes": "x"}, headers=h(toks["emp"]))
    assert r.status_code == 403 and "This AI feature is turned off by your admin" in r.text, r.text
    plan = c().get(f"/plans/{emp['id']}/tomorrow", headers=h(sa)).json()
    s = plan.get("settings", plan)
    assert s.get("mode") == "fastest" and s.get("travel_mode") == "two_wheeler", str(plan)[:300]
    c().put("/tracking/settings", json={"ai_features": {"fill_ai": True}}, headers=h(sa))
    assert c().get("/auth/me", headers=h(toks["emp"])).json()["company"]["ai_features"]["fill_ai"] is True


def test_retention_purge_and_audit_export():
    reg, sa, sup, emp, _ = fresh_company("p6ret")
    cid = reg["company"]["id"]
    assert c().put("/tracking/settings", json={"location_retention_days": 20}, headers=h(sa)).status_code in (400, 422)
    assert c().put("/tracking/settings", json={"location_retention_days": 30}, headers=h(sa)).status_code == 200
    from pymongo import MongoClient
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    now = dt.datetime.now(dt.timezone.utc)
    tag = f"tscheck-ret-{uid()}"
    db.location_points.insert_many([
        {"company_id": cid, "user_id": emp["id"], "client_point_id": tag + "a", "date": "x", "recorded_at": now - dt.timedelta(days=31), "lat": 1, "lng": 1},
        {"company_id": cid, "user_id": emp["id"], "client_point_id": tag + "b", "date": "y", "recorded_at": now - dt.timedelta(days=5), "lat": 1, "lng": 1}])
    r = c().post("/admin/test/purge-locations", headers=h(sa))
    assert r.status_code == 200 and r.json()["retention_days"] == 30 and r.json()["deleted_points"] == 1, r.text
    assert db.location_points.count_documents({"client_point_id": {"$regex": "^" + tag}}) == 1
    db.location_points.delete_many({"client_point_id": {"$regex": "^" + tag}})
    disc = c().get("/consent/disclosure", headers=h(sa)).text
    assert "30 days" in disc, disc[:300]
    au = c().get("/audit?action=location.purged", headers=h(sa)).json()
    items = au.get("items", au)
    assert items and all(i["action"] == "location.purged" for i in items)
    x = c().get("/audit/export?action=location.purged", headers=h(sa))
    assert x.status_code == 200
    rows = list(openpyxl.load_workbook(io.BytesIO(x.content)).active.iter_rows(values_only=True))
    assert sum(1 for r in rows if any("purged" in str(v).lower() for v in r if v)) >= len(items)
