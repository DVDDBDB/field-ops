from conftest import *


def test_geofence_create_validate_enter_leave():
    a = admin_tok()
    name = f"tscheck-geo-{uid()}"
    r = c().post("/geofences", json={"name": "tscheck-bad", "type": "site", "lat": 19.1197, "lng": 72.8468, "radius_m": 20}, headers=h(a))
    assert r.status_code in (400, 422) and "Radius must be between 50 m and 50 km" in r.text, r.text
    r = c().post("/geofences", json={"name": name, "type": "site", "lat": 25.0, "lng": 75.0, "radius_m": 200}, headers=h(a))
    assert r.status_code in (200, 201), r.text
    gid = r.json()["id"]
    try:
        u, et = new_emp("geo", SNEHA_ID, checkin=(25.01, 75.0))
        post_points(et, [pt(25.01, 75.0, 0), pt(25.0, 75.0, 20), pt(25.01, 75.0, 40)])
        j = c().get(f"/tracking/users/{u['id']}/route", params={"date": today_ist()}, headers=h(a)).text
        assert f"Entered {name}" in j and f"Left {name}" in j, j[:800]
    finally:
        c().delete(f"/geofences/{gid}", headers=h(a))
