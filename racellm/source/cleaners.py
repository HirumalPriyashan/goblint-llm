"""Named source transforms. Register a new one with @cleaner("name"); runs pick them by name.

Two jobs: cut the prompt down (preprocessed .i files are mostly libc header declarations), and
remove label leaks. SV-COMP sources often say the answer in comments ("// RACE!", "NORACE"),
so comments are stripped by default. File names are never sent to the model either.
"""

from __future__ import annotations

import re
from typing import Callable, Dict

from racellm.source import c_scan

CLEANERS: Dict[str, Callable[[str], str]] = {}
DEFAULT_CLEANERS = ("strip_comments", "drop_line_markers", "drop_libc_decls", "mask_filenames", "collapse_blank")


def cleaner(name: str):
    def register(fn):
        CLEANERS[name] = fn
        return fn
    return register


def available() -> dict:
    return {name: (fn.__doc__ or "").strip().split("\n")[0] for name, fn in CLEANERS.items()}


def apply(text: str, names) -> str:
    for name in names:
        if name not in CLEANERS:
            raise KeyError(f"unknown cleaner {name!r}; available: {', '.join(CLEANERS)}")
        text = CLEANERS[name](text)
    return text


@cleaner("strip_comments")
def strip_comments(text: str) -> str:
    """Remove // and /* */ comments (they often state the expected verdict)."""
    return c_scan.strip_comments(text)


_LINE_MARKER = re.compile(r"^[ \t]*#[ \t]*(line[ \t]+)?\d+.*\n?", re.M)


@cleaner("drop_line_markers")
def drop_line_markers(text: str) -> str:
    """Remove `# 12 "file.h"` line markers left by the preprocessor."""
    return _LINE_MARKER.sub("", text)


_IDENT = re.compile(r"[A-Za-z_]\w*")
_FNPTR_NAME = re.compile(r"\(\s*\*\s*([A-Za-z_]\w*)\s*\)")


def _typedef_name(decl: str) -> str:
    m = _FNPTR_NAME.search(decl)
    if m and "{" not in decl:
        return m.group(1)
    tail = decl[decl.rfind("}") + 1:] if "}" in decl else decl
    tail = re.sub(r"\[[^\]]*\]|__attribute__\s*\(\(.*?\)\)", " ", tail)
    names = _IDENT.findall(tail)
    return names[-1] if names else ""


# struct tags that glibc's <pthread.h>/<time.h>/<stdlib.h> define without a reserved prefix
_LIBC_TAGS = {"timespec", "timeval", "timezone", "tm", "sched_param", "itimerspec", "sigevent",
              "random_data", "drand48_data", "sched_param", "cpu_set_t", "div_t", "ldiv_t", "lldiv_t"}


def _libc_name(name: str) -> bool:
    return name.startswith("_") or name.startswith("pthread_") or name in _LIBC_TAGS


def _is_libc_decl(chunk: str) -> bool:
    s = chunk.strip()
    if not s or "__VERIFIER" in s or s.startswith("#"):
        return False
    s = re.sub(r"^__extension__\s+", "", s)
    if s.startswith("extern"):
        # prototypes, and glibc's `extern __inline` helper bodies
        return "{" not in s or "__inline" in s
    if s.startswith("static __inline"):
        m = re.search(r"([A-Za-z_]\w*)\s*\(", s)
        return bool(m and m.group(1).startswith("__"))
    if s.startswith("typedef"):
        name = _typedef_name(s)
        if "{" not in s:
            return name.startswith("_") or name.endswith("_t")
        return _libc_name(name) or (name.endswith("_t") and "__" in s)
    m = re.match(r"(struct|union|enum)\s+([A-Za-z_]\w*)\s*(\{|;)", s)
    if m and s.endswith(";"):
        return _libc_name(m.group(2))
    m = re.match(r"enum\s*\{(.*)\}\s*;$", s, re.S)
    if m:  # anonymous enums of PTHREAD_* constants
        names = re.findall(r"([A-Za-z_]\w*)\s*(?:=[^,]*)?(?:,|$)", m.group(1).strip())
        return bool(names) and all(n.startswith("PTHREAD_") for n in names)
    return False


@cleaner("drop_libc_decls")
def drop_libc_decls(text: str) -> str:
    """Remove system-header noise in .i files: extern prototypes, libc typedefs, reserved structs."""
    return "".join(c for c in c_scan.top_level_chunks(text) if not _is_libc_decl(c))


_FILENAME_LITERAL = re.compile(r'"[^"\n]*\.(?:c|h|i)"')


@cleaner("mask_filenames")
def mask_filenames(text: str) -> str:
    """Replace file-name string literals (assert messages name the task file) with "program.c"."""
    return _FILENAME_LITERAL.sub('"program.c"', text)


@cleaner("collapse_blank")
def collapse_blank(text: str) -> str:
    """Trim trailing spaces and squeeze runs of blank lines into one."""
    lines = [line.rstrip() for line in text.split("\n")]
    out = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip("\n") + "\n"
