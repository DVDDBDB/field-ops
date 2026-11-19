from conftest import *
import conftest
import json, re

THANE = (19.2183, 72.9781)


def test_dispatch_rank_scope_confirm_audit():
    st = login(SNEHA_EMAIL)
    a, at = p5_emp("p5dispA", THANE)
    b, bt = p5_emp("p5dispB", (THANE[0] + 0.027, THANE[1]))  # ~3 km
    cu = p3_customer(admin_tok(), "p5disp", a["id"], sup_id=SNEHA_ID, lat=THANE[0], lng=THANE[1])
    m = unassigned_urgent(st, cu)
    assert not m.get("employee_id")
    r = c().post(f"/meetings/{m['id']}/dispatch/candidates", headers=h(st), timeout=120)
    assert r.status_code == 200, r.text
    d = r.json()
    cands = d["candidates"]
    print(json.dumps([{k: x[k] for k in ("rank", "km", "distance_label", "location_age_min", "status", "conflicts", "reason")} | {"n": x["employee"]["name"]} for x in cands], indent=1))
    assert 1 <= len(cands) <= 3
    names = [x["employee"]["id"] for x in cands]
    assert names[0] == a["id"] and names[1] == b["id"], names
    for x in cands:
        assert x["distance_label"].endswith("km away (straight line) — road ETA unavailable"), x
        assert x["eta_min"] is None and isinstance(x["location_age_min"], int) and x["status"] and x["reason"]
        nums = re.findall(r"\d+(?:\.\d+)?", x["reason"])
        blob = json.dumps({k: v for k, v in x.items() if k != "reason"})
        for n in nums:
            assert n in blob or n.rstrip("0").rstrip(".") in blob, (n, x["reason"])
    # nothing assigned until Assign tap
    j = c().get(f"/meetings/{m['id']}", headers=h(st)).json()
    assert not j.get("employee_id")
    # North supervisor out of scope
    ar = login(ARJUN_EMAIL)
    assert c().post(f"/meetings/{m['id']}/dispatch/candidates", headers=h(ar)).status_code == 403
    assert c().post(f"/meetings/{m['id']}/assign", json={"employee_id": a["id"]}, headers=h(ar)).status_code in (403, 404)
    # Arjun's own meeting, try to dispatch West employee -> 403
    nu, _ = new_emp("p5dispN", ARJUN_ID)
    ncu = p3_customer(admin_tok(), "p5dispN", nu["id"], sup_id=ARJUN_ID, lat=28.63, lng=77.22)
    nm = unassigned_urgent(ar, ncu)
    r = c().post(f"/meetings/{nm['id']}/assign", json={"employee_id": a["id"]}, headers=h(ar))
    assert r.status_code == 403, r.text
    nd = c().post(f"/meetings/{nm['id']}/dispatch/candidates", headers=h(ar), timeout=120).json()
    assert all(x["employee"]["id"] not in (a["id"], b["id"]) for x in nd["candidates"])
    # assign with dispatch id -> audit
    r = c().post(f"/meetings/{m['id']}/assign", json={"employee_id": a["id"], "dispatch_id": d["dispatch_id"]}, headers=h(st))
    assert r.status_code == 200, r.text
    hit = [i for i in audit_items(admin_tok())[:50] if "AI dispatch accepted" in json.dumps(i) and m["id"] in json.dumps(i)]
    assert hit, "no audit"
    s = json.dumps(hit[0])
    assert a["id"] in s and b["id"] in s, s[:800]


def test_no_eligible_candidates():
    t = admin_tok()
    sup = create_user(t, "p5nosup", "supervisor")
    conftest._CREATED.append(sup["user"]["id"])
    st = login(sup["user"]["email"], sup["temporary_password"])
    assert c().post("/auth/change-password", json={"new_password": "LongPass123"}, headers=h(st)).status_code == 200
    st = login(sup["user"]["email"], "LongPass123")
    u, _ = new_emp("p5noemp", sup["user"]["id"])  # consented, NOT checked in
    cu = p3_customer(t, "p5none", u["id"], sup_id=sup["user"]["id"], lat=THANE[0], lng=THANE[1])
    m = unassigned_urgent(st, cu)
    r = c().post(f"/meetings/{m['id']}/dispatch/candidates", headers=h(st), timeout=120)
    assert r.status_code == 200, r.text
    assert r.json()["candidates"] == [] and r.json()["message"] == "No checked-in employees available nearby", r.text
