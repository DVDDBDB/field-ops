import json, asyncio
from conftest import *


def test_points_stored_and_live_scope():
    u, et = new_emp("live", SNEHA_ID, checkin=(19.1197, 72.8468))
    pts = [pt(19.1197, 72.8468, 0), pt(19.1215, 72.8468, 20), pt(19.1233, 72.8468, 40)]
    res = post_points(et, pts); assert res["accepted"] == 3, res
    a = admin_tok()
    loc = c().get(f"/tracking/users/{u['id']}/locations", params={"date": today_ist()}, headers=h(a)).json()
    items = [p for p in loc["items"] if p.get("source") != "check_in"]
    print(str(loc)[:300])
    assert len(items) == 3, str(loc)[:400]
    sneha = login("sneha.patil@acme-demo.in"); arjun = login("arjun.singh@acme-demo.in")
    assert u["id"] in c().get("/tracking/live", headers=h(sneha)).text
    assert u["id"] in c().get("/tracking/live", headers=h(a)).text
    assert u["id"] not in c().get("/tracking/live", headers=h(arjun)).text
    r = c().get(f"/tracking/users/{SIDDHARTH_ID}/locations", params={"date": today_ist()}, headers=h(arjun))
    assert r.status_code == 403, r.text
    r = c().get("/tracking/live", headers=h(et)); assert r.status_code == 403, r.text
    r = c().get(f"/tracking/users/{SIDDHARTH_ID}/route", params={"date": today_ist()}, headers=h(et)); assert r.status_code == 403
    assert c().get(f"/tracking/users/{u['id']}/route", params={"date": today_ist()}, headers=h(et)).status_code == 200


def test_websocket_push_and_refusal():
    import websockets
    u, et = new_emp("ws", SNEHA_ID, checkin=(19.1197, 72.8468))
    sneha = login("sneha.patil@acme-demo.in"); arjun = login("arjun.singh@acme-demo.in")

    async def nxt(ws):
        while True:
            m = json.loads(await asyncio.wait_for(ws.recv(), 5))
            if m.get("type") not in ("hello", "subscribed"):
                return m

    async def run():
        async with websockets.connect(f"ws://localhost:8001/api/ws?token={arjun}") as ws:
            await ws.send(json.dumps({"type": "subscribe", "user_id": SIDDHARTH_ID}))
            m1 = await nxt(ws)
            await ws.send(json.dumps({"type": "subscribe", "region_id": WEST_REGION}))
            m2 = await nxt(ws)
        async with websockets.connect(f"ws://localhost:8001/api/ws?token={sneha}") as ws:
            await ws.send(json.dumps({"type": "subscribe", "scope": "team"}))
            post_points(et, [pt(19.125, 72.85, 5)])
            got = None
            loop = asyncio.get_event_loop(); end = loop.time() + 5
            while loop.time() < end:
                m = json.loads(await asyncio.wait_for(ws.recv(), end - loop.time()))
                if m.get("type") == "position" and u["id"] in json.dumps(m):
                    got = m; break
        return m1, m2, got
    m1, m2, got = asyncio.run(run())
    print(m1, m2, got)
    assert m1["type"] == "subscription_refused" and m2["type"] == "subscription_refused"
    assert got is not None
