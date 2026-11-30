"""Checking a race claim against the code, with the facts (racellm.facts) and the program text.

Each claimed pair gets one of three results:

    refuted     the code contradicts the claim; the reasons say how
    grounded    both accesses are where the claim says (whether they are ordered is not checked)
    cant_tell   the tool cannot see enough (an access through a pointer, a line in a macro, ...)

The checks only refute what C and thread semantics rule out, and only where the tool can see it:
what the facts do not cover (pointers, function pointers, constructs it does not know) gives
cant_tell, never a refutation. Ordering (locks held, create/join order) is not checked.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from racellm.answer.schema import Answer, Race
from racellm.answer.verdicts import RACE
from racellm.facts.view import ShownFacts

REFUTED, GROUNDED, CANT_TELL = "refuted", "grounded", "cant_tell"
NOT_CHECKED, NO_FACTS = "not_checked", "no_facts"

_NAME = re.compile(r"[A-Za-z_]\w*")
# names the object itself: x, s.f, a[i], a[i].f (not *p, p->f)
_DIRECT = re.compile(r"^\s*[A-Za-z_]\w*\s*(?:\.\s*[A-Za-z_]\w*\s*|\[[^\[\]]*\]\s*)*$")
_KEYWORDS = {"if", "while", "for", "switch", "return", "sizeof", "_Alignof", "alignof", "do", "else"}
_CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")


def _indirect(code: str) -> bool:
    """Whether a line could access memory other than by name: a dereference, ->, [], or a call."""
    if "*" in code or "->" in code or "[" in code:
        return True
    return any(m.group(1) not in _KEYWORDS for m in _CALL.finditer(code))


def _mentions(code: str, name: str) -> bool:
    return bool(re.search(rf"(?<![\w.>]){re.escape(name)}\b", code))


@dataclass
class AccessCheck:
    line: int
    function: str             # the function the line is in: from the facts if known, else as claimed
    claimed_kind: str
    kind: str                 # the kind used for the pair checks (corrected when the code shows it)
    placed: bool = False      # the facts say which function the line is in
    atomic: bool = False
    variable: object = None   # the facts' Variable the claim names, if resolved
    direct: bool = False      # the claim names the object itself (not through a pointer)
    grounded: bool = False
    refuted: list = field(default_factory=list)
    unsure: list = field(default_factory=list)
    notes: list = field(default_factory=list)


@dataclass
class PairCheck:
    variable: str
    lines: list
    result: str
    reasons: list = field(default_factory=list)     # why refuted, or why the tool can't tell
    notes: list = field(default_factory=list)       # corrections that do not refute (e.g. a read, not a write)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class CheckResult:
    status: str                                    # refuted, grounded, cant_tell, not_checked, no_facts
    pairs: list = field(default_factory=list)      # [PairCheck]

    def reasons(self) -> list:
        return [f"race on {p.variable} (lines {', '.join(map(str, p.lines))}): {r}"
                for p in self.pairs if p.result == REFUTED for r in p.reasons]

    def to_dict(self) -> dict:
        return {"status": self.status, "pairs": [p.to_dict() for p in self.pairs]}


class Checker:
    def __init__(self, view: ShownFacts, program_lines: list):
        self.view, self.lines = view, program_lines

    def code(self, line: int) -> str:
        return self.lines[line - 1] if isinstance(line, int) and 1 <= line <= len(self.lines) else ""

    def access(self, expr: str, access) -> AccessCheck:
        line, claimed_function, kind = access.line, access.function, access.kind
        a = AccessCheck(line=line, function="", claimed_kind=kind, kind=kind)
        code = self.code(line)
        if not code.strip():
            a.refuted.append(f"line {line} is not a line of the program" if not code else f"line {line} is empty")
            return a
        actual = self.view.function_at(line)
        a.function, a.placed = actual or claimed_function, actual is not None
        if claimed_function in self.view.ranges:
            first, last = self.view.ranges[claimed_function]
            if not first <= line <= last:
                where = f"it is in {actual}" if actual else "it is not inside any function"
                a.refuted.append(f"line {line} is not in {claimed_function} (lines {first}-{last}); {where}")
        elif claimed_function in self.view.facts.functions or not self.view.ranges:
            a.unsure.append(f"can't tell which lines {claimed_function} spans")
        else:
            a.refuted.append(f"no function named {claimed_function} is defined in the program")
        m = _NAME.search(expr or "")
        base = m.group(0) if m else ""
        if not base:
            a.unsure.append(f"can't read a variable name in {expr!r}")
            return a
        var = self.view.variable(base, a.function)
        a.variable = var
        a.direct = bool(_DIRECT.match(expr)) and (var is None or expr.strip() == base or "*" not in var.type)
        kinds = self.view.kinds(var, line) if var is not None else set()
        if a.direct and kinds:
            a.grounded = True
            # the pair checks use what the line does to the variable by name, not what the claim says
            if kinds & {"write", "update"}:
                a.kind = "write"
                if kind != "write":
                    a.notes.append(f"line {line} writes {base}, not only reads it")
            elif "read" in kinds and not _indirect(code) and not self.view.address_taken_at(var, line):
                a.kind = "read"
                if kind != "read":
                    a.notes.append(f"line {line} only reads {base}")
            a.atomic = kinds == {"atomic"} or var.atomic
        elif _mentions(code, base) or _indirect(code):
            a.unsure.append(f"line {line} may access {expr} in a way the tool does not follow")
        else:
            a.refuted.append(f"line {line} does not access {expr}")
        return a

    def pair(self, race: Race) -> PairCheck:
        lines = [x.line for x in race.accesses]
        out = PairCheck(variable=race.variable, lines=lines, result=CANT_TELL)
        if len(race.accesses) != 2:
            out.reasons.append(f"the claim lists {len(race.accesses)} accesses, not a pair")
            return out
        a, b = (self.access(race.variable, x) for x in race.accesses)
        out.notes = a.notes + b.notes
        refuted = a.refuted + b.refuted
        refuted += self.semantics(race.variable, a, b)
        if refuted:
            out.result, out.reasons = REFUTED, refuted
        elif a.grounded and b.grounded and not (a.unsure or b.unsure):
            out.result = GROUNDED
        else:
            out.reasons = a.unsure + b.unsure
        return out

    def semantics(self, expr: str, a: AccessCheck, b: AccessCheck) -> list:
        """Reasons from C and thread semantics why the two accesses cannot race."""
        out = []
        if a.kind == "read" and b.kind == "read":
            out.append(f"both accesses only read {expr}")
        va, vb = a.variable, b.variable
        if a.direct and b.direct and va is not None and vb is not None:
            if va is not vb:
                out.append(f"{expr} at line {a.line} and {expr} at line {b.line} are different variables")
            elif va.thread_local:
                out.append(f"{va.name} is thread-local: each thread has its own copy")
            elif va.scope in ("local", "parameter") and not self.view.address_ever_taken(va):
                out.append(f"{va.name} is a {va.scope} of {va.function} whose address is never taken: "
                           f"each call has its own copy")
            if a.atomic and b.atomic:
                out.append(f"both accesses to {expr} are atomic")
        if a.placed and b.placed and self.main_only(a.function) and self.main_only(b.function):
            out.append(f"lines {a.line} and {b.line} both run only in the main thread")
        return out

    def main_only(self, function: str) -> bool:
        """Whether only the main thread can run `function`: no thread reaches it by direct calls, and it
        can't be reached through a function pointer or from a thread whose start function is unknown."""
        v = self.view
        if v.run_by(function) != ["main"] or function in v.indirectly_callable or "main" in v.indirectly_callable:
            return False
        return all(c.start for c in v.creates)


def check_answer(answer: Answer, view, program_lines: list) -> CheckResult:
    """Check every racing pair of a race answer. `view` is ShownFacts, or None if facts are missing."""
    if answer.verdict != RACE:
        return CheckResult(NOT_CHECKED)
    if view is None:
        return CheckResult(NO_FACTS)
    return check_races(answer.races, view, program_lines)


def check_races(races: list, view: ShownFacts, program_lines: list) -> CheckResult:
    checker = Checker(view, program_lines)
    pairs = [checker.pair(r) for r in races]
    if not pairs:
        status = CANT_TELL
    elif all(p.result == REFUTED for p in pairs):
        status = REFUTED
    elif any(p.result == GROUNDED for p in pairs):
        status = GROUNDED
    else:
        status = CANT_TELL
    return CheckResult(status, pairs)
