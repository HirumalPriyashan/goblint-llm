"""What the model must answer and how its reply is read.

    schema    Answer / Race / Access dataclasses
    verdicts  the model's vocabulary (race / no_race / unknown) and the SV-COMP mapping
    parse     reply text -> Answer: the JSON object matching the answer schema, or a rejection
              with the reason
"""

from racellm.answer.parse import AnswerParseError, parse_answer  # noqa: F401
from racellm.answer.schema import Access, Answer, Race  # noqa: F401
