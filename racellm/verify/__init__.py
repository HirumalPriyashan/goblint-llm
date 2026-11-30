"""Checking the model's answer before accepting it.

    checks   code checks on race claims, using the facts (racellm.facts) and the program text
    judge    a second LLM call that tries to refute the answer (judge_race / judge_no_race prompts)
    review   both together: the outcome (refuted / upheld / unsure) and the reasons

The `verified` method (racellm.methods.verified) runs a review and applies a policy to it.
"""

from racellm.verify.checks import CheckResult, check_answer, check_races  # noqa: F401
from racellm.verify.review import Review, review  # noqa: F401
