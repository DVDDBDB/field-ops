from conftest import *


def test_consent_required_and_withdraw():
    u, et = new_emp("consent", SNEHA_ID, consent=False)
    r = c().post("/attendance/check-in", json={"lat": 19.12, "lng": 72.85, "accuracy": 15, "is_mock": False}, headers=h(et))
    assert r.status_code == 403, r.text
    r = c().post("/consent", json={}, headers=h(et)); assert r.status_code in (200, 201), r.text
    me = c().get("/consent/me", headers=h(et)).json()
    print("consent/me", me)
    s = str(me)
    assert "2026-09-v1" in s
    r = c().post("/attendance/check-in", json={"lat": 19.12, "lng": 72.85, "accuracy": 15, "is_mock": False}, headers=h(et))
    assert r.status_code in (200, 201), r.text
    r = c().post("/consent/withdraw", json={}, headers=h(et)); assert r.status_code == 200, r.text
    res = post_points(et, [pt(19.121, 72.851)])
    assert res["accepted"] == 0 and res["rejected"][0]["reason"] == "consent_required", res
    att = c().get("/attendance/me", headers=h(et)).json()
    print("attendance/me", att)
    assert "check_out" in str(att) or "checked_out" in str(att)
    au = c().get("/audit", params={"action": "consent.withdrawn"}, headers=h(admin_tok())).json()
    assert u["id"] in str(au), str(au)[:500]
