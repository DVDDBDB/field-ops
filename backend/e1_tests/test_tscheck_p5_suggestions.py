from conftest import *
import json


def test_suggestions_add_and_dismiss():
    st = login(SNEHA_EMAIL)
    u, et = p5_emp("p5sug", SITE)
    cu = p3_customer(admin_tok(), "p5sug", u["id"], SNEHA_ID)
    m = p3_meeting(st, cu, u["id"], start=hm(-5), dur=60, confirm_overlap=True).json()
    assert c().post(f"/meetings/{m['id']}/arrive", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10}, headers=h(et)).status_code == 200
    notes = "Met store owner. Promised to send the price list on Monday and to call them back next Thursday about the 12 unit order."
    r = c().post(f"/meetings/{m['id']}/ai-fill", json={"notes": notes}, headers=h(et), timeout=180)
    assert r.status_code == 200, r.text
    sug = r.json()["suggestions"]
    print("SUG", m["date"], json.dumps(sug))
    assert len(sug) >= 2
    assert all(s["date"] > m["date"] for s in sug)
    before = [f["id"] for f in c().get("/follow-ups", headers=h(et)).json()["items"]]
    r = c().post(f"/meetings/{m['id']}/ai-suggestions/{sug[0]['id']}/add", json={}, headers=h(et))
    assert r.status_code == 200, r.text
    fu = r.json()["follow_up"]
    assert fu["date"] == sug[0]["date"] and fu["status"] == "open"
    r = c().post(f"/meetings/{m['id']}/ai-suggestions/{sug[1]['id']}/dismiss", headers=h(et))
    assert r.status_code == 200, r.text
    after = [f for f in c().get("/follow-ups", headers=h(et)).json()["items"] if f["id"] not in before]
    assert [f["id"] for f in after] == [fu["id"]], after
    assert any("AI follow-up accepted" in json.dumps(i) and fu["id"] in json.dumps(i) for i in audit_items(admin_tok())[:40])
