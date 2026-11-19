"""Phase 7 retest: daily summary hours for employee with check-in + later activity, no check-out."""
import time
from conftest import c, h, SITE, today_ist, pt, post_points
from p7_helpers import p7_company, checkin, run_job


def test_hours_without_checkout():
    ctx = p7_company("hrs")
    checkin(ctx)
    time.sleep(125)
    post_points(ctx["emp"], [pt(SITE[0], SITE[1])])
    d = today_ist()
    run_job(ctx, "daily", date=d)
    items = c().get("/summaries", headers=h(ctx["emp"])).json()["items"]
    mine = [s for s in items if s["period"] == d and s["kind"] == "daily"]
    assert len(mine) == 1, items
    det = c().get(f"/summaries/{mine[0]['id']}", headers=h(ctx["emp"])).json()
    det = det.get("summary", det)
    blob = str(det)
    print("DAILY", blob[:800])
    assert "(no check-out)" in blob, blob[:800]
    assert "0h 00m" not in blob, blob[:800]
    run_job(ctx, "briefing", date=d)
    br = [s for s in c().get("/summaries", headers=h(ctx["sa"])).json()["items"] if s["period"] == d and s["kind"] == "briefing"]
    assert br
    bd = c().get(f"/summaries/{br[0]['id']}", headers=h(ctx["sa"])).json()
    bd = bd.get("summary", bd)
    print("BRIEF", str(bd)[:1000])
    assert "(no check-out)" in str(bd.get("stats")) + str(bd.get("rows")), str(bd)[:800]
