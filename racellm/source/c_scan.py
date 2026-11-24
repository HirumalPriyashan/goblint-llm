"""A small C scanner, just enough to edit sources safely: it knows strings, chars and comments."""

from __future__ import annotations


def _skip_literal(src: str, i: int) -> int:
    """i points at a quote; return the index just past the closing quote (or the end of the line)."""
    quote, j, n = src[i], i + 1, len(src)
    while j < n and src[j] != quote:
        if src[j] == "\\":
            j += 1
        elif src[j] == "\n":
            return j
        j += 1
    return j + 1


def strip_comments(src: str) -> str:
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c in "\"'":
            j = _skip_literal(src, i)
            out.append(src[i:j])
            i = j
        elif src.startswith("//", i):
            j = src.find("\n", i)
            i = n if j < 0 else j
        elif src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append("\n" * src.count("\n", i, j) or " ")
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def top_level_chunks(src: str) -> list:
    """Split a (comment-free) translation unit into top-level pieces whose concatenation is `src`:
    declarations ending in `;`, function definitions ending in their closing `}`, and preprocessor
    lines. Each chunk carries the whitespace before it."""
    chunks, start, depth, i, n = [], 0, 0, 0, len(src)
    brace_at = -1          # position of the first depth-0 '{' in the current chunk
    while i < n:
        c = src[i]
        if c in "\"'":
            i = _skip_literal(src, i)
            continue
        if depth == 0 and c == "#" and not src[start:i].strip():
            j = src.find("\n", i)
            i = n if j < 0 else j + 1
            chunks.append(src[start:i])
            start = i
            continue
        if c in "([{":
            if c == "{" and depth == 0 and brace_at < 0:
                brace_at = i
            depth += 1
        elif c in ")]}":
            depth = max(depth - 1, 0)
            if c == "}" and depth == 0 and brace_at >= 0 and src[start:brace_at].rstrip().endswith(")"):
                chunks.append(src[start:i + 1])      # end of a function definition
                start, brace_at = i + 1, -1
        elif c == ";" and depth == 0:
            chunks.append(src[start:i + 1])
            start, brace_at = i + 1, -1
        i += 1
    if start < n:
        chunks.append(src[start:])
    return chunks
