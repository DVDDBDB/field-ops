import time
from conftest import *


def exc(tok, uid_, typ=None):
    p = {"type": typ} if typ else {}
    r = c().get("/exceptions", params=p, headers=h(tok)); assert r.status_code == 200, r.text
    j = r.json(); items = j.get("items", j) if isinstance(j, dict) else j
    return [e for e in items if uid_ in str(e)], items


def test_exceptions_shortened():
    put_settings({**WIDE, "inactivity_min": 1, "poor_accuracy_min": 1, "outside_work_area_min": 1, "interval_s": 5, "no_signal_extra_min": 0})
    a = admin_tok(); sneha = login("sneha.patil@acme-demo.in"); arjun = login("arjun.singh@acme-demo.in")
    try:
        # inactive
        u1, t1 = new_emp("inact", SNEHA_ID, checkin=(26.0, 76.0))
        post_points(t1, [pt(26.0, 76.0, 0), pt(26.0, 76.0, 100)])
        # mock
        u2, t2 = new_emp("mock", SNEHA_ID, checkin=(26.1, 76.1))
        post_points(t2, [pt(26.1, 76.1, 0, mock=True)])
        # jump 50 km in 60 s
        u3, t3 = new_emp("jump", SNEHA_ID, checkin=(26.2, 76.2))
        post_points(t3, [pt(26.2, 76.2, 0), pt(26.65, 76.2, 60)])
        # poor accuracy
        u4, t4 = new_emp("acc", SNEHA_ID, checkin=(26.3, 76.3))
        post_points(t4, [pt(26.3, 76.3, 0, acc=300), pt(26.3005, 76.3, 50, acc=300), pt(26.301, 76.3, 100, acc=300)])
        # outside work area
        g = c().post("/geofences", json={"name": f"tscheck-wa-{uid()}", "type": "work_area", "lat": 10.0, "lng": 70.0, "radius_m": 1000}, headers=h(a)).json()
        u5, t5 = new_emp("owa", SNEHA_ID, checkin=(26.4, 76.4))
        r = c().patch(f"/geofences/{g['id']}", json={"assigned_user_ids": [u5["id"]]}, headers=h(a)); assert r.status_code == 200, r.text
        post_points(t5, [pt(26.4, 76.4, 0), pt(26.41, 76.4, 50), pt(26.42, 76.4, 100)])
        # no signal (background job)
        u6, t6 = new_emp("nosig", SNEHA_ID, checkin=(26.5, 76.5))
        post_points(t6, [pt(26.5, 76.5, 0)])
        checks = {u1["id"]: "Inactive for", u2["id"]: "GPS risk: High — mock location", u3["id"]: "GPS risk: Medium — impossible jump",
                  u4["id"]: "GPS risk: Low — poor accuracy", u5["id"]: "Outside work area", u6["id"]: "No signal since"}
        missing = dict(checks)
        for _ in range(16):
            _, items = exc(sneha, "")
            s = str(items)
            for k, v in list(missing.items()):
                if any(k in str(e) and v in str(e) for e in items):
                    missing.pop(k)
            if not missing:
                break
            time.sleep(10)
        print("missing", missing)
        assert not missing, missing
        # scope + filter
        mine, items = exc(arjun, u2["id"])
        assert not mine
        f, items = exc(sneha, "", "gps_mock")
        assert items and all("mock" in str(e).lower() for e in items)
        c().delete(f"/geofences/{g['id']}", headers=h(a))
    finally:
        put_settings({**WIDE, "inactivity_min": 30, "poor_accuracy_min": 10, "outside_work_area_min": 10, "interval_s": 60, "no_signal_extra_min": 5})
