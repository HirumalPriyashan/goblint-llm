"""Presenting the cleaned program to the model."""


def number_lines(text: str) -> str:
    lines = text.rstrip("\n").split("\n")
    width = len(str(len(lines)))
    return "\n".join(f"{i:>{width}}| {line}" for i, line in enumerate(lines, 1))
