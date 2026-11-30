"""Reading the model's reply into an Answer.

The parser pulls the JSON objects out of the reply (wherever they are: in a code fence, after
prose) and keeps the last one that matches the answer schema of _answer_format.md: exactly the
keys verdict, confidence, races and explanation, with the verdict spelled exactly "race",
"no_race" or "unknown" (no synonyms). <think> blocks are the model's reasoning and are set aside.
A reply with no matching object raises AnswerParseError, whose reason says why.

find_object does the same for any Schema (the review prompts' replies use it too).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from racellm.answer.schema import Access, Answer, Race
from racellm.answer.verdicts import VERDICTS

KEYS = ("verdict", "confidence", "races", "explanation")


@dataclass(frozen=True)
class Schema:
    """A reply's JSON object: exactly these keys, and one key whose value must be one of `values`."""
    name: str
    keys: tuple
    field: str
    values: tuple


ANSWER = Schema("answer", KEYS, "verdict", VERDICTS)


class AnswerParseError(ValueError):
    """A reply with no answer in the requested format. `reason` says why; `notes` holds a
    method's details about the rejected attempts, saved in the record."""

    def __init__(self, reason: str, notes: dict = None):
        super().__init__(reason)
        self.reason = reason
        self.notes = notes or {}


_THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def _json_objects(text: str):
    """Every top-level JSON object in `text`, in order."""
    decoder = json.JSONDecoder()
    i = text.find("{")
    while i >= 0:
        try:
            obj, nxt = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            obj, nxt = None, i + 1
        if isinstance(obj, dict):
            yield obj
        i = text.find("{", nxt)


def _mismatch(obj: dict, schema: Schema) -> str:
    """Why `obj` does not match `schema`, or "" if it does."""
    problems = []
    missing = [k for k in schema.keys if k not in obj]
    extra = [k for k in obj if k not in schema.keys]
    if missing:
        problems.append(f"missing key(s) {', '.join(map(json.dumps, missing))}")
    if extra:
        problems.append(f"unexpected key(s) {', '.join(map(json.dumps, extra))}")
    value = obj.get(schema.field)
    if schema.field in obj and not (isinstance(value, str) and value in schema.values):
        quoted = [json.dumps(v) for v in schema.values]
        allowed = ", ".join(quoted[:-1]) + " or " + quoted[-1] if len(quoted) > 1 else quoted[0]
        problems.append(f'"{schema.field}" must be {allowed}, got {value!r}')
    return ", ".join(problems)


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def races_from(raw) -> list:
    out = []
    for r in raw if isinstance(raw, list) else []:
        if not isinstance(r, dict):
            continue
        accesses = [Access(line=_int(a.get("line")), function=str(a.get("function") or ""),
                           kind=str(a.get("kind") or ""))
                    for a in r.get("accesses") or [] if isinstance(a, dict)]
        out.append(Race(variable=str(r.get("variable") or ""), accesses=accesses))
    return out


def _answer(obj: dict) -> Answer:
    try:
        confidence = float(obj["confidence"]) if obj["confidence"] is not None else None
    except (TypeError, ValueError):
        confidence = None
    return Answer(verdict=obj["verdict"], explanation=str(obj["explanation"] or "").strip(),
                  confidence=confidence, races=races_from(obj["races"]))


def find_object(text: str, schema: Schema) -> dict:
    """The last JSON object in the reply that matches `schema`; AnswerParseError if there is none."""
    text = _THINK.sub("", text or "").strip()
    if not text:
        raise AnswerParseError("empty reply")
    objects = list(_json_objects(text))
    if not objects:
        raise AnswerParseError("no JSON object in the reply")
    reasons = []
    for obj in reversed(objects):
        reason = _mismatch(obj, schema)
        if not reason:
            return obj
        reasons.append(reason)
    if len(objects) == 1:
        raise AnswerParseError(f"the JSON object does not match the {schema.name} schema: {reasons[0]}")
    listed = "; ".join(f"[object {i}] {r}" for i, r in enumerate(reversed(reasons), 1))
    raise AnswerParseError(f"none of the {len(objects)} JSON objects matches the {schema.name} schema: {listed}")


def parse_answer(text: str) -> Answer:
    return _answer(find_object(text, ANSWER))
