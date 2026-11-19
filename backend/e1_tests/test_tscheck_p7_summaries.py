"""JRN-214..217 / Q-51: daily + team summaries, AI briefing (numbers guarded, failure fallback), weekly."""
import re
from conftest import c, h, SITE, today_ist, create_user
from p7_helpers import p7_company, checkin, run_job, customer_meeting, hm_off


def summaries(tok, kind=None):
    r = c().get("/summaries", params={"kind": kind} if kind else {}, headers=h(tok))
    assert r.status_code == 200, r.text
    return r.json()["items"]


def detail(tok, sid):
    r = c().get(f"/summaries/{sid}", headers=h(tok))
    assert r.status_code == 200, r.text
    j = r.json()
    return j.get("summary", j)


def test_daily_team_briefing_weekly():
    ctx = p7_company("sum")
    sa, sup, emp = ctx["sa"], ctx["sup"], ctx["emp"]
    reg = c().post("/regions", json={"name": "tscheck-p7sum-region"}, headers=h(sa)).json()
    rid = reg.get("region", reg).get("id")
    rm = create_user(sa, "p7sum", "regional_manager", region_ids=[rid])
    assert c().patch(f"/users/{ctx['sup_u']['id']}", json={"manager_id": rm["user"]["id"], "region_ids": [rid]}, headers=h(sa)).status_code == 200
    checkin(ctx)
    cust, m = customer_meeting(ctx, hm_off(-5))
    for step in ("arrive", "depart"):
        assert c().post(f"/meetings/{m['id']}/{step}", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10}, headers=h(emp)).status_code == 200
    r = c().post(f"/meetings/{m['id']}/report", json={"notes": "tscheck notes", "outcome": "interested", "work_completed": "w", "requirements": "q"}, headers=h(emp))
    assert r.status_code == 200, r.text
    d = today_ist()
    run_job(ctx, "daily", date=d)
    run_job(ctx, "daily", date=d)  # idempotent
    mine = [s for s in summaries(emp) if s["period"] == d and s["kind"] == "daily"]
    assert len(mine) == 1, summaries(emp)
    assert mine[0]["headline"].startswith("1 completed"), mine[0]["headline"]
    team = [s for s in summaries(sup) if s["period"] == d and s["kind"] == "team"]
    assert len(team) == 1 and team[0]["headline"].startswith("1 completed"), summaries(sup)
    det = detail(emp, mine[0]["id"])
    print("DAILY DETAIL", str(det)[:600])
    # employee cannot see team summary
    assert c().get(f"/summaries/{team[0]['id']}", headers=h(emp)).status_code in (403, 404)
    # AI briefing for admin
    run_job(ctx, "briefing", date=d)
    br = [s for s in summaries(sa) if s["period"] == d and s["kind"] == "briefing"]
    assert len(br) == 1, summaries(sa)
    bd = detail(sa, br[0]["id"])
    print("BRIEFING", str(bd)[:1200])
    text = bd.get("ai_text") or ""
    stats_blob = str(bd.get("stats")) + str(bd.get("rows"))
    for n in re.findall(r"\d+(?:\.\d+)?", text):
        assert n in stats_blob or n in d, f"AI briefing number {n} not in stats"
    # AI failure → stats only
    assert c().post("/admin/test/ai-failure", json={"enabled": True}, headers=h(sa)).status_code == 200
    try:
        d2 = hm_off(0) and "2026-01-06"
        c().get("/summaries", headers=h(sa))
        run_job(ctx, "briefing", date=d2)
        br2 = [s for s in summaries(sa) if s["period"] == d2 and s["kind"] == "briefing"]
        assert br2, "no briefing created on AI failure"
        assert "AI briefing unavailable today" in str(detail(sa, br2[0]["id"])), detail(sa, br2[0]["id"])
    finally:
        c().post("/admin/test/ai-failure", json={"enabled": False}, headers=h(sa))
    # weekly for Admin and RM
    run_job(ctx, "weekly", date=d)
    assert [s for s in summaries(sa) if s["kind"] == "weekly"], summaries(sa)
    rmt = __import__("conftest").login(rm["user"]["email"], rm["temporary_password"])
    c().post("/auth/change-password", json={"new_password": "LongPass123"}, headers=h(rmt))
    rmt = __import__("conftest").login(rm["user"]["email"], "LongPass123")
    wk = [s for s in summaries(rmt) if s["kind"] == "weekly"]
    if not wk:
        run_job(ctx, "weekly", date=d)
        wk = [s for s in summaries(rmt) if s["kind"] == "weekly"]
    assert wk, "RM weekly summary missing"
    print("RM WEEKLY", str(detail(rmt, wk[0]["id"]))[:500])
