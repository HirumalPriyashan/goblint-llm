"""direct, then a review of the answer (racellm.verify), then a policy for a refuted answer.

    policy=record    keep the answer; the review goes in the record (the default: measure first)
    policy=unknown   a refuted answer becomes "unknown"; the record keeps the original verdict
    policy=refine    tell the model what the review found and let it answer again, up to `rounds`
                     times; still refuted after that, the answer becomes "unknown" (a reply that
                     can't be read keeps the earlier answer)

Options: judge=0 runs the code checks only (no extra LLM call); judge_model=<id> asks another
model to judge; show_explanation=1 lets the judge see the answer's explanation; judge_facts=0 leaves
the facts out of the judge's prompt (the code checks still use them).
"""

from __future__ import annotations

import copy

from racellm.answer import AnswerParseError
from racellm.answer.verdicts import UNKNOWN
from racellm.methods.base import Method, MethodResult
from racellm.methods.direct import ask
from racellm.methods.registry import register
from racellm.verify import review
from racellm.verify.review import REFUTED_OUTCOME

POLICIES = ("record", "unknown", "refine")
FEEDBACK = ("A review of your answer found these problems:\n{problems}\n\n"
            "Check the program again, then reply with the JSON object in the shape I asked for.")


@register
class Verified(Method):
    name = "verified"
    description = "direct, then code checks and an LLM judge on the answer; the policy decides what a refutation does"
    defaults = {"repair": 1, "judge": True, "judge_model": "", "show_explanation": False,
                "judge_facts": True, "policy": "record", "rounds": 1}
    needs_facts = True

    def __init__(self, options: dict = None):
        super().__init__(options)
        if self.options["policy"] not in POLICIES:
            raise KeyError(f"policy must be one of {', '.join(POLICIES)}, got {self.options['policy']!r}")

    def review(self, ctx, answer):
        o = self.options
        return review(ctx, answer, use_judge=o["judge"], judge_model=o["judge_model"],
                      show_explanation=o["show_explanation"], judge_facts=o["judge_facts"])

    def analyze(self, ctx) -> MethodResult:
        o = self.options
        answer, messages, notes = ask(ctx, ctx.messages(), o["repair"])
        reviews = [self.review(ctx, answer)]
        if o["policy"] == "refine":
            for _ in range(o["rounds"]):
                if reviews[-1].outcome != REFUTED_OUTCOME:
                    break
                problems = "\n".join(f"- {r}" for r in reviews[-1].reasons()) or "- (no details)"
                messages = messages + [{"role": "user", "content": FEEDBACK.format(problems=problems)}]
                try:
                    answer, messages, more = ask(ctx, messages, o["repair"])
                except AnswerParseError as exc:       # keep the earlier answer and its review
                    notes["rejected"] = notes["rejected"] + exc.notes.get("rejected", [])
                    notes["refine_error"] = exc.reason
                    break
                notes["rejected"] = notes["rejected"] + more["rejected"]
                reviews.append(self.review(ctx, answer))
        notes["review"] = reviews[-1].to_dict()
        if len(reviews) > 1:
            notes["earlier_reviews"] = [r.to_dict() for r in reviews[:-1]]
        if reviews[-1].outcome == REFUTED_OUTCOME and o["policy"] in ("unknown", "refine"):
            notes["original_verdict"] = answer.verdict
            answer = copy.copy(answer)
            answer.verdict = UNKNOWN
        return MethodResult(answer, notes=notes)
