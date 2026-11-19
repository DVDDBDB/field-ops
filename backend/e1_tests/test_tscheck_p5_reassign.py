from conftest import *
import subprocess


def test_reassign_a_to_b():
    st = login(SNEHA_EMAIL)
    a, at = p5_emp("p5reA", (19.12, 72.85))
    b, bt = p5_emp("p5reB", (19.13, 72.86))
    cu = p3_customer(admin_tok(), "p5re", a["id"], SNEHA_ID)
    r = p3_meeting(st, cu, a["id"], start=hm(100), confirm_overlap=True)
    assert r.status_code == 201, r.text
    m = r.json()
    fx = p3_meeting(st, cu, a["id"], start=hm(200), timing="fixed", confirm_overlap=True).json()
    assert m["id"] in plan_ids(at, a["id"])[0]
    r = c().post(f"/meetings/{m['id']}/assign", json={"employee_id": b["id"]}, headers=h(st))
    assert r.status_code == 200, r.text
    ia, pa = plan_ids(at, a["id"])
    assert m["id"] not in ia and fx["id"] in ia
    assert next(s for s in pa["stops"] if s["meeting"]["id"] == fx["id"])["meeting"]["start_time"] == fx["start_time"]
    assert m["id"] in plan_ids(bt, b["id"])[0]
    assert any(n["title"].startswith("Meeting reassigned") for n in notifs(at)["items"])


def test_conflict_guard_injected_matrix():
    """Q-33 & conflict text via the builder's injected-matrix engine tests (no Google key)."""
    p = subprocess.run(["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-n", "0",
                        "/app/backend/tests/test_fieldpilot_phase5_engine.py"], capture_output=True, text=True, cwd="/app/backend", timeout=250)
    print(p.stdout[-1500:])
    assert p.returncode == 0, p.stdout[-2000:]
