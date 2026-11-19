from conftest import *


def test_offline_batch_idempotent():
    u, et = new_emp("offline", SNEHA_ID, checkin=(19.10, 72.85))
    pts = [pt(19.10 + i * 0.002, 72.85, i * 5) for i in range(20)]
    shuffled = pts[::-1]
    res = post_points(et, shuffled); assert res["accepted"] == 20, res
    res2 = post_points(et, pts); assert res2["accepted"] == 0 and res2["duplicates"] == 20, res2
    loc = c().get(f"/tracking/users/{u['id']}/locations", params={"date": today_ist()}, headers=h(et)).json()
    items = [p for p in loc["items"] if p.get("source") != "check_in"]
    assert len(items) == 20
    times = [p["recorded_at"] for p in items]
    assert times == sorted(times)
