from conftest import *
import asyncio, json, websockets


def test_urgent_assign_realtime_bell_and_read():
    st = login(SNEHA_EMAIL)
    u, et = p5_emp("p5notif", (19.12, 72.85))
    cu = p3_customer(admin_tok(), "p5notif", u["id"], SNEHA_ID)
    m = unassigned_urgent(st, cu)
    before = notifs(et)["unread"]

    async def run():
        async with websockets.connect(f"ws://localhost:8001/api/ws?token={et}", open_timeout=10) as ws:
            await asyncio.sleep(0.5)
            r = c().post(f"/meetings/{m['id']}/assign", json={"employee_id": u["id"]}, headers=h(st))
            assert r.status_code == 200, r.text
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                if msg.get("type") == "notification":
                    return msg
    msg = asyncio.run(run())
    assert msg["notification"]["title"] == f"Urgent visit assigned: {cu['name']}" and msg["unread"] == before + 1, msg
    n = notifs_for(et, m["id"])[0]
    assert n["read"] is False and n["link"]["id"] == m["id"]
    assert c().post(f"/notifications/{n['id']}/read", headers=h(et)).status_code == 200
    d = notifs(et)
    assert d["unread"] == before and next(x for x in d["items"] if x["id"] == n["id"])["read"] is True
