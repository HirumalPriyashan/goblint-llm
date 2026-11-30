"""Facts about a C program, extracted from its syntax with clang, to guide the model.

    clang     run clang and read its JSON AST
    extract   walk the AST: threads and joins, direct calls, shared variables and the lines that
              access them by name, synchronization calls and atomic operations
    lines     map source lines to the lines of the program the model sees
    view      the facts in those line numbers (ShownFacts), shared by rendering and racellm.verify
    render    the facts as text for the prompt ($facts in a template)

The extractor knows C, the POSIX and C11 thread APIs and the GCC/clang atomic builtins; nothing
about any benchmark. It reads only syntax, so it misses accesses through pointers and calls
through function pointers, and says nothing about whether accesses are ordered.
"""

from __future__ import annotations

from pathlib import Path

from racellm.facts.clang import FactsError
from racellm.facts.extract import Facts, extract
from racellm.facts.lines import line_map
from racellm.facts.render import render
from racellm.facts.view import ShownFacts

UNAVAILABLE = "(No facts: the extraction tool could not read this program.)"

__all__ = ["FactsError", "Facts", "ShownFacts", "UNAVAILABLE", "analyse", "describe", "extract", "line_map",
           "render"]


def analyse(path: Path, original: str, shown: str, arch: str = "") -> ShownFacts:
    """The facts about the C file at `path` whose text is `original`, in the line numbers of
    `shown` (the cleaned program the model sees, before line numbering). Raises FactsError."""
    from racellm.facts import clang
    path = Path(path).resolve()
    tree = clang.ast(path, arch)
    return ShownFacts(extract(tree, str(path), path.read_bytes()), line_map(original, shown))


def describe(path: Path, original: str, shown: str, arch: str = "") -> str:
    """The facts as prompt text (see analyse)."""
    return render(analyse(path, original, shown, arch))
