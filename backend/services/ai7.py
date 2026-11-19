"""Phase 7 AI wording helpers: Claude words/ranks, the engine owns every number (Q-51)."""
import json
import logging
import re
from typing import Optional

from services import ai_plan

log = logging.getLogger("ai7")
BRIEFING_UNAVAILABLE = "AI briefing unavailable today"


def unsupported_numbers(text: str, payload) -> set[str]:
    return ai_plan.numbers_in(text) - ai_plan.allowed_numbers(payload)


async def words(system: str, payload, ask: str) -> Optional[str]:
    """Plain text that uses only numbers present in `payload`; None when AI is down or keeps inventing numbers."""
    sys = system + " Use ONLY numbers that appear in the JSON, copied exactly. Never compute, round or invent numbers. No markdown."
    prompt = f"Computed stats (JSON):\n{json.dumps(payload, ensure_ascii=False, default=str)}\n\n{ask}"
    for attempt in range(2):
        try:
            text = await ai_plan.ask(sys, prompt if attempt == 0 else prompt + "\nIMPORTANT: your last answer used numbers not in the JSON.")
        except ai_plan.AIUnavailable:
            return None
        text = re.sub(r"[*#`]+", "", text).strip()
        bad = unsupported_numbers(text, payload)
        if not bad:
            return text
        log.info("dropped AI text with unsupported numbers %s", bad)
    return None


async def json_out(system: str, payload, ask: str) -> Optional[dict]:
    """JSON answer; every string inside must pass the number guard."""
    sys = system + " Reply with JSON only. Use ONLY numbers that appear in the input JSON, copied exactly."
    prompt = f"Input (JSON):\n{json.dumps(payload, ensure_ascii=False, default=str)}\n\n{ask}"
    for attempt in range(2):
        try:
            raw = await ai_plan.ask(sys, prompt)
        except ai_plan.AIUnavailable:
            return None
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            data = json.loads(m.group(0)) if m else None
        except ValueError:
            data = None
        if not isinstance(data, dict):
            continue
        texts = " ".join(s for s in _strings(data))
        if not unsupported_numbers(texts, payload):
            return data
        log.info("dropped AI JSON with unsupported numbers")
    return None


def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            if k not in ("id", "ref", "item_id"):
                yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)
