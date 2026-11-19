# Phase 5: Fill with AI using an uploaded voice note (synthetic tone) -> Whisper path + transcript stored on report
import io
import math
import struct
import wave

import requests

from tests.test_fieldpilot_phase5_api import API, CREATED, S, env, make_meeting, notifs  # noqa: F401


def tone_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 16000))) for i in range(32000)))
    return buf.getvalue()


def test_voice_fill_and_transcript_stored():
    m, site = make_meeting(S["sid"], emp_id=S["sid"]["id"], priority="medium", plus=10, purpose="TEST_ voice fill")
    r = requests.post(f"{API}/meetings/{m['id']}/arrive", headers=S["sid"]["h"], json={"lat": site["lat"], "lng": site["lng"], "accuracy": 10})
    assert r.status_code == 200, r.text
    r = requests.post(f"{API}/files", headers=S["sid"]["h"], files={"file": ("TEST_voice.wav", tone_wav(), "audio/wav")},
                      data={"kind": "voice", "owner_type": "meeting", "owner_id": m["id"], "duration_s": "2"})
    assert r.status_code == 201, r.text
    r = requests.post(f"{API}/meetings/{m['id']}/ai-fill", headers=S["sid"]["h"], json={"notes": "customer wants 5 units, call back Monday"}, timeout=120)
    print("VOICE FILL", r.status_code, r.text[:800])
    assert r.status_code == 200
    d = r.json()
    assert len(d["transcripts"]) == 1
    r = requests.post(f"{API}/meetings/{m['id']}/report", headers=S["sid"]["h"],
                      json={"notes": "TEST_ v", "work_completed": "w", "requirements": "r", "outcome": "interested"})
    assert r.status_code in (200, 201), r.text
    rep = requests.get(f"{API}/meetings/{m['id']}", headers=S["sid"]["h"]).json()
    rep = rep.get("meeting", rep)["report"]
    print("REPORT transcript:", repr(rep.get("transcript")))
    assert rep.get("transcript") == (d["transcript"] or None)
