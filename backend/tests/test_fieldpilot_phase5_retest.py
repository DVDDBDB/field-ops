# Phase 5 retest (iteration 9): urgent reassignment clears stale actions, overdue reminders for in_progress, AI fill persistence
import time
from datetime import datetime, timedelta

import pytest
import requests

from tests.test_fieldpilot_phase5_api import API, IST, CREATED, S, env, login, make_meeting, notifs, sid_customer  # noqa: F401


def urgent_notif(u, mid):
    return [x for x in notifs(u)["items"] if x["kind"] == "urgent_assigned" and (x.get("link") or {}).get("id") == mid]


# ---------- Fix 1: reassignment A->B clears A's Accept/Can't take it ----------
class TestUrgentReassign:
    def test_reassign_pending_clears_old_actions(self):
        m, _ = make_meeting(S["sneha"], unassigned=True, plus=150, purpose="TEST_ p5 retest reassign")
        mid = m["id"]
        r = requests.post(f"{API}/meetings/{mid}/assign", headers=S["sneha"]["h"], json={"employee_id": S["sid"]["id"], "assign_anyway": True})
        assert r.status_code == 200, r.text
        a = urgent_notif(S["sid"], mid)
        assert a and a[0]["actions"] == ["accept", "decline"], a
        r = requests.post(f"{API}/meetings/{mid}/assign", headers=S["sneha"]["h"], json={"employee_id": S["aditi"]["id"], "assign_anyway": True})
        assert r.status_code == 200, r.text
        assert r.json()["meeting"]["urgent"]["status"] == "pending"
        a = urgent_notif(S["sid"], mid)
        assert a and all(x["actions"] == [] for x in a), a
        b = urgent_notif(S["aditi"], mid)
        assert len(b) == 1 and b[0]["actions"] == ["accept", "decline"] and b[0]["read"] is False, b
        moved = [x for x in notifs(S["sid"])["items"] if x["kind"] == "meeting_reassigned" and "Moved to" in (x.get("body") or "")]
        assert moved
        # A can no longer accept
        r = requests.post(f"{API}/meetings/{mid}/urgent/accept", headers=S["sid"]["h"])
        assert r.status_code in (403, 400)
        # B accepts -> works
        r = requests.post(f"{API}/meetings/{mid}/urgent/accept", headers=S["aditi"]["h"])
        assert r.status_code == 200, r.text
        assert urgent_notif(S["aditi"], mid)[0]["actions"] == []


# ---------- Fix 7: overdue reminders include in_progress ----------
class TestOverdueInProgress:
    def test_overdue_in_progress_once(self):
        c, _ = sid_customer()
        due = datetime.now(IST) + timedelta(minutes=1)
        r = requests.post(f"{API}/follow-ups", headers=S["sid"]["h"], json={"customer_id": c["id"], "date": due.strftime("%Y-%m-%d"),
                          "time": due.strftime("%H:%M"), "remarks": "TEST_ overdue in progress"})
        assert r.status_code == 201, r.text
        fid = r.json()["id"]
        CREATED["follow_ups"].append(fid)
        r = requests.patch(f"{API}/follow-ups/{fid}", headers=S["sid"]["h"], json={"status": "in_progress"})
        assert r.status_code == 200, r.text
        wait = (due.replace(second=0, microsecond=0) - datetime.now(IST)).total_seconds() + 5
        time.sleep(max(wait, 0))
        r1 = requests.post(f"{API}/admin/test/run-reminders", headers=S["admin"]["h"]).json()
        r2 = requests.post(f"{API}/admin/test/run-reminders", headers=S["admin"]["h"]).json()
        assert r2["sent"] == 0, (r1, r2)
        hits = [x for x in notifs(S["sid"])["items"] if (x.get("link") or {}).get("id") == fid and x["kind"] == "follow_up_overdue"]
        assert len(hits) == 1, hits
        assert hits[0]["title"].startswith("Follow-up overdue: ")
