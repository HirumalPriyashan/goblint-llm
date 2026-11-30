"""The model answers race / no_race / unknown, spelled exactly so (no synonyms: see parse.py);
SV-COMP files use "false" (racy) / "true" (race-free)."""

from __future__ import annotations

RACE, NO_RACE, UNKNOWN = "race", "no_race", "unknown"
VERDICTS = (RACE, NO_RACE, UNKNOWN)


def to_svcomp(verdict: str) -> str:
    return {RACE: "false", NO_RACE: "true"}.get(verdict, "unknown")
