"""One call with the chosen prompt. If the reply has no readable verdict, ask once more for the JSON."""

from __future__ import annotations

from racellm.answer import AnswerParseError, parse_answer
from racellm.methods.base import Method, MethodResult
from racellm.methods.registry import register

REPAIR = ("Your reply did not contain the JSON object I asked for. "
          "Reply now with only that JSON object, nothing else.")


@register
class Direct(Method):
    name = "direct"
    description = "one call with the prompt; one follow-up asking for the JSON if the reply is unreadable"
    defaults = {"repair": 1}

    def analyze(self, ctx) -> MethodResult:
        messages = ctx.messages()
        completion = ctx.chat(messages)
        for attempt in range(self.options["repair"] + 1):
            try:
                return MethodResult(parse_answer(completion.text), notes={"repairs": attempt})
            except AnswerParseError:
                if attempt == self.options["repair"]:
                    raise
            messages = messages + [{"role": "assistant", "content": completion.text},
                                   {"role": "user", "content": REPAIR}]
            completion = ctx.chat(messages)
        raise AssertionError("unreachable")
