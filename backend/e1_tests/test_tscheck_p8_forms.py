"""JRN-260..264: custom forms & task types (throwaway company)."""
from conftest import c, h, today_ist, SITE
from p8_helpers import p8_company, meeting, upload

FIELDS = [{"label": "Serial number", "type": "short_text", "required": True},
          {"label": "Units installed", "type": "number", "required": True},
          {"label": "Installation type", "type": "dropdown", "required": True, "options": ["Wall", "Floor"]},
          {"label": "Customer signature", "type": "signature", "required": True}]


def test_form_task_type_required_submit_version_export():
    ctx = p8_company("form")
    sa, e = ctx["sa"], ctx["emp"]
    r = c().post("/forms", json={"name": "tscheck Installation form", "fields": FIELDS}, headers=h(sa))
    assert r.status_code == 201, r.text
    form = r.json()
    ids = {f["label"]: f["id"] for f in form["fields"]}
    r = c().post("/task-types", json={"name": "tscheck Installation", "colour": "#3366ff", "default_duration": 45, "form_id": form["id"], "active": True}, headers=h(sa))
    assert r.status_code == 201, r.text
    tt = r.json()
    cust, m = meeting(ctx, date=today_ist(), task_type_id=tt["id"])
    fm = c().get(f"/meetings/{m['id']}/form", headers=h(e)).json()
    assert fm["form"]["id"] == form["id"] and fm["submitted"] is False, fm
    assert c().post("/attendance/check-in", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10, "is_mock": False}, headers=h(e)).status_code in (200, 201)
    for step in ("arrive", "depart"):
        r = c().post(f"/meetings/{m['id']}/{step}", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10}, headers=h(e))
        assert r.status_code == 200, r.text
    base = {"notes": "tscheck notes", "outcome": "interested", "work_completed": "w", "requirements": "q"}
    sig = upload(e, "meeting", m["id"])
    ans = {ids["Units installed"]: 2, ids["Installation type"]: "Wall", ids["Customer signature"]: sig}
    r = c().post(f"/meetings/{m['id']}/report", json={**base, "custom_answers": ans}, headers=h(e))
    assert r.status_code == 400 and r.json()["detail"] == "Fill in Serial number", r.text
    ans[ids["Serial number"]] = "tscheck-SN-1"
    r = c().post(f"/meetings/{m['id']}/report", json={**base, "custom_answers": ans}, headers=h(e))
    assert r.status_code == 200, r.text
    fm = c().get(f"/meetings/{m['id']}/form", headers=h(ctx["sup"])).json()
    assert fm["submitted"] and fm["answers"][ids["Serial number"]] == "tscheck-SN-1" and fm["form"]["version"] == 1, fm
    r = c().put(f"/forms/{form['id']}", json={"name": "tscheck Installation form", "fields": FIELDS + [{"label": "tscheck extra", "type": "long_text", "required": False}]}, headers=h(sa))
    assert r.status_code == 200 and r.json()["version"] == 2, r.text
    fm = c().get(f"/meetings/{m['id']}/form", headers=h(ctx["sup"])).json()
    assert fm["form"]["version"] == 1 and not any(f["label"] == "tscheck extra" for f in fm["form"]["fields"]), fm
    x = c().get("/reports/visit-forms", params={"range": "week"}, headers=h(sa))
    assert x.status_code == 200 and "tscheck-SN-1" in x.text, x.text[:300]
    x = c().get("/reports/visit-forms", params={"range": "week", "format": "xlsx"}, headers=h(sa))
    assert x.status_code == 200 and len(x.content) > 100


def test_offline_retry_is_idempotent():
    """Offline sync replays the same report: second submit must not duplicate/lose answers."""
    ctx = p8_company("formoff")
    sa, e = ctx["sa"], ctx["emp"]
    form = c().post("/forms", json={"name": "tscheck off form", "fields": FIELDS[:1] + [{"label": "Site photo", "type": "photo", "required": True}]}, headers=h(sa)).json()
    ids = {f["label"]: f["id"] for f in form["fields"]}
    tt = c().post("/task-types", json={"name": "tscheck off tt", "form_id": form["id"]}, headers=h(sa)).json()
    _, m = meeting(ctx, date=today_ist(), task_type_id=tt["id"])
    assert c().post("/attendance/check-in", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10, "is_mock": False}, headers=h(e)).status_code in (200, 201)
    for step in ("arrive", "depart"):
        assert c().post(f"/meetings/{m['id']}/{step}", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10}, headers=h(e)).status_code == 200
    ph = upload(e, "meeting", m["id"])
    body = {"notes": "tscheck", "outcome": "interested", "work_completed": "w", "requirements": "q",
            "custom_answers": {ids["Serial number"]: "tscheck-OFF", ids["Site photo"]: ph}}
    r1 = c().post(f"/meetings/{m['id']}/report", json=body, headers=h(e))
    r2 = c().post(f"/meetings/{m['id']}/report", json=body, headers=h(e))
    assert r1.status_code == 200 and r2.status_code in (200, 409), (r1.text, r2.text)
    fm = c().get(f"/meetings/{m['id']}/form", headers=h(e)).json()
    assert fm["answers"][ids["Site photo"]] == ph and fm["answers"][ids["Serial number"]] == "tscheck-OFF", fm
