"""The structured answer the harness asks for."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass
class Access:
    line: Optional[int] = None
    function: str = ""
    kind: str = ""            # read / write


@dataclass
class Race:
    variable: str = ""
    accesses: list = field(default_factory=list)   # [Access]


@dataclass
class Answer:
    verdict: str                     # race / no_race / unknown (see verdicts.py)
    explanation: str = ""
    confidence: Optional[float] = None
    races: list = field(default_factory=list)      # [Race], witnesses when verdict == race
    extra: dict = field(default_factory=dict)      # any other keys the model returned

    def to_dict(self) -> dict:
        return asdict(self)
