"""AI Meeting Assistant + Follow-up Assistant (Phase 5). Whisper STT + Claude, server-side; drafts only."""
import json
import logging
import os
import re
import tempfile
import uuid
from datetime import date as date_cls, timedelta

from emergentintegrations.llm.openai import OpenAISpeechToText

from services import ai_plan, crm

log = logging.getLogger("ai")
FAIL = "Couldn't process the recording. You can still type the report."
EXT = {"audio/webm": "webm", "audio/mp4": "m4a", "audio/m4a": "m4a", "audio/x-m4a": "m4a", "audio/aac": "m4a",
       "audio/mpeg": "mp3", "audio/mp3": "mp3", "audio/wav": "wav", "audio/x-wav": "wav", "video/webm": "webm"}
FIELDS = ("notes", "work_completed", "requirements")


# A romanised-Hinglish example nudges Whisper to write Hindi speech in Latin script (not Urdu/Arabic script).
HINGLISH_PROMPT = "Purchase head se mila. Unko quotation kal tak chahiye. Met the customer, demo next Tuesday ko hai."
NON_READABLE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


async def readable(text: str) -> str:
    """Supervisors read Latin or Devanagari. Urdu/Arabic-script output is transliterated (not translated)."""
    if not text or not NON_READABLE.search(text):
        return text
    try:
        out = await ai_plan.ask("Transliterate this Hindi/Urdu transcript into Latin-script Hinglish as an Indian would type it "
                                "(e.g. 'Unko har mahine pachas carton chahiye'). Keep the meaning and every word; do not translate, "
                                "summarise or add anything. Keep English words in English. Reply with the transliterated text only.", text)
    except ai_plan.AIUnavailable:
        return text
    out = out.strip()
    return out if out and not NON_READABLE.search(out) else text


class AssistFailed(Exception):
    pass


async def transcribe(data: bytes, content_type: str) -> str:
    if ai_plan.SIMULATE_FAILURE["on"]:
        raise AssistFailed(FAIL)
    if len(data) < 2048:
        return ""
    ext = EXT.get((content_type or "").split(";")[0].strip(), "m4a")
    try:
        stt = OpenAISpeechToText(api_key=os.environ["EMERGENT_LLM_KEY"])
        with tempfile.NamedTemporaryFile(suffix=f".{ext}") as tmp:
            tmp.write(data)
            tmp.flush()
            with open(tmp.name, "rb") as fh:
                resp = await stt.transcribe(file=fh, model="whisper-1", response_format="verbose_json", temperature=0.0,
                                            prompt=HINGLISH_PROMPT)
    except Exception as exc:
        log.warning("STT failed: %s", exc)
        raise AssistFailed(FAIL)
    segs = getattr(resp, "segments", None) or []

    def f(sg, name, default):
        return sg.get(name, default) if isinstance(sg, dict) else getattr(sg, name, default)

    if segs and all(f(s, "no_speech_prob", 0.0) > 0.6 for s in segs):
        return ""
    if segs and all(f(s, "avg_logprob", 0.0) < -1.0 for s in segs):
        return ""
    return await readable((getattr(resp, "text", "") or "").strip())


def date_table(meeting_date: str) -> list[dict]:
    d0 = date_cls.fromisoformat(meeting_date)
    return [{"date": (d0 + timedelta(days=i)).isoformat(), "weekday": (d0 + timedelta(days=i)).strftime("%A"),
             "days_after_meeting": i} for i in range(0, 22)]


SYSTEM = """You turn a field employee's rough visit notes and voice transcript (English, Hindi or Hinglish) into a structured visit report written in clear English.
Rules:
- Use ONLY facts stated in the source. Never invent names, quantities, prices, dates or commitments. If something isn't stated, leave the field empty.
- Keep numbers exactly as stated (you may write Hindi number words as digits, e.g. "bees" = 20).
- notes: 2-4 sentences summarising the visit. work_completed: what was done on this visit. requirements: what the customer wants/needs.
- outcome: one of the allowed keys or null if unclear.
- follow_ups: every commitment or next step with a time reference (e.g. "send quotation by Friday", "demo next Tuesday", "kal call karna"). Resolve the date ONLY from the provided date table relative to the meeting date ("kal" = 1 day after the meeting, "parso" = 2 days, a weekday name like "Friday"/"by Friday" = the first such weekday strictly AFTER the meeting date, "next Tuesday" = the first Tuesday strictly after the meeting date; "today/aaj" = the meeting date). Time HH:MM 24h if stated, else "10:00". title: short imperative in English. remarks: only facts from the source relevant to that task (no comments, questions or explanations about dates). evidence: the exact words from the source.
- Do not use the customer name or any context field as a source of facts; it only identifies the visit.
Reply with JSON only:
{"notes": "", "work_completed": "", "requirements": "", "outcome": null, "follow_ups": [{"title": "", "date": "YYYY-MM-DD", "time": "HH:MM", "remarks": "", "evidence": ""}]}"""


def _parse(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("no json")
    return json.loads(m.group(0))


async def fill(source: str, meeting: dict, today: str) -> dict:
    """Claude → validated structured fields + follow-up suggestions."""
    ctx = {"meeting_date": meeting["date"], "meeting_weekday": date_cls.fromisoformat(meeting["date"]).strftime("%A"),
           "customer": meeting["customer_name"],
           "allowed_outcomes": crm.OUTCOMES, "date_table": date_table(meeting["date"])}
    prompt = f"Context:\n{json.dumps(ctx, ensure_ascii=False)}\n\nSource (notes + transcript):\n{source}"
    allowed = ai_plan.numbers_in(source) | ai_plan.numbers_in(meeting["customer_name"])
    raw, warnings = None, []
    for attempt in range(2):
        try:
            raw = _parse(await ai_plan.ask(SYSTEM, prompt))
        except ai_plan.AIUnavailable:
            raise AssistFailed(FAIL)
        except (ValueError, json.JSONDecodeError):
            raw = None
            continue
        bad = [k for k in FIELDS if not ai_plan.numbers_in(str(raw.get(k) or "")) <= allowed]
        if not bad:
            break
        prompt += f"\n\nYour previous answer used numbers that are not in the source in: {', '.join(bad)}. Remove them."
    if raw is None:
        raise AssistFailed(FAIL)
    fields = {k: str(raw.get(k) or "").strip()[:4000] for k in FIELDS}
    for k in FIELDS:
        extra = ai_plan.numbers_in(fields[k]) - allowed
        if extra:
            warnings.append(f"Check {k.replace('_', ' ')}: {', '.join(sorted(extra))} is not word-for-word in the notes")
    outcome = raw.get("outcome") if raw.get("outcome") in crm.OUTCOMES else None
    floor = max(meeting["date"], today)
    sugg = []
    for f in (raw.get("follow_ups") or [])[:6]:
        title = str(f.get("title") or "").strip()[:200]
        if not title:
            continue
        try:
            d = date_cls.fromisoformat(str(f.get("date"))).isoformat()
        except ValueError:
            d = (date_cls.fromisoformat(meeting["date"]) + timedelta(days=1)).isoformat()
        if d < floor:  # REQ-229: never a past date
            d = floor
        t = str(f.get("time") or "10:00")
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
            t = "10:00"
        remarks = str(f.get("remarks") or "").strip()[:500]
        sugg.append({"id": uuid.uuid4().hex[:12], "title": title, "date": d, "time": t,
                     "remarks": f"{title}{' — ' + remarks if remarks and remarks.lower() != title.lower() else ''}",
                     "evidence": str(f.get("evidence") or "")[:300], "status": "pending"})
    return {"fields": {**fields, "outcome": outcome}, "suggestions": sugg, "warnings": warnings}
