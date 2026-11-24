"""Project paths and settings from the environment.

Settings come from environment variables, which may also be put in a `.env`
file in the project root (git-ignored; see `.env.example`). Real environment
variables win over `.env` values.
"""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT = PACKAGE_DIR.parent

# Project layout (goblint-llm/):
#   scripts/                  Goblint side: fetch_tasks.sh, select_tasks.py, run_goblint.py, score.py
#   baseline/                 Goblint task manifests (tasks_all/sample/smoke.tsv), goblint.image/.version
#   tasks_llm_smoke.tsv       balanced 21-task manifest for quick model checks
#   benchmarks/sv-benchmarks/ sparse SV-COMP checkout; task paths are relative to its c/ folder
#   results/                  Goblint results; results/llm/ holds the LLM runs
#   racellm/                  this package
BASELINE_DIR = ROOT / "baseline"
TASKS_DIRS = (ROOT, BASELINE_DIR)              # where tasks_*.tsv manifests are looked up by name
SCRIPTS_DIR = ROOT / "scripts"
SCORE_SCRIPT = SCRIPTS_DIR / "score.py"
BENCH_DIR = ROOT / "benchmarks" / "sv-benchmarks"
RESULTS_DIR = ROOT / "results" / "llm"
TEMPLATES_DIR = PACKAGE_DIR / "prompts" / "templates"


def manifests() -> list:
    return [p for d in TASKS_DIRS for p in sorted(d.glob("tasks_*.tsv"))]


def resolve_tasks(path) -> Path:
    """A manifest as given (absolute, or relative to the working directory), else by name in
    TASKS_DIRS, so `--tasks tasks_sample.tsv` works from any directory."""
    p = Path(path).expanduser()
    if p.is_file():
        return p
    for d in TASKS_DIRS:
        if (d / p.name).is_file():
            return d / p.name
    raise FileNotFoundError(f"task manifest {path} not found here or in "
                            + ", ".join(str(d) for d in TASKS_DIRS))


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Minimal .env reader: KEY=VALUE lines, # comments, optional quotes, optional `export`."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        os.environ.setdefault(key, value)


load_dotenv()


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def env_number(name: str, default, cast=float):
    try:
        return cast(env(name)) if env(name) else default
    except ValueError:
        return default
