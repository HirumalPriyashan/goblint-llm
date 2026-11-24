"""Reading the model's reply into an Answer.

Replies vary a lot across models: reasoning in <think> tags, ```json fences, prose before the
JSON, trailing commas. The parser takes the last JSON object that has a "verdict" key, and
falls back to a bare `"verdict": "..."` match. Anything else is an AnswerParseError.
"""

from __future__ import annotations

import json
import re

from racellm.answer import verdicts
from racellm.answer.schema import Access, Answer, Race


class AnswerParseError(ValueError):
    pass


_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)
_TRAILING_COMMA = re.compile(r",(\s*[}\]])")
_BARE_VERDICT = re.compile(r'"?verdict"?\s*[:=]\s*"?([A-Za-z_ -]+)"?', re.I)


def _json_objects(text: str):
    """Every top-level JSON object in `text`, in order (trailing commas tolerated)."""
    decoder = json.JSONDecoder()
    i = text.find("{")
    while i >= 0:
        try:
            obj, nxt = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            try:
                obj, _ = decoder.raw_decode(_TRAILING_COMMA.sub(r"\1", text[i:]))
            except json.JSONDecodeError:
                obj = None
            nxt = i + 1
        if isinstance(obj, dict):
            yield obj
        i = text.find("{", nxt)


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _races(raw) -> list:
    out = []
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        accesses = [Access(line=_int(a.get("line")), function=str(a.get("function") or ""),
                           kind=str(a.get("kind") or a.get("type") or ""))
                    for a in r.get("accesses") or [] if isinstance(a, dict)]
        out.append(Race(variable=str(r.get("variable") or r.get("location") or ""), accesses=accesses))
    return out


def _from_obj(obj: dict) -> Answer:
    verdict = verdicts.normalize(obj.get("verdict"))
    if not verdict:
        raise AnswerParseError(f"not a verdict: {obj.get('verdict')!r}")
    try:
        confidence = float(obj["confidence"]) if obj.get("confidence") is not None else None
    except (TypeError, ValueError):
        confidence = None
    known = {"verdict", "confidence", "races", "explanation"}
    return Answer(verdict=verdict, explanation=str(obj.get("explanation") or "").strip(),
                  confidence=confidence, races=_races(obj.get("races")),
                  extra={k: v for k, v in obj.items() if k not in known})


def parse_answer(text: str) -> Answer:
    text = _THINK.sub("", text or "").strip()
    if not text:
        raise AnswerParseError("empty reply")
    candidates = [o for o in _json_objects(text) if "verdict" in o]
    for obj in reversed(candidates):
        try:
            return _from_obj(obj)
        except AnswerParseError:
            continue
    matches = _BARE_VERDICT.findall(text)
    for raw in reversed(matches):
        verdict = verdicts.normalize(raw)
        if verdict:
            return Answer(verdict=verdict, explanation=text[-2000:], extra={"parsed_from": "bare_verdict"})
    raise AnswerParseError(f"no verdict found in reply: {text[:200]!r}")
