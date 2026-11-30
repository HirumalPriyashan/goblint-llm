"""A second LLM call that tries to refute the answer.

For a race answer the judge looks for what orders each claimed pair (judge_race prompt); for a
no_race answer it looks for a race that was missed (judge_no_race prompt) and must list it, so
the code checks can test that counterexample too. By default the judge sees the claim but not the
answer's explanation, so a fluent explanation can't talk it into agreeing. With with_facts=False
the judge's prompt leaves out the facts block (_judge_facts.md).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from racellm import facts, prompts
from racellm.answer.parse import AnswerParseError, Schema, find_object, races_from
from racellm.answer.schema import Answer
from racellm.answer.verdicts import NO_RACE, RACE

HOLDS, REFUTED, UNSURE = "holds", "refuted", "unsure"
JUDGEMENTS = (HOLDS, REFUTED, UNSURE)
RACE_SCHEMA = Schema("judgement", ("reason", "lines", "judgement"), "judgement", JUDGEMENTS)
NO_RACE_SCHEMA = Schema("judgement", ("reason", "races", "judgement"), "judgement", JUDGEMENTS)
PROMPTS = {RACE: "judge_race", NO_RACE: "judge_no_race"}


@dataclass
class Judgement:
    claim: str                 # race or no_race: what was judged
    judgement: str = ""        # holds / refuted / unsure; "" if the reply was rejected
    reason: str = ""
    lines: list = field(default_factory=list)
    races: list = field(default_factory=list)       # a no_race judge's counterexample [Race]
    error: str = ""                                 # why the reply was rejected

    def to_dict(self) -> dict:
        return {"claim": self.claim, "judgement": self.judgement, "reason": self.reason, "lines": self.lines,
                "races": [{"variable": r.variable, "accesses": [vars(a) for a in r.accesses]} for r in self.races],
                "error": self.error}


def describe_claim(answer: Answer, show_explanation: bool = False) -> str:
    if answer.verdict == RACE:
        lines = []
        for r in answer.races:
            acc = " and ".join(f"line {a.line} ({a.kind}, in {a.function})" for a in r.accesses)
            lines.append(f"- a race on {r.variable}: {acc}")
        text = "\n".join(lines) or "- (it lists no racing pair)"
    else:
        text = "- the program has no data race"
    if show_explanation and answer.explanation:
        text += f"\n\nIts explanation: {answer.explanation}"
    return text


def _lines(raw) -> list:
    out = []
    for x in raw if isinstance(raw, list) else []:
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            continue
    return out


def judge(ctx, answer: Answer, model: str = "", show_explanation: bool = False,
          with_facts: bool = True) -> Judgement:
    """Ask the judge about a race or no_race answer. Every call goes through ctx.chat (logged, counted)."""
    prompt = prompts.load(PROMPTS[answer.verdict], overrides=None if with_facts else {"judge_facts": ""})
    variables = {"facts": facts.UNAVAILABLE, **ctx.variables, "claim": describe_claim(answer, show_explanation)}
    messages = prompt.messages(ctx.program, **variables)
    completion = ctx.chat(messages, **({"model": model} if model else {}))
    out = Judgement(claim=answer.verdict)
    try:
        obj = find_object(completion.text, RACE_SCHEMA if answer.verdict == RACE else NO_RACE_SCHEMA)
    except AnswerParseError as exc:
        out.error = exc.reason
        return out
    out.judgement, out.reason = obj["judgement"], str(obj["reason"] or "").strip()
    out.lines = _lines(obj.get("lines"))
    out.races = races_from(obj.get("races"))
    return out
