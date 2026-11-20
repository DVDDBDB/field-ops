"""Claude (Sonnet 5.5) helpers for planning. Server-side only; every output is validated."""
import json
import logging
import os
import re
import uuid

from emergentintegrations.llm.chat import LlmChat, StreamDone, TextDelta, UserMessage

log = logging.getLogger("ai")
UNAVAILABLE = "AI assistant is unavailable right now"
SIMULATE_FAILURE = {"on": os.environ.get("AI_SIMULATE_FAILURE") == "1"}  # toggled by the admin test endpoint


class AIUnavailable(Exception):
    pass


async def ask(system: str, prompt: str) -> str:
    if SIMULATE_FAILURE["on"]:
        raise AIUnavailable(UNAVAILABLE)
    try:
        chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=f"plan-{uuid.uuid4().hex}",
                       system_message=system).with_model("anthropic", "claude-sonnet-5-5")
        out = []
        async for ev in chat.stream_message(UserMessage(text=prompt)):
            if isinstance(ev, TextDelta):
                out.append(ev.content)
            elif isinstance(ev, StreamDone):
                break
        text = "".join(out).strip()
        if not text:
            raise AIUnavailable(UNAVAILABLE)
        return text
    except AIUnavailable:
        raise
    except Exception as exc:
        log.warning("AI call failed: %s", exc)
        raise AIUnavailable(UNAVAILABLE)


NUM_RE = re.compile(r"\d+(?:[.:]\d+)?")


def _norm(n: str) -> str:
    if "." in n:  # 2.0 == 2, 2.50 == 2.5
        n = n.rstrip("0").rstrip(".")
    return n.lstrip("0") or "0"


def numbers_in(text: str) -> set[str]:
    return {_norm(n) for n in NUM_RE.findall(text)}


def allowed_numbers(payload) -> set[str]:
    return numbers_in(json.dumps(payload, ensure_ascii=False))


async def explain(payload: dict) -> str | None:
    """'Why this order'. Returns None when the AI keeps using numbers the engine didn't return."""
    allowed = allowed_numbers(payload)
    system = ("You explain field-visit route plans in 2-3 short plain sentences for a field employee in India. "
              "Use ONLY numbers that appear in the JSON you are given, copied exactly. Never compute, round or invent numbers. "
              "No markdown, no lists.")
    prompt = f"Engine result:\n{json.dumps(payload, ensure_ascii=False)}\n\nExplain why the stops are in this order."
    for attempt in range(2):
        text = await ask(system, prompt if attempt == 0 else prompt + "\nIMPORTANT: your previous answer used numbers not in the JSON. Use fewer numbers.")
        bad = numbers_in(text) - allowed
        if not bad:
            return text
        log.info("Dropped AI explanation with unsupported numbers: %s", bad)
    return None


async def propose(context: dict) -> dict:
    system = ("You plan tomorrow's field visits. Reply with ONLY a JSON object: "
              '{"include": [meeting ids to keep], "add_follow_ups": [{"follow_up_id": "...", "reason": "..."}], '
              '"reasons": {"<meeting id>": "short reason"}, "summary": "one sentence"}. '
              "Always include every Fixed meeting unchanged. Use only ids from the input. Do not duplicate ids.")
    text = await ask(system, json.dumps(context, ensure_ascii=False))
    m = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(m.group(0)) if m else {}
    except json.JSONDecodeError:
        raise AIUnavailable(UNAVAILABLE)


def validate_proposal(raw: dict, meetings: list[dict], follow_ups: list[dict], customer_ids_in_scope: set[str]) -> dict:
    """Enforce scope + Fixed rules (REQ-181). meetings/follow_ups are the in-scope candidates."""
    by_id = {str(m["_id"]): m for m in meetings}
    fu_by_id = {str(f["_id"]): f for f in follow_ups}
    skipped: list[str] = []
    include: list[str] = []
    for mid in raw.get("include") or []:
        mid = str(mid)
        if mid in include:
            continue
        if mid not in by_id:
            skipped.append("AI suggestion skipped: a meeting outside this employee's plan or your scope")
            continue
        include.append(mid)
    for m in meetings:  # Fixed meetings are always kept
        if m["timing"] == "fixed" and str(m["_id"]) not in include:
            include.append(str(m["_id"]))
    for mv in raw.get("move") or raw.get("changes") or []:
        mid = str(mv.get("meeting_id", ""))
        if mid in by_id and by_id[mid]["timing"] == "fixed":
            skipped.append(f"AI suggestion skipped: {by_id[mid]['customer_name']} is a Fixed meeting and keeps its time")
        else:
            skipped.append("AI suggestion skipped: meeting times are set by the engine, not the AI")
    adds, seen = [], set()
    for a in raw.get("add_follow_ups") or []:
        fid = str(a.get("follow_up_id", ""))
        f = fu_by_id.get(fid)
        if not f or f["customer_id"] not in customer_ids_in_scope:
            skipped.append("AI suggestion skipped: a follow-up or customer outside your scope")
            continue
        if fid in seen or any(by_id[i]["customer_id"] == f["customer_id"] for i in include):
            continue  # no duplicate stop for a customer already visited
        seen.add(fid)
        adds.append({"follow_up_id": fid, "customer_id": f["customer_id"], "customer_name": f["customer_name"],
                     "reason": str(a.get("reason", ""))[:200]})
    for c in raw.get("add_visits") or []:
        if str(c.get("customer_id")) not in customer_ids_in_scope:
            skipped.append("AI suggestion skipped: a customer outside your scope")
    reasons = {k: str(v)[:200] for k, v in (raw.get("reasons") or {}).items() if k in include}
    return {"include": include, "add_follow_ups": adds, "reasons": reasons, "summary": str(raw.get("summary", ""))[:300],
            "skipped": sorted(set(skipped))}
