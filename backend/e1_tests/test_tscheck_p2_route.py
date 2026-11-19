import math, datetime as dt
from conftest import *


def prev_working_day():
    d = dt.date.fromisoformat(today_ist()) - dt.timedelta(days=1)
    while d.weekday() == 6:
        d -= dt.timedelta(days=1)
    return d.isoformat()


def hav(a, b):
    R = 6371000; la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    x = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(x))


def test_sample_routes_not_on_live():
    a = admin_tok(); d = prev_working_day()
    for uid_ in (SIDDHARTH_ID, LAKSHMI_ID, AMIT_ID):
        r = c().get(f"/tracking/users/{uid_}/route", params={"date": d}, headers=h(a)); assert r.status_code == 200
        j = r.json(); s = str(j)
        assert "is_sample" in s and ("True" in s or "Sample data" in s), s[:300]
        print(uid_, {k: v for k, v in j.items() if k not in ("points", "path")} if isinstance(j, dict) else "")
    live = c().get("/tracking/live", headers=h(a)).text
    assert "'is_sample': True" not in live and '"is_sample":true' not in live


def test_distance_known_set_and_empty_day():
    u, et = new_emp("dist", SNEHA_ID, checkin=(19.10, 72.85))
    base = [(19.10, 72.85), (19.105, 72.85), (19.110, 72.85), (19.115, 72.85)]
    pts = [pt(*base[0], 0), pt(19.10003, 72.85, 5), pt(*base[1], 10), pt(19.14, 72.85, 15, acc=300), pt(*base[2], 20), pt(*base[3], 30)]
    assert post_points(et, pts)["accepted"] == 6
    exp = sum(hav(base[i], base[i + 1]) for i in range(3))
    j = c().get(f"/tracking/users/{u['id']}/route", params={"date": today_ist()}, headers=h(et)).json()
    s = j.get("summary", j)
    km = s.get("distance_km"); m = s.get("distance_m")
    got = m if m is not None else km * 1000
    print("expected", exp, "got", got, s)
    assert abs(got - exp) / exp < 0.02
    e = c().get(f"/tracking/users/{u['id']}/route", params={"date": "2025-01-01"}, headers=h(et))
    assert e.status_code == 200 and (e.json().get("points") in ([], None) or "No location data" in e.text), e.text[:300]
