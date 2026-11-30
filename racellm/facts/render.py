"""The facts as text for the prompt, with the line numbers of the program the model sees.

Anything on a line the model does not see (header code the cleaners removed) is left out.
"""

from __future__ import annotations

from racellm.facts.extract import Variable
from racellm.facts.view import ShownFacts

MAX_LINES_PER_FUNCTION = 20       # accesses listed per variable and function
MAX_VARIABLES = 60
MAX_EVENTS = 80


def _kind(kinds: set) -> str:
    if "update" in kinds:
        kinds = (kinds - {"update"}) | {"read", "write"}
    return "+".join(k for k in ("atomic", "read", "write") if k in kinds)


def _call(e) -> str:
    """The call as written; through a macro, also the function it calls."""
    if not e.text:
        return f"{e.name}(...)"
    if e.text.endswith("(...)") and e.text[:-5] != e.name:
        return f"{e.text}, which calls {e.name}"
    return e.text


class _Renderer:
    def __init__(self, view: ShownFacts):
        self.view, self.f = view, view.facts
        self.threads, self.creates, self.at = view.threads, view.creates, view.at

    def visible(self, names) -> list:
        """Functions defined on lines the model sees, in the order they are defined."""
        return [n for n in sorted(names, key=lambda n: self.f.functions.get(n, 0)) if self.at(self.f.functions.get(n, 0))]

    def run_by(self, function: str) -> str:
        names = self.view.run_by(function)
        return ", ".join(names) if names else "no thread found through direct calls"

    # ---------------------------------------------------------------- sections
    def thread_section(self) -> list:
        out = ["Threads:"]
        if "main" in self.threads:
            out.append(f"- main, the initial thread, runs: {', '.join(self.visible(self.threads['main'])) or 'main'}")
        starts = []
        for c in self.creates:
            if c.start and c.start not in starts:
                starts.append(c.start)
        for start in starts:
            sites = [c for c in self.creates if c.start == start]
            where = " and ".join(f"line {self.at(c.line)} in {c.function}" + (" (inside a loop)" if c.in_loop else "")
                                 for c in sites)
            runs = self.visible(self.threads.get(start, ()))
            line = f"- {start}, started at {where}, runs: " + (", ".join(runs) if runs else f"{start} (not defined in the program)")
            if len(sites) > 1 or any(c.in_loop for c in sites):
                line += f". More than one {start} thread may run at once."
            out.append(line)
        for c in self.creates:
            if not c.start:
                out.append(f"- started at line {self.at(c.line)} in {c.function}"
                           + (" (inside a loop)" if c.in_loop else "")
                           + f", with a start function the tool cannot name: {_call(c)}")
        if not self.creates:
            out.append("- no thread creation found (pthread_create, thrd_create)")
        return out

    def join_section(self) -> list:
        joins = [j for j in self.f.joins if self.at(j.line)]
        out = ["Joins:"]
        out += [f"- line {self.at(j.line)} in {j.function}" + (" (inside a loop)" if j.in_loop else "") + f": {_call(j)}"
                for j in joins] or ["- none found"]
        return out

    def describe(self, v: Variable) -> str:
        if v.scope == "global":
            where = "global"
        elif v.scope == "static local":
            where = f"static local of {v.function}"
        else:
            where = f"{v.scope} of {v.function}"
        decl = f"line {self.at(v.line)}" if self.at(v.line) else "declared outside the program shown"
        marks = []
        if v.atomic:
            marks.append("atomic type")
        if v.thread_local:
            marks.append("thread-local: each thread has its own copy")
        return f"- {v.name} ({v.type}, {where}, {decl}" + "".join(f"; {m}" for m in marks) + ")"

    def variable_lines(self, v: Variable) -> list:
        out = [self.describe(v)]
        taken = sorted({(self.at(l), fn) for l, fn in v.address_taken if self.at(l)})
        if taken:
            out.append("    address taken: " + ", ".join(f"line {l} in {fn}" for l, fn in taken))
        by_function = {}
        for line, fn, kind in v.accesses:
            shown = self.at(line)
            if shown:
                by_function.setdefault(fn, {}).setdefault(shown, set()).add(kind)
        for fn in sorted(by_function, key=lambda f: min(by_function[f])):
            lines = sorted(by_function[fn].items())
            listed = ", ".join(f"{_kind(k)} {l}" for l, k in lines[:MAX_LINES_PER_FUNCTION])
            more = f", and {len(lines) - MAX_LINES_PER_FUNCTION} more lines" if len(lines) > MAX_LINES_PER_FUNCTION else ""
            out.append(f"    in {fn} (run by: {self.run_by(fn)}): {listed}{more}")
        return out

    def variable_section(self) -> list:
        def shared(v: Variable) -> bool:
            seen = any(self.at(l) for l, _, _ in v.accesses)
            if v.scope in ("global", "static local"):
                return seen
            return any(self.at(l) for l, _ in v.address_taken)
        order = {"global": 0, "static local": 1, "local": 2, "parameter": 2}
        chosen = sorted((v for v in self.f.variables.values() if shared(v)),
                        key=lambda v: (order[v.scope], self.at(v.line) or 10**9, v.name))
        out = ["Shared variables (globals, static locals, and locals whose address is taken), "
               "with each line that reads or writes them by name:"]
        if not chosen:
            return out + ["- none found"]
        for v in chosen[:MAX_VARIABLES]:
            out += self.variable_lines(v)
        if len(chosen) > MAX_VARIABLES:
            out.append(f"- and {len(chosen) - MAX_VARIABLES} more variables")
        return out

    def sync_section(self) -> list:
        events = sorted((e for e in self.f.sync + self.f.atomics if self.at(e.line)), key=lambda e: self.at(e.line))
        out = ["Synchronization and atomic operations:"]
        out += [f"- line {self.at(e.line)} in {e.function}: {_call(e)}" for e in events[:MAX_EVENTS]] or ["- none found"]
        if len(events) > MAX_EVENTS:
            out.append(f"- and {len(events) - MAX_EVENTS} more")
        return out

    def pointer_section(self) -> list:
        calls = sorted({(self.at(l), fn) for l, fn in self.f.pointer_calls if self.at(l)})
        if not calls:
            return []
        return ["Calls through function pointers (not followed): "
                + ", ".join(f"line {l} in {fn}" for l, fn in calls)]

    def text(self) -> str:
        sections = [self.thread_section(), self.join_section(), self.variable_section(), self.sync_section(),
                    self.pointer_section()]
        return "\n\n".join("\n".join(s) for s in sections if s)


def render(view: ShownFacts) -> str:
    return _Renderer(view).text()
