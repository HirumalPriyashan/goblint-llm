"""The model answers race / no_race / unknown; SV-COMP files use "false" (racy) / "true" (race-free)."""

from __future__ import annotations

RACE, NO_RACE, UNKNOWN = "race", "no_race", "unknown"

_SYNONYMS = {
    RACE: {"race", "racy", "data_race", "datarace", "has_race", "yes", "unsafe", "false", "race_found"},
    NO_RACE: {"no_race", "norace", "race_free", "racefree", "no", "safe", "true", "no_data_race", "none"},
    UNKNOWN: {"unknown", "uncertain", "unsure", "undecided", "cannot_determine"},
}


def normalize(value) -> str:
    """Map whatever the model wrote ("Race-free", "NO RACE", true, ...) to race / no_race / unknown,
    or "" if it is not a verdict at all."""
    if isinstance(value, bool):
        return RACE if value else NO_RACE          # {"verdict": true} reads as "has a race"
    key = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    for verdict, words in _SYNONYMS.items():
        if key in words:
            return verdict
    return ""


def to_svcomp(verdict: str) -> str:
    return {RACE: "false", NO_RACE: "true"}.get(verdict, "unknown")
