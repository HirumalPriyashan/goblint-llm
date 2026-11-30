#!/usr/bin/env python3
"""Reproduce the report's Figure 2 (the facts RaceLLM shows the model) and Table 1 (code-check results for
example claims) on scripts/examples/figure2.c. Offline: needs clang, no LLM calls.

    python3 scripts/figure2_table1.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from racellm.answer.schema import Access, Race  # noqa: E402
from racellm.facts import analyse, render  # noqa: E402
from racellm.verify.checks import check_races  # noqa: E402

path = ROOT / "scripts" / "examples" / "figure2.c"
src = path.read_text()
view = analyse(path, src, src)   # the program has no comments or blank lines, so it is shown unchanged
print("== Figure 2 (right): the facts\n")
print(render(view))

# (variable, line, function, kind) for both accesses of a claimed racing pair, as in Table 1
CLAIMS = [
    ("last", (30, "worker", "write"), (18, "main", "read")),     # a cited line that is not a program line
    ("count", (7, "worker", "write"), (9, "worker", "write")),   # line 9 does not access count
    ("ids", (15, "main", "read"), (5, "worker", "read")),        # both accesses only read
    ("id", (5, "worker", "write"), (5, "worker", "write")),      # a local whose address is never taken
    ("last", (9, "worker", "write"), (9, "worker", "write")),    # the real race: grounded
    ("count", (7, "worker", "write"), (18, "main", "read")),     # ordered by the join, but ordering is not checked
]
print("== Table 1: code-check result for each claimed pair\n")
lines = src.split("\n")
for var, a, b in CLAIMS:
    res = check_races([Race(var, [Access(*a), Access(*b)])], view, lines)
    reasons = res.pairs[0].reasons if res.pairs and res.pairs[0].reasons else []
    print(f"{var} at {a[0]}, {b[0]} -> {res.status}" + (f"  ({'; '.join(reasons)})" if reasons else ""))
