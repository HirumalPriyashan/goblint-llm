"""From a task's C file to the program text the model sees.

    c_scan    a small C scanner: strip comments, split top-level declarations
    cleaners  named, registered text transforms (comments, line markers, libc noise, ...)
    render    line numbering, so explanations can cite lines
"""

from racellm.source.cleaners import DEFAULT_CLEANERS, apply, available  # noqa: F401
from racellm.source.render import number_lines  # noqa: F401


def prepare(text: str, cleaners=DEFAULT_CLEANERS, numbered: bool = True) -> str:
    text = apply(text, cleaners)
    return number_lines(text) if numbered else text
