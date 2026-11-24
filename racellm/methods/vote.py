"""Self-consistency: sample the same prompt N times and take the majority verdict."""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from racellm.answer import AnswerParseError, parse_answer
from racellm.answer.verdicts import UNKNOWN
from racellm.methods.base import Method, MethodResult
from racellm.methods.registry import register


@register
class Vote(Method):
    name = "vote"
    description = "N samples at a higher temperature; majority verdict (a tie gives unknown)"
    defaults = {"samples": 5, "temperature": 0.7, "parallel": 1}

    def _one(self, ctx, i: int):
        completion = ctx.chat(ctx.messages(), temperature=self.options["temperature"])
        try:
            return parse_answer(completion.text)
        except AnswerParseError:
            return None

    def analyze(self, ctx) -> MethodResult:
        n = self.options["samples"]
        with ThreadPoolExecutor(max(1, self.options["parallel"])) as pool:
            answers = [a for a in pool.map(lambda i: self._one(ctx, i), range(n)) if a is not None]
        if not answers:
            raise AnswerParseError(f"none of the {n} samples had a readable verdict")
        tally = Counter(a.verdict for a in answers)
        ranked = tally.most_common()
        verdict = ranked[0][0] if len(ranked) == 1 or ranked[0][1] > ranked[1][1] else UNKNOWN
        backing = [a for a in answers if a.verdict == verdict] or answers
        best = max(backing, key=lambda a: a.confidence or 0.0)
        best.verdict = verdict
        best.confidence = tally[verdict] / len(answers) if verdict != UNKNOWN else 0.0
        return MethodResult(best, notes={"votes": dict(tally), "parsed_samples": len(answers), "samples": n})
