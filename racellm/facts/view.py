"""The facts in the line numbers of the program the model sees: what rendering and checking share."""

from __future__ import annotations

from racellm.facts.extract import Facts, Variable


def reachable(calls: dict, defined: set, entry: str) -> set:
    """Functions defined in the program that `entry` reaches through direct calls (itself included)."""
    seen, todo = set(), [entry]
    while todo:
        f = todo.pop()
        if f in seen or f not in defined:
            continue
        seen.add(f)
        todo.extend(calls.get(f, ()))
    return seen


class ShownFacts:
    """Facts plus the map from source lines to shown lines (lines.line_map)."""

    def __init__(self, facts: Facts, shown: dict):
        self.facts, self.shown = facts, shown
        defined = set(facts.functions)
        self.threads = {}                                   # thread name -> functions it can run
        if "main" in defined:
            self.threads["main"] = reachable(facts.calls, defined, "main")
        self.creates = [c for c in facts.creates if self.at(c.line)]
        for c in self.creates:
            if c.start and c.start not in self.threads:
                self.threads[c.start] = reachable(facts.calls, defined, c.start)
        # functions that may also be called through a function pointer, by any thread
        self.indirectly_callable = set()
        for f in facts.function_values:
            self.indirectly_callable |= reachable(facts.calls, defined, f)
        self.ranges = {}                                    # function -> (first, last) shown line
        for name, (first, last) in facts.function_ranges.items():
            if self.at(first) and self.at(last):
                self.ranges[name] = (self.at(first), self.at(last))

    def at(self, line: int):
        """The shown line of a source line, or None if the model does not see it."""
        return self.shown.get(line)

    def run_by(self, function: str) -> list:
        return [t for t, fs in self.threads.items() if function in fs]

    def function_at(self, shown_line: int):
        """The function whose definition contains the shown line, or None."""
        inside = [(last - first, name) for name, (first, last) in self.ranges.items() if first <= shown_line <= last]
        return min(inside)[1] if inside else None

    def variable(self, name: str, function: str):
        """What `name` refers to inside `function`: its local, parameter or static local, else the global."""
        found = None
        for v in self.facts.variables.values():
            if v.name != name:
                continue
            if v.scope != "global" and v.function == function:
                return v
            if v.scope == "global":
                found = v
        return found

    def kinds(self, var: Variable, shown_line: int) -> set:
        """How the shown line accesses `var` by name: read, write, update, atomic."""
        return {kind for line, _, kind in var.accesses if self.at(line) == shown_line}

    def address_taken_at(self, var: Variable, shown_line: int) -> bool:
        return any(self.at(line) == shown_line for line, _ in var.address_taken)

    def address_ever_taken(self, var: Variable) -> bool:
        return bool(var.address_taken)
