"""Phase 8 helpers: throwaway company (SA + supervisor + 2 field employees, consented, wide hours)."""
import base64
from conftest import c, h, uid, login, create_user, SITE, today_ist, future_date, p3_customer, p3_meeting, pt, post_points
from p7_helpers import p7_company, run_job, alerts, hm_off

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def p8_company(slug, **settings):
    ctx = p7_company(f"p8{slug}", **settings)
    e2 = create_user(ctx["sa"], f"p8{slug}", "field_employee", manager_id=ctx["sup_u"]["id"])
    t = login(e2["user"]["email"], e2["temporary_password"])
    assert c().post("/auth/change-password", json={"new_password": "LongPass123"}, headers=h(t)).status_code == 200
    t = login(e2["user"]["email"], "LongPass123")
    assert c().post("/consent", json={}, headers=h(t)).status_code in (200, 201)
    ctx["emp2"], ctx["emp2_u"] = t, e2["user"]
    return ctx


def upload(tok, owner_type, owner_id, kind="photo"):
    r = c().post("/files", files={"file": (f"tscheck-{uid()}.png", PNG, "image/png")},
                 data={"kind": kind, "owner_type": owner_type, "owner_id": owner_id}, headers=h(tok))
    assert r.status_code in (200, 201), r.text
    j = r.json()
    return j.get("id") or j.get("file", {}).get("id")


def ask(tok, text, cid=None):
    body = {"text": text}
    if cid:
        body["conversation_id"] = cid
    r = c().post("/ask-ai/messages", json=body, headers=h(tok), timeout=60)
    assert r.status_code == 200, r.text
    return r.json()


def meeting(ctx, date=None, start="10:00", emp="emp_u", **kw):
    cust = p3_customer(ctx["sa"], "p8", emp_id=ctx[emp]["id"], sup_id=ctx["sup_u"]["id"])
    r = p3_meeting(ctx["sa"], cust, emp_id=ctx[emp]["id"], date=date, start=start, confirm_overlap=True, **kw)
    assert r.status_code == 201, r.text
    return cust, r.json().get("meeting", r.json())
