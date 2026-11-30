"""Loading prompt templates and filling them in."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from string import Template

from racellm.config import TEMPLATES_DIR


@dataclass(frozen=True)
class Prompt:
    name: str
    system: str          # fragments already substituted
    user: str            # still contains $program
    sha: str             # short hash of both templates, recorded with every result

    def uses(self, variable: str) -> bool:
        """Whether a template has $variable (filled in per task, like $program)."""
        return any(f"${variable}" in t or f"${{{variable}}}" in t for t in (self.system, self.user))

    def messages(self, program: str, **variables) -> list:
        user = Template(self.user).safe_substitute(program=program, **variables)
        msgs = [{"role": "system", "content": self.system}] if self.system.strip() else []
        return msgs + [{"role": "user", "content": user}]


def _fragments(directory: Path) -> dict:
    return {p.stem[1:]: p.read_text(encoding="utf-8").strip() for p in sorted(directory.glob("_*.md"))}


def available(directory: Path = TEMPLATES_DIR) -> list:
    return sorted(p.name[: -len(".user.md")] for p in directory.glob("*.user.md") if not p.name.startswith("_"))


def load(name: str, directory: Path = TEMPLATES_DIR, overrides: dict = None) -> Prompt:
    """`overrides` replaces fragments by name, e.g. {"judge_facts": ""} drops that block."""
    user_path = directory / f"{name}.user.md"
    if not user_path.is_file():
        raise KeyError(f"unknown prompt {name!r}; available: {', '.join(available(directory))}")
    system_path = directory / f"{name}.system.md"
    fragments = {**_fragments(directory), **(overrides or {})}
    system_raw = system_path.read_text(encoding="utf-8") if system_path.is_file() else ""
    user_raw = user_path.read_text(encoding="utf-8")
    system = Template(system_raw).safe_substitute(fragments).strip()
    # keep $program for later; fill fragments now
    user = Template(user_raw).safe_substitute({k: v for k, v in fragments.items() if k != "program"}).strip()
    if overrides:                     # an emptied fragment leaves its blank lines behind
        system, user = (re.sub(r"\n{3,}", "\n\n", t) for t in (system, user))
    sha = hashlib.sha256((system_raw + "\0" + user_raw + "\0" + "".join(fragments.values())).encode()).hexdigest()[:10]
    return Prompt(name=name, system=system, user=user, sha=sha)
