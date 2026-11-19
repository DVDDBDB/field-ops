"""UI setup for iteration 7: a TEST_ Fixed meeting for Kavya on 2026-12-10 flagged as Needs rescheduling on 2026-12-11,
and print one of Siddharth's today/tomorrow meeting ids."""
import os
import requests

B = os.environ["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"


def login(e):
    r = requests.post(f"{B}/auth/login", json={"email": e, "password": "Demo@1234"}).json()
    s = requests.Session()
    s.headers["Authorization"] = f"Bearer {r['token']}"
    s.uid = r["user"]["id"]
    return s


k, a, s = login("kavya.deshmukh@acme-demo.in"), login("admin@acme-demo.in"), login("siddharth.joshi@acme-demo.in")
cs = k.get(f"{B}/customers").json()
c = cs.get("items", cs)[0]
full = k.get(f"{B}/customers/{c['id']}").json()
full = full.get("customer", full)
site = next(x for x in full["sites"] if x.get("lat") is not None)
r = k.post(f"{B}/meetings", json={"customer_id": c["id"], "site_id": site["id"], "date": "2026-12-10", "start_time": "13:00",
                                   "duration_min": 30, "timing": "fixed", "purpose": "TEST_ nr_ui", "confirm_overlap": True}).json()
mid = (r.get("meeting") or r)["id"]
print("kavya fixed", mid, a.post(f"{B}/admin/end-of-day", json={"date": "2026-12-10"}).json())
for d in ("today", "tomorrow"):
    p = s.get(f"{B}/plans/{s.uid}/{d}").json()
    print(d, p["date"], [(x["meeting"]["id"], x["meeting"]["status"]) for x in p["stops"]][:3])
