# Phase 5 UI setup/cleanup: `python tests/ui_setup_phase5.py setup|cleanup`
import json
import sys

import requests

from tests.test_fieldpilot_phase5_api import API, login, make_meeting, post_point, CREATED, S

STATE = "/tmp/p5_ui_state.json"


def setup():
    admin, sneha, sid, kavya = S["admin"], S["sneha"], S["sid"], S["kavya"] = [login(e) for e in ("admin@acme-demo.in", "sneha.patil@acme-demo.in",
                                                    "siddharth.joshi@acme-demo.in", "kavya.deshmukh@acme-demo.in")]
    requests.put(f"{API}/tracking/settings", headers=admin["h"], json={"working_days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "23:59"})
    for u in (sid, kavya):
        requests.post(f"{API}/consent", headers=u["h"], json={})
        requests.post(f"{API}/attendance/check-in", headers=u["h"], json={"lat": 19.1197, "lng": 72.8468, "accuracy": 15, "is_mock": False})
    post_point(sid, 19.1197, 72.8468, tag="ui_sid")
    post_point(kavya, 19.0600, 72.8700, tag="ui_kav")
    urgent, _ = make_meeting(sneha, unassigned=True, plus=120, purpose="TEST_ UI urgent")
    fill, site = make_meeting(sid, emp_id=sid["id"], priority="medium", plus=5, purpose="TEST_ UI fill")
    r = requests.post(f"{API}/meetings/{fill['id']}/arrive", headers=sid["h"], json={"lat": site["lat"], "lng": site["lng"], "accuracy": 10})
    print("arrive", r.status_code)
    json.dump({"urgent": urgent["id"], "fill": fill["id"], "meetings": CREATED["meetings"]}, open(STATE, "w"))
    print(json.load(open(STATE)))


def cleanup():
    admin, sneha, kavya = (login(e) for e in ("admin@acme-demo.in", "sneha.patil@acme-demo.in", "kavya.deshmukh@acme-demo.in"))
    st = json.load(open(STATE))
    for mid in st["meetings"] + st.get("extra", []):
        requests.post(f"{API}/meetings/{mid}/cancel", headers=sneha["h"], json={"reason": "TEST_ cleanup"})
    requests.post(f"{API}/attendance/check-out", headers=kavya["h"], json={"lat": 19.06, "lng": 72.87, "accuracy": 15, "is_mock": False})
    requests.post(f"{API}/admin/test/ai-failure", headers=admin["h"], json={"enabled": False})
    requests.put(f"{API}/tracking/settings", headers=admin["h"], json={"working_days": [0, 1, 2, 3, 4, 5], "start": "09:00", "end": "19:00"})
    print("cleaned")


if __name__ == "__main__":
    {"setup": setup, "cleanup": cleanup}[sys.argv[1]]()
