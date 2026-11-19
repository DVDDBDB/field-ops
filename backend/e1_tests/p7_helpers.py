"""Phase 7 helpers: throwaway company with SA + supervisor + field employee (consented)."""
import datetime as dt
import time
from conftest import c, h, uid, WIDE, SITE, today_ist, p3_customer, p3_meeting, pt, post_points
from p6_helpers import fresh_company


def ist_now():
    return dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=5, minutes=30)


def hm_off(minutes):
    """HH:MM IST offset from now; None if it would cross midnight."""
    t = ist_now() + dt.timedelta(minutes=minutes)
    if t.date() != ist_now().date():
        return None
    return t.strftime("%H:%M")


def p7_company(slug, **settings):
    reg, sa, sup, emp, toks = fresh_company(f"p7{slug}")
    body = {**WIDE, "missed_checkin_min": 1, "late_tolerance_min": 20, "report_threshold_min": 1,
            "escalation_employee_min": 1, "escalation_supervisor_min": 1, **settings}
    r = c().put("/tracking/settings", json=body, headers=h(sa))
    assert r.status_code == 200, r.text
    assert c().post("/consent", json={}, headers=h(toks["emp"])).status_code in (200, 201)
    return {"sa": sa, "sup": toks["sup"], "emp": toks["emp"], "sup_u": sup, "emp_u": emp, "company": reg.get("company")}


def checkin(ctx, at=SITE):
    r = c().post("/attendance/check-in", json={"lat": at[0], "lng": at[1], "accuracy": 10, "is_mock": False}, headers=h(ctx["emp"]))
    assert r.status_code in (200, 201), r.text
    post_points(ctx["emp"], [pt(at[0], at[1])])


def run_job(ctx, job, **kw):
    r = c().post("/admin/test/run-job", json={"job": job, **kw}, headers=h(ctx["sa"]))
    assert r.status_code == 200, r.text
    return r.json()


def alerts(tok, status=None):
    r = c().get("/alerts", params={"status": status} if status else {}, headers=h(tok))
    assert r.status_code == 200, r.text
    return r.json()["items"]


def wait_until(fn, timeout=8.0, step=0.4):
    end = time.time() + timeout
    while True:
        v = fn()
        if v or time.time() > end:
            return v
        time.sleep(step)


def customer_meeting(ctx, start, timing="flexible", dur=30):
    cust = p3_customer(ctx["sa"], "p7", emp_id=ctx["emp_u"]["id"], sup_id=ctx["sup_u"]["id"])
    r = p3_meeting(ctx["sa"], cust, emp_id=ctx["emp_u"]["id"], start=start, dur=dur, timing=timing, confirm_overlap=True)
    assert r.status_code == 201, r.text
    m = r.json().get("meeting", r.json())
    return cust, m
