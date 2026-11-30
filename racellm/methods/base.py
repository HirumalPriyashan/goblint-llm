"""The interface every analysis method implements."""

from __future__ import annotations

from dataclasses import dataclass, field

from racellm.answer import Answer


@dataclass
class MethodResult:
    answer: Answer
    notes: dict = field(default_factory=dict)     # method-specific details, saved in the record


class Method:
    """Subclasses set `name`, `description`, `defaults` (option name -> default value, which also
    fixes the option's type), and implement analyze(). Options come from the CLI as -o key=value."""

    name = ""
    description = ""
    defaults: dict = {}
    needs_facts = False      # True: the pipeline extracts facts for it, whatever the prompt

    def __init__(self, options: dict = None):
        unknown = set(options or {}) - set(self.defaults)
        if unknown:
            raise KeyError(f"method {self.name!r} has no option(s) {sorted(unknown)}; "
                           f"options: {self.defaults or 'none'}")
        self.options = {**self.defaults, **{k: _coerce(v, self.defaults[k]) for k, v in (options or {}).items()}}

    def analyze(self, ctx) -> MethodResult:
        raise NotImplementedError


def _coerce(value, default):
    if not isinstance(value, str) or isinstance(default, str) or default is None:
        return value
    if isinstance(default, bool):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return type(default)(value)
