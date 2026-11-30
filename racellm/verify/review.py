"""Reviewing an answer: the code checks first, then (optionally) the LLM judge where they can't decide.

    race answer      code checks on every claimed pair. If they refute all of them, the answer is
                     refuted and the judge is not asked. Otherwise the judge looks for what orders
                     the pairs.
    no_race answer   the judge looks for a missed race. Its counterexample is code-checked: a
                     refutation counts only if some pair it lists survives the checks.
    unknown          not reviewed.

Outcome: refuted, upheld (the judge found the claim holds), unsure, or not_reviewed.
"""

from __future__ import annotations

from dataclasses import dataclass

from racellm.answer.schema import Answer
from racellm.answer.verdicts import NO_RACE, RACE
from racellm.verify import checks
from racellm.verify.judge import HOLDS, REFUTED, Judgement, judge

REFUTED_OUTCOME, UPHELD, UNSURE, NOT_REVIEWED = "refuted", "upheld", "unsure", "not_reviewed"


@dataclass
class Review:
    verdict: str
    outcome: str
    checks: checks.CheckResult
    judge: Judgement = None
    counterexample: checks.CheckResult = None     # the no_race judge's races, code-checked
    note: str = ""

    def reasons(self) -> list:
        """What the review found wrong, as plain sentences (for feedback to the model)."""
        out = list(self.checks.reasons())
        if self.judge and self.judge.judgement == REFUTED and self.outcome == REFUTED_OUTCOME:
            cited = f" (lines {', '.join(map(str, self.judge.lines))})" if self.judge.lines else ""
            out.append(f"a reviewer found: {self.judge.reason}{cited}")
            for r in self.judge.races if self.verdict == NO_RACE else []:
                acc = " and ".join(f"line {a.line} ({a.kind}, in {a.function})" for a in r.accesses)
                out.append(f"a possible race on {r.variable}: {acc}")
        return out

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "outcome": self.outcome, "checks": self.checks.to_dict(),
                "judge": self.judge.to_dict() if self.judge else None,
                "counterexample": self.counterexample.to_dict() if self.counterexample else None,
                "note": self.note}


def review(ctx, answer: Answer, use_judge: bool = True, judge_model: str = "",
           show_explanation: bool = False, judge_facts: bool = True) -> Review:
    program_lines = ctx.shown.split("\n")
    result = checks.check_answer(answer, ctx.view, program_lines)
    r = Review(verdict=answer.verdict, outcome=UNSURE, checks=result)
    if answer.verdict not in (RACE, NO_RACE):
        r.outcome = NOT_REVIEWED
        return r
    if answer.verdict == RACE and result.status == checks.REFUTED:
        r.outcome, r.note = REFUTED_OUTCOME, "every claimed pair is refuted by the code checks; judge not asked"
        return r
    if not use_judge:
        return r
    r.judge = judge(ctx, answer, judge_model, show_explanation, with_facts=judge_facts)
    j = r.judge.judgement
    if not j:
        r.note = "the judge's reply was rejected"
    elif j == HOLDS:
        r.outcome = UPHELD
    elif j == REFUTED and answer.verdict == RACE:
        r.outcome = REFUTED_OUTCOME
    elif j == REFUTED:                       # no_race: only with a counterexample that survives the checks
        if ctx.view is None:
            r.note = "no facts to check the judge's counterexample"
        elif not r.judge.races:
            r.note = "the judge refuted without listing a racing pair"
        else:
            r.counterexample = checks.check_races(r.judge.races, ctx.view, program_lines)
            if r.counterexample.status == checks.REFUTED:
                r.note = "every pair the judge listed is refuted by the code checks"
            else:
                r.outcome = REFUTED_OUTCOME
    return r
