"""One call with the chosen prompt. If the reply is rejected (not the requested JSON), tell the
model why and ask once more for the JSON. Every rejection reason is kept in the record's notes."""

from __future__ import annotations

from racellm.answer import AnswerParseError, parse_answer
from racellm.methods.base import Method, MethodResult
from racellm.methods.registry import register

REPAIR = ("Your reply was rejected: {reason}.\n"
          "Reply now with only the JSON object in the shape I asked for, nothing else.")


def summarize_rejections(reasons: list) -> str:
    if len(reasons) == 1:
        return reasons[0]
    return "; ".join(f"[attempt {i}] {r}" for i, r in enumerate(reasons, 1))


def ask(ctx, messages: list, repair: int):
    """Send `messages`; on a rejected reply, say why and ask again, up to `repair` times.
    Returns (answer, the conversation including the accepted reply, notes)."""
    rejected = []
    for attempt in range(repair + 1):
        completion = ctx.chat(messages)
        messages = messages + [{"role": "assistant", "content": completion.text}]
        try:
            answer = parse_answer(completion.text)
        except AnswerParseError as exc:
            rejected.append(exc.reason)
            messages = messages + [{"role": "user", "content": REPAIR.format(reason=exc.reason)}]
            continue
        return answer, messages, {"repairs": attempt, "rejected": rejected}
    raise AnswerParseError(summarize_rejections(rejected), notes={"repairs": repair, "rejected": rejected})


@register
class Direct(Method):
    name = "direct"
    description = "one call with the prompt; one follow-up giving the reason if the reply is rejected"
    defaults = {"repair": 1}

    def analyze(self, ctx) -> MethodResult:
        answer, _, notes = ask(ctx, ctx.messages(), self.options["repair"])
        return MethodResult(answer, notes=notes)
