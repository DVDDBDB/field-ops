"""JRN-231..237, 241, 242: Ask AI answers match API data (demo, read-only; Sneha's West team)."""
import re
import time
from conftest import c, h, login, SNEHA_EMAIL, SIDDHARTH_ID, future_date, today_ist
from p8_helpers import ask


def _count(tok, emp, d):
    r = c().get("/meetings", params={"employee": emp, "from": d, "to": d}, headers=h(tok))
    assert r.status_code == 200, r.text
    return len([m for m in r.json()["items"] if m.get("status") != "cancelled"])


def test_hinglish_count_and_location_and_nodata():
    t = login(SNEHA_EMAIL)
    s = time.time()
    a = ask(t, "Kal Siddharth ke kitne visits hain?")["answer"]
    assert time.time() - s < 15
    n = _count(t, SIDDHARTH_ID, future_date(1))
    assert re.search(rf"\b{n}\b", a["text"]), (n, a["text"])
    assert re.search(r"\b(hain|hai|ke|kal)\b", a["text"], re.I), a["text"]
    a = ask(t, "Where is Siddharth right now?")["answer"]
    live = c().get("/tracking/live", headers=h(t)).json()
    txt = a["text"].lower()
    assert ("not checked in" in txt or "isn't checked in" in txt) or re.search(r"\d+\s*(min|h|sec)", txt), a["text"]
    assert any(cd["type"] == "employee" for cd in a["cards"]), a
    a = ask(t, "What was Siddharth's fuel spend in 2019?")["answer"]
    assert "don't have data" in a["text"].lower() or "do not have data" in a["text"].lower(), a["text"]
    assert not re.search(r"₹\s*\d", a["text"]), a["text"]


def test_pending_visits_list_matches_api():
    t = login(SNEHA_EMAIL)
    a = ask(t, "Which employees have not completed their visits?")["answer"]
    n = _count(t, SIDDHARTH_ID, today_ist())
    assert "Siddharth" in a["text"] and a["cards"], a
    assert re.search(rf"\b{n}\b", a["text"] + str(a["cards"])), (n, a["text"])


def test_nearest_to_place_ranked_list():
    t = login(SNEHA_EMAIL)
    a = ask(t, "Who is nearest to Andheri Station?")["answer"]
    assert "couldn't find" not in a["text"].lower(), f"place treated as a person: {a['text']}"
    assert a["cards"], a


def test_followups_summary_has_counts():
    t = login(SNEHA_EMAIL)
    a = ask(t, "Summarize this week's pending follow-ups.")["answer"]
    assert re.search(r"\d", a["text"]), f"no counts in summary: {a['text']!r}"
