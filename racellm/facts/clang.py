"""Running clang on a C file and reading its JSON AST."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from racellm.config import env, env_number


class FactsError(RuntimeError):
    """The facts could not be extracted (clang missing, failed, or timed out)."""


# Parse only; keep going past errors (code written for another compiler or system), and print the AST.
FLAGS = ["-fsyntax-only", "-Xclang", "-ast-dump=json", "-w", "-ferror-limit=0",
         "-Wno-unknown-warning-option", "-Wno-error=implicit-function-declaration", "-Wno-error=implicit-int",
         "-Wno-error=int-conversion", "-Wno-error=incompatible-pointer-types", "-Wno-error=return-type"]


def binary() -> str:
    return env("RACELLM_CLANG") or "clang"


def language_args(path: Path, arch: str = "") -> list:
    """A .c file is parsed for this machine, with its own headers. A .i file is already
    preprocessed, usually on Linux, so it is parsed for a Linux target of the right width."""
    if path.suffix == ".i":
        cpu = "i386" if arch.startswith("32") else "x86_64"
        return [f"--target={cpu}-linux-gnu", "-x", "cpp-output"]
    return ["-x", "c"]


def fill_locations(tree) -> None:
    """clang's JSON leaves out a location's "file" and "line" when they equal the previous
    location's. Walk the tree in output order and write them back in, so every location is whole."""
    file, line = "", 0
    stack = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if "offset" in node:
                if "file" in node:
                    file = node["file"]
                else:
                    node["file"] = file
                if "line" in node:
                    line = node["line"]
                else:
                    node["line"] = line
            stack.extend(reversed(list(node.values())))
        elif isinstance(node, list):
            stack.extend(reversed(node))


def ast(path: Path, arch: str = "") -> dict:
    """The JSON AST of the C file at `path` (absolute), with whole locations."""
    cmd = [binary(), *FLAGS, *language_args(path, arch), str(path)]
    timeout = env_number("RACELLM_CLANG_TIMEOUT", 120, int)
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        raise FactsError(f"clang not found ({cmd[0]}); install it or set RACELLM_CLANG") from None
    except subprocess.TimeoutExpired:
        raise FactsError(f"clang took longer than {timeout}s") from None
    except OSError as exc:
        raise FactsError(f"can't run clang: {exc}") from None
    if not proc.stdout.strip():
        first = (proc.stderr.decode("utf-8", "replace").strip().splitlines() or ["no output"])[0]
        raise FactsError(f"clang produced no AST: {first[:200]}")
    try:
        tree = json.loads(proc.stdout)
    except (ValueError, RecursionError):
        raise FactsError("clang's AST could not be read as JSON") from None
    fill_locations(tree)
    return tree
