from conftest import *
import json, re, os

FX = os.path.join(os.path.dirname(__file__), "fixtures")


def _setup(slug):
    st = login(SNEHA_EMAIL)
    u, et = p5_emp(slug, SITE)
    cu = p3_customer(admin_tok(), slug, u["id"], SNEHA_ID)
    m = p3_meeting(st, cu, u["id"], start=hm(-5), dur=60, confirm_overlap=True).json()
    assert c().post(f"/meetings/{m['id']}/arrive", json={"lat": SITE[0], "lng": SITE[1], "accuracy": 10}, headers=h(et)).status_code == 200
    return u, et, m


def _voice(et, m, lang):
    with open(f"{FX}/tscheck_voice_{lang}.mp3", "rb") as f:
        r = c().post("/files", headers=h(et), files={"file": (f"tscheck_{lang}.mp3", f.read(), "audio/mpeg")},
                     data={"kind": "voice", "owner_type": "meeting", "owner_id": m["id"], "duration_s": "8"})
    assert r.status_code == 201, r.text
    return r.json()


def _nums(s):
    return set(re.findall(r"\d+", s or ""))


def test_fill_voice_english_then_submit():
    u, et, m = _setup("p5fillen")
    _voice(et, m, "en")
    r = c().post(f"/meetings/{m['id']}/ai-fill", json={"notes": ""}, headers=h(et), timeout=180)
    assert r.status_code == 200, r.text
    d = r.json()
    print("EN", json.dumps(d)[:1500])
    f = d["fields"]
    assert "25" in d["transcript"] and "25" in json.dumps(f)
    src = d["transcript"]
    for k in ("notes", "work_completed", "requirements"):
        assert _nums(f[k]) <= _nums(src), (k, f[k])
    # nothing auto-submitted
    j = c().get(f"/meetings/{m['id']}", headers=h(et)).json()
    assert j["status"] != "completed" and not (j.get("report") or {}).get("submitted_at")
    # suggestions relative to meeting date, never past
    for s in d["suggestions"]:
        assert s["date"] > m["date"], s
    r = c().post(f"/meetings/{m['id']}/report", json={"notes": f["notes"] + " (edited)", "work_completed": f["work_completed"],
                 "requirements": f["requirements"], "outcome": "interested"}, headers=h(et))
    assert r.status_code in (200, 201), r.text
    rep = c().get(f"/meetings/{m['id']}", headers=h(et)).json()["report"]
    assert rep.get("transcript") and "25" in rep["transcript"]


def test_fill_voice_hinglish_plus_text():
    u, et, m = _setup("p5fillhi")
    _voice(et, m, "hi")
    r = c().post(f"/meetings/{m['id']}/ai-fill", json={"notes": "display stand bhi chahiye"}, headers=h(et), timeout=180)
    assert r.status_code == 200, r.text
    d = r.json()
    print("HI", json.dumps(d, ensure_ascii=False)[:1500])
    blob = json.dumps(d["fields"], ensure_ascii=False).lower()
    assert ("50" in blob or "fifty" in blob or "pachaas" in blob) and "display" in blob
    assert all(s["date"] > m["date"] for s in d["suggestions"])


def test_fill_empty_and_failure_keeps_voice():
    u, et, m = _setup("p5fillfail")
    r = c().post(f"/meetings/{m['id']}/ai-fill", json={"notes": "   "}, headers=h(et))
    assert r.status_code == 400 and r.json()["detail"] == "Record or type something first"
    fobj = _voice(et, m, "en")
    at = admin_tok()
    assert c().post("/admin/test/ai-failure", json={"enabled": True}, headers=h(at)).status_code == 200
    try:
        r = c().post(f"/meetings/{m['id']}/ai-fill", json={"notes": "met owner"}, headers=h(et), timeout=120)
        assert r.status_code == 503 and r.json()["detail"] == "Couldn't process the recording. You can still type the report.", r.text
    finally:
        c().post("/admin/test/ai-failure", json={"enabled": False}, headers=h(at))
    j = c().get(f"/meetings/{m['id']}", headers=h(et)).json()
    assert fobj["id"] in json.dumps(j), "voice note lost"
    r = c().post(f"/meetings/{m['id']}/report", json={"notes": "typed manually", "outcome": "interested"}, headers=h(et))
    assert r.status_code in (200, 201), r.text
