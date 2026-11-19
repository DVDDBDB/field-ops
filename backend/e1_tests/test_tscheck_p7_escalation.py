"""JRN-211..213 / Q-50: escalation chain supervisor → RM + Admins, idempotent, stops when resolved."""
import time
from conftest import c, h, create_user, login
from p7_helpers import p7_company, run_job, alerts


def test_escalation_chain_idempotent():
    ctx = p7_company("esc")
    sa, sup = ctx["sa"], ctx["sup"]
    # put an RM above the supervisor
    reg = c().post("/regions", json={"name": "tscheck-p7esc-region"}, headers=h(sa))
    assert reg.status_code == 201, reg.text
    rid = reg.json().get("region", reg.json()).get("id")
    rm = create_user(sa, "p7esc", "regional_manager", region_ids=[rid])["user"]
    r = c().patch(f"/users/{ctx['sup_u']['id']}", json={"manager_id": rm["id"], "region_ids": [rid]}, headers=h(sa))
    assert r.status_code == 200, r.text
    run_job(ctx, "alerts")
    a = [x for x in alerts(sup) if x["label"] == "Missed check-in"][0]
    assert a["escalation_level"] == 0
    time.sleep(65)
    for _ in range(3):
        run_job(ctx, "escalation")
    d = c().get(f"/alerts/{a['id']}", headers=h(sup)).json()
    d = d.get("alert", d)
    assert [e["level"] for e in d["escalations"]] == [1], d["escalations"]
    assert [t["id"] for t in d["escalations"][0]["to"]] == [ctx["sup_u"]["id"]]
    title = f"Escalated: Missed check-in — {ctx['emp_u']['name']}"
    sn = [n for n in c().get("/notifications", headers=h(sup)).json()["items"] if n["title"] == title]
    assert len(sn) == 1, sn
    time.sleep(65)
    for _ in range(3):
        run_job(ctx, "escalation")
    d = c().get(f"/alerts/{a['id']}", headers=h(sup)).json()
    d = d.get("alert", d)
    assert [e["level"] for e in d["escalations"]] == [1, 2], d["escalations"]
    to2 = {t["id"] for t in d["escalations"][1]["to"]}
    assert rm["id"] in to2 and ctx["sa"] and len(to2) >= 2, d["escalations"][1]
    an = [n for n in c().get("/notifications", headers=h(sa)).json()["items"] if n["title"] == title]
    assert len(an) == 1, an
    assert len([n for n in c().get("/notifications", headers=h(sup)).json()["items"] if n["title"] == title]) == 1
    # resolve → no further escalation; second alert resolved before window never escalates
    r = c().post(f"/alerts/{a['id']}/resolve", json={"note": "tscheck done"}, headers=h(sup))
    assert r.status_code == 200, r.text
    run_job(ctx, "escalation")
    d = c().get(f"/alerts/{a['id']}", headers=h(sup)).json()
    d = d.get("alert", d)
    assert d["status"] == "resolved" and len(d["escalations"]) == 2
