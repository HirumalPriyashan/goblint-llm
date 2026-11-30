"""Mapping line numbers of the source file to lines of the program the model sees.

The cleaners only delete lines (comments, line markers, header declarations, blank lines) and
edit a few in place (masked file names, trailing spaces), so the program shown is the source
with lines left out. The two are aligned line by line, ignoring comments and spacing.
"""

from __future__ import annotations

import difflib

from racellm.source import c_scan
from racellm.source.cleaners import mask_filenames


def _normalized(text: str) -> list:
    return [" ".join(line.split()) for line in mask_filenames(c_scan.strip_comments(text)).split("\n")]


def line_map(original: str, shown: str) -> dict:
    """{source line: shown line} (both 1-based) for every non-blank line the cleaners kept."""
    a, b = _normalized(original), _normalized(shown)
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = {}
    for i, j, n in matcher.get_matching_blocks():
        for k in range(n):
            if b[j + k]:
                out[i + k + 1] = j + k + 1
    return out
